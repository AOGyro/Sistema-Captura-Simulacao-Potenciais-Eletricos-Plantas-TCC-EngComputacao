"""Como isolar, se o serial USB precisa ser usado — e quanto custa cada opcao.

O problema
----------
O roteiro 11 mostrou que, alimentado por bateria e sem nada ligado a rede, o
circuito FLUTUA e o erro de rede fica em 182 uV RTI. Mas mostrou tambem que
**ligar o USB destroi essa vantagem**: o terra da placa passa a ser o da rede e
o erro sobe para 1467 uV.

Como o serial USB e util para depuracao e para baixar dados, a pergunta deixa
de ser "vale a pena isolar?" e passa a ser "isolar O QUE, e por quanto?".

As quatro opcoes examinadas
---------------------------
  A) nada isolado, USB ligado                    — a situacao a evitar
  B) isolar a ILHA ANALOGICA com modulo pronto   — B0305S + ISO1541
  C) isolar a ILHA ANALOGICA com CI integrado    — ADM3260 (potencia + I2C)
  D) isolar apenas o SERIAL                      — ISO7721 na UART

A opcao D inverte o problema: em vez de isolar o analogico do digital dentro da
placa, isola-se a placa inteira do computador. Como o no ja roda em bateria,
basta que o unico fio que o prende a terra — o serial — deixe de prender.

Uso:  python 13_opcoes_isolacao.py
"""
import sys, os, math, importlib.util

sys.path.insert(0, r"C:\Users\conne\.claude\skills\pyspice-simulation\scripts")
import pyspice_env
pyspice_env.setup()

import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "resultados")
AQUI = os.path.dirname(os.path.abspath(__file__))

V_REDE = 220.0
RUIDO_RTI = 0.717e-6
CELULA_MAH = 2500.0
ANALOGICO_MA = 0.665          # INA333 + MCP6002 + ADS122C04


def _mod(nome, arq):
    spec = importlib.util.spec_from_file_location(nome, os.path.join(AQUI, arq))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


ISO = _mod("iso", "07_isolacao_galvanica.py")

# Cada opcao: capacitancia que prende o circuito a terra COM O USB LIGADO.
OPCOES = [
    dict(cod="A", nome="Nada isolado, USB ligado", cap=None,
         custo=0.00, repouso=0.0, itens="—",
         obs="o terra do PC vira o terra da medicao"),
    dict(cod="B", nome="Ilha isolada, modulo pronto", cap=20e-12,
         custo=1.1346 + 0.7778 + 1.3508 + 0.24, repouso=14.0,
         itens="B0305S + ISO1541 + LDO + filtro LC",
         obs="saida NAO regulada: 8 a 15 % de regulacao de carga"),
    dict(cod="C", nome="Ilha isolada, CI integrado", cap=2.2e-12,
         custo=11.6565 + 0.24, repouso=6.8,
         itens="ADM3260 + filtro LC",
         obs="saida REGULADA em 1,3 %; dispensa o LDO"),
    dict(cod="D", nome="So o serial isolado", cap=100e-12,
         custo=0.2367, repouso=0.0,
         itens="ISO7721 na UART",
         obs="a placa continua flutuando: so o fio do PC e cortado"),
]


if __name__ == "__main__":
    L = []
    def log(s=""):
        print(s); L.append(s)

    log("=" * 100)
    log("COMO ISOLAR, SE O SERIAL USB PRECISA SER USADO")
    log("=" * 100)
    log("")
    log("O erro de rede e medido COM O COMPUTADOR LIGADO, que e a condicao que")
    log("importa: e a unica em que a placa deixa de flutuar por conta propria.")
    log("")
    log(f"{'':<3s}{'opcao':<32s}{'C p/ terra':>12s}{'erro RTI':>12s}"
        f"{'x o piso':>11s}{'custo':>10s}{'repouso':>10s}")
    log("-" * 100)
    for o in OPCOES:
        cm, vcm, err = ISO.cmrr_em(o["cap"])
        o["erro"] = err * V_REDE
        cs = "curto" if o["cap"] is None else f"{o['cap']*1e12:.1f} pF"
        log(f"{o['cod']:<3s}{o['nome']:<32s}{cs:>12s}{o['erro']*1e6:>10.1f} uV"
            f"{o['erro']/RUIDO_RTI:>10.0f}x{o['custo']:>9.2f}"
            f"{o['repouso']:>8.1f} mA")
    log("")
    for o in OPCOES:
        log(f"  {o['cod']}) {o['itens']:<34s} {o['obs']}")
    log("")

    A, B, C, D = OPCOES
    log("=" * 100)
    log("LEITURA")
    log("=" * 100)
    log("")
    log("1. O CI INTEGRADO E TECNICAMENTE O MELHOR — E O PIOR NEGOCIO")
    log("-" * 100)
    log(f"   O ADM3260 tem barreira de 2,2 pF contra 20 pF do B0305S, e o erro")
    log(f"   de rede cai de {B['erro']*1e6:.1f} para {C['erro']*1e6:.1f} uV — {B['erro']/C['erro']:.1f} vezes melhor.")
    log("   Tem ainda duas vantagens reais que o modulo pronto nao tem:")
    log("     - saida REGULADA (1,3 % contra 8 a 15 % de regulacao de carga),")
    log("       o que dispensa o LDO de baixo ruido posterior;")
    log(f"     - repouso de {C['repouso']:.1f} mA contra {B['repouso']:.1f} mA, que quase dobra a autonomia.")
    log("")
    log(f"   Mas custa US$ {C['custo']:.2f} contra US$ {B['custo']:.2f} — um agio de "
        f"US$ {C['custo']-B['custo']:.2f}")
    log(f"   sobre uma lista de materiais de US$ 21,59. E {(C['custo']-B['custo'])/21.59*100:.0f} % a mais no no inteiro")
    log("   para reduzir um erro que o filtro SINC3 do conversor ja anula.")
    log("")
    log("2. O ERRO QUE SE ESTA COMPRANDO JA ERA ANULADO")
    log("-" * 100)
    log(f"   Tanto os {B['erro']*1e6:.0f} uV quanto os {C['erro']*1e6:.1f} uV sao um tom em 60 Hz.")
    log("   O SINC3 do ADS122C04 a 20 amostras por segundo tem nulos em todos os")
    log("   multiplos de 20 Hz. Os dois somem dentro do conversor, antes da")
    log("   banda de medicao. Pagar 5x menos erro em algo ja anulado nao compra")
    log("   desempenho — compra margem para o caso de o agressor nao ser so a")
    log("   rede, que e uma apolice legitima, mas cara.")
    log("")
    log("3. A OPCAO D INVERTE O PROBLEMA — E E A QUE RESOLVE")
    log("-" * 100)
    log("   As opcoes B e C isolam o analogico do digital DENTRO da placa, para")
    log("   depois deixar o digital preso ao terra do PC pelo cabo USB. A")
    log("   opcao D corta o vinculo na origem: isola-se o SERIAL, e a placa")
    log("   inteira continua flutuando como se estivesse no campo.")
    log("")
    log(f"   Erro resultante: {D['erro']*1e6:.1f} uV — o mesmo do no em bateria (roteiro 11),")
    log(f"   porque e exatamente a mesma condicao. Contra {A['erro']*1e6:.0f} uV com o USB nu.")
    log(f"   Custo: US$ {D['custo']:.2f}.")
    log("")
    log(f"   E {A['erro']/D['erro']:.1f} vezes melhor que nao isolar nada, por "
        f"{D['custo']/B['custo']*100:.0f} % do custo da opcao B")
    log(f"   e {D['custo']/C['custo']*100:.1f} % do custo da opcao C.")
    log("")
    log("   MAS REGISTRE-SE COM CLAREZA, para que a recomendacao nao seja lida")
    log("   como sendo o que nao e: **a opcao D e a PIOR das tres no erro de")
    log(f"   rede** — {D['erro']*1e6:.0f} uV contra {B['erro']*1e6:.0f} uV de B e {C['erro']*1e6:.1f} uV de C.")
    log("   Ela e {:.1f}x pior que B e {:.0f}x pior que C nesse quesito.".format(
        D['erro']/B['erro'], D['erro']/C['erro']))
    log("")
    log("   A recomendacao de D nao se apoia em ela ser mais precisa. Apoia-se")
    log("   em tres fatos: o erro que ela deixa continua sendo um tom em 60 Hz")
    log("   que o SINC3 anula; ela custa entre 2 e 7 % das alternativas; e ela")
    log(f"   nao paga o repouso do isolamento de potencia, o que multiplica a")
    log(f"   autonomia por {(ANALOGICO_MA+B['repouso'])/ANALOGICO_MA:.0f}. Se o agressor NAO for apenas a rede — se")
    log("   houver energia abaixo de 10 Hz que o SINC3 nao remova — a ordem se")
    log("   inverte e C passa a ser a escolha certa, ao preco declarado.")
    log("")
    log("   Duas condicoes para que D funcione, e ambas sao de projeto:")
    log("     (i)  o no NAO pode tirar alimentacao do USB — tem de rodar da")
    log("          propria bateria enquanto o serial esta ligado;")
    log("     (ii) o lado do PC do isolador precisa de alimentacao propria, que")
    log("          vem do proprio adaptador USB-serial.")
    log("")
    log("4. E SE O ISOLADOR FICAR FORA DA PLACA?")
    log("-" * 100)
    log("   Levando o raciocinio adiante: um adaptador USB-serial isolado e")
    log("   equipamento de BANCADA, nao item de lista de materiais. Um por")
    log("   laboratorio, nao um por no. Nesse arranjo o custo por unidade")
    log("   fabricada e ZERO, e a placa nao carrega nem o encapsulamento.")
    log("")
    log("   A escolha entre embarcar o ISO7721 e usar um adaptador externo")
    log("   depende de quantos nos serao construidos: embarcado custa")
    log(f"   US$ {D['custo']:.2f} por no; externo custa uma vez so.")
    log("")

    # ------------------------------------------------------------------
    log("=" * 100)
    log("IMPACTO NA AUTONOMIA")
    log("=" * 100)
    log("")
    log(f"{'opcao':<34s}{'consumo analogico':>20s}{'autonomia 2,5 Ah':>20s}")
    log("-" * 100)
    for o in OPCOES:
        tot = ANALOGICO_MA + o["repouso"]
        log(f"{o['cod']}) {o['nome']:<31s}{tot:>17.2f} mA"
            f"{CELULA_MAH/tot/24:>16.1f} dias")
    log("")
    log("  O isolamento de potencia — em qualquer das duas formas — custa entre")
    log("  dez e vinte vezes o consumo do circuito que protege. As opcoes A e D")
    log("  nao tem esse custo porque nao isolam potencia nenhuma.")
    log("")
    log("=" * 100)
    log("VEREDITO")
    log("=" * 100)
    log("")
    log("  O ADM3260 e o melhor isolador dos tres e nao vale a pena aqui. O agio")
    log(f"  de US$ {C['custo']-B['custo']:.2f} compra 5 vezes menos de um erro que o proprio")
    log("  conversor ja anula, e o beneficio real que ele traz — saida regulada")
    log("  e metade do repouso — e menor que o beneficio de simplesmente nao")
    log("  isolar potencia.")
    log("")
    log("  A recomendacao e a opcao D: manter a placa em bateria, sem isolacao")
    log("  de potencia, e isolar o serial com um ISO7721 de US$ 0,24 — ou, se o")
    log("  numero de nos for pequeno, com um adaptador USB-serial isolado de")
    log("  bancada, a custo zero por unidade.")
    log("")
    log("  Isso preserva o uso do serial USB, que era a exigencia, mantem o erro")
    log(f"  de rede em {D['erro']*1e6:.0f} uV e devolve a lista de materiais os US$ 3,50 da")
    log("  cadeia de isolacao de potencia, alem de multiplicar a autonomia por")
    log(f"  {(ANALOGICO_MA+B['repouso'])/ANALOGICO_MA:.0f}.")

    open(os.path.join(OUT, "18_opcoes_isolacao.txt"), "w",
         encoding="utf-8").write("\n".join(L))
    print("\ngravado: 18_opcoes_isolacao.txt")
