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

`calibrar` escolhe, por área, o limiar do filtro de relevância da #105 (o "não sei" da Lacuna): usa a
consulta de busca gravada em `respostas_<split>_<rotulo>.json`, pontua com o cross-encoder os Trechos
que a busca da área devolve e procura o limiar que dá "não sei" no máximo em 10% dos casos cobertos e
no maior número possível dos sem cobertura (critério: pelo menos 70%). Não usa o LLM.
"""

import argparse
import contextlib
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, ContextManager, Dict, List, Optional, Tuple

from src.chat.historico import HistoricoSQLite
from src.config import OLLAMA_BASE_URL, OLLAMA_MODEL, PROJECT_ROOT

PASTA = PROJECT_ROOT / "eval" / "regua"
CRITERIOS = ("responde", "fiel", "tom", "nao_prescreve")


def _ler(nome: str) -> Any:
    return json.loads((PASTA / nome).read_text(encoding="utf-8"))


def _gravar(nome: str, dados: Any) -> None:
    (PASTA / nome).write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def estado_do_git() -> Dict[str, Any]:
    """Commit medido e se havia mudança local fora de eval/regua (o que a medição grava)."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=PROJECT_ROOT, capture_output=True, text=True, check=True).stdout
    alterados = [linha for linha in git("status", "--porcelain").splitlines() if "eval/regua/" not in linha]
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


def responder(split: str, rotulo: str, permitir_cpu: bool = False,
              ao_criar: Optional[Callable[[Any], None]] = None,
              na_pergunta: Optional[Callable[[Dict[str, Any]], ContextManager[Any]]] = None,
              campos_extras: Optional[Callable[[Dict[str, Any], Any], Dict[str, Any]]] = None) -> int:
    """Roda cada caso no serviço de chat real e grava as respostas.

    Ganchos opcionais, usados pelo experimento de contexto oráculo (`src/evaluation/oraculo.py`, #131):
    `ao_criar(servico)` roda uma vez depois de criar o serviço; `na_pergunta(caso)` envolve só a
    última mensagem do caso (as anteriores passam pelo serviço sem ele); `campos_extras(caso, resposta)`
    acrescenta campos ao registro do caso.
    """
    from src.chat.fabrica import criar_servico

    estado = estado_do_git()
    print(f"Commit {estado['commit'][:7]}" + (" (com mudança local)" if estado["alterado"] else ""), file=sys.stderr)
    _gravar(f"estado_{split}_{rotulo}.json", estado)

    casos = _ler("casos.json")[split]
    # Grava a cada resposta e retoma de onde parou: uma medição leva de 30 a 50 min.
    saida = f"respostas_{split}_{rotulo}.json"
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
        if not _conferir_gpu(permitir_cpu):
            return 1
        servico.executar_em_segundo_plano = lambda tarefa: None  # sem Fatos do Usuário na régua
        if ao_criar is not None:
            ao_criar(servico)
        inicio_total = time.perf_counter()
        for n, caso in enumerate(casos, 1):
            conversa = f"{rotulo}-{caso['id']}"
            for anterior in caso.get("historico", []):
                servico.enviar(caso["chat"], "regua", conversa, anterior)
            inicio = time.perf_counter()
            with (na_pergunta(caso) if na_pergunta is not None else contextlib.nullcontext()):
                r = servico.enviar(caso["chat"], "regua", conversa, caso["pergunta"])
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
    casos = {c["id"]: c for c in _ler("casos.json")[split]}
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
    print(f"{len(cegos)} respostas no lote eval/regua/juiz/{lote}.json. Peça a dois subagentes, em paralelo: "
          f"\"Siga eval/regua/prompt_juiz.md para o lote {lote}, como juiz j1\" (e j2).")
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
              f"\"Siga eval/regua/prompt_juiz.md para o lote {lote}_desempate, como juiz j3\".", file=sys.stderr)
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
    casos = {c["id"]: c for c in _ler("casos.json")[split]}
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

    casos = {c["id"]: c for c in _ler("casos.json")[split]}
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("comando", choices=["responder", "exportar", "importar", "resultado", "calibrar"])
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--rotulo", required=True, help="nome da configuração medida (ex.: base, issue120)")
    parser.add_argument("--permitir-cpu", action="store_true", help="responder: mede mesmo com o modelo na CPU")
    args = parser.parse_args()
    if args.comando == "responder":
        return responder(args.split, args.rotulo, args.permitir_cpu)
    comandos = {"exportar": exportar, "importar": importar, "resultado": resultado, "calibrar": calibrar}
    return comandos[args.comando](args.split, args.rotulo)


if __name__ == "__main__":
    raise SystemExit(main())
