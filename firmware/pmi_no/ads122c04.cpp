// =============================================================================
// ads122c04.cpp — driver do ADS122C04.
//
// Como a leitura funciona (sem o pino DRDY, que não atravessa o isolador):
//   1. o ADC converte sozinho, 20 vezes por segundo (modo contínuo);
//   2. a cada 25 ms o ESP32 manda o comando RDATA e lê 6 bytes:
//        [contador] [dado alto] [dado meio] [dado baixo] [CRC alto] [CRC baixo]
//   3. se o contador é o mesmo da última vez, a conversão é velha e é ignorada;
//      se pulou mais de 1, alguma conversão foi perdida;
//   4. o CRC-16 confere que nenhum bit mudou no caminho (isolador, fios).
// Essa forma de leitura está no datasheet, seção 8.5.4, Figura 62.
// =============================================================================
#include <Arduino.h>
#include <Wire.h>                              // biblioteca do I²C
#include "ads122c04.h"
#include "config.h"

// Comandos (datasheet Tabela 16)
static const uint8_t CMD_RESET = 0x06;         // 0000 011x
static const uint8_t CMD_START = 0x08;         // 0000 100x  (START/SYNC)
static const uint8_t CMD_RDATA = 0x10;         // 0001 xxxx
static const uint8_t CMD_RREG  = 0x20;         // 0010 rrxx  (rr = número do registrador)
static const uint8_t CMD_WREG  = 0x40;         // 0100 rrxx

// Valores dos registradores (datasheet 8.6.2)
//   REG0 = MUX[3:0] GAIN[2:0] PGA_BYPASS
static const uint8_t REG0_NORMAL = (0x0 << 4) | (ADS_PGA_BITS << 1) | 0;  // AIN0−AIN1, PGA 4, PGA ligado
static const uint8_t REG0_CURTO  = (0xE << 4) | (ADS_PGA_BITS << 1) | 0;  // entradas em curto (mede offset)
//   REG1 = DR[2:0] MODE CM VREF[1:0] TS
static const uint8_t REG1 = (0x0 << 5) | (0 << 4) | (1 << 3) | (0x0 << 1) | 0;  // 20 SPS, normal, contínuo, ref. interna
//   REG2 = DRDY DCNT CRC[1:0] BCS IDAC[2:0]
static const uint8_t REG2 = (1 << 6) | (0x2 << 4);                            // contador ligado + CRC-16

static uint8_t ultimo_contador = 0;            // contador da última leitura aceita
static bool    primeira = true;                // a primeira leitura não tem com quem comparar

// ---- CRC-16-CCITT: polinômio x^16 + x^12 + x^5 + 1 (0x1021), valor inicial 0xFFFF [DS 8.3.13]
uint16_t ads_crc16(const uint8_t *d, int n)
{
    uint16_t crc = 0xFFFF;                     // valor inicial do datasheet
    for (int i = 0; i < n; i++) {              // para cada byte
        crc ^= (uint16_t)d[i] << 8;            // junta o byte na parte alta
        for (int b = 0; b < 8; b++)            // divide bit a bit pelo polinômio
            crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
    }
    return crc;
}

// ---- manda um comando de 1 byte
static bool comando(uint8_t cmd)
{
    Wire.beginTransmission(ADS_ENDERECO);      // começa a conversa com o endereço 0x40
    Wire.write(cmd);                           // o comando
    return Wire.endTransmission() == 0;        // 0 = o chip respondeu (ACK)
}

// ---- escreve um registrador
static bool escreve_reg(uint8_t reg, uint8_t valor)
{
    Wire.beginTransmission(ADS_ENDERECO);
    Wire.write(CMD_WREG | (reg << 2));         // WREG com o número do registrador
    Wire.write(valor);                         // o valor novo
    return Wire.endTransmission() == 0;
}

// ---- lê um registrador (antes de ligar o CRC: 1 byte só)
static int le_reg(uint8_t reg)
{
    Wire.beginTransmission(ADS_ENDERECO);
    Wire.write(CMD_RREG | (reg << 2));
    if (Wire.endTransmission(false) != 0) return -1;   // false = "repeated start": não solta o barramento
    if (Wire.requestFrom((int)ADS_ENDERECO, 1) != 1) return -1;
    return Wire.read();
}

bool ads_inicia()
{
    Wire.begin(PINO_SDA, PINO_SCL, I2C_HZ);    // liga o I²C nos pinos do esquemático
    Wire.setTimeOut(20);                       // desiste de uma transação travada depois de 20 ms
    if (!comando(CMD_RESET)) return false;     // volta todos os registradores ao padrão
    delay(2);                                  // o reset leva ~50 µs; 2 ms é folga
    // REG0 e REG1 primeiro, conferindo cada um (o CRC ainda está desligado)
    if (!escreve_reg(0, REG0_NORMAL) || le_reg(0) != REG0_NORMAL) return false;
    if (!escreve_reg(1, REG1)        || le_reg(1) != REG1)        return false;
    if (!escreve_reg(2, REG2)) return false;   // por último: liga contador e CRC
    primeira = true;
    return comando(CMD_START);                 // começa a converter sem parar
}

int ads_le(int32_t *codigo, uint8_t *contador)
{
    uint8_t b[6];                              // contador + 3 bytes de dado + 2 de CRC
    Wire.beginTransmission(ADS_ENDERECO);
    Wire.write(CMD_RDATA);                     // "me dá a última conversão"
    if (Wire.endTransmission(false) != 0) return ADS_ERRO_I2C;
    if (Wire.requestFrom((int)ADS_ENDERECO, 6) != 6) return ADS_ERRO_I2C;
    for (int i = 0; i < 6; i++) b[i] = Wire.read();
    uint16_t crc_lido = ((uint16_t)b[4] << 8) | b[5];
    if (ads_crc16(b, 4) != crc_lido) return ADS_ERRO_CRC;   // bytes estragados no caminho
    if (!primeira && b[0] == ultimo_contador) return ADS_REPETIDA;  // ainda é a mesma conversão
    // 24 bits em complemento de 2 → int32 (estende o sinal para os 8 bits de cima)
    int32_t v = ((int32_t)b[1] << 16) | ((int32_t)b[2] << 8) | b[3];
    if (v & 0x800000) v |= 0xFF000000;
    *codigo = v;
    *contador = b[0];
    ultimo_contador = b[0];
    primeira = false;
    return ADS_NOVA;
}

bool ads_mede_offset(int32_t *offset, int n_medias)
{
    if (!escreve_reg(0, REG0_CURTO)) return false;   // liga as duas entradas uma na outra, por dentro
    comando(CMD_START);                              // reinicia a conversão com a entrada nova
    int64_t soma = 0;
    int lidas = 0, descartadas = 0;
    uint32_t t0 = millis();
    while (lidas < n_medias && millis() - t0 < 2000) {   // no máximo 2 s
        delay(POLL_MS);
        int32_t c; uint8_t k;
        if (ads_le(&c, &k) == ADS_NOVA) {
            if (descartadas < 1) { descartadas++; continue; }  // a 1ª pode ser da entrada antiga
            soma += c;
            lidas++;
        }
    }
    escreve_reg(0, REG0_NORMAL);                     // volta para os eletrodos
    comando(CMD_START);
    if (lidas == 0) return false;
    *offset = (int32_t)(soma / lidas);               // média = offset do próprio ADC
    return true;
}
