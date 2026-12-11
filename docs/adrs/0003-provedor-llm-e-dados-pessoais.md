# ADR 0003: Provedor de LLM e envio de dados pessoais

* **Status:** Decisão técnica provisória para o RAG de Nutrição; aprovação formal da equipe pendente
* **Data:** 2026-11-10
* **Escopo:** `src/agent/llm_client.py` e execução do RAG de Nutrição

## Contexto

O RNF05 documentado exige envio mínimo ao provedor, sem nome ou contato, contrato que proíba treinamento e logs sem dados de saúde em texto claro. A aprovação formal desse requisito não foi confirmada nos registros locais. O código anterior escolhia Groq por padrão e enviava a consulta e os trechos recuperados no corpo de `/chat/completions`; não havia máscara anterior ao envio. O corpus científico é público/aprovado, mas a pergunta pode conter dados pessoais ou dados sensíveis de saúde.

## Evidência dos provedores

Consulta às páginas oficiais em 2026-11-10:

| Critério | Ollama local | Groq API |
|---|---|---|
| Custo de uso do serviço | Sem tarifa por chamada ou hospedagem quando o modelo roda localmente. Permanecem custos de hardware, energia, download e operação. | Há nível gratuito, sujeito a limites e condições do serviço; não é uma garantia de custo zero ou disponibilidade. |
| Tratamento de prompts | A FAQ oficial afirma que, em execução local, o Ollama não vê prompts nem dados. Recursos cloud são distintos e devem permanecer desativados para este uso. | A documentação de dados afirma que inferências não são retidas por padrão, mas admite logs temporários de entradas e saídas por até 30 dias para confiabilidade/abuso. ZDR pode desativar essa retenção nas configurações da organização. |
| Localização/transferência | Prompt enviado ao serviço local configurado em `localhost`; baixar modelos ainda exige conexão externa, mas não envia as consultas. | Dados processados por terceiro e, quando retidos, armazenados em buckets GCP nos EUA, conforme a documentação consultada. |
| Treinamento e contrato | A execução local não entrega prompts ao operador do Ollama. | Não foi possível confirmar na documentação consultada uma cláusula contratual explícita que proíba treino com prompts. A alegação de retenção padrão não substitui essa verificação. |

Fontes oficiais: [Ollama FAQ](https://docs.ollama.com/faq) e [Groq: Your Data in GroqCloud](https://console.groq.com/docs/your-data). As condições podem mudar; revisar antes de uso externo e registrar versão/data da política e do contrato aplicável.

## Decisão

1. **Ollama local é o padrão** (`LLM_PROVIDER=ollama`). Configurar o ambiente com `OLLAMA_NO_CLOUD=1`; o modelo responde na API local. Esta é a alternativa que melhor atende, hoje, à meta de não pagar por chamadas e de não transferir perguntas ao provedor.
2. **Groq permanece alternativa documentada, mas desativada por padrão.** Uma chave no ambiente não habilita envio. O operador precisa definir `LLM_PROVIDER=groq` e `ALLOW_EXTERNAL_LLM=true`, além de fornecer `GROQ_API_KEY`. Essa configuração não autoriza dados pessoais: só usar entradas sintéticas ou previamente desidentificadas até que retenção ZDR, contrato de não treinamento, transferência internacional e controles LGPD/RIPD sejam formalmente verificados.
3. **Mascaramento de identificadores diretos comuns** (e-mail, CPF, CNPJ, cartão SUS, telefone, CEP e nome quando introduzido por rótulos explícitos) é aplicado **à pergunta do usuário** e, desde as issues #112 e #179, também ao Histórico, aos Fatos do Usuário e ao Contexto do App, para qualquer provedor, por `src/guardrails/pii` (PR #41), em `_build_user_prompt`. Os Trechos, a TACO e o grafo não são mascarados: são texto público, e a máscara confundia anos e faixas ("1987-2009", "1500-2000 kcal") com telefone, alterando 71 Trechos aprovados na primeira versão deste ADR. É defesa adicional, não anonimização: regex não identifica todos os nomes, identificadores indiretos nem dados de saúde contextualizados. Portanto, o modo Groq não está aprovado para perguntas reais identificáveis e a configuração explícita continua sendo responsabilidade de implantação.
4. Se Ollama estiver indisponível, a síntese extrativa determinística é preferível a enviar automaticamente a pergunta a um serviço externo. No modo Groq explicitamente habilitado, o fallback pode usar Ollama local; não há fallback automático para outro serviço remoto.

5. **Observabilidade (Langfuse) segue as mesmas regras** (adendo de 2026-11-19, proposta técnica com aprovação da equipe pendente). O Langfuse é opcional: fica desligado por padrão e no CI, e o pacote só é instalado com `uv sync --group observabilidade`.
   * **Para onde:** o destino padrão é um Langfuse local (`LANGFUSE_BASE_URL=http://localhost:3000`). O endereço é passado ao SDK de forma explícita, porque o padrão do SDK é a nuvem. Qualquer servidor fora de `localhost`, inclusive a nuvem do Langfuse (EUA) ou um servidor da equipe, exige `ALLOW_EXTERNAL_LANGFUSE=true`; sem isso, o Langfuse não liga. A liberação não autoriza dados pessoais: com servidor externo, só perguntas sintéticas ou desidentificadas, pelos mesmos motivos da Groq (transferência internacional, retenção, LGPD).
   * **O que vai:** pergunta e respostas mascaradas por `mascarar_dados_pessoais`, aplicada pelo próprio SDK (`mask`) a todo `input`, `output` e `metadata` de toda observação; se a máscara falhar, o SDK grava um marcador no lugar do dado. Também vão os identificadores e a pontuação dos Trechos (sem o texto, em `retrieve`), o prompt enviado ao LLM (com a pergunta mascarada e os Trechos públicos), o modelo usado e os scores.
   * **O que não vai:** o texto de mensagem em que o portão de risco detecta sinal de risco (RF-IA03). Nesses casos, o trace guarda só as categorias detectadas, nem mesmo o texto mascarado. **Limite:** o portão é por léxico e reconhece poucas frases novas (recall de 0,133 no holdout cego, #48). Mensagem de risco que ele não detecta é registrada como qualquer pergunta, só com a máscara, que não é anonimização. Por isso, mesmo no Langfuse local, o registro não deve ser tratado como livre de dados sensíveis, e servidor externo continua restrito a perguntas sintéticas ou desidentificadas.
   * **Golden set:** só o split `dev` vai para o dataset do Langfuse por padrão; o `test` exige `--incluir-test` e só mede.
   * **Hospedagem (adendo de 2026-11-20, issue #46):** a equipe usa o **Langfuse Cloud, região dos EUA** (`LANGFUSE_BASE_URL=https://us.cloud.langfuse.com`), num projeto da organização da equipe, com chaves de projeto por pessoa e `ALLOW_EXTERNAL_LANGFUSE=true` no `.env` local de quem envia. A hospedagem própria foi descartada por agora: exige Postgres, ClickHouse, Redis e armazenamento de objetos, e precisaria de uma máquina ligada o tempo todo. A nuvem não muda as regras acima: máscara em todo texto, só perguntas sintéticas, do golden set ou desidentificadas, e nenhum dado real de usuário enquanto o RIPD e a transferência internacional não forem avaliados. O destino padrão do código continua sendo o local, para que ninguém envie para fora sem decidir.
   * **Feedback (RF-IA15):** o id do trace sai do `response_id` (`id_do_trace`), e o `POST /feedback/incorrect` grava o score `resposta_incorreta` no trace da resposta, com o comentário mascarado.

6. **Groq como reserva da importação de documentos (adendo de 2026-12-05, aprovado pelo grupo).** A regra 2 passa a admitir uma exceção, só quando todas as condições valem: (a) o endpoint é `/multimodal/imagem/documento/transcricao` ou `/multimodal/plano-alimentar`; (b) o Ollama não respondeu (gemma e `qwen2.5:7b`); (c) `ALLOW_EXTERNAL_LLM=true` na VPS, com chave; (d) o pedido traz `permitir_externo=true`, depois de o App mostrar o aviso de envio a um provedor externo nos EUA. O chat continuava sem Groq até a decisão 7. Sem consentimento, a transcrição devolve só o OCR e o plano devolve 503 com `externo_disponivel`, para o App decidir se pede o consentimento.

7. **Groq como reserva do chat (adendo de 2026-12-06, aprovado pelo grupo).** A exceção da decisão 6 passa a valer também para as mensagens do chat, com as mesmas condições, adaptadas: (a) o Ollama não respondeu (indisponível ou sem resposta); (b) `ALLOW_EXTERNAL_LLM=true` na VPS, com chave; (c) o pedido traz `permitir_externo=true`, que o app só envia depois de mostrar o aviso de envio ao Groq, provedor externo nos EUA, e de o Usuário aceitar, uma vez por sessão do app. O Ollama sempre vem primeiro. A resposta do Groq passa pelos mesmos guardrails e pela mesma checagem de citação (RN04), e a pergunta continua mascarada de dados pessoais (RNF05). **Revisão de 08/12/2026 (PR #194):** o Groq recebe o mesmo prompt do Ollama, para a resposta da reserva não perder qualidade: pergunta, Trechos, TACO, grafo, Histórico, Fatos do Usuário e Contexto do App, com a máscara de dados pessoais na pergunta, no Histórico, nos Fatos e no Contexto do App. Risco aceito: a máscara não anonimiza texto livre (check-in, refeições, treino), que vai ao provedor externo só com o consentimento da sessão. Detalhe no adendo ao ADR 0005, decisão 7. **Segunda revisão de 08/12/2026 (issue #207):** (1) cada mensagem do chat confere uma vez se o Ollama está no ar. Fora do ar e com o consentimento do pedido, todas as etapas seguem pelo Groq, sem nova tentativa ao Ollama nessa mensagem; se o Ollama cair no meio, o resto da mensagem também segue pelo Groq; a mensagem seguinte confere de novo. Sem o consentimento, o chat responde 503 quando precisa do LLM. (2) A camada LLM do risco (RF-IA03) passa a usar o Groq nessas mesmas condições, com a mesma política. Consequência aceita: a mensagem vai ao Groq já no portão, inclusive quando é de risco e antes de a síntese saber se precisa do LLM; a observação `risco_llm` no Langfuse continua sem o texto. Sem o consentimento, vale só o léxico. Pendência: o Groq não foi medido contra o limiar 3 nem contra o lote 4, então o recall da camada por essa via é desconhecido até haver medição com critérios registrados antes. Os portões de risco e de alerta respondem antes e nunca dependem de LLM. **Sem LLM e sem consentimento, o chat não responde com a síntese extrativa**, que quase nunca responde à pergunta: devolve 503 com `codigo: ia_local_indisponivel` e `externo_disponivel`, e o app explica o motivo. Isso substitui, no chat, o item 4 da decisão ("a síntese extrativa é preferível a enviar a um serviço externo")

8. **Observabilidade em produção: metadados para todos e texto só com consentimento (adendo de 2026-12-06, aprovado pelo grupo).** Em produção, o Langfuse recebe de cada pedido do chat só metadados: modelo usado, tempo por etapa, tipo de resposta, scores (citação válida, abstenção, síntese extrativa, Groq), erros (só o tipo), ids dos Trechos e a versão do código. O `input` e o `output` das observações (pergunta, resposta e prompt enviado ao LLM) **não vão**, e a sessão do trace leva o hash do id da conversa. O texto mascarado da conversa só vai nos pedidos em que o Usuário ligou, no app, a opção de compartilhar as conversas com a equipe para melhorar o serviço, desligada por padrão (`compartilhar_texto` no pedido), com a base legal do consentimento específico (LGPD, art. 11, I). Mensagem em que o portão de risco detecta sinal continua sem texto, mesmo com consentimento (decisão 5). `LANGFUSE_TEXTO_DO_CHAT` escolhe o modo: `consentimento` (padrão), `sempre` (desenvolvimento local com dados sintéticos) ou `nunca`. A máscara continua valendo sobre o que for enviado e não é anonimização. Os traces de produção usam um projeto próprio no Langfuse, separado do de desenvolvimento, com `ALLOW_EXTERNAL_LANGFUSE=true`. O comentário do feedback de resposta incorreta (`POST /feedback/incorreto`) é texto que o Usuário escreve para a equipe e continua indo, mascarado.

## Comparação e limitações

Ollama reduz transferência e dependência de retenção/contrato de terceiro, mas consome recursos locais, pode ter maior latência e qualidade variável conforme equipamento e modelo. Groq reduz a carga local e oferece modelos hospedados, mas envia prompt e trechos a terceiro, tem limites do plano gratuito e requer decisão contratual e de privacidade. Nenhum ensaio comparativo de qualidade, latência ou custo total foi realizado nesta decisão; esses benefícios permanecem hipóteses. Comparar ambos com o mesmo golden set e medir latência, falhas, fidelidade às fontes e custo antes de reverter o padrão.

“Sem custo” significa sem cobrança por chamada do provedor na execução local, não custo operacional zero. Esta decisão é específica do consultor de Nutrição implementado; não comprova atendimento integral ao RNF05 nem aprovação formal do requisito.

## Consequências e verificações pendentes

- A chave Groq isolada deixa de alterar o fluxo padrão; a migração de Groq exige opt-in explícito.
- Usar `OLLAMA_NO_CLOUD=1` e manter o serviço ligado apenas a `localhost`; não expor a API Ollama à rede sem autenticação e controle de acesso.
- Confirmar com a equipe a aprovação desta decisão, a versão refatorada do RNF05 e o RIPD para processamento por terceiros.
- Antes de liberar Groq para dados reais, obter e arquivar evidência contratual de não treinamento, confirmar ZDR para todos os endpoints usados e avaliar transferência internacional e logs. Se qualquer condição falhar, manter o fluxo local.
- Validar a máscara com testes; não tratar esses testes como prova de anonimização completa.
- Pendência do adendo de 2026-12-05: verificar retenção zero (ZDR) do Groq para os endpoints de importação, o contrato de não treinamento e a transferência internacional antes de ligar `ALLOW_EXTERNAL_LLM` com dados reais.
- Pendência do adendo de 2026-12-06 (decisão 8): confirmar o contrato (DPA) do Langfuse Cloud e a transferência internacional. A aprovação da equipe já foi dada, e o texto só vai de quem aceitar compartilhar no app.

## Adendo (2026-12-11): modelo externo escolhido pela pessoa (aprovado em 11/12/2026)

* **Escolha por mensagem:** o App pode enviar `modelo` ao chat. `cultiva` usa só o Ollama e nunca envia nada para fora; `externo` envia a mensagem direto ao DeepSeek, e a escolha vale como consentimento daquele pedido. Sem o campo, nada sai: a reserva no Groq, que este adendo preservava, acabou no adendo seguinte da saída do Groq.
* **Provedor separado da reserva:** o DeepSeek só atende a escolha explícita. Quem consentiu a reserva "nos Estados Unidos" não passa a ter dados enviados à China. A visão e a importação de documentos passaram para o DeepSeek no adendo da saída do Groq.
* **Desligado por padrão:** sem `DEEPSEEK_API_KEY` e `ALLOW_EXTERNAL_LLM=true`, o `GET /chat/status` não traz `ia_externa` e o App não mostra a escolha.
* **O que vai junto:** o mesmo prompt da reserva (pergunta, Trechos, TACO, grafo, Histórico, Fatos e Contexto do App), com a máscara de dados pessoais, e um Histórico maior (40 mensagens e 8.000 tokens).
* **Condições registradas antes de produção** (a aprovação foi registrada em 11/12/2026; o cumprimento de cada item abaixo não está registrado aqui): termos do DeepSeek (retenção, uso para treino, local do processamento); dado de saúde é sensível (LGPD, art. 11) e há transferência internacional (art. 33), com consentimento específico no App e RIPD atualizado; medição dos portões de risco, alerta e prescrição com o DeepSeek, que foram calibrados no gemma.

## Adendo (2026-12-11): gemma e DeepSeek disponíveis, com a escolha da pessoa

Decisão do mantenedor, depois das medições da #229 e da comparação em `eval/comparacao_modelos/`. Segue
**aprovado em 11/12/2026** para uso com dados reais.

* **O que se mediu:** o DeepSeek responde mais (`responde` +11,5 p.p. na régua grande, +13 p.p. em 100 perguntas) e
  é menos fiel às fontes (`fiel` −5,6 e −10 p.p.). Pelos critérios registrados, ele **não substitui** o modelo local.
* **Decisão:** manter os dois. A pessoa escolhe o padrão na primeira vez que entra num chat e troca quando quiser
  pelo menu. Sem escolha, o App não envia a mensagem. A escolha da IA externa nomeia o DeepSeek e a China, e o
  App grava a data e a versão do aceite.
* **Onde vale:** só onde o servidor oferece o DeepSeek (`ia_externa` em `GET /chat/status`). A reserva automática do
  Ollama continua no Groq.
* **Antes de ligar em produção:** aprovação deste adendo, termos do DeepSeek (retenção, treino, local do
  processamento), RIPD e arquitetura no `Documentacao-Cultiva` (LGPD, arts. 11 e 33), e a conferência de liberação
  individual na saída.
* **Riscos aceitos:** respostas menos fiéis na IA externa; e o modelo local depende do computador com GPU estar
  ligado.
* **Técnicas de melhoria (decisão do mantenedor, 11/12/2026):** ligar avaliador de evidência, reformulação da busca,
  consulta em inglês, glossário no filtro e prompt v6. Os critérios registrados antes da medição foram julgados
  rígidos demais e, por eles, a troca não passaria. As chaves valem para o servidor inteiro, então afetam também o
  gemma; as cinco juntas não foram medidas no DeepSeek em conjunto grande.

## Adendo (2026-12-11): o Groq sai do produto (aprovado em 11/12/2026)

Decisão do mantenedor: com o DeepSeek disponível, o Groq deixa de fazer sentido. Substitui a decisão 7 e os
adendos de 05/12 e 06/12 no que tratam do Groq.

* **Chat e resumo semanal:** não há reserva automática. Com o Ollama fora, quem escolheu a IA do Cultiva recebe
  503; só a escolha `modelo: "externo"` vai ao DeepSeek.
* **Importação de documentos:** quando o Ollama não responde, a visão e a estruturação do plano podem ir ao
  DeepSeek, só com `permitir_deepseek=true`. Fotos e documentos de saúde passam a poder sair para a China, o que
  pede consentimento próprio no App, RIPD e conferência dos termos (LGPD, arts. 11 e 33).
* **App antigo:** `permitir_externo` é aceito e ignorado. O aceite dado a ele fala em Groq, nos Estados Unidos, e
  não vale para outro provedor.
* **Risco aceito:** com o computador do Ollama desligado, o chat fica indisponível para quem não escolheu a IA
  externa, e o App antigo fica sem resposta.
* **Antes de publicar:** só junto com o DeepSeek ligado; sem a chave, não resta nenhum caminho quando o Ollama
  cai. A visão do DeepSeek ainda precisa ser testada com a API real.
