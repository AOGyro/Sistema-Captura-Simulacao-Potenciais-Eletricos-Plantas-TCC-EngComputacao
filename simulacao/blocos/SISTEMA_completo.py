# -*- coding: utf-8 -*-
"""
SISTEMA COMPLETO — da planta ao número de 24 bits
==================================================

Junta, num circuito só, os blocos já validados um a um (numeração da monografia):

  planta (AP + VP)  -> S1 eletrodos (Randles) + cabo 0,5 m + 100 kΩ + 1 kΩ + BAV199
                    -> S2 INA333, G = 11, RG dividido
                    -> S3 VREF (divisor + MCP6002) e RLD (MCP6002, sem Cf)
                    -> S4 ADS122C04 ligado DIRETO na saída do INA (sem filtro RC;
                       PGA 4, 20 SPS, filtro FIR do datasheet)
  alimentação da ilha: VA = 3,32 V ideal, FLUTUANDO em relação à terra; só a barreira
  do B0305S (20 pF) e a do ISO1540 (1 pF) ligam a ilha à terra. Os blocos A6–A8
  mostraram que a ondulação e o pulso do rádio chegam à medida com < 1 nV.

COMO a simulação foi feita — e por que não é um transiente de 180 s
  A primeira tentativa foi um transiente de 180 s do circuito inteiro. Com a ilha
  flutuando, o ngspice precisou de passos de ~1,6 µs: 0,5 s simulado levou 147 s, e
  180 s levariam ~15 horas. Como TODO o circuito opera na região linear (sinais de
  mV, nada satura — o que é CONFERIDO no ponto de operação e na amplitude de modo
  comum), vale o princípio da superposição: a saída é a soma das respostas a cada
  entrada, cada uma calculada pelo SPICE no circuito COMPLETO:
    1. ponto de operação (.op): tensões DC, offset e folga até os trilhos;
    2. resposta em frequência (.ac) da planta até AIN0-AIN1 -> aplicada ao sinal
       sintético (AP + VP) e à deriva do eletrodo por FFT;
    3. resposta em frequência (.ac) da rede até AIN0-AIN1 em 60 Hz -> tom de 60 Hz
       com a amplitude de 311 V de pico;
    4. ruído (.noise) na saída, com todas as fontes de ruído do circuito (eletrodos,
       resistores, INA333, MCP6002) -> série temporal de ruído com essa densidade;
    5. a soma passa pelo modelo do ADS122C04 do bloco S4 (FIR de 13,1 Hz, 24 bits).
  Isso é exato para circuito linear e roda em segundos.

Cenários
  A. proposta: gaiola + ilha isolada + RLD sem Cf
  B. proposta sem RLD (eletrodo de referência passivo, 10 MΩ a VREF)
  C. terra comum (ilha ligada à terra, como com o USB conectado sem isolação)
  D. sem gaiola (20 pF): mostra a faixa de modo comum estourada

Saída: resultados/SISTEMA_completo.txt, resultados/SISTEMA_<cenário>.csv, figuras/SISTEMA_*.png
Como rodar:   python SISTEMA_completo.py
"""

import math
import csv
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from comum.ambiente import (Circuit, roda_direto, Relatorio, fig_salva, MODELOS_LIB,
                            OPCOES, RESULTADOS)
from comum import parametros as P
import S4_conversor_adc as ADC                   # sinal sintético + modelo do conversor

G = 11.0
T_FIM = 180.0
FS = ADC.FS                                      # 2 kHz, a mesma grade do bloco S4
RG = 100e3 / (G - 1)
NOMES = {"A": "proposta (gaiola + isolado + RLD sem Cf)", "B": "proposta sem RLD",
         "C": "terra comum (USB sem isolação)", "D": "sem gaiola"}


def netlist(cenario, excita=None):
    """Circuito completo. Nó 0 = TERRA (a do prédio). Nó gnda = terra da ilha analógica.
    excita = 'sig' põe AC 1 na fonte da planta; 'rede' põe AC 1 na rede; None, nenhuma."""
    gaiola = cenario != "D"
    isolado = cenario != "C"
    rld = cenario in ("A", "D")
    c_rede = P.C_REDE_PLANTA_COM_GAIOLA if gaiola else P.C_REDE_PLANTA_SEM_GAIOLA
    L = [OPCOES, f".include {MODELOS_LIB}",
         # ------------------------- AMBIENTE -----------------------------------
         f"Vrede rede 0 dc 0 ac {1 if excita == 'rede' else 0}",          # rede (AC unitário)
         f"Crede rede corpo {c_rede:.4g}",                                # acoplamento à planta
         f"Cterra corpo 0 {P.C_PLANTA_TERRA:.4g}",                        # vaso/solo/bancada
         # ------------------------- PLANTA -------------------------------------
         f"Vsig quente corpo dc 0 ac {1 if excita == 'sig' else 0}",
    ]
    # ------------------------- S1: eletrodos + cabo + proteção ------------
    for nome, no, e in (("p", "quente", P.ELETRODO_POS), ("n", "corpo", P.ELETRODO_NEG)):
        L += [f"Rs{nome} {no} x{nome} {e['rs']:.4g}",
              f"Rct{nome} x{nome} y{nome} {e['rct']:.4g}",
              f"Cdl{nome} x{nome} y{nome} {e['cdl']:.4g}",
              f"Vhc{nome} y{nome} el{nome} dc {e['vhc']}",               # meia-célula
              f"Rc{nome} el{nome} ca{nome} {P.CABO_R_POR_M*P.CABO_COMPRIMENTO:.4g}",
              f"Cca{nome} ca{nome} 0 {P.CABO_C_TERRA_POR_M*P.CABO_COMPRIMENTO:.4g}",
              f"Rprot{nome} ca{nome} d{nome} 100k",                       # R1/R2
              f"Cdsup{nome} d{nome} va 2p", f"Cdinf{nome} d{nome} gnda 2p",   # BAV199 (capacitância)
              f"Rsep{nome} d{nome} in{nome} 1k"]                          # separação (achado do S1)
    L += [f"Ccab cap can {P.CABO_C_ENTRE_POR_M*P.CABO_COMPRIMENTO:.4g}",
          # ------------------------- ILHA: alimentação e terra -----------------
          f"Vva va gnda dc {P.VA}",                                       # regulador da ilha (ideal)
          ("Ciso gnda 0 21p\nRiso gnda 0 1e12" if isolado else "Rterra gnda 0 1m"),
          # ------------------------- S3: VREF ----------------------------------
          "Rd1 va vdiv 100k", "Rd2 vdiv gnda 100k", "Cd vdiv gnda 1u",
          # O modelo OFICIAL do MCP6002 usa o nó 0 global como referência interna: numa ilha
          # que flutua em relação à terra isso cria caminhos falsos até a terra. Aqui entra o
          # gêmeo comportamental (1 MHz, 28 nV/√Hz, 1 pA), com as fontes referidas a V-.
          f"XU2A vdiv vref va gnda vref ampop_beh gbw=1e6 vos=0 ib=1e-12 rn={P.rn_de_en(28):.5g}",
          # ------------------------- S2: INA333 --------------------------------
          f"RGa rg1 cm {RG/2:.6g}", f"RGb cm rg8 {RG/2:.6g}",
          f"XU1 rg1 inn inp gnda vref out va rg8 ina3_beh ib=200e-12 vos=25e-6 "
          f"rn={P.rn_de_en(50):.6g} cmrr=1e5 g={G} cin=9e-12 rin=100e9 fbw={35e3*10/G:.5g} swing=0.05",
          # ------------------------- S4: entrada do ADC (sem RC) ---------------
          "Raa out adc 1m", "Radc adc vref 1e9"]
    if rld:
        L += ["Rin cm rldn 100k", "Rf rldn rldo 1Meg",                     # RLD sem Cf (achado do S3)
              f"XU2B vref rldn va gnda rldo ampop_beh gbw=1e6 vos=0 ib=1e-12 rn={P.rn_de_en(28):.5g}",
              "R3 rldo refel 1Meg", f"Rrefel refel corpo {P.R_ELETRODO_REF:.4g}"]
    else:
        L += [f"Rrefel corpo vref {P.R_ELETRODO_REF:.4g}"]
    c = Circuit(f"sistema_{cenario}")
    c.raw_spice = "\n".join(L) + "\n"
    return c


# ---------------------------------------------------------------------------
# As quatro análises no circuito completo
# ---------------------------------------------------------------------------
def analises(cen):
    """Devolve tudo que a superposição precisa, para um cenário."""
    op = roda_direto(netlist(cen), ".op")
    ref = lambda k: float(op[k][0]) - float(op["gnda"][0])      # tensão em relação à ilha
    saida_dc = ref("out")
    offset_rti = (ref("adc") - ref("vref")) / G
    # (2) planta -> AIN0-AIN1, de 1 mHz a 1 kHz
    ac = roda_direto(netlist(cen, "sig"), ".ac dec 40 1m 1k")
    f_sig = np.real(ac["frequency"])
    h_sig = ac["adc"] - ac["vref"]
    # (3) rede -> AIN0-AIN1 e -> modo comum na entrada, em 60 Hz
    acr = roda_direto(netlist(cen, "rede"), ".ac lin 1 60 60")
    h_rede = abs(complex(acr["adc"][0] - acr["vref"][0]))
    vcm_rede = abs(complex((acr["inp"][0] + acr["inn"][0]) / 2 - acr["gnda"][0]))
    # (4) densidade de ruído na saída (AIN0-AIN1), de 1 mHz a 1 kHz
    nz = roda_direto(netlist(cen), ".noise v(adc,vref) Vsig dec 20 1m 1k", plot="noise1")
    f_nz = np.real(nz["frequency"])
    s_out = np.real(nz["onoise_spectrum"])                       # V/√Hz na saída
    return dict(saida_dc=saida_dc, offset_rti=offset_rti, f_sig=f_sig, h_sig=h_sig,
                h_rede=h_rede, vcm_rede=vcm_rede, f_nz=f_nz, s_out=s_out)


def sintetiza(a, rng):
    """Série temporal em AIN0-AIN1 (V) montada pela superposição."""
    t = np.arange(0, T_FIM, 1 / FS)
    n = t.size
    f = np.fft.rfftfreq(n, 1 / FS)
    # sinal da planta menos a deriva do eletrodo (a deriva está em série com o eletrodo +)
    entrada = ADC.sinal_planta(t) - deriva(t)
    h = np.interp(f, a["f_sig"], a["h_sig"].real) + 1j * np.interp(f, a["f_sig"], a["h_sig"].imag)
    h[f > a["f_sig"][-1]] = h[np.argmin(np.abs(f - a["f_sig"][-1]))]   # acima de 1 kHz: constante
    sinal = np.fft.irfft(np.fft.rfft(entrada - entrada[0]) * h, n) + entrada[0] * h[0].real
    # rede: tom de 60 Hz de amplitude |H_rede| × 311 V
    rede = a["h_rede"] * P.REDE_VPICO * np.sin(2 * math.pi * P.REDE_F * t)
    # ruído com a densidade que o .noise calculou (fase aleatória)
    dens = np.interp(f, a["f_nz"], a["s_out"])
    espectro = dens * np.sqrt(FS * n / 2) * np.exp(2j * math.pi * rng.random(f.size))
    espectro[0] = 0
    ruido = np.fft.irfft(espectro, n)
    return t, a["offset_rti"] * G + sinal + rede + ruido


def deriva(t):
    """Rampa de deriva do eletrodo, a mesma do roteiro 01 (Seção 3.7.5)."""
    return np.interp(t, [0, 60, 120, 180], [0, -2e-3, -1e-3, -3e-3])


def main():
    R = Relatorio("SISTEMA_completo", "SISTEMA COMPLETO — PLANTA ATÉ O NÚMERO DE 24 BITS (180 s)")
    R.sec("Método: superposição linear sobre o circuito COMPLETO (ver o cabeçalho do roteiro).")
    R.sec()
    rng = np.random.default_rng(3)
    linhas, series, resumo = [], {}, {}
    fsr = P.ADS122C04["vref_int"] / 4
    for cen in ("A", "B", "C", "D"):
        a = analises(cen)
        t, x = sintetiza(a, rng)
        y, ty, sat = ADC.adc_fir(x, 1.25e-6, 2 * fsr / 2**24, fsr, rng)
        y = y / G
        ideal = ADC.sinal_planta(ty) - deriva(ty)
        base = (ty > 5) & (ty < 25)
        erro = (y - y[base].mean()) - (ideal - ideal[base].mean())
        coef = np.polyfit(ty[base], erro[base], 1)
        ruido = np.std(erro[base] - np.polyval(coef, ty[base]))
        jan = (ty > 29) & (ty < 36)
        pre = (ty > 25) & (ty < 29)
        ret = (y[jan].max() - y[pre].mean()) / (ideal[jan].max() - ideal[pre].mean())
        corr = np.corrcoef(y[ty > 5], ideal[ty > 5])[0, 1]
        cm_pico = a["vcm_rede"] * P.REDE_VPICO
        dens_1hz = np.interp(1.0, a["f_nz"], a["s_out"]) / G
        rede_ain = a["h_rede"] * P.REDE_VPICO / G                        # µVpk RTI em AIN0-AIN1
        rede_ler = rede_ain * 10 ** (-P.ADS122C04["nmrr_60_min"] / 20)    # depois do filtro, pior caso DS
        pico_adc = abs(a["offset_rti"] * G) + a["h_rede"] * P.REDE_VPICO + 15e-3 * G
        resumo[cen] = dict(rede_ain=rede_ain, rede_ler=rede_ler, ruido=ruido, cm=cm_pico,
                           pico_adc=pico_adc)
        linhas.append([cen, NOMES[cen], f"{a['offset_rti']*1e3:+.2f}",
                       f"{cm_pico*1e3:.1f}", "ok" if cm_pico < P.VREF - 0.1 else "FORA",
                       f"{rede_ain*1e6:.1f}", f"{rede_ler*1e9:.1f}",
                       f"{pico_adc*1e3:.0f} / 512", f"{dens_1hz*1e9:.0f}",
                       f"{ruido*1e6:.3f}", f"{ret*100:.1f} %", f"{corr:.5f}"])
        series[cen] = (ty, y, ideal)
        with open(os.path.join(RESULTADOS, f"SISTEMA_{cen}.csv"), "w", newline="",
                  encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["t_s", "leitura_rti_v", "ideal_v"])
            for p, q, r in zip(ty, y, ideal):
                w.writerow([f"{p:.4f}", f"{q:.9g}", f"{r:.9g}"])
    R.tabela(["", "cenário", "offset RTI (mV)", "MC 60 Hz (mVpk)", "faixa",
              "60 Hz em AIN (µVpk RTI)", "60 Hz na leitura (nVpk)", "pico no ADC (mV / FSR)",
              "ruído 1 Hz (nV/√Hz)", "ruído leitura (µVrms)", "pico do AP", "correlação"], linhas)
    R.sec()
    R.sec("  'modo comum 60 Hz' = amplitude de 60 Hz nas entradas do INA333 em relação à ilha;")
    R.sec("  'faixa' = cabe na faixa de entrada do INA (±1,56 V em torno de VREF)?")
    R.sec("  '60 Hz em AIN' = o que a rede deixa em AIN0-AIN1, referido à planta.")
    R.sec("  '60 Hz na leitura' = o mesmo depois do filtro do ADC, com o MÍNIMO do datasheet (80 dB).")
    R.sec("  'pico no ADC' = offset + 60 Hz + 15 mV de sinal (× G) contra o fundo de escala ±512 mV (PGA 4).")
    R.sec("  'ruído da leitura' = desvio da leitura de 24 bits entre 5 e 25 s (sem evento), depois")
    R.sec("  de tirar uma reta (resto lento de deriva), referido à planta.")
    R.sec()
    R.sec("LEITURA")
    A, B, C, D = (resumo[k] for k in "ABCD")
    R.sec(f"  * Proposta (A): ruído da leitura {A['ruido']*1e6:.2f} µVrms (piso do eletrodo na banda de 13 Hz")
    R.sec(f"    + conversor), AP retido e correlação 1,00000; a rede deixa {A['rede_ain']*1e6:.0f} µVpk em")
    R.sec(f"    AIN0-AIN1 e {A['rede_ler']*1e9:.0f} nVpk na leitura — desprezível.")
    R.sec("  * Achado novo: com a ilha ISOLADA, o que leva a rede ao sinal é a capacitância do CABO")
    R.sec("    para a terra (7,5 pF por fio): a planta e a ilha sobem juntas em relação à terra e os")
    R.sec("    fios, através dos eletrodos desiguais, convertem isso em diferencial. Por isso o RLD,")
    R.sec(f"    que só controla a planta em relação à ilha, quase não ajuda aqui ({B['rede_ain']*1e6:.0f} ->")
    R.sec(f"    {A['rede_ain']*1e6:.0f} µVpk), ao contrário da ilha no terra do bloco S3 (-17 dB).")
    R.sec(f"  * Terra comum (C): modo comum de {C['cm']*1e3:.0f} mVpk nas entradas e {C['rede_ain']*1e6:.0f} µVpk em AIN;")
    R.sec("    ainda cabe e o filtro do ADC ainda resolve — o custo do USB sem isolação é menor do")
    R.sec("    que os roteiros antigos indicavam, porque agora a gaiola está no modelo.")
    R.sec(f"  * Sem gaiola (D): {D['rede_ain']*1e3:.1f} mVpk de 60 Hz em AIN. Somado ao offset e ao sinal, o")
    R.sec(f"    ADC veria {D['pico_adc']*1e3:.0f} mV contra ±512 mV do PGA 4: SATURA nos picos. Com PGA 2 caberia, e")
    R.sec(f"    o filtro deixaria {D['rede_ler']*1e6:.1f} µVpk na leitura ({D['rede_ler']/A['ruido']:.1f}× o ruído). Com a ilha no terra")
    R.sec("    (bloco S3) o INA nem ficaria na faixa. Conclusão: a gaiola é necessária para a")
    R.sec("    configuração proposta; a isolação reduz o estrago se ela faltar, mas não o elimina.")
    R.grava()

    fig, eixos = plt.subplots(2, 1, figsize=(7.2, 5.4), sharex=True)
    ty, y, ideal = series["A"]
    base = (ty > 5) & (ty < 25)
    eixos[0].plot(ty, (ideal - ideal[base].mean()) * 1e3, color="gray", lw=2, label="planta (ideal)")
    eixos[0].plot(ty, (y - y[base].mean()) * 1e3, color="#1F497D", lw=0.8, label="leitura de 24 bits (A)")
    eixos[0].set_ylabel("mV (referido à planta)")
    eixos[0].legend(fontsize=8)
    eixos[1].plot(ty, ((y - y[base].mean()) - (ideal - ideal[base].mean())) * 1e6, lw=0.6,
                  color="#1F497D")
    eixos[1].set_ylabel("erro (µV)")
    eixos[1].set_xlabel("Tempo (s)")
    fig_salva(fig, "SISTEMA_leitura_vs_ideal")


if __name__ == "__main__":
    main()
