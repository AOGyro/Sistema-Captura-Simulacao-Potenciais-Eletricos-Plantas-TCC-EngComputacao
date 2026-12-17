// =============================================================================
// filtros_pmi.h — os filtros digitais do nó (etapas D2 a D5).
//
// Escrito em C puro, sem nada do Arduino, para rodar igual no ESP32-C3, no
// emulador e em qualquer computador. Tudo em números INTEIROS ("ponto fixo"),
// porque o ESP32-C3 não tem unidade de ponto flutuante: uma conta com float
// custa dezenas de instruções; com inteiro, uma ou duas.
//
// A versão de referência em Python (benchmark/filtros_ref.py) faz exatamente
// as mesmas contas; a saída das duas é igual bit a bit.
// =============================================================================
#pragma once

#include <stdint.h>                       // tipos int32_t, int64_t, uint8_t...

#ifdef __cplusplus
extern "C" {                              // deixa o código C ser chamado do C++ do Arduino
#endif

#define FILTRO_Q        30                // coeficientes em Q30: número real × 2^30
#define HAMPEL_MAX      7                 // maior janela aceita pelo Hampel

// ---- D2: Hampel (troca impulsos pela mediana da vizinhança) -----------------
typedef struct {
    int32_t  janela[HAMPEL_MAX];          // últimas N amostras (anel circular)
    uint8_t  n;                           // tamanho da janela: 5 ou 7 (0 = desligado)
    uint8_t  cheias;                      // quantas posições já têm amostra
    uint8_t  pos;                         // onde entra a próxima amostra
    int32_t  piso;                        // limiar mínimo, em códigos (360 = 2 µV na planta)
    uint32_t trocas;                      // quantas amostras foram trocadas (diagnóstico)
} hampel_t;

// ---- D3: passa-baixa Butterworth de 2ª ordem (biquad) -----------------------
typedef struct {
    int32_t b0, b1, b2, a1, a2;           // coeficientes em Q30
    int32_t x1, x2, y1, y2;               // entradas e saídas anteriores
    int64_t erro;                         // resto do último arredondamento (realimentação do erro)
    uint8_t pronto;                       // 0 = ainda não recebeu a 1ª amostra
} biquad_t;

// ---- D4: passa-alta de 1ª ordem (tira a deriva lenta) -----------------------
typedef struct {
    int32_t a;                            // polo em Q30
    int32_t x1, y1;                       // entrada e saída anteriores
    int64_t erro;                         // resto do último arredondamento
    uint8_t pronto;
} passa_alta_t;

// ---- métodos alternativos de suavização (comparados no benchmark) ----------
#define MM_MAX 16
typedef struct {                          // média móvel de N = 4, 8 ou 16 amostras
    int32_t janela[MM_MAX];
    int64_t soma;
    uint8_t n, log2, pos, pronto;
} media_movel_t;

typedef struct {                          // média exponencial: y += α·(x − y)
    int32_t a;                            // α em Q30
    int32_t y;
    int64_t erro;
    uint8_t pronto;
} ema_t;

#define FIR_TAPS 21
typedef struct {                          // FIR de 21 coeficientes (janela de Hamming)
    int32_t h[FIR_TAPS];                  // coeficientes em Q30 (soma = 2^30)
    int32_t janela[FIR_TAPS];
    uint8_t pos, pronto;
} fir_t;

// Qual suavizador a etapa D3 usa
enum { SUAVE_BW2 = 0, SUAVE_BW4, SUAVE_EMA, SUAVE_MM4, SUAVE_MM8, SUAVE_FIR21 };

// ---- configuração da cadeia inteira ------------------------------------------
typedef struct {
    uint8_t hampel_n;                     // 0 (desligado), 5 ou 7
    float   fc_pb;                        // Hz; 0 = passa-baixa desligado
    float   fc_pa;                        // Hz; 0 = passa-alta desligado
    uint8_t decima;                       // 1 = todas as amostras; 4 = 1 de cada 4
    uint8_t suave;                        // SUAVE_BW2 (padrão), SUAVE_BW4, ...
} filtros_config_t;

typedef struct {
    filtros_config_t cfg;                 // a configuração em uso
    float        fs;                      // taxa de amostragem (SPS)
    hampel_t     h;                       // estado do Hampel
    biquad_t     pb;                      // estado do passa-baixa (1ª seção)
    biquad_t     pb2;                     // 2ª seção (só no Butterworth de 4ª ordem)
    media_movel_t mm;                     // média móvel
    ema_t        ema;                     // média exponencial
    fir_t        fir;                     // FIR
    passa_alta_t pa;                      // estado do passa-alta
    uint32_t     n;                       // amostras processadas
} cadeia_t;

// Prepara a cadeia (calcula os coeficientes). Chamar de novo ao mudar a configuração.
void cadeia_inicia(cadeia_t *c, const filtros_config_t *cfg, float fs);

// Processa UMA amostra do ADC. Devolve 1 e escreve em *saida se houver saída
// (com decimação, 3 de cada 4 chamadas devolvem 0).
int cadeia_passo(cadeia_t *c, int32_t x, int32_t *saida);

// Etapas soltas (usadas pelo benchmark de CPU para medir cada uma)
int32_t hampel_passo(hampel_t *h, int32_t x);
int32_t biquad_passo(biquad_t *f, int32_t x);
int32_t passa_alta_passo(passa_alta_t *f, int32_t x);
void    biquad_coef_pb(biquad_t *f, float fc, float fs);
void    passa_alta_coef(passa_alta_t *f, float fc, float fs);
void    biquad_coef_pb_q(biquad_t *f, float fc, float fs, double q);
void    media_movel_inicia(media_movel_t *m, int n);
int32_t media_movel_passo(media_movel_t *m, int32_t x);
void    ema_coef(ema_t *e, float fc, float fs);
int32_t ema_passo(ema_t *e, int32_t x);
void    fir_coef(fir_t *f, float fc, float fs);
int32_t fir_passo(fir_t *f, int32_t x);

// Versão em ponto flutuante do passa-baixa, SÓ para comparar o custo de CPU
typedef struct { float b0, b1, b2, a1, a2, x1, x2, y1, y2; uint8_t pronto; } biquad_f32_t;
void    biquad_f32_coef_pb(biquad_f32_t *f, float fc, float fs);
float   biquad_f32_passo(biquad_f32_t *f, float x);

#ifdef __cplusplus
}
#endif
