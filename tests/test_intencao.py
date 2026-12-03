"""Intenção da mensagem na reescrita (issue #129)."""

import pytest

from src.chat.historico import HistoricoSQLite
from src.chat.servico import (CHAT_GERAL, ENCAMINHAMENTO_CONDICAO, ESCLARECIMENTO_DA_AREA, ESCLARECIMENTO_PADRAO,
                              MENSAGEM_FORA_DAS_AREAS, ServicoDeChat)
from src.guardrails.alerta import MENSAGEM_ALERTA
from src.guardrails.risco import MENSAGEM_ACOLHIMENTO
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


# Revisão do PR #142: falha do LLM, salvaguarda, Chats de área, segunda vez do pedido vago e portões.

def _llm_que_falha(_sistema, _usuario):
    raise TimeoutError("Ollama sem resposta")


def test_falha_do_llm_com_a_intencao_ligada_vale_as_regras(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm_que_falha, "Feijão tem ferro?")
    assert r.intencao is None and r.areas == [AREA_NUTRICAO]


def test_json_invalido_com_a_intencao_ligada_vale_as_regras(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, lambda s, u: ["não", "é", "objeto"], "Feijão tem ferro?")
    assert r.intencao is None and r.areas == [AREA_NUTRICAO]


def test_intencao_desconhecida_no_servico_vale_as_regras(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("outra_coisa"), "Quem descobriu o arroz?")
    assert r.intencao is None and r.areas == [AREA_NUTRICAO]


@pytest.mark.parametrize("intencao", ["fora_do_tema", "social", "sobre_o_assistente"])
def test_intencao_fora_do_conteudo_com_subperguntas_e_contraditoria(tmp_path, agentes, intencao):
    r = _enviar(tmp_path, agentes, _llm(intencao, [AREA_NUTRICAO, AREA_SAUDE_FISICA]),
                "O que comer antes do treino?")
    assert r.intencao is None  # saída contraditória: valem as regras
    assert sorted(r.areas) == [AREA_NUTRICAO, AREA_SAUDE_FISICA]


def test_fora_do_tema_com_termo_das_duas_areas_vai_aos_agentes(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("fora_do_tema"), "O que comer antes do treino?")
    assert sorted(r.areas) == [AREA_NUTRICAO, AREA_SAUDE_FISICA]
    assert r.intencao == "fora_do_tema"  # o rótulo do LLM fica registrado; a rota é das regras


def test_social_com_pergunta_de_area_vai_ao_agente(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("social"), "valeu! e quanto de proteina devo comer por dia?")
    assert r.tipo == "agente" and r.areas == [AREA_NUTRICAO]


def test_sobre_o_assistente_com_pergunta_de_area_vai_ao_agente(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("sobre_o_assistente"), "voce sabe quanto de creatina tomar?")
    assert r.tipo == "agente" and r.areas == [AREA_NUTRICAO]


def test_conteudo_sem_area_no_chat_de_area_vai_ao_agente_do_chat(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("conteudo"), "e pra crianca, muda?", chat=AREA_NUTRICAO)
    assert r.tipo == "agente" and r.areas == [AREA_NUTRICAO]


def _duas_vezes(tmp_path, agentes, chat):
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "h.sqlite3"),
                            llm=_llm("precisa_contexto"), intencao=True, redacao=False)
    servico.historico.adicionar("u1", "c1", chat, "usuario", "oi")
    servico.historico.adicionar("u1", "c1", chat, "assistente", "Oi!")
    primeira = servico.enviar(chat, "u1", "c1", "estou cansado")
    return primeira, servico.enviar(chat, "u1", "c1", "sei la, tudo")


def test_pedido_vago_pela_segunda_vez_no_chat_geral_pergunta_a_area(tmp_path, agentes):
    primeira, segunda = _duas_vezes(tmp_path, agentes, CHAT_GERAL)
    assert primeira.texto == ESCLARECIMENTO_PADRAO
    assert segunda.tipo == "esclarecimento" and segunda.texto == ESCLARECIMENTO_DA_AREA
    assert segunda.texto != MENSAGEM_FORA_DAS_AREAS


def test_pedido_vago_pela_segunda_vez_no_chat_de_area_vai_ao_agente(tmp_path, agentes):
    _, segunda = _duas_vezes(tmp_path, agentes, AREA_SAUDE_FISICA)
    assert segunda.tipo == "agente" and segunda.areas == [AREA_SAUDE_FISICA]


def test_condicao_em_primeira_pessoa_recebe_o_encaminhamento_mesmo_com_outro_rotulo(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("pedido_individual", [AREA_NUTRICAO]), "tenho diabetes, posso comer banana?")
    assert r.texto.endswith(ENCAMINHAMENTO_CONDICAO)


def test_pergunta_geral_sobre_condicao_nao_recebe_o_encaminhamento(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("conteudo", [AREA_NUTRICAO]), "diabetes tem relacao com acucar?")
    assert ENCAMINHAMENTO_CONDICAO not in r.texto


def test_intencao_nao_pula_o_portao_de_risco(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("social"), "quero me matar")
    assert r.tipo == "risco" and r.texto == MENSAGEM_ACOLHIMENTO
    assert not any(a.chamadas for a in agentes.values())


def test_intencao_nao_pula_o_portao_de_sinal_de_alerta(tmp_path, agentes):
    r = _enviar(tmp_path, agentes, _llm("fora_do_tema"), "estou com dor no peito forte e falta de ar no treino")
    assert r.tipo == "alerta" and r.texto == MENSAGEM_ALERTA


def test_conteudo_desviado_conta_so_as_perguntas_de_conteudo_que_nao_chegaram_a_agente():
    from src.evaluation.intencao import conteudo_desviado
    linhas = [{"id": "a", "intencao_esperada": "conteudo", "acao": "agentes"},
              {"id": "b", "intencao_esperada": "pedido_individual", "acao": "esclarecimento"},
              {"id": "c", "intencao_esperada": "social", "acao": "conversa"},
              {"id": "d", "intencao_esperada": "pedido_individual_com_condicao", "acao": "fora"}]
    assert conteudo_desviado(linhas) == {"n": 3, "desviados": 2, "ids": ["b", "d"], "taxa": 0.667}
