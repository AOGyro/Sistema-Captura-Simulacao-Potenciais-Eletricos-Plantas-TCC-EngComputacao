# Rede de 127 V → 220 V (27/09/2026)

O autor mora em Goiânia, onde a rede é **220 V eficazes, 60 Hz (311,1 V de pico)**.
Os roteiros que modelam a rede foram trocados e rodados de novo.

- Roteiros alterados: 01 (`V_MAINS`), 02, 03, 04, 05, 07, 12 (`sin(0 311.1 60)`),
  11, 13, 14 (`V_REDE`). Rodados também 09 (usa o 01) e 01 inteiro.
- Backup de tudo que era 127 V: `resultados/_backup_127V_2026-09-27/`
  (relatórios, CSV e cópia dos roteiros).
- Todos os modelos são lineares, então os erros absolutos cresceram exatamente
  220/127 = 1,732 vez. **CMRR, razões e decisões não mudaram.**
- A netlist do KiCad (`Kicad_Project/PMI_Frontend.cir` / `.kicad_sch`) ainda usa 127 V.

## Números que mudam no texto

| grandeza | 127 V | **220 V** | relatório |
|---|---|---|---|
| Erro de rede, ilha isolada (B0305S, 20 pF) | 40,3 µV RTI | **69,7 µV** | 16, 18 |
| Só bateria, placa nua na bancada (30 pF) | 58,5 µV | **101,3 µV** | 16 |
| Só bateria, caixa plástica (100 pF) | 182,2 µV | **315,6 µV** | 16, 18 |
| Só bateria, sobre superfície aterrada (500 pF) | 712,2 µV | **1.233,7 µV** | 16 |
| Carregador ou USB ligado, sem isolação | 1.467 µV | **2.541 µV** | 16, 18 |
| Ilha isolada com ADM3260 (2,2 pF) | 8,4 µV | **14,5 µV** | 18 |
| "× o piso de ruído" (caixa plástica) | 254× | **440×** | 16 |
| Erro por volt de rede (isolado / terra comum) | 0,32 / 11,55 µV/V | igual | 10 |
| Transiente "limpo": erro RMS cru × ideal | 21,92 µVrms | **30,29 µVrms** | 04_tran_limpo |
| Transiente "limpo": SNR do sinal cru | 41,64 dB | **38,83 dB** | 04_tran_limpo |
| Transiente "ruidoso": erro RMS / SNR | 644,9 µV / 12,27 dB | **650,6 µV / 12,19 dB** | 04_tran_ruidoso |
| AP / VP: retenção pela cadeia | 100,15 / 100,10 % | **100,37 / 100,20 %** | 14 |
| AP / VP: cortes tolerados, razão de 40× | 0,02 / 0,0005 Hz | igual (tabelas mudam na 2ª casa) | 14 |
| AP: 90 % da energia abaixo de | 0,4044 Hz | **0,4059 Hz** | 15 (roteiro 10 rodado de novo) |
| Cabo, par solto 0,5 m (sem gaiola) | 15.266 µV | **26.446 µV** | 19 |
| Cabo, coaxial aterrado 1 m (sem gaiola) | 71.292 µV | **123.498 µV** | 19 |
| Cabo, guarda ativa (qualquer comprimento) | ~8.532 µV | **~14.780 µV** | 19 |

Os valores de cabo (relatório 19) são sem gaiola de Faraday (20 pF da rede ao corpo
da planta), o pior caso; o CMRR de cada cabo não mudou.

## Figuras que dependem desses dados

Os CSV `04_tran_limpo.csv`, `04_tran_ruidoso.csv`, `14_serie_AP.csv`,
`14_serie_VP.csv`, `15_espectro_*.csv` e `15_cwt.npz` foram regravados com 220 V. As figuras e vídeos gerados a partir
deles (osciloscópio, AP/VP, espectros) precisam ser regenerados para ficar coerentes.
