# Issue #202: Trecho de outra população em pergunta geral (Nutrição), resultado

Registrado em 10/12/2026. Critérios definidos antes de rotular e de medir, em
[`criterios.md`](criterios.md), num commit anterior ao código. Código: `src/rag/populacao.py` (filtro),
`src/evaluation/populacao.py` (rótulo e medição), `corpus/scripts/config/populacao.yaml` (rótulos).

## Conclusão

**O filtro funciona, mas o rótulo não passou, e o filtro fica desligado** (`CULTIVA_FILTRO_POPULACAO_NUTRICAO=false`).

- No `dev`, os casos de pergunta geral com Trecho de outra população na síntese caíram de **10 de 16
  (62,5%) para 0**. Os casos com população citada continuaram iguais (8 de 16 com Trecho dessa população
  antes e depois), e nenhum caso virou lacuna.
- O rótulo do pipeline teve precisão de **32 de 40 (80%)** nos Trechos julgados do `dev`; o critério
  pedia 90%. Pela regra registrada, o filtro não é ligado, e a medição do filtro no `test` **não foi
  rodada**.
- O erro está quase todo na camada do LLM em lote, que marca como específico o Trecho que só lista
  públicos de passagem. As regras por fonte e por seção acertam 91% (diagnóstico abaixo).

## Como foi medido

- **Rótulos:** três camadas, nesta ordem: o rótulo do Trecho (o LLM local em lote, `gemma4:e4b`,
  temperatura 0, semente 136, prompt `populacao-v1`, nos 259 Trechos que as regras deixavam como `geral`
  mas citavam um público no texto; 153 saíram específicos), a seção (por exemplo "Ômega 3 na gestação",
  "CRIANÇAS E ADOLESCENTES") e a fonte inteira (as diretrizes de diabetes, hipertensão e dislipidemia e o
  protocolo de hipertensão). Em Nutrição, 392 dos 3.027 Trechos ficaram com população específica.
- **Casos:** 64 perguntas novas de Nutrição escritas por um subagente que não viu o código
  (`casos_brutos.json`): 32 gerais sobre temas com Trechos de público específico, 16 com a população na
  pergunta e 16 com a população num Fato do Usuário. Divididas meio a meio, estratificadas pelo tipo
  (semente 202); o `test` está em `eval/holdouts.sha256.json`.
- **Busca:** a de Nutrição como no produto (`top_k` 4), sem LLM. Com o filtro, a busca traz 12
  candidatos, tira os de outra população e corta em 4; em nenhum caso os 4 primeiros da busca ampliada
  diferiram dos da busca normal.
- **Gabarito:** os 243 Trechos distintos que chegaram à síntese em alguma configuração (`dev` e `test`)
  foram rotulados às cegas por dois subagentes, sem a pergunta e sem o rótulo do pipeline, com 97,5% de
  concordância e 6 desempates por um terceiro (`juiz/`, `gabarito.json`).

## `dev`

| Métrica | Hoje | Com o filtro | Critério |
|---|---:|---:|---|
| A: pergunta geral com Trecho de outra população | 10/16 (62,5%) | **0/16** | ≤ metade e ≤ 10%: cumpre |
| B: população citada com Trecho dessa população | 8/16 | 8/16 | ≥ hoje − 1: cumpre |
| C: casos sem Trecho (lacuna) | 0 | 0 | ≤ hoje + 1: cumpre |
| D: precisão do rótulo do pipeline | — | **32/40 (80%)** | ≥ 90%: **não cumpre** |

A cobertura do rótulo foi de 32 de 32: todo Trecho que os juízes marcaram como específico também estava
marcado pelo pipeline. O problema é marcar demais.

**Erros do rótulo no `dev` (8):** 6 vêm do LLM em lote, todos Trechos que citam públicos numa lista ou
de passagem (o formulário de marcadores com faixas etárias do Fascículo 1, o resumo da SBAN sobre
hidratação, regras de rotulagem e de própolis da Anvisa, o ferro na SBME, o ovo e o colesterol no
MS/UFMG). Os outros 2 vêm da regra por fonte e são de fronteira: um estudo de prevenção na população
geral dentro da diretriz de diabetes e o formulário genérico dentro do protocolo de hipertensão.

**Diagnóstico por camada** (feito depois da decisão, não muda a regra):

| Camada | `dev` | `test` |
|---|---:|---:|
| Fonte e seção | 20/22 (91%) | 22/24 (92%) |
| LLM em lote | 12/18 (67%) | 7/13 (54%) |

**Ressalva sobre o `test`:** esse diagnóstico leu o gabarito dos Trechos do `test`. A medição do filtro
no `test` não rodou, mas uma nova versão dos rótulos não deve usar este `test` para decidir: precisa de
casos novos.

## O caso da issue

"Posso comer 5kg de salmão?" não está nos casos. Os três Trechos da p. 111 do MS/UFMG (seção "Ômega 3 na
gestação") têm `populacao: ["gestacao_lactacao"]` pela regra de seção; com o filtro ligado, eles saem de
uma pergunta que não cita gestação (teste em `tests/test_populacao.py`). O que sobra ainda pode não
tratar da quantidade: isso é o juiz de relevância, fora desta issue.

## Próximo passo (decisão da equipe)

1. **Revisar os 153 rótulos do LLM**, como a issue pede (revisão humana), ou **tirar a camada do LLM** e
   ficar só com fonte e seção, que acertam acima de 90% mas cobrem menos Trechos.
2. Qualquer das duas é uma versão nova dos rótulos: registrar um adendo aos critérios, escrever casos
   novos para o `test` e medir de novo antes de ligar o filtro.
3. Confirmar as categorias (obesidade, vegetarianos e praticantes de exercício ficaram como `geral`) e o
   tratamento do pré-diabetes (hoje junto de `diabetes`).

## Limitações

- O autor dos casos, os juízes e o rotulador são modelos; a revisão humana dos rótulos está pendente.
- 16 casos por tipo no `dev`: cada caso muda as taxas em cerca de 6 p.p.
- A população da pergunta vem de regras de vocabulário; a variante pela reescrita (self-query) não foi
  medida, porque as regras não falharam no item B.
