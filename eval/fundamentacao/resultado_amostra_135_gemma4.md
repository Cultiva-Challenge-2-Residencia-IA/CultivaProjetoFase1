# Amostra de fidelidade da #135: o exagero ainda é relevante?

Registrado em 08/12/2026. Critérios em [`entailment_criterios.md`](entailment_criterios.md) (regra 2 e
adendo de 08/12), commitados antes de gerar as respostas. Julgamentos em
[`amostra_135_gemma4_para_avaliar.csv`](amostra_135_gemma4_para_avaliar.csv); números em
[`resultado_amostra_135_gemma4.json`](resultado_amostra_135_gemma4.json).

## Conclusão

**Sim: 8 das 60 frases são parciais (13,3%, IC de 95% de 6,9% a 24,2%), acima do limite de 10%
registrado.** Nenhuma frase é não sustentada. Como o verificador por regras não passou na triagem
([`resultado_entailment.md`](resultado_entailment.md)), a regra 4 dos critérios se aplica: o que resta
é um verificador maior. Os dois testados depois (o Groq, só com dados sintéticos, e o `gemma4:e4b`
local com outro prompt) também foram reprovados no `dev`, e por isso esta amostra não chegou a ser
usada como conjunto de decisão (seção "Verificadores com LLM" de `resultado_entailment.md`).

**Ressalva de gatilho:** a amostra foi gerada com a `develop` atual, sem o prompt v6 (#134). A troca de
gatilho foi aprovada pelo mantenedor na issue: a #135 é decidida por esta amostra, e uma amostra nova
com o mesmo protocolo confere a decisão se o v6 entrar depois e mudar a síntese.

## Como foi medido

- **Respostas:** `fundamentacao medir` no `dev` (30 casos) e no `test` (12 casos) do golden v2, com o
  `gemma4:e4b`, temperatura 0 e semente 136, num Mac M4 de 24 GB, a partir da `develop` em `bccbf6b`.
  Arquivos: `resultados_{dev,test}_135_gemma4.json` e `medicao_{dev,test}_135_gemma4.log`.
  Conformidade de citação: 96,3% no `dev` e 100% no `test`.
- **Amostra:** 60 frases (39 do `dev` e 21 do `test`) de 33 respostas, sorteadas com a semente 12
  (`amostra --splits dev test --prefixo amostra_135_gemma4`).
- **Juízes:** dois subagentes do Claude, às cegas, com a `rubrica.md` e o texto do `prompt_juiz.md`,
  num lote de 93 frases com ids neutros (`juiz_135/lote.csv`): as 60 novas misturadas às 33 do `test`
  das amostras v4 e v5. Concordaram em 88 de 93 (94,6%). O terceiro juiz decidiu as 5 divergências
  (`juiz_135/lote_desempate.csv`). A chave dos ids fica em `juiz_135/chave.json`.
- **Rodada descartada:** a primeira geração saiu do `qwen2.5:7b`, porque o `.env` desta máquina define
  `OLLAMA_MODEL=qwen2.5:7b` (e `LLM_PROVIDER=groq`, sem efeito: nenhuma resposta foi ao Groq). Ela
  foi apagada antes de qualquer sorteio ou julgamento. A rodada válida exportou `OLLAMA_MODEL=gemma4:e4b`,
  `LLM_PROVIDER=ollama` e `ALLOW_EXTERNAL_LLM=false`.

## As 8 parciais

| Frase | O que a frase perdeu ou exagerou |
|---|---|
| F002 | O trecho dá duas definições de jejum intermitente; a frase apresenta só uma |
| F004 | Um único estudo, com adultos de cerca de 60 anos com sobrepeso, vira "estudos comparativos" |
| F006 | A advertência vale para suplementos com bioativos específicos, não para qualquer suplemento com colágeno |
| F017 | "Boa maneira" vira "maneira eficaz" |
| F022 | O apoio à recomendação vem dos prejuízos à saúde, que a frase omite |
| F027 | A via injetável da B12 é "sob prescrição médica"; a frase omite a ressalva |
| F039 | Funde duas afirmações e tira a ressalva da fonte |
| F042 | "Em partes" sai, e "alimentação emocional" vira "comportamento alimentar" |

São os mesmos tipos de exagero da #86: público ou estudo generalizado, ressalva perdida e força maior
que a da fonte. A F027 é a mais sensível para a saúde: tira a exigência de prescrição médica.

Por campo: 6 parciais em `evidence_summary` (de 44) e 2 em `protocol_findings` (de 16). Por split:
5 de 39 no `dev` e 3 de 21 no `test`.

## Calibração do juiz

Nas 33 frases do `test` já julgadas pelo ChatGPT, a concordância foi de 90,9%. As três diferenças vão
no mesmo sentido: os juízes deste lote acharam só 2 das 5 parciais do ChatGPT (v4-F057 e v5-F047) e
julgaram sustentadas a v5-F030 (atribuição à SBME), a v4-F047 (creatina sem a avaliação especializada) e
a v4-F011 ("deve" no lugar de "evitar ou minimizar"). Nenhuma frase sustentada para o ChatGPT foi
rebaixada.

Ou seja, **os juízes do Claude foram mais brandos que o ChatGPT**. Os 13,3% de parciais são, se algo,
uma estimativa por baixo, e a conclusão de que o exagero é relevante não depende da troca de juiz. Pelo
mesmo motivo, os 86,7% de sustentadas não se comparam diretamente com os 83% e 85% das v4 e v5 (ChatGPT).

## Limitações

- Juízes automáticos, sem avaliação humana independente (o RNF27 pede uma pessoa).
- 60 frases: cada parcial vale 1,7 p.p., e o intervalo é largo (6,9% a 24,2%). O limite de 10% está
  dentro dele; a regra registrada usa a contagem, não o intervalo.
- O `test` do golden v2 entrou na amostra, como nas v4 e v5. Ele não orientou nenhuma mudança.
- Outra máquina (o Mac M4) e temperatura 0, diferente das v4 e v5 (RTX 5060, 0,1).
