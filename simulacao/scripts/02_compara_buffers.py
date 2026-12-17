"""
Compara as opcoes de buffer de entrada: LMP7721 x MCP6004 x sem buffer.

Pergunta de projeto: o LMP7721 (US$ 3,90/canal) vale o preco frente ao MCP6004
(US$ 0,13/canal, quadruplo), dado que o piso de ruido do sistema e do eletrodo?

Especificacoes de datasheet usadas (verificadas em 02_Hardware/datasheets/):
  LMP7721 (SNOM096): IB 20 fA max, Vos 26 uV, en 6,5 nV/rtHz, CMRR 95 dB
  MCP6004 (DS20001733L): IB +-1,0 pA tip, Vos +-4,5 mV MAX, en 28 nV/rtHz,
                         CMRR 60 dB min / 76 dB tip, Zin 1e13 || 6 pF
  INA333  (SBOS514):    IB +-70 pA tip / +-200 pA max, en 50 nV/rtHz,
                        ruido 0,1-10 Hz = 1 uVpp, Zin 100 G || 3 pF,
                        CMRR (DC a 60 Hz) G=10: 100 dB min / 110 dB tip
                        faixa de ganho: 1 a 1000 V/V

Uso:  python 02_compara_buffers.py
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
os.makedirs(OUT, exist_ok=True)

K_4KT = 1.656e-20
rn = lambda en_nv: (en_nv * 1e-9) ** 2 / K_4KT

# ---- interface eletrodo-tecido (igual as demais simulacoes) ---------------
RS1, RCT1, CDL1 = 1.0e6, 50e6, 100e-9
RS2, RCT2, CDL2 = 1.3e6, 65e6, 80e-9
VHC1, VHC2 = 5e-3, -5e-3
R_REF = 10e6
VCC, VREF, GAN = 3.3, 1.65, 11.0

# ---- opcoes de buffer -----------------------------------------------------
BUFFERS = {
    "LMP7721": dict(aol=1e6, gbw=17e6, vos=26e-6, ib=20e-15, rin=1e13, rcm=1e13,
                    cmrrv=10 ** (95 / 20), rn=rn(6.5)),
    # Vos do MCP6004 e o MAXIMO de datasheet (+-4,5 mV); usa-se o pior caso,
    # com sinais opostos nos dois buffers, que e o cenario mais desfavoravel.
    "MCP6004": dict(aol=1e5, gbw=1e6, vos=4.5e-3, ib=1e-12, rin=1e13, rcm=1e13,
                    cmrrv=10 ** (60 / 20), rn=rn(28)),
    "MCP6004_tip": dict(aol=1e5, gbw=1e6, vos=0.5e-3, ib=1e-12, rin=1e13,
                        rcm=1e13, cmrrv=10 ** (76 / 20), rn=rn(28)),
}
INA = dict(g=GAN, vos=25e-6, ib=200e-12, rin=1e11,
           cmrrv=10 ** (100 / 20), rn=rn(50), fp=3.5e3)

CUSTO = {"LMP7721": 2 * 3.8976, "MCP6004": 0.5247, "MCP6004_tip": 0.5247,
         "sem buffer": 0.0}


def p(d):
    return " ".join(f"{k}={v:.6g}" for k, v in d.items())


def build(buf, ac="diff", vos_oposto=True):
    c = Circuit("cmp")
    c.include(LIB)
    raw = [".option gmin=1e-14 abstol=1e-15 vntol=1e-9 reltol=1e-3",
           f"Vcc vcc 0 dc {VCC}", "Vee vee 0 dc 0", f"Vref vref 0 dc {VREF}"]
    raw.append(f"Vmains mains 0 dc 0 ac {1 if ac=='cm' else 0} sin(0 311.1 60)")
    raw.append("Ccoup mains body 20p")
    raw.append(f"Vsig hot body dc 0 ac {1 if ac=='diff' else 0}")
    raw += [f"Rs1 hot n1 {RS1:.6g}", f"Rct1 n1 hc1 {RCT1:.6g}",
            f"Cdl1 n1 hc1 {CDL1:.6g}", f"Vhc1 hc1 e1 dc {-VHC1}",
            f"Rs2 body n2 {RS2:.6g}", f"Rct2 n2 hc2 {RCT2:.6g}",
            f"Cdl2 n2 hc2 {CDL2:.6g}", f"Vhc2 hc2 e2 dc {-VHC2}",
            f"Rrefe body vref {R_REF:.6g}"]

    if buf == "sem buffer":
        ia, ib_ = "e1", "e2"
    else:
        b1 = dict(BUFFERS[buf])
        b2 = dict(b1)
        # PIOR CASO DE OFFSET: os dois Vos em sentidos opostos, escolhidos para
        # SOMAR ao offset de meia-celula dos eletrodos em vez de cancela-lo.
        if vos_oposto:
            b1["vos"] = -abs(b1["vos"])
            b2["vos"] = +abs(b2["vos"])
        # PIOR CASO DE CMRR: o que converte modo comum em diferencial nao e o
        # CMRR de cada buffer, e o DESCASAMENTO entre eles. Dois buffers com o
        # mesmo CMRR geram erros identicos, que o INA333 rejeita como modo
        # comum. Modela-se o descasamento total invertendo o sinal em um deles.
        b2["cmrrv"] = -b2["cmrrv"]
        raw.append(f"XB1 e1 b1 vcc vee b1 opamp_beh {p(b1)}")
        raw.append(f"XB2 e2 b2 vcc vee b2 opamp_beh {p(b2)}")
        ia, ib_ = "b1", "b2"

    raw.append(f"XIA {ia} {ib_} vcc vee ina_out vref ina_beh {p(INA)}")
    raw += ["Raa ina_out adc_in 16k", "Caa adc_in vref 1u",
            "Rload adc_in vref 1e9"]
    c.raw_spice = "\n".join(raw) + "\n"
    return c


def mede(buf):
    r = {}
    # --- offset em corrente continua -------------------------------------
    op = build(buf).simulator(temperature=25, nominal_temperature=25).operating_point()
    v = float(np.array(op.nodes["adc_in"]).ravel()[0])
    r["offset_rti_mV"] = (v - VREF) / GAN * 1e3
    r["vout_V"] = v
    r["satura"] = v > VCC or v < 0

    # --- CMRR -------------------------------------------------------------
    def ac(modo):
        s = build(buf, modo).simulator(temperature=25, nominal_temperature=25)
        a = s.ac(start_frequency=1e-3 @ u_Hz, stop_frequency=1e3 @ u_Hz,
                 number_of_points=10, variation="dec")
        return (np.array(a.frequency), np.abs(np.array(a["adc_in"])),
                np.abs(np.array(a["body"])))
    f, gd, _ = ac("diff")
    _, gc, vcm = ac("cm")
    gd_db = 20 * np.log10(np.maximum(gd, 1e-30))
    gc_db = 20 * np.log10(np.maximum(gc / np.maximum(vcm, 1e-30), 1e-30))
    i60 = int(np.argmin(np.abs(f - 60)))
    r["ganho_dB"] = gd_db[int(np.argmin(np.abs(f - 1e-3)))]
    r["cmrr60_dB"] = gd_db[i60] - gc_db[i60]

    # --- ruido ------------------------------------------------------------
    s = build(buf).simulator(temperature=25, nominal_temperature=25)
    n = s.noise(output_node="adc_in", ref_node="vref", src="vsig", points=10,
                start_frequency=1e-3 @ u_Hz, stop_frequency=10 @ u_Hz,
                variation="dec")
    it = float(np.array(n.nodes["inoise_total"]).ravel()[0])
    r["ruido_uVrms"] = it * 1e6
    r["ruido_uVpp"] = 6.6 * it * 1e6
    r["custo_USD"] = CUSTO[buf]
    return r


if __name__ == "__main__":
    ordem = ["sem buffer", "MCP6004", "MCP6004_tip", "LMP7721"]
    res = {}
    for b in ordem:
        res[b] = mede(b)

    L = []
    L.append("=" * 92)
    L.append("COMPARACAO DE BUFFERS DE ENTRADA  -  LMP7721 x MCP6004 x sem buffer")
    L.append("=" * 92)
    L.append("")
    L.append(f"{'opcao':<14s}{'custo':>9s}{'offset RTI':>13s}{'ganho':>9s}"
             f"{'CMRR 60Hz':>12s}{'ruido RTI':>13s}{'satura':>9s}")
    L.append(f"{'':<14s}{'(US$)':>9s}{'(mV)':>13s}{'(dB)':>9s}"
             f"{'(dB)':>12s}{'(uVrms)':>13s}{'':>9s}")
    L.append("-" * 92)
    for b in ordem:
        r = res[b]
        L.append(f"{b:<14s}{r['custo_USD']:>9.2f}{r['offset_rti_mV']:>13.3f}"
                 f"{r['ganho_dB']:>9.2f}{r['cmrr60_dB']:>12.1f}"
                 f"{r['ruido_uVrms']:>13.4f}{'SIM' if r['satura'] else 'nao':>9s}")
    L.append("")

    lmp, mcp = res["LMP7721"], res["MCP6004"]
    L.append("LEITURA:")
    L.append(f"  * Ruido: a diferenca entre LMP7721 e MCP6004 e de "
             f"{abs(lmp['ruido_uVrms']-mcp['ruido_uVrms'])/lmp['ruido_uVrms']*100:.2f} %.")
    L.append("    O piso e termico dos eletrodos (Rs1+Rs2 = 2,3 Mohm -> 195 nV/rtHz),")
    L.append("    entao os 28 nV/rtHz do MCP6004 somem embaixo dele. Pagar por")
    L.append("    6,5 nV/rtHz nao compra desempenho neste sistema.")
    L.append("")
    L.append(f"  * Corrente de bias: sem buffer o erro e "
             f"{res['sem buffer']['offset_rti_mV']-10:.3f} mV acima da meia-celula")
    L.append("    (200 pA do INA333 x 15,3 Mohm de desbalanceamento).")
    L.append("    O MCP6004 (1 pA) reduz esse termo a ~15 uV: resolve 99,5 % do")
    L.append("    problema por 3 % do preco do LMP7721.")
    L.append("")
    L.append(f"  * CMRR: aqui esta o custo real. LMP7721 {lmp['cmrr60_dB']:.1f} dB "
             f"contra MCP6004 {mcp['cmrr60_dB']:.1f} dB (pior caso de datasheet).")
    L.append("    Os buffers ficam ANTES do INA333, entao a conversao de modo comum")
    L.append("    em diferencial que eles cometem NAO e recuperavel depois.")
    L.append(f"    Perda: {lmp['cmrr60_dB']-mcp['cmrr60_dB']:.1f} dB.")
    L.append("")
    L.append(f"  * Offset: Vos de +-4,5 mV (max) do MCP6004, em sentidos opostos nos")
    L.append(f"    dois buffers, leva o offset RTI de {lmp['offset_rti_mV']:.2f} mV para "
             f"{mcp['offset_rti_mV']:.2f} mV.")
    L.append("    Continua sem saturar em G = 11, e e removido digitalmente.")
    L.append("")
    L.append("CONCLUSAO: o LMP7721 so se paga se NAO houver gaiola de Faraday.")
    L.append("Com gaiola, a tensao de modo comum de 60 Hz cai o suficiente para que")
    L.append(f"os {mcp['cmrr60_dB']:.0f} dB do MCP6004 bastem — e economizam US$ "
             f"{lmp['custo_USD']-mcp['custo_USD']:.2f} por placa.")

    txt = "\n".join(L)
    print(txt)
    open(os.path.join(OUT, "05_compara_buffers.txt"), "w",
         encoding="utf-8").write(txt)
