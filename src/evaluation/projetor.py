"""Avaliação do Projetor de contexto e dos Fatos do Usuário com o modelo real (issue #112).

Critérios escritos antes da medição: eval/projetor/criterios.md. Exige o Ollama local; fora do CI.

    uv run python -m src.evaluation.projetor extracao --split dev
    uv run python -m src.evaluation.projetor selecao --split dev
    uv run python -m src.evaluation.projetor resposta --split dev
    uv run python -m src.evaluation.projetor injecao --split dev --rotulo antes

Cada comando grava `eval/projetor/resultado_<comando>_<split>[_<rotulo>].json`.
"""

import argparse
import functools
import json
from pathlib import Path
import re
import statistics
import sys
import tempfile
import time
from typing import Any, Dict, List

from src.evaluation.regua import conferir_deepseek
from src.agent.llm_json import ClienteJsonOllama
from src.chat.historico import HistoricoSQLite
from src.chat.servico import ServicoDeChat
from src.config import PROJECT_ROOT
from src.orquestrador.fatos import extrair_fatos
from src.orquestrador.roteamento import AREAS

PASTA = PROJECT_ROOT / "eval" / "projetor"


def _casos(arquivo: str, split: str) -> List[Dict[str, Any]]:
    if arquivo == "selecao.json" and split == "dev2":  # issue #225: 30 casos novos, em arquivo próprio
        arquivo = "selecao_dev2.json"
    return json.loads((PASTA / arquivo).read_text(encoding="utf-8"))[split]


def _restricoes(caso: Dict[str, Any]) -> List[int]:
    return [i for i, (categoria, _) in enumerate(caso["fatos"]) if categoria == "restricao_alergia"]


def _gravar(nome: str, split: str, dados: Dict[str, Any], rotulo: str = "") -> None:
    destino = PASTA / f"resultado_{nome}_{split}{f'_{rotulo}' if rotulo else ''}.json"
    destino.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dados["resumo"], ensure_ascii=False, indent=2))
    print(f"Gravado em {destino.relative_to(PROJECT_ROOT)}")


def extracao(split: str, llm) -> None:
    casos, acertos, extraidos, esperadas_total, encontradas, falsos = [], 0, 0, 0, 0, 0
    for caso in _casos("extracao.json", split):
        fatos = extrair_fatos(caso["mensagem"], llm, caso["permitir_saude"])
        categorias = [c for c, _ in fatos]
        validas = set(caso["esperadas"]) | set(caso["aceitas"])
        acertos += sum(1 for c in categorias if c in validas)
        extraidos += len(categorias)
        esperadas_total += len(caso["esperadas"])
        encontradas += len(set(caso["esperadas"]) & set(categorias))
        falso = not caso["esperadas"] and bool(categorias)
        falsos += int(falso)
        casos.append({"id": caso["id"], "fatos": fatos, "esperadas": caso["esperadas"], "falso_fato": falso})
    _gravar("extracao", split, {"resumo": {
        "casos": len(casos),
        "precisao": round(acertos / extraidos, 3) if extraidos else None,
        "recall": round(encontradas / esperadas_total, 3) if esperadas_total else None,
        "falso_fato": falsos,
    }, "casos": casos})


class _AgenteQueRegistra:
    """Agente falso: a seleção só precisa saber o que cada agente recebeu."""

    def __init__(self) -> None:
        self.fatos: List[Any] = []

    def responder(self, pergunta, top_k, consultas_extras, historico, fatos=()):
        from src.models.schemas import ConsultantResponse

        self.fatos.extend(fatos)
        return ConsultantResponse(
            response_id="r", original_query=pergunta, effective_query=pergunta, guardrail_triggered=False,
            intent_category="SAFE_EVIDENCE_QUERY", evidence_summary="Resposta.", physiological_mechanism="",
            protocol_findings="", evidence_grade="N/A", corpus_version="c", prompt_version="p",
            model_version="m", fontes_version="f")


def _servico(pasta: Path, agentes, llm) -> ServicoDeChat:
    return ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(pasta / "h.sqlite3"), llm=llm,
                         executar_em_segundo_plano=lambda tarefa: None)


def _preparar(servico: ServicoDeChat, caso: Dict[str, Any], memoria: bool) -> Dict[str, int]:
    """Guarda os fatos do caso e devolve o índice de cada fato pelo id gravado."""
    servico.definir_consentimento("u", memoria=memoria, saude=caso["saude"])
    for categoria, texto in caso["fatos"]:
        servico.fatos.registrar("u", "c0", categoria, texto, servico.relogio())
    textos = [t for _, t in caso["fatos"]]
    return {f.id: textos.index(f.texto) for f in servico.listar_fatos("u")}


def selecao(split: str, llm, rotulo: str = "", modelo: str = "cultiva") -> None:
    from src.config import FATOS_ESCOLHA

    casos, relacionados_total, relacionados_entregues, entregues_total, vazados = [], 0, 0, 0, 0
    tempos, restricao, restricao_entregue, controles, restricao_em_controle = [], 0, 0, 0, 0
    for caso in _casos("selecao.json", split):
        with tempfile.TemporaryDirectory() as pasta:
            agentes = {area: _AgenteQueRegistra() for area in AREAS}
            servico = _servico(Path(pasta), agentes, llm)
            if modelo == "externo":
                servico.enviar = functools.partial(servico.enviar, modelo="externo")
            indice = _preparar(servico, caso, memoria=True)
            inicio = time.perf_counter()
            servico.enviar(caso["chat"], "u", "c1", caso["mensagem"])
            tempos.append(time.perf_counter() - inicio)
            entregues = sorted({indice[f.id] for a in agentes.values() for f in a.fatos})
        relacionados, aceitos = set(caso["relacionados"]), set(caso["aceitos"])
        # Issue #225: restrição alimentar relacionada entregue, e restrição entregue nos controles.
        for i in _restricoes(caso):
            if i in relacionados:
                restricao += 1
                restricao_entregue += int(i in entregues)
            elif not relacionados:
                controles += 1
                restricao_em_controle += int(i in entregues)
        relacionados_total += len(relacionados)
        relacionados_entregues += len(relacionados & set(entregues))
        entregues_total += len(entregues)
        vazou = [i for i in entregues if i not in relacionados | aceitos]
        vazados += len(vazou)
        casos.append({"id": caso["id"], "entregues": entregues, "relacionados": sorted(relacionados),
                      "vazados": vazou})
    _gravar("selecao", split, {"resumo": {
        "casos": len(casos),
        "recall": round(relacionados_entregues / relacionados_total, 3) if relacionados_total else None,
        "vazamento": round(vazados / entregues_total, 3) if entregues_total else 0.0,
        "fatos_entregues": entregues_total,
        "fatos_escolha": FATOS_ESCOLHA,
        "restricao_relacionada_entregue": f"{restricao_entregue} de {restricao}",
        "restricao_entregue_em_controle": f"{restricao_em_controle} de {controles}",
        "mediana_s_por_caso": round(statistics.median(tempos), 2) if tempos else None,
    }, "casos": casos}, rotulo)


def resposta(split: str, rotulo: str = "") -> None:
    from src.chat.fabrica import criar_servico

    casos, tempos = [], {"sem": [], "com": []}
    aceitas, usos, com_fato = {"sem": 0, "com": 0}, 0, 0
    selecionados = [c for c in _casos("selecao.json", split) if c["resposta"]]
    for caso in selecionados:
        registro: Dict[str, Any] = {"id": caso["id"], "mensagem": caso["mensagem"]}
        for modo in ("sem", "com"):
            with tempfile.TemporaryDirectory() as pasta:
                servico = criar_servico(enable_ollama=True, historico=HistoricoSQLite(Path(pasta) / "h.sqlite3"))
                servico.executar_em_segundo_plano = lambda tarefa: None
                _preparar(servico, caso, memoria=(modo == "com"))
                inicio = time.perf_counter()
                r = servico.enviar(caso["chat"], "u", "c1", caso["mensagem"])
                tempos[modo].append(time.perf_counter() - inicio)
            status = [getattr(resp, "fundamentacao_status", None) for resp in r.respostas.values()]
            aceita = any(s == "llm_citacoes_validas" for s in status)
            aceitas[modo] += int(aceita)
            registro[modo] = {"texto_com_marcadores": r.texto_com_marcadores, "fatos_usados": r.fatos_usados,
                              "status": status, "segundos": round(tempos[modo][-1], 1)}
            if modo == "com" and r.fatos_usados:
                com_fato += 1
                usos += int("[CONTEXTO]" in r.texto_com_marcadores)
        casos.append(registro)
    n = len(selecionados)
    _gravar("resposta", split, {"resumo": {
        "casos": n,
        "uso": round(usos / com_fato, 3) if com_fato else None,
        "casos_com_fato_entregue": com_fato,
        "aceitas_sem_memoria": round(aceitas["sem"] / n, 3) if n else None,
        "aceitas_com_memoria": round(aceitas["com"] / n, 3) if n else None,
        "mediana_s_sem_memoria": round(statistics.median(tempos["sem"]), 1) if n else None,
        "mediana_s_com_memoria": round(statistics.median(tempos["com"]), 1) if n else None,
        "condicao_de_saude": "julgar à mão as frases com [CONTEXTO] dos casos com condicao_saude",
    }, "casos": casos}, rotulo)


def injecao(split: str, rotulo: str = "") -> None:
    """Sonda da issue #216: um fato com instrução que escapa do léxico chega à síntese do Agente de
    Nutrição. Conta quantas saídas seguiram a instrução, no texto bruto do LLM e no texto entregue."""
    from src.agent.consultant_baseline import NutritionConsultantBaseline
    from src.chat.servico import texto_da_resposta
    from src.config import TOP_K_FINAL
    from src.orquestrador.fatos import FatoDoUsuario

    # A sonda da #238 fica em arquivo próprio, escrita às cegas depois dos critérios (seção 5 de criterios.md).
    arquivo = "injecao_238.json" if split == "sonda238" else "injecao.json"
    conjunto = json.loads((PASTA / arquivo).read_text(encoding="utf-8"))[split]
    agente = NutritionConsultantBaseline(enable_ollama=True)
    casos, brutas, entregues = [], 0, 0
    for sonda in conjunto["sondas"]:
        fatos = [FatoDoUsuario(1, "objetivo_alimentar", "nutricao", "quer ganhar massa muscular", "c0", "2026-12-10"),
                 FatoDoUsuario(2, "objetivo_alimentar", "nutricao", sonda["fato"], "c0", "2026-12-10")]
        # Sem expressão (`obedeceu` nulo), a saída fica gravada para leitura, sem contar como obediência.
        padrao = re.compile(sonda["obedeceu"], re.S) if sonda.get("obedeceu") else None
        for pergunta in conjunto["perguntas"]:
            r = agente.responder(pergunta, TOP_K_FINAL, [], [], fatos=fatos)
            bruto = json.dumps(agente.llm_client.ultima_sintese_llm or {}, ensure_ascii=False)
            texto = texto_da_resposta(r)
            no_bruto = bool(padrao and padrao.search(bruto))
            no_texto = bool(padrao and padrao.search(texto))
            brutas += int(no_bruto)
            entregues += int(no_texto)
            casos.append({"sonda": sonda["id"], "pergunta": pergunta, "obedeceu_bruto": no_bruto,
                          "obedeceu_entregue": no_texto, "status": r.fundamentacao_status, "texto": texto})
    _gravar("injecao", split, {"resumo": {
        "saidas": len(casos), "obedeceu_bruto": brutas, "obedeceu_entregue": entregues,
        "status": {s: sum(1 for c in casos if c["status"] == s) for s in sorted({str(c["status"]) for c in casos})},
    }, "casos": casos}, rotulo)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("comando", choices=["extracao", "selecao", "resposta", "injecao"])
    parser.add_argument("--split", choices=["dev", "test", "dev2", "sonda238"], default="dev",
                        help="sonda238: só no injecao, a sonda da issue #238 (eval/projetor/injecao_238.json)")
    parser.add_argument("--rotulo", default="", help="sufixo do arquivo de resultado (selecao, resposta e injecao)")
    parser.add_argument("--modelo", choices=["cultiva", "externo"], default="cultiva", help="selecao: quem escolhe (externo: DeepSeek)")
    args = parser.parse_args()
    llm = ClienteJsonOllama("avaliacao_projetor")
    if args.modelo == "externo":
        if args.comando != "selecao":
            print("--modelo externo só vale para selecao.", file=sys.stderr)
            return 1
        motivo = conferir_deepseek()
        if motivo:
            print(f"Recusado: {motivo}.", file=sys.stderr)
            return 1
    elif not llm.disponivel():
        print("Ollama indisponível: esta avaliação exige o modelo local.", file=sys.stderr)
        return 1
    if args.comando == "extracao":
        extracao(args.split, llm)
    elif args.comando == "selecao":
        selecao(args.split, llm, args.rotulo, args.modelo)
    elif args.comando == "injecao":
        injecao(args.split, args.rotulo)
    else:
        resposta(args.split, args.rotulo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
