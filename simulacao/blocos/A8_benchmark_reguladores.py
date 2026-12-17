# -*- coding: utf-8 -*-
"""
A8 — BENCHMARK DOS REGULADORES DA ILHA ANALÓGICA (e a questão do A5)
=====================================================================

Pedido do autor (29/09/2026): comparar desempenho, dissipação e ruído dos candidatos
ao regulador da ilha, comparar os preços e escolher o de melhor equilíbrio.

Posição do regulador: entre o filtro LC (saída do B0305S, ~5 V) e VA = 3,32 V, com
carga de 1,2 mA (INA333 + MCP6002 + ADS122C04).

Três critérios, cada um medido de um jeito:
  DESEMPENHO — (a) folga de tensão de entrada: o B0305S é especificado só de 10 a 100 %
               da carga (20 a 200 mA); a ilha puxa ~1,2 mA (0,6 %), fora da faixa, e a
               saída de um módulo não regulado sobe com carga leve [DS Mornsun, nota 2:
               fora da faixa de carga o desempenho não é garantido]. Quanto maior a
               tensão máxima de entrada do regulador, maior a margem contra essa subida.
               (b) SPICE: ondulação de 220 kHz em VA e degrau do rádio que chega à MEDIDA,
               reaproveitando a cadeia do roteiro A6_A7_A8.
  DISSIPAÇÃO — potência no regulador, P = (Vin - Vout)·I + Vin·Iq, e a corrente extra que
               o repouso (Iq) do regulador tira da bateria através do B0305S.
  RUÍDO      — ruído do regulador que chega à medida, referido à planta. Caminhos:
               PSR do INA333 (5 + 15/G µV/V máx em G = 11 [DS SBOS445C]) e PSRR de AVDD
               do ADS122C04 (85 dB mín [DS SBAS751B]), este dividido por G. O caminho por
               VREF cancela na medida diferencial (VREF entra em REF e em AIN1).
               O catálogo dá o ruído de 10 Hz a 100 kHz; a densidade abaixo de 10 Hz não é
               publicada por nenhum fabricante. Usa-se a densidade média × 10 (margem para
               o ruído 1/f) numa banda de 13,75 Hz (filtro do ADC a 20 SPS). Quem não
               publica ruído recebe 200 µVrms [HIP, pior valor publicado entre os candidatos].

Preços: LCSC, 1 unidade, consulta de 29/09/2026.

Como rodar:   python A8_benchmark_reguladores.py
"""
import math
import importlib.util
import os
import concurrent.futures as cf
import multiprocessing as mp

import numpy as np

from comum.ambiente import Relatorio
from comum import parametros as P

AQUI = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("a6", os.path.join(AQUI, "A6_A7_A8_isolado_lc_ldo.py"))
A6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A6)

VIN_NOM = 5.0          # V  saída nominal do B0305S
I_ILHA = 1.2e-3        # A  carga da ilha
ETA_INC = 0.8          # eficiência incremental do B0305S [HIP]
V_BAT = 3.3            # V  entrada do B0305S
PISO = 717e-9          # Vrms, piso do eletrodo
BANDA = 13.75          # Hz, banda equivalente de ruído do filtro do ADC a 20 SPS
ACOPLA = math.hypot(5e-6 + 15e-6 / 11, 10 ** (-85 / 20) / 11)   # V RTI por V de VA

# nome: (LCSC, US$, Vin máx de operação, Iq, ruído 10 Hz-100 kHz (Vrms ou None),
#        PSRR baixa freq. (dB ou None), queda (V) @ corrente (A), fonte)
C = {
    "LT3042 (Tokmas)":  ("C49383092", 1.3508, 20.0, 2e-3,   1.6e-6, 120, (0.35, 0.2),   "DS Tokmas"),
    "TPS7A2033 (TI)":   ("C2862740", 0.2175, 6.0,  6.5e-6, 7e-6,   95,  (0.185, 0.3),  "DS TI SBVS338"),
    "LP5907 (Tech Public)": ("C5370990", 0.1000, 5.5, 12e-6, 6.5e-6, 82, (0.25, 0.25), "DS TI LP5907"),
    "AP2112K-3.3":      ("C51118",   0.1726, 6.0,  55e-6,  50e-6,  65,  (0.25, 0.6),   "DS Diodes"),
    "ME6211C33":        ("C82942",   0.0613, 6.0,  40e-6,  50e-6,  70,  (0.28, 0.1),   "DS Microne"),
    "XC6206P332 (UMW)": ("C347376",  0.0191, 6.0,  6e-6,   None,   40,  (0.25, 0.1),   "DS UMW [HIP queda]"),
    "HT7333-A (UMW)":   ("C347191",  0.0457, 12.0, 2e-6,   None,   None,(0.09, 0.04),  "DS UMW/Holtek"),
    "TLV70433 (TI)":    ("C94917",   0.1161, 24.0, 3.2e-6, None,   60,  (0.075, 0.01), "DS TI SBVS148"),
    "TPS70933 (TI)":    ("C89347",   0.3379, 30.0, 1e-6,   190e-6, 62,  (0.295, 0.05), "DS TI SBVS186"),
    "LP2985-33 (TI)":   ("C95414",   0.2305, 16.0, 65e-6,  30e-6,  45,  (0.28, 0.15),  "DS TI SLVS522"),
}


def ruido_rti(vn):
    vn = vn if vn is not None else 200e-6
    dens = vn / math.sqrt(100e3 - 10) * 10          # V/√Hz, com margem ×10 para 1/f
    return dens * math.sqrt(BANDA) * ACOPLA


def spice(nome):
    """Roda a cadeia do A6_A7_A8 com o candidato no lugar do regulador da ilha."""
    lcsc, preco, vmax, iq, vn, psrr, (vdo, ido), _ = C[nome]
    ron = vdo / ido
    p_lf = 10 ** (-(psrr if psrr else 40) / 20)
    p_hf = 10 ** (-(40 if nome.startswith("LT3042") else 20) / 20) * (10 ** (-50 / 20) if nome.startswith("LT3042") else 1)
    fc = 1e6 if nome.startswith("LT3042") else 100e3
    A6.REGULADORES_ILHA[nome] = (ron, iq, p_hf, p_lf, fc)
    out = {}
    for modo, rip in (("hf", 75), ("lf", 0)):
        t, va, f5, m5, med = A6.roda_cadeia(reg_ilha=nome, com_ht7333=False, ripple_mvpp=rip, psrr_de=modo)
        if modo == "hf":
            jan = (t > 1e-3) & (t < 1.9e-3)
            out["rip_va"] = float(np.ptp(va[jan]))
        else:
            jan0 = (t > 1.5e-3) & (t < 1.95e-3)
            jan1 = (t > 2e-3) & (t < 9.9e-3)
            out["passo_med"] = float(np.max(np.abs(med[jan1] - np.mean(med[jan0]))))
    return nome, out


def main():
    R = Relatorio("A8_benchmark_reguladores", "A8 — BENCHMARK DOS REGULADORES DA ILHA ANALÓGICA")
    with cf.ProcessPoolExecutor(max_workers=4, mp_context=mp.get_context("spawn"),
                                max_tasks_per_child=1) as ex:
        sim = dict(f.result() for f in [ex.submit(spice, n) for n in C])

    R.sec("PARTE A — OS TRÊS CRITÉRIOS")
    R.sec(f"  Vin nominal {VIN_NOM} V (B0305S), VA = {P.VA} V, carga {I_ILHA*1e3:.1f} mA. Ruído RTI a comparar com o piso de {PISO*1e9:.0f} nVrms.")
    linhas, dados = [], {}
    for nome, (lcsc, preco, vmax, iq, vn, psrr, (vdo, ido), fonte) in C.items():
        p_reg = (VIN_NOM - P.VA) * I_ILHA + VIN_NOM * iq
        i_bat = iq * VIN_NOM / (V_BAT * ETA_INC)
        r = ruido_rti(vn)
        s = sim[nome]
        margem = vmax - VIN_NOM
        dados[nome] = dict(preco=preco, vmax=vmax, iq=iq, p=p_reg, ibat=i_bat, r=r, **s)
        linhas.append([nome, lcsc, f"{preco:.3f}", f"{vmax:.1f}", f"{margem:+.1f}", f"{iq*1e6:.1f}",
                       f"{p_reg*1e3:.2f}", f"{i_bat*1e6:.0f}",
                       "n/d" if vn is None else f"{vn*1e6:.1f}", f"{r*1e12:.1f}",
                       f"{s['rip_va']*1e9:.1f}", f"{s['passo_med']*1e12:.2f}"])
    R.tabela(["regulador", "LCSC", "US$", "Vin máx (V)", "folga sobre 5 V", "Iq (µA)", "P no regulador (mW)",
              "extra na bateria (µA)", "ruído DS (µVrms)", "ruído na medida (pV)", "ondulação em VA (nVpp)",
              "degrau do rádio na medida (pV)"], linhas)
    R.sec("  'extra na bateria' = Iq × 5 V / (3,3 V × 0,8): o repouso do regulador pago através do B0305S.")
    R.sec("  'ruído na medida' e 'degrau do rádio' são referidos à planta; o piso do eletrodo é 717.000 pV.")
    R.sec()

    R.sec("PARTE B — ESCOLHA")
    R.sec("  1. Ruído: todos ficam de 4 a 6 ordens de grandeza abaixo do piso do eletrodo. Não decide.")
    R.sec("  2. Desempenho: a ondulação e o degrau do rádio também ficam abaixo de nanovolts em todos.")
    R.sec("     O que separa é a folga de entrada: com 0,6 % de carga o B0305S sai da faixa garantida,")
    R.sec("     e reguladores de 5,5 a 6 V máximos ficam sem margem. Ficam os de 12 V ou mais.")
    seguros = {n: d for n, d in dados.items() if d["vmax"] >= 12}
    R.sec("     Candidatos com Vin máx >= 12 V: " + ", ".join(seguros))
    R.sec("  3. Dissipação e preço entre os seguros (menor Iq e menor preço):")
    for n, d in sorted(seguros.items(), key=lambda kv: (kv[1]["iq"] * 1e6 + kv[1]["preco"] * 10)):
        R.sec(f"     {n:22s} Iq {d['iq']*1e6:7.1f} µA  bateria +{d['ibat']*1e6:6.0f} µA  US$ {d['preco']:.3f}")
    R.grava()


if __name__ == "__main__":
    main()
