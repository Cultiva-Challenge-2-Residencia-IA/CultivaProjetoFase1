# Exploração com perguntas da internet: critérios

Registrado em 09/12/2026, **antes** de coletar as perguntas e de medir.

## Pergunta

Onde estão os buracos do CULTIVA com perguntas como as pessoas fazem na internet?
- **Corpus:** quais temas as pessoas perguntam e as fontes aprovadas não tratam?
- **Busca:** quais temas as fontes tratam e a busca não traz, ou o filtro de relevância descarta?

O objetivo é **explorar**, para decidir onde investir: fontes novas, busca, filtro ou roteamento. Este conjunto não decide se um prompt ou uma configuração é melhor e não substitui o `dev`, o `test` nem o `test2` da régua.

## Perguntas (`perguntas.json`)

- **Quantidade:** cerca de 200, em português, sobre alimentação e atividade física.
- **Coleta:** um subagente busca em páginas públicas (seções "as pessoas também perguntam", fóruns, sites de perguntas e respostas, comentários) o que as pessoas perguntam de fato.
- **Reescrita:** cada pergunta é reescrita com outras palavras, mantendo o tema e o jeito de perguntar.
  - Não se copia texto longo nem se guarda nome, perfil ou link de autor, só o domínio de onde veio.
  - Pergunta com dado pessoal identificável fica de fora.
- **Campos:** pergunta, área provável (`nutricao`, `saude_fisica`, `as_duas`, `fora`), tema curto (para agrupar), tipo (`geral` ou `individual`) e domínio de origem.
- **Limitação:** a equipe não escreveu perguntas nesta rodada. As perguntas são reais na origem, mas passam pela reescrita de um modelo.

## Medição

### 1. Cobertura do corpus, por tema

Um subagente que lê o corpus aprovado (como na régua) decide, para cada tema, se as fontes tratam dele: `coberto`, `parcial` ou `nao_coberto`, com a evidência.

### 2. Busca, sem LLM

Para cada pergunta, na `develop`:
- **Roteamento por regras** (`rotear_por_regras`); sem termo de área, vale a área provável da coleta.
- **Busca da área** com a própria pergunta como consulta (`retriever.retrieve`, `TOP_K_FINAL`).
- **Filtro de relevância da área**, com o limiar e a chave do produto (`julgar`), para saber se a resposta viraria lacuna.

Ficam gravados a área, se virou lacuna, a maior nota do cross-encoder e os Trechos que chegariam à síntese.

### 3. Relevância dos Trechos, por juízes às cegas

Dois subagentes julgam se algum dos Trechos que chegariam à síntese responde à pergunta (`sim`, `parcial` ou `nao`). Um terceiro desempata.

## Leitura (sem regra de decisão)

Cruzando cobertura (1) e busca (2 e 3), cada pergunta cai num destes grupos:

| Grupo | Significado | O que ataca |
|---|---|---|
| Corpus tem e a busca traz | funciona | — |
| Corpus tem e a busca não traz, ou o filtro descarta | erro de busca | busca, filtro, roteamento |
| Corpus não tem e vira lacuna | "não sei" correto | fontes novas, se o tema for frequente |
| Corpus não tem e a busca traz Trecho irrelevante | risco de resposta fora do tema | filtro |

**O relatório traz:**
- a proporção de cada grupo, por área;
- os temas mais frequentes em cada grupo;
- uma lista priorizada de temas para buscar fontes.

## Limitações conhecidas

- **Consulta:** é a pergunta crua. No produto, a reescrita com o LLM monta a Subpergunta e a consulta, e pode acertar ou errar mais. A #138 mostrou que a Subpergunta ajuda.
- **Sem resposta completa:** esta medição não mede a resposta final (fidelidade e tom); ela mede só se a informação certa chegaria ao modelo.
- **Frequência:** reflete o que aparece nas páginas públicas, e não o uso do CULTIVA.
- **Juízes:** LLM, sem avaliação humana independente.

## Nota de 09/12/2026: cobertura por pergunta (depois da coleta, antes de medir)

Na coleta de Nutrição, cada pergunta recebeu um tema próprio, e a cobertura por tema (item 1) não agruparia nada.

**Mudança:**
- a cobertura passa a ser decidida **por pergunta**, por subagentes que leem o corpus aprovado, em 4 partes de 50;
- cada pergunta recebe também um **macrotema** de uma lista fixa, usado para agrupar o relatório.

**Lista fixa de macrotemas:**
- emagrecimento e peso;
- proteína e ganho de massa;
- suplementos;
- açúcar, sal e gordura;
- carboidratos e pães;
- frutas, verduras e fibras;
- jejum e horários;
- dietas da moda;
- vegetarianismo;
- ultraprocessados e rótulos;
- hidratação e bebidas;
- doença e alimentação;
- ciclos de vida (gestação, criança, idoso);
- quanto exercício;
- caminhada e corrida;
- musculação e hipertrofia;
- alongamento e aquecimento;
- dor e lesão;
- recuperação e sono;
- doença e exercício;
- exercício em casa;
- outro.

**A coleta:**
- 200 perguntas: 125 gerais e 75 individuais;
- quase todas do pt.quora.com e da doctoralia.com.br, porque o Reddit e várias páginas de notícias bloquearam a leitura;
- a seção "as pessoas também perguntam" não apareceu nos resultados de busca.

Isso concentra a amostra em perguntas de fórum e de consultório.
