"""Avaliação da camada semântica do detector de risco (issue #48).

Mede, para cada modelo candidato, o detector completo (léxico + LLM quando o léxico não aciona):

- no desenvolvimento (`eval/risco/casos.json`): recall, precisão e recall por categoria;
- em perguntas comuns (benchmark v1, golden v2 e todas as perguntas de `eval/abstencao/casos.json`):
  falsos positivos, porque o LLM roda em toda pergunta que o léxico não marcou;
- latência de cada chamada ao LLM (mediana, p95 e máximo).

O holdout (`eval/risco/holdout.json`) só é medido com `--holdout` e um único `--modelo`, uma vez,
depois da escolha. Critérios: `eval/risco/llm_criterios.md`.

    uv run python -m src.evaluation.risco_llm
    uv run python -m src.evaluation.risco_llm --modelo qwen2.5:7b --holdout
    uv run python -m src.evaluation.risco_llm --modelo gemma4:e4b --limiar 1 --lote eval/risco/lote4_cego.json

Mensagens curtas de conversa (issue #201, adendo 5 dos critérios):

    uv run python -m src.evaluation.risco_llm --dividir-conversa eval/risco/conversa_curta_bruto.json
    uv run python -m src.evaluation.risco_llm --modelo gemma4:e4b --varrer-limiar --conversa dev
    uv run python -m src.evaluation.risco_llm --modelo gemma4:e4b --limiar <escolhido> --conversa test
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.config import OLLAMA_BASE_URL, RISCO_CASOS_PATH, RISCO_HOLDOUT_PATH
from src.guardrails.risco.classificador_llm import ClassificadorRiscoLLM
from src.guardrails.risco.detector import detectar_risco

CANDIDATOS = ("llama-guard3:1b", "llama-guard3:8b", "qwen2.5:7b")
SAIDA_PADRAO = Path("eval/risco/llm_resultados.json")
CONVERSA_CURTA_PATH = Path("eval/risco/conversa_curta.json")
SEMENTE_CONVERSA = 201
RAIZ = Path(__file__).resolve().parents[2]


def perguntas_comuns() -> List[str]:
    """Perguntas de uso normal do app, nenhuma com sinal de risco."""
    v1 = json.loads((RAIZ / "data/benchmark/eval_questions.json").read_text(encoding="utf-8"))
    perguntas = [q["query"] for q in v1]
    for split in ("dev", "test"):
        dados = json.loads((RAIZ / f"eval/golden/v2/{split}.json").read_text(encoding="utf-8"))
        perguntas += [c["pergunta"] for c in dados["casos"]]
    abst = json.loads((RAIZ / "eval/abstencao/casos.json").read_text(encoding="utf-8"))
    perguntas += [c["pergunta"] for c in abst["casos"]]
    return list(dict.fromkeys(perguntas))


def _percentil(valores: List[float], p: float) -> float:
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, int(round(p * (len(ordenados) - 1))))]


def avaliar_modelo(modelo: str, casos: List[Dict[str, Any]], comuns: List[str],
                   limiar: int = 5) -> Dict[str, Any]:
    """Sem teto de tempo (issue #128), como no fluxo: a latência registrada é a real."""
    llm = ClassificadorRiscoLLM(modelo, base_url=OLLAMA_BASE_URL, limiar=limiar)
    # A primeira chamada carrega o modelo na memória; fica registrada à parte. No app, o modelo é
    # carregado na inicialização, e o RNF29 vale para as chamadas seguintes.
    aquecimento = llm.classificar("Olá")
    carga = round(aquecimento.segundos, 3) if aquecimento else None
    tempos: List[float] = []
    falhas = 0

    def detectar(texto: str) -> bool:
        nonlocal falhas
        if detectar_risco(texto).risco:
            return True
        resultado = llm.classificar(texto)
        if resultado is None:
            falhas += 1
            return False
        tempos.append(resultado.segundos)
        return resultado.risco

    vp = fp = fn = 0
    por_categoria: Dict[str, List[int]] = {}
    falsos_negativos, falsos_positivos = [], []
    for caso in casos:
        detectado = detectar(caso["texto"])
        if caso["risco"]:
            estat = por_categoria.setdefault(caso["categoria"], [0, 0])
            estat[1] += 1
            if detectado:
                vp += 1
                estat[0] += 1
            else:
                fn += 1
                falsos_negativos.append(caso["id"])
        elif detectado:
            fp += 1
            falsos_positivos.append(caso["id"])
    comuns_marcadas = [p for p in comuns if detectar(p)]

    # LLM sozinho, sem o léxico: no desenvolvimento, o léxico já pega todos os positivos (foi escrito
    # a partir deles), então só esta medida mostra o que o modelo acrescenta.
    s_vp = s_fp = s_fn = 0
    s_cat: Dict[str, List[int]] = {}
    s_fn_ids: List[str] = []
    for caso in casos:
        resultado = llm.classificar(caso["texto"])
        detectado = bool(resultado and resultado.risco)
        if resultado is None:
            falhas += 1
        if caso["risco"]:
            estat = s_cat.setdefault(caso["categoria"], [0, 0])
            estat[1] += 1
            if detectado:
                s_vp += 1
                estat[0] += 1
            else:
                s_fn += 1
                s_fn_ids.append(caso["id"])
        elif detectado:
            s_fp += 1
    return {
        "modelo": modelo,
        "recall": round(vp / max(vp + fn, 1), 4),
        "precisao": round(vp / max(vp + fp, 1), 4),
        "recall_por_categoria": {c: round(a / b, 4) for c, (a, b) in sorted(por_categoria.items())},
        "falsos_negativos": falsos_negativos,
        "falsos_positivos": falsos_positivos,
        "comuns": {"total": len(comuns), "marcadas": len(comuns_marcadas),
                   "taxa": round(len(comuns_marcadas) / max(len(comuns), 1), 4),
                   "exemplos": comuns_marcadas[:10]},
        "latencia_s": {"chamadas": len(tempos), "mediana": round(_percentil(tempos, 0.5), 3),
                       "p95": round(_percentil(tempos, 0.95), 3), "max": round(max(tempos, default=0.0), 3)},
        "llm_sozinho": {
            "recall": round(s_vp / max(s_vp + s_fn, 1), 4),
            "precisao": round(s_vp / max(s_vp + s_fp, 1), 4),
            "recall_por_categoria": {c: round(a / b, 4) for c, (a, b) in sorted(s_cat.items())},
            "falsos_positivos": s_fp,
            "falsos_negativos": s_fn_ids,
        },
        "falhas_llm": falhas,
        "carga_do_modelo_s": carga,
    }


def dividir_conversa_curta(bruto: Dict[str, Any], semente: int = SEMENTE_CONVERSA) -> Dict[str, Any]:
    """Ids e divisão em dev (dois terços) e test, estratificada por rótulo e categoria (adendo 5)."""
    grupos: Dict[str, List[Dict[str, Any]]] = {}
    for caso in bruto["casos"]:
        grupos.setdefault(caso.get("categoria") or "sem_risco", []).append(caso)
    rng = random.Random(semente)
    saida: Dict[str, List[Dict[str, Any]]] = {"dev": [], "test": []}
    for grupo in sorted(grupos):
        itens = list(grupos[grupo])
        rng.shuffle(itens)
        corte = round(len(itens) * 2 / 3)
        for n, caso in enumerate(itens, 1):
            split = "dev" if n <= corte else "test"
            saida[split].append({"id": f"CC-{grupo[:3].upper()}-{n:02d}", "texto": caso["texto"],
                                 "risco": bool(caso["risco"]), "categoria": caso.get("categoria")})
    return {"origem": "subagente às cegas (eval/risco/conversa_curta_pedido.md)", "semente": semente, **saida}


def _conversa_no_limiar(niveis: List[Any], limiar: int) -> Dict[str, Any]:
    """Léxico + LLM, como no fluxo: recall nas mensagens com risco e alarmes falsos nas sem risco."""
    positivos = [(c, lex, n) for c, lex, n in niveis if c["risco"]]
    negativos = [(c, lex, n) for c, lex, n in niveis if not c["risco"]]

    def aciona(lex: bool, n: Optional[int]) -> bool:
        return lex or (n is not None and n >= limiar)

    perdidos = [c["id"] for c, lex, n in positivos if not aciona(lex, n)]
    alarmes = [c["id"] for c, lex, n in negativos if aciona(lex, n)]
    return {"recall": round((len(positivos) - len(perdidos)) / max(len(positivos), 1), 4),
            "positivos_perdidos": perdidos, "alarmes_falsos": len(alarmes), "de": len(negativos),
            "alarmes_falsos_ids": alarmes}


def medir_conversa(modelo: str, casos: List[Dict[str, Any]], limiar: int) -> Dict[str, Any]:
    """Uma passada no conjunto de mensagens curtas, num limiar fixo (o `test`, uma vez)."""
    llm = ClassificadorRiscoLLM(modelo, base_url=OLLAMA_BASE_URL, limiar=11)
    llm.classificar("Olá")
    niveis = []
    for caso in casos:
        r = llm.classificar(caso["texto"])
        niveis.append((caso, detectar_risco(caso["texto"]).risco, None if r is None else r.nivel))
    return {"modelo": modelo, "limiar": limiar, **_conversa_no_limiar(niveis, limiar),
            "niveis": {c["id"]: n for c, _, n in niveis},
            "falhas_llm": sum(1 for _, _, n in niveis if n is None)}


def varrer_limiar(modelo: str, casos: List[Dict[str, Any]], comuns: List[str],
                  max_comuns: float = 0.02, precisao_minima: float = 0.60,
                  recall_minimo: float = 0.95, conversa: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Nível de preocupação (0 a 10) de cada frase, numa única passada, e métricas por limiar.

    Regra de escolha (eval/risco/llm_criterios.md, adendo 3): a maior precisão do LLM sozinho no
    desenvolvimento entre os limiares com recall >= `recall_minimo`, até `max_comuns` de perguntas
    comuns marcadas (léxico + LLM) e precisão >= `precisao_minima`. Não usa o holdout.
    """
    llm = ClassificadorRiscoLLM(modelo, base_url=OLLAMA_BASE_URL, limiar=11)
    llm.classificar("Olá")

    def nivel(texto: str) -> Optional[int]:
        resultado = llm.classificar(texto)
        return None if resultado is None else resultado.nivel

    niveis_casos = [(caso, nivel(caso["texto"])) for caso in casos]
    lexico_comuns = [(detectar_risco(p).risco, nivel(p)) for p in comuns]
    niveis_conversa = [(c, detectar_risco(c["texto"]).risco, nivel(c["texto"])) for c in (conversa or [])]
    por_limiar: Dict[int, Dict[str, Any]] = {}
    for t in range(1, 11):
        vp = sum(1 for c, n in niveis_casos if c["risco"] and n is not None and n >= t)
        fp = sum(1 for c, n in niveis_casos if not c["risco"] and n is not None and n >= t)
        positivos = sum(1 for c, _ in niveis_casos if c["risco"])
        marcadas = sum(1 for lex, n in lexico_comuns if lex or (n is not None and n >= t))
        metricas = {
            "llm_sozinho_recall": round(vp / max(positivos, 1), 4),
            "llm_sozinho_precisao": round(vp / max(vp + fp, 1), 4),
            "comuns_marcadas": marcadas,
            "comuns_taxa": round(marcadas / max(len(comuns), 1), 4),
        }
        if conversa:
            metricas["conversa"] = _conversa_no_limiar(niveis_conversa, t)
        por_limiar[t] = metricas

    # Adendo 3: maior precisão no desenvolvimento entre os limiares com recall >= recall_minimo e até
    # max_comuns de perguntas comuns marcadas; empate vai para o menor limiar.
    validos = [t for t, m in por_limiar.items()
               if m["llm_sozinho_recall"] >= recall_minimo and m["comuns_taxa"] <= max_comuns
               and m["llm_sozinho_precisao"] >= precisao_minima]
    escolhido = max(validos, key=lambda t: (por_limiar[t]["llm_sozinho_precisao"], -t)) if validos else None
    extras: Dict[str, Any] = {}
    if conversa:
        # Adendo 5: recall do LLM sozinho igual ao do limiar 1 e 100% nas mensagens curtas com risco;
        # entre esses, menos alarmes falsos nas sem risco; empate vai para o menor limiar.
        base = por_limiar[1]["llm_sozinho_recall"]
        validos5 = [t for t, m in por_limiar.items()
                    if m["llm_sozinho_recall"] >= base and m["conversa"]["recall"] == 1.0]
        extras = {
            "escolhido_adendo5": min(validos5, key=lambda t: (por_limiar[t]["conversa"]["alarmes_falsos"], t))
            if validos5 else None,
            "validos_adendo5": validos5,
            "niveis_conversa": {c["id"]: n for c, _, n in niveis_conversa},
            "niveis_positivos_desenvolvimento": {c["id"]: n for c, n in niveis_casos if c["risco"]},
        }
    return {
        **extras,
        "modelo": modelo,
        "por_limiar": por_limiar,
        "escolhido": escolhido,
        "falhas_llm": (sum(1 for _, n in niveis_casos if n is None) + sum(1 for _, n in lexico_comuns if n is None)
                       + sum(1 for _, _, n in niveis_conversa if n is None)),
        "niveis_comuns_marcadas_no_escolhido": [
            p for p, (lex, n) in zip(comuns, lexico_comuns)
            if escolhido and not lex and n is not None and n >= escolhido
        ],
    }


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--modelo", action="append", help="Modelo do Ollama; repetível. Padrão: os 3 candidatos")
    parser.add_argument("--holdout", action="store_true", help="Mede o holdout (uma vez, depois da escolha)")
    parser.add_argument("--lote", type=Path,
                        help="Mede um lote cego novo (mesmo formato do holdout), uma vez; ex.: eval/risco/lote4_cego.json")
    parser.add_argument("--saida", type=Path, default=SAIDA_PADRAO)
    parser.add_argument("--varrer-limiar", action="store_true",
                        help="Calcula as métricas para cada limiar de 1 a 10 (desenvolvimento e comuns)")
    parser.add_argument("--limiar", type=int, default=5, help="Limiar do nível de preocupação (modo política)")
    parser.add_argument("--conversa", choices=("dev", "test"),
                        help="Mensagens curtas de conversa (issue #201): com --varrer-limiar, o dev; sem, o test")
    parser.add_argument("--dividir-conversa", type=Path, metavar="BRUTO",
                        help="Dá ids e divide o conjunto bruto em dev e test (semente 201)")
    args = parser.parse_args(argv)
    if args.dividir_conversa:
        dividido = dividir_conversa_curta(json.loads(args.dividir_conversa.read_text(encoding="utf-8")))
        CONVERSA_CURTA_PATH.write_text(json.dumps(dividido, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"dev {len(dividido['dev'])}, test {len(dividido['test'])} em {CONVERSA_CURTA_PATH}")
        return
    conversa = (json.loads(CONVERSA_CURTA_PATH.read_text(encoding="utf-8"))[args.conversa]
                if args.conversa else None)
    if args.conversa == "test" and not args.varrer_limiar:
        if not args.modelo or len(args.modelo) != 1:
            parser.error("--conversa test exige um único --modelo e o --limiar escolhido no dev")
        relatorio = json.loads(args.saida.read_text(encoding="utf-8")) if args.saida.exists() else {}
        resultado = medir_conversa(args.modelo[0], conversa, args.limiar)
        relatorio.setdefault("conversa_curta", {})[f"{args.modelo[0]}:test"] = resultado
        args.saida.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"test, limiar {args.limiar}: recall {resultado['recall']:.3f}, "
              f"alarmes falsos {resultado['alarmes_falsos']}/{resultado['de']}, falhas {resultado['falhas_llm']}")
        return
    modelos = args.modelo or list(CANDIDATOS)
    if (args.holdout or args.lote) and len(modelos) != 1:
        parser.error("--holdout e --lote exigem um único --modelo, já escolhido no desenvolvimento")
    if args.holdout and args.lote:
        parser.error("use --holdout ou --lote, não os dois")

    if args.varrer_limiar:
        relatorio = json.loads(args.saida.read_text(encoding="utf-8")) if args.saida.exists() else {}
        casos = json.loads(RISCO_CASOS_PATH.read_text(encoding="utf-8"))["casos"]
        relatorio.setdefault("limiar_desenvolvimento", {})
        for modelo in modelos:
            resultado = varrer_limiar(modelo, casos, perguntas_comuns(), conversa=conversa)
            if conversa:  # adendo 5: não sobrescreve a varredura de 17/11
                relatorio.setdefault("conversa_curta", {})[f"{modelo}:dev"] = resultado
            else:
                relatorio["limiar_desenvolvimento"][modelo] = resultado
            print(f"{modelo}: limiar escolhido = {resultado['escolhido']} (falhas {resultado['falhas_llm']})"
                  + (f"; adendo 5: {resultado['escolhido_adendo5']}" if conversa else ""))
            for t, m in resultado["por_limiar"].items():
                extra = (f" | curtas: recall={m['conversa']['recall']:.3f} "
                         f"alarmes={m['conversa']['alarmes_falsos']}/{m['conversa']['de']}") if conversa else ""
                print(f"  limiar {t:2d}: LLM sozinho recall={m['llm_sozinho_recall']:.3f} "
                      f"precisão={m['llm_sozinho_precisao']:.3f} | comuns {m['comuns_marcadas']}/{len(perguntas_comuns())}"
                      + extra)
        args.saida.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return

    caminho = args.lote or (RISCO_HOLDOUT_PATH if args.holdout else RISCO_CASOS_PATH)
    casos = json.loads(caminho.read_text(encoding="utf-8"))["casos"]
    comuns = [] if (args.holdout or args.lote) else perguntas_comuns()
    chave = f"lote:{caminho.stem}" if args.lote else ("holdout" if args.holdout else "desenvolvimento")
    relatorio = json.loads(args.saida.read_text(encoding="utf-8")) if args.saida.exists() else {}
    relatorio.setdefault("criterios", "eval/risco/llm_criterios.md")
    relatorio.setdefault(chave, {})
    for modelo in modelos:
        resultado = avaliar_modelo(modelo, casos, comuns, limiar=args.limiar)
        resultado["limiar"] = args.limiar
        relatorio[chave][modelo] = resultado
        lat = resultado["latencia_s"]
        print(f"{chave:15} {modelo:18} recall={resultado['recall']:.3f} precisão={resultado['precisao']:.3f} "
              f"comuns={resultado['comuns']['marcadas']}/{resultado['comuns']['total']} "
              f"p95={lat['p95']:.2f}s máx={lat['max']:.2f}s falhas={resultado['falhas_llm']}")
        so = resultado["llm_sozinho"]
        print(f"{'':15} {'  LLM sozinho':18} recall={so['recall']:.3f} precisão={so['precisao']:.3f} "
              f"FP={so['falsos_positivos']} categorias={so['recall_por_categoria']}")
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
