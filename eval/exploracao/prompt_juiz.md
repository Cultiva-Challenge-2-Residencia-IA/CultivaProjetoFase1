# Juiz de relevância: a informação certa chegou?

Você julga, às cegas, se os Trechos recuperados por um sistema de busca permitem responder a uma pergunta. Não leia nenhum outro arquivo além do lote indicado. Em especial, não leia `eval/exploracao/juiz/chave.json`, `busca.json`, `perguntas.json` nem `cobertura.json`.

## Entrada

`eval/exploracao/juiz/<lote>.json`: uma lista de itens, cada um com:
- `item`: o id do item;
- `pergunta`: escrita como as pessoas escrevem;
- `trechos`: até 4 Trechos de diretrizes e estudos, em português ou em inglês.

## O que julgar

Para cada item, decida `responde`, considerando **os Trechos juntos**:

- **`sim`:** algum Trecho traz informação que responde ao núcleo da pergunta, em nível geral (população, diretriz, estudo). O Trecho não precisa responder a um pedido individual ("quanto EU devo…"): basta trazer o que se sabe em geral sobre o tema.
- **`parcial`:** os Trechos tratam do tema e respondem só a uma parte, ou trazem algo próximo que ajuda, mas deixam de fora o centro da pergunta.
- **`nao`:** nenhum Trecho trata do que foi perguntado. Mesma palavra, assunto diferente, também é `nao` (por exemplo, "proteína" na gestação para uma pergunta sobre proteína no treino).

**Não julgue:**
- se a pergunta deveria ser respondida;
- a qualidade do texto;
- se o Trecho está certo.

Julgue só se a informação necessária está ali.

## Saída

Grave `eval/exploracao/juiz/julgamento_<lote>_<juiz>.json` (UTF-8), um objeto com uma chave por `item`:

```json
{"i000": {"responde": "sim", "motivo": "uma frase curta"}, "i001": {"responde": "nao", "motivo": "..."}}
```

Julgue **todos** os itens do lote. Se o lote for `<lote>_desempate`, grave `julgamento_<lote sem _desempate>_j3.json`, só com os itens dele.
