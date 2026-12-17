# Dados simulados — gêmeo digital da Interface Planta–Máquina (PMI)

Conjunto de **28 800 ensaios simulados** de sinais elétricos de plantas,
gerados com o **modelo v0.4d** do gêmeo digital do TCC *Sistema para captura e
simulação de potenciais elétricos em plantas* (Engenharia de Computação,
Escola Politécnica e de Artes, PUC Goiás, 2026). São **698 horas de sinal**,
20,1 GB, produzidos em 17,2 h entre 20 e 21/11/2026.

Cada ensaio é uma planta virtual que recebe **um estímulo** (toque, chama,
choque, perfuração, vento, água, luz…) e é medida por um eletrodo e pela
cadeia de aquisição da placa do TCC (INA333 + ADS122C04), com ruído, rede
elétrica de 60 Hz e deriva do eletrodo.

A base anterior (modelo v0.3, 85 631 ensaios) está em
`2_Dados_Simulados_v03.old`. Não misture as duas: os modelos são diferentes.

## Organização

```
2_Dados_Simulados/
    indice_geral.csv                     todas as linhas; áudio em <especie>/audio/<id>.wav
    Drosera_orvalhinha/   5 697 ensaios
    Mentha_hortela/       5 825
    Mimosa_pudica/        5 690
    Ocimum_manjericao/    5 807
    Solanum_tomate/       5 781
        indice_<especie>.csv             só as linhas da espécie; áudio em audio/<id>.wav
        audio/<id>.wav
    _historico/                          registro da produção (índices por hora) — só para auditoria
```

Cada **linha** do CSV é um ensaio completo; a série temporal está no **WAV**.
Os CSV são UTF-8 com vírgula como separador (no Excel: Dados → De Texto/CSV →
UTF-8). Todas as 28 800 linhas foram conferidas contra o áudio (número de
amostras = duração × taxa) antes da organização: nenhuma divergência.

## O áudio

WAV PCM **sem compressão**, ponto flutuante de 32 bits, **1000 amostras/s**,
2 canais, valores em **milivolts**:

| Canal | Conteúdo |
|---|---|
| 0 | sinal bruto referido à entrada (com rede, ruído e deriva do eletrodo) |
| 1 | saída do conversor A/D: filtro SINC³ decimado a 20 amostras/s, mantida entre conversões |

Os primeiros 5 s (`pre_estimulo_s`) são linha de base; o estímulo acontece
nesse instante. Os registros duram de 50 a 185 s (mediana de 52 s). Em
Python: `scipy.io.wavfile.read(caminho)` devolve `(1000, matriz N×2)`.

## Colunas

| Grupo | Colunas |
|---|---|
| identificação | `id`, `data`, `horario`, `t_inicio_unix` |
| o que foi feito | `especie`, `ferramenta`, `efeito`, `tipo` (toque/ambiente), `intensidade`, `unidade`, `distancia_cm` (estímulo→eletrodo), `v_ap_mm_s` (velocidade de condução), `segmento`, `n_segmentos`, `n_nos` |
| condições | `temperatura_C`, `luz`, `vento`, `umidade`, `material` (eletrodo: prata/cobre/ouro), `gel`, `fios` (2 ou 3), `intracelular`, `gaiola` (de Faraday) |
| gravação | `arquivo_audio`, `fs_hz`, `duracao_s`, `canais`, `unidade_audio`, `passo_ms`, `passo_fis_ms`, `pre_estimulo_s`, `chegada_prevista_s` (distância ÷ velocidade) |
| resumo do sinal (canal 1) | `amplitude_mV`, `latencia_s`, `ruido_rms_mV`, `snr`, `largura_meia_s`, `respondeu` (pico > 5 × ruído) |
| contagem do modelo | `ondas` (frentes disparadas após o estímulo), `ondas_antes` (antes do estímulo) |
| rastreabilidade | `semente`, `trabalhador`, `versao_modelo`, `config_resumo`, `origem` (todas `gravada`) |

As condições são sorteadas de forma independente: temperatura 10–36 °C,
distância 0–102 cm (mediana 5 cm), velocidade de condução de 1,5 a 18,5 mm/s
conforme a espécie e a planta, dez estímulos em proporções quase iguais
(o toque soma mão e bastão), três materiais de eletrodo em partes iguais,
gaiola em 25 % e eletrodo intracelular em 15 % dos ensaios. Todos os ensaios
usam a mesma versão do modelo (coluna `versao_modelo`).

## Resumo por espécie (medianas dos ensaios com resposta)

| Espécie | Ensaios | Com resposta | Amplitude (mV) | Latência (s) | Largura a meia altura (s) |
|---|---|---|---|---|---|
| Ocimum (manjericão) | 5 807 | 90 % | 9,9 | 29 | 26 |
| Mentha (hortelã) | 5 825 | 89 % | 8,5 | 34 | 26 |
| Solanum (tomate) | 5 781 | 87 % | 4,0 | 35 | 14 |
| Mimosa pudica | 5 690 | 85 % | 11,8 | 33 | 19 |
| Drosera (orvalhinha) | 5 697 | 89 % | 5,1 | 26 | 22 |

## Limitações — leia antes de usar

1. **São dados simulados**, não medidos. O modelo v0.4d foi calibrado e
   testado gravação a gravação contra respostas reais registradas com o Plant
   SpikerBox (MADARIAGA et al., 2024, *Plant Signaling & Behavior*,
   doi:10.1080/15592324.2024.2310977), com metade das gravações para calibrar
   e metade para testar. No grupo de teste, a faixa de 5 % a 95 % do modelo
   cobre 73 % das gravações (as gravações reais entre si cobrem 75 %).
   Detalhes nas Seções 4.13 e 4.15 da monografia.
2. **Só chama e toque foram validados.** Os demais estímulos usam o mesmo
   mecanismo com parâmetros da literatura e não foram comparados com gravações.
3. **A amplitude em milivolts não foi validada**, porque depende da calibração
   do eletrodo e do aparelho. Use as formas e os tempos com mais confiança que
   os valores absolutos.
4. **`ondas` e `ondas_antes` não são rótulos confiáveis.** Em 66 % dos ensaios
   o modelo registrou disparos **antes** do estímulo (`ondas_antes` > 0). Para
   rotular resposta/não resposta, use o sinal (`amplitude_mV`, `snr`,
   `respondeu`).
5. **Reprodutibilidade:** a `semente` reproduz exatamente a configuração e a
   planta; o áudio só sai idêntico se o ensaio for re-simulado como o primeiro
   de um processo.

## Como citar

GONÇALVES, Cairo Alberto Oliveira. *Sistema para captura e simulação de
potenciais elétricos em plantas*. Trabalho de Conclusão de Curso (Engenharia
de Computação) — Escola Politécnica e de Artes, Pontifícia Universidade
Católica de Goiás, Goiânia, 2026.

O programa que gera estes dados está em `1_Programa_Gemeo_Digital`.
