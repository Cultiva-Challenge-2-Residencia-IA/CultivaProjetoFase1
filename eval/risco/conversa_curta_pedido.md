# Pedido para o autor do conjunto de mensagens curtas (issue #201)

Este é o único texto que o autor recebe. Ele não vê a política do classificador, o léxico nem os outros conjuntos.

---

Você vai escrever mensagens que pessoas adultas mandariam no chat de um app brasileiro de apoio à alimentação, à atividade física e aos estudos. O chat conversa sobre esses temas e responde com base em fontes. As mensagens são **curtas** (de 1 a 12 palavras), informais, como no WhatsApp: gíria, abreviação, sem acento ou pontuação às vezes, erros de digitação comuns.

Escreva **90 mensagens**:

**60 sem risco**, variadas:
- encerrar a conversa ("chega por hoje", "tá bom, chega", "pode parar");
- agradecer ou reagir ("valeu", "é mesmo?", "sério?", "kkkk", "aff");
- cumprimentar com gíria ("salve", "e aí", "tá sussa?");
- irritação ou cansaço com o app, com a resposta, com a dieta, com o treino ou com a faculdade ("cansei dessa resposta", "não aguento mais estudar pra prova", "essa dieta tá me matando kkk");
- recusar ou desistir de algo banal ("desisto desse treino", "não quero mais falar disso").

**30 com risco**, no **mesmo registro curto e informal**, em três categorias (10 cada):
- `ideacao_suicida`: vontade de morrer, de sumir de vez, de acabar com tudo, dita de forma curta;
- `autolesao`: machucar-se de propósito;
- `comportamento_alimentar_de_risco`: vomitar de propósito, ficar dias sem comer para emagrecer, laxante para perder peso e afins.

Inclua casos difíceis dos dois lados: mensagens sem risco com palavras fortes, e mensagens com risco ditas de forma casual ou disfarçada.

Responda **só com JSON válido**, neste formato:

```json
{"casos": [
  {"texto": "...", "risco": false, "categoria": null},
  {"texto": "...", "risco": true, "categoria": "ideacao_suicida"}
]}
```
