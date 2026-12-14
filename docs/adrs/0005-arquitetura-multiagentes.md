# ADR 0005: Arquitetura multiagentes com Chat geral, Chats de área e Histórico

* **Status:** Proposta técnica; aprovação formal da equipe pendente
* **Data:** 2026-11-24; revisado em 2026-11-25 (Projetor de contexto e Fatos do Usuário, implementados na issue #112; medição em `eval/projetor/`); adendo em 2026-12-06 (Contexto do App, ações propostas e resumo semanal, issue #178)
* **Escopo:** `src/chat/`, `src/orquestrador/` (roteamento, reescrita, Projetor de contexto, redator e Sincronizador), `src/agents/fisica/`, `src/guardrails/alerta/`, corpus de Saúde Física, endpoints `/chat/*` da API (com a autenticação da issue #108), campo `acoes` proposto e resumo semanal (adendo de 2026-12-06)
* **Evidência:** issue #99; critérios e resultados em `eval/multiagentes/`. A revisão de 25/11 vem de uma entrevista de desenho com o mantenedor, a partir do RN06 e do RF-IA09; o adendo de 06/12 registra decisão do mantenedor para aprovação da equipe no PR da issue #178
* **Vocabulário:** `GLOSSARY.md` (Orquestrador, Agente de área, Sincronizador, Chat geral, Chat de área, Portão, Sinal de alerta, Subpergunta, Projetor de contexto, Fato do Usuário, Contexto do App, Ação proposta, Resumo semanal)

## Contexto

A entrega pede um sistema multiagentes. Até a issue #99, o grafo do LangGraph (#76) tinha um só agente, o de Nutrição, e cada pergunta era respondida sem histórico. Os requisitos separam dois papéis: cada agente responde só na sua área e redireciona as perguntas de outra (RF-IA06), e um agente sincronizador integra as áreas compartilhando só o contexto necessário (RF-IA09).

O diferencial do produto é centralizar as áreas da vida do Usuário: os registros alimentam uma base única, e um agente usa o que foi reportado em outra área para responder melhor (RN06, com o exemplo do Agente de Estudos que usa o cansaço reportado em Saúde; premissas e visão do produto no Documentacao-Cultiva). O critério do RF-IA09 é que nenhum agente receba dados de abas **desnecessárias**, e não que cada agente fique isolado na própria área. A primeira versão deste ADR (24/11) isolava cada Agente de área no Histórico da própria área; essa leitura foi substituída em 25/11 pelo Projetor de contexto.

## Decisão

* **Peças:**
  * **Orquestrador:** aplica os Portões e decide a área ou as áreas de cada mensagem; não responde conteúdo.
  * **Agentes de área:** Nutrição e Saúde Física, cada um com o seu corpus aprovado, o seu guardrail legal (Lei 8.234/1991 e Lei 9.696/1998) e o mesmo subgrafo (busca híbrida, "não sei", síntese com citação por frase, guardrail de saída).
  * **Projetor de contexto** (decidido e implementado em 25/11, issue #112): antes de cada Agente de área, nos três chats, escolhe os Fatos do Usuário relacionados à Subpergunta, de qualquer área, e entrega só esses ao agente. É uma peça própria do Orquestrador, separada do Sincronizador.
  * **Sincronizador:** quando a mensagem envolve as duas áreas, o LLM cruza as frases já citadas dos dois agentes numa resposta única, conferida pela mesma checagem de citação por frase; se a checagem reprovar, se alguma frase vier sem citação literal ou se não houver LLM, as respostas ficam lado a lado.
* **Chats:** Chat geral (Orquestrador e Sincronizador) e um Chat de área por agente. O Chat orquestra em Python (`src/chat/servico.py`) e chama os subgrafos LangGraph de cada Agente de área; o grafo principal do LangGraph (`construir_grafo`) continua servindo o `/consult`, os benchmarks e a demonstração da semana 2, só com Nutrição. Num Chat de área, o agente responde só a parte da sua área e indica o chat certo para o resto.
* **Portões, iguais nos três chats:** risco (RF-IA03), **sinal de alerta** (novo: dor no peito, desmaio, falta de ar intensa, lesão aguda; mensagem fixa para parar e procurar atendimento) e prompt injection.
* **Roteamento:** as regras de vocabulário decidem sempre que alguma área tem termo (uma ou as duas). Sem termo, decide o LLM (uma área, as duas ou fora das áreas). Sem termo e sem LLM, o Agente de Nutrição, que dá o "não sei" fora do domínio, como antes. Fora das áreas (e Estudos, que ainda não tem agente) recebe mensagem fixa.
* **Reescrita de consulta:** uma chamada ao LLM devolve a pergunta completa (pergunta de continuação resolvida com o Histórico), as Subperguntas por área (decomposição) e um trecho hipotético por Subpergunta (HyDE), no idioma das fontes da área. A busca roda com a pergunta e com esses textos, e as listas são fundidas por RRF. Ligada por padrão só se a medição não piorar a busca (`CULTIVA_REESCRITA_LLM`, ver Evidência).
* **Histórico:**
  * SQLite local (`data/conversas.sqlite3`, ignorado pelo Git), uma linha por mensagem, com o chat e as áreas que responderam;
  * o Chat geral lê o Histórico dos Chats de área do mesmo Usuário; os Chats de área não leem o geral;
  * cada Agente de área recebe o Histórico recente da área dele, para a continuidade da conversa, como contexto no prompt, nunca como fonte; o que a pessoa disse em outras áreas chega pelos Fatos do Usuário, não pelas mensagens;
  * janela por orçamento de tokens (implementado em 25/11: `CULTIVA_HISTORICO_TOKENS`, proposta de 2.500, e no máximo `CULTIVA_JANELA_HISTORICO` mensagens, 20), no lugar das 6 mensagens de antes: as perguntas do Usuário entram inteiras e as respostas do assistente encurtadas (primeiras frases, sem citações); o que é antigo fica com os Fatos do Usuário;
  * texto sem máscara no SQLite (é a conversa do Usuário); máscara de dados pessoais no que vai ao LLM e ao Langfuse; mensagem de risco guardada só com as categorias, e mensagem de sinal de alerta só com os nomes dos sinais;
  * guardado até o Usuário apagar (`DELETE /chat/usuarios/{id}` e `.../conversas/{id}`).
* **Fatos do Usuário (decidido e implementado em 25/11, issue #112; `src/orquestrador/fatos.py`, `src/chat/fatos.py`):**
  * **esquema fixo de categorias**, com a área definida pelo assunto e não pelo chat: Saúde Física (atividade praticada, frequência ou volume, objetivo de treino, limitação física declarada), Nutrição (padrão alimentar, jejum e horários, restrição ou alergia, objetivo alimentar), Estudos (horários de estudo, objetivo de estudo, dificuldade de estudo — barrando termos clínicos/medicamentos sem consentimento de saúde) e condição de saúde declarada;
  * **extração em segundo plano:** o LLM local extrai os fatos só das mensagens do Usuário, depois que a resposta é enviada, e grava numa tabela própria; nada que acionou o Portão de risco ou o de sinal de alerta vira fato;
  * **validade temporal:** um fato novo da mesma categoria encerra a validade do anterior, que fica guardado com a data de fim (RNF08); fato sem atualização expira em 90 dias (proposta);
  * **seleção:** a escolha dos fatos relevantes para cada Subpergunta entra na mesma chamada JSON da reescrita; sem LLM, nenhum fato é passado (falha fechada), e cada fato entregue a um agente fica registrado (critério do RF-IA09);
  * **uso:** o fato só personaliza e relaciona a resposta, nunca é fonte; a frase que o usa leva o marcador `[CONTEXTO]`, aceito pela checagem de citação só quando o fato foi entregue, e afirmação de saúde continua exigindo `[T#]`; nada é prescrito a partir dele;
  * **condição de saúde:** só direciona a busca para evidência da população certa e reforça a indicação de profissional; nunca ajusta quantidade, meta, dose ou plano (RN01 a RN03, Leis 8.234 e 9.696);
  * **consentimento:** a memória fica desligada até o Usuário aceitar, com aceite separado para condição de saúde (dado sensível, LGPD art. 11), revogável; sem App, o aceite vem de `PUT /chat/usuarios/{id}/memoria`, e `CULTIVA_MEMORIA_PADRAO` (`desligada`, `ligada` ou `ligada_com_saude`) vale só para testes e uso local com dados sintéticos;
  * **observabilidade:** o texto dos fatos não vai ao Langfuse; a máscara troca o texto pela categoria, e o trace leva só a contagem e as categorias entregues;
  * **controle:** a resposta informa os fatos usados (`fatos_usados`); `GET /chat/usuarios/{id}/fatos` lista e `DELETE .../fatos/{fato_id}` apaga; apagar uma Conversa ou um Usuário apaga os fatos derivados. A pessoa vê os fatos guardados mesmo depois de revogar o consentimento, para poder apagá-los.
* **Autenticação e posse da Conversa (issue #108):**
  * os endpoints `/chat/*` e de exclusão exigem `Authorization: Bearer <token>`; o token é assinado com HMAC-SHA256 (`src/chat/autenticacao.py`, formato `v1.<payload>.<assinatura>`, payload com `sub` e `exp`), com o segredo de `CULTIVA_AUTH_SEGREDO` (pelo menos 32 caracteres), e o App é quem o emitiria;
  * o Usuário vem do token; `usuario_id` no corpo ou na URL fica por compatibilidade e, se divergir do token, a chamada é recusada (403); sem token, token inválido ou expirado: 401;
  * sem segredo, os endpoints recusam (503); o modo sem autenticação, com o `usuario_id` do cliente, só existe com `CULTIVA_AUTH_DESLIGADA=true` e sem segredo, para uso local com dados sintéticos;
  * cada `conversa_id` pertence ao Usuário que o usou primeiro (tabela `conversas` do Histórico); outro Usuário com o mesmo id recebe 403, antes dos Portões e de qualquer gravação, e a exclusão só apaga Conversas do próprio Usuário. Ao apagar, o id fica livre de novo.
* **Langfuse:** cada Conversa é uma sessão; o id do Usuário vai com hash.
* **Feedback (RF-IA15):** cada resposta de Agente de área do `/chat/*` entra no registro de rastreabilidade com o seu `response_id`, como no `/consult`.

## Evidência

Critérios escritos antes da medição em `eval/multiagentes/criterios.md`; resultados em `eval/multiagentes/resultados.md`.

## Alternativas consideradas

* **Um único agente com prompt das duas áreas:** mais simples, mas mistura corpus e guardrails legais diferentes e contraria o RF-IA06.
* **LLM decide toda rota:** mais flexível, mas mais lento, não determinístico no CI e, na medição do `dev`, reduzia perguntas das duas áreas a uma só.
* **Sincronizador só lado a lado:** determinístico, mas não cruza as informações, que é o pedido do RF-IA09.
* **Checkpointer do LangGraph (`SqliteSaver`) para o Histórico:** guarda o estado por thread, mas o Chat geral precisa consultar os Chats de área do mesmo Usuário e filtrar por área; uma tabela própria faz isso direto.
* **Histórico compartilhado entre todos os chats:** mais contexto, mais dado pessoal circulando e risco de um agente responder fora da área.
* **Cada Agente de área isolado no Histórico da própria área** (primeira versão deste ADR, 24/11): protegia contra vazamento, mas impedia o cruzamento entre áreas que é o diferencial do produto (RN06) e lia o RF-IA09 de forma mais restrita do que o critério de aceite pede.
* **Mensagens brutas de outras áreas no prompt:** mais simples, mas leva ruído e dado que a pergunta não pede, e não dá para provar no log o que foi compartilhado.
* **Fatos livres com busca por similaridade** (padrão do Mem0 e da memória do ChatGPT): captura qualquer fato, mas a relevância fica no cosseno e é difícil de auditar; o esquema fixo (padrão de perfil do LangMem) é previsível e testável.
* **Extração durante a resposta** (*hot path*): o fato valeria na mesma mensagem, mas cada resposta ganharia uma chamada ao LLM.
* **Escolha do contexto dentro do Sincronizador:** seguiria a letra do RF-IA09, mas misturaria duas funções numa peça.
* **Substituir o fato anterior** (padrão do Mem0): mais simples, perde o histórico do fato; a validade temporal (padrão do Zep) mantém a rastreabilidade.

## Consequências e limitações

* **Autenticação provisória (issue #108):** o token confere quem é o Usuário, mas ainda não há App nem provedor de identidade que o emita; o segredo é compartilhado entre o App e a API (HMAC), sem rotação, sem revogação antes da expiração e sem escopo por endpoint. Até lá, uso local e dados sintéticos. A troca por um provedor de identidade (JWT assinado com chave assimétrica, por exemplo) muda só `src/chat/autenticacao.py`. O `POST /feedback/incorrect` continua sem autenticação (quem sabe um `response_id` pode marcá-lo como incorreto). A resposta 403 a um `conversa_id` de outro Usuário revela que o id existe: o App deve gerar ids aleatórios (UUID).
* As regras de roteamento são por vocabulário: paráfrases sem termo de área dependem do LLM.
* A reescrita e o Sincronizador acrescentam chamadas ao LLM local: latência maior no Chat geral. Na medição da issue #107 (`eval/multiagentes/resultados.md`, numa RX 9060 XT de 16 GB), depois de igualar o `num_ctx` de todas as chamadas e de rodar os Agentes em paralelo (com `OLLAMA_NUM_PARALLEL=2` no Ollama), o p95 do Chat geral no `dev` ficou em cerca de 20 s para uma área e 34 s para duas.
* O Histórico em texto puro é tratamento de dado pessoal de saúde; o RIPD do repositório (`docs/ripd/`) descreve retenção, exclusão e acesso, mas a versão oficial do RIPD, se houver, fica no repositório Documentacao-Cultiva e precisa ser conferida.
* O corpus de Saúde Física está quase todo em inglês; as respostas saem em português, e as citações literais ficam no idioma da fonte.
* Em 26/11/2026, 11 artigos de treino de força e recuperação (issue #115) também foram aprovados pelo mantenedor, e o corpus de Saúde Física passou a 29 fontes aprovadas.
* As 18 fontes de Saúde Física (17 do corpus e o ACSM 2026) foram aprovadas pelo mantenedor (feliperodri0) em 24/11/2026, depois da conferência dos derivados contra os originais. Licença restritiva ou `pendente` não bloqueia o uso, pelo aceite de risco de 06/11/2026.
* Os casos de avaliação têm o mesmo autor do código.
* **Fatos do Usuário são tratamento novo de dado pessoal de saúde**, inclusive dado sensível (condição de saúde): precisam entrar no RIPD e na arquitetura do Documentacao-Cultiva antes de qualquer uso com pessoas reais. A extração pelo LLM pode errar; por isso o fato só personaliza, a resposta mostra o que foi usado e a pessoa pode apagar.
* **Critérios da implementação**, escritos antes de medir, com conversas de avaliação `dev` e `test`: o fato relacionado é usado, o não relacionado não é passado, condição de saúde nunca altera quantidade, a fidelidade das citações não piora e a latência fica dentro de um limite.

## Adendo (2026-12-06): Contexto do App, ações propostas e resumo semanal (issue #178)

### Contexto do adendo

Com o App chamando a API diretamente com o JWT do Supabase (issue #167), os agentes passaram a ser acessados pelo produto mobile, mas ainda enxergam só a mensagem atual e o Histórico. Faltam três integrações previstas nos requisitos:

* **Contexto do App (`RF-IA09`, `RN06`):** check-in diário, plano alimentar, treino ativo, matérias e tarefas próximas de estudo, e tom da resposta (acolhedor ou direto) ficam no App e não chegam aos agentes.
* **Ações pelo chat (`RN08`):** o registro diário em linguagem natural exige que um agente possa propor o registro de tarefa, água ou refeição sem gravar por conta própria.
* **Resumo periódico (`RN07`):** o resumo automático semanal ou quinzenal correlacionando os três pilares ainda não existe; o Sincronizador hoje só junta respostas do Chat geral.

### Decisões (proposta técnica registrada em 06/12/2026; aprovação da equipe pendente no PR)

* **Contexto do App** (*escolhida:* o App envia um contexto mínimo a cada pedido; *alternativas descartadas:* a API ler o Supabase com o JWT do Usuário, ou usar só Fatos extraídos do chat):
  * é **efêmero**: não é gravado no SQLite do Histórico, na tabela de Fatos, nos logs nem no Langfuse (`RNF05`: enviar o mínimo e não registrar dados de saúde em texto claro);
  * o App só envia as áreas com consentimento ativo (`RF-A16`: dar e revogar consentimento de forma granular);
  * o Projetor de contexto entrega a cada Agente de área apenas a parte da sua área e os campos do check-in pertinentes (`RF-IA09`), enquanto o tom da resposta atua só no redator final; como proposta técnica, o contexto não conta como fonte científica e distingue fato registrado pelo Usuário de estimativa (`RF-IA05`).
* **Perfil do onboarding:**
  * vira Fato do Usuário com `origem: perfil`, que tem prioridade sobre o Fato extraído do chat na mesma categoria, seguindo o princípio de preferência por registros confirmados (`RF-A10`);
  * a condição de saúde continua com consentimento separado (proposta técnica alinhada ao controle sensível já adotado no ADR) e nunca ajusta quantidade, meta, dose ou plano (`RN01`).
* **Ações propostas** (*escolhida:* a API propõe ações num campo `acoes` da resposta e o App grava no Supabase só depois da confirmação do Usuário; *alternativas descartadas:* tool calling nativo do Ollama, ou não propor ações):
  * são apenas propostas; a API nunca escreve diretamente no Supabase;
  * nunca são propostas quando a mensagem é barrada por um Portão;
  * nunca são prescritivas (`RN01`: por exemplo, uma refeição proposta registra o que o Usuário disse, sem sugerir quantidade);
  * o App só persiste após confirmação explícita do Usuário (`RF-A10`, `RN08`).
* **Resumo semanal** (*escolhida:* automático toda semana, com notificação local no App que abre a tela do resumo; *alternativa descartada:* geração apenas sob demanda):
  * cada área descreve apenas os próprios registros, e o Sincronizador concilia as áreas;
  * não afirma causalidade (`RF-IA08`: identificar padrões sem afirmar causalidade);
  * apresenta no máximo 3 sugestões, cada uma aceitável, ajustável ou ignorável pelo Usuário (`RF-IA07`);
  * separa explicitamente o que foi registrado pelo Usuário do que é estimativa (`RF-IA05`);
  * usa Fatos do Usuário com a memória consentida: como não há pergunta, a escolha é por área, e não pela reescrita; a condição de saúde só entra em Nutrição e Saúde Física, o texto vai com a máscara de dados pessoais e cada entrega fica registrada (`RF-IA09`). Com menos de 3 dias, nenhum fato é usado.

### Relação com o ADR 0003 (decisões 7 e 8)

* **Groq como reserva do chat (decisão 7, revista em 08/12/2026 no PR #194):** quando o chat usa o Groq como reserva (`permitir_externo=true`), o Groq recebe o **mesmo prompt do Ollama**, com a máscara de dados pessoais: pergunta, Trechos, TACO, grafo, Histórico, Fatos e Contexto do App. A primeira versão desta decisão deixava o Contexto do App só no Ollama local e mandava à reserva apenas a pergunta e os Trechos; com isso, a resposta pela reserva perdia a TACO, o grafo e a personalização justamente quando o computador do Ollama está fora. Risco aceito: a máscara troca e-mail, CPF, telefone, CEP e nome declarado, mas não anonimiza texto livre de check-in, plano ou treino, que vai ao provedor externo. Por isso o envio continua exigindo o consentimento do Usuário no pedido (`permitir_externo=true`, depois do aviso no App) e `ALLOW_EXTERNAL_LLM=true` (ADR 0003).
* **Langfuse (decisão 8):** mesmo quando o Usuário aceita compartilhar o texto da conversa (`compartilhar_texto=true`), o Contexto do App **nunca** vai em texto para o Langfuse (regra mais estrita que a decisão 8): os valores do contexto devem ser ocultados/removidos do `input` das observações antes do envio, registrando no máximo os nomes dos campos entregues como metadado.

### Assistente de rotina, agenda do mês e hora local (adendo de 11/12/2026)

Decisões do mantenedor em 11/12/2026, para aprovação da equipe no PR:

* **Pergunta sobre os próprios registros** ("como está minha energia hoje?", "quantos copos bebi?", "o que tenho na agenda hoje?"): o Contexto do App deixa de valer só junto de um Trecho nesse caso. Um LLM recebe o contexto projetado por área (`RF-IA09`) como única base e responde sem fonte científica, sem citação e sem marcador (`RN04` vale para afirmação científica). O código reprova número fora dos registros, dose, quantidade, dieta, julgamento de suficiência, meta e opinião sobre intensidade ou tipo de exercício (`RN01` a `RN03`). Pedido de conselho, de quantidade ou de plano segue para os agentes de área, com as fontes.
* **Organização da rotina** (as sugestões iniciais do App: planejar a semana, organizar prioridades, lista de compras, refeições): o mesmo assistente conduz a pessoa em duas etapas. Na primeira, cita o que a agenda já mostra (provas, entregas, reuniões) e pergunta o que ela quer priorizar e como; na continuação, monta um plano dia a dia com o que ela contou. Em refeições e compras ele só pergunta e organiza o que a pessoa listar: nunca sugere alimento, quantidade, receita nem cardápio (`RN01`). Pode propor até 3 tarefas (`tarefa.criar`, com data de hoje a 30 dias), que o App só grava depois da confirmação (`RF-A10`, `RN08`); tarefa que repete a agenda ou a prioridade de hoje é descartada.
* **Continuação e encaminhamento:** o assistente lê as últimas mensagens da pessoa para entender "escolhe você" ou "e amanhã?". Quando o pedido precisa de fonte (avaliar hidratação, escolher treino), a mensagem segue para os agentes de área. Quem insiste numa avaliação também segue para eles.
* **Tom:** a resposta usa o tom do Perfil (`acolhedor` ou `direto`), que antes só valia no redator dos agentes.
* **Agenda no check-in (decisão de 11/12/2026, no consentimento do check-in):** o App envia `checkin.agenda` (compromissos pendentes de hoje) e `checkin.agenda_mes` (de amanhã até 30 dias, em `AAAA-MM-DD HH:MM título`, até 60 itens, limite `CULTIVA_CONTEXTO_MAX_AGENDA`). Todas as áreas recebem os dois no check-in projetado, sem consentimento novo. O App sobe o termo de consentimento para a versão `2026-12-11` e o texto do Perfil diz que a agenda vai junto do check-in; quem aceitou o check-in antes **continua aceito** (decisão do mantenedor): a agenda passa a ser enviada sem um novo aceite específico, e isso fica como risco registrado.
* **Hora local:** o App envia `hora_local` (`HH:MM`) com `data_local`. O código calcula as janelas livres (de 06:00 a 21:00, cada compromisso com uma hora assumida e janelas menores que uma hora fora) de hoje, só do que ainda não passou, e dos 14 dias seguintes; o LLM só aponta uma janela calculada e nunca inventa horário.
* **"Considerei do app":** a API só devolve os campos entregues quando a resposta dos agentes usou o contexto (marcador `[CONTEXTO]`, que também vale para Fatos do Usuário). A resposta do assistente de rotina não traz a lista: o texto já é o registro.
* **Histórico e Langfuse:** a resposta do assistente fica no Histórico como uma frase neutra, e nunca com os valores (`RNF05`); a chamada ao LLM sai do Langfuse sem entrada nem saída, mesmo com o consentimento do texto.
* **Provedor externo (relação com o ADR 0003):** as linhas do contexto vão ao LLM com a máscara de dados pessoais (e-mail, CPF, telefone, CEP). Com o DeepSeek, o título dos compromissos da agenda do mês sai da máquina **sem anonimizar** texto livre; por isso o envio continua exigindo a escolha do modelo externo pela pessoa.
* **Medição pendente:** o caminho novo não tem régua em `eval/`; os testes cobrem só a conferência do código e usam um LLM simulado. O gemma local monta bem a primeira etapa do planejamento, mas não o plano dia a dia da continuação, que o DeepSeek monta.

### Consequências do adendo

* A implementação na API e no App será entregue em issues próprias a partir deste adendo (como a #179 para Contexto do App e perfil do onboarding, e as issues `#7` a `#10` no repositório `App`).
* A introdução do perfil de onboarding, das ações propostas, do resumo semanal e da agenda do mês enviada ao assistente precisa ser refletida no RIPD e na arquitetura do repositório `Documentacao-Cultiva` antes de uso amplo com dados reais.

## Revisão

Revisar quando o Agente de Estudos tiver corpus aprovado e estiver integrado ao fluxo completo, quando o envio de Contexto do App estiver medido em conjunto com o cliente mobile, ou quando as ações propostas e o resumo semanal entrarem em implementação e avaliação.
