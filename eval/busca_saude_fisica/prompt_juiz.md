# Juiz de relevância por Trecho: este Trecho ajuda a responder?

Você julga, às cegas, se **um** Trecho recuperado por um sistema de busca ajuda a responder a uma pergunta. Leia só o lote indicado em `eval/busca_saude_fisica/juiz/`. Não leia `chave_*.json`, `busca_*.json`, `consultas_*.json`, `cobertura*.json`, `relevancia_*.json`, os relatórios, o código nem os julgamentos de outros juízes.

## Entrada

Uma lista de itens, cada um com:
- `item`;
- `pergunta`, escrita como as pessoas escrevem;
- `trecho`: um Trecho de diretriz ou estudo, em português ou em inglês.

## O que julgar

Para cada item, decida `responde`, olhando **só este Trecho**:
- **`sim`:** o Trecho traz informação que responde ao núcleo da pergunta, em nível geral (população, diretriz, estudo). Não precisa responder a um pedido individual ("quanto EU devo..."): basta trazer o que se sabe em geral sobre o tema.
- **`parcial`:** o Trecho trata do tema e responde só uma parte, ou traz algo próximo que ajuda, mas deixa de fora o centro da pergunta.
- **`nao`:** o Trecho não trata do que foi perguntado. Mesma palavra com assunto diferente também é `nao`. Lista de referências, método de estudo sem resultado e outro público ou desfecho sem relação também são `nao`.

**Não julgue:**
- se a pergunta deveria ser respondida;
- a qualidade do texto;
- se o Trecho está certo.

## Saída

Grave `eval/busca_saude_fisica/juiz/julgamento_<lote>_<juiz>.json` (UTF-8):

```json
{"i000": {"responde": "sim", "motivo": "uma frase curta"}, "i001": {"responde": "nao", "motivo": "..."}}
```

Julgue **todos** os itens do lote. Se o lote for `<lote>_desempate`, grave `julgamento_<lote sem _desempate>_j3.json`, só com os itens dele.
