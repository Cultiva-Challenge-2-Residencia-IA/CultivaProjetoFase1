# Critérios da issue #195: filtro de relevância de Saúde Física

Registrados em 10/12/2026, **antes** de escrever os casos e de medir, num commit anterior ao código da
medição. O filtro (`src/rag/relevancia.py`, #105, ligado na #118 com τ = 0,0878) descartou Trechos que um
leitor às cegas escolheu como resposta em 7 dos 8 casos de Saúde Física do oráculo (#131,
`eval/oraculo/resultado.md`).

## O que se mede

O filtro recebe os 4 Trechos que a busca de Saúde Física entrega (`TOP_K_FINAL`) e descarta os de nota
do cross-encoder abaixo de τ. Ele não muda a busca. Por isso os candidatos de cada caso ficam fixos: os 4
Trechos da busca **como no produto** hoje, numa pergunta de uma área só (busca híbrida, reranker jina
com 20 candidatos, a frase da pessoa, sem a Subpergunta na busca e sem glossário, que estão desligados).

Cada par (pergunta, Trecho candidato) recebe um rótulo de referência, **relevante** ou **não relevante**,
de juízes às cegas (seção "Casos e gabarito"). Com ele:

1. **Recall do filtro** (métrica principal): dos pares relevantes, a fração que o filtro mantém.
2. **Lacuna indevida:** dos casos com pelo menos um candidato relevante, a fração em que o filtro não
   mantém nenhum Trecho (a resposta vira a lacuna explícita).
3. **Lacuna nos sem base:** dos casos sem nenhum candidato relevante, a fração em que o filtro não mantém
   nenhum Trecho. É o "não sei" que o filtro existe para dar.
4. Informativo: precisão dos mantidos (fração dos mantidos que é relevante).

O que define "sem base" é o gabarito dos candidatos, e não a intenção de quem escreveu a pergunta: se a
busca não trouxe nada que responda, a lacuna é o comportamento certo do filtro.

## Variantes (as três hipóteses da issue, e só elas)

- **Consulta julgada:** `pergunta` (a frase da pessoa, como hoje), `subpergunta` (a Subpergunta de
  Saúde Física da reescrita, em inglês; sem ela, a frase) ou `maior` (a maior das duas notas).
- **Texto julgado:** `contextualizado` (`contextualized_text`, com o cabeçalho, como hoje) ou `trecho`
  (`raw_text`).
- **Limiar:** para cada uma das 6 combinações, o τ é escolhido no `dev` pela regra abaixo.

A reescrita de cada pergunta é gerada **uma vez** com o `gemma4:e4b` (temperatura 0 e semente 136, o
protocolo da #136) e gravada; todas as variantes usam a mesma. O cross-encoder não muda (jina). Trocar de
modelo fica fora desta issue.

**Linha de base:** `pergunta` + `contextualizado` + τ = 0,0878, medida nos mesmos casos.

**Casos que não chegam ao filtro:** o "não sei" por cosseno (`fora_do_dominio`) roda antes do filtro.
O caso em que ele dispara fica registrado e fora das métricas do filtro, porque nenhuma variante o
alcança.

## Regra de decisão (só com o `dev`)

1. Para cada combinação, o τ é o **menor** valor (o que mantém mais Trechos e dá mais recall) com
   lacuna nos sem base de pelo menos a da linha de base menos 1 caso, contada em casos. Os valores
   possíveis de τ são as notas observadas no `dev` (mantém o Trecho com nota ≥ τ). A combinação só
   concorre se, nesse τ, a lacuna indevida for de no máximo 5%.
2. Ganha a combinação com maior recall do filtro. Empate (diferença de até 1 par): menor lacuna
   indevida; depois, a mais próxima do produto (`pergunta` antes de `maior` antes de `subpergunta`;
   `contextualizado` antes de `trecho`).
3. A vencedora só substitui a linha de base se o recall dela for **maior** que o da linha de base no
   `dev`. Se nenhuma combinação cumprir o item 1, ou nenhuma superar a linha de base, isso fica
   registrado e o produto não muda nesta issue.

## `test` (uma vez, no fim)

Roda uma única vez a vencedora e a linha de base, sem ajuste depois. A mudança vai para o produto se, no
`test`, a vencedora tiver recall maior que a linha de base, lacuna indevida de no máximo 5% e lacuna nos
sem base de pelo menos a da linha de base menos 1 caso. Se não cumprir, o resultado fica registrado e a
decisão volta à equipe.

## Casos e gabarito

- **Casos novos**, escritos para esta issue por um subagente do Claude que não vê o código nem os
  números do filtro. Ele lê o corpus de Saúde Física para escrever perguntas cobertas e também escreve
  perguntas de Saúde Física sem base nas fontes. Perguntas em português, do jeito que uma pessoa
  escreveria no app. Não podem repetir as perguntas da régua (#118), do oráculo (#131), de
  `eval/relevancia/` (#105) nem do golden de Saúde Física (#98).
- Cerca de 80 perguntas (perto de 60 cobertas e 20 sem base), separadas meio a meio em `dev` e `test`
  por sorteio com semente fixa, estratificado por cobertas e sem base. O `test` entra em
  `eval/holdouts.sha256.json`.
- **Gabarito:** dois subagentes julgam cada par (pergunta, Trecho candidato) às cegas, sem nota, ordem
  nem variante, com a rubrica: **relevante** se o Trecho traz informação que ajuda a responder
  diretamente a pergunta, ainda que em parte; **não relevante** se trata de outro assunto ou só tangencia
  o tema. Discordância vai a um terceiro subagente. Fica registrada a concordância entre os dois.
- **Ressalva:** o filtro foi escrito em sessões anteriores do Claude. Os juízes e o autor dos casos são
  subagentes novos, sem acesso ao filtro, às notas ou a estes critérios além da rubrica, mas são do mesmo
  modelo.
- Os casos do oráculo, da régua e da #105 **não** calibram nada. Depois da decisão, eles podem ser
  rodados só como informação (por exemplo, quantos dos 7 descartes do oráculo somem).
