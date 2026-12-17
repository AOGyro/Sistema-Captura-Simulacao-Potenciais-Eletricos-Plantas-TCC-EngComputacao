# -*- coding: utf-8 -*-
"""
A1 — PROTEÇÃO DE SOBRETENSÃO DO PAINEL SOLAR
=============================================

O que este bloco faz
  Um diodo de supressão (TVS) fica em paralelo com a entrada do carregador
  MCP73871. Se a tensão do painel subir demais, o diodo conduz e segura a tensão.

O problema que ele tenta resolver
  O MCP73871 funciona até 6,0 V na entrada e aguenta no máximo 7,0 V (máximo
  absoluto) [DS20002090E]. Um painel "de 5 V" tem tensão de circuito aberto (Voc)
  acima disso quando está frio, e circuito aberto acontece todo dia: quando a
  bateria enche, o carregador para de puxar corrente.

Pergunta do projeto (BOM verificada, 27/09): o SMAJ5.0A grampeia em 9,2 V no
catálogo — isso protege com um painel de 1 W?
  Resposta curta: os 9,2 V são a 43,5 A (um raio). Com os 0,22 A de um painel de
  1 W o diodo fica perto da sua tensão de ruptura (6,40 a 7,00 V). A simulação
  abaixo mostra onde a entrada fica de fato.

Modelos
  * Painel: modelo de um diodo calibrado para um painel genérico de 1 W / 5 V
    (Voc 6,18 V, Vmp 4,97 V, Isc 0,22 A a 25 °C; -0,33 %/°C) [HIP: nenhum painel
    específico está na BOM; valores típicos de painéis de 1 W].
  * SMAJ5.0A (MDD, C113952): ruptura 6,40–7,00 V a 10 mA; 9,2 V a 43,5 A;
    fuga até 800 µA a 5,0 V [DS MDD Rev 2025A6]. Joelho modelado com NBV = 4 [HIP].
  * SMAJ6.0A: ruptura 6,67–7,37 V [mesmo DS].
  * Zener 5,6 V / 1,5 W (1SMA5919B): 5,6 V ±5 % a 66,9 mA, Zzt = 2 Ω [DS onsemi 1SMA59xxB].

Como rodar:   python A1_protecao_painel.py
"""

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from comum.ambiente import Circuit, simulador, Relatorio, fig_salva, MODELOS_LIB, OPCOES

VIN_OPERACAO = 6.0          # V  MCP73871: máximo de operação [DS20002090E]
VIN_ABSOLUTO = 7.0          # V  MCP73871: máximo absoluto [DS20002090E]

# Protetores comparados: (nome, linha(s) SPICE entre 'vin' e 0)
def protetor(nome):
    if nome == "nenhum":
        return []
    if nome.startswith("SMAJ5.0A"):
        bv = 6.40 if "mín" in nome else 7.00
        return [f".model DT D(IS=1e-12 BV={bv} IBV=10m NBV=4 RS=0.057)", "Dtvs 0 vin DT"]
    if nome.startswith("SMAJ6.0A"):
        bv = 6.67 if "mín" in nome else 7.37
        return [f".model DT D(IS=1e-12 BV={bv} IBV=10m NBV=4 RS=0.064)", "Dtvs 0 vin DT"]
    if nome.startswith("zener"):
        bv = 5.32 if "mín" in nome else 5.88
        return [f".model DZ D(IS=1e-12 BV={bv} IBV=66.9m NBV=1.5 RS=2)", "Dz 0 vin DZ"]
    raise ValueError(nome)


PROTETORES = ["nenhum", "SMAJ5.0A (ruptura mín 6,40)", "SMAJ5.0A (ruptura máx 7,00)",
              "SMAJ6.0A (ruptura mín 6,67)", "SMAJ6.0A (ruptura máx 7,37)",
              "zener 5,6 V (mín 5,32)", "zener 5,6 V (máx 5,88)"]


def ponto(prot, tcel, g, i_carga):
    """Tensão na entrada do carregador e corrente no protetor.
    i_carga = corrente que o carregador puxa (0,3 mA = bateria cheia, só o repouso)."""
    c = Circuit("A1")
    L = [OPCOES, f".include {MODELOS_LIB}",
         f"Xpv vin 0 painel_pv g={g} tcel={tcel}",       # painel
         f"Icarga vin 0 dc {i_carga}"] + protetor(prot)  # carregador como carga de corrente
    c.raw_spice = "\n".join(L) + "\n"
    op = simulador(c).operating_point()
    v = float(np.array(op.nodes["vin"]).ravel()[0])
    return v


def main():
    R = Relatorio("A1_protecao_painel", "A1 — PROTEÇÃO DO PAINEL SOLAR (painel de 1 W, MCP73871)")
    R.sec(f"Limites do MCP73871: operação até {VIN_OPERACAO} V; máximo absoluto {VIN_ABSOLUTO} V.")
    R.sec("Pior caso: bateria cheia (carregador puxa só 0,3 mA), céu limpo (1,1 sol), célula fria.")
    R.sec()
    linhas, curva = [], {}
    for prot in PROTETORES:
        for tcel in (0, 10, 25):
            v = ponto(prot, tcel, 1.1, 0.3e-3)
            estado = ("ok" if v <= VIN_OPERACAO else
                      ("acima da operação" if v <= VIN_ABSOLUTO else "ACIMA DO ABSOLUTO"))
            linhas.append([prot, f"{tcel} °C", f"{v:.2f}", estado])
            curva[(prot, tcel)] = v
    R.tabela(["protetor", "célula", "V na entrada (V)", "vs MCP73871"], linhas)
    R.sec()

    # --- potência no protetor quando segura o painel inteiro -----------------
    R.sec("Potência no protetor (painel inteiro desviado, 1,1 sol, 0 °C):")
    linhas = []
    for prot in PROTETORES[1:]:
        v = curva[(prot, 0)]
        v_sem = curva[("nenhum", 0)]
        # corrente do protetor = corrente do painel na tensão v (o carregador puxa ~0)
        i = corrente_painel(v, 0, 1.1)
        linhas.append([prot, f"{v:.2f}", f"{i*1e3:.0f}", f"{v*i:.2f}"])
    R.tabela(["protetor", "V (V)", "I (mA)", "P (W)"], linhas)
    R.sec("  SMAJ: 400 W em pulso de 10/1000 µs, mas ~1 W contínuo no encapsulamento SMA;")
    R.sec("  zener 1SMA5919B: 1,5 W contínuos a 25 °C [DS]. Horas de sol com a bateria cheia")
    R.sec("  exigem que o protetor aguente essa potência continuamente.")
    R.sec()

    # --- fuga roubando corrente de manhã cedo --------------------------------
    R.sec("Fuga do SMAJ5.0A em 5,0 V (até 800 µA [DS]) contra a corrente do painel com pouca luz:")
    linhas = []
    for g in (0.01, 0.05, 0.2, 1.0):
        isc = 0.22 * g
        linhas.append([f"{g*1000:.0f} W/m²", f"{isc*1e3:.1f}", f"{0.8/isc/1e3*100 if isc else 0:.1f} %"])
    R.tabela(["irradiância", "Isc do painel (mA)", "fuga máx / Isc"], linhas)
    R.sec()

    R.sec("LEITURA")
    R.sec(f"  * Sem protetor, o painel frio em aberto chega a {curva[('nenhum', 0)]:.2f} V: acima dos 6,0 V de")
    R.sec("    operação, abaixo dos 7,0 V absolutos. Não queima, mas o MCP73871 sai da faixa garantida.")
    R.sec(f"  * SMAJ5.0A: com ruptura no mínimo (6,40 V) segura em {curva[('SMAJ5.0A (ruptura mín 6,40)', 0)]:.2f} V;")
    R.sec(f"    com ruptura no máximo (7,00 V) nem conduz ({curva[('SMAJ5.0A (ruptura máx 7,00)', 0)]:.2f} V). Em nenhum")
    R.sec("    caso ele traz a entrada para dentro dos 6,0 V — ele protege contra surtos (raios,")
    R.sec("    cabo longo), não contra o Voc do painel. Os 9,2 V do catálogo são a 43,5 A.")
    zmin, zmax = curva[('zener 5,6 V (mín 5,32)', 0)], curva[('zener 5,6 V (máx 5,88)', 0)]
    R.sec(f"  * Zener de 5,6 V/1,5 W: segura entre {zmin:.2f} e {zmax:.2f} V conforme a tolerância —")
    R.sec("    só a peça do lado baixo da tolerância fica dentro dos 6,0 V — e dissipa 0,8 a 1,1 W")
    R.sec("    o tempo todo em que a bateria está cheia ao sol. Não compensa.")
    fator = curva[('nenhum', 0)] / curva[('nenhum', 25)] * 6.18 / 6.18
    voc_max = VIN_OPERACAO / (curva[('nenhum', 0)] / 6.18)
    R.sec("  * Recomendação: manter o SMAJ5.0A contra surtos E especificar o painel pelo Voc.")
    R.sec(f"    Frio (0 °C) e céu limpo multiplicam o Voc de catálogo por {curva[('nenhum', 0)]/6.18:.3f};")
    R.sec(f"    para ficar em 6,0 V o painel precisa de Voc <= {voc_max:.2f} V a 25 °C. O item de BOM do")
    R.sec("    painel deve dizer isso (painéis '5 V / 1 W' comuns têm Voc de 6,0 a 6,5 V).")
    R.grava()

    # figura: curva I-V do painel e linhas de limite
    fig, ax = plt.subplots(figsize=(6, 3.6))
    for tcel, cor in ((0, "#1F497D"), (25, "green"), (45, "orange")):
        v = np.linspace(0, 7, 300)
        ax.plot(v, [corrente_painel(x, tcel, 1.0) * 1e3 for x in v], color=cor, label=f"painel {tcel} °C")
    ax.axvline(VIN_OPERACAO, color="gray", ls="--", label="MCP73871: 6,0 V")
    ax.axvline(VIN_ABSOLUTO, color="red", ls="--", label="máx. absoluto 7,0 V")
    ax.set_ylim(0, 250)
    ax.set_xlabel("Tensão do painel (V)")
    ax.set_ylabel("Corrente (mA)")
    ax.legend(fontsize=7)
    fig_salva(fig, "A1_painel_iv")


_cache = {}


def corrente_painel(v, tcel, g):
    """Corrente do painel numa tensão imposta (curva I-V), por varredura DC."""
    chave = (tcel, g)
    if chave not in _cache:
        c = Circuit("iv")
        c.raw_spice = f"{OPCOES}\n.include {MODELOS_LIB}\nXp p 0 painel_pv g={g} tcel={tcel}\nVl p 0 dc 0\n"
        dc = simulador(c).dc(Vl=slice(0, 7.5, 0.005))
        _cache[chave] = (np.array(dc.sweep), np.array(dc.branches["vl"]))
    vv, ii = _cache[chave]
    return float(np.interp(v, vv, ii))


if __name__ == "__main__":
    main()
