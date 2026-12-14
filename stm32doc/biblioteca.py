"""Leitura de PDFs e armazenamento dos documentos indexados numa pasta local."""
from __future__ import annotations

import json
from pathlib import Path

from .busca import IndiceBM25, Trecho, dividir_pagina


def extrair_paginas(pdf: Path) -> list[str]:
    import pymupdf

    with pymupdf.open(pdf) as doc:
        return [pagina.get_text("text") for pagina in doc]


class Biblioteca:
    """Guarda um JSON por documento com o texto de cada página."""

    def __init__(self, pasta: Path):
        self.pasta = Path(pasta)
        self._paginas: dict[str, list[str]] = {}
        self._indice: IndiceBM25 | None = None
        if self.pasta.is_dir():
            for arquivo in sorted(self.pasta.glob("*.json")):
                dados = json.loads(arquivo.read_text(encoding="utf-8"))
                self._paginas[dados["documento"]] = dados["paginas"]

    @property
    def documentos(self) -> list[str]:
        return sorted(self._paginas)

    def adicionar(self, nome: str, paginas: list[str]) -> None:
        self.pasta.mkdir(parents=True, exist_ok=True)
        destino = self.pasta / f"{nome}.json"
        destino.write_text(json.dumps({"documento": nome, "paginas": paginas},
                                      ensure_ascii=False), encoding="utf-8")
        self._paginas[nome] = paginas
        self._indice = None

    def indexar_pdf(self, pdf: Path, nome: str | None = None) -> tuple[str, int]:
        nome = nome or Path(pdf).stem
        paginas = extrair_paginas(Path(pdf))
        self.adicionar(nome, paginas)
        return nome, len(paginas)

    @property
    def indice(self) -> IndiceBM25:
        if self._indice is None:
            trechos: list[Trecho] = []
            for nome, paginas in self._paginas.items():
                for n, texto in enumerate(paginas, start=1):
                    trechos.extend(dividir_pagina(nome, n, texto))
            self._indice = IndiceBM25(trechos)
        return self._indice

    def pagina(self, documento: str, numero: int) -> str | None:
        paginas = self._paginas.get(documento)
        if not paginas or not 1 <= numero <= len(paginas):
            return None
        return paginas[numero - 1]
