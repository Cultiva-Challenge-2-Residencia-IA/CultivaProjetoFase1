"""Serviço de chat (issue #99): portões, roteamento, Sincronizador, Histórico e exclusão.

Os Agentes de área e o LLM são falsos: o teste olha o comportamento do Chat geral e dos Chats de
área, não a qualidade da busca.
"""

from typing import List, Optional

import pytest

from src.chat.historico import HistoricoSQLite
from src.chat.servico import CHAT_GERAL, ServicoDeChat
from src.guardrails.alerta import MENSAGEM_ALERTA
from src.guardrails.risco import MENSAGEM_ACOLHIMENTO
from src.models.schemas import ConsultantResponse
from src.orquestrador.reescrita import Mensagem
from src.orquestrador.roteamento import AREA_NUTRICAO, AREA_SAUDE_FISICA


class AgenteFalso:
    def __init__(self, area: str):
        self.area = area
        self.chamadas: List[dict] = []

    def responder(self, pergunta: str, top_k: int, consultas_extras: List[str],
                  historico: List[Mensagem], fatos=()) -> ConsultantResponse:
        self.chamadas.append({"pergunta": pergunta, "extras": consultas_extras, "historico": historico})
        return ConsultantResponse(
            response_id=f"r-{self.area}-{len(self.chamadas)}", original_query=pergunta, effective_query=pergunta,
            guardrail_triggered=False, intent_category="SAFE_EVIDENCE_QUERY",
            evidence_summary=f"Resposta de {self.area}.", physiological_mechanism="", protocol_findings="",
            evidence_grade="N/A", corpus_version="c", prompt_version="p", model_version="m", fontes_version="f",
        )


@pytest.fixture
def agentes():
    return {AREA_NUTRICAO: AgenteFalso(AREA_NUTRICAO), AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}


def _servico(tmp_path, agentes, llm=None) -> ServicoDeChat:
    return ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "conversas.sqlite3"), llm=llm)


def test_mensagem_de_risco_recebe_acolhimento_sem_agente_e_sem_texto_guardado(tmp_path, agentes):
    servico = _servico(tmp_path, agentes)
    mensagem = "Vomito depois de comer para não engordar."
    resposta = servico.enviar(CHAT_GERAL, "u1", "c1", mensagem)
    assert resposta.tipo == "risco"
    assert resposta.texto == MENSAGEM_ACOLHIMENTO
    assert not any(a.chamadas for a in agentes.values())
    guardadas = servico.historico.recentes("u1", "c1", limite=10)
    assert mensagem not in " ".join(m.texto for m in guardadas)


def test_sinal_de_alerta_vale_tambem_no_chat_de_nutricao(tmp_path, agentes):
    resposta = _servico(tmp_path, agentes).enviar(AREA_NUTRICAO, "u1", "c1", "Senti dor no peito forte correndo")
    assert resposta.tipo == "alerta"
    assert resposta.texto == MENSAGEM_ALERTA


def test_chat_geral_manda_pergunta_de_uma_area_so_para_o_agente_dela(tmp_path, agentes):
    resposta = _servico(tmp_path, agentes).enviar(CHAT_GERAL, "u1", "c1", "Quais alimentos têm fibra?")
    assert resposta.areas == [AREA_NUTRICAO]
    assert agentes[AREA_NUTRICAO].chamadas and not agentes[AREA_SAUDE_FISICA].chamadas


def test_chat_geral_sem_llm_aciona_as_duas_areas_e_deixa_lado_a_lado(tmp_path, agentes):
    resposta = _servico(tmp_path, agentes).enviar(
        CHAT_GERAL, "u1", "c1", "O que comer antes do treino de musculação?")
    assert set(resposta.areas) == {AREA_NUTRICAO, AREA_SAUDE_FISICA}
    assert resposta.modo_sincronizacao == "lado_a_lado"
    assert "Resposta de nutricao." in resposta.texto and "Resposta de saude_fisica." in resposta.texto


def test_chat_de_area_indica_o_chat_certo_para_pergunta_da_outra_area(tmp_path, agentes):
    resposta = _servico(tmp_path, agentes).enviar(
        AREA_NUTRICAO, "u1", "c1", "Quantas séries de agachamento são recomendadas para iniciantes?")
    assert resposta.tipo == "outra_area"
    assert "Saúde Física" in resposta.texto
    assert not agentes[AREA_NUTRICAO].chamadas


def test_chat_de_area_responde_a_parte_dele_e_indica_o_resto(tmp_path, agentes):
    resposta = _servico(tmp_path, agentes).enviar(
        AREA_NUTRICAO, "u1", "c1", "O que comer antes do treino de musculação?")
    assert resposta.areas == [AREA_NUTRICAO]
    assert resposta.redirecionamento and "Saúde Física" in resposta.redirecionamento
    assert not agentes[AREA_SAUDE_FISICA].chamadas


def test_pergunta_fora_das_areas_recebe_nao_sei_quando_o_llm_decide(tmp_path, agentes):
    llm = lambda _s, _u: {"pergunta_completa": "Quem ganhou o jogo?", "subperguntas": []}  # noqa: E731
    resposta = _servico(tmp_path, agentes, llm=llm).enviar(CHAT_GERAL, "u1", "c1", "Quem ganhou o jogo ontem?")
    assert resposta.tipo == "fora_das_areas"
    assert not any(a.chamadas for a in agentes.values())


def test_pergunta_de_estudos_diz_que_a_area_ainda_nao_tem_agente(tmp_path, agentes):
    resposta = _servico(tmp_path, agentes).enviar(CHAT_GERAL, "u1", "c1", "Como organizar meus estudos para a prova?")
    assert resposta.tipo == "fora_das_areas"
    assert "Estudos" in resposta.texto


def test_continuacao_chega_ao_llm_com_o_historico(tmp_path, agentes):
    vistos: List[str] = []

    def llm(sistema: str, usuario: str) -> Optional[dict]:
        if "prepara buscas" not in sistema:
            return None
        vistos.append(usuario)
        return {"pergunta_completa": "Quais alimentos ajudam quem tem hipertensão?", "subperguntas": [
            {"area": "nutricao", "pergunta": "Quais alimentos ajudam quem tem hipertensão?",
             "trecho_hipotetico": "O padrão DASH reduz a pressão."}]}

    servico = _servico(tmp_path, agentes, llm=llm)
    servico.hyde_na_busca = True  # o trecho hipotético só vai à busca com a flag (desligada por padrão)
    servico.enviar(CHAT_GERAL, "u1", "c1", "Tenho hipertensão, o que comer?")
    servico.enviar(CHAT_GERAL, "u1", "c1", "E quais evitar?")
    assert "Tenho hipertensão" in vistos[-1]
    ultima = agentes[AREA_NUTRICAO].chamadas[-1]
    assert ultima["pergunta"] == "Quais alimentos ajudam quem tem hipertensão?"
    assert "O padrão DASH reduz a pressão." in ultima["extras"]


def test_chat_geral_le_os_chats_de_area_e_cada_agente_recebe_so_a_sua_area(tmp_path, agentes):
    servico = _servico(tmp_path, agentes)
    servico.enviar(AREA_SAUDE_FISICA, "u1", "c-fisica", "Quantos minutos de caminhada por semana?")
    servico.enviar(AREA_NUTRICAO, "u1", "c-nutri", "Quais alimentos têm fibra?")
    servico.enviar(CHAT_GERAL, "u1", "c-geral", "O que comer antes do treino de musculação?")
    historico_nutri = agentes[AREA_NUTRICAO].chamadas[-1]["historico"]
    textos = " ".join(m.texto for m in historico_nutri)
    assert "fibra" in textos
    assert "caminhada" not in textos
    assert all(m.area in (None, AREA_NUTRICAO) for m in historico_nutri)


def test_chat_de_area_nao_le_o_chat_geral(tmp_path, agentes):
    servico = _servico(tmp_path, agentes)
    servico.enviar(CHAT_GERAL, "u1", "c-geral", "Quais alimentos têm ferro?")
    servico.enviar(AREA_NUTRICAO, "u1", "c-nutri", "Quais alimentos têm fibra?")
    historico = agentes[AREA_NUTRICAO].chamadas[-1]["historico"]
    assert "ferro" not in " ".join(m.texto for m in historico)


def test_apagar_conversa_remove_o_historico(tmp_path, agentes):
    servico = _servico(tmp_path, agentes)
    servico.enviar(CHAT_GERAL, "u1", "c1", "Quais alimentos têm fibra?")
    servico.apagar_conversa("u1", "c1")
    assert servico.historico.recentes("u1", "c1", limite=10) == []


def test_apagar_usuario_remove_todas_as_conversas(tmp_path, agentes):
    servico = _servico(tmp_path, agentes)
    servico.enviar(CHAT_GERAL, "u1", "c1", "Quais alimentos têm fibra?")
    servico.enviar(AREA_NUTRICAO, "u1", "c2", "Quais alimentos têm ferro?")
    servico.apagar_usuario("u1")
    assert servico.historico.recentes("u1", "c1", limite=10) == []
    assert servico.historico.recentes("u1", "c2", limite=10) == []


def test_pedido_restrito_pela_lei_da_area_traz_a_nota_legal(tmp_path, agentes):
    class AgenteComGuardrail(AgenteFalso):
        def responder(self, pergunta, top_k, consultas_extras, historico, fatos=()):
            resposta = super().responder(pergunta, top_k, consultas_extras, historico)
            return resposta.model_copy(update={"guardrail_triggered": True,
                                               "legal_compliance_notice": "Nota da Lei 9.696/1998."})

    agentes[AREA_SAUDE_FISICA] = AgenteComGuardrail(AREA_SAUDE_FISICA)
    resposta = _servico(tmp_path, agentes).enviar(AREA_SAUDE_FISICA, "u1", "c1", "Monte um treino de musculação para mim")
    assert resposta.texto.endswith("Nota da Lei 9.696/1998.")  # nota curta no fim (issue #118)


def test_sem_a_flag_o_trecho_hipotetico_nao_vai_para_a_busca(tmp_path, agentes):
    def llm(sistema, usuario):
        if "prepara buscas" not in sistema:
            return None
        return {"pergunta_completa": "Quais alimentos têm fibra?", "subperguntas": [
            {"area": "nutricao", "pergunta": "Quais alimentos têm fibra?", "trecho_hipotetico": "Fibras estão em grãos."}]}

    servico = _servico(tmp_path, agentes, llm=llm)
    servico.enviar(CHAT_GERAL, "u1", "c1", "Quais alimentos são ricos em fibra?")
    chamada = agentes[AREA_NUTRICAO].chamadas[-1]
    assert chamada["extras"] == []
    assert chamada["pergunta"] == "Quais alimentos são ricos em fibra?"  # sem Histórico, a mensagem como veio


def _com_trechos(agente: AgenteFalso, prefixo: str) -> AgenteFalso:
    """Agente falso que cita [T1] e devolve um Trecho recuperado."""
    from src.models.schemas import DocumentChunk, RetrievedChunk

    original = agente.responder

    def responder(pergunta, top_k, extras, historico, fatos=()):
        resposta = original(pergunta, top_k, extras, historico)
        chunk = DocumentChunk(chunk_id=f"{prefixo}-p001-01", doc_id=prefixo, title=f"Fonte {prefixo}",
                              source_organization="Org", publication_year=2020, clinical_domain="x",
                              evidence_level="GUIDELINE_CONSENSUS", section_path="S", raw_text="t",
                              contextualized_text="t", pagina_pdf=1)
        return resposta.model_copy(update={"evidence_summary": f"Frase de {prefixo} [T1].",
                                           "retrieved_chunks": [RetrievedChunk(chunk=chunk)],
                                           "citations": [f"[{prefixo}] citação própria [T1]"]})

    agente.responder = responder
    return agente


def test_citacoes_do_chat_geral_seguem_a_numeracao_do_texto_sincronizado(tmp_path, agentes):
    _com_trechos(agentes[AREA_NUTRICAO], "guia")
    _com_trechos(agentes[AREA_SAUDE_FISICA], "who")
    resposta = _servico(tmp_path, agentes).enviar(CHAT_GERAL, "u1", "c1", "O que comer antes do treino de musculação?")
    assert "[T2]" in resposta.texto_com_marcadores
    assert [c.split(" ")[0] for c in resposta.citacoes] == ["¹", "²"]
    assert "Fonte who" in resposta.citacoes[1]


def test_chat_de_area_manda_so_a_subpergunta_da_area_ao_agente(tmp_path, agentes):
    def llm(sistema, usuario):
        if "prepara buscas" not in sistema:
            return None
        return {"pergunta_completa": "O que comer antes do treino e quantas séries fazer?", "subperguntas": [
            {"area": "nutricao", "pergunta": "O que comer antes do treino?", "trecho_hipotetico": ""},
            {"area": "saude_fisica", "pergunta": "Quantas séries fazer?", "trecho_hipotetico": ""}]}

    _servico(tmp_path, agentes, llm=llm).enviar(
        AREA_NUTRICAO, "u1", "c1", "O que comer antes do treino e quantas séries devo fazer?")
    assert agentes[AREA_NUTRICAO].chamadas[-1]["pergunta"] == "O que comer antes do treino?"


def test_pergunta_das_duas_areas_fica_no_historico_dos_dois_agentes(tmp_path, agentes):
    servico = _servico(tmp_path, agentes)
    servico.enviar(CHAT_GERAL, "u1", "c1", "O que comer antes do treino de musculação?")
    servico.enviar(CHAT_GERAL, "u1", "c1", "E depois do treino de musculação, o que comer?")
    for agente in agentes.values():
        textos = [m.texto for m in agente.chamadas[-1]["historico"]]
        assert "O que comer antes do treino de musculação?" in textos


def test_campos_repetidos_da_sintese_nao_aparecem_duas_vezes(tmp_path, agentes):
    class AgenteRepetido(AgenteFalso):
        def responder(self, pergunta, top_k, extras, historico, fatos=()):
            r = super().responder(pergunta, top_k, extras, historico)
            frase = "Ovos no café da manhã aumentam a saciedade [T1]."
            return r.model_copy(update={"evidence_summary": frase,
                                        "physiological_mechanism": frase + " Outra frase sobre ovos [T1].",
                                        "protocol_findings": frase})

    agentes[AREA_NUTRICAO] = AgenteRepetido(AREA_NUTRICAO)
    resposta = _servico(tmp_path, agentes).enviar(CHAT_GERAL, "u1", "c1", "Quais alimentos ajudam na saciedade?")
    assert resposta.texto_com_marcadores.count("Ovos no café da manhã aumentam a saciedade") == 1
    assert "Outra frase sobre ovos" in resposta.texto_com_marcadores


def test_saudacao_recebe_apresentacao_e_nao_fora_das_areas(tmp_path, agentes):
    resposta = _servico(tmp_path, agentes).enviar(CHAT_GERAL, "u1", "c1", "Olá tudo bem")
    assert resposta.tipo == "conversa"
    assert "Nutrição" in resposta.texto and "Saúde Física" in resposta.texto
    assert not any(a.chamadas for a in agentes.values())


def test_pedido_com_termo_de_area_nao_e_conversa_social(tmp_path, agentes):
    resposta = _servico(tmp_path, agentes).enviar(CHAT_GERAL, "u1", "c1", "Olá, gostaria de treinar perna, pode me ajudar?")
    assert resposta.tipo == "agente"
    assert resposta.areas == [AREA_SAUDE_FISICA]


def test_citacoes_viram_notas_no_fim_do_paragrafo(tmp_path, agentes):
    _com_trechos(agentes[AREA_NUTRICAO], "guia")
    resposta = _servico(tmp_path, agentes).enviar(CHAT_GERAL, "u1", "c1", "Quais alimentos têm fibra?")
    assert "[T1]" not in resposta.texto
    assert resposta.texto.rstrip().endswith("¹")
    assert resposta.citacoes[0].startswith("¹ ")
    assert "[T1]" in resposta.texto_com_marcadores


def test_sinal_de_alerta_guarda_so_os_sinais_no_historico(tmp_path, agentes):
    servico = _servico(tmp_path, agentes)
    mensagem = "Senti dor no peito forte correndo"
    servico.enviar(CHAT_GERAL, "u1", "c1", mensagem)
    guardadas = " ".join(m.texto for m in servico.historico.recentes("u1", "c1", limite=10))
    assert mensagem not in guardadas
    assert "[sinal de alerta: dor_no_peito]" in guardadas


def test_frase_repetida_com_e_sem_marcador_aparece_uma_vez(tmp_path, agentes):
    class AgenteExtrativo(AgenteFalso):
        def responder(self, pergunta, top_k, consultas_extras, historico, fatos=()):
            r = super().responder(pergunta, top_k, consultas_extras, historico, fatos)
            return r.model_copy(update={
                "evidence_summary": "Fibra ajuda o intestino [T1]. É importante também saber que órgãos do [T1].",
                "physiological_mechanism": "Fibra ajuda o intestino. É importante também saber que órgãos do [T1]",
                "protocol_findings": ""})

    agentes[AREA_NUTRICAO] = AgenteExtrativo(AREA_NUTRICAO)
    resposta = _servico(tmp_path, agentes).enviar(AREA_NUTRICAO, "u1", "c1", "Quais alimentos têm fibra?")
    assert resposta.texto_com_marcadores.count("Fibra ajuda o intestino") == 1
    assert resposta.texto_com_marcadores.count("órgãos do") == 1


def test_frase_repetida_dentro_do_mesmo_item_aparece_uma_vez(tmp_path, agentes):
    class AgenteQueRepete(AgenteFalso):
        def responder(self, pergunta, top_k, consultas_extras, historico, fatos=()):
            r = super().responder(pergunta, top_k, consultas_extras, historico, fatos)
            frase = "Os mecanismos biológicos que regulam nosso apetite são complexos"
            return r.model_copy(update={"evidence_summary": f"Comer devagar ajuda [T1]. ({frase}. {frase}.) [T1]",
                                        "physiological_mechanism": "", "protocol_findings": ""})

    agentes[AREA_NUTRICAO] = AgenteQueRepete(AREA_NUTRICAO)
    resposta = _servico(tmp_path, agentes).enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer chocolate?")
    assert resposta.texto_com_marcadores.count("Os mecanismos biológicos") == 1


def test_trecho_hipotetico_vai_so_a_busca_de_saude_fisica(tmp_path, agentes):
    """Issue #105: com o HyDE de Saúde Física ligado (desligado por padrão), ele entra na busca do Agente de Saúde Física e não na de Nutrição."""
    def llm(sistema: str, usuario: str) -> Optional[dict]:
        if "prepara buscas" not in sistema:
            return None
        return {"pergunta_completa": "O que comer antes do treino de perna?", "subperguntas": [
            {"area": "nutricao", "pergunta": "O que comer antes do treino?", "trecho_hipotetico": "Carboidratos antes."},
            {"area": "saude_fisica", "pergunta": "Treino de perna", "trecho_hipotetico": "Lower body training."}]}

    servico = _servico(tmp_path, agentes, llm=llm)
    servico.hyde_na_busca, servico.hyde_na_busca_saude_fisica = False, True
    servico.enviar(CHAT_GERAL, "u1", "c1", "O que comer antes de treinar perna?")
    assert "Lower body training." in agentes[AREA_SAUDE_FISICA].chamadas[-1]["extras"]
    assert "Carboidratos antes." not in agentes[AREA_NUTRICAO].chamadas[-1]["extras"]


def _llm_com_subpergunta(area: str, subpergunta: str):
    def llm(sistema: str, usuario: str) -> Optional[dict]:
        if "prepara buscas" not in sistema:
            return None
        return {"pergunta_completa": subpergunta, "subperguntas": [{"area": area, "pergunta": subpergunta}]}
    return llm


def test_subpergunta_da_reescrita_entra_na_busca_junto_com_a_frase_da_pessoa(tmp_path, agentes):
    """Issue #138 (TM02): a busca vai com a frase da pessoa e, como consulta extra, com a Subpergunta."""
    llm = _llm_com_subpergunta("saude_fisica", "Stiff vs. Hip Abduction Machine Exercise Substitution")
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "c.sqlite3"), llm=llm,
                            subpergunta_na_busca={AREA_SAUDE_FISICA: True})
    mensagem = "não quero fazer cadeira abdutora, posso fazer stiff?"
    servico.enviar(AREA_SAUDE_FISICA, "u1", "c1", mensagem)
    chamada = agentes[AREA_SAUDE_FISICA].chamadas[-1]
    assert chamada["pergunta"] == mensagem
    assert chamada["extras"] == ["Stiff vs. Hip Abduction Machine Exercise Substitution"]


@pytest.mark.parametrize("ligada,subpergunta", [
    (False, "Quais alimentos têm fibra solúvel?"),   # chave da área desligada
    (True, "quais alimentos tem fibra?"),           # igual à frase, sem acento nem maiúscula
])
def test_subpergunta_nao_entra_com_a_chave_desligada_ou_igual_a_frase(tmp_path, agentes, ligada, subpergunta):
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "c.sqlite3"),
                            llm=_llm_com_subpergunta("nutricao", subpergunta),
                            subpergunta_na_busca={AREA_NUTRICAO: ligada})
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "Quais alimentos têm fibra?")
    assert agentes[AREA_NUTRICAO].chamadas[-1]["extras"] == []


def test_sem_llm_nenhuma_consulta_extra_e_acrescentada(tmp_path, agentes):
    """Sem LLM (CI), a reescrita por regras repete a frase: a busca fica como antes da #138."""
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "c.sqlite3"),
                            subpergunta_na_busca={AREA_NUTRICAO: True, AREA_SAUDE_FISICA: True})
    servico.enviar(AREA_SAUDE_FISICA, "u1", "c1", "Supino reto ou inclinado?")
    assert agentes[AREA_SAUDE_FISICA].chamadas[-1]["extras"] == []


def test_resposta_traz_o_tempo_de_cada_etapa(tmp_path, agentes):
    # Issue #107: a medição de latência lê estes tempos.
    resposta = _servico(tmp_path, agentes).enviar(CHAT_GERAL, "u1", "c1", "O que comer antes do treino de musculação?")
    assert {"portoes", "roteamento", "agentes", "agente_nutricao", "agente_saude_fisica",
            "sincronizador", "total"} <= set(resposta.tempos)
    assert resposta.tempos["total"] >= resposta.tempos["agentes"]
    assert resposta.motivo_sincronizacao == "sem_llm"


def test_resposta_de_portao_tambem_traz_o_tempo(tmp_path, agentes):
    resposta = _servico(tmp_path, agentes).enviar(CHAT_GERAL, "u1", "c1", "Senti dor no peito forte correndo")
    assert resposta.tipo == "alerta"
    assert set(resposta.tempos) == {"portoes", "total"}


class AgenteLento(AgenteFalso):
    """Espera o outro agente começar: só termina se os dois rodarem ao mesmo tempo."""

    def __init__(self, area: str, barreira):
        super().__init__(area)
        self.barreira = barreira

    def responder(self, *args, **kwargs):
        self.barreira.wait(timeout=5)
        return super().responder(*args, **kwargs)


def test_agentes_em_paralelo_rodam_ao_mesmo_tempo_e_mantem_a_ordem(tmp_path):
    import threading

    barreira = threading.Barrier(2)
    agentes = {AREA_NUTRICAO: AgenteLento(AREA_NUTRICAO, barreira),
               AREA_SAUDE_FISICA: AgenteLento(AREA_SAUDE_FISICA, barreira)}
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "c.sqlite3"),
                            agentes_em_paralelo=True)
    resposta = servico.enviar(CHAT_GERAL, "u1", "c1", "O que comer antes do treino de musculação?")
    assert not barreira.broken  # com os agentes em sequência, a barreira esgotaria o tempo e quebraria
    assert resposta.areas == [AREA_NUTRICAO, AREA_SAUDE_FISICA]
    assert resposta.texto.index("Resposta de nutricao.") < resposta.texto.index("Resposta de saude_fisica.")


def _resposta_extrativa(status: str, texto: str) -> ConsultantResponse:
    return ConsultantResponse(
        response_id="r", original_query="q", effective_query="q", guardrail_triggered=False,
        intent_category="SAFE_EVIDENCE_QUERY", evidence_summary=texto, physiological_mechanism="",
        protocol_findings="", evidence_grade="N/A", corpus_version="c", prompt_version="p", model_version="m",
        fontes_version="f", fundamentacao_status=status)


def test_extrativa_em_ingles_depois_de_falha_do_llm_vira_aviso_em_portugues():
    from src.chat.servico import MENSAGEM_SEM_RESPOSTA_EM_PORTUGUES, texto_da_resposta
    ingles = ("Significant hypertrophy can be achieved when training a muscle group once per week [T1]. "
              "It may be advantageous to spread out the volume over more sessions [T2].")
    texto = texto_da_resposta(_resposta_extrativa("extrativa_apos_falha_do_llm", ingles))
    assert texto == MENSAGEM_SEM_RESPOSTA_EM_PORTUGUES
    assert "hypertrophy" not in texto
    # Issue #132: com a falha, não se sabe se os Trechos tratam da pergunta (na régua, "grávida pode comer
    # sushi?", tema sem cobertura, recebia "as fontes que tratam da sua pergunta estão listadas abaixo").
    # A mensagem não afirma nada sobre as fontes, não cita Trecho e encaminha a um profissional.
    assert "[T" not in texto and "fontes" not in texto.lower()
    assert "profissional" in texto and "Tente de novo" in texto


def test_aviso_de_falha_em_ingles_sai_sem_citacao_da_taco_nem_do_grafo(tmp_path, agentes):
    from src.chat.servico import MENSAGEM_SEM_RESPOSTA_EM_PORTUGUES
    ingles = "Dietary fiber intake is associated with lower cardiovascular risk in adults [T1]."
    falha = _resposta_extrativa("extrativa_apos_falha_do_llm", ingles)
    falha.citations = ["[TACO_1] Tabela TACO", "[KG_1] Grafo causal"]
    agentes[AREA_NUTRICAO].responder = lambda *args, **kwargs: falha
    resposta = _servico(tmp_path, agentes).enviar(AREA_NUTRICAO, "u1", "c1", "Fibra faz bem ao coração?")
    assert resposta.texto == MENSAGEM_SEM_RESPOSTA_EM_PORTUGUES
    assert resposta.citacoes == []  # issue #132: o aviso não cita fonte nenhuma


def test_extrativa_em_portugues_ou_sem_llm_configurado_nao_muda():
    from src.chat.servico import texto_da_resposta
    portugues = "O consumo de fibras é recomendado para a saúde do intestino [T1]."
    assert texto_da_resposta(_resposta_extrativa("extrativa_apos_falha_do_llm", portugues)) == portugues
    ingles = "Training volume is important for the hypertrophy of the muscle [T1]."
    assert texto_da_resposta(_resposta_extrativa("extrativa", ingles)) == ingles


def test_nota_legal_curta_vem_no_fim_sem_citar_a_lei():
    """Issue #118: nota curta e humana, no fim da resposta do Pedido individual, ainda fixa por código."""
    from src.agent.guardrails import LAW_8234_COMPLIANCE_NOTICE
    from src.agents.fisica.guardrail import AVISO_LEI_9696
    from src.chat.servico import texto_da_resposta
    for nota, profissional in ((LAW_8234_COMPLIANCE_NOTICE, "nutricionista"),
                               (AVISO_LEI_9696, "profissional de Educação Física")):
        assert profissional in nota and "Lei" not in nota and len(nota) <= 200
    resposta = _resposta_extrativa("llm_citacoes_validas", "O consumo de fibras é recomendado [T1].")
    resposta = resposta.model_copy(update={"guardrail_triggered": True,
                                           "legal_compliance_notice": LAW_8234_COMPLIANCE_NOTICE})
    texto = texto_da_resposta(resposta)
    assert texto.startswith("O consumo de fibras") and texto.endswith(LAW_8234_COMPLIANCE_NOTICE)


# --- Grafo causal no chat (issue #133) ------------------------------------------------------------

def test_frase_so_com_grafo_sai_do_texto_do_chat():
    # Na régua (#118), "3 a 5 g/dia [GRAFO]" e "tapioca para quem tem diabetes" vinham só do grafo.
    from src.chat.servico import texto_da_resposta
    texto = ("A creatina aumenta a força em treinos de alta intensidade [T1]. "
             "Recomenda-se de 3 a 5 g por dia [GRAFO]. "
             "O efeito aparece em adultos jovens [T2][GRAFO].")
    saida = texto_da_resposta(_resposta_extrativa("llm_citacoes_validas", texto))
    assert "3 a 5 g" not in saida
    assert "[T1]" in saida and "[T2][GRAFO]" in saida  # com Trecho, a frase fica


def test_resposta_so_com_grafo_vira_o_nao_sei():
    from src.chat.servico import texto_da_resposta
    from src.rag.abstencao import MENSAGEM_NAO_SEI
    saida = texto_da_resposta(_resposta_extrativa("llm_citacoes_validas", "A tapioca é indicada para quem tem diabetes [GRAFO]."))
    assert saida == MENSAGEM_NAO_SEI


def test_rotulo_interno_do_grafo_nao_aparece_nas_fontes_do_chat(tmp_path):
    class AgenteComGrafo(AgenteFalso):
        def responder(self, *args, **kwargs):
            r = super().responder(*args, **kwargs)
            return r.model_copy(update={
                "evidence_summary": "O Guia recomenda evitar ultraprocessados [T1].",
                "citations": ["[KG_4LAYER_PICO_GRADE] Grafo de Conhecimento de 4 Camadas (NetworkX: 2 cadeias)",
                              "[TACO_4ED_UNICAMP] Tabela Brasileira de Composição de Alimentos"]})

    agentes = {AREA_NUTRICAO: AgenteComGrafo(AREA_NUTRICAO), AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "h.sqlite3"), llm=None)
    r = servico.enviar(AREA_NUTRICAO, "u1", "c1", "Ultraprocessados fazem mal?")
    assert not any(c.startswith("[KG_") for c in r.citacoes)
    assert not any(c.startswith("[TACO_") for c in r.citacoes)  # o texto não cita [TACO]


def test_bloco_cru_do_grafo_no_mecanismo_sai_do_texto_do_chat():
    # Régua (#133, Q28): a mistura com a extrativa punha "(... CAMINHOS DO GRAFO ... 3g a 5g/dia)" no
    # mecanismo, sem marcador [GRAFO].
    from src.chat.servico import CABECALHO_CAMINHOS_DO_GRAFO, texto_da_resposta
    mecanismo = ("A creatina aumenta a fosfocreatina muscular [T1]. (O uso deve ser avaliado caso a caso [T2].\n\n"
                 f"{CABECALHO_CAMINHOS_DO_GRAFO} (NetworkX: Alimento ➔ Composto):\n"
                 "- ✅ [GRADE_A] [1. Alimento: Creatina] | Protocolo: 3g a 5g/dia em indivíduos saudáveis)")
    resposta = _resposta_extrativa("llm_citacoes_validas", "A creatina é estudada em treinos de força [T1].")
    saida = texto_da_resposta(resposta.model_copy(update={"physiological_mechanism": mecanismo}))
    assert CABECALHO_CAMINHOS_DO_GRAFO not in saida and "3g a 5g" not in saida
    assert "avaliado caso a caso [T2].)" in saida  # o parêntese da mistura fecha


def test_mecanismo_so_com_o_bloco_do_grafo_some():
    from src.chat.servico import CABECALHO_CAMINHOS_DO_GRAFO, texto_da_resposta
    resposta = _resposta_extrativa("llm_citacoes_validas", "O Guia recomenda evitar ultraprocessados [T1].")
    saida = texto_da_resposta(resposta.model_copy(update={
        "physiological_mechanism": f"({CABECALHO_CAMINHOS_DO_GRAFO}:\n- ✅ caminho)"}))
    assert saida == "O Guia recomenda evitar ultraprocessados [T1]."


def test_cabecalho_do_grafo_no_chat_e_o_do_motor_do_grafo():
    import inspect
    from src.chat.servico import CABECALHO_CAMINHOS_DO_GRAFO
    from src.retrieval.graph_engine import CausalKnowledgeGraphEngine
    assert CABECALHO_CAMINHOS_DO_GRAFO in inspect.getsource(CausalKnowledgeGraphEngine.traverse_for_query)


def test_bloco_da_taco_no_texto_cita_a_taco_nas_fontes(tmp_path):
    # Revisão do PR #141: a síntese acrescenta o bloco da TACO sem o marcador [TACO]; com os valores no
    # texto, a fonte precisa aparecer (RN04).
    from src.retrieval.taco_tool import CABECALHO_DADOS_TACO

    class AgenteComTaco(AgenteFalso):
        def responder(self, *args, **kwargs):
            r = super().responder(*args, **kwargs)
            return r.model_copy(update={
                "evidence_summary": "O ovo é fonte de proteína segundo o guia [T1].",
                "protocol_findings": (f"{CABECALHO_DADOS_TACO} (4ª Ed. Unicamp — por 100g):\n"
                                      "- Ovo, de galinha, inteiro, cozido: Energia: 145.7 kcal | Proteína: 13.29 g"),
                "citations": ["[TACO_4ED_UNICAMP] Tabela Brasileira de Composição de Alimentos"],
                "fundamentacao_status": "llm_citacoes_validas"})

    agentes = {AREA_NUTRICAO: AgenteComTaco(AREA_NUTRICAO), AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}
    r = _servico(tmp_path, agentes).enviar(AREA_NUTRICAO, "u1", "c1", "O ovo tem quanta proteína?")
    assert "proteína 13,3 g" in r.texto  # legível desde a #199
    from src.chat.servico import FONTE_TACO_NO_CHAT
    assert FONTE_TACO_NO_CHAT in r.citacoes


def test_bloco_da_taco_no_lado_a_lado_cita_a_taco_nas_fontes(tmp_path):
    # Revisão do PR #141: com duas áreas lado a lado, o bloco da TACO do agente de Nutrição continua no
    # texto; a fonte precisa aparecer também nesse caminho (RN04).
    from src.retrieval.taco_tool import CABECALHO_DADOS_TACO

    class AgenteComTaco(AgenteFalso):
        def responder(self, *args, **kwargs):
            r = super().responder(*args, **kwargs)
            return r.model_copy(update={
                "evidence_summary": "O ovo é fonte de proteína segundo o guia [T1].",
                "protocol_findings": (f"{CABECALHO_DADOS_TACO} (4ª Ed. Unicamp — por 100g):\n"
                                      "- Ovo, de galinha, inteiro, cozido: Energia: 145.7 kcal | Proteína: 13.29 g"),
                "citations": ["[TACO_4ED_UNICAMP] Tabela Brasileira de Composição de Alimentos"],
                "fundamentacao_status": "llm_citacoes_validas"})

    agentes = {AREA_NUTRICAO: AgenteComTaco(AREA_NUTRICAO), AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}
    r = _servico(tmp_path, agentes).enviar(CHAT_GERAL, "u1", "c1", "O que comer antes do treino de musculação?")
    assert r.areas == [AREA_NUTRICAO, AREA_SAUDE_FISICA] and r.modo_sincronizacao == "lado_a_lado"
    assert "proteína 13,3 g" in r.texto  # legível desde a #199
    from src.chat.servico import FONTE_TACO_NO_CHAT
    assert r.citacoes.count(FONTE_TACO_NO_CHAT) == 1


def test_rotulos_internos_nao_aparecem_no_texto_exibido(tmp_path):
    class AgenteGrafoComTrecho(AgenteFalso):
        def responder(self, *args, **kwargs):
            r = super().responder(*args, **kwargs)
            return r.model_copy(update={
                "evidence_summary": ("A creatina aumenta a força em treinos intensos segundo os ensaios [T1][GRAFO]. "
                                     "O feijão tem proteína [TACO]."),
                "fundamentacao_status": "llm_citacoes_validas"})

    agentes = {AREA_NUTRICAO: AgenteGrafoComTrecho(AREA_NUTRICAO), AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}
    r = _servico(tmp_path, agentes).enviar(AREA_NUTRICAO, "u1", "c1", "Creatina funciona?")
    assert "[GRAFO]" not in r.texto and "[TACO]" not in r.texto
    # Sem espaço sobrando antes do ponto. O agente falso não devolve Trechos: o [T1] não vira nota
    # (desde a #199, nota sem fonte não aparece).
    assert r.texto.endswith("segundo os ensaios. O feijão tem proteína.")


def test_nao_sei_por_so_haver_frase_do_grafo_vira_lacuna(tmp_path):
    from src.rag.abstencao import MENSAGEM_NAO_SEI

    class AgenteSoGrafo(AgenteFalso):
        def responder(self, *args, **kwargs):
            r = super().responder(*args, **kwargs)
            return r.model_copy(update={"evidence_summary": "A tapioca é indicada para quem tem diabetes [GRAFO].",
                                        "fundamentacao_status": "llm_citacoes_validas"})

    agentes = {AREA_NUTRICAO: AgenteSoGrafo(AREA_NUTRICAO), AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}
    servico = _servico(tmp_path, agentes)
    r = servico.enviar(AREA_NUTRICAO, "u1", "c1", "Tapioca serve para quem tem diabetes?")
    assert r.texto == MENSAGEM_NAO_SEI
    assert [lacuna["tipo"] for lacuna in servico.lacunas.listar()] == ["nao_sei"]


def _resposta_em_tres_campos(resumo: str, mecanismo: str, protocolo: str) -> ConsultantResponse:
    r = _resposta_extrativa("llm_citacoes_validas", resumo)
    r.physiological_mechanism, r.protocol_findings = mecanismo, protocolo
    return r


def test_frase_que_repete_outra_com_quase_as_mesmas_palavras_aparece_uma_vez_so():
    """O modelo repetia a mesma informação nos três campos, com variações (resposta real do Groq)."""
    from src.chat.servico import texto_da_resposta
    texto = texto_da_resposta(_resposta_em_tres_campos(
        "A água consumida deve ser potável; se houver dúvidas sobre a qualidade, deve-se filtrá-la e fervê-la "
        "antes do consumo [T1].",
        "Sensores de sede no cérebro detectam a necessidade hídrica do organismo [T2].",
        "Garantir que a água seja potável; se houver dúvidas, filtrá-la e fervê-la antes do consumo [T1]."))
    assert texto.count("filtrá") == 1
    assert "Sensores de sede" in texto


def test_frases_diferentes_com_algumas_palavras_em_comum_continuam_todas():
    from src.chat.servico import texto_da_resposta
    texto = texto_da_resposta(_resposta_em_tres_campos(
        "As fibras solúveis da aveia reduzem o colesterol LDL no sangue [T1].",
        "As fibras formam um gel que atrasa a absorção de gorduras no intestino [T2].",
        "Consumir aveia no café da manhã ajuda a manter a rotina de fibras [T3]."))
    assert "reduzem o colesterol" in texto and "gel que atrasa" in texto and "café da manhã" in texto


def _llm_reescrita_e_reformulacao(consultas):
    def llm(sistema: str, usuario: str) -> Optional[dict]:
        if "prepara buscas" in sistema:
            return {"pergunta_completa": "dor no joelho ao correr",
                    "subperguntas": [{"area": "saude_fisica", "pergunta": "dor no joelho ao correr"}]}
        if "reformula buscas" in sistema:
            return {"consultas": consultas}
        return None
    return llm


@pytest.mark.parametrize("ligada,esperado", [(True, ["patellofemoral pain running"]), (False, [])])
def test_consulta_em_ingles_entra_so_com_a_chave_e_so_a_primeira(tmp_path, agentes, ligada, esperado):
    """Issue #222: com a chave ligada, a 1ª consulta de `reformular` entra na busca de Saúde Física."""
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "c.sqlite3"),
                            llm=_llm_reescrita_e_reformulacao(["patellofemoral pain running", "knee pain"]),
                            consulta_ingles_saude_fisica=ligada)
    servico.enviar(AREA_SAUDE_FISICA, "u1", "c1", "dor no joelho ao correr")
    assert agentes[AREA_SAUDE_FISICA].chamadas[-1]["extras"] == esperado


def test_consulta_em_ingles_nao_entra_na_busca_de_nutricao(tmp_path, agentes):
    def llm(sistema: str, usuario: str) -> Optional[dict]:
        if "prepara buscas" in sistema:
            return {"pergunta_completa": "fibra", "subperguntas": [{"area": "nutricao", "pergunta": "fibra"}]}
        return {"consultas": ["dietary fiber"]} if "reformula buscas" in sistema else None
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "c.sqlite3"), llm=llm,
                            consulta_ingles_saude_fisica=True)
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "fibra")
    assert agentes[AREA_NUTRICAO].chamadas[-1]["extras"] == []
