"""Divisão do texto em trechos e busca BM25, sem dependências externas.

O tokenizador foi pensado para documentação de MCU: nomes como RCC_AHB1ENR,
GPIOx_MODER ou TIM8_CH1 viram um token inteiro e também as partes separadas
pelo sublinhado, então "AHB1ENR" acha "RCC_AHB1ENR" e vice-versa.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, asdict

_PALAVRA = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")
_IGNORAR = {
    # inglês
    "the", "a", "an", "of", "to", "in", "is", "and", "or", "for", "on", "by",
    "be", "it", "this", "that", "with", "as", "are", "at", "from", "can",
    # português
    "o", "os", "as", "de", "da", "do", "das", "dos", "e", "em", "um", "uma",
    "que", "qual", "quais", "como", "para", "por", "no", "na", "nos", "nas",
}


def tokenizar(texto: str) -> list[str]:
    tokens: list[str] = []
    for palavra in _PALAVRA.findall(texto.lower()):
        if palavra in _IGNORAR:
            continue
        tokens.append(palavra)
        if "_" in palavra:
            tokens.extend(p for p in palavra.split("_") if p and p not in _IGNORAR)
    return tokens


@dataclass
class Trecho:
    documento: str
    pagina: int  # numerada a partir de 1, como no leitor de PDF
    texto: str


def dividir_pagina(documento: str, pagina: int, texto: str,
                   tamanho: int = 1500, sobreposicao: int = 300) -> list[Trecho]:
    """Quebra uma página longa em janelas que se sobrepõem, cortando em fim de linha."""
    texto = texto.strip()
    if not texto:
        return []
    if len(texto) <= tamanho:
        return [Trecho(documento, pagina, texto)]
    trechos = []
    inicio = 0
    while inicio < len(texto):
        fim = min(inicio + tamanho, len(texto))
        if fim < len(texto):
            quebra = texto.rfind("\n", inicio + tamanho // 2, fim)
            if quebra != -1:
                fim = quebra
        trechos.append(Trecho(documento, pagina, texto[inicio:fim].strip()))
        if fim >= len(texto):
            break
        inicio = max(fim - sobreposicao, inicio + 1)
    return trechos


class IndiceBM25:
    def __init__(self, trechos: list[Trecho], k1: float = 1.5, b: float = 0.75):
        self.trechos = trechos
        self.k1, self.b = k1, b
        self._freqs = [Counter(tokenizar(t.texto)) for t in trechos]
        self._tamanhos = [sum(f.values()) for f in self._freqs]
        self._media = (sum(self._tamanhos) / len(self._tamanhos)) if trechos else 0.0
        df: Counter[str] = Counter()
        for f in self._freqs:
            df.update(f.keys())
        n = len(trechos)
        self._idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def buscar(self, consulta: str, k: int = 6,
               documento: str | None = None) -> list[tuple[float, Trecho]]:
        termos = tokenizar(consulta)
        resultado = []
        for i, freq in enumerate(self._freqs):
            trecho = self.trechos[i]
            if documento and trecho.documento != documento:
                continue
            nota = 0.0
            norma = self.k1 * (1 - self.b + self.b * self._tamanhos[i] / (self._media or 1))
            for termo in termos:
                tf = freq.get(termo)
                if tf:
                    nota += self._idf[termo] * tf * (self.k1 + 1) / (tf + norma)
            if nota > 0:
                resultado.append((nota, trecho))
        resultado.sort(key=lambda par: -par[0])
        return resultado[:k]

    def para_dict(self) -> dict:
        return {"trechos": [asdict(t) for t in self.trechos]}

    @classmethod
    def de_dict(cls, dados: dict) -> "IndiceBM25":
        return cls([Trecho(**t) for t in dados["trechos"]])
