# -*- coding: utf-8 -*-
"""
S1 — ELETRODOS, CABO E PROTEÇÃO DE ENTRADA
===========================================

O que este bloco faz no circuito real
  O sinal da planta sai pelos eletrodos, passa pelo cabo, por um resistor de
  proteção (R1, R2) e chega às entradas do amplificador (bloco S2). Junto do
  amplificador, dois diodos por linha (BAV199) ligam a entrada aos trilhos da
  ilha: se alguém encostar um fio com tensão ou der um choque de eletricidade
  estática, o diodo conduz e desvia a corrente.

O que este roteiro compara
  1. Diodo de proteção: nenhum, BAV199, BAS416, BAV99, 1N4148
     -> quanto a FUGA do diodo desloca a tensão medida (erro DC)
     -> quanto a CAPACITÂNCIA do diodo piora a rejeição da rede (CMRR)
  2. Resistor de proteção: 0, 10 k, 47 k, 100 k, 330 k, 1 MΩ
     -> ruído que ele soma e corrente de falta que ele permite
  3. Descarga eletrostática (ESD, modelo do corpo humano de 2 e 8 kV)
     -> quanta corrente chega ao pino do amplificador, com e sem um resistor
        de separação entre o diodo e o pino

Como rodar:   python S1_eletrodo_protecao.py
Saída:        resultados/S1_eletrodo_protecao.txt  e  figuras/S1_*.png
"""

import math                                   # raiz, log, pi
import numpy as np                            # vetores
import matplotlib                             # gráficos
matplotlib.use("Agg")                         # desenha em arquivo, sem abrir janela
import matplotlib.pyplot as plt

from comum.ambiente import (Circuit, simulador, ruido_rti, Relatorio, fig_salva,
                            OPCOES, u_Hz, u_s)
from comum import parametros as P             # todos os números com fonte

# ---------------------------------------------------------------------------
# Opções comparadas
# ---------------------------------------------------------------------------
DIODOS = ["nenhum", "BAV199", "BAS416", "BAV99", "1N4148"]
RESISTORES = [0.0, 10e3, 47e3, 100e3, 330e3, 1e6]     # Ω

# Modelos SPICE dos diodos para a CONDUÇÃO DIRETA (ESD). Ajustados aos pontos
# de catálogo VF(IF). A fuga reversa é tratada à parte (ver fuga_na_tensao).
#   BAV199/BAS416: VF <= 1,0 V a 10 mA e 1,25 V a 150 mA  [DS Nexperia]
#   BAV99:         VF <= 855 mV a 10 mA, 1,25 V a 150 mA  [DS Nexperia]
#   1N4148:        modelo SPICE clássico (IS=2,52 nA, N=1,752, RS=0,568 Ω)
MODELOS_D = {
    "BAV199": ".model D_BAV199 D(IS=2.8e-10 N=2.0 RS=0.4 CJO=2p BV=85)",
    "BAS416": ".model D_BAS416 D(IS=2.8e-10 N=2.0 RS=0.4 CJO=2p BV=85)",
    "BAV99":  ".model D_BAV99 D(IS=2.5e-9 N=1.75 RS=0.6 CJO=1.5p BV=100)",
    "1N4148": ".model D_1N4148 D(IS=2.52e-9 N=1.752 RS=0.568 CJO=4p BV=100)",
}
# Diodo de proteção INTERNO do amplificador. O datasheet do INA333 não publica
# esse diodo; usamos uma junção de silício pequena típica [HIP]:
MODELO_D_INTERNO = ".model D_INT D(IS=1e-15 N=1.0 RS=20)"


def fuga_na_tensao(diodo, v, qual="max", temp_c=25.0):
    """Fuga reversa do diodo na tensão v (V), a partir do valor de catálogo.

    O catálogo dá a fuga numa tensão alta (20 a 75 V). Aqui o diodo fica com
    ~1,66 V reversos (metade do trilho). Duas correções, ambas HIPÓTESES
    usuais de física de junção:
      * fuga por geração ∝ largura da região de depleção ∝ √V
      * fuga dobra a cada 10 °C
    """
    d = P.DIODOS[diodo]
    ir = d["ir_typ"] if qual == "typ" else d["ir_max"]
    if ir is None:
        return None                                   # catálogo não informa
    return ir * math.sqrt(v / d["vr_ensaio"]) * 2 ** ((temp_c - 25.0) / 10.0)


# ---------------------------------------------------------------------------
# Montagem do circuito do bloco
# ---------------------------------------------------------------------------
def monta(r_prot=100e3, diodo="BAV199", excita="dif", c_rede=P.C_REDE_PLANTA_SEM_GAIOLA,
          fuga=None, c_entrada=P.C_ENTRADA_SIMULADA, carga=True, ref_passivo=True):
    """Devolve o circuito do bloco S1 terminado numa carga igual à entrada
    do INA333 (100 GΩ ‖ c_entrada por linha).

    carga  = True   -> termina em 100 GΩ ‖ c_entrada (sozinho); False -> nós livres
    excita = 'dif'  -> 1 V AC entre os dois eletrodos (sinal da planta)
             'cm'   -> 1 V AC na rede elétrica (interferência de modo comum)
    fuga   = (i_pos, i_neg) correntes injetadas nos nós de entrada (A), ou None
    """
    c = Circuit("S1")
    L = [OPCOES]                                      # opções numéricas finas
    # --- trilhos da ilha: VA e terra (o terra da ilha é o nó 0 aqui) ---
    L.append(f"Vva va 0 dc {P.VA}")
    L.append(f"Vvref vref 0 dc {P.VREF}")
    # --- rede elétrica acoplada ao corpo da planta ---
    L.append(f"Vrede rede 0 dc 0 ac {1 if excita == 'cm' else 0} "
             f"sin(0 {P.REDE_VPICO:.1f} {P.REDE_F})")
    L.append(f"Crede rede corpo {c_rede:.4g}")
    L.append(f"Cterra corpo 0 {P.C_PLANTA_TERRA:.4g}")
    # --- sinal da planta: diferença entre os dois pontos de medição ---
    L.append(f"Vsig quente corpo dc 0 ac {1 if excita == 'dif' else 0}")
    # --- eletrodos (Randles): Rs em série com (Rct ‖ Cdl) + meia-célula ---
    for nome, no_planta, e in (("p", "quente", P.ELETRODO_POS), ("n", "corpo", P.ELETRODO_NEG)):
        L.append(f"Rs{nome} {no_planta} x{nome} {e['rs']:.4g}")
        L.append(f"Rct{nome} x{nome} y{nome} {e['rct']:.4g}")
        L.append(f"Cdl{nome} x{nome} y{nome} {e['cdl']:.4g}")
        L.append(f"Vhc{nome} y{nome} el{nome} dc {e['vhc']}")
    # --- eletrodo de referência: liga o corpo a VREF (sem acionamento ativo aqui) ---
    #     (ref_passivo=False deixa o nó 'corpo' livre para o acionamento ativo do S3)
    if ref_passivo:
        L.append(f"Rref corpo vref {P.R_ELETRODO_REF:.4g}")
    # --- cabo: uma seção pi (a 60 Hz o cabo é "curto": 1 seção basta) ---
    lc = P.CABO_COMPRIMENTO
    for nome in ("p", "n"):
        L.append(f"Rc{nome} el{nome} lc{nome} {P.CABO_R_POR_M*lc:.4g}")
        L.append(f"Lc{nome} lc{nome} ca{nome} {P.CABO_L_POR_M*lc:.4g}")
        L.append(f"Cca{nome} ca{nome} 0 {P.CABO_C_TERRA_POR_M*lc:.4g}")
    L.append(f"Ccab cap can {P.CABO_C_ENTRE_POR_M*lc:.4g}")
    # --- resistor de proteção (0 Ω vira 1 mΩ para não criar laço de fontes) ---
    for nome in ("p", "n"):
        L.append(f"Rprot{nome} ca{nome} in{nome} {max(r_prot, 1e-3):.4g}")
    # --- diodos de proteção em operação normal (reversamente polarizados) ---
    # Em repouso o diodo não conduz; o que ele faz no circuito é:
    #   (a) somar capacitância (Cd) entre a entrada e os trilhos -> 2·Cd por linha;
    #   (b) vazar uma corrente pequena, com ruído "shot" de 2·q·I.
    # (b) é representado por um resistor R = 2·Vt / I_fuga, que tem exatamente o
    # ruído 2qI e a condutância incremental do diodo. Não usamos o modelo SPICE
    # do diodo aqui porque ele foi ajustado para a condução DIRETA (ESD) e erra
    # a fuga reversa em ordens de grandeza.
    if diodo != "nenhum":
        cd = P.DIODOS[diodo]["cd"]
        i_typ = fuga_na_tensao(diodo, P.VA - P.VREF, "typ") or \
            fuga_na_tensao(diodo, P.VA - P.VREF, "max")        # sem típico: usa o máximo
        r_shot = 2 * 0.02585 / i_typ                            # Vt = kT/q = 25,85 mV
        for nome in ("p", "n"):
            L.append(f"Cdsup{nome} in{nome} va {cd:.4g}")      # diodo de cima (até VA)
            L.append(f"Cdinf{nome} in{nome} 0 {cd:.4g}")       # diodo de baixo (até o terra)
            L.append(f"Rdsup{nome} in{nome} va {r_shot:.4g}")
            L.append(f"Rdinf{nome} in{nome} 0 {r_shot:.4g}")
    # --- fuga dos diodos, injetada como fonte de corrente (erro DC) ---
    if fuga:
        L.append(f"Ifp 0 inp dc {fuga[0]:.4g}")
        L.append(f"Ifn 0 inn dc {fuga[1]:.4g}")
    # --- carga: entrada do INA333 (100 GΩ ‖ C). carga=False deixa os nós inp/inn
    #     livres para o bloco S2 ligar ali o modelo completo do amplificador. ---
    for nome in (("p", "n") if carga else ()):
        L.append(f"Rin{nome} in{nome} vref 100e9")
        L.append(f"Cin{nome} in{nome} 0 {c_entrada:.4g}")
    c.raw_spice = "\n".join(L) + "\n"
    return c


def ganho_60hz(c):
    """|V(inp) - V(inn)| a 60 Hz para a excitação montada."""
    ac = simulador(c).ac(start_frequency=60 @ u_Hz, stop_frequency=60 @ u_Hz,
                         number_of_points=1, variation="lin")
    return abs(complex(np.array(ac["inp"])[0] - np.array(ac["inn"])[0]))


def cmrr_bloco(r_prot, diodo, c_rede=P.C_REDE_PLANTA_SEM_GAIOLA):
    """CMRR efetivo do bloco em 60 Hz e erro diferencial com a rede de 220 V.

    CMRR = ganho diferencial / (tensão diferencial que a rede produz ÷ tensão
    de modo comum que chega ao corpo da planta). Isso isola o que é culpa do
    DESBALANÇO (eletrodos, cabo, diodos), sem o amplificador."""
    gd = ganho_60hz(monta(r_prot, diodo, "dif"))
    c = monta(r_prot, diodo, "cm", c_rede)
    ac = simulador(c).ac(start_frequency=60 @ u_Hz, stop_frequency=60 @ u_Hz,
                         number_of_points=1, variation="lin")
    vdif = abs(complex(np.array(ac["inp"])[0] - np.array(ac["inn"])[0]))
    vcm = abs(complex(np.array(ac["corpo"])[0]) - P.VREF * 0)
    cmrr = 20 * math.log10(gd / (vdif / vcm))
    erro_rti_uv = vdif / gd * P.REDE_VPICO * 1e6      # µV de pico, com 311 V de pico
    return cmrr, erro_rti_uv


def erro_fuga(r_prot, diodo, qual, temp_c):
    """Erro DC diferencial (V) que a fuga dos diodos causa.

    Pior caso: numa linha o diodo de cima vaza e o de baixo não (corrente
    entra no nó); na outra, o contrário (corrente sai). Assim os dois erros
    se somam em vez de se cancelar."""
    v_rev = P.VA - P.VREF                            # ~1,66 V reversos em cada diodo
    i = fuga_na_tensao(diodo, v_rev, qual, temp_c)
    if i is None:
        return None
    # o circuito base é SEM os resistores de ruído dos diodos: a fuga entra só
    # pelas fontes de corrente, para que o erro dependa apenas do valor de fuga
    base = simulador(monta(r_prot, "nenhum", fuga=(0, 0))).operating_point()
    com = simulador(monta(r_prot, "nenhum", fuga=(+i, -i))).operating_point()
    d0 = float(base.nodes["inp"]) - float(base.nodes["inn"])
    d1 = float(com.nodes["inp"]) - float(com.nodes["inn"])
    return abs(d1 - d0)


def ruido_bloco(r_prot, diodo="BAV199"):
    """Ruído RTI do bloco, 1 mHz a 10 Hz (eletrodos + cabo + resistor + diodos)."""
    return ruido_rti(monta(r_prot, diodo, "dif"), "inp", "inn", "vsig", 1e-3, 10.0)


# ---------------------------------------------------------------------------
# ESD: modelo do corpo humano (HBM) — 100 pF carregado, descarregando por 1,5 kΩ
# ---------------------------------------------------------------------------
def esd(v_hbm, r_prot, r_sep, diodo="BAV199"):
    """Pico de corrente no pino do amplificador durante uma descarga HBM.

    O dedo encosta no conector do eletrodo (depois do cabo). r_sep é um
    resistor opcional entre o nó dos diodos e o pino do amplificador."""
    c = Circuit("S1_esd")
    L = [OPCOES.replace("reltol=1e-4", "reltol=1e-3"), MODELO_D_INTERNO]
    L.append(f"Vva va 0 dc {P.VA}")
    # capacitor de 100 pF já carregado a v_hbm (condição inicial) + 1,5 kΩ
    L.append(f"Chbm dedo 0 100p ic={v_hbm}")
    L.append("Rhbm dedo con 1.5k")
    L.append(f"Rprot con nd {max(r_prot, 1e-3):.4g}")
    if diodo != "nenhum":
        L.append(MODELOS_D[diodo])
        L.append(f"Dsup nd va D_{diodo}")
        L.append(f"Dinf 0 nd D_{diodo}")
    L.append(f"Rsep nd pino {max(r_sep, 1e-3):.4g}")
    # pino do amplificador: diodos internos para os trilhos + amperímetro (fonte de 0 V)
    L.append("Vamp pino pint dc 0")
    L.append("Dis pint va D_INT")
    L.append("Dii 0 pint D_INT")
    L.append("Rpin pint 0 100e9")
    c.raw_spice = "\n".join(L) + "\n"
    tr = simulador(c).transient(step_time=5e-9 @ u_s, end_time=40e-6 @ u_s,
                                use_initial_condition=True)
    i_pino = np.array(tr.branches["vamp"])            # corrente no pino (A)
    return float(np.max(np.abs(i_pino)))


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------
def main():
    R = Relatorio("S1_eletrodo_protecao", "S1 — ELETRODOS, CABO (par trançado 0,5 m) E PROTEÇÃO")
    R.sec(f"Rede: {P.REDE_VRMS:.0f} Vrms / {P.REDE_F:.0f} Hz ({P.REDE_VPICO:.1f} V de pico); "
          f"acoplamento à planta {P.C_REDE_PLANTA_SEM_GAIOLA*1e12:.0f} pF (sem gaiola)")
    R.sec(f"Eletrodos: Rs {P.ELETRODO_POS['rs']/1e6:.1f}/{P.ELETRODO_NEG['rs']/1e6:.1f} MΩ, "
          f"Rct {P.ELETRODO_POS['rct']/1e6:.0f}/{P.ELETRODO_NEG['rct']/1e6:.0f} MΩ (30 % de desbalanço)")
    R.sec(f"Carga: entrada do INA333, 100 GΩ ‖ {P.C_ENTRADA_SIMULADA*1e12:.0f} pF por linha")
    R.sec()

    # ---- 1. Diodos: fuga e capacitância -----------------------------------
    R.sec("1. DIODO DE PROTEÇÃO (resistor de proteção fixo em 100 kΩ)")
    R.sec("   Fuga levada de catálogo para 1,66 V reversos (∝ √V) e dobrando a cada 10 °C.")
    R.sec("   Erro DC = pior caso, fugas em sentidos opostos nas duas linhas.")
    R.sec("   Referência: o próprio INA333 causa 3,06 mV de erro pela sua I_B (200 pA × 15,3 MΩ).")
    linhas, res_diodo = [], {}
    for d in DIODOS:
        cm, err = cmrr_bloco(100e3, d)
        if d == "nenhum":
            e_t25 = e_m25 = e_m45 = 0.0
        else:
            e_t25 = erro_fuga(100e3, d, "typ", 25)
            e_m25 = erro_fuga(100e3, d, "max", 25)
            e_m45 = erro_fuga(100e3, d, "max", 45)
        f = lambda x: "n/d" if x is None else f"{x*1e3:.3f} mV"
        cd = "—" if d == "nenhum" else f"{P.DIODOS[d]['cd']*1e12:.1f}"
        nz = ruido_bloco(100e3, d)
        linhas.append([d, cd, f(e_t25), f(e_m25), f(e_m45), f"{nz*1e6:.3f}", f"{cm:.1f}", f"{err:.0f}"])
        res_diodo[d] = dict(cm=cm, err=err, typ=e_t25, max25=e_m25, max45=e_m45, ruido=nz)
    R.tabela(["diodo", "Cd (pF)", "erro fuga típ 25°C", "máx 25°C", "máx 45°C",
              "ruído (µVrms)", "CMRR 60Hz (dB)", "erro rede (µVpk)"], linhas)
    R.sec("   'máx' usa a fuga GARANTIDA do catálogo (limite de teste de produção a 20-75 V),")
    R.sec("   que fica muito acima do valor típico; é o pior caso possível, não o esperado.")
    R.sec("   'ruído' e 'CMRR' usam a fuga TÍPICA; BAV99 e 1N4148 não publicam típica, então")
    R.sec("   para eles entra a MÁXIMA (7-8 nA a 1,66 V) — por isso aparecem tão piores: a fuga")
    R.sec("   máxima equivale a um resistor de ~7 MΩ da entrada ao trilho, que desequilibra os eletrodos.")
    R.sec("   'erro rede' = tensão diferencial que a rede de 220 V produz nas entradas, sem gaiola.")
    R.sec()

    # ---- 2. Resistor de proteção -------------------------------------------
    R.sec("2. RESISTOR DE PROTEÇÃO (com BAV199)")
    base = ruido_bloco(0.0)
    linhas, res_r = [], {}
    for r in RESISTORES:
        n = ruido_bloco(r)
        i_falta = 5.0 / r if r > 0 else float("inf")
        cm, _ = cmrr_bloco(r, "BAV199")
        linhas.append([("0" if r == 0 else f"{r/1e3:g} k"), f"{n*1e6:.3f}",
                       f"{(n/base-1)*100:+.1f} %", f"{cm:.1f}",
                       "sem limite" if r == 0 else f"{i_falta*1e6:.1f} µA"])
        res_r[r] = n
    R.tabela(["R_prot", "ruído RTI (µVrms)", "vs sem R", "CMRR 60Hz (dB)", "falta de 5 V"], linhas)
    R.sec("   Ruído do bloco, 1 mHz a 10 Hz: eletrodos + cabo + resistores (o amplificador entra no S2).")
    R.sec()

    # ---- 3. ESD -------------------------------------------------------------
    R.sec("3. DESCARGA ELETROSTÁTICA (HBM: 100 pF / 1,5 kΩ) — corrente de pico no pino do INA")
    R.sec("   Limite do INA333: 10 mA contínuos em qualquer entrada [DS SBOS445C, máximos absolutos].")
    R.sec("   R_sep = resistor entre os diodos BAV199 e o pino do amplificador.")
    linhas = []
    for v in (2000, 8000):
        for rp in (10e3, 100e3):
            for rs_ in (0.0, 1e3, 10e3):
                for d in ("nenhum", "BAV199"):
                    ip = esd(v, rp, rs_, d)
                    linhas.append([f"{v/1000:.0f} kV", f"{rp/1e3:g} k", f"{rs_/1e3:g} k", d,
                                   f"{ip*1e3:.2f}", "OK" if ip < 10e-3 else "EXCEDE"])
    R.tabela(["HBM", "R_prot", "R_sep", "diodo", "I pino (mA)", "vs 10 mA"], linhas)
    R.sec()

    # ---- 4. Leitura --------------------------------------------------------
    R.sec("LEITURA (números acima)")
    bav, n41 = res_diodo["BAV199"], res_diodo["1N4148"]
    R.sec(f"  * Fuga típica do BAV199: {bav['typ']*1e6:.0f} µV de erro DC, "
          f"{bav['typ']/3.06e-3*100:.1f} % dos 3,06 mV que o")
    R.sec(f"    próprio INA333 causa. Fuga GARANTIDA: {bav['max25']*1e3:.0f} mV a 25 °C e "
          f"{bav['max45']*1e3:.0f} mV a 45 °C —")
    R.sec("    o catálogo só garante que ela fica abaixo de 5 nA a 75 V; o valor real a 1,66 V")
    R.sec("    é da ordem do típico. O 1N4148 e o BAV99 não têm fuga típica publicada, e o")
    R.sec(f"    máximo garantido ({n41['max25']*1e3:.0f} mV) saturaria a entrada: não servem aqui.")
    R.sec(f"  * Capacitância: CMRR do bloco sem diodo {res_diodo['nenhum']['cm']:.1f} dB, com BAV199 "
          f"{bav['cm']:.1f} dB, com 1N4148 {n41['cm']:.1f} dB (este com a fuga máxima).")
    R.sec("    Com fuga baixa, os 2 pF do BAV199 custam ~2 dB; quem manda no CMRR são os")
    R.sec("    eletrodos, o cabo e a entrada do INA. Um diodo que vaza nA desequilibra os")
    R.sec("    eletrodos e derruba o CMRR para ~24 dB — mais um motivo para o BAV199.")
    R.sec(f"  * Ruído: 100 kΩ soma {(res_r[100e3]/res_r[0]-1)*100:.1f} %; 1 MΩ soma "
          f"{(res_r[1e6]/res_r[0]-1)*100:.1f} %. 100 kΩ continua sendo a escolha.")
    R.sec("  * ESD: o BAV199 ligado direto no pino divide a corrente com o diodo interno do")
    R.sec("    chip; com R_prot = 100 kΩ isso basta em 2 kV, mas não em 8 kV. Um resistor de")
    R.sec("    separação de 1 kΩ entre o BAV199 e o pino leva a corrente do pino abaixo de 1 mA")
    R.sec("    em todos os casos, e seu ruído (4 nV/√Hz) é desprezível. Recomendação: somar")
    R.sec("    esse resistor ao esquemático. Observação: comparamos o PICO de uma descarga de")
    R.sec("    ~10 µs com o limite de 10 mA CONTÍNUOS do INA333 — critério conservador.")
    R.grava()

    # ---- Figura: ruído x resistor ------------------------------------------
    fig, ax = plt.subplots(figsize=(6, 3.6))
    rs = [r for r in RESISTORES if r > 0]
    ax.semilogx([r / 1e3 for r in rs], [res_r[r] * 1e6 for r in rs], "o-", color="#1F497D")
    ax.axhline(res_r[0] * 1e6, ls="--", color="gray", label="sem resistor")
    ax.set_xlabel("Resistor de proteção (kΩ)")
    ax.set_ylabel("Ruído RTI, 1 mHz–10 Hz (µVrms)")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()
    fig_salva(fig, "S1_ruido_vs_resistor")


if __name__ == "__main__":
    main()
