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
