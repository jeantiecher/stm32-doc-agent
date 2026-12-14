"""Agente que responde perguntas sobre os documentos indexados usando o Claude.

O modelo não recebe o PDF inteiro. Ele recebe duas ferramentas, buscar e
ler_pagina, e decide sozinho o que procurar. Isso deixa a consulta barata
mesmo num manual de referência de 1.300 páginas e obriga a resposta a
citar a página de onde veio cada dado.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .biblioteca import Biblioteca

MODELO_PADRAO = "claude-opus-5-5"
MAX_RODADAS = 10

SISTEMA = """Você responde perguntas técnicas sobre microcontroladores usando \
somente os documentos indexados (datasheets e manuais de referência).

Como trabalhar:
- Use a ferramenta buscar com termos do próprio documento: nomes de registradores \
(RCC_AHB1ENR, GPIOx_MODER), de pinos (PA5), de periféricos (TIM8, USART2) e \
termos em inglês, que é a língua dos manuais.
- Se um trecho parecer cortado ou uma tabela continuar, use ler_pagina.
- Busque de novo com outros termos antes de concluir que algo não está no documento.

Como responder:
- Em português, direto ao ponto, com os valores exatos (bits, endereços, tensões, tempos).
- Cite a origem de cada dado no formato (documento, p. N).
- Se a informação não estiver nos documentos, diga isso claramente. Nunca \
complete com conhecimento geral sem avisar que não veio do documento."""


def _ferramentas(documentos: list[str]) -> list[dict]:
    doc_prop = {"type": "string", "enum": documentos,
                "description": "Documento onde buscar. Omita para buscar em todos."}
    return [
        {
            "name": "buscar",
            "description": "Busca por palavras-chave nos documentos indexados e devolve "
                           "os trechos mais relevantes com documento e página.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "consulta": {"type": "string",
                                 "description": "Palavras-chave, de preferência como aparecem no manual."},
                    "documento": doc_prop,
                },
                "required": ["consulta"],
            },
        },
        {
            "name": "ler_pagina",
            "description": "Devolve o texto completo de uma página de um documento.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "documento": {"type": "string", "enum": documentos},
                    "pagina": {"type": "integer", "minimum": 1},
                },
                "required": ["documento", "pagina"],
            },
        },
    ]


def executar_ferramenta(biblioteca: Biblioteca, nome: str, entrada: dict) -> tuple[str, bool]:
    """Executa uma ferramenta e devolve (texto, deu_erro)."""
    if nome == "buscar":
        consulta = str(entrada.get("consulta", "")).strip()
        if not consulta:
            return "Consulta vazia.", True
        achados = biblioteca.indice.buscar(consulta, k=6, documento=entrada.get("documento"))
        if not achados:
            return "Nada encontrado. Tente outros termos, em inglês ou com o nome do registrador.", False
        return "\n\n".join(f"[{t.documento}, p. {t.pagina}]\n{t.texto}" for _, t in achados), False
    if nome == "ler_pagina":
        try:
            numero = int(entrada.get("pagina"))
        except (TypeError, ValueError):
            return "Número de página inválido.", True
        texto = biblioteca.pagina(str(entrada.get("documento")), numero)
        if texto is None:
            return "Documento ou página inexistente.", True
        return f"[{entrada['documento']}, p. {numero}]\n{texto}", False
    return f"Ferramenta desconhecida: {nome}", True


@dataclass
class Resposta:
    texto: str
    consultas: list[str] = field(default_factory=list)
    recusada: bool = False


def perguntar(biblioteca: Biblioteca, pergunta: str, cliente=None,
              modelo: str = MODELO_PADRAO, esforco: str = "medium",
              ao_usar_ferramenta=None) -> Resposta:
    if not biblioteca.documentos:
        raise ValueError("Nenhum documento indexado. Rode primeiro: python -m stm32doc indexar <pdf>")
    if cliente is None:
        import anthropic
        cliente = anthropic.Anthropic()

    ferramentas = _ferramentas(biblioteca.documentos)
    mensagens: list[dict] = [{"role": "user", "content": pergunta}]
    consultas: list[str] = []

    for _ in range(MAX_RODADAS):
        resposta = cliente.beta.messages.create(
            model=modelo,
            max_tokens=16000,
            system=SISTEMA,
            tools=ferramentas,
            messages=mensagens,
            output_config={"effort": esforco},
            # Se o modelo principal recusar, a própria API refaz o pedido em outro modelo.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )

        if resposta.stop_reason == "refusal":
            return Resposta("O modelo recusou a pergunta.", consultas, recusada=True)

        # O conteúdo volta inteiro (com blocos de raciocínio) para manter o histórico válido.
        mensagens.append({"role": "assistant", "content": resposta.content})

        if resposta.stop_reason == "pause_turn":
            continue
        if resposta.stop_reason != "tool_use":
            texto = "\n".join(b.text for b in resposta.content if b.type == "text").strip()
            if resposta.stop_reason == "max_tokens":
                texto += "\n\n[resposta cortada pelo limite de tokens]"
            return Resposta(texto, consultas)

        resultados = []
        for bloco in resposta.content:
            if bloco.type != "tool_use":
                continue
            entrada = bloco.input if isinstance(bloco.input, dict) else {}
            if bloco.name == "buscar":
                consultas.append(str(entrada.get("consulta", "")))
            if ao_usar_ferramenta:
                ao_usar_ferramenta(bloco.name, entrada)
            texto, erro = executar_ferramenta(biblioteca, bloco.name, entrada)
            resultado = {"type": "tool_result", "tool_use_id": bloco.id, "content": texto}
            if erro:
                resultado["is_error"] = True
            resultados.append(resultado)
        mensagens.append({"role": "user", "content": resultados})

    return Resposta("Parei depois de muitas buscas sem chegar a uma resposta.", consultas)
