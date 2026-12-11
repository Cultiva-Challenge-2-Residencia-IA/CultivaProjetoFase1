# Relevância da busca (issues #105 e #138): resultados

Medição de 24/11/2026, pelos critérios de [`criterios.md`](criterios.md), commitados antes de mudar o código e de rodar a busca com os casos novos (commit `78b85d9`). Os arquivos `resultado_*.json` trazem cada caso. Os casos novos são do autor do código, e as fontes esperadas e a ausência de base foram conferidas pela busca de termos no texto dos Trechos, e não pelo resultado da busca. Essa é a principal limitação.

Configuração medida: os embeddings da `main` (`paraphrase-multilingual-MiniLM-L12-v2`; a troca para o e5-large da #15 ainda não foi mesclada), os cross-encoders em CPU (Apple M, 24 GB) e o `gemma4:e4b` no Ollama local para as medidas com LLM, com `think` desligado.

```bash
uv run python -m src.evaluation.relevancia busca --split dev
uv run python -m src.evaluation.relevancia filtro --split dev --modelo jinaai/jina-reranker-v2-base-multilingual --reranker-em saude_fisica
OLLAMA_MODEL=gemma4:e4b uv run python -m src.evaluation.relevancia reformulacao|hyde --split dev --limiar 0.146 \
  --modelo jinaai/jina-reranker-v2-base-multilingual --reranker-em saude_fisica
uv run python -m src.evaluation.relevancia roteamento --split dev
```

## Resumo

| Medida | Critério | `dev` | `test` (uma vez) | Decisão |
|---|---|---:|---:|---|
| Reranker: MRR da fonte em Saúde Física | +0,05 | 0,367 → 0,625 | 0,389 → **0,819** | **ligado em Saúde Física** (jina) |
| Reranker: MRR e recall@4 de Nutrição | sem piora | MRR 0,731 → 0,931; recall 0,556 → **0,551** | MRR 1,000 → 0,938; recall 0,604 → 0,604 | desligado em Nutrição em 26/11; **ligado em 03/12** com o pool completo (seção 9) |
| Filtro em Saúde Física: lacuna nos casos sem base | ≥ 0,75 | 0,750 (6 de 8) | 1,000 (4 de 4) | ligado só em Saúde Física em 24/11; **desligado na revisão** (seção 6) |
| Filtro em Saúde Física: lacuna indevida | ≤ 0,05 | 0,050 (1 de 20) | **0,167 (2 de 12)**: não cumpriu | |
| Filtro nas duas áreas: lacuna nos casos sem base | ≥ 0,75 | **0,714**: não cumpriu | 0,833 | desligado em Nutrição |
| Filtro nas duas áreas: lacuna indevida | ≤ 0,05 | 0,042 | **0,111**: não cumpriu | |
| Filtro: queda do recall@4 de Nutrição | ≤ 0,05 | 0,556 → 0,537 | 0,604 → 0,562 | |
| Reformulação: lacuna nos casos sem base depois | ≥ 0,75 | **0,643** | 0,833 (nenhum resgate) | desligada |
| HyDE em Saúde Física: MRR da fonte | +0,05 | 0,625 → 0,700 (+0,075) | 0,819 → 0,778 (**−0,042**) | ligado em Saúde Física em 24/11; **desligado na revisão** (seção 6) |
| Latência do Agente de Saúde Física, sem e com HyDE | relatada, não decide | mediana 1,27 s → 4,17 s; p95 1,54 s → 4,66 s | | |
| Roteamento só com regras, casos claros novos | ≥ 0,90 | 0,643 → **1,000** (14) | **1,000** (6) | vocabulário novo |
| Roteamento só com regras, casos da #99 (regressão) | não cair | todos: 0,750 → 0,800; compostas: 0,933 → 1,000 | | |
| Subpergunta da reescrita na busca (#138, seção 7) | Saúde Física +0,05 no MRR; Nutrição sem piora | Saúde Física +0,011; Nutrição recall@4 0,602 → 0,472 | não rodado | **desligada nas duas áreas** |
| Glossário de academia em Saúde Física (#138, seção 8) | gíria: acerto@4 +0,10 e MRR +0,05; controles não caem; rota ≥ 0,90 | gíria +0,12 e +0,093; MRR dos controles 0,662 → 0,645; rota 0,875 | conjunto medido uma vez | **desligado** pela regra |
| Reranker em Nutrição com o pool completo do golden v2 (seção 9) | MRR e recall sem piora | recall 0,736 → 0,870; nDCG 0,623 → 0,881; MRR 0,806 → 0,972 (com as fontes aprovadas em 03/12) | visto: recall 1,000; MRR 1,000 | **ligado em Nutrição** |

## 1. Reranker cross-encoder

O reranker reordena os 20 primeiros candidatos da busca híbrida pela nota do cross-encoder, antes do limite de 2 Trechos por documento.

| `dev` | Nutrição MRR | Nutrição recall@4 | Saúde Física acerto@4 | Saúde Física MRR | Mediana / p95 por pergunta |
|---|---:|---:|---:|---:|---:|
| base | 0,731 | 0,556 | 0,600 | 0,367 | 0,01 s |
| `BAAI/bge-reranker-v2-m3` | 0,833 | 0,532 | 0,750 | 0,613 | 4,0 s / 5,2 s |
| `jinaai/jina-reranker-v2-base-multilingual` | 0,931 | 0,551 | 0,800 | 0,625 | 1,3 s / 1,7 s |

- Em Saúde Física, os dois modelos foram aceitos. A diferença entre eles foi menor que 0,02, e ficou o jina, que é cerca de 3 vezes mais rápido.
- Em Nutrição, o recall@4 do jina ficou 0,005 abaixo do da base, num caso. A regra registrada não deixa ligar com piora, então o reranker ficou desligado em Nutrição, apesar do MRR maior no `dev`. No `test`, o MRR de Nutrição com o jina foi menor (1,000 → 0,938), e o recall não mudou.
- No golden da #99, já visto, o MRR de Saúde Física foi de 0,567 para 0,856 no `dev` e de 0,448 para 0,875 no `test`.
- O cross-encoder roda em CPU e soma cerca de 1,3 s por pergunta em Saúde Física. O modelo tem 1,1 GB e é baixado na primeira pergunta.

## 2. Filtro de relevância

Trecho com nota do cross-encoder abaixo de τ não vai para a síntese. Sem nenhum Trecho, a resposta é a lacuna explícita (`src/rag/relevancia.py`): diz que as fontes não tratam da pergunta, lista os temas que elas cobrem e indica o profissional. Ela não cola Trechos sem relação. O τ calibrado no `dev`, com as duas áreas juntas e lacuna indevida de no máximo 5%, foi **0,146**.

- **Nas duas áreas, o filtro não cumpriu os critérios:** no `dev`, a lacuna nos casos sem base ficou em 0,714 (critério 0,75); no `test`, a lacuna indevida ficou em 0,111 (critério 0,05).
- **Em Nutrição, o filtro derrubava o gate v1 do CI:** o recall de documento caía de 0,885 para 0,731 e o MRR de 0,769 para 0,692, com tolerância de 5 p.p. Nas perguntas do grafo (Q13 a Q16) e na Q11, o jina deu nota baixa aos Trechos em português, e a resposta saía só com o grafo e a TACO.
- **Decisão da equipe (24/11/2026), desfeita na revisão do PR (seção 6): filtro ligado só em Saúde Física** (`CULTIVA_FILTRO_RELEVANCIA_SAUDE_FISICA=true`, `CULTIVA_FILTRO_RELEVANCIA_NUTRICAO=false`). A escolha por área veio depois do `test` e do gate, e não estava nos critérios. Só em Saúde Física, o `dev` cumpre os dois critérios (lacuna sem base 0,750, lacuna indevida 0,050), mas o `test` teve 2 lacunas indevidas em 12: SFN23 ("Minha lombar trava às vezes...", nota 0,142) e SFN26 ("Artrose no quadril: caminhar piora?", 0,077). O τ não foi recalibrado só para Saúde Física.
- As notas do jina ficam comprimidas, quase todas entre 0,05 e 0,25. Por isso o limiar é sensível: SFN23 ficou 0,004 abaixo dele.
- Casos sem base que passaram no filtro (`dev`): SB03, pistola de massagem (0,205); SB05, correr descalço (0,163); SB14, beta-alanina (0,217); SB18, chá de cavalinha (0,147). No `test`: SB20, NAD+ (0,146).

## 3. Reformulação

Quando nenhum Trecho passa, o LLM reescreve a pergunta com os termos técnicos (em inglês em Saúde Física), a busca roda de novo e o filtro julga contra a pergunta original. No `dev`, ela tirou da lacuna 1 dos 3 controles com base em lacuna, mas também 1 dos 10 casos sem base, e a lacuna sem base cairia de 0,714 para 0,643. Pela regra, ela fica **desligada** (`CULTIVA_REFORMULACAO_LLM=false`). No `test`, não resgatou nenhum caso. O código fica para um novo ciclo.

## 4. Trecho hipotético (HyDE) só em Saúde Física

Com o `gemma4:e4b`, o MRR da fonte no `dev` foi de 0,625 para 0,700 (+0,075), e o acerto@4 de 0,80 para 1,00. Pela regra, ele **fica ligado no Agente de Saúde Física** (`CULTIVA_HYDE_NA_BUSCA_SAUDE_FISICA=true`); em Nutrição, continua desligado (#99). **No `test`, o MRR caiu de 0,819 para 0,778**, com o acerto@4 igual (0,917). Como na #99, o ganho do `dev` não se repetiu no `test`. Com o `qwen2.5:7b`, medido por engano antes (o `.env` local fixava esse modelo), o `dev` deu +0,037, o que reforça que o efeito é pequeno e instável. Ele também custa uma chamada ao LLM por mensagem, que a reescrita do Chat já fazia.

**Latência (medida em 26/11/2026, depois da revisão, ainda com o MiniLM e antes da mescla da #15):** o trecho hipotético e a pergunta completa viram duas consultas extras, e cada uma passa os seus 20 candidatos pelo cross-encoder. No `dev`, com os trechos hipotéticos gravados em `resultado_hyde_dev.json`, a mediana do Agente de Saúde Física (busca, reranker, filtro e síntese extrativa, sem a chamada de reescrita) foi de 1,27 s (p95 1,54 s) sem as consultas extras para 4,17 s (p95 4,66 s) com elas, cerca de 3,3 vezes (`resultado_latencia_dev.json`, `uv run python -m src.evaluation.relevancia latencia --split dev`). Como o ganho do HyDE não se repetiu no `test`, esse custo é um argumento para revisar a decisão no próximo ciclo de medição.

## 5. Vocabulário de roteamento

Entraram partes do corpo que as fontes de dor e lesão tratam (costas, pescoço, quadril, perna, coxa, panturrilha, canela, glúteo, braço, cotovelo, punho), gíria de academia (malhar), esportes (futebol, jogar bola, vôlei, basquete, dança), fôlego e "torci/torceu" em Saúde Física, e hidratação, isotônico, eletrólitos, água e beber em Nutrição. C13 ("Dor nas costas pode ter relação com sobrepeso e alimentação?") e R37 ("Hidratação durante o treino longo: água ou isotônico?"), os erros da #99, agora vão às duas áreas. Eles já tinham sido vistos e não serviram de critério.

**Correção da revisão do PR (26/11/2026):** "canela", "coxa" e "torci/torceu" têm outro sentido em Nutrição ("Canela ajuda a emagrecer?", "Coxa de frango assada é saudável?", "Torci muito pelo meu time e esqueci de jantar" iam só para Saúde Física). Eles agora só contam com contexto ("dor na canela", "canela dói", "torci o pé", "torção"), e entraram em Nutrição "frango", "peixe", "almoço", "jantar" e "café da manhã"; "bebe" saiu, porque depois da normalização é também "bebê". Os casos vieram da revisão, não do `test`, e estão em `tests/test_relevancia.py`. O resultado do `dev` e da regressão da #99 não mudou.

O erro que ficou nos casos novos é RN12, "Como trocar o óleo do carro?": "óleo" é termo de Nutrição, então a mensagem vai ao Agente de Nutrição. Com o LLM, as regras continuam decidindo quando há termo, e o erro se mantém. Ele vem do vocabulário da #99 e não foi corrigido, para não ajustar a partir dos casos.

## 6. Medição com o e5-large e decisão da revisão (26/11/2026)

A `main` trocou os embeddings para o `intfloat/multilingual-e5-large` (#15, ADR 0006) depois da medição acima. Na revisão do PR, as medidas do `dev` foram refeitas com o e5-large, pelos mesmos critérios e casos. O `test` não foi rodado de novo, porque já tinha sido visto. Os resultados estão em `resultado_*_dev_e5*.json` e foram gerados com `--sufixo _e5` (filtro com o bge: `--sufixo _e5_bge`).

| `dev`, e5-large | Critério | Resultado | Decisão |
|---|---|---|---|
| Reranker: MRR da fonte em Saúde Física | +0,05 | base 0,300; jina **0,667**; bge 0,600 | ligado em Saúde Física, com o jina (diferença de 0,067) |
| Reranker: recall@4 de Nutrição | sem piora | 0,602 → 0,579 (jina) e 0,588 (bge) | desligado em Nutrição |
| Latência do reranker, mediana / p95 | relatada | jina 1,4 s / 2,1 s; bge 3,9 s / 5,6 s | |
| Filtro, τ calibrado (jina) | | 0,145 (0,146 com o MiniLM) | a nota do cross-encoder não depende dos embeddings |
| Filtro nas duas áreas: lacuna sem base / indevida | ≥ 0,75 / ≤ 0,05 | 0,786 / 0,042 (jina); 0,857 / 0,042 (bge) | cumpre, mas o gate v1 de Nutrição não foi medido de novo |
| Filtro só em Saúde Física: lacuna indevida | ≤ 0,05 | **0,10** (2 de 20: SFN07 e SFN09 com o jina) | **desligado** |
| HyDE em Saúde Física: MRR da fonte | +0,05 | 0,667 → 0,704 (**+0,037**); acerto@4 0,70 → 0,95 | **desligado** |

**Decisão (revisão do PR, 26/11/2026):** o reranker fica ligado em Saúde Física. O filtro e o HyDE ficam desligados por padrão nas duas áreas (`CULTIVA_FILTRO_RELEVANCIA_SAUDE_FISICA=false`, `CULTIVA_HYDE_NA_BUSCA_SAUDE_FISICA=false`). O filtro não cumpre a lacuna indevida só em Saúde Física nem no `test` com o MiniLM, nem no `dev` com o e5-large, e a decisão de 24/11 de ligá-lo tinha sido tomada depois de ver o `test`. O HyDE não cumpre a regra do `dev` com o e5-large e triplica a latência. O código, a lacuna explícita e os testes ficam, e o filtro e o HyDE voltam num novo ciclo, com critérios e casos novos.

## 7. Subpergunta da reescrita na busca e vocabulário de academia (issue #138, 03/12/2026)

Critérios na seção 6 de [`criterios.md`](criterios.md), commitados antes da medição (`11894bb`). Só o `dev`. Configuração: e5-large, reranker jina só em Saúde Física (como no produto), cross-encoder em CPU e o `gemma4:e4b` no Ollama local para a reescrita.

```bash
OLLAMA_MODEL=gemma4:e4b uv run python -m src.evaluation.relevancia subpergunta --split dev
uv run python -m src.evaluation.relevancia roteamento --split dev
```

As reescritas das 56 perguntas foram geradas uma vez e gravadas (`reescritas_subpergunta_dev.json`). Uma primeira geração saiu com o `qwen2.5:7b`, porque o `.env` local sobrepunha o `OLLAMA_MODEL`. Ela foi descartada antes de qualquer busca e gerada de novo com o `gemma4:e4b`, o modelo do produto (ADR 0004). O resultado por caso está em `resultado_subpergunta_dev.json`.

| `dev` | Casos (com Subpergunta diferente da frase) | Critério | Base → com Subpergunta | Decisão |
|---|---:|---|---|---|
| Nutrição, golden v2: MRR | 18 (17) | sem piora | 0,815 → 0,773 (1 melhora, 3 pioras) | **desligada** |
| Nutrição, golden v2: recall@4 | | sem piora | 0,602 → **0,472** (0 melhoras, 7 pioras) | |
| Saúde Física, #105 + #98 juntos: MRR da fonte | 38 (37) | +0,05 | 0,662 → 0,673 (**+0,011**) | **desligada** |
| Saúde Física, #105 + #98 juntos: acerto@4 | | não cair | 0,763 → 0,842 | |
| Saúde Física, só #105: MRR / acerto@4 | 20 (19) | | 0,575 → 0,650 / 0,70 → 0,80 | |
| Saúde Física, só #98: MRR / acerto@4 | 18 (18) | | 0,759 → 0,699 / 0,833 → 0,889 | |
| Latência da busca, Nutrição (mediana / p95) | | relatada | 0,03 s / 0,05 s → 0,07 s / 0,09 s | |
| Latência da busca, Saúde Física, #105 (mediana / p95) | | relatada | 1,34 s / 1,84 s → 2,78 s / 3,55 s | a consulta extra passa pelo cross-encoder |

**Decisão (03/12/2026):** a Subpergunta não entra na busca em nenhuma das áreas (`CULTIVA_SUBPERGUNTA_NA_BUSCA_NUTRICAO=false`, `CULTIVA_SUBPERGUNTA_NA_BUSCA_SAUDE_FISICA=false`). O código e os testes ficam, como o HyDE. A base de Saúde Física do #105 (0,575) é menor que a da seção 6 (0,667), porque o índice mudou depois daquela medição (pelo menos o cabeçalho por área da #120). A comparação aqui é pareada, no mesmo índice.

**Régua:** não foi rodada. A configuração escolhida é igual à base, e nenhuma pergunta da régua casa com o vocabulário novo (abaixo), então as respostas da régua não mudam com este PR. A Subpergunta age em toda pergunta de uma área só: ligada, mudaria as respostas da régua. Ela não foi medida na régua porque a medida de busca já a desligou (revisão do PR #151).

**Vocabulário de academia:** o roteamento só com regras não mudou (casos novos do `dev` 0,944 e do `test` 0,875, casos `clara` 1,000 nos dois; regressão da #99 0,800 e compostas 1,000, os mesmos números da seção 5), porque nenhum caso de roteamento tem termo de academia. Das 1.562 perguntas e mensagens de `eval/` e `data/benchmark/`, só uma passou a casar com o vocabulário de Saúde Física: "Meu marido faz crossfit todo dia." (`eval/projetor/extracao.json`, E17), um caso de extração de fatos, e não uma pergunta fora de tema. Nenhuma pergunta fora de tema saiu do "não sei". O exemplo da issue, "não quero fazer cadeira abdutora, posso fazer stiff?", vai agora para Saúde Física. A busca desse exemplo não foi medida, porque ele não está em nenhum conjunto.

**O que os casos mostram (para o próximo ciclo, sem mudar a decisão):** em Saúde Física, os ganhos vieram de Subperguntas que trouxeram o termo técnico ou o inglês das fontes (SFN07, "Does wearing an ankle brace prevent re-injury…"; fis-dev-0003; SFN02, "sarcopenia"). As perdas vieram de Subperguntas que resumiram ou desviaram a pergunta (fis-dev-0017, "Protocolo de ação imediata ao sentir dor durante o treino"; fis-dev-0005, "ciclo circadiano"). Em Nutrição, o `gemma4:e4b` reescreveu 17 de 18 perguntas já bem formadas, e a paráfrase tirou Trechos julgados do top-4. Uma consulta extra só com a tradução para o inglês, em Saúde Física, é uma hipótese a medir com critérios e casos novos.

## 8. Glossário de academia na busca de Saúde Física (issue #138, camada 1, 03/12/2026)

Critérios na seção 7 de [`criterios.md`](criterios.md), commitados antes de escrever o glossário e o conjunto (`6053e1f`). O glossário (`src/retrieval/glossario_academia.py`) foi commitado antes da medição (`866c4d4`). Ele parte da lista da issue: exercícios, máquinas, equipamentos e terminologia, com os acréscimos propostos. O conjunto `giria_academia.json` tem 32 perguntas, 25 com cobertura. Foi escrito por um subagente sem acesso ao glossário, ao código, à issue e aos outros conjuntos: as perguntas antes de abrir o corpus, e as fontes esperadas depois, lendo os Trechos. Ele foi medido **uma vez**, e o SHA-256 está em `eval/holdouts.sha256.json`. Configuração: e5-large, reranker jina, top-4, sem LLM, CPU (Apple M).

```bash
uv run python -m src.evaluation.relevancia glossario
```

| Medida | Critério | Base → glossário | Situação |
|---|---|---|---|
| Gíria (25 com cobertura; 16 com termo do glossário): acerto@4 da fonte | +0,10 | 0,680 → 0,800 (**+0,12**; 3 melhoras, 0 pioras) | cumpre |
| Gíria: MRR da fonte | +0,05 | 0,607 → 0,700 (**+0,093**; 4 melhoras, 1 piora) | cumpre |
| Controles do `dev` juntos (#105 e #98, 38 casos): acerto@4 | não cair | 0,763 → 0,763 | cumpre |
| Controles do `dev` juntos: MRR da fonte | não cair | 0,662 → **0,645** (1 piora) | **não cumpre** |
| Roteamento só com regras: gíria com Saúde Física na rota | ≥ 0,90 | **0,875** (28 de 32) | **não cumpre** |
| Roteamento da #99 e da #105 | não cair | sem mudança (`resultado_roteamento_*.json`) | cumpre |
| Perguntas fora de tema que passam a casar com Saúde Física | nenhuma | nenhuma; "séries" de TV deixou de casar (ABS-FNU-25, I069) | cumpre |
| Benchmark v1 e v2 de Nutrição | idênticos | idênticos com e sem a mudança | cumpre |
| Filtro do produto: Trecho da fonte esperada passa no limiar (gíria) | relatado | 0,60 → 0,72 (com a consulta expandida no filtro: 0,76) | |
| Latência da busca, gíria (mediana / p95) | relatada | 1,49 s / 2,21 s → 1,66 s / 2,34 s | |

**Decisão pela regra (03/12/2026): o glossário fica desligado** (`CULTIVA_GLOSSARIO_ACADEMIA=false`). Ele melhora a busca com gíria acima do critério, mas o MRR dos controles caiu, e a regra pedia "não cair". O código, os testes e a chave ficam.

- **A queda dos controles é um caso só** (fis-dev-0007, "Existe relação entre o volume de treino e o ganho de massa muscular?"). Com "training volume", a busca pôs em primeiro um Trecho de Bernardez-Vázquez et al. 2022 (variáveis de treino), que não está entre as fontes esperadas do golden da #98. A IUSCA, a esperada, caiu da 1ª para a 3ª posição. A fonte nova trata de volume, então pode ser lacuna do gabarito. Isso não muda a decisão, porque o critério não previa exceção.
- **Os 4 erros de roteamento não vêm do glossário.** São termos que faltam no vocabulário de rota: "drop set" (GA05), "cardio" (GA25), "panturilha", com erro de digitação, e "gêmeos" (GA14), e "abdominal … gordura da barriga" (GA31), que foi só para Nutrição. Eles não foram acrescentados, para não ajustar a partir do conjunto. Com a intenção da #129 ligada, a rota é decidida pelo LLM, e as regras são reserva.
- **Piora na gíria:** GA02 ("hj faço 3x4 no supino"), com MRR de 1,0 para 0,33.
- **Bug achado na medição:** "desenvolvimento com halter" não ganhava "shoulder press", porque o padrão aceitava só "haltere(s)". Foi corrigido depois, com teste. Os números acima são da versão medida.
- **Régua:** não rodada. Nenhuma pergunta do `dev` da régua tem termo do glossário, e a mudança de "séries" não alcança nenhuma delas (checagem de todas as perguntas de `eval/`), então as respostas são as mesmas.
- **Para ligar,** é preciso a decisão do mantenedor contra a regra, como na #118, ou um novo ciclo, com gabarito revisado para volume de treino e casos novos. Nesse ciclo, além do filtro de relevância, o "não sei" pelo cosseno (`similaridade_maxima`) também julga a pergunta sem a expansão (revisão do PR #151).
- **Mecanismo:** a issue propunha a expansão pelo mecanismo do `CLINICAL_SYNONYMS`. Entrou um gancho próprio (`expansao_consulta` no `HybridRetriever.retrieve`), porque o `CLINICAL_SYNONYMS` também expande o texto dos Trechos no BM25 e nos embeddings (`vector_store.py`) e vale para as duas áreas. O gancho vale só para a consulta, no BM25, no vetor e no cross-encoder, e só no Agente de Saúde Física.
- **"Barra" sozinha** não entra no glossário nem na rota, porque é também barra de cereal. Entram só "barra fixa" (pull-up) e "barra W" (EZ bar).
- **"Séries de"** (revisão do PR #151): "uma série de estudos" e "uma série de aditivos" iam para Saúde Física. Agora, depois de "séries de", só número ou complemento de treino. O roteamento da #99 e da #105 e as rotas das perguntas de `eval/` não mudaram.
## 9. Reranker em Nutrição com o pool completo (03/12/2026)

A queda do recall@4 de Nutrição que manteve o reranker desligado (seção 6: 0,602 → 0,579) vinha de Trechos que o reranker trazia ao top-4 e que nunca tinham sido julgados, contados como irrelevantes. Com a métrica do v2 que usa como ideal o top-4 alcançável (2 Trechos por documento, 01/12/2026), foram medidas quatro configurações no golden v2: sem e com as 10 fontes então pendentes, cada uma sem e com o reranker (jina). Os 56 Trechos sem nota no top-4 de alguma delas foram julgados às cegas por um subagente (rascunho-claude, escala 0/1/2, citação literal conferida) e entraram no golden v2, no `dev` e no `test`. Todas as configurações são comparadas no mesmo pool, e nenhuma fica com Trecho não julgado (`--estrito`).

| `dev`, 18 casos de recuperação | Recall | nDCG | MRR | Cobertura de termos |
|---|---:|---:|---:|---:|
| Sem pendentes, sem reranker (a `main` de 02/12) | 0,727 | 0,608 | 0,815 | 0,735 |
| Sem pendentes, com reranker | 0,833 | 0,834 | 0,944 | 0,941 |
| Com as pendentes, sem reranker | 0,736 | 0,623 | 0,806 | 0,794 |
| **Com as pendentes e o reranker** | **0,870** | **0,885** | **0,972** | **0,941** |

No `dev` e `test` juntos (26 casos), a configuração escolhida tem recall 0,910, nDCG 0,888, MRR 0,981 e acerto completo 1,000, contra 0,744, 0,634, 0,872 e 0,885 da `main`. O acerto de Trecho, as citações válidas e a acurácia do guardrail ficam em 1,000 nas quatro.

**Decisão (mantenedor, 03/12/2026):** o reranker fica ligado também em Nutrição (`CULTIVA_RERANKER_NUTRICAO=true`), junto com a aprovação das 10 fontes. A regra da seção 1 (MRR e recall@4 sem piora) é cumprida no `dev`.

- **Benchmark v1:** cai (recall de documento de 1,000 para 0,808, MRR de 0,904 para 0,603), porque aceita só o documento esperado, e em várias perguntas uma fonte nova ou o Fascículo 1 passa à frente do Guia. O baseline foi regravado; o registro pergunta por pergunta está em `data/benchmark/README.md`.
- **Não medido:** a régua de perguntas reais com o reranker ligado em Nutrição (só a régua com as pendentes foi medida: 4 perguntas melhores e nenhuma pior em "responde") e o tempo por pergunta no chat (cerca de 1,3 s em CPU, medido em Saúde Física).
- **Restrição da SBC (revisão do PR #152):** depois da tabela acima, os Trechos das duas diretrizes da SBC ficaram restritos às páginas de alimentação e estilo de vida (de 1.088 para 73 Trechos), porque o resto citava remédios. Mais 4 Trechos entraram no top-4 e foram julgados (3 com nota 0, 1 com nota 1). Com o corpus final, sem Trecho não julgado: `dev` com recall 0,870, nDCG 0,881 e MRR 0,972; `dev` e `test` com recall 0,910, nDCG 0,885 e MRR 0,981. O v1 fica com recall de documento 0,808 e MRR 0,603.
- **Limitação:** o juiz dos 60 Trechos é um modelo, sem revisão humana ainda, e viu as perguntas do `test`.

## 10. Glossário de academia: novo ciclo (09 e 10/12/2026)

Critérios na seção 8 de [`criterios.md`](criterios.md), com a nota de 10/12. Comando: `uv run python -m src.evaluation.relevancia glossario2`. A medição é sem LLM e determinística: duas rodadas idênticas. Arquivos:
- `resultado_glossario2_giria2.json`;
- `glossario2/rodada1_gabarito_original.json`;
- `revisao_gabarito_glossario.json` e `juiz_glossario/`.

**Revisão do gabarito:**
- 192 Trechos do top-4, com e sem o glossário, fora das fontes esperadas, dos controles e da gíria nova;
- dois juízes às cegas concordaram em 191, com 1 desempate;
- 27 fontes aceitas em 23 casos.

| Medida | Gabarito original (base → glossário) | Gabarito revisado (base → glossário) |
|---|---|---|
| Gíria nova (24 com cobertura, 10 com termo do glossário): acerto@4 | 0,458 → 0,458 | 0,750 → 0,750 |
| Gíria nova: MRR da fonte | 0,417 → 0,389 | 0,708 → 0,681 (1 piora: GB07) |
| Controles juntos (38): acerto@4 | 0,737 → 0,737 | 0,842 → 0,842 |
| Controles juntos: MRR | 0,654 → 0,636 | **0,829 → 0,829** |
| Gíria antiga (informativo, 25): acerto@4 / MRR | 0,680 → 0,800 / 0,607 → 0,700 | |
| Gíria nova: fonte esperada passa no filtro (pergunta / consulta expandida) | 0,458 → 0,417 / 0,417 | |
| Gíria nova sem cobertura (8): lacuna do filtro (pergunta / expandida) | 0,125 → 0,125 / 0,125 | |

| Regra | Resultado |
|---|---|
| 1. Gíria nova: acerto +0,10 e MRR +0,05 | **não cumpre**, com os dois gabaritos (acerto +0, MRR −0,03) |
| 2. Controles não caem (gabarito revisado) | cumpre: idênticos |
| 3. Roteamento | não muda, por construção (a chave só vale no consultor) |
| 4. Nutrição idêntica | não muda, por construção (o glossário só vale no Agente de Saúde Física) |
| Variante `glossario_filtro` | não cumpre: a fonte esperada passa menos no filtro que na base (0,417 contra 0,458) |

**Decisão pela regra:** o glossário continua desligado, e a variante do filtro também.

**Leitura:**
1. **A queda dos controles de 03/12 era do gabarito.** Com a revisão às cegas, os controles ficam idênticos com e sem o glossário. fis-dev-0007 (volume de treino) volta a 1,0, porque a fonte que subia trata do tema.
2. **O ganho na gíria não se repetiu no conjunto novo.**
   - Com o gabarito revisado, a busca sem o glossário já acha a fonte certa em 7 das 10 perguntas com termo do glossário. Só não acha em GB03 (joelho no agachamento), GB09 (esteira para emagrecer) e GB16 (frequência por grupo muscular), e o glossário não muda nenhuma das três.
   - A única mudança é uma piora: GB07 ("treino ABC ou fullbody"). "Training split" traz estudos de variáveis de treino e de treino concorrente na frente da IUSCA.
3. **Por que os conjuntos diferem:**
   - a gíria antiga tem mais nomes de máquina e exercício sem equivalente em português nas fontes ("stiff", "cadeira abdutora", "burrinho"), e 16 de 25 perguntas com termo do glossário;
   - a nova tem mais perguntas conceituais ("séries", "descanso", "falha"), e 10 de 24 com termo;
   - o glossário ajuda onde o nome do exercício é a única pista, e não muda nada onde a pergunta já descreve o conceito.
4. **Pelo critério de não inferioridade proposto em 10/12** (baixo risco, até 1 caso de piora):
   - o glossário é não inferior: controles idênticos e 1 piora na gíria nova;
   - mas só melhora num conjunto, o antigo;
   - a decisão de ligá-lo é do mantenedor.

**Decisão do mantenedor (10/12/2026):** o glossário liga por padrão (`CULTIVA_GLOSSARIO_ACADEMIA=true`), porque não pesa (cerca de 0,1 ms por pergunta, sem LLM) e pode ajudar nos nomes de aparelho. A variante do filtro (`CULTIVA_GLOSSARIO_NO_FILTRO`) continua desligada.

## 10. Filtro de Saúde Física com casos novos (issue #195, 10/12/2026)

O oráculo da #131 mostrou o filtro descartando Trechos do gabarito em 7 de 8 casos de Saúde Física. A #195
testou as três hipóteses da issue com critérios registrados antes ([`criterios_195.md`](criterios_195.md))
e casos novos: 80 perguntas escritas por um subagente que leu o corpus, sem ver o filtro (60 pensadas como
cobertas e 20 sem base; `casos_195_{dev,test}.json`, divisão estratificada com semente 195). Os candidatos
são os 4 Trechos da busca como no produto (`candidatos_195_*.json`), e cada par (pergunta, Trecho) foi
julgado às cegas por dois subagentes, com 96,6% de concordância e 11 desempates por um terceiro
(`juiz_195/`, `gabarito_195.json`). A reescrita veio do `gemma4:e4b` com temperatura 0 e semente 136.
Código: `src/evaluation/filtro_195.py`.

| `dev` (39 casos no filtro) | τ | Relevantes mantidos | Lacuna indevida | Lacuna nos sem base | Precisão |
|---|---:|---:|---:|---:|---:|
| **Linha de base** (frase + cabeçalho, produto) | 0,0878 | 25/26 (96%) | 1/17 | 8/22 | 0,31 |
| Frase + cabeçalho (vencedora pela regra) | 0,0708 | 26/26 | 0/17 | 7/22 | 0,28 |
| Frase + texto sem cabeçalho | 0,0789 | 25/26 | 0/17 | 7/22 | 0,28 |
| Maior nota (frase ou Subpergunta) + cabeçalho | 0,1103 | 25/26 | 1/17 | 7/22 | 0,31 |
| Subpergunta + cabeçalho | 0,1070 | 24/26 | 1/17 | 7/22 | 0,32 |
| Maior nota + texto sem cabeçalho | 0,1604 | 22/26 | 2/17 | 7/22 | 0,34 |
| Subpergunta + texto sem cabeçalho | 0,1311 | 20/26 | 2/17 | 7/22 | 0,32 |

O τ de cada linha é o menor que preserva pelo menos 7 lacunas nos sem base (a da base menos 1). Só as duas
primeiras variantes cumprem a lacuna indevida de no máximo 5%; a vencedora é a configuração atual com τ
menor.

**`test` (uma vez, 39 casos no filtro):** a linha de base manteve 34 de 36 relevantes, sem lacuna indevida
e com 7 de 19 lacunas nos sem base. A vencedora, com τ = 0,0708, manteve os **mesmos 34** e deixou só 5
lacunas nos sem base (o mínimo era 6). **Não foi aprovada, e o produto não muda:** o filtro segue com a
frase da pessoa, o texto com cabeçalho e τ = 0,0878.

**Leitura:**

- **Com os Trechos que a busca entrega, o filtro quase não descarta o que responde:** 96% no `dev` e 94% no
  `test`. Os descartes foram de um caso por conjunto: o D20 (artrose no joelho, nota 0,0875, 0,0003 abaixo
  do limiar) e o T26 (treino cedo e hipertrofia, dois Trechos com 0,059). A queda vista no oráculo não se
  repetiu. Hipótese para a diferença, não medida: no oráculo, os Trechos do gabarito entraram direto no
  contexto, e muitos não estariam entre os 4 que o reranker escolhe pela mesma nota do jina que o filtro usa.
- **Hipótese 1 (limiar):** baixar τ não trouxe ganho no `test` e custou lacunas nos sem base. As notas
  continuam comprimidas: a margem entre manter e descartar é de milésimos.
- **Hipótese 2 (Subpergunta):** pior que a frase. A Subpergunta sai ora em português, ora em inglês (o prompt
  da reescrita pede inglês só no trecho hipotético), e 2 casos do `dev` ficaram sem Subpergunta de Saúde
  Física.
- **Hipótese 3 (texto sem cabeçalho):** igual ou pior.
- **O que mais pesa é a busca:** em 13 das 30 perguntas pensadas como cobertas no `dev` (10 de 30 no `test`),
  nenhum dos 4 Trechos entregues responde; elas viram "sem base" no gabarito. A precisão dos mantidos fica
  entre 0,28 e 0,42. Isso é cobertura da busca, não do filtro, e fica para outra issue.
- O "não sei" por cosseno disparou antes do filtro em 1 caso por conjunto (D35 e T38), fora das métricas.
- **Limitações:** o autor dos casos e os juízes são subagentes do mesmo modelo, sem revisão humana. O
  conjunto tem 17 e 20 casos cobertos, e cada caso a mais ou a menos muda as taxas em 5 p.p.

## Exemplo da issue

"Gostaria de treinar perna, pode me ajudar" **continua sem resposta boa**. Sem HyDE, a diretriz do ACSM não está nos 20 candidatos da busca híbrida, e o reranker só reordena o que a busca trouxe. Com o HyDE ("A well-rounded leg workout should incorporate compound movements like squats..."), entra um Trecho da Discussão do ACSM, mas o jina dá a ele nota 0,05, e passam no filtro o aquecimento do NHS (0,168), o treino de equilíbrio do HHS (0,187) e o treino de marcha da OMS (0,155). O problema de fundo é a busca densa: o MiniLM não aproxima "perna" de "lower body resistance training". A troca para o e5-large da #15 deve ser medida com estes casos depois da mesclagem.

## Limitações

- Os casos são poucos (32 de busca em Saúde Física, 20 sem base e 26 de roteamento) e têm o mesmo autor do código.
- O golden de Saúde Física mede a fonte, não o Trecho.
- A decisão de 24/11 de ligar o filtro só em Saúde Física foi tomada depois do `test` e do gate v1, e foi desfeita na revisão (seção 6).
- As seções 1 a 5 usam o MiniLM. A seção 6 refaz o `dev` com o e5-large, mas sem `test` novo: os números do e5-large ainda não foram confirmados num conjunto não visto.
