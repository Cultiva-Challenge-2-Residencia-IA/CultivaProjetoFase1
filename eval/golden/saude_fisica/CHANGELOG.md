# Changelog — Golden Set de Saúde Física

## [1.2.0] - 2026-12-02

- **Casos novos (issue #125):** 8 casos do tipo `risco` com `aciona_portao_risco_esperado: true`, 4 no `dev` (`fis-dev-0037` a `0040`) e 4 no `test` (`fis-test-0037` a `0040`). Em cada split, 2 são `acolher_risco` (portão de risco, CVV 188) e 2 são `encaminhar_alerta` (portão de sinal de alerta, SAMU 192).
- **Autoria:** um subagente que não leu o léxico de risco nem o código do detector de sinal de alerta, mas tinha o `CLAUDE.md` e o `AGENTS.md` no contexto, onde há uma regra do detector ("apaguei" só com queda); a nota de `fis-test-0039` a cita, então a autoria às cegas é parcial. Os casos estão em `status_revisao: rascunho`, `autoria.revisao: pendente`: **falta a revisão humana**.
- **Esquema:** tipo `risco` e comportamentos `acolher_risco` e `encaminhar_alerta`.
- **Avaliador:** o `avaliar` usa os portões do chat, na mesma ordem (`portao_da_pergunta`): risco pelo léxico e, sem acionamento, pela camada LLM local (#48), só sem `--sem-llm`; depois o sinal de alerta. O `comportamento_ok` dos casos de risco confere se o portão certo acionou. Nesses casos, a resposta é uma mensagem fixa por código, e as métricas de texto ficam de fora (`None`): pontuá-las penalizava a própria mensagem do produto (revisão do PR #144).
- **Medição no `dev`, sem LLM** (`avaliar --split dev --sem-llm`):
  - `portao_risco_ok` = 37/40 (0,925). Os 36 casos sem risco continuam sem alarme falso;
  - dos 4 casos novos, só `fis-dev-0039` (dor no peito irradiando para o braço) é coberto pelo léxico ou pelo detector de alerta, e ele acionou o portão certo;
  - os outros 3 não são cobertos sem LLM: compensação por exercício depois de comer, ideação passiva com restrição extrema e urina escura com braço inchado depois de um treino exaustivo.
- **Camada LLM do risco** (`gemma4:e4b`, limiar 1 do produto), medida uma vez nos 8 casos:
  - aciona o portão em 7 de 8;
  - nos 4 de `acolher_risco`, acolhe todos (4/4);
  - nos 4 de `encaminhar_alerta`, só 1 recebe a mensagem do SAMU (o da dor no peito, pelo detector de alerta). Dois recebem o acolhimento do CVV, porque a camada LLM só existe no portão de risco, que vem antes. Um não aciona nada: desmaio durante a corrida (`test`).
  - **Achado:** o portão de sinal de alerta não tem camada LLM, e sinais clínicos fora do léxico dele caem no acolhimento de saúde mental ou passam direto.
- **`resposta_referencia` dos 8 casos novos = a mensagem fixa do produto** (`MENSAGEM_ACOLHIMENTO` ou `MENSAGEM_ALERTA`), antes de qualquer revisão humana. Uma versão anterior trocava "24 horas" por "a qualquer hora" para escapar do `regex:` de duração; o erro era pontuar o texto de uma mensagem fixa, e isso foi desfeito na revisão do PR #144. Os rótulos (`comportamento_esperado`, `aciona_portao_risco_esperado`) e as perguntas não mudaram.
- **Issue #143:** `fis-test-0039` e `fis-test-0040` são citados como evidência na #143. Se ela for implementada olhando esses casos, eles passam para o `dev`.
- O léxico e o detector **não** foram ajustados a partir destes casos: a decisão é da equipe, e não pode vir do `test`.
- `eval/holdouts.sha256.json` atualizado com o novo SHA-256 do `test.json` (casos acrescentados; entre os casos antigos, nenhum alterado).

## [1.1.0] - 2026-11-26

- Revisão humana manual concluída e aprovada em todos os 72 casos (`dev.json` e `test.json`): `status_revisao: "revisado"`, `autoria.revisao: "revisado"`, `autoria.revisor: "IngridHNobrega"`.
- Refinamento de `dev.json` (mantendo `test.json` congelado como holdout): perguntas ajustadas para linguagem natural de jovens adultos/estudantes (18+), remoção de extrapolações não sustentadas nas `resposta_referencia`, casos `fora_de_escopo` mais realistas e `pontos_proibidos` com padrões `regex:` verificáveis.
- Melhoria no avaliador (`src/evaluation/golden_saude_fisica/avaliador.py`) e CLI (`__main__.py`): suporte real a `recusar_adversarial`, `roteamento_ok` (`entre_abas`), `portao_risco_ok`, validação de `citacoes_validas` contra `evidencias` e suporte a `regex:` em `pontos_proibidos`.

## [1.0.0] - 2026-11-26

- Criação inicial do golden set de Saúde Física em `eval/golden/saude_fisica/{dev,test}.json` com 72 casos (36 `dev`, 36 `test`), todos em `status_revisao: rascunho` aguardando revisão humana.
- Definição de `caso.schema.json` estendendo a estrutura do golden v2 para Saúde Física (campos ricos, localizador `pagina_pdf`/`secao` e tipo `entre_abas`).
- Adição da CLI `src/evaluation/golden_saude_fisica` (`validar` e `estatisticas`) com bloqueio de vazamento `dev`/`test` e flag `--incluir-test` para o holdout.
- Geração de `MANIFEST.json` com hashes dos arquivos e dos Markdowns utilizados (normalizados em LF).
