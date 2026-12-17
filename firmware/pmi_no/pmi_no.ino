// =============================================================================
// pmi_no.ino — firmware do nó PMI (Interface Planta–Máquina), ESP32-C3.
//
// O QUE ELE FAZ
//   1. lê o ADS122C04 (bloco S4) pelo I²C, através do ISO1540 (bloco S5), 20 vezes por segundo;
//   2. filtra cada amostra em números inteiros (filtros_pmi.c): Hampel + passa-baixa 2 Hz;
//   3. manda cada amostra pela USB (texto CSV) e, a cada 10 s, um pacote pelo LoRa (5 SPS);
//   4. serve uma página local pelo Wi-Fi (só na bancada; ver USAR_WIFI em config.h);
//   5. lê a bateria (SOC) a cada 10 s, acordado por um timer;
//   6. vigia tudo com o watchdog: se uma tarefa travar por 5 s, o chip reinicia sozinho.
//
// COMO AS TAREFAS DIVIDEM O ÚNICO NÚCLEO (maior prioridade interrompe a menor)
//   Wi-Fi (23) > esp_timer (22) > TCP/IP (18) > ADC (12) > envio (8) > web (5) > bateria (3) > supervisor (2) > ocioso (0)
//
//        ADS122C04 ──I²C──▶ [tarefa ADC] ──fila de 32──▶ [tarefa envio] ──▶ USB (CSV) e LoRa
//                               │
//                               └──"foto" das 200 últimas──▶ [servidor web] ──▶ página
//        esp_timer (10 s) ──notificação──▶ [tarefa bateria]
//        [supervisor] ── watchdog, saúde, uso de CPU, comandos pela USB
//
// COMPILAR E GRAVAR: ver 07_Firmware/LEIA-ME.md
// =============================================================================
#include <Arduino.h>
#include "esp_task_wdt.h"                 // watchdog de tarefas
#include "esp_cpu.h"                      // contador de ciclos da CPU
#include "config.h"
#include "estado.h"
#include "filtros_pmi.h"
#include "ads122c04.h"
#include "sinal_simulado.h"
#include "radio_lora.h"
#include "bateria.h"
#include "servidor_web.h"

Estado  g;                                // o estado compartilhado (ver estado.h)
uint8_t cpu_uso_pct = 0;                  // % de CPU ocupada (medido pelo supervisor)

// -----------------------------------------------------------------------------
// TAREFA 1 — ADC: lê, confere, filtra e entrega. A mais importante.
// -----------------------------------------------------------------------------
static void tarefa_adc(void *arg)
{
    esp_task_wdt_add(NULL);                                 // esta tarefa é vigiada pelo watchdog
    cadeia_t cad;                                           // estado dos filtros
    uint32_t versao = g.cfg_versao;
    cadeia_inicia(&cad, &g.cfg_pedida, ADS_FS_SPS);
    uint32_t n = 0;                                         // número da amostra
    uint8_t cont_ant = 0;                                   // contador do ADC da leitura anterior
    bool tem_ant = false;
#if MODO_SIMULADO
    // sinal falso: 20 SPS × ACELERACAO. O relógio do sistema bate a cada 1 ms, então acima
    // de 1000 SPS a tarefa gera um "lote" de várias amostras por batida.
    const int sps = ADS_FS_SPS * (MODO_ESTRESSE ? ACELERACAO : 1);
    const TickType_t periodo = sps >= 1000 ? 1 : pdMS_TO_TICKS(1000 / sps);
    const int lote = sps >= 1000 ? sps / 1000 : 1;
#else
    const TickType_t periodo = pdMS_TO_TICKS(POLL_MS);      // pergunta ao ADC a cada 25 ms
    const int lote = 1;
#endif
    TickType_t proximo = xTaskGetTickCount();
    for (;;) {
        vTaskDelayUntil(&proximo, periodo > 0 ? periodo : 1); // dorme até a hora certa (sem girar em falso)
        esp_task_wdt_reset();                               // "estou viva" para o watchdog

        if (g.pedir_reinicio_adc) {                         // o supervisor viu o ADC mudo
            g.pedir_reinicio_adc = false;
#if !MODO_SIMULADO
            ads_inicia();
#endif
            g.c.reinicios_adc++;
            tem_ant = false;
        }
        if (versao != g.cfg_versao) {                       // alguém mudou os filtros (USB ou página)
            versao = g.cfg_versao;
            cadeia_inicia(&cad, &g.cfg_pedida, ADS_FS_SPS); // aplica entre duas amostras: sem mistura
        }

        for (int k = 0; k < lote; k++) {                    // (lote = 1, exceto no estresse acima de 1000 SPS)
        int32_t cru;
#if MODO_SIMULADO
        cru = simulado_proxima();
#else
        uint8_t cont;
        int r = ads_le(&cru, &cont);
        if (r == ADS_REPETIDA) continue;                    // ainda não há conversão nova
        if (r == ADS_ERRO_CRC) { g.c.erros_crc++; continue; }
        if (r == ADS_ERRO_I2C) { g.c.erros_i2c++; continue; }
        if (tem_ant && (uint8_t)(cont - cont_ant) > 1) {    // o contador pulou: perdemos conversões
            g.c.perdidas += (uint8_t)(cont - cont_ant) - 1;
            g.marcas_pendentes |= 0x02;
        }
        cont_ant = cont;
        tem_ant = true;
        cru -= g.offset_adc;                                // tira o offset do próprio ADC
#endif
        if (cru > 8300000 || cru < -8300000) g.marcas_pendentes |= 0x04;  // perto de ±2^23: saturou

        uint32_t c0 = esp_cpu_get_cycle_count();            // mede o custo dos filtros
        int32_t filt;
        int saiu = cadeia_passo(&cad, cru, &filt);
        uint32_t ciclos = esp_cpu_get_cycle_count() - c0;
        if (ciclos > g.c.ciclos_filtro_max) g.c.ciclos_filtro_max = ciclos;
        g.c.ciclos_filtro_soma += ciclos;
        g.c.impulsos = cad.h.trocas;
        if (!saiu) continue;                                // (com decimação no filtro)

        Amostra a = {n++, millis(), cru, filt};
        g.c.amostras++;
        g.ultima_amostra_ms = a.t_ms;
        if (xQueueSend(g.fila, &a, 0) != pdTRUE)            // 0 = não espera: se a fila encheu, conta e segue
            g.c.fila_cheia++;
        uint32_t ocup = uxQueueMessagesWaiting(g.fila);
        if (ocup > g.c.fila_max) g.c.fila_max = ocup;

        portENTER_CRITICAL(&g.trava_web);                   // "foto" para a página (2 linhas, µs)
        g.web_buf[g.web_n % WEB_PONTOS] = filt;
        g.web_n++;
        portEXIT_CRITICAL(&g.trava_web);
        }                                                   // fim do lote
    }
}

// -----------------------------------------------------------------------------
// TAREFA 2 — ENVIO: USB (cada amostra) e LoRa (pacote a cada 50 amostras a 5 SPS)
// -----------------------------------------------------------------------------
// Escreve um inteiro em texto sem printf (printf custa ~40 % a mais; ver bench_cpu)
static char *poe_int(char *p, int64_t v)
{
    char tmp[21]; int k = 0;
    uint64_t u = v < 0 ? (uint64_t)(-v) : (uint64_t)v;
    do { tmp[k++] = (char)('0' + u % 10); u /= 10; } while (u);
    if (v < 0) *p++ = '-';
    while (k) *p++ = tmp[--k];
    return p;
}

static void tarefa_envio(void *arg)
{
    esp_task_wdt_add(NULL);
    static int32_t lote[LORA_AMOSTRAS];                     // amostras do próximo pacote LoRa
    static uint8_t pacote[20 + 3 * LORA_AMOSTRAS];
    int no_lote = 0;
    uint32_t n0 = 0;
    uint16_t seq = 0;
    char linha[64];
    for (;;) {
        Amostra a;
        esp_task_wdt_reset();
        if (xQueueReceive(g.fila, &a, pdMS_TO_TICKS(1000)) != pdTRUE) continue;  // espera até 1 s

        if (g.csv_ligado) {                                 // USB: n,t_ms,cru_nV,filtrado_nV
            char *p = linha;
            p = poe_int(p, a.n);   *p++ = ',';
            p = poe_int(p, a.t_ms); *p++ = ',';
            p = poe_int(p, (int64_t)a.cru * NV_POR_CODIGO_X1000 / 1000); *p++ = ',';
            p = poe_int(p, (int64_t)a.filtrado * NV_POR_CODIGO_X1000 / 1000); *p++ = '\n';
            Serial.write((const uint8_t *)linha, p - linha); // uma chamada só: a linha não se mistura
        }

#if USAR_LORA
        if (a.n % LORA_DECIMA) continue;                    // rádio: 1 de cada 4 (5 SPS)
        if (no_lote == 0) n0 = a.n;
        lote[no_lote++] = a.filtrado;
        if (no_lote == LORA_AMOSTRAS) {
            if (g.radio_ok) {
                uint8_t marcas = g.marcas_pendentes | (g.bat.carregando ? 0x01 : 0);
                size_t tam = radio_monta_pacote(pacote, seq, n0, lote, no_lote, ADS_FS_SPS / LORA_DECIMA,
                                                g.bat.soc, marcas, g.bat.mv);
                if (radio_envia(pacote, tam)) { seq++; g.c.lora_pacotes++; g.marcas_pendentes = 0; }
                else g.c.lora_descartes++;                  // rádio ainda ocupado: perde este pacote
            }
            no_lote = 0;
        }
#endif
    }
}

// -----------------------------------------------------------------------------
// TAREFA 5 — SUPERVISOR: watchdog, saúde, uso de CPU, comandos pela USB
// -----------------------------------------------------------------------------
static void imprime_estado(bool detalhe)
{
    static uint32_t tempo_ant[24];                         // tempo acumulado de cada tarefa na última volta
    static TaskStatus_t st[24];
    static uint32_t total_ant = 0;
    uint32_t total;
    UBaseType_t nt = uxTaskGetSystemState(st, 24, &total); // tempo de CPU de cada tarefa (µs)
    uint32_t dt = total - total_ant;
    total_ant = total;
    uint32_t ocioso = 0;
    char txt[400];
    int p = 0;
    for (UBaseType_t i = 0; i < nt; i++) {
        uint32_t id = st[i].xTaskNumber % 24;
        uint32_t d = st[i].ulRunTimeCounter - tempo_ant[id];
        tempo_ant[id] = st[i].ulRunTimeCounter;
        if (strncmp(st[i].pcTaskName, "IDLE", 4) == 0) ocioso = d;
        if (detalhe && dt && d * 1000ULL / dt >= 1 && p < (int)sizeof txt - 40)   // só quem usa >= 0,1 %
            p += snprintf(txt + p, sizeof txt - p, " %s=%.1f%%", st[i].pcTaskName, d * 100.0 / dt);
    }
    if (dt) cpu_uso_pct = (uint8_t)(100 - (uint64_t)ocioso * 100 / dt);
    uint32_t am = g.c.amostras ? g.c.amostras : 1;
    Serial.printf("#STAT t=%lus amostras=%lu perdidas=%lu crc=%lu i2c=%lu fila_max=%lu fila_cheia=%lu "
                  "impulsos=%lu lora=%lu/%lu cpu=%u%% filtro_ciclos_med=%lu max=%lu bat=%umV soc=%u%%%s heap=%lu\n",
                  (unsigned long)(millis() / 1000), (unsigned long)g.c.amostras, (unsigned long)g.c.perdidas,
                  (unsigned long)g.c.erros_crc, (unsigned long)g.c.erros_i2c, (unsigned long)g.c.fila_max,
                  (unsigned long)g.c.fila_cheia, (unsigned long)g.c.impulsos, (unsigned long)g.c.lora_pacotes,
                  (unsigned long)g.c.lora_descartes, cpu_uso_pct,
                  (unsigned long)(g.c.ciclos_filtro_soma / am), (unsigned long)g.c.ciclos_filtro_max,
                  g.bat.mv, g.bat.soc, g.bat.carregando ? " (carregando)" : "", (unsigned long)ESP.getFreeHeap());
    if (detalhe) {
        Serial.printf("#CPU%s\n", txt);
        Serial.printf("#PILHA_LIVRE adc=%u envio=%u bateria=%u supervisor=%u (bytes)\n",
                      (unsigned)uxTaskGetStackHighWaterMark(g.t_adc), (unsigned)uxTaskGetStackHighWaterMark(g.t_envio),
                      (unsigned)uxTaskGetStackHighWaterMark(g.t_bateria), (unsigned)uxTaskGetStackHighWaterMark(NULL));
    }
}

static void comando(char *c)                               // comandos de texto pela USB
{
    filtros_config_t f = g.cfg_pedida;
    if (!strncmp(c, "PB ", 3))           { f.fc_pb = atof(c + 3); }
    else if (!strncmp(c, "HAMPEL ", 7))  { int h = atoi(c + 7); f.hampel_n = (h == 5 || h == 7) ? h : 0; }
    else if (!strncmp(c, "METODO ", 7))  { int s = atoi(c + 7); if (s >= 0 && s <= SUAVE_FIR21) f.suave = s; }
    else if (!strncmp(c, "CSV ", 4))     { g.csv_ligado = atoi(c + 4) != 0; return; }
    else if (!strcmp(c, "STAT"))         { imprime_estado(true); return; }
    else if (!strcmp(c, "REINICIA"))     { esp_restart(); }
    else { Serial.println("#comandos: PB <Hz> | HAMPEL <0/5/7> | METODO <0-5> | CSV <0/1> | STAT | REINICIA"); return; }
    g.cfg_pedida = f;
    g.cfg_versao++;
    Serial.printf("#ok hampel=%u pb=%.2f metodo=%u\n", f.hampel_n, (double)f.fc_pb, f.suave);
}

static void tarefa_supervisor(void *arg)
{
    esp_task_wdt_add(NULL);
    char cmd[48];
    int nc = 0;
    uint32_t volta = 0;
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(100));                     // 10 voltas por segundo
        esp_task_wdt_reset();
        while (Serial.available()) {                        // lê comandos sem bloquear
            char ch = Serial.read();
            if (ch == '\n' || ch == '\r') { if (nc) { cmd[nc] = 0; comando(cmd); nc = 0; } }
            else if (nc < (int)sizeof cmd - 1) cmd[nc++] = ch;
        }
        if (++volta % 10) continue;                         // o resto, 1 vez por segundo
        uint32_t mudo = millis() - g.ultima_amostra_ms;
        if (mudo > 3000) g.pedir_reinicio_adc = true;       // 3 s sem amostra: reinicia o ADC
        if (mudo > 60000) esp_restart();                    // 1 min sem amostra: reinicia o chip todo
        if (volta % (MODO_ESTRESSE ? 50 : 100) == 0) imprime_estado(MODO_ESTRESSE);  // a cada 5 s (estresse) ou 10 s
    }
}

// -----------------------------------------------------------------------------
// Só no MODO_ESTRESSE: finge 10 pedidos por segundo à página (monta o JSON de 200 pontos)
// -----------------------------------------------------------------------------
#if MODO_ESTRESSE
static void tarefa_carga_web(void *arg)
{
    static char b[WEB_PONTOS * 13 + 128];
    uint32_t pedidos = 0;
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(100));
        web_monta_dados(b, sizeof b);
        pedidos++;
    }
}
#endif

// -----------------------------------------------------------------------------
// PARTIDA
// -----------------------------------------------------------------------------
void setup()
{
    Serial.begin(115200);
#if ARDUINO_USB_CDC_ON_BOOT
    Serial.setTxTimeoutMs(0);                               // USB sem computador: não trava esperando
#endif
    delay(500);
    Serial.println("\n#PMI no: firmware de aquisicao (07_Firmware/pmi_no)");

    // estado inicial
    g.trava_web = portMUX_INITIALIZER_UNLOCKED;
    g.cfg_pedida = {FILTRO_HAMPEL_N, FILTRO_PB_HZ, FILTRO_PA_HZ, 1, SUAVE_BW2};
    g.csv_ligado = true;
    g.fila = xQueueCreate(FILA_AMOSTRAS, sizeof(Amostra));  // 32 × 16 bytes = 512 bytes

    // watchdog: 5 s; também vigia a tarefa ociosa (se ela não roda, alguém está monopolizando a CPU)
    esp_task_wdt_config_t wdt = {};
    wdt.timeout_ms = WDT_TIMEOUT_MS;
    wdt.idle_core_mask = 1;                                 // núcleo 0 (o único)
    wdt.trigger_panic = true;                               // estourou = reinicia
    esp_task_wdt_reconfigure(&wdt);

#if MODO_SIMULADO
    simulado_inicia();
    Serial.println("#MODO_SIMULADO: sinal de planta falso (sem ADS122C04)");
#else
    for (int i = 0; i < 5 && !ads_inicia(); i++) delay(200);   // até 5 tentativas
    if (ads_mede_offset(&g.offset_adc, 8))
        Serial.printf("#offset do ADC: %ld codigos (%ld nV)\n", (long)g.offset_adc,
                      (long)((int64_t)g.offset_adc * NV_POR_CODIGO_X1000 / 1000));
    else
        Serial.println("#ERRO: ADS122C04 nao respondeu (confira o isolador e os pull-ups)");
#endif
#if USAR_LORA
    g.radio_ok = radio_inicia();
    Serial.println(g.radio_ok ? "#LoRa ok" : "#LoRa nao respondeu (segue sem radio)");
#endif
    bateria_inicia();
    g.ultima_amostra_ms = millis();

    // tarefas: função, nome, pilha, argumento, prioridade, identificador
    xTaskCreate(tarefa_adc,        "adc",        PILHA_ADC,     NULL, PRIO_ADC,        &g.t_adc);
    xTaskCreate(tarefa_envio,      "envio",      PILHA_ENVIO,   NULL, PRIO_ENVIO,      &g.t_envio);
    xTaskCreate(tarefa_bateria,    "bateria",    PILHA_BATERIA, NULL, PRIO_BATERIA,    &g.t_bateria);
    xTaskCreate(tarefa_supervisor, "supervisor", PILHA_SUPERV,  NULL, PRIO_SUPERVISOR, &g.t_superv);
#if MODO_ESTRESSE
    xTaskCreate(tarefa_carga_web, "carga_web", 4096, NULL, PRIO_WEB, NULL);
    Serial.printf("#MODO_ESTRESSE: sinal %dx mais rapido (%d SPS), CSV de toda amostra, pagina pedida 10x/s\n",
                  ACELERACAO, ADS_FS_SPS * ACELERACAO);
#endif
#if USAR_WIFI
    Serial.println(servidor_inicia() ? "#Wi-Fi: rede " WIFI_SSID ", abra http://192.168.4.1" : "#Wi-Fi falhou");
#endif
}

void loop()
{
    vTaskDelete(NULL);                                      // o loop() do Arduino não é usado: libera a memória dele
}
