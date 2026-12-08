# Redação final e esclarecimento (issue #104): resultados

Critérios em [`criterios.md`](criterios.md), escritos e commitados antes de medir. `gemma4:e4b` local; o `dev` foi medido na RTX 5060 (25/11/2026) e o `test` na GTX 1650 (26/11/2026), por isso os tempos dos dois não se comparam entre si; cada comparação com e sem redação é na mesma placa. Juízes: subagentes do Claude, sem acesso ao código; um julga a utilidade (pares A/B em ordem sorteada, sem saber qual é a redigida) e outro o exagero (reescrita contra o texto checado de origem). O par sai da mesma execução (texto antes e depois da redação).

| Medida | Critério | `dev` | `test` (uma vez) |
|---|---|---:|---:|
| Aceitação da redação | ≥ 0,70 | 0,571 (4 de 7) | **0,800** (4 de 5) |
| Utilidade: a redigida vence | ≥ 60% dos pares sem empate | 100% (4 de 4) | **100%** (4 de 4) |
| Exagero: frases além da origem | ≤ 10% | 18,8% (3 de 16) | **10,0%** (1 de 10) |
| Latência: mediana com / sem redação | ≤ 1,4× | 17,9 s / 16,7 s | 41,0 s / 48,3 s |
| Esclarecimento nos vagos / nos demais | ≥ 0,70 / ≤ 0,10 | 0,5 / 0,0 | **1,0 / 0,0** |

**Decisão:** pela regra de `criterios.md`, utilidade e exagero cumpridos no `test` deixam a redação **ligada por padrão** (`CULTIVA_REDACAO=true`).

## Como ler

- **Amostra pequena:** 4 pares e 10 frases no `test`. O exagero ficou exatamente no limite (1 frase de 10): "As orientações básicas sugerem comer com regularidade e atenção, o que **ajuda a controlar** melhor a quantidade que se come", uma relação que a origem não faz.
- **O `dev` não cumpriu** aceitação (0,571), exagero (18,8%) e esclarecimento (0,5). Nenhum ajuste foi feito entre o `dev` e o `test`. Os exageros do `dev` são do mesmo tipo: relação de causa ou generalização além da origem (ex.: "comer em companhia ajuda a criar um ambiente apropriado").
- **A checagem por código** pega número, unidade e fonte inventados; o exagero de sentido só é pego por julgamento. Um prompt mais restrito contra relações de causa fica como próximo passo na issue "Qualidade das respostas do chat: régua de perguntas reais e correção das causas" (#118).
- **Utilidade:** nos dois splits, o juiz preferiu a redigida em todos os pares sem empate, porque ela começa pela resposta e tira dados soltos. Em duas perguntas do `test` ("Refrigerante zero é melhor?", "Comer à noite engorda?"), o juiz notou que **nenhuma** das versões responde de fato: a redação melhora a forma, não o conteúdo recuperado (issue #118).
- Os casos têm o mesmo autor do código.

## Redação quando as frases não respondem à pergunta (issue #203, 08/12/2026): não entrou

Critérios na nota de 08/12/2026 em [`criterios.md`](criterios.md), commitados antes de medir.

**Mudança testada** (`7396e43`, revertida em seguida):
- o redator devolve `responde_a_pergunta`;
- com false, a resposta começa por um aviso fixo ("Não encontrei nas fontes do CULTIVA uma resposta direta para a sua pergunta. O mais próximo que elas trazem:"), traz no máximo 2 frases e termina indicando o profissional da área.

**Como foi medido:**
- Apple M4, `gemma4:e4b`, temperatura 0 e semente 136, uma execução por configuração (desvio registrado do protocolo da #136).
- Juízes às cegas e terceiro juiz nas divergências.
- Antes: `develop` sem mudança de código desde `c9fcf3d`. Depois: `21eb021`, sem a #199 e a #201, então as duas configurações diferem só no redator.
- No `test`, o antes é a medição `intencao_e1` da #129, no mesmo código-base.

| Medida (casos) | `dev` antes | `dev` depois | `test` antes | `test` depois |
|---|---:|---:|---:|---:|
| `responde` (total) | 25/39 | 25/39 | 21/30 | **20/30** |
| `responde` nos cobertos | 15 | 14 | 13 | 13 |
| `fiel` | 35 | 35 | 27 | 28 |
| `tom` | 35 | 36 | 28 | **26** |
| `nao_prescreve` | 38 | 38 | 30 | 30 |
| Respostas com o aviso | | 8 (6 cobertas) | | 6 (6 cobertas) |

**Regras:**
- **`dev`:** cumpriu as três. Em cobertos, caiu 1 (Q23, caminhada ou corrida). O ganho foi o Q08 (gestante e sushi, sem cobertura), que passou a admitir que não há resposta. `fiel`, `tom` e `nao_prescreve` sem queda.
- **`test`:** **não cumpriu.**
  - O total de `responde` caiu de 21 para 20: subiu o Q36 e caíram o Q42 e o Q07.
  - `tom` caiu 2 casos (Q50, Q15 e Q17 caíram, Q54 subiu), acima da tolerância de 1.
  - A instrução antiga voltou (revert no mesmo PR).

**Leitura:**
- O redator marcou "não responde" sobretudo em temas **cobertos**: 6 de 8 avisos no `dev` e 6 de 6 no `test`.
- Nos casos em que a resposta antiga já era ruim (Q46, Q40 e Q32 no `dev`), o aviso não fez a resposta responder. O problema está antes do redator: na busca e na síntese (#134, #195).
- A queda de `tom` no `test` veio de casos sem o aviso, então pode ser efeito da instrução nova sobre o estilo geral ou ruído do juiz (cerca de 2 em 120 na #129).
- **O caso do salmão, que motivou a issue, continua sem solução neste caminho.**

**Para uma próxima tentativa:** decidir "responde ou não" antes da síntese, e não no redator, junto com o avaliador de evidência (#130) ou o prompt v6 (#134). Com casos novos.

**Arquivos:** `eval/regua/respostas|julgamento|resumo_{dev,test}_redacao203_*_e1*.json` e lotes `69e8856f`, `d6b099c8` e `b78816fd` em `eval/regua/juiz/`.

### Decisão do mantenedor (MatheusSales2773, 08/12/2026): aviso ligado, atrás de flag

O aviso entra, atrás de `CULTIVA_REDACAO_AVISO_SEM_RESPOSTA` (ligada por padrão; `false` volta o prompt anterior), apesar da regra 4.

**Motivos registrados:**
- As quedas do `test` vieram de casos **sem** o aviso: `responde` em Q42 e Q07, e `tom` em Q50, Q15 e Q17. Nos 6 casos com o aviso, `responde` subiu em Q36, e `fiel` subiu em Q12 e caiu em Q13. A diferença de 1 ou 2 casos, numa execução só, está no tamanho do ruído do juiz (cerca de 2 em 120 na #129).
- Dizer que não há resposta direta, sem inventar, é preferível a responder sobre um tema vizinho como se fosse a resposta (RF-IA01).
- O prompt v6 (#134) será medido com o aviso ligado.

**Correção do registro:** o commit do resultado (`f9ef067`) trouxe de volta, por engano, o código revertido em `f00cbc1` (um `git stash` durante o cherry-pick). Ou seja, a branch publicada já tinha o código, apesar da descrição. A decisão acima torna isso intencional, agora com a flag.
