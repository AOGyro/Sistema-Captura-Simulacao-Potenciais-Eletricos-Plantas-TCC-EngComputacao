# Esquemático hierárquico do PMI (KiCad) — o que é, como abrir e por que cada peça

Criado em 2026-09-27. Projeto: `PMI_Hierarquico.kicad_pro` (abra no KiCad 10).
PDF pronto para olhar sem abrir o KiCad: `PMI_Hierarquico.pdf` (8 páginas).

## Em uma frase

É o circuito inteiro do TCC dividido em **7 folhas**, uma por bloco do diagrama
de blocos (`Kicad_Project/diagrama_blocos`), com **o código LCSC escrito em cada
peça** e, em cada folha, **uma tabela com as alternativas LCSC** e o motivo da
escolha.

## Situação

| verificação | resultado |
|---|---|
| ERC (verificação elétrica do KiCad) | **0 erros**; 3 avisos iguais (explicados abaixo) |
| Netlist conferida pino a pino (`verifica.py`) | **49 malhas, 0 divergências** |
| Peças na BOM | 72 peças, **US$ 26,51** no preço unitário da LCSC (sem PCB, montagem, eletrodos, tampa e clipes) |

Os projetos antigos (`PMI_Completo`, `producao/`, `PMI_Frontend`) **não foram
mexidos**.

## As 7 folhas

| pág. | folha | blocos | o que tem |
|---|---|---|---|
| 1 | raiz | — | o diagrama de blocos: 7 caixas ligadas por fios |
| 2 | entrada | S1 | 3 conectores P2, 100 kΩ, BAV199, 1 kΩ, 1 MΩ da referência |
| 3 | amplificador | S2, S3 | INA333 (G = 11), RG 2 × 4,99 k, MCP6002 (VREF e eletrodo de referência) |
| 4 | conversor | S4 | ADS122C04 ligado direto no INA333 (filtragem só digital) |
| 5 | fonte_analogica | A6, A7 | filtro LC 47 µH / 47 µF e TLV70433 (+3V3A = 3,30 V) |
| 6 | barreira | S5, A5 | ISO1540 (dados) e B0305S (energia, entrada no +3V3), com os pull-ups |
| 7 | energia | A1–A4 | painel, TVS, MCP73871, bateria, AP2112K (+3V3) |
| 8 | mcu_radio | S6 | ESP32-C3, módulo LoRa, USB-C de gravação, botões, antena |

Numeração da cadeia de sinal (atualizada em 27/09): S1 entrada, S2 INA333,
S3 VREF/RLD, S4 ADS122C04, S5 ISO1540, S6 ESP32 + rádio. Alimentação
(atualizada em 29/09): A1 painel, A2 carregador, A3 bateria, A4 AP2112K,
A5 B0305S, A6 filtro LC, A7 TLV70433. Os roteiros de simulação em `03_Simulacao/blocos` ainda usam os
nomes antigos (`S4_S5_filtro_conversor`, `S6_isolador_i2c`).

Terras: folhas 2 a 5 usam **GNDA**; 7 e 8 usam **GND**; só a *barreira* tem os
dois, um de cada lado do isolador. Eles nunca se ligam.

## Como ler cada folha

- **Referência** (R201, U301...): o primeiro número é a folha. R201 é o
  primeiro resistor da folha 2. O KiCad exige que nenhuma referência se repita
  no projeto inteiro.
- **Texto verde em itálico** acima da peça (RG1, Rin, COUT...): o nome da peça
  na explicação da folha. Serve de ponte entre o texto e o desenho.
- **Código roxo** abaixo do valor (C19450...): o código LCSC da peça
  escolhida. Com ele você acha a peça em lcsc.com ou na JLCPCB.
- Campos escondidos em cada peça (duplo clique para ver): `MPN`,
  `Fabricante`, `Preco_USD` e **`Motivo`** (por que essa peça e esse valor).
- À direita de cada folha: a explicação do bloco e a tabela
  **ALTERNATIVAS LCSC** (`>>` marca a escolhida).

## Por que cada valor (resumo; o detalhe está em cada folha)

**Entrada (S1)**
- R1/R2 = **100 kΩ**: limitam a corrente de falta a 50 µA; 1 MΩ somava 29 % ao
  ruído, 100 kΩ soma 3,3 % (roteiro 15).
- **BAV199**: fuga de picoampères. Um 1N4148 fuga nanoampères, e essa corrente
  vira erro de tensão no eletrodo.
- R4/R5 = **1 kΩ** (novo, pedido pela simulação S1): numa descarga de 8 kV a
  corrente no pino do INA333 chegava a 12,4 mA (limite 10 mA).
- R3 = **1 MΩ** no eletrodo de referência: fora do caminho diferencial, então
  o ruído dele é rejeitado pelo INA333.
- Conector **PJ-320D** (SMD): P2 3,5 mm por US$ 0,054, contra US$ 0,145 do
  PJ-320A da BOM antiga.

**Amplificador (S2, S3)**
- **G = 1 + 100 k / 9,98 k = 11,02**. Não mais que isso porque o eletrodo tem
  até ~10 mV de tensão própria (meia-célula); com G = 101 a saída saturava.
- RG dividido em **2 × 4,99 k** para ter acesso ao modo comum (VCM).
- VREF = 1,65 V: divisor **100 k / 100 k** (16,5 µA) + **1 µF** (filtro de 3,2 Hz)
  + seguidor.
- Eletrodo de referência ativo: ganho −10 (**Rf 1 M / Rin 100 k**). **Cf 1,5 nF
  não montado** (pedido da simulação S3), com o lugar reservado na placa.
  Para voltar ao circuito que foi simulado na monografia (seguidor de VREF),
  basta não montar o Rin.

**Conversor (S4)**
- **Sem filtro RC analógico** (decisão do autor): a saída do INA333 entra direto
  no AIN0 e o VREF no AIN1. A filtragem é toda digital: o SINC3 do ADC e depois
  o filtro em software, que é reversível.
- Tirar o RC não cria problema: com o PGA ligado as entradas do ADC são de alta
  impedância (o INA333 não precisa segurar "coice" de carga); sem capacitor na
  saída do INA333 não há risco de oscilação; e o ADC amostra internamente a
  256 kHz, onde o INA333 com G = 11 (banda de ~35 kHz) já não passa nada.
- **ADS122C04**: I²C, então a barreira só precisa de 2 canais. SINC3 a 20 SPS
  anula 60 Hz. Referência interna de 2,048 V (o REF3033 saiu).
- Endereço I²C 0x40 (A0 = A1 = GNDA). DRDY sem ligação: o ESP32 pergunta pelo
  I²C. Firmware: **PGA = 4**.

**Fonte analógica (A6, A7)**
- LC **47 µH + 47 µF**: corte em 3,39 kHz, −72 dB em 220 kHz. Sem resistor de
  amortecimento: a resistência do próprio indutor TDK (1,64 Ω, maior que
  √(L/C) = 1 Ω) já tira o pico de ressonância (simulação A6_A7_A8). O 1 Ω saiu.
- **TLV70433** (TI, C94917, US$ 0,116): 3,3 V fixo, então **+3V3A = 3,30 V**.
  Foi o mais equilibrado no benchmark de desempenho, dissipação, ruído e preço
  (roteiro `A8_benchmark_reguladores`): entrada até 24 V, consumo próprio de
  3,2 µA e estável com 1 µF. Substituiu o LT3042 (US$ 1,35 e 2,7 mA de consumo
  próprio). RSET e CSET saíram; COUT ficou em **4,7 µF**.
- **Cuidado com a pinagem**: no SOT-23-5 o TLV704 é 1 GND, 2 IN, 3 OUT,
  4/5 NC. É diferente do AP2112K e da maioria dos LDOs, por isso ganhou um
  símbolo próprio (`PMI.kicad_sym`).

**Barreira (S5, A5)**
- **ISO1540** da TI no lugar do ISO1541 Tokmas (sem estoque): mesma pinagem,
  US$ 0,95.
- Pull-ups: **2,2 k** no lado do ADC (roteiro `S6_isolador_i2c`) e **4,7 k** no lado do ESP32.
- **B0305S** agora é alimentado pelo **+3V3 do AP2112K** (o HT7333 dedicado
  saiu). CIN e COUT de **10 µF**, conforme a tabela 1 do datasheet Mornsun
  (a BOM antiga tinha 4,7 µF, que é o valor para entrada de 5 V).

**Energia (A1–A4)**
- **SMAJ5.0A**: conduz a partir de 6,4 V; o MCP73871 aguenta 7 V.
- **MCP73871**: VPCC 261 k / 100 k = 4,44 V (a simulação A2 mostrou que perto
  de 4,40 V o painel entrega mais que nos 4,93 V antigos; 258 k não é valor
  comercial, 261 k é o mais próximo da série E96); PROG1 2 k = 500 mA; PROG3 20 k =
  50 mA de término; THERM 10 k fixo (troque por NTC 10 k se a bateria ficar ao
  sol); SEL e CE no IN; PROG2 e TE no GND.
- **AP2112K** (600 mA) alimenta o ESP32, o LoRa e a entrada do B0305S. O
  HT7333 saiu: o pulso do rádio que chega ao B0305S é barrado pelo filtro LC e
  pelo TLV70433 antes de chegar ao VREF.
- **Novo**: VBAT_S (divisor 1 M / 1 M → ADC do ESP32, 2 µA) e STAT (estado da
  carga, pull-up 100 k). Ajudam a decidir a tensão de corte (pendência 9.31).

**MCU e rádio (S6)**
- Pinos do ESP32-C3 escolhidos para fugir dos pinos de *strapping*: IO0 = DIO0,
  IO1 = RESET do LoRa, IO3 = VBAT_S, IO4–IO7 = SPI, IO8 = SDA, IO2 = SCL (os
  pull-ups do I²C mantêm IO8 e IO2 em nível alto na partida), IO9 = BOOT,
  IO10 = STAT, IO18/19 = USB.
- **Mudança do HANDOFF**: DIO0 saiu do IO2 e foi para o IO0, porque o IO2 é
  pino de *strapping* e o DIO0 fica em nível baixo quando o rádio reinicia.
- **USB-C** para gravar (USB nativo do ESP32-C3). O VBUS não alimenta a placa:
  para gravar, a bateria precisa estar ligada.
- **LoRa em módulo** (LoRa1276-C1-915, NiceRF, com certificação FCC) em vez do
  SX1276 solto. O chip solto sai US$ 1,70 mais barato, mas pede cristal, cerca
  de 15 peças de RF e trilha de 50 Ω. Essa era a decisão 9.7 em aberto; se
  preferir o chip, é só trocar a peça U702.

## Leitura do estado da bateria (SOC) a cada 10 s

O hardware já serve para isso, sem nenhuma peça nova:
- **VBAT_S no IO3** do ESP32-C3 (ADC1_CH3). O divisor R606/R607 é de 1 MΩ / 1 MΩ,
  então **VBAT = 2 × tensão no pino** (3,0–4,2 V vira 1,5–2,1 V).
- **Consumo: 2,1 µA fixos.** Numa bateria de 2,5 Ah isso é menos de 1 % por ano,
  então não precisa de MOSFET para ligar e desligar o divisor. O MOSFET custaria
  mais peças para economizar quase nada.
- **C603 (100 nF)** no pino segura a tensão enquanto o ADC mede (o ADC "puxa"
  uma carguinha a cada amostra). Constante de tempo de 50 ms: depois de acordar,
  esperar 250 ms antes da 1ª leitura.
- O SOC sai da tensão: medir com o rádio parado e usar uma tabela tensão→SOC.
  Se um dia precisar de SOC mais preciso, existe o CI "medidor de combustível"
  MAX17048 (C2682616, US$ 2,20, I²C), mas ele estoura ainda mais o orçamento.

## Diferenças em relação à `02_Hardware/bom/bom_verificada.csv`

| item | BOM verificada | aqui | motivo |
|---|---|---|---|
| R4, R5 1 kΩ | — | C21190 | simulação S1 (ESD) |
| Cf 1,5 nF | montado (opção) | DNP | simulação S3 |
| RP1, RP2 (lado ADC) | 4,7 kΩ | 2,2 kΩ C25879 | roteiro S6_isolador_i2c |
| filtro RC (Raa 16 kΩ C4210, Caa 1 µF C28323) | montado | retirado | decisão do autor: filtragem só digital |
| CIN do B0305S | 4,7 µF | 10 µF C15850 | tabela 1 do datasheet |
| COUT do B0305S | — | 10 µF C15850 | tabela 1 do datasheet |
| J1–J3 | PJ-320A C2884926 | PJ-320D C431535 | mais barato, SMD, footprint no KiCad |
| SX1276 | chip C80171 | módulo C3001531 | RF pronta (decisão 9.7) |
| R de amortecimento 1 Ω | C131397 | retirado | simulação A6 (a DCR do indutor basta) |
| LDO da ilha analógica | LT3042 Tokmas C49383092 + RSET + CSET | TLV70433 C94917 | benchmark de reguladores |
| LDO da entrada do B0305S | HT7333 C347191 + 2 capacitores | retirado | B0305S ligado no +3V3 do AP2112K |
| RVPCC1 | 301 kΩ C23026 | 261 kΩ C23011 | simulação A2 (4,40 V) |
| novos | — | USB-C, 2 botões, RC do EN, serial, U.FL, divisor VBAT_S, pull-up STAT, desacoplamentos | peças que faltavam para a placa funcionar |

## Avisos que ficaram e pendências

- **3 avisos do ERC "lib_symbol_mismatch" no MCP6002**: é só o KiCad dizendo que
  a cópia do símbolo guardada no arquivo foi escrita num formato diferente da
  biblioteca. Não mexe em nenhuma ligação. Se quiser zerar: no KiCad,
  Ferramentas → Atualizar símbolos da biblioteca.
- **Clipes e tampa da blindagem** (KH-PBJ-391010) ficam para o layout da PCB.
- **Footprint do B0305S**: usei o do TRACO TME (mesmo SIP-4 de 11,6 × 6,0 mm,
  passo 2,54). Confira a serigrafia quando fizer o layout.
- O layout dos fios foi feito pelo gerador. Dá para arrastar as peças no KiCad
  à vontade, mas se rodar `gera.py` de novo, ele **sobrescreve** as folhas.

## Como regerar

```
cd Tcc\Kicad_Project\hierarquico
python verifica.py
```

Isso gera as 8 folhas, roda o ERC, exporta netlist, PDF e BOM e confere a
netlist. Arquivos: `folhas.py` (peças e ligações de cada folha), `pecas.py`
(códigos LCSC e alternativas), `motor.py` (desenha fios e rótulos na grade),
`gera.py` (raiz e exportações), `_pesquisa/` (consulta à LCSC de 27/09/2026 e
datasheets baixados).

## Glossário

- **Folha hierárquica**: um pedaço do esquemático que aparece como uma caixa
  na folha principal (a raiz). Clique duas vezes na caixa para entrar.
- **Rótulo hierárquico**: o "furo" por onde um fio sai da folha e aparece
  como pino na caixa da raiz.
- **Símbolo de alimentação** (+3V3A, GND...): todo símbolo com o mesmo nome é
  ligado automaticamente, em qualquer folha.
- **PWR_FLAG**: bandeirinha que avisa o ERC "esta malha tem fonte de energia".
- **ERC**: verificação automática do KiCad (pino solto, duas saídas juntas...).
- **Netlist**: a lista de "quem está ligado com quem" que o KiCad tira do
  desenho. É ela que vai para a PCB.
- **Footprint**: o desenho das ilhas de solda da peça na placa.
- **DNP** (*do not populate*): a peça tem lugar na placa, mas não é montada.
- **Código LCSC** (C####): número da peça na loja LCSC / montadora JLCPCB.
- **MPN**: o part number do fabricante.
- **Pull-up**: resistor que puxa uma linha para a alimentação quando ninguém
  está falando nela (o I²C precisa disso).
- **Strapping**: pinos que o ESP32 lê no instante em que liga para decidir como
  vai partir. Não podem estar no nível errado nessa hora.
- **Grampeamento / diodo de clamp**: diodo que segura a tensão dentro de uma
  faixa segura, desviando o excesso para o terra ou para a alimentação.
- **ESD**: descarga eletrostática, o "choquinho" de quando você encosta em algo.
- **Modo comum**: a parte do sinal que chega igual nos dois eletrodos (quase
  sempre interferência da rede). O amplificador de instrumentação ignora.
- **Right-leg drive / eletrodo de referência ativo**: devolver o modo comum
  invertido para a planta, para cancelar parte da interferência.
- **PGA**: amplificador de ganho programável dentro do ADC.
- **SINC3**: o filtro digital dentro do ADS122C04.
- **LDO**: regulador linear (entra tensão maior, sai tensão fixa e limpa).
- **Power path**: o carregador alimenta o circuito e carrega a bateria ao mesmo
  tempo.
- **VPCC**: limite de tensão do painel; abaixo dele o carregador reduz a carga
  para o painel não "desabar".
- **TVS**: diodo que corta picos de tensão.
- **Isolação galvânica**: dois circuitos sem nenhum fio de cobre entre eles; a
  energia passa por transformador e os dados pelo isolador.
- **U.FL**: conectorzinho de antena.
