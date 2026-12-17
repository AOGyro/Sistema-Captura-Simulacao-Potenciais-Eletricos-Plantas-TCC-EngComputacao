"""A cadeia de referencia simulada de verdade, e o ADC interno do ESP32.

PARTE A — O EI-1040
-------------------
Ate aqui a cadeia de referencia entrou na comparacao apenas por numeros de
catalogo citados na tese de Chatterjee (2017). Descobriu-se o que ela e por
dentro: **dois PGA204 (Burr-Brown/TI) e um conversor DCP010515DPB**, que produz
+-15 V a partir dos 5 V da USB. Isso permite simula-la com o MESMO modelo de
eletrodo usado para o circuito proposto, que e a unica forma de comparacao
honesta.

Parametros do PGA204, todos de catalogo:
    corrente de polarizacao ..... +-0,5 nA tipico, +-2 nA maximo
    impedancia de entrada ....... 10 Gohm || 6 pF (dif. e modo comum)
    CMRR em G=100 ............... 110 dB minimo, 123 dB tipico
    offset RTI .................. 10 + 20/G uV tipico
    ruido 0,1 a 10 Hz (G>=100) .. 0,4 uVp-p
    ruido em 10 Hz .............. 16 nV/raiz(Hz)
    alimentacao ................. +-4,5 a +-18 V; faixa de modo comum +-10,5 V

Duas diferencas estruturais em favor do EI-1040 merecem ser medidas, e nao
escondidas: ele tem 6 pF de capacitancia de entrada contra os 9 pF do INA333,
e roda em +-15 V, o que lhe da faixa para usar G=100 onde o circuito proposto,
em 3,3 V de alimentacao simples, so pode usar G=11.

PARTE B — O ADC de 12 bits do proprio ESP32-C3
-----------------------------------------------
Se nao ha isolacao, tambem nao ha razao para o barramento I2C atravessar
barreira nenhuma, e surge a pergunta: da para eliminar o ADS122C04 e usar o
conversor interno do microcontrolador, economizando US$ 8,08?

Numeros de catalogo do ESP32-C3:
    resolucao ................... 12 bits SAR
    nao-linearidade diferencial . -7 a +7 LSB
    nao-linearidade integral .... -12 a +12 LSB
    tensao de referencia ........ 1100 mV nominal, 1000 a 1200 mV entre chips
    condicao de ensaio .......... 25 C, capacitor de 100 nF, **Wi-Fi desligado**

Uso:  python 12_ei1040_e_adc_esp.py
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

# --- interface eletrodo-tecido: IDENTICA para as duas cadeias --------------
RS1, RCT1, CDL1, VHC1 = 1.0e6, 50e6, 100e-9, 0.010
RS2, RCT2, CDL2, VHC2 = 1.3e6, 65e6, 80e-9, 0.020
DZ = (RS2 + RCT2) - (RS1 + RCT1)      # desbalanceamento: 15,3 Mohm
C_COUP, R_REF = 20e-12, 10e6
RUIDO_ELETRODO = 0.717e-6             # piso medido, Vrms em 1 mHz a 10 Hz

K, T = 1.380649e-23, 298.15


def rn_de(en):
    """Resistencia equivalente de ruido a partir da densidade em V/raiz(Hz)."""
    return en ** 2 / (4 * K * T)


CADEIAS = {
    "EI-1040 (2 x PGA204)": dict(
        ib=0.5e-9, cin=6e-12, rin=1e10, cmrr_db=110.0, g=100.0,
        vos=10.2e-6, en=16e-9, vcc=15.0, vee=-15.0, vref=0.0,
        nota="G=100 viavel: +-15 V dao faixa de sobra"),
    "Proposta (INA333)": dict(
        ib=200e-12, cin=9e-12, rin=1e11, cmrr_db=100.0, g=11.0,
        vos=25e-6, en=50e-9, vcc=3.3, vee=0.0, vref=1.65,
        nota="G=11: o offset de meia-celula limita em 3,3 V"),
}


def constroi(c, ac="diff"):
    ci = Circuit("cmp")
    ci.include(LIB)
    ac_d = 1 if ac == "diff" else 0
    ac_c = 1 if ac == "cm" else 0
    raw = [".option gmin=1e-14 abstol=1e-15 vntol=1e-9 reltol=1e-3",
           f"Vcc vcc 0 dc {c['vcc']}", f"Vee vee 0 dc {c['vee']}",
           f"Vref vref 0 dc {c['vref']}",
           f"Vmains mains 0 dc 0 ac {ac_c} sin(0 311.1 60)",
           f"Ccoup mains body {C_COUP:.6g}",
           f"Vsig hot body dc 0 ac {ac_d}",
           f"Rs1 hot n1 {RS1:.6g}", f"Rct1 n1 hc1 {RCT1:.6g}",
           f"Cdl1 n1 hc1 {CDL1:.6g}", f"Vhc1 hc1 e1 dc {-VHC1}",
           f"Rs2 body n2 {RS2:.6g}", f"Rct2 n2 hc2 {RCT2:.6g}",
           f"Cdl2 n2 hc2 {CDL2:.6g}", f"Vhc2 hc2 e2 dc {-VHC2}",
           f"Cinp e1 vref {c['cin']:.6g}", f"Cinn e2 vref {c['cin']:.6g}",
           f"Rrefe body vref {R_REF:.6g}",
           f"XIA e1 e2 vcc vee saida vref ina_beh g={c['g']:.6g} "
           f"vos={c['vos']:.6g} ib={c['ib']:.6g} rin={c['rin']:.6g} "
           f"cmrrv={10 ** (c['cmrr_db'] / 20):.6g} rn={rn_de(c['en']):.6g} "
           f"fp=3.5e3",
           "Rload saida vref 1e9"]
    ci.raw_spice = "\n".join(raw) + "\n"
    return ci


def mede(c):
    """Offset em CC, CMRR em 60 Hz e ruido RTI integrado."""
    # O offset TOTAL mistura duas coisas de sinais opostos: o potencial de
    # meia-celula dos eletrodos (comum as duas cadeias) e o produto da corrente
    # de polarizacao pelo desbalanceamento (o que o requisito R2 governa).
    # Compara-los somados leva a conclusao invertida — o amplificador de PIOR
    # corrente de polarizacao chega a exibir offset total MENOR, por acaso de
    # sinal. Por isso o termo de I_B e isolado, rodando o mesmo circuito com
    # ib = 0 e subtraindo.
    op = constroi(c).simulator(temperature=25).operating_point()
    off_rti = (float(op["saida"]) - c["vref"]) / c["g"]
    c0 = dict(c, ib=0.0)
    op0 = constroi(c0).simulator(temperature=25).operating_point()
    off_semib = (float(op0["saida"]) - c["vref"]) / c["g"]
    termo_ib = off_rti - off_semib

    def ganho(m, f0=60.0):
        sm = constroi(c, m).simulator(temperature=25)
        a = sm.ac(start_frequency=1 @ u_Hz, stop_frequency=1e3 @ u_Hz,
                  number_of_points=20, variation="dec")
        f = np.array(a.frequency)
        v = np.abs(np.array(a["saida"]) - np.array(a["vref"]))
        return v[int(np.argmin(np.abs(f - f0)))]

    cmrr = 20 * math.log10(max(ganho("diff"), 1e-30) /
                           max(ganho("cm"), 1e-30))

    # O PySpice 1.5 so expoe os TOTAIS integrados da analise .NOISE
    # (inoise_total / onoise_total), nao a densidade espectral. Como o que
    # interessa aqui e justamente o ruido integrado na banda do instrumento,
    # o total ja e a grandeza certa — e vem referido a entrada de graca.
    sn = constroi(c).simulator(temperature=25)
    n = sn.noise(output_node="saida", ref_node="vref", src="Vsig",
                 points=10, start_frequency=1 @ u_mHz,
                 stop_frequency=10 @ u_Hz, variation="dec")
    integ = float(np.array(n.nodes["inoise_total"]).ravel()[0])
    return dict(off=off_rti, off_semib=off_semib, termo_ib=termo_ib,
                cmrr=cmrr, ruido=integ)


# ==========================================================================
if __name__ == "__main__":
    L = []
    def log(s=""):
        print(s); L.append(s)

    log("=" * 100)
    log("PARTE A — A CADEIA DE REFERENCIA SIMULADA, NAO CITADA")
    log("=" * 100)
    log("")
    log("O EI-1040 e composto por dois PGA204 e um conversor DCP010515DPB que")
    log("gera +-15 V a partir dos 5 V da USB. Simula-lo com o MESMO modelo de")
    log("eletrodo e a unica comparacao honesta possivel.")
    log("")
    log(f"  Desbalanceamento de impedancia dos eletrodos: {DZ/1e6:.1f} Mohm")
    log("")
    log(f"{'cadeia':<24s}{'I_B':>9s}{'C_in':>8s}{'ganho':>8s}"
        f"{'erro de I_B':>14s}{'CMRR 60 Hz':>13s}{'ruido RTI':>13s}")
    log("-" * 100)
    r = {}
    for nome, c in CADEIAS.items():
        r[nome] = mede(c)
        log(f"{nome:<24s}{c['ib']*1e12:>7.0f} pA{c['cin']*1e12:>6.0f} pF"
            f"{c['g']:>8.0f}{r[nome]['termo_ib']*1e3:>12.3f} mV"
            f"{r[nome]['cmrr']:>11.1f} dB{r[nome]['ruido']*1e6:>11.3f} uV")
    log("")

    a, b = "EI-1040 (2 x PGA204)", "Proposta (INA333)"
    log("  LEITURA")
    log("  " + "-" * 96)
    log("  1. ERRO EM CORRENTE CONTINUA — o requisito dominante do trabalho")
    log("")
    log("     ATENCAO ao que se compara. O offset TOTAL soma duas parcelas de")
    log("     sinais opostos, e comparar os totais inverte a conclusao:")
    log("")
    log(f"{'':<8s}{'total':>14s}{'so meia-celula':>18s}{'so I_B':>14s}")
    for k in (a, b):
        log(f"     {k:<20s}{r[k]['off']*1e3:>9.3f} mV"
            f"{r[k]['off_semib']*1e3:>15.3f} mV{r[k]['termo_ib']*1e3:>11.3f} mV")
    log("")
    log(f"     Pelo TOTAL, o EI-1040 parece melhor ({r[a]['off']*1e3:.2f} contra")
    log(f"     {r[b]['off']*1e3:.2f} mV) — mas isso e acaso de sinal: a corrente de")
    log("     polarizacao maior dele cancela parte da meia-celula.")
    log("")
    log("     O termo que o requisito R2 governa e o de I_B, isolado:")
    log(f"       EI-1040 .... {abs(r[a]['termo_ib'])*1e3:6.3f} mV   (0,5 nA sobre {DZ/1e6:.1f} Mohm)")
    log(f"       Proposta ... {abs(r[b]['termo_ib'])*1e3:6.3f} mV   (200 pA sobre a mesma assimetria)")
    log(f"     A proposta e {abs(r[a]['termo_ib']/r[b]['termo_ib']):.1f}x melhor NESSE termo, que e o que a")
    log("     tese central afirma — e que so aparece quando se separa a parcela.")
    log("")
    log("  2. CMRR EFETIVO — os dois caem pelo MESMO mecanismo")
    log(f"     EI-1040 .... {r[a]['cmrr']:6.1f} dB   (catalogo: 110 dB em G=100)")
    log(f"     Proposta ... {r[b]['cmrr']:6.1f} dB   (catalogo: 100 dB)")
    log("     Nenhum dos dois entrega o valor de catalogo, e a diferenca entre")
    log(f"     eles e de apenas {abs(r[a]['cmrr']-r[b]['cmrr']):.1f} dB — contra 10 dB de diferenca nos")
    log("     catalogos. O limite e o desbalanceamento dos eletrodos, e ele nao")
    log("     depende de qual amplificador se compra.")
    log("")
    log("     Nota: os valores absolutos aqui (85 e 82 dB) sao maiores que os")
    log("     59,4 dB da Secao 4.2.1 porque este ensaio nao inclui o")
    log("     descasamento de capacitancia de entrada entre os dois ramos, que")
    log("     aquela secao modela. O que vale desta tabela e a COMPARACAO entre")
    log("     as duas cadeias, medidas em condicoes identicas.")
    log("")
    log("  3. RUIDO — o eletrodo domina os dois")
    log(f"     EI-1040 .... {r[a]['ruido']*1e6:6.3f} uVrms   (PGA204: 16 nV/rHz)")
    log(f"     Proposta ... {r[b]['ruido']*1e6:6.3f} uVrms   (INA333: 50 nV/rHz)")
    log(f"     Diferenca de {abs(r[a]['ruido']-r[b]['ruido'])/r[b]['ruido']*100:.1f} %, apesar de o PGA204 ser 3x mais")
    log("     silencioso. E a confirmacao mais direta de que o transdutor manda.")
    log("")
    log("  4. ONDE O EI-1040 E GENUINAMENTE SUPERIOR")
    log("     Alimentado em +-15 V, ele tem faixa para G=100 sem saturar com o")
    log("     offset de meia-celula. O circuito proposto, em 3,3 V de")
    log("     alimentacao simples, fica limitado a G=11 e precisa delegar o")
    log("     ganho restante ao amplificador programavel do conversor.")
    log("     Isso nao e defeito de projeto: e o preco de operar por bateria.")
    log("")

    # ------------------------------------------------------------------
    log("=" * 100)
    log("PARTE B — E SE O CONVERSOR FOR O DE 12 BITS DO PROPRIO ESP32-C3?")
    log("=" * 100)
    log("")
    FUNDO = 2.450          # V, faixa util com atenuacao de 11 dB
    BITS = 12
    DNL, INL = 7, 12       # LSB, catalogo do ESP32-C3
    G = 11.0
    lsb = FUNDO / (2 ** BITS)
    log(f"  Fundo de escala (atenuacao de 11 dB) ....... {FUNDO*1e3:.0f} mV")
    log(f"  Degrau ideal de 12 bits .................... {lsb*1e6:.1f} uV")
    log(f"  Degrau referido a entrada, com G={G:.0f} ......... {lsb/G*1e6:.1f} uV RTI")
    log(f"  Piso de ruido do sistema ................... {RUIDO_ELETRODO*1e6:.3f} uVrms RTI")
    log("")
    log(f"  Um unico degrau do conversor ja vale {lsb/G/RUIDO_ELETRODO:.0f} VEZES todo o")
    log("  piso de ruido do sistema. O conversor deixa de medir o sinal e passa")
    log("  a medir a propria quantizacao.")
    log("")
    log("  E o degrau IDEAL nao e o que se obtem. Com a nao-linearidade")
    log(f"  diferencial de catalogo (-{DNL} a +{DNL} LSB), o degrau efetivo chega a")
    log(f"  {lsb*(1+2*DNL)*1e3:.2f} mV, ou {lsb*(1+2*DNL)/G*1e6:.0f} uV RTI — {lsb*(1+2*DNL)/G/RUIDO_ELETRODO:.0f} vezes o piso.")
    log("")
    log(f"{'grandeza':<40s}{'ADS122C04':>20s}{'ESP32-C3':>24s}")
    log("-" * 100)
    sinal_pp = 9.64e-3
    linhas = [
        ("resolucao nominal", "24 bits", "12 bits"),
        ("amplificador de ganho programavel", "1 a 128", "nenhum"),
        ("referencia", "interna, 2,048 V", "1,0 a 1,2 V entre chips"),
        ("nulos em 50 e 60 Hz (SINC3)", "sim, a 20 SPS", "nenhum"),
        ("degrau referido a entrada, G=11",
         f"{2.048/2**24/G*1e9:.1f} nV", f"{lsb/G*1e6:.0f} uV"),
        ("niveis sobre o sinal de 9,64 mVpp",
         f"{sinal_pp*G/(2.048/2**24):.3e}", f"{sinal_pp*G/lsb:.0f}"),
        ("idem, com a DNL de catalogo", "—", f"{sinal_pp*G/(lsb*(1+2*DNL)):.0f}"),
        ("custo", "US$ 8,08", "US$ 0,00"),
    ]
    for k, v1, v2 in linhas:
        log(f"{k:<40s}{v1:>20s}{v2:>24s}")
    log("")

    log("  O QUE A SOBREAMOSTRAGEM RESOLVE — E O QUE NAO RESOLVE")
    log("  " + "-" * 96)
    fs_esp, fs_util = 100e3, 20.0
    osr = fs_esp / fs_util
    bits_ganhos = math.log2(math.sqrt(osr))
    log(f"  O sinal termina em 10 Hz, e o conversor amostra a {fs_esp/1e3:.0f} kSPS. Ha,")
    log(f"  portanto, {osr:.0f} vezes de sobreamostragem disponivel de graca.")
    log(f"  Para ruido BRANCO, isso vale {bits_ganhos:.1f} bits — levando os 12 bits")
    log(f"  nominais a {12+bits_ganhos:.1f} bits efetivos.")
    log("")
    log("  Mas a nao-linearidade diferencial NAO e ruido branco: e um erro")
    log("  ESTATICO, que se repete identico a cada leitura do mesmo valor de")
    log("  entrada. Media nao remove erro estatico. Sem dither deliberado, os")
    log(f"  {lsb*(1+2*DNL)/G*1e6:.0f} uV RTI de degrau efetivo permanecem apos qualquer media.")
    log("")
    log("  Acrescente-se que a DNL e a INL de catalogo sao medidas a 25 C, com")
    log("  capacitor de 100 nF na entrada e **Wi-Fi desligado**. Num no que")
    log("  transmite, o conversor divide o silicio com o processador e com o")
    log("  radio, e nao ha numero de catalogo para essa condicao.")
    log("")
    log("  VEREDITO")
    log("  " + "-" * 96)
    g_nec = FUNDO / sinal_pp
    log(f"  Para que o sinal de 9,64 mVpp ocupasse o fundo de escala, seria")
    log(f"  necessario ganho de {g_nec:.0f}. Com esse ganho, o offset de meia-celula")
    log(f"  de 10 mV sozinho produziria {10e-3*g_nec:.1f} V — muito alem do fundo de")
    log("  escala. O conversor interno so seria utilizavel com cancelamento")
    log("  ativo de offset ANTES do ganho, que e justamente o circuito que a")
    log("  arquitetura proposta evita ter.")
    log("")
    log(f"  Economizar os US$ 8,08 do ADS122C04 custa {lsb*(1+2*DNL)/G/RUIDO_ELETRODO:.0f} vezes o piso de")
    log("  ruido do sistema. E o unico bloco da lista de materiais em que o")
    log("  componente mais caro se paga: ele e o unico que ve o sinal depois de")
    log("  amplificado apenas 11 vezes.")

    open(os.path.join(OUT, "17_ei1040_e_adc_esp.txt"), "w",
         encoding="utf-8").write("\n".join(L))
    print("\ngravado: 17_ei1040_e_adc_esp.txt")
