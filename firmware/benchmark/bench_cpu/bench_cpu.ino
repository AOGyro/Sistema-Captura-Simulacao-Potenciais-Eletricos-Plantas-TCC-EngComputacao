// =============================================================================
// bench_cpu.ino — mede quanto de CPU cada filtro gasta no ESP32-C3.
//
// Roda no ESP32-C3 de verdade (grava pela USB) ou no emulador QEMU do C3.
// Para cada etapa, filtra as 1199 amostras de vetor_teste.h várias vezes e mede:
//   - ciclos por amostra (contador de ciclos da CPU, 160 MHz)
//   - microssegundos por amostra (relógio esp_timer)
// e confere a "soma de verificação" da saída contra a do Python (filtros_ref.py):
// se bater, o C faz exatamente as mesmas contas que o benchmark de qualidade.
//
// Antes de compilar:  python ../gera_vetor_teste.py  (gera vetor_teste.h e copia os filtros)
// =============================================================================
#include <Arduino.h>
#include "esp_cpu.h"                 // esp_cpu_get_cycle_count(): ciclos desde a partida
#include "esp_timer.h"               // esp_timer_get_time(): microssegundos desde a partida
#include "filtros_pmi.h"             // os mesmos filtros do firmware
#include "vetor_teste.h"             // amostras de teste e somas esperadas

static const int REPETICOES = 20;    // cada medida passa 20 × 1199 = 23.980 amostras

// Soma de verificação igual à do Python: Σ (i+1)·saída, em 64 bits sem sinal
static uint64_t soma;
static uint32_t conta;
static inline void acumula(int32_t y) { conta++; soma += (uint64_t)conta * (uint32_t)y; }

// Mede uma função que processa o vetor inteiro uma vez; imprime o resultado
// (o tipo do parâmetro "rodada" é "ponteiro para função sem argumentos")
static void mede(const char *nome, void (*rodada)(void), uint64_t esperado, int verifica)
{
    soma = 0; conta = 0;
    rodada();                                              // 1ª passada: confere o resultado
    uint64_t soma_ok = soma;
    uint32_t c0 = esp_cpu_get_cycle_count();               // ciclos antes
    int64_t  t0 = esp_timer_get_time();                    // µs antes
    for (int r = 0; r < REPETICOES; r++) rodada();         // passadas medidas
    uint32_t c1 = esp_cpu_get_cycle_count();
    int64_t  t1 = esp_timer_get_time();
    double n = (double)REPETICOES * N_TESTE;               // amostras processadas
    Serial.printf("%-34s %9.1f ciclos/amostra %8.3f us/amostra  %s\n",
                  nome, (double)(uint32_t)(c1 - c0) / n, (double)(t1 - t0) / n,
                  !verifica ? "(sem verificação)" : (soma_ok == esperado ? "confere com Python: SIM" : "confere com Python: NAO"));
    // linha fácil de ler por programa: CPU;nome;ciclos;us;confere
    Serial.printf("CPU;%s;%.1f;%.4f;%d\n", nome, (double)(uint32_t)(c1 - c0) / n, (double)(t1 - t0) / n,
                  verifica ? (soma_ok == esperado) : -1);
    if (verifica && soma_ok != esperado)
        Serial.printf("   soma obtida 0x%016llX esperada 0x%016llX\n", soma_ok, esperado);
}

// ---- as rodadas: cada uma processa o vetor inteiro, do zero --------------------
static cadeia_t cad;
static void rodada_cadeia(const filtros_config_t *cfg)
{
    cadeia_inicia(&cad, cfg, 20.0f);                       // estado zerado a cada passada
    int32_t y;
    for (int i = 0; i < N_TESTE; i++)
        if (cadeia_passo(&cad, VETOR_TESTE[i], &y)) acumula(y);
}
static void r_vazio(void)   { for (int i = 0; i < N_TESTE; i++) acumula(VETOR_TESTE[i]); }

// Rodada genérica: usa a cadeia número 'atual' da tabela de vetor_teste.h
static int atual = 0;
static void r_tabela(void)
{
    const CadeiaTeste &t = CADEIAS_TESTE[atual];
    filtros_config_t c;
    c.hampel_n = t.hampel; c.fc_pb = t.pb; c.fc_pa = t.pa; c.decima = t.dec; c.suave = t.suave;
    rodada_cadeia(&c);
}

static void r_pb_f32(void)                                 // o mesmo passa-baixa em float
{
    biquad_f32_t f;
    biquad_f32_coef_pb(&f, 2.0f, 20.0f);
    for (int i = 0; i < N_TESTE; i++) acumula((int32_t)biquad_f32_passo(&f, (float)VETOR_TESTE[i]));
}

// CRC-16-CCITT do ADS122C04 (polinômio 0x1021, início 0xFFFF) sobre 4 bytes
static uint16_t crc16(const uint8_t *d, int n)
{
    uint16_t crc = 0xFFFF;
    for (int i = 0; i < n; i++) {
        crc ^= (uint16_t)d[i] << 8;
        for (int b = 0; b < 8; b++) crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
    }
    return crc;
}
static void r_crc(void)
{
    for (int i = 0; i < N_TESTE; i++) {
        uint8_t b[4] = {(uint8_t)i, (uint8_t)(VETOR_TESTE[i] >> 16), (uint8_t)(VETOR_TESTE[i] >> 8), (uint8_t)VETOR_TESTE[i]};
        acumula(crc16(b, 4));
    }
}

// Formatar a linha CSV que vai pela USB (o que o firmware faz a cada amostra)
static char linha[96];
static void r_csv(void)
{
    for (int i = 0; i < N_TESTE; i++) {
        int64_t nv = (int64_t)VETOR_TESTE[i] * 5539 / 1000;               // código → nV na planta
        int n = snprintf(linha, sizeof linha, "%lu,%lu,%ld,%lld,%u\n",
                         (unsigned long)i, (unsigned long)(i * 50), (long)VETOR_TESTE[i], (long long)nv, 0u);
        acumula(n);
    }
}
// Mesma linha, montada à mão com inteiros (sem printf)
static char *poe_int(char *p, int64_t v)
{
    char tmp[21]; int k = 0;
    uint64_t u = v < 0 ? (uint64_t)(-v) : (uint64_t)v;
    do { tmp[k++] = (char)('0' + u % 10); u /= 10; } while (u);
    if (v < 0) *p++ = '-';
    while (k) *p++ = tmp[--k];
    return p;
}
static void r_csv_rapido(void)
{
    for (int i = 0; i < N_TESTE; i++) {
        int64_t nv = (int64_t)VETOR_TESTE[i] * 5539 / 1000;
        char *p = linha;
        p = poe_int(p, i);  *p++ = ',';
        p = poe_int(p, (int64_t)i * 50); *p++ = ',';
        p = poe_int(p, VETOR_TESTE[i]); *p++ = ',';
        p = poe_int(p, nv); *p++ = ','; *p++ = '0'; *p++ = '\n';
        acumula((int32_t)(p - linha));
    }
}

void setup()
{
    Serial.begin(115200);
    delay(1500);                                           // tempo para abrir o monitor serial
    Serial.println();
    Serial.println("=== bench_cpu: custo de CPU dos filtros do nó PMI (ESP32-C3) ===");
    Serial.printf("CPU a %lu MHz, %d amostras de teste x %d repetições\n",
                  (unsigned long)getCpuFrequencyMhz(), N_TESTE, REPETICOES);
    mede("laço vazio (referência)", r_vazio, 0, 0);
    for (atual = 0; atual < (int)N_CADEIAS; atual++)                 // todas as cadeias do benchmark
        mede(CADEIAS_TESTE[atual].nome, r_tabela, CADEIAS_TESTE[atual].esperado, 1);
    mede("passa-baixa 2 Hz em float", r_pb_f32, 0, 0);               // mesma conta do C6, em float
    mede("CRC-16 (4 bytes)",       r_crc,     0, 0);
    mede("linha CSV com printf",   r_csv,     0, 0);
    mede("linha CSV sem printf",   r_csv_rapido, 0, 0);
    Serial.println("=== fim ===");
}

void loop() { delay(1000); }
