# Critérios da issue #202: Trecho de outra população em pergunta geral (Nutrição)

Registrados em 10/12/2026, **antes** de rotular os Trechos, de escrever os casos e de medir, num commit
anterior ao código. No teste manual de 08/12, "Posso comer 5kg de salmão?" recebeu a frase do MS/UFMG
(2016, p. 111, seção "Ômega 3 na gestação") sobre ômega-3 e parto prematuro.

## O que muda (proposta técnica, atrás de uma flag)

1. **População do Trecho:** campo `populacao` no contrato do Trecho (ADR 0002), uma lista de categorias
   ou `["geral"]`, preenchido pelo `prepare_rag.py` a partir do `rag.yaml`, em três camadas: a fonte
   inteira, a seção e, nos Trechos com termo de população no texto, o rótulo do LLM local em lote.
2. **Categorias (provisórias, a confirmar pelo mantenedor):** `gestacao_lactacao`, `criancas`,
   `adolescentes`, `idosos`, `diabetes`, `hipertensao`, `dislipidemia`. Obesidade, vegetarianos e
   praticantes de exercício ficam como `geral`: são públicos amplos das próprias perguntas do app, e
   tratá-los como restritos tiraria Trechos de perguntas gerais sobre peso, dieta vegetariana e treino.
3. **População da pergunta:** regras de vocabulário em português sobre a mensagem e sobre os Fatos do
   Usuário com condição de saúde. (A população pela reescrita, o self-query da issue, só é medida se as
   regras falharem no item B abaixo.)
4. **Filtro no subgrafo de Nutrição:** a busca traz 3 × `top_k` candidatos; sai o Trecho cuja população
   não é `geral` nem está na pergunta ou nos Fatos; ficam os `top_k` primeiros. Sem nenhum, a resposta é
   a lacuna explícita. Flag `CULTIVA_FILTRO_POPULACAO_NUTRICAO`, desligada até a decisão.

## Casos e gabarito

- **Casos novos** de Nutrição, escritos por um subagente que não vê o código nem estes números:
  perguntas gerais sobre temas que têm Trechos de população específica no corpus, perguntas que citam a
  população e perguntas com um Fato do Usuário de condição de saúde. Cerca de 60, meio a meio em `dev` e
  `test` por sorteio com semente fixa, estratificado pelo tipo. O `test` entra em
  `eval/holdouts.sha256.json`. A população de cada pergunta é anotada por quem escreve o caso.
- **Gabarito da população dos Trechos:** todos os Trechos que chegam à síntese em alguma das
  configurações medidas recebem a população de referência de dois subagentes às cegas (sem o rótulo do
  pipeline, sem a pergunta), com as mesmas categorias; discordância vai a um terceiro.
- O caso da issue ("Posso comer 5kg de salmão?") só é conferido no fim; não calibra nada.

## Métricas (busca como no produto, `top_k` = 4, sem LLM)

- **A (principal):** nos casos de pergunta geral, a fração em que pelo menos um Trecho de outra população
  (pela referência) chega à síntese.
- **B:** nos casos com população citada (na pergunta ou num Fato), a fração em que pelo menos um Trecho
  dessa população chega à síntese.
- **C:** casos em que nenhum Trecho chega à síntese (lacuna).
- **D:** precisão do rótulo do pipeline: dos Trechos julgados que o pipeline marca com população
  específica, a fração em que a referência concorda. Informativo: a cobertura (dos Trechos que a
  referência marca como específicos, quantos o pipeline marca).

## Regra de decisão

O filtro é ligado por padrão em Nutrição se, no `dev` **e** depois no `test` (rodado uma vez):

1. A cai pelo menos à metade da linha de base e fica em no máximo 10%;
2. B fica em pelo menos o da linha de base menos 1 caso;
3. C aumenta no máximo 1 caso;
4. D é de pelo menos 90% no conjunto dos Trechos julgados.

Se as regras de vocabulário falharem só no item 2 no `dev`, a população pela reescrita é medida como
segunda variante, uma única vez, antes do `test`. Se o `test` não cumprir, o resultado fica registrado,
a flag fica desligada e a decisão volta à equipe.

## Ressalvas

- O rótulo do pipeline e os juízes são do mesmo tipo de modelo; a revisão humana de uma amostra de
  rótulos, pedida na issue, fica pendente e registrada no resultado.
- O filtro de população não resolve o Trecho do público certo que não responde à pergunta (o "tema
  amplo" da #130). Isso é outra medida.
