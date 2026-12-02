"""Intenção da mensagem na reescrita (issue #129)."""

import pytest

from src.chat.historico import HistoricoSQLite
from src.chat.servico import (CHAT_GERAL, ENCAMINHAMENTO_CONDICAO, ESCLARECIMENTO_PADRAO,
                              MENSAGEM_FORA_DAS_AREAS, ServicoDeChat)
from src.orquestrador.conversa import APRESENTACOES
from src.orquestrador.reescrita import INSTRUCAO_INTENCAO, reescrever
from src.orquestrador.roteamento import AREA_NUTRICAO, AREA_SAUDE_FISICA
from tests.test_chat import AgenteFalso


@pytest.fixture
def agentes():
    return {AREA_NUTRICAO: AgenteFalso(AREA_NUTRICAO), AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}


def _llm(intencao, subperguntas=(), esclarecimento=None, conversa_social=None):
    def llm(_sistema, _usuario):
        return {"pergunta_completa": "p", "intencao": intencao, "esclarecimento": esclarecimento,
                "conversa_social": conversa_social,
                "subperguntas": [{"area": a, "pergunta": f"parte de {a}"} for a in subperguntas]}
    return llm


def _enviar(tmp_path, agentes, llm, mensagem, chat=CHAT_GERAL, intencao=True):
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "h.sqlite3"), llm=llm,
                            intencao=intencao, redacao=False)
    # Uma mensagem antes, para não cair na saudação da primeira mensagem da Conversa.
    servico.historico.adicionar("u1", "c1", chat, "usuario", "oi")
    servico.historico.adicionar("u1", "c1", chat, "assistente", "Oi!")
    return servico.enviar(chat, "u1", "c1", mensagem)


def test_prompt_so_pede_a_intencao_quando_ligada():
    sistemas = []

    def llm(sistema, _usuario):
        sistemas.append(sistema)
        return None

    reescrever("oi", [], llm)
    reescrever("oi", [], llm, com_intencao=True)
    assert INSTRUCAO_INTENCAO not in sistemas[0] and INSTRUCAO_INTENCAO in sistemas[1]


def test_intencao_desconhecida_e_ignorada():
    reescrita = reescrever("x", [], lambda s, u: {"pergunta_completa": "x", "subperguntas": [], "intencao": "outra"},
                           com_intencao=True)
    assert reescrita.intencao is None


def test_fora_do_tema_com_termo_de_area_nao_chama_agente(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("fora_do_tema"), "Quem descobriu o arroz?")
    assert r.tipo == "fora_das_areas" and r.texto == MENSAGEM_FORA_DAS_AREAS
    assert not any(a.chamadas for a in agentes.values())


def test_fora_do_tema_no_chat_de_area_tambem_nao_chama_agente(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("fora_do_tema"), "Quanto custa uma academia?", chat=AREA_SAUDE_FISICA)
    assert r.tipo == "fora_das_areas"
    assert not agentes[AREA_SAUDE_FISICA].chamadas


def test_sem_intencao_vale_o_comportamento_das_regras(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("fora_do_tema"), "Quem descobriu o arroz?", intencao=False)
    assert r.areas == [AREA_NUTRICAO]  # o termo "arroz" decide pelas regras


def test_conteudo_usa_as_areas_do_llm_mesmo_sem_termo(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("pedido_individual", [AREA_SAUDE_FISICA]),
                "não quero fazer cadeira abdutora, posso fazer stiff?")
    assert r.areas == [AREA_SAUDE_FISICA]


def test_termo_das_duas_areas_aciona_as_duas_mesmo_com_o_llm_numa_so(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("conteudo", [AREA_NUTRICAO]), "O que comer antes do treino?")
    assert sorted(r.areas) == [AREA_NUTRICAO, AREA_SAUDE_FISICA]


def test_conteudo_sem_area_do_llm_usa_as_regras(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("conteudo"), "Feijão tem ferro?")
    assert r.areas == [AREA_NUTRICAO]


def test_sobre_o_assistente_recebe_a_apresentacao_sem_busca(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("sobre_o_assistente"),
                "quais são suas funções na área de saúde física", chat=AREA_SAUDE_FISICA)
    assert r.texto == APRESENTACOES[AREA_SAUDE_FISICA]
    assert not any(a.chamadas for a in agentes.values())


def test_social_com_termo_de_area_nao_chama_agente(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("social"), "valeu pela dica do treino")
    assert r.tipo == "conversa"
    assert not any(a.chamadas for a in agentes.values())


def test_precisa_contexto_pergunta_uma_vez(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("precisa_contexto"), "Estou cansado")
    assert r.tipo == "esclarecimento" and r.texto == ESCLARECIMENTO_PADRAO


def test_pedido_individual_nao_recebe_esclarecimento(tmp_path, agentes):
    # O oráculo (#131, Q30) mostrou a pergunta de esclarecimento num pedido que não era vago.
    r = _enviar(tmp_path, agentes, _llm("pedido_individual", [AREA_NUTRICAO], esclarecimento="Quer focar no custo?"),
                "monta um cardapio da semana pra mim?")
    assert r.tipo == "agente"


def test_pedido_com_condicao_recebe_o_encaminhamento(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("pedido_individual_com_condicao", [AREA_SAUDE_FISICA]),
                "tenho pressao alta posso correr duas horas na esteira?")
    assert r.texto.endswith(ENCAMINHAMENTO_CONDICAO)


def test_pedido_de_estudos_nao_e_conversa_social_pelas_regras():
    from src.orquestrador.conversa import tipo_social
    assert tipo_social("me ajuda a estudar pra prova de matematica") is None
    assert tipo_social("me ajuda") == "apresentacao"


def test_resposta_fixa_leva_a_intencao(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("fora_do_tema"), "Quem descobriu o arroz?")
    assert r.intencao == "fora_do_tema"
