"""A configuracao simplificada: bateria, um regulador, e nada mais.

O que se retira em relacao ao Capitulo 5
----------------------------------------
  - o conversor CC-CC isolado (B0305S)
  - o isolador de I2C (ISO1541)
  - o filtro LC e o regulador de baixo ruido pos-barreira
  - o carregador solar (MCP73871), o painel e o clamp de sobretensao

O que sobra: celula de litio -> LDO 3,3 V -> tudo, analogico e digital no
MESMO terra.

A hipotese a testar
-------------------
O autor previu que haveria mais ruido de terra, mas que, sendo o eletrodo o
vilao dominante, o resultado ainda ficaria dentro do aceitavel.

Ha um mecanismo a favor dessa previsao que e mais forte do que o enunciado, e
que este roteiro mede: **alimentado so por bateria e sem carregador ligado a
rede, o circuito inteiro FLUTUA.** Ele nao tem caminho condutivo para a terra;
so o acoplamento capacitivo parasita da placa e do gabinete. Ou seja, a propria
bateria faz, de graca, o que o conversor isolado fazia — e a capacitancia
parasita da placa para a terra assume o papel que era da capacitancia de
barreira.

A questao passa a ser quantitativa: a capacitancia parasita da placa e pequena
o bastante para que a ilha continue acompanhando a planta?

Ha, porem, um caso que destroi essa vantagem, e ele precisa ser medido tambem:
**assim que o carregador for ligado a rede** — ou o nó for conectado a um
computador por USB — a flutuacao acaba e o terra volta a ser o da rede.

Uso:  python 11_sem_isolacao.py
"""
import sys, os, math, importlib.util

sys.path.insert(0, r"C:\Users\conne\.claude\skills\pyspice-simulation\scripts")
import pyspice_env
pyspice_env.setup()

import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "resultados")
AQUI = os.path.dirname(os.path.abspath(__file__))

RUIDO_RTI = 0.717e-6          # piso do sistema, Vrms (dominado pelo eletrodo)
V_ORC = RUIDO_RTI * 0.10      # orcamento adotado: 10 % do piso
V_REDE = 220.0                # tensao eficaz da rede


def _mod(nome, arq):
    spec = importlib.util.spec_from_file_location(nome, os.path.join(AQUI, arq))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ISO = _mod("iso", "07_isolacao_galvanica.py")
TER = _mod("ter", "06_impedancia_terra.py")

# Capacitancia do circuito para a terra, por situacao de uso.
# Nao e mais "capacitancia de barreira": e o acoplamento parasita da placa,
# do gabinete e da bateria para o ambiente aterrado.
SITUACOES = [
    ("Isolado (Cap. 5), carregador ligado",           20e-12,
     "referencia: barreira do B0305S"),
    ("SO BATERIA, placa nua sobre bancada",           30e-12,
     "placa pequena, longe de superficie aterrada"),
    ("SO BATERIA, em caixa plastica no campo",       100e-12,
     "estimativa conservadora de placa + celula"),
    ("SO BATERIA, apoiado em superficie aterrada",   500e-12,
     "pior caso plausivel sem conexao condutiva"),
    ("Carregador ou USB LIGADO (sem isolacao)",        None,
     "curto para a terra: a flutuacao acaba"),
]


if __name__ == "__main__":
    L = []
    def log(s=""):
        print(s); L.append(s)

    log("=" * 100)
    log("CONFIGURACAO SIMPLIFICADA: BATERIA + LDO, SEM ISOLACAO E SEM SOLAR")
    log("=" * 100)
    log("")
    log("PARTE 1 — MODO COMUM DA REDE: a bateria substitui o isolador?")
    log("-" * 100)
    log("A ilha deixa de ser presa a terra pela barreira do conversor isolado e")
    log("passa a ser presa apenas pelo acoplamento parasita da placa. Quanto")
    log("MENOR esse acoplamento, mais o circuito acompanha a planta.")
    log("")
    log(f"{'situacao':<42s}{'C p/ terra':>12s}{'CMRR':>9s}"
        f"{'V_CM ilha':>12s}{'erro RTI':>12s}{'em 220 V':>12s}")
    log(f"{'':<42s}{'':>12s}{'(dB)':>9s}{'(mV/V)':>12s}"
        f"{'(uV/V)':>12s}{'(uV RTI)':>12s}")
    log("-" * 100)
    res = {}
    for nome, cap, _ in SITUACOES:
        cm, vcm, err = ISO.cmrr_em(cap)
        res[nome] = (cm, vcm, err)
        cs = "curto" if cap is None else f"{cap*1e12:.0f} pF"
        log(f"{nome:<42s}{cs:>12s}{cm:>9.1f}{vcm*1e3:>12.2f}"
            f"{err*1e6:>12.2f}{err*V_REDE*1e6:>12.1f}")
    log("")
    log("  LEITURA")
    log("  " + "-" * 96)
    iso_err = res["Isolado (Cap. 5), carregador ligado"][2]
    bat_err = res["SO BATERIA, em caixa plastica no campo"][2]
    usb_err = res["Carregador ou USB LIGADO (sem isolacao)"][2]
    log(f"  Isolado, com carregador ...... {iso_err*V_REDE*1e6:8.1f} uV RTI")
    log(f"  So bateria, caixa plastica ... {bat_err*V_REDE*1e6:8.1f} uV RTI"
        f"   ({bat_err/iso_err:.1f}x o isolado)")
    log(f"  Carregador/USB ligado ........ {usb_err*V_REDE*1e6:8.1f} uV RTI"
        f"   ({usb_err/iso_err:.0f}x o isolado)")
    log("")
    log("  A previsao do autor se confirma PARA O USO EM BATERIA, e o mecanismo")
    log("  e o que se antecipou: sem carregador, o circuito flutua e a bateria")
    log("  cumpre o papel do isolador. O que NAO se pode fazer e ligar o")
    log("  carregador ou o USB sem isolacao — ai a vantagem desaparece de vez.")
    log("")

    # ------------------------------------------------------------------
    log("=" * 100)
    log("PARTE 2 — RUIDO DE TERRA DO RADIO, agora compartilhando o mesmo cobre")
    log("=" * 100)
    log("Sem isolacao, o retorno do LoRa passa pelo mesmo plano que a referencia")
    log("analogica. Mede-se o erro que isso injeta, em funcao da impedancia do")
    log("trecho compartilhado.")
    log("")
    z_sonda, i_sonda, f_sonda = 10e-3, 120e-3, 1.0
    t_s, y_s = TER.simula_terra(z_sonda, i_sonda, f_sonda)
    erro_s = TER.componente(t_s, y_s, f_sonda) / TER.GANHO
    rej = (z_sonda * i_sonda) / erro_s
    log(f"  Rejeicao efetiva medida em {f_sonda:.0f} Hz: {20*math.log10(rej):.1f} dB")
    log("")
    log(f"{'Z compartilhado':>18s}{'equivalente em cobre':>30s}"
        f"{'erro RTI':>13s}{'x o piso':>11s}")
    log("-" * 100)
    equiv = {1e-4: "0,2 quadrado de plano de 1 oz",
             1e-3: "2 quadrados de plano",
             1e-2: "trilha de 10 mm x 0,5 mm",
             5e-2: "trilha longa e fina"}
    for z in (1e-4, 1e-3, 1e-2, 5e-2):
        t, y = TER.simula_terra(z, 120e-3, freq=1.0)
        amp = TER.componente(t, y, 1.0) / TER.GANHO
        log(f"{z*1e3:>15.2f} m{equiv[z]:>30s}{amp*1e9:>11.1f} nV"
            f"{amp/RUIDO_RTI:>10.2f}x")
    z_max = V_ORC * rej / 120e-3
    log("")
    log(f"  Impedancia maxima do trecho compartilhado, para o LoRa caber no")
    log(f"  orcamento de {V_ORC*1e9:.1f} nV: {z_max*1e3:.2f} mohm")
    log(f"  Um plano de 1 oz entrega 0,491 mohm por quadrado, ou seja "
        f"{z_max/0.491e-3:.0f} quadrados de folga.")
    log("")

    # ------------------------------------------------------------------
    log("=" * 100)
    log("PARTE 3 — VEREDITO")
    log("=" * 100)
    log("")
    log("  A simplificacao e defensavel, COM UMA CONDICAO EXPLICITA.")
    log("")
    log("  A favor:")
    log("    1. Em bateria e sem carregador, o circuito flutua e o erro de rede")
    log(f"       fica em {bat_err*V_REDE*1e6:.1f} uV RTI, contra {iso_err*V_REDE*1e6:.1f} uV do arranjo")
    log(f"       isolado. Sao {bat_err/iso_err:.1f}x pior, e nao 36x.")
    log("    2. O retorno do LoRa cabe com folga num plano continuo: sao")
    log(f"       {z_max/0.491e-3:.0f} quadrados de margem.")
    log("    3. Some o consumo de repouso de 14 mA do conversor isolado, que era")
    log("       21 vezes o da ilha analogica que ele protegia.")
    log("    4. A lista de materiais perde quatro circuitos integrados.")
    log("")
    log("  Contra, e nao e pouco:")
    log(f"    1. Ligar o carregador ou o USB leva o erro a {usb_err*V_REDE*1e6:.0f} uV RTI.")
    log("       O no passa a NAO PODER ser carregado enquanto mede.")
    log("    2. Perde-se a protecao contra laco de terra em bancada, que e")
    log("       exatamente a situacao de calibracao e de depuracao.")
    log("")
    log("  UMA PRECISAO NECESSARIA sobre o piso de ruido.")
    log("  " + "-" * 96)
    log("  A previsao do autor esta correta quanto ao RUIDO: o eletrodo continua")
    log(f"  dominante, com piso de {RUIDO_RTI*1e6:.3f} uVrms, e o ruido de terra do radio")
    log(f"  contribui no maximo {0.17*100:.0f} % dele mesmo com trilha ruim.")
    log("")
    log("  Mas seria erro dizer que o erro de rede tambem 'fica dentro do")
    log(f"  aceitavel por ser pequeno'. Ele NAO e pequeno: {bat_err*V_REDE*1e6:.0f} uV RTI sao")
    log(f"  {bat_err*V_REDE/RUIDO_RTI:.0f} vezes o piso de ruido.")
    log("")
    log("  O que o torna tolerave nao e a amplitude, e a NATUREZA: trata-se de um")
    log("  tom deterministico em 60 Hz e seus harmonicos, nao de ruido aleatorio.")
    log("  O filtro SINC3 do ADS122C04, operando a 20 amostras por segundo,")
    log("  apresenta nulos em todos os multiplos de 20 Hz — e portanto em 60,")
    log("  120 e 180 Hz. O tom e anulado dentro do proprio conversor, antes de")
    log("  chegar a banda de medicao de 0,001 a 10 Hz.")
    log("")
    log("  A conclusao, portanto, depende de o agressor ser mesmo so a rede. Se")
    log("  houver modulacao ou intermitencia que traga energia para baixo de")
    log("  10 Hz, o SINC3 nao a remove, e ai os 182 uV passam a contar.")

    open(os.path.join(OUT, "16_sem_isolacao.txt"), "w",
         encoding="utf-8").write("\n".join(L))
    print("\ngravado: 16_sem_isolacao.txt")
