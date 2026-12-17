# Gêmeo digital da interface planta–máquina

Simulação em tempo real, em 3D, da planta, dos estímulos e da cadeia de
medição projetada na monografia. A planta não é um vídeo: o sinal que aparece
no osciloscópio é calculado a cada milissegundo por um modelo de
eletrofisiologia vegetal, e passa pela mesma cadeia do Capítulo 3 (eletrodo de
Randles, INA333, filtro de 10 Hz, ADS122C04 com SINC³ a 20 amostras por
segundo).

## Instalação

Na máquina da apresentação (Windows, Python 3.10 ou superior):

```
instalar.bat
```

Ele cria um ambiente virtual em `.venv`, instala as dependências e roda a
verificação da máquina. Para conferir depois, a qualquer momento:

```
.venv\Scripts\python verifica_maquina.py
```

A verificação diz qual qualidade usar e, em notebook com duas placas de vídeo,
avisa se o Windows entregou a GPU integrada em vez da dedicada.

## Execução

```
executar.bat                      (qualidade média)
executar.bat --qualidade baixa    (máquina mais fraca)
executar.bat --qualidade alta --largura 1920 --altura 1080
```

Requisito gráfico: OpenGL 3.3. Funciona tanto na Intel UHD quanto na GTX 1650.

## Controles

| Ação | Tecla |
|---|---|
| Andar | W A S D, **Shift** corre |
| Subir / descer | Espaço / **Q** |
| Olhar | mouse (cursor preso na janela) |
| Soltar o cursor e mantê-lo solto | **Esc** (ou **M**); um clique na cena prende de novo |
| Soltar o cursor momentaneamente | segurar **Ctrl** |
| Ferramenta de medida | **1** dedo, **2** ponta de prova, **3** bastão plástico |
| Ferramenta de evento | **4** sacudir, **5** molhar a terra, **6** arrancar folha, **7** isqueiro, **8** taser |
| Usar a ferramenta no ponto apontado | botão esquerdo |
| Girar a câmera com o cursor solto | botão direito segurado |
| Prender o eletrodo no ponto apontado | botão do meio |
| Chama (atalho pela cruz) | **F** |
| Choque elétrico (150 µA/cm², o limiar) | **E** |
| Corte | **X** |
| Alvo de temperatura / luz / vento / umidade | **T** / **L** / **V** / **U** (com Shift, diminui) |
| Gaiola de Faraday | **G** |
| Escala vertical do osciloscópio | **Z** e **C**; **B** volta ao automático |
| Regenerar a planta | **R** |
| Pausar | **Tab** |
| Sair | **Shift+Esc** (ou o X da janela) |

As ferramentas de evento (4 a 8) soltam o cursor sozinhas: com uma delas na
mão você aponta clicando, e não pela cruz do centro. Para girar a câmera sem
largar a ferramenta, segure **Ctrl** ou o **botão direito**.

Enquanto o cursor está solto aparece um aviso no alto da tela, as barras do
painel **AMBIENTE** aceitam clique e arraste, e o mouse não gira mais a câmera.
Clicar em qualquer ponto da cena — fora dos painéis — prende o cursor outra vez.
Por isso o Esc não fecha mais o programa: quem fecha é **Shift+Esc**.

As barras do painel **AMBIENTE** têm duas colunas: a azul é o **alvo** e a
laranja é a **taxa de variação**. A planta responde à variação, não ao valor:
um resfriamento rápido dispara potencial de ação, enquanto o mesmo resfriamento
lento só desloca a linha de base.

## As cinco ferramentas de evento

Cada uma tem duas metades: o que acontece na fisiologia e o que se vê na tela.

| Ferramenta | O que faz no modelo | O que se vê |
|---|---|---|
| Sacudir a planta | canais mecanossensíveis em todos os segmentos, com peso pela altura: as pontas chegam ao limiar, a base não — e o AP que nasce lá se espalha pela planta | a planta verga e oscila a 1,7 Hz, com inércia, assentando em uns 6 s |
| Molhar a terra | a umidade sobe até o novo alvo e sai da raiz uma onda hidráulica lenta (2 cm/s); o turgor hiperpolariza um pouco antes da deriva | a terra do vaso escurece e fica reflexiva, e a folhagem ganha um verde mais vivo |
| Arrancar uma folha | ferimento no ramo que a sustentava: VP forte com AP junto, e a folha sai do circuito elétrico | a folha se solta, amarelece, cai no vaso e rebrota 18 s depois, crescendo da base |
| Isqueiro | dose térmica que acumula enquanto o botão fica preso; cada dose completa lança uma nova onda de VP | brasa alaranjada piscando no ponto e carbonização que avança e fica, inclusive nos vizinhos que a chama lambe |
| Taser | 400 µA/cm² por 250 ms, bem acima do limiar do modelo (150 µA/cm² por 250 ms; 70 não dispara nada) | faísca azulada no ponto e nos segmentos a menos de 12 cm, apagando em 0,25 s |

O ruído de rede só entra enquanto a ferramenta está em contato: a mão que
sacode ou arranca acopla como o dedo, o isqueiro como a ponta de prova
enquanto está encostado, e regar não acopla nada.

## O que as três ferramentas mudam

| Ferramenta | Ruído de rede | Sinal |
|---|---|---|
| Dedo | máximo: o corpo é uma antena de 60 Hz (1.467 µVrms, o valor medido na Seção 5.6) | estimula mecanicamente onde toca |
| Ponta de prova na mão | mesmo acoplamento de rede | mede onde a ponta encosta; num ramo não estimulado o sinal chega atenuado e atrasado |
| Bastão plástico | 25 vezes menor: a mão fica fora do caminho | o mais limpo dos três |

A tecla **G** liga a gaiola de Faraday e reduz o acoplamento mais 25 vezes, o
que reproduz na tela o resultado da Seção 4.2.1.

## O modelo de planta

Cada segmento de ramo é uma célula excitável. O mecanismo é o da Seção 2.1:

1. a despolarização abre canais de Ca²⁺;
2. o Ca²⁺ citosólico abre canais de Cl⁻ e inibe a H⁺-ATPase — é esse par que
   produz a despolarização grande;
3. canais de K⁺ lentos repolarizam;
4. enquanto o Ca²⁺ não é removido, a célula fica refratária.

Duas escolhas vêm de Sukhov et al. (2011): a H⁺-ATPase é **eletrogênica**
(potencial de equilíbrio ΔG_ATP/F + E_H ≈ −575 mV, que é o que mantém a célula
em −155 mV), e o potencial de membrana é resolvido na **forma estacionária**,
com os vizinhos entrando na mesma equação — sem isso o passo de integração
teria de ser de microssegundos.

O potencial de variação não é um potencial de ação que viaja: é uma onda
hidráulica pelo xilema, que perde amplitude com a distância e, ao chegar,
inibe a bomba e despolariza lentamente.

### O que o modelo entrega (medido em `testa_fisiologia.py`)

| Grandeza | Modelo | Literatura / monografia |
|---|---|---|
| Potencial de repouso | −153 mV | −120 a −180 mV |
| Amplitude do AP (intracelular) | ~170 mV | 50 a 100 mV (Seção 2.2); até ~150 mV em espécies de repouso muito negativo |
| Duração do AP | 1,3 s | 1 a 2 s |
| Velocidade de propagação | 0,7 a 1,2 m/s | 1 a 2 m/s (Seção 2.2) |
| AP no eletrodo | 7,5 mV | 8 mV no sinal sintético do Capítulo 3 |
| VP: largura | ~50 s | dezenas de segundos |
| Limiar | existe (força 0,4 não dispara; 0,6 dispara) | tudo-ou-nada |

### Simplificações declaradas

* fluxos passivos por lei de Ohm, não pela equação de Goldman-Hodgkin-Katz;
* só o Ca²⁺ citosólico é dinâmico; K⁺, Cl⁻ e H⁺ ficam fixos;
* sem difusão de íons pelo apoplasto;
* um nó por segmento de ramo, não uma malha de células de 100 µm;
* a amplitude intracelular do AP fica acima da faixa citada na Seção 2.2;
* a placa do front-end é uma representação: o projeto tem esquemático, não
  layout de PCB, então os blocos são posicionados por aproximação;
* o balanço da sacudida é um modo único de 1,7 Hz amortecido, não uma análise
  modal da haste;
* a carbonização e a rebrota em 18 s são tempos de cena, escolhidos para caber
  numa apresentação: a planta real levaria semanas.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `fisiologia.py` | modelo elétrico da planta |
| `planta.py` | L-system: gera a malha 3D e o grafo elétrico |
| `aquisicao.py` | eletrodo, amplificador, filtro, conversor, ruído e rede |
| `render.py` | OpenGL 3.3: câmera, shaders, cena |
| `hud.py` | osciloscópio, barras do ambiente, inventário |
| `app.py` | laço principal, entrada do teclado e do mouse |
| `testa_fisiologia.py` | mede o modelo e compara com a literatura |
| `testa_entrada.py` | confere o cursor, as barras e a câmera sem abrir janela |
| `testa_eventos.py` | aplica as cinco ferramentas de evento e confere resposta e animação |
| `roteiro_demo.py` | captura uma imagem sem abrir janela (para figuras) |
| `captura_eventos.py` | grava `eventos.png`: painel com os quatro efeitos |
| `verifica_maquina.py` | confere a máquina e recomenda a qualidade |

## Referências do modelo

* SUKHOV, V.; NERUSH, V.; ORLOVA, L.; VODENEEV, V. Simulation of action
  potential propagation in plants. *Journal of Theoretical Biology*, v. 291,
  p. 47-55, 2011. DOI: 10.1016/j.jtbi.2011.09.019.
* Modelo Hodgkin-Huxley de potencial de ação vegetal (condutâncias e
  potenciais de equilíbrio), arXiv:2512.15236.
* Demais parâmetros: Capítulos 2 a 5 desta monografia.
