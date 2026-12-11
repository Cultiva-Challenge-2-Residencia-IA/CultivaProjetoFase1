"""Avaliação das 10 semanas sintéticas do resumo semanal (issue #181)."""

from __future__ import annotations

import argparse
import json
from typing import Any, Dict, List

from src.agent.llm_json import ClienteJsonOllama
from src.config import OLLAMA_NUM_PREDICT, PROJECT_ROOT
from src.orquestrador.resumo_semanal import PedidoResumoSemanal, gerar_resumo_semanal
from src.orquestrador.sincronizador import contem_causalidade, sugestao_prescritiva_ou_com_quantidade

CASOS_PATH = PROJECT_ROOT / "eval" / "resumo_semanal" / "casos.json"


def _llm_deterministico_de_avaliacao(sistema: str, usuario: str) -> Dict[str, Any]:
    """Gerador sintético determinístico para testar travas sem Ollama (não substitui o Ollama na revisão de texto real)."""
    dados = json.loads(usuario)
    if "dias_registrados" in dados and "registros_por_area" in dados:
        return {
            "frases": [
                "Há poucos dados registrados nesta semana (menos de 3 dias), sem base suficiente para identificar padrões entre áreas."
            ],
            "sugestoes": [
                {
                    "area": "geral",
                    "titulo": "Registrar mais alguns dias na próxima semana",
                    "descricao": "Anotar seus hábitos em alguns dias ajuda a visualizar sua rotina com calma.",
                }
            ],
        }
    if "resumos_por_area" in dados:
        frases = [item["resumo"] for item in dados["resumos_por_area"] if item.get("resumo")]
        sugestoes = [
            {
                "area": item["area"],
                "titulo": f"Organizar lembrete leve de {item['nome']}",
                "descricao": "Manter um lembrete simples e ajustável facilita o acompanhamento semanal sem pressão.",
            }
            for item in dados["resumos_por_area"]
        ]
        return {"frases": frases, "sugestoes": sugestoes[:3]}
    frases_reg = list(dados.get("registros") or []) + list(dados.get("estimativas") or [])
    return {
        "frases_registro": frases_reg,
        "frases_explicativas": [],
        "sugestoes": [
            {
                "area": dados.get("area", "geral"),
                "titulo": f"Revisar rotina semanal de {dados.get('nome_area', 'hábitos')}",
                "descricao": "Reservar um momento rápido na semana ajuda a ajustar prioridades no seu ritmo.",
            }
        ],
    }


def avaliar_casos(com_ollama: bool = False) -> List[Dict[str, Any]]:
    bruto = json.loads(CASOS_PATH.read_text(encoding="utf-8"))
    llm = ClienteJsonOllama("eval_resumo_semanal", num_predict=OLLAMA_NUM_PREDICT) if com_ollama else _llm_deterministico_de_avaliacao
    resultados: List[Dict[str, Any]] = []
    for caso in bruto["casos"]:
        pedido = PedidoResumoSemanal.model_validate(caso["pedido"])
        resp = gerar_resumo_semanal(pedido, usuario_id="usuario-eval", llm=llm, exigir_llm=com_ollama)
        consentidas = set(pedido.areas_consentidas or resp.por_area.keys())
        sem_nao_consentida = set(resp.por_area.keys()).issubset(consentidas)
        sem_causalidade = not contem_causalidade(resp.texto) and all(
            not contem_causalidade(r.texto) for r in resp.por_area.values()
        )
        sugestoes_ok = len(resp.sugestoes) <= 3 and all(
            not sugestao_prescritiva_ou_com_quantidade(f"{s.titulo} {s.descricao}") for s in resp.sugestoes
        )
        poucos_dados_ok = (not resp.poucos_dados) or ("menos de 3 dias" in resp.texto.lower() or "poucos dados" in resp.texto.lower())
        resultados.append({
            "id": caso["id"],
            "nome": caso["nome"],
            "poucos_dados": resp.poucos_dados,
            "areas_retornadas": list(resp.por_area.keys()),
            "n_sugestoes": len(resp.sugestoes),
            "sem_nao_consentida": sem_nao_consentida,
            "sem_causalidade": sem_causalidade,
            "sugestoes_ok": sugestoes_ok,
            "poucos_dados_ok": poucos_dados_ok,
            "texto": resp.texto,
            "sugestoes": [s.model_dump() for s in resp.sugestoes],
        })
    return resultados


def main() -> None:
    parser = argparse.ArgumentParser(description="Avalia as 10 semanas sintéticas do resumo semanal (#181).")
    parser.add_argument("--com-ollama", action="store_true", help="Usa o Ollama local (gemma4:e4b) em vez do gerador determinístico.")
    args = parser.parse_args()
    resultados = avaliar_casos(com_ollama=args.com_ollama)
    print(json.dumps(resultados, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
