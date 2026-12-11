# ADR 0007: Custos e construir ou comprar

* **Status:** Proposta técnica; aprovação formal da equipe pendente
* **Data:** 2026-12-11
* **Escopo:** custo da IA por usuário ativo (RNF07), custo de imagem (RNF19) e limite de uso de IA (RN13) da Documentacao-Cultiva; escolha entre construir e contratar cada componente do sistema em produção
* **Evidência:** `eval/comparacao_modelos/resultados.md` (seção Custo); métricas de produção do Langfuse de 11/12/2026; preços oficiais consultados em 11/12/2026 (fontes abaixo). A análise completa, com cenários, está na página "Custos e construir ou comprar" da Documentacao-Cultiva.

## Contexto

Os requisitos RNF07 (custo da IA por usuário ativo) e RN13 (limite de uso de IA) estavam com o valor em aberto (`X`), e o ADR 0003 registra que nenhum ensaio de custo total havia sido feito. Com a saída do Groq e a escolha do modelo pela pessoa (adendos de 11/12/2026 ao ADR 0003), o custo deixou de ser zero: o DeepSeek é cobrado por token, e a VPS depende de um crédito de estudante que acaba.

## Decisão

1. **Construir o que é central ou sensível; comprar o resto.** O gemma local (Ollama, em computador com GPU da equipe), os embeddings e o reranker locais, o ChromaDB embutido e os guardrails são código ou máquina própria. O DeepSeek (por escolha da pessoa), o Langfuse Cloud, o Supabase, o Tailscale Funnel, o Cloudflare Pages, o GitHub Actions e o GHCR são contratados ou gratuitos. A VPS da API é alugada na Azure.
2. **Não alugar GPU na nuvem.** Uma T4 custa US$ 0,526 por hora (US$ 384 por mês) e uma A10, US$ 3,84 por hora (US$ 2.803 por mês), contra US$ 0,0018 por pergunta no DeepSeek fora do pico. Com 5 interações por pessoa por dia e todas na IA externa, a T4 só compensaria com cerca de 700 a 1.400 pessoas ativas. O computador próprio fica pelo critério de privacidade, e não de custo.
3. **Valores propostos (a aprovar):**
   * **RNF07:** custo variável da IA externa de até **R$ 3,00 por usuário ativo por mês**, com 5 interações por dia (teto do cenário: 150 perguntas por mês a US$ 0,0036, câmbio de R$ 5,50).
   * **RNF19:** segue somado ao RNF07. O custo da visão do DeepSeek não foi medido, porque a visão ainda não foi testada com a API real.
   * **RN13:** máximo de **20 interações por dia por pessoa** na IA externa, sem limite diário na IA do Cultiva (custo fixo). O pior caso de uma pessoa fica em R$ 11,88 por mês.
4. **O limite da RN13 ainda não existe no código.** A API só limita a taxa (`CULTIVA_LIMITE_POR_MINUTO`, 6 por minuto por pessoa). Implementá-lo é uma issue à parte.

## Números que sustentam a decisão

| Item | Valor | Tipo |
|---|---|---|
| Pergunta no DeepSeek (`deepseek-flash`), fora do pico | US$ 0,0018 (100 perguntas, cerca de US$ 0,18) | Medido |
| Pergunta no pico (dobro) | US$ 0,0036 | Preço oficial |
| Tokens do DeepSeek em 24 h de produção | cerca de 100 mil (US$ 0,03) | Medido, Langfuse de produção |
| VPS Azure B2as_v2, Linux, North Central US | US$ 0,0752 por hora, US$ 54,90 por mês (disco e IP à parte) | Preço oficial |
| Langfuse Cloud | gratuito até 50 mil unidades por mês; Core a US$ 29 com 100 mil, mais US$ 8 por 100 mil | Preço oficial |
| Interações por pessoa, unidades do Langfuse por chat, câmbio, consumo de energia | 5 por dia, 40, R$ 5,50 por US$, 30 W ligado mais 150 W por 2 h por dia | **Hipótese** |

Total por mês, com 50% das pessoas na IA externa: cerca de US$ 90 com 10 pessoas ativas (a VPS e o Langfuse dominam), US$ 142 a 156 com 100 e US$ 696 a 831 com 1.000. Com 1.000 pessoas, o Langfuse (US$ 501 na hipótese de 40 unidades por chat) passa o DeepSeek (US$ 135 a 270).

## Consequências

* O custo variável da IA é pequeno; o que pesa são os custos fixos (VPS e observabilidade). Quando o crédito do Azure acabar, os US$ 54,90 por mês da VPS precisam de um responsável ou de uma máquina menor.
* A observabilidade escala com o uso. Antes de abrir para muita gente, medir as unidades reais por chat na tela de uso do Langfuse e, se preciso, amostrar uma fração dos traces em produção.
* O projeto gratuito do Supabase pausa depois de uma semana sem atividade; um piloto com pausas pede o plano Pro (US$ 25 por mês).
* O alerta de saldo do vigia protege o DeepSeek; o saldo de US$ 0,94 de 11/12/2026 cobre cerca de 500 perguntas ao preço medido.

## Verificações pendentes

* Aprovação do grupo para os valores do RNF07 e da RN13.
* Medir as interações por pessoa no piloto, as unidades do Langfuse por chat e o custo da visão do DeepSeek.
* Implementar o limite diário da RN13.
* Conferir de novo os preços antes de cada decisão de contratação; eles mudam.

## Fontes

Consultadas em 11/12/2026: [DeepSeek, modelos e preços](https://api-docs.deepseek.com/quick_start/pricing/); [Azure, API pública de preços](https://prices.azure.com/api/retail/prices) (B2as_v2, NC4as_T4_v3 e NV36ads_A10_v5); [Langfuse, preços](https://langfuse.com/pricing); [Supabase, preços](https://supabase.com/pricing).
