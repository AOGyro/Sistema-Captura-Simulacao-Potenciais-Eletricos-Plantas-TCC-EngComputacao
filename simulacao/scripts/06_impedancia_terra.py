"""
Orcamento de impedancia das malhas de terra, alimentacao e desacoplamento,
e simulacao do ruido de terra compartilhado com a parte digital.

A pergunta que este roteiro responde: qual e a impedancia MAXIMA que cada
malha pode ter para que o ruido injetado por ela fique abaixo do piso de ruido
do proprio sistema? E, a partir dai, se terra estrela e necessario.

Correntes agressoras (valores de datasheet):
    ESP32-C3, pico de transmissao Wi-Fi 802.11b 1 Mbps @20,5 dBm .... 350 mA
    ADS122C04, corrente digital (DVDD), modo normal ................. 100 uA max
    ADS122C04, corrente analogica (AVDD), ganho 1-16 ................ 510 uA max
    INA333 (50 uA) + MCP6002 (2 x 100 uA) .......................... ~250 uA

Uso:  python 06_impedancia_terra.py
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

# --- piso de ruido medido nas simulacoes anteriores -------------------------
RUIDO_RTI = 0.717e-6            # Vrms, banda de 1 mHz a 10 Hz
FRACAO = 0.10                   # orcamento: 10 % do piso
V_ORC = RUIDO_RTI * FRACAO      # 71,7 nV referidos a entrada
GANHO = 11.0
PSRR_DB = 100.0                 # INA333, minimo de datasheet em G=1
CMRR_EFETIVO_DB = 59.4          # medido: limitado pelo eletrodo, nao pelo CI

RHO_CU = 1.72e-8                # ohm.m a 20 C
ESP_CU = 35e-6                  # 1 oz = 35 um

AGRESSORES = [
    ("ESP32-C3 Wi-Fi TX (pico)", 350e-3,
     "envelope da rajada cai NA BANDA se o no transmite a cada 0,1-1 s"),
    ("ADS122C04 AVDD (analogico)", 510e-6, "degrau a cada conversao"),
    ("ADS122C04 DVDD (digital)", 100e-6, "mais os picos de chaveamento do I2C"),
    ("Front-end analogico", 250e-6, "INA333 + MCP6002, quase todo continuo"),
]


def r_trilha(comp_mm, larg_mm, oz=1):
    """Resistencia de uma trilha de cobre."""
    quadrados = comp_mm / larg_mm
    return RHO_CU / (ESP_CU * oz) * quadrados


def r_plano(quadrados, oz=1):
    return RHO_CU / (ESP_CU * oz) * quadrados


# ===========================================================================
# SIMULACAO: terra compartilhado entre analogico e digital
# ===========================================================================
def simula_terra(z_comum, i_digital, freq=1.0, t_fim=25.0, passo=0.002):
    """Injeta corrente digital num trecho de terra COMPARTILHADO.

    z_comum e a impedancia do trecho de cobre que o retorno digital divide
    com a referencia analogica. A corrente digital atravessa essa impedancia
    e a queda resultante entra EM SERIE com o sinal.
    """
    c = Circuit("terra")
    c.include(LIB)
    raw = [".option gmin=1e-14 abstol=1e-15 vntol=1e-9 reltol=1e-3",
           "Vcc vcc 0 dc 3.3", "Vref vref 0 dc 1.65",
           # trecho de cobre compartilhado entre o terra analogico e o do sistema
           # corrente digital: rajadas de Wi-Fi, modeladas pelo ENVELOPE
           # sinal de planta de 1 mVpp a 0,2 Hz, so para dar referencia
           "Vsig hot body dc 0 sin(0 0.5m 0.2)",
           "Rs1 hot n1 1Meg", "Rct1 n1 e1 50Meg", "Cdl1 n1 e1 100n",
           "Rs2 body n2 1.3Meg", "Rct2 n2 e2 65Meg", "Cdl2 n2 e2 80n",
           "Cinp e1 0 9p", "Cinn e2 0 9p",
           # AQUI esta o acoplamento: a queda no cobre compartilhado entra
           # entre o eletrodo de referencia e o terra do amplificador, e por
           # isso desloca o modo comum da planta. So o CMRR a rejeita.
           f"Vbounce nref vref dc 0 sin(0 {z_comum*i_digital:.9g} {freq:.6g})",
           "Rrefe body nref 10Meg",
           "XIA e1 e2 vcc 0 ina_out vref ina_beh "
           "g=11 vos=25e-6 ib=200e-12 rin=1e11 cmrrv=1e5 rn=1.51e5 fp=3.5e3",
           "Raa ina_out adc_in 16k", "Caa adc_in vref 1u",
           "Rload adc_in vref 1e9"]
    c.raw_spice = "\n".join(raw) + "\n"
    s = c.simulator(temperature=25)
    tr = s.transient(step_time=passo @ u_s, end_time=t_fim @ u_s)
    t = np.abs(np.array(tr.time))
    y = np.array(tr["adc_in"]) - np.array(tr["vref"])
    # Janela de 5 a 25 s: 20 s exatos, que sao 20 ciclos de 1 Hz E 4 ciclos
    # de 0,2 Hz. Com numero inteiro de ciclos dos DOIS tons, a correlacao em
    # 1 Hz nao recebe vazamento do sinal de 0,2 Hz — sem isso o resultado sai
    # constante e mascara o efeito da impedancia.
    m = (t >= 5.0) & (t <= 25.0)
    return t[m], y[m] - np.mean(y[m])


def componente(t, y, f0):
    """Amplitude da componente em f0, por correlacao (Goertzel simples)."""
    w = 2 * math.pi * f0
    a = 2 * np.mean(y * np.cos(w * t))
    b = 2 * np.mean(y * np.sin(w * t))
    return math.hypot(a, b)


if __name__ == "__main__":
    L = []
    def log(s=""):
        print(s); L.append(s)

    log("=" * 100)
    log("ORCAMENTO DE IMPEDANCIA DAS MALHAS  —  front-end PMI")
    log("=" * 100)
    log("")
    log(f"  Piso de ruido do sistema (RTI, 1 mHz-10 Hz) .... {RUIDO_RTI*1e6:.3f} uVrms")
    log(f"  Orcamento adotado ({FRACAO*100:.0f} % do piso) ............... "
        f"{V_ORC*1e9:.1f} nV RTI")
    log("")
    log("  Como o ruido de terra chega ao sinal:")
    log("")
    log("  O ADC mede DIFERENCIALMENTE entre ADCIN e VREF, e os dois nascem do")
    log("  mesmo terra analogico. Um deslocamento comum desse terra cancela — e")
    log("  essa e a primeira linha de defesa, de graca.")
    log("")
    log("  O que NAO cancela: a queda no trecho de cobre que o retorno digital")
    log("  divide com o caminho do ELETRODO DE REFERENCIA. Essa queda desloca o")
    log("  potencial de modo comum da planta em relacao ao amplificador, e so o")
    log("  CMRR a rejeita.")
    log("")
    log(f"    porta (a)  modo comum na planta -> dividido pelo CMRR efetivo de")
    log(f"               {CMRR_EFETIVO_DB:.1f} dB ({10**(CMRR_EFETIVO_DB/20):.0f}x). "
        f"E o CMRR REAL, limitado pelo eletrodo,")
    log(f"               nao os 100 dB de catalogo.")
    log(f"    porta (b)  pino de alimentacao -> dividido pelo PSRR de "
        f"{PSRR_DB:.0f} dB ({10**(PSRR_DB/20):.0e}x)")
    log("")
    log("  A porta (a) domina, porque o CMRR efetivo e 40 dB pior que o PSRR.")
    log("")
    log("=" * 100)
    log("IMPEDANCIA MAXIMA DO TRECHO DE TERRA COMPARTILHADO  (porta 'a')")
    log("=" * 100)
    log(f"{'agressor':<30s}{'corrente':>12s}{'Z max':>14s}   observacao")
    log("-" * 100)
    # A rejeicao efetiva e MEDIDA na frequencia do agressor, nao suposta.
    # O CMRR degradado pela capacitancia de entrada depende da frequencia:
    # 59,4 dB em 60 Hz, mas muito melhor em 1 Hz, que e onde cai o envelope
    # das rajadas de Wi-Fi. Usar o numero de 60 Hz aqui subestimaria o limite
    # em cinquenta vezes.
    z_sonda, i_sonda, f_sonda = 10e-3, 350e-3, 1.0
    t_s, y_s = simula_terra(z_sonda, i_sonda, f_sonda)
    erro_s = componente(t_s, y_s, f_sonda) / GANHO
    cm = (z_sonda * i_sonda) / erro_s
    log(f"  Rejeicao efetiva medida em {f_sonda:.0f} Hz: "
        f"{20*math.log10(cm):.1f} dB  ({cm:.0f}x)")
    log(f"  (em 60 Hz a mesma cadeia rejeita so {CMRR_EFETIVO_DB:.1f} dB — o CMRR")
    log("   degradado pela capacitancia de entrada piora com a frequencia)")
    log("")
    for nome, i, obs in AGRESSORES:
        zmax = V_ORC * cm / i
        zs = (f"{zmax*1e6:.1f} uohm" if zmax < 1e-3 else f"{zmax*1e3:.2f} mohm")
        log(f"{nome:<30s}{i*1e3:>10.3f} mA{zs:>14s}   {obs}")
    log("")
    log("O QUE O COBRE ENTREGA (1 oz = 35 um, a 20 C)")
    log("-" * 100)
    log(f"  resistencia de folha .......................... "
        f"{r_plano(1)*1e3:.3f} mohm por quadrado")
    for comp, larg, desc in ((10, 0.5, "trilha estreita de 10 mm"),
                             (10, 2.0, "trilha larga de 10 mm"),
                             (10, 10.0, "plano, trecho de 10 x 10 mm"),
                             (30, 20.0, "plano, trecho de 30 x 20 mm")):
        r = r_trilha(comp, larg)
        log(f"  {desc:<44s} {r*1e3:8.3f} mohm")
    log("")
    log("VEREDITO POR AGRESSOR")
    log("-" * 100)
    z_plano_curto = r_trilha(10, 10)
    for nome, i, _ in AGRESSORES:
        zmax = V_ORC * cm / i
        fator = z_plano_curto / zmax
        if fator <= 1:
            v = f"OK ate {zmax/z_plano_curto:.1f} quadrados de plano"
        else:
            v = (f"IMPOSSIVEL compartilhar: o melhor plano curto ja e "
                 f"{fator:.0f}x maior que o limite")
        log(f"  {nome:<30s} {v}")
    log("")

    # ------------------------------------------------------------------
    log("=" * 100)
    log("SIMULACAO: quanto do ruido digital aparece no sinal")
    log("=" * 100)
    log("Rajada de Wi-Fi modelada pelo ENVELOPE a 1 Hz — e o envelope, nao a")
    log("portadora de 2,4 GHz, que cai dentro da banda do instrumento.")
    log("")
    log(f"{'Z compartilhado':>18s}{'erro RTI @1Hz':>16s}{'x o piso':>11s}"
        f"   equivalente em cobre")
    log("-" * 100)
    equiv = {1e-5: "0,02 quadrado de plano",
             1e-4: "0,2 quadrado de plano",
             1e-3: "2 quadrados de plano",
             1e-2: "trilha de 10 mm x 0,5 mm",
             1e-1: "trilha longa e fina, ou conector ruim"}
    for z in (1e-5, 1e-4, 1e-3, 1e-2, 1e-1):
        t, y = simula_terra(z, 350e-3, freq=1.0)
        amp = componente(t, y, 1.0) / GANHO
        log(f"{z*1e3:>15.4f} m{amp*1e9:>15.1f} nV{amp/RUIDO_RTI:>10.2f}x"
            f"   {equiv[z]}")
    log("")

    txt = "\n".join(L)
    open(os.path.join(OUT, "09_impedancia_terra.txt"), "w",
         encoding="utf-8").write(txt)
