"""
Quanto tempo o front-end leva para estabilizar DEPOIS de ser religado.

Esta e a pergunta que decide se vale a pena cortar a alimentacao da ilha
analogica com MOSFET para economizar bateria. A economia e obvia; o custo
nao e — e ele nao esta no MCU nem no radio, esta no ELETRODO.

Quando o amplificador e desligado, suas entradas ficam em alta impedancia e a
corrente de polarizacao (Ib) para de circular. A carga acumulada na dupla
camada (Cdl) escoa pela resistencia de transferencia (Rct). Ao religar, Ib
volta e Cdl precisa recarregar, com constante de tempo Rct*Cdl.

    Rct1 * Cdl1 = 50 Mohm * 100 nF = 5,0 s
    Rct2 * Cdl2 = 65 Mohm *  80 nF = 5,2 s

Ou seja: o transitorio de religamento e da ordem de DEZENAS DE SEGUNDOS, e cai
bem dentro da banda do instrumento (DC-10 Hz). Ele nao e filtravel: e
indistinguivel de um potencial de variacao lento da propria planta.

Uso:  python 08_settling_powerup.py
"""
import sys, os, math

sys.path.insert(0, r"C:\Users\conne\.claude\skills\pyspice-simulation\scripts")
import pyspice_env
pyspice_env.setup()

import numpy as np
from PySpice.Spice.Netlist import Circuit
from PySpice.Unit import *

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "resultados")

RUIDO_RTI = 0.717e-6      # piso do sistema, Vrms
IB, DESCASAMENTO = 200e-12, 0.10     # Ib do INA333 e descasamento entre pinos


def settling(t_fim=120.0, passo=0.01):
    """Ib entra em degrau em t=0; mede a tensao diferencial de entrada."""
    c = Circuit("settle")
    raw = [".option gmin=1e-14 abstol=1e-18 vntol=1e-12 reltol=1e-4",
           "Vref vref 0 dc 1.65",
           # planta: fonte de sinal desligada, so o transitorio de polarizacao
           "Vsig hot body dc 0",
           "Rs1 hot n1 1Meg", "Rct1 n1 e1 50Meg", "Cdl1 n1 e1 100n",
           "Rs2 body n2 1.3Meg", "Rct2 n2 e2 65Meg", "Cdl2 n2 e2 80n",
           "Cinp e1 0 9p", "Cinn e2 0 9p",
           "Cbody body 0 100p",
           "Rrefe body vref 10Meg",
           # Ib entra em DEGRAU no instante do religamento. Os dois pinos nao
           # sao identicos: o descasamento e o que sobra como erro diferencial.
           f"Ib1 e1 0 pwl(0 0 1u {IB:.6g} 1e6 {IB:.6g})",
           f"Ib2 e2 0 pwl(0 0 1u {IB*(1-DESCASAMENTO):.6g} "
           f"1e6 {IB*(1-DESCASAMENTO):.6g})"]
    c.raw_spice = "\n".join(raw) + "\n"
    s = c.simulator(temperature=25)
    tr = s.transient(step_time=passo @ u_s, end_time=t_fim @ u_s)
    t = np.abs(np.array(tr.time))
    v = np.array(tr["e1"]) - np.array(tr["e2"])
    return t, v


if __name__ == "__main__":
    L = []
    def log(s=""):
        print(s); L.append(s)

    log("=" * 92)
    log("TEMPO DE ESTABILIZACAO APOS RELIGAR A ILHA ANALOGICA")
    log("=" * 92)
    log("")
    log("  O que esta sendo medido: o degrau de tensao diferencial que a corrente")
    log("  de polarizacao cria na interface eletrodo-tecido quando o amplificador")
    log("  volta a ser alimentado.")
    log("")
    log(f"  Ib do INA333 ............... {IB*1e12:.0f} pA")
    log(f"  descasamento entre pinos ... {DESCASAMENTO*100:.0f} %")
    log(f"  piso de ruido do sistema ... {RUIDO_RTI*1e6:.3f} uVrms RTI")
    log("")

    t, v = settling()
    vf = v[-1]
    log(f"  Valor final do degrau ...... {vf*1e6:.2f} uV RTI")
    log(f"  Isso e {abs(vf)/RUIDO_RTI:.0f}x o piso de ruido — nao e desprezivel.")
    log("")
    log("  Evolucao do erro que ainda falta assentar:")
    log("")
    log(f"{'tempo (s)':>12s}{'erro restante':>18s}{'x o piso':>12s}   veredito")
    log("-" * 92)
    for alvo in (1, 2, 5, 10, 20, 30, 45, 60, 90, 120):
        i = int(np.argmin(np.abs(t - alvo)))
        resto = abs(vf - v[i])
        v_ = ("dado ja utilizavel" if resto < RUIDO_RTI
              else "ainda contaminado")
        log(f"{alvo:>12.0f}{resto*1e6:>15.3f} uV{resto/RUIDO_RTI:>11.1f}x   {v_}")
    log("")

    # tempo em que o residuo cai abaixo do piso de ruido
    resto = np.abs(vf - v)
    idx = np.where(resto < RUIDO_RTI)[0]
    t_ok = t[idx[0]] if len(idx) else float("nan")
    log("-" * 92)
    log(f"  TEMPO DE ASSENTAMENTO ate o residuo sumir no ruido: {t_ok:.1f} s")
    log("")
    log("  CONSEQUENCIA PARA O FIRMWARE")
    log("-" * 92)
    log(f"  Cada religamento da ilha analogica custa {t_ok:.0f} s de dados jogados")
    log("  fora. O ciclo util so compensa se o periodo for MUITO maior que isso:")
    log("")
    log(f"{'periodo de medicao':>22s}{'ligado':>10s}{'ciclo util':>13s}"
        f"{'economia':>11s}")
    for per in (60, 300, 900, 1800, 3600):
        lig = t_ok + 10.0            # assentamento + 10 s de janela util
        duty = min(lig / per, 1.0)
        log(f"{per/60:>19.0f} min{lig:>8.0f} s{duty*100:>12.1f}%"
            f"{(1-duty)*100:>10.1f}%")
    log("")
    log("  Abaixo de ~5 min de periodo o corte por MOSFET quase nao paga: o")
    log("  circuito passa a maior parte do tempo esperando assentar.")
    log("")
    log("  E ha um custo que nao e de energia: ciclar a alimentacao torna o no")
    log("  CEGO entre as janelas. Potenciais de acao de planta sao EVENTOS, nao")
    log("  um sinal continuo — ciclar a 1/60 significa perder 96 % dos eventos.")
    log("  Essa e uma decisao cientifica, nao so de engenharia.")

    open(os.path.join(OUT, "13_settling_powerup.txt"), "w",
         encoding="utf-8").write("\n".join(L))
