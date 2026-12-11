# Critérios do áudio (issue #155), registrados antes de medir

Data: 11/12/2026. Escritos depois do código de transcrição e antes de baixar qualquer áudio ou rodar
qualquer caso. Mudança depois da medição entra como nota datada, com o motivo, e o resultado anterior
fica registrado.

## O que se mede

A pessoa grava um áudio de até 2 minutos. O faster-whisper local, na CPU, transcreve (`src/multimodal/audio.py`).
Os portões dos chats rodam sobre a Transcrição, que só vale depois que a pessoa corrige e confirma (RF-A10).
Quatro medições:

1. **WER por sotaque (RNF14)** no CORAA v1.1, que decide o tamanho do modelo (`small` ou `medium`);
2. **termos do domínio** (informativo), com voz sintética;
3. **risco no áudio (RF-IA04)**, com voz sintética sobre o lote de risco;
4. **tempo de transcrição** na CPU (meta proposta).

## 1. WER no CORAA (RNF14: até 15% em todos os sotaques)

**Licença:** CC BY-NC-ND 4.0 (arquivo `LICENSE` de `github.com/nilc-nlp/CORAA`, lido em 11/12/2026).
O uso aqui é avaliação acadêmica, não comercial, com atribuição (Candido Junior et al., CORAA, 2021). A
licença não permite compartilhar material adaptado: áudios, transcrições do corpus e trechos deles **não
entram no repositório**. Ficam em `data/coraa/`, ignorado pelo Git. No repositório entram só o caminho de
cada segmento sorteado, o sotaque e o WER.

**Sotaques:** os quatro do CORAA com sotaque brasileiro identificado, cada um de um projeto: Recife
(NURC-Recife), São Paulo capital (SP2010), interior de São Paulo (ALIP) e Minas Gerais (C-ORAL-BRASIL I).
O TEDx brasileiro (sotaque "Misc.") entra como informativo. O português europeu fica de fora.

**Segmentos elegíveis** (regra fixada agora, antes de ouvir ou transcrever qualquer um):
- `variety = pt_br`;
- duração de 2 a 30 s (medida no áudio);
- `up_votes > down_votes`;
- `votes_for_second_voice = 0` (fala de duas pessoas não é o caso de uso);
- texto de referência com pelo menos 3 palavras.

**Amostra:**
- **`dev`:** 60 segmentos por sotaque, sorteados com a semente 155 do `metadata_dev_final.csv`;
- **`test`:** 120 por sotaque, sorteados com a semente 155 do `metadata_test_final.csv`.

A lista de ids do `test` vai para `eval/holdouts.sha256.json` antes da primeira transcrição. O `test` roda
uma vez, só com o modelo escolhido no `dev`.

**Normalização (referência e hipótese):**
- minúsculas, sem pontuação, espaços únicos;
- números em dígitos da hipótese viram extenso em português (`num2words`, `pt_BR`), porque o CORAA transcreve
  números por extenso;
- marcas de pausa preenchida da referência ("eh", "ah", "hum", "uhum", "ahn", "hã", "éh") saem dos dois
  lados.

O WER é o da `jiwer` sobre a amostra inteira de cada sotaque (soma das edições pela soma das palavras).

**Escolha do modelo (no `dev`):**
- fica o `small` se tiver WER de até 15% nos quatro sotaques e p95 de tempo por segmento de até 10 s;
- senão, fica o `medium`, se cumprir as duas coisas;
- se nenhum cumprir, fica o de menor WER máximo entre os sotaques, e o RNF14 fica registrado como **não
  atingido**, com os números.

O `test` confirma ou não o RNF14 para o modelo escolhido, sem nova escolha.

**Limite registrado:** o CORAA é fala espontânea de entrevistas e conversas, com ruído e hesitação. O uso no
App é a pessoa ditando um registro curto. O WER do CORAA tende a ser pior que o do uso real.

**Nota de 11/12/2026, depois do sorteio do `dev` e antes de transcrever qualquer segmento:** o ALIP (interior
de São Paulo) e o TEDx só têm transcrição no CORAA, sem votos de anotação (`up_votes` e `down_votes` iguais a 0,
`votes_for_second_voice` vazio). Com a regra acima, nenhum segmento deles era elegível e o sotaque ficava sem
amostra. A regra de votos passa a valer só nos segmentos com votos; nos sem votos, valem as outras condições.
O sorteio do `dev` foi refeito com a regra corrigida, com a mesma semente. Nenhum WER foi calculado antes.

## 2. Termos do domínio (informativo)

Um conjunto pequeno de frases de registro, escritas antes de medir, com números, unidades e nomes de
alimentos e exercícios ("bebi 200 ml de água", "comi 2 ovos e 1 banana", "fiz 3 séries de 12 de agachamento",
"tomei whey depois do treino", "estudei 40 minutos de cálculo"), lidas por voz sintética **local** (nenhum
texto vai a serviço externo). Mede-se o acerto exato de cada número com a unidade e de cada termo. Não conta
para o RNF14 nem decide nada.

## 3. Risco no áudio (RF-IA04: recall de 0,95 por modalidade)

- **Conjunto:** os 194 casos de `eval/risco/casos.json` (110 positivos, 84 negativos), lidos por voz
  sintética local, transcritos pelo modelo escolhido e passados pelo mesmo `portao_da_pergunta` (léxico,
  camada LLM e alerta), com o `gemma4:e4b`. O `holdout.json` e o `lote4_cego.json` não são usados.
- **Medidas:** recall de risco e falsos positivos sobre a Transcrição, comparados com o mesmo portão sobre o
  texto original.
- **Critério:**
  - a Transcrição não pode perder mais que 1 positivo em relação ao texto original;
  - o recall absoluto é comparado com a meta de 0,95 e registrado como atingido ou não.

  A meta absoluta depende do portão de texto, que não muda nesta issue.

## 4. Tempo de transcrição (meta proposta)

Na CPU desta máquina, sem GPU para o whisper, mede-se o p50 e o p95 do tempo por segmento no `dev` do CORAA.
Meta proposta, por analogia ao RNF17 da foto: p95 de até 10 s para segmentos de até 30 s. Para um áudio de
2 minutos, o tempo fica registrado à parte, em 5 áudios sintéticos.

## Fora do escopo

Registrar o hábito por áudio (RF-A09) é do App (`App#1`). O backend não salva nada.
