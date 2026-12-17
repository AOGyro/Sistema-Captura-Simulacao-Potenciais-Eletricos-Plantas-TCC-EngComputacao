# -*- coding: utf-8 -*-
"""
bench_qualidade.py — mede a QUALIDADE de cada cadeia de filtros do firmware.

O QUE FAZ
  1. Monta sete cenários de sinal na entrada do amplificador (referidos à planta):
       repouso, AP, VP, rede isolada, rede com USB ligado, impulsos, e o
       transiente "ruidoso" da thread de simulação (04_tran_ruidoso.csv).
     Os eventos AP e VP são os MESMOS da thread de simulação
     (03_Simulacao/resultados/14_serie_AP.csv e 14_serie_VP.csv, coluna ideal_v).
  2. Passa cada cenário pelo modelo do ADS122C04 (modelo_adc.py): o que sai são
     os códigos que o ESP32 recebe pelo I²C, 20 por segundo.
  3. Aplica as cadeias candidatas (filtros_ref.py, igual ao C do firmware) e
     mede: ruído em repouso, amplitude e atraso do pico, erro contra o ideal,
     resíduo de 60 Hz e erro com impulsos.
  4. Repete com os dados REAIS de fev/2026 (Desktop/Tcc/data/raw_data.txt).
  5. Grava tudo em ../resultados/ (relatório .txt, tabela .csv e figuras .png).

Uso:  python bench_qualidade.py
"""

import sys
import os
import csv
import numpy as np
from scipy import signal
import matplotlib
matplotlib.use("Agg")                                  # gera PNG sem abrir janela
import matplotlib.pyplot as plt

import modelo_adc as adc
from filtros_ref import Cadeia

sys.stdout.reconfigure(encoding="utf-8")

AQUI = os.path.dirname(os.path.abspath(__file__))
TCC = os.path.abspath(os.path.join(AQUI, "..", ".."))
SIM = os.path.join(TCC, "03_Simulacao", "resultados")  # sinais da thread de simulação (só leitura)
SAIDA = os.path.join(AQUI, "..", "resultados")
REAIS = r"C:\Users\conne\Desktop\Tcc\data\raw_data.txt"
os.makedirs(SAIDA, exist_ok=True)

FS = adc.FS_SIM
FS_ADC = adc.FS_NOMINAL
OFFSET_ELETRODO = 10e-3        # V   offset diferencial típico do eletrodo [monografia 3.4.2]
RHO_ELETRODO = 227e-9          # V/√Hz  dá 717 nVrms em 1 mHz–10 Hz, o piso da monografia [CALC: 717/√10]
RHO_INA = 50e-9                # V/√Hz  INA333 [DS SBOS445C]
REDE_ISOLADA = 69.7e-6         # V pico RTI, ilha isolada, 220 V [MUDANCA_127V_PARA_220V.md]
REDE_USB = 2541e-6             # V pico RTI, carregador/USB ligado sem isolação [idem]


# ---------------------------------------------------------------------------
# 1. Cenários
# ---------------------------------------------------------------------------
def le_evento(nome):
    """Lê a coluna ideal_v de 14_serie_<nome>.csv e reamostra para FS."""
    d = np.genfromtxt(os.path.join(SIM, f"14_serie_{nome}.csv"), delimiter=",", names=True)
    t_novo = np.arange(0, d["t_s"][-1], 1 / FS)
    return t_novo, np.interp(t_novo, d["t_s"], d["ideal_v"])


def ruido_branco(n, rho, rng):
    """Ruído branco com densidade rho (V/√Hz) amostrado a FS: σ = rho·√(FS/2)."""
    return rng.normal(0.0, rho * np.sqrt(FS / 2), n)


def rede(t, amplitude, f=60.0):
    """60 Hz com 3º harmônico de 20 % e 5º de 10 % (forma típica da rede) [HIP]."""
    return amplitude * (np.sin(2 * np.pi * f * t) + 0.2 * np.sin(2 * np.pi * 3 * f * t + 0.4)
                        + 0.1 * np.sin(2 * np.pi * 5 * f * t + 1.1))


def cenarios():
    rng = np.random.default_rng(7)
    c = {}
    t_ap, ap = le_evento("AP")
    t_vp, vp = le_evento("VP")
    n = len(t_vp)
    ruido = ruido_branco(n, np.hypot(RHO_ELETRODO, RHO_INA), rng)
    c["repouso"] = dict(t=t_vp, ideal=np.zeros(n), v=OFFSET_ELETRODO + ruido)
    c["AP"] = dict(t=t_ap, ideal=ap, v=OFFSET_ELETRODO + ap + ruido[: len(ap)])
    c["VP"] = dict(t=t_vp, ideal=vp, v=OFFSET_ELETRODO + vp + ruido)
    c["rede_isolada"] = dict(t=t_ap, ideal=np.zeros(len(t_ap)),
                             v=OFFSET_ELETRODO + rede(t_ap, REDE_ISOLADA), sem_ruido=True)
    c["rede_USB"] = dict(t=t_ap, ideal=np.zeros(len(t_ap)),
                         v=OFFSET_ELETRODO + rede(t_ap, REDE_USB), sem_ruido=True)
    # Impulsos: 20 pulsos de 2 ms e 2 mV sobre o AP (toque, descarga, faísca de relé) [HIP]
    imp = np.zeros(len(t_ap))
    inicios = rng.choice(np.arange(int(2 * FS), len(t_ap) - int(2 * FS)), 20, replace=False)
    for k in inicios:
        imp[k: k + int(0.002 * FS)] = 2e-3 * rng.choice([-1, 1])
    c["impulsos"] = dict(t=t_ap, ideal=ap, v=OFFSET_ELETRODO + ap + ruido[: len(ap)] + imp,
                         t_imp=np.sort(inicios) / FS)
    # Transiente "ruidoso" da thread de simulação (200 Hz): já tem offset, ruído e rede
    d = np.genfromtxt(os.path.join(SIM, "04_tran_ruidoso.csv"), delimiter=",", names=True)
    t_r = np.arange(0, d["t_s"][-1], 1 / FS)
    c["ruidoso_sim"] = dict(t=t_r, ideal=np.interp(t_r, d["t_s"], d["v_planta_ideal_v"]),
                            v=np.interp(t_r, d["t_s"], d["v_rti_v"]))
    return c


def converte_cenario(cen, erro_relogio=0.0, semente=1):
    """Passa pelo modelo do ADC e devolve (t, códigos, ideal nos mesmos instantes)."""
    t, cod = adc.converte(cen["v"], erro_relogio=erro_relogio,
                          com_ruido=not cen.get("sem_ruido", False), semente=semente)
    ideal = np.interp(t - adc.ATRASO_ADC, cen["t"], cen["ideal"])   # o ADC atrasa meia janela (26,6 ms)
    return t, cod, ideal, cen


# ---------------------------------------------------------------------------
# 2. Cadeias candidatas
# ---------------------------------------------------------------------------
CADEIAS = {
    "C0 só o ADC":                     dict(impulso=None, fc_pb=0, fc_pa=0, decima=1),
    "C1 Hampel 5":                     dict(impulso="hampel5", fc_pb=0, fc_pa=0, decima=1),
    "C2 Hampel 7":                     dict(impulso="hampel7", fc_pb=0, fc_pa=0, decima=1),
    "C3 mediana 3":                    dict(impulso="mediana3", fc_pb=0, fc_pa=0, decima=1),
    "C4 PB 5 Hz":                      dict(impulso=None, fc_pb=5, fc_pa=0, decima=1),
    "C5 PB 3 Hz":                      dict(impulso=None, fc_pb=3, fc_pa=0, decima=1),
    "C6 PB 2 Hz":                      dict(impulso=None, fc_pb=2, fc_pa=0, decima=1),
    "C7 PB 1 Hz":                      dict(impulso=None, fc_pb=1, fc_pa=0, decima=1),
    "C8 Hampel 5 + PB 2 Hz":           dict(impulso="hampel5", fc_pb=2, fc_pa=0, decima=1),
    "C9 Hampel 7 + PB 2 Hz":           dict(impulso="hampel7", fc_pb=2, fc_pa=0, decima=1),
    "C10 Hampel 7 + PB 2 Hz + dec 4":  dict(impulso="hampel7", fc_pb=2, fc_pa=0, decima=4),
    "C11 C9 + PA 0,0005 Hz":           dict(impulso="hampel7", fc_pb=2, fc_pa=0.0005, decima=1),
    # outros métodos de suavização, todos ajustados para ~2 Hz a 20 SPS
    "M1 média móvel 4":                dict(impulso=None, fc_pb=2, fc_pa=0, decima=1, suave="mm4"),
    "M2 média móvel 8":                dict(impulso=None, fc_pb=2, fc_pa=0, decima=1, suave="mm8"),
    "M3 média exponencial 2 Hz":       dict(impulso=None, fc_pb=2, fc_pa=0, decima=1, suave="ema"),
    "M4 Butterworth 4ª 2 Hz":          dict(impulso=None, fc_pb=2, fc_pa=0, decima=1, suave="bw4"),
    "M5 FIR 21 coef. 2 Hz":            dict(impulso=None, fc_pb=2, fc_pa=0, decima=1, suave="fir21"),
    "M6 Hampel 5 + média móvel 4":     dict(impulso="hampel5", fc_pb=2, fc_pa=0, decima=1, suave="mm4"),
    "M7 Hampel 5 + média exp. 2 Hz":   dict(impulso="hampel5", fc_pb=2, fc_pa=0, decima=1, suave="ema"),
}


def aplica(nome, cod):
    cad = Cadeia(fs=20.0, **CADEIAS[nome])
    idx, out = cad.processa(cod)
    trocas = cad.h.trocas if hasattr(cad.h, "trocas") else 0
    return np.array(idx), np.array(out, dtype=np.int64), trocas


# ---------------------------------------------------------------------------
# 3. Métricas
# ---------------------------------------------------------------------------
def alinha(t, y, cen, dmax=1.0, passo=0.005):
    """Procura o atraso d (0 a dmax s, de 5 em 5 ms) que melhor alinha a saída y
    com o ideal. Esse d é o atraso do filtro. Devolve (d, ideal atrasado de d)."""
    melhor, d_melhor, ref_melhor = np.inf, 0.0, None
    for d in np.arange(0.0, dmax + 1e-9, passo):
        ref = np.interp(t - adc.ATRASO_ADC - d, cen["t"], cen["ideal"]) * 1e6
        e = y - ref
        e = np.mean((e - e.mean()) ** 2)
        if e < melhor:
            melhor, d_melhor, ref_melhor = e, d, ref
    return d_melhor, ref_melhor


def metricas_evento(t, y_uv, cen, dec):
    """Amplitude retida, atraso, erro RMS e correlação de um evento (AP ou VP).
    O erro é medido DEPOIS de descontar o atraso, para separar 'chegou atrasado'
    de 'chegou deformado'."""
    base_y = np.median(y_uv[: max(3, int(15 * 20 / dec))])     # nível antes do evento (15 s)
    yb = y_uv - base_y
    d, ref = alinha(t, yb, cen)
    amp = yb.max() / (cen["ideal"].max() * 1e6) * 100
    erro = np.sqrt(np.mean((yb - ref) ** 2))
    corr = np.corrcoef(yb, ref)[0, 1]
    return amp, d * 1000, erro, corr


def roda():
    cen = cenarios()
    conv = {nome: converte_cenario(c) for nome, c in cen.items()}   # (t, códigos, ideal, cenário)
    conv["rede_USB_relogio+2%"] = converte_cenario(cen["rede_USB"], erro_relogio=+0.02)
    conv["rede_USB_relogio-2%"] = converte_cenario(cen["rede_USB"], erro_relogio=-0.02)
    lsb_uv = adc.LSB_RTI * 1e6

    linhas = []
    for nome in CADEIAS:
        dec = CADEIAS[nome]["decima"]
        r = dict(cadeia=nome)
        # repouso: ruído depois de 20 s (tempo para o filtro assentar)
        t, cod, _, _ = conv["repouso"]
        idx, y, _ = aplica(nome, cod)
        yy = y[idx >= 20 * 20] * lsb_uv
        yy = yy - np.mean(yy)
        r["ruido_uVrms"] = np.sqrt(np.mean(yy ** 2))
        r["ruido_uVpp"] = yy.max() - yy.min()
        # eventos
        for ev in ("AP", "VP"):
            t, cod, _, c = conv[ev]
            idx, y, _ = aplica(nome, cod)
            amp, atraso, erro, corr = metricas_evento(t[idx], y * lsb_uv, c, dec)
            r[f"{ev}_amp_%"] = amp
            r[f"{ev}_atraso_ms"] = atraso
            r[f"{ev}_erro_uV"] = erro
            r[f"{ev}_corr"] = corr
        # rede: resíduo (sem ruído no cenário), pior caso entre relógio nominal e ±2 %
        for chave, casos in (("rede_isolada_uV", ["rede_isolada"]),
                             ("rede_USB_uV", ["rede_USB", "rede_USB_relogio+2%", "rede_USB_relogio-2%"])):
            pior = 0.0
            for caso in casos:
                t, cod, _, _ = conv[caso]
                idx, y, _ = aplica(nome, cod)
                yy = y[idx >= 20 * 20] * lsb_uv
                pior = max(pior, np.sqrt(np.mean((yy - yy.mean()) ** 2)))
            r[chave] = pior
        # impulsos: erro máximo comparado com o mesmo AP sem impulsos
        t, cod_i, _, _ = conv["impulsos"]
        _, cod_s, _, _ = conv["AP"]
        idx, yi, trocas = aplica(nome, cod_i)
        _, ys, _ = aplica(nome, cod_s)
        erro_imp = np.abs(yi - ys) * lsb_uv
        r["impulso_erro_max_uV"] = erro_imp.max()
        ti = t[idx]
        r["impulsos_que_passam"] = sum(                     # dos 20, quantos ainda deixam > 5 µV de erro
            1 for tk in cen["impulsos"]["t_imp"]
            if erro_imp[(ti > tk) & (ti < tk + 0.6)].max(initial=0) > 5.0)
        r["hampel_trocas"] = trocas
        # cenário ruidoso da thread de simulação: erro RMS contra o ideal
        t, cod, _, c = conv["ruidoso_sim"]
        idx, y, _ = aplica(nome, cod)
        yuv = y * lsb_uv
        d, ref = alinha(t[idx], yuv, c)
        e = yuv - ref
        r["ruidoso_sim_erro_uV"] = np.sqrt(np.mean((e - e.mean()) ** 2))
        linhas.append(r)
        print(f"  {nome:34s} ruído {r['ruido_uVrms']:6.3f} µVrms  AP {r['AP_amp_%']:6.1f} %  "
              f"atraso {r['AP_atraso_ms']:5.0f} ms  impulso {r['impulso_erro_max_uV']:7.1f} µV")
    return linhas, conv


# ---------------------------------------------------------------------------
# 4. Dados reais de fevereiro/2026 (EI-1040 + ADC interno do ESP32, 10 SPS)
# ---------------------------------------------------------------------------
def dados_reais():
    """Lê raw_data.txt e devolve o trecho contínuo mais longo sem zeros e sem saturação."""
    if not os.path.exists(REAIS):
        return None
    vals, ganhos = [], []
    for l in open(REAIS, encoding="utf-8"):
        if "|DATA:" not in l:
            continue
        for s in l.strip().split("|DATA:", 1)[1].split("|"):
            p = s.split(",")
            if len(p) == 4:
                vals.append(int(p[2]))
                ganhos.append(int(p[3]))
    v = np.array(vals)
    g = np.array(ganhos)
    ok = (v > 0) & (v < 4095)
    melhor, ini, i = (0, 0), None, 0
    for i, b in enumerate(np.append(ok, False)):
        if b and ini is None:
            ini = i
        if not b and ini is not None:
            if i - ini > melhor[1] - melhor[0]:
                melhor = (ini, i)
            ini = None
    a, b = melhor
    return dict(total=len(v), zeros=int(np.sum(v == 0)), saturados=int(np.sum(v == 4095)),
                trecho=v[a:b], ganho=g[a:b], ini=a)


def main():
    print("Benchmark de qualidade — filtros do firmware do nó PMI")
    linhas, conv = roda()

    # tabela CSV
    campos = list(linhas[0].keys())
    with open(os.path.join(SAIDA, "qualidade_cadeias.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        for r in linhas:
            w.writerow({k: (f"{v:.4g}" if isinstance(v, float) else v) for k, v in r.items()})

    # relatório em texto
    rel = []
    rel.append("=" * 126)
    rel.append("QUALIDADE DAS CADEIAS DE FILTRO DO FIRMWARE (sinais da thread de simulação → modelo do ADS122C04 → filtros)")
    rel.append("=" * 126)
    rel.append("Valores referidos à planta (RTI). ADC: 20 SPS, PGA 4, LSB = %.3f nV. Offset do eletrodo: 10 mV." % (adc.LSB_RTI * 1e9))
    rel.append("")
    rel.append(f"{'cadeia':34s}{'ruído':>9s}{'ruído':>8s}{'AP':>8s}{'AP':>8s}{'AP':>8s}{'VP':>8s}{'VP':>8s}{'rede':>9s}{'rede':>9s}{'impulso':>9s}{'passam':>8s}{'ruidoso':>9s}")
    rel.append(f"{'':34s}{'µVrms':>9s}{'µVpp':>8s}{'pico %':>8s}{'atraso':>8s}{'erro µV':>8s}{'pico %':>8s}{'erro µV':>8s}{'isol µV':>9s}{'USB µV':>9s}{'máx µV':>9s}{'de 20':>8s}{'erro µV':>9s}")
    rel.append("-" * 126)
    for r in linhas:
        rel.append(f"{r['cadeia']:34s}{r['ruido_uVrms']:9.3f}{r['ruido_uVpp']:8.2f}{r['AP_amp_%']:8.1f}"
                   f"{r['AP_atraso_ms']:6.0f}ms{r['AP_erro_uV']:8.2f}{r['VP_amp_%']:8.1f}{r['VP_erro_uV']:8.2f}"
                   f"{r['rede_isolada_uV']:9.4f}{r['rede_USB_uV']:9.3f}{r['impulso_erro_max_uV']:9.1f}{r['impulsos_que_passam']:8d}{r['ruidoso_sim_erro_uV']:9.1f}")
    rel.append("")
    rel.append("Como ler:")
    rel.append("  ruído     = desvio da saída com a planta parada (só eletrodo + INA333 + ADC). Piso da monografia: 0,717 µVrms.")
    rel.append("  AP pico % = quanto do pico do potencial de ação sobrevive; atraso = quanto a saída chega depois do ideal.")
    rel.append("  rede      = o que sobra de 60 Hz (com 3º e 5º harmônicos) na saída; USB = pior caso com relógio a ±2 %.")
    rel.append("  impulso   = maior erro causado por 20 pulsos de 2 ms e 2 mV (comparado com o mesmo sinal sem pulsos);")
    rel.append("              'passam' = quantos dos 20 pulsos ainda deixam mais de 5 µV de erro na saída.")
    rel.append("  ruidoso   = erro RMS contra o ideal no transiente 04_tran_ruidoso da thread de simulação.")

    # dados reais
    real = dados_reais()
    rel.append("")
    rel.append("-" * 126)
    rel.append("DADOS REAIS (Desktop/Tcc/data/raw_data.txt, 03/02/2026, EI-1040 + ADC interno do ESP32, 10 SPS, 12 bits)")
    if real is None:
        rel.append("  arquivo não encontrado")
    else:
        rel.append(f"  leituras: {real['total']}   zeros (entrada abaixo do ADC): {real['zeros']}   saturadas (4095): {real['saturados']}")
        tr = real["trecho"].astype(np.int64)
        rel.append(f"  maior trecho contínuo válido: {len(tr)} leituras ({len(tr) / 10:.1f} s), a partir da leitura {real['ini']}")
        if len(tr) > 20:
            for nome in ("C0 só o ADC", "C2 Hampel 7", "C9 Hampel 7 + PB 2 Hz"):
                cad = Cadeia(fs=10.0, **CADEIAS[nome])
                _, y = cad.processa(tr)
                y = np.array(y)
                dif = np.abs(np.diff(y))
                troc = cad.h.trocas if hasattr(cad.h, "trocas") else 0
                rel.append(f"    {nome:22s} desvio {np.std(y):7.1f} LSB   maior salto entre amostras {dif.max():6.0f} LSB   trocas Hampel {troc}")
        rel.append("  Observação: esses dados vêm do protótipo ANTIGO (outro amplificador, outro ADC, 10 SPS). Servem para testar")
        rel.append("  a robustez dos filtros com sinal de verdade (saltos, saturação, desligamentos), não para medir o ruído do projeto novo.")

    texto = "\n".join(rel)
    open(os.path.join(SAIDA, "qualidade_cadeias.txt"), "w", encoding="utf-8").write(texto)
    print(texto)

    # figuras
    figuras(conv, real)


def figuras(conv, real):
    lsb_uv = adc.LSB_RTI * 1e6
    # 1) AP: ideal × saída de três cadeias
    t, cod, ideal, _ = conv["AP"]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(t, ideal * 1e6, color="0.2", lw=2.2, label="ideal (thread de simulação)")
    for nome, cor in (("C0 só o ADC", "#999999"), ("C9 Hampel 7 + PB 2 Hz", "#1f6fb4"),
                      ("C10 Hampel 7 + PB 2 Hz + dec 4", "#d95f02")):
        idx, y, _ = aplica(nome, cod)
        yy = y * lsb_uv
        yy = yy - np.median(yy[: 15 * 20 // CADEIAS[nome]["decima"]])
        ax.plot(t[idx], yy, lw=1.1, color=cor, label=nome)
    ax.set_xlim(18, 30)
    ax.set_xlabel("tempo (s)")
    ax.set_ylabel("tensão na planta (µV)")
    ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(SAIDA, "fig_ap_cadeias.png"), dpi=150)
    plt.close(fig)

    # 2) impulsos: antes e depois do Hampel
    t, cod, ideal, _ = conv["impulsos"]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    for nome, cor in (("C0 só o ADC", "#999999"), ("C6 PB 2 Hz", "#d95f02"), ("C9 Hampel 7 + PB 2 Hz", "#1f6fb4")):
        idx, y, _ = aplica(nome, cod)
        yy = y * lsb_uv
        ax.plot(t[idx], yy - np.median(yy[:300]), lw=1.0, color=cor, label=nome)
    ax.set_xlabel("tempo (s)")
    ax.set_ylabel("tensão na planta (µV)")
    ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(SAIDA, "fig_impulsos.png"), dpi=150)
    plt.close(fig)

    # 3) resposta em frequência: ADC + passa-baixas
    f = np.linspace(0.01, 10, 500)
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(f, adc.resposta_db(adc.H_ADC, f), color="0.2", lw=2, label="ADS122C04 a 20 SPS (modelo)")
    from filtros_ref import coef_butter2_pb, UM_Q
    for fc, cor in ((5, "#7570b3"), (3, "#1f6fb4"), (2, "#d95f02"), (1, "#1b9e77")):
        c = np.array(coef_butter2_pb(fc, 20.0)) / UM_Q
        w, h = signal.freqz(c[:3], [1, c[3], c[4]], worN=f, fs=20.0)
        ax.plot(f, adc.resposta_db(adc.H_ADC, f) + 20 * np.log10(np.abs(h)), lw=1.2, color=cor,
                label=f"ADC + passa-baixa {fc} Hz")
    ax.axvline(0.41, color="0.5", ls=":", lw=1)
    ax.text(0.45, -38, "90 % da energia\ndo AP abaixo daqui", fontsize=8, color="0.3")
    ax.set_ylim(-40, 3)
    ax.set_xlabel("frequência (Hz)")
    ax.set_ylabel("ganho (dB)")
    ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(SAIDA, "fig_resposta_filtros.png"), dpi=150)
    plt.close(fig)

    # 4) dados reais
    if real is not None and len(real["trecho"]) > 20:
        tr = real["trecho"].astype(np.int64)
        fig, ax = plt.subplots(figsize=(9, 4.2))
        tt = np.arange(len(tr)) / 10
        ax.plot(tt, tr, color="#999999", lw=1, label="leitura crua (ADC do ESP32)")
        cad = Cadeia(fs=10.0, **CADEIAS["C9 Hampel 7 + PB 2 Hz"])
        _, y = cad.processa(tr)
        ax.plot(tt, y, color="#1f6fb4", lw=1.2, label="C9 Hampel 7 + passa-baixa 2 Hz")
        ax.set_xlabel("tempo (s)")
        ax.set_ylabel("código do ADC (0 a 4095)")
        ax.legend(frameon=False, fontsize=8)
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(os.path.join(SAIDA, "fig_dados_reais.png"), dpi=150)
        plt.close(fig)


if __name__ == "__main__":
    main()
