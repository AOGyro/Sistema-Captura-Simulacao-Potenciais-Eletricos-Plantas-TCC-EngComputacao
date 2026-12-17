// =============================================================================
// estado.h — os dados que as tarefas compartilham.
//
// Regra do projeto para não travar num núcleo só:
//   * amostra nova vai da tarefa do ADC para a de envio por uma FILA (cópia por valor);
//   * o servidor web NÃO usa fila: ele lê uma "foto" das últimas amostras,
//     protegida por uma seção crítica curtíssima (cópia de poucos números);
//   * contadores são escritos por uma só tarefa e lidos pelas outras.
// =============================================================================
#pragma once

#include <Arduino.h>
#include "freertos/FreeRTOS.h"                // sistema operacional de tempo real
#include "freertos/queue.h"                   // filas
#include "filtros_pmi.h"
#include "config.h"

// Marcas (bits) de cada amostra
#define MARCA_PERDEU     0x01   // o contador do ADC pulou: faltou pelo menos 1 amostra antes desta
#define MARCA_SATURADO   0x02   // código perto do fundo de escala (entrada fora da faixa)
#define MARCA_SIMULADO   0x04   // amostra gerada pelo sinal falso (MODO_SIMULADO)

// Uma amostra, do jeito que anda pela fila (16 bytes)
struct Amostra {
    uint32_t n;          // número da amostra desde que ligou
    uint32_t t_ms;       // instante da leitura (ms desde que ligou)
    int32_t  cru;        // código do ADC já sem o offset do próprio ADC
    int32_t  filtrado;   // código depois dos filtros (mesma escala)
};

// Contadores de saúde (cada um é escrito por UMA tarefa só)
struct Contadores {
    volatile uint32_t amostras;        // amostras novas recebidas do ADC
    volatile uint32_t perdidas;        // amostras que o ADC fez e nós não lemos a tempo
    volatile uint32_t erros_crc;       // leituras com CRC errado (ruído no I²C / isolador)
    volatile uint32_t erros_i2c;       // o ADC não respondeu
    volatile uint32_t reinicios_adc;   // quantas vezes o supervisor reiniciou o ADC
    volatile uint32_t fila_cheia;      // amostras descartadas porque a fila estava cheia
    volatile uint32_t fila_max;        // maior ocupação da fila já vista
    volatile uint32_t impulsos;        // amostras trocadas pelo filtro de Hampel
    volatile uint32_t lora_pacotes;    // pacotes enviados pelo rádio
    volatile uint32_t lora_descartes;  // pacotes jogados fora (rádio ocupado demais)
    volatile uint32_t ciclos_filtro_max;   // pior caso de ciclos de CPU gastos nos filtros
    volatile uint32_t ciclos_filtro_soma;  // soma, para a média
};

// Bateria
struct Bateria {
    volatile uint16_t mv;          // tensão da bateria (mV)
    volatile uint8_t  soc;         // estado de carga estimado (0–100 %)
    volatile bool     carregando;  // STAT baixo: o carregador está carregando
    volatile bool     valida;      // já houve pelo menos uma leitura
};

// Tudo junto num só objeto global
struct Estado {
    Contadores  c;
    Bateria     bat;
    QueueHandle_t fila;                     // ADC → envio
    // configuração dos filtros pedida pela USB ou pela página; o ADC aplica na hora certa
    filtros_config_t cfg_pedida;
    volatile uint32_t cfg_versao;
    // "foto" para o servidor web: anel com as últimas amostras filtradas
    int32_t   web_buf[WEB_PONTOS];
    volatile uint32_t web_n;               // total de amostras já colocadas no anel
    portMUX_TYPE trava_web;                 // trava da seção crítica do anel
    volatile uint32_t ultima_amostra_ms;    // quando chegou a última amostra (para o supervisor)
    volatile bool pedir_reinicio_adc;       // o supervisor pede, a tarefa do ADC executa
    volatile bool csv_ligado;               // imprimir cada amostra na USB
    volatile bool radio_ok;                 // o rádio respondeu na partida
    volatile bool radio_ocupado;            // há um pacote no ar
    volatile uint8_t marcas_pendentes;      // marcas acumuladas até o próximo pacote LoRa
    int32_t   offset_adc;                   // offset do próprio ADC, medido na partida
    TaskHandle_t t_adc, t_envio, t_bateria, t_superv;
};

extern Estado g;                            // definido em pmi_no.ino
