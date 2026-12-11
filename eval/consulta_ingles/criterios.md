# Consulta em inglês na busca de Saúde Física: critérios (issue #222)

Registrado em 09/12/2026, **antes** de medir.

## Pergunta

Uma consulta extra em inglês na busca de Saúde Física faz a informação certa chegar à síntese com mais frequência?
- **Ponto de partida:** no estudo de `eval/exploracao/`, a informação chega em 44% dos itens de Saúde Física e em 81% dos de Nutrição.
- **Hipótese:** as perguntas chegam em português, e as fontes de Saúde Física estão quase todas em inglês.

## Condições (fixadas antes de medir)

Todas só em Saúde Física. A consulta extra é fundida por RRF com a busca da pergunta (`fundir_rrf`, como as consultas extras que já existem), e o filtro julga contra a pergunta original, como no produto.

| Condição | Consulta extra | Custo no produto |
|---|---|---|
| `base` | nenhuma (o produto de hoje) | nenhum |
| `hyde` | o `trecho_hipotetico` em inglês que a reescrita já gera em toda mensagem (`reescrever`) | nenhuma chamada nova ao LLM; uma busca e um reranqueamento a mais |
| `ingles1` | a 1ª consulta de `reformular(pergunta, "saude_fisica", llm)`, com termos técnicos em inglês (#105) | uma chamada curta ao LLM e uma busca a mais |
| `ingles3` | todas as consultas de `reformular` (até 3) | uma chamada curta ao LLM e até três buscas a mais |

**Geração:**
- `gemma4:e4b`, temperatura 0 e semente 136;
- a reescrita e a reformulação de cada pergunta são geradas uma vez e gravadas (`consultas.json`), e as condições usam as mesmas.

## Conjuntos

| Conjunto | Uso |
|---|---|
| `dev`: os 108 itens de Saúde Física do estudo (`eval/exploracao/`) | escolhe a condição |
| Confirmação: cerca de 100 perguntas novas de atividade física, coletadas do mesmo jeito e sem sobreposição com as 200 | **uma vez**, no fim: `base` e a condição escolhida |

## Medição

- **Relevância:** os mesmos juízes às cegas do estudo (`eval/exploracao/prompt_juiz.md`).
  - Só os itens cujos Trechos que chegam à síntese mudam em relação à `base` vão a julgamento: Trechos iguais mantêm o julgamento da `base`.
  - Os itens das condições vão misturados nos mesmos lotes, sem a condição.
- **Grupo de cada item:** pela cobertura já decidida no estudo (`funciona`, `erro_de_busca`, `nao_sei_correto`, `trecho_irrelevante`, `cobertura_subestimada`).
- **Latência:** mediana da busca e do reranqueamento por condição, e mediana da chamada de `reformular`.

## Regras de decisão

**No `dev` (escolhe a condição):**
1. **`funciona`** sobe pelo menos **10 itens** sobre a `base` (47 de 108).
2. **"Não sei" correto** (temas sem cobertura que viram lacuna): não cai mais que 1 item (5 na `base`).
3. **Escolha:**
   - entre as condições que cumprem 1 e 2, fica a de maior `funciona`;
   - se outra ficar a até 3 itens dela com custo menor (`hyde` < `ingles1` < `ingles3`), fica a mais barata.

**Na confirmação (uma vez):** a condição escolhida entra ligada por padrão se:
- `funciona` subir pelo menos **8 p.p.** sobre a `base`;
- e o "não sei" correto não cair mais que 1 item.

Senão, o código fica atrás da chave, desligado.

**Informativo:**
- itens com Trecho que responde por inteiro (`sim`);
- lacunas do filtro em temas cobertos (#195);
- latência.

## Limitações

- **`dev` já visto:** é o mesmo conjunto que mostrou o problema. Por isso a decisão final é da confirmação.
- **Juízes:** LLM, sem avaliação humana.
- **Sem resposta final:** mede se a informação chega à síntese, não a resposta.

## Nota de 09/12/2026: o conjunto de confirmação (coletado antes de medir)

O conjunto de confirmação é `perguntas_confirmacao.json`: C001 a C100, 62 individuais e 38 gerais.

**Viés da coleta:**
- **83 das 100 vêm da Doctoralia** (16 do Quora e 1 da IstoÉ), porque a busca aberta trazia sobretudo matérias de portais, e o Reddit não está acessível;
- isso puxa a amostra para condições clínicas, lesões e volta depois de cirurgia, mais que o `dev`;
- faltaram HIIT, yoga, calor e hidratação, gestação e aquecimento.

**Outras ressalvas:**
- várias perguntas foram reescritas a partir de títulos cortados dos resultados de busca, e alguns detalhes são inferência de quem coletou;
- há perguntas parecidas dentro do próprio conjunto.

**Como isso pesa na decisão:**
- o conjunto confirma se a consulta em inglês melhora a busca **nesse público**, e não substitui um conjunto com a mesma distribuição do `dev`;
- a regra da confirmação não muda.
