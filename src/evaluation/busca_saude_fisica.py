"""Combinações da busca de Saúde Física (issue #228; critérios em eval/busca_saude_fisica/criterios.md).

    uv run python -m src.evaluation.busca_saude_fisica gerar --conjunto dev       # reescrita e reformulação (Ollama)
    uv run python -m src.evaluation.busca_saude_fisica buscar --conjunto dev      # todas as condições, sem LLM
    uv run python -m src.evaluation.busca_saude_fisica lotes --conjunto dev       # pares (pergunta, Trecho) novos
    uv run python -m src.evaluation.busca_saude_fisica importar --conjunto dev
    uv run python -m src.evaluation.busca_saude_fisica relatorio --conjunto dev   # limiar por condição e regras

A busca é montada pelo módulo do produto (`src/retrieval/busca_saude_fisica.py`). Cada Trecho do top-4 é
julgado uma vez, sozinho, para o mesmo julgamento servir a todas as condições e a todos os limiares; o que
chega à síntese recebe o melhor julgamento entre os Trechos que passam no filtro.
"""

import argparse
from collections import Counter
import hashlib
import json
import random
import statistics
import sys
import time
from typing import Any, Dict, List, Optional

from src.config import PROJECT_ROOT
from src.evaluation.exploracao import areas_da_pergunta, grupo
from src.retrieval.busca_saude_fisica import BuscaSaudeFisica, pergunta_da_busca

PASTA = PROJECT_ROOT / "eval" / "busca_saude_fisica"
EXPLORACAO = PROJECT_ROOT / "eval" / "exploracao"
JUIZ = PASTA / "juiz"
AREA = "saude_fisica"
CONDICOES: Dict[str, BuscaSaudeFisica] = {
    "base": BuscaSaudeFisica(hyde=False, ingles=False, glossario=False, glossario_no_filtro=False),
    "glossario": BuscaSaudeFisica(hyde=False, ingles=False, glossario=True, glossario_no_filtro=False),
    "ingles": BuscaSaudeFisica(hyde=False, ingles=True, glossario=False, glossario_no_filtro=False),
    "hyde": BuscaSaudeFisica(hyde=True, ingles=False, glossario=False, glossario_no_filtro=False),
    "glossario+ingles": BuscaSaudeFisica(hyde=False, ingles=True, glossario=True, glossario_no_filtro=False),
    "glossario+hyde": BuscaSaudeFisica(hyde=True, ingles=False, glossario=True, glossario_no_filtro=False),
}
# Ordem de custo da regra 4 (o glossário não usa LLM; o HyDE vem da reescrita que já existe).
CUSTO = ["base", "glossario", "hyde", "glossario+hyde", "ingles", "glossario+ingles"]
GRADE = [round(0.02 + 0.01 * i, 2) for i in range(29)]  # 0,02 a 0,30
TOP_K = 4
TAMANHO_DO_LOTE = 60
ORDEM = {"sim": 2, "parcial": 1, "nao": 0}


def _ler(caminho) -> Any:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _gravar(caminho, dados: Any) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def perguntas_do_conjunto(conjunto: str) -> List[Dict[str, Any]]:
    """Perguntas que vão à busca de Saúde Física, pelo mesmo roteamento do estudo de exploração."""
    perguntas = _ler(EXPLORACAO / "perguntas.json") if conjunto == "dev" else _ler(PASTA / "perguntas_confirmacao.json")
    return [p for p in perguntas if AREA in areas_da_pergunta(p)]


def cobertura_do_conjunto(conjunto: str) -> Dict[str, Dict[str, Any]]:
    return _ler(EXPLORACAO / "cobertura.json") if conjunto == "dev" else _ler(PASTA / "cobertura_confirmacao.json")


def entradas_da_busca(pergunta: str, consulta: Dict[str, Any], busca: BuscaSaudeFisica):
    """(consulta principal, extras, consulta do filtro), as mesmas do chat numa conversa sem Histórico.
    Consultas geradas antes de `varias_areas` valem como de uma área só: a frase da pessoa."""
    principal = pergunta_da_busca(pergunta, consulta["subpergunta"], consulta.get("varias_areas", False), False)
    extras = busca.consultas_extras(principal, consulta["subpergunta"], consulta["pergunta_completa"],
                                    consulta["trecho_hipotetico"], None, consulta_ingles_pronta=consulta["ingles"])
    return principal, extras, busca.consulta_do_filtro(principal)


def gerar(conjunto: str) -> int:
    """Reescrita (com a intenção, como no produto) e reformulação de cada pergunta, gravadas uma vez."""
    from src.agent.llm_json import ClienteJsonOllama
    from src.evaluation.regua import aplicar_amostragem
    from src.guardrails.pii import mascarar_dados_pessoais
    from src.orquestrador.reescrita import reescrever
    from src.retrieval.busca_saude_fisica import consulta_em_ingles

    amostragem = aplicar_amostragem(0.0, 136)
    llm = ClienteJsonOllama("avaliacao_busca_saude_fisica")
    if not llm.disponivel():
        raise SystemExit("Ollama indisponível: esta etapa exige o LLM local.")
    caminho = PASTA / f"consultas_{conjunto}.json"
    gravadas = _ler(caminho) if caminho.exists() else {"modelo": llm.modelo, "amostragem": amostragem, "itens": {}}
    perguntas = [p for p in perguntas_do_conjunto(conjunto) if p["id"] not in gravadas["itens"]]
    for n, p in enumerate(perguntas, 1):
        inicio = time.perf_counter()
        reescrita = reescrever(mascarar_dados_pessoais(p["pergunta"]), [], llm, com_intencao=True)
        segundos_reescrita = time.perf_counter() - inicio
        sub = next((s for s in reescrita.subperguntas if s.area == AREA), None)
        varias_areas = len(reescrita.subperguntas) > 1
        texto_da_sub = sub.texto if sub else p["pergunta"]
        inicio = time.perf_counter()
        ingles = consulta_em_ingles(pergunta_da_busca(p["pergunta"], texto_da_sub, varias_areas, False), llm)
        gravadas["itens"][p["id"]] = {
            "subpergunta": texto_da_sub,
            "varias_areas": varias_areas,
            "pergunta_completa": reescrita.pergunta_completa,
            "trecho_hipotetico": sub.trecho_hipotetico if sub else None,
            "ingles": ingles,
            "segundos_reescrita": round(segundos_reescrita, 2),
            "segundos_ingles": round(time.perf_counter() - inicio, 2),
        }
        _gravar(caminho, gravadas)
        print(f"[{n}/{len(perguntas)}] {p['id']}", flush=True)
    return 0


def buscar(conjunto: str) -> int:
    """Top-4 de cada condição, com a nota do cross-encoder contra o que o filtro julga (sem limiar)."""
    from src.agents.fisica.consultor import ConsultorSaudeFisica
    from src.config import RERANKER_MODELO
    from src.retrieval.fusao import fundir_rrf
    from src.retrieval.reranker_cruzado import RerankerCruzado

    retriever = ConsultorSaudeFisica(enable_ollama=False, glossario_academia=False).retriever
    reranker = RerankerCruzado(RERANKER_MODELO)
    consultas = _ler(PASTA / f"consultas_{conjunto}.json")["itens"]
    perguntas = perguntas_do_conjunto(conjunto)
    for nome, busca in CONDICOES.items():
        retriever.expansao_consulta = busca.expansao()
        saida = []
        for p in perguntas:
            c = consultas[p["id"]]
            inicio = time.perf_counter()
            principal, extras, filtro = entradas_da_busca(p["pergunta"], c, busca)
            recuperados = retriever.retrieve(principal, top_k=TOP_K)
            if extras:
                listas = [recuperados] + [retriever.retrieve(e, top_k=TOP_K) for e in extras]
                recuperados = fundir_rrf(listas, top_k=TOP_K)
            notas = reranker.pontuar(filtro, [r.chunk.contextualized_text for r in recuperados],
                                     [r.chunk.chunk_id for r in recuperados])
            saida.append({"id": p["id"], "extras": extras, "segundos": round(time.perf_counter() - inicio, 3),
                          "trechos": [{"chunk_id": r.chunk.chunk_id, "nota": round(float(n), 6),
                                       "texto": r.chunk.raw_text} for r, n in zip(recuperados, notas)]})
        _gravar(PASTA / f"busca_{conjunto}_{nome.replace('+', '_')}.json", saida)
        print(f"{nome}: {len(saida)} perguntas", flush=True)
    return 0


def _chave(item_id: str, chunk_id: str) -> str:
    return f"{item_id}|{chunk_id}"


def _buscas(conjunto: str) -> Dict[str, List[Dict[str, Any]]]:
    return {nome: _ler(PASTA / f"busca_{conjunto}_{nome.replace('+', '_')}.json") for nome in CONDICOES}


def _julgados(conjunto: str) -> Dict[str, str]:
    caminho = PASTA / f"relevancia_{conjunto}.json"
    return _ler(caminho) if caminho.exists() else {}


def lotes(conjunto: str) -> int:
    perguntas = {p["id"]: p["pergunta"] for p in perguntas_do_conjunto(conjunto)}
    julgados = _julgados(conjunto)
    pares: Dict[str, Dict[str, str]] = {}
    for registros in _buscas(conjunto).values():
        for reg in registros:
            for t in reg["trechos"]:
                k = _chave(reg["id"], t["chunk_id"])
                if k not in julgados and k not in pares:
                    pares[k] = {"pergunta": perguntas[reg["id"]], "trecho": t["texto"][:1500]}
    itens = sorted(pares.items())
    random.Random(228).shuffle(itens)
    mapa = {}
    for indice in range(0, len(itens), TAMANHO_DO_LOTE):
        nome = f"lote_{conjunto}_" + hashlib.sha256(f"busca_sf/{conjunto}/{indice}".encode()).hexdigest()[:8]
        parte = itens[indice:indice + TAMANHO_DO_LOTE]
        _gravar(JUIZ / f"{nome}.json", [{"item": f"i{n:03d}", **dados} for n, (_, dados) in enumerate(parte)])
        mapa[nome] = {f"i{n:03d}": k for n, (k, _) in enumerate(parte)}
        print(f"{nome}: {len(parte)} pares")
    _gravar(JUIZ / f"chave_{conjunto}.json", mapa)
    print(f"{len(itens)} pares a julgar em {len(mapa)} lotes")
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
    _gravar(PASTA / f"relevancia_{conjunto}.json", {**_julgados(conjunto), **final})
    print(f"{len(final)} pares julgados")
    return 0


def resultado_com_limiar(registros: List[Dict[str, Any]], julgados: Dict[str, str],
                         cobertura: Dict[str, Dict[str, Any]], limiar: float) -> Dict[str, Any]:
    """Grupos e o que chega à síntese com este limiar; par sem julgamento conta à parte."""
    grupos, chegou, faltam, por_item = Counter(), Counter(), 0, {}
    for reg in registros:
        mantidos = [t for t in reg["trechos"] if t["nota"] >= limiar]
        if not mantidos:
            resultado: Optional[str] = "lacuna"
        else:
            notas = [julgados.get(_chave(reg["id"], t["chunk_id"])) for t in mantidos]
            if any(n is None for n in notas):
                faltam += 1
                continue
            resultado = max(notas, key=lambda n: ORDEM[n])
        g = grupo(cobertura[reg["id"]]["cobertura"], resultado)
        grupos[g] += 1
        chegou[resultado] += 1
        por_item[reg["id"]] = g
    return {"grupos": dict(grupos), "chegou": dict(chegou), "sem_julgamento": faltam, "por_item": por_item}


def calibrar(registros, julgados, cobertura, piso_nao_sei: int) -> float:
    """Maior `funciona` com o "não sei" correto no piso; no empate, o limiar mais alto."""
    melhor, melhor_funciona = None, -1
    for limiar in GRADE:
        r = resultado_com_limiar(registros, julgados, cobertura, limiar)
        funciona = r["grupos"].get("funciona", 0)
        if r["grupos"].get("nao_sei_correto", 0) >= piso_nao_sei and funciona >= melhor_funciona:
            melhor, melhor_funciona = limiar, funciona
    return melhor if melhor is not None else GRADE[-1]


def relatorio(conjunto: str) -> int:
    from src.config import FILTRO_RELEVANCIA_LIMIAR_SAUDE_FISICA

    julgados = _julgados(conjunto)
    cobertura = cobertura_do_conjunto(conjunto)
    buscas = _buscas(conjunto)
    consultas = _ler(PASTA / f"consultas_{conjunto}.json")["itens"]
    base_atual = resultado_com_limiar(buscas["base"], julgados, cobertura, FILTRO_RELEVANCIA_LIMIAR_SAUDE_FISICA)
    piso = base_atual["grupos"].get("nao_sei_correto", 0) - 1
    limiares = (_ler(PASTA / "limiares_dev.json") if conjunto != "dev" else
                {nome: calibrar(regs, julgados, cobertura, piso) for nome, regs in buscas.items()})
    if conjunto == "dev":
        _gravar(PASTA / "limiares_dev.json", limiares)
    resumo: Dict[str, Any] = {"limiar_do_produto": FILTRO_RELEVANCIA_LIMIAR_SAUDE_FISICA,
                              "base_limiar_do_produto": {k: v for k, v in base_atual.items() if k != "por_item"},
                              "condicoes": {}}
    for nome, regs in buscas.items():
        r = resultado_com_limiar(regs, julgados, cobertura, limiares[nome])
        resumo["condicoes"][nome] = {"limiar": limiares[nome], **{k: v for k, v in r.items() if k != "por_item"},
                                     "mediana_busca_s": round(statistics.median(x["segundos"] for x in regs), 3),
                                     "mudou_de_grupo": {
                                         "ganhou": sorted(i for i, g in r["por_item"].items() if g == "funciona"
                                                          and base_atual["por_item"].get(i) != "funciona"),
                                         "perdeu": sorted(i for i, g in r["por_item"].items() if g != "funciona"
                                                          and base_atual["por_item"].get(i) == "funciona")}}
    resumo["mediana_reescrita_s"] = round(statistics.median(c["segundos_reescrita"] for c in consultas.values()), 2)
    resumo["mediana_ingles_s"] = round(statistics.median(c["segundos_ingles"] for c in consultas.values()), 2)
    _gravar(PASTA / f"relatorio_{conjunto}.json", resumo)
    for nome, r in resumo["condicoes"].items():
        print(f"{nome:18} limiar {r['limiar']:.2f} | funciona {r['grupos'].get('funciona', 0):3} | "
              f"não sei correto {r['grupos'].get('nao_sei_correto', 0):2} | erro {r['grupos'].get('erro_de_busca', 0):3} | "
              f"sem julgamento {r['sem_julgamento']} | +{len(r['mudou_de_grupo']['ganhou'])}/-{len(r['mudou_de_grupo']['perdeu'])}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Combinações da busca de Saúde Física (issue #228).")
    parser.add_argument("comando", choices=["gerar", "buscar", "lotes", "importar", "relatorio"])
    parser.add_argument("--conjunto", choices=["dev", "confirmacao"], default="dev")
    args = parser.parse_args(argv)
    return {"gerar": gerar, "buscar": buscar, "lotes": lotes, "importar": importar,
            "relatorio": relatorio}[args.comando](args.conjunto)


if __name__ == "__main__":
    sys.exit(main())
