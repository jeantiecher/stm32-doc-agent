"""Linha de comando: indexar, listar, buscar (sem API) e perguntar (com o Claude)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .biblioteca import Biblioteca

PASTA_PADRAO = Path(os.environ.get("STM32DOC_PASTA", Path.home() / ".stm32doc"))


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")

    p = argparse.ArgumentParser(prog="stm32doc", description=__doc__)
    p.add_argument("--pasta", type=Path, default=PASTA_PADRAO,
                   help=f"onde ficam os documentos indexados (padrão: {PASTA_PADRAO})")
    sub = p.add_subparsers(dest="comando", required=True)

    s = sub.add_parser("indexar", help="extrai o texto de um PDF e guarda no índice")
    s.add_argument("pdf", type=Path)
    s.add_argument("--nome", help="nome curto do documento (padrão: nome do arquivo)")

    sub.add_parser("listar", help="mostra os documentos indexados")

    s = sub.add_parser("buscar", help="busca por palavras-chave, sem usar a API")
    s.add_argument("consulta")
    s.add_argument("-k", type=int, default=5)
    s.add_argument("--doc")

    s = sub.add_parser("perguntar", help="responde uma pergunta com o Claude, citando páginas")
    s.add_argument("pergunta")
    s.add_argument("--modelo", default=None)
    s.add_argument("--esforco", default="medium", choices=["low", "medium", "high", "xhigh", "max"])

    a = p.parse_args(argv)
    bib = Biblioteca(a.pasta)

    if a.comando == "indexar":
        nome, n = bib.indexar_pdf(a.pdf, a.nome)
        print(f"{nome}: {n} páginas indexadas em {a.pasta}")
    elif a.comando == "listar":
        for doc in bib.documentos:
            print(doc)
        if not bib.documentos:
            print("Nenhum documento indexado.")
    elif a.comando == "buscar":
        for nota, t in bib.indice.buscar(a.consulta, k=a.k, documento=a.doc):
            resumo = " ".join(t.texto.split())[:300]
            print(f"[{t.documento}, p. {t.pagina}] ({nota:.1f})\n  {resumo}\n")
    elif a.comando == "perguntar":
        from .agente import MODELO_PADRAO, perguntar

        def mostrar(nome, entrada):
            alvo = entrada.get("consulta") or f"{entrada.get('documento')} p. {entrada.get('pagina')}"
            print(f"  > {nome}: {alvo}", file=sys.stderr)

        r = perguntar(bib, a.pergunta, modelo=a.modelo or MODELO_PADRAO,
                      esforco=a.esforco, ao_usar_ferramenta=mostrar)
        print(r.texto)
        return 1 if r.recusada else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
