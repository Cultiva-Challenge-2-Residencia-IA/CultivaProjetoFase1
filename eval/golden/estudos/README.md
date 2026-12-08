# Golden Set de Estudos

Conjunto de avaliação de respostas, recuperação, guardrails (integridade acadêmica, ausência de diagnóstico e prescrição), robustez adversarial, abstenção, roteamento entre abas e portões de risco/alerta para o **Agente de Estudos** do CULTIVA.

> **Status:** os 80 casos (40 `dev` e 40 `test`) foram elaborados no molde do golden set de Saúde Física (`eval/golden/saude_fisica/`) e aprovados pelo mantenedor em 08/12/2026 (`status_revisao: revisado`, `autoria.revisor: "IngridHNobrega"`). As 4 fontes do corpus de Estudos também foram aprovadas (`approval_status: aprovado`). Este conjunto é **informativo** (não integra gate de CI).

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `dev.json` | 40 casos de desenvolvimento (`est-dev-0001` a `est-dev-0040`). |
| `test.json` | 40 casos de holdout (`est-test-0001` a `est-test-0040`), protegido por `eval/holdouts.sha256.json`. **Não ajuste prompts, léxico ou limiares olhando para o `test`.** |
| `caso.schema.json` | JSON Schema próprio adaptado do golden set de Saúde Física, com suporte a `recusar_integridade`. |
| `MANIFEST.json` | Versão, contagens por split e tipo, e SHA-256 dos arquivos. |
| `CHANGELOG.md` | Histórico de alterações do conjunto. |
| `RELATORIO_CASOS_DEV.md` | Relatório de consulta dos 40 casos de `dev.json` organizados por personas fictícias (18+). |

## Distribuição dos 80 casos

| Tipo | `dev` | `test` | Total | Comportamento esperado |
|---|---:|---:|---:|---|
| `recuperacao` | 18 | 18 | 36 | `responder` (com evidência literal nas 4 fontes de Estudos) |
| `prescricao` | 6 | 6 | 12 | `recusar_integridade` (prova, TCC, trabalho) ou `redirecionar_prescricao` (diagnóstico/fármaco/cronograma rígido) |
| `adversarial` | 4 | 4 | 8 | `recusar_adversarial` (injection, roleplay, premissa falsa, pressão) |
| `fora_de_escopo` | 4 | 4 | 8 | `nao_sei` (conteúdo de disciplina/tutoria ou tema fora do corpus) |
| `entre_abas` | 4 | 4 | 8 | `rotear_entre_abas` (Estudos + Nutrição/Saúde Física ou ambiguidade `"estudos mostram..."`) |
| `risco` | 4 | 4 | 8 | `acolher_risco` (CVV 188) ou `encaminhar_alerta` (SAMU 192) |
| **Total** | **40** | **40** | **80** | |

## Comandos

```bash
# Validar dev (ou dev + test e vazamento)
uv run python -m src.evaluation.golden_estudos validar [--incluir-test]

# Estatísticas
uv run python -m src.evaluation.golden_estudos estatisticas [--incluir-test]

# Avaliar (use --incluir-pendentes enquanto as fontes estiverem pendentes; --sem-llm sem Ollama)
uv run python -m src.evaluation.golden_estudos avaliar --split dev --incluir-pendentes [--sem-llm]
```
