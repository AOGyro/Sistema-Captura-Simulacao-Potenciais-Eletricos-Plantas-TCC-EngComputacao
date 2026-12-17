// =============================================================================
// bateria.h — estado de carga (SOC) da célula Li-ion, lido a cada 10 s.
//
// Para gastar quase nada de CPU: um timer do sistema (esp_timer) "acorda" a
// tarefa da bateria a cada 10 s; no resto do tempo ela fica bloqueada, sem
// rodar nenhuma instrução.
// =============================================================================
#pragma once
#include <stdint.h>

void    bateria_inicia();                 // configura o pino, cria o timer de 10 s
void    tarefa_bateria(void *arg);        // a tarefa do FreeRTOS
uint8_t bateria_soc_de_mv(uint16_t mv);   // tabela tensão em repouso → SOC (%)
