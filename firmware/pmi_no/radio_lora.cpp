// =============================================================================
// radio_lora.cpp — ver radio_lora.h. Usa a biblioteca "LoRa" (Sandeep Mistry).
//
// Cuidado de tempo real: o envio NÃO espera o pacote sair (isso levaria ~200 ms
// com a CPU girando em falso). O rádio avisa pelo pino DIO0 quando termina; a
// interrupção só baixa uma bandeira. Nada de SPI dentro da interrupção.
// =============================================================================
#include <Arduino.h>
#include <SPI.h>
#include <LoRa.h>
#include "radio_lora.h"
#include "config.h"
#include "estado.h"

static volatile uint32_t inicio_tx_ms = 0;          // quando o último envio começou

// Interrupção do DIO0: roda na RAM interna (IRAM_ATTR), faz o mínimo possível
static void IRAM_ATTR fim_de_envio()
{
    g.radio_ocupado = false;                         // o pacote saiu
}

bool radio_inicia()
{
    SPI.begin(PINO_LORA_SCK, PINO_LORA_MISO, PINO_LORA_MOSI, PINO_LORA_NSS);  // SPI nos pinos do esquemático
    LoRa.setSPI(SPI);
    LoRa.setPins(PINO_LORA_NSS, PINO_LORA_RST, PINO_LORA_DIO0);
    if (!LoRa.begin(LORA_FREQ_HZ)) return false;     // o rádio não respondeu
    LoRa.setSpreadingFactor(LORA_SF);
    LoRa.setSignalBandwidth(LORA_BW_HZ);
    LoRa.setTxPower(LORA_POTENCIA);
    LoRa.enableCrc();                                // o rádio confere o pacote do outro lado
    pinMode(PINO_LORA_DIO0, INPUT);
    attachInterrupt(digitalPinToInterrupt(PINO_LORA_DIO0), fim_de_envio, RISING);
    g.radio_ocupado = false;
    return true;
}

bool radio_livre()
{
    // Se a interrupção se perdeu, desiste depois de 3 s (o pacote mais longo leva < 1 s)
    if (g.radio_ocupado && millis() - inicio_tx_ms > 3000) {
        LoRa.idle();
        g.radio_ocupado = false;
    }
    return !g.radio_ocupado;
}

bool radio_envia(const uint8_t *dados, size_t n)
{
    if (!radio_livre()) return false;
    if (!LoRa.beginPacket()) return false;           // devolve 0 se o rádio ainda estiver transmitindo
    LoRa.write(dados, n);
    g.radio_ocupado = true;
    inicio_tx_ms = millis();
    LoRa.endPacket(true);                            // true = não espera; o DIO0 avisa no fim
    return true;
}

// Escreve um inteiro em 'nb' bytes, menos significativo primeiro
static uint8_t *poe(uint8_t *p, uint32_t v, int nb)
{
    for (int i = 0; i < nb; i++) *p++ = (uint8_t)(v >> (8 * i));
    return p;
}

size_t radio_monta_pacote(uint8_t *buf, uint16_t seq, uint32_t n0, const int32_t *a,
                          int n, uint8_t sps, uint8_t soc, uint8_t marcas, uint16_t vbat_mv)
{
    bool cabe16 = true;                               // todas as diferenças cabem em 16 bits?
    for (int i = 1; i < n; i++) {
        int32_t d = a[i] - a[i - 1];
        if (d > 32767 || d < -32768) { cabe16 = false; break; }
    }
    uint8_t *p = buf;
    *p++ = cabe16 ? 0xB1 : 0xB2;
    *p++ = ID_NO;
    p = poe(p, seq, 2);
    p = poe(p, n0, 4);
    *p++ = (uint8_t)n;
    *p++ = sps;
    *p++ = soc;
    *p++ = marcas;
    p = poe(p, vbat_mv, 2);
    p = poe(p, (uint32_t)a[0], 4);
    for (int i = 1; i < n; i++) {
        if (cabe16) p = poe(p, (uint32_t)(a[i] - a[i - 1]), 2);   // diferença: metade do tamanho
        else        p = poe(p, (uint32_t)a[i], 3);                // valor cheio de 24 bits
    }
    return (size_t)(p - buf);
}
