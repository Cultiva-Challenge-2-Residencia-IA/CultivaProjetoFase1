"""Filtro de relevância de Saúde Física (issue #195), pelos critérios de eval/relevancia/criterios_195.md.

O filtro (`src/rag/relevancia.py`) recebe os 4 Trechos da busca e descarta os de nota do cross-encoder
abaixo de τ. Ele não muda a busca, então os candidatos de cada caso ficam fixos, e um gabarito às cegas
diz quais respondem à pergunta. As variantes mudam só o filtro: a consulta julgada (a frase da pessoa,
a Subpergunta da reescrita ou a maior das duas notas), o texto julgado (com ou sem o cabeçalho) e τ.

    uv run python -m src.evaluation.filtro_195 dividir                 # casos brutos -> casos_195_{dev,test}.json
    uv run python -m src.evaluation.filtro_195 candidatos --split dev  # busca como no produto e reescrita (Ollama)
    uv run python -m src.evaluation.filtro_195 lote                    # pares às cegas para os juízes
    uv run python -m src.evaluation.filtro_195 desempate               # discordâncias dos juízes 1 e 2
    uv run python -m src.evaluation.filtro_195 importar                # julgamentos -> gabarito_195.json
    uv run python -m src.evaluation.filtro_195 medir --split dev       # variantes e decisão pela regra
    uv run python -m src.evaluation.filtro_195 medir --split test --variante <consulta>+<texto>@<τ>  # uma vez

Os juízes não leem `eval/relevancia/juiz_195/chave.json`. Grava em `eval/relevancia/`.
"""

import argparse
import csv
import json
from pathlib import Path
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

RAIZ = Path(__file__).resolve().parents[2]
DIR = RAIZ / "eval" / "relevancia"
DIR_JUIZ = DIR / "juiz_195"
K = 4
SEMENTE = 195
LIMIAR_PRODUTO = 0.0878
LACUNA_INDEVIDA_MAXIMA = 0.05
CONSULTAS = ("pergunta", "maior", "subpergunta")  # da mais próxima do produto à mais distante
TEXTOS = ("contextualizado", "trecho")
LINHA_DE_BASE = ("pergunta", "contextualizado", LIMIAR_PRODUTO)


def _json(caminho: Path) -> Any:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _gravar(caminho: Path, dados: Any) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Gravado: {caminho.relative_to(RAIZ)}")


# --- Casos ------------------------------------------------------------------------------------------

def dividir(brutos: Sequence[Dict[str, Any]], semente: int = SEMENTE) -> Dict[str, List[Dict[str, Any]]]:
    """Sorteio meio a meio, estratificado por cobertura pretendida; ids D## e T## na ordem original."""
    rng = random.Random(semente)
    splits: Dict[str, List[Dict[str, Any]]] = {"dev": [], "test": []}
    for cobertura in ("coberta", "sem_base"):
        grupo = [c for c in brutos if c["cobertura_pretendida"] == cobertura]
        sorteados = list(grupo)
        rng.shuffle(sorteados)
        metade = set(id(c) for c in sorteados[: len(grupo) // 2])
        for c in grupo:
            splits["dev" if id(c) in metade else "test"].append(c)
    for split, prefixo in (("dev", "D"), ("test", "T")):
        ordem = sorted(splits[split], key=lambda c: c["id"])
        splits[split] = [{"id": f"{prefixo}{n:02d}", "origem": c["id"], "pergunta": c["pergunta"],
                          "cobertura_pretendida": c["cobertura_pretendida"], "fonte": c.get("fonte")}
                         for n, c in enumerate(ordem, 1)]
    return splits


def casos(split: str) -> List[Dict[str, Any]]:
    return _json(DIR / f"casos_195_{split}.json")["casos"]


# --- Candidatos: busca como no produto ---------------------------------------------------------------

def _consultor():
    from src.agents.fisica.consultor import ConsultorSaudeFisica

    # Só a busca e o "não sei" por cosseno: sem LLM e sem o filtro, que é o que se mede.
    return ConsultorSaudeFisica(enable_ollama=False, filtro_relevancia=False)


def subpergunta_de_saude_fisica(reescrita: Dict[str, Any]) -> Optional[str]:
    return next((s["texto"] for s in reescrita.get("subperguntas", []) if s["area"] == "saude_fisica"), None)


def gerar_candidatos(split: str) -> None:
    from src.config import ABSTENCAO_LIMIAR_COSSENO, LLM_SEMENTE, LLM_TEMPERATURA
    from src.evaluation.relevancia import _llm
    from src.orquestrador.reescrita import reescrever
    from src.rag.abstencao import fora_do_dominio

    consultor = _consultor()
    llm = _llm()
    linhas = []
    for n, caso in enumerate(casos(split), 1):
        recuperados = consultor.retriever.retrieve(caso["pergunta"], top_k=K)
        similaridade = round(consultor.retriever.similaridade_maxima(caso["pergunta"]), 4)
        r = reescrever(caso["pergunta"], [], llm)
        reescrita = {"origem": r.origem, "pergunta_completa": r.pergunta_completa,
                     "subperguntas": [{"area": s.area, "texto": s.texto} for s in r.subperguntas]}
        linhas.append({
            "id": caso["id"], "pergunta": caso["pergunta"], "similaridade": similaridade,
            "nao_sei_cosseno": fora_do_dominio(caso["pergunta"], similaridade, ABSTENCAO_LIMIAR_COSSENO,
                                               consultor.termos_dominio),
            "reescrita": reescrita, "subpergunta": subpergunta_de_saude_fisica(reescrita),
            "candidatos": [{"chunk_id": c.chunk.chunk_id, "fonte": c.chunk.title, "secao": c.chunk.section_path,
                            "raw_text": c.chunk.raw_text, "contextualized_text": c.chunk.contextualized_text}
                           for c in recuperados],
        })
        print(f"[{n}] {caso['id']} sub={linhas[-1]['subpergunta']!r}", flush=True)
    _gravar(DIR / f"candidatos_195_{split}.json", {
        "split": split, "k": K, "modelo_llm": llm.modelo, "temperatura": LLM_TEMPERATURA, "semente": LLM_SEMENTE,
        "casos": linhas})


# --- Lote às cegas e gabarito ------------------------------------------------------------------------

def montar_lote(splits: Sequence[str] = ("dev", "test")) -> None:
    pares = []
    for split in splits:
        for linha in _json(DIR / f"candidatos_195_{split}.json")["casos"]:
            for c in linha["candidatos"]:
                pares.append((split, linha["id"], c["chunk_id"], linha["pergunta"], c))
    random.Random(SEMENTE).shuffle(pares)
    chave = {}
    DIR_JUIZ.mkdir(parents=True, exist_ok=True)
    with (DIR_JUIZ / "lote.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["par", "pergunta", "fonte", "secao", "trecho"])
        for n, (split, caso_id, chunk_id, pergunta, c) in enumerate(pares, 1):
            par = f"P{n:03d}"
            chave[par] = {"split": split, "caso": caso_id, "chunk_id": chunk_id}
            w.writerow([par, pergunta, c["fonte"], c["secao"], c["raw_text"]])
    _gravar(DIR_JUIZ / "chave.json", chave)


def _julgamentos(nome: str) -> Dict[str, bool]:
    with (DIR_JUIZ / nome).open(encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    valores = {"sim": True, "nao": False, "não": False}
    return {ln["par"]: valores[ln["relevante"].strip().lower()] for ln in linhas}


def montar_desempate() -> None:
    j1, j2 = _julgamentos("j1.csv"), _julgamentos("j2.csv")
    with (DIR_JUIZ / "lote.csv").open(encoding="utf-8") as f:
        lote = {ln["par"]: ln for ln in csv.DictReader(f)}
    if set(j1) != set(lote) or set(j2) != set(lote):
        raise SystemExit("Os juízes 1 e 2 não julgaram todos os pares do lote.")
    divergentes = [p for p in lote if j1[p] != j2[p]]
    with (DIR_JUIZ / "lote_desempate.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["par", "pergunta", "fonte", "secao", "trecho"])
        w.writeheader()
        for p in divergentes:
            w.writerow(lote[p])
    print(f"Concordância j1 x j2: {1 - len(divergentes) / len(lote):.3f} ({len(divergentes)} para desempate)")


def importar() -> None:
    chave = _json(DIR_JUIZ / "chave.json")
    j1, j2 = _julgamentos("j1.csv"), _julgamentos("j2.csv")
    divergentes = [p for p in chave if j1[p] != j2[p]]
    j3 = _julgamentos("j3.csv") if divergentes else {}
    faltam = [p for p in divergentes if p not in j3]
    if faltam:
        raise SystemExit(f"Desempate incompleto: {faltam[:5]}")
    gabarito: Dict[str, Dict[str, Dict[str, bool]]] = {}
    for par, onde in chave.items():
        rotulo = j1[par] if j1[par] == j2[par] else j3[par]
        gabarito.setdefault(onde["split"], {}).setdefault(onde["caso"], {})[onde["chunk_id"]] = rotulo
    _gravar(DIR / "gabarito_195.json", {
        "concordancia_j1_j2": round(1 - len(divergentes) / len(chave), 3), "pares": len(chave),
        "desempates": len(divergentes), "gabarito": gabarito})


# --- Medição -------------------------------------------------------------------------------------------

def notas_dos_casos(split: str, reranker: Any) -> List[Dict[str, Any]]:
    """Para cada caso que chega ao filtro: rótulo e notas de cada candidato nas 4 combinações básicas."""
    gabarito = _json(DIR / "gabarito_195.json")["gabarito"][split]
    linhas = []
    for linha in _json(DIR / f"candidatos_195_{split}.json")["casos"]:
        if linha["nao_sei_cosseno"] or not linha["candidatos"]:
            continue
        ids = [c["chunk_id"] for c in linha["candidatos"]]
        consultas = {"pergunta": linha["pergunta"], "subpergunta": linha["subpergunta"] or linha["pergunta"]}
        notas: Dict[str, List[float]] = {}
        for nome_consulta, consulta in consultas.items():
            for texto, campo in (("contextualizado", "contextualized_text"), ("trecho", "raw_text")):
                notas[f"{nome_consulta}+{texto}"] = [
                    round(n, 6) for n in reranker.pontuar(consulta, [c[campo] for c in linha["candidatos"]])]
        for texto in TEXTOS:
            notas[f"maior+{texto}"] = [max(a, b) for a, b in
                                      zip(notas[f"pergunta+{texto}"], notas[f"subpergunta+{texto}"])]
        linhas.append({"id": linha["id"], "relevantes": [gabarito[linha["id"]][i] for i in ids],
                       "chunk_ids": ids, "notas": notas})
    return linhas


def metricas(linhas: Sequence[Dict[str, Any]], combinacao: str, tau: float) -> Dict[str, Any]:
    pares_rel = mantidos_rel = mantidos = 0
    cobertos = sem_base = lacuna_indevida = lacuna_sem_base = 0
    for ln in linhas:
        manter = [n >= tau for n in ln["notas"][combinacao]]
        pares_rel += sum(ln["relevantes"])
        mantidos_rel += sum(m and r for m, r in zip(manter, ln["relevantes"]))
        mantidos += sum(manter)
        lacuna = not any(manter)
        if any(ln["relevantes"]):
            cobertos += 1
            lacuna_indevida += lacuna
        else:
            sem_base += 1
            lacuna_sem_base += lacuna
    return {
        "combinacao": combinacao, "tau": tau, "pares_relevantes": pares_rel, "relevantes_mantidos": mantidos_rel,
        "recall_filtro": round(mantidos_rel / pares_rel, 3) if pares_rel else None,
        "casos_cobertos": cobertos, "lacuna_indevida": lacuna_indevida,
        "taxa_lacuna_indevida": round(lacuna_indevida / cobertos, 3) if cobertos else None,
        "casos_sem_base": sem_base, "lacuna_sem_base": lacuna_sem_base,
        "taxa_lacuna_sem_base": round(lacuna_sem_base / sem_base, 3) if sem_base else None,
        "precisao_mantidos": round(mantidos_rel / mantidos, 3) if mantidos else None,
    }


def escolher_tau(linhas: Sequence[Dict[str, Any]], combinacao: str, minimo_sem_base: int) -> Optional[float]:
    """Menor τ observado com lacuna nos sem base ≥ `minimo_sem_base` (critério 1 da regra)."""
    valores = sorted({n for ln in linhas for n in ln["notas"][combinacao]})
    for tau in valores:
        if metricas(linhas, combinacao, tau)["lacuna_sem_base"] >= minimo_sem_base:
            return tau
    return None


def decidir(linhas: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    consulta_base, texto_base, tau_base = LINHA_DE_BASE
    base = metricas(linhas, f"{consulta_base}+{texto_base}", tau_base)
    minimo = max(0, base["lacuna_sem_base"] - 1)
    candidatas = []
    for i, consulta in enumerate(CONSULTAS):
        for j, texto in enumerate(TEXTOS):
            combinacao = f"{consulta}+{texto}"
            tau = escolher_tau(linhas, combinacao, minimo)
            m = metricas(linhas, combinacao, tau) if tau is not None else {"combinacao": combinacao, "tau": None}
            m["concorre"] = (tau is not None and m["taxa_lacuna_indevida"] is not None
                             and m["taxa_lacuna_indevida"] <= LACUNA_INDEVIDA_MAXIMA)
            m["_ordem"] = (i, j)
            candidatas.append(m)
    concorrentes = [m for m in candidatas if m["concorre"]]
    vencedora = None
    if concorrentes:
        melhor_recall = max(m["relevantes_mantidos"] for m in concorrentes)
        empatadas = [m for m in concorrentes if m["relevantes_mantidos"] >= melhor_recall - 1]
        vencedora = min(empatadas, key=lambda m: (m["lacuna_indevida"], m["_ordem"]))
    substitui = bool(vencedora and vencedora["relevantes_mantidos"] > base["relevantes_mantidos"])
    for m in candidatas:
        m.pop("_ordem", None)
    return {"linha_de_base": base, "minimo_lacuna_sem_base": minimo, "combinacoes": candidatas,
            "vencedora": vencedora, "substitui_a_linha_de_base": substitui}


def _variante(texto: str) -> Tuple[str, float]:
    combinacao, tau = texto.split("@")
    consulta, txt = combinacao.split("+")
    if consulta not in CONSULTAS or txt not in TEXTOS:
        raise SystemExit(f"Variante inválida: {texto}")
    return combinacao, float(tau)


def medir(split: str, variante: Optional[str]) -> None:
    from src.config import RERANKER_MODELO
    from src.retrieval.reranker_cruzado import RerankerCruzado

    if split == "test" and not variante:
        raise SystemExit("No test, passe a --variante escolhida no dev (o test roda uma vez).")
    candidatos = _json(DIR / f"candidatos_195_{split}.json")["casos"]
    linhas = notas_dos_casos(split, RerankerCruzado(RERANKER_MODELO))
    fora = [c["id"] for c in candidatos if c["nao_sei_cosseno"]]
    resultado: Dict[str, Any] = {"split": split, "reranker": RERANKER_MODELO, "casos": len(candidatos),
                                 "nao_sei_cosseno": fora, "casos_no_filtro": len(linhas)}
    if variante:
        combinacao, tau = _variante(variante)
        base = metricas(linhas, "pergunta+contextualizado", LIMIAR_PRODUTO)
        escolhida = metricas(linhas, combinacao, tau)
        resultado.update({"linha_de_base": base, "variante": escolhida, "aprovada_no_test": (
            escolhida["relevantes_mantidos"] > base["relevantes_mantidos"]
            and (escolhida["taxa_lacuna_indevida"] or 0) <= LACUNA_INDEVIDA_MAXIMA
            and escolhida["lacuna_sem_base"] >= base["lacuna_sem_base"] - 1)})
    else:
        resultado.update(decidir(linhas))
    resultado["notas"] = linhas
    resumo = {k: v for k, v in resultado.items() if k != "notas"}
    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    _gravar(DIR / f"resultado_filtro195_{split}.json", resultado)


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("acao", choices=["dividir", "candidatos", "lote", "desempate", "importar", "medir"])
    parser.add_argument("--split", choices=["dev", "test"])
    parser.add_argument("--brutos", type=Path, help="dividir: JSON dos casos escritos pelo subagente")
    parser.add_argument("--variante", help="medir no test: <consulta>+<texto>@<τ> escolhida no dev")
    args = parser.parse_args(argv)
    if args.acao == "dividir":
        for split, lista in dividir(_json(args.brutos)).items():
            _gravar(DIR / f"casos_195_{split}.json", {"issue": 195, "split": split, "casos": lista})
    elif args.acao == "candidatos":
        gerar_candidatos(args.split)
    elif args.acao == "lote":
        montar_lote()
    elif args.acao == "desempate":
        montar_desempate()
    elif args.acao == "importar":
        importar()
    else:
        medir(args.split, args.variante)


if __name__ == "__main__":
    main()
