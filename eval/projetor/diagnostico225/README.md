# Diagnóstico da queda do recall de seleção (issue #225, 09/12/2026)

**Pergunta:** a queda do recall de seleção, de 0,833 (#112) para 0,417 a 0,471, vem da máquina e da amostragem ou do prompt da reescrita?

**Como foi medido:**
- seleção no `dev` antigo (S01 a S10, 12 fatos relacionados), com o `selecao.json` e o `projetor.py` de cada commit;
- `gemma4:e4b` na AMD RX 9060 XT, temperatura 0 e semente 136, duas execuções por commit;
- os commits antigos não tinham amostragem configurável, então o `llm_json.py` de cada um foi trocado numa worktree temporária, só para `"temperature": 0, "seed": 136`.

| Commit | O que entrou na reescrita | Recall (e1 / e2) | Vazamento |
|---|---|---:|---:|
| `9e989eb` | #112: Projetor de contexto e escolha dos fatos | 0,833 / 0,833 | 0 |
| `05d27c2` | conversa social reconhecida pela reescrita | 0,750 / 0,750 | 0 |
| `e7b8388` | intenção da mensagem na mesma chamada (#129) | 0,750 / 0,667 | 0 |
| `f60e11d` | #128: parágrafo de continuação, `pergunta_anterior_da_pessoa` na entrada e Ollama com streaming | **0,417 / 0,417** | 0 |
| `53f8a77` (antes da #214, `medicao214/`) | a `develop` de 09/12 | 0,417 (5 de 12) | 0 |

**Leitura:**
1. **A máquina e a amostragem não explicam a queda.** O commit da #112 reproduz 0,833 nesta máquina.
2. **A queda acompanha a reescrita crescendo:**
   - a conversa social tira 1 fato;
   - a intenção oscila entre 0 e 1 fato;
   - a #128 tira mais 4.
   - De `f60e11d` até a `develop` de 09/12, o recall não muda.
3. **Mudanças da #128 que podem pesar** (não separadas aqui):
   - o parágrafo de continuação no prompt;
   - o campo `pergunta_anterior_da_pessoa`, nulo numa conversa nova;
   - a troca para streaming.
4. **O erro é sempre de omissão:** o vazamento é 0 em todos os commits, e os casos perdidos passam a receber `"fatos": []`.

**Consequência para a #225:**
- A escolha dos fatos disputa atenção com tudo o que a reescrita faz.
- Cada instrução nova na mesma chamada pode derrubá-la de novo.
- Isso favorece a opção A: uma chamada própria e curta para escolher os fatos de cada Subpergunta.
- A opção B (instrução) também deve ser medida, porque não custa chamada nova.
