// =============================================================================
// config.h — TODAS as escolhas do firmware do nó PMI num lugar só.
//
// Regra: cada número tem ao lado de onde ele veio.
//   [ESQ]  esquemático hierárquico (Kicad_Project/hierarquico/folhas.py)
//   [DS]   datasheet do fabricante
//   [BENCH] resultado do benchmark (07_Firmware/resultados/)
//   [HIP]  hipótese de projeto, declarada como tal
// =============================================================================
#pragma once                                   // evita incluir este arquivo duas vezes

// -----------------------------------------------------------------------------
// 1. MODOS DE COMPILAÇÃO (mude 0/1 e grave de novo)
// -----------------------------------------------------------------------------
#ifndef MODO_SIMULADO
#define MODO_SIMULADO   0     // 1 = não usa o ADS122C04; gera um sinal de planta falso (teste sem placa / emulador)
#endif
#ifndef MODO_ESTRESSE
#define MODO_ESTRESSE   0     // 1 = acelera o sinal falso e liga tudo ao mesmo tempo, para medir a folga de CPU
#endif
#ifndef USAR_WIFI
#define USAR_WIFI       1     // 1 = liga o ponto de acesso Wi-Fi e o mini servidor (use só na bancada: 350 mA de pico)
#endif
#ifndef USAR_LORA
#define USAR_LORA       1     // 1 = envia pelo rádio LoRa
#endif
#ifndef ACELERACAO
#define ACELERACAO      50    // no MODO_ESTRESSE: o sinal falso sai 50× mais rápido (20 SPS → 1000 SPS)
#endif

// -----------------------------------------------------------------------------
// 2. PINOS DO ESP32-C3 [ESQ, folha mcu_radio]
// -----------------------------------------------------------------------------
#define PINO_SDA        8     // I²C dados (vai ao ISO1540 → ADS122C04)
#define PINO_SCL        2     // I²C relógio (pino de strapping: o pull-up o mantém alto na partida)
#define PINO_LORA_NSS   4     // SPI: seleção do rádio
#define PINO_LORA_MISO  5     // SPI: dados rádio → ESP32
#define PINO_LORA_SCK   6     // SPI: relógio
#define PINO_LORA_MOSI  7     // SPI: dados ESP32 → rádio
#define PINO_LORA_RST   1     // reinício do rádio
#define PINO_LORA_DIO0  0     // interrupção "pacote enviado" do rádio
#define PINO_VBAT       3     // ADC1_CH3: bateria pelo divisor 1 MΩ / 1 MΩ (R606/R607) + 100 nF (C603)
#define PINO_STAT       10    // STAT do MCP73871: nível BAIXO = carregando (pull-up de 100 kΩ)

// -----------------------------------------------------------------------------
// 3. CONVERSOR ADS122C04 (bloco S4) [DS SBAS751B]
// -----------------------------------------------------------------------------
#define ADS_ENDERECO    0x40  // A0 = A1 = GNDA [ESQ]
#define I2C_HZ          100000 // 100 kHz: folga grande para o ISO1540 e os pull-ups de 2,2 k / 4,7 k
#define ADS_PGA_BITS    0x02  // GAIN[2:0] = 010 → PGA = 4 (escolha da thread de simulação, S4_S5 Parte C)
#define ADS_FS_SPS      20    // 20 SPS: rejeita 50 e 60 Hz ao mesmo tempo, banda de 13,1 Hz [DS Tab. 12]
#define ADS_T_CONV_US   49990 // µs entre conversões a 20 SPS (51.192 ciclos de 1,024 MHz) [DS Tab. 12]
#define POLL_MS         25    // pergunta ao ADC a cada 25 ms (2× mais rápido que ele converte)

// Conversão de código para tensão na planta (RTI = referida à entrada):
//   fundo de escala = ±2,048 V / 4 = ±0,512 V → LSB = 1,024 V / 2^24 = 61,035 nV no ADC
//   ÷ ganho do INA333 (11,02)  → 5,539 nV por código na planta
#define NV_POR_CODIGO_X1000  5539   // 5,539 nV × 1000 (conta inteira: nV = código × 5539 / 1000)

// -----------------------------------------------------------------------------
// 4. FILTROS DIGITAIS (padrão escolhido pelo benchmark) [BENCH qualidade_cadeias.txt]
// -----------------------------------------------------------------------------
#define FILTRO_HAMPEL_N     5       // janela do Hampel: 5 amostras (7 não melhorou nada e atrasa mais)
#define FILTRO_PB_HZ        2.0f    // passa-baixa Butterworth 2ª ordem: ruído 0,91 → 0,44 µVrms, AP intacto
#define FILTRO_PA_HZ        0.0f    // passa-alta DESLIGADO no nó: em 0,0005 Hz ele já deforma o VP (erro de 983 µV)
#define LORA_DECIMA         4       // rádio leva 1 de cada 4 amostras: 20 → 5 SPS (a banda útil vai até 2 Hz)

// -----------------------------------------------------------------------------
// 5. RÁDIO LoRa [HIP: faixa de 915 MHz liberada no Brasil]
// -----------------------------------------------------------------------------
#define LORA_FREQ_HZ    915E6       // Hz
#define LORA_SF         7           // fator de espalhamento: 7 = mais rápido, menos alcance
#define LORA_BW_HZ      125E3       // largura de banda
#define LORA_POTENCIA   14          // dBm
#define LORA_AMOSTRAS   50          // amostras por pacote: 50 a 5 SPS = um pacote a cada 10 s
#define ID_NO           1           // número deste nó (mude se tiver mais de um)

// -----------------------------------------------------------------------------
// 6. WI-FI E MINI SERVIDOR
// -----------------------------------------------------------------------------
#define WIFI_SSID       "PMI-no"    // nome da rede que o nó cria
#define WIFI_SENHA      "planta123" // senha (mínimo 8 caracteres)
#define WEB_PONTOS      200         // o gráfico da página mostra as últimas 200 amostras (10 s)

// -----------------------------------------------------------------------------
// 7. BATERIA (SOC) [nota da thread KiCad]
// -----------------------------------------------------------------------------
#define BAT_PERIODO_S   10          // lê a bateria a cada 10 s (por timer, sem ficar consultando)
#define BAT_AMOSTRAS    16          // média de 16 leituras do ADC interno
#define BAT_DIVISOR     2           // VBAT = 2 × tensão no pino (1 MΩ / 1 MΩ)
#define BAT_OFFSET_MV   0           // ajuste de calibração: VBAT_multímetro − VBAT_lido (faça uma vez)

// -----------------------------------------------------------------------------
// 8. SISTEMA OPERACIONAL: prioridades, pilhas, filas, watchdog
//    (o ESP32-C3 tem UM núcleo: quem tem prioridade maior interrompe quem tem menor)
//    Referência: Wi-Fi = 23, esp_timer = 22, pilha TCP/IP (lwIP) = 18.
// -----------------------------------------------------------------------------
#define PRIO_ADC        12          // a mais alta das nossas: não pode perder amostra
#define PRIO_ENVIO      8           // USB e LoRa
#define PRIO_WEB        5           // mini servidor: só responde quando sobra tempo
#define PRIO_BATERIA    3           // 1 vez a cada 10 s
#define PRIO_SUPERVISOR 2           // saúde do sistema, comandos pela USB, watchdog
#define PILHA_ADC       3072        // bytes de pilha de cada tarefa (medido: ver "pilha livre" no #STAT)
#define PILHA_ENVIO     4096
#define PILHA_BATERIA   2560
#define PILHA_SUPERV    4096
#define FILA_AMOSTRAS   32          // 32 amostras = 1,6 s de folga se o envio travar
#define WDT_TIMEOUT_MS  5000        // watchdog: se uma tarefa vigiada sumir por 5 s, reinicia o chip
