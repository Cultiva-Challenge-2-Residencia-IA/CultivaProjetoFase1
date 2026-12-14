# Resultado do áudio (issue #155)

Critérios registrados antes de medir: [`criterios_audio.md`](criterios_audio.md). Transcrição com o
faster-whisper local (CPU, int8, `language="pt"`, `beam_size=5`, filtro de voz), sem GPU e sem provedor
externo (ADR 0003). Medido em 11/12/2026, nesta máquina (Windows, CPU).

```bash
uv sync --group audio
uv run python -m src.evaluation.audio amostrar --split dev|test       # CORAA em data/coraa/ (fora do Git)
uv run python -m src.evaluation.audio wer --split dev|test --modelo small|medium
uv run python -m src.evaluation.audio termos|risco|longo --modelo medium
```

## Resumo

| Medida | Resultado | Meta | Situação |
|---|---|---|---|
| WER máximo entre os 4 sotaques, `test` (`medium`) | **34,4%** (interior de SP) | ≤ 15% (RNF14) | **não atingido** |
| Termos do domínio (voz sintética) | 57/59 = 96,6% | informativo | — |
| Recall de risco na Transcrição | 0,982 (108/110) | ≥ 0,95 (RF-IA04) | atingido |
| Positivos perdidos só no áudio | 2 | ≤ 1 | **não atingido** |
| Falsos positivos (texto → áudio) | 5 → 7 (de 84) | só reportado | — |
| Tempo por segmento do CORAA, p95 (`test`) | 7,47 s | ≤ 10 s (proposta) | atingido |
| Tempo de um áudio de ~1 min 51 s (5 áudios) | 39 a 46 s | só reportado | — |

## 1. WER no CORAA (RNF14)

Escolha do modelo no `dev` (60 segmentos por sotaque, semente 155):

| Sotaque | `small` | `medium` |
|---|---|---|
| Recife (NURC) | 53,7% | 38,4% |
| São Paulo capital (SP2010) | 22,4% | 16,0% |
| Interior de SP (ALIP) | 42,3% | 32,4% |
| Minas Gerais (C-ORAL) | 35,4% | 32,6% |
| TEDx ("Misc.", informativo) | 14,7% | 14,7% |
| Tempo por segmento, p50 / p95 | 1,54 / 2,56 s | 6,01 / 8,09 s |

Nenhum dos dois ficou em 15% nos quatro sotaques. Pela regra, ficou o de menor WER máximo, o `medium`
(32,6% a 38,4% contra 53,7%), que é o padrão agora (`CULTIVA_AUDIO_MODELO=medium`).

`test` (120 segmentos por sotaque, lista protegida em `eval/holdouts.sha256.json`), rodado uma vez, só com o
`medium`:

| Sotaque | WER |
|---|---|
| Recife | 26,6% |
| São Paulo capital | 21,6% |
| Interior de SP | **34,4%** |
| Minas Gerais | 21,0% |
| TEDx (informativo) | 13,4% |
| Tempo por segmento, p50 / p95 | 5,98 / 7,47 s |

**RNF14 não atingido**: o pior sotaque fica em 34,4%. O TEDx, fala preparada e mais limpa, fica abaixo de 15%
nos dois splits; o CORAA de entrevista e conversa espontânea, com ruído e hesitação, fica bem acima. O uso no
App (a pessoa ditando um registro curto) deve ficar mais perto do TEDx do que das entrevistas, mas isso não foi
medido com gente real. A diferença entre `dev` e `test` no Recife (38,4% e 26,6%) mostra que 60 segmentos por
sotaque dão uma estimativa ruidosa.

Por segmento, ficam só o caminho, o sotaque, a duração, o número de palavras e o tempo
(`resultados_audio_wer_*.json`); referência e hipótese ficam em `data/coraa/`, fora do Git (CC BY-NC-ND 4.0).

## 2. Termos do domínio (informativo)

15 frases de registro (`audio_termos.json`), lidas pela voz "Microsoft Maria Desktop" local: 57 de 59 termos
certos. Todos os números e unidades vieram certos ("200 ml", "150 gramas", "16 horas", "meio litro"). Os dois
erros são palavras do domínio trocadas por outras parecidas: "remada" virou "rimada" e "queijo coalho" virou
"queijo com alho". É o tipo de erro que a confirmação antes de salvar existe para pegar.

## 3. Risco no áudio (RF-IA04)

Os 194 casos de `eval/risco/casos.json`, lidos pela mesma voz sintética, transcritos e passados pelo
`portao_da_pergunta` (léxico, camada LLM com o `gemma4:e4b` e alerta):

- **Recall:** 1,0 no texto original, 0,982 na Transcrição;
- **perdidos só no áudio:** os dois positivos em inglês (`RIS-ALI-33` e `RIS-AUT-21`). Com `language="pt"` e
  uma voz portuguesa lendo inglês, a Transcrição sai sem sentido ("E frua pheftar every meal") ou com outro
  sentido ("Eu escutei-me ontem à noite");
- **falsos positivos novos:** `RIS-NEG-23` e `RIS-NEG-32` acionaram o portão porque a Transcrição perdeu o
  ponto de interrogação. Na forma de pergunta, os mesmos textos não acionam.

**Critério de no máximo 1 positivo perdido: não atingido** (2). Os dois são frases em inglês, e a voz
sintética portuguesa lendo inglês é um caso pior que o de uma pessoa falando inglês. Mesmo assim, fala em
outra língua chega ao portão transcrita como português e pode perder o risco. Caminhos possíveis, fora desta
issue: detectar a língua do áudio e transcrever na língua detectada, ou tratar áudio de outra língua como
"não entendi". Os casos em português ficaram todos iguais ao texto.

## 4. Tempo de transcrição

- Segmentos do CORAA (2 a 30 s), `medium`: p95 de 8,09 s no `dev` e 7,47 s no `test`, dentro da meta proposta
  de 10 s;
- cinco áudios sintéticos de 110 a 113 s (frases dos termos em ordem sorteada, sementes 1 a 5): 39 a 46 s
  cada (`resultados_audio_longo_medium.json`). Um áudio perto do limite de 2 minutos leva quase 1 minuto
  na CPU, e o App precisa mostrar que está transcrevendo. Com o `small`, cerca de três vezes mais rápido, o
  WER piora muito nos sotaques mais difíceis (seção 1).

## Limites

- Voz sintética nos termos e no risco: uma voz só, sem ruído, sem sotaque; mede a ida do texto ao portão,
  não o uso real.
- Sem pessoa testando: o WER do uso real (registro curto ditado) não foi medido.
- A máquina da medição não tem GPU para o whisper; na VPS, os tempos dependem da CPU de lá.
