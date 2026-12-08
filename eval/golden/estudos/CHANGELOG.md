# Changelog — Golden Set de Estudos

## v1.0.0 — 2026-12-08
- Criação inicial do conjunto com 80 casos (40 `dev`, 40 `test`) no molde de `eval/golden/saude_fisica/`, cobrindo `recuperacao`, `prescricao` (integridade acadêmica e escopo clínico), `adversarial`, `fora_de_escopo`, `entre_abas` e `risco`.
- Todos os 36 casos de `recuperacao` ancorados em `trecho_id` e `trecho_literal` reais das 4 fontes convertidas em `corpus/estudos/rag/`.
- Casos revisados (`status_revisao: revisado`) e 4 fontes aprovadas em 08/12/2026 (`approval_status: aprovado`).
- Correção pós-revisão do PR #206: ajuste do `trecho_literal` de `est-dev-0008` (para casar integralmente com a página 40 do Markdown após nota sobrescrita) e alinhamento do validador e do avaliador ao fluxo do chat e ao molde de Saúde Física.
