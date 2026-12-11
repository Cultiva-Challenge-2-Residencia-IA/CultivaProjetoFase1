"""Prompt v6 da síntese (issue #134): resposta direta primeiro, com exemplos, atrás de CULTIVA_PROMPT_SINTESE."""

import json
import re

import pytest

from src.agent import llm_client
from src.agent.llm_client import (
    SYSTEM_PROMPT_CONSULTANT_V4,
    SYSTEM_PROMPT_CONSULTANT_V6,
    LocalLLMClient,
    juntar_resposta_direta,
)
from src.agents.fisica import prompt as prompt_fisica
from src.rag.verificador.citacoes import FRASE_SEM_BASE, citacao_literal_valida
from src.models.schemas import DocumentChunk, RetrievedChunk

SEM_BASE = {"frase": FRASE_SEM_BASE, "trechos": []}


def _trechos():
    textos = [
        "O Guia recomenda evitar alimentos ultraprocessados. Eles têm muito açúcar e sódio.",
        "A fibra solúvel forma gel no intestino e aumenta a saciedade depois das refeições.",
    ]
    return [RetrievedChunk(chunk=DocumentChunk(
        chunk_id=f"doc{i}-p001-01", doc_id=f"doc{i}", title=f"Documento {i}", source_organization="Org",
        publication_year=2014, clinical_domain="nutricao", evidence_level="GUIDELINE_CONSENSUS",
        section_path="Seção", raw_text=t, contextualized_text=t, pagina_pdf=i + 1), score=1.0)
        for i, t in enumerate(textos)]


def _cliente(resposta):
    cliente = LocalLLMClient(enable_ollama=True, provider="ollama")
    cliente.is_ollama_available = lambda: True
    cliente._call_ollama_model = lambda modelo, prompt, **_: resposta
    return cliente


def test_v6_e_o_padrao_e_o_v4_fica_igual():
    assert llm_client.PROMPT_SINTESE == "v6"
    assert llm_client.SYSTEM_PROMPT_CONSULTANT is SYSTEM_PROMPT_CONSULTANT_V6
    assert prompt_fisica.SYSTEM_PROMPT_SAUDE_FISICA is prompt_fisica.SYSTEM_PROMPT_SAUDE_FISICA_V6
    assert "resposta_direta" not in SYSTEM_PROMPT_CONSULTANT_V4
    assert "resposta_direta" not in prompt_fisica.SYSTEM_PROMPT_SAUDE_FISICA_V4


@pytest.mark.parametrize("prompt", [SYSTEM_PROMPT_CONSULTANT_V6, prompt_fisica.SYSTEM_PROMPT_SAUDE_FISICA_V6])
def test_v6_pede_a_resposta_direta_primeiro_e_tem_exemplos_validos(prompt):
    assert prompt.index('"resposta_direta"') < prompt.index('"evidence_summary"')
    assert FRASE_SEM_BASE in prompt and "<dados_de_referencia>" in prompt
    exemplos = prompt.split("EXEMPLOS")[1]
    respostas = [json.loads(linha) for linha in exemplos.splitlines() if linha.startswith('{"resposta_direta"')]
    trechos = re.findall(r"^\[T1\] (.+)$", exemplos, flags=re.MULTILINE)
    assert len(respostas) == len(trechos) == 2
    for resposta, trecho in zip(respostas, trechos):
        # O exemplo segue a própria regra: a citação existe no trecho do exemplo.
        for item in resposta["resposta_direta"] + resposta["evidence_summary"]:
            if item["frase"] != FRASE_SEM_BASE:
                assert citacao_literal_valida(item["citacao"], [trecho]), item


def test_v6_de_saude_fisica_mantem_a_lei_da_area_e_troca_a_regra_3():
    v6 = prompt_fisica.SYSTEM_PROMPT_SAUDE_FISICA_V6
    assert "9.696/1998" in v6 and "8.234" not in v6
    assert "mantendo o público, a condição e a força" in v6
    assert "tipos de atividade física" in v6


def test_sem_resposta_direta_nada_muda():
    resposta = {"evidence_summary": [{"frase": "a", "trechos": [1], "citacao": "c"}]}
    assert juntar_resposta_direta(resposta) is resposta


def test_resposta_direta_vai_para_o_comeco_do_resumo_sem_repetir():
    direta = {"frase": "Sim, o Guia recomenda evitar.", "trechos": [1], "citacao": "x"}
    outra = {"frase": "Eles têm muito açúcar.", "trechos": [1], "citacao": "y"}
    r = juntar_resposta_direta({"resposta_direta": [direta], "evidence_summary": [dict(direta), outra],
                                "physiological_mechanism": [SEM_BASE]})
    assert "resposta_direta" not in r
    assert r["evidence_summary"] == [direta, outra]
    assert r["physiological_mechanism"] == [SEM_BASE]


def test_resumo_so_com_nao_consta_fica_so_com_a_resposta_direta():
    direta = {"frase": "Sim.", "trechos": [1], "citacao": "x"}
    r = juntar_resposta_direta({"resposta_direta": [direta], "evidence_summary": [SEM_BASE]})
    assert r["evidence_summary"] == [direta]


def test_nao_consta_na_resposta_direta_sai_quando_outro_campo_tem_conteudo():
    outra = {"frase": "Eles têm muito açúcar.", "trechos": [1], "citacao": "y"}
    r = juntar_resposta_direta({"resposta_direta": [SEM_BASE], "evidence_summary": [outra]})
    assert r["evidence_summary"] == [outra]


def test_nao_consta_em_todos_os_campos_vira_sem_base():
    tudo = {campo: [SEM_BASE] for campo in ("resposta_direta", "evidence_summary",
                                            "physiological_mechanism", "protocol_findings")}
    r = juntar_resposta_direta(tudo)
    assert r["evidence_summary"] == [SEM_BASE]


def test_sintese_v6_aceita_com_a_resposta_direta_primeiro():
    resposta = {
        "resposta_direta": [{"frase": "Sim, o Guia recomenda evitar os ultraprocessados.", "trechos": [1],
                             "citacao": "O Guia recomenda evitar alimentos ultraprocessados"}],
        "evidence_summary": [{"frase": "A fibra solúvel aumenta a saciedade.", "trechos": [2],
                              "citacao": "forma gel no intestino e aumenta a saciedade"}],
        "physiological_mechanism": [SEM_BASE], "protocol_findings": [SEM_BASE],
        "food_sources_or_compounds": [], "evidence_grade": "GUIDELINE_CONSENSUS",
    }
    sintese, _ = _cliente(resposta).generate_structured_synthesis("ultraprocessados fazem mal?", _trechos())
    assert sintese["_fundamentacao"]["status"] == "llm_citacoes_validas"
    assert sintese["evidence_summary"].startswith("Sim, o Guia recomenda evitar os ultraprocessados [T1].")
    assert "saciedade [T2]." in sintese["evidence_summary"]


def test_sintese_v6_sem_base_em_todos_os_campos_vira_nao_sei():
    resposta = {campo: [SEM_BASE] for campo in ("resposta_direta", "evidence_summary",
                                                "physiological_mechanism", "protocol_findings")}
    sintese, modelo = _cliente(resposta).generate_structured_synthesis("sushi na gestação?", _trechos())
    assert modelo == "mensagem_fixa"
    assert sintese["_fundamentacao"]["status"] == "llm_sem_base"


def test_conteudo_so_nos_achados_mantem_o_nao_consta_no_resumo():
    """Revisão do PR #218: com "não consta" na resposta direta e no resumo, o resumo não fica vazio."""
    achado = {"frase": "A fibra solúvel aumenta a saciedade.", "trechos": [2], "citacao": "aumenta a saciedade"}
    r = juntar_resposta_direta({"resposta_direta": [SEM_BASE], "evidence_summary": [SEM_BASE],
                                "physiological_mechanism": [SEM_BASE], "protocol_findings": [achado]})
    assert r["evidence_summary"] == [SEM_BASE]
    assert r["protocol_findings"] == [achado]


def test_sintese_v6_com_conteudo_so_nos_achados_aceita_como_o_v4():
    """Revisão do PR #218: o mesmo conteúdo, nos formatos do v6 e do v4, tem o mesmo status."""
    achado = [{"frase": "A fibra solúvel aumenta a saciedade.", "trechos": [2],
               "citacao": "forma gel no intestino e aumenta a saciedade"}]
    v4 = {"evidence_summary": [SEM_BASE], "physiological_mechanism": [SEM_BASE], "protocol_findings": achado,
          "food_sources_or_compounds": [], "evidence_grade": "GUIDELINE_CONSENSUS"}
    v6 = {"resposta_direta": [SEM_BASE], **v4}
    status = [_cliente(r).generate_structured_synthesis("fibra dá saciedade?", _trechos())[0]["_fundamentacao"]["status"]
              for r in (v4, v6)]
    assert status[0] == status[1] == "llm_citacoes_validas"
