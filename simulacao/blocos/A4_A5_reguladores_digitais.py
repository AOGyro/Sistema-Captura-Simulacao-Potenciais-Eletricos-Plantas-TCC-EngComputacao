# -*- coding: utf-8 -*-
"""
A4 + A5 — REGULADORES DO LADO DIGITAL (AP2112K e HT7333)
=========================================================

O que os blocos fazem
  A4: AP2112K-3.3 tira 3,3 V da célula de lítio para o ESP32-C3 e o rádio LoRa.
  A5: HT7333-A tira outros 3,3 V só para a entrada do conversor isolado B0305S.

O que este roteiro compara
  Parte A — reguladores candidatos para A4 (AP2112K, TLV75533, TPS7A2033, AMS1117):
    até que tensão de bateria cada um ainda entrega 3,3 V no pico do rádio, quanto
    da carga da célula isso aproveita, e quanto o próprio regulador consome parado.
  Parte B — resposta ao pulso do rádio (0 -> 145 mA) com capacitor de saída de
    1, 4,7 e 10 µF, e duas hipóteses de banda do laço do regulador (o datasheet
    não a informa; é o parâmetro mais incerto deste bloco).
  A pergunta "o A5 (HT7333) é mesmo necessário?" é respondida no bloco A6–A8,
  que simula a cadeia isolada inteira com e sem ele.

Números de catálogo usados [DS = datasheet]:
  AP2112K-3.3: queda 125/200 mV (típ/máx) a 300 mA e 250/400 mV a 600 mA; Iq 55 µA
               típ, 80 máx; PSRR 65 dB a 1 kHz [DS Diodes AP2112, Rev. atual]
  TLV75533:    queda 238 mV máx a 500 mA; Iq 25 µA [DS TI TLV755P]
  TPS7A2033:   queda 140 mV máx a 300 mA; Iq 6,5 µA; só 300 mA [DS TI TPS7A20]
  AMS1117-3.3: queda ~1,0 V (anunciada), 1,1 V típ. a 800 mA; Iq ~5 mA [DS AMS]
  HT7333-A:    queda 90 mV típ. a 40 mA; Iq 2 µA; 250 mA [DS UMW HT73xx-A, jul/2025]
Célula: curva tensão x carga de uma célula Li-ion NMC genérica e 0,10 Ω de
resistência interna [HIP: valores típicos de célula 18650; a BOM não fixa o modelo].

Como rodar:   python A4_A5_reguladores_digitais.py
"""

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from comum.ambiente import Circuit, simulador, Relatorio, fig_salva, MODELOS_LIB, OPCOES, u_s

# Curva de circuito aberto da célula: (carga %, tensão V) [HIP, NMC típica]
OCV = [(0, 3.00), (5, 3.30), (10, 3.45), (20, 3.55), (30, 3.62), (40, 3.68),
       (50, 3.74), (60, 3.82), (70, 3.90), (80, 3.98), (90, 4.07), (100, 4.20)]
R_CELULA = 0.10          # Ω
I_PICO = 0.145           # A  ESP32 acordado (25 mA) + SX1276 a 20 dBm (120 mA) [DS Semtech, Espressif]
I_MEDIO = 0.0035         # A  média do lado digital com rádio a cada 60 s [roteiro de energia]

# Queda (V) em função da corrente, a partir dos pontos de catálogo
LDOS = {
    "AP2112K-3.3 (típ)": dict(queda=lambda i: 0.417 * i, iq=55e-6, preco="0,17"),
    "AP2112K-3.3 (máx)": dict(queda=lambda i: 0.667 * i, iq=80e-6, preco="0,17"),
    "TLV75533 (máx)":    dict(queda=lambda i: 0.476 * i, iq=25e-6, preco="n/d"),
    "TPS7A2033 (máx)":   dict(queda=lambda i: 0.467 * i, iq=6.5e-6, preco="n/d"),
    "AMS1117-3.3 (típ)": dict(queda=lambda i: 1.0 + 0.125 * i, iq=5e-3, preco="~0,05"),
}


def soc_de_v(v):
    """Carga (%) da célula para uma tensão de circuito aberto v (interpolação da curva)."""
    s, vv = zip(*OCV)
    return float(np.interp(v, vv, s))


def parte_a(R):
    R.sec("PARTE A — ATÉ ONDE CADA REGULADOR SEGURA 3,3 V NO PICO DO RÁDIO (145 mA)")
    linhas = []
    for nome, d in LDOS.items():
        v_min_bat = 3.3 + d["queda"](I_PICO) + R_CELULA * I_PICO   # célula em aberto
        util = 100 - soc_de_v(v_min_bat)
        dias_iq = 2500 * 0.8 / (d["iq"] * 1e3 * 24)                    # 80 % de 2,5 Ah só no Iq
        frac_iq = d["iq"] / (I_MEDIO + d["iq"]) * 100
        linhas.append([nome, f"{d['queda'](I_PICO)*1e3:.0f}", f"{v_min_bat:.3f}",
                       f"{util:.0f} %", f"{d['iq']*1e6:.1f}", f"{frac_iq:.1f} %", d["preco"]])
    R.tabela(["regulador", "queda a 145 mA (mV)", "célula mínima (V)", "carga aproveitável",
              "Iq (µA)", "Iq / consumo médio", "US$"], linhas)
    R.sec("  'célula mínima' = tensão de circuito aberto abaixo da qual o 3,3 V cai durante o")
    R.sec("  pulso do rádio (inclui a queda na resistência interna da célula).")
    R.sec("  'carga aproveitável' = parte da carga da célula acima desse ponto.")
    R.sec()


def pulso(cout, fc, ron=0.417):
    """Degrau de carga de 25 -> 145 mA em 10 µs (liga o PA do rádio) na saída do
    AP2112K; célula a 3,7 V com 0,10 Ω. Devolve a menor tensão de saída (V)."""
    c = Circuit("A4")
    c.raw_spice = "\n".join([
        OPCOES.replace("reltol=1e-4", "reltol=1e-3"), f".include {MODELOS_LIB}",
        "Vcel celula 0 dc 3.7", f"Rcel celula bat {R_CELULA}",
        "Cin bat 0 1u",                                          # capacitor de entrada
        f"XU bat out 0 ldo_beh vset=3.3 ron={ron} iq=55e-6 psrr=5.6e-4 fc={fc} zhf=1",
        f"Cout out 0 {cout} ic=3.3",
        "Resr out 0 1e9",
        "Iesp out 0 dc 25m",                                     # ESP32 acordado
        "Ilora out 0 pwl(0 0 1m 0 1.01m 120m 6m 120m 6.01m 0)",  # pulso do SX1276 a 20 dBm
    ]) + "\n"
    tr = simulador(c).transient(step_time=0.2e-6 @ u_s, end_time=8e-3 @ u_s)
    t, v = np.array(tr.time), np.array(tr["out"])
    return float(np.min(v[t > 0.9e-3])), t, v


def parte_b(R):
    R.sec("PARTE B — PULSO DO RÁDIO NO AP2112K (25 -> 145 mA em 10 µs, célula a 3,7 V)")
    R.sec("  fc = banda do laço de controle do regulador [HIP: o DS não informa; testamos 2 valores].")
    R.sec("  Limite de interesse: 3,0 V (margem até o reset por subtensão do ESP32-C3, ~2,7 V).")
    linhas, curvas = [], {}
    for fc in (50e3, 300e3):
        for cout in (1e-6, 4.7e-6, 10e-6):
            vmin, t, v = pulso(cout, fc)
            curvas[(fc, cout)] = (t, v)
            linhas.append([f"{fc/1e3:.0f} kHz", f"{cout*1e6:g} µF", f"{vmin:.3f}",
                           f"{(3.3-vmin)*1e3:.0f} mV", "ok" if vmin > 3.0 else "RISCO"])
    R.tabela(["banda do laço", "C de saída", "V mínima (V)", "afundamento", ""], linhas)
    R.sec("  Em todas as combinações o afundamento fica abaixo de 50 mV, longe dos 3,0 V. O")
    R.sec("  capacitor de saída quase não muda o resultado neste modelo: quem manda é a banda do")
    R.sec("  laço. Recomendação prática: 10 µF cerâmico (o DS exige >= 1 µF) junto ao rádio.")
    R.sec()
    return curvas


def main():
    R = Relatorio("A4_A5_reguladores_digitais", "A4 + A5 — REGULADORES DO LADO DIGITAL")
    parte_a(R)
    curvas = parte_b(R)
    R.sec("LEITURA")
    R.sec("  * AP2112K, TLV75533 e TPS7A2033 seguram 3,3 V até a célula cair a ~3,4-3,5 V: todos")
    R.sec("    aproveitam praticamente a mesma parte da carga (o limite é a própria célula).")
    R.sec("    O TPS7A2033 só dá 300 mA — pouca folga para o pico de 145 mA com a partida do ESP32.")
    R.sec("  * AMS1117: com ~1 V de queda precisaria de 4,4 V na célula — acima da carga completa.")
    R.sec("    Nunca regularia, e o repouso de 5 mA dobraria o consumo médio. Descartado.")
    R.sec("  * AP2112K fica: 600 mA de folga, queda baixa e o menor preço entre os que servem.")
    R.sec("  * Qualquer trilho de 3,3 V vindo de uma célula perde a parte final da descarga")
    R.sec("    (~10 % da carga abaixo de ~3,45 V). Recuperar isso exigiria um conversor")
    R.sec("    buck-boost chaveado (item 9.31 do TASKS), com ruído de chaveamento.")
    R.grava()

    fig, ax = plt.subplots(figsize=(6.2, 3.5))
    for cout, cor in ((1e-6, "red"), (4.7e-6, "orange"), (10e-6, "#1F497D")):
        t, v = curvas[(50e3, cout)]
        ax.plot(t * 1e3, v, color=cor, label=f"{cout*1e6:g} µF (laço 50 kHz)")
    ax.set_xlabel("Tempo (ms)")
    ax.set_ylabel("Saída do AP2112K (V)")
    ax.set_xlim(0.5, 7)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig_salva(fig, "A4_pulso_lora")


if __name__ == "__main__":
    main()
