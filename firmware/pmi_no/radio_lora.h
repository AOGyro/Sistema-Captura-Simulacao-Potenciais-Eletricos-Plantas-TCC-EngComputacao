// =============================================================================
// radio_lora.h — envio pelo módulo LoRa1276-C1-915 (SX1276), bloco S6.
//
// Formato do pacote (little-endian = byte menos significativo primeiro):
//   [0]      tipo: 0xB1 = amostras como diferenças de 16 bits; 0xB2 = amostras cheias de 24 bits
//   [1]      número do nó (ID_NO)
//   [2..3]   número do pacote (conta 0, 1, 2...)
//   [4..7]   número da primeira amostra
//   [8]      quantas amostras
//   [9]      amostras por segundo no pacote (5)
//   [10]     SOC da bateria (%)
//   [11]     marcas: bit0 carregando, bit1 perdeu amostra, bit2 saturou
//   [12..13] tensão da bateria (mV)
//   [14..17] primeira amostra (código filtrado, 32 bits)
//   depois:  0xB1 → (n−1) diferenças de 16 bits;  0xB2 → (n−1) amostras de 24 bits
// Com 50 amostras: 116 bytes (0xB1), ~200 ms no ar com SF7 / 125 kHz.
// =============================================================================
#pragma once
#include <stdint.h>
#include <stddef.h>

bool   radio_inicia();                                        // liga o SPI e o rádio
bool   radio_livre();                                         // não há pacote no ar
bool   radio_envia(const uint8_t *dados, size_t n);           // começa a enviar e volta NA HORA
size_t radio_monta_pacote(uint8_t *buf, uint16_t seq, uint32_t n0, const int32_t *amostras,
                          int n, uint8_t sps, uint8_t soc, uint8_t marcas, uint16_t vbat_mv);
