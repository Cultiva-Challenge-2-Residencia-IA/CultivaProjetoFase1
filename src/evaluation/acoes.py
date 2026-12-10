"""Medição das ações propostas (issue #180; critérios em eval/acoes/criterios.md).

Roda o caminho do produto, `propor_acoes` (pré-filtro mais a chamada ao LLM), em cada caso, com o
contexto fixo dos critérios, e compara com o esperado.

    uv run python -m src.evaluation.acoes medir --split dev --execucao 1
"""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

from src.agent.llm_json import ClienteJsonOllama
from src.evaluation.regua import aplicar_amostragem
from src.orquestrador.acoes import pode_ter_acao, propor_acoes
from src.orquestrador.contexto_app import ContextoDoApp
from src.retrieval.hybrid_retriever import normalize_text

PASTA = Path("eval/acoes")
CONTEXTO = ContextoDoApp(data_local="2026-12-10", nutricao={"refeicoes": [
    {"id": "m-cafe", "nome": "Café da manhã"}, {"id": "m-almoco", "nome": "Almoço"},
    {"id": "m-lanche", "nome": "Lanche da tarde"}, {"id": "m-jantar", "nome": "Jantar"}]})
CAMPOS_EXATOS = ("due_date", "due_time", "category", "amount", "mealId", "status")


def argumentos_conferem(esperado: Dict[str, Any], recebido: Dict[str, Any]) -> bool:
    for campo, valor in esperado.items():
        if campo == "label_termos":
            label = normalize_text(str(recebido.get("label", "")))
            if not all(normalize_text(t) in label for t in valor):
                return False
        elif campo in CAMPOS_EXATOS and recebido.get(campo) != valor:
            return False
    return True


def pontuar(caso: Dict[str, Any], acoes: List[Dict[str, Any]]) -> Dict[str, Any]:
    esperado = caso["esperado"]
    if not esperado:
        return {"com_acao": False, "indevida": bool(acoes)}
    tipos_ok = sorted(e["tipo"] for e in esperado) == sorted(a["tipo"] for a in acoes)
    args_ok = tipos_ok and all(any(a["tipo"] == e["tipo"] and argumentos_conferem(e["argumentos"], a["argumentos"])
                                   for a in acoes) for e in esperado)
    return {"com_acao": True, "tipo_ok": tipos_ok, "argumentos_ok": args_ok}


def medir(split: str, execucao: int) -> int:
    aplicar_amostragem(0.0, 136)
    casos = json.loads((PASTA / f"casos_{split}.json").read_text(encoding="utf-8"))["casos"]
    llm = ClienteJsonOllama("acoes", num_predict=512)
    linhas, tempos_llm = [], []
    for caso in casos:
        passou = pode_ter_acao(caso["mensagem"])
        inicio = time.perf_counter()
        acoes = [a.model_dump() for a in propor_acoes(caso["mensagem"], CONTEXTO, llm)]
        segundos = time.perf_counter() - inicio
        if passou:
            tempos_llm.append(segundos)
        linhas.append({"id": caso["id"], "pre_filtro": passou, "acoes": acoes, "segundos": round(segundos, 3),
                       **pontuar(caso, acoes)})
        print(f"{caso['id']}: {[a['tipo'] for a in acoes]}", flush=True)
    com = [linha for linha in linhas if linha["com_acao"]]
    sem = [linha for linha in linhas if not linha["com_acao"]]
    resumo = {
        "split": split, "execucao": execucao, "casos": len(linhas),
        "acerto_tipo": round(sum(linha["tipo_ok"] for linha in com) / len(com), 3),
        "argumentos_corretos": round(sum(linha["argumentos_ok"] for linha in com) / len(com), 3),
        "acao_indevida": round(sum(linha["indevida"] for linha in sem) / len(sem), 3),
        "indevidas": [linha["id"] for linha in sem if linha["indevida"]],
        "erros_de_tipo": [linha["id"] for linha in com if not linha["tipo_ok"]],
        "erros_de_argumento": [linha["id"] for linha in com if linha["tipo_ok"] and not linha["argumentos_ok"]],
        "pre_filtro_perdeu": [linha["id"] for linha in com if not linha["pre_filtro"]],
        "fracao_que_chama_o_llm": round(sum(linha["pre_filtro"] for linha in linhas) / len(linhas), 3),
        "mediana_chamada_s": round(statistics.median(tempos_llm), 2) if tempos_llm else None,
    }
    saida = PASTA / f"resultado_{split}_e{execucao}.json"
    saida.write_text(json.dumps({"resumo": resumo, "casos": linhas}, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Ações propostas (issue #180).")
    parser.add_argument("comando", choices=["medir"])
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--execucao", type=int, default=1)
    args = parser.parse_args(argv)
    return medir(args.split, args.execucao)


if __name__ == "__main__":
    sys.exit(main())
