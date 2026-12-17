# -*- coding: utf-8 -*-
"""
S2 — AMPLIFICADOR DE INSTRUMENTAÇÃO
====================================

O que este bloco faz
  Mede a DIFERENÇA entre os dois eletrodos e a multiplica pelo ganho G,
  ignorando o que é igual nos dois (a interferência da rede, que chega igual
  aos dois fios). A saída é referida a VREF = 1,66 V, o meio do trilho de 3,32 V,
  para o sinal poder subir e descer.

O que este roteiro compara
  Parte A — quatro amplificadores que funcionam em 3,3 V (INA333, INA350,
            INA326, AD8237), todos ligados ao MESMO bloco S1 (eletrodos, cabo
            de 0,5 m, 100 kΩ, BAV199):
              offset na saída, folga até os trilhos, CMRR efetivo em 60 Hz,
              erro com a rede de 220 V (com e sem gaiola), ruído RTI.
  Parte B — o ganho do INA333 (G = 11, 21, 31, 51) com Monte Carlo:
              os eletrodos reais variam; qual ganho satura a saída em quantos
              por cento das montagens?

Como rodar:   python S2_amplificador.py
Saída:        resultados/S2_amplificador.txt  e  figuras/S2_*.png
"""

import math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from comum.ambiente import (Circuit, simulador, ruido_rti, Relatorio, fig_salva,
                            MODELOS_LIB, u_Hz)
from comum import parametros as P
import S1_eletrodo_protecao as S1                  # reaproveita o bloco anterior


# ---------------------------------------------------------------------------
# Montagem: bloco S1 + amplificador
# ---------------------------------------------------------------------------
def rg_de_g(g):
    """Resistor de ganho para o ganho g: G = 1 + 100 kΩ/RG  ->  RG = 100k/(G-1)."""
    return 100e3 / (g - 1.0)


def monta(nome, g, excita="dif", c_rede=P.C_REDE_PLANTA_SEM_GAIOLA,
          cin=P.C_ENTRADA_SIMULADA, ref_passivo=True):
    """Circuito S1 (sem carga) + modelo do amplificador 'nome' com ganho g.

    O RG é dividido em duas metades iguais (RGa, RGb): o ponto do meio ('cm')
    mostra a tensão de modo comum, usada pelo acionamento de referência (S3).
    Amplificadores de ganho fixo (INA350) não têm RG; usamos no modelo o RG
    equivalente só para o modelo ter o ganho certo.
    """
    d = P.INA[nome]
    c = S1.monta(r_prot=100e3, diodo="BAV199", excita=excita, c_rede=c_rede, carga=False,
                 ref_passivo=ref_passivo)
    rn = P.rn_de_en(d["en"]) if d["en"] else 1.0      # sem en no catálogo: sem ruído
    rg = rg_de_g(g)
    linhas = [f".include {MODELOS_LIB}",
              f"RGa rg1 cm {rg/2:.6g}",               # metade do resistor de ganho
              f"RGb cm rg8 {rg/2:.6g}",               # outra metade
              # pinos: RG IN- IN+ V- REF SAÍDA V+ RG
              f"XU1 rg1 inn inp 0 vref out va rg8 ina3_beh ib={d['ib']:.4g} vos={d['vos']:.4g} "
              f"rn={rn:.6g} cmrr={10**(d['cmrr_db']/20):.6g} g={g:.6g} cin={cin:.4g} "
              f"rin={d['rin']:.4g} fbw={3.5e3*101/max(g,1):.6g} swing={d['swing']}"]
    c.raw_spice += "\n".join(linhas) + "\n"
    return c


def ganho_saida(c, f):
    ac = simulador(c).ac(start_frequency=f @ u_Hz, stop_frequency=f @ u_Hz,
                         number_of_points=1, variation="lin")
    return abs(complex(np.array(ac["out"])[0] - np.array(ac["vref"])[0]))


def metricas(nome, g):
    """Todas as métricas da Parte A para um candidato."""
    d = P.INA[nome]
    # --- ponto de operação: onde a saída fica em repouso ---
    op = simulador(monta(nome, g)).operating_point()
    vout = float(op.nodes["out"])
    folga = min(vout - d["swing"], P.VA - d["swing"] - vout)
    # --- CMRR e erro de rede ---
    gd = ganho_saida(monta(nome, g, "dif"), 60.0)
    gc = ganho_saida(monta(nome, g, "cm"), 60.0)
    ac = simulador(monta(nome, g, "cm")).ac(start_frequency=60 @ u_Hz, stop_frequency=60 @ u_Hz,
                                            number_of_points=1, variation="lin")
    vcorpo = abs(complex(np.array(ac["corpo"])[0]))
    cmrr = 20 * math.log10(gd / (gc / vcorpo))
    erro_sem = gc / gd * P.REDE_VPICO                                   # V de pico, RTI
    gc_g = ganho_saida(monta(nome, g, "cm", P.C_REDE_PLANTA_COM_GAIOLA), 60.0)
    erro_com = gc_g / gd * P.REDE_VPICO
    # --- ruído: parte branca pelo .noise + parte 1/f pela conta de catálogo ---
    if d["en"]:
        branco = ruido_rti(monta(nome, g), "out", "vref", "vsig", 1e-3, 10.0)
        um_f = ruido_1f_do_catalogo(d)
        ruido = math.hypot(branco, um_f)
    else:
        ruido = None
    return dict(vout=vout, folga=folga, cmrr=cmrr, erro_sem=erro_sem,
                erro_com=erro_com, ruido=ruido)


def ruido_1f_do_catalogo(d):
    """Parte 1/f do ruído do amplificador entre 1 mHz e 10 Hz (V rms).

    O catálogo dá o ruído de 0,1 a 10 Hz em µV pico a pico. Parte dele é o
    ruído branco (en), que o .noise já contou. O que sobra é 1/f:
        (Vpp/6,6)² = en²·9,9 Hz + K·ln(100)   ->   K
    e a parte 1/f de 1 mHz a 10 Hz vale √(K·ln(10/0,001)).
    Amplificadores de deriva nula (INA333) quase não têm 1/f: a conta dá ~0.
    """
    if not d["vpp_01_10"] or not d["en"]:
        return 0.0
    total = (d["vpp_01_10"] * 1e-6 / 6.6) ** 2
    branco = (d["en"] * 1e-9) ** 2 * (10 - 0.1)
    k = max(total - branco, 0.0) / math.log(10 / 0.1)
    return math.sqrt(k * math.log(10 / 1e-3))


# ---------------------------------------------------------------------------
# Parte B — Monte Carlo do ganho
# ---------------------------------------------------------------------------
def offset_rti_analitico(vhc_p, vhc_n, zp, zn, ib, vos):
    """Offset DC referido à entrada (V), fórmula linear:
       - [(meia-célula +) - (meia-célula -)]  diferença de potencial químico
         (sinal negativo: no modelo a fonte de meia-célula SUBTRAI do eletrodo)
       - I_B · (Z+ - Z-)                      I_B saindo dos pinos × desbalanço
       + Vos                                  offset do próprio amplificador
    Z = Rs + Rct de cada eletrodo (em DC o capacitor não conduz)."""
    return -(vhc_p - vhc_n) - ib * (zp - zn) + vos


def monte_carlo(g, n=20000, semente=1, sigma_hc=5e-3):
    """Fração de montagens em que a saída do INA333 satura com ganho g.

    Distribuições [HIP, declaradas]:
      meia-célula de cada eletrodo Ag/AgCl: normal, σ = 5 mV (par: σ ≈ 7 mV)
      Rs: uniforme 0,5–2 MΩ;  Rct: uniforme 25–100 MΩ (eletrodos preparados à mão)
      I_B do INA333: uniforme ±200 pA (catálogo dá o máximo; sinal desconhecido)
      Vos: uniforme ±25 µV
      sinal da planta: até ±15 mV somados ao offset (pico de um potencial de variação)
    """
    rng = np.random.default_rng(semente)
    vhc_p = rng.normal(0, sigma_hc, n)
    vhc_n = rng.normal(0, sigma_hc, n)
    zp = rng.uniform(0.5e6, 2e6, n) + rng.uniform(25e6, 100e6, n)
    zn = rng.uniform(0.5e6, 2e6, n) + rng.uniform(25e6, 100e6, n)
    ib = rng.uniform(-200e-12, 200e-12, n)
    vos = rng.uniform(-25e-6, 25e-6, n)
    off = offset_rti_analitico(vhc_p, vhc_n, zp, zn, ib, vos)
    sinal = 15e-3
    faixa = (P.VA / 2 - 0.05)                          # meia faixa útil da saída
    satura = (np.abs(off) + sinal) * g > faixa
    return satura.mean(), np.percentile(np.abs(off), 99.9), off


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------
def main():
    R = Relatorio("S2_amplificador", "S2 — AMPLIFICADOR DE INSTRUMENTAÇÃO (ligado ao bloco S1)")
    R.sec(f"Trilho VA = {P.VA:.2f} V, VREF = {P.VREF:.2f} V; rede {P.REDE_VRMS:.0f} Vrms; "
          f"entrada simulada com {P.C_ENTRADA_SIMULADA*1e12:.0f} pF por linha.")
    R.sec("Fonte: S1 com par trançado de 0,5 m, R_prot 100 kΩ e BAV199.")
    R.sec()

    # ---- verificação: fórmula linear x SPICE ---------------------------------
    op = simulador(monta("INA333", 11.0)).operating_point()
    spice = (float(op.nodes["out"]) - P.VREF) / 11.0
    e1, e2 = P.ELETRODO_POS, P.ELETRODO_NEG
    formula = offset_rti_analitico(e1["vhc"], e2["vhc"], e1["rs"] + e1["rct"],
                                   e2["rs"] + e2["rct"], 200e-12, 25e-6)
    R.sec("Verificação do modelo linear usado no Monte Carlo (INA333, G = 11, valores nominais):")
    R.sec(f"  offset RTI pelo SPICE = {spice*1e3:.4f} mV ;  pela fórmula = {formula*1e3:.4f} mV")
    R.sec(f"  diferença de {abs(spice-formula)*1e6:.0f} µV: a resistência de entrada de 100 GΩ puxa cada")
    R.sec("  eletrodo para o terra com ~17 pA a mais (1,66 V / 100 GΩ), sobre os mesmos 15,3 MΩ")
    R.sec("  de desbalanço. É 3 % do total e não muda a conclusão do Monte Carlo.")
    R.sec()

    # ---- Parte A --------------------------------------------------------------
    R.sec("PARTE A — CANDIDATOS NO MESMO CIRCUITO")
    linhas, res = [], {}
    for nome, d in P.INA.items():
        g = d["g_fixo"] or 11.0
        m = metricas(nome, g)
        res[nome] = m
        nz = "n/d" if m["ruido"] is None else f"{m['ruido']*1e6:.3f}"
        linhas.append([nome, f"{g:.0f}", f"{m['vout']:.3f}", f"{m['folga']:.3f}",
                       f"{m['cmrr']:.1f}", f"{m['erro_sem']*1e6:.0f}", f"{m['erro_com']*1e6:.1f}",
                       nz, f"{d['preco']:.2f}"])
    R.tabela(["amplificador", "G", "Vout (V)", "folga (V)", "CMRR 60Hz", "rede s/ gaiola µVpk",
              "c/ gaiola µVpk", "ruído µVrms", "US$"], linhas)
    R.sec("  ruído = RTI de 1 mHz a 10 Hz, eletrodos + proteção + amplificador (branco + 1/f).")
    R.sec("  AD8237: ruído n/d porque o PDF da ADI não pôde ser consultado (en não confirmado).")
    R.sec("  INA350: ganho fixo 30 — a folga é o que sobra com os mesmos 10 mV de meia-célula.")
    R.sec()

    # ---- capacitância de entrada: catálogo x conservador ----------------------
    metricas_cin = []
    for cin in (3e-12, 9e-12):
        gd = ganho_saida(monta("INA333", 11.0, "dif", cin=cin), 60.0)
        gc = ganho_saida(monta("INA333", 11.0, "cm", cin=cin), 60.0)
        ac = simulador(monta("INA333", 11.0, "cm", cin=cin)).ac(
            start_frequency=60 @ u_Hz, stop_frequency=60 @ u_Hz, number_of_points=1, variation="lin")
        vc = abs(complex(np.array(ac["corpo"])[0]))
        metricas_cin.append((cin, 20 * math.log10(gd / (gc / vc))))
    R.sec("Capacitância de entrada do INA333 (catálogo 3 pF; simulação conservadora 9 pF):")
    for cin, cm in metricas_cin:
        R.sec(f"  {cin*1e12:.0f} pF -> CMRR efetivo em 60 Hz = {cm:.1f} dB")
    R.sec()

    # ---- Parte B --------------------------------------------------------------
    R.sec("PARTE B — GANHO DO INA333 E MONTE CARLO (20 000 montagens sorteadas)")
    linhas, dados_mc = [], {}
    for g in (11.0, 21.0, 31.0, 51.0):
        p_sat, off999, off = monte_carlo(g)
        dados_mc[g] = off
        rg = rg_de_g(g)
        linhas.append([f"{g:.0f}", f"{rg/1e3:.2f} k", f"{off999*1e3:.1f}",
                       f"{p_sat*100:.2f} %"])
    R.tabela(["G", "RG", "|offset| 99,9 % (mV RTI)", "montagens que saturam"], linhas)
    R.sec()
    R.sec("  Sensibilidade à dispersão da meia-célula (σ por eletrodo; 5 mV = Ag/AgCl bem clorado,")
    R.sec("  20 mV = eletrodo mal preparado ou aço inox) — % de montagens que saturam:")
    linhas = []
    for sig in (5e-3, 10e-3, 20e-3):
        linhas.append([f"{sig*1e3:.0f} mV"] + [f"{monte_carlo(g, sigma_hc=sig)[0]*100:.2f} %"
                                              for g in (11.0, 21.0, 31.0, 51.0)])
    R.tabela(["σ meia-célula", "G = 11", "G = 21", "G = 31", "G = 51"], linhas)
    R.sec("  Satura = |offset + 15 mV de sinal| × G passa da meia faixa (1,61 V).")
    R.sec("  O ganho que falta depois (até ~1000 no total) é dado pelo PGA do ADC (bloco S4),")
    R.sec("  que trabalha sobre a diferença AIN0 - AIN1 e não satura com o offset se o PGA for")
    R.sec("  escolhido pelo offset medido na hora da instalação.")
    R.sec()

    # ---- Leitura ---------------------------------------------------------------
    R.sec("LEITURA")
    i3 = res["INA333"]
    R.sec(f"  * CMRR efetivo igual em todos (±{max(r['cmrr'] for r in res.values()) - min(r['cmrr'] for r in res.values()):.1f} dB):")
    R.sec("    o limite é o desbalanço dos eletrodos com a capacitância de entrada, não o chip.")
    R.sec(f"  * Com a rede de 220 V e sem gaiola, o erro é de {i3['erro_sem']*1e3:.1f} mV de pico RTI;")
    R.sec(f"    com a gaiola (hipótese de 40 dB), {i3['erro_com']*1e6:.0f} µV. A gaiola continua necessária.")
    R.sec("  * O INA350 (US$ 0,40) é o mais barato e tem I_B de 0,65 pA, mas o ganho fixo")
    R.sec("    de 30 come a folga com eletrodos ruins: com σ = 20 mV de meia-célula, ~19 %")
    R.sec("    das montagens saturariam (Parte B, G = 31).")
    R.sec("  * G = 11 é o único ganho que não satura em nenhuma das dispersões testadas.")
    R.sec("    G = 21 só seria seguro com eletrodos Ag/AgCl bem clorados. Como o ruído do ADC")
    R.sec("    já fica abaixo do piso do eletrodo com G = 11 (bloco S4), subir o ganho não")
    R.sec("    compra nada: G = 11 fica.")
    R.grava()

    # ---- Figura: distribuição do offset x limite de cada ganho ----------------
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    off = dados_mc[11.0] * 1e3
    ax.hist(off, bins=120, color="#1F497D", alpha=0.8)
    for g, cor in ((11, "green"), (21, "orange"), (31, "red"), (51, "purple")):
        lim = ((P.VA / 2 - 0.05) / g - 15e-3) * 1e3
        ax.axvline(lim, color=cor, ls="--", label=f"limite G = {g}")
        ax.axvline(-lim, color=cor, ls="--")
    ax.set_xlabel("Offset DC referido à entrada (mV)")
    ax.set_ylabel("Montagens")
    ax.legend(fontsize=8)
    fig_salva(fig, "S2_monte_carlo_offset")


if __name__ == "__main__":
    main()
