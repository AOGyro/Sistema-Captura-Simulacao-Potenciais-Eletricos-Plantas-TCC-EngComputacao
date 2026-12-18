# PMI_Placa: projeto completo pronto para o layout da PCB

Criado em 2026-11-19 a partir do esquemático hierárquico (`../hierarquico`), que
não foi mexido. Este projeto é só seu: pode arrastar, trocar e rotear à vontade
(aqui não há gerador que sobrescreva as folhas).

## O que tem

| folha | conteúdo |
|---|---|
| entrada | 3 jacks P2 (PJ-320D), 100 kΩ, BAV199, 1 kΩ, 1 MΩ da referência |
| amplificador | INA333AIDGKR (G = 11), MCP6002T-I/SN (VREF e eletrodo de referência ativo) |
| conversor | ADS122C04IPWR (24 bits, I²C, 0x40) |
| fonte_analogica | filtro LC 47 µH / 47 µF + TLV70433 (+3V3A) |
| barreira | ISO1540DR (I²C isolado) + B0305S-1WR3 (energia isolada) |
| energia | painel, SMAJ5.0A, MCP73871, bateria 1S, AP2112K-3.3 |
| mcu_radio | ESP32-C3-WROOM-02U, LoRa1276-C1-915, USB-C, RESET/BOOT, U.FL |

Terras: GNDA (lado analógico) e GND (lado digital) só se encontram no
isolador. **No layout, a ilha analógica fica toda de um lado do ISO1540/B0305S,
com um vão (sem cobre) por baixo da barreira.**

## Situação

- ERC: 0 erros (3 avisos de formato do símbolo MCP6002, sem efeito nas ligações).
- PCB (`PMI_Placa.kicad_pcb`): 73 footprints e 69 malhas já importados,
  agrupados por folha, com o *ratsnest* pronto para rotear. Paridade
  esquemático ↔ PCB: 0 diferenças.
- O contorno (Edge.Cuts) é provisório, um retângulo em volta das peças.
  Redimensione-o no layout. Os avisos de cobre perto da borda vêm dele.
- Regras: isolamento de 0,127 mm, trilha mínima de 0,127 mm e furo mínimo de
  0,2 mm (JLCPCB, 2 camadas; o módulo ESP32 usa vias térmicas de 0,2 mm).
  Trilha padrão de 0,25 mm.
- Cf (C203, 1,5 nF) está marcado como **não montar**, com o lugar reservado.
- `bom.csv`: lista de peças com o código LCSC.
- `PMI_Placa_esquematico.pdf`: o esquemático para conferir sem abrir o KiCad.

## Bibliotecas

A tabela global de símbolos desta máquina está com as bibliotecas padrão do
KiCad **desativadas**. Por isso, o `sym-lib-table` do projeto inclui a tabela
padrão (`${KICAD10_TEMPLATE_DIR}/sym-lib-table`) além da `PMI.kicad_sym`
própria. Os footprints são todos das bibliotecas padrão do KiCad 10.

## Se mudar o esquemático

Use F8 (Atualizar PCB a partir do esquemático) no editor de PCB, como sempre.
Os footprints já estão ligados aos símbolos pelo caminho interno do KiCad.
O `monta_pcb.py` foi o roteiro que criou a placa vazia. **Não rode de novo**
depois de começar o layout, porque ele recria o arquivo do zero.

## Pendências do layout (do LEIA-ME do hierárquico)

- Clipes e tampa da blindagem (KH-PBJ-391010) sobre a ilha analógica.
- B0305S: footprint do TRACO TME (mesmo SIP-4, 11,6 × 6,0 mm, passo de
  2,54 mm). Confira a serigrafia.
- Antena: U.FL na borda, longe da ilha analógica.

## 2026-11-20: alimentação agrupada e legendas

- Em cada lado de um CI, os pinos vizinhos da mesma alimentação (GND, GNDA,
  +3V3, +3V3A) agora se juntam num só fio com UM símbolo de power. Quando
  não há espaço embaixo, o terra sobe e desce do lado de fora; a alimentação
  sem espaço em cima aponta para fora.
- Cada CI ganhou o campo visível `Legenda` (o que ele é: ADC, isolador do I²C...).
- Netlist conferida antes/depois: 69 malhas, idênticas. ERC: 0 erros.
- No editor de PCB, rode F8 uma vez: ele só acrescenta o campo `Legenda` aos
  footprints (14 avisos de paridade, nenhuma ligação muda).
- Arquivos anteriores e o roteiro (`agrupa_power.py`) em `_backup_2026-11-20_antes_gnd/`.
