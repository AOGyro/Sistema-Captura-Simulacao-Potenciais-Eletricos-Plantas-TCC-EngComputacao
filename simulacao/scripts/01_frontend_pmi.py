"""
Fase 3 - Simulacao do front-end PMI (Interface Planta-Maquina) em PySpice/ngspice.

Cadeia simulada (variante PMI-Hi):
    planta -> eletrodos -> LMP7721 (buffers de fA, guarda ativa)
           -> INA333 (G=101) -> RC anti-aliasing 10 Hz -> ADS1220

Analises:
    .op    ponto de operacao e margens
    .ac    ganho diferencial, banda e CMRR(f)
    .noise ruido referido a entrada em 0,001-10 Hz
    .tran  sinal de planta + ruido injetado de proposito

Saida: CSV/TXT em 03_Simulacao/resultados/ para o front-end da Fase 4.

Uso:  python 01_frontend_pmi.py [op|ac|noise|tran|all]
"""
import sys, os, math, csv

sys.path.insert(0, r"C:\Users\conne\.claude\skills\pyspice-simulation\scripts")
import pyspice_env
pyspice_env.setup(compat="ltpsa")

import numpy as np
from PySpice.Spice.Netlist import Circuit
from PySpice.Unit import *

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(BASE, "netlists", "behavioral.lib")
OUT = os.path.join(BASE, "resultados")
os.makedirs(OUT, exist_ok=True)

# ===========================================================================
# PARAMETROS DE PROJETO
# ===========================================================================
VCC = 3.3           # V   alimentacao unica (TPS7A2033)
VREF = 1.65         # V   meia escala (referencia do INA e do ADS1220)
GAIN_INA = 11.0     # V/V  INA333 com Rg = 10 kohm ->  G = 1 + 100k/Rg
                    # (G baixo de proposito: o offset de meia-celula dos
                    #  eletrodos, ~10 mV, satura a saida se G for alto.
                    #  O ganho restante vem do PGA do ADS1220, depois do
                    #  cancelamento digital do offset.)
F_AA = 10.0         # Hz   corte do anti-aliasing RC
R_AA, C_AA = 16e3, 1e-6

# --- modelo eletrico da interface eletrodo-tecido vegetal --------------------
# Randles simplificado: Rs em serie com (Rct || Cdl). Valores tipicos de
# eletrodo de superficie Ag/AgCl sobre tecido vegetal (ordem de grandeza da
# literatura de eletrofisiologia vegetal; MOTIVO da exigencia de Zin >= 1 Gohm).
RS1, RCT1, CDL1 = 1.0e6, 50e6, 100e-9      # eletrodo +
RS2, RCT2, CDL2 = 1.3e6, 65e6, 80e-9       # eletrodo - (30 % de desbalanceamento
                                            # proposital: e o desbalanceamento que
                                            # converte ruido de modo comum em
                                            # ruido diferencial)
VHC1, VHC2 = 5e-3, -5e-3                   # potenciais de meia-celula (offset DC)
R_REF = 10e6                                # eletrodo de referencia no solo

# --- acoplamento capacitivo da rede eletrica (o agressor de 60 Hz) ----------
V_MAINS = 220.0     # Vrms  rede de Goiania (220 V, 60 Hz) - era 127 V ate 27/09/2026
C_COUP = 20e-12     # F     acoplamento capacitivo corpo da planta <- rede
                    #       (20 pF = bancada comum SEM gaiola de Faraday;
                    #        e o pior caso que o projeto se propoe a vencer)
F_MAINS = 60.0

# --- parametros de datasheet dos amplificadores -----------------------------
K_4KT = 1.656e-20   # 4*k*T a 300 K


def rn_de_en(en_nv):
    """Resistor equivalente que produz densidade de ruido en (nV/sqrt(Hz))."""
    return (en_nv * 1e-9) ** 2 / K_4KT


# LMP7721 (SNOM096 / datasheet): IB = 20 fA, Vos = 26 uV, GBW = 17 MHz,
#                                en = 6.5 nV/rtHz @ 1 kHz, Aol = 120 dB
LMP = dict(aol=1e6, gbw=17e6, vos=26e-6, ib=20e-15, rin=1e13, rcm=1e13,
           cmrrv=10 ** (95 / 20), rn=rn_de_en(6.5))
# INA333 (SBOM382 / datasheet): Vos = 25 uV, IB = 200 pA, CMRR = 100 dB (G=100),
#                               en = 50 nV/rtHz @ 1 kHz, BW = 3,5 kHz em G=100
INA = dict(g=GAIN_INA, vos=25e-6, ib=200e-12, rin=1e11,
           cmrrv=10 ** (100 / 20), rn=rn_de_en(50), fp=3.5e3)
# Variante PMI-Lo: sem buffers, o INA333 fala direto com o eletrodo
# (o IB de 200 pA passa a atravessar Rs+Rct = 51 Mohm)


def p(d):
    """Formata dicionario de params para a sintaxe do SPICE."""
    return " ".join(f"{k}={v:.6g}" for k, v in d.items())


# ===========================================================================
# CONSTRUCAO DO CIRCUITO
# ===========================================================================
def build(ac_source="diff", com_buffers=True, ganho=GAIN_INA,
          vsig_pwl=None, ruido_tran=False, cmrr_ina_db=100.0):
    """Monta o circuito.

    ac_source : 'diff' poe AC=1 na fonte de sinal da planta (ganho diferencial)
                'cm'   poe AC=1 na fonte da rede (ganho de modo comum -> CMRR)
    com_buffers : True = PMI-Hi (com LMP7721); False = PMI-Lo (INA direto)
    vsig_pwl  : lista [(t, v), ...] para a analise transiente
    ruido_tran: injeta TRNOISE (branco + 1/f) nos eletrodos
    """
    c = Circuit("frontend_pmi")
    c.include(LIB)

    ina = dict(INA, g=ganho, cmrrv=10 ** (cmrr_ina_db / 20))

    raw = []
    raw.append(".option gmin=1e-14 abstol=1e-15 vntol=1e-9 reltol=1e-3 itl1=1000")

    # ---------------- alimentacao e referencia -----------------------------
    raw.append(f"Vcc vcc 0 dc {VCC}")
    raw.append("Vee vee 0 dc 0")
    raw.append(f"Vref vref 0 dc {VREF}")

    # ---------------- agressor: rede eletrica acoplada ---------------------
    ac_m = 1 if ac_source == "cm" else 0
    raw.append(f"Vmains mains 0 dc 0 ac {ac_m} sin(0 {V_MAINS*math.sqrt(2):.4f} {F_MAINS})")
    raw.append(f"Ccoup mains body {C_COUP:.6g}")

    # ---------------- planta: fonte de biopotencial ------------------------
    ac_d = 1 if ac_source == "diff" else 0
    if vsig_pwl:
        pwl = " ".join(f"{t:.6g} {v:.9g}" for t, v in vsig_pwl)
        raw.append(f"Vsig hot body dc 0 ac {ac_d} pwl({pwl})")
    else:
        raw.append(f"Vsig hot body dc 0 ac {ac_d}")

    # ---------------- interface eletrodo-tecido (Randles) ------------------
    # eletrodo + :  hot -> Rs1 -> n1 -> (Rct1||Cdl1) -> hc1 -> Vhc1 -> e1
    raw.append(f"Rs1 hot n1 {RS1:.6g}")
    raw.append(f"Rct1 n1 hc1 {RCT1:.6g}")
    raw.append(f"Cdl1 n1 hc1 {CDL1:.6g}")
    raw.append(f"Vhc1 hc1 e1 dc {-VHC1}")
    # eletrodo - :  body -> ... -> e2
    raw.append(f"Rs2 body n2 {RS2:.6g}")
    raw.append(f"Rct2 n2 hc2 {RCT2:.6g}")
    raw.append(f"Cdl2 n2 hc2 {CDL2:.6g}")
    raw.append(f"Vhc2 hc2 e2 dc {-VHC2}")
    # eletrodo de referencia no solo, acionado pelo driver de referencia
    raw.append(f"Rrefe body vref {R_REF:.6g}")

    # ---------------- ruido injetado de proposito (so em .tran) ------------
    if ruido_tran:
        # TRNOISE(NA NT NALPHA NAMP): NA = rms do ruido branco por passo,
        # NALPHA/NAMP = componente 1/f^alpha.  Valores escolhidos para
        # reproduzir ~1 uVrms de ruido de eletrodo com joelho de 1/f em ~0,1 Hz.
        raw.append("Vne1 e1 e1n dc 0 trnoise(20u 0.005 1.0 15u)")
        raw.append("Vne2 e2 e2n dc 0 trnoise(20u 0.005 1.0 15u)")
        # captacao diferencial de 60 Hz pela area de laco dos cabos de eletrodo
        raw.append("Vdm60 e2n e2d dc 0 sin(0 30u 60)")
        # deriva termica / de eletrodo: rampa lenta de 2 mV em 60 s
        raw.append("Vdrift e1n e1f dc 0 pwl(0 0 60 -2m 120 -1m 180 -3m)")
        raw.append("Rjoin e2d e2f 1e-3")
        na, nb = "e1f", "e2f"
    else:
        na, nb = "e1", "e2"

    # ---------------- front-end analogico ----------------------------------
    if com_buffers:
        raw.append(f"XB1 {na} b1 vcc vee b1 opamp_beh {p(LMP)}")
        raw.append(f"XB2 {nb} b2 vcc vee b2 opamp_beh {p(LMP)}")
        ia, ib_ = "b1", "b2"
    else:
        ia, ib_ = na, nb

    raw.append(f"XIA {ia} {ib_} vcc vee ina_out vref ina_beh {p(ina)}")

    # driver de referencia (right-leg drive): devolve o modo comum invertido
    raw.append("Ecm vcm 0 value={ (V(%s)+V(%s))/2 }" % (ia, ib_))
    raw.append("Rrld vcm vref 1e9")

    # filtro anti-aliasing RC de 1a ordem
    raw.append(f"Raa ina_out adc_in {R_AA:.6g}")
    raw.append(f"Caa adc_in vref {C_AA:.6g}")
    raw.append("Rload adc_in vref 1e9")

    c.raw_spice = "\n".join(raw) + "\n"
    return c


def sim_de(c):
    s = c.simulator(temperature=25, nominal_temperature=25)
    return s


# ===========================================================================
# ANALISE 1 - PONTO DE OPERACAO
# ===========================================================================
def analise_op():
    linhas = ["=" * 74,
              "ANALISE .OP - PONTO DE OPERACAO E ERRO DE OFFSET",
              "=" * 74, ""]
    for nome, buf in (("PMI-Hi (com buffers LMP7721)", True),
                      ("PMI-Lo (INA333 direto no eletrodo)", False)):
        c = build(com_buffers=buf)
        op = sim_de(c).operating_point()
        v_out = float(op.nodes["adc_in"])
        v_e1, v_e2 = float(op.nodes["e1"]), float(op.nodes["e2"])
        erro_ri = (v_out - VREF) / GAIN_INA          # erro referido a entrada
        linhas += [f"--- {nome} ---",
                   f"  V(e1)        = {v_e1*1e3:10.4f} mV",
                   f"  V(e2)        = {v_e2*1e3:10.4f} mV",
                   f"  V(adc_in)    = {v_out:10.6f} V   (referencia = {VREF} V)",
                   f"  Offset RTO   = {(v_out-VREF)*1e3:10.4f} mV",
                   f"  Offset RTI   = {erro_ri*1e6:10.2f} uV",
                   f"  Margem p/ trilho: {min(v_out, VCC-v_out)*1e3:.1f} mV", ""]
    txt = "\n".join(linhas)
    print(txt)
    open(os.path.join(OUT, "01_op.txt"), "w", encoding="utf-8").write(txt)


# ===========================================================================
# ANALISE 2 - RESPOSTA EM FREQUENCIA E CMRR
# ===========================================================================
def analise_ac():
    f0, f1, npd = 1e-3, 1e4, 20

    c = build(ac_source="diff")
    ac_d = sim_de(c).ac(start_frequency=f0 @ u_Hz, stop_frequency=f1 @ u_Hz,
                        number_of_points=npd, variation="dec")
    f = np.array(ac_d.frequency)
    gd = np.abs(np.array(ac_d["adc_in"]))

    c = build(ac_source="cm")
    ac_c = sim_de(c).ac(start_frequency=f0 @ u_Hz, stop_frequency=f1 @ u_Hz,
                        number_of_points=npd, variation="dec")
    gc = np.abs(np.array(ac_c["adc_in"]))
    # ganho de modo comum referido a tensao de modo comum que chega na entrada
    vcm = np.abs(np.array(ac_c["body"]))
    gc_rel = np.divide(gc, np.maximum(vcm, 1e-30))

    gd_db = 20 * np.log10(np.maximum(gd, 1e-30))
    gc_db = 20 * np.log10(np.maximum(gc_rel, 1e-30))
    cmrr = gd_db - gc_db

    with open(os.path.join(OUT, "02_ac.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["freq_hz", "ganho_dif_vv", "ganho_dif_db", "ganho_mc_db", "cmrr_db"])
        for i in range(len(f)):
            w.writerow([f"{f[i]:.6g}", f"{gd[i]:.6g}", f"{gd_db[i]:.4f}",
                        f"{gc_db[i]:.4f}", f"{cmrr[i]:.4f}"])

    def em(freq):
        i = int(np.argmin(np.abs(f - freq)))
        return gd_db[i], cmrr[i]

    g_dc, _ = em(1e-3)
    i3 = np.where(gd_db <= g_dc - 3)[0]
    f3 = f[i3[0]] if len(i3) else float("nan")
    g60, cm60 = em(60.0)
    linhas = ["=" * 74, "ANALISE .AC - GANHO, BANDA E CMRR", "=" * 74, "",
              f"  Ganho diferencial DC      = {g_dc:.2f} dB  ({10**(g_dc/20):.1f} V/V)",
              f"  Frequencia de corte -3 dB = {f3:.3f} Hz   (alvo: ~{F_AA} Hz)",
              f"  Ganho diferencial @ 60 Hz = {g60:.2f} dB   (atenuacao do anti-aliasing)",
              f"  CMRR @ 60 Hz              = {cm60:.1f} dB  (alvo R4: >= 100 dB)",
              "",
              f"  CSV completo: resultados/02_ac.csv ({len(f)} pontos)"]
    txt = "\n".join(linhas)
    print(txt)
    open(os.path.join(OUT, "02_ac.txt"), "w", encoding="utf-8").write(txt)


# ===========================================================================
# ANALISE 3 - RUIDO REFERIDO A ENTRADA
# ===========================================================================
def analise_noise():
    """Ruido referido a entrada.

    O ngspice devolve dois 'plots' na analise .NOISE: noise1 (densidade
    espectral) e noise2 (totais integrados). O PySpice 1.5 so expoe o ultimo,
    entao a densidade e reconstruida rodando a analise em bandas estreitas de
    1/3 de decada e usando  S(f) = inoise_total^2 / (f2 - f1).
    """
    def total(f1, f2):
        c = build(ac_source="diff")
        an = sim_de(c).noise(output_node="adc_in", ref_node="vref", src="vsig",
                             points=10, start_frequency=f1 @ u_Hz,
                             stop_frequency=f2 @ u_Hz, variation="dec")
        return (float(np.array(an.nodes["inoise_total"]).ravel()[0]),
                float(np.array(an.nodes["onoise_total"]).ravel()[0]))

    # --- densidade espectral por bandas de 1/3 de decada -------------------
    bordas = [10 ** (e / 3.0) for e in range(-9, 10)]   # 1 mHz .. ~1 kHz
    linhas_csv = []
    for f1, f2 in zip(bordas[:-1], bordas[1:]):
        it, ot = total(f1, f2)
        fc = math.sqrt(f1 * f2)
        s_in = it / math.sqrt(f2 - f1)
        s_on = ot / math.sqrt(f2 - f1)
        linhas_csv.append((fc, s_in, s_on, it, ot))

    with open(os.path.join(OUT, "03_noise.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["freq_centro_hz", "inoise_v_rthz", "onoise_v_rthz",
                    "inoise_banda_vrms", "onoise_banda_vrms"])
        for r in linhas_csv:
            w.writerow([f"{r[0]:.6g}", f"{r[1]:.6g}", f"{r[2]:.6g}",
                        f"{r[3]:.6g}", f"{r[4]:.6g}"])

    # --- ruido integrado na banda util -------------------------------------
    it_util, ot_util = total(1e-3, 10.0)
    vpp = 6.6 * it_util
    d1 = min(linhas_csv, key=lambda r: abs(r[0] - 1.0))

    # --- mesma coisa para a variante sem buffers ---------------------------
    def total_lo(f1, f2):
        c = build(ac_source="diff", com_buffers=False)
        an = sim_de(c).noise(output_node="adc_in", ref_node="vref", src="vsig",
                             points=10, start_frequency=f1 @ u_Hz,
                             stop_frequency=f2 @ u_Hz, variation="dec")
        return float(np.array(an.nodes["inoise_total"]).ravel()[0])

    it_lo = total_lo(1e-3, 10.0)

    linhas = ["=" * 74, "ANALISE .NOISE - RUIDO REFERIDO A ENTRADA", "=" * 74, "",
              f"  Densidade RTI @ ~1 Hz            = {d1[1]*1e9:.2f} nV/sqrt(Hz)",
              "",
              "  Banda util 1 mHz - 10 Hz:",
              f"    PMI-Hi (com buffers LMP7721)   = {it_util*1e6:.4f} uVrms"
              f"  ->  {vpp*1e6:.4f} uVpp (6,6 sigma)",
              f"    PMI-Lo (INA333 direto)         = {it_lo*1e6:.4f} uVrms"
              f"  ->  {6.6*it_lo*1e6:.4f} uVpp",
              f"    Ruido na saida (RTO), PMI-Hi   = {ot_util*1e6:.2f} uVrms",
              "",
              f"  Alvo R5 (<= 1 uVpp RTI): PMI-Hi "
              f"{'ATENDE' if vpp <= 1e-6 else 'NAO ATENDE'}",
              "",
              "  Nota metodologica: o .NOISE do ngspice contabiliza o ruido termico",
              "  dos resistores - inclusive os resistores equivalentes que modelam",
              "  o en dos amplificadores e a resistencia real da interface",
              "  eletrodo-tecido (Rs + Rct), que e a maior fonte do sistema.",
              "  A componente 1/f e avaliada no dominio do tempo (.TRAN + TRNOISE).",
              "",
              f"  CSV: resultados/03_noise.csv ({len(linhas_csv)} bandas)"]
    txt = chr(10).join(linhas)
    print(txt)
    open(os.path.join(OUT, "03_noise.txt"), "w", encoding="utf-8").write(txt)


# ===========================================================================
# GERADOR DE SINAL DE PLANTA
# ===========================================================================
def sinal_planta(t_fim=180.0, dt=0.005):
    """Gera um sinal de biopotencial vegetal sintetico (PWL para o SPICE).

    Composicao, conforme os parametros consolidados em 01_Biblioteca:
      - linha de base
      - potencial de acao (AP): despolarizacao rapida, ~8 mV, ~2 s
      - potencial de variacao (VP): ~15 mV, subida em 5 s, decaimento em 40 s
      - potencial de sistema lento (deriva fisiologica)
    """
    n = int(t_fim / dt) + 1
    t = np.arange(n) * dt
    v = np.zeros(n)

    # potencial de sistema / oscilacao lenta (0,005 Hz)
    v += 1.5e-3 * np.sin(2 * math.pi * 0.005 * t)

    # potencial de acao em t = 30 s (estimulo mecanico)
    ta = 30.0
    m = (t >= ta) & (t < ta + 6)
    x = t[m] - ta
    v[m] += 8e-3 * (1 - np.exp(-x / 0.25)) * np.exp(-x / 1.2)

    # trem de 3 APs em t = 60 s (estimulo luminoso pulsado)
    for k, tk in enumerate([60.0, 62.5, 65.0]):
        m = (t >= tk) & (t < tk + 6)
        x = t[m] - tk
        v[m] += 5e-3 * (1 - np.exp(-x / 0.3)) * np.exp(-x / 1.5)

    # potencial de variacao em t = 100 s (estimulo quimico / ferimento)
    tv = 100.0
    m = t >= tv
    x = t[m] - tv
    v[m] += 15e-3 * (1 - np.exp(-x / 5.0)) * np.exp(-x / 40.0)

    return t, v


# ===========================================================================
# ANALISE 4 - TRANSIENTE COM RUIDO INJETADO
# ===========================================================================
def analise_tran(t_fim=180.0, dt=0.005, com_ruido=True, tag="ruidoso"):
    t_sig, v_sig = sinal_planta(t_fim, dt)
    # subamostra o PWL (o SPICE nao precisa de 18 mil pontos de fonte)
    passo = max(1, len(t_sig) // 4000)
    pwl = list(zip(t_sig[::passo], v_sig[::passo]))

    c = build(vsig_pwl=pwl, ruido_tran=com_ruido)
    s = sim_de(c)
    tr = s.transient(step_time=dt @ u_s, end_time=t_fim @ u_s, use_initial_condition=False)

    t = np.array(tr.time)
    y = np.array(tr["adc_in"])
    rti = (y - VREF) / GAIN_INA        # referido a entrada

    # reamostra em grade uniforme de 100 Hz para o front-end
    tg = np.arange(0, t_fim, dt)
    yg = np.interp(tg, t, y)
    rtig = np.interp(tg, t, rti)
    ideal = np.interp(tg, t_sig, v_sig)

    fn = os.path.join(OUT, f"04_tran_{tag}.csv")
    with open(fn, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["t_s", "v_adc_v", "v_rti_v", "v_planta_ideal_v"])
        for i in range(len(tg)):
            w.writerow([f"{tg[i]:.4f}", f"{yg[i]:.9g}", f"{rtig[i]:.9g}", f"{ideal[i]:.9g}"])

    # o erro e avaliado apos remocao do nivel DC (o offset de meia-celula e
    # deterministico e cancelado digitalmente) e do ganho nominal
    err = (rtig - np.mean(rtig)) - (ideal - np.mean(ideal))
    sig = ideal - np.mean(ideal)
    snr = 10 * math.log10(np.mean(sig ** 2) / max(np.mean(err ** 2), 1e-30))
    linhas = ["=" * 74, f"ANALISE .TRAN - {tag.upper()}", "=" * 74, "",
              f"  Duracao                = {t_fim:.0f} s @ {1/dt:.0f} Hz "
              f"({len(tg)} amostras)",
              f"  Ruido injetado         = {'sim (60 Hz + branco + 1/f + deriva)' if com_ruido else 'nao'}",
              f"  Faixa de V(adc_in)     = {yg.min():.6f} .. {yg.max():.6f} V",
              f"  Excursao RTI           = {(rtig.max()-rtig.min())*1e3:.3f} mVpp",
              f"  Sinal ideal da planta  = {(ideal.max()-ideal.min())*1e3:.3f} mVpp",
              f"  Erro RMS (cru vs ideal)= {np.std(err)*1e6:.2f} uVrms  (apos remocao do DC)",
              f"  Saturacao              = {'SIM - V(adc_in) fora de 0..{:.1f} V'.format(VCC) if (yg.max()>VCC or yg.min()<0) else 'nao'}",
              f"  SNR do sinal cru       = {snr:.2f} dB",
              "",
              f"  CSV para o front-end: resultados/04_tran_{tag}.csv"]
    txt = "\n".join(linhas)
    print(txt)
    open(os.path.join(OUT, f"04_tran_{tag}.txt"), "w", encoding="utf-8").write(txt)
    return fn


if __name__ == "__main__":
    qual = sys.argv[1] if len(sys.argv) > 1 else "all"
    if qual in ("op", "all"):
        analise_op()
    if qual in ("ac", "all"):
        analise_ac()
    if qual in ("noise", "all"):
        analise_noise()
    if qual in ("tran", "all"):
        analise_tran(com_ruido=True, tag="ruidoso")
        analise_tran(com_ruido=False, tag="limpo")
