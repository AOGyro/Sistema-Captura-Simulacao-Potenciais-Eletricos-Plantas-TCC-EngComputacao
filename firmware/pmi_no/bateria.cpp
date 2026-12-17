// =============================================================================
// bateria.cpp — ver bateria.h.
//
// Hardware (thread do KiCad): VBAT → 1 MΩ → IO3 → 1 MΩ → GND, com 100 nF no IO3.
//   VBAT = 2 × tensão no pino. De 3,0 a 4,2 V o pino vê 1,5 a 2,1 V.
//   A fonte tem 500 kΩ e constante de tempo de 50 ms: o capacitor de 100 nF é
//   quem entrega a carga que o ADC do ESP32 puxa ao medir.
// Cuidados:
//   * ler com o rádio parado (o pulso de 120 mA derruba a tensão da célula);
//   * STAT baixo = carregando: a tensão fica acima da de repouso → leitura marcada;
//   * a fuga do pino dá dezenas de mV: calibre BAT_OFFSET_MV uma vez com multímetro.
// =============================================================================
#include <Arduino.h>
#include "esp_timer.h"
#include "esp_task_wdt.h"
#include "bateria.h"
#include "config.h"
#include "estado.h"

static esp_timer_handle_t timer_bat;              // o timer periódico de 10 s

// O timer chama isto (na tarefa do esp_timer): só acorda a tarefa da bateria
static void ao_tocar_timer(void *arg)
{
    if (g.t_bateria) xTaskNotifyGive(g.t_bateria);  // "notificação": o jeito mais leve de acordar uma tarefa
}

void bateria_inicia()
{
    pinMode(PINO_STAT, INPUT);                       // STAT tem pull-up de 100 kΩ na placa
#if !MODO_SIMULADO
    analogSetPinAttenuation(PINO_VBAT, ADC_11db);    // atenuação de 12 dB: mede até ~2,5 V no pino
#endif
    esp_timer_create_args_t args = {};
    args.callback = ao_tocar_timer;
    args.name = "bateria";
    esp_timer_create(&args, &timer_bat);
    esp_timer_start_periodic(timer_bat, (uint64_t)BAT_PERIODO_S * 1000000ULL);  // em µs
}

// Tensão de repouso → SOC. Curva típica de célula Li-ion (NMC) a 25 °C [HIP:
// conferir com a célula comprada; a tabela real vem da descarga lenta dela].
static const uint16_t TAB_MV[]  = {3000, 3450, 3600, 3680, 3730, 3770, 3800, 3840, 3900, 3970, 4060, 4200};
static const uint8_t  TAB_SOC[] = {   0,    5,   10,   20,   30,   40,   50,   60,   70,   80,   90,  100};

uint8_t bateria_soc_de_mv(uint16_t mv)
{
    const int n = sizeof(TAB_MV) / sizeof(TAB_MV[0]);
    if (mv <= TAB_MV[0]) return 0;
    if (mv >= TAB_MV[n - 1]) return 100;
    for (int i = 1; i < n; i++) {
        if (mv <= TAB_MV[i]) {                        // interpola entre os dois pontos vizinhos
            uint32_t dx = TAB_MV[i] - TAB_MV[i - 1];
            uint32_t dy = TAB_SOC[i] - TAB_SOC[i - 1];
            return (uint8_t)(TAB_SOC[i - 1] + (mv - TAB_MV[i - 1]) * dy / dx);
        }
    }
    return 100;
}

static void le_bateria()
{
    // espera o rádio terminar de transmitir (no máximo 500 ms)
    for (int i = 0; i < 50 && g.radio_ocupado; i++) vTaskDelay(pdMS_TO_TICKS(10));
    uint32_t soma = 0;
#if MODO_SIMULADO
    soma = 1925UL * BAT_AMOSTRAS;                    // sem placa: finge 3,85 V na célula
#else
    for (int i = 0; i < BAT_AMOSTRAS; i++) soma += analogReadMilliVolts(PINO_VBAT);  // já calibrado pelo eFuse
#endif
    int32_t mv = (int32_t)(soma / BAT_AMOSTRAS) * BAT_DIVISOR + BAT_OFFSET_MV;
    if (mv < 0) mv = 0;
    g.bat.mv = (uint16_t)mv;
    g.bat.carregando = (digitalRead(PINO_STAT) == LOW);
    g.bat.soc = bateria_soc_de_mv(g.bat.mv);        // durante a carga fica otimista: por isso a marca
    g.bat.valida = true;
}

void tarefa_bateria(void *arg)
{
    vTaskDelay(pdMS_TO_TICKS(300));                  // > 250 ms: o capacitor de 100 nF assenta (5 τ)
    le_bateria();                                    // primeira leitura logo na partida
    for (;;) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);     // dorme até o timer de 10 s acordar (0 % de CPU)
        le_bateria();
    }
}
