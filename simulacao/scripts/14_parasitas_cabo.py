"""
Parasitas do cabo de eletrodo: comprimento -> resistencia, indutancia e
capacitancia, e o efeito de cada uma sobre o circuito.

Pergunta: ate que comprimento de cabo o front-end continua valendo, e que
tipo de cabo usar? As simulacoes anteriores representaram o cabo apenas por
uma capacitancia concentrada (os 20 pF do roteiro 04). Aqui o cabo e
modelado por comprimento, com os tres parasitas, em escada de N secoes RLC.

Tres tipos de cabo
------------------
A  par de fios soltos, sem blindagem
B  coaxial fino com a malha ligada ao terra analogico
C  coaxial fino com a malha acionada pela guarda (seguidor de tensao)

Valores por metro — derivados, nao copiados de catalogo
-------------------------------------------------------
Condutor de 7 x 0,16 mm (secao de 0,141 mm2, cobre, rho = 0,0172 ohm.mm2/m):
    R = 0,0172 / 0,141 = 0,122 ohm/m
Coaxial de 50 ohm com dieletrico de polietileno (velocidade 0,66 c):
    C = 1 / (Z0 . v) = 101 pF/m        L = Z0 / v = 253 nH/m
Fio solto: a capacitancia para o ambiente e a indutancia dependem da
distancia aos objetos vizinhos; adotam-se valores de ordem de grandeza,
declarados como HIPOTESE:
    C para o terra = 15 pF/m    C entre os dois fios = 40 pF/m    L = 1 uH/m

Modelo do circuito — o mesmo dos roteiros 04 e 05
-------------------------------------------------
Randles assimetrico (1,0/1,3 Mohm; 50/65 Mohm; 100/80 nF), rede de 220 V
acoplada por 20 pF ao corpo da planta, 100 pF do corpo da planta para a
terra (como no roteiro 07), eletrodo de referencia de 10 Mohm,
INA333 comportamental com G = 11, CMRR 100 dB, 9 pF de capacitancia de modo
comum por entrada, filtro 16 kohm / 1 uF.

Uso:  python 14_parasitas_cabo.py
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

RS1, RCT1, CDL1 = 1.0e6, 50e6, 100e-9
RS2, RCT2, CDL2 = 1.3e6, 65e6, 80e-9
VCC, VREF, G = 3.3, 1.65, 11.0
CIN = 9e-12
V_REDE = 220.0
N_SECOES = 5

# --- parasitas por metro --------------------------------------------------
SECAO_MM2 = 7 * math.pi * (0.16 / 2) ** 2
R_M = 0.0172 / SECAO_MM2
Z0, VP = 50.0, 0.66 * 2.998e8
CABOS = {
    "A": dict(nome="par solto, sem blindagem", r=R_M, l=1.0e-6,
              c_terra=15e-12, c_mutua=40e-12, malha=None),
    "B": dict(nome="coaxial, malha no terra", r=R_M, l=Z0 / VP,
              c_terra=1 / (Z0 * VP), c_mutua=0.0, malha="terra"),
    "C": dict(nome="coaxial, malha na guarda", r=R_M, l=Z0 / VP,
              c_terra=1 / (Z0 * VP), c_mutua=0.0, malha="guarda"),
}
COMPRIMENTOS = [0.1, 0.25, 0.5, 1.0, 2.0, 3.0]

INA = dict(g=G, vos=25e-6, ib=200e-12, rin=1e11,
           cmrrv=10 ** (100 / 20), rn=rn(50), fp=3.5e3)


def escada(raw, tag, a, b, cabo, comp):
    """Condutor de a (lado do eletrodo) ate b (lado do amplificador).

    Cada secao: R e L em serie, C em derivacao para o no 'ref_<tag>'.
    'ref_<tag>' e o terra (cabo A e B) ou a guarda (cabo C).
    """
    n = N_SECOES
    r, l, c = cabo["r"] * comp / n, cabo["l"] * comp / n, cabo["c_terra"] * comp / n
    nos = [a] + [f"{tag}{k}" for k in range(1, n)] + [b]
    for k in range(n):
        m = f"{tag}m{k}"
        raw.append(f"R{tag}{k} {nos[k]} {m} {r:.6g}")
        raw.append(f"L{tag}{k} {m} {nos[k+1]} {l:.6g}")
        raw.append(f"C{tag}{k} {nos[k+1]} ref_{tag} {c:.6g}")
    return nos


def build(cabo, comp, ac="diff"):
    ci = Circuit("cabo")
    ci.include(LIB)
    raw = [".option gmin=1e-14 abstol=1e-15 vntol=1e-9 reltol=1e-3",
           f"Vcc vcc 0 dc {VCC}", "Vee vee 0 dc 0", f"Vref vref 0 dc {VREF}",
           f"Vmains mains 0 dc 0 ac {1 if ac == 'cm' else 0}",
           "Ccoup mains body 20p", "Cbody body 0 100p",
           f"Vsig hot body dc 0 ac {1 if ac == 'diff' else 0}",
           f"Rs1 hot n1 {RS1:.6g}", f"Rct1 n1 e1 {RCT1:.6g}", f"Cdl1 n1 e1 {CDL1:.6g}",
           f"Rs2 body n2 {RS2:.6g}", f"Rct2 n2 e2 {RCT2:.6g}", f"Cdl2 n2 e2 {CDL2:.6g}",
           "Rrefe body vref 10Meg"]
    if comp > 0:
        escada(raw, "cp", "e1", "i1", cabo, comp)
        escada(raw, "cn", "e2", "i2", cabo, comp)
        if cabo["malha"] == "guarda":
            # guarda de MODO COMUM: as duas malhas seguem a media das duas
            # entradas (um unico seguidor, como se faz na pratica). Ganho
            # 0,9999: erro de um amp-op de 1 MHz de GBW em 60 Hz, < 1e-4.
            raw.append("Egp ref_cp 0 value={0.9999*(V(i1)+V(i2))/2}")
            raw.append("Egn ref_cn 0 value={0.9999*(V(i1)+V(i2))/2}")
        else:
            raw.append("Vgp ref_cp 0 dc 0")
            raw.append("Vgn ref_cn 0 dc 0")
        if cabo["c_mutua"]:
            raw.append(f"Cmut i1 i2 {cabo['c_mutua'] * comp:.6g}")
        ia, ib = "i1", "i2"
    else:
        ia, ib = "e1", "e2"
    raw += [f"Cinp {ia} 0 {CIN:.6g}", f"Cinn {ib} 0 {CIN:.6g}",
            f"XIA {ia} {ib} vcc vee ina_out vref ina_beh " +
            " ".join(f"{k}={v:.6g}" for k, v in INA.items()),
            "Raa ina_out adc_in 16k", "Caa adc_in vref 1u", "Rload adc_in vref 1e9"]
    ci.raw_spice = "\n".join(raw) + "\n"
    return ci


def ac(cabo, comp, modo):
    s = build(cabo, comp, modo).simulator(temperature=25)
    a = s.ac(start_frequency=0.1 @ u_Hz, stop_frequency=100e3 @ u_Hz,
             number_of_points=40, variation="dec")
    return (np.array(a.frequency), np.abs(np.array(a["ina_out"])),
            np.abs(np.array(a["adc_in"])), np.abs(np.array(a["body"])))


def mede(cabo, comp):
    f, gi, gd, _ = ac(cabo, comp, "diff")
    _, _, gc, vcm = ac(cabo, comp, "cm")
    i = int(np.argmin(np.abs(f - 60)))
    cmrr = 20 * np.log10(gd[i]) - 20 * np.log10(max(gc[i] / max(vcm[i], 1e-30), 1e-30))
    erro_rti = V_REDE * gc[i] / gd[i]           # V RTI por 220 V de rede
    # banda do conjunto fonte + cabo + INA, medida ANTES do filtro RC
    # (o filtro de 10 Hz esconderia qualquer polo acima dele)
    g0 = gi[0]
    k = np.where(gi <= g0 / math.sqrt(2))[0]
    f3 = f[k[0]] if len(k) else float("inf")
    return cmrr, erro_rti, f3


def captacao_magnetica(comp, espacamento, b_tesla):
    """Tensao induzida no laco formado pelos dois fios: V = 2.pi.f.B.A."""
    return 2 * math.pi * 60 * b_tesla * comp * espacamento


def main():
    L = ["=" * 100,
         "PARASITAS DO CABO DE ELETRODO: comprimento -> R, L, C -> efeito no circuito",
         "=" * 100, "",
         "Valores por metro usados no modelo",
         "-" * 100,
         f"  resistencia do condutor (7 x 0,16 mm, cobre) ..... {R_M*1e3:.1f} mohm/m",
         f"  coaxial 50 ohm, v = 0,66c:  C = {1/(Z0*VP)*1e12:.0f} pF/m   "
         f"L = {Z0/VP*1e9:.0f} nH/m",
         "  par solto (hipotese de ordem de grandeza): C terra 15 pF/m, "
         "C mutua 40 pF/m, L 1 uH/m",
         f"  escada de {N_SECOES} secoes RLC por condutor", "",
         f"Referencia sem cabo: ", ""]
    cm0, er0, f30 = mede(CABOS["A"], 0.0)
    L.append(f"  CMRR 60 Hz = {cm0:.1f} dB   erro de rede = {er0*1e6:.1f} uV RTI   "
             f"banda antes do filtro = {f30:.0f} Hz")
    L.append("")
    resultados = {}
    for k, cabo in CABOS.items():
        L += [f"CABO {k} — {cabo['nome']}", "-" * 100,
              f"{'compr. (m)':>11s}{'R (ohm)':>10s}{'L (uH)':>9s}{'C (pF)':>9s}"
              f"{'CMRR 60Hz':>12s}{'erro rede':>13s}{'x sem cabo':>12s}{'banda':>11s}",
              f"{'':>11s}{'':>10s}{'':>9s}{'':>9s}{'(dB)':>12s}{'(uV RTI)':>13s}{'':>12s}{'(Hz)':>11s}"]
        for comp in COMPRIMENTOS:
            cm, er, f3 = mede(cabo, comp)
            resultados[(k, comp)] = (cm, er, f3)
            L.append(f"{comp:>11.2f}{cabo['r']*comp:>10.3f}{cabo['l']*comp*1e6:>9.2f}"
                     f"{cabo['c_terra']*comp*1e12:>9.1f}{cm:>12.1f}{er*1e6:>13.1f}"
                     f"{er/er0:>12.2f}{f3:>11.0f}")
        L.append("")

    L += ["CAPTACAO MAGNETICA DE 60 Hz PELO LACO DOS DOIS FIOS  (V = 2.pi.f.B.A)",
          "-" * 100,
          f"{'compr. (m)':>11s}{'afast. 10 mm':>16s}{'afast. 10 mm':>16s}"
          f"{'trancado':>14s}{'eletrodos 30 cm':>18s}",
          f"{'':>11s}{'B=0,2 uT':>16s}{'B=1 uT':>16s}{'B=1 uT':>14s}{'B=1 uT':>18s}"]
    for comp in COMPRIMENTOS:
        v1 = captacao_magnetica(comp, 0.010, 0.2e-6)
        v2 = captacao_magnetica(comp, 0.010, 1e-6)
        v3 = v2 * 0.01          # par trancado: laco residual ~1 %
        v4 = captacao_magnetica(0.30, 0.10, 1e-6)   # laco na planta, fixo
        L.append(f"{comp:>11.2f}{v1*1e6:>13.3f} uV{v2*1e6:>13.3f} uV"
                 f"{v3*1e6:>11.4f} uV{v4*1e6:>15.2f} uV")
    L += ["  (a ultima coluna e o laco que os fios fecham NA PLANTA, 30 cm x 10 cm;",
          "   independe do comprimento do cabo e nao e reduzido pelo trancamento)", ""]

    # --- leitura ---------------------------------------------------------
    a1, b1, c1 = resultados[("A", 1.0)], resultados[("B", 1.0)], resultados[("C", 1.0)]
    a3, b3, c3 = resultados[("A", 3.0)], resultados[("B", 3.0)], resultados[("C", 3.0)]
    L += ["LEITURA", "-" * 100,
          "1. A resistencia e a indutancia do cabo nao pesam. Tres metros somam",
          f"   {R_M*3:.2f} ohm e no maximo 3 uH; diante de 1 Mohm de eletrodo, e em 60 Hz",
          "   (reatancia de 3 uH = 1,1 mohm), nao alteram nenhuma medida.",
          "   O erro absoluto em uV depende de a ilha estar isolada ou nao (Cap. 5);",
          "   aqui ela esta presa ao terra, o pior caso. Compare pela coluna 'x sem cabo'.",
          "2. Quem pesa e a CAPACITANCIA, pelo mesmo mecanismo do roteiro 04: ela",
          "   forma com a impedancia desbalanceada dos eletrodos dois divisores de",
          "   razoes diferentes e converte modo comum em diferencial.",
          f"3. Coaxial com a malha no terra e o PIOR caso: 1 m -> {b1[0]:.1f} dB e",
          f"   {b1[1]/er0:.1f}x o erro sem cabo; 3 m -> {b3[0]:.1f} dB e {b3[1]/er0:.1f}x. A blindagem",
          "   aterrada protege do campo eletrico, mas multiplica a capacitancia.",
          f"4. O par solto fica no meio: 1 m -> {a1[0]:.1f} dB, 3 m -> {a3[0]:.1f} dB.",
          f"5. Coaxial com a malha na guarda anula a capacitancia do cabo: 1 m ->",
          f"   {c1[0]:.1f} dB e 3 m -> {c3[0]:.1f} dB, praticamente o valor sem cabo",
          f"   ({cm0:.1f} dB). E isso que justifica o canal de guarda.",
          "6. A banda nao e problema em nenhum caso: o polo do cabo com a",
          "   resistencia de 1 Mohm do eletrodo fica acima do corte de 10 Hz do",
          "   filtro anti-aliasing.",
          "7. A captacao magnetica pelo cabo e desprezivel (fracao de uV) se os",
          "   fios forem trancados. O laco que resta e o que os fios fecham na",
          "   propria planta, que nao depende do cabo — por isso o roteiro 01",
          "   injeta 30 uV diferenciais de 60 Hz, valor conservador."]
    txt = "\n".join(L)
    print(txt)
    open(os.path.join(OUT, "19_parasitas_cabo.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
