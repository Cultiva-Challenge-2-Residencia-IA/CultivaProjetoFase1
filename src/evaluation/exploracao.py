"""Exploração com perguntas da internet: corpus ou busca? (critérios em eval/exploracao/criterios.md).

    uv run python -m src.evaluation.exploracao juntar      # coleta_*.json -> perguntas.json (ids E001...)
    uv run python -m src.evaluation.exploracao buscar      # roteamento por regras, busca e filtro, sem LLM
    uv run python -m src.evaluation.exploracao lotes       # lotes cegos para os juízes de relevância
    uv run python -m src.evaluation.exploracao importar    # julgamentos j1/j2 (e j3) -> relevancia.json
    uv run python -m src.evaluation.exploracao relatorio   # cruza cobertura, busca e relevância

Não usa o LLM: a consulta é a própria pergunta. No produto, a reescrita monta a Subpergunta.
"""

import argparse
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, List

from src.config import PROJECT_ROOT

PASTA = PROJECT_ROOT / "eval" / "exploracao"
JUIZ = PASTA / "juiz"
AREAS_DA_BUSCA = ("nutricao", "saude_fisica")
TRECHOS_NO_LOTE = 4
TAMANHO_DO_LOTE = 50
VALORES = ("sim", "parcial", "nao")


def _ler(caminho) -> Any:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _gravar(caminho, dados: Any) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def juntar() -> int:
    perguntas, vistas = [], set()
    for nome in ("coleta_nutricao.json", "coleta_saude_fisica.json"):
        for item in _ler(PASTA / nome):
            chave = " ".join(item["pergunta"].lower().split())
            if chave in vistas:
                continue
            vistas.add(chave)
            perguntas.append({"id": f"E{len(perguntas) + 1:03d}", **item, "coleta": nome})
    _gravar(PASTA / "perguntas.json", perguntas)
    print(f"{len(perguntas)} perguntas em perguntas.json")
    return 0


def areas_da_pergunta(pergunta: Dict[str, Any]) -> List[str]:
    """Áreas pelo roteamento por regras do produto; sem termo de área, vale a área provável da coleta."""
    from src.orquestrador.roteamento import rotear_por_regras

    areas = [a for a in rotear_por_regras(pergunta["pergunta"]).areas if a in AREAS_DA_BUSCA]
    if areas:
        return areas
    provavel = pergunta.get("area_provavel")
    if provavel == "as_duas":
        return list(AREAS_DA_BUSCA)
    return [provavel] if provavel in AREAS_DA_BUSCA else []


def buscar() -> int:
    from src.agent.consultant_baseline import NutritionConsultantBaseline
    from src.agents.fisica.consultor import ConsultorSaudeFisica
    from src.config import (FILTRO_RELEVANCIA_LIMIAR_NUTRICAO, FILTRO_RELEVANCIA_LIMIAR_SAUDE_FISICA,
                            FILTRO_RELEVANCIA_NUTRICAO, FILTRO_RELEVANCIA_SAUDE_FISICA, RERANKER_MODELO, TOP_K_FINAL)
    from src.rag.relevancia import julgar
    from src.retrieval.reranker_cruzado import RerankerCruzado

    agentes = {"nutricao": NutritionConsultantBaseline(enable_ollama=False),
               "saude_fisica": ConsultorSaudeFisica(enable_ollama=False)}
    filtro = {"nutricao": (FILTRO_RELEVANCIA_NUTRICAO, FILTRO_RELEVANCIA_LIMIAR_NUTRICAO),
              "saude_fisica": (FILTRO_RELEVANCIA_SAUDE_FISICA, FILTRO_RELEVANCIA_LIMIAR_SAUDE_FISICA)}
    reranker = RerankerCruzado(RERANKER_MODELO)
    saida = []
    perguntas = _ler(PASTA / "perguntas.json")
    for n, pergunta in enumerate(perguntas, 1):
        registro = {"id": pergunta["id"], "areas": {}}
        for area in areas_da_pergunta(pergunta):
            recuperados = agentes[area].retriever.retrieve(pergunta["pergunta"], top_k=TOP_K_FINAL)
            ligado, limiar = filtro[area]
            julgamento = julgar(pergunta["pergunta"], recuperados, reranker, limiar)
            # Com o filtro desligado na área, todos os Trechos chegam à síntese (como no produto).
            chegam = julgamento.mantidos if ligado else julgamento.mantidos + julgamento.descartados
            notas = [r.relevancia for r in julgamento.mantidos + julgamento.descartados]
            registro["areas"][area] = {
                "filtro_ligado": ligado, "lacuna": ligado and julgamento.lacuna,
                "maior_nota": round(max(notas, default=0.0), 4),
                "trechos": [{"chunk_id": r.chunk.chunk_id, "fonte": r.chunk.doc_id,
                             "texto": r.chunk.raw_text[:900]} for r in chegam[:TRECHOS_NO_LOTE]],
            }
        saida.append(registro)
        print(f"[{n}/{len(perguntas)}] {pergunta['id']} {list(registro['areas'])}", flush=True)
    _gravar(PASTA / "busca.json", saida)
    return 0


def _nome_do_lote(indice: int) -> str:
    return "lote_" + hashlib.sha256(f"exploracao/{indice}".encode()).hexdigest()[:8]


def lotes() -> int:
    """Um item por (pergunta, área) com Trechos; ordem embaralhada e sem a área nem o filtro."""
    perguntas = {p["id"]: p for p in _ler(PASTA / "perguntas.json")}
    itens = []
    for reg in _ler(PASTA / "busca.json"):
        for area, dados in reg["areas"].items():
            if dados["trechos"]:
                itens.append({"item": f"{reg['id']}-{area}", "pergunta": perguntas[reg["id"]]["pergunta"],
                              "trechos": [t["texto"] for t in dados["trechos"]]})
    random.Random(2026).shuffle(itens)
    chave = {}
    for indice in range(0, len(itens), TAMANHO_DO_LOTE):
        nome = _nome_do_lote(indice // TAMANHO_DO_LOTE)
        lote = [{**item, "item": f"i{n:03d}"} for n, item in enumerate(itens[indice:indice + TAMANHO_DO_LOTE])]
        chave[nome] = {f"i{n:03d}": item["item"] for n, item in enumerate(itens[indice:indice + TAMANHO_DO_LOTE])}
        _gravar(JUIZ / f"{nome}.json", lote)
        print(f"{nome}: {len(lote)} itens")
    _gravar(JUIZ / "chave.json", chave)
    return 0


def importar() -> int:
    """Julgamento final por item: j1 e j2 iguais, senão o j3; lista os itens que pedem desempate."""
    chave = _ler(JUIZ / "chave.json")
    final, faltam = {}, defaultdict(list)
    for lote, itens in chave.items():
        j1, j2 = _ler(JUIZ / f"julgamento_{lote}_j1.json"), _ler(JUIZ / f"julgamento_{lote}_j2.json")
        caminho_j3 = JUIZ / f"julgamento_{lote}_j3.json"
        j3 = _ler(caminho_j3) if caminho_j3.exists() else {}
        for cego, real in itens.items():
            a, b = j1[cego]["responde"], j2[cego]["responde"]
            if a == b:
                final[real] = a
            elif cego in j3:
                final[real] = j3[cego]["responde"]
            else:
                faltam[lote].append(cego)
    if faltam:
        for lote, cegos in faltam.items():
            lote_d = [i for i in _ler(JUIZ / f"{lote}.json") if i["item"] in cegos]
            _gravar(JUIZ / f"{lote}_desempate.json", lote_d)
            print(f"{lote}: {len(cegos)} divergências em {lote}_desempate.json (juiz j3)")
        return 2
    _gravar(PASTA / "relevancia.json", final)
    print(f"{len(final)} itens julgados em relevancia.json")
    return 0


def grupo(cobertura: str, chegou: str) -> str:
    """Cruza a cobertura do tema com o que chegou à síntese (sim, parcial, nao ou lacuna)."""
    tem = cobertura in ("coberto", "parcial")
    if tem and chegou in ("sim", "parcial"):
        return "funciona"
    if tem:
        return "erro_de_busca"
    if chegou == "lacuna":
        return "nao_sei_correto"
    if chegou in ("sim", "parcial"):
        return "cobertura_subestimada"
    return "trecho_irrelevante"


def relatorio() -> int:
    perguntas = {p["id"]: p for p in _ler(PASTA / "perguntas.json")}
    # id -> {"macrotema", "cobertura", "evidencia"}, decidido por subagentes que leem o corpus.
    cobertura = _ler(PASTA / "cobertura.json")
    relevancia = _ler(PASTA / "relevancia.json")
    linhas = []
    for reg in _ler(PASTA / "busca.json"):
        p = perguntas[reg["id"]]
        cob = cobertura.get(p["id"], {}).get("cobertura", "sem_cobertura_decidida")
        p = {**p, "tema": cobertura.get(p["id"], {}).get("macrotema", p["tema"])}
        if not reg["areas"]:
            linhas.append({"id": p["id"], "tema": p["tema"], "tipo": p["tipo"], "area": "fora", "cobertura": cob,
                           "chegou": "sem_area", "grupo": "fora_das_areas"})
            continue
        for area, dados in reg["areas"].items():
            chegou = "lacuna" if dados["lacuna"] else relevancia.get(f"{reg['id']}-{area}", "nao")
            linhas.append({"id": p["id"], "tema": p["tema"], "tipo": p["tipo"], "area": area, "cobertura": cob,
                           "chegou": chegou, "grupo": grupo(cob, chegou), "maior_nota": dados["maior_nota"],
                           "so_esta_area": len(reg["areas"]) == 1})
    resumo = {
        "perguntas": len(perguntas), "itens": len(linhas),
        "por_grupo": dict(Counter(linha["grupo"] for linha in linhas)),
        "por_area": {a: dict(Counter(linha["grupo"] for linha in linhas if linha["area"] == a))
                     for a in sorted({linha["area"] for linha in linhas})},
        # A cobertura é decidida por pergunta: numa pergunta de duas áreas coberta só pelas fontes de uma, o
        # item da outra conta como erro de busca (revisão do PR #223). Este recorte deixa só as de uma área.
        "por_area_so_ela": {a: dict(Counter(linha["grupo"] for linha in linhas
                                            if linha["area"] == a and linha.get("so_esta_area")))
                            for a in sorted({linha["area"] for linha in linhas}) if a != "fora"},
        "temas_por_grupo": {g: Counter(linha["tema"] for linha in linhas if linha["grupo"] == g).most_common(15)
                            for g in sorted({linha["grupo"] for linha in linhas})},
    }
    _gravar(PASTA / "relatorio.json", {"resumo": resumo, "itens": linhas})
    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Exploração com perguntas da internet (corpus ou busca?).")
    parser.add_argument("comando", choices=["juntar", "buscar", "lotes", "importar", "relatorio"])
    args = parser.parse_args(argv)
    return {"juntar": juntar, "buscar": buscar, "lotes": lotes, "importar": importar,
            "relatorio": relatorio}[args.comando]()


if __name__ == "__main__":
    sys.exit(main())
