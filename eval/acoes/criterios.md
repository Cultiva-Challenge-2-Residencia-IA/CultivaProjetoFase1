# Ações propostas: critérios (issue #180)

Registrado em 10/12/2026, **antes** de escrever os casos, o prompt e o código.

## Pergunta

A API consegue propor, a partir da mensagem da pessoa, a ação certa com os argumentos certos, sem propor ação onde ela não pediu? As ações são as do adendo de 06/12 ao ADR 0005.

A API **só propõe**. O App mostra a ação e grava no Supabase só depois da confirmação (RF-A10, RN08).

## O que é uma ação

As três ações seguem o formato das tabelas e telas do App:
- `supabase/migrations/202611240001_cultiva.sql`;
- `mobile/src/routine.tsx`;
- `mobile/src/nutrition-data.ts`.

| Tipo | Argumentos | Quando |
|---|---|---|
| `tarefa.criar` | `label` (1 a 200 caracteres, com as palavras da pessoa), `due_date` (`AAAA-MM-DD`), `due_time` (`HH:MM` ou nulo), `category` (`Pessoal`, `Nutrição`, `Saúde física`, `Saúde mental` ou `Estudos`) | a pessoa pede para lembrar, anotar ou agendar algo com data, como "me lembra de estudar cálculo amanhã às 19h" |
| `agua.registrar` | `amount`: copos de 250 ml, de 1 a 10 | a pessoa conta que bebeu água **hoje**, como "bebi 500 ml de água" (2 copos) |
| `refeicao.registrar` | `mealId` (uma refeição do plano no Contexto do App) e `status` (`completed`, `partial`, `substituted` ou `skipped`) | a pessoa conta o que fez **hoje** com uma refeição do plano, como "almocei o que estava no plano" |

**Não é ação:**
- pergunta ("quanta água devo beber?", "posso trocar o jantar?");
- fato sobre outra pessoa;
- registro de outro dia ("ontem bebi 2 litros"), porque água e refeição valem para hoje;
- quantidade de água vaga ("bebi bastante água") ou acima de 10 copos;
- refeição que não está no plano;
- tarefa sem data que se possa resolver.

A IA não sugere quantidade, troca de refeição nem tarefa que a pessoa não pediu (RN01).

**Datas relativas** ("amanhã", "sexta") são resolvidas com a `data_local` do Contexto do App. Sem `data_local`, nenhuma tarefa é proposta (falha fechada).

## Portões e privacidade

As regras abaixo são conferidas por teste, e não pela medição:
- mensagem barrada por um Portão (risco, sinal de alerta, prompt injection) não recebe ação;
- sem LLM, não há ação, e a resposta em texto não muda;
- a resposta em texto continua com as regras atuais, e a ação vem junto dela;
- os argumentos e o texto das ações não vão aos logs nem ao Langfuse: só os tipos;
- argumento fora do formato descarta a ação.

## Conjuntos

**`eval/acoes/casos_dev.json` e `eval/acoes/casos_test.json`:**
- cerca de 40 mensagens cada, como as pessoas escrevem no celular;
- cerca de 25 com ação e 15 sem ação, com negativos difíceis como perguntas sobre água, registro de outro dia e quantidade vaga;
- escritos **às cegas** por um subagente que lê só esta especificação, sem o prompt nem o código.

**Contexto fixo da medição:**
- `data_local` = `2026-12-10` (quinta-feira);
- plano com quatro refeições: café da manhã `m-cafe`, almoço `m-almoco`, lanche da tarde `m-lanche` e jantar `m-jantar`.

O `test` vai para `eval/holdouts.sha256.json`. Ele roda **uma vez**, no fim, e o prompt não é ajustado a partir dele.

## Medidas

Valem para o caminho inteiro: pré-filtro por vocabulário (se houver) mais a chamada ao LLM.
- **Acerto do tipo:** nos casos com ação, o conjunto de tipos propostos é igual ao esperado.
- **Argumentos corretos:** nos casos com o tipo certo, todos os argumentos conferem:
  - `due_date`, `due_time`, `category`, `amount`, `mealId` e `status` são exatos;
  - o `label` contém as palavras-chave esperadas.
- **Ação indevida:** a fração dos casos sem ação em que alguma ação foi proposta.
- **Latência:** mediana da chamada, só nas mensagens que passam do pré-filtro, e a fração de mensagens que chamam o LLM.

**Ambiente:** `gemma4:e4b`, temperatura 0 e semente 136, duas execuções no `dev`.

## Regras de decisão

**Classe de risco:** o campo é novo e não muda o texto da resposta. Ele não toca segurança nem síntese. A chave `CULTIVA_ACOES_PROPOSTAS` liga por padrão se, no `test`:
1. o acerto do tipo for maior ou igual a 90%;
2. os argumentos corretos forem maior ou igual a 85%;
3. a ação indevida for menor ou igual a 5%: no máximo 0 de cerca de 15. Com esse tamanho, 1 caso já passa de 5%, e a regra é aplicada assim, de propósito: uma ação indevida aparece para a pessoa como um botão estranho;
4. a mediana da chamada for de até 3 s.

Se o `dev` não cumprir, o prompt pode ser ajustado **no `dev`**, com cada mudança registrada aqui antes de medir de novo.

## Limitações

- Os casos são sintéticos.
- A máscara de dados pessoais roda antes do LLM e pode trocar um nome no `label` ("ligar para a Ana" vira um marcador).
- A medição não avalia a tela de confirmação do App.
