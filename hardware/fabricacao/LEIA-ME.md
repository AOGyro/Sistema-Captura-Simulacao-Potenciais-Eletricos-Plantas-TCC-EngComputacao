# Fabricação da placa PMI

Arquivos gerados a partir da placa **roteada** `hardware/kicad/PMI_Placa/PMI_Placa.kicad_pcb`
com o KiCad 10.0.3 (`kicad-cli`).

## Dados da placa

| item | valor |
|---|---|
| Nome | PMI_Placa (interface planta-máquina, biopotenciais vegetais) |
| Camadas de cobre | 2 (F.Cu e B.Cu) |
| Tamanho (Edge.Cuts) | 73,50 x 60,10 mm |
| Trilha mínima / isolamento mínimo | 0,127 mm / 0,127 mm (trilha padrão 0,25 mm) |
| Furo mínimo / via mínima | 0,2 mm / 0,45 mm de diâmetro |
| Roteamento | 525 trechos e 81 vias |
| Footprints | 73 |

As regras seguem a capacidade de 2 camadas da JLCPCB.

## O que enviar à fábrica

Envie **`PMI_Placa_gerbers.zip`**. Ele contém, na pasta `gerbers/`:

- cobre `F_Cu` (.gtl) e `B_Cu` (.gbl);
- máscara `F_Mask` (.gts) e `B_Mask` (.gbs);
- serigrafia `F_Silkscreen` (.gto) e `B_Silkscreen` (.gbo);
- pasta `F_Paste` (.gtp) e `B_Paste` (.gbp);
- contorno `Edge_Cuts` (.gm1);
- furação Excellon `PTH.drl` (com metal) e `NPTH.drl` (sem metal), mais os mapas em PDF;
- `PMI_Placa-job.gbrjob`.

Para montagem (SMT): `posicionamento.csv` (posição das peças, em mm, os dois lados) e a
lista de materiais com códigos LCSC em `../kicad/PMI_Placa/bom.csv`. A origem das
coordenadas é a origem absoluta da placa, a mesma dos Gerbers e da furação.
`placa_3d.png` é só uma imagem de conferência.

## Peças não montadas (DNP)

Marcadas como DNP na placa: antena U.FL **J701**, módulo LoRa **U702**, entrada solar
**J601 / D601 / R601 / R602 / C601** e o capacitor **C203** (Cf). Nenhuma delas é
necessária para a captura do sinal. Confira se a casa de montagem as excluiu da BOM e do
arquivo de posicionamento (o `posicionamento.csv` lista todos os footprints, inclusive DNP).

## Situação da verificação (DRC, KiCad 10.0.3, com paridade com o esquemático)

- **Itens não conectados: 0.** Nenhum erro de DRC (isolamento, curto, largura de trilha, furo).
- Avisos: 18 de serigrafia perto da borda (`silk_edge_clearance`, cosméticos) e 1 de
  footprint diferente da biblioteca (conversor TRACO TME, ajustado de propósito).
- Os 2 erros `items_not_allowed` do U502 na zona de isolação, vistos em verificações
  anteriores, não aparecem neste arquivo.
- Paridade com o esquemático: 112 divergências (14 de campo `Legenda` ausente nos
  footprints, que não altera ligações, e 98 de malhas). As 98 vêm do esquemático atual
  (revisão do agrupamento de alimentação de 20/11/2026), que o `kicad-cli` exporta com
  menos ligações (168 nós contra 261 da placa). A placa é coerente com a netlist
  anterior a essa revisão (261 nós). **Revise o esquemático antes de usar a placa como
  referência final.** Os Gerbers refletem a placa roteada.

## Aviso

A placa foi avaliada **por simulação**. Ela **ainda não foi fabricada nem testada**.
Faça uma conferência visual dos Gerbers (por exemplo, no visualizador da própria fábrica)
antes de encomendar.
