from stm32doc.busca import IndiceBM25, Trecho, dividir_pagina, tokenizar


def test_registrador_vira_token_inteiro_e_partes():
    tokens = tokenizar("Bit 0 GPIOAEN do RCC_AHB1ENR")
    assert "rcc_ahb1enr" in tokens
    assert "rcc" in tokens and "ahb1enr" in tokens
    assert "do" not in tokens  # palavra vazia em português


def test_busca_acha_registrador_pela_parte():
    idx = IndiceBM25([
        Trecho("rm", 10, "RCC_AHB1ENR: AHB1 peripheral clock enable register. Bit 0 GPIOAEN."),
        Trecho("rm", 20, "USART_BRR baud rate register. DIV_Mantissa and DIV_Fraction."),
        Trecho("rm", 30, "The ADC has 19 multiplexed channels."),
    ])
    melhor = idx.buscar("AHB1ENR")[0][1]
    assert melhor.pagina == 10
    assert idx.buscar("baud rate")[0][1].pagina == 20


def test_filtro_por_documento():
    idx = IndiceBM25([Trecho("ds", 1, "TIM8 advanced timer"), Trecho("rm", 5, "TIM8 advanced timer")])
    assert [t.documento for _, t in idx.buscar("TIM8", documento="rm")] == ["rm"]


def test_consulta_sem_termos_conhecidos_volta_vazia():
    idx = IndiceBM25([Trecho("ds", 1, "VDD 1.7 V to 3.6 V")])
    assert idx.buscar("bluetooth") == []


def test_pagina_longa_vira_varios_trechos_com_sobreposicao():
    linhas = "\n".join(f"linha {i} com algum texto de registrador" for i in range(200))
    trechos = dividir_pagina("rm", 7, linhas, tamanho=500, sobreposicao=100)
    assert len(trechos) > 1
    assert all(t.pagina == 7 and len(t.texto) <= 500 for t in trechos)
    assert "linha 199" in trechos[-1].texto
    # o fim de um trecho reaparece no começo do seguinte
    assert trechos[0].texto.splitlines()[-1] in trechos[1].texto


def test_pagina_vazia_nao_gera_trecho():
    assert dividir_pagina("ds", 1, "   \n ") == []


def test_indice_vai_e_volta_de_dict():
    idx = IndiceBM25([Trecho("ds", 3, "PA5 SPI1_SCK")])
    copia = IndiceBM25.de_dict(idx.para_dict())
    assert copia.buscar("SPI1_SCK")[0][1].pagina == 3
