// =============================================================================
// sinal_simulado.cpp — ver sinal_simulado.h
// =============================================================================
#include <math.h>
#include "sinal_simulado.h"

// 1 µV na planta = 1000 / 5,539 = 180,5 códigos do ADC (PGA 4, INA333 com G = 11,02)
static const int32_t OFFSET  = 1805400;    // 10 mV de offset do eletrodo
static const int32_t PICO_AP = 828700;     // 4,59 mV (pico do AP da thread de simulação)
static const int32_t IMPULSO = 30000;      // 166 µV num único ponto
static const int     N_AP    = 200;        // o AP dura 10 s a 20 SPS
static const int     PERIODO_AP  = 600;    // um AP a cada 30 s
static const int     PERIODO_IMP = 140;    // um impulso a cada 7 s

static int32_t  tabela_ap[N_AP];           // forma do AP, calculada uma vez
static uint32_t n = 0;                     // amostra atual
static uint32_t semente = 12345;           // estado do gerador de números aleatórios

// Gerador congruente linear: barato e sempre igual (bom para repetir testes)
static inline uint32_t aleatorio()
{
    semente = semente * 1664525u + 1013904223u;
    return semente >> 8;                   // 24 bits
}

// Ruído quase gaussiano: soma de 4 números uniformes (teorema central do limite)
static inline int32_t ruido()
{
    int32_t s = 0;
    for (int i = 0; i < 4; i++) s += (int32_t)(aleatorio() & 0xFFFF) - 32768;  // uniforme em ±32768
    return s / 348;                        // desvio ≈ 164 códigos ≈ 0,91 µV (o ruído depois do ADC)
}

void simulado_inicia()
{
    // AP = diferença de duas exponenciais (subida rápida, descida lenta), normalizada no pico
    double pico = 0, v[N_AP];
    for (int i = 0; i < N_AP; i++) {
        double t = i / 20.0;                               // segundos
        v[i] = exp(-t / 1.2) - exp(-t / 0.08);
        if (v[i] > pico) pico = v[i];
    }
    for (int i = 0; i < N_AP; i++) tabela_ap[i] = (int32_t)(v[i] / pico * PICO_AP);
}

int32_t simulado_proxima()
{
    int32_t x = OFFSET + ruido();                          // eletrodo parado
    uint32_t fase = n % PERIODO_AP;
    if (n >= PERIODO_AP && fase < N_AP) x += tabela_ap[fase];  // um AP a cada 30 s (a partir de 30 s)
    if (n % PERIODO_IMP == 70) x += (n & 1) ? IMPULSO : -IMPULSO;  // impulso isolado
    n++;
    return x;
}
