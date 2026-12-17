# -*- coding: utf-8 -*-
"""
gera_vetor_teste.py — prepara o benchmark de CPU que roda no ESP32-C3 (ou no emulador).

  1. Pega 1200 amostras (60 s) do cenário "impulsos" (AP + 20 impulsos + ruído),
     já convertidas pelo modelo do ADS122C04: são os códigos que o ESP32 recebe.
  2. Filtra com a referência em Python (filtros_ref.py) e calcula uma "impressão
     digital" (soma de verificação) da saída de cada cadeia.
  3. Escreve bench_cpu/vetor_teste.h com as amostras e as somas esperadas, e
     copia pmi_no/filtros_pmi.c/.h para bench_cpu/ (o Arduino só compila os
     arquivos que estão na pasta do sketch).
  O ESP32 filtra as mesmas amostras e confere: se a soma bater, o C e o Python
  fazem exatamente as mesmas contas.

Uso:  python gera_vetor_teste.py
"""
import os
import sys
import shutil
import numpy as np
import bench_qualidade as bq
from filtros_ref import Cadeia

sys.stdout.reconfigure(encoding="utf-8")
AQUI = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(AQUI, "bench_cpu")
FONTE = os.path.join(AQUI, "..", "pmi_no")

# O ESP32 confere TODAS as cadeias do benchmark de qualidade (mesmos nomes)
SUAVE_C = {"bw2": "SUAVE_BW2", "bw4": "SUAVE_BW4", "ema": "SUAVE_EMA",
           "mm4": "SUAVE_MM4", "mm8": "SUAVE_MM8", "fir21": "SUAVE_FIR21"}
HAMPEL_C = {None: 0, "hampel5": 5, "hampel7": 7}


def soma_verificacao(vals):
    """Soma com pesos (i+1), em 64 bits sem sinal: muda se QUALQUER saída mudar."""
    s = 0
    for i, v in enumerate(vals):
        s = (s + (i + 1) * (v & 0xFFFFFFFF)) & 0xFFFFFFFFFFFFFFFF
    return s


def main():
    cen = bq.cenarios()
    _, cod, _, _ = bq.converte_cenario(cen["impulsos"])
    cod = [int(c) for c in cod[:1200]]
    linhas = ["// Gerado por benchmark/gera_vetor_teste.py — NÃO editar à mão.",
              "// 1200 códigos do ADS122C04 (60 s a 20 SPS): potencial de ação + 20 impulsos + ruído.",
              "#pragma once", "#include <stdint.h>", "#include \"filtros_pmi.h\"",
              f"#define N_TESTE {len(cod)}",
              "static const int32_t VETOR_TESTE[N_TESTE] = {"]
    for i in range(0, len(cod), 10):
        linhas.append("  " + ", ".join(str(c) for c in cod[i:i + 10]) + ",")
    linhas.append("};")
    linhas.append("// Todas as cadeias do benchmark de qualidade, com a soma de verificação esperada")
    linhas.append("struct CadeiaTeste { const char *nome; uint8_t hampel; float pb; float pa; uint8_t dec; uint8_t suave; uint64_t esperado; };")
    linhas.append("static const CadeiaTeste CADEIAS_TESTE[] = {")
    for nome, cfg in bq.CADEIAS.items():
        if cfg["impulso"] == "mediana3":
            continue                                   # a mediana de 3 não está no firmware
        _, y = Cadeia(fs=20.0, **cfg).processa(cod)
        s = soma_verificacao(y)
        linhas.append(f'  {{"{nome}", {HAMPEL_C[cfg["impulso"]]}, {float(cfg["fc_pb"])}f, {float(cfg["fc_pa"])}f, '
                      f'{cfg["decima"]}, {SUAVE_C[cfg.get("suave", "bw2")]}, 0x{s:016X}ULL}},')
        print(f"  {nome:34s} {len(y):5d} saídas   soma 0x{s:016X}")
    linhas.append("};")
    linhas.append("#define N_CADEIAS (sizeof(CADEIAS_TESTE) / sizeof(CADEIAS_TESTE[0]))")
    os.makedirs(DEST, exist_ok=True)
    open(os.path.join(DEST, "vetor_teste.h"), "w", encoding="utf-8").write("\n".join(linhas) + "\n")
    for arq in ("filtros_pmi.c", "filtros_pmi.h"):
        shutil.copy(os.path.join(FONTE, arq), os.path.join(DEST, arq))
    print("  escrito bench_cpu/vetor_teste.h e copiados filtros_pmi.c/.h")


if __name__ == "__main__":
    main()
