**Autor: Cairo Alberto Oliveira Gonçalves**
===

**Orientador: Prof. Dr. Talles Marcelo Gonçalves de Andrade Barbosa**
===

**Universidade: Pontifícia Universidade Católica de Goiás — Escola Politécnica e de Artes**
===

**Trabalho de Conclusão de Curso — Engenharia de Computação, 2026**
===

**Projeto: Sistema para Captura e Simulação de Potenciais Elétricos em Plantas**
===

**Banca examinadora:** Prof. Pedro Araujo Valle · Prof. Dr. José Olimpio Ferreira

📄 **Monografia no Repositório Acadêmico da PUC Goiás:**
<https://repositorio.pucgoias.edu.br/jspui/handle/123456789/11810>

---

## Descrição do Projeto

Plantas respondem a estímulos do ambiente com variações de potencial elétrico, e
estudos recentes já classificam esses estímulos a partir do sinal registrado com
acurácia acima de 90 %. Esses estudos, porém, usam instrumentação de bancada dentro
de uma gaiola de Faraday, e a cadeia de aquisição de referência (Chatterjee, 2017)
custa cerca de US$ 477. Além disso, não havia um modelo da planta inteira que
reproduzisse os sinais gravados.

Este trabalho propõe:

- **Uma placa de captura de baixo custo** (Interface Planta–Máquina, PMI): proteção de
  entrada, amplificador de instrumentação **INA333**, conversor A/D de 24 bits
  **ADS122C04**, isolação galvânica da parte analógica (**ISO1540** + **B0305S**),
  microcontrolador **ESP32-C3**, rádio **LoRa** e alimentação por bateria com carga solar.
- **Simulação SPICE do circuito**, bloco a bloco e completo, com modelo do contato
  eletrodo–tecido.
- **Um gêmeo digital da planta**: modelo fisiológico probabilístico, com simulador 3D em
  tempo real, calibrado com metade das gravações da base pública Libreria e testado na
  outra metade.
- **Firmware do nó** (ESP32-C3, FreeRTOS) com a cadeia de filtros digitais escolhida por
  benchmark.

> A placa foi projetada e avaliada **por simulação**, sem ser fabricada.

### Resultados principais

| Hipótese | Resultado |
|---|---|
| H1 — a placa acrescenta menos ruído que a cadeia de referência | **Confirmada**: 2,2 µV contra 18,5 µV (EI-1040 + USB-6008), com o mesmo sinal e filtro de 1 Hz, sem alterar a forma do sinal |
| H2 — a placa dispensa a gaiola de Faraday | **Refutada**: a capacitância de entrada e a diferença entre eletrodos limitam a rejeição de modo comum a 59,4 dB em 60 Hz |
| H3 — o gêmeo digital reproduz as gravações reais | **Confirmada** (critério relativo): a faixa de 90 % do modelo cobriu 73 % de cada gravação real, contra 75 % das próprias gravações entre si |

- Piso de ruído: **0,72 µV eficazes** entre 1 mHz e 10 Hz, fixado pela resistência dos
  eletrodos, e não pelo amplificador.
- Custo dos componentes: **US$ 23,16** no circuito de aquisição e **US$ 28,25** na placa
  com isolação galvânica e carga solar.

**Palavras-chave:** Eletrofisiologia vegetal. Instrumentação de baixo custo. Amplificador
de instrumentação. Simulação SPICE. Gêmeo digital.

---

## Requisitos do Sistema

- **Python 3.11** (simulação e gêmeo digital; o gêmeo roda a partir do 3.10)
- **KiCad 10** — esquemático e o ngspice usado pelas simulações
- **Arduino IDE** ou **arduino-cli** com o core **ESP32** (placa ESP32-C3) — firmware
- **OpenGL 3.3** — simulador 3D do gêmeo digital (Intel UHD, AMD ou NVIDIA)
- Bibliotecas Python: `numpy`, `scipy`, `matplotlib`, `PySpice` (simulação);
  `numpy`, `scipy`, `moderngl`, `glfw`, `Pillow` (gêmeo digital — ver
  `gemeo-digital/requisitos.txt`)

---

## Funcionalidades

### Placa de captura (hardware)

- Esquemático hierárquico com 7 folhas, uma por bloco do diagrama de blocos.
- Cadeia de sinal **S1–S6**: entrada/proteção → INA333 (G = 11) → VREF/eletrodo de
  referência → ADS122C04 (20 SPS, SINC³) → isolação ISO1540 → ESP32-C3 + LoRa.
- Cadeia de alimentação **A1–A7**: painel solar, carregador MCP73871, bateria,
  AP2112K, conversor isolado B0305S, filtro LC e LDO TLV70433.
- ERC sem erros; netlist conferida pino a pino; BOM com código LCSC de cada peça.

### Simulação do circuito (SPICE)

- Um roteiro por bloco (`S1…S5`, `A1…A8`) e o sistema completo, da planta ao número de
  24 bits.
- Todos os parâmetros centralizados, cada um com a fonte: datasheet, BOM, hipótese ou cálculo.
- Ruído, Monte Carlo de offset, rejeição de modo comum, resposta em frequência,
  acomodação e balanço energético.

### Gêmeo digital da planta

- Simulador 3D em tempo real de cinco espécies (manjericão, hortelã, tomate,
  *Mimosa pudica* e *Drosera*), com estímulos e osciloscópio virtual.
- O sinal é calculado a cada milissegundo por um modelo de eletrofisiologia vegetal e
  passa pela mesma cadeia de medição da placa.
- Gerador de bases de dados sintéticas (28 800 ensaios, 698 h de sinal).
- Roteiros de validação contra gravações reais de Plant SpikerBox.

### Firmware do nó

- Sketch Arduino/FreeRTOS para o ESP32-C3: leitura do ADS122C04, filtragem, envio por
  LoRa e página local por Wi-Fi (só na bancada).
- Filtro escolhido por benchmark: **Hampel de 5 pontos + Butterworth passa-baixa de
  2ª ordem em 2 Hz** — 536 instruções por amostra (0,007 % da CPU a 20 SPS).
- Filtros em C puro com inteiros, conferidos bit a bit contra a versão em Python.

---

## Arquitetura

![Arquitetura do sistema](figuras/Monografia/fig_arquitetura.png)

### Cadeia de sinal

![Cadeia de sinal](figuras/Monografia/fig_cadeia_sinal.png)

### Cadeia de alimentação

![Cadeia de alimentação](figuras/Monografia/fig_cadeia_alimentacao.png)

### Esquemático (KiCad)

![Esquemático](figuras/Monografia/kicad_esquematico.png)

O PDF completo do esquemático está em
[`hardware/kicad/PMI_Hierarquico.pdf`](hardware/kicad/PMI_Hierarquico.pdf).

O projeto da placa (PCB de 2 camadas, já roteada) está em
[`hardware/kicad/PMI_Placa/`](hardware/kicad/PMI_Placa/), e os arquivos de fabricação
(Gerbers, furação e posicionamento) em [`hardware/fabricacao/`](hardware/fabricacao/).

---

## Resultados em Figuras

| | |
|---|---|
| ![Ruído referido à entrada](figuras/Monografia/fig_ruido_rti.png) | ![Leitura vs. ideal](figuras/Simulacao/SISTEMA_leitura_vs_ideal.png) |
| ![Filtro digital](figuras/Monografia/fig_filtro_digital.png) | ![Custo](figuras/Monografia/fig_custo.png) |

---

## Estrutura do Projeto

```
.
├── monografia/          # Monografia (PDF e DOCX, versão normal e estendida)
├── apresentacao/        # Slides da defesa (PPTX e PDF)
├── hardware/
│   ├── kicad/           # Projeto KiCad hierárquico (PMI_Hierarquico.kicad_pro) + PDF
│   │   └── PMI_Placa/   # Projeto da placa (PCB roteada, PMI_Placa.kicad_pro)
│   ├── fabricacao/      # Gerbers, furação, posicionamento e zip para a fábrica
│   └── bom/             # Lista de materiais (bom.csv, bom_verificada.csv)
├── firmware/
│   ├── pmi_no/          # Firmware do nó (ESP32-C3) — comece por config.h e pmi_no.ino
│   ├── benchmark/       # Benchmark de qualidade e CPU dos filtros digitais
│   └── resultados/      # Tabelas e figuras geradas pelo benchmark
├── simulacao/
│   ├── blocos/          # Simulação SPICE por bloco (roda_tudo.py)
│   ├── scripts/         # Roteiros anteriores (histórico)
│   ├── netlists/        # Netlists SPICE
│   ├── resultados/      # Relatórios e séries geradas
│   └── figuras/
├── gemeo-digital/       # Código-fonte do gêmeo digital (Python)
│   ├── gerador/         # Gerador da base de dados sintética
│   ├── validacao/       # Validação contra gravações reais
│   ├── instalador/      # Montagem do instalador para Windows
│   └── portatil/
├── figuras/             # Figuras da monografia, da apresentação e das simulações
└── docs/                # LEIA-MEs detalhados (esquemático, firmware, simulação, gêmeo)
```

---

## Como Rodar o Projeto

### 0. Clonar o repositório

```bash
git clone https://github.com/<seu-usuario>/Sistema-Captura-Simulacao-Potenciais-Eletricos-Plantas-TCC-EngComputacao.git
cd Sistema-Captura-Simulacao-Potenciais-Eletricos-Plantas-TCC-EngComputacao
```

### 1. Abrir o esquemático

Abra `hardware/kicad/PMI_Hierarquico.kicad_pro` no **KiCad 10**. Para só olhar, use o
`PMI_Hierarquico.pdf`. Detalhes em [`docs/LEIA-ME_Esquematico.md`](docs/LEIA-ME_Esquematico.md).

Para ver a placa (PCB roteada), abra `hardware/kicad/PMI_Placa/PMI_Placa.kicad_pro`. Os
Gerbers, a furação e o posicionamento estão em `hardware/fabricacao/` (a placa não foi
fabricada).

### 2. Rodar as simulações do circuito

```bash
pip install PySpice numpy scipy matplotlib
cd simulacao/blocos
python roda_tudo.py
```

Cada roteiro grava um relatório em `resultados/` e as figuras em `figuras/`. Também dá
para rodar um bloco só, ex.: `python S2_amplificador.py`. Detalhes em
[`docs/COMO_REPRODUZIR_Simulacao.md`](docs/COMO_REPRODUZIR_Simulacao.md).

### 3. Rodar o gêmeo digital

```bash
cd gemeo-digital
instalar.bat          # cria o .venv, instala as dependências e verifica a máquina
executar.bat          # qualidade média
executar.bat --qualidade baixa
```

Sem Windows: `pip install -r requisitos.txt` e `python app.py`. Detalhes em
[`gemeo-digital/LEIAME.md`](gemeo-digital/LEIAME.md) e
[`docs/LEIA-ME_GemeoDigital.md`](docs/LEIA-ME_GemeoDigital.md).

### 4. Compilar o firmware

Abra `firmware/pmi_no/pmi_no.ino` na Arduino IDE com a placa **ESP32C3 Dev Module**
(ou use `arduino-cli`). Ajuste as opções em `config.h` (Wi-Fi de bancada, LoRa, taxa de
amostragem). Detalhes em [`docs/LEIA-ME_Firmware.md`](docs/LEIA-ME_Firmware.md).

> A senha do ponto de acesso Wi-Fi em `config.h` é só um valor de demonstração para a
> bancada. Troque-a antes de usar o nó fora do laboratório.

---

## Dados e Instalador

Os arquivos grandes não ficam no repositório:

- **Base de dados simulada** (28 800 ensaios, ~20 GB de CSV + WAV): ver
  [`gemeo-digital/LEIA-ME_Dados_Simulados.md`](gemeo-digital/LEIA-ME_Dados_Simulados.md)
  para o formato e as limitações. Disponível sob pedido ao autor.
- **Instalador do gêmeo digital para Windows** (`PMI_GemeoDigital_Instalador.exe`,
  v0.5, 68 MB): baixe em
  [*Releases* → v0.5.20261210](https://github.com/AOGyro/Sistema-Captura-Simulacao-Potenciais-Eletricos-Plantas-TCC-EngComputacao/releases/latest).

As gravações reais usadas na validação (`gemeo-digital/validacao/dados_reais/`) vêm da
base pública Libreria (Libreria de Madariaga et al., 2024), gravada com Plant SpikerBox.

---

## Licenciamento

### Linguagens e ferramentas

- **Python** — Licença: PSF License. Copyright: Python Software Foundation.
- **C/C++ (Arduino)** — firmware compilado com o core ESP32 da Espressif
  (Licença: LGPL 2.1). Copyright: Espressif Systems.
- **KiCad** — Licença: GPL 3.0. Copyright: KiCad Developers.
- **ngspice** — Licença: BSD modificada. Copyright: ngspice Team.

### Bibliotecas Python

- **NumPy** — Licença: BSD 3-Clause. Copyright: NumPy Developers.
- **SciPy** — Licença: BSD 3-Clause. Copyright: SciPy Developers.
- **Matplotlib** — Licença: Matplotlib License (baseada na PSF). Copyright: Matplotlib Development Team.
- **PySpice** — Licença: GPL 3.0. Copyright: Fabrice Salvaire.
- **ModernGL** — Licença: MIT. Copyright: Szabolcs Dombi.
- **glfw (pyGLFW)** — Licença: MIT. Copyright: Florian Rhiem.
- **Pillow** — Licença: MIT-CMU (HPND). Copyright: Jeffrey A. Clark e colaboradores.

### Dados

- **Libreria** (gravações reais de Plant SpikerBox) — Libreria de Madariaga et al., 2024.
  Consulte a licença da publicação original antes de redistribuir.

---

## Trabalhos Futuros

- Fabricar a placa e medir em bancada o ruído, a rejeição de modo comum e o consumo.
- Calibrar o gêmeo digital em amplitude (volts) e nos potenciais de variação lentos.
- Testar a operação autônoma em campo, com carga solar e envio por LoRa.
- Calibrar o cenário de duas plantas no mesmo solo (`duas_plantas.py`) com medidas reais.

---

## Apresentação do TCC

Os slides da defesa estão em
[`apresentacao/Apresentacao_TCC.pptx`](apresentacao/Apresentacao_TCC.pptx)
(versão em PDF: [`apresentacao/Apresentacao_TCC.pdf`](apresentacao/Apresentacao_TCC.pdf)).

## Monografia

Versão publicada no Repositório Acadêmico da PUC Goiás:
<https://repositorio.pucgoias.edu.br/jspui/handle/123456789/11810>

[`monografia/Monografia_TCC.pdf`](monografia/Monografia_TCC.pdf) — versão entregue.
[`monografia/Monografia_TCC_Estendido.pdf`](monografia/Monografia_TCC_Estendido.pdf) — versão estendida.
