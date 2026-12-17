# -*- coding: utf-8 -*-
"""
parametros.py — TODOS os números usados nas simulações por bloco, num lugar só.

Regra deste arquivo: cada número tem ao lado DE ONDE ELE VEIO.
  [DS ...]   = datasheet do fabricante (documento e tabela/página)
  [BOM]      = 02_Hardware/bom/bom_verificada.csv (lista de peças conferida)
  [HIP]      = hipótese de projeto, declarada como tal (não é medida)
  [CALC]     = conta feita a partir de outros números deste arquivo
  [ROT nn]   = resultado de um roteiro antigo (03_Simulacao/scripts/nn_*.py)

Se um número mudar, muda AQUI e todos os roteiros de bloco passam a usar o novo.
"""

import math

# =============================================================================
# 1. CONSTANTES FÍSICAS
# =============================================================================
K_BOLTZMANN = 1.380649e-23          # J/K  (constante de Boltzmann, valor exato do SI)
T_KELVIN = 300.0                    # K    temperatura das análises de ruído (~27 °C)
K4T = 4 * K_BOLTZMANN * T_KELVIN    # J    = 1,657e-20; aparece em "ruído térmico = 4kTR"


def rn_de_en(en_nv_rthz):
    """Converte a densidade de ruído de um amplificador (nV/√Hz, do datasheet)
    no valor do resistor que faria esse mesmo ruído térmico.
    Motivo: o .noise do ngspice só "enxerga" ruído de resistores e semicondutores;
    um resistor com R = en² / 4kT, em série com a entrada, reproduz o en do chip."""
    return (en_nv_rthz * 1e-9) ** 2 / K4T


# =============================================================================
# 2. A REDE ELÉTRICA (o maior agressor)
# =============================================================================
REDE_VRMS = 220.0                   # V   Goiânia: 220 V fase-neutro [informado pelo autor, 27/09/2026]
REDE_F = 60.0                       # Hz  frequência da rede no Brasil
REDE_VPICO = REDE_VRMS * math.sqrt(2)   # V  = 311,1 V [CALC]

# Acoplamento capacitivo da rede até o corpo da planta.
C_REDE_PLANTA_SEM_GAIOLA = 20e-12   # F  planta numa bancada comum [HIP, mesmo valor dos roteiros 01–14]
C_REDE_PLANTA_COM_GAIOLA = 0.2e-12  # F  gaiola aterrada que atenua ~40 dB o campo elétrico [HIP]
C_PLANTA_TERRA = 100e-12            # F  vaso + solo + bancada até a terra [HIP, roteiros 07, 11, 13]

# =============================================================================
# 3. O ELETRODO (modelo de Randles) — ver Seção 3.7.2 da monografia
# =============================================================================
#   planta ──Rs──┬──Rct──┬── potencial de meia-célula ── fio
#                └──Cdl──┘
ELETRODO_POS = dict(rs=1.0e6, rct=50e6, cdl=100e-9, vhc=+5e-3)   # [HIP, roteiro 01]
ELETRODO_NEG = dict(rs=1.3e6, rct=65e6, cdl=80e-9, vhc=-5e-3)    # 30 % diferente de propósito [HIP]
R_ELETRODO_REF = 10e6               # Ω  eletrodo de referência no solo [HIP, roteiro 01]

# =============================================================================
# 4. CABO DOS ELETRODOS — par trançado de 0,5 m (decisão do roteiro 14)
# =============================================================================
CABO_COMPRIMENTO = 0.5              # m  [ROT 14]
CABO_R_POR_M = 0.122                # Ω/m  cobre 7×0,16 mm [CALC, Seção 3.7.4]
CABO_L_POR_M = 1e-6                 # H/m  ordem de grandeza de par solto [HIP]
CABO_C_TERRA_POR_M = 15e-12         # F/m  cada fio até o terra [HIP]
CABO_C_ENTRE_POR_M = 40e-12         # F/m  entre os dois fios [HIP]

# =============================================================================
# 5. ALIMENTAÇÃO DA ILHA ANALÓGICA
# =============================================================================
LT3042_ISET = 100e-6                # A   corrente do pino SET [DS LT3042, Tokmas clone]
R_SET = 33.2e3                      # Ω   [BOM]
VA = LT3042_ISET * R_SET            # V   = 3,32 V, trilho analógico [CALC]
R_DIV_VREF = 100e3                  # Ω   Rd1 = Rd2 [BOM]
C_DIV_VREF = 1e-6                   # F   Cd [BOM]
VREF = VA / 2                       # V   = 1,66 V, meia escala [CALC]

# =============================================================================
# 6. AMPLIFICADORES DE INSTRUMENTAÇÃO (bloco S2)
#    Só entram candidatos que funcionam com alimentação única de 3,3 V.
# =============================================================================
INA = {
    "INA333": dict(                 # [DS SBOS445C, TI 2015] + [BOM] C19450, US$ 1,41
        en=50.0,                    # nV/√Hz a 1 kHz
        vpp_01_10=1.0,              # µVpp de 0,1 a 10 Hz (arquitetura de deriva nula: sem 1/f)
        ib=200e-12, vos=25e-6,      # A (típ.), V (máx.)
        cmrr_db=100.0,              # dB mín., G >= 10
        cin=3e-12,                  # F  por entrada, catálogo
        rin=100e9,                  # Ω
        g_fixo=None,                # ganho por resistor: G = 1 + 100 kΩ/RG
        vs_min=1.8, swing=0.05,     # V; V do trilho (RL = 10 kΩ)
        preco=1.4112, lcsc="C19450"),
    "INA350CDS": dict(              # [DS SBOSA05, TI] ganho FIXO 30 ou 50
        en=36.0, vpp_01_10=3.2, ib=0.65e-12, vos=0.2e-3, cmrr_db=95.0,
        cin=9e-12, rin=100e9, g_fixo=30, vs_min=1.8, swing=0.05,
        preco=0.3951, lcsc="C5213940"),
    "INA326": dict(                 # [DS SBOS223, TI] entrada rail-to-rail
        en=97.0, vpp_01_10=4.0, ib=2e-9, vos=100e-6, cmrr_db=100.0,
        cin=9e-12, rin=100e9, g_fixo=None, vs_min=2.7, swing=0.05,
        preco=5.8166, lcsc="C179740"),
    "AD8237": dict(                 # [pág. ADI + LCSC; en e ruído 0,1–10 Hz NÃO confirmados em datasheet]
        en=None, vpp_01_10=None, ib=650e-12, vos=75e-6, cmrr_db=106.0,
        cin=9e-12, rin=100e9, g_fixo=None, vs_min=1.8, swing=0.05,
        preco=7.2463, lcsc="C12086"),
}
C_ENTRADA_SIMULADA = 9e-12          # F  3 pF do chip + pinos + trilha até o conector [HIP conservadora, Seção 3.4.2]

# =============================================================================
# 7. AMPLIFICADORES OPERACIONAIS (bloco S3: seguidor de VREF e acionamento)
# =============================================================================
AMPOP = {
    "MCP6002": dict(en=28.0, ib=1e-12, vos=4.5e-3, gbw=1e6, iq=100e-6, vpp_01_10=None,
                    preco=0.2891, lcsc="C7377",
                    modelo="MCP6001"),     # [DS DS20001733L] + modelo SPICE OFICIAL Microchip
    "TLV9002": dict(en=30.0, ib=5e-12, vos=1.6e-3, gbw=1e6, iq=60e-6, vpp_01_10=4.7,
                    preco=None, lcsc=None, modelo=None),  # [DS TLV9002, TI] en a 1 kHz, 5 V
    "OPA2333": dict(en=55.0, ib=200e-12, vos=10e-6, gbw=350e3, iq=17e-6, vpp_01_10=1.1,
                    preco=None, lcsc=None, modelo=None),  # [DS SBOS351, TI] deriva nula
    "LMV358": dict(en=46.0, ib=250e-9, vos=7e-3, gbw=1e6, iq=105e-6, vpp_01_10=None,
                   preco=None, lcsc=None, modelo=None),   # [DS LMV3xx, TI] bipolar: I_B de nA
}

# =============================================================================
# 8. DIODOS DE PROTEÇÃO (bloco S1)
#    fuga máxima e típica NA TENSÃO DO ENSAIO do datasheet; capacitância a 0 V
# =============================================================================
DIODOS = {
    "BAV199": dict(ir_typ=3e-12, ir_max=5e-9, vr_ensaio=75.0, cd=2e-12,
                   fonte="DS Nexperia BAV199 (2023), Tab. 7"),
    "BAS416": dict(ir_typ=3e-12, ir_max=5e-9, vr_ensaio=75.0, cd=2e-12,
                   fonte="DS Nexperia BAS416 (2024), Tab. 7"),
    "BAV99":  dict(ir_typ=None, ir_max=30e-9, vr_ensaio=25.0, cd=1.5e-12,
                   fonte="DS Nexperia BAV99_SER, Tab. 7"),
    "1N4148": dict(ir_typ=None, ir_max=25e-9, vr_ensaio=20.0, cd=4e-12,
                   fonte="DS Vishay 1N4148 (81857)"),
}

# =============================================================================
# 9. FILTRO ANTI-ALIASING E CONVERSOR (blocos S4 e S5)
# =============================================================================
# DECISÃO DO AUTOR (27/09/2026): NÃO há filtro RC entre o INA333 e o ADC. A filtragem é
# só digital (filtro FIR do ADS122C04 + software). AIN0 liga direto na saída do INA333 e
# AIN1 em VREF. Os valores antigos ficam registrados para a comparação do bloco S4.
FILTRO_RC = False
R_AA_ANTIGO, C_AA_ANTIGO = 16e3, 1e-6   # Ω, F  o RC removido (corte 9,95 Hz)
ADS122C04 = dict(
    vref_int=2.048,                 # V   referência interna [DS SBAS751B]
    f_mod=256e3,                    # Hz  modulador em modo normal (f_CLK 1,024 MHz / 4) [DS]
    i_in_abs=1e-9,                  # A   corrente de entrada absoluta, PGA ligado [DS §6.5]
    # Ruído referido à entrada do ADC, 20 SPS, modo normal, PGA ligado [DS Tabela 1] (µVrms)
    ruido_20sps={1: 5.10, 2: 2.49, 4: 1.25, 8: 0.64, 16: 0.41, 32: 0.24, 64: 0.14, 128: 0.11},
    # Filtro digital: FIR próprio, de fase linear, que assenta em 1 conversão [DS §8.3.5].
    # NÃO é um SINC³. A 20 SPS (modo normal): banda de -3 dB = 13,1 Hz [DS Tabela 12] e
    # rejeição simultânea de 50 e 60 Hz: NMRR >= 80 dB (típ. 88 dB) em 60 ± 1 Hz [DS §6.5].
    banda_3db={20: 13.1, 45: 20.0, 90: 39.6, 175: 77.8},
    nmrr_60_min=80.0, nmrr_60_tip=88.0,
    osc_erro=0.02,                  # oscilador interno ±2 % máx. [DS]
    vil_max_frac=0.3,               # VIL máx. = 0,3 DVDD [DS]
    vol_max=0.4,                    # V  VOL a 3 mA [DS]
)

# =============================================================================
# 10. ISOLADOR DE I²C (bloco S6) — ISO1540DR [BOM: troca do ISO1541 Tokmas sem estoque]
# =============================================================================
ISO1540 = dict(                     # [DS SLLSEB6F, TI 2022]
    vol1_max=0.80, vol1_typ=0.57,   # V   saída baixa do lado 1 (lado do ADC)
    vilt1_min=0.48,                 # V   limiar de entrada baixo, lado 1
    iol1_min=0.5e-3, iol1_max=3.5e-3,  # A  faixa de corrente de dreno permitida no lado 1
    c1_max=40e-12,                  # F   carga máxima no lado 1
    ci=7e-12,                       # F   capacitância de cada pino
    cio=1e-12,                      # F   capacitância da barreira
)

# =============================================================================
# 11. SINAL SINTÉTICO DA PLANTA (Seção 3.7.6) — usado no sistema completo
# =============================================================================
SINAL_AP = dict(t0=30.0, amp=8e-3, tau_sub=0.25, tau_desc=1.2)     # potencial de ação [HIP literatura]
SINAL_VP = dict(t0=100.0, amp=15e-3, tau_sub=5.0, tau_desc=40.0)   # potencial de variação [HIP]
PISO_RUIDO_RTI = 0.717e-6           # Vrms, 1 mHz–10 Hz, sem resistor de proteção [ROT 01/15]
