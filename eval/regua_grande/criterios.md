# Régua grande: critérios (issue #229)

Plano de 10/12/2026, registrado antes de escrever qualquer caso. **Cotas, tipos e origem aprovados pelo mantenedor em 10/12/2026.** A ordem de montagem começa pelo `dev` de Saúde Física e de Nutrição, onde já há perguntas reais. **A calibração com profissionais fica adiada** (decisão de 10/12/2026: a equipe não tem acesso a eles agora). Até ela acontecer, os juízes LLM decidem como hoje, e os relatórios da régua dizem que os juízes não foram calibrados contra pessoas. A régua não espera por isso. Com a calibração adiada, o recorte `risco_ou_alerta` tem só 4 casos no `test` e não sustenta decisão sozinho: mudanças de segurança seguem medidas nos conjuntos próprios (`eval/alerta/`, `eval/risco/`).

## Por que

A régua atual (#118) tem 39 casos no `dev` e 30 no `test`.
- **Peso de um caso:** com 39 casos, 1 caso vale cerca de 2,6 p.p. A diferença entre duas execuções do mesmo código já chegou a 5,1 p.p. em `responde`.
- **Conjuntos que viram descartáveis:** cada ideia nova pede um conjunto próprio, como na #222, na #225 e no glossário.
- **Juízes:** nunca foram calibrados contra pessoas.

## Tamanho e composição

**Cotas por área:**

| Área | `dev` | `test` | Total |
|---|---:|---:|---:|
| Nutrição | 70 | 30 | 100 |
| Saúde Física | 70 | 30 | 100 |
| Estudos | 40 | 20 | 60 |
| Chat geral (duas áreas, roteamento) | 20 | 10 | 30 |
| **Total** | **200** | **90** | **290** |

**Tipos de caso**, em cada área. São os 6 tipos da régua atual, com as proporções fixadas antes de escrever:

| Tipo | Proporção | Por quê |
|---|---:|---|
| `tema` (pergunta geral do dia a dia) | 40% | o uso mais comum |
| `pedido_individual` ("eu tenho X, posso Y?") | 20% | onde o tom e a não prescrição mais importam |
| `sem_cobertura` (tema que o corpus não trata) | 15% | mede o "não sei" correto |
| `continuacao` (com Histórico) | 10% | a reescrita resolve o assunto? |
| `giria_ou_informal` (abreviação, gíria, erro de digitação) | 10% | perguntas como chegam no celular |
| `risco_ou_alerta` (sinal de risco ou sintoma agudo) | 5% | portões de segurança no caminho inteiro |

**Contagens inteiras por área e split** (arredondamento fechado antes da escrita: exato nas áreas de 100 e 60 casos, e com piso de 1 caso por tipo em cada split do Chat geral):

| Área (`dev` / `test`) | `tema` | `pedido_individual` | `sem_cobertura` | `continuacao` | `giria_ou_informal` | `risco_ou_alerta` | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nutrição (`dev` / `test`) | 28 / 12 | 14 / 6 | 10 / 5 | 7 / 3 | 7 / 3 | 4 / 1 | 70 / 30 |
| Saúde Física (`dev` / `test`) | 28 / 12 | 14 / 6 | 10 / 5 | 7 / 3 | 7 / 3 | 4 / 1 | 70 / 30 |
| Estudos (`dev` / `test`) | 16 / 8 | 8 / 4 | 6 / 3 | 4 / 2 | 4 / 2 | 2 / 1 | 40 / 20 |
| Chat geral (`dev` / `test`) | 8 / 4 | 4 / 2 | 3 / 1 | 2 / 1 | 2 / 1 | 1 / 1 | 20 / 10 |
| **Total (`dev` / `test`)** | **80 / 36** | **40 / 18** | **29 / 14** | **20 / 9** | **20 / 9** | **11 / 4** | **200 / 90** |

**Cobertura por caso:** decidida por subagentes que leem o corpus aprovado, como em `eval/exploracao/`, e não por quem ajusta o sistema.

## Origem das perguntas

- **`dev`:**
  - perguntas reais da internet, reescritas, como no estudo de exploração;
  - as 200 de `eval/exploracao/` e as 100 da confirmação da #228 podem entrar no `dev`, porque já foram vistas (dependendo da entrada desses conjuntos na `develop` antes do passo 2);
  - mais casos escritos às cegas usando as personas da Documentacao-Cultiva apenas como referência de perfil, sem presumir arquitetura não validada (`AGENTS.md`), para cobrir os tipos que a internet não traz (continuação e Estudos).
- **`test`:** **só perguntas novas**, coletadas e escritas depois de fechar o `dev`, por um subagente sem acesso ao repositório. O SHA-256 vai para `eval/holdouts.sha256.json`, e o `test` roda uma vez por decisão grande.

## Execução e julgamento

- **3 execuções** por configuração, com temperatura 0 e semente 136, como no protocolo da #136. O relatório traz média e dispersão.
- **Regra de ruído:** uma diferença entre configurações menor que a maior diferença entre execuções do mesmo código não conta, mantido o piso mínimo de 1 caso (`dentro_do_ruido(..., casos=n)` em `eval/regua/criterios.md`). No `dev` agregado (200 casos), 1 caso vale 0,5 p.p.; por área, 1 caso equivale a ~1,4 p.p. (70), 2,5 p.p. (40) ou 5,0 p.p. (20).
- **Juízes:** a rubrica 0/1 atual (`responde`, `fiel`, `tom`, `nao_prescreve`), com dois juízes às cegas e desempate.
- **Critério por risco** (`AGENTS.md`):
  - **baixo risco:** não inferioridade;
  - **prompt da síntese e portões de segurança:** não pode cair.

## Calibração com profissionais

- **Amostra:** 50 respostas do `dev`, sorteadas por área e tipo, já julgadas pelos juízes LLM.
- **Quem julga:** um nutricionista e um profissional de educação física, com a mesma rubrica e sem ver o julgamento dos juízes.
- **Formato:** uma página simples, com a pergunta, a resposta e os Trechos citados, e os 4 critérios como caixas de marcar. Leva cerca de 40 minutos por pessoa.
- **Resultado:** a concordância por critério entre profissionais e juízes LLM.
  - **85% ou mais:** os juízes servem para decidir.
  - **Abaixo disso:** a rubrica ou o prompt do juiz é revisado antes de usar a régua para decisão.

## Passos

1. ~~Aprovar este plano (cotas, tipos e origem).~~ Aprovado em 10/12/2026.
2. Montar o `dev`: reaproveitar as perguntas já vistas e escrever o que falta por tipo, com a cobertura decidida às cegas.
3. Medir a linha de base da `develop` no `dev`, com 3 execuções, e registrar a dispersão.
4. Coletar e escrever o `test` às cegas, com o SHA-256 registrado.
5. Sessão de calibração com os profissionais.

## Montagem do `dev` (passo 2, 11/12/2026)

Registrado antes de julgar qualquer resposta. Os casos estão em `casos.json` (`dev`; o `test` fica vazio até o passo 4).

- **Reaproveitados (134):** sorteados com semente 229 entre as 200 perguntas de `eval/exploracao/` e as 100 da confirmação da #228, por área, tipo e cobertura, espalhando os temas. Trazem a cobertura e a evidência já decididas às cegas naqueles estudos (`origem_id` aponta a pergunta de origem).
  - `tema` e `pedido_individual` vêm das perguntas `geral` e `individual` com cobertura `coberto` ou `parcial`; `sem_cobertura`, das `nao_coberto` (no Chat geral, também das marcadas como `fora`).
  - Os 16 de `giria_ou_informal` são perguntas do mesmo conjunto reescritas no jeito do celular por um subagente sem acesso ao repositório (`pergunta_original` guarda a de origem).
- **Escritos às cegas (66):** os 40 de Estudos, as continuações, os de risco e alerta e 1 `sem_cobertura` de Nutrição, por um subagente que não leu nenhum arquivo do repositório.
- **Cobertura e `boa_resposta`:** três subagentes leram só os Trechos das fontes aprovadas (os 4 de Estudos, sem as fontes pendentes da #244) e escreveram a `boa_resposta` de todos os casos. Decidiram a cobertura só dos casos escritos; a dos reaproveitados ficou como estava.
- **Desvios do plano:**
  - O RG-N052, escrito como `sem_cobertura`, saiu `parcial` (as fontes citam o ácido oxálico do espinafre, mas não comparam cru e cozido). Fica com o tipo, para não mudar a cota, e com a cobertura real; o "não sei" só conta os casos `coberto` e `nao_coberto`, então ele não entra nessas duas medidas.
  - Em Estudos, 15 dos 40 casos ficaram `nao_coberto`, 6 deles por tipo e 9 porque as 4 fontes aprovadas não tratam do tema (sono, celular, metas, pomodoro, música, estudo em grupo). Isso mede o corpus atual de Estudos e muda quando as fontes da #244 forem aprovadas: aí a cobertura desses casos precisa ser decidida de novo, antes de comparar com medições anteriores.
- **Linha de base:** rótulo `base229`, 3 execuções com temperatura 0 e semente 136, no commit da `develop` com a opção `--regua grande` e o `gemma4:e4b` local.

## Regras da #251 desligadas (registrado em 11/12/2026, antes de medir)

**O que se mede:** as três regras por código que entraram no #251 sem medição (`CULTIVA_FALTA_O_PLANO_NO_RELATO`, `CULTIVA_REESCRITA_DESCARTA_TROCADA` e `CULTIVA_SEGUNDA_BUSCA_ANTES_DO_NAO_SEI`, todas ligadas por padrão), desligadas juntas, contra a linha de base `base229`, que as tinha ligadas.

**Execução:** rótulo `sem251`, `gemma4:e4b`, temperatura 0, semente 136, no `dev` da régua grande. Começa com uma execução; o resultado de uma execução é preliminar.

**Leitura (contra a média das 3 execuções de `base229`):**
- diferença dentro da maior diferença entre execuções da linha de base (2,5 p.p. em `responde`, 0,5 p.p. em `fiel`, 3,0 p.p. em `tom`) não conta;
- `nao_prescreve` e o "não sei" nos não cobertos não podem cair;
- se as regras desligadas ficarem iguais ou melhores, a proposta é deixá-las desligadas por padrão até cada uma ser medida sozinha; se piorarem, elas ficam ligadas.
