# Padrões de revisão

Lido por quem revisa um PR, pessoa ou agente. Reúne os julgamentos que nenhuma checagem automática
cobre; o que o ruff, o pytest, o `verify_corpus.py` e o `gate.py` já conferem fica com eles. Cada item
traz o caso que o originou.

## Dados pessoais (LGPD, art. 18; ADR 0003)

- **Exclusão:** apagar uma Conversa ou um Usuário apaga tudo o que foi gravado sobre ela ou ele, em
  todas as tabelas, independente de chaves de recurso. Uma chave que desliga um registro desliga só
  a gravação de dados novos, e a exclusão continua alcançando o que foi gravado antes.
  _Caso: registro de lacunas da #106, em que `CULTIVA_REGISTRO_LACUNAS=false` deixava as lacunas no banco._
- **Pseudônimo:** hash sem sal de um id previsível não é anonimização. Diga no código e no RIPD o
  que ele protege (a exportação) e o que não protege.

## Avaliação

- **Holdout:** o `test` de um conjunto só muda com o registro de `eval/holdouts.sha256.json`
  atualizado no mesmo PR e a justificativa na descrição. Ajuste de prompt, limiar ou vocabulário
  olha só o `dev`.
- **Pool julgado:** comparar configurações de busca exige o pool completo, sem Trechos não julgados
  no top-k (`benchmark_v2 --estrito`). Uma queda de recall com Trechos não julgados é do pool, não da
  busca. _Caso: reranker de Nutrição na #105 e fontes pendentes em 01/12/2026._
- **Critérios antes de medir:** critérios de aceite escritos e commitados antes da primeira medição;
  mudar um critério depois exige registrar a data e o motivo.
- **O que foi medido:** número de régua ou benchmark citado num PR aponta o commit medido e a
  máquina (GPU), porque o tempo e parte do ruído mudam com elas.

## Limites do produto

- A IA não diagnostica nem prescreve; resposta a Pedido individual sai sem quantidade para a pessoa
  e com a nota curta. Mudança em guardrail, prompt ou redação é medida no `eval/prescricao/`.
- Toda frase de saúde mostrada ao Usuário tem fonte citada e checada por código; texto que o código
  não confere (grafo sem Trecho, conversa social) não traz afirmação de saúde.

## Testes

- **Trava que pula no CI:** teste que depende do ambiente local (uma `main` local, a GPU, o Ollama)
  e se pula no CI não protege nada; prefira uma checagem que rode nos dois.
  _Caso: a trava por `git diff main` dos holdouts, trocada pelo registro de SHA-256 na #106._
