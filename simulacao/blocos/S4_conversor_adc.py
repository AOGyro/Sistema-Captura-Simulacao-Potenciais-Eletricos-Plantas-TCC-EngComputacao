# -*- coding: utf-8 -*-
"""
S4 — CONVERSOR ANALÓGICO-DIGITAL (ADS122C04), SEM FILTRO ANALÓGICO
===================================================================

Numeração da monografia (27/09/2026): S1 entrada, S2 INA333, S3 VREF/RLD,
S4 ADS122C04, S5 ISO1540, S6 ESP32 + rádio.

O que o bloco faz
  O ADS122C04 converte a diferença AIN0 - AIN1 em 24 bits, 20 vezes por segundo.
  AIN0 liga DIRETO na saída do INA333 e AIN1 em VREF: por decisão do autor não há
  filtro RC entre eles; a filtragem é toda digital (filtro interno do ADC + software).

O filtro digital do ADS122C04 (corrigido nesta versão)
  Uma versão anterior deste roteiro supôs um filtro SINC³ e concluiu que a banda a
  20 SPS seria 5,2 Hz. ESTAVA ERRADO. O datasheet [SBAS751B §8.3.5 e Tabela 12] diz:
    * filtro FIR próprio, de fase linear, que assenta em UMA conversão (50 ms);
    * banda de -3 dB a 20 SPS no modo normal = 13,1 Hz;
    * rejeição simultânea de 50 e 60 Hz: NMRR >= 80 dB (típ. 88 dB) em 60 ± 1 Hz.
  A TI não publica os coeficientes. Aqui ele é representado por um FIR de 101
  coeficientes a 2 kHz (50 ms, uma conversão) projetado por mínimos quadrados para
  ter EXATAMENTE a banda de 13,1 Hz e zeros em 50 ± 1,5 e 60 ± 1,5 Hz. Esse filtro
  substituto atinge 86 dB em 50 Hz e 88 dB em 60 Hz (o típico do datasheet). A
  rejeição de rede também é informada pelo MÍNIMO do datasheet (80 dB), que é o
  número a usar na monografia.

O que este roteiro compara
  Parte A — o que se perde sem o RC: aliasing perto de 256 kHz (a frequência do
            modulador), erro DC e ruído. Sem RC, só a banda do próprio INA333
            (~32 kHz em G = 11) limita o que chega ao modulador.
  Parte B — 5 conversores com o mesmo sinal: ADS122C04, ADS1220, ADS1115,
            ADC interno do ESP32-C3 e HX711.
  Parte C — ganho do PGA do ADS122C04.
  Parte D — banda e requisito R6 (10 Hz).

Como rodar:   python S4_conversor_adc.py
"""

import math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import signal

from comum.ambiente import Relatorio, fig_salva
from comum import parametros as P

G_INA = 11.0
FS = 2000.0                        # Hz, grade de tempo da simulação numérica
T_FIM = 180.0
ERRO_REDE_RTI_PICO = 54.8e-6       # V de pico: resíduo de 60 Hz com gaiola + RLD sem Cf [S3, sem RC]
PISO_BRANCO = 196e-9               # V/√Hz, ruído térmico dos eletrodos [roteiro 01]
EN_INA = 50e-9                     # V/√Hz, ruído do INA333 [DS SBOS445C]
BW_INA = 35e3 * 10 / G_INA         # Hz, banda do INA333: 35 kHz em G = 10 [DS] -> ~32 kHz em G = 11
F_MOD = P.ADS122C04["f_mod"]       # 256 kHz


# ============================================================================
# Filtro digital substituto do ADS122C04 a 20 SPS
# ============================================================================
def fir_ads122c04():
    """FIR de 101 coeficientes (50 ms a 2 kHz) com banda de 13,1 Hz e zeros em 50/60 Hz.
    Mínimos quadrados (scipy.signal.firls): banda passante 0-2 Hz (peso 1); banda de
    corte de 26 Hz até 1 kHz (peso 0,1), com peso 10⁵ em 48,5-51,5 e 58,5-61,5 Hz.
    Esses números saíram de uma busca que exigiu -3 dB em 13,1 Hz e >= 80 dB nas duas
    faixas de rede; o escolhido dá 86 dB em 50 Hz e 88 dB em 60 Hz (o típico do DS)."""
    h = signal.firls(101, [0, 2, 26, 48.5, 48.5, 51.5, 51.5, 58.5, 58.5, 61.5, 61.5, 1000],
                     [1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                     weight=[1, 0.1, 1e5, 0.1, 1e5, 0.1], fs=FS)
    return h / np.sum(h)                               # ganho 1 em DC


FIR = fir_ads122c04()


def resposta_fir(f):
    """|H(f)| do FIR substituto em frequências f (Hz, abaixo de 1 kHz)."""
    w, H = signal.freqz(FIR, worN=np.atleast_1d(f), fs=FS)
    return np.abs(H)


# ============================================================================
# Sinal de entrada (mesmo da Seção 3.7.6) e conversores
# ============================================================================
def sinal_planta(t):
    v = 1.5e-3 * np.sin(2 * math.pi * 0.005 * t)
    ap = P.SINAL_AP
    x = t - ap["t0"]
    v += np.where((x >= 0) & (x < 6), ap["amp"] * (1 - np.exp(-x / ap["tau_sub"])) *
                  np.exp(-x / ap["tau_desc"]), 0.0)
    for tk in (60.0, 62.5, 65.0):
        x = t - tk
        v += np.where((x >= 0) & (x < 6), 5e-3 * (1 - np.exp(-x / 0.3)) * np.exp(-x / 1.5), 0.0)
    vp = P.SINAL_VP
    x = t - vp["t0"]
    v += np.where(x >= 0, vp["amp"] * (1 - np.exp(-x / vp["tau_sub"])) * np.exp(-x / vp["tau_desc"]), 0.0)
    return v


def entrada_adc(t, rng, offset_rti=-6.7e-3):
    """AIN0 - AIN1 (V) = G × (planta + offset + ruído do eletrodo + resíduo de 60 Hz).
    Sem filtro RC: é a própria saída do INA333 menos VREF (a banda de 32 kHz do INA
    não mexe em nada abaixo de 1 kHz, que é o que esta grade de 2 kHz representa)."""
    ruido = rng.normal(0, PISO_BRANCO * math.sqrt(FS / 2), t.size)
    rede = ERRO_REDE_RTI_PICO * np.sin(2 * math.pi * P.REDE_F * t)
    return G_INA * (sinal_planta(t) + offset_rti + ruido + rede), sinal_planta(t)


def media_movel(x, n):
    c = np.cumsum(np.insert(x, 0, 0.0))
    y = (c[n:] - c[:-n]) / n
    return np.concatenate([np.full(n - 1, y[0]), y])


def adc_fir(x, ruido_rms, lsb, fsr, rng):
    """ADS122C04 / ADS1220 a 20 SPS: FIR de uma conversão, uma amostra a cada 50 ms,
    ruído de catálogo e quantização. Devolve (V na entrada do ADC, tempos, saturou)."""
    y = np.convolve(x, FIR, mode="full")[:x.size]
    n = int(FS / 20)
    y = y[len(FIR) - 1::n]
    saturou = bool(np.any(np.abs(y) > fsr))
    y = np.clip(y, -fsr, fsr) + rng.normal(0, ruido_rms, y.size)
    y = np.round(y / lsb) * lsb
    t = (np.arange(y.size) * n + len(FIR) - 1) / FS - (len(FIR) - 1) / 2 / FS   # atraso de grupo
    return y, t, saturou


def adc_media(x, dr, ruido_rms, lsb, fsr, rng):
    """Conversor com filtro de média de uma conversão (sinc¹): ADS1115, HX711."""
    n = int(round(FS / dr))
    y = media_movel(x, n)[n - 1::n]
    saturou = bool(np.any(np.abs(y) > fsr))
    y = np.round((np.clip(y, -fsr, fsr) + rng.normal(0, ruido_rms, y.size)) / lsb) * lsb
    t = (np.arange(y.size) * n + n - 1) / FS - (n - 1) / 2 / FS
    return y, t, saturou


def adc_esp32(v_ina, v_ref, rng):
    """ESP32-C3: 12 bits, 0 a 2,5 V, dois canais (INA e VREF), média de 100 leituras
    em software (2 kSPS -> 20 SPS). DNL ±7 LSB [DS ESP32-C3 §5.5] como largura
    aleatória fixa de cada código [HIP]; ruído de 1 LSB rms [HIP]."""
    lsb = 2.5 / 4096
    bordas = np.cumsum(1 + rng.uniform(-0.9, 0.9, 4097))
    bordas = bordas / bordas[-1] * 2.5
    conv = lambda v: np.clip(np.searchsorted(bordas, v + rng.normal(0, lsb, v.size)), 0, 4095) * lsb
    d = conv(v_ina) - conv(v_ref)
    y = media_movel(d, 100)[99::100]
    t = (np.arange(y.size) * 100 + 99) / FS - 49.5 / FS
    return y, t


# ============================================================================
# PARTE A — o que muda sem o filtro RC
# ============================================================================
def parte_a(R):
    R.sec("PARTE A — SEM FILTRO RC ENTRE O INA333 E O ADC")
    # banda de ruído equivalente do FIR (quanto de ruído branco ele deixa passar)
    f = np.linspace(0, 1000, 200001)
    enbw = float(np.trapz(resposta_fir(f) ** 2, f))
    R.sec(f"  Banda equivalente de ruído do filtro do ADC a 20 SPS: {enbw:.2f} Hz.")
    # 1) aliasing: ruído do INA (e do eletrodo, amplificado) perto de k × 256 kHz
    dens_saida = G_INA * math.hypot(EN_INA, PISO_BRANCO)            # V/√Hz na saída do INA
    linhas, total2 = [], 0.0
    for k in range(1, 6):
        fk = k * F_MOD
        h_ina = 1 / math.sqrt(1 + (fk / BW_INA) ** 2)                # polo do INA333
        h_rc = 1 / math.sqrt(1 + (2 * math.pi * fk * P.R_AA_ANTIGO * P.C_AA_ANTIGO) ** 2)
        # as duas faixas laterais (k·fmod ± f) caem na banda
        v_sem = dens_saida * h_ina * math.sqrt(2 * enbw) / G_INA
        v_com = v_sem * h_rc
        total2 += v_sem ** 2
        linhas.append([f"{k} × 256 kHz", f"{20*math.log10(h_ina):.1f}", f"{v_sem*1e9:.2f}",
                       f"{v_com*1e12:.3f} pV"])
    R.tabela(["frequência", "atenuação do INA (dB)", "ruído rebatido RTI, sem RC (nV)",
              "com o RC antigo"], linhas)
    em_banda = math.hypot(PISO_BRANCO, EN_INA) * math.sqrt(enbw)
    R.sec(f"  Ruído dentro da banda (eletrodo + INA, {enbw:.1f} Hz): {em_banda*1e9:.0f} nVrms.")
    R.sec(f"  Ruído rebatido somado (5 imagens): {math.sqrt(total2)*1e9:.1f} nVrms -> aumento de "
          f"{(math.hypot(em_banda, math.sqrt(total2))/em_banda - 1)*100:.2f} % no total.")
    R.sec("  Outras fontes de alta frequência e onde caem depois do rebatimento:")
    R.sec("    B0305S em 220 kHz -> 36 kHz; 2ª harmônica 440 kHz -> 72 kHz; chaveamento interno do")
    R.sec("    INA333 (350 kHz [DS]) -> 94 kHz. Todas caem muito fora da banda de 13 Hz e são")
    R.sec("    removidas pelo filtro digital; além disso a ondulação do B0305S chega à saída do INA")
    R.sec("    com nanovolts (blocos A6-A8).")
    R.sec("  Erro DC: sem o resistor de 16 kΩ, a corrente de entrada do ADC (1 nA) não produz mais")
    R.sec("  os 1,45 µV RTI de antes: a saída do INA333 tem ~10 Ω.")
    R.sec()
    return (math.hypot(em_banda, math.sqrt(total2)) / em_banda - 1) * 100


# ============================================================================
# PARTE B — cinco conversores
# ============================================================================
def rejeicao_60(tipo):
    """Pior atenuação entre 59,9 e 60,1 Hz com o relógio do conversor no limite."""
    piores = []
    for fr in (59.9, 60.0, 60.1):
        if tipo == "fir":
            for e in (-0.02, 0.0, 0.02):
                piores.append(resposta_fir(fr / (1 + e))[0])  # relógio lento/rápido desloca o zero
        elif tipo[0] == "media":
            dr, err = tipo[1], tipo[2]
            for e in (-err, 0.0, err):
                x = math.pi * fr / (dr * (1 + e))
                piores.append(abs(math.sin(x) / x))
    return 20 * math.log10(max(max(piores), 1e-15))


def parte_b(R):
    R.sec("PARTE B — CINCO CONVERSORES COM O MESMO SINAL (180 s; sem filtro RC)")
    rng = np.random.default_rng(7)
    t = np.arange(0, T_FIM, 1 / FS)
    x, ideal = entrada_adc(t, rng)
    fsr4 = P.ADS122C04["vref_int"] / 4
    res = {}
    y, ty, sat = adc_fir(x, 1.25e-6, 2 * fsr4 / 2**24, fsr4, rng)
    res["ADS122C04 (PGA 4, 20 SPS)"] = (y, ty, sat, 1.25e-6, 2 * fsr4 / 2**24, rejeicao_60("fir"), "8,06")
    y, ty, sat = adc_fir(x, 1.15e-6, 2 * fsr4 / 2**24, fsr4, rng)
    res["ADS1220 (PGA 4, 20 SPS)"] = (y, ty, sat, 1.15e-6, 2 * fsr4 / 2**24, rejeicao_60("fir"), "2,46")
    y, ty, sat = adc_media(x, 32, 15.62e-6, 1.024 / 2**16, 0.512, rng)
    res["ADS1115 (±0,512 V, 32 SPS)"] = (y, ty, sat, 15.62e-6, 1.024 / 2**16,
                                         rejeicao_60(("media", 32, 0.10)), "1,50")
    fsr_hx = 0.5 * P.VA / 128
    y, ty, sat = adc_media(x, 10, 50e-9, 2 * fsr_hx / 2**24, fsr_hx, rng)
    res["HX711 (ganho 128, 10 SPS)"] = (y, ty, sat, 50e-9, 2 * fsr_hx / 2**24,
                                        rejeicao_60(("media", 10, 0.05)), "0,52")
    y, ty = adc_esp32(x + P.VREF, np.full_like(x, P.VREF), rng)
    res["ESP32-C3 interno"] = (y, ty, False, 2.5 / 4096, 2.5 / 4096,
                               rejeicao_60(("media", 20, 20e-6)), "0")
    linhas, dados = [], {}
    for nome, (y, ty, sat, nr, lsb, rej, preco) in res.items():
        y = y / G_INA
        ref = np.interp(ty, t, ideal)
        erro = (y - np.mean(y)) - (ref - np.mean(ref))
        quieto = (ty > 2) & (ty < 25)
        linhas.append([nome, f"{nr/G_INA*1e9:.0f}", f"{lsb/G_INA*1e9:.2f}", f"{rej:.0f}",
                       "SATURA" if sat else "ok", f"{np.std(erro[quieto])*1e6:.2f}",
                       f"{np.sqrt(np.mean(erro[ty > 2]**2))*1e6:.2f}", preco])
        dados[nome] = (ty, y, ref)
    R.tabela(["conversor", "ruído ADC RTI (nV)", "LSB RTI (nV)", "60 Hz (dB)", "offset+sinal",
              "ruído no repouso (µV)", "erro vs ideal (µVrms)", "US$"], linhas)
    R.sec("  '60 Hz' = pior atenuação do filtro DIGITAL entre 59,9 e 60,1 Hz com o relógio do")
    R.sec("  conversor no limite (±2 % ADS; ±10 % ADS1115). Para o ADS122C04 é o do FIR substituto;")
    R.sec(f"  o número de catálogo a usar é o mínimo garantido: {P.ADS122C04['nmrr_60_min']:.0f} dB "
          f"(típ. {P.ADS122C04['nmrr_60_tip']:.0f} dB).")
    r60 = ERRO_REDE_RTI_PICO * 10 ** (-P.ADS122C04["nmrr_60_min"] / 20)
    R.sec(f"  Resíduo de 60 Hz na leitura, pior caso do DS: {ERRO_REDE_RTI_PICO*1e6:.1f} µVpk × "
          f"-80 dB = {r60*1e9:.1f} nVpk RTI (piso de ruído: 717 nVrms).")
    R.sec("  HX711: fundo de escala de ±12,9 mV — o offset do eletrodo (73 mV depois do INA) estoura.")
    R.sec()
    return dados


def parte_c(R):
    R.sec("PARTE C — GANHO DO PGA DO ADS122C04 (20 SPS)")
    R.sec("  Precisa caber: |offset| do pior eletrodo (25,7 mV, Monte Carlo do S2) + 15 mV de sinal,")
    R.sec("  vezes G = 11  ->  0,448 V na entrada do ADC.")
    linhas = []
    for g in (1, 2, 4, 8, 16):
        fsr = P.ADS122C04["vref_int"] / g
        rti = P.ADS122C04["ruido_20sps"][g] * 1e-6 / G_INA
        tot = math.hypot(P.PISO_RUIDO_RTI, rti)
        linhas.append([g, f"±{fsr*1e3:.0f} mV", "cabe" if fsr > 0.448 else "NÃO cabe",
                       f"{rti*1e9:.0f}", f"{(tot/P.PISO_RUIDO_RTI-1)*100:.1f} %"])
    R.tabela(["PGA", "fundo de escala", "0,448 V", "ruído ADC RTI (nVrms)", "aumento do piso"], linhas)
    R.sec("  Escolha: PGA = 4 (maior ganho que comporta o pior eletrodo; +1,2 % de ruído).")
    R.sec()


def parte_d(R):
    R.sec("PARTE D — BANDA E REQUISITO R6 (10 Hz)")
    f = np.linspace(0.01, 100, 100000)
    h = resposta_fir(f)
    f3 = f[np.argmax(h < 0.7071)]
    R.sec(f"  Banda de -3 dB a 20 SPS: {P.ADS122C04['banda_3db'][20]} Hz [DS Tabela 12]; "
          f"FIR substituto: {f3:.1f} Hz.")
    R.sec(f"  Atenuação a 10 Hz: {20*math.log10(resposta_fir(10.0)[0]):.2f} dB.")
    R.sec("  R6 (banda de 10 Hz) é ATENDIDO a 20 SPS. A conclusão anterior (5,2 Hz, 'R6 não")
    R.sec("  atendido') vinha de supor um SINC³ e foi corrigida com a Tabela 12 do datasheet.")
    R.sec("  Taxas maiores (45 SPS: 20,0 Hz; 90 SPS: 39,6 Hz) perdem a rejeição especificada de")
    R.sec("  50/60 Hz, que só existe a 20 SPS: não há motivo para usá-las.")
    R.sec()


def main():
    R = Relatorio("S4_conversor_adc", "S4 — CONVERSOR ADS122C04 (SEM FILTRO RC; FILTRO FIR DO DATASHEET)")
    aumento = parte_a(R)
    dados = parte_b(R)
    parte_c(R)
    parte_d(R)
    R.sec("LEITURA")
    R.sec(f"  * Tirar o RC custa {aumento:.1f} % de ruído: é o ruído branco (eletrodo + INA) que fica")
    R.sec("    perto de 256 kHz e é rebatido para a banda; a banda do INA333 (~32 kHz) atenua 18 dB")
    R.sec("    na primeira imagem. As fontes com frequência definida (B0305S, chaveamento do INA)")
    R.sec("    caem fora da banda depois do rebatimento. Some o erro DC do resistor, e a rejeição")
    R.sec("    de 60 Hz fica toda com o filtro do ADC (>= 80 dB garantidos).")
    R.sec("  * ADS122C04 e ADS1220 empatam (mesmo núcleo); o ADS122C04 fica pelo I²C (2 canais")
    R.sec("    de isolação em vez de 4 — bloco S5).")
    R.sec("  * ADS1115, ESP32 e HX711 perdem: degrau grosso, 60 Hz mal rejeitado ou fundo de escala")
    R.sec("    pequeno demais para o offset do eletrodo.")
    R.grava()

    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    f = np.linspace(0.1, 200, 4000)
    ax.plot(f, 20 * np.log10(np.maximum(resposta_fir(f), 1e-8)), color="#1F497D",
            label="FIR substituto do ADS122C04 (20 SPS)")
    ax.axhline(-3, color="gray", ls=":")
    ax.axvline(13.1, color="gray", ls=":", label="13,1 Hz [DS Tabela 12]")
    for fz in (50, 60):
        ax.axvline(fz, color="red", lw=0.6)
    ax.set_ylim(-140, 5)
    ax.set_xlabel("Frequência (Hz)")
    ax.set_ylabel("Ganho (dB)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig_salva(fig, "S4_filtro_ads122c04")

    fig, eixos = plt.subplots(3, 1, figsize=(7, 6.5), sharex=True)
    for ax, nome in zip(eixos, ("ADS122C04 (PGA 4, 20 SPS)", "ADS1115 (±0,512 V, 32 SPS)",
                                "ESP32-C3 interno")):
        ty, y, ref = dados[nome]
        ax.plot(ty, (ref - ref.mean()) * 1e3, color="gray", lw=1.5, label="ideal")
        ax.plot(ty, (y - y.mean()) * 1e3, color="#1F497D", lw=0.7, label=nome)
        ax.set_ylabel("mV (RTI)")
        ax.legend(fontsize=7, loc="upper left")
        ax.set_xlim(20, 80)
    eixos[-1].set_xlabel("Tempo (s)")
    fig_salva(fig, "S4_conversores_ap")


if __name__ == "__main__":
    main()
