# -*- coding: utf-8 -*-
"""
S5 — ISOLADOR DE I²C (ISO1540)   [era "S6" antes da renumeração de 27/09/2026]
===============================

O que este bloco faz
  Leva os dados do conversor (lado analógico, "lado 1") ao microcontrolador
  (lado digital, "lado 2") sem ligar os dois terras. As duas linhas do I²C
  (SDA e SCL) são de dreno aberto: cada lado tem resistores de "pull-up" que
  puxam a linha para cima, e quem fala puxa para baixo.

O detalhe que decide o projeto
  Para não travar (um lado repetindo o nível baixo do outro para sempre), o
  lado 1 do ISO154x NÃO puxa a linha até 0 V: ele a deixa entre 0,57 e 0,80 V
  [DS SLLSEB6F, VOL1]. O conversor ADS122C04 tem de reconhecer isso como "0":
  o limite dele é VIL <= 0,3 × DVDD [DS SBAS751B]. Além disso, o lado 1 só
  funciona com corrente de 0,5 a 3,5 mA — o resistor de pull-up tem de ficar
  numa janela estreita.

O que este roteiro compara
  1. Margens estáticas para DVDD do ADS122C04 = 3,32 V (projeto), 3,0 V e 2,5 V.
  2. Janela do resistor de pull-up do lado 1 e tempo de subida (SPICE) para
     1 k, 2,2 k, 4,7 k (projeto) e 10 k.
  3. Alternativas: ISO1540 (escolhido na BOM verificada), ISO1541 (SCL só num
     sentido), ADuM1250 (ADI, datasheet não acessível daqui), optoacoplador.

Como rodar:   python S5_isolador_i2c.py
"""

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from comum.ambiente import Circuit, simulador, Relatorio, fig_salva, OPCOES, u_s
from comum import parametros as P

ISO = P.ISO1540
ADS = P.ADS122C04
C_TRILHA = 5e-12            # F  trilha curta na placa [HIP]
C_ADS_PINO = 10e-12         # F  pino do ADS122C04 [HIP: valor típico de CMOS; o DS não informa]


def margens(R):
    R.sec("1. MARGENS ESTÁTICAS NO LADO 1 (lado do conversor)")
    R.sec(f"   ISO1540: VOL1 = {ISO['vol1_typ']} V típ / {ISO['vol1_max']} V máx; "
          f"limiar de entrada baixo VILT1 >= {ISO['vilt1_min']} V")
    R.sec(f"   ADS122C04: VIL <= 0,3 × DVDD; VOL <= {ADS['vol_max']} V a 3 mA (≈ 133 Ω de saída)")
    linhas = []
    for dvdd in (P.VA, 3.0, 2.5):
        vil = ADS["vil_max_frac"] * dvdd
        m1 = vil - ISO["vol1_max"]                       # ISO -> ADS: o "0" do isolador cabe?
        linhas.append([f"{dvdd:.2f} V", f"{vil:.3f}", f"{m1*1e3:+.0f} mV",
                       "ok" if m1 > 0.1 else ("APERTADO" if m1 > 0 else "FALHA")])
    R.tabela(["DVDD do ADS", "VIL máx ADS (V)", "margem (VIL - VOL1 máx)", ""], linhas)
    i_ads = (P.VA - 0.0) / 4.7e3
    vol_ads = 133 * i_ads
    R.sec(f"   ADS -> ISO com pull-up de 4,7 kΩ: o ADS puxa {i_ads*1e3:.2f} mA e fica em "
          f"{vol_ads*1e3:.0f} mV,")
    R.sec(f"   abaixo do limiar de {ISO['vilt1_min']*1e3:.0f} mV do isolador: margem de "
          f"{(ISO['vilt1_min']-vol_ads)*1e3:.0f} mV.")
    R.sec()


def janela_pullup(R):
    R.sec("2. RESISTOR DE PULL-UP DO LADO 1 (VA = 3,32 V)")
    r_min = (P.VA - ISO["vol1_typ"]) / ISO["iol1_max"]
    r_max = (P.VA - ISO["vol1_max"]) / ISO["iol1_min"]
    R.sec(f"   O ISO1540 exige 0,5 a 3,5 mA no lado 1 -> R entre {r_min/1e3:.2f} k e "
          f"{r_max/1e3:.2f} k (pior caso de VOL1).")
    c_total = ISO["ci"] + C_ADS_PINO + C_TRILHA
    R.sec(f"   Capacitância da linha: {ISO['ci']*1e12:.0f} pF (ISO) + {C_ADS_PINO*1e12:.0f} pF (ADS) + "
          f"{C_TRILHA*1e12:.0f} pF (trilha) = {c_total*1e12:.0f} pF (limite do lado 1: 40 pF)")
    linhas, curvas = [], {}
    for r in (1e3, 2.2e3, 4.7e3, 10e3):
        tr, t, v = subida(r, c_total)
        curvas[r] = (t, v)
        i = (P.VA - ISO["vol1_max"]) / r
        dentro = ISO["iol1_min"] <= i <= ISO["iol1_max"]
        # r com 1 % de tolerância para cima: ainda dá 0,5 mA?
        i_tol = (P.VA - ISO["vol1_max"]) / (r * 1.01)
        linhas.append([f"{r/1e3:g} k", f"{i*1e3:.2f}", "ok" if dentro else "FORA",
                       f"{i_tol*1e3:.3f}", f"{tr*1e9:.0f}",
                       "ok" if tr < 300e-9 else ("só 100 kHz" if tr < 1000e-9 else "FALHA")])
    R.tabela(["pull-up", "I com VOL1 máx (mA)", "0,5-3,5 mA?", "I com R +1 % (mA)",
              "subida 30-70 % (ns)", "I²C 400 kHz (<300 ns)"], linhas)
    R.sec("   4,7 kΩ fica a só 6 % do limite de 0,5 mA. 2,2 kΩ dá folga dos dois lados")
    R.sec("   (1,15 mA, subida mais rápida) e custa ~0,8 mW a mais só enquanto a linha está baixa.")
    R.sec()
    return curvas


def subida(r, c):
    """SPICE: a linha parte de VOL1 máx e sobe pelo pull-up. Mede 30 % -> 70 % de VA."""
    circ = Circuit("S6")
    circ.raw_spice = "\n".join([
        OPCOES.replace("reltol=1e-4", "reltol=1e-3"),
        f"Vva va 0 dc {P.VA}",
        f"Rpu va sda {r:.4g}",
        f"Csda sda 0 {c:.4g} ic={ISO['vol1_max']}",
    ]) + "\n"
    tr = simulador(circ).transient(step_time=1e-9 @ u_s, end_time=2e-6 @ u_s,
                                   use_initial_condition=True)
    t, v = np.array(tr.time), np.array(tr["sda"])
    t30 = np.interp(0.3 * P.VA, v, t)
    t70 = np.interp(0.7 * P.VA, v, t)
    return t70 - t30, t, v


def main():
    R = Relatorio("S5_isolador_i2c", "S5 — ISOLADOR DE I²C (ISO1540) ENTRE O ADS122C04 E O ESP32-C3")
    margens(R)
    curvas = janela_pullup(R)
    R.sec("3. ALTERNATIVAS")
    R.tabela(["isolador", "SDA e SCL", "lado 1: VOL1", "barreira", "situação"], [
        ["ISO1540DR (C179739)", "bidirecionais", "0,57-0,80 V", "~1 pF", "escolhido (US$ 0,95)"],
        ["ISO1541 (Tokmas C7589224)", "SCL só 1->2", "igual", "~1 pF", "sem estoque"],
        ["ADuM1250 (ADI)", "bidirecionais", "n/d (DS inacessível)", "n/d", "não avaliado"],
        ["optoacoplador PC817", "1 sentido cada", "—", "~1 pF", "lento demais p/ I²C"],
        ["ISO7721 (digital comum)", "1 sentido cada", "—", "~1 pF", "SDA muda de sentido: não serve"],
    ])
    R.sec("   A barreira de ~1 pF do ISO1540 fica em paralelo com os 20 pF do B0305S: não muda")
    R.sec("   a análise de isolação do capítulo 5.")
    R.sec()
    R.sec("LEITURA")
    R.sec("  * Com DVDD = VA = 3,32 V o nível baixo do isolador passa, com ~0,2 V de margem.")
    R.sec("    Se o conversor fosse alimentado em 2,5 V, o I²C falharia: DVDD NÃO pode baixar.")
    R.sec("  * O pull-up de 4,7 kΩ do lado 1 está dentro da janela, mas perto do limite de")
    R.sec("    0,5 mA; 2,2 kΩ é mais seguro. O lado 2 (ESP32, 3,3 V) não tem essa restrição")
    R.sec("    (até 35 mA) e pode ficar com 4,7 kΩ.")
    R.grava()

    fig, ax = plt.subplots(figsize=(6, 3.4))
    for r, (t, v) in curvas.items():
        ax.plot(t * 1e9, v, label=f"{r/1e3:g} kΩ")
    ax.axhline(0.3 * P.VA, color="gray", ls=":")
    ax.axhline(0.7 * P.VA, color="gray", ls=":")
    ax.set_xlabel("Tempo (ns)")
    ax.set_ylabel("SDA lado 1 (V)")
    ax.legend(fontsize=8)
    ax.set_xlim(0, 1500)
    fig_salva(fig, "S5_subida_sda")


if __name__ == "__main__":
    main()
