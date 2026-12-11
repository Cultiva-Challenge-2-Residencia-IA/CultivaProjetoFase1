"""Restrição alimentar do perfil em pergunta sobre alimento (issue #214).

A escolha dos fatos continua do LLM da reescrita (ADR 0005); a instrução passou a dizer que restrição,
intolerância ou alergia alimentar se relaciona com pergunta sobre alimento. A salvaguarda por código,
desligada por padrão, entrega toda restrição ao Agente de Nutrição sem depender do LLM.
"""

from src.chat.historico import HistoricoSQLite
from src.chat.servico import ServicoDeChat
from src.config import FATOS_RESTRICAO_SEMPRE_NUTRICAO
from src.orquestrador.fatos import FatoDoUsuario, com_restricoes
from src.orquestrador.reescrita import INSTRUCAO_FATOS
from src.orquestrador.roteamento import AREA_NUTRICAO, AREA_SAUDE_FISICA
from tests.test_projetor_contexto import AgenteFalso, LLMFalso, _guardar, _selecao, _sincrono


def _fato(id_, categoria, texto):
    return FatoDoUsuario(id=id_, categoria=categoria, area=AREA_NUTRICAO, texto=texto, conversa_id="c0",
                         valido_desde="2026-12-09")


def _servico(tmp_path, llm, **kwargs):
    agentes = {AREA_NUTRICAO: AgenteFalso(AREA_NUTRICAO), AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "c.sqlite3"), llm=llm,
                            executar_em_segundo_plano=_sincrono, **kwargs)
    servico.definir_consentimento("u1", memoria=True)
    return servico, agentes


def test_instrucao_diz_que_restricao_se_relaciona_com_pergunta_sobre_alimento():
    assert '"restricao_alergia"' in INSTRUCAO_FATOS
    assert "alimento" in INSTRUCAO_FATOS and "segurança alimentar" in INSTRUCAO_FATOS


def test_salvaguarda_desligada_por_padrao():
    assert FATOS_RESTRICAO_SEMPRE_NUTRICAO is False


def test_com_restricoes_acrescenta_so_as_restricoes_sem_repetir():
    objetivo = _fato(1, "objetivo_alimentar", "quer ganhar massa muscular")
    lactose = _fato(2, "restricao_alergia", "tem intolerância à lactose")
    jejum = _fato(3, "jejum_horarios", "almoça às 13h")
    assert com_restricoes([objetivo], [objetivo, lactose, jejum]) == [objetivo, lactose]
    assert com_restricoes([lactose], [objetivo, lactose, jejum]) == [lactose]


def test_sem_a_salvaguarda_vale_so_a_escolha_do_llm(tmp_path):
    llm = LLMFalso()
    servico, agentes = _servico(tmp_path, llm)
    objetivo = _guardar(servico, "u1", "objetivo_alimentar", "quer ganhar massa muscular")
    _guardar(servico, "u1", "restricao_alergia", "tem intolerância à lactose")
    llm.selecao = _selecao(AREA_NUTRICAO, "Posso incluir queijo na dieta?", [objetivo.id])
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso incluir queijo na dieta?")
    assert [f.texto for f in agentes[AREA_NUTRICAO].chamadas[-1]["fatos"]] == ["quer ganhar massa muscular"]


def test_com_a_salvaguarda_a_restricao_chega_ao_agente_de_nutricao(tmp_path):
    llm = LLMFalso()
    servico, agentes = _servico(tmp_path, llm, restricao_sempre_nutricao=True)
    objetivo = _guardar(servico, "u1", "objetivo_alimentar", "quer ganhar massa muscular")
    lactose = _guardar(servico, "u1", "restricao_alergia", "tem intolerância à lactose")
    llm.selecao = _selecao(AREA_NUTRICAO, "Posso incluir queijo na dieta?", [objetivo.id])
    resposta = servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso incluir queijo na dieta?")
    assert [f.texto for f in agentes[AREA_NUTRICAO].chamadas[-1]["fatos"]] == [
        "quer ganhar massa muscular", "tem intolerância à lactose"]
    assert "tem intolerância à lactose" in [f["texto"] for f in resposta.fatos_usados]
    assert (lactose.id, AREA_NUTRICAO, "c1") in servico.fatos.entregas("u1")


def test_salvaguarda_nao_leva_a_restricao_ao_agente_de_saude_fisica(tmp_path):
    llm = LLMFalso()
    servico, agentes = _servico(tmp_path, llm, restricao_sempre_nutricao=True)
    treino = _guardar(servico, "u1", "atividade_praticada", "faz musculação")
    _guardar(servico, "u1", "restricao_alergia", "tem alergia a amendoim")
    llm.selecao = _selecao(AREA_SAUDE_FISICA, "Quantas vezes por semana alongar?", [treino.id])
    servico.enviar(AREA_SAUDE_FISICA, "u1", "c1", "Quantas vezes por semana alongar?")
    assert [f.texto for f in agentes[AREA_SAUDE_FISICA].chamadas[-1]["fatos"]] == ["faz musculação"]
