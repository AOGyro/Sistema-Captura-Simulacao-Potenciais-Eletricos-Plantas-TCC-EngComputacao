# -*- coding: utf-8 -*-
"""
roda_tudo.py — roda TODOS os roteiros por bloco, um depois do outro, e diz quanto
tempo cada um levou e se deu certo.

Cada roteiro roda num processo Python separado. Motivo: o ngspice fica carregado
dentro do processo e, depois de muitas simulações seguidas, às vezes aborta sem
motivo aparente (visto em 27/09/2026). Um processo novo por roteiro evita isso.

Como rodar (na pasta 03_Simulacao/blocos):   python roda_tudo.py
Tempo total nesta máquina: menos de 1 minuto (conferido em 29/09/2026).
"""

import os
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))

# Ordem: cadeia de sinal, alimentação, sistema completo.
ROTEIROS = [
    "S1_eletrodo_protecao.py",
    "S2_amplificador.py",
    "S3_referencia_rld.py",
    "S4_conversor_adc.py",
    "S5_isolador_i2c.py",
    "A1_protecao_painel.py",
    "A2_A3_carregador_vpcc.py",
    "A4_A5_reguladores_digitais.py",
    "A6_A7_A8_isolado_lc_ldo.py",
    "SISTEMA_completo.py",
]


def main():
    ambiente = dict(os.environ, PYTHONIOENCODING="utf-8")   # acentos no console do Windows
    resumo = []
    for nome in ROTEIROS:
        print(f"==> {nome} ...", flush=True)
        t0 = time.time()
        r = subprocess.run([sys.executable, nome], cwd=AQUI, env=ambiente,
                           capture_output=True, text=True, encoding="utf-8")
        dt = time.time() - t0
        ok = r.returncode == 0
        resumo.append((nome, ok, dt))
        print(f"    {'ok' if ok else 'FALHOU'} em {dt:.0f} s", flush=True)
        if not ok:
            print(r.stdout[-2000:], r.stderr[-2000:])
    print("\nRESUMO")
    for nome, ok, dt in resumo:
        print(f"  {'ok    ' if ok else 'FALHOU'}  {dt:6.0f} s  {nome}")
    sys.exit(0 if all(ok for _, ok, _ in resumo) else 1)


if __name__ == "__main__":
    main()
