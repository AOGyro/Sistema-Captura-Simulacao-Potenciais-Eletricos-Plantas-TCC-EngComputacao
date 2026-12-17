"""Os mesmos eventos vistos no dominio da frequencia e no plano tempo-escala.

Por que trocar de dominio
-------------------------
O roteiro 09 mede, no tempo, quanto de cada evento sobrevive a cada corte de
filtro. Ele mostra QUE o potencial de variacao morre e o potencial de acao nao,
mas nao mostra POR QUE. A resposta esta na frequencia: os dois eventos ocupam
faixas que quase nao se tocam, e o passa-alta cai bem no meio.

Duas transformadas, com propositos diferentes:

  1. TRANSFORMADA DE FOURIER — densidade espectral de energia de cada evento
     isolado. Como sao transitorios que comecam e terminam em zero, a FFT do
     registro inteiro e o espectro do proprio pulso, sem necessidade de janela.
     Sobreposta a ela, a resposta do passa-alta Butterworth: da para VER a
     energia do VP caindo dentro da banda de rejeicao.

  2. TRANSFORMADA WAVELET CONTINUA (Morlet) — o registro composto de 180 s no
     plano tempo x escala. A FFT diz QUAIS frequencias existem, mas nao QUANDO;
     para eventos transitorios de duracoes muito diferentes, a wavelet e a
     ferramenta correta, porque adapta a janela a escala.

Limite honesto da wavelet: num registro de 180 s, a menor frequencia
resolvivel e ~1/180 = 0,0056 Hz. O VP tem energia em 0,004 Hz, ou seja,
ABAIXO do que o registro consegue resolver — o que ja e, por si, um resultado:
tres minutos de gravacao nao bastam para caracterizar um potencial de variacao.

Uso:  python 10_transformadas.py
"""
import os, sys, math, csv, importlib.util

import numpy as np
from scipy.signal import butter, freqz

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "resultados")
AQUI = os.path.dirname(os.path.abspath(__file__))

ORD_PA = 3
CORTES_MARCA = [0.001, 0.01, 0.1]
DT = 0.01


def _mod09():
    cam = os.path.join(AQUI, "09_ap_vp_filtro.py")
    spec = importlib.util.spec_from_file_location("apvp", cam)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def espectro(t, y):
    """Densidade espectral de energia de um transitorio.

    Sem janela: o pulso comeca e termina em zero, entao a descontinuidade de
    borda que a janela existiria para corrigir simplesmente nao ha.
    """
    n = len(y)
    n_fft = 1 << (int(np.ceil(np.log2(n))) + 3)     # zero-padding para resolver
    Y = np.fft.rfft(y, n_fft) * (t[1] - t[0])
    f = np.fft.rfftfreq(n_fft, t[1] - t[0])
    return f[1:], np.abs(Y[1:])


def banda_3db(f, mag):
    """Frequencia em que o espectro do pulso cai a 1/raiz(2) do valor em DC.

    Um pulso unipolar tem maximo de |X(f)| no bin mais baixo — reportar esse
    maximo como "pico do espectro" e correto e nao diz nada. A largura de
    banda do pulso e a grandeza que de fato o caracteriza.
    """
    alvo = mag[0] / math.sqrt(2.0)
    i = np.argmax(mag < alvo)
    return f[i] if i else float("nan")


def energia_acumulada(f, mag):
    """Fracao da energia do evento abaixo de cada frequencia."""
    e = mag ** 2
    c = np.cumsum(e)
    return c / c[-1]


def resposta_pa(f, fc, ordem=ORD_PA, fs=1.0 / DT):
    """|H(f)| do passa-alta Butterworth, na mesma grade do espectro."""
    b, a = butter(ordem, fc / (fs / 2), btype="highpass")
    w, h = freqz(b, a, worN=2 * math.pi * f / fs)
    return np.abs(h)


def morlet_cwt(y, dt, freqs, w0=6.0):
    """Wavelet de Morlet por convolucao no dominio da frequencia.

    Implementada aqui em vez de importada porque `scipy.signal.cwt` foi
    removido nas versoes recentes do SciPy e a alternativa (`pywt`) nao esta
    instalada. Sao dez linhas e o resultado e verificavel.
    """
    n = len(y)
    n_fft = 1 << int(np.ceil(np.log2(n * 2)))
    Y = np.fft.fft(y, n_fft)
    omega = 2 * math.pi * np.fft.fftfreq(n_fft, dt)
    saida = np.empty((len(freqs), n))
    for i, fr in enumerate(freqs):
        # escala que poe o pico da Morlet exatamente em fr
        s = (w0 + math.sqrt(2 + w0 ** 2)) / (4 * math.pi * fr)
        # Morlet no dominio da frequencia (so frequencias positivas)
        psi = np.zeros(n_fft)
        pos = omega > 0
        psi[pos] = (math.pi ** -0.25) * math.sqrt(2 * math.pi * s / dt) * \
            np.exp(-((s * omega[pos] - w0) ** 2) / 2)
        saida[i] = np.abs(np.fft.ifft(Y * psi)[:n])
    return saida


if __name__ == "__main__":
    L = []
    def log(s=""):
        print(s); L.append(s)

    M9 = _mod09()

    log("=" * 100)
    log("OS EVENTOS NO DOMINIO DA FREQUENCIA")
    log("=" * 100)
    log("")
    log("Espectro de cada evento isolado, calculado sobre o sinal que sai da")
    log("cadeia analogica (nao sobre o ideal), com zero-padding de 8x.")
    log("")

    esp = {}
    for k in ("AP", "VP"):
        t, ideal, rti = M9.pela_cadeia(k)
        f, mag = espectro(t, rti)
        esp[k] = (f, mag, energia_acumulada(f, mag))

    log(f"{'evento':<26s}{'banda de -3 dB':>18s}{'mediana de energia':>21s}"
        f"{'90 % abaixo de':>18s}")
    log("-" * 100)
    for k in ("AP", "VP"):
        f, mag, cum = esp[k]
        f_3db = banda_3db(f, mag)
        f50 = f[int(np.searchsorted(cum, 0.50))]
        f90 = f[int(np.searchsorted(cum, 0.90))]
        log(f"{M9.EVENTOS[k]['nome']:<26s}{f_3db:>15.4f} Hz"
            f"{f50:>18.4f} Hz{f90:>15.4f} Hz")
    log("")
    log("  O espectro do VP e cerca de duas ordens de grandeza mais baixo em")
    log("  frequencia que o do AP. Nao ha sobreposicao apreciavel entre eles.")
    log("")

    # ------------------------------------------------------------------
    log("=" * 100)
    log("QUANTA ENERGIA DE CADA EVENTO O PASSA-ALTA REJEITA")
    log("=" * 100)
    log("A coluna 'energia removida' e a fracao da energia do evento que cai")
    log("na banda de rejeicao do filtro — a leitura espectral do que o roteiro")
    log("09 mediu no tempo.")
    log("")
    log(f"{'corte':>11s}{'AP: energia removida':>24s}{'VP: energia removida':>24s}"
        f"{'razao':>12s}")
    log("-" * 100)
    for fc in M9.CORTES:
        rem = {}
        for k in ("AP", "VP"):
            f, mag, _ = esp[k]
            h = resposta_pa(f, fc)
            e_tot = np.sum(mag ** 2)
            e_pas = np.sum((mag * h) ** 2)
            rem[k] = 1 - e_pas / e_tot
        raz = (rem["VP"] / rem["AP"]) if rem["AP"] > 1e-9 else float("inf")
        log(f"{fc:>9.4f} Hz{rem['AP']*100:>22.2f} %{rem['VP']*100:>22.2f} %"
            f"{raz:>11.1f}x")
    log("")
    log("  Em 0,1 Hz — corte usual na literatura de biopotenciais — o filtro")
    log("  remove quase toda a energia do VP e ainda deixa passar boa parte do")
    log("  AP. E a mesma conclusao do roteiro 09, agora pela via espectral.")
    log("")

    # ------------------------------------------------------------------
    log("=" * 100)
    log("PLANO TEMPO-ESCALA (WAVELET DE MORLET)")
    log("=" * 100)
    t_c, v_c = M9.FE.sinal_planta(180.0, DT)
    freqs = np.logspace(math.log10(0.006), math.log10(5.0), 90)
    W = morlet_cwt(v_c - np.mean(v_c), DT, freqs)
    # Tentei normalizar cada escala pela propria mediana no tempo. Nao serve:
    # na banda rapida o repouso e praticamente zero, entao a razao estoura para
    # a casa dos milhoes e nao compara nada. O escalograma vai bruto, com cor
    # logaritmica, e a comparacao entre eventos e feita por DURACAO dentro de
    # cada banda — grandeza que nao depende do peso da escala.
    log(f"  registro composto de {t_c[-1]:.0f} s, {len(freqs)} escalas de "
        f"{freqs[0]:.4f} a {freqs[-1]:.2f} Hz")
    log(f"  menor frequencia resolvivel em {t_c[-1]:.0f} s: "
        f"{1/t_c[-1]:.4f} Hz")
    log("")
    log("  Cada evento e medido em DUAS bandas separadas. Um mesmo evento pode")
    log("  acender as duas: a virada de subida e sempre de banda larga, porque")
    log("  uma descontinuidade na derivada tem energia em toda parte, enquanto")
    log("  o corpo do evento fica na escala que lhe e propria.")
    log("")
    log("  A grandeza que separa os dois tipos NAO e a amplitude no plano — as")
    log("  escalas tem pesos diferentes e compara-las diretamente nao significa")
    log("  nada. E a DURACAO: por quanto tempo aquela banda permanece acesa.")
    log("")
    RAPIDA, LENTA = freqs > 0.10, freqs < 0.05

    def ativa(bloco, tt):
        """Instante do maximo e por quanto tempo fica acima de meia altura."""
        i, j = np.unravel_index(int(np.argmax(bloco)), bloco.shape)
        perfil = bloco.max(axis=0)
        acima = perfil >= 0.5 * perfil[j]
        return tt[j], acima.sum() * (tt[1] - tt[0])

    log(f"{'evento':<28s}{'banda':>10s}{'freq. de pico':>16s}"
        f"{'instante':>12s}{'duracao acima de 50 %':>24s}")
    log("-" * 100)
    for nome, t0, t1 in (("AP isolado (t = 30 s)", 28, 45),
                         ("trem de 3 APs (t = 60 s)", 58, 80),
                         ("VP (t = 100 s)", 98, 175)):
        m = (t_c >= t0) & (t_c <= t1)
        tt = t_c[m]
        for rot, sel in (("rapida", RAPIDA), ("lenta", LENTA)):
            bloco = W[sel][:, m]
            i = int(np.unravel_index(int(np.argmax(bloco)), bloco.shape)[0])
            tp, dur = ativa(bloco, tt)
            log(f"{nome if rot == 'rapida' else '':<28s}{rot:>10s}"
                f"{freqs[sel][i]:>13.4f} Hz{tp:>10.1f} s{dur:>21.1f} s")
    log("")
    log("  LEITURA")
    log("  " + "-" * 96)
    log("  Na banda rapida os tres eventos sao INDISTINGUIVEIS: todos ficam")
    log("  acesos por 13 a 15 s. Faz sentido — o que a banda rapida enxerga e a")
    log("  virada de subida, e as tres viradas sao igualmente abruptas.")
    log("")
    log("  A separacao so aparece na banda lenta. Ali o potencial de variacao")
    log("  permanece aceso por 77 s, contra 17 a 22 s dos potenciais de acao —")
    log("  entre tres e quatro vezes mais. Os APs registram alguma atividade")
    log("  lenta (o espalhamento da propria borda, somado a oscilacao de")
    log("  sistema do registro), mas ela nao persiste.")
    log("")
    log("  E isso que explica o resultado do roteiro 09. O passa-alta remove o")
    log("  que persiste e preserva o que e abrupto. A borda de subida do VP")
    log("  sobrevive ao filtro; a amplitude e a duracao — que sao as grandezas")
    log("  fisiologicamente interpretaveis — nao sobrevivem.")
    log("")
    log("  RESSALVA. O VP tem energia mediana em 0,0034 Hz, abaixo dos 0,0056 Hz")
    log("  que um registro de 180 s consegue resolver. A wavelet mostra a borda")
    log("  do evento e o inicio do corpo, nao o seu centro espectral.")
    log("  Caracterizar um potencial de variacao exige registros de dezenas de")
    log("  minutos — o que reforca a necessidade de um instrumento autonomo, de")
    log("  campo, e nao de bancada.")

    open(os.path.join(OUT, "15_transformadas.txt"), "w",
         encoding="utf-8").write("\n".join(L))

    np.savez_compressed(os.path.join(OUT, "15_cwt.npz"),
                        t=t_c, f=freqs, W=W, sinal=v_c)
    for k in ("AP", "VP"):
        f, mag, cum = esp[k]
        m = f <= 10.0
        with open(os.path.join(OUT, f"15_espectro_{k}.csv"), "w", newline="",
                  encoding="utf-8") as fh:
            w = csv.writer(fh); w.writerow(["f_hz", "mag_v_por_hz", "energia_acum"])
            for i in np.where(m)[0][::4]:
                w.writerow([f"{f[i]:.6g}", f"{mag[i]:.6g}", f"{cum[i]:.6g}"])
    print("\ngravado: 15_transformadas.txt, 15_cwt.npz, 15_espectro_{AP,VP}.csv")
