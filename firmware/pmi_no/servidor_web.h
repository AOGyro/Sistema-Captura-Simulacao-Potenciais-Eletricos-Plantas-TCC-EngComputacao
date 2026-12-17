// =============================================================================
// servidor_web.h — mini servidor local (ponto de acesso Wi-Fi "PMI-no").
//
// Conecte o celular/computador na rede PMI-no (senha em config.h) e abra
// http://192.168.4.1 . A página mostra o sinal filtrado ao vivo, a bateria, o
// uso de CPU e deixa trocar os filtros.
// Rotas:  /             página
//         /api/dados    últimas 200 amostras filtradas (nV na planta), JSON
//         /api/estado   contadores, bateria, CPU, filtros, JSON
//         /api/filtro?hampel=5&pb=2&suave=0   muda os filtros
// Usa o servidor HTTP do próprio ESP-IDF: ele roda numa tarefa própria, com
// prioridade baixa (PRIO_WEB), e só trabalha quando chega um pedido.
// =============================================================================
#pragma once
#include <stddef.h>
bool servidor_inicia();
int  web_monta_dados(char *buf, size_t tam);   // JSON das últimas amostras
extern char buf_web[];
