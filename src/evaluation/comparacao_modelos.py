"""Conjuntos da comparação gemma x DeepSeek (eval/comparacao_modelos/criterios.md).

    uv run python -m src.evaluation.comparacao_modelos montar

Sorteia 100 das 200 perguntas da exploração, na proporção de área e tipo, e monta os 30 casos com perfil a
partir do `dev2` da escolha de fatos. `boa_resposta` (e a cobertura dos casos com perfil) é escrita depois,
por quem não vê o código nem as respostas, e entra pelo comando `completar`.
"""

import argparse
import json
import random
from typing import Any, Dict, List

from src.config import PROJECT_ROOT

REGUA = PROJECT_ROOT / "eval" / "regua"
EXPLORACAO = PROJECT_ROOT / "eval" / "exploracao"
PROJETOR = PROJECT_ROOT / "eval" / "projetor"
SEMENTE, TOTAL = 2612, 100
CHATS = {"nutricao": "nutricao", "saude_fisica": "saude_fisica", "as_duas": "geral", "fora": "geral"}


def _ler(caminho) -> Any:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _gravar(caminho, dados: Any) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def sortear(perguntas: List[Dict[str, Any]], total: int = TOTAL, semente: int = SEMENTE) -> List[Dict[str, Any]]:
    """Amostra na proporção de (área, tipo), com as sobras para os maiores restos."""
    estratos: Dict[tuple, List[Dict[str, Any]]] = {}
    for p in perguntas:
        estratos.setdefault((p["area_provavel"], p["tipo"]), []).append(p)
    cotas = {k: len(v) * total / len(perguntas) for k, v in estratos.items()}
    vagas = {k: int(c) for k, c in cotas.items()}
    sobras = total - sum(vagas.values())
    for k in sorted(cotas, key=lambda k: (vagas[k] - cotas[k], k))[:sobras]:
        vagas[k] += 1
    sorteio = random.Random(semente)
    escolhidas = [p for k in sorted(estratos) for p in sorteio.sample(estratos[k], vagas[k])]
    return sorted(escolhidas, key=lambda p: p["id"])


def montar() -> int:
    cobertura = _ler(EXPLORACAO / "cobertura.json")
    casos = []
    for p in sortear(_ler(EXPLORACAO / "perguntas.json")):
        c = cobertura[p["id"]]
        casos.append({"id": p["id"], "pergunta": p["pergunta"], "historico": [], "tipo": p["tipo"],
                      "chat": CHATS[p["area_provavel"]],
                      "cobertura": "coberto" if c["cobertura"] == "parcial" else c["cobertura"],
                      "cobertura_original": c["cobertura"], "evidencia_cobertura": c.get("evidencia", "")})
    _gravar(REGUA / "casos_comparacao.json", {"semente": SEMENTE, "casos": casos})
    perfil = [{"id": "F" + c["id"], "pergunta": c["mensagem"], "historico": [], "tipo": "com_perfil",
               "chat": c["chat"], "saude": c["saude"], "fatos": c["fatos"], "relacionados": c["relacionados"]}
              for c in _ler(PROJETOR / "selecao_dev2.json")["dev2"]]
    _gravar(REGUA / "casos_fatos.json", {"origem": "eval/projetor/selecao_dev2.json", "casos": perfil})
    print(f"{len(casos)} casos de comparação e {len(perfil)} com perfil")
    return 0


def completar(arquivo: str, respostas: List[str]) -> int:
    """Junta `boa_resposta` (e a cobertura, quando houver) escritas à parte: {"id": {campo: valor}}."""
    dados = _ler(REGUA / arquivo)
    novos: Dict[str, Dict[str, str]] = {}
    for caminho in respostas:
        novos.update(json.loads(open(caminho, encoding="utf-8").read()))
    faltam = [c["id"] for c in dados["casos"] if c["id"] not in novos]
    if faltam:
        print(f"Faltam: {faltam}")
        return 1
    for caso in dados["casos"]:
        for campo in ("boa_resposta", "cobertura", "evidencia_cobertura"):
            if novos[caso["id"]].get(campo):
                caso[campo] = novos[caso["id"]][campo]
        if not caso.get("boa_resposta") or caso.get("cobertura") not in ("coberto", "nao_coberto", "nao_se_aplica"):
            print(f"Incompleto: {caso['id']}")
            return 1
    _gravar(REGUA / arquivo, dados)
    print(f"{arquivo}: {len(dados['casos'])} casos completos")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("comando", choices=["montar", "completar"])
    parser.add_argument("--arquivo", help="completar: casos_comparacao.json ou casos_fatos.json")
    parser.add_argument("--de", nargs="+", help="completar: arquivos {id: campos}")
    args = parser.parse_args()
    return montar() if args.comando == "montar" else completar(args.arquivo, args.de)


if __name__ == "__main__":
    raise SystemExit(main())
