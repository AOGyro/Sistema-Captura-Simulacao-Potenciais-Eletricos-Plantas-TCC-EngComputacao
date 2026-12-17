// =============================================================================
// filtros_pmi.c — implementação dos filtros digitais do nó (ver filtros_pmi.h).
// =============================================================================
#include "filtros_pmi.h"
#include <math.h>                              // tan, exp, sqrt, llround (só ao configurar)

#define UM_Q30 (1LL << FILTRO_Q)               // 1,0 em Q30 = 1.073.741.824

// Converte um número real em Q30, arredondando para o inteiro mais próximo.
static int32_t para_q30(double v)
{
    return (int32_t)llround(v * (double)UM_Q30);
}

// -----------------------------------------------------------------------------
// D2 — Hampel
// -----------------------------------------------------------------------------

// Ordena poucos números por inserção (para 5 ou 7 é o jeito mais rápido)
static void ordena(int32_t *v, int n)
{
    for (int i = 1; i < n; i++) {             // do 2º ao último elemento
        int32_t x = v[i];                      // pega o elemento
        int j = i - 1;                         // compara com os da esquerda
        while (j >= 0 && v[j] > x) {           // enquanto o da esquerda for maior
            v[j + 1] = v[j];                   // empurra para a direita
            j--;
        }
        v[j + 1] = x;                          // coloca no buraco certo
    }
}

int32_t hampel_passo(hampel_t *h, int32_t x)
{
    int n = h->n;                              // tamanho da janela (5 ou 7)
    int meio = n / 2;                          // posição do "centro" (2 ou 3 amostras atrás)
    h->janela[h->pos] = x;                     // guarda a amostra nova no anel
    h->pos = (uint8_t)((h->pos + 1) % n);      // avança a posição de escrita
    if (h->cheias < n) h->cheias++;            // conta quantas posições já têm amostra
    if (h->cheias < n) {                       // janela ainda enchendo (primeiras amostras)
        int k = h->cheias - 1 - meio;          // a amostra que já "teria saído"
        return h->janela[k < 0 ? 0 : k];       // (antes de dar a volta, anel = ordem de chegada)
    }
    int32_t v[HAMPEL_MAX];                     // cópia para ordenar sem estragar o anel
    for (int i = 0; i < n; i++) v[i] = h->janela[i];
    ordena(v, n);
    int32_t med = v[meio];                     // mediana da janela
    for (int i = 0; i < n; i++) {              // desvios absolutos em relação à mediana
        int32_t d = h->janela[i] - med;
        v[i] = d < 0 ? -d : d;
    }
    ordena(v, n);
    int32_t mad = v[meio];                     // MAD = mediana dos desvios absolutos
    // limiar = 3 × 1,4826 × MAD = 4,448 × MAD → em Q10: (MAD × 4555) >> 10
    int64_t limiar = ((int64_t)mad * 4555) >> 10;
    if (limiar < h->piso) limiar = h->piso;    // nunca menor que o piso (evita trocar ruído normal)
    // a amostra do centro é a que entrou 'meio' posições atrás; h->pos aponta a mais antiga
    int32_t centro = h->janela[(h->pos + meio) % n];
    int32_t desvio = centro - med;
    if (desvio < 0) desvio = -desvio;
    if (desvio > limiar) {                     // longe demais: é impulso
        h->trocas++;
        return med;                            // troca pela mediana
    }
    return centro;                             // amostra normal: passa sem mudança
}

// -----------------------------------------------------------------------------
// D3 — biquad em ponto fixo (forma direta I com realimentação do erro)
// -----------------------------------------------------------------------------
void biquad_coef_pb(biquad_t *f, float fc, float fs)
{
    double K = tan(M_PI * (double)fc / (double)fs);          // pré-distorção (transformação bilinear)
    double norma = 1.0 / (1.0 + sqrt(2.0) * K + K * K);      // Butterworth: Q = 1/√2
    double b0 = K * K * norma;                               // numerador K²·(1 + 2z⁻¹ + z⁻²)
    f->b0 = para_q30(b0);
    f->b1 = para_q30(2.0 * b0);
    f->b2 = para_q30(b0);
    f->a1 = para_q30(2.0 * (K * K - 1.0) * norma);           // denominador 1 + a1·z⁻¹ + a2·z⁻²
    f->a2 = para_q30((1.0 - sqrt(2.0) * K + K * K) * norma);
    f->pronto = 0;                                           // a próxima amostra inicializa o estado
}

int32_t biquad_passo(biquad_t *f, int32_t x)
{
    if (!f->pronto) {                                        // 1ª amostra: começa "assentado"
        f->x1 = f->x2 = f->y1 = f->y2 = x;                   // (sem transitório de partida)
        f->erro = 0;
        f->pronto = 1;
    }
    int64_t acc = (int64_t)f->b0 * x                         // cada produto: 32 × 32 → 64 bits
                + (int64_t)f->b1 * f->x1
                + (int64_t)f->b2 * f->x2
                - (int64_t)f->a1 * f->y1
                - (int64_t)f->a2 * f->y2
                + f->erro;                                   // devolve o que foi jogado fora antes
    int32_t y = (int32_t)(acc >> FILTRO_Q);                  // divide por 2^30 (arredonda para baixo)
    f->erro = acc - ((int64_t)y << FILTRO_Q);                // guarda o resto (0 … 2^30 − 1)
    f->x2 = f->x1; f->x1 = x;                                // desloca a memória das entradas
    f->y2 = f->y1; f->y1 = y;                                // e das saídas
    return y;
}

// -----------------------------------------------------------------------------
// D4 — passa-alta de 1ª ordem: y = x − x_anterior + a·y_anterior
// -----------------------------------------------------------------------------
void passa_alta_coef(passa_alta_t *f, float fc, float fs)
{
    f->a = para_q30(exp(-2.0 * M_PI * (double)fc / (double)fs)); // polo em exp(−2π·fc/fs)
    f->pronto = 0;
}

int32_t passa_alta_passo(passa_alta_t *f, int32_t x)
{
    if (!f->pronto) {                                        // 1ª amostra: saída parte de zero
        f->x1 = x;
        f->y1 = 0;
        f->erro = 0;
        f->pronto = 1;
    }
    int64_t acc = ((int64_t)(x - f->x1) << FILTRO_Q)         // diferença da entrada, em Q30
                + (int64_t)f->a * f->y1                      // mais a saída anterior × polo
                + f->erro;
    int32_t y = (int32_t)(acc >> FILTRO_Q);
    f->erro = acc - ((int64_t)y << FILTRO_Q);
    f->x1 = x;
    f->y1 = y;
    return y;
}

// -----------------------------------------------------------------------------
// Métodos alternativos de suavização (o benchmark compara todos)
// -----------------------------------------------------------------------------
void biquad_coef_pb_q(biquad_t *f, float fc, float fs, double q)
{
    double K = tan(M_PI * (double)fc / (double)fs);
    double norma = 1.0 / (1.0 + K / q + K * K);              // q = 0,5412 e 1,3066: Butterworth de 4ª ordem
    double b0 = K * K * norma;
    f->b0 = para_q30(b0);
    f->b1 = para_q30(2.0 * b0);
    f->b2 = para_q30(b0);
    f->a1 = para_q30(2.0 * (K * K - 1.0) * norma);
    f->a2 = para_q30((1.0 - K / q + K * K) * norma);
    f->pronto = 0;
}

void media_movel_inicia(media_movel_t *m, int n)
{
    m->n = (uint8_t)n;                                       // 4, 8 ou 16
    m->log2 = (uint8_t)(n == 4 ? 2 : n == 8 ? 3 : 4);        // dividir por n = deslocar log2(n) bits
    m->pos = 0;
    m->pronto = 0;
}

int32_t media_movel_passo(media_movel_t *m, int32_t x)
{
    if (!m->pronto) {                                        // 1ª amostra: enche a janela com ela
        for (int i = 0; i < m->n; i++) m->janela[i] = x;
        m->soma = (int64_t)x * m->n;
        m->pronto = 1;
    }
    m->soma += x - m->janela[m->pos];                        // entra a nova, sai a mais velha
    m->janela[m->pos] = x;
    m->pos = (uint8_t)((m->pos + 1) % m->n);
    return (int32_t)(m->soma >> m->log2);                    // soma ÷ n
}

void ema_coef(ema_t *e, float fc, float fs)
{
    e->a = para_q30(1.0 - exp(-2.0 * M_PI * (double)fc / (double)fs));  // α
    e->pronto = 0;
}

int32_t ema_passo(ema_t *e, int32_t x)
{
    if (!e->pronto) { e->y = x; e->erro = 0; e->pronto = 1; }
    int64_t acc = (int64_t)e->a * (x - e->y) + e->erro;      // α·(x − y), em Q30
    int32_t d = (int32_t)(acc >> FILTRO_Q);
    e->erro = acc - ((int64_t)d << FILTRO_Q);
    e->y += d;
    return e->y;
}

void fir_coef(fir_t *f, float fc, float fs)
{
    double h[FIR_TAPS], soma = 0, m = (FIR_TAPS - 1) / 2.0;
    for (int k = 0; k < FIR_TAPS; k++) {                     // sinc × janela de Hamming
        double t = k - m;
        double sinc = (t == 0) ? 2.0 * fc / fs : sin(2.0 * M_PI * fc / fs * t) / (M_PI * t);
        h[k] = sinc * (0.54 - 0.46 * cos(2.0 * M_PI * k / (FIR_TAPS - 1)));
        soma += h[k];
    }
    int64_t soma_q = 0;
    for (int k = 0; k < FIR_TAPS; k++) { f->h[k] = para_q30(h[k] / soma); soma_q += f->h[k]; }
    f->h[FIR_TAPS / 2] += (int32_t)(UM_Q30 - soma_q);        // ganho DC exatamente 1
    f->pos = 0;
    f->pronto = 0;
}

int32_t fir_passo(fir_t *f, int32_t x)
{
    if (!f->pronto) { for (int i = 0; i < FIR_TAPS; i++) f->janela[i] = x; f->pronto = 1; }
    f->janela[f->pos] = x;
    int64_t acc = 0;
    int j = f->pos;
    for (int k = 0; k < FIR_TAPS; k++) {                     // h[0] × mais nova, h[1] × anterior...
        acc += (int64_t)f->h[k] * f->janela[j];
        j = (j == 0) ? FIR_TAPS - 1 : j - 1;
    }
    f->pos = (uint8_t)((f->pos + 1) % FIR_TAPS);
    return (int32_t)((acc + (1LL << (FILTRO_Q - 1))) >> FILTRO_Q);  // arredonda para o mais próximo
}

// -----------------------------------------------------------------------------
// A cadeia inteira
// -----------------------------------------------------------------------------
void cadeia_inicia(cadeia_t *c, const filtros_config_t *cfg, float fs)
{
    c->cfg = *cfg;                                           // copia a configuração
    c->fs = fs;
    c->n = 0;
    c->h.n = cfg->hampel_n;                                  // Hampel: zera o anel
    c->h.cheias = 0;
    c->h.pos = 0;
    c->h.piso = 360;                                         // 360 códigos = 2 µV na planta
    c->h.trocas = 0;
    if (cfg->fc_pb > 0) {
        switch (cfg->suave) {
        case SUAVE_BW4:   biquad_coef_pb_q(&c->pb, cfg->fc_pb, fs, 0.5412);
                          biquad_coef_pb_q(&c->pb2, cfg->fc_pb, fs, 1.3066); break;
        case SUAVE_EMA:   ema_coef(&c->ema, cfg->fc_pb, fs); break;
        case SUAVE_MM4:   media_movel_inicia(&c->mm, 4); break;
        case SUAVE_MM8:   media_movel_inicia(&c->mm, 8); break;
        case SUAVE_FIR21: fir_coef(&c->fir, cfg->fc_pb, fs); break;
        default:          biquad_coef_pb(&c->pb, cfg->fc_pb, fs); break;   // SUAVE_BW2
        }
    }
    if (cfg->fc_pa > 0) passa_alta_coef(&c->pa, cfg->fc_pa, fs);
    if (c->cfg.decima == 0) c->cfg.decima = 1;               // proteção contra divisão por zero
}

int cadeia_passo(cadeia_t *c, int32_t x, int32_t *saida)
{
    if (c->cfg.hampel_n) x = hampel_passo(&c->h, x);         // D2
    if (c->cfg.fc_pb > 0) {                                  // D3
        switch (c->cfg.suave) {
        case SUAVE_BW4:   x = biquad_passo(&c->pb2, biquad_passo(&c->pb, x)); break;
        case SUAVE_EMA:   x = ema_passo(&c->ema, x); break;
        case SUAVE_MM4:
        case SUAVE_MM8:   x = media_movel_passo(&c->mm, x); break;
        case SUAVE_FIR21: x = fir_passo(&c->fir, x); break;
        default:          x = biquad_passo(&c->pb, x); break;
        }
    }
    if (c->cfg.fc_pa > 0) x = passa_alta_passo(&c->pa, x);   // D4
    c->n++;
    if ((c->n - 1) % c->cfg.decima) return 0;                // D5: descarta 3 de cada 4 (se decima = 4)
    *saida = x;
    return 1;
}

// -----------------------------------------------------------------------------
// Versão em float do passa-baixa (só para o benchmark de CPU)
// -----------------------------------------------------------------------------
void biquad_f32_coef_pb(biquad_f32_t *f, float fc, float fs)
{
    float K = tanf(3.14159265f * fc / fs);
    float norma = 1.0f / (1.0f + 1.41421356f * K + K * K);
    f->b0 = K * K * norma;
    f->b1 = 2.0f * f->b0;
    f->b2 = f->b0;
    f->a1 = 2.0f * (K * K - 1.0f) * norma;
    f->a2 = (1.0f - 1.41421356f * K + K * K) * norma;
    f->pronto = 0;
}

float biquad_f32_passo(biquad_f32_t *f, float x)
{
    if (!f->pronto) {
        f->x1 = f->x2 = f->y1 = f->y2 = x;
        f->pronto = 1;
    }
    float y = f->b0 * x + f->b1 * f->x1 + f->b2 * f->x2 - f->a1 * f->y1 - f->a2 * f->y2;
    f->x2 = f->x1; f->x1 = x;
    f->y2 = f->y1; f->y1 = y;
    return y;
}
