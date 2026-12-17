# -*- coding: utf-8 -*-
"""
ranking.py — junta a QUALIDADE (bench_qualidade.py) e o CUSTO DE CPU (bench_cpu no
emulador do ESP32-C3) numa tabela só e escolhe o melhor método.

Entrada:  ../resultados/qualidade_cadeias.csv  e  ../resultados/cpu_qemu_bruto.txt
Saída:    ../resultados/ranking.txt  e  ../resultados/fig_custo_x_qualidade.png

Como o emulador conta o tempo: com "-icount shift=3" cada instrução vale 8 ns de
tempo virtual. Então  instruções por amostra = µs por amostra / 0,008.
No chip real a maioria das instruções gasta 1 ciclo (160 MHz); leituras da
memória flash e divisões gastam mais. Por isso o texto dá "instruções" (medido)
e a porcentagem de CPU a 20 SPS supondo de 1 a 1,5 ciclo por instrução (estimado).
"""
import os
import sys
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.stdout.reconfigure(encoding="utf-8")
RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "resultados")
F_CPU = 160e6                  # Hz, ESP32-C3
FS = 20.0                      # amostras por segundo

qual = {r["cadeia"]: r for r in csv.DictReader(open(os.path.join(RES, "qualidade_cadeias.csv"), encoding="utf-8"))}
cpu, extras = {}, {}
for l in open(os.path.join(RES, "cpu_qemu_bruto.txt"), encoding="utf-8"):
    if l.startswith("CPU;"):
        _, nome, _, us, ok = l.strip().split(";")
        instr = float(us) / 0.008
        (cpu if nome in qual else extras)[nome] = (instr, ok)

vazio = extras.get("laço vazio (referência)", (0, ""))[0]
linhas = []
for nome, r in qual.items():
    if nome not in cpu:
        continue
    instr, ok = cpu[nome]
    linhas.append(dict(nome=nome, instr=instr, ok=ok,
                       ruido=float(r["ruido_uVrms"]), ap=float(r["AP_erro_uV"]), ap_amp=float(r["AP_amp_%"]),
                       vp=float(r["VP_erro_uV"]), atraso=float(r["AP_atraso_ms"]),
                       passam=int(r["impulsos_que_passam"])))

# Nota única (menor = melhor) — pesos declarados [HIP]:
#   ruído em repouso (µV) + erro no AP/50 (o AP tem 4.590 µV: 1 % de erro = 0,92 ponto)
#   + erro no VP (µV) + 0,1 por impulso que passa
for d in linhas:
    d["nota"] = d["ruido"] + d["ap"] / 50 + d["vp"] + 0.1 * d["passam"]
linhas.sort(key=lambda d: d["nota"])

# Fronteira de Pareto: ninguém é ao mesmo tempo mais barato E melhor
for d in linhas:
    d["pareto"] = not any(o["instr"] <= d["instr"] and o["nota"] < d["nota"] for o in linhas if o is not d)

out = []
out.append("=" * 122)
out.append("RANKING DOS MÉTODOS DE FILTRAGEM — qualidade (sinais simulados) × custo de CPU (emulador do ESP32-C3)")
out.append("=" * 122)
out.append(f"{'método':34s}{'instr./':>9s}{'CPU a':>9s}{'ruído':>8s}{'AP erro':>9s}{'AP pico':>9s}{'VP erro':>9s}{'atraso':>8s}{'impulsos':>9s}{'nota':>7s}{'confere':>9s}  ")
out.append(f"{'':34s}{'amostra':>9s}{'20 SPS':>9s}{'µVrms':>8s}{'µV':>9s}{'%':>9s}{'µV':>9s}{'ms':>8s}{'passam':>9s}{'':>7s}{'c/ Python':>9s}")
out.append("-" * 122)
for d in linhas:
    pct = d["instr"] * FS / F_CPU * 100                     # com 1 ciclo por instrução
    out.append(f"{d['nome']:34s}{d['instr']:9.0f}{pct:8.4f}%{d['ruido']:8.3f}{d['ap']:9.2f}{d['ap_amp']:9.1f}"
               f"{d['vp']:9.2f}{d['atraso']:8.0f}{d['passam']:9d}{d['nota']:7.2f}{'sim' if d['ok'] == '1' else 'NÃO':>9s}"
               f"  {'← fronteira' if d['pareto'] else ''}")
out.append("")
out.append("Custos de referência (mesma medida):")
for nome, (instr, _) in extras.items():
    out.append(f"  {nome:34s}{instr:9.0f} instruções por amostra")
out.append("")
out.append("Como ler:")
out.append("  instr./amostra = medido no emulador (µs virtuais / 8 ns). CPU a 20 SPS = instr × 20 / 160 MHz (1 ciclo/instrução;")
out.append("                   no chip real conte até 1,5×). Todas as cadeias custam menos de 0,02 % da CPU.")
out.append("  nota = ruído + erro_AP/50 + erro_VP + 0,1 × impulsos que passam (menor = melhor; pesos são escolha do autor).")
out.append("  fronteira = método que nenhum outro vence ao mesmo tempo em custo e em nota (fronteira de Pareto).")
out.append("  confere c/ Python = o C do ESP32 deu a mesma saída, bit a bit, que a referência em Python.")
texto = "\n".join(out)
open(os.path.join(RES, "ranking.txt"), "w", encoding="utf-8").write(texto)
print(texto)

# Figura: custo × nota — sem texto de nota dentro (regra do autor); cada ponto leva só o código
# do método (C0, M1...), com deslocamento escolhido à mão para os rótulos não se sobreporem.
# O C11 (passa-alta) fica fora do eixo; a legenda da monografia explica isso.
DESLOC = {"C0": (-8, 8), "M1": (6, -12), "M2": (-22, -4), "M3": (-22, 4), "C4": (6, -12), "C5": (6, 2),
          "C6": (6, 6), "C7": (6, 4), "M4": (6, 4), "C1": (-6, -14), "M7": (6, 4), "M6": (6, 4),
          "C8": (-4, -14), "C2": (-4, -14), "M5": (6, 4), "C10": (8, 6), "C9": (8, -12)}
fig, ax = plt.subplots(figsize=(9, 5))
linhas_fig = [d for d in linhas if d["nota"] <= 20]
for d in linhas_fig:
    cod = d["nome"].split(" ")[0]
    cor = "#1f6fb4" if d["pareto"] else "#999999"
    ax.scatter(d["instr"], d["nota"], color=cor, s=30, zorder=3)
    ax.annotate(cod, (d["instr"], d["nota"]), textcoords="offset points",
                xytext=DESLOC.get(cod, (5, 3)), fontsize=9, color="0.2")
fr = sorted([d for d in linhas_fig if d["pareto"]], key=lambda d: d["instr"])
ax.plot([d["instr"] for d in fr], [d["nota"] for d in fr], color="#1f6fb4", lw=1, zorder=2)
ax.set_xlabel("instruções por amostra no ESP32-C3 (emulador)")
ax.set_ylabel("nota de perda do sinal (menor = melhor)")
ax.set_xlim(60, 740)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(os.path.join(RES, "fig_custo_x_qualidade.png"), dpi=150)
