# 07_Firmware — firmware do nó PMI (ESP32-C3) e benchmark dos filtros digitais

Criado em 27/09/2026. Cadeia de sinal com a numeração nova: **S1** entrada, **S2** INA333,
**S3** VREF/eletrodo de referência, **S4** ADS122C04, **S5** ISO1540, **S6** ESP32-C3 + LoRa.
Não há filtro RC analógico: toda a filtragem é o filtro interno do ADS122C04 mais o
software daqui. Para não confundir com os blocos S, as etapas digitais se chamam **D1 a D5**.

## 1. O que tem em cada pasta

| pasta / arquivo | o que é |
|---|---|
| `pmi_no/` | **o firmware** (sketch Arduino, FreeRTOS). Comece por `config.h` e `pmi_no.ino` |
| `pmi_no/filtros_pmi.c` | os filtros, em C puro e números inteiros (roda igual no chip, no emulador e no PC) |
| `benchmark/modelo_adc.py` | modelo do ADS122C04 a 20 SPS (banda, rejeição de 60 Hz, ruído, LSB) |
| `benchmark/filtros_ref.py` | os mesmos filtros em Python, conta por conta |
| `benchmark/bench_qualidade.py` | mede quanto de sinal cada método perde (sinais da thread de simulação + dados reais) |
| `benchmark/bench_cpu/` | sketch que mede a CPU de cada método no ESP32-C3 e confere bit a bit com o Python |
| `benchmark/ranking.py` | junta qualidade e CPU numa tabela e num gráfico |
| `benchmark/roda_estresse.sh` | teste de estresse do firmware inteiro no emulador |
| `resultados/` | tudo o que os roteiros gravaram (tabelas .txt/.csv e figuras .png) |

## 2. Resultado em cinco linhas

1. **Filtro escolhido: Hampel de 5 pontos + Butterworth passa-baixa de 2ª ordem em 2 Hz**
   (C8). O ruído com a planta parada cai de 0,91 para 0,44 µVrms, 19 de 20 impulsos
   são barrados e o potencial de ação chega com 101 % do pico e 0,4 % de erro de forma.
   Para o rádio, 1 amostra de cada 4 (5 SPS).
2. **Custo: 536 instruções por amostra, ou 0,007 % da CPU a 20 SPS.** Todos os 18 métodos
   testados ficam abaixo de 0,02 %. Filtrar não é o que pesa: formatar uma linha de texto
   com `printf` custa 4.643 instruções, 9 vezes a cadeia inteira.
3. **O passa-alta NÃO fica no nó.** Mesmo em 0,0005 Hz ele deforma o potencial de variação
   (erro de 983 µV). A deriva lenta se tira depois, no computador, sem perder o dado cru.
4. **Não precisa de filtro de 60 Hz no software.** O ADS122C04 a 20 SPS rejeita a rede sozinho:
   sobram 0,12 µV no pior caso (USB ligado sem isolação, relógio do ADC a ±2 %).
5. **Teste de estresse** (firmware inteiro no emulador, página pedida 10×/s, texto de toda amostra):
   20 SPS → 3 % de CPU; 1.000 SPS → 9 %, sem perder amostra; 5.000 SPS → a fila enche porque a
   porta serial não dá vazão (a CPU ainda tinha 77 % livre); 20.000 SPS → o watchdog reiniciou o chip,
   que é exatamente o que ele deve fazer.

**Achado do datasheet** (SBAS751B, Tabela 12): a 20 SPS o filtro interno do ADS122C04 tem banda
de **13,1 Hz**, não 5,2 Hz. Ele não é um SINC3; é um FIR próprio que rejeita 50 e 60 Hz ao mesmo
tempo. Com isso o requisito de 10 Hz fica atendido pelo próprio conversor.

## 3. Os métodos comparados

| método | o que faz, em uma frase |
|---|---|
| Hampel 5 / 7 | compara cada amostra com a mediana das vizinhas e troca só as que estão longe demais |
| mediana 3 | substitui cada amostra pela mediana dela e das duas anteriores |
| Butterworth 2ª ordem (1, 2, 3, 5 Hz) | passa-baixa "liso": não ondula na banda, 12 dB por oitava |
| Butterworth 4ª ordem 2 Hz | corta mais forte (24 dB por oitava), mas atrasa e ultrapassa mais o pico |
| média móvel 4 / 8 | média das últimas 4 ou 8 amostras: o mais simples de todos |
| média exponencial 2 Hz | cada saída = saída anterior + um pouco da diferença (filtro de 1ª ordem) |
| FIR 21 coeficientes 2 Hz | média ponderada das últimas 21 amostras; fase linear, mas 500 ms de atraso |
| passa-alta 0,0005 Hz | tira a deriva lenta do eletrodo; rejeitado (destrói o VP) |

Tabela completa: `resultados/ranking.txt`; gráfico: `resultados/fig_custo_x_qualidade.png`.
A "nota" do ranking junta ruído, erro no AP, erro no VP e impulsos que passam; os pesos são
escolha nossa e estão escritos no topo de `ranking.py`. Pela nota, o Hampel sozinho empata
com o C8; o C8 foi escolhido porque corta o ruído pela metade pelo custo de 0,4 % de erro na
subida do AP.

## 4. Como o firmware divide um núcleo só

O ESP32-C3 tem um núcleo. Quem tem prioridade maior interrompe quem tem menor:

| tarefa | prioridade | o que faz | como espera |
|---|---|---|---|
| Wi-Fi / TCP-IP (do sistema) | 23 / 18 | rede | — |
| **adc** | 12 | a cada 25 ms pergunta ao ADC, confere CRC e contador, filtra, põe na fila | `vTaskDelayUntil` (dorme) |
| **envio** | 8 | tira da fila, escreve na USB, junta 50 amostras e manda pelo LoRa | fila (dorme até chegar) |
| servidor web | 5 | responde a página | só quando chega pedido |
| **bateria** | 3 | lê a bateria e calcula o SOC | timer de 10 s acorda (0 % no resto do tempo) |
| **supervisor** | 2 | watchdog, saúde, uso de CPU, comandos pela USB | a cada 100 ms |

Decisões de fila: uma só fila (ADC → envio) com 32 amostras de 16 bytes, cópia por valor,
envio que nunca espera (se enche, conta e segue). A página não usa fila: lê uma "foto" das
últimas 200 amostras numa seção crítica de poucos microssegundos. O rádio transmite sem
esperar: o pino DIO0 avisa por interrupção quando o pacote saiu.

Watchdog: as tarefas adc, envio e supervisor avisam que estão vivas; a tarefa ociosa também é
vigiada. Se qualquer uma sumir por 5 s, o chip reinicia. O supervisor ainda reinicia o ADC
depois de 3 s sem amostra e o chip inteiro depois de 1 min.

## 5. Como compilar e gravar

As ferramentas ficaram em `C:\Users\conne\ferramentas_pmi\` (arduino-cli 1.5.1 e o emulador
QEMU do ESP32-C3). O pacote ESP32 3.3.12 e a biblioteca LoRa já estão instalados.

```bash
cd "C:/Users/conne/OneDrive/Documentos/Tcc/07_Firmware/pmi_no"
/c/Users/conne/ferramentas_pmi/arduino-cli.exe compile --fqbn esp32:esp32:esp32c3:CDCOnBoot=cdc .
/c/Users/conne/ferramentas_pmi/arduino-cli.exe upload -p COM11 --fqbn esp32:esp32:esp32c3:CDCOnBoot=cdc .
```
(troque COM11 pela porta que o Windows mostrar). Para testar sem a placa analógica, grave com
`MODO_SIMULADO 1` em `config.h`.

Comandos pela USB (monitor serial a 115200): `PB 2`, `HAMPEL 5`, `METODO 0` a `5`,
`CSV 0/1`, `STAT`, `REINICIA`. Cada amostra sai como `n,t_ms,cru_nV,filtrado_nV`.

Benchmarks:
```bash
cd "C:/Users/conne/OneDrive/Documentos/Tcc/07_Firmware/benchmark"
python bench_qualidade.py && python gera_vetor_teste.py && python ranking.py
sh roda_estresse.sh 50 150
```

## 6. O que ainda falta (precisa da placa)

- O emulador não tem Wi-Fi nem rádio. O teste de estresse **com Wi-Fi e LoRa ligados** e o
  número de ciclos reais (não instruções) só saem com um ESP32-C3 na USB. O `bench_cpu` e o
  firmware já imprimem ciclos reais quando rodam no chip.
- Conferir no primeiro contato com o ADS122C04 a ordem dos bytes do CRC (o datasheet diz
  "CRC depois dos dados"; se `crc=` subir sem parar no `#STAT`, é isso).
- Wi-Fi gasta 350 mA de pico: use o servidor só na bancada (`USAR_WIFI 0` no campo).
- A tabela tensão→SOC é a curva típica de Li-ion; calibre `BAT_OFFSET_MV` com um multímetro.
- No emulador o pino STAT lê nível baixo, por isso aparece "(carregando)": é do emulador.

## 7. Glossário

- **ADC / conversor**: transforma tensão em número. Aqui, o ADS122C04, 24 bits.
- **Amostra / SPS**: uma leitura do ADC; SPS = amostras por segundo (20 aqui).
- **AP / VP**: potencial de ação (rápido, ~1 s) e potencial de variação (lento, minutos).
- **Atraso (latência)**: quanto a saída do filtro chega depois do sinal verdadeiro.
- **Biquad**: filtro de 2ª ordem feito com 5 multiplicações por amostra.
- **Butterworth**: família de filtros sem ondulação na banda que passa.
- **CRC**: número de conferência enviado junto com os dados; se não bater, algum bit mudou no caminho.
- **Decimação**: guardar só 1 de cada N amostras (depois de filtrar, para não criar falsos sinais).
- **Fila (queue)**: caixa de mensagens entre duas tarefas do sistema operacional.
- **FIR / IIR**: filtro que usa só entradas passadas (FIR) ou também saídas passadas (IIR, como o Butterworth).
- **FreeRTOS / RTOS**: sistema operacional de tempo real: divide a CPU entre tarefas por prioridade.
- **Hampel**: filtro que troca pontos "fora da curva" pela mediana; não mexe nos pontos normais.
- **Instrução / ciclo**: uma operação da CPU; no ESP32-C3 a 160 MHz, a maioria leva 1 ciclo (6,25 ns).
- **LSB**: o menor degrau do ADC. Aqui 5,54 nV na planta.
- **Mediana**: o valor do meio depois de ordenar; ignora extremos.
- **Pareto (fronteira)**: os métodos que nenhum outro vence ao mesmo tempo em custo e em qualidade.
- **Ponto fixo / Q30**: guardar números com vírgula como inteiros multiplicados por 2³⁰; o ESP32-C3 não tem unidade de ponto flutuante.
- **QEMU / emulador**: programa que imita o ESP32-C3 no computador.
- **RTI**: tensão "referida à entrada", isto é, na planta, antes do ganho do amplificador.
- **SOC**: estado de carga da bateria, em %.
- **Watchdog**: vigia que reinicia o chip se o programa travar.
