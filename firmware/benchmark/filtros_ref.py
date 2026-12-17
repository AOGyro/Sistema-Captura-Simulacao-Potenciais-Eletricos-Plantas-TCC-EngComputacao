# -*- coding: utf-8 -*-
"""
filtros_ref.py — os filtros do firmware, escritos em Python de forma IDÊNTICA
ao código C que roda no ESP32-C3 (pmi_no/filtros_pmi.c).

POR QUE EM PONTO FIXO (números inteiros)
  O ESP32-C3 não tem unidade de ponto flutuante (FPU). Cada soma ou
  multiplicação com 'float' vira uma sub-rotina de dezenas de instruções.
  Com inteiros, a mesma conta sai em 1 ou 2 instruções. Por isso o firmware
  guarda os coeficientes como inteiros "Q30" (o número real multiplicado por
  2^30 = 1.073.741.824) e usa um acumulador de 64 bits.
  Aqui em Python as contas usam int do Python (que não estoura), mas com as
  mesmas regras de arredondamento do C: deslocamento aritmético (>>) arredonda
  para baixo, e o resto é guardado e somado na próxima amostra ("realimentação
  do erro"). Resultado: a saída daqui e a do ESP32 são iguais bit a bit
  (conferido em bench_cpu/ pelo emulador).

AS ETAPAS (na ordem em que o firmware aplica)
  D1  validação   — feita no driver do ADC (CRC, contador), não aqui
  D2  Hampel      — troca um impulso curto pela mediana da vizinhança (janela 5 ou 7)
  D3  passa-baixa — Butterworth de 2ª ordem, limpa ruído acima da banda útil
  D4  passa-alta  — opcional; tira a deriva lenta do eletrodo (corte 0,0005 Hz)
  D5  decimação   — guarda 1 de cada N amostras para economizar rádio
"""

import math

Q = 30                      # coeficientes em Q30: valor real × 2^30
UM_Q = 1 << Q               # 1,0 em Q30


# ---------------------------------------------------------------------------
# Coeficientes (calculados uma vez; no firmware isso roda só ao mudar a configuração)
# ---------------------------------------------------------------------------
def coef_butter2_pb(fc, fs):
    """Butterworth passa-baixa de 2ª ordem pela transformação bilinear.
    Retorna (b0, b1, b2, a1, a2) já em Q30 (inteiros).
    Fórmula clássica: K = tan(π·fc/fs); norma = 1 / (1 + √2·K + K²)."""
    K = math.tan(math.pi * fc / fs)                 # pré-distorção da frequência
    norma = 1.0 / (1.0 + math.sqrt(2.0) * K + K * K)
    b0 = K * K * norma                              # numerador: K²·(1 + 2z⁻¹ + z⁻²)
    b1 = 2.0 * b0
    b2 = b0
    a1 = 2.0 * (K * K - 1.0) * norma                # denominador: 1 + a1·z⁻¹ + a2·z⁻²
    a2 = (1.0 - math.sqrt(2.0) * K + K * K) * norma
    return tuple(int(round(c * UM_Q)) for c in (b0, b1, b2, a1, a2))


def coef_pa1(fc, fs):
    """Passa-alta de 1ª ordem ("bloqueador de DC"): y = x - x_ant + a·y_ant.
    a = exp(-2π·fc/fs) (polo no lugar certo). Retorna a em Q30."""
    return int(round(math.exp(-2.0 * math.pi * fc / fs) * UM_Q))


# ---------------------------------------------------------------------------
# D2 — Hampel de 5 pontos (e mediana de 3, para comparação)
# ---------------------------------------------------------------------------
def mediana(vals):
    """Mediana de 5 ou 7 inteiros (o firmware ordena por inserção: poucas comparações)."""
    v = sorted(vals)
    return v[len(v) // 2]


class Hampel:
    """Olha as N últimas amostras (N = 5 ou 7). Se a do MEIO se afasta da
    mediana mais de 3 desvios robustos (3 × 1,4826 × MAD), ela é trocada pela
    mediana. Atraso fixo de N//2 amostras (100 ms com N = 5; 150 ms com N = 7).
    N = 7 aguenta até 3 amostras seguidas estragadas; N = 5 aguenta 2."""
    K_Q10 = 4555            # 3 × 1,4826 = 4,448 → ×1024 = 4555 (Q10)

    def __init__(self, n=7, piso_codigos=360):
        self.n = n
        self.j = []                         # janela das N últimas amostras
        self.piso = piso_codigos            # limiar mínimo: 360 códigos = 2 µV RTI
        self.trocas = 0                     # quantas amostras foram trocadas (diagnóstico)

    def passo(self, x):
        self.j.append(x)
        if len(self.j) > self.n:
            self.j.pop(0)
        meio = self.n // 2
        if len(self.j) < self.n:            # ainda enchendo: devolve a amostra mais antiga que já teria saído
            return self.j[max(0, len(self.j) - 1 - meio)]
        med = mediana(self.j)
        mad = mediana([abs(v - med) for v in self.j])
        limiar = max((mad * self.K_Q10) >> 10, self.piso)
        centro = self.j[meio]
        if abs(centro - med) > limiar:
            self.trocas += 1
            return med
        return centro


class Mediana3:
    """Mediana das 3 últimas amostras. Atraso de 1 amostra."""
    def __init__(self):
        self.j = []

    def passo(self, x):
        self.j.append(x)
        if len(self.j) > 3:
            self.j.pop(0)
        return sorted(self.j)[len(self.j) // 2]


# ---------------------------------------------------------------------------
# D3 — biquad em ponto fixo (forma direta I com realimentação do erro)
# ---------------------------------------------------------------------------
class BiquadQ30:
    def __init__(self, coefs, x0=0):
        self.b0, self.b1, self.b2, self.a1, self.a2 = coefs
        self.x1 = self.x2 = x0              # começa "já assentado" no primeiro valor
        self.y1 = self.y2 = x0
        self.erro = 0                       # resto do último deslocamento (0 … 2^30-1)

    def passo(self, x):
        acc = (self.b0 * x + self.b1 * self.x1 + self.b2 * self.x2
               - self.a1 * self.y1 - self.a2 * self.y2 + self.erro)
        y = acc >> Q                        # divide por 2^30 arredondando para baixo (igual ao C)
        self.erro = acc - (y << Q)          # guarda o que foi jogado fora
        self.x2, self.x1 = self.x1, x
        self.y2, self.y1 = self.y1, y
        return y


# ---------------------------------------------------------------------------
# D4 — passa-alta de 1ª ordem em ponto fixo
# ---------------------------------------------------------------------------
class PassaAltaQ30:
    def __init__(self, a_q30, x0=0):
        self.a = a_q30
        self.x1 = x0                        # começa com a entrada atual: saída parte de zero
        self.y1 = 0
        self.erro = 0

    def passo(self, x):
        acc = ((x - self.x1) << Q) + self.a * self.y1 + self.erro
        y = acc >> Q
        self.erro = acc - (y << Q)
        self.x1, self.y1 = x, y
        return y


# ---------------------------------------------------------------------------
# Outros métodos de suavização (D3 alternativos), para o benchmark comparar
# ---------------------------------------------------------------------------
def coef_biquad_pb_q(fc, fs, q):
    """Passa-baixa de 2ª ordem com fator de qualidade q (Butterworth 2ª: q = 0,7071).
    Duas seções com q = 0,5412 e 1,3066 formam um Butterworth de 4ª ordem."""
    K = math.tan(math.pi * fc / fs)
    norma = 1.0 / (1.0 + K / q + K * K)
    b0 = K * K * norma
    a1 = 2.0 * (K * K - 1.0) * norma
    a2 = (1.0 - K / q + K * K) * norma
    return tuple(int(round(c * UM_Q)) for c in (b0, 2.0 * b0, b0, a1, a2))


class MediaMovel:
    """Média das últimas N amostras (N = potência de 2: divide com deslocamento).
    O mais simples de todos: uma soma e uma subtração por amostra."""
    def __init__(self, n, x0):
        self.n, self.log2 = n, n.bit_length() - 1
        self.j = [x0] * n                   # começa cheio com o primeiro valor
        self.pos, self.soma = 0, x0 * n

    def passo(self, x):
        self.soma += x - self.j[self.pos]   # entra o novo, sai o mais velho
        self.j[self.pos] = x
        self.pos = (self.pos + 1) % self.n
        return self.soma >> self.log2


class EMA:
    """Média exponencial (passa-baixa de 1ª ordem): y += α·(x − y).
    α = 1 − exp(−2π·fc/fs), em Q30, com realimentação do erro."""
    def __init__(self, fc, fs, x0):
        self.a = int(round((1.0 - math.exp(-2.0 * math.pi * fc / fs)) * UM_Q))
        self.y, self.erro = x0, 0

    def passo(self, x):
        acc = self.a * (x - self.y) + self.erro
        d = acc >> Q
        self.erro = acc - (d << Q)
        self.y += d
        return self.y


def coef_fir(n_taps, fc, fs):
    """FIR de fase linear, janela de Hamming (o jeito clássico de 'janelar' o sinc).
    Coeficientes em Q30 com soma exatamente 2^30 (ganho DC = 1)."""
    m = (n_taps - 1) / 2
    h = []
    for k in range(n_taps):
        t = k - m
        sinc = 2 * fc / fs if t == 0 else math.sin(2 * math.pi * fc / fs * t) / (math.pi * t)
        h.append(sinc * (0.54 - 0.46 * math.cos(2 * math.pi * k / (n_taps - 1))))
    soma = sum(h)
    hq = [int(round(v / soma * UM_Q)) for v in h]
    hq[n_taps // 2] += UM_Q - sum(hq)       # corrige o arredondamento no coeficiente central
    return hq


class FIR:
    def __init__(self, coefs, x0):
        self.h = coefs
        self.j = [x0] * len(coefs)          # anel das últimas N entradas
        self.pos = 0

    def passo(self, x):
        n = len(self.h)
        self.j[self.pos] = x
        acc = 0
        for k in range(n):                  # h[0] multiplica a mais nova
            acc += self.h[k] * self.j[(self.pos - k) % n]
        self.pos = (self.pos + 1) % n
        return (acc + (1 << (Q - 1))) >> Q  # arredonda para o mais próximo


def cria_suavizador(tipo, fc, fs, x0):
    """tipo: 'bw2' (padrão), 'bw4', 'ema', 'mm4', 'mm8', 'fir21'."""
    if tipo == "bw2":
        return BiquadQ30(coef_butter2_pb(fc, fs), x0=x0)
    if tipo == "bw4":
        s1 = BiquadQ30(coef_biquad_pb_q(fc, fs, 0.5412), x0=x0)
        s2 = BiquadQ30(coef_biquad_pb_q(fc, fs, 1.3066), x0=x0)
        class Dois:
            def passo(self, x):
                return s2.passo(s1.passo(x))
        return Dois()
    if tipo == "ema":
        return EMA(fc, fs, x0)
    if tipo in ("mm4", "mm8", "mm16"):
        return MediaMovel(int(tipo[2:]), x0)
    if tipo == "fir21":
        return FIR(coef_fir(21, fc, fs), x0)
    raise ValueError(tipo)


# ---------------------------------------------------------------------------
# A cadeia inteira, configurável como no firmware
# ---------------------------------------------------------------------------
class Cadeia:
    def __init__(self, fs=20.0, impulso="hampel5", fc_pb=2.0, fc_pa=0.0, decima=1, suave="bw2"):
        self.fs = fs
        self.suave = suave                  # método de suavização (ver cria_suavizador)
        self.impulso = impulso              # "hampel5", "hampel7", "mediana3" ou None
        self.fc_pb, self.fc_pa, self.decima = fc_pb, fc_pa, decima
        if impulso in ("hampel5", "hampel7"):
            self.h = Hampel(n=int(impulso[-1]))
        elif impulso == "mediana3":
            self.h = Mediana3()
        else:
            self.h = None
        self.pb = self.pa = None
        self.n = 0

    def passo(self, x):
        """Recebe um código do ADC; devolve o código filtrado ou None (amostra descartada na decimação)."""
        if self.h is not None:
            x = self.h.passo(x)
        if self.fc_pb > 0:
            if self.pb is None:
                self.pb = cria_suavizador(self.suave, self.fc_pb, self.fs, x)
            x = self.pb.passo(x)
        if self.fc_pa > 0:
            if self.pa is None:
                self.pa = PassaAltaQ30(coef_pa1(self.fc_pa, self.fs), x0=x)
            x = self.pa.passo(x)
        self.n += 1
        if (self.n - 1) % self.decima:
            return None
        return x

    def processa(self, codigos):
        """Filtra um vetor inteiro; devolve (índices mantidos, saída)."""
        idx, out = [], []
        for i, c in enumerate(codigos):
            y = self.passo(int(c))
            if y is not None:
                idx.append(i)
                out.append(y)
        return idx, out
