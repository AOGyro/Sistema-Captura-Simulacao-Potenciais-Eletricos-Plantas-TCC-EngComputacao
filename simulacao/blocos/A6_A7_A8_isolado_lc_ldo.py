# -*- coding: utf-8 -*-
"""
A6 + A7 + A8 — CONVERSOR ISOLADO, FILTRO LC E REGULADOR DA ILHA ANALÓGICA
==========================================================================

O que os blocos fazem
  A6: o B0305S-1WR3 transforma 3,3 V do lado digital em ~5 V do lado analógico
      SEM ligar os terras (barreira de 20 pF). Não regula: a saída acompanha a
      entrada e a carga, e tem ondulação de chaveamento em 220 kHz.
  A7: um filtro LC (47 µH + 47 µF) tira essa ondulação.
  A8: o LT3042 (clone Tokmas) regula a saída do filtro em VA = 3,32 V.

Perguntas que este roteiro responde (pedidas na verificação da BOM, 27/09):
  1. O indutor trocou para o TDK NLCV32T-470K-EF, com resistência (DCR) de
     1,64 Ω. Isso dispensa o resistor de amortecimento de 1 Ω?
  2. O capacitor de 47 µF X5R de 10 V perde capacitância em 5 V. Quanto o corte
     do filtro sobe e o que isso muda?
  3. O HT7333 (A5), que alimenta só o B0305S, é mesmo necessário, ou o B0305S
     pode sair da mesma linha do AP2112K que alimenta o rádio?
  4. O LT3042 (US$ 1,35) é necessário, ou um regulador mais barato serve?

Números usados
  B0305S: ondulação 30 mVpp típ / 75 máx em 220 kHz; regulação de carga 8 % típ /
          15 % máx de 10 a 100 %; entrada fixa ±10 %; repouso 10-18 mA [DS Mornsun B_S-1WR3]
  NLCV32T-470K-EF: 47 µH, DCR 1,64 Ω [BOM verificada]; SRR1260-470M: DCR ~0,1 Ω [HIP]
  47 µF X5R 10 V 1206 (Samsung CL31A476MPHNNNE): capacitância efetiva em 5 V entre 30 %
          e 50 % da nominal [HIP: faixa típica de curvas de polarização de X5R 1206 de 10 V;
          a curva exata é da ferramenta do fabricante, não do datasheet]
  LT3042 (Tokmas): PSRR 120 dB a 100 Hz, 95 dB a 100 kHz, 78 dB a 1 MHz; queda 350 mV
          a 200 mA; ruído 0,8 µVrms (10 Hz-100 kHz) [DS Tokmas LT3042]
  TPS7A2033: PSRR 95 dB a 1 kHz; 7 µVrms [DS TI]. AP2112K: PSRR 65 dB [DS Diodes].
  HT7333: PSRR não publicado [HIP: 40 dB].
  Carga da ilha: 1,2 mA (INA333 + MCP6002 + ADS122C04) + ~2 mA de repouso do regulador.

Como rodar:   python A6_A7_A8_isolado_lc_ldo.py
"""

import math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from comum.ambiente import (Circuit, simulador, transiente, Relatorio, fig_salva, MODELOS_LIB,
                            OPCOES, u_Hz, u_s)
from comum import parametros as P

F_SW = 220e3
I_ILHA = 3.2e-3                   # A  consumo visto pela entrada do regulador da ilha
V_MOD = 5.0                       # V  saída nominal do B0305S


# ============================================================================
# PARTE A — o filtro LC sozinho (análise AC)
# ============================================================================
def lc(dcr, r_amort, c_frac, esr=5e-3):
    """Filtro LC carregado pela entrada do regulador (5 V / 3,2 mA ≈ 1,56 kΩ)."""
    c = Circuit("LC")
    c.raw_spice = "\n".join([
        OPCOES, "Vin in 0 dc 5 ac 1",
        f"Rdcr in a {max(dcr, 1e-4)}",                       # resistência do fio do indutor
        "L1 a b 47u",
        f"Ramort b c {max(r_amort, 1e-4)}",                  # resistor de amortecimento (se houver)
        f"Cf c d {47e-6*c_frac:.4g}", f"Resr d 0 {esr}",     # capacitor efetivo + ESR
        f"Rcarga c 0 {V_MOD/I_ILHA:.4g}",
    ]) + "\n"
    ac = simulador(c).ac(start_frequency=10 @ u_Hz, stop_frequency=1e6 @ u_Hz,
                         number_of_points=200, variation="dec")
    f = np.array(ac.frequency)
    h = 20 * np.log10(np.abs(np.array(ac["c"])))
    return f, h


def parte_a(R):
    R.sec("PARTE A — FILTRO LC (47 µH + 47 µF) ENTRE O B0305S E O REGULADOR")
    R.sec("  Q = sqrt(L/C) / R_total; pico = maior ganho acima de 0 dB; f0 = 1/(2π sqrt(LC)).")
    linhas, curvas = [], {}
    casos = [("SRR1260 + 1 Ω (projeto antigo)", 0.1, 1.0), ("SRR1260 sem R", 0.1, 0.0),
             ("TDK NLCV32T + 1 Ω", 1.64, 1.0), ("TDK NLCV32T sem R", 1.64, 0.0)]
    for nome, dcr, ra in casos:
        for cfrac in (1.0, 0.5, 0.3):
            f, h = lc(dcr, ra, cfrac)
            c_ef = 47e-6 * cfrac
            f0 = 1 / (2 * math.pi * math.sqrt(47e-6 * c_ef))
            q = math.sqrt(47e-6 / c_ef) / (dcr + ra + 5e-3)
            pico = max(0.0, float(np.max(h)))
            a220 = float(np.interp(F_SW, f, h))
            queda = (dcr + ra) * I_ILHA
            curvas[(nome, cfrac)] = (f, h)
            linhas.append([nome, f"{cfrac*100:.0f} %", f"{f0/1e3:.2f}", f"{q:.2f}",
                           f"{pico:+.1f}", f"{a220:.1f}", f"{queda*1e3:.1f}"])
    R.tabela(["indutor + amortecimento", "C efetivo", "f0 (kHz)", "Q", "pico (dB)",
              "em 220 kHz (dB)", "queda DC (mV)"], linhas)
    R.sec()
    return curvas


# ============================================================================
# PARTE B — cadeia inteira no tempo: bateria -> LDO(s) -> B0305S -> LC -> regulador
# ============================================================================
REGULADORES_ILHA = {
    # nome: (ron, iq, psrr em 220 kHz como fração, psrr em baixa frequência, fc)
    "LT3042 (Tokmas)": (1.75, 2e-3, 10 ** (-90 / 20), 10 ** (-120 / 20), 1e6),
    "TPS7A2033":       (0.47, 6.5e-6, 10 ** (-50 / 20), 10 ** (-95 / 20), 300e3),   # 220 kHz: [HIP]
    "AP2112K-3.3":     (0.42, 55e-6, 10 ** (-30 / 20), 10 ** (-65 / 20), 100e3),   # 220 kHz: [HIP]
    "HT7333-A":        (2.25, 2e-6, 10 ** (-20 / 20), 10 ** (-40 / 20), 30e3),     # [HIP] sem PSRR no DS
}


def cadeia(reg_ilha, com_ht7333, ripple_mvpp, psrr_de, dcr=1.64, r_amort=0.0, c_frac=0.4):
    """Monta a cadeia completa de alimentação da ilha.
    psrr_de: 'hf' usa a PSRR do regulador em 220 kHz; 'lf' usa a de baixa frequência
    (o ngspice não tem PSRR dependente de frequência neste modelo simples, então a
    ondulação e o pulso do rádio são simulados em duas rodadas)."""
    ron, iq, p_hf, p_lf, fc = REGULADORES_ILHA[reg_ilha]
    psrr = p_hf if psrr_de == "hf" else p_lf
    L = [OPCOES.replace("reltol=1e-4", "reltol=1e-3"), f".include {MODELOS_LIB}",
         "Vcel celula 0 dc 3.7", "Rcel celula bat 0.1", "Cbat bat 0 10u",
         # AP2112K do lado digital, com o rádio pulsando
         "XU7 bat d33 0 ldo_beh vset=3.3 ron=0.417 iq=55e-6 psrr=5.6e-4 fc=50e3 zhf=1",
         "Cd33 d33 0 10u",
         "Iesp d33 0 dc 25m",
         "Ilora d33 0 pwl(0 0 2m 0 2.01m 120m 7m 120m 7.01m 0)"]
    if com_ht7333:
        L += ["XU12 bat iso_in 0 ldo_beh vset=3.3 ron=2.25 iq=2e-6 psrr=0.01 fc=30e3 zhf=2",
              "Ciso_in iso_in 0 4.7u"]
        entrada = "iso_in"
    else:
        entrada = "d33"                          # B0305S ligado na mesma linha do rádio
    L += [f"XU8 {entrada} 0 m5 gnda dcdc_iso_beh n=1.515 rout=2.2 inom=0.02 ef=0.72 iq0=14e-3 "
          f"vrip={ripple_mvpp*1e-3} fsw={F_SW} ciso=20e-12",
          "Rgnda gnda 0 1e9",                    # ilha flutuando (só a barreira a liga ao terra)
          f"Rdcr m5 la {max(dcr, 1e-4)}", "L1 la lb 47u", f"Ram lb f5 {max(r_amort, 1e-4)}",
          f"Cf f5 cf2 {47e-6*c_frac:.4g}", "Resr cf2 gnda 5m",
          # zhf: impedância de saída em alta frequência — 0,1 Ω para o LT3042 (banda larga), 1 Ω para
          # os demais [HIP]. (Com 0,1 Ω o caso AP2112K na ilha não convergia.)
          f"XU10 f5 va gnda ldo_beh vset={P.VA} ron={ron} iq={iq} psrr={psrr:.4g} fc={fc} "
          f"zhf={0.1 if reg_ilha.startswith('LT3042') else 1}",
          "Cva va gnda 4.7u",
          f"Rilha va gnda {P.VA/1.2e-3:.4g}",      # INA333 + MCP6002 + ADS122C04 = 1,2 mA
          # --- como VA chega à MEDIDA (sinal da planta = 0) ---
          # VREF = VA/2 pelo divisor com Cd (bloco S3) e o seguidor (ideal aqui)
          "Rd1 va vdiv 100k", "Rd2 vdiv gnda 100k", "Cd vdiv gnda 1u",
          "Evref vref gnda vdiv gnda 1",
          # saída do INA333 = VREF + G × (rejeição de fonte de 100 dB) × variação de VA
          f"Bina ina gnda V = V(vref,gnda) + 11*1e-5*(V(va,gnda)-{P.VA})",
          # sem filtro RC (decisão de 27/09): AIN0 = saída do INA; o ADC mede V(adc) - V(vref)
          "Raa ina adc 1m"]
    c = Circuit("A6A8")
    c.raw_spice = "\n".join(L) + "\n"
    return c


def roda_cadeia(**kw):
    tr = transiente(cadeia(**kw), step_time=0.2e-6 @ u_s, end_time=10e-3 @ u_s,
                    max_time=0.25e-6 @ u_s)
    t = np.array(tr.time)
    va = np.array(tr["va"]) - np.array(tr["gnda"])
    f5 = np.array(tr["f5"]) - np.array(tr["gnda"])
    m5 = np.array(tr["m5"]) - np.array(tr["gnda"])
    med = (np.array(tr["adc"]) - np.array(tr["vref"])) / 11.0      # erro referido à planta
    return t, va, f5, m5, med


def parte_b(R):
    R.sec("PARTE B — CADEIA COMPLETA NO TEMPO (célula 3,7 V; pulso do rádio de 120 mA entre 2 e 7 ms)")
    R.sec("  Filtro: TDK NLCV32T sem resistor extra, capacitor a 40 % (meio da faixa de 30-50 %).")
    R.sec("  'ondulação' = pico a pico de 220 kHz em VA (rodada com ondulação máx. de 75 mVpp).")
    R.sec("  'degrau do rádio' = quanto VA muda quando o rádio liga (rodada sem ondulação).")
    # Cada transiente roda num PROCESSO NOVO (um ngspice limpo por simulação): rodadas
    # longas em sequência no mesmo ngspice falharam de forma intermitente; isoladas,
    # todas convergem. De quebra, roda 4 em paralelo.
    import concurrent.futures as cf
    import multiprocessing as mp
    tarefas = {}
    with cf.ProcessPoolExecutor(max_workers=4, mp_context=mp.get_context("spawn"),
                                max_tasks_per_child=1) as ex:
        for reg in REGULADORES_ILHA:
            tarefas[(reg, "hf")] = ex.submit(roda_cadeia, reg_ilha=reg, com_ht7333=True,
                                             ripple_mvpp=75, psrr_de="hf")
            for ht in (True, False):
                tarefas[(reg, ht)] = ex.submit(roda_cadeia, reg_ilha=reg, com_ht7333=ht,
                                               ripple_mvpp=0, psrr_de="lf")
        res = {k: f.result() for k, f in tarefas.items()}
    linhas = []
    for reg in REGULADORES_ILHA:
        t, va, f5, m5, med = res[(reg, "hf")]
        jan = (t > 1e-3) & (t < 1.9e-3)
        rip_va = np.ptp(va[jan])
        rip_f5 = np.ptp(f5[jan])
        rip_m5 = np.ptp(m5[jan])
        passos = {}
        for ht in (True, False):
            t2, va2, _, _, med2 = res[(reg, ht)]
            jan0 = (t2 > 1.5e-3) & (t2 < 1.95e-3)
            jan1 = (t2 > 2e-3) & (t2 < 9.9e-3)
            passos[ht] = (np.max(np.abs(va2[jan1] - np.mean(va2[jan0]))),
                          np.max(np.abs(med2[jan1] - np.mean(med2[jan0]))))
        linhas.append([reg, f"{rip_m5*1e3:.1f}", f"{rip_f5*1e6:.0f}", f"{rip_va*1e9:.1f}",
                       f"{passos[True][0]*1e9:.1f} / {passos[True][1]*1e9:.3f}",
                       f"{passos[False][0]*1e9:.1f} / {passos[False][1]*1e9:.3f}"])
    R.tabela(["regulador da ilha", "B0305S (mVpp)", "após LC (µVpp)", "em VA (nVpp)",
              "rádio c/ HT7333: VA / RTI (nV)", "rádio s/ HT7333: VA / RTI (nV)"], linhas)
    R.sec("  RTI = o quanto o degrau aparece na MEDIDA (AIN0 - AIN1, dividido por G = 11), com")
    R.sec("  VREF vindo do divisor de VA e 100 dB de rejeição de fonte no INA333.")
    R.sec()
    R.sec("  Piso de ruído do eletrodo, para comparar: 717 nVrms. Os 10 ms simulados cobrem só")
    R.sec("  o começo da resposta do filtro de VREF (τ = 50 ms): os valores RTI são o início de")
    R.sec("  um desvio lento; servem para comparar as opções entre si.")
    R.sec()


def main():
    R = Relatorio("A6_A7_A8_isolado_lc_ldo", "A6 + A7 + A8 — ISOLADO, FILTRO LC E REGULADOR DA ILHA")
    # A Parte B (transientes longos) roda ANTES da Parte A (AC): na ordem inversa o
    # ngspice compartilhado falhou nos transientes (estado residual das análises AC;
    # cada parte isolada roda sem erro — conferido em 27/09/2026).
    txt_b = Relatorio.__new__(Relatorio)
    txt_b.nome, txt_b.linhas = R.nome, []
    parte_b(txt_b)
    curvas = parte_a(R)
    for linha in txt_b.linhas:
        R.linhas.append(linha)
    R.sec("LEITURA")
    R.sec("  1. DCR de 1,64 Ω: com o capacitor perdendo capacitância em 5 V, Q fica perto de 1 e o")
    R.sec("     pico some sem o resistor de 1 Ω (ver Parte A). O resistor pode SAIR da BOM com o")
    R.sec("     indutor TDK; com o SRR1260 (DCR baixa) ele continua necessário.")
    R.sec("  2. X5R em 5 V: o corte sobe de 3,4 kHz para 4,8-6,2 kHz, e a atenuação em 220 kHz cai")
    R.sec("     alguns dB — ainda dezenas de dB, sobrando ordens de grandeza (Parte B).")
    R.sec("  3. HT7333 (A5): com ou sem ele o pulso do rádio chega à MEDIDA com menos de 1 nV")
    R.sec("     (Parte B, última coluna), porque o filtro LC, o regulador da ilha e o cancelamento")
    R.sec("     de VREF na medida diferencial se somam. Ele NÃO é necessário: o B0305S pode sair da")
    R.sec("     linha de 3,3 V do AP2112K (que continua fixa, dentro dos ±10 % que o módulo exige).")
    R.sec("  4. Regulador da ilha (A8): até o HT7333 deixa o efeito na medida abaixo de 1 nV. O")
    R.sec("     LT3042 está sobredimensionado para ruído; a função real do A8 é segurar os 8-15 %")
    R.sec("     de variação do B0305S, e qualquer LDO com queda < 0,9 V faz isso. Trocar o LT3042")
    R.sec("     (US$ 1,35, Iq 2 mA) por um AP2112K (US$ 0,17, Iq 55 µA) economiza US$ 1,18 e ~2 mA")
    R.sec("     de consumo contínuo — cerca de 12 % do consumo do nó, que é dominado pelo repouso")
    R.sec("     do B0305S (14 mA). Ressalva: ruído de 1/f dos LDOs abaixo de 10 Hz não é publicado;")
    R.sec("     ele chega à medida pelos mesmos caminhos atenuados acima.")
    R.grava()

    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    for (nome, cf), cor in (((("TDK NLCV32T sem R"), 0.4 if False else 0.5), "#1F497D"),
                            ((("SRR1260 sem R"), 0.5), "red"),
                            ((("SRR1260 + 1 Ω (projeto antigo)"), 1.0), "gray")):
        f, h = curvas[(nome, cf)]
        ax.semilogx(f, h, color=cor, label=f"{nome}, C {cf*100:.0f} %")
    ax.axvline(F_SW, color="k", ls=":", lw=0.8)
    ax.set_xlabel("Frequência (Hz)")
    ax.set_ylabel("Ganho do filtro (dB)")
    ax.legend(fontsize=7)
    ax.grid(True, which="both", alpha=0.3)
    fig_salva(fig, "A7_filtro_lc")


if __name__ == "__main__":
    main()
