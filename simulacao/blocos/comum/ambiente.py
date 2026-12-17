# -*- coding: utf-8 -*-
"""
ambiente.py — preparação do simulador e funções que todos os blocos usam.

Por que existe: sem este arquivo, cada roteiro repetiria as mesmas 30 linhas
(achar o ngspice, abrir pastas, gravar relatório). Aqui elas ficam uma vez só.
"""

import os
import sys

# --- 1. Achar o ngspice que vem com o KiCad ---------------------------------
# O PySpice é só a "ponte" Python; quem calcula é o ngspice (programa SPICE).
# Nesta máquina ele está dentro do KiCad 10; o pyspice_env aponta para ele.
sys.path.insert(0, r"C:\Users\conne\.claude\skills\pyspice-simulation\scripts")
import pyspice_env                      # noqa: E402

pyspice_env.setup(compat="ltpsa")       # "ltpsa" = aceita sintaxe LTspice e PSpice

import numpy as np                      # noqa: E402  (contas com vetores)
from PySpice.Spice.Netlist import Circuit   # noqa: E402,F401  (monta o circuito)
from PySpice.Unit import u_Hz, u_s      # noqa: E402,F401     (unidades físicas)

# --- 2. Pastas ---------------------------------------------------------------
AQUI = os.path.dirname(os.path.abspath(__file__))          # .../blocos/comum
BLOCOS = os.path.dirname(AQUI)                              # .../blocos
RESULTADOS = os.path.join(BLOCOS, "resultados")             # relatórios .txt e .csv
FIGURAS = os.path.join(BLOCOS, "figuras")                   # gráficos .png
os.makedirs(RESULTADOS, exist_ok=True)
os.makedirs(FIGURAS, exist_ok=True)

MODELOS_LIB = os.path.join(AQUI, "modelos.lib")             # nossos modelos comportamentais
MODELO_MCP6001 = r"C:\Users\conne\OneDrive\Documentos\KiCad\spice_models\MCP6002\MCP6001.txt"
# ^ modelo OFICIAL da Microchip (serve para MCP6001/2/4), baixado em 27/09/2026 de
#   ww1.microchip.com/.../MCP6001_MM_G.zip

# --- 3. Opções numéricas do SPICE ---------------------------------------------
# O circuito tem correntes de femtoampères e resistências de teraohms. Com as
# tolerâncias padrão do ngspice esses valores seriam arredondados para zero.
# rshunt = 1e14 Ω põe uma resistência enorme de cada nó ao terra. Ela não muda
# nenhum resultado (é 1000 vezes maior que a maior resistência real do circuito,
# os 100 GΩ de entrada do INA) mas evita que o cálculo do ponto de operação se
# perca em nós de altíssima impedância — sem ela o ngspice falhou em algumas
# combinações de amp-op comportamental (testado em 27/09/2026).
OPCOES = ".option gmin=1e-15 abstol=1e-16 vntol=1e-9 reltol=1e-4 itl1=2000 itl4=200 rshunt=1e14"


def simulador(circ, temperatura=25):
    """Cria o objeto que roda as análises, sempre a 25 °C salvo pedido."""
    return circ.simulator(temperature=temperatura, nominal_temperature=temperatura)


# --- 4. Ruído integrado numa banda -------------------------------------------
def ruido_rti(circ, saida, ref, fonte, f1, f2, pontos=20):
    """Ruído eficaz REFERIDO À ENTRADA (RTI) entre f1 e f2, em volts.

    'Referido à entrada' = o ruído que aparece na saída dividido pelo ganho,
    para comparar direto com o sinal da planta (microvolts).
    O PySpice 1.5 só devolve o valor integrado da banda pedida — é o que queremos.
    """
    an = simulador(circ).noise(output_node=saida, ref_node=ref, src=fonte,
                               points=pontos, start_frequency=f1 @ u_Hz,
                               stop_frequency=f2 @ u_Hz, variation="dec")
    return float(np.array(an.nodes["inoise_total"]).ravel()[0])


def densidade_rti(circ, saida, ref, fonte, f):
    """Densidade de ruído RTI (V/√Hz) perto de f: integra uma faixa estreita
    [f/1,1 ; f*1,1] com 11 pontos lineares e divide pela raiz da largura."""
    f1, f2 = f / 1.1, f * 1.1
    an = simulador(circ).noise(output_node=saida, ref_node=ref, src=fonte, points=11,
                               start_frequency=f1 @ u_Hz, stop_frequency=f2 @ u_Hz,
                               variation="lin")
    return float(np.array(an.nodes["inoise_total"]).ravel()[0]) / (f2 - f1) ** 0.5


def ruido_1f_integrado(vpp_01_10, f1, f2):
    """Ruído 1/f do amplificador (V rms) entre f1 e f2 a partir do número de
    catálogo 'µVpp de 0,1 a 10 Hz'.

    Conta: para ruído 1/f, S(f) = K/f, e a potência numa banda é K·ln(f2/f1).
    Catálogo: Vpp ≈ 6,6·Vrms (convenção usada pelos fabricantes), logo
    K = (Vpp/6,6)² / ln(10/0,1). Isso é uma APROXIMAÇÃO: trata todo o ruído
    de 0,1–10 Hz como 1/f, o que superestima (pior caso) amplificadores
    cujo ruído nessa faixa é em parte branco.
    """
    import math
    if not vpp_01_10:
        return 0.0
    k = (vpp_01_10 * 1e-6 / 6.6) ** 2 / math.log(10 / 0.1)
    return math.sqrt(k * math.log(f2 / f1))


# --- 5. Relatório -----------------------------------------------------------
class Relatorio:
    """Junta linhas de texto, mostra na tela e grava em resultados/<nome>.txt."""

    def __init__(self, nome, titulo):
        self.nome, self.linhas = nome, []
        self.sec("=" * 78)
        self.sec(titulo)
        self.sec("=" * 78)

    def sec(self, texto=""):
        print(texto)
        self.linhas.append(texto)

    def tabela(self, cabecalho, linhas, larg=None):
        """Tabela de largura fixa (fácil de ler no bloco de notas)."""
        larg = larg or [max(len(str(c)), *(len(str(l[i])) for l in linhas)) + 2
                        for i, c in enumerate(cabecalho)]
        fmt = "".join(f"{{:>{w}}}" for w in larg)
        self.sec(fmt.format(*cabecalho))
        self.sec("-" * sum(larg))
        for l in linhas:
            self.sec(fmt.format(*[str(x) for x in l]))

    def grava(self):
        caminho = os.path.join(RESULTADOS, self.nome + ".txt")
        with open(caminho, "w", encoding="utf-8") as fh:
            fh.write("\n".join(self.linhas) + "\n")
        print(f"\n[gravado] {caminho}")
        return caminho


def fig_salva(fig, nome):
    """Grava a figura em figuras/<nome>.png com 200 dpi e fecha."""
    caminho = os.path.join(FIGURAS, nome + ".png")
    fig.savefig(caminho, dpi=200, bbox_inches="tight")
    import matplotlib.pyplot as plt
    plt.close(fig)
    print(f"[figura] {caminho}")
    return caminho


def fmt(x, casas=2):
    """Número com vírgula decimal (padrão brasileiro) para os relatórios."""
    return f"{x:.{casas}f}".replace(".", ",")


def transiente(circ, **kw):
    """Análise transiente com nova tentativa automática.

    Em algumas rodadas longas o ngspice (via PySpice) aborta com 'timestep too
    small' e a MESMA netlist passa quando rodada de novo, ou com o método de
    integração 'gear' (mais amortecido). Aqui: tenta como está; se falhar, tenta
    com gear; se falhar, com tolerâncias um pouco mais folgadas. O relatório de
    cada roteiro não muda por isso: os três métodos dão o mesmo resultado quando
    todos convergem (conferido no bloco A6-A8)."""
    extras = ["", ".option method=gear", ".option method=gear reltol=3e-3 abstol=1e-12 vntol=1e-7"]
    base = circ.raw_spice
    erro = None
    for ex in extras:
        circ.raw_spice = base + ex + "\n"
        try:
            return simulador(circ).transient(**kw)
        except Exception as e:          # noqa: BLE001  (o PySpice só diz 'run failed')
            erro = e
        finally:
            circ.raw_spice = base
    raise erro


def roda_direto(circ, comando, plot=None):
    """Roda uma análise direto no ngspice (sem a camada de análise do PySpice) e
    devolve {nome_do_vetor: numpy.array}.

    Por que existe: quando o ponto de operação só sai depois do 'gmin stepping', o
    ngspice 46 termina a análise, grava os resultados e AINDA ASSIM devolve código
    de erro; o PySpice então descarta tudo. Aqui os vetores são lidos mesmo assim e
    o roteiro confere se a análise chegou ao fim (ex.: último instante = tempo final).
    comando: linha SPICE da análise, ex. '.tran 0.5m 180 0 0.5m'."""
    from PySpice.Spice.NgSpice.Shared import NgSpiceShared
    ng = NgSpiceShared.new_instance()
    texto = str(circ).rstrip()
    if texto.lower().endswith(".end"):
        texto = texto[:-4]
    ng.load_circuit(texto + "\n" + comando + "\n.end\n")
    try:
        ng.run()
    except Exception:                    # noqa: BLE001 — conferido pelo chamador
        pass
    if plot == "noise1":
        # o ngspice numera os plots (noise1, noise2...) ao longo da sessão; a densidade
        # espectral fica no penúltimo plot 'noise' criado (o último tem só os totais)
        nomes = [n for n in ng.plot_names if n.startswith("noise")]
        nomes.sort(key=lambda n: int(n[5:] or 0))
        plot = nomes[-2]
    pl = ng.plot(None, plot or ng.last_plot)
    return {k.lower(): np.array(v._data) for k, v in pl.items()}
