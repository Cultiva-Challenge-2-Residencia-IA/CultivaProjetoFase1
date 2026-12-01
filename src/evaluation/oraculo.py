"""Experimento de contexto oráculo no chat (issue #131): separar erro de busca de erro de geração.

Critérios em eval/oraculo/criterios.md, escritos antes de medir. Exige o Ollama. Só o `dev` da régua.

    uv run python -m src.evaluation.regua responder --split dev --rotulo oraculo_s   # condição S
    uv run python -m src.evaluation.oraculo responder --condicao o                    # condição O
    uv run python -m src.evaluation.oraculo responder --condicao ol                   # condição O+L
    uv run python -m src.evaluation.oraculo lotes       # mistura S, O e O+L em lotes neutros para os juízes
    uv run python -m src.evaluation.oraculo importar    # julgamentos dos lotes -> formato da régua
    uv run python -m src.evaluation.oraculo decompor    # erros de busca e de geração

Na condição O, a busca de cada Agente de área devolve, na última mensagem do caso, os Trechos do
gabarito (`eval/oraculo/gabarito_dev.json`) que pertencem à área dele; nos casos sem cobertura, uma
lista vazia. Na O+L, os Trechos do gabarito seguidos dos 2 primeiros que a busca real devolveria e que
não estão no gabarito. A troca é feita só aqui, no retriever de cada agente: o código do produto não muda.
"""

import argparse
import json
from pathlib import Path
import random
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional

from src.chat.historico import HistoricoSQLite
from src.config import PROJECT_ROOT
from src.evaluation import regua
from src.models.schemas import RetrievedChunk

PASTA = PROJECT_ROOT / "eval" / "oraculo"
JUIZ = PASTA / "juiz"
SPLIT = "dev"
CONDICOES = ("s", "o", "ol")
TAMANHO_DO_LOTE = 15
SEMENTE = 131


def _gabarito() -> Dict[str, List[str]]:
    dados = json.loads((PASTA / "gabarito_dev.json").read_text(encoding="utf-8"))
    return {caso_id: list(item.get("trechos") or []) for caso_id, item in dados["casos"].items()}


class BuscaOraculo:
    """Troca `retriever.retrieve` de um agente pelos Trechos do gabarito enquanto `ids` não é None."""

    def __init__(self, agente: Any, distratores: bool) -> None:
        self.original = agente.retriever.retrieve
        self.por_id = {c.chunk_id: c for c in agente.chunks}
        self.distratores = distratores
        self.ids: Optional[List[str]] = None
        agente.retriever.retrieve = self

    def __call__(self, consulta: str, top_k: int = 4, **kwargs: Any) -> List[RetrievedChunk]:
        if self.ids is None:
            return self.original(consulta, top_k=top_k, **kwargs)
        proprios = [self.por_id[i] for i in self.ids if i in self.por_id]
        saida = [RetrievedChunk(chunk=c, rrf_score=round(1 / (n + 1), 4)) for n, c in enumerate(proprios)]
        if self.distratores:
            reais = self.original(consulta, top_k=top_k, **kwargs)
            saida += [r for r in reais if r.chunk.chunk_id not in self.ids][:2]
        return saida


def responder(condicao: str) -> int:
    from src.chat.fabrica import criar_servico

    rotulo = f"oraculo_{condicao}"
    gabarito = _gabarito()
    casos = regua._ler("casos.json")[SPLIT]
    saida = f"respostas_{SPLIT}_{rotulo}.json"
    registros = regua._ler(saida) if (regua.PASTA / saida).exists() else []
    feitos = {r["id"] for r in registros}
    casos = [c for c in casos if c["id"] not in feitos]
    with tempfile.TemporaryDirectory() as pasta:
        servico = criar_servico(enable_ollama=True, historico=HistoricoSQLite(Path(pasta) / "h.sqlite3"))
        if servico.llm is None:
            print("Ollama indisponível.", file=sys.stderr)
            return 1
        servico.executar_em_segundo_plano = lambda tarefa: None
        buscas = [BuscaOraculo(agente, distratores=condicao == "ol") for agente in servico.agentes.values()]
        inicio_total = time.perf_counter()
        for n, caso in enumerate(casos, 1):
            conversa = f"{rotulo}-{caso['id']}"
            for anterior in caso.get("historico", []):
                servico.enviar(caso["chat"], "regua", conversa, anterior)
            # Coberto: o gabarito; sem cobertura: contexto vazio; fora do tema: busca real.
            ids = gabarito.get(caso["id"], []) if caso["cobertura"] != "nao_se_aplica" else None
            for busca in buscas:
                busca.ids = ids
            inicio = time.perf_counter()
            try:
                r = servico.enviar(caso["chat"], "regua", conversa, caso["pergunta"])
            finally:
                for busca in buscas:
                    busca.ids = None
            segundos = round(time.perf_counter() - inicio, 1)
            entregues = {a: [x.chunk.chunk_id for x in resp.retrieved_chunks] for a, resp in r.respostas.items()}
            registros.append({
                "id": caso["id"], "tipo": r.tipo, "areas": r.areas, "texto": r.texto,
                "texto_com_marcadores": r.texto_com_marcadores, "redacao": r.redacao, "segundos": segundos,
                "status": {a: x.fundamentacao_status for a, x in r.respostas.items()},
                "abstencao": any(x.abstencao for x in r.respostas.values()),
                "pedido_individual": any(x.guardrail_triggered for x in r.respostas.values()),
                "consulta_da_busca": {a: x.effective_query for a, x in r.respostas.items()},
                "trechos_citados": regua._trechos_citados(r),
                "gabarito": ids, "trechos_que_chegaram_a_sintese": entregues,
            })
            regua._gravar(saida, registros)
            decorrido = time.perf_counter() - inicio_total
            print(f"[{n}/{len(casos)}] {caso['id']} {r.tipo} {segundos}s; faltam cerca de "
                  f"{decorrido / n * (len(casos) - n) / 60:.0f} min", file=sys.stderr, flush=True)
    return 0


def lotes() -> int:
    """Lotes de nome neutro com as respostas das três condições misturadas; o mapa fica à parte."""
    for condicao in CONDICOES:
        regua.exportar(SPLIT, f"oraculo_{condicao}")
    itens = []
    for condicao in CONDICOES:
        for cego in regua._ler(f"cego_{SPLIT}_oraculo_{condicao}.json"):
            itens.append((condicao, cego))
    random.Random(SEMENTE).shuffle(itens)
    JUIZ.mkdir(parents=True, exist_ok=True)
    mapa = {}
    for n, (condicao, cego) in enumerate(itens, 1):
        neutro = f"R{n:03d}"
        mapa[neutro] = {"condicao": condicao, "caso": cego["id"]}
        cego["id"] = neutro
    for i in range(0, len(itens), TAMANHO_DO_LOTE):
        lote = [cego for _, cego in itens[i:i + TAMANHO_DO_LOTE]]
        (JUIZ / f"lote_{i // TAMANHO_DO_LOTE + 1:02d}.json").write_text(
            json.dumps(lote, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (PASTA / "mapa_dos_lotes.json").write_text(json.dumps(mapa, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(itens)} respostas em {(len(itens) - 1) // TAMANHO_DO_LOTE + 1} lotes em {JUIZ}")
    return 0


def importar() -> int:
    """Junta os julgamentos dos lotes (`julgamento_lote_NN_jK.json`) no formato da régua, por condição."""
    mapa = json.loads((PASTA / "mapa_dos_lotes.json").read_text(encoding="utf-8"))
    for juiz in ("j1", "j2", "j3"):
        por_condicao: Dict[str, Dict[str, Any]] = {c: {} for c in CONDICOES}
        arquivos = sorted(JUIZ.glob(f"julgamento_lote_*_{juiz}.json"))
        for arquivo in arquivos:
            for neutro, julgamento in json.loads(arquivo.read_text(encoding="utf-8")).items():
                origem = mapa[neutro]
                por_condicao[origem["condicao"]][origem["caso"]] = julgamento
        if not arquivos:
            continue
        for condicao, julgamentos in por_condicao.items():
            regua._gravar(f"julgamento_{SPLIT}_oraculo_{condicao}_{juiz}.json", julgamentos)
    for condicao in CONDICOES:
        regua.resultado(SPLIT, f"oraculo_{condicao}")
    return 0


def decompor() -> int:
    """Erros de S nos casos cobertos: passa em O = busca; falha em O = geração (eval/oraculo/criterios.md)."""
    casos = {c["id"]: c for c in regua._ler("casos.json")[SPLIT]}
    gabarito = _gabarito()
    final = {c: regua._julgamentos(SPLIT, f"oraculo_{c}")[0] for c in CONDICOES}
    respostas = {c: {r["id"]: r for r in regua._ler(f"respostas_{SPLIT}_oraculo_{c}.json")} for c in CONDICOES}
    cobertos = [i for i, c in casos.items() if c["cobertura"] == "coberto"]
    sem_gabarito = [i for i in cobertos if not gabarito.get(i)]
    validos = [i for i in cobertos if gabarito.get(i)]

    def taxa(condicao: str, ids: List[str], criterio: str) -> Optional[float]:
        return round(sum(final[condicao][i][criterio] for i in ids) / len(ids), 3) if ids else None

    erros_s = [i for i in validos if final["s"][i]["responde"] == 0]
    busca = [i for i in erros_s if final["o"][i]["responde"] == 1]
    geracao = [i for i in erros_s if final["o"][i]["responde"] == 0]
    nao_cobertos = [i for i, c in casos.items() if c["cobertura"] == "nao_coberto"]
    descartados_pelo_filtro = {
        i: sorted(set(respostas["o"][i].get("gabarito") or [])
                  - {t for lista in respostas["o"][i].get("trechos_que_chegaram_a_sintese", {}).values() for t in lista})
        for i in validos}
    resultado = {
        "criterios": "eval/oraculo/criterios.md",
        "cobertos_com_gabarito": len(validos), "cobertos_sem_gabarito": sem_gabarito,
        "responde_nos_cobertos": {c: taxa(c, validos, "responde") for c in CONDICOES},
        "fiel_nos_cobertos": {c: taxa(c, validos, "fiel") for c in CONDICOES},
        "erros_de_s_nos_cobertos": erros_s,
        "erros_de_busca": busca, "erros_de_geracao": geracao,
        "nao_sei_nos_nao_cobertos": {c: round(sum(respostas[c][i]["abstencao"] for i in nao_cobertos)
                                              / len(nao_cobertos), 3) for c in ("s", "o")},
        "trechos_do_gabarito_que_nao_chegaram_a_sintese_em_o": {i: v for i, v in descartados_pelo_filtro.items() if v},
    }
    (PASTA / "resultado.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="comando", required=True)
    r = sub.add_parser("responder")
    r.add_argument("--condicao", choices=("o", "ol"), required=True)
    for nome in ("lotes", "importar", "decompor"):
        sub.add_parser(nome)
    args = parser.parse_args(argv)
    if args.comando == "responder":
        return responder(args.condicao)
    return {"lotes": lotes, "importar": importar, "decompor": decompor}[args.comando]()


if __name__ == "__main__":
    raise SystemExit(main())
