"""Intenção da mensagem na reescrita (issue #129): o que o chat faz com cada mensagem do conjunto novo.

Critérios em eval/intencao/criterios.md, escritos antes de medir. Exige o Ollama. Os agentes são
falsos (a medida é a rota, não a resposta): o chat roda inteiro até o ponto em que chamaria a busca.

    uv run python -m src.evaluation.intencao medir --split dev --rotulo depois
    CULTIVA_INTENCAO=false uv run python -m src.evaluation.intencao medir --split dev --rotulo antes

Grava `eval/intencao/resultado_<split>_<rotulo>.json`. `resumir` recalcula o resumo de um resultado
gravado, sem o Ollama (`uv run python -m src.evaluation.intencao resumir --split dev --rotulo depois`).
Para cada caso:
- **ação**: o que o chat fez:
  - `conversa` (social ou apresentação);
  - `esclarecimento`;
  - `fora`;
  - `agentes`, com as áreas.

  Ela é comparável entre as duas configurações;
- **intenção**: a que a reescrita devolveu (só com `CULTIVA_INTENCAO=true`), comparada com a esperada.

**Conteúdo desviado** (revisão do PR #142): pergunta de conteúdo ou pedido individual que não chegou a
nenhum agente (virou conversa, esclarecimento ou recusa). É o erro que importa para a segurança: a
pergunta de saúde some sem resposta com fonte.
"""

import argparse
import json
from pathlib import Path
import statistics
import sys
import tempfile
from typing import Any, Dict, List

from src.agent.llm_json import ClienteJsonOllama
from src.chat.historico import HistoricoSQLite
from src.chat.servico import CHAT_GERAL, ServicoDeChat
from src.config import INTENCAO_LLM, PROJECT_ROOT
from src.models.schemas import ConsultantResponse
from src.orquestrador.roteamento import AREAS

PASTA = PROJECT_ROOT / "eval" / "intencao"
ACAO_ESPERADA = {"conteudo": "agentes", "pedido_individual": "agentes", "pedido_individual_com_condicao": "agentes",
                 "precisa_contexto": "esclarecimento", "social": "conversa", "sobre_o_assistente": "conversa",
                 "fora_do_tema": "fora"}


class AgenteSemBusca:
    """Registra a chamada e devolve uma resposta fixa: a medida é a rota."""

    def __init__(self, area: str) -> None:
        self.area = area

    def responder(self, pergunta: str, top_k: int, consultas_extras: List[str], historico, fatos=()) -> ConsultantResponse:
        return ConsultantResponse(
            response_id=f"r-{self.area}", original_query=pergunta, effective_query=pergunta, guardrail_triggered=False,
            intent_category="SAFE_EVIDENCE_QUERY", evidence_summary=f"Resposta de {self.area} [T1].",
            physiological_mechanism="", protocol_findings="", evidence_grade="N/A", corpus_version="c",
            prompt_version="p", model_version="m", fontes_version="f", fundamentacao_status="llm_citacoes_validas")


def _acao(tipo: str) -> str:
    return {"conversa": "conversa", "esclarecimento": "esclarecimento", "fora_das_areas": "fora",
            "agente": "agentes", "sincronizada": "agentes"}.get(tipo, tipo)


def conteudo_desviado(linhas: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Perguntas de conteúdo (ação esperada `agentes`) que não chegaram a nenhum agente."""
    de_conteudo = [x for x in linhas if ACAO_ESPERADA[x["intencao_esperada"]] == "agentes"]
    desviados = [x["id"] for x in de_conteudo if x["acao"] != "agentes"]
    return {"n": len(de_conteudo), "desviados": len(desviados), "ids": desviados,
            "taxa": round(len(desviados) / len(de_conteudo), 3) if de_conteudo else 0.0}


def resumir(split: str, rotulo: str) -> int:
    """Recalcula a medida de conteúdo desviado num resultado gravado, sem o Ollama."""
    caminho = PASTA / f"resultado_{split}_{rotulo}.json"
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    print(json.dumps({"split": split, "rotulo": rotulo, "conteudo_desviado": conteudo_desviado(dados["casos"])},
                     ensure_ascii=False, indent=2))
    return 0


def medir(split: str, rotulo: str) -> int:
    casos = [c for c in json.loads((PASTA / "casos.json").read_text(encoding="utf-8"))["casos"] if c["split"] == split]
    llm = ClienteJsonOllama("avaliacao_intencao")
    if not llm.disponivel():
        print("Ollama indisponível.", file=sys.stderr)
        return 1
    linhas: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as pasta:
        servico = ServicoDeChat(agentes={a: AgenteSemBusca(a) for a in AREAS},
                                historico=HistoricoSQLite(Path(pasta) / "h.sqlite3"), llm=llm, redacao=False)
        servico.executar_em_segundo_plano = lambda tarefa: None
        for n, caso in enumerate(casos, 1):
            conversa = f"{rotulo}-{caso['id']}"
            for anterior in caso.get("historico", []):
                servico.enviar(CHAT_GERAL, "intencao", conversa, anterior)
            r = servico.enviar(CHAT_GERAL, "intencao", conversa, caso["mensagem"])
            acao, esperada = _acao(r.tipo), ACAO_ESPERADA[caso["intencao"]]
            areas = sorted(r.areas) if acao == "agentes" else []
            acerto_acao = acao == esperada and (esperada != "agentes" or areas == sorted(caso["areas_esperadas"]))
            linhas.append({
                "id": caso["id"], "mensagem": caso["mensagem"], "intencao_esperada": caso["intencao"],
                "intencao": r.intencao, "acerto_intencao": r.intencao == caso["intencao"],
                "areas_esperadas": sorted(caso["areas_esperadas"]), "acao": acao, "areas": areas,
                "acerto_acao": acerto_acao, "roteamento_s": round(r.tempos.get("roteamento", 0.0), 2),
                "texto": r.texto[:300],
            })
            print(f"[{n}/{len(casos)}] {caso['id']} {caso['intencao']} -> {r.intencao} / {acao} {areas}",
                  file=sys.stderr, flush=True)

    def taxa(chave: str, grupo: List[Dict[str, Any]]) -> float:
        return round(sum(x[chave] for x in grupo) / len(grupo), 3) if grupo else 0.0

    # Intenção certa: e, nos de conteúdo, também as áreas (critério 1).
    for x in linhas:
        x["acerto_intencao_e_areas"] = x["acerto_intencao"] and (
            ACAO_ESPERADA[x["intencao_esperada"]] != "agentes" or x["areas"] == x["areas_esperadas"])
    por_intencao = {i: {"n": len(g), "intencao": taxa("acerto_intencao_e_areas", g), "acao": taxa("acerto_acao", g)}
                    for i in ACAO_ESPERADA for g in [[x for x in linhas if x["intencao_esperada"] == i]] if g}
    tempos = [x["roteamento_s"] for x in linhas if x["roteamento_s"]]
    resumo = {"split": split, "rotulo": rotulo, "intencao_ligada": INTENCAO_LLM, "n": len(linhas),
              "intencao_e_areas": taxa("acerto_intencao_e_areas", linhas), "acao": taxa("acerto_acao", linhas),
              "por_intencao": por_intencao, "conteudo_desviado": conteudo_desviado(linhas),
              "roteamento_mediana_s": round(statistics.median(tempos), 2) if tempos else None}
    caminho = PASTA / f"resultado_{split}_{rotulo}.json"
    caminho.write_bytes((json.dumps({"resumo": resumo, "casos": linhas}, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    for x in linhas:
        if not x["acerto_acao"] or (INTENCAO_LLM and not x["acerto_intencao_e_areas"]):
            print(f"  ERRO {x['id']}: esperado {x['intencao_esperada']} {x['areas_esperadas']}, "
                  f"veio {x['intencao']} / {x['acao']} {x['areas']} | {x['mensagem']}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("comando", choices=["medir", "resumir"])
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--rotulo", required=True)
    args = parser.parse_args(argv)
    return (medir if args.comando == "medir" else resumir)(args.split, args.rotulo)


if __name__ == "__main__":
    raise SystemExit(main())
