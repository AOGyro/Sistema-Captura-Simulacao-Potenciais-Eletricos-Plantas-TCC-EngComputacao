# -*- coding: utf-8 -*-
"""
A2 + A3 — CARREGADOR MCP73871 COM PAINEL SOLAR: O PINO VPCC
============================================================

O que o bloco faz
  O MCP73871 carrega a célula de lítio a partir do painel e, ao mesmo tempo,
  alimenta o resto do circuito ("power path"). O pino VPCC mede a tensão de
  entrada por um divisor: se ela cair abaixo de um limite, o chip REDUZ a
  corrente de carga em vez de deixar o painel "desabar". É um seguidor de
  máxima potência (MPPT) rudimentar, de graça [DS20002090E §4.12].

O que este roteiro compara
  1. VPCC ligado ao IN (desabilitado — o que fazem quase todos os projetos de
     referência, pensados para fonte de parede) contra VPCC com divisor.
  2. Três divisores: 274 k/100 k (4,60 V), 301 k/100 k (4,93 V, projeto) e
     324 k/100 k (5,22 V), porque o ponto de máxima potência do painel cai
     quando ele esquenta ao sol.
  Em várias irradiâncias, temperaturas de célula do painel e tensões de bateria.

Modelo do MCP73871 (comportamental, só o que importa aqui) [HIP, documentado]:
  * corrente de carga programada 500 mA (RPROG1 = 2 kΩ -> 1000 V / 2 kΩ) [BOM];
  * limite de entrada de 500 mA (PROG2 em nível alto) [DS];
  * transistor de carga com 0,35 Ω em queda [HIP; o DS não dá esse número];
  * VPCC: limiar 1,23 V [DS]; a corrente de carga cai linearmente de 100 % a 0 %
    quando V(IN) desce 50 mV abaixo do ponto ajustado [HIP: forma da regulação];
  * o sistema consome 20 mA do IN enquanto houver sol [roteiro de energia, média].
  O painel é o mesmo do bloco A1 (1 W, Vmp 4,97 V a 25 °C).

Como rodar:   python A2_A3_carregador_vpcc.py
"""

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from comum.ambiente import Relatorio, fig_salva
from A1_protecao_painel import corrente_painel   # curva I-V do painel (SPICE)

I_PROG = 0.5          # A  corrente de carga programada
I_ENT_MAX = 0.5       # A  limite de corrente de entrada
R_QUEDA = 0.35        # Ω  transistor de carga em queda [HIP]
I_SIS = 0.020         # A  consumo do sistema durante o dia
V_REF_VPCC = 1.23     # V  limiar interno do VPCC [DS]
DV_REG = 0.05         # V  faixa de regulação do VPCC [HIP]

DIVISORES = {"VPCC = IN (desligado)": None,
             "258k/100k (4,40 V)": 258e3,
             "261k/100k (4,44 V, KiCad)": 261e3,      # 258 k não é valor comercial (E96 tem 261 k)
             "274k/100k (4,60 V)": 274e3,
             "301k/100k (4,93 V, projeto)": 301e3,
             "324k/100k (5,22 V)": 324e3}


def i_carga_pedida(vin, vbat, v_alvo):
    """Corrente que o MCP73871 tenta pôr na bateria para uma tensão de entrada vin.
    Programada (500 mA), limitada pela entrada (500 mA - sistema), pela queda do
    transistor ((vin - vbat)/0,35 Ω) e cortada pelo VPCC abaixo de v_alvo."""
    fator_vpcc = 1.0 if v_alvo is None else min(1.0, max(0.0, (vin - v_alvo) / DV_REG))
    return max(0.0, min(I_PROG, I_ENT_MAX - I_SIS, (vin - vbat) / R_QUEDA, I_PROG * fator_vpcc))


def carga(r_topo, g, tcel, vbat):
    """Ponto de equilíbrio: a corrente do painel (curva I-V simulada no SPICE) tem de
    ser igual ao que o carregador puxa (sistema + carga). Resolvido por bissecção na
    tensão de entrada — mais robusto que pôr min/max aninhados dentro do SPICE, que
    não convergiu (testado em 27/09/2026).
    Devolve (corrente na bateria em A, tensão do painel em V)."""
    v_alvo = None if r_topo is None else V_REF_VPCC * (1 + r_topo / 100e3)
    lo, hi = vbat, 7.5                                   # a entrada nunca fica abaixo da bateria
    f = lambda v: corrente_painel(v, tcel, g) - I_SIS - i_carga_pedida(v, vbat, v_alvo)
    if f(lo) < 0:                                        # nem na tensão da bateria o painel dá o sistema
        return 0.0, lo
    for _ in range(60):
        m = (lo + hi) / 2
        if f(m) > 0:
            lo = m
        else:
            hi = m
    v = (lo + hi) / 2
    return i_carga_pedida(v, vbat, v_alvo), v


def main():
    R = Relatorio("A2_A3_carregador_vpcc", "A2 + A3 — MCP73871 COM PAINEL DE 1 W: EFEITO DO VPCC")
    R.sec(f"Carga programada {I_PROG*1e3:.0f} mA; sistema {I_SIS*1e3:.0f} mA; bateria como fonte fixa.")
    R.sec("Corrente de carga (mA) que chega à bateria e, entre parênteses, a tensão do painel (V).")
    R.sec()
    linhas, res = [], {}
    for tcel in (25, 45, 60):
        for g in (0.2, 0.5, 1.0):
            for vbat in (3.6, 4.0):
                linha = [f"{tcel} °C", f"{g*1000:.0f}", f"{vbat:.1f}"]
                for nome, rt in DIVISORES.items():
                    i, v = carga(rt, g, tcel, vbat)
                    res[(nome, tcel, g, vbat)] = i
                    linha.append(f"{i*1e3:.0f} ({v:.2f})")
                linhas.append(linha)
    R.tabela(["painel", "W/m²", "Vbat"] + list(DIVISORES.keys()), linhas)
    R.sec()

    # --- ganho médio de cada divisor sobre "desligado" -----------------------
    R.sec("Carga média nas 18 condições acima (mesmo peso para cada uma):")
    base = np.mean([v for k, v in res.items() if k[0] == "VPCC = IN (desligado)"])
    for nome in DIVISORES:
        m = np.mean([v for k, v in res.items() if k[0] == nome])
        R.sec(f"  {nome:30s} {m*1e3:7.1f} mA   ({(m/base-1)*100:+.1f} % vs desligado)")
    R.sec()
    R.sec("Folga mínima entre a entrada e a bateria (V) — quanto menor, mais perto do comparador")
    R.sec("que desliga o carregador e do liga-desliga; bateria de 3,6 a 4,2 V, 25 a 60 °C, 20 a 110 %")
    R.sec("de irradiância (quando o painel não sustenta nem o sistema, o carregador para de carregar")
    R.sec("e a folga não se aplica):")
    for nome, rt in DIVISORES.items():
        folgas = []
        for tcel in (25, 45, 60):
            for g in (0.2, 0.5, 0.8, 1.1):
                for vbat in (3.6, 3.9, 4.2):
                    i, v = carga(rt, g, tcel, vbat)
                    if i > 0:
                        folgas.append(v - vbat)
        R.sec(f"  {nome:30s} {min(folgas):.3f} V" if folgas else f"  {nome:30s} sem carga")
    R.sec()
    R.sec("LEITURA")
    R.sec("  * Resultado contra a intuição: DESLIGAR o VPCC dá MAIS corrente de carga. O MCP73871")
    R.sec("    é um carregador LINEAR: a corrente que entra do painel é a mesma que sai para a")
    R.sec("    bateria; a diferença de tensão vira calor no chip. Então o que importa é a CORRENTE")
    R.sec("    do painel, que é máxima perto do curto-circuito, não a potência. Segurar o painel no")
    R.sec("    ponto de máxima potência (4,9 V) só joga fora a sobra de tensão como calor. MPPT só")
    R.sec("    rende com conversor chaveado (que troca tensão por corrente).")
    R.sec("  * O preço de desligar: a entrada fica só 10 a 70 mV acima da bateria (tabela). Os")
    R.sec("    carregadores têm um comparador que desliga o chip quando a entrada se aproxima da")
    R.sec("    bateria; perto desse limiar o carregador pode ligar e desligar sem parar ('hiccup').")
    R.sec("    É para isso que o VPCC serve de fato: impedir o colapso da entrada, não maximizar potência.")
    R.sec("  * Escolha recomendada: o alvo MAIS BAIXO que ainda fica com folga acima da bateria")
    R.sec("    cheia (4,2 V): 258 k/100 k -> 4,40 V. Colhe mais que o 4,93 V de projeto em todas as")
    R.sec("    condições e mantém ~0,2 V de folga contra o hiccup. O limiar exato do comparador")
    R.sec("    de repouso deve ser conferido no datasheet do MCP73871 (não acessível daqui).")
    R.sec("  * No KiCad ficou 261 k/100 k (4,44 V), valor comercial da série E96: ver a média acima.")
    R.sec("    A folga mínima entre a entrada e a bateria, com esse divisor, está na tabela abaixo.")
    R.sec("  * Isso corrige a Seção 5.4.3 da monografia, que trata o VPCC como MPPT.")
    R.grava()

    # figura: carga x irradiância, 45 °C, bateria 3,8 V
    fig, ax = plt.subplots(figsize=(6.2, 3.6))
    gs = np.linspace(0.05, 1.1, 22)
    for nome, rt in DIVISORES.items():
        ax.plot(gs * 1000, [carga(rt, g, 45, 3.8)[0] * 1e3 for g in gs], label=nome)
    ax.set_xlabel("Irradiância (W/m²), painel a 45 °C, bateria 3,8 V")
    ax.set_ylabel("Corrente de carga (mA)")
    ax.legend(fontsize=7)
    ax.grid(alpha=0.3)
    fig_salva(fig, "A2_vpcc_carga")


if __name__ == "__main__":
    main()
