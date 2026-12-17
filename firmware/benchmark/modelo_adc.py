# -*- coding: utf-8 -*-
"""
modelo_adc.py — modelo do conversor ADS122C04 (bloco S4) a 20 SPS, modo normal.

POR QUE ESTE ARQUIVO EXISTE
  O firmware recebe números do ADS122C04, não tensões. Para testar os filtros
  do firmware com os sinais simulados, é preciso primeiro "passar" esses sinais
  por um modelo do conversor: o filtro digital interno dele, a taxa de 20 SPS,
  o erro do relógio interno, o ruído e o degrau de quantização (LSB).

DE ONDE VÊM OS NÚMEROS (datasheet TI SBAS751B, rev. out/2018)
  [T12]  Tabela 12, p. 28: a 20 SPS no modo normal, banda de -3 dB = 13,1 Hz e
         conversão em 51.192 ciclos de 1,024 MHz = 49,99 ms. O filtro é um FIR
         próprio da TI (não é SINC3) que rejeita 50 e 60 Hz ao mesmo tempo.
  [EC]   Características elétricas, p. 6: NMRR (rejeição de 50/60 Hz) mínima
         de 80 dB e típica de 88 dB em 60 Hz ± 1 Hz a 20 SPS; relógio interno
         com ±2 % de erro.
  [T1]   Tabela 1: ruído de 1,25 µVrms na entrada do ADC com PGA = 4, 20 SPS.

O MODELO [HIP]
  Os coeficientes do filtro da TI não são publicados. O modelo usa três médias
  móveis em cascata, de 1/50 s, 1/60 s e 1/60 s (53 ms no total). Cada média
  móvel tem zeros exatos nos múltiplos da sua frequência, então a cascata zera
  50 Hz e tem zero DUPLO em 60 Hz e em todos os harmônicos. Conferência com o
  datasheet (rode este arquivo):
      banda de -3 dB : 14,7 Hz no modelo × 13,1 Hz no datasheet (modelo 12 % mais largo)
      60 Hz ± 1 Hz   : -87 dB no modelo × 80 mín. / 88 típ. no datasheet
      50 Hz ± 1 Hz   : -61 dB no modelo × 78 mín. no datasheet (pior, sem efeito no Brasil)
  Para os eventos da planta (energia abaixo de 1 Hz) a diferença de banda não
  pesa: nos dois casos o ganho abaixo de 1 Hz é 1,000.

Uso:  python modelo_adc.py        (imprime a resposta do modelo e confere os números)
"""

import sys                             # para a saída em UTF-8 no terminal do Windows
import numpy as np                     # contas com vetores

# ---------------------------------------------------------------------------
# 1. Constantes do conversor e da cadeia (as mesmas de 03_Simulacao/blocos/comum/parametros.py)
# ---------------------------------------------------------------------------
F_CLK = 1.024e6                        # Hz  relógio interno no modo normal [T12, nota 2]
CICLOS_20SPS = 51192                   # ciclos de relógio por conversão a 20 SPS [T12]
T_CONV = CICLOS_20SPS / F_CLK          # s   = 49,99 ms entre duas amostras [CALC]
FS_NOMINAL = 1.0 / T_CONV              # SPS = 20,004 amostras por segundo [CALC]
BANDA_3DB_DATASHEET = 13.1             # Hz  [T12]

VREF = 2.048                           # V   referência interna [DS]
PGA = 4                                # ganho do PGA escolhido pela thread de simulação (Parte C do S4_S5)
G_INA = 11.02                          # ganho do INA333 (1 + 100k/9,98k) [monografia 3.4.2]
FUNDO_ESCALA = VREF / PGA              # V   = ±0,512 V na entrada do ADC [CALC]
LSB_ADC = 2 * FUNDO_ESCALA / 2**24     # V   = 61,04 nV por código na entrada do ADC [CALC]
LSB_RTI = LSB_ADC / G_INA              # V   = 5,539 nV por código referido à planta [CALC]
RUIDO_ADC_RTI = 1.25e-6 / G_INA        # Vrms = 113 nV referido à planta [T1, CALC]
CODIGO_MAX = 2**23 - 1                 # maior código positivo (24 bits em complemento de 2)

# Frequência da simulação "contínua" (antes do conversor). Com 12.000 Hz,
# 1/50 s = 240 pontos e 1/60 s = 200 pontos (médias móveis de tamanho inteiro)
# e cabem a rede de 60 Hz e seus harmônicos até 6 kHz.
FS_SIM = 12000.0                       # Hz


# ---------------------------------------------------------------------------
# 2. O filtro que substitui o filtro interno do ADS122C04
# ---------------------------------------------------------------------------
def projeta_fir_adc(fs=FS_SIM, freqs=(50.0, 60.0, 60.0)):
    """Três médias móveis em cascata = convolução de três retângulos."""
    h = np.array([1.0])
    for f in freqs:
        n = int(round(fs / f))                 # 240 pontos (50 Hz) ou 200 pontos (60 Hz)
        h = np.convolve(h, np.ones(n) / n)     # cada média móvel tem soma 1
    return h


H_ADC = projeta_fir_adc()                        # calculado uma vez, ao importar
ATRASO_ADC = (len(H_ADC) - 1) / 2 / FS_SIM      # s  o filtro é simétrico: atrasa meia janela (26,6 ms)


def resposta_db(h, f, fs=FS_SIM):
    """|H(f)| em dB de um FIR h amostrado a fs."""
    n = np.arange(len(h))
    H = np.array([np.sum(h * np.exp(-2j * np.pi * fi * n / fs)) for fi in np.atleast_1d(f)])
    return 20 * np.log10(np.maximum(np.abs(H), 1e-12))


# ---------------------------------------------------------------------------
# 3. O conversor completo: relógio + filtro interno + decimação + ruído + LSB
# ---------------------------------------------------------------------------
def converte(v_rti, erro_relogio=0.0, com_ruido=True, semente=1, fs=FS_SIM):
    """Recebe a tensão da planta REFERIDA À ENTRADA (v_rti, volts, amostrada a FS_SIM)
    e devolve (t_amostras, codigos) como o ESP32 receberia pelo I²C.
      erro_relogio: -0,02 a +0,02 (±2 % do datasheet). Positivo = relógio rápido.
    Como o relógio errado muda TUDO no conversor (o filtro e a taxa), o sinal é
    reamostrado na "escala de tempo do ADC": com relógio 2 % rápido, os zeros do
    filtro que eram 60 Hz caem em 61,2 Hz reais, e a rede de 60 Hz escapa um pouco."""
    rng = np.random.default_rng(semente)
    v_adc = np.asarray(v_rti) * G_INA                  # o INA333 multiplica por 11,02
    if erro_relogio != 0.0:
        t = np.arange(len(v_adc)) / fs                 # tempo real
        t_adc = np.arange(0, t[-1], 1 / (fs * (1 + erro_relogio)))  # instantes do relógio do ADC
        v_adc = np.interp(t_adc, t, v_adc)
    filtrado = np.convolve(v_adc, H_ADC, mode="full")[: len(v_adc)]   # filtro interno (causal)
    passo = T_CONV * fs                                # 599,9 pontos por conversão
    idx = np.round(np.arange(len(H_ADC), len(v_adc) - 1, passo)).astype(int)
    t_amostras = idx / (fs * (1 + erro_relogio))       # volta para o tempo real
    v = filtrado[idx]
    if com_ruido:                                      # ruído do próprio ADC (já na banda de 20 SPS)
        v = v + rng.normal(0.0, RUIDO_ADC_RTI * G_INA, len(v))
    cod = np.round(v / LSB_ADC).astype(np.int64)       # quantização: o LSB
    cod = np.clip(cod, -CODIGO_MAX - 1, CODIGO_MAX)    # saturação nos extremos
    return t_amostras, cod


def codigo_para_rti(cod):
    """Converte código do ADC em volts referidos à planta."""
    return np.asarray(cod, dtype=float) * LSB_RTI


if __name__ == "__main__":
    from scipy.optimize import brentq
    sys.stdout.reconfigure(encoding="utf-8")   # o terminal do Windows usa cp1252 por padrão
    print("Modelo do filtro interno do ADS122C04 a 20 SPS (três médias móveis: 1/50, 1/60, 1/60 s)")
    print(f"  comprimento: {len(H_ADC)} pontos = {len(H_ADC) / FS_SIM * 1000:.1f} ms")
    for f in (0.5, 1, 5, 10, 20):
        print(f"  {f:6.1f} Hz : {resposta_db(H_ADC, f)[0]:8.2f} dB")
    f3 = brentq(lambda f: resposta_db(H_ADC, f)[0] + 3.0103, 1, 40)
    print(f"  banda de -3 dB: {f3:.2f} Hz   (datasheet: {BANDA_3DB_DATASHEET} Hz)")
    for base, mn in ((50, 78), (60, 80)):
        pior = resposta_db(H_ADC, np.linspace(base - 1, base + 1, 201)).max()
        print(f"  pior caso {base}±1 Hz: {pior:6.1f} dB   (datasheet: mín. {mn} dB, típ. 88 dB)")
    for h in (120, 180, 300):
        print(f"  pior caso {h}±{h // 60} Hz: {resposta_db(H_ADC, np.linspace(h - h / 60, h + h / 60, 81)).max():6.1f} dB")
    print(f"  banda equivalente de ruído: {FS_SIM * np.sum(H_ADC ** 2) / 2:.2f} Hz")
    print(f"  LSB referido à planta: {LSB_RTI * 1e9:.3f} nV   ruído do ADC RTI: {RUIDO_ADC_RTI * 1e9:.0f} nVrms")
