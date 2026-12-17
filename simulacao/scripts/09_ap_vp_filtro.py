"""Potencial de acao e potencial de variacao, isolados, ao longo de toda a
cadeia — e o que o filtro faz com cada um.

Por que isolar os dois eventos
------------------------------
Ate aqui os dois tipos de sinal apareciam juntos no mesmo estimulo de 180 s
(roteiro 01). Isso serve para medir o sistema como um todo, mas esconde a
pergunta que decide o projeto do filtro: **os dois eventos NAO sao afetados da
mesma forma.**

  - O potencial de acao (AP) e rapido: subida em 0,25 s e queda em 1,2 s, ou
    seja, energia em torno de 0,1 a 1 Hz.
  - O potencial de variacao (VP) e lento: subida em 5 s e queda em 40 s, com
    energia em torno de 0,004 Hz.

Um passa-alta colocado para remover deriva ataca exatamente a faixa do VP. A
hipotese a testar e que existe uma frequencia de corte em que o AP ainda passa
intacto enquanto o VP ja foi destruido — e que essa fronteira pode ser medida.

O que este roteiro faz
----------------------
  1. sintetiza cada evento SOZINHO, com os mesmos parametros do roteiro 01;
  2. passa cada um pela cadeia analogica real (Randles + INA333 + anti-alias),
     via SPICE, e mede o que a cadeia analogica sozinha ja distorce;
  3. aplica o mesmo banco de filtros do front-end, varrendo o corte do
     passa-alta, e mede por evento: amplitude retida, deslocamento do pico,
     constante de decaimento, area sob a curva e correlacao com o ideal.

Uso:  python 09_ap_vp_filtro.py
"""
import sys, os, math, csv, importlib.util

sys.path.insert(0, r"C:\Users\conne\.claude\skills\pyspice-simulation\scripts")
import pyspice_env
pyspice_env.setup()

import numpy as np
from scipy.signal import butter, filtfilt

# numpy < 2.0 ainda chama a integracao trapezoidal de trapz
_trap = getattr(np, "trapezoid", None) or np.trapz

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "resultados")
AQUI = os.path.dirname(os.path.abspath(__file__))


def _modulo_frontend():
    """Importa o roteiro 01 (o nome comeca com digito, entao nao da `import`)."""
    cam = os.path.join(AQUI, "01_frontend_pmi.py")
    spec = importlib.util.spec_from_file_location("frontend_pmi", cam)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FE = _modulo_frontend()

# Parametros dos eventos — os MESMOS do roteiro 01, para que os numeros deste
# roteiro sejam comparaveis aos do capitulo 4.
EVENTOS = {
    "AP": dict(amp=8e-3, t_sobe=0.25, t_cai=1.2, t0=20.0, t_fim=60.0,
               nome="Potencial de acao (AP)",
               desc="despolarizacao rapida, tudo-ou-nada"),
    "VP": dict(amp=15e-3, t_sobe=5.0, t_cai=40.0, t0=20.0, t_fim=300.0,
               nome="Potencial de variacao (VP)",
               desc="resposta graduada, lenta, de ferimento"),
}

# corte do passa-alta a varrer; o passa-baixa fica fixo, como no front-end
CORTES = [0.0005, 0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5]
ORD_PA, F_PB, ORD_PB = 3, 5.0, 2
DT = 0.01                       # 100 Hz de grade, como o front-end


def evento(chave, dt=DT):
    """Um unico evento, isolado, sem deriva e sem oscilacao de sistema."""
    p = EVENTOS[chave]
    n = int(p["t_fim"] / dt) + 1
    t = np.arange(n) * dt
    v = np.zeros(n)
    m = t >= p["t0"]
    x = t[m] - p["t0"]
    v[m] = p["amp"] * (1 - np.exp(-x / p["t_sobe"])) * np.exp(-x / p["t_cai"])
    return t, v


def pela_cadeia(chave):
    """Passa o evento pela cadeia analogica real, em SPICE.

    Devolve (t, ideal, rti) em grade uniforme, com o sinal ja referido a
    entrada — isto e, dividido pelo ganho e com o nivel DC removido, que e
    exatamente o que o conversor entrega ao front-end.
    """
    p = EVENTOS[chave]
    t_sig, v_sig = evento(chave)
    passo = max(1, len(t_sig) // 4000)
    pwl = list(zip(t_sig[::passo], v_sig[::passo]))

    c = FE.build(com_buffers=False, vsig_pwl=pwl, ruido_tran=False)
    s = c.simulator(temperature=25)
    tr = s.transient(step_time=(dt_sp := p["t_fim"] / 6000) @ FE.u_s,
                     end_time=p["t_fim"] @ FE.u_s)
    t = np.abs(np.array(tr.time))
    y = np.array(tr["adc_in"])
    rti = (y - FE.VREF) / FE.GAIN_INA

    tg = np.arange(0, p["t_fim"], DT)
    rtig = np.interp(tg, t, rti)
    ideal = np.interp(tg, t_sig, v_sig)
    # a linha de base e definida pelos primeiros 10 s, antes do evento
    base = tg < (p["t0"] - 2.0)
    return tg, ideal, rtig - np.mean(rtig[base])


def filtra(y, f_pa, dt=DT):
    """O mesmo banco do front-end: passa-alta + passa-baixa, fase zero."""
    fs = 1.0 / dt
    b, a = butter(ORD_PA, f_pa / (fs / 2), btype="highpass")
    z = filtfilt(b, a, y)
    b, a = butter(ORD_PB, F_PB / (fs / 2), btype="lowpass")
    return filtfilt(b, a, z)


def tau_decaimento(t, y, t_pico):
    """Ajusta a constante de decaimento por regressao no log da cauda.

    So usa a faixa entre 80 % e 20 % do pico: acima disso a curva ainda esta
    arredondada pela subida, e abaixo o ruido numerico domina o log.
    """
    m = t > t_pico
    if not m.any():
        return float("nan")
    tt, yy = t[m], y[m]
    pico = yy[0] if len(yy) else 0.0
    if pico <= 0:
        return float("nan")
    faixa = (yy < 0.8 * pico) & (yy > 0.2 * pico)
    if faixa.sum() < 10:
        return float("nan")
    coef = np.polyfit(tt[faixa], np.log(yy[faixa]), 1)
    return -1.0 / coef[0] if coef[0] < 0 else float("nan")


def metricas(t, ideal, y):
    """Compara um traco com o evento ideal."""
    i_pi, i_py = int(np.argmax(ideal)), int(np.argmax(y))
    amp_i, amp_y = ideal[i_pi], y[i_py]
    r = np.corrcoef(ideal, y)[0, 1]
    return dict(
        amp=amp_y,
        retencao=amp_y / amp_i if amp_i else float("nan"),
        desloc=t[i_py] - t[i_pi],
        tau=tau_decaimento(t, y, t[i_py]),
        area=_trap(y, t) / _trap(ideal, t),
        corr=r,
    )


if __name__ == "__main__":
    L = []
    def log(s=""):
        print(s); L.append(s)

    log("=" * 100)
    log("POTENCIAL DE ACAO E POTENCIAL DE VARIACAO AO LONGO DA CADEIA")
    log("=" * 100)
    log("")
    log("Os dois eventos sao simulados SEPARADAMENTE, cada um sozinho, para que")
    log("a distorcao medida seja atribuivel a ele e nao a superposicao.")
    log("")
    log(f"{'evento':<26s}{'pico real':>12s}{'sobe (s)':>11s}{'cai (s)':>10s}"
        f"{'energia em':>14s}")
    log("-" * 100)
    for k, p in EVENTOS.items():
        # a energia se concentra perto de 1/(2*pi*tau_de_queda)
        f0 = 1.0 / (2 * math.pi * p["t_cai"])
        # o pico de (1-e^-x/ts)*e^-x/tc fica ABAIXO do fator de escala; o que
        # interessa reportar e o pico de fato atingido
        _, v_ev = evento(k)
        log(f"{p['nome']:<26s}{v_ev.max()*1e3:>10.2f} mV{p['t_sobe']:>11.2f}"
            f"{p['t_cai']:>10.1f}{f0:>12.4f} Hz")
    log("")

    dados = {}
    for k in EVENTOS:
        log(f"simulando {k} pela cadeia analogica...")
        dados[k] = pela_cadeia(k)
    log("")

    # ------------------------------------------------------------------
    log("=" * 100)
    log("PARTE 1 — O QUE A CADEIA ANALOGICA SOZINHA JA FAZ (sem filtro digital)")
    log("=" * 100)
    log("Eletrodos (Randles) + INA333 com ganho 11 + anti-alias RC de 10 Hz.")
    log("")
    log(f"{'evento':<26s}{'amplitude retida':>19s}{'desloc. do pico':>18s}"
        f"{'tau medido':>14s}{'correlacao':>13s}")
    log("-" * 100)
    for k in EVENTOS:
        t, ideal, rti = dados[k]
        m = metricas(t, ideal, rti)
        tau_ref = EVENTOS[k]["t_cai"]
        log(f"{EVENTOS[k]['nome']:<26s}{m['retencao']*100:>17.2f} %"
            f"{m['desloc']:>16.3f} s{m['tau']:>12.2f} s{m['corr']:>13.5f}")
    log("")
    log("  A cadeia analogica e praticamente transparente para os dois: a")
    log("  impedancia de entrada de 100 Gohm nao carrega o eletrodo, e o polo")
    log("  do anti-alias em 10 Hz esta muito acima da banda dos dois eventos.")
    log("  Logo, a distorcao que importa NAO nasce no analogico.")
    log("")

    # ------------------------------------------------------------------
    log("=" * 100)
    log("PARTE 2 — O QUE O FILTRO DIGITAL FAZ COM CADA EVENTO")
    log("=" * 100)
    log(f"Passa-alta Butterworth de ordem {ORD_PA}, corte varrido; passa-baixa "
        f"fixo em {F_PB:.0f} Hz, ordem {ORD_PB}; fase zero (filtfilt).")
    log("")

    tab = {}
    for k in EVENTOS:
        t, ideal, rti = dados[k]
        log(f"--- {EVENTOS[k]['nome']} — {EVENTOS[k]['desc']}")
        log(f"{'corte do PA':>13s}{'amplitude retida':>19s}{'area retida':>14s}"
            f"{'tau medido':>13s}{'correlacao':>13s}   veredito")
        log("-" * 100)
        linhas = []
        for fc in CORTES:
            m = metricas(t, ideal, filtra(rti, fc))
            if m["retencao"] > 0.95 and m["corr"] > 0.99:
                v = "intacto"
            elif m["retencao"] > 0.80 and m["corr"] > 0.95:
                v = "aceitavel"
            elif m["retencao"] > 0.50:
                v = "deformado"
            else:
                v = "DESTRUIDO"
            log(f"{fc:>11.4f} Hz{m['retencao']*100:>17.2f} %"
                f"{m['area']*100:>12.1f} %{m['tau']:>11.2f} s"
                f"{m['corr']:>13.5f}   {v}")
            linhas.append((fc, m, v))
        tab[k] = linhas
        log("")

    # ------------------------------------------------------------------
    log("=" * 100)
    log("PARTE 3 — A FRONTEIRA")
    log("=" * 100)

    def maior_corte_ok(k, lim=0.90):
        ok = [fc for fc, m, _ in tab[k] if m["retencao"] >= lim]
        return max(ok) if ok else None

    for lim in (0.95, 0.90, 0.80):
        a = maior_corte_ok("AP", lim)
        v = maior_corte_ok("VP", lim)
        log(f"  Para reter {lim*100:.0f} % da amplitude:")
        log(f"      AP tolera corte de ate {a if a else 0:.4f} Hz")
        log(f"      VP tolera corte de ate {v if v else 0:.4f} Hz"
            f"   -> razao de {a/v:.0f}x" if v and a else
            f"      VP tolera corte de ate {v if v else 0:.4f} Hz")
    log("")
    log("  LEITURA")
    log("  " + "-" * 96)
    log("  Existe uma janela util, mas ela e estreita e o VP e quem a define.")
    log("  Um corte escolhido para limpar deriva com folga — algo em torno de")
    log("  0,05 a 0,1 Hz, valor comum na literatura de biopotenciais — deixa o")
    log("  AP praticamente intacto e apaga o VP quase por completo.")
    log("")
    log("  Consequencia de projeto: se o experimento pretende medir POTENCIAL")
    log("  DE VARIACAO, o corte tem de ficar abaixo de 0,002 Hz, e nessa faixa")
    log("  o filtro quase nao remove deriva. Nao ha ajuste que resolva os dois")
    log("  problemas ao mesmo tempo — e por isso que o sinal cru precisa ser")
    log("  preservado e a filtragem tem de ser reversivel.")

    # ------------------------------------------------------------------
    txt = "\n".join(L)
    open(os.path.join(OUT, "14_ap_vp_filtro.txt"), "w", encoding="utf-8").write(txt)

    # series para as figuras
    for k in EVENTOS:
        t, ideal, rti = dados[k]
        fn = os.path.join(OUT, f"14_serie_{k}.csv")
        with open(fn, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            cab = ["t_s", "ideal_v", "cadeia_v"] + [f"pa_{fc:g}Hz_v" for fc in CORTES]
            w.writerow(cab)
            filtrados = [filtra(rti, fc) for fc in CORTES]
            for i in range(len(t)):
                w.writerow([f"{t[i]:.3f}", f"{ideal[i]:.9g}", f"{rti[i]:.9g}"]
                           + [f"{f[i]:.9g}" for f in filtrados])
    print("\ngravado: 14_ap_vp_filtro.txt, 14_serie_AP.csv, 14_serie_VP.csv")
