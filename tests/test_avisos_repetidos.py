"""Avisos de encaminhamento repetidos no fim da resposta (issue #219).

A nota legal diz "procure um(a) nutricionista"; a indicação da #203 procurava "um nutricionista" e, sem
achar, repetia o profissional logo depois da nota.
"""

from src.agent.guardrails import LAW_8234_COMPLIANCE_NOTICE
from src.agents.fisica.guardrail import AVISO_LEI_9696
from src.chat.servico import com_indicacao_do_profissional
from src.orquestrador.redator import AVISO_SEM_RESPOSTA_DIRETA
from src.orquestrador.roteamento import AREA_NUTRICAO, AREA_SAUDE_FISICA

CORPO = f"{AVISO_SEM_RESPOSTA_DIRETA} A tapioca aparece como opção de lanche [T1]."


def test_com_a_nota_legal_de_nutricao_nao_repete_o_nutricionista():
    texto = f"{CORPO}\n\n{LAW_8234_COMPLIANCE_NOTICE}"
    assert com_indicacao_do_profissional(texto, [AREA_NUTRICAO]) == texto


def test_com_a_nota_legal_de_saude_fisica_nao_repete_o_profissional():
    texto = f"{CORPO}\n\n{AVISO_LEI_9696}"
    assert com_indicacao_do_profissional(texto, [AREA_SAUDE_FISICA]) == texto


def test_sem_nota_legal_continua_indicando_o_profissional():
    assert com_indicacao_do_profissional(CORPO, [AREA_NUTRICAO]).endswith("procure um nutricionista.")


def test_nota_de_uma_area_so_indica_o_profissional_da_outra():
    texto = f"{CORPO}\n\n{LAW_8234_COMPLIANCE_NOTICE}"
    saida = com_indicacao_do_profissional(texto, [AREA_NUTRICAO, AREA_SAUDE_FISICA])
    assert saida.endswith("procure um profissional de Educação Física ou um fisioterapeuta.")
    assert saida.count("nutricionista") == 1


def test_texto_que_responde_nao_muda():
    texto = f"A tapioca aparece como opção de lanche [T1].\n\n{LAW_8234_COMPLIANCE_NOTICE}"
    assert com_indicacao_do_profissional(texto, [AREA_NUTRICAO]) == texto


def _lacuna_com_nota(area, nota):
    from src.models.schemas import ConsultantResponse
    from src.rag.relevancia import mensagem_lacuna
    return ConsultantResponse(
        response_id="r", original_query="q", effective_query="q", guardrail_triggered=True,
        intent_category="NO_EVIDENCE", legal_compliance_notice=nota, evidence_summary=mensagem_lacuna(area),
        physiological_mechanism="", protocol_findings="", evidence_grade="N/A",
        fundamentacao_status="llm_sem_base", corpus_version="c", prompt_version="p", model_version="m",
        fontes_version="f")


def test_lacuna_com_nota_legal_indica_o_profissional_uma_vez_so():
    from src.chat.servico import texto_da_resposta
    from src.rag.relevancia import INDICACAO_DO_PROFISSIONAL
    for area, nota in ((AREA_NUTRICAO, LAW_8234_COMPLIANCE_NOTICE), (AREA_SAUDE_FISICA, AVISO_LEI_9696)):
        texto = texto_da_resposta(_lacuna_com_nota(area, nota))
        assert INDICACAO_DO_PROFISSIONAL not in texto
        assert texto.endswith(nota) and texto.startswith("As fontes aprovadas do CULTIVA não tratam")


def test_lacuna_sem_nota_legal_mantem_a_indicacao():
    from src.chat.servico import texto_da_resposta
    from src.rag.relevancia import INDICACAO_DO_PROFISSIONAL
    resposta = _lacuna_com_nota(AREA_NUTRICAO, None).model_copy(update={"guardrail_triggered": False})
    assert INDICACAO_DO_PROFISSIONAL in texto_da_resposta(resposta)
