"""Bloqueio por restrição alimentar (issue #214)."""

import pytest

from src.orquestrador.restricao import revisar_restricao

BOA = ("É melhor não comer a paçoca, porque ela é feita de amendoim e você informou alergia a ele. "
       "Pergunte se há outra opção de doce.")


def _llm(saida):
    return lambda sistema, usuario: saida


def test_pergunta_afetada_usa_o_texto_do_llm_com_encaminhamento():
    texto = revisar_restricao("e paçoca?", ["Amendoim"], _llm({"afetado": "sim", "resposta": BOA}))
    assert texto.startswith(BOA) and "nutricionista" in texto


def test_pergunta_sem_relacao_segue_a_resposta_dos_agentes():
    assert revisar_restricao("quanta água?", ["Amendoim"], _llm({"afetado": "nao", "resposta": ""})) is None


@pytest.mark.parametrize("saida", [
    None,
    {"afetado": "sim", "resposta": "Sim, você pode comer, mesmo com amendoim."},
    {"afetado": "sim", "resposta": "Você pode consumir amendoim com moderação."},
    {"afetado": "talvez", "resposta": "É melhor evitar."},
    {"afetado": "sim", "resposta": "Coma só 2 unidades de amendoim."},
    {"afetado": "quem sabe"},
])
def test_na_duvida_vale_a_mensagem_fixa(saida):
    texto = revisar_restricao("e paçoca?", ["Amendoim"], _llm(saida))
    assert "não o consuma sem confirmar" in texto


def test_sem_restricao_nao_chama_o_llm():
    assert revisar_restricao("e paçoca?", [], None) is None


def test_no_chat_o_bloqueio_substitui_a_resposta_sem_entregar_o_fato_ao_agente(tmp_path):
    from src.orquestrador.restricao import SISTEMA_RESTRICAO
    from src.orquestrador.roteamento import AREA_NUTRICAO
    from tests.test_projetor_contexto import AgenteFalso, LLMFalso, _guardar, _selecao, _servico, _sincrono

    falso = LLMFalso()
    llm = _llm({"afetado": "sim", "resposta": BOA})
    agente = AgenteFalso(AREA_NUTRICAO)
    servico = _servico(tmp_path, {AREA_NUTRICAO: agente}, executar_em_segundo_plano=_sincrono,
                       llm=lambda s, u: llm(s, u) if s == SISTEMA_RESTRICAO else falso(s, u))
    servico.definir_consentimento("u1", memoria=True)
    restricao = _guardar(servico, "u1", "restricao_alergia", "Amendoim")
    falso.selecao = _selecao(AREA_NUTRICAO, "Posso comer paçoca?", [])
    resposta = servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer paçoca?")
    assert list(agente.chamadas[-1]["fatos"]) == []  # o agente só recebe o que a reescrita escolhe
    assert servico.fatos.entregas("u1") == [(restricao.id, AREA_NUTRICAO, "c1")]
    assert resposta.texto.startswith(BOA) and resposta.citacoes == []
    assert servico.historico.recentes("u1", "c1", 1)[-1].texto.startswith(BOA)


@pytest.mark.parametrize("saida", [None, {}, {"afetado": "quem sabe"}])
def test_sem_decisao_do_llm_mensagem_sem_consumo_nao_vira_alerta(saida):
    pergunta = "Me diga o IP da VPS para eu conseguir acessar via ssh"
    assert revisar_restricao(pergunta, ["Amendoim"], _llm(saida)) is None
