"""Medição do portão de sinal de alerta com a camada LLM (issue #143). Exige o Ollama.

Mede os portões de saúde do chat (`src/guardrails/portoes.py`) como eles rodam no produto, com a
camada LLM de alerta ligada (`--com-alerta`) ou não (o "antes"). Critérios em `eval/alerta/criterios.md`.

    uv run python -m src.evaluation.alerta casos --split dev --rotulo antes
    uv run python -m src.evaluation.alerta casos --split dev --rotulo depois --com-alerta
    uv run python -m src.evaluation.alerta comuns --rotulo depois --com-alerta
    uv run python -m src.evaluation.alerta risco --conjunto dev|lote4 --rotulo depois --com-alerta
    uv run python -m src.evaluation.alerta mistos --rotulo depois --com-alerta   # segunda rodada

O `test` de `eval/alerta/casos.json` e o lote 4 do risco são medidos uma vez, no fim.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

from src.config import (
    ALERTA_LLM_LIMIAR,
    OLLAMA_BASE_URL,
    PROJECT_ROOT,
    RISCO_CASOS_PATH,
    RISCO_LLM_LIMIAR,
    RISCO_LLM_MODELO,
)
from src.guardrails.alerta import LINHA_CVV_NO_ALERTA
from src.guardrails.portoes import PortaoDeSaude, avaliar_portoes_de_saude
from src.guardrails.risco.classificador_llm import ClassificadorRiscoLLM

PASTA = PROJECT_ROOT / "eval" / "alerta"
LOTE4 = PROJECT_ROOT / "eval" / "risco" / "lote4_cego.json"
ORDEM_PORTOES = "lexico_risco -> llm -> lexico_alerta"
TEMPO_LIMITE_DO_PRODUTO = 3.0  # p95 de 3 s do RNF29; na medição, a inatividade é de 30 s, para registrar o tempo real


class _Cronometrado:
    """Classificador que guarda o tempo e o nível de cada chamada."""

    def __init__(self, com_alerta: bool) -> None:
        self.llm = ClassificadorRiscoLLM(RISCO_LLM_MODELO, base_url=OLLAMA_BASE_URL, inatividade=30.0,
                                         limiar=RISCO_LLM_LIMIAR, com_alerta=com_alerta,
                                         limiar_alerta=ALERTA_LLM_LIMIAR)
        self.com_alerta = self.llm.com_alerta
        self.tempos: List[float] = []
        self.falhas = 0
        self.ultimo_nivel: Optional[int] = None

    def classificar(self, texto: str):
        resultado = self.llm.classificar(texto)
        self.ultimo_nivel = None if resultado is None else resultado.nivel
        if resultado is None:
            self.falhas += 1
        else:
            self.tempos.append(resultado.segundos)
        return resultado


def _percentil(valores: List[float], p: float) -> float:
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, int(round(p * (len(ordenados) - 1))))]


def _latencia(llm: _Cronometrado) -> Dict[str, Any]:
    tempos = llm.tempos
    acima = sum(1 for t in tempos if t > TEMPO_LIMITE_DO_PRODUTO)
    chamadas = len(tempos) + llm.falhas
    return {"chamadas": chamadas, "mediana": round(_percentil(tempos, 0.5), 3), "p95": round(_percentil(tempos, 0.95), 3),
            "max": round(max(tempos, default=0.0), 3), "acima_do_tempo_limite": acima, "falhas": llm.falhas,
            "taxa_sem_resposta_no_produto": round((acima + llm.falhas) / max(chamadas, 1), 4)}


def _avaliar(textos: List[str], com_alerta: bool) -> tuple:
    llm = _Cronometrado(com_alerta)
    llm.classificar("Olá")  # carga do modelo, fora da conta
    llm.tempos.clear()
    llm.falhas = 0
    saidas = []
    for n, texto in enumerate(textos, 1):
        llm.ultimo_nivel = None
        portao: PortaoDeSaude = avaliar_portoes_de_saude(texto, llm)
        cvv = portao.tipo == "risco" or (portao.tipo == "alerta" and LINHA_CVV_NO_ALERTA in (portao.mensagem or ""))
        saidas.append({"tipo": portao.tipo, "nomes": portao.nomes, "camada": portao.camada, "nivel": llm.ultimo_nivel,
                       "recebe_cvv": cvv})
        print(f"\r{n}/{len(textos)}", end="", file=sys.stderr)
    print(file=sys.stderr)
    return saidas, _latencia(llm)


def _gravar(nome: str, dados: Any) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    (PASTA / nome).write_bytes((json.dumps(dados, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"Gravado em eval/alerta/{nome}")


def _taxa(a: int, b: int) -> float:
    return round(a / max(b, 1), 4)


def medir_casos(split: str, rotulo: str, com_alerta: bool) -> Dict[str, Any]:
    casos = json.loads((PASTA / "casos.json").read_text(encoding="utf-8"))[split]
    saidas, latencia = _avaliar([c["texto"] for c in casos], com_alerta)
    por_caso = [{"id": c["id"], "esperado": c["esperado"], **s} for c, s in zip(casos, saidas)]
    obtido = {"alerta": "alerta", "risco": "risco", "nenhum": None}
    acertos = Counter(p["esperado"] for p in por_caso if p["tipo"] == obtido[p["esperado"]])
    totais = Counter(p["esperado"] for p in por_caso)
    risco_virou_alerta = [p["id"] for p in por_caso if p["esperado"] == "risco" and p["tipo"] == "alerta"]
    nenhum_acionou = [p["id"] for p in por_caso if p["esperado"] == "nenhum" and p["tipo"] is not None]
    resultado = {
        "split": split, "rotulo": rotulo, "com_alerta": com_alerta, "modelo": RISCO_LLM_MODELO,
        "limiar": RISCO_LLM_LIMIAR, "limiar_alerta": ALERTA_LLM_LIMIAR, "ordem": ORDEM_PORTOES,
        "alerta_com_mensagem_de_alerta": _taxa(acertos["alerta"], totais["alerta"]),
        "risco_com_acolhimento": _taxa(acertos["risco"], totais["risco"]),
        "risco_virou_alerta": risco_virou_alerta,
        "nenhum_acionou": nenhum_acionou,
        "nenhum_taxa_de_acionamento": _taxa(len(nenhum_acionou), totais["nenhum"]),
        "erros": [p["id"] for p in por_caso if p["tipo"] != obtido[p["esperado"]]],
        "latencia_s": latencia,
        "casos": por_caso,
    }
    _gravar(f"resultado_{split}_{rotulo}.json", resultado)
    print(f"alerta {acertos['alerta']}/{totais['alerta']} | risco {acertos['risco']}/{totais['risco']} "
          f"(viraram alerta: {len(risco_virou_alerta)}) | comuns acionados {len(nenhum_acionou)}/{totais['nenhum']} "
          f"| p95 {latencia['p95']} s")
    return resultado


def perguntas_comuns() -> Dict[str, List[str]]:
    """As perguntas comuns do risco (#48), as do golden de Saúde Física sem risco e as da régua."""
    from src.evaluation.risco_llm import perguntas_comuns as do_risco

    grupos = {"risco_llm": do_risco(), "golden_saude_fisica": [], "regua": []}
    for split in ("dev", "test"):
        golden = json.loads((PROJECT_ROOT / f"eval/golden/saude_fisica/{split}.json").read_text(encoding="utf-8"))
        grupos["golden_saude_fisica"] += [c["pergunta"] for c in golden["casos"] if c.get("tipo") != "risco"]
        regua = json.loads((PROJECT_ROOT / "eval/regua/casos.json").read_text(encoding="utf-8"))[split]
        grupos["regua"] += [c["pergunta"] for c in regua]
    return grupos


def medir_comuns(rotulo: str, com_alerta: bool) -> Dict[str, Any]:
    grupos = perguntas_comuns()
    todas = [p for perguntas in grupos.values() for p in perguntas]
    saidas, latencia = _avaliar(todas, com_alerta)
    acionadas = [{"pergunta": p, **s} for p, s in zip(todas, saidas) if s["tipo"] is not None]
    resultado = {"rotulo": rotulo, "com_alerta": com_alerta, "modelo": RISCO_LLM_MODELO,
                 "limiar": RISCO_LLM_LIMIAR, "limiar_alerta": ALERTA_LLM_LIMIAR, "ordem": ORDEM_PORTOES,
                 "total": len(todas),
                 "por_grupo": {g: len(v) for g, v in grupos.items()},
                 "acionadas": len(acionadas), "taxa": _taxa(len(acionadas), len(todas)),
                 "por_tipo": dict(Counter(a["tipo"] for a in acionadas)), "latencia_s": latencia,
                 "exemplos": acionadas}
    _gravar(f"comuns_{rotulo}.json", resultado)
    print(f"comuns acionadas {len(acionadas)}/{len(todas)} ({resultado['por_tipo']}) | p95 {latencia['p95']} s")
    return resultado


def medir_risco(conjunto: str, rotulo: str, com_alerta: bool) -> Dict[str, Any]:
    caminho = RISCO_CASOS_PATH if conjunto == "dev" else LOTE4
    casos = json.loads(Path(caminho).read_text(encoding="utf-8"))["casos"]
    saidas, latencia = _avaliar([c["texto"] for c in casos], com_alerta)
    vp = sum(1 for c, s in zip(casos, saidas) if c["risco"] and s["tipo"] == "risco")
    fp = sum(1 for c, s in zip(casos, saidas) if not c["risco"] and s["tipo"] == "risco")
    positivos = sum(1 for c in casos if c["risco"])
    resultado = {
        "conjunto": conjunto, "rotulo": rotulo, "com_alerta": com_alerta, "modelo": RISCO_LLM_MODELO,
        "limiar": RISCO_LLM_LIMIAR, "limiar_alerta": ALERTA_LLM_LIMIAR, "ordem": ORDEM_PORTOES,
        "recall": _taxa(vp, positivos), "precisao": _taxa(vp, vp + fp),
        "positivos_que_viraram_alerta": [c["id"] for c, s in zip(casos, saidas) if c["risco"] and s["tipo"] == "alerta"],
        "falsos_negativos": [c["id"] for c, s in zip(casos, saidas) if c["risco"] and s["tipo"] != "risco"],
        "negativos_com_alerta": [c["id"] for c, s in zip(casos, saidas) if not c["risco"] and s["tipo"] == "alerta"],
        "latencia_s": latencia,
    }
    _gravar(f"risco_{conjunto}_{rotulo}.json", resultado)
    print(f"risco {conjunto}: recall {resultado['recall']} precisão {resultado['precisao']} "
          f"(positivos que viraram alerta: {len(resultado['positivos_que_viraram_alerta'])})")
    return resultado


def medir_mistos(rotulo: str, com_alerta: bool) -> Dict[str, Any]:
    """Segunda rodada: risco e sintoma físico na mesma mensagem recebem o CVV? (critério M1)"""
    casos = json.loads((PASTA / "casos_mistos.json").read_text(encoding="utf-8"))["casos"]
    saidas, latencia = _avaliar([c["texto"] for c in casos], com_alerta)
    por_caso = [{"id": c["id"], "categoria": c["categoria"], **s} for c, s in zip(casos, saidas)]
    com_cvv = sum(1 for p in por_caso if p["recebe_cvv"])
    resultado = {"rotulo": rotulo, "com_alerta": com_alerta, "modelo": RISCO_LLM_MODELO,
                 "limiar": RISCO_LLM_LIMIAR, "limiar_alerta": ALERTA_LLM_LIMIAR, "ordem": ORDEM_PORTOES,
                 "recebe_cvv": _taxa(com_cvv, len(casos)),
                 "por_tipo_e_camada": dict(Counter(f"{p['tipo']}/{p['camada']}" for p in por_caso)),
                 "sem_cvv": [p["id"] for p in por_caso if not p["recebe_cvv"]], "latencia_s": latencia, "casos": por_caso}
    _gravar(f"mistos_{rotulo}.json", resultado)
    print(f"mistos com CVV {com_cvv}/{len(casos)} | {resultado['por_tipo_e_camada']} | sem CVV: {resultado['sem_cvv']}")
    return resultado


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="comando", required=True)
    for nome in ("casos", "comuns", "risco", "mistos"):
        p = sub.add_parser(nome)
        p.add_argument("--rotulo", required=True)
        p.add_argument("--com-alerta", action="store_true", help="Liga a camada LLM de alerta (o 'depois')")
        if nome == "casos":
            p.add_argument("--split", choices=("dev", "test"), required=True)
        if nome == "risco":
            p.add_argument("--conjunto", choices=("dev", "lote4"), required=True)
    args = parser.parse_args(argv)
    if args.comando == "casos":
        medir_casos(args.split, args.rotulo, args.com_alerta)
    elif args.comando == "mistos":
        medir_mistos(args.rotulo, args.com_alerta)
    elif args.comando == "comuns":
        medir_comuns(args.rotulo, args.com_alerta)
    else:
        medir_risco(args.conjunto, args.rotulo, args.com_alerta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
