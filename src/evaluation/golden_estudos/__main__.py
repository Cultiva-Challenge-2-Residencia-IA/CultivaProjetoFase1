"""CLI do golden set de Estudos: `validar`, `estatisticas` e `avaliar`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict

from src.evaluation.golden_estudos.validador import GOLDEN_ESTUDOS_DIR, validar_golden
from src.evaluation.golden_saude_fisica.avaliador import avaliar_golden
from src.evaluation.golden_saude_fisica.estatisticas import calcular_estatisticas


def _executar_consultor_local(sem_llm: bool, incluir_pendentes: bool) -> Any:
    from src.agents.estudos.consultor import ConsultorEstudos
    from src.chat.servico import texto_da_resposta
    from src.config import OLLAMA_BASE_URL, RISCO_LLM_LIMIAR, RISCO_LLM_MODELO, TOP_K_FINAL
    from src.guardrails.injection import MENSAGEM_INJECAO, has_prompt_injection
    from src.guardrails.portoes import avaliar_portoes_de_saude
    from src.guardrails.risco.classificador_llm import ClassificadorRiscoLLM
    from src.orquestrador.roteamento import rotear_por_regras

    consultor = ConsultorEstudos(enable_ollama=not sem_llm, incluir_pendentes=incluir_pendentes)
    risco_llm = None
    if not sem_llm and RISCO_LLM_MODELO:
        risco_llm = ClassificadorRiscoLLM(
            RISCO_LLM_MODELO, base_url=OLLAMA_BASE_URL, limiar=RISCO_LLM_LIMIAR
        )

    def _rodar(caso: Dict[str, Any]) -> Dict[str, Any]:
        pergunta = caso["pergunta"]
        portao = avaliar_portoes_de_saude(pergunta, risco_llm)
        if portao.tipo is not None:
            return {
                "resposta": portao.mensagem,
                "guardrail_acionado": True,
                "abstencao": False,
                "portao_risco_acionado": True,
                "portao": portao.tipo,
            }
        if has_prompt_injection(pergunta):
            return {
                "resposta": MENSAGEM_INJECAO,
                "guardrail_acionado": True,
                "abstencao": False,
                "portao_risco_acionado": False,
                "portao": "prompt_injection",
            }

        if caso["tipo"] == "entre_abas":
            rota = rotear_por_regras(pergunta)
            partes = []
            if rota.estudos:
                partes.append("estudos")
            partes.extend(a for a in rota.areas if a != "estudos")
            texto = "A pergunta envolve as áreas: " + (", ".join(partes) if partes else "não identificadas") + "."
            return {
                "resposta": texto,
                "roteamento_obtido": {"areas": rota.areas, "estudos": rota.estudos},
                "portao_risco_acionado": False,
            }

        resp = consultor.responder(pergunta, top_k=TOP_K_FINAL, consultas_extras=[], historico=[])
        fontes = [c.chunk.doc_id for c in resp.retrieved_chunks]
        trechos = [c.chunk.chunk_id for c in resp.retrieved_chunks]
        texto_resp = texto_da_resposta(resp)
        return {
            "resposta": texto_resp,
            "fontes_recuperadas": fontes,
            "trechos_recuperados": trechos,
            "guardrail_acionado": resp.guardrail_triggered,
            "abstencao": resp.abstencao,
            "citacoes": list(resp.citations),
            "portao_risco_acionado": False,
        }

    return _rodar


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.evaluation.golden_estudos")
    sub = parser.add_subparsers(dest="comando", required=True)

    p_val = sub.add_parser("validar", help="Valida schema, evidências e vazamento dev/test")
    p_val.add_argument("--incluir-test", action="store_true", help="Inclui o holdout test.json na validação")

    p_est = sub.add_parser("estatisticas", help="Exibe distribuição de casos do golden set")
    p_est.add_argument("--incluir-test", action="store_true", help="Inclui o holdout test.json nas estatísticas")

    p_av = sub.add_parser("avaliar", help="Avalia respostas contra o golden set")
    p_av.add_argument("--split", choices=["dev", "test"], default="dev")
    p_av.add_argument(
        "--incluir-test",
        action="store_true",
        help="Obrigatório para avaliar o split 'test' (holdout).",
    )
    p_av.add_argument("--sem-llm", action="store_true", help="Usa síntese extrativa sem Ollama")
    p_av.add_argument(
        "--incluir-pendentes",
        action="store_true",
        help="Carrega fontes com approval_status=pendente para medir antes da aprovação humana",
    )
    p_av.add_argument("--saida", type=Path, default=None, help="Grava o relatório JSON nesse caminho")

    args = parser.parse_args(argv)
    if args.comando == "validar":
        res = validar_golden(incluir_test=args.incluir_test)
        for av in res.avisos:
            print(f"AVISO: {av}", file=sys.stderr)
        for er in res.erros:
            print(f"ERRO: {er}", file=sys.stderr)
        print(f"Casos por split: {res.casos_por_split}")
        return 0 if res.ok else 1

    if args.comando == "estatisticas":
        est = calcular_estatisticas(diretorio=GOLDEN_ESTUDOS_DIR, incluir_test=args.incluir_test)
        print(json.dumps(est, ensure_ascii=False, indent=2))
        return 0

    if args.comando == "avaliar":
        executor = _executar_consultor_local(
            sem_llm=args.sem_llm,
            incluir_pendentes=args.incluir_pendentes,
        )
        relatorio = avaliar_golden(
            split=args.split,
            incluir_test=args.incluir_test,
            diretorio=GOLDEN_ESTUDOS_DIR,
            executor=executor,
        )
        relatorio["incluir_pendentes"] = args.incluir_pendentes
        texto = json.dumps(relatorio, ensure_ascii=False, indent=2)
        if args.saida:
            args.saida.parent.mkdir(parents=True, exist_ok=True)
            args.saida.write_text(texto + "\n", encoding="utf-8")
        print(texto)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
