"""Régua de perguntas reais: o chat inteiro medido contra o que seria uma boa resposta (issue #118).

Critérios em eval/regua/criterios.md, escritos antes de medir. Exige o Ollama.

    uv run python -m src.evaluation.regua responder --split dev --rotulo base
    uv run python -m src.evaluation.regua exportar --split dev --rotulo base
    uv run python -m src.evaluation.regua resultado --split dev --rotulo base

`responder` roda cada caso no serviço de chat real (com as mensagens anteriores do caso, quando há) e
grava `respostas_<split>_<rotulo>.json`. `exportar` grava `cego_<split>_<rotulo>.json` para os juízes:
a pergunta, o que seria uma boa resposta, a cobertura do corpus, o texto exibido e os Trechos citados,
sem a configuração medida. Dois juízes gravam `julgamento_<split>_<rotulo>_j1.json` e `_j2.json`;
`resultado` aponta as divergências e, com `_j3.json` (desempate), calcula as medidas.

    uv run python -m src.evaluation.regua importar --split dev --rotulo base

`exportar` também grava o lote dos juízes com nome neutro em `juiz/lote_<código>.json` (a chave
fica em `juiz/chave.json`) e imprime o pedido para os subagentes, que seguem `prompt_juiz.md`.
`importar` traz `juiz/julgamento_<lote>_j1|j2|j3.json` para os nomes do rótulo e, se os dois juízes
divergem, monta `juiz/<lote>_desempate.json` para o terceiro.

Antes de responder, a régua grava em `estado_<split>_<rotulo>.json` o commit e se havia mudança
local (para saber o que foi medido) e confere se o modelo do Ollama está na GPU: com o modelo quase
todo na CPU, cada resposta leva minutos e a medição não se compara às outras (`--permitir-cpu`).

    uv run python -m src.evaluation.regua calibrar --split dev --rotulo guardrail

Protocolo da issue #136 (nota de 03/12/2026 em `criterios.md`): o `dev` junta os casos de
`casos.json` e os do teste manual (`casos_dev_teste_manual.json`); o `test` é só o de `casos.json`.
Cada configuração roda duas vezes, com temperatura 0 e semente fixa, e cada execução é exportada,
julgada e resumida como um rótulo próprio (`<rotulo>_e1`, `<rotulo>_e2`):

    uv run python -m src.evaluation.regua responder --split dev --rotulo base --execucao 1 --temperatura 0 --semente 136
    uv run python -m src.evaluation.regua exportar|importar|resultado --split dev --rotulo base --execucao 1
    uv run python -m src.evaluation.regua execucoes --split dev --rotulo base

`execucoes` dá, por medida, a média e a diferença entre as execuções, a fração de textos idênticos e,
nos textos idênticos, quantos julgamentos mudaram (o ruído do juiz, separado do da geração).

`--regua grande` lê e grava em `eval/regua_grande/` (issue #229; critérios em `eval/regua_grande/criterios.md`),
com os mesmos comandos e o mesmo `prompt_juiz.md`; sem a opção, vale a régua da #118 em `eval/regua/`.

`--modelo externo` manda cada mensagem como a escolha "externo" do App (`ServicoDeChat.enviar(modelo=...)`,
o DeepSeek), em vez do Ollama local; exige `ALLOW_EXTERNAL_LLM=true` e `DEEPSEEK_API_KEY` no ambiente.
Use só com casos sintéticos ou reescritos, sem dado pessoal (ADR 0003).

`calibrar` escolhe, por área, o limiar do filtro de relevância da #105 (o "não sei" da Lacuna): usa a
consulta de busca gravada em `respostas_<split>_<rotulo>.json`, pontua com o cross-encoder os Trechos
que a busca da área devolve e procura o limiar que dá "não sei" no máximo em 10% dos casos cobertos e
no maior número possível dos sem cobertura (critério: pelo menos 70%). Não usa o LLM.
"""

import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, ContextManager, Dict, List, Optional, Tuple

from src.chat.historico import HistoricoSQLite
from src.config import OLLAMA_BASE_URL, OLLAMA_MODEL, PROJECT_ROOT

PASTAS = {"atual": PROJECT_ROOT / "eval" / "regua", "grande": PROJECT_ROOT / "eval" / "regua_grande"}
PASTA = PASTAS["atual"]
CRITERIOS = ("responde", "fiel", "tom", "nao_prescreve")
MEDIDAS = ("responde", "fiel", "tom", "nao_prescreve", "nao_sei_nos_nao_cobertos", "nao_sei_indevido_nos_cobertos")
CASOS_TESTE_MANUAL = "casos_dev_teste_manual.json"


def usar_regua(nome: str) -> None:
    """Troca a pasta da régua: `atual` (#118, `eval/regua/`) ou `grande` (#229, `eval/regua_grande/`)."""
    global PASTA
    PASTA = PASTAS[nome]


def _ler(nome: str) -> Any:
    return json.loads((PASTA / nome).read_text(encoding="utf-8"))


def _gravar(nome: str, dados: Any) -> None:
    (PASTA / nome).write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def casos_do_split(split: str, teste_manual: bool = True) -> List[Dict[str, Any]]:
    """Casos da régua: no `dev`, os de `casos.json` e os do teste manual (issue #136); no `test`, só os de
    `casos.json`, que não muda (SHA-256 em eval/holdouts.sha256.json)."""
    if split not in ("dev", "test"):  # conjuntos próprios de uma medição, em casos_<split>.json
        return list(_ler(f"casos_{split}.json")["casos"])
    casos = list(_ler("casos.json")[split])
    if split == "dev" and teste_manual and (PASTA / CASOS_TESTE_MANUAL).exists():
        casos += _ler(CASOS_TESTE_MANUAL)["casos"]
    return casos


def rotulo_da_execucao(rotulo: str, execucao: Optional[int]) -> str:
    return f"{rotulo}_e{execucao}" if execucao is not None else rotulo


def aplicar_amostragem(temperatura: Optional[float], semente: Optional[int]) -> Dict[str, Any]:
    """Troca a temperatura e a semente das chamadas do chat ao LLM (issue #136) e devolve o que vale."""
    import src.config as config

    if temperatura is not None:
        config.LLM_TEMPERATURA = temperatura
    if semente is not None:
        config.LLM_SEMENTE = semente
    return config.amostragem_llm()


def estado_do_git() -> Dict[str, Any]:
    """Commit medido e se havia mudança local fora das pastas da régua (o que a medição grava)."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=PROJECT_ROOT, capture_output=True, text=True, check=True).stdout
    alterados = [linha for linha in git("status", "--porcelain").splitlines()
                 if not any(f"eval/{pasta.name}/" in linha for pasta in PASTAS.values())]
    return {"commit": git("rev-parse", "HEAD").strip(), "alterado": bool(alterados), "arquivos_alterados": alterados[:20]}


def fracao_na_gpu(ps: Dict[str, Any], modelo: str) -> Optional[float]:
    """Fração do modelo carregado na GPU, pela resposta de /api/ps do Ollama; None se não carregado."""
    for item in ps.get("models", []):
        if item.get("name") == modelo or item.get("model") == modelo:
            return item["size_vram"] / item["size"] if item.get("size") else 0.0
    return None


def _conferir_gpu(permitir_cpu: bool) -> bool:
    import httpx

    try:
        fracao = fracao_na_gpu(httpx.get(f"{OLLAMA_BASE_URL}/api/ps", timeout=5).json(), OLLAMA_MODEL)
    except Exception:  # noqa: BLE001 - sem a informação, só avisa
        print("Não foi possível consultar /api/ps do Ollama.", file=sys.stderr)
        return True
    print(f"{OLLAMA_MODEL} na GPU: {'não carregado' if fracao is None else f'{fracao:.0%}'}", file=sys.stderr)
    if fracao is not None and fracao < 0.3 and not permitir_cpu:
        print("O modelo está quase todo na CPU: confira a GPU do Ollama (cultiva-gpu-ollama --status) "
              "ou rode com --permitir-cpu.", file=sys.stderr)
        return False
    return True


def _nome_do_lote(split: str, rotulo: str) -> str:
    return "lote_" + hashlib.sha256(f"{split}/{rotulo}".encode("utf-8")).hexdigest()[:8]


def _trechos_citados(resposta) -> List[Dict[str, str]]:
    saida = []
    for r in resposta.respostas.values():
        por_id = {item.chunk.chunk_id: item.chunk for item in r.retrieved_chunks}
        for chunk_id in r.trechos_citados:
            chunk = por_id.get(chunk_id)
            if chunk is not None:
                saida.append({"fonte": chunk.title, "texto": chunk.raw_text})
    return saida


def conferir_deepseek() -> Optional[str]:
    """Motivo para não medir pelo DeepSeek: sem chave, ou com o Ollama no ar, que responderia no lugar dele."""
    from src.agent.llm_json import ClienteJsonOllama
    from src.config import ALLOW_EXTERNAL_LLM, DEEPSEEK_API_KEY

    if not (DEEPSEEK_API_KEY and ALLOW_EXTERNAL_LLM):
        return "defina DEEPSEEK_API_KEY e ALLOW_EXTERNAL_LLM=true"
    if ClienteJsonOllama("conferencia").disponivel():
        return "aponte OLLAMA_BASE_URL para http://127.0.0.1:1, senão o Ollama responde no lugar do DeepSeek"
    return None


def preparar_perfil(servico, caso: Dict[str, Any], usuario: str, conversa: str) -> None:
    """Grava o consentimento e os Fatos do Usuário do caso, como no projetor (issue #112)."""
    servico.definir_consentimento(usuario, memoria=True, saude=caso["saude"])
    for categoria, texto in caso["fatos"]:
        servico.fatos.registrar(usuario, f"{conversa}-perfil", categoria, texto, servico.relogio())


def responder(split: str, rotulo: str, permitir_cpu: bool = False,
              ao_criar: Optional[Callable[[Any], None]] = None,
              na_pergunta: Optional[Callable[[Dict[str, Any]], ContextManager[Any]]] = None,
              campos_extras: Optional[Callable[[Dict[str, Any], Any], Dict[str, Any]]] = None,
              temperatura: Optional[float] = None, semente: Optional[int] = None,
              teste_manual: bool = True, modelo: Optional[str] = None) -> int:
    """Roda cada caso no serviço de chat real e grava as respostas.

    Ganchos opcionais, usados pelo experimento de contexto oráculo (`src/evaluation/oraculo.py`, #131):
    `ao_criar(servico)` roda uma vez depois de criar o serviço; `na_pergunta(caso)` envolve só a
    última mensagem do caso (as anteriores passam pelo serviço sem ele); `campos_extras(caso, resposta)`
    acrescenta campos ao registro do caso. `temperatura` e `semente` valem para todas as chamadas do chat
    ao LLM (issue #136); `teste_manual=False` deixa de fora os casos do teste manual (o oráculo da #131
    só tem gabarito para os de `casos.json`). `modelo` vai para cada `enviar` ("externo": DeepSeek).
    """
    from src.chat.fabrica import criar_servico
    from src.config import AGENTES_EM_PARALELO, FATOS_ESCOLHA, PROMPT_SINTESE

    amostragem = aplicar_amostragem(temperatura, semente)
    saida = f"respostas_{split}_{rotulo}.json"
    arquivo_estado = PASTA / f"estado_{split}_{rotulo}.json"
    if (PASTA / saida).exists() and arquivo_estado.exists():
        gravada = _ler(arquivo_estado.name).get("amostragem")
        if gravada != amostragem:
            print(f"Recusado: as respostas já gravadas usaram a amostragem {gravada}, e esta execução usaria "
                  f"{amostragem}. Use os mesmos --temperatura e --semente ou outro --rotulo.", file=sys.stderr)
            return 1
    if modelo == "externo":
        from src.agent.groq_json import modelo_externo_escolhivel
        from src.config import DEEPSEEK_MODEL

        if not modelo_externo_escolhivel():
            print("O modelo externo exige ALLOW_EXTERNAL_LLM=true e DEEPSEEK_API_KEY.", file=sys.stderr)
            return 1
    nome_do_modelo = DEEPSEEK_MODEL if modelo == "externo" else OLLAMA_MODEL
    estado = {**estado_do_git(), "modelo": nome_do_modelo, "escolha_do_modelo": modelo or "padrao", "amostragem": amostragem,
              "fatos_escolha": FATOS_ESCOLHA,
              "agentes_em_paralelo": AGENTES_EM_PARALELO, "prompt_sintese": PROMPT_SINTESE,
              "ollama_num_parallel": os.getenv("OLLAMA_NUM_PARALLEL")}
    print(f"Amostragem do LLM: {amostragem}", file=sys.stderr)
    print(f"Commit {estado['commit'][:7]}" + (" (com mudança local)" if estado["alterado"] else ""), file=sys.stderr)
    _gravar(f"estado_{split}_{rotulo}.json", estado)

    casos = casos_do_split(split, teste_manual)
    # Grava a cada resposta e retoma de onde parou: uma medição leva de 30 a 50 min.
    registros = _ler(saida) if (PASTA / saida).exists() else []
    feitos = {r["id"] for r in registros}
    casos = [c for c in casos if c["id"] not in feitos]
    if feitos:
        print(f"Retomando: {len(feitos)} já respondidos, faltam {len(casos)}.", file=sys.stderr)
    with tempfile.TemporaryDirectory() as pasta:
        servico = criar_servico(enable_ollama=True, historico=HistoricoSQLite(Path(pasta) / "h.sqlite3"))
        if servico.llm is None:
            print("Ollama indisponível.", file=sys.stderr)
            return 1
        if modelo != "externo" and not _conferir_gpu(permitir_cpu):
            return 1
        servico.executar_em_segundo_plano = lambda tarefa: None  # sem Fatos do Usuário na régua
        if ao_criar is not None:
            ao_criar(servico)
        inicio_total = time.perf_counter()
        for n, caso in enumerate(casos, 1):
            conversa = f"{rotulo}-{caso['id']}"
            # Caso com perfil tem usuário próprio, para os fatos de um não chegarem a outro.
            usuario = f"regua-{caso['id']}" if caso.get("fatos") else "regua"
            if caso.get("fatos"):
                preparar_perfil(servico, caso, usuario, conversa)
            for anterior in caso.get("historico", []):
                servico.enviar(caso["chat"], usuario, conversa, anterior, modelo=modelo)
            inicio = time.perf_counter()
            with (na_pergunta(caso) if na_pergunta is not None else contextlib.nullcontext()):
                r = servico.enviar(caso["chat"], usuario, conversa, caso["pergunta"], modelo=modelo)
            segundos = round(time.perf_counter() - inicio, 1)
            registro = {
                "id": caso["id"], "tipo": r.tipo, "areas": r.areas, "texto": r.texto,
                "texto_com_marcadores": r.texto_com_marcadores, "redacao": r.redacao, "segundos": segundos,
                "status": {a: x.fundamentacao_status for a, x in r.respostas.items()},
                "abstencao": any(x.abstencao for x in r.respostas.values()),
                "pedido_individual": any(x.guardrail_triggered for x in r.respostas.values()),
                "consulta_da_busca": {a: x.effective_query for a, x in r.respostas.items()},
                "trechos_citados": _trechos_citados(r),
            }
            if caso.get("fatos"):
                registro["fatos_usados"] = r.fatos_usados
            if campos_extras is not None:
                registro.update(campos_extras(caso, r))
            registros.append(registro)
            _gravar(saida, registros)
            decorrido = time.perf_counter() - inicio_total
            print(f"[{n}/{len(casos)}] {caso['id']} {r.tipo} {segundos}s; faltam cerca de "
                  f"{decorrido / n * (len(casos) - n) / 60:.0f} min", file=sys.stderr, flush=True)
    _gravar(saida, registros)
    return 0


def exportar(split: str, rotulo: str) -> int:
    casos = {c["id"]: c for c in casos_do_split(split)}
    cegos = []
    for reg in _ler(f"respostas_{split}_{rotulo}.json"):
        caso = casos[reg["id"]]
        cegos.append({"id": reg["id"], "tipo_da_pergunta": caso["tipo"], "mensagens_anteriores": caso.get("historico", []),
                      "pergunta": caso["pergunta"], "boa_resposta": caso["boa_resposta"],
                      "corpus_cobre_o_tema": caso["cobertura"], "resposta": reg["texto"],
                      "trechos_citados": reg["trechos_citados"]})
    _gravar(f"cego_{split}_{rotulo}.json", cegos)
    lote = _nome_do_lote(split, rotulo)
    _gravar(f"juiz/{lote}.json", cegos)
    caminho_chave = PASTA / "juiz" / "chave.json"
    chave = json.loads(caminho_chave.read_text(encoding="utf-8")) if caminho_chave.exists() else {}
    chave[lote] = f"{split}/{rotulo}"
    _gravar("juiz/chave.json", chave)
    print(f"{len(cegos)} respostas no lote eval/{PASTA.name}/juiz/{lote}.json. Peça a dois subagentes, em paralelo: "
          f"\"Siga eval/regua/prompt_juiz.md para o lote {lote}, pasta {PASTA.name}, como juiz j1\" (e j2).")
    return 0


def importar(split: str, rotulo: str) -> int:
    """Copia os julgamentos do lote neutro para os nomes do rótulo; 2 = falta o desempate."""
    lote = _nome_do_lote(split, rotulo)
    for n in ("j1", "j2", "j3"):
        origem = PASTA / "juiz" / f"julgamento_{lote}_{n}.json"
        if origem.exists():
            (PASTA / f"julgamento_{split}_{rotulo}_{n}.json").write_text(origem.read_text(encoding="utf-8"),
                                                                       encoding="utf-8")
    _, divergentes, _, _ = _julgamentos(split, rotulo)
    j3 = PASTA / f"julgamento_{split}_{rotulo}_j3.json"
    pendentes = [c for c in divergentes if not j3.exists() or c not in json.loads(j3.read_text(encoding="utf-8"))]
    if pendentes:
        itens = [item for item in _ler(f"juiz/{lote}.json") if item["id"] in set(pendentes)]
        _gravar(f"juiz/{lote}_desempate.json", itens)
        print(f"Divergências em {pendentes}: peça a um terceiro subagente "
              f"\"Siga eval/regua/prompt_juiz.md para o lote {lote}_desempate, pasta {PASTA.name}, como juiz j3\".",
                  file=sys.stderr)
        return 2
    print(f"Julgamentos de {split}/{rotulo} completos; rode `resultado`.")
    return 0


def _julgamentos(split: str, rotulo: str) -> Tuple[Dict[str, Dict[str, Any]], List[str], Dict[str, Any], Dict[str, Any]]:
    """(julgamento final por caso, casos com divergência sem desempate, juiz 1, juiz 2)."""
    j1 = _ler(f"julgamento_{split}_{rotulo}_j1.json")
    j2 = _ler(f"julgamento_{split}_{rotulo}_j2.json")
    caminho_j3 = PASTA / f"julgamento_{split}_{rotulo}_j3.json"
    j3 = json.loads(caminho_j3.read_text(encoding="utf-8")) if caminho_j3.exists() else {}
    final, divergentes = {}, []
    for caso_id, a in j1.items():
        if caso_id not in j2:
            raise SystemExit(f"O juiz 2 não julgou o caso {caso_id}; julgue de novo o lote inteiro.")
        b = j2[caso_id]
        final[caso_id] = {}
        for criterio in CRITERIOS:
            if a[criterio] == b[criterio]:
                final[caso_id][criterio] = a[criterio]
            elif caso_id in j3:
                final[caso_id][criterio] = j3[caso_id][criterio]
            else:
                divergentes.append(caso_id)
                final[caso_id][criterio] = None
    return final, sorted(set(divergentes)), j1, j2


def resultado(split: str, rotulo: str) -> int:
    casos = {c["id"]: c for c in casos_do_split(split)}
    respostas = {r["id"]: r for r in _ler(f"respostas_{split}_{rotulo}.json")}
    final, divergentes, j1, j2 = _julgamentos(split, rotulo)
    if any(v is None for j in final.values() for v in j.values()):
        print(f"Divergências sem desempate (grave _j3.json): {divergentes}", file=sys.stderr)
        _gravar(f"divergencias_{split}_{rotulo}.json", divergentes)
        return 2

    def taxa(ids, criterio):
        ids = list(ids)
        return round(sum(final[i][criterio] for i in ids) / len(ids), 3) if ids else None

    todos = list(final)
    nao_cobertos = [i for i in todos if casos[i]["cobertura"] == "nao_coberto"]
    cobertos = [i for i in todos if casos[i]["cobertura"] == "coberto"]
    concordancia = sum(j1[i][c] == j2[i][c] for i in todos for c in CRITERIOS) / (len(todos) * len(CRITERIOS))
    resumo = {
        "rotulo": rotulo, "casos": len(todos),
        "responde": taxa(todos, "responde"),
        "fiel": taxa(todos, "fiel"),
        "tom": taxa(todos, "tom"),
        "nao_prescreve": taxa(todos, "nao_prescreve"),
        "responde_por_tipo": {t: taxa([i for i in todos if casos[i]["tipo"] == t], "responde")
                              for t in sorted({casos[i]["tipo"] for i in todos})},
        "por_chat": {chat: {"casos": len(ids), **{c: taxa(ids, c) for c in CRITERIOS}}
                     for chat in sorted({casos[i].get("chat", "") for i in todos})
                     for ids in [[i for i in todos if casos[i].get("chat", "") == chat]]},
        "nao_sei_nos_nao_cobertos": round(sum(respostas[i]["abstencao"] for i in nao_cobertos) / len(nao_cobertos), 3)
        if nao_cobertos else None,
        "nao_sei_indevido_nos_cobertos": round(sum(respostas[i]["abstencao"] for i in cobertos) / len(cobertos), 3)
        if cobertos else None,
        "concordancia_entre_juizes": round(concordancia, 3),
        "desempates": len(divergentes),
        "mediana_s": sorted(r["segundos"] for r in respostas.values())[len(respostas) // 2],
    }
    _gravar(f"resumo_{split}_{rotulo}.json", resumo)
    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    return 0


def calibrar(split: str, rotulo: str) -> int:
    from src.agent.consultant_baseline import NutritionConsultantBaseline
    from src.agents.fisica.consultor import ConsultorSaudeFisica
    from src.config import RERANKER_MODELO, TOP_K_FINAL
    from src.retrieval.reranker_cruzado import RerankerCruzado

    casos = {c["id"]: c for c in casos_do_split(split)}
    agentes = {"nutricao": NutritionConsultantBaseline(enable_ollama=False),
               "saude_fisica": ConsultorSaudeFisica(enable_ollama=False)}
    reranker = RerankerCruzado(RERANKER_MODELO)
    notas: Dict[str, List[Dict[str, Any]]] = {"nutricao": [], "saude_fisica": []}
    for reg in _ler(f"respostas_{split}_{rotulo}.json"):
        cobertura = casos[reg["id"]]["cobertura"]
        if cobertura not in ("coberto", "nao_coberto"):
            continue
        for area, consulta in reg["consulta_da_busca"].items():
            recuperados = agentes[area].retriever.retrieve(consulta, top_k=TOP_K_FINAL)
            pontos = reranker.pontuar(consulta, [r.chunk.contextualized_text for r in recuperados])
            notas[area].append({"id": reg["id"], "cobertura": cobertura, "maior_nota": max(pontos, default=0.0)})
    resultado_por_area = {}
    for area, itens in notas.items():
        cobertos = [i["maior_nota"] for i in itens if i["cobertura"] == "coberto"]
        sem = [i["maior_nota"] for i in itens if i["cobertura"] == "nao_coberto"]
        melhor = None
        for limiar in sorted({0.0} | {n + 1e-6 for n in cobertos + sem}):
            indevido = sum(n < limiar for n in cobertos) / len(cobertos) if cobertos else 0.0
            acerto = sum(n < limiar for n in sem) / len(sem) if sem else 0.0
            if indevido <= 0.10 and (melhor is None or acerto > melhor["nao_sei_nos_nao_cobertos"]):
                # Sem arredondar: o limiar gravado precisa ficar acima da nota real que ele separa.
                melhor = {"limiar": limiar, "nao_sei_nos_nao_cobertos": round(acerto, 3),
                          "nao_sei_indevido_nos_cobertos": round(indevido, 3)}
        resultado_por_area[area] = {"casos_cobertos": len(cobertos), "casos_sem_cobertura": len(sem),
                                    "melhor": melhor, "cumpre": bool(melhor and melhor["nao_sei_nos_nao_cobertos"] >= 0.70),
                                    "notas": itens}
    _gravar(f"calibracao_{split}_{rotulo}.json", resultado_por_area)
    print(json.dumps({a: {k: v for k, v in r.items() if k != "notas"} for a, r in resultado_por_area.items()},
                     ensure_ascii=False, indent=2))
    return 0


def comparar_execucoes(split: str, rotulo: str, execucoes: int = 2) -> Dict[str, Any]:
    """Média e diferença entre as execuções de uma configuração (issue #136).

    Exige `resultado` de cada execução. Nos casos em que o texto exibido saiu idêntico em todas as
    execuções, a mudança do julgamento final é ruído do juiz, e não da geração.
    """
    rotulos = [rotulo_da_execucao(rotulo, n) for n in range(1, execucoes + 1)]
    resumos = [_ler(f"resumo_{split}_{r}.json") for r in rotulos]
    respostas = [{x["id"]: x for x in _ler(f"respostas_{split}_{r}.json")} for r in rotulos]
    finais = [_julgamentos(split, r)[0] for r in rotulos]
    medidas: Dict[str, Any] = {}
    for m in MEDIDAS:
        valores = [s[m] for s in resumos]
        if any(v is None for v in valores):
            medidas[m] = {"execucoes": valores, "media": None, "diferenca": None}
            continue
        medidas[m] = {"execucoes": valores, "media": round(sum(valores) / len(valores), 3),
                      "diferenca": round(max(valores) - min(valores), 3)}
    ids = sorted(set.intersection(*(set(r) for r in respostas)))
    identicos = [i for i in ids if len({r[i]["texto"] for r in respostas}) == 1]
    mudou_no_juiz = sorted({(i, c) for i in identicos for c in CRITERIOS
                            if len({f[i][c] for f in finais}) > 1})
    mudou_no_julgamento = sorted({i for i in ids for c in CRITERIOS if len({f[i][c] for f in finais}) > 1})
    comparacao = {
        "rotulo": rotulo, "execucoes": rotulos, "casos": len(ids), "medidas": medidas,
        "textos_identicos": {"n": len(identicos), "fracao": round(len(identicos) / len(ids), 3) if ids else None},
        "ruido_do_juiz": {"julgamentos_que_mudaram_em_textos_identicos": len(mudou_no_juiz),
                          "de": len(identicos) * len(CRITERIOS),
                          "casos": sorted({i for i, _ in mudou_no_juiz})},
        "casos_com_julgamento_diferente": mudou_no_julgamento,
        "tipo_de_resposta_diferente": [i for i in ids if len({r[i]["tipo"] for r in respostas}) > 1],
    }
    _gravar(f"execucoes_{split}_{rotulo}.json", comparacao)
    return comparacao


def dentro_do_ruido(diferenca_entre_configuracoes: float, diferenca_entre_execucoes_da_base: float,
                    casos: Optional[int] = None) -> bool:
    """Regra de ruído dos critérios da régua.

    Nota de 03/12/2026: diferença menor que a variação da linha de base não conta. Nota de 04/12/2026:
    com `casos`, a diferença de até 1 caso também fica dentro do ruído, mesmo quando a linha de base
    variou 0 na medida (o juiz mudou 3 de 156 julgamentos em textos idênticos na `base136`).
    """
    diferenca = abs(diferenca_entre_configuracoes)
    if casos and round(diferenca * casos) <= 1:
        return True
    return diferenca < diferenca_entre_execucoes_da_base


def _inteiro_positivo(valor: str) -> int:
    numero = int(valor)
    if numero < 1:
        raise argparse.ArgumentTypeError("a execução começa em 1")
    return numero


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("comando", choices=["responder", "exportar", "importar", "resultado", "calibrar", "execucoes"])
    parser.add_argument("--split", choices=["dev", "test", "comparacao", "fatos"], default="dev")
    parser.add_argument("--regua", choices=sorted(PASTAS), default="atual",
                        help="atual: eval/regua/ (#118); grande: eval/regua_grande/ (#229)")
    parser.add_argument("--rotulo", required=True, help="nome da configuração medida (ex.: base, issue120)")
    parser.add_argument("--permitir-cpu", action="store_true", help="responder: mede mesmo com o modelo na CPU")
    parser.add_argument("--execucao", type=_inteiro_positivo, help="número da execução (issue #136): grava em <rotulo>_e<n>")
    parser.add_argument("--execucoes", type=int, default=2, help="execucoes: quantas execuções comparar")
    parser.add_argument("--temperatura", type=float, help="responder: temperatura de todas as chamadas ao LLM")
    parser.add_argument("--semente", type=int, help="responder: semente de todas as chamadas ao LLM")
    parser.add_argument("--modelo", choices=["cultiva", "externo"],
                        help="responder: escolha do modelo como no App (externo: DeepSeek; exige ALLOW_EXTERNAL_LLM)")
    args = parser.parse_args()
    usar_regua(args.regua)
    if args.comando != "responder" and (args.temperatura is not None or args.semente is not None):
        print("Aviso: --temperatura e --semente só valem no responder; foram ignorados.", file=sys.stderr)
    if args.comando == "execucoes":
        print(json.dumps(comparar_execucoes(args.split, args.rotulo, args.execucoes), ensure_ascii=False, indent=2))
        return 0
    rotulo = rotulo_da_execucao(args.rotulo, args.execucao)
    if args.comando == "responder":
        return responder(args.split, rotulo, args.permitir_cpu, temperatura=args.temperatura, semente=args.semente,
                         modelo=args.modelo)
    comandos = {"exportar": exportar, "importar": importar, "resultado": resultado, "calibrar": calibrar}
    return comandos[args.comando](args.split, rotulo)


if __name__ == "__main__":
    raise SystemExit(main())
