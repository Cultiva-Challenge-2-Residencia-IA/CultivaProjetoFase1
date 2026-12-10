# Combinações da busca de Saúde Física: critérios (issue #228)

Registrado em 10/12/2026, **antes** de gerar as consultas e de medir.

## Pergunta

Qual combinação de glossário, consulta em inglês e HyDE, cada uma com o limiar do filtro recalibrado, faz a informação certa chegar à síntese com mais frequência, sem tirar o "não sei" de onde ele está certo?

As medidas isoladas:
- **Consulta em inglês (#222):** `funciona` subiu de 47 para 59 no `dev`, mas na confirmação o "não sei" correto caiu de 25 para 18, com o filtro calibrado sem ela.
- **HyDE:** ficou a 1 item da consulta em inglês nas perguntas só de Saúde Física, sem chamada nova ao LLM.
- **Glossário:** sem ganho numa gíria nova (`eval/relevancia/resultados.md`, seção 10).

## Condições (todas pelo módulo `src/retrieval/busca_saude_fisica.py`, como no produto)

| Condição | Peças |
|---|---|
| `base` | nenhuma (o produto de hoje) |
| `glossario` | glossário |
| `ingles` | consulta em inglês |
| `hyde` | HyDE: o trecho hipotético e a pergunta completa, quando difere da Subpergunta |
| `glossario+ingles` | glossário e consulta em inglês |
| `glossario+hyde` | glossário e HyDE |

**Geração:**
- a reescrita (`reescrever`, com a intenção) e a reformulação de cada pergunta são geradas uma vez, com `gemma4:e4b`, temperatura 0 e semente 136, e gravadas;
- todas as condições usam as mesmas consultas.

## Conjuntos

| Conjunto | Uso |
|---|---|
| `dev`: os 108 itens de Saúde Física de `eval/exploracao/` (o mesmo `dev` da #222) | calibra o limiar e escolhe a condição |
| Confirmação: cerca de 100 perguntas novas de atividade física, coletadas como em `eval/exploracao/` e sem sobreposição com as anteriores | **uma vez**, com o mantenedor, para `base` e a condição escolhida, com o limiar calibrado no `dev` |

A confirmação da #222 já foi usada e não entra.

## Medição

**Relevância por Trecho:**
- cada par (pergunta, Trecho) do top-4 de alguma condição é julgado uma vez, às cegas, por dois juízes (`sim`, `parcial` ou `nao`), com um terceiro no desempate;
- os juízes não sabem de que condição o Trecho veio, e os pares vão misturados em lotes;
- o que chega à síntese recebe o melhor julgamento entre os Trechos que passam no filtro, e lacuna se nenhum passa;
- **diferença para a #222:** lá o juiz via os Trechos juntos; aqui vê um por vez, para o julgamento servir a todos os limiares.

**Grupos:** pela cobertura já decidida no estudo (`funciona`, `erro_de_busca`, `nao_sei_correto`, `trecho_irrelevante`, `cobertura_subestimada`).

**Limiar do filtro por condição:**
- é escolhido no `dev`, numa grade fixa de 0,02 a 0,30 em passos de 0,01;
- vale o limiar de maior `funciona` entre os que mantêm o "não sei" correto em pelo menos o da `base` menos 1 (não inferioridade);
- no empate, fica o limiar mais alto, que é o mais conservador.

**Latência:** mediana da busca por condição, e mediana da chamada de `reformular` e da reescrita.

## Regras de decisão

**Classe de risco:** consultas extras sem mudar prompt nem síntese são de **baixo risco**, com critério de não inferioridade (`AGENTS.md`). A consulta em inglês custa uma chamada ao LLM, e a latência entra na escolha.

**No `dev`:**
1. `funciona` sobe pelo menos **8 itens** sobre a `base`, com o limiar dela.
2. O "não sei" correto não cai mais que 1 item em relação à `base`.
3. Os erros de busca não sobem.
4. **Escolha:**
   - entre as que cumprem 1 a 3, fica a de maior `funciona`;
   - outra a até 3 itens, com custo menor, ganha. A ordem de custo é `glossario` < `hyde` < `glossario+hyde` < `ingles` < `glossario+ingles`, porque o glossário não usa LLM e o HyDE vem da reescrita que já existe.

**Na confirmação (uma vez, com o mantenedor):** a condição escolhida entra ligada por padrão se:
- `funciona` subir pelo menos 6 p.p.;
- e o "não sei" correto não cair mais que 1 item.

## Limitações

- O `dev` já foi visto na #222: a decisão final é da confirmação.
- Os juízes são LLM, sem avaliação humana.
- Mede se a informação chega à síntese, não a resposta.

## Nota de 10/12/2026, depois da confirmação: falha do critério

O piso de "não sei" correto do limiar e a regra da confirmação comparavam com a `base` recalibrada no `dev`, e não com o produto. Como o `dev` quase não tem "não sei", a calibração baixou o limiar da própria `base` (0,0878 para 0,07), e a comparação deixou passar uma queda de 12 para 6 contra o produto.

Em ciclos novos:
- o piso compara com o produto (o limiar em uso);
- o conjunto que calibra o limiar precisa ter perguntas sem cobertura em número parecido com o da confirmação.

## Nota de 10/12/2026: o conjunto de confirmação (coletado antes de medir)

O conjunto é `perguntas_confirmacao.json`: K001 a K100, 79 gerais e 21 individuais.

**Origem, por domínio:**

| Domínio | Perguntas |
|---|---:|
| doctoralia.com.br | 26 |
| hipertrofia.org | 25 |
| pt.quora.com | 20 |
| brainly.com.br | 13 |
| webrun.com.br | 8 |
| tuasaude.com | 8 |

**Cobertura**, decidida por dois subagentes que leram o corpus aprovado (`cobertura_confirmacao.json`): 31 cobertas, 42 parciais e 27 sem cobertura.

**Viés da coleta:**
- **Páginas não abertas:** o Reddit e as páginas do Quora não abriram, então várias perguntas foram reescritas a partir dos títulos nos resultados de busca.
- **Perguntas de outro tipo:** as do Brainly têm jeito de tarefa escolar, e as 16 do Webrun e do Tua Saúde vêm de títulos editoriais, não de leitores.
- **Temas pouco presentes:** idosos (1 pergunta), HIIT (1) e frio, quedas e equilíbrio (nenhuma).

A regra da confirmação não muda.
