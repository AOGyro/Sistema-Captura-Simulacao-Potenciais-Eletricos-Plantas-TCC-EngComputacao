"""O MESMO sinal de planta, ao mesmo tempo, por três cadeias de aquisição.

Não é gêmeo: é um simulador de instrumentação no domínio do tempo. A planta
vem do modelo fisiológico do 06_GemeoDigital (potencial no eletrodo, em mV,
antes de qualquer aparelho). Esse sinal, com a MESMA interface eletrodo–tecido,
o MESMO ruído do eletrodo e a MESMA interferência de 60 Hz, passa em paralelo
por:

  1. Referência (CHATTERJEE, 2017, p. 64–65): EI-1040 = 2 × PGA204 (Burr-Brown/TI)
     com ganho 1, alimentado em ±15 V (DCP010515DPB) → NI USB-6008 (12 bits
     diferencial, 1 kHz) → passa-baixas digital Butterworth de 1 Hz.
  2. Proposta (este TCC): INA333 com G = 11 (VREF 1,65 V, 3,3 V) → ADS122C04
     (PGA = 4, 20 SPS, filtro SINC3, referência interna de 2,048 V).
  3. Plant SpikerBox (Backyard Brains), o aparelho que gravou a Libreria:
     AD8226 + passa-altas de 0,072 Hz + passa-baixas de 8,84 Hz, ganho 72,
     conversor de 10 bits.

Números de catálogo usados (datasheets em 02_Hardware/datasheets):
  PGA204: I_B 0,5 nA típ.; CMRR em G=1 de 80 dB mín. e 99 dB típ.; ruído RTI
          16 nV/√Hz em G ≥ 100. Em G = 1 o datasheet só dá a curva típica;
          usamos 66 nV/√Hz (soma do estágio de entrada com o de saída referido
          à entrada, ESTIMATIVA). O resultado não depende disso: o degrau do
          conversor é 7000 vezes maior.
  USB-6008: 12 bits no modo diferencial; menor faixa ±1 V (degrau de 488 µV),
          faixa padrão do LabVIEW ±10 V (4,88 mV). Ruído próprio: 1 LSB eficaz
          (ESTIMATIVA; a NI publica a exatidão absoluta, não o ruído).
  INA333: I_B 200 pA; 50 nV/√Hz sem 1/f (chopper); CMRR efetivo 81,5 dB com
          o desbalanceamento do eletrodo (script 12).
  ADS122C04: PGA 4 a 20 SPS: 1,25 µV eficaz na entrada do conversor
          (Tabela 1 do datasheet); faixa ±0,512 V.
  Eletrodos (script 12): meia-célula de 10 e 20 mV; desbalanceamento de
          15,3 MΩ; ruído de 0,717 µV eficaz de 1 mHz a 10 Hz.

Saídas (03_Simulacao/resultados/17_cadeias_em_paralelo.txt e .npz e figuras):
para cada cadeia, referido à entrada: piso de ruído (µV eficaz antes do
estímulo), degrau de quantização, correlação com o sinal verdadeiro,
erro RMS, erro na amplitude do pico e se saturou.

Uso:  python 17_cadeias_em_paralelo.py [--sinais 4] [--vcm 0.05] [--faixa-6008 1]
"""
import argparse
import os
import sys

import numpy as np
from scipy.signal import butter, filtfilt, lfilter, lfilter_zi

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TCC = os.path.dirname(BASE)
GEMEO = os.path.join(TCC, "06_GemeoDigital")
sys.path.insert(0, GEMEO)
sys.path.insert(0, os.path.join(GEMEO, "validacao"))
OUT = os.path.join(BASE, "resultados")
FS = 1000.0                         # Hz: o modelo da planta roda a 1 ms

# --- eletrodo (idêntico ao script 12) ---------------------------------------
VHC1, VHC2 = 0.010, 0.020           # V, meia-célula
DZ = 15.3e6                         # Ω, desbalanceamento de impedância
RUIDO_ELETRODO = 0.717e-6           # V eficaz em 1 mHz a 10 Hz

CADEIAS = ["EI-1040 + USB-6008", "Proposta INA333 + ADS122C04", "SpikerBox"]


# ----------------------------------------------------------------------------
# a planta
# ----------------------------------------------------------------------------
def sinal_planta(tarefa):
    """Potencial no eletrodo (V) a 1 kHz, 5 s antes e 55 s depois do estímulo."""
    esp_nome, estimulo, semente = tarefa
    import planta as pl
    import fisiologia as fis
    from mede_gemeo import simula, eletrodo_e_alvo
    esp = next(e for e in pl.ESPECIES if e["nome"] == esp_nome)
    arv = pl.gera(semente=semente, **esp["geo"])
    viz, cent, mapa = arv.grafo_fino(0.01)
    base, alvo, dist = eletrodo_e_alvo(arv, viz, cent, mapa, 5.0, semente)
    p = fis.Planta(n=len(cent), vizinhos=viz, pos=cent, v_ap=esp["v_ap"],
                   semente=semente, prm=dict(esp.get("fisiologia", {})),
                   variab=fis.VARIAB_PADRAO)
    tr = simula(p, pl, arv, base, alvo, estimulo, pre=5.0, pos=55.0)
    return esp_nome, estimulo, semente, (tr - tr[0]) * 1e-3


# ----------------------------------------------------------------------------
# o que é comum: eletrodo e ambiente
# ----------------------------------------------------------------------------
def entrada_comum(v, rng, vcm, deriva_uv_raiz_s):
    """Tensão diferencial que chega aos pinos do amplificador (V), sem o termo I_B."""
    n = len(v)
    t = np.arange(n) / FS
    # ruído do eletrodo: branco na banda até 10 Hz, com o eficaz do script 12
    w = rng.standard_normal(n)
    b, a = butter(2, 10.0 / (FS / 2))
    w = lfilter(b, a, w)
    w *= RUIDO_ELETRODO / np.std(w)
    # deriva lenta do eletrodo (meia-célula não é constante): passeio aleatório
    der = np.cumsum(rng.standard_normal(n)) * deriva_uv_raiz_s * 1e-6 / np.sqrt(FS)
    # modo comum de 60 Hz no corpo da planta (amplitude de pico vcm)
    cm = vcm * np.sin(2 * np.pi * 60.0 * t + rng.uniform(0, 2 * np.pi))
    return v + (VHC2 - VHC1) + w + der, cm


def quantiza(x, lsb):
    return np.round(x / lsb) * lsb


def lpf_1hz(x, fs):
    """Butterworth de 2ª ordem, causal, já assentado no primeiro valor (o
    aparelho estava ligado antes da janela gravada)."""
    b, a = butter(2, 1.0 / (fs / 2))
    y, _ = lfilter(b, a, x, zi=lfilter_zi(b, a) * x[0])
    return y


# ----------------------------------------------------------------------------
# as três cadeias (todas devolvem a leitura REFERIDA À ENTRADA, em V, e fs)
# ----------------------------------------------------------------------------
EN_PGA204 = 66e-9          # V/√Hz em G = 1 (estimativa; --en-pga muda)
RUIDO_DAQ_LSB = 1.0        # ruído próprio da USB-6008 em LSB eficaz (--ruido-daq muda)


def ei1040_usb6008(vd, cm, rng, faixa=1.0):
    g = 1.0
    ib = 0.5e-9
    en = EN_PGA204
    cmrr = 10 ** (-90.0 / 20)                           # entre 80 (mín.) e 99 dB (típ.)
    vo = g * (vd + ib * DZ) + cm * cmrr
    vo += rng.standard_normal(len(vo)) * en * np.sqrt(FS / 2)
    sat = bool(np.any(np.abs(vo) >= faixa))
    vo = np.clip(vo, -faixa, faixa)
    lsb = 2 * faixa / 4096                               # 12 bits diferencial
    vo += rng.standard_normal(len(vo)) * lsb * RUIDO_DAQ_LSB  # ruído próprio do DAQ
    vo = quantiza(vo, lsb)
    vo = lpf_1hz(vo, FS)                                 # filtro do LabVIEW
    return vo / g, FS, lsb / g, sat


def ina333_ads122c04(vd, cm, rng):
    g, vref, vdd = 11.0, 1.65, 3.3
    ib, en = 200e-12, 50e-9
    cmrr = 10 ** (-81.5 / 20)
    vo = vref + g * (vd + ib * DZ) + cm * cmrr * g
    vo += rng.standard_normal(len(vo)) * en * np.sqrt(FS / 2) * g
    sat = bool(np.any((vo <= 0.05) | (vo >= vdd - 0.05)))
    vo = np.clip(vo, 0.05, vdd - 0.05)
    vin_adc = vo - vref                                  # AIN0 - AIN1 (VREF)
    pga, ref = 4.0, 2.048
    fsr = ref / pga
    sat = sat or bool(np.any(np.abs(vin_adc) >= fsr))
    vin_adc = np.clip(vin_adc, -fsr, fsr)
    # SINC3 a 20 SPS: três médias de 50 ms em cascata e uma amostra a cada 50 ms
    m = int(FS / 20)
    k = np.ones(m) / m
    y = vin_adc
    for _ in range(3):                       # causal, como no conversor (atraso ~75 ms)
        y, _z = lfilter(k, [1.0], y, zi=lfilter_zi(k, [1.0]) * y[0])
    y = y[m - 1::m]
    y += rng.standard_normal(len(y)) * 1.25e-6           # Tabela 1, PGA 4, 20 SPS
    lsb = 2 * fsr / 2 ** 24
    y = quantiza(y, lsb)
    return y / g, 20.0, lsb / g, sat


def spikerbox(vd, cm, rng):
    from mede_gemeo import SPK_PA_HZ, SPK_PB_HZ, SPK_GANHO, SPK_CONTAGEM_MV
    g = SPK_GANHO
    cmrr = 10 ** (-80.0 / 20)                            # AD8226, G = 2 (estimativa)
    x = vd + cm * cmrr + rng.standard_normal(len(vd)) * 22e-9 * np.sqrt(FS / 2)
    x = x - x[0]                                         # acoplamento AC já carregado
    b, a = butter(1, SPK_PA_HZ, btype="high", fs=FS); x = lfilter(b, a, x)
    b, a = butter(1, SPK_PB_HZ, btype="low", fs=FS); x = lfilter(b, a, x)
    cont = x * 1e3 * g / SPK_CONTAGEM_MV                 # contagens do conversor de 10 bits
    sat = bool(np.any(np.abs(cont) >= 511))
    cont = np.clip(np.round(cont), -512, 511)
    lsb = SPK_CONTAGEM_MV * 1e-3 / g
    return cont * lsb, FS, lsb, sat


# ----------------------------------------------------------------------------
# medidas
# ----------------------------------------------------------------------------
def compara(v, saida, fs, lsb, sat, ja_filtrada, n_pre_s=5.0):
    """Leitura (referida à entrada) contra o sinal verdadeiro, no MESMO tratamento.

    Todas as leituras passam pelo passa-baixas de 1 Hz da referência (a que já
    o tem não passa de novo); o sinal verdadeiro passa pelo mesmo filtro, na
    mesma taxa. O atraso de cada cadeia (filtros causais, SINC3) é compensado
    pela defasagem de maior correlação (até 0,5 s), e o ruído é o que a cadeia
    ACRESCENTA: desvio da diferença leitura − verdadeiro antes do estímulo
    (a flutuação própria da planta é igual nas três e não conta).
    """
    y = np.asarray(saida, float)
    if not ja_filtrada:
        y = lpf_1hz(y, fs)
    t_s = np.arange(len(y)) / fs
    r = lpf_1hz(np.interp(t_s, np.arange(len(v)) / FS, v), fs)
    jan = (t_s > 2.0) & (t_s < n_pre_s - 0.5)
    y = y - np.mean(y[jan]); r = r - np.mean(r[jan])
    i0 = int(2.0 * fs)                       # fora do começo da janela
    melhor, lag = -2.0, 0
    for L in range(0, int(0.5 * fs) + 1):
        c = np.corrcoef(y[i0 + L:], r[i0:len(r) - L])[0, 1]
        if c > melhor:
            melhor, lag = c, L
    y = y[lag:]; r = r[:len(r) - lag]; t_s = t_s[:len(r)]
    jan = (t_s > 2.0) & (t_s < n_pre_s - 0.5)
    pos = t_s >= n_pre_s
    melhor = float(np.corrcoef(y[t_s >= 2.0], r[t_s >= 2.0])[0, 1])
    k = int(np.argmax(np.abs(r[pos])))
    pico_r, pico_y = r[pos][k], y[pos][k]
    return {
        "ruido_uv": float(np.std((y - r)[jan]) * 1e6),
        "degrau_uv": float(lsb * 1e6),
        "correlacao": float(melhor),
        "erro_rms_uv": float(np.sqrt(np.mean((y[pos] - r[pos]) ** 2)) * 1e6),
        "erro_pico_pct": float(100 * (pico_y - pico_r) / pico_r) if abs(pico_r) > 0 else np.nan,
        "atraso_ms": float(1000 * lag / fs),
        "saturou": sat,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sinais", type=int, default=4, help="por espécie e estímulo")
    ap.add_argument("--vcm", type=float, default=0.05,
                    help="V de pico de 60 Hz em modo comum no corpo da planta")
    ap.add_argument("--deriva", type=float, default=2.0,
                    help="deriva do eletrodo, µV/√s")
    ap.add_argument("--faixa-6008", type=float, default=1.0,
                    help="faixa do USB-6008 em V (1 = a menor; 10 = padrão do LabVIEW)")
    ap.add_argument("--processos", type=int, default=6)
    ap.add_argument("--en-pga", type=float, default=66.0, help="nV/√Hz do PGA204 em G = 1")
    ap.add_argument("--ruido-daq", type=float, default=1.0, help="LSB eficaz da USB-6008")
    ap.add_argument("--sufixo", default="")
    a = ap.parse_args()
    global EN_PGA204, RUIDO_DAQ_LSB
    EN_PGA204, RUIDO_DAQ_LSB = a.en_pga * 1e-9, a.ruido_daq
    import planta as pl
    from concurrent.futures import ProcessPoolExecutor
    tarefas = [(e["nome"], est, 1000 + k) for e in pl.ESPECIES
               for est in ("chama", "toque") for k in range(a.sinais)]
    with ProcessPoolExecutor(a.processos) as ex:
        sinais = list(ex.map(sinal_planta, tarefas))
    rng = np.random.default_rng(17)
    res = {c: [] for c in CADEIAS}
    exemplo = None
    for esp, est, sem, v in sinais:
        if np.ptp(v) < 1e-4:                             # sem resposta (abaixo de 0,1 mV)
            continue
        vd, cm = entrada_comum(v, rng, a.vcm, a.deriva)
        saidas = {
            CADEIAS[0]: ei1040_usb6008(vd, cm, rng, a.faixa_6008),
            CADEIAS[1]: ina333_ads122c04(vd, cm, rng),
            CADEIAS[2]: spikerbox(vd, cm, rng),
        }
        for c, (y, fs, lsb, sat) in saidas.items():
            m = compara(v, y, fs, lsb, sat, ja_filtrada=(c == CADEIAS[0]))
            m.update(especie=esp, estimulo=est, amplitude_mv=float(np.ptp(v) * 1e3))
            res[c].append(m)
        if exemplo is None and "Mimosa" not in esp:
            exemplo = (esp, est, v, {c: (s[0], s[1]) for c, s in saidas.items()})

    os.makedirs(OUT, exist_ok=True)
    linhas = []
    log = linhas.append
    log("CADEIAS EM PARALELO: o mesmo sinal de planta por três aparelhos")
    log("=" * 100)
    log("sinais: %d (5 espécies x chama/toque x %d sementes, só os com resposta)"
        % (len(res[CADEIAS[0]]), a.sinais))
    log("60 Hz em modo comum: %.3f V de pico | deriva do eletrodo %.1f uV/raiz(s) | USB-6008 em +-%g V"
        % (a.vcm, a.deriva, a.faixa_6008))
    log("PGA204 em G=1: %.0f nV/raiz(Hz) | ruído próprio da USB-6008: %.2f LSB eficaz" % (a.en_pga, a.ruido_daq))
    log("")
    log("%-30s %10s %10s %11s %12s %12s %9s %9s" % ("cadeia (referido à entrada)", "ruído uV", "degrau uV",
                                              "correlação", "erro RMS uV", "erro pico %", "atraso ms", "saturou"))
    log("-" * 100)
    for c in CADEIAS:
        R = res[c]
        med = lambda k: float(np.nanmedian([r[k] for r in R]))
        log("%-30s %10.2f %10.3f %11.4f %12.1f %12.1f %9.0f %9s"
            % (c, med("ruido_uv"), med("degrau_uv"), med("correlacao"), med("erro_rms_uv"),
               med("erro_pico_pct"), med("atraso_ms"), "%d/%d" % (sum(r["saturou"] for r in R), len(R))))
    log("")
    log("valores: mediana dos sinais. Todas as leituras e o sinal verdadeiro passam pelo")
    log("mesmo passa-baixas de 1 Hz (o da referência); atraso compensado; ruído = o que a")
    log("cadeia acrescenta antes do estímulo (a flutuação da própria planta não conta).")
    log("")
    log("por espécie (correlação mediana)")
    for e in sorted({r["especie"] for r in res[CADEIAS[0]]}):
        log("  %-24s " % e + "  ".join("%s %.3f" % (c.split()[0], float(np.median(
            [r["correlacao"] for r in res[c] if r["especie"] == e]))) for c in CADEIAS))
    txt = "\n".join(linhas)
    print(txt)
    nome = "17_cadeias_em_paralelo" + ("" if a.faixa_6008 == 1.0 else "_faixa%g" % a.faixa_6008) + a.sufixo
    open(os.path.join(OUT, nome + ".txt"), "w", encoding="utf-8").write(txt + "\n")
    np.savez_compressed(os.path.join(OUT, nome + ".npz"),
                        **{c.split()[0]: np.array([[r["ruido_uv"], r["degrau_uv"], r["correlacao"],
                                                    r["erro_rms_uv"], r["erro_pico_pct"]]
                                                   for r in res[c]]) for c in CADEIAS})
    # figura: um exemplo, sem título nem notas, fontes grandes
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.rcParams.update({"font.size": 18})
        esp, est, v, sa = exemplo
        fig, ax = plt.subplots(4, 1, figsize=(11, 11), sharex=True)
        t = np.arange(len(v)) / FS - 5.0
        ax[0].plot(t, v * 1e3, "k", lw=2); ax[0].set_ylabel("planta\n(mV)")
        cores = ["#c0392b", "#1f5fa8", "#2e8b57"]
        rot = ["EI-1040\n(mV)", "proposta\n(mV)", "SpikerBox\n(mV)"]
        for i, c in enumerate(CADEIAS):
            y, fs = sa[c]
            ty = np.arange(len(y)) / fs - 5.0
            ax[i + 1].plot(ty, (y - np.mean(y[(ty > -3) & (ty < -0.5)])) * 1e3, color=cores[i], lw=2)
            ax[i + 1].set_ylabel(rot[i])
        ax[-1].set_xlabel("tempo após o estímulo (s)")
        for x in ax:
            x.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(os.path.join(OUT, nome + "_exemplo.png"), dpi=130)
        # versão para slide: 2 x 2, fontes maiores
        plt.rcParams.update({"font.size": 22})
        fig, ax = plt.subplots(2, 2, figsize=(14, 7.5), sharex=True)
        ax = ax.ravel()
        ax[0].plot(t, v * 1e3, "k", lw=2.5); ax[0].set_ylabel("planta (mV)")
        for i, c in enumerate(CADEIAS):
            y, fs = sa[c]
            ty = np.arange(len(y)) / fs - 5.0
            ax[i + 1].plot(ty, (y - np.mean(y[(ty > -3) & (ty < -0.5)])) * 1e3, color=cores[i], lw=2.5)
            ax[i + 1].set_ylabel(rot[i].split(chr(10))[0] + " (mV)")
        for x in ax[2:]:
            x.set_xlabel("tempo (s)")
        for x in ax:
            x.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(os.path.join(OUT, nome + "_exemplo_slide.png"), dpi=130)
    except ImportError:
        pass


if __name__ == "__main__":
    main()
