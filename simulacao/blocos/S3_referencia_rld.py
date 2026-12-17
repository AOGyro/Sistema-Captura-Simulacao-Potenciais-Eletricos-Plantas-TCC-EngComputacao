# -*- coding: utf-8 -*-
"""
S3 — REFERÊNCIA DE MEIA ESCALA (VREF) E ACIONAMENTO DO ELETRODO DE REFERÊNCIA
=============================================================================

O que este bloco faz
  U2A (meio MCP6002): o divisor Rd1/Rd2 (100 k/100 k) corta VA ao meio e o
  seguidor entrega VREF = 1,66 V com impedância baixa ao pino REF do INA333 e à
  entrada AIN1 do conversor (sem filtro RC desde 27/09/2026). Cd (1 µF) filtra o ruído do divisor.
  U2B (outra metade): "right-leg drive" (RLD). Lê a tensão de modo comum no meio
  do resistor de ganho do INA333, inverte com ganho -Rf/Rin = -10 e devolve pela
  planta através do eletrodo de referência. Resultado esperado: o corpo da planta
  é puxado para perto de VREF e a interferência de 60 Hz diminui.

Este é o primeiro bloco com MODELO OFICIAL DO FABRICANTE: o MCP6002 usa o
macromodelo da Microchip (MCP6001_MM_G), que roda no ngspice.

O que este roteiro compara
  Parte A — amplificador do seguidor de VREF: MCP6002 (modelo oficial),
            TLV9002, OPA2333, LMV358 (modelos comportamentais por datasheet)
              erro DC de VREF, ruído de VREF, ruído final da medida,
              estabilidade com capacitor ligado direto em VREF.
  Parte B — acionamento de referência em malha fechada (nunca simulado antes,
            item 10.18 do TASKS): sem RLD, RLD de projeto (Rf 1 M/Cf 1,5 n),
            e variações; com e sem gaiola.
              erro de rede, pico de ressonância do laço, excursão pedida ao
              amp-op e tensão de modo comum na entrada do INA333.

Como rodar:   python S3_referencia_rld.py
"""

import math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from comum.ambiente import (Circuit, simulador, ruido_rti, Relatorio, fig_salva,
                            MODELOS_LIB, MODELO_MCP6001, OPCOES, u_Hz, u_s)
from comum import parametros as P
import S2_amplificador as S2

G = 11.0                                  # ganho do INA333 (decidido no S2)
AMPOPS = ["MCP6002", "TLV9002", "OPA2333", "LMV358"]


# ---------------------------------------------------------------------------
# Amplificador operacional: oficial (MCP6002) ou comportamental (os demais)
# ---------------------------------------------------------------------------
def instancia(nome_ampop, ref, entp, entn, saida, vcc="va", vee="0", oficial=True):
    """Linha SPICE de um amp-op. MCP6002 usa o subcircuito oficial 'MCP6001'
    (pinos: +IN -IN V+ V- SAÍDA). Os outros usam 'ampop_beh' com os números
    do datasheet (parametros.AMPOP)."""
    if nome_ampop == "MCP6002" and oficial:
        return f"X{ref} {entp} {entn} {vcc} {vee} {saida} MCP6001"
    d = P.AMPOP[nome_ampop]
    return (f"X{ref} {entp} {entn} {vcc} {vee} {saida} ampop_beh aol=1e6 gbw={d['gbw']:.4g} "
            f"vos={d['vos']:.4g} ib={d['ib']:.4g} rn={P.rn_de_en(d['en']):.5g}")


def troca_vref_ideal(c, nome_ampop, c_carga=0.0, r_iso=0.0, oficial=True):
    """Tira a fonte ideal de VREF do circuito e põe o divisor + seguidor real.
    c_carga: capacitor ligado em VREF (ex.: um desacoplamento 'por hábito');
    r_iso: resistor de isolação entre o amp-op e esse capacitor."""
    velha = f"Vvref vref 0 dc {P.VREF}"
    assert velha in c.raw_spice
    novo = [f".include {MODELO_MCP6001}",
            f"Rd1 va vdiv {P.R_DIV_VREF:.4g}",          # divisor superior
            f"Rd2 vdiv 0 {P.R_DIV_VREF:.4g}",           # divisor inferior
            f"Cd vdiv 0 {P.C_DIV_VREF:.4g}",            # filtro do divisor (3,2 Hz)
            instancia(nome_ampop, "U2A", "vdiv", "vref", "vref", oficial=oficial)]   # seguidor
    if c_carga > 0:
        novo.append(f"Riso vref vcarga {max(r_iso, 1e-3):.4g}")
        novo.append(f"Ccarga vcarga 0 {c_carga:.4g}")
    c.raw_spice = c.raw_spice.replace(velha, "\n".join(novo))
    return c


def com_filtro(c):
    """Acrescenta a entrada do ADC: a medida final é V(adc) - V(vref), exatamente o
    que o ADS122C04 converte (AIN0 - AIN1). Desde 27/09/2026 NÃO há filtro RC
    (decisão do autor: filtragem só digital); AIN0 liga direto na saída do INA333.
    (O nome da função ficou por compatibilidade.)"""
    c.raw_spice += "Raa out adc 1m\nRadc adc vref 1e9\n"     # fio direto + entrada do ADC
    return c


# ---------------------------------------------------------------------------
# Parte A — seguidor de VREF
# ---------------------------------------------------------------------------
def parte_a(R):
    R.sec("PARTE A — SEGUIDOR DE VREF (divisor 100 k/100 k + Cd 1 µF + amp-op)")
    linhas, res = [], {}
    for amp in AMPOPS:
        c = troca_vref_ideal(com_filtro(S2.monta("INA333", G)), amp)
        op = simulador(c).operating_point()
        v = float(op.nodes["vref"])
        # ruído do próprio VREF (em relação ao terra), 1 mHz a 10 Hz.
        # ATENÇÃO: o modelo oficial da Microchip dá ruído absurdo no ngspice (~10 V/√Hz:
        # os resistores internos de 1 kΩ são amplificados ~10⁸ vezes). Para RUÍDO o
        # MCP6002 usa então o modelo comportamental com o en do datasheet (28 nV/√Hz);
        # o modelo oficial fica para ponto de operação, AC e transiente.
        c = troca_vref_ideal(com_filtro(S2.monta("INA333", G)), amp, oficial=False)
        an = simulador(c).noise(output_node="vref", ref_node="0", src="vsig", points=10,
                                start_frequency=1e-3 @ u_Hz, stop_frequency=10 @ u_Hz,
                                variation="dec")
        n_vref = float(np.array(an.nodes["onoise_total"]).ravel()[0])
        # ruído da MEDIDA (AIN0 - AIN1) referido à entrada
        n_med = ruido_rti(c, "adc", "vref", "vsig", 1e-3, 10.0)
        res[amp] = n_med
        linhas.append([amp, "oficial (DC)" if amp == "MCP6002" else "datasheet",
                       f"{(v - P.VREF)*1e3:+.2f}", f"{n_vref*1e6:.2f}", f"{n_med*1e6:.4f}"])
    R.tabela(["amp-op", "modelo", "erro VREF (mV)", "ruído VREF (µVrms)",
              "ruído da medida RTI (µVrms)"], linhas)
    R.sec("  O ruído de VREF entra igual no pino REF do INA e na entrada AIN1 do ADC, e o ADC")
    R.sec("  mede a DIFERENÇA: por isso ele quase some da medida (compare as duas últimas colunas).")
    R.sec("  O erro DC de VREF também se cancela na diferença; só desloca a folga da saída.")
    R.sec()

    # --- estabilidade: capacitor ligado direto em VREF (erro comum de projeto) ---
    R.sec("  Estabilidade do MCP6002 (modelo oficial) com capacitor em VREF — degrau de 10 mV:")
    linhas = []
    for cc, ri in ((0, 0), (10e-9, 0), (100e-9, 0), (1e-6, 0), (100e-9, 100), (1e-6, 100)):
        sobre = degrau_vref(cc, ri)
        linhas.append([("—" if cc == 0 else f"{cc*1e9:g} nF"), f"{ri:g} Ω",
                       f"{sobre:.1f} %"])
    R.tabela(["C em VREF", "R de isolação", "sobressinal"], linhas)
    R.sec("  Sobressinal acima de ~30 % indica margem de fase baixa (oscilação amortecida);")
    R.sec("  o jeito clássico de resolver é o resistor de isolação entre o amp-op e o capacitor.")
    R.sec()
    return res


def degrau_vref(c_carga, r_iso):
    """Aplica um degrau de 10 mV na entrada do seguidor e mede o sobressinal."""
    c = Circuit("degrau")
    L = [OPCOES.replace("reltol=1e-4", "reltol=1e-3"), f".include {MODELO_MCP6001}",
         f"Vva va 0 dc {P.VA}",
         f"Vin vin 0 pwl(0 {P.VREF} 10u {P.VREF} 10.01u {P.VREF+0.01})",
         "XU vin vref va 0 vref MCP6001"]
    if c_carga > 0:
        L += [f"Riso vref vc {max(r_iso, 1e-3):.4g}", f"Cc vc 0 {c_carga:.4g}"]
    c.raw_spice = "\n".join(L) + "\n"
    tr = simulador(c).transient(step_time=20e-9 @ u_s, end_time=200e-6 @ u_s)
    v = np.array(tr["vref"])
    t = np.array(tr.time)
    final = np.mean(v[t > 180e-6])
    return max(0.0, (np.max(v[t > 10e-6]) - final) / 0.01 * 100)


# ---------------------------------------------------------------------------
# Parte B — acionamento do eletrodo de referência (RLD) em malha fechada
# ---------------------------------------------------------------------------
def monta_rld(excita, c_rede, rld=None):
    """S1 + S2 + filtro + (opcional) RLD com o MCP6002 oficial.

    rld = None -> eletrodo de referência ligado a VREF por 10 MΩ (passivo, como antes)
    rld = dict(rin, rf, cf, r3) -> U2B inversor: cm -(Rin)-> nó '-' ; Rf ‖ Cf até a
          saída; saída -(R3)-> eletrodo de referência (10 MΩ) -> corpo da planta.
    """
    c = com_filtro(S2.monta("INA333", G, excita, c_rede, ref_passivo=(rld is None)))
    if rld:
        c.raw_spice += "\n".join([
            f".include {MODELO_MCP6001}",
            f"Rin cm rldn {rld['rin']:.4g}",            # entrada: modo comum do RG dividido
            f"Rf rldn rldo {rld['rf']:.4g}",            # ganho -Rf/Rin
            (f"Cf rldn rldo {rld['cf']:.4g}" if rld['cf'] else ""),   # polo que estabiliza
            "XU2B vref rldn va 0 rldo MCP6001",         # amp-op oficial
            f"R3 rldo refel {rld['r3']:.4g}",           # limita a corrente na planta
            f"Rrefel refel corpo {P.R_ELETRODO_REF:.4g}",   # o próprio eletrodo de referência
        ]) + "\n"
    return c


def medidas_rld(c_rede, rld):
    """Erro de rede RTI, modo comum na entrada do INA e excursão do RLD, a 60 Hz,
    com a rede real de 311 V de pico; e o pico de |V(corpo)/V(rede)| de 1 Hz a 100 kHz."""
    dif = simulador(monta_rld("dif", c_rede, rld)).ac(
        start_frequency=60 @ u_Hz, stop_frequency=60 @ u_Hz, number_of_points=1, variation="lin")
    gd = abs(complex(np.array(dif["adc"])[0] - np.array(dif["vref"])[0]))
    cm = simulador(monta_rld("cm", c_rede, rld)).ac(
        start_frequency=1 @ u_Hz, stop_frequency=100e3 @ u_Hz, number_of_points=40,
        variation="dec")
    f = np.array(cm.frequency)
    i60 = int(np.argmin(np.abs(f - 60)))
    gc = np.abs(np.array(cm["adc"]) - np.array(cm["vref"]))
    corpo = np.abs(np.array(cm["corpo"]))
    erro = gc[i60] / gd * P.REDE_VPICO                     # V de pico RTI
    vcm_in = np.abs(np.array(cm["inp"]))[i60] * P.REDE_VPICO   # modo comum na entrada (pico)
    exc = (np.abs(np.array(cm["rldo"]))[i60] * P.REDE_VPICO) if rld else 0.0
    # pico de ressonância: maior valor de corpo/rede comparado ao de 1 Hz x f (capacitivo puro)
    return dict(erro=erro, vcm=vcm_in, exc=exc, f=f, corpo=corpo)


def pico_relativo(m, m_passivo):
    """Maior amplificação que o RLD causa em relação ao eletrodo passivo, em dB, e
    em que frequência. > 0 dB = em alguma frequência o laço PIORA a interferência,
    sinal de margem de fase baixa (o laço 'tocando' perto da ressonância)."""
    razao = m["corpo"] / m_passivo["corpo"]
    i = int(np.argmax(razao))
    return 20 * math.log10(razao[i]), m["f"][i]


def parte_b(R):
    R.sec("PARTE B — ACIONAMENTO DO ELETRODO DE REFERÊNCIA (RLD) EM MALHA FECHADA")
    R.sec("  Ilha analógica com terra comum à terra (pior caso); rede de 220 V.")
    R.sec("  'excursão' = amplitude que o U2B precisaria entregar; ele só tem ±1,6 V em torno de VREF.")
    R.sec("  'modo comum' = amplitude de 60 Hz nas entradas do INA333, cuja faixa é 0,1 a 3,2 V.")
    variantes = [
        ("sem RLD (passivo, 10 MΩ a VREF)", None),
        ("RLD de projeto: Rf 1 M, Cf 1,5 n, R3 1 M", dict(rin=100e3, rf=1e6, cf=1.5e-9, r3=1e6)),
        ("RLD sem Cf", dict(rin=100e3, rf=1e6, cf=0, r3=1e6)),
        ("RLD Cf 150 p (polo em 1,06 kHz)", dict(rin=100e3, rf=1e6, cf=150e-12, r3=1e6)),
        ("RLD Cf 15 n (polo em 10,6 Hz)", dict(rin=100e3, rf=1e6, cf=15e-9, r3=1e6)),
        ("RLD ganho 100 (Rf 10 M, Cf 150 p)", dict(rin=100e3, rf=10e6, cf=150e-12, r3=1e6)),
        ("RLD com R3 = 100 k", dict(rin=100e3, rf=1e6, cf=1.5e-9, r3=100e3)),
    ]
    curvas = {}
    for cen, crede in (("SEM gaiola", P.C_REDE_PLANTA_SEM_GAIOLA),
                       ("COM gaiola", P.C_REDE_PLANTA_COM_GAIOLA)):
        R.sec(f"  {cen} ({crede*1e12:g} pF da rede à planta):")
        linhas = []
        base = medidas_rld(crede, None)
        for nome, rld in variantes:
            m = medidas_rld(crede, rld)
            curvas[(cen, nome)] = m
            pk, fpk = pico_relativo(m, base)
            ok_exc = "—" if not rld else ("cabe" if m["exc"] < 1.6 else "SATURA")
            ok_cm = "ok" if m["vcm"] < 1.5 else "FORA DA FAIXA"
            linhas.append([nome, f"{m['erro']*1e6:.1f}", f"{m['vcm']:.3f}", ok_cm,
                           ("—" if not rld else f"{m['exc']:.2f}"), ok_exc,
                           ("—" if not rld else f"{pk:+.1f} dB @ {fpk:.0f} Hz")])
        R.tabela(["variante", "erro rede µVpk RTI", "modo comum Vpk", "", "excursão Vpk", "",
                  "pior pico vs passivo"], linhas)
        R.sec()
    return curvas


def main():
    R = Relatorio("S3_referencia_rld", "S3 — VREF E ACIONAMENTO DO ELETRODO DE REFERÊNCIA")
    R.sec(f"VA = {P.VA:.2f} V; INA333 com G = {G:.0f} e RG dividido (2 × {S2.rg_de_g(G)/2/1e3:.2f} kΩ).")
    R.sec("MCP6002 com modelo OFICIAL da Microchip; demais amp-ops por datasheet.")
    R.sec()
    parte_a(R)
    curvas = parte_b(R)

    R.sec("LEITURA")
    s = curvas[("SEM gaiola", "sem RLD (passivo, 10 MΩ a VREF)")]
    sr = curvas[("SEM gaiola", "RLD de projeto: Rf 1 M, Cf 1,5 n, R3 1 M")]
    c = curvas[("COM gaiola", "sem RLD (passivo, 10 MΩ a VREF)")]
    cr = curvas[("COM gaiola", "RLD de projeto: Rf 1 M, Cf 1,5 n, R3 1 M")]
    R.sec(f"  * Sem gaiola e com a ilha no terra, a rede de 220 V põe {s['vcm']:.1f} V de pico de modo")
    R.sec("    comum nas entradas: muito além da faixa do INA333. O modelo linear ainda devolve um")
    R.sec("    número, mas o circuito real satura. O RLD de projeto precisaria entregar "
          f"{sr['exc']:.0f} V —")
    R.sec("    impossível com 3,3 V. Sem gaiola, nem RLD resolve: a gaiola é pré-requisito.")
    R.sec(f"  * Com gaiola: erro {c['erro']*1e6:.1f} µVpk sem RLD e {cr['erro']*1e6:.1f} µVpk com o RLD de projeto")
    R.sec(f"    ({20*math.log10(c['erro']/cr['erro']):.1f} dB), com o amp-op usando só {cr['exc']*1e3:.0f} mV de excursão.")
    pj = pico_relativo(cr, c)
    R.sec(f"  * O Cf de 1,5 nF, pensado para estabilizar, CRIA um pico de {pj[0]:+.1f} dB perto de")
    R.sec(f"    {pj[1]:.0f} Hz: o polo dele (106 Hz) se soma ao polo do eletrodo de referência com")
    R.sec("    a capacitância da planta (~120 Hz) e o laço fica com dois polos próximos. Sem Cf o")
    R.sec("    pico cai para menos de 1 dB e o erro de rede ainda diminui; Cf de 150 pF fica no meio.")
    R.sec("    Ganho 100 reduz muito o erro, mas com pico de +20 dB: margem de fase pequena demais.")
    R.sec()
    # ---- sensibilidade à capacitância da planta para a terra (hipótese) ----
    R.sec("  Sensibilidade à capacitância planta-terra (hipótese de 100 pF), com gaiola:")
    linhas = []
    original = P.C_PLANTA_TERRA
    for cpt in (30e-12, 100e-12, 500e-12):
        P.C_PLANTA_TERRA = cpt
        b0 = medidas_rld(P.C_REDE_PLANTA_COM_GAIOLA, None)
        for nome, rld in (("projeto (Cf 1,5 n)", dict(rin=100e3, rf=1e6, cf=1.5e-9, r3=1e6)),
                          ("Cf 150 p", dict(rin=100e3, rf=1e6, cf=150e-12, r3=1e6)),
                          ("sem Cf", dict(rin=100e3, rf=1e6, cf=0, r3=1e6))):
            m = medidas_rld(P.C_REDE_PLANTA_COM_GAIOLA, rld)
            pk, fpk = pico_relativo(m, b0)
            linhas.append([f"{cpt*1e12:.0f} pF", nome, f"{b0['erro']*1e6:.1f}",
                           f"{m['erro']*1e6:.1f}", f"{pk:+.1f} dB @ {fpk:.0f} Hz"])
    P.C_PLANTA_TERRA = original
    R.tabela(["C planta-terra", "RLD", "erro passivo µVpk", "erro com RLD µVpk", "pior pico"], linhas)
    R.sec("  Recomendação: montar o RLD SEM Cf, deixando o espaço de Cf na placa (não montado)")
    R.sec("  para ajuste em bancada: o cabo real soma capacitância que este modelo não tem. Em")
    R.sec("  qualquer das três capacitâncias de planta testadas, 'sem Cf' teve pico abaixo de 1 dB.")
    R.grava()

    # ---- figura: modo comum no corpo x frequência, com gaiola ----------------
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    for nome, cor in (("sem RLD (passivo, 10 MΩ a VREF)", "gray"),
                      ("RLD de projeto: Rf 1 M, Cf 1,5 n, R3 1 M", "#1F497D"),
                      ("RLD sem Cf", "red"),
                      ("RLD Cf 150 p (polo em 1,06 kHz)", "green")):
        m = curvas[("COM gaiola", nome)]
        ax.loglog(m["f"], m["corpo"], label=nome, color=cor)
    ax.axvline(60, color="k", lw=0.6, ls=":")
    ax.set_xlabel("Frequência (Hz)")
    ax.set_ylabel("|V(corpo) / V(rede)|")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=7)
    fig_salva(fig, "S3_rld_modo_comum")


if __name__ == "__main__":
    main()
