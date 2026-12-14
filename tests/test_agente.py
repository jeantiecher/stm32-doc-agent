"""Testa o laço do agente com um cliente falso: nenhuma chamada sai para a API."""
from types import SimpleNamespace as NS

import pytest

from stm32doc.agente import executar_ferramenta, perguntar
from stm32doc.biblioteca import Biblioteca


@pytest.fixture
def bib(tmp_path):
    b = Biblioteca(tmp_path)
    b.adicionar("rm0390", [
        "Introduction",
        "6.3.10 RCC AHB1 peripheral clock enable register (RCC_AHB1ENR)\n"
        "Address offset: 0x30\nBit 0 GPIOAEN: IO port A clock enable",
    ])
    return b


class ClienteFalso:
    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.pedidos = []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kwargs):
        self.pedidos.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.respostas.pop(0)


def usa_ferramenta(nome, entrada, id_="t1"):
    return NS(stop_reason="tool_use",
              content=[NS(type="tool_use", id=id_, name=nome, input=entrada)])


def texto(t, motivo="end_turn"):
    return NS(stop_reason=motivo, content=[NS(type="text", text=t)])


def test_laco_busca_e_responde_com_pagina(bib):
    cliente = ClienteFalso([
        usa_ferramenta("buscar", {"consulta": "RCC_AHB1ENR"}),
        texto("Offset 0x30 (rm0390, p. 2)."),
    ])
    r = perguntar(bib, "Qual o offset do RCC_AHB1ENR?", cliente=cliente)

    assert r.texto == "Offset 0x30 (rm0390, p. 2)."
    assert r.consultas == ["RCC_AHB1ENR"]
    resultado = cliente.pedidos[1]["messages"][-1]["content"][0]
    assert resultado["tool_use_id"] == "t1"
    assert "[rm0390, p. 2]" in resultado["content"]
    assert "is_error" not in resultado


def test_pedido_usa_modelo_ferramentas_e_fallback(bib):
    cliente = ClienteFalso([texto("ok")])
    perguntar(bib, "oi", cliente=cliente, esforco="high")
    pedido = cliente.pedidos[0]
    assert pedido["model"] == "claude-opus-5-5"
    assert pedido["output_config"] == {"effort": "high"}
    assert pedido["fallbacks"] == "default"
    assert {f["name"] for f in pedido["tools"]} == {"buscar", "ler_pagina"}
    assert pedido["tools"][0]["input_schema"]["properties"]["documento"]["enum"] == ["rm0390"]


def test_pagina_inexistente_volta_como_erro_e_o_laco_continua(bib):
    cliente = ClienteFalso([
        usa_ferramenta("ler_pagina", {"documento": "rm0390", "pagina": 99}),
        texto("Não encontrei."),
    ])
    r = perguntar(bib, "?", cliente=cliente)
    assert r.texto == "Não encontrei."
    assert cliente.pedidos[1]["messages"][-1]["content"][0]["is_error"] is True


def test_recusa_e_informada(bib):
    r = perguntar(bib, "?", cliente=ClienteFalso([NS(stop_reason="refusal", content=[])]))
    assert r.recusada


def test_resposta_cortada_avisa(bib):
    r = perguntar(bib, "?", cliente=ClienteFalso([texto("parcial", motivo="max_tokens")]))
    assert "cortada" in r.texto


def test_sem_documentos_da_erro_claro(tmp_path):
    with pytest.raises(ValueError, match="indexar"):
        perguntar(Biblioteca(tmp_path), "?", cliente=ClienteFalso([]))


def test_ferramentas_diretamente(bib):
    t, erro = executar_ferramenta(bib, "buscar", {"consulta": "GPIOAEN"})
    assert not erro and "p. 2" in t
    _, erro = executar_ferramenta(bib, "buscar", {"consulta": ""})
    assert erro
    _, erro = executar_ferramenta(bib, "apagar_tudo", {})
    assert erro


def test_biblioteca_recarrega_do_disco(bib, tmp_path):
    nova = Biblioteca(tmp_path)
    assert nova.documentos == ["rm0390"]
    assert nova.pagina("rm0390", 2).startswith("6.3.10")
    assert nova.pagina("rm0390", 3) is None
