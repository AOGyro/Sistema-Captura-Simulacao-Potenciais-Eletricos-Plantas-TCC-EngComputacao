"""
Filtro LC entre o conversor isolado B0305S e o regulador LT3042.

Os numeros deste filtro (corte de 3,39 kHz, -72,5 dB em 220 kHz, pico de
+26 dB sem amortecimento) estavam na monografia sem um roteiro que os
reproduzisse. Este roteiro os refaz por simulacao .ac e declara a hipotese
de que dependem: a resistencia parasita total do laco LC.

Circuito
--------
    fonte (saida do B0305S) -> L 47 uH -> R_amort -> no C -> C 47 uF -> GNDA
                                                     -> carga (LT3042 + ilha)
  carga: 1,2 mA a 5 V  ->  ~4,2 kohm
  parasita sem amortecimento: 50 mohm (resistencia do indutor + ESR do
  capacitor ceramico; HIPOTESE de ordem de grandeza, nao medida)

Uso:  python 16_filtro_lc.py
"""
import os, sys, math
sys.path.insert(0, r"C:\Users\conne\.claude\skills\pyspice-simulation\scripts")
import pyspice_env
pyspice_env.setup()
import numpy as np
from PySpice.Spice.Netlist import Circuit
from PySpice.Unit import *

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "resultados")
L, C = 47e-6, 47e-6
R_PAR = 0.05
R_CARGA = 5.0 / 1.2e-3
F_SW = 220e3


def resposta(r_amort):
    c = Circuit("lc")
    c.raw_spice = "\n".join([
        "Vin in 0 dc 0 ac 1",
        f"L1 in m {L:.6g}",
        f"Rs m n {R_PAR + r_amort:.6g}",
        f"C1 n 0 {C:.6g}",
        f"Rl n 0 {R_CARGA:.6g}"]) + "\n"
    a = c.simulator(temperature=25).ac(start_frequency=10 @ u_Hz,
                                        stop_frequency=1e6 @ u_Hz,
                                        number_of_points=200, variation="dec")
    f = np.array(a.frequency)
    g = 20 * np.log10(np.abs(np.array(a["n"])))
    return f, g


def main():
    f0 = 1 / (2 * math.pi * math.sqrt(L * C))
    z0 = math.sqrt(L / C)
    linhas = ["=" * 76, "FILTRO LC ENTRE O B0305S E O LT3042", "=" * 76, "",
              f"  L = 47 uH, C = 47 uF  ->  f0 = {f0:.0f} Hz,  Z0 = sqrt(L/C) = {z0:.2f} ohm",
              f"  carga = {R_CARGA:.0f} ohm (1,2 mA a 5 V)",
              f"  resistencia parasita sem amortecimento: {R_PAR*1e3:.0f} mohm (hipotese)", "",
              f"{'R de amortecimento':>22s}{'Q':>8s}{'pico (dB)':>12s}{'em 220 kHz (dB)':>18s}",
              "-" * 76]
    for r in (0.0, 0.47, 1.0, 2.2):
        f, g = resposta(r)
        q = z0 / (R_PAR + r)
        i = int(np.argmin(np.abs(f - F_SW)))
        linhas.append(f"{r:>20.2f} ohm{q:>8.2f}{g.max():>12.1f}{g[i]:>18.1f}")
    ondul = [(30e-3, "tipico"), (75e-3, "maximo")]
    f, g = resposta(1.0)
    i = int(np.argmin(np.abs(f - F_SW)))
    at = 10 ** (g[i] / 20)
    linhas += ["", "Ondulacao do modulo depois do filtro (R = 1 ohm) e referida a entrada",
               "apos o PSRR de 100 dB do INA333:"]
    for v, nome in ondul:
        linhas.append(f"  {nome:<8s} {v*1e3:5.0f} mVpp -> {v*at*1e6:7.2f} uVpp -> "
                      f"{v*at*1e-5*1e9:6.3f} nVpp RTI")
    linhas += ["", f"  Queda no resistor de 1 ohm com 1,2 mA: {1.2e-3*1e3:.1f} mV",
               "", "LEITURA",
               "  Sem o resistor, o Q do filtro e alto e ele amplifica em torno de f0",
               "  o que deveria atenuar. Com 1 ohm (igual a Z0), o pico desaparece e",
               "  a atenuacao em 220 kHz praticamente nao muda."]
    txt = "\n".join(linhas)
    print(txt)
    open(os.path.join(OUT, "21_filtro_lc.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
