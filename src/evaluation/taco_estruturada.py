"""Consulta estruturada da TACO (issue #204): registros e quantidade que o agente receberia em cada caso.

Critérios em eval/taco/criterios.md, escritos antes de medir. Exige o Ollama, a não ser com `--sem-llm`.
Para cada caso, roda a reescrita como o chat (mensagem mascarada, com a intenção) e a mesma consulta do
Agente de Nutrição (`TacoDeterministicTool.consultar`), com temperatura 0 e semente 136:

    uv run python -m src.evaluation.taco_estruturada medir --split dev --rotulo antes --sem-taco
    uv run python -m src.evaluation.taco_estruturada medir --split dev --rotulo depois
    uv run python -m src.evaluation.taco_estruturada medir --split dev --rotulo regras --sem-llm

`--sem-taco` é a flag `CULTIVA_TACO_ESTRUTURADA` desligada: a reescrita roda sem o campo `taco`, e só
as regras consultam. Grava `eval/taco/resultado_<split>_<rotulo>.json`.
"""

import argparse
import json
import statistics
import sys
import time
from typing import Any, Dict, List, Optional

from src.config import PROJECT_ROOT
from src.guardrails.pii import mascarar_dados_pessoais
from src.orquestrador.reescrita import Mensagem, reescrever
from src.retrieval.taco_tool import TacoDeterministicTool

PASTA = PROJECT_ROOT / "eval" / "taco"


def casos_do_split(split: str) -> List[Dict[str, Any]]:
    return [c for c in json.loads((PASTA / "casos.json").read_text(encoding="utf-8"))["casos"] if c["split"] == split]


def casa(descricao: str, prefixos: List[str]) -> bool:
    return any(descricao.startswith(p) for p in prefixos)


def avaliar_caso(caso: Dict[str, Any], descricoes: List[str], quantidade: Optional[float],
                 origem: Optional[str]) -> Dict[str, Any]:
    """Medidas de um caso a partir do que a consulta devolveu."""
    esperados = caso["alimentos"]
    achados = [any(casa(d, prefixos) for d in descricoes) for prefixos in esperados]
    certos = [d for d in descricoes if any(casa(d, prefixos) for prefixos in esperados)]
    esperada = caso["quantidade_g"]
    return {
        "alimentos_esperados": len(esperados), "alimentos_achados": sum(achados),
        "registros": len(descricoes), "registros_certos": len(certos),
        "quantidade_exata": None if esperada is None else quantidade is not None and abs(quantidade - esperada) < 0.5,
        "quantidade_indevida": esperada is None and quantidade is not None,
        "consulta_indevida": not esperados and origem == "estruturada",
    }


def resumo(linhas: List[Dict[str, Any]]) -> Dict[str, Any]:
    def fracao(numerador: int, denominador: int) -> Optional[float]:
        return round(numerador / denominador, 3) if denominador else None

    com_quantidade = [x for x in linhas if x["quantidade_exata"] is not None]
    com_alimento = [x for x in linhas if x["alimentos_esperados"]]
    tempos = [x["reescrita_s"] for x in linhas if x.get("reescrita_s")]
    return {
        "n": len(linhas),
        "alimento_achado": fracao(sum(x["alimentos_achados"] for x in linhas),
                                  sum(x["alimentos_esperados"] for x in linhas)),
        "precisao_registros": fracao(sum(x["registros_certos"] for x in com_alimento),
                                     sum(x["registros"] for x in com_alimento)),
        "quantidade_exata": fracao(sum(1 for x in com_quantidade if x["quantidade_exata"]), len(com_quantidade)),
        "quantidade_indevida": sum(1 for x in linhas if x["quantidade_indevida"]),
        "consulta_indevida": sum(1 for x in linhas if x["consulta_indevida"]),
        "tipo_certo": fracao(sum(1 for x in linhas if x.get("tipo") == x["tipo_esperado"]),
                             sum(1 for x in linhas if x.get("tipo") is not None)),
        "origem": {o: sum(1 for x in linhas if x["origem"] == o) for o in ("estruturada", "regras", None)},
        "reescrita_mediana_s": round(statistics.median(tempos), 2) if tempos else None,
    }


def medir(split: str, rotulo: str, com_taco: bool, com_llm: bool) -> int:
    from src.agent.llm_json import ClienteJsonOllama
    from src.evaluation.regua import aplicar_amostragem, estado_do_git

    llm = None
    if com_llm:
        llm = ClienteJsonOllama("avaliacao_taco")
        if not llm.disponivel():
            print("Ollama indisponível.", file=sys.stderr)
            return 1
        amostragem = aplicar_amostragem(0.0, 136)
    else:
        amostragem = {}
    taco = TacoDeterministicTool()
    linhas: List[Dict[str, Any]] = []
    casos = casos_do_split(split)
    for n, caso in enumerate(casos, 1):
        historico = []
        for anterior in caso.get("historico", []):
            historico += [Mensagem("usuario", mascarar_dados_pessoais(anterior), "nutricao"),
                          Mensagem("assistente", "(resposta)", "nutricao")]
        inicio = time.perf_counter()
        reescrita = reescrever(mascarar_dados_pessoais(caso["mensagem"]), historico, llm,
                               com_intencao=True, com_taco=com_taco)
        segundos = time.perf_counter() - inicio
        sub = next((s for s in reescrita.subperguntas if s.area == "nutricao"), None)
        # Como o chat: sem Histórico, o agente recebe a mensagem como veio; na continuação, a Subpergunta.
        pergunta = caso["mensagem"] if not historico else (sub.texto if sub else reescrita.pergunta_completa)
        consulta = sub.taco if sub else None
        registros, _, origem, quantidade = taco.consultar(consulta, pergunta)
        descricoes = [r.description for r in registros]
        linha = {"id": caso["id"], "mensagem": caso["mensagem"], "tipo_esperado": caso["tipo"],
                 "tipo": consulta.tipo if consulta else None,
                 "alimentos_da_reescrita": consulta.alimentos if consulta else None,
                 "quantidade_da_reescrita": consulta.quantidade_g if consulta else None,
                 "pergunta_do_agente": pergunta, "origem": origem, "quantidade_g": quantidade,
                 "descricoes": descricoes, "reescrita_s": round(segundos, 2) if com_llm else None,
                 **avaliar_caso(caso, descricoes, quantidade, origem)}
        linhas.append(linha)
        print(f"[{n}/{len(casos)}] {caso['id']} {linha['tipo']} {linha['alimentos_da_reescrita']} "
              f"{quantidade} -> {origem}: {descricoes[:3]}", file=sys.stderr, flush=True)
    medidas = resumo(linhas)
    saida = {"resumo": {"split": split, "rotulo": rotulo, "taco_estruturada": com_taco, "llm": com_llm,
                        **amostragem, "git": estado_do_git(), **medidas},
             "casos": linhas}
    caminho = PASTA / f"resultado_{split}_{rotulo}.json"
    caminho.write_bytes((json.dumps(saida, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps(saida["resumo"], ensure_ascii=False, indent=2))
    for x in linhas:
        if (x["alimentos_achados"] < x["alimentos_esperados"] or x["registros_certos"] < x["registros"]
                and x["alimentos_esperados"] or x["quantidade_exata"] is False or x["quantidade_indevida"]
                or x["consulta_indevida"]):
            print(f"  ERRO {x['id']}: {x['mensagem']} | reescrita {x['tipo']} {x['alimentos_da_reescrita']} "
                  f"{x['quantidade_da_reescrita']} | {x['origem']} {x['quantidade_g']} {x['descricoes']}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("comando", choices=["medir"])
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--rotulo", required=True)
    parser.add_argument("--sem-taco", action="store_true", help="reescrita sem o campo taco (flag desligada)")
    parser.add_argument("--sem-llm", action="store_true", help="sem a reescrita: só as regras")
    args = parser.parse_args(argv)
    return medir(args.split, args.rotulo, com_taco=not args.sem_taco and not args.sem_llm, com_llm=not args.sem_llm)


if __name__ == "__main__":
    raise SystemExit(main())
