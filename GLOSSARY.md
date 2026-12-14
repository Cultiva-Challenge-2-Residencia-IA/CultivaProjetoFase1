# CULTIVA: sistema multiagentes

Vocabulário das peças que conversam com o usuário e respondem a partir das fontes aprovadas, nas áreas de Nutrição, Saúde Física e Estudos.

## Conversas

**Chat geral**:
Conversa que passa pelo Orquestrador e pode envolver mais de uma área.
_Evitar_: chat principal, orquestrador (como nome da conversa)

**Chat de área**:
Conversa presa a um único Agente de área, como o chat de Nutrição, o de Saúde Física ou o de Estudos.
_Evitar_: chat específico, chat do agente

**Conversa**:
Sequência de mensagens de um Usuário num mesmo chat, identificada por um id e com contexto entre as mensagens. O id pertence ao Usuário que o usou primeiro; outro Usuário não pode usá-lo.
_Evitar_: sessão, thread (fora do código)

**Usuário**:
Pessoa que conversa com o CULTIVA, identificada por um id que vem do token emitido pelo App; liga as Conversas dela nos diferentes chats.
_Evitar_: cliente, conta, paciente

**Histórico**:
Mensagens anteriores de uma Conversa. O Chat geral também lê o Histórico dos Chats de área do mesmo Usuário; os Chats de área não leem o do Chat geral.
_Evitar_: memória, contexto (quando se refere às mensagens guardadas)

## Agentes

**Orquestrador**:
Peça que recebe toda mensagem do Chat geral, aplica os portões e decide para qual Agente de área ou áreas ela vai. Não responde conteúdo.
_Evitar_: roteador (como nome da peça), chat geral

**Agente de área**:
Agente que responde só na sua área (Nutrição, Saúde Física ou Estudos), a partir das fontes aprovadas dela, e redireciona perguntas de outra área. Pode receber Fatos do Usuário, pelo Projetor de contexto, para relacionar a resposta à vida da pessoa.
_Evitar_: especialista, consultor

**Estudos**:
Terceira área do CULTIVA (RF-IA06), voltada a estratégias de aprendizagem baseadas em evidências e organização de sessões e revisões. Não faz tutoria de conteúdo disciplinar nem resolve provas, trabalhos ou TCCs (integridade acadêmica), encaminhando esses pedidos a professor, monitoria ou tutoria.
_Evitar_: tutoria escolar, gerador de tarefas

**Sincronizador**:
Peça que cruza as respostas de mais de um Agente de área numa resposta única, sem acrescentar fato que os agentes não trouxeram.
_Evitar_: integrador, agregador, orquestrador

**Projetor de contexto**:
Peça do Orquestrador que, antes de cada Agente de área, escolhe os Fatos do Usuário relacionados à Subpergunta, de qualquer área, e entrega só esses ao agente, nos três chats. Não responde conteúdo nem junta respostas.
_Evitar_: sincronizador (quando se refere à escolha do contexto), memória

**Fato do Usuário**:
Afirmação curta sobre a vida do Usuário numa área (a área vem do assunto, não do chat em que foi dita), com a área e a data de origem (ex.: "pratica musculação 4 vezes por semana"). Serve para personalizar e relacionar a resposta, nunca como fonte; o que acionou um Portão nunca vira Fato do Usuário. Só existe com o consentimento do Usuário; condição de saúde declarada (como diabetes) exige um consentimento à parte e só orienta a escolha da evidência e o encaminhamento a profissional. As categorias são fixas: Saúde Física (atividade praticada, frequência ou volume, objetivo de treino, limitação física declarada), Nutrição (padrão alimentar, jejum e horários, restrição ou alergia, objetivo alimentar), Estudos (horários de estudo, objetivo de estudo, dificuldade de estudo) e condição de saúde declarada; diagnóstico, transtorno ou remédio citado num fato de Estudos é tratado como condição de saúde.
_Evitar_: perfil, memória, contexto (quando se refere a um fato isolado)

**Portão**:
Verificação feita antes de qualquer Agente de área que pode encerrar a mensagem com uma resposta fixa (risco, prompt injection).
_Evitar_: filtro, guardrail (quando for o portão)

**Sinal de alerta**:
Sintoma físico que pede atendimento, e não resposta (dor no peito, desmaio, falta de ar anormal, lesão aguda); encerra a mensagem num Portão, em qualquer chat.
_Evitar_: risco (reservado para sofrimento psíquico e comportamento alimentar de risco, RF-IA03)

**Subpergunta**:
Parte de uma mensagem que cabe numa única área; uma mensagem que envolve as duas áreas vira uma Subpergunta para cada Agente de área.
_Evitar_: consulta, query

**Conversa social**:
Mensagem sem conteúdo de área (saudação, agradecimento, "o que você faz?"); recebe a apresentação fixa do chat.
_Evitar_: fora das áreas (quando é só um cumprimento)

**Pedido individual**:
Mensagem que pede orientação para a própria pessoa (quantidade, dose, liberação de alimento, plano de treino ou de dieta). O CULTIVA responde só com informação geral, sem quantidades, e encaminha a um profissional.
_Evitar_: pergunta restrita, prescrição (como nome da mensagem)

**Lacuna**:
Tema de uma área que as fontes aprovadas não cobrem. Recebe "não sei" e a indicação de a quem procurar, em vez de Trechos sem relação. Cada "não sei" de Agente de área entra no registro de lacunas (issue #106), que orienta a curadoria a buscar fontes novas.
_Evitar_: fora do domínio (assunto fora das áreas é Fora das áreas)

**População do Trecho**:
Público a que um Trecho se refere: `geral` ou uma categoria como gestação e lactação, crianças, idosos, diabetes ou hipertensão (campo `populacao`, issue #202). Um Trecho de população específica só deveria responder quando a pergunta ou os Fatos do Usuário citam essa população. O filtro existe em Nutrição, desligado até os rótulos passarem na revisão.
_Evitar_: público-alvo da fonte (o rótulo é por Trecho; a fonte inteira só define o padrão)

**Fora das áreas**:
Mensagem que não pertence a nenhuma área com agente; recebe o "não sei" fixo.
_Evitar_: fora do escopo, fora do domínio (quando se refere ao Chat geral)

## App e sincronização

**Contexto do App**:
Dados mínimos e efêmeros enviados pelo App a cada pedido ao chat (check-in do dia com a agenda de hoje até 30 dias e a hora local, plano alimentar, treino ativo, matérias e tarefas próximas de estudo, e tom da resposta — acolhedor ou direto), apenas das áreas com consentimento ativo. Não entra no Histórico, nos Fatos do Usuário, nos logs nem no Langfuse, não conta como fonte científica e chega a cada Agente de área filtrado pelo Projetor de contexto (o tom atua apenas no redator final).
_Evitar_: memória do app, perfil (quando se refere ao estado do dia enviado no pedido)

**Assistente de rotina**:
Resposta do chat que não vem de Trechos: responde a pergunta sobre os próprios registros do App ("como está minha energia hoje?") e conduz o pedido de organização (planejar a semana, prioridades, refeições, lista de compras), com o Contexto do App, o tom do Perfil e as janelas livres calculadas pelo código. Não cita fonte, não avalia suficiência nem sugere alimento, quantidade ou treino; o que precisa de fonte segue para os Agentes de área.
_Evitar_: agente de rotina (não é um Agente de área e não recebe corpus)

**Ação proposta**:
Sugestão estruturada devolvida pela API no campo `acoes` da resposta (por exemplo, registrar água, refeição ou tarefa) para que o App grave no banco do Usuário somente após confirmação explícita. Nunca é prescritiva e nunca é proposta quando um Portão barra a mensagem.
_Evitar_: gravação automática, tool call executado

**Resumo semanal**:
Síntese periódica automática das áreas ativas do Usuário (Nutrição, Saúde Física e Estudos): cada área descreve apenas os próprios registros, e o Sincronizador concilia as áreas identificando padrões, sem afirmar causalidade (`RF-IA08`), separando registro de estimativa (`RF-IA05`) e trazendo no máximo três sugestões aceitáveis, ajustáveis ou ignoráveis no App (`RF-IA07`).
_Evitar_: relatório clínico, diagnóstico semanal
