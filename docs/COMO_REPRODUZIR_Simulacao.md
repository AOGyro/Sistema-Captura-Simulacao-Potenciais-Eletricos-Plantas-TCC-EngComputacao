# Simulação por bloco — como foi feita, como repetir, e por que cada peça

Pasta: `03_Simulacao/blocos/` · Montado em 27/09/2026 · Rede elétrica: **220 V / 60 Hz** (Goiânia)

Este documento explica, em linguagem simples, como cada simulação foi montada, como
rodar de novo e de onde saiu cada número. Os termos técnicos estão no **glossário**
no fim. Os roteiros antigos (`03_Simulacao/scripts/00–16`) continuam valendo como
histórico; esta pasta é a rodada nova, um roteiro por bloco do circuito.

---

## 1. Como rodar

1. Precisa do Python 3.11 com `PySpice`, `numpy`, `scipy` e `matplotlib`, e do
   KiCad 10 instalado (o simulador ngspice vem dentro dele).
2. Abra um terminal na pasta `03_Simulacao/blocos` e rode:

```bash
python roda_tudo.py
```

3. Leva menos de um minuto nesta máquina (conferido em 29/09). Cada roteiro grava um relatório em `resultados/` e as
   figuras em `figuras/`. Também dá para rodar um bloco só, ex.: `python S2_amplificador.py`.

**Onde fica cada coisa**

| arquivo | o que tem |
|---|---|
| `comum/parametros.py` | **todos os números**, cada um com a fonte ao lado: `[DS]` datasheet, `[BOM]` lista de peças conferida, `[HIP]` hipótese declarada, `[CALC]` conta |
| `comum/modelos.lib` | modelos comportamentais (INA, amp-op, LDO, conversor isolado, painel solar) |
| `comum/ambiente.py` | liga o PySpice ao ngspice do KiCad, opções numéricas, funções de ruído e relatório |
| `S1_…` a `S5_…` | cadeia de sinal (numeração da monografia) |
| `A1_…` a `A6_A7_A8_…` | cadeia de alimentação |
| `SISTEMA_completo.py` | o circuito inteiro, da planta ao número de 24 bits |
| `_substituidos/` | versões antigas trocadas (ficam só como registro) |

---

## 2. Como a simulação foi montada (o "clone digital")

**Ferramenta.** PySpice 1.5 (a ponte em Python) + ngspice 46 (o simulador SPICE que vem
com o KiCad 10). Cada roteiro monta o circuito em texto SPICE, roda as análises e faz as
contas em Python.

**Modelos dos chips.** Sempre que o fabricante publica um modelo que roda no ngspice,
ele foi usado. Foi o caso do **MCP6002** (modelo oficial da Microchip, `MCP6001_MM_G`,
baixado em 27/09/2026). O modelo oficial do **INA333** (TI) foi testado de novo e
**não roda** no ngspice (ponto de operação errado, 1,570 V em vez de 1,661 V, e o
transiente aborta em 3,8 ms). Para ele e para as peças sem modelo publicado (LT3042
Tokmas, B0305S, HT7333, AP2112K) foram escritos **modelos comportamentais**: em vez
de copiar os transistores de dentro do chip, o modelo reproduz o que o chip faz, com
os números do datasheet (ganho, ruído, corrente de entrada, queda de tensão…).

Três cuidados que apareceram no caminho e estão documentados nos arquivos:

- O modelo oficial do MCP6002 dá **ruído absurdo** no ngspice (~10 V/√Hz): para ruído
  ele é trocado por um "gêmeo" comportamental com o ruído do datasheet (28 nV/√Hz).
  Para ponto de operação, resposta em frequência e transiente, vale o oficial.
- O modelo oficial usa a terra global como referência interna, o que não funciona
  numa **ilha que flutua**; no sistema completo entra o gêmeo comportamental.
- Os limites "duros" (min/max) fazem o ngspice travar; os modelos usam curvas suaves
  (tangente hiperbólica, "softplus") com a mesma inclinação no meio da faixa.

**Opções numéricas.** `gmin = 1e-15`, `abstol = 1e-16`, `vntol = 1e-9`,
`reltol = 1e-4` e `rshunt = 1e14 Ω`. O circuito tem correntes de femtoampères e
resistências de teraohms; as tolerâncias padrão arredondariam isso para zero. O
`rshunt` (1000× maior que a maior resistência real) só ajuda o cálculo a convergir e
mudou os resultados na 6ª casa (conferido).

**Ruído.** O ngspice só "enxerga" ruído de resistores e semicondutores. O ruído de
tensão de cada amplificador vira um resistor em série com a entrada, de valor
`R = en² / 4kT`. O ruído 1/f vem do número de catálogo "µVpp de 0,1 a 10 Hz", somado
em quadratura (conta em `comum/ambiente.py`).

**O sinal da planta.** O mesmo da Seção 3.7.6: potencial de ação de 8 mV em 30 s, trem
de 3 em 60 s, potencial de variação de 15 mV em 100 s e oscilação lenta de 0,005 Hz.

**O sistema completo não é um transiente de 180 s.** Com a ilha flutuando, o ngspice
precisou de passos de 1,6 µs: 0,5 s simulados levaram 147 s, e 180 s levariam ~15 h.
Como tudo opera na região linear (conferido pelo ponto de operação e pela amplitude de
modo comum), vale a **superposição**: o SPICE calcula, no circuito **inteiro**, o
ponto de operação, a resposta da planta até o conversor, a resposta da rede até o
conversor e o ruído; o Python soma as quatro respostas e passa pelo modelo do conversor.
Para circuito linear isso é exato.

---

## 3. Bloco a bloco: o que foi comparado e por que cada peça

Preços e códigos LCSC: `02_Hardware/bom/bom_verificada.csv` (conferida em 27/09/2026).

### S1 — Eletrodos, cabo e proteção (`S1_eletrodo_protecao.py`)

| decisão | opções testadas | resultado | por quê |
|---|---|---|---|
| diodo de proteção **BAV199** (onsemi BAV199LT1G, C145516) | nenhum, BAV199, BAS416, BAV99, 1N4148 | fuga típica → 52 µV de erro; 2 pF custam ~2 dB de CMRR | o 1N4148 e o BAV99 só garantem fuga de nA; no pior caso isso daria ~0,85 V de erro e derrubaria o CMRR para ~24 dB |
| resistor de proteção **100 kΩ** (C149504) | 0, 10 k, 47 k, 100 k, 330 k, 1 M | +3,5 % de ruído; falta de 5 V limitada a 50 µA | 1 MΩ somaria 30,5 % de ruído |
| **novo:** resistor de separação **1 kΩ** entre o BAV199 e o pino do INA | com e sem | ESD de 8 kV: 12,4 mA no pino sem ele, 0,35 mA com ele | sem ele o diodo interno do chip divide a corrente com o BAV199 |
| cabo **par trançado de 0,5 m** | (roteiro 14) | CMRR 54,6 dB | coaxial com malha no terra é o pior |

### S2 — Amplificador de instrumentação (`S2_amplificador.py`)

| decisão | opções | resultado | por quê |
|---|---|---|---|
| **INA333** (C19450) | INA333, INA350CDS, INA326, AD8237 | CMRR efetivo igual em todos (52,7 dB); ruído 0,727 µVrms (INA333), 0,98 (INA350), 1,07 (INA326) | o limite é o eletrodo, não o chip; decidiram ruído, preço e alimentação de 1,8 V |
| ganho **G = 11** (RG 10 kΩ; ou 2 × 4,99 kΩ para o RLD) | 11, 21, 31, 51, Monte Carlo de 20 000 montagens | G = 11 não satura em nenhuma dispersão; G = 31 satura 19 % com eletrodo ruim | o offset de meia-célula varia entre eletrodos; o ganho restante vem do PGA do conversor |

### S3 — VREF e acionamento do eletrodo de referência (`S3_referencia_rld.py`)

| decisão | opções | resultado | por quê |
|---|---|---|---|
| **MCP6002** (C7377) no seguidor de VREF | MCP6002 (oficial), TLV9002, OPA2333, LMV358 | ruído da medida igual em todos (0,727 µVrms) | o ruído de VREF entra igual no INA e no ADC e se cancela na diferença |
| **nunca** pôr capacitor direto em VREF | 0, 10 nF, 100 nF, 1 µF, com e sem 100 Ω | 10–100 nF direto dão 74–90 % de sobressinal | se precisar, 100 Ω em série resolve |
| RLD **sem Cf** (deixar o espaço na placa) | sem, 150 pF, 1,5 nF (projeto), 15 nF, ganho 100 | o Cf de 1,5 nF cria pico de +5,9 dB em ~376 Hz; sem Cf, < 1 dB | dois polos próximos (Cf e a capacitância da planta) |

### S4 — Conversor ADS122C04 (`S4_conversor_adc.py`)

**Sem filtro RC** (decisão do autor): AIN0 direto na saída do INA333, AIN1 em VREF.

| decisão | opções | resultado | por quê |
|---|---|---|---|
| **ADS122C04** (C2872338), 20 SPS | ADS122C04, ADS1220, ADS1115, ESP32-C3 interno, HX711 | ADS122C04 = ADS1220 no desempenho; ADS1115 rejeita só 16 dB em 60 Hz; ESP32 tem degrau de 55 µV; HX711 satura | o ADS122C04 fica pelo I²C (2 canais de isolação em vez de 4) |
| **PGA = 4** | 1, 2, 4, 8, 16 | cabe o pior eletrodo; +1,2 % de ruído | PGA 8 não comporta o offset |
| banda | — | **13,1 Hz** a 20 SPS [DS Tabela 12]; R6 (10 Hz) atendido | uma versão anterior supôs SINC³ e deu 5,2 Hz — estava errado |
| rejeição de 60 Hz | — | ≥ 80 dB garantidos [DS]; resíduo na leitura de ~39 nVpk | filtro FIR do próprio conversor |
| sem RC: aliasing perto de 256 kHz | com e sem RC | +2,2 % de ruído sem o RC | só a banda do INA333 (~32 kHz) atenua o ruído rebatido |

### S5 — Isolador de I²C (`S5_isolador_i2c.py`)

| decisão | resultado | por quê |
|---|---|---|
| **ISO1540DR** (C179739) | nível baixo do lado 1 (0,8 V máx) passa no ADS122C04 com 0,2 V de margem | o ISO1541 Tokmas estava sem estoque |
| DVDD do ADS122C04 **= 3,32 V** | em 2,5 V o I²C falha | VIL do ADS é 0,3 × DVDD |
| pull-up do lado do ADC: **2,2 kΩ** | 4,7 kΩ fica a 6 % do mínimo de 0,5 mA do isolador | 2,2 kΩ dá folga dos dois lados |

### A1 — Proteção do painel (`A1_protecao_painel.py`)

| decisão | resultado | por quê |
|---|---|---|
| **SMAJ5.0A** (MDD, C113952) fica, mas só contra surtos | com o painel de 1 W frio em aberto a entrada chega a 6,5–6,6 V; o TVS não traz para dentro dos 6,0 V | os 9,2 V de catálogo são a 43,5 A |
| **especificar o painel pelo Voc ≤ 5,6 V a 25 °C** | frio + céu limpo multiplicam o Voc por 1,074 | é o que mantém o MCP73871 dentro dos 6,0 V de operação |

### A2–A3 — Carregador MCP73871 e o pino VPCC (`A2_A3_carregador_vpcc.py`)

| decisão | resultado | por quê |
|---|---|---|
| divisor VPCC **261 k / 100 k (4,44 V)** | +25 % de carga média sobre o 301 k/100 k antigo; entrada sempre ≥ 0,24 V acima da bateria | num carregador **linear** a corrente do painel é a da bateria: colher perto de 4,9 V só vira calor. O VPCC serve para não deixar a entrada desabar (liga-desliga), não como MPPT |

### A4–A5 — Reguladores do lado digital (`A4_A5_reguladores_digitais.py`)

| decisão | resultado | por quê |
|---|---|---|
| **AP2112K-3.3** (C51118) | segura 3,3 V até a célula cair a ~3,4 V; afundamento < 50 mV no pulso do rádio | 600 mA de folga, queda baixa, barato |
| AMS1117 descartado | precisaria de 4,33 V na célula | ~1 V de queda |

### A6–A8 — Isolado, filtro LC e regulador da ilha (`A6_A7_A8_isolado_lc_ldo.py`)

| decisão | resultado | por quê |
|---|---|---|
| indutor **TDK NLCV32T-470K-EF** (C250235) **sem** o resistor de 1 Ω | Q 0,86–1,11, pico ≤ +1,9 dB | a resistência do fio (1,64 Ω) já amortece |
| 47 µF X5R em 5 V | corte sobe de 3,4 para 4,8–6,2 kHz; ondulação de 75 mVpp vira ~44 µVpp | ainda sobra muita margem |
| **HT7333 (A5) dispensável** | com ou sem ele o pulso do rádio chega à medida com < 1 nV | LC + regulador + cancelamento de VREF |
| **LT3042 sobredimensionado** | até um HT7333 deixa a medida limpa | trocar por AP2112K economiza US$ 1,18 e ~2 mA |

### Sistema completo (`SISTEMA_completo.py`)

| cenário | ruído da leitura | 60 Hz na leitura | observação |
|---|---|---|---|
| A — proposta (gaiola + ilha isolada + RLD sem Cf) | 0,83 µVrms | 39 nVpk | correlação 1,00000 com a planta; AP retido 99,9 % |
| B — sem RLD | 0,86 µVrms | 40 nVpk | com a ilha isolada o RLD quase não ajuda |
| C — terra comum (USB sem isolação) | 0,86 µVrms | 48 nVpk | funciona, com gaiola |
| D — sem gaiola | — | — | o conversor satura (611 mV contra 512 mV) |

Achado do sistema completo: com a ilha isolada, o caminho da rede até o sinal é a
capacitância **do cabo para a terra**; por isso o RLD, que só controla a planta em
relação à ilha, ajuda pouco nesse arranjo.

---

## 4. Hipóteses que ainda precisam de bancada

Estão marcadas `[HIP]` em `comum/parametros.py`. As que mais pesam:

- valores do eletrodo (Randles) e a diferença de 30 % entre eles;
- capacitância da rede à planta (20 pF sem gaiola, 0,2 pF com gaiola) e da planta à terra (100 pF);
- capacitância do cabo e dos pinos (9 pF de entrada é conservador; catálogo diz 3 pF);
- painel de 1 W genérico (nenhum painel está na BOM);
- curva de perda de capacitância do X5R em 5 V (30–50 %);
- banda do laço dos reguladores (não publicada);
- forma exata do filtro digital do ADS122C04 (a TI dá banda e rejeição, não os coeficientes).

---

## 5. Glossário

- **ADC (conversor analógico-digital):** transforma a tensão em número. Aqui, o ADS122C04, de 24 bits.
- **Aliasing (rebatimento):** quando o conversor amostra, sinais de frequência alta "aparecem"
  disfarçados de frequência baixa. Por isso se filtra antes ou se garante que não há nada lá.
- **AP / VP:** potencial de ação (rápido, segundos) e potencial de variação (lento, minutos) da planta.
- **Barreira de isolação:** o que separa eletricamente dois lados do circuito; só passa um
  pouquinho por capacitância (20 pF no B0305S).
- **BOM:** lista de materiais (peças, códigos, preços).
- **CMRR:** o quanto o amplificador ignora o que chega igual aos dois eletrodos (ex.: a rede).
  Em dB; quanto maior, melhor.
- **DCR:** resistência do fio de um indutor.
- **Deriva:** variação lenta da tensão do eletrodo, que não é sinal da planta.
- **Dropout (queda):** menor diferença entre entrada e saída para o regulador ainda funcionar.
- **ESD:** descarga de eletricidade estática (o "choque" de quando se encosta num objeto).
- **FIR:** tipo de filtro digital que faz uma média ponderada das últimas amostras.
- **Gaiola de Faraday:** caixa metálica aterrada em volta da planta que barra o campo elétrico da rede.
- **Isolação galvânica:** os dois lados não têm fio em comum; o terra de um não é o do outro.
- **LDO:** regulador de tensão linear, que "queima" a sobra de tensão como calor.
- **LSB:** o menor degrau que o conversor enxerga.
- **Meia-célula (potencial de):** tensão química entre o metal do eletrodo e o tecido; dá o offset.
- **Modelo comportamental:** modelo que imita o que o chip faz pelos números do datasheet.
- **Modo comum:** a parte do sinal que é igual nos dois eletrodos.
- **Monte Carlo:** sortear milhares de combinações dos valores que variam e ver quantas dão problema.
- **NMRR:** quanto o conversor rejeita um tom (ex.: 60 Hz) que chega junto com o sinal.
- **Offset:** tensão contínua indesejada que desloca a medida; aqui é descontada na calibração.
- **PGA:** amplificador de ganho programável dentro do conversor.
- **Ponto de operação (.op):** as tensões do circuito parado, sem sinal variando.
- **PSRR:** quanto um circuito ignora a variação da própria alimentação.
- **Pull-up:** resistor que puxa uma linha digital para o nível alto.
- **Q (fator de qualidade):** o quão "afiado" é um filtro; Q alto dá pico de ressonância.
- **RLD (right-leg drive):** amplificador que devolve o modo comum invertido pelo eletrodo de
  referência para reduzir a interferência.
- **RTI (referido à entrada):** o valor dividido pelo ganho, para comparar direto com o sinal da planta.
- **SPICE / ngspice:** programa que calcula as tensões e correntes de um circuito.
- **Superposição:** num circuito linear, a resposta a várias entradas é a soma das respostas a cada uma.
- **TVS:** diodo que conduz quando a tensão passa de um limite, para segurar surtos.
- **VPCC:** pino do MCP73871 que reduz a corrente de carga se a tensão de entrada cair.
- **VREF:** a "metade do trilho" (1,66 V), usada como zero do circuito de alimentação única.
