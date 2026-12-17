// =============================================================================
// ads122c04.h — conversa com o ADS122C04 (bloco S4) pelo I²C, através do ISO1540.
// Referência: datasheet TI SBAS751B (out/2018), seções 8.5 e 8.6.
// =============================================================================
#pragma once
#include <stdint.h>

// Resultado de uma tentativa de leitura
enum AdsLeitura {
    ADS_NOVA      = 1,    // chegou uma conversão nova
    ADS_REPETIDA  = 0,    // o contador não mudou: ainda não há conversão nova
    ADS_ERRO_CRC  = -1,   // os bytes chegaram estragados (conferido pelo CRC-16)
    ADS_ERRO_I2C  = -2,   // o chip não respondeu
};

bool ads_inicia();                                        // reinicia e configura (20 SPS, PGA 4, contador, CRC)
int  ads_le(int32_t *codigo, uint8_t *contador);          // lê a última conversão (comando RDATA)
bool ads_mede_offset(int32_t *offset, int n_medias);      // curto interno: mede o offset do próprio ADC
uint16_t ads_crc16(const uint8_t *dados, int n);          // CRC-16-CCITT do datasheet (início 0xFFFF)
