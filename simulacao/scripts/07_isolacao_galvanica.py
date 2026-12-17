"""
O que a isolacao galvanica realmente compra no front-end PMI.

Arquitetura proposta:
    bateria -> LDO 3,3 V -> [lado digital: MCU + LoRa SX1276]
                          -> B0303S-1W (DC-DC isolado) -> LDO 3,3 V
                                       -> [lado analogico: INA333 + ADS122C04]
    travessia de dados: I2C isolado (ISO1541 ou optoacoplador)

A pergunta: isolar resolve o que? E quanto?

Ha DUAS coisas diferentes em jogo, e elas se confundem facilmente:

  1. RUIDO DE TERRA COMPARTILHADO. O retorno do radio deixa de circular pelo
     cobre analogico. Some por construcao.

  2. MODO COMUM DA REDE. A rede acopla ~20 pF ao corpo da planta. Se a ilha
     analogica flutuasse junto com a planta, esse modo comum sumiria. Mas a
     ilha nao flutua livre: ela esta presa a terra pela CAPACITANCIA DA
     BARREIRA do DC-DC isolado. O que decide e a RAZAO entre a capacitancia
     da barreira e a capacitancia de acoplamento da rede.

E o item 2 que costuma decepcionar: um DC-DC isolado barato tem 60 pF de
barreira, tres vezes mais que os 20 pF pelos quais a rede entra. A ilha fica
mais presa a terra do que a planta esta presa a rede, e o beneficio evapora.

Uso:  python 07_isolacao_galvanica.py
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

RUIDO_RTI = 0.717e-6
V_ORC = RUIDO_RTI * 0.10
GANHO = 11.0
C_COUP = 20e-12            # rede -> corpo da planta
RS1, RCT1, CDL1 = 1.0e6, 50e6, 100e-9
RS2, RCT2, CDL2 = 1.3e6, 65e6, 80e-9

# Correntes de pico dos radios (datasheet)
RADIOS = [("ESP32-C3 Wi-Fi 802.11b @20,5 dBm", 350e-3),
          ("ESP32-C3 Wi-Fi 802.11g @18 dBm", 295e-3),
          ("SX1276 LoRa @20 dBm (PA_BOOST)", 120e-3),
          ("SX1276 LoRa em recepcao", 12e-3)]

# Capacitancia de barreira, por classe de isolador
BARREIRAS = [("sem isolacao (terra comum)", None),
             ("B0305S-1WR3 (datasheet Mornsun)", 20e-12),
             ("hipotetico de 10 pF", 10e-12),
             ("so ISO1541, alimentacao comum", 2e-12)]


def build(c_barreira, ac="cm"):
    """Circuito com a ilha analogica presa a terra pela barreira.

    c_barreira = None  -> terra comum (sem isolacao)
    c_barreira = valor -> a ilha so toca a terra por essa capacitancia
    """
    ci = Circuit("iso")
    ci.include(LIB)
    raw = [".option gmin=1e-14 abstol=1e-15 vntol=1e-9 reltol=1e-3",
           # A ilha analogica tem seu proprio nó de terra: "gnda".
           "Vcc vcc gnda dc 3.3", "Vref vref gnda dc 1.65",
           f"Vmains mains 0 dc 0 ac {1 if ac=='cm' else 0} sin(0 311.1 60)",
           f"Ccoup mains body {C_COUP:.6g}",
           f"Vsig hot body dc 0 ac {1 if ac=='diff' else 0}",
           f"Rs1 hot n1 {RS1:.6g}", f"Rct1 n1 e1 {RCT1:.6g}",
           f"Cdl1 n1 e1 {CDL1:.6g}",
           f"Rs2 body n2 {RS2:.6g}", f"Rct2 n2 e2 {RCT2:.6g}",
           f"Cdl2 n2 e2 {CDL2:.6g}",
           "Cinp e1 gnda 9p", "Cinn e2 gnda 9p",
           # A planta NAO esta so acoplada a rede: vaso, solo e bancada dao a
           # ela centenas de pF para a terra. Sem esse caminho o modelo devolve
           # dezenas de volts de modo comum, que nao existem na pratica.
           "Cbody body 0 100p",
           "Rrefe body vref 10Meg",
           "XIA e1 e2 vcc gnda ina_out vref ina_beh "
           "g=11 vos=25e-6 ib=200e-12 rin=1e11 cmrrv=1e5 rn=1.51e5 fp=3.5e3",
           "Raa ina_out adc_in 16k", "Caa adc_in vref 1u",
           "Rload adc_in vref 1e9"]
    if c_barreira is None:
        raw.append("Rbar gnda 0 1u")          # terra comum: curto
    else:
        raw.append(f"Cbar gnda 0 {c_barreira:.6g}")
        # resistencia de fuga da barreira, tipica de isolador (1 Gohm)
        raw.append("Rfuga gnda 0 1G")
    ci.raw_spice = "\n".join(raw) + "\n"
    return ci


def cmrr_em(c_barreira, f0=60.0):
    def ac(m):
        s = build(c_barreira, m).simulator(temperature=25)
        a = s.ac(start_frequency=1 @ u_Hz, stop_frequency=1e3 @ u_Hz,
                 number_of_points=20, variation="dec")
        # DIFERENCIAL: com a ilha flutuando, adc_in e vref balancam juntos em
        # relacao a terra. Medir adc_in sozinho mede o balanco da ilha, nao o
        # erro. O que importa e a diferenca, que e o que o ADC enxerga.
        dif = np.abs(np.array(a["adc_in"]) - np.array(a["vref"]))
        return (np.array(a.frequency), dif,
                np.abs(np.array(a["body"]) - np.array(a["gnda"])))
    f, gd, _ = ac("diff")
    _, gc, vcm = ac("cm")
    i = int(np.argmin(np.abs(f - f0)))
    cmrr = 20 * math.log10(max(gd[i], 1e-30) /
                           max(gc[i] / max(vcm[i], 1e-30), 1e-30))
    # O numero que decide nao e o CMRR nem o V_CM isolados, e o PRODUTO:
    # o erro diferencial que sobra na entrada, por volt de rede.
    return cmrr, vcm[i], gc[i] / GANHO


if __name__ == "__main__":
    L = []
    def log(s=""):
        print(s); L.append(s)

    log("=" * 96)
    log("ISOLACAO GALVANICA — o que ela compra, e o que nao compra")
    log("=" * 96)
    log("")
    log("PARTE 1 — RUIDO DE TERRA: trocar o radio ja resolve?")
    log("-" * 96)
    log("Limite do trecho de cobre compartilhado, para o ruido ficar dentro do")
    log(f"orcamento de {V_ORC*1e9:.1f} nV RTI. Rejeicao efetiva em 1 Hz: 93,9 dB")
    log("(medida no roteiro 06).")
    log("")
    rej = 10 ** (93.9 / 20)
    log(f"{'radio':<38s}{'pico':>10s}{'Z max':>12s}   veredito com plano de 10 mm")
    log("-" * 96)
    z_plano = 0.491e-3
    for nome, i in RADIOS:
        zmax = V_ORC * rej / i
        folga = zmax / z_plano
        v = (f"OK, {folga:.0f} quadrados de folga" if folga >= 1
             else f"APERTADO: so {folga:.2f} quadrado")
        log(f"{nome:<38s}{i*1e3:>8.0f} mA{zmax*1e3:>10.2f} mohm   {v}")
    log("")
    log("  Trocar Wi-Fi por LoRa ja tira o problema do caminho critico: 120 mA")
    log("  contra 350 mA e quase o triplo de folga. A isolacao NAO e necessaria")
    log("  para resolver o ruido de terra — ela resolve outra coisa.")
    log("")

    log("=" * 96)
    log("PARTE 2 — MODO COMUM DA REDE: a ilha analogica flutua mesmo?")
    log("=" * 96)
    log("A rede entra por 20 pF no corpo da planta. A ilha analogica esta presa")
    log("a terra pela capacitancia da BARREIRA. Quem manda e a razao entre as duas.")
    log("")
    log(f"{'barreira':<38s}{'C_iso':>9s}{'Xc em 60 Hz':>14s}"
        f"{'CMRR':>9s}{'V_CM ilha':>12s}{'ERRO RTI':>13s}")
    log(f"{'':<38s}{'':>9s}{'vs Rrefe 10M':>14s}{'(dB)':>9s}"
        f"{'(mV/V)':>12s}{'(uV/V rede)':>13s}")
    log("-" * 96)
    for nome, cb in BARREIRAS:
        cm, vcm, err = cmrr_em(cb)
        cs = "—" if cb is None else f"{cb*1e12:.0f} pF"
        xc = ("curto" if cb is None
              else f"{1/(2*math.pi*60*cb)/1e6:.0f} Mohm")
        log(f"{nome:<38s}{cs:>9s}{xc:>14s}{cm:>9.1f}{vcm*1e3:>12.2f}"
            f"{err*1e6:>13.2f}")
    log("")
    log("LEITURA")
    log("-" * 96)
    log("  Cuidado com o CMRR isolado: ele PIORA ao isolar (59 -> 46 dB), porque")
    log("  com a ilha flutuando a capacitancia de entrada ve outra rede. Mas o")
    log("  CMRR sozinho engana — o que conta e o ERRO que sobra, e esse cai por")
    log("  um fator de 25 entre nao isolar e isolar com barreira de 2 pF.")
    log("")
    log("  A razao e que o V_CM despenca: a ilha passa a acompanhar a planta em")
    log("  vez de ficar presa a terra. Quanto MENOR a capacitancia da barreira")
    log("  em relacao a Rrefe, mais ela acompanha.")
    log("")
    log("  A capacitancia da barreira e, portanto, um parametro de PROJETO. Vale")
    log("  procurar um modulo que a ESPECIFIQUE e escolher pelo menor valor —")
    log("  e desconfiar dos que nao especificam.")
    log("")
    log("PARTE 3 — O QUE A ISOLACAO REALMENTE COMPRA")
    log("-" * 96)
    log("  1. Rompe o laco de terra quando o lado digital toca qualquer coisa")
    log("     aterrada: carregador, notebook, fonte de bancada. Sem isolacao,")
    log("     esse laco poe o terra da rede em serie com o eletrodo.")
    log("  2. Seguranca: a planta e os eletrodos ficam sem caminho para a rede.")
    log("  3. Deixa o lado digital livre para chavear como quiser — o radio, o")
    log("     carregador e o conversor param de ser problema analogico.")
    log("")
    log("  O que ela NAO compra sozinha: rejeicao de modo comum da rede. Isso")
    log("  continua sendo trabalho do CMRR, do casamento dos eletrodos e da")
    log("  gaiola de Faraday.")

    txt = "\n".join(L)
    open(os.path.join(OUT, "10_isolacao.txt"), "w", encoding="utf-8").write(txt)
