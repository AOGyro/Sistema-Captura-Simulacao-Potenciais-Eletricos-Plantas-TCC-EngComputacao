# Estado das simulações e das folhas KiCad — 27/09/2026

Levantamento feito antes de começar a rodada nova de simulação bloco a bloco.
Nada foi alterado nos arquivos existentes; este documento só descreve o que há.

---

## 1. Resumo em cinco linhas

1. O trabalho está bem adiantado: 17 roteiros PySpice, 21 relatórios de resultado,
   monografia de 127 páginas e apresentação de 26 slides.
2. Os roteiros foram escritos **por pergunta** ("a isolação compensa?", "qual INA?"),
   não **por bloco**. Não existe hoje um roteiro por bloco do circuito.
3. A cadeia de **sinal** (S1–S5) está bem simulada. A cadeia de **alimentação** (A1–A8)
   foi quase toda resolvida por conta de papel ou modelos muito simples.
4. Os modelos dos chips são **comportamentais** (escritos a partir do datasheet),
   porque os modelos oficiais da TI não rodam no ngspice. Refiz o teste hoje e
   continua falhando (detalhe na seção 4).
5. No KiCad, o esquemático que representa a arquitetura atual (`PMI_Completo`) está
   com a conectividade **incompleta** (97 erros de ERC); o de produção em 4 folhas
   é de uma arquitetura **antiga**.

---

## 2. Os roteiros existentes

Pasta `03_Simulacao/scripts/`. Todos rodam no ambiente atual (conferi o 15 e o 16:
o 16 reproduz o relatório 21 idêntico, só muda a quebra de linha).

| # | roteiro | o que responde | bloco(s) | comentários no código |
|---|---|---|---|---|
| 00 | teste_modelos | se os modelos da TI rodam (não rodam) | — | poucos |
| 01 | frontend_pmi | .op / .ac / .noise / .tran da cadeia de sinal | S1–S4 | bons |
| 02 | compara_buffers | com e sem buffer LMP7721 | S1–S2 | poucos |
| 03 | compara_arquiteturas | variantes de arquitetura | S1–S3 | quase nenhum |
| 04 | cmrr_com_capacitancia | CMRR limitado pelos 9 pF de entrada | S2 | nenhum |
| 05 | compara_inas | 6 amplificadores candidatos | S2 | poucos |
| 06 | impedancia_terra | ruído do rádio pelo terra, terra estrela | terra | bons |
| 07 | isolacao_galvanica | o que a isolação compra | A6 | médios |
| 08 | settling_powerup | 45,7 s de assentamento ao religar | S1 | poucos |
| 09 | ap_vp_filtro | AP e VP passando pela cadeia e pelo filtro | S1–S5 + digital | poucos |
| 10 | transformadas | Fourier e wavelet | digital | poucos |
| 11 | sem_isolacao | só bateria, placa flutuando | alimentação | poucos |
| 12 | ei1040_e_adc_esp | EI-1040 real e ADC do ESP32 | S2, S5 | médios |
| 13 | opcoes_isolacao | B0305S × ADM3260 × ISO7721 | A6, S6 | quase nenhum |
| 14 | parasitas_cabo | comprimento do cabo → C, L, R | S1 | poucos |
| 15 | protecao_ruido | resistor de proteção 1 MΩ → 100 kΩ | S1 | nenhum |
| 16 | filtro_lc | filtro LC de 47 µH + 47 µF | A7 | nenhum |

**Observação:** o cabeçalho do roteiro 01 ainda descreve a arquitetura antiga
(LMP7721, G = 101, ADS1220, TPS7A2033). O código tem a opção `com_buffers=False`,
que é a que vale hoje, mas quem ler o cabeçalho vai entender errado.

---

## 3. O que está coberto e o que falta, bloco a bloco

Os nomes S1…S7 e A1…A8 são os da monografia (Figuras 3.x e 5.1).

### Cadeia de sinal

| bloco | peça | simulado? | o que falta |
|---|---|---|---|
| S1 eletrodos + proteção | 100 kΩ + BAV199 | sim (01, 14, 15) | o BAV199 nunca entrou na simulação (fuga do diodo) |
| S2 amplificador | INA333, G = 11 | sim, 6 candidatos (05) | Monte Carlo de tolerância (item 3.4.5b) |
| S3 referência e eletrodo de referência | MCP6002 | só como seguidor | **acionamento em malha fechada nunca simulado** (item 10.18); guarda ativa também não |
| S4 anti-aliasing | 16 kΩ / 1 µF | sim (01) | comparar tipos de capacitor (C0G × X7R × filme) |
| S5 ADC | ADS122C04 | parcial (12) | modelo do filtro SINC³ e do PGA não existe como bloco |
| S6 isolador I²C | ISO1541 | só a capacitância (13) | tempo de subida do I²C com os pull-ups |
| S7 MCU + rádio | ESP32-C3 + SX1276 | só como carga de corrente (06, 11) | ok para o escopo |

### Cadeia de alimentação

| bloco | peça | simulado? | o que falta |
|---|---|---|---|
| A1 proteção do painel | SMAJ5.0A | não | curva do TVS contra o limite de 6 V do MCP73871 |
| A2–A3 carregador + bateria | MCP73871 | só conta de energia | CC/CV, VPCC (divisor 301k/100k) nunca simulados |
| A4 LDO digital | AP2112K | não | queda e resposta ao pulso de 120 mA do LoRa |
| A5 LDO do isolador | HT7333 | não | idem |
| A6 conversor isolado | B0305S | só a capacitância de 20 pF | ondulação de 220 kHz e regulação de carga |
| A7 filtro LC | 47 µH + 47 µF + 1 Ω | sim (16) | ok |
| A8 LDO de baixo ruído | LT3042 | não | PSRR e ruído na banda de 0–10 Hz |

---

## 4. Modelos dos chips

- Os modelos oficiais da TI (INA333, LMP7721, OPA2333) estão baixados em
  `KiCad\spice_models\`.
- **Teste refeito hoje:** o INA333 oficial falha no ponto de operação nos três
  modos de compatibilidade (psa, ltpsa, ps); o "transient op" até termina, mas dá
  saída errada (1,570 V onde o certo seria 1,661 V), e o transiente aborta em 3,8 ms
  com "timestep too small" numa fonte controlada interna. A decisão antiga de usar
  modelos comportamentais continua valendo.
- O que ainda não foi tentado: modelos de outros fabricantes que costumam rodar
  no ngspice (Microchip MCP6002, Diodes AP2112K). Vou tentar na rodada nova.

---

## 5. As folhas KiCad

| projeto | o que é | estado |
|---|---|---|
| `PMI_Completo.kicad_sch` | arquitetura **atual**, folha única A2, 75 símbolos | ligações incompletas: 97 erros de ERC (65 são pinos sem uso a marcar) |
| `producao/` (raiz + 4 folhas) | alimentação, analógico, aquisição, MCU | arquitetura **antiga**: sem isolação, TPS7A20, sem LoRa |
| `PMI_Frontend.kicad_sch` | esquemático **de simulação** (com fontes SPICE) | ok; foi validado contra o PySpice |
| `Interface Amplificador Tcc/` | projeto vazio | nada dentro |
| `carregador linear/` (6 folhas) | carregador CC/CV com transistores discretos | projeto à parte, com simulações próprias |

Pendências registradas no TASKS que tocam o KiCad: 9.33, 9.34 e 10.17
(divisão de R_G, DIO0/NRESET, resistores do carregador, RSET/CSET, desacoplamento).

---

## 6. Plano da rodada nova

Tudo numa pasta nova, `03_Simulacao/blocos/`, sem mexer nos roteiros antigos:

1. um roteiro por bloco (S1…S6 e A1…A8), cada um comparando as opções de peça;
2. um roteiro do sistema inteiro, que liga os blocos já validados;
3. comentários linha a linha em português simples;
4. um documento `COMO_REPRODUZIR.md` com a montagem de cada simulação, o porquê
   de cada valor e de cada part number, e um glossário.
