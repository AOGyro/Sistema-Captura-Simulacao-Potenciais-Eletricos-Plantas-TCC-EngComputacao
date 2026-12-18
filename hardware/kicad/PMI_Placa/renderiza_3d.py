"""Renderiza a placa em 3D (mesmos parametros do slide 60) SEM os componentes DNP.
O kicad-cli nao tem opcao para esconder DNP, entao a copia temporaria da placa
perde o bloco (model ...) dos footprints marcados (attr ... dnp); o original
nao e alterado. Uso: python renderiza_3d.py saida.png [largura altura zoom]
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
CLI = r"C:\Users\conne\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe"
saida = sys.argv[1]
larg = sys.argv[2] if len(sys.argv) > 2 else "1920"
alt = sys.argv[3] if len(sys.argv) > 3 else "1200"
zoom = sys.argv[4] if len(sys.argv) > 4 else "0.82"

t = open(os.path.join(AQUI, "PMI_Placa.kicad_pcb"), encoding="utf-8", newline="").read()
partes = re.split(r"(?=\n\t\(footprint )", t)
n = 0
for i, q in enumerate(partes):
    a = re.search(r"\(attr [^)]*\bdnp\b[^)]*\)", q)
    if a and "(model " in q:
        partes[i] = re.sub(r'\n\t\t\(model "[^"]*"\s*\(offset\s*\(xyz [^)]*\)\s*\)\s*\(scale\s*\(xyz [^)]*\)\s*\)\s*\(rotate\s*\(xyz [^)]*\)\s*\)\s*\)', "", q)
        n += 1
print("footprints DNP sem modelo na copia:", n)
tmp = tempfile.mkdtemp(prefix="pmi3d_")
pcb = os.path.join(tmp, "PMI_Placa.kicad_pcb")
open(pcb, "w", encoding="utf-8", newline="").write("".join(partes))
shutil.copy(os.path.join(AQUI, "PMI_Placa.kicad_pro"), tmp)
cmd = [CLI, "pcb", "render", "-o", saida, "--width", larg, "--height", alt, "--rotate", "-45,0,25",
       "--zoom", zoom, "--background", "transparent", "--quality", "high",
       "--define-var", "KIPRJMOD=" + AQUI.replace("\\", "/"), pcb]
r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
print(r.stdout[-200:], r.stderr[-300:], "exit", r.returncode)
