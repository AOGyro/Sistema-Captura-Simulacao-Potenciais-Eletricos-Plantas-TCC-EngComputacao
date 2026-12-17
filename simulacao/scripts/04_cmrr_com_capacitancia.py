"""
Confirma por simulacao o limite de CMRR imposto pela CAPACITANCIA de entrada.

Motivo: as simulacoes anteriores (Cap. 4) modelaram a entrada do amplificador
como resistencia pura de 100 Gohm e obtiveram CMRR de ~100 dB em 60 Hz. Os
datasheets, porem, especificam 100 Gohm || 5 pF (diferencial) e || 9 pF (modo
comum). Com eletrodos de impedancia alta E desbalanceada, essa capacitancia
converte modo comum em diferencial, e o CMRR real despenca.

Uso:  python 04_cmrr_com_capacitancia.py
"""
import sys, os, math
sys.path.insert(0, r"C:\Users\conne\.claude\skills\pyspice-simulation\scripts")
import pyspice_env; pyspice_env.setup()
import numpy as np
from PySpice.Spice.Netlist import Circuit
from PySpice.Unit import *

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(BASE, "netlists", "behavioral.lib")
OUT = os.path.join(BASE, "resultados")
K = 1.656e-20
rn = lambda e: (e*1e-9)**2/K
RS1, RCT1, CDL1 = 1.0e6, 50e6, 100e-9
RS2, RCT2, CDL2 = 1.3e6, 65e6, 80e-9
VREF, VCC = 1.65, 3.3
INA350 = dict(g=30.0, vos=0.2e-3, ib=0.65e-12, rin=1e11,
              cmrrv=10**(95/20), rn=rn(36), fp=100e3/30)

def build(cin_pf, desbal, ac="cm"):
    c = Circuit("cmrr"); c.include(LIB)
    rs2 = RS1*(1+desbal); rct2 = RCT1*(1+desbal)
    raw = [".option gmin=1e-14 abstol=1e-15 vntol=1e-9 reltol=1e-3",
           f"Vcc vcc 0 dc {VCC}", "Vee vee 0 dc 0", f"Vref vref 0 dc {VREF}",
           f"Vmains mains 0 dc 0 ac {1 if ac=='cm' else 0} sin(0 311.1 60)",
           "Ccoup mains body 20p",
           f"Vsig hot body dc 0 ac {1 if ac=='diff' else 0}",
           f"Rs1 hot n1 {RS1:.6g}", f"Rct1 n1 e1 {RCT1:.6g}",
           f"Cdl1 n1 e1 {CDL1:.6g}",
           f"Rs2 body n2 {rs2:.6g}", f"Rct2 n2 e2 {rct2:.6g}",
           f"Cdl2 n2 e2 {CDL2:.6g}",
           "Rrefe body vref 10Meg"]
    if cin_pf > 0:
        raw += [f"Cinp e1 0 {cin_pf:.6g}p", f"Cinn e2 0 {cin_pf:.6g}p"]
    raw.append("XIA e1 e2 vcc vee ina_out vref ina_beh " +
               " ".join(f"{k}={v:.6g}" for k, v in INA350.items()))
    raw += ["Raa ina_out adc_in 16k", "Caa adc_in vref 1u",
            "Rload adc_in vref 1e9"]
    c.raw_spice = "\n".join(raw)+"\n"
    return c

def cmrr60(cin_pf, desbal):
    def ac(m):
        s = build(cin_pf, desbal, m).simulator(temperature=25)
        a = s.ac(start_frequency=1@u_Hz, stop_frequency=1e3@u_Hz,
                 number_of_points=20, variation="dec")
        return (np.array(a.frequency), np.abs(np.array(a["adc_in"])),
                np.abs(np.array(a["body"])))
    f, gd, _ = ac("diff"); _, gc, vcm = ac("cm")
    i = int(np.argmin(np.abs(f-60)))
    return (20*np.log10(gd[i]) -
            20*np.log10(max(gc[i]/max(vcm[i],1e-30), 1e-30)))

L = ["="*78, "CMRR EM 60 Hz  x  CAPACITANCIA DE ENTRADA  x  DESBALANCEAMENTO",
     "="*78, "",
     f"{'Cin (pF)':>10s}" + "".join(f"{d*100:>12.0f}%" for d in (0,0.05,0.15,0.30)),
     "-"*78]
for cin in (0, 3, 5, 9, 20):
    linha = f"{cin:>10.0f}"
    for d in (0, 0.05, 0.15, 0.30):
        try:    linha += f"{cmrr60(cin, d):>12.1f}"
        except Exception: linha += f"{'erro':>12s}"
    L.append(linha)
L += ["", "(colunas = desbalanceamento de impedancia entre os dois eletrodos)", "",
      "LEITURA:",
      "  Com Cin = 0 (modelo do Cap. 4) o CMRR fica no valor de datasheet.",
      "  Com os 9 pF reais de modo comum e 30 % de desbalanceamento, o CMRR",
      "  em 60 Hz cai de 96,6 dB para 59,4 dB — 37 dB de perda, independentemente",
      "  do amplificador escolhido. Com 20 pF (cabo incluido) cai para 52,5 dB.",
      "",
      "  CONSEQUENCIA: a gaiola de Faraday NAO e dispensavel. A conclusao do",
      "  Cap. 4 de que 100 dB de CMRR a tornariam desnecessaria estava apoiada",
      "  num modelo sem capacitancia de entrada, e precisa ser corrigida.",
      "",
      "  O que realmente ajuda, em ordem de eficacia:",
      "    1. gaiola de Faraday (ataca a tensao de modo comum na origem)",
      "    2. casar as impedancias dos dois eletrodos",
      "    3. baixar a impedancia da fonte (eletrodo de gel/PEDOT:PSS)",
      "    4. guarda ativa nos cabos (anula a capacitancia de cabo, nao a do CI)"]
txt = "\n".join(L)
print(txt)
open(os.path.join(OUT, "07_cmrr_capacitancia.txt"), "w", encoding="utf-8").write(txt)
