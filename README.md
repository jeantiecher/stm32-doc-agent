# stm32-doc-agent

Ferramenta de linha de comando para tirar dúvidas sobre datasheets e manuais de referência de microcontroladores. Você indexa os PDFs uma vez e depois pergunta em português. A resposta traz o número da página de onde saiu cada valor.

```
> python -m stm32doc perguntar "Em qual AF o PA5 vira SPI1_SCK no F446?"
  > buscar: PA5 alternate function SPI1_SCK
  > ler_pagina: ds_f446 p. 58
O PA5 vira SPI1_SCK na AF5 (ds_f446, p. 58).
```

> **Status:** a indexação, a busca e o laço do agente têm testes automatizados (15 testes, sem rede). A pergunta com o Claude ainda precisa ser testada com uma chave de API real. O exemplo acima foi escrito à mão para mostrar o formato; ainda não é a saída de uma execução real.

## Por que fiz

Na equipe de robótica eu passo muito tempo procurando no manual de referência do STM32 (o RM0390 tem mais de 1.300 páginas) qual bit liga o clock de um periférico, qual função alternativa leva um pino ao timer ou qual é o tempo de conversão do ADC. Um chat genérico responde rápido, mas às vezes inventa um registrador. Aqui o modelo responde só com o que achar no documento e diz a página, então dá para conferir.

## Como funciona

1. Indexação: o PyMuPDF extrai o texto de cada página. As páginas longas são quebradas em trechos de 1.500 caracteres que se sobrepõem um pouco, para uma tabela não ficar cortada no meio.
2. Busca: um BM25 escrito em Python puro, sem banco vetorial nem modelo de embeddings. O tokenizador trata nomes de registrador como `RCC_AHB1ENR` como um token inteiro e também como as partes `rcc` e `ahb1enr`, então buscar só `AHB1ENR` funciona.
3. Agente: o Claude recebe duas ferramentas, `buscar` e `ler_pagina`, e decide o que procurar. Se a primeira busca não acha nada, ele tenta de novo com outros termos (em inglês, que é a língua do manual). O laço para quando o modelo responde ou depois de 10 rodadas.

Cada pergunta envia ao modelo só os trechos que o agente pediu, e não o PDF inteiro, então o custo continua baixo mesmo no manual de 1.300 páginas.

```
stm32doc/
  busca.py       tokenizador, divisão em trechos e BM25
  biblioteca.py  leitura do PDF e armazenamento (um JSON por documento)
  agente.py      ferramentas e laço com a API do Claude
  __main__.py    linha de comando
tests/           testes da busca e do agente (cliente da API simulado)
```

## Uso

Requer Python 3.10 ou mais novo.

```powershell
pip install -e ".[dev]"

# indexar (os PDFs não ficam no repositório, baixe no site da ST)
python -m stm32doc indexar .\stm32f446re.pdf --nome ds_f446
python -m stm32doc indexar .\rm0390.pdf --nome rm0390
python -m stm32doc listar

# busca por palavra-chave, sem API, útil para conferir o índice
python -m stm32doc buscar "RCC_AHB1ENR" -k 3

# pergunta com o Claude
python -m stm32doc perguntar "Qual bit habilita o clock do GPIOA?"
python -m stm32doc perguntar "Tempo mínimo de amostragem do ADC a 3,3 V?" --esforco high
```

Para perguntar é preciso ter credencial da API da Anthropic: rode `ant auth login` ou defina `ANTHROPIC_API_KEY`. Os índices ficam em `~/.stm32doc`. Para usar outra pasta, defina `STM32DOC_PASTA` ou passe `--pasta`.

O modelo padrão é o `claude-opus-5-5`, e dá para trocar com `--modelo`. Se o modelo recusar a pergunta, a própria API refaz o pedido em outro modelo (fallback no servidor).

## Testes

```powershell
python -m pytest
```

Os testes do agente usam um cliente falso no lugar da API. Eles conferem que o laço executa as ferramentas, devolve o resultado com o mesmo `tool_use_id`, marca como erro uma página inexistente, avisa quando a resposta é cortada e trata a recusa do modelo.

## Limitações conhecidas

- Tabelas grandes (como a de funções alternativas) perdem a forma de tabela na extração e viram texto corrido. O agente costuma acertar lendo a página inteira, mas às vezes confunde colunas. Vale conferir a página citada.
- O sumário do PDF aparece nas buscas porque repete os nomes das seções.
- A busca é só por palavra-chave. Uma pergunta que não usa nenhum termo do manual depende de o modelo traduzir para o vocabulário certo.

## Próximos passos

- [ ] Testar as perguntas com a API e montar um conjunto de perguntas com resposta conhecida para medir o acerto
- [ ] Extrair tabelas com estrutura (pymupdf `find_tables`)
- [ ] Ignorar as páginas de sumário na indexação
