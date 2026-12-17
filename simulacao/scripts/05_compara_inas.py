"""
Comparativo de amplificadores de instrumentacao para o front-end PMI.

Oito candidatos, todos com estoque na LCSC em 2026-08-23. Os numeros vem dos
datasheets do fabricante (arquivos em 02_Hardware/datasheets/); o que nao pude
confirmar em datasheet esta marcado como None e aparece como "n/d" no relatorio
— nao invento valor.

Alem da tabela de catalogo, cada candidato e SIMULADO no circuito real (mesma
interface de Randles, mesmo desbalanceamento de eletrodo, mesmo acoplamento de
rede) para medir offset, CMRR efetivo e ruido referido a entrada.

Uso:  python 05_compara_inas.py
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

K4T = 1.656e-20
rn = lambda en: (en * 1e-9) ** 2 / K4T

# --- interface eletrodo-tecido, igual as demais simulacoes -----------------
RS1, RCT1, CDL1 = 1.0e6, 50e6, 100e-9
RS2, RCT2, CDL2 = 1.3e6, 65e6, 80e-9
VHC1, VHC2 = 5e-3, -5e-3
VCC, VREF = 3.3, 1.65
CIN_CM = 9e-12          # capacitancia de modo comum tipica da entrada


# ===========================================================================
# CATALOGO — todos os valores conferidos em datasheet, salvo onde indicado
# ===========================================================================
CAND = [
    dict(nome="INA333", lcsc="C19450", preco=1.7404, estoque=4307,
         vs=(1.8, 5.5), ganho="1 a 1000 (Rg)", g_max=1000,
         cmrr_db=100, cmrr_nota="min, DC-60 Hz, G=10 (110 tip)",
         en=50.0, ruido_lf=1.0, ib=200e-12, vos=25e-6,
         zin_r=100e9, zin_c=3e-12, sr=0.16, bw_g11=3.5e3, iq=50e-6,
         vcm="(V-)+0,1 a (V+)-0,1", ref_baixa_imp=True, ref_rin=300e3,
         extras="Rg (1 R) + buffer de REF (2 R + 1 C + 1 amp-op)",
         fonte="SBOS514"),
    dict(nome="INA350CDS", lcsc="C5213940", preco=0.3951, estoque=399,
         vs=(1.8, 5.5), ganho="30 ou 50 (fixo)", g_max=50,
         cmrr_db=95, cmrr_nota="tip na regiao alta (VCM<=V+-1); 62 min na faixa cheia",
         en=36.0, ruido_lf=3.2, ib=0.65e-12, vos=0.2e-3,
         zin_r=100e9, zin_c=9e-12, sr=0.24, bw_g11=100e3 / 30, iq=100e-6,
         vcm="(V-)+0,1 a (V+)-1 para 95 dB", ref_baixa_imp=True, ref_rin=60e3,
         extras="nenhum Rg + buffer de REF (2 R + 1 C + 1 amp-op)",
         fonte="SBOSA05"),
    dict(nome="INA326", lcsc="C179740", preco=5.8166, estoque=841,
         vs=(2.7, 5.5), ganho="<0,1 a >10000 (R1,R2)", g_max=10000,
         cmrr_db=100, cmrr_nota="min (114 tip), entrada rail-to-rail",
         en=97.0, ruido_lf=4.0, ib=2e-9, vos=100e-6,
         zin_r=100e9, zin_c=None, sr=None, bw_g11=1e3, iq=2.4e-3,
         vcm="rail-to-rail: (V-)-0,02 a (V+)+0,1", ref_baixa_imp=False,
         ref_rin=None,
         extras="R1 + R2 + 2 C de filtro; REF NAO exige buffer",
         fonte="SBOS223"),
    dict(nome="AD8237", lcsc="C12086", preco=7.2463, estoque=156,
         vs=(1.8, 5.5), ganho="1 a 1000 (2 R)", g_max=1000,
         cmrr_db=106, cmrr_nota="tip (LCSC informa 140 dB em ganho alto)",
         en=None, ruido_lf=None, ib=650e-12, vos=75e-6,
         zin_r=None, zin_c=None, sr=0.05, bw_g11=None, iq=115e-6,
         vcm="rail-to-rail", ref_baixa_imp=False, ref_rin=None,
         extras="2 R de ganho; REF aceita divisor resistivo direto",
         fonte="parcial: pagina ADI + LCSC (PDF nao acessivel)"),
    dict(nome="INA828", lcsc="C544342", preco=1.6411, estoque=3269,
         vs=(4.5, 36), ganho="1 a 1000 (Rg)", g_max=1000,
         cmrr_db=110, cmrr_nota="min, G=10",
         en=7.0, ruido_lf=None, ib=None, vos=50e-6,
         zin_r=100e9, zin_c=10e-12, sr=1.2, bw_g11=260e3, iq=650e-6,
         vcm="(V-)+2 a (V+)-2", ref_baixa_imp=True, ref_rin=None,
         extras="Rg + buffer de REF", fonte="SBOS724"),
    dict(nome="INA821", lcsc="C2870200", preco=2.0501, estoque=9875,
         vs=(4.5, 36), ganho="1 a 10000 (Rg)", g_max=10000,
         cmrr_db=112, cmrr_nota="min, G=10",
         en=7.0, ruido_lf=None, ib=0.5e-9, vos=35e-6,
         zin_r=100e9, zin_c=7e-12, sr=2.0, bw_g11=290e3, iq=650e-6,
         vcm="(V-)+2 a (V+)-2", ref_baixa_imp=True, ref_rin=10e3,
         extras="Rg + buffer de REF (RIN de 10 k exige buffer forte)",
         fonte="SBOS823"),
]


def viavel_33v(c):
    """O candidato opera em 3,3 V de alimentacao unica?"""
    lo, hi = c["vs"]
    if lo > 3.3:
        return False, f"alimentacao minima {lo} V"
    if "+2 a (V+)-2" in c["vcm"]:
        return False, "faixa de modo comum vazia em 3,3 V"
    return True, ""


# ===========================================================================
# SIMULACAO no circuito real
# ===========================================================================
def build(c, ganho, ac="diff", cin=CIN_CM, ref_sem_buffer=False):
    ci = Circuit("cmp")
    ci.include(LIB)
    # REF sem buffer: divisor de 50 k em serie com o pino REF. O efeito no
    # CMRR e proporcional a Rfonte/RIN do proprio REF.
    cmrrv = 10 ** (c["cmrr_db"] / 20)
    if ref_sem_buffer and c["ref_baixa_imp"] and c["ref_rin"]:
        eps = 50e3 / c["ref_rin"]
        cmrrv = min(cmrrv, 1 / (4 * eps))
    raw = [".option gmin=1e-14 abstol=1e-15 vntol=1e-9 reltol=1e-3",
           f"Vcc vcc 0 dc {VCC}", "Vee vee 0 dc 0", f"Vref vref 0 dc {VREF}",
           f"Vmains mains 0 dc 0 ac {1 if ac=='cm' else 0} sin(0 311.1 60)",
           "Ccoup mains body 20p",
           f"Vsig hot body dc 0 ac {1 if ac=='diff' else 0}",
           f"Rs1 hot n1 {RS1:.6g}", f"Rct1 n1 e1 {RCT1:.6g}",
           f"Cdl1 n1 e1 {CDL1:.6g}", f"Vhc1 e1 e1p dc {-VHC1}",
           f"Rs2 body n2 {RS2:.6g}", f"Rct2 n2 e2 {RCT2:.6g}",
           f"Cdl2 n2 e2 {CDL2:.6g}", f"Vhc2 e2 e2p dc {-VHC2}",
           "Rrefe body vref 10Meg"]
    if cin:
        raw += [f"Cinp e1p 0 {cin:.6g}", f"Cinn e2p 0 {cin:.6g}"]
    p = dict(g=ganho, vos=c["vos"], ib=c["ib"] or 1e-12,
             rin=c["zin_r"] or 1e11, cmrrv=cmrrv,
             rn=rn(c["en"] or 50.0), fp=c["bw_g11"] or 3.5e3)
    raw.append("XIA e1p e2p vcc vee ina_out vref ina_beh " +
               " ".join(f"{k}={v:.6g}" for k, v in p.items()))
    raw += ["Raa ina_out adc_in 16k", "Caa adc_in vref 1u",
            "Rload adc_in vref 1e9"]
    ci.raw_spice = "\n".join(raw) + "\n"
    return ci


def mede(c, ganho, cin=CIN_CM, ref_sem_buffer=False):
    r = {}
    op = build(c, ganho, cin=cin,
               ref_sem_buffer=ref_sem_buffer).simulator(temperature=25).operating_point()
    v = float(np.array(op.nodes["adc_in"]).ravel()[0])
    r["off_rti_mV"] = (v - VREF) / ganho * 1e3
    r["satura"] = v > VCC or v < 0

    def ac(modo):
        s = build(c, ganho, modo, cin, ref_sem_buffer).simulator(temperature=25)
        a = s.ac(start_frequency=1 @ u_Hz, stop_frequency=1e3 @ u_Hz,
                 number_of_points=20, variation="dec")
        return (np.array(a.frequency), np.abs(np.array(a["adc_in"])),
                np.abs(np.array(a["body"])))
    f, gd, _ = ac("diff")
    _, gc, vcm = ac("cm")
    i = int(np.argmin(np.abs(f - 60)))
    r["cmrr60"] = (20 * math.log10(max(gd[i], 1e-30)) -
                   20 * math.log10(max(gc[i] / max(vcm[i], 1e-30), 1e-30)))

    s = build(c, ganho, cin=cin, ref_sem_buffer=ref_sem_buffer).simulator(temperature=25)
    n = s.noise(output_node="adc_in", ref_node="vref", src="vsig", points=10,
                start_frequency=1e-3 @ u_Hz, stop_frequency=10 @ u_Hz,
                variation="dec")
    r["ruido_uVrms"] = float(np.array(n.nodes["inoise_total"]).ravel()[0]) * 1e6
    return r


def fmt(v, casas=2, sufixo=""):
    return "n/d" if v is None else f"{v:.{casas}f}{sufixo}"


if __name__ == "__main__":
    L = []
    def log(s=""):
        print(s); L.append(s)

    log("=" * 118)
    log("COMPARATIVO DE AMPLIFICADORES DE INSTRUMENTACAO — front-end PMI")
    log("=" * 118)
    log("")
    log("PARTE 1 — CATALOGO (valores de datasheet; 'n/d' = nao confirmado)")
    log("-" * 118)
    log(f"{'':<11s}{'US$':>7s}{'estq':>7s}{'VS (V)':>12s}{'CMRR':>7s}"
        f"{'en':>8s}{'0,1-10Hz':>10s}{'IB':>10s}{'SR':>8s}{'Iq':>9s}{'Zin':>14s}")
    log(f"{'':<11s}{'1un':>7s}{'':>7s}{'unica':>12s}{'dB':>7s}"
        f"{'nV/rHz':>8s}{'uVpp':>10s}{'':>10s}{'V/us':>8s}{'':>9s}{'':>14s}")
    log("-" * 118)
    for c in CAND:
        ib = c["ib"]
        ib_s = "n/d" if ib is None else (f"{ib*1e12:.2f} pA" if ib < 1e-9
                                         else f"{ib*1e9:.2f} nA")
        iq = c["iq"]
        iq_s = f"{iq*1e6:.0f} uA" if iq < 1e-3 else f"{iq*1e3:.1f} mA"
        zin = "n/d" if c["zin_r"] is None else (
            f"{c['zin_r']/1e9:.0f}G" +
            ("" if c["zin_c"] is None else f"||{c['zin_c']*1e12:.0f}p"))
        log(f"{c['nome']:<11s}{c['preco']:>7.2f}{c['estoque']:>7d}"
            f"{f'{c[chr(118)+chr(115)][0]}-{c[chr(118)+chr(115)][1]}':>12s}"
            f"{c['cmrr_db']:>7d}{fmt(c['en'],0):>8s}{fmt(c['ruido_lf'],1):>10s}"
            f"{ib_s:>10s}{fmt(c['sr'],2):>8s}{iq_s:>9s}{zin:>14s}")
    log("")
    log("GANHO, MODO COMUM E COMPONENTES EXTRAS")
    log("-" * 118)
    for c in CAND:
        ok, motivo = viavel_33v(c)
        log(f"  {c['nome']:<11s} ganho: {c['ganho']:<24s} VCM: {c['vcm']}")
        log(f"  {'':<11s} extras: {c['extras']}")
        log(f"  {'':<11s} REF exige baixa impedancia: "
            f"{'SIM' if c['ref_baixa_imp'] else 'NAO'}"
            f"{f' (RIN = {c[chr(114)+chr(101)+chr(102)+chr(95)+chr(114)+chr(105)+chr(110)]/1e3:.0f} k)' if c['ref_rin'] else ''}"
            f"   |   3,3 V: {'viavel' if ok else 'INVIAVEL - ' + motivo}")
        log(f"  {'':<11s} CMRR: {c['cmrr_nota']}   |   fonte: {c['fonte']}")
        log("")

    # ------------------------------------------------------------------
    log("=" * 118)
    log("PARTE 2 — SIMULACAO no circuito real (Randles + 30 % de desbalanceamento")
    log("           + 9 pF de capacitancia de entrada + acoplamento de rede)")
    log("=" * 118)
    log("")
    log(f"{'':<11s}{'G':>6s}{'offset RTI':>13s}{'CMRR 60Hz':>12s}"
        f"{'ruido RTI':>12s}{'sat':>6s}   observacao")
    log(f"{'':<11s}{'':>6s}{'(mV)':>13s}{'(dB)':>12s}{'(uVrms)':>12s}{'':>6s}")
    log("-" * 118)
    res = {}
    for c in CAND:
        ok, motivo = viavel_33v(c)
        if not ok:
            log(f"{c['nome']:<11s}{'—':>6s}{'—':>13s}{'—':>12s}{'—':>12s}"
                f"{'—':>6s}   NAO SIMULADO: {motivo}")
            continue
        g = 11.0 if c["g_max"] >= 11 else float(c["g_max"])
        if c["nome"].startswith("INA350"):
            g = 30.0
        r = mede(c, g)
        res[c["nome"]] = r
        log(f"{c['nome']:<11s}{g:>6.0f}{r['off_rti_mV']:>13.3f}"
            f"{r['cmrr60']:>12.1f}{r['ruido_uVrms']:>12.4f}"
            f"{'SIM' if r['satura'] else 'nao':>6s}")
    log("")

    # ------------------------------------------------------------------
    log("PARTE 3 — O QUE ACONTECE SEM O BUFFER DE REF")
    log("-" * 118)
    log("Divisor resistivo de 50 kohm ligado direto no pino REF, sem seguidor.")
    log("A impedancia da fonte desbalanceia a rede interna do amplificador de")
    log("diferenca; o CMRR resultante e limitado a ~1/(4*Rfonte/RIN).")
    log("")
    log(f"{'':<11s}{'com buffer':>14s}{'sem buffer':>14s}{'perda':>10s}"
        f"   componentes economizados")
    log("-" * 118)
    for c in CAND:
        ok, _ = viavel_33v(c)
        if not ok:
            continue
        g = 11.0 if c["g_max"] >= 11 else float(c["g_max"])
        if c["nome"].startswith("INA350"):
            g = 30.0
        com = res[c["nome"]]["cmrr60"]
        sem = mede(c, g, ref_sem_buffer=True)["cmrr60"]
        econ = "1 amp-op + 1 C" if c["ref_baixa_imp"] else "nenhum (ja dispensa)"
        log(f"{c['nome']:<11s}{com:>14.1f}{sem:>14.1f}{sem-com:>10.1f}   {econ}")
    log("")

    txt = "\n".join(L)
    open(os.path.join(OUT, "08_compara_inas.txt"), "w",
         encoding="utf-8").write(txt)
