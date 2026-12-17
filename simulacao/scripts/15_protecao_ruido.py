"""
Custo de ruido e de offset dos resistores de protecao de entrada (R1, R2).

Motivo: a monografia especifica 1 Mohm em serie com cada eletrodo, mas as
simulacoes de ruido do roteiro 01 nao os incluiam. Um resistor de 1 Mohm tem
ruido termico de 129 nV/rtHz — da mesma ordem da resistencia de espalhamento
do proprio eletrodo (1,0 e 1,3 Mohm). E preciso medir, nao supor.

Varre R_prot = 0, 100 k, 330 k, 1 M e 3,3 M e mede, na variante sem buffers
(INA333 direto no eletrodo, G = 11):
  * ruido RTI integrado de 1 mHz a 10 Hz;
  * offset RTI no ponto de operacao;
  * corrente maxima de falta com 5 V aplicados a um eletrodo (V / R).

Uso:  python 15_protecao_ruido.py
"""
import os, sys, math, importlib.util

AQUI = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("fe", os.path.join(AQUI, "01_frontend_pmi.py"))
fe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fe)

import numpy as np
from PySpice.Unit import *


def com_protecao(r, **kw):
    c = fe.build(com_buffers=False, **kw)
    raw = c.raw_spice
    alvo = "XIA e1 e2 "
    assert alvo in raw
    if r > 0:
        raw = raw.replace(alvo, "XIA p1 p2 ")
        raw = raw.replace("(V(e1)+V(e2))", "(V(p1)+V(p2))")
        raw += f"Rp1 e1 p1 {r:.6g}\nRp2 e2 p2 {r:.6g}\n"
    c.raw_spice = raw
    return c


def ruido(r):
    c = com_protecao(r, ac_source="diff")
    an = fe.sim_de(c).noise(output_node="adc_in", ref_node="vref", src="vsig",
                            points=10, start_frequency=1e-3 @ u_Hz,
                            stop_frequency=10 @ u_Hz, variation="dec")
    return float(np.array(an.nodes["inoise_total"]).ravel()[0])


def offset(r):
    op = fe.sim_de(com_protecao(r)).operating_point()
    return (float(op.nodes["adc_in"]) - fe.VREF) / fe.GAIN_INA


def main():
    L = ["=" * 86, "RESISTORES DE PROTECAO DE ENTRADA: custo de ruido e de offset", "=" * 86,
         "", f"{'R_prot':>10s}{'ruido RTI':>14s}{'x sem R':>10s}{'pico-a-pico':>14s}"
         f"{'offset RTI':>14s}{'I falta 5 V':>14s}",
         f"{'':>10s}{'(uVrms)':>14s}{'':>10s}{'(uVpp)':>14s}{'(mV)':>14s}{'(uA)':>14s}",
         "-" * 86]
    base = ruido(0)
    for r in (0, 100e3, 330e3, 1e6, 3.3e6):
        n = ruido(r)
        o = offset(r)
        falta = 5 / r * 1e6 if r else float("inf")
        rot = "0" if r == 0 else (f"{r/1e6:g} M" if r >= 1e6 else f"{r/1e3:g} k")
        L.append(f"{rot:>10s}{n*1e6:>14.4f}{n/base:>10.3f}{6.6*n*1e6:>14.3f}"
                 f"{o*1e3:>14.3f}{falta:>14.1f}")
    L += ["", "LEITURA",
          "  A densidade termica de 1 Mohm (129 nV/rtHz) soma-se em quadratura a",
          "  do eletrodo. O aumento integrado e o que a coluna 'x sem R' mostra.",
          "  O offset quase nao muda: a corrente de polarizacao e a mesma nos",
          "  dois ramos e os dois resistores sao iguais, entao a queda se cancela",
          "  no diferencial. O que resta vem do casamento (1 % de tolerancia daria",
          "  200 pA x 10 kohm = 2 uV, desprezivel)."]
    txt = "\n".join(L)
    print(txt)
    open(os.path.join(fe.OUT, "20_protecao_ruido.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
