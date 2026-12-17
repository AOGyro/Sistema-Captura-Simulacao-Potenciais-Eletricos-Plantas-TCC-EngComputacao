"""
Compara ARQUITETURAS inteiras do estagio de entrada, nao apenas componentes.

Motivacao: o INA350 tem IB de +-0,65 pA — cem vezes menor que o INA333. Se o
unico motivo dos buffers de entrada era a corrente de bias, entao o INA350
dispensa a camada inteira, e com ela o custo, o consumo, a area e — o mais
importante — a degradacao de CMRR que dois buffers descasados introduzem.

Especificacoes de datasheet (02_Hardware/datasheets/):
  INA333 (SBOS514):  G = 1 + 100k/RG, faixa 1..1000
                     IB +-70 pA tip / +-200 pA max
                     CMRR DC-60 Hz: G=10 -> 100 dB min / 110 tip
                     en 50 nV/rtHz;  ruido 0,1-10 Hz = 1 uVpp
                     Vos 25 uV max;  Zin 100 G || 3 pF
  INA350 (SBOSA05):  ganho FIXO selecionavel — ABS: 10/20; CDS: 30/50
                     IB +-0,65 pA
                     CMRR 95 dB tip em todos os ganhos
                     en 36 nV/rtHz @ 1 kHz; ruido 0,1-10 Hz = 3,2 uVpp
                     Vos 0,2 mV tip;  otimizado para sistemas de 10 a 14 bits
  MCP6004:           IB +-1 pA tip, Vos +-4,5 mV max, en 28 nV/rtHz,
                     CMRR 60 dB min / 76 tip
  LMP7721:           IB 20 fA max, Vos 26 uV, en 6,5 nV/rtHz, CMRR 95 dB

Uso:  python 03_compara_arquiteturas.py
"""
import sys, os, math

sys.path.insert(0, r"C:\Users\conne\.claude\skills\pyspice-simulation\scripts")
import pyspice_env
pyspice_env.setup()

import numpy as np
from PySpice.Spice.Netlist import Circuit
from PySpice.Unit import *

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(BASE, "netlists", "behavioral.lib")
OUT = os.path.join(BASE, "resultados")

K_4KT = 1.656e-20
rn = lambda en_nv: (en_nv * 1e-9) ** 2 / K_4KT

RS1, RCT1, CDL1 = 1.0e6, 50e6, 100e-9
RS2, RCT2, CDL2 = 1.3e6, 65e6, 80e-9
VHC1, VHC2 = 5e-3, -5e-3
R_REF, VCC, VREF = 10e6, 3.3, 1.65

MCP = dict(aol=1e5, gbw=1e6, vos=4.5e-3, ib=1e-12, rin=1e13, rcm=1e13,
           cmrrv=10 ** (60 / 20), rn=rn(28))
LMP = dict(aol=1e6, gbw=17e6, vos=26e-6, ib=20e-15, rin=1e13, rcm=1e13,
           cmrrv=10 ** (95 / 20), rn=rn(6.5))

INA333 = dict(vos=25e-6, ib=200e-12, rin=1e11, cmrrv=10 ** (100 / 20),
              rn=rn(50), fp=3.5e3)
INA350 = dict(vos=0.2e-3, ib=0.65e-12, rin=1e11, cmrrv=10 ** (95 / 20),
              rn=rn(36), fp=100e3 / 30)

# arquitetura -> (ina, ganho, buffer, custo_ci_USD, descricao)
ARQS = [
    ("A  INA333 G=11 sozinho",        INA333, 11.0, None, 1.740),
    ("B  INA333 + MCP6004",           INA333, 11.0, MCP,  1.740 + 0.525),
    ("C  INA333 + LMP7721",           INA333, 11.0, LMP,  1.740 + 7.795),
    ("D  INA350 G=30 sozinho",        INA350, 30.0, None, 0.395),
    ("E  INA350 G=50 sozinho",        INA350, 50.0, None, 0.395),
]


def p(d):
    return " ".join(f"{k}={v:.6g}" for k, v in d.items())


def build(ina, ganho, buf, ac="diff"):
    c = Circuit("arq")
    c.include(LIB)
    raw = [".option gmin=1e-14 abstol=1e-15 vntol=1e-9 reltol=1e-3",
           f"Vcc vcc 0 dc {VCC}", "Vee vee 0 dc 0", f"Vref vref 0 dc {VREF}",
           f"Vmains mains 0 dc 0 ac {1 if ac=='cm' else 0} sin(0 311.1 60)",
           "Ccoup mains body 20p",
           f"Vsig hot body dc 0 ac {1 if ac=='diff' else 0}",
           f"Rs1 hot n1 {RS1:.6g}", f"Rct1 n1 hc1 {RCT1:.6g}",
           f"Cdl1 n1 hc1 {CDL1:.6g}", f"Vhc1 hc1 e1 dc {-VHC1}",
           f"Rs2 body n2 {RS2:.6g}", f"Rct2 n2 hc2 {RCT2:.6g}",
           f"Cdl2 n2 hc2 {CDL2:.6g}", f"Vhc2 hc2 e2 dc {-VHC2}",
           f"Rrefe body vref {R_REF:.6g}"]
    if buf is None:
        ia, ib_ = "e1", "e2"
    else:
        b1, b2 = dict(buf), dict(buf)
        b1["vos"] = -abs(buf["vos"]); b2["vos"] = +abs(buf["vos"])
        b2["cmrrv"] = -b2["cmrrv"]          # descasamento de pior caso
        raw.append(f"XB1 e1 b1 vcc vee b1 opamp_beh {p(b1)}")
        raw.append(f"XB2 e2 b2 vcc vee b2 opamp_beh {p(b2)}")
        ia, ib_ = "b1", "b2"
    raw.append(f"XIA {ia} {ib_} vcc vee ina_out vref ina_beh "
               f"{p(dict(ina, g=ganho))}")
    raw += ["Raa ina_out adc_in 16k", "Caa adc_in vref 1u",
            "Rload adc_in vref 1e9"]
    c.raw_spice = "\n".join(raw) + "\n"
    return c


def mede(ina, ganho, buf):
    r = {}
    op = build(ina, ganho, buf).simulator(temperature=25).operating_point()
    v = float(np.array(op.nodes["adc_in"]).ravel()[0])
    r["vout"] = v
    r["off_rti_mV"] = (v - VREF) / ganho * 1e3
    r["off_rto_mV"] = (v - VREF) * 1e3
    r["margem_mV"] = min(v, VCC - v) * 1e3
    r["satura"] = v > VCC or v < 0

    def ac(modo):
        s = build(ina, ganho, buf, modo).simulator(temperature=25)
        a = s.ac(start_frequency=1e-3 @ u_Hz, stop_frequency=1e3 @ u_Hz,
                 number_of_points=10, variation="dec")
        return (np.array(a.frequency), np.abs(np.array(a["adc_in"])),
                np.abs(np.array(a["body"])))
    f, gd, _ = ac("diff")
    _, gc, vcm = ac("cm")
    gdb = 20 * np.log10(np.maximum(gd, 1e-30))
    cdb = 20 * np.log10(np.maximum(gc / np.maximum(vcm, 1e-30), 1e-30))
    i60 = int(np.argmin(np.abs(f - 60)))
    r["cmrr60"] = gdb[i60] - cdb[i60]

    s = build(ina, ganho, buf).simulator(temperature=25)
    n = s.noise(output_node="adc_in", ref_node="vref", src="vsig", points=10,
                start_frequency=1e-3 @ u_Hz, stop_frequency=10 @ u_Hz,
                variation="dec")
    r["ruido_uVrms"] = float(np.array(n.nodes["inoise_total"]).ravel()[0]) * 1e6
    return r


if __name__ == "__main__":
    L = ["=" * 104,
         "COMPARACAO DE ARQUITETURAS DO ESTAGIO DE ENTRADA",
         "=" * 104, "",
         f"{'arquitetura':<26s}{'CIs':>8s}{'G':>6s}{'off RTI':>11s}"
         f"{'off RTO':>10s}{'margem':>10s}{'CMRR60':>9s}{'ruido':>11s}{'sat':>6s}",
         f"{'':<26s}{'(US$)':>8s}{'':>6s}{'(mV)':>11s}{'(mV)':>10s}"
         f"{'(mV)':>10s}{'(dB)':>9s}{'(uVrms)':>11s}{'':>6s}",
         "-" * 104]
    res = {}
    for nome, ina, g, buf, custo in ARQS:
        r = mede(ina, g, buf)
        res[nome] = (r, custo, g)
        L.append(f"{nome:<26s}{custo:>8.2f}{g:>6.0f}{r['off_rti_mV']:>11.3f}"
                 f"{r['off_rto_mV']:>10.1f}{r['margem_mV']:>10.1f}"
                 f"{r['cmrr60']:>9.1f}{r['ruido_uVrms']:>11.4f}"
                 f"{'SIM' if r['satura'] else 'nao':>6s}")

    a = res["A  INA333 G=11 sozinho"][0]
    b = res["B  INA333 + MCP6004"][0]
    c = res["C  INA333 + LMP7721"][0]
    d = res["D  INA350 G=30 sozinho"][0]

    L += ["", "LEITURA:", "",
          "1) O QUE OS BUFFERS CUSTAM EM CMRR",
          f"   INA333 sozinho ........ {a['cmrr60']:6.1f} dB",
          f"   + MCP6004 ............. {b['cmrr60']:6.1f} dB   "
          f"({b['cmrr60']-a['cmrr60']:+.1f} dB)",
          f"   + LMP7721 ............. {c['cmrr60']:6.1f} dB   "
          f"({c['cmrr60']-a['cmrr60']:+.1f} dB)",
          "   Dois buffers descasados convertem modo comum em diferencial ANTES",
          "   do INA — e o INA nao consegue mais separar. Sua intuicao de que",
          "   'cada camada piora' esta certa; so que o mecanismo e o CMRR, nao o",
          "   ruido termico.",
          "",
          "2) O QUE OS BUFFERS RESOLVEM",
          f"   INA333 sozinho: offset RTI = {a['off_rti_mV']:.3f} mV, dos quais",
          f"   {a['off_rti_mV']-10:.3f} mV sao IB x desbalanceamento (200 pA x 15,3 Mohm).",
          f"   Com MCP6004 esse termo some, mas entra o Vos de +-4,5 mV: "
          f"{b['off_rti_mV']:.3f} mV.",
          "",
          "3) O INA350 DISPENSA A DISCUSSAO",
          f"   IB de 0,65 pA sobre 15,3 Mohm = {0.65e-12*15.3e6*1e6:.1f} uV. Desprezivel.",
          f"   offset RTI = {d['off_rti_mV']:.3f} mV (praticamente so a meia-celula)",
          f"   CMRR = {d['cmrr60']:.1f} dB, sem camada de buffer para degradar",
          f"   ruido = {d['ruido_uVrms']:.4f} uVrms",
          f"   custo do CI = US$ 0,395  contra US$ {res['C  INA333 + LMP7721'][1]:.2f}"
          f" da opcao C",
          "",
          "4) O PRECO DO INA350",
          "   - ganho FIXO (10/20 no ABS, 30/50 no CDS): sem Rg, sem ajuste fino",
          "   - ruido 0,1-10 Hz de 3,2 uVpp contra 1 uVpp do INA333",
          "   - Vos de 0,2 mV contra 25 uV — irrelevante aqui, porque a meia-celula",
          "     do eletrodo ja impoe 10 mV",
          "   - a TI o posiciona para sistemas de 10 a 14 bits",
          "   - estoque LCSC: INA350ABS (G=10/20) = 0 unidades; CDS (G=30/50) = 417",
          "",
          "5) HEADROOM COM GANHO FIXO ALTO",
          f"   G=30: saida em {res['D  INA350 G=30 sozinho'][0]['vout']:.3f} V, "
          f"margem {d['margem_mV']:.0f} mV",
          f"   G=50: saida em {res['E  INA350 G=50 sozinho'][0]['vout']:.3f} V, "
          f"margem {res['E  INA350 G=50 sozinho'][0]['margem_mV']:.0f} mV",
          "   Os 10 mV de meia-celula viram 300 mV (G=30) ou 500 mV (G=50) na saida.",
          "   Ainda cabe, mas o ganho fixo tira a liberdade de recuar se o eletrodo",
          "   estiver pior — e por isso que o PGA do ADC precisa ser o ajuste fino."]

    txt = "\n".join(L)
    print(txt)
    open(os.path.join(OUT, "06_compara_arquiteturas.txt"), "w",
         encoding="utf-8").write(txt)
