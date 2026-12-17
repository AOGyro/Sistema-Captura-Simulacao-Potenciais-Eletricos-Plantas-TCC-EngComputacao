// =============================================================================
// sinal_simulado.h — gera um sinal de planta FALSO, em códigos do ADS122C04.
// Serve para testar o firmware sem a placa analógica (e no emulador):
//   offset de 10 mV do eletrodo + ruído de ~0,9 µV + um potencial de ação
//   (4,59 mV, subida 0,25 s, descida 1,2 s) a cada 30 s + um impulso a cada 7 s.
// Os números são os mesmos do benchmark (benchmark/bench_qualidade.py).
// =============================================================================
#pragma once
#include <stdint.h>

void    simulado_inicia();                 // monta a tabela do potencial de ação
int32_t simulado_proxima();                // devolve o próximo código (como se viesse do ADC)
