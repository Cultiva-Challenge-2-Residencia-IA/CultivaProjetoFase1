# Juiz da revisão do gabarito: o Trecho trata do que a pergunta pede?

Você julga, às cegas, Trechos que uma busca trouxe para perguntas de atividade física. Leia só `eval/relevancia/juiz_glossario/lote.json` (ou `lote_desempate.json`, se indicado). Não leia `chave.json`, os resultados, os goldens, o código nem os outros julgamentos.

## Entrada

Uma lista de itens, cada um com:
- `item`;
- `pergunta`;
- `trecho`: o texto de um Trecho de diretriz ou estudo, em português ou em inglês.

## O que julgar

Para cada item, decida `trata`:
- **`sim`:** o Trecho traz informação que ajuda a responder ao núcleo da pergunta, em nível geral (estudo, diretriz, recomendação). Não precisa responder tudo.
- **`nao`:** o Trecho fala de outra coisa, ou só usa as mesmas palavras em outro sentido. Exemplos: uma lista de referências, um método de estudo sem resultado, ou outro público ou desfecho sem relação.

Julgue só se a informação está ali, e não a qualidade do texto.

## Saída

Grave `eval/relevancia/juiz_glossario/julgamento_<juiz>.json` (UTF-8):

```json
{"i000": {"trata": "sim", "motivo": "uma frase curta"}}
```

Julgue **todos** os itens. No desempate, grave `julgamento_j3.json` só com os itens do `lote_desempate.json`.
