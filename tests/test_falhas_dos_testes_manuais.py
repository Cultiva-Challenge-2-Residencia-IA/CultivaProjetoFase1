"""Falhas dos testes manuais de 10/12/2026: pergunta perdida na reescrita e pedido de registro."""

import pytest

from src.chat.servico import FALTA_O_PLANO, conta_refeicao_sem_plano, pede_informacao, reescrita_trocou_a_pergunta
from src.orquestrador.contexto_app import ContextoDoApp, ContextoNutricao, RefeicaoDoPlano
from src.orquestrador.roteamento import AREA_NUTRICAO
from tests.test_projetor_contexto import AgenteFalso, LLMFalso, _selecao, _servico, _sincrono


@pytest.mark.parametrize("mensagem, reescrita", [
    ("fico sem ar quando subo a escada, sou sedentário faz anos", "Como posso ter uma boa dieta sem lactose?"),
    ("como fazer cadeira abdutora?", "Como posso ter uma boa dieta sem lactose?"),
])
def test_pergunta_anterior_repetida_e_descartada(mensagem, reescrita):
    assert reescrita_trocou_a_pergunta(mensagem, reescrita)


@pytest.mark.parametrize("mensagem, reescrita", [
    ("E quais evitar?", "Quais alimentos ajudam quem tem hipertensão?"),
    ("e peito?", "Quero treinar peito 5x por dia, como faz?"),
    ("Mas poderia fazer esse treino?", "Posso fazer o treino de panturrilha?"),
    ("quantas vezes por semana?", "Quantas vezes por semana devo treinar pernas?"),
])
def test_continuacao_continua_valendo(mensagem, reescrita):
    assert not reescrita_trocou_a_pergunta(mensagem, reescrita)


def test_refeicao_contada_sem_plano():
    com_plano = ContextoDoApp(nutricao=ContextoNutricao(refeicoes=[RefeicaoDoPlano(id="m1", nome="Jantar")]))
    assert conta_refeicao_sem_plano("pulei o jantar", None)
    assert not conta_refeicao_sem_plano("pulei o jantar", com_plano)
    assert not conta_refeicao_sem_plano("bebi 2 copos de água", None)
    assert pede_informacao("pulei o jantar, posso comer só uma fruta")


def test_no_chat_diz_o_que_falta_para_registrar(tmp_path):
    agentes = {AREA_NUTRICAO: AgenteFalso(AREA_NUTRICAO)}
    servico = _servico(tmp_path, agentes, llm=lambda sistema, usuario: None, acoes_propostas=True,
                       executar_em_segundo_plano=_sincrono)
    assert servico.enviar(AREA_NUTRICAO, "u1", "c1", "pulei o jantar").texto == FALTA_O_PLANO


@pytest.mark.parametrize("sem_base_na_mistura, buscas", [
    (True, ["Posso comer arroz e feijão?", "Posso comer feijão?"]),
    (False, ["Posso comer arroz e feijão?"]),
])
def test_sem_base_na_pergunta_reescrita_tenta_com_a_frase_da_pessoa(tmp_path, sem_base_na_mistura, buscas):
    falso = LLMFalso()
    agente = AgenteFalso(AREA_NUTRICAO)
    original = agente.responder

    def responder(pergunta, *args, **kwargs):
        resposta = original(pergunta, *args, **kwargs)
        if sem_base_na_mistura and " e " in pergunta:
            return resposta.model_copy(update={"fundamentacao_status": "lacuna_de_relevancia"})
        return resposta

    def reescrita(sistema, usuario):
        return falso.selecao if "mensagem_nova" in usuario else None

    agente.responder = responder
    servico = _servico(tmp_path, {AREA_NUTRICAO: agente}, llm=reescrita, executar_em_segundo_plano=_sincrono)
    falso.selecao = _selecao(AREA_NUTRICAO, "Posso comer arroz?", [])
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer arroz?")
    falso.selecao = _selecao(AREA_NUTRICAO, "Posso comer arroz e feijão?", [])
    antes = len(agente.chamadas)
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer feijão?")
    assert [c["pergunta"] for c in agente.chamadas[antes:]] == buscas


class AgenteComContexto(AgenteFalso):
    def responder(self, pergunta, top_k, consultas_extras, historico, fatos=(), contexto_app=None):
        resposta = super().responder(pergunta, top_k, consultas_extras, historico, fatos)
        self.chamadas[-1]["contexto_app"] = contexto_app
        if " e " in pergunta:
            return resposta.model_copy(update={"fundamentacao_status": "lacuna_de_relevancia"})
        return resposta


def test_a_segunda_tentativa_leva_o_mesmo_contexto_do_app(tmp_path):
    falso = LLMFalso()
    agente = AgenteComContexto(AREA_NUTRICAO)
    servico = _servico(tmp_path, {AREA_NUTRICAO: agente},
                       llm=lambda sistema, usuario: falso.selecao if "mensagem_nova" in usuario else None,
                       executar_em_segundo_plano=_sincrono)
    contexto = ContextoDoApp(nutricao=ContextoNutricao(registros=["Almoço: arroz e feijão"]))
    falso.selecao = _selecao(AREA_NUTRICAO, "Posso comer arroz?", [])
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer arroz?", contexto=contexto)
    antes = len(agente.chamadas)
    falso.selecao = _selecao(AREA_NUTRICAO, "Posso comer arroz e feijão?", [])
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer feijão?", contexto=contexto)
    primeira, segunda = agente.chamadas[antes:]
    assert segunda["pergunta"] == "Posso comer feijão?"
    assert primeira["contexto_app"] and segunda["contexto_app"] == primeira["contexto_app"]


def test_as_tres_regras_desligam_pelas_chaves(tmp_path, monkeypatch):
    import src.chat.servico as servico_mod

    monkeypatch.setattr(servico_mod, "FALTA_O_PLANO_NO_RELATO", False)
    agentes = {AREA_NUTRICAO: AgenteFalso(AREA_NUTRICAO)}
    servico = _servico(tmp_path, agentes, llm=lambda sistema, usuario: None, acoes_propostas=True,
                       executar_em_segundo_plano=_sincrono)
    assert servico.enviar(AREA_NUTRICAO, "u1", "c1", "pulei o jantar").texto != FALTA_O_PLANO


@pytest.mark.parametrize("ligada, buscas", [
    (True, ["Posso comer arroz e feijão?", "Posso comer feijão?"]),
    (False, ["Posso comer arroz e feijão?"]),
])
def test_segunda_busca_so_com_a_chave(tmp_path, monkeypatch, ligada, buscas):
    import src.chat.servico as servico_mod

    monkeypatch.setattr(servico_mod, "SEGUNDA_BUSCA_ANTES_DO_NAO_SEI", ligada)
    test_sem_base_na_pergunta_reescrita_tenta_com_a_frase_da_pessoa(tmp_path, True, buscas)


@pytest.mark.parametrize("ligada, pergunta_esperada", [
    (True, "Posso comer banana?"),
    (False, "Como posso ter uma boa dieta sem lactose?"),
])
def test_reescrita_descarta_trocada_so_com_a_chave(tmp_path, monkeypatch, ligada, pergunta_esperada):
    import src.chat.servico as servico_mod

    monkeypatch.setattr(servico_mod, "REESCRITA_DESCARTA_TROCADA", ligada)
    agente = AgenteFalso(AREA_NUTRICAO)
    selecao = _selecao(AREA_NUTRICAO, "Como posso ter uma boa dieta sem lactose?", [])
    servico = _servico(
        tmp_path,
        {AREA_NUTRICAO: agente},
        llm=lambda sistema, usuario: selecao if "mensagem_nova" in usuario else None,
        executar_em_segundo_plano=_sincrono,
    )
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer arroz?")
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer banana?")
    assert agente.chamadas[-1]["pergunta"] == pergunta_esperada
