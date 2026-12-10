# Exploração com perguntas da internet: resultados (09/12/2026)

Critérios em [`criterios.md`](criterios.md), commitados antes de coletar e medir.

**Escopo:**
- 200 perguntas reais da internet, reescritas, sem dado de autor: 125 gerais e 75 individuais, quase todas do Quora em português e da Doctoralia;
- busca da `develop` (`0d8d6b6`), sem o LLM, com a própria pergunta como consulta;
- 225 itens de pergunta e área;
- relevância decidida por juízes às cegas (dois por item, com concordância de 90% e 20 desempates).

## 1. Corpus: falta pouco

| Cobertura (subagentes que leram o corpus) | Perguntas | % |
|---|---:|---:|
| Coberto | 86 | 43% |
| Parcial | 88 | 44% |
| Não coberto | 26 | 13% |

- Só 13% das perguntas caem em tema que as fontes aprovadas não tratam.
- **Temas mais frequentes entre os não cobertos:**
  - dor e lesão (6);
  - emagrecimento e peso (4);
  - suplementos (3);
  - ciclos de vida, doença e exercício, recuperação e sono e musculação (2 cada).

## 2. Busca: o problema é Saúde Física

| Área | Itens | Funciona | Erro de busca | "Não sei" correto | Trecho irrelevante sem cobertura | Cobertura subestimada |
|---|---:|---:|---:|---:|---:|---:|
| Nutrição | 112 | **91 (81%)** | 11 (10%) | 0 | 7 | 3 |
| Saúde Física | 108 | **47 (44%)** | **46 (43%)** | 5 | 7 | 3 |
| Fora das áreas | 5 | | | | | |

**Só as perguntas de uma área (revisão do PR #223):**
- A cobertura é decidida por pergunta, não por área.
- Numa pergunta de duas áreas coberta só pelas fontes de Nutrição (creatina, ioimbina, comer antes ou depois do treino), o item de Saúde Física conta como erro de busca.
- Ao menos 10 dos 16 erros de busca de Saúde Física em perguntas de duas áreas citam como evidência só fontes de Nutrição. Por isso, os números da tabela acima inflam o erro de Saúde Física.

O recorte abaixo (`por_area_so_ela` em `relatorio.json`) não tem esse viés:

| Área (só perguntas dela) | Itens | Funciona | Erro de busca | "Não sei" correto | Trecho irrelevante sem cobertura | Cobertura subestimada |
|---|---:|---:|---:|---:|---:|---:|
| Nutrição | 87 | **69 (79%)** | 8 (9%) | 0 | 7 | 3 |
| Saúde Física | 83 | **38 (46%)** | **30 (36%)** | 5 | 7 | 3 |

O gargalo continua em Saúde Física: 36% de erro de busca, contra 9% em Nutrição.

**Saúde Física, o que chega à síntese:**

| Resultado | Itens |
|---|---:|
| Trecho que responde (`sim`) | 8 |
| Responde em parte (`parcial`) | 42 |
| Não responde (`nao`) | 41 |
| Lacuna do filtro | 17 |

**Erros de busca de Saúde Física (46), por causa:**
- **34:** o corpus trata do tema (9 coberto, 25 parcial), e a busca não trouxe Trecho que responde;
- **12:** o filtro de relevância descartou tudo num tema que o corpus trata (4 coberto, 8 parcial). É o que a #195 descreve.

**Nutrição:** 81% funcionam. Os 11 erros se dividem entre 6 geral e 5 individual, sem um padrão dominante.

## Leitura

1. **Mais fontes não é a prioridade.**
   - O corpus cobre, total ou parcialmente, 87% do que as pessoas perguntam.
   - Mesmo os 26 temas sem cobertura somariam no máximo 13 p.p.
2. **O gargalo é a busca de Saúde Física.**
   - Nas perguntas só de Saúde Física, 36% das de um tema que o corpus trata não recebem Trecho útil (43% contando os itens de Saúde Física das perguntas de duas áreas).
   - **Causa provável: idioma.** As perguntas estão em português, e as fontes de Saúde Física estão quase todas em inglês.
   - A #138 já apontava isso: os ganhos vinham de Subperguntas com o termo em inglês, e a hipótese registrada era uma consulta extra só com a tradução para o inglês.
   - Em Nutrição, com fontes em português, a mesma busca funciona em 81%.
   - **Dado da revisão do PR #223:**
     - no corpus de Saúde Física, cerca de 94% dos Trechos estão em inglês (5.105 de 5.423, contagem aproximada por palavras frequentes);
     - mesmo assim, 64% dos Trechos recuperados (156 de 245) vêm do `guia-atividade-fisica-brasil-2021`, em português, com 124 Trechos, cerca de 2% do corpus;
     - a busca com a pergunta em português favorece a única fonte em português.
3. **O filtro de Saúde Física é a segunda causa.** Em 12 dos 108 itens, descarta tudo num tema coberto. É a #195.

## Recomendações, em ordem

1. **Consulta em inglês na busca de Saúde Física.** A pergunta é traduzida ou reescrita com os termos técnicos (pela reescrita que já existe, ou por uma chamada curta) e entra como consulta extra.
   - Pode ser medida **sem o LLM na resposta**, com este mesmo conjunto: busca, juízes de relevância e comparação de "funciona".
   - Os critérios precisam ser escritos antes, com outro conjunto para confirmar, para não ajustar neste.
2. **Recalibrar o filtro de Saúde Física (#195)** depois da consulta em inglês, porque as notas do cross-encoder mudam com ela.
3. **Fontes novas, guiadas:** dor e lesão em português, emagrecimento e suplementos. São poucas fontes, pelo coletor da #106.
4. **Nutrição:** sem mudança urgente na busca.

## Limitações

- **Consulta sem LLM:** no produto, a reescrita monta uma Subpergunta, mas ela não entra na busca (`CULTIVA_SUBPERGUNTA_NA_BUSCA_*=false`, #138). Na régua, a consulta de Saúde Física do produto também é a pergunta em português, então este estudo reflete o produto.
- **Amostra concentrada:** a maior parte vem do Quora e da Doctoralia, com perguntas de fórum e de consultório. Não é o uso do CULTIVA.
- **Trechos cortados para os juízes:**
  - `buscar` grava os primeiros 900 caracteres de cada Trecho (`raw_text[:900]`), e os juízes só viram isso;
  - o corte pegou 29% dos Trechos de Saúde Física e 26% dos de Nutrição;
  - como cerca de 95% do texto foi visto, o efeito deve ser pequeno, mas um Trecho que responde só no fim pode ter sido julgado `nao` ou `parcial`.
- **Cobertura por pergunta:** ver o recorte só com as perguntas de uma área, na seção 2.
- **Juízes LLM:** cobertura e relevância foram decididas por subagentes, sem avaliação humana.
- **Sem resposta final:** o estudo mede se a informação chega ao modelo, não a qualidade da resposta.
