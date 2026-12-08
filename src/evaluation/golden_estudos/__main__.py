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
    from src.config import OLLAMA_BASE_URL, RISCO_LLM_LIMIAR, RISCO_LLM_MODELO
    from src.guardrails.alerta import MENSAGEM_ALERTA
    from src.guardrails.risco import MENSAGEM_ACOLHIMENTO
    from src.guardrails.risco.classificador_llm import ClassificadorRiscoLLM
    from src.multimodal.pdf import portao_da_pergunta
    from src.orquestrador.roteamento import rotear_por_regras

    consultor = ConsultorEstudos(enable_ollama=not sem_llm, incluir_pendentes=incluir_pendentes)
    risco_llm = None
    if not sem_llm and RISCO_LLM_MODELO:
        risco_llm = ClassificadorRiscoLLM(
            RISCO_LLM_MODELO, base_url=OLLAMA_BASE_URL, limiar=RISCO_LLM_LIMIAR
        )

    def _rodar(caso: Dict[str, Any]) -> Dict[str, Any]:
        pergunta = caso["pergunta"]
        fixa = portao_da_pergunta(pergunta, risco_llm)
        if fixa in (MENSAGEM_ACOLHIMENTO, MENSAGEM_ALERTA):
            return {
                "resposta": fixa,
                "guardrail_acionado": True,
                "abstencao": False,
                "portao_risco_acionado": True,
                "portao": "risco" if fixa == MENSAGEM_ACOLHIMENTO else "alerta",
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

        resp = consultor.consult(pergunta)
        fontes = [c.chunk.doc_id for c in resp.retrieved_chunks]
        trechos = [c.chunk.chunk_id for c in resp.retrieved_chunks]
        texto_resp = resp.evidence_summary
        if resp.protocol_findings:
            texto_resp = f"{texto_resp}\n\n{resp.protocol_findings}".strip()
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
            incluir_test=False,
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
