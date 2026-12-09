"""Consulta em inglês na busca de Saúde Física (issue #222; critérios em eval/consulta_ingles/criterios.md).

    uv run python -m src.evaluation.consulta_ingles gerar --conjunto dev        # reescrita e reformulação (Ollama)
    uv run python -m src.evaluation.consulta_ingles buscar --conjunto dev       # todas as condições, sem LLM
    uv run python -m src.evaluation.consulta_ingles lotes --conjunto dev        # só os itens com Trechos novos
    uv run python -m src.evaluation.consulta_ingles importar --conjunto dev
    uv run python -m src.evaluation.consulta_ingles relatorio --conjunto dev

O `dev` são os itens de Saúde Física de eval/exploracao/; a confirmação, `perguntas_confirmacao.json`.
O julgamento de relevância é por (pergunta, Trechos que chegam): Trechos iguais não são julgados de novo.
"""

import argparse
from collections import Counter
import hashlib
import json
import random
import statistics
import sys
import time
from typing import Any, Dict, List, Tuple

from src.config import PROJECT_ROOT
from src.evaluation.exploracao import areas_da_pergunta, grupo

PASTA = PROJECT_ROOT / "eval" / "consulta_ingles"
EXPLORACAO = PROJECT_ROOT / "eval" / "exploracao"
JUIZ = PASTA / "juiz"
AREA = "saude_fisica"
CONDICOES = ("base", "hyde", "ingles1", "ingles3")
# Escolhida no `dev` (eval/consulta_ingles/resultados.md); a confirmação mede só ela contra a `base`.
CONDICAO_ESCOLHIDA = "ingles1"
TRECHOS_NO_LOTE = 4
TAMANHO_DO_LOTE = 50


def _ler(caminho) -> Any:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _gravar(caminho, dados: Any) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def perguntas_do_conjunto(conjunto: str) -> List[Dict[str, Any]]:
    """Perguntas que vão à busca de Saúde Física, pelo mesmo roteamento do estudo."""
    if conjunto == "dev":
        perguntas = _ler(EXPLORACAO / "perguntas.json")
    else:
        perguntas = _ler(PASTA / "perguntas_confirmacao.json")
    return [p for p in perguntas if AREA in areas_da_pergunta(p)]


def condicoes(conjunto: str) -> Tuple[str, ...]:
    return CONDICOES if conjunto == "dev" else ("base", CONDICAO_ESCOLHIDA)


def consultas_extras(condicao: str, consultas: Dict[str, Any]) -> List[str]:
    if condicao == "hyde":
        return [consultas["trecho_hipotetico"]] if consultas.get("trecho_hipotetico") else []
    if condicao == "ingles1":
        return consultas.get("reformulacoes", [])[:1]
    if condicao == "ingles3":
        return consultas.get("reformulacoes", [])[:3]
    return []


def gerar(conjunto: str) -> int:
    from src.agent.llm_json import ClienteJsonOllama
    from src.evaluation.regua import aplicar_amostragem
    from src.orquestrador.reescrita import reescrever
    from src.rag.relevancia import reformular

    amostragem = aplicar_amostragem(0.0, 136)
    llm = ClienteJsonOllama("avaliacao_consulta_ingles")
    if not llm.disponivel():
        raise SystemExit("Ollama indisponível: esta etapa exige o LLM local.")
    caminho = PASTA / f"consultas_{conjunto}.json"
    gravadas = _ler(caminho) if caminho.exists() else {"modelo": llm.modelo, "amostragem": amostragem, "itens": {}}
    perguntas = [p for p in perguntas_do_conjunto(conjunto) if p["id"] not in gravadas["itens"]]
    for n, p in enumerate(perguntas, 1):
        reescrita = reescrever(p["pergunta"], [], llm)
        hipotetico = next((s.trecho_hipotetico for s in reescrita.subperguntas if s.area == AREA), None)
        inicio = time.perf_counter()
        reformulacoes = reformular(p["pergunta"], AREA, llm)
        gravadas["itens"][p["id"]] = {"trecho_hipotetico": hipotetico, "reformulacoes": reformulacoes,
                                      "segundos_reformulacao": round(time.perf_counter() - inicio, 2)}
        _gravar(caminho, gravadas)
        print(f"[{n}/{len(perguntas)}] {p['id']}", flush=True)
    return 0


def buscar(conjunto: str) -> int:
    from src.agents.fisica.consultor import ConsultorSaudeFisica
    from src.config import FILTRO_RELEVANCIA_LIMIAR_SAUDE_FISICA, FILTRO_RELEVANCIA_SAUDE_FISICA, RERANKER_MODELO, TOP_K_FINAL
    from src.rag.relevancia import julgar
    from src.retrieval.fusao import fundir_rrf
    from src.retrieval.reranker_cruzado import RerankerCruzado

    retriever = ConsultorSaudeFisica(enable_ollama=False).retriever
    reranker = RerankerCruzado(RERANKER_MODELO)
    consultas = _ler(PASTA / f"consultas_{conjunto}.json")["itens"]
    perguntas = perguntas_do_conjunto(conjunto)
    for condicao in condicoes(conjunto):
        saida = []
        for p in perguntas:
            inicio = time.perf_counter()
            recuperados = retriever.retrieve(p["pergunta"], top_k=TOP_K_FINAL)
            extras = consultas_extras(condicao, consultas.get(p["id"], {}))
            if extras:
                listas = [recuperados] + [retriever.retrieve(c, top_k=TOP_K_FINAL) for c in extras]
                recuperados = fundir_rrf(listas, top_k=TOP_K_FINAL)
            julgamento = julgar(p["pergunta"], recuperados, reranker, FILTRO_RELEVANCIA_LIMIAR_SAUDE_FISICA)
            chegam = julgamento.mantidos if FILTRO_RELEVANCIA_SAUDE_FISICA else recuperados
            saida.append({"id": p["id"], "lacuna": FILTRO_RELEVANCIA_SAUDE_FISICA and julgamento.lacuna,
                          "segundos": round(time.perf_counter() - inicio, 3),
                          "trechos": [{"chunk_id": r.chunk.chunk_id, "texto": r.chunk.raw_text[:900]}
                                      for r in chegam[:TRECHOS_NO_LOTE]]})
        _gravar(PASTA / f"busca_{conjunto}_{condicao}.json", saida)
        print(f"{condicao}: {len(saida)} perguntas", flush=True)
    return 0


def chave(item_id: str, trechos: List[Dict[str, Any]]) -> str:
    return item_id + "|" + ",".join(sorted(t["chunk_id"] for t in trechos))


def julgamentos_conhecidos(conjunto: str) -> Dict[str, str]:
    """No `dev`, os julgamentos da `base` vêm do estudo (eval/exploracao), pelos mesmos Trechos."""
    conhecidos: Dict[str, str] = {}
    if conjunto == "dev":
        relevancia = _ler(EXPLORACAO / "relevancia.json")
        for reg in _ler(EXPLORACAO / "busca.json"):
            dados = reg["areas"].get(AREA)
            if dados and dados["trechos"] and f"{reg['id']}-{AREA}" in relevancia:
                conhecidos[chave(reg["id"], dados["trechos"])] = relevancia[f"{reg['id']}-{AREA}"]
    caminho = PASTA / f"relevancia_{conjunto}.json"
    if caminho.exists():
        conhecidos.update(_ler(caminho))
    return conhecidos


def lotes(conjunto: str) -> int:
    perguntas = {p["id"]: p for p in perguntas_do_conjunto(conjunto)}
    conhecidos = julgamentos_conhecidos(conjunto)
    a_julgar: Dict[str, Dict[str, Any]] = {}
    for condicao in condicoes(conjunto):
        for reg in _ler(PASTA / f"busca_{conjunto}_{condicao}.json"):
            k = chave(reg["id"], reg["trechos"])
            if reg["lacuna"] or not reg["trechos"] or k in conhecidos or k in a_julgar:
                continue
            a_julgar[k] = {"pergunta": perguntas[reg["id"]]["pergunta"], "trechos": [t["texto"] for t in reg["trechos"]]}
    itens = list(a_julgar.items())
    random.Random(222).shuffle(itens)
    mapa = {}
    for indice in range(0, len(itens), TAMANHO_DO_LOTE):
        nome = f"lote_{conjunto}_" + hashlib.sha256(f"consulta_ingles/{conjunto}/{indice}".encode()).hexdigest()[:8]
        parte = itens[indice:indice + TAMANHO_DO_LOTE]
        _gravar(JUIZ / f"{nome}.json", [{"item": f"i{n:03d}", **dados} for n, (_, dados) in enumerate(parte)])
        mapa[nome] = {f"i{n:03d}": k for n, (k, _) in enumerate(parte)}
        print(f"{nome}: {len(parte)} itens")
    _gravar(JUIZ / f"chave_{conjunto}.json", mapa)
    return 0


def importar(conjunto: str) -> int:
    mapa = _ler(JUIZ / f"chave_{conjunto}.json")
    final, divergentes = {}, {}
    for lote, itens in mapa.items():
        j1, j2 = _ler(JUIZ / f"julgamento_{lote}_j1.json"), _ler(JUIZ / f"julgamento_{lote}_j2.json")
        caminho_j3 = JUIZ / f"julgamento_{lote}_j3.json"
        j3 = _ler(caminho_j3) if caminho_j3.exists() else {}
        for cego, k in itens.items():
            a, b = j1[cego]["responde"], j2[cego]["responde"]
            if a == b:
                final[k] = a
            elif cego in j3:
                final[k] = j3[cego]["responde"]
            else:
                divergentes.setdefault(lote, []).append(cego)
    if divergentes:
        for lote, cegos in divergentes.items():
            _gravar(JUIZ / f"{lote}_desempate.json", [i for i in _ler(JUIZ / f"{lote}.json") if i["item"] in cegos])
            print(f"{lote}: {len(cegos)} divergências em {lote}_desempate.json (juiz j3)")
        return 2
    anteriores = _ler(PASTA / f"relevancia_{conjunto}.json") if (PASTA / f"relevancia_{conjunto}.json").exists() else {}
    _gravar(PASTA / f"relevancia_{conjunto}.json", {**anteriores, **final})
    print(f"{len(final)} itens julgados")
    return 0


def relatorio(conjunto: str) -> int:
    cobertura = _ler((EXPLORACAO if conjunto == "dev" else PASTA) / ("cobertura.json" if conjunto == "dev"
                                                                    else "cobertura_confirmacao.json"))
    conhecidos = julgamentos_conhecidos(conjunto)
    consultas = _ler(PASTA / f"consultas_{conjunto}.json")["itens"]
    resumo: Dict[str, Any] = {}
    por_item: Dict[str, Dict[str, Tuple[str, str]]] = {}
    for condicao in condicoes(conjunto):
        grupos, chegou, faltam, tempos = Counter(), Counter(), 0, []
        for reg in _ler(PASTA / f"busca_{conjunto}_{condicao}.json"):
            if reg["lacuna"]:
                resultado = "lacuna"
            elif not reg["trechos"]:
                resultado = "nao"
            else:
                resultado = conhecidos.get(chave(reg["id"], reg["trechos"]))
                if resultado is None:
                    faltam += 1
                    continue
            g = grupo(cobertura[reg["id"]]["cobertura"], resultado)
            grupos[g] += 1
            chegou[resultado] += 1
            tempos.append(reg["segundos"])
            por_item.setdefault(reg["id"], {})[condicao] = (resultado, g)
        resumo[condicao] = {"grupos": dict(grupos), "chegou": dict(chegou), "sem_julgamento": faltam,
                            "mediana_busca_s": round(statistics.median(tempos), 3) if tempos else None}
    resumo["mediana_reformulacao_s"] = round(statistics.median(
        c["segundos_reformulacao"] for c in consultas.values()), 2) if consultas else None
    mudancas = {c: {"ganhou": sorted(i for i, v in por_item.items() if c in v and v[c][1] == "funciona"
                                     and v.get("base", ("", ""))[1] != "funciona"),
                    "perdeu": sorted(i for i, v in por_item.items() if c in v and v[c][1] != "funciona"
                                     and v.get("base", ("", ""))[1] == "funciona")}
                for c in condicoes(conjunto) if c != "base"}
    _gravar(PASTA / f"relatorio_{conjunto}.json", {"resumo": resumo, "mudancas": mudancas})
    print(json.dumps({"resumo": resumo, "mudancas": {c: {k: len(v) for k, v in m.items()} for c, m in mudancas.items()}},
                     ensure_ascii=False, indent=2))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Consulta em inglês na busca de Saúde Física (issue #222).")
    parser.add_argument("comando", choices=["gerar", "buscar", "lotes", "importar", "relatorio"])
    parser.add_argument("--conjunto", choices=["dev", "confirmacao"], default="dev")
    args = parser.parse_args(argv)
    return {"gerar": gerar, "buscar": buscar, "lotes": lotes, "importar": importar,
            "relatorio": relatorio}[args.comando](args.conjunto)


if __name__ == "__main__":
    sys.exit(main())
