"""Issue #128: pergunta sobre o assistente, redação que fala das fontes e continuação depois do "não sei".

Mensagens tiradas do teste manual da interface de 01/12/2026.
"""

import json

import pytest

from src.chat.historico import HistoricoSQLite
from src.chat.servico import CHAT_GERAL, ServicoDeChat
from src.models.schemas import ConsultantResponse
from src.orquestrador.conversa import APRESENTACOES, pergunta_sobre_o_assistente, tipo_social
from src.orquestrador.redator import fala_do_material, redigir
from src.orquestrador.reescrita import MARCA_MENSAGEM_FIXA, Mensagem, reescrever
from src.orquestrador.roteamento import AREA_NUTRICAO, AREA_SAUDE_FISICA

TEXTO = "O Guia recomenda evitar alimentos ultraprocessados [T1]. Eles costumam ter muito açúcar [T1]."


# 1. Pergunta sobre o assistente


@pytest.mark.parametrize("mensagem", [
    "quais são sua principais funções na area de saúde física",
    "quais as suas funções?",
    "o que você faz na parte de nutrição?",
    "como você pode me ajudar com a dieta?",
    "pra que serve esse app?",
    "me fala suas funcionalidades",
])
def test_pergunta_sobre_o_assistente_e_apresentacao_mesmo_com_termo_de_area(mensagem):
    assert pergunta_sobre_o_assistente(mensagem)
    assert tipo_social(mensagem) == "apresentacao"


@pytest.mark.parametrize("mensagem", [
    "o que você faz para ganhar massa muscular rapidamente no treino de perna?",
    "quais são as funções da proteína no corpo?",
    "quanto de proteína devo comer?",
    "como faço para ganhar massa?",
])
def test_pergunta_de_conteudo_nao_e_sobre_o_assistente(mensagem):
    assert not pergunta_sobre_o_assistente(mensagem)


class AgenteFalso:
    def __init__(self, area, abstencao=False, status="llm_citacoes_validas"):
        self.area, self.abstencao, self.status, self.chamadas = area, abstencao, status, []

    def responder(self, pergunta, top_k, consultas_extras, historico, fatos=()):
        self.chamadas.append(pergunta)
        texto = "Não encontrei nas fontes do CULTIVA uma resposta para isso." if self.abstencao else TEXTO
        return ConsultantResponse(
            response_id=f"r{len(self.chamadas)}", original_query=pergunta, effective_query=pergunta,
            guardrail_triggered=False, intent_category="SAFE_EVIDENCE_QUERY", evidence_summary=texto,
            physiological_mechanism="", protocol_findings="", evidence_grade="N/A", corpus_version="c",
            prompt_version="p", model_version="m", fontes_version="f", abstencao=self.abstencao,
            fundamentacao_status="lacuna_de_relevancia" if self.abstencao else self.status)


class LLMQueRegistra:
    """Reescrita que devolve a mensagem como veio e guarda o histórico recebido."""

    def __init__(self):
        self.historicos = []

    def __call__(self, sistema, usuario):
        if "prepara buscas" not in sistema:
            return None
        entrada = json.loads(usuario)
        self.historicos.append(entrada["historico"])
        return {"pergunta_completa": entrada["mensagem_nova"],
                "subperguntas": [{"area": AREA_SAUDE_FISICA, "pergunta": entrada["mensagem_nova"]}]}


def _servico(tmp_path, agentes, llm):
    return ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "h.sqlite3"), llm=llm,
                         executar_em_segundo_plano=lambda tarefa: None)


def test_pergunta_sobre_o_assistente_no_meio_da_conversa_nao_vai_para_a_busca(tmp_path):
    agentes = {AREA_NUTRICAO: AgenteFalso(AREA_NUTRICAO), AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}
    servico = _servico(tmp_path, agentes, LLMQueRegistra())
    servico.enviar(CHAT_GERAL, "u1", "c1", "Como ganhar massa muscular no treino?")
    chamadas_antes = sum(len(a.chamadas) for a in agentes.values())
    r = servico.enviar(CHAT_GERAL, "u1", "c1", "quais são sua principais funções na area de saúde física")
    assert r.tipo == "conversa" and r.texto == APRESENTACOES[CHAT_GERAL]
    assert sum(len(a.chamadas) for a in agentes.values()) == chamadas_antes


# 2. Redação que fala das fontes


@pytest.mark.parametrize("frase", [
    "As frases fornecidas falam sobre jejum intermitente.",
    "Os trechos não respondem diretamente.",
    "As informações apresentadas tratam de perda de peso.",
    "Nas frases, o Guia recomenda evitar ultraprocessados.",
    "As informações disponíveis falam sobre os benefícios da atividade física.",
    "Na tabela fornecida, o pão francês tem 300 kcal.",
    "A tabela apresentada traz o valor de proteína.",
])
def test_redacao_que_fala_do_material_e_reconhecida(frase):
    assert fala_do_material(frase)


@pytest.mark.parametrize("frase", [
    "O Guia recomenda evitar alimentos ultraprocessados.",
    "Ainda não há uma resposta clara sobre treinar em jejum, mas o jejum intermitente foi estudado.",
    "As fontes de proteína incluem feijão e ovos.",
    "Pela Tabela TACO, o pão francês tem cerca de 300 kcal por 100 g.",
])
def test_redacao_que_fala_com_a_pessoa_passa(frase):
    assert not fala_do_material(frase)


def test_redator_recusa_a_redacao_que_fala_das_frases_fornecidas():
    redacao = {"frases": [{"frase": "As frases fornecidas falam sobre ultraprocessados.", "origem": [1]},
                          {"frase": "Eles costumam ter muito açúcar.", "origem": [2]}]}
    assert redigir("Chocolate faz mal?", TEXTO, lambda s, u: redacao) is None


def test_prompt_da_redacao_proibe_falar_do_material():
    from src.orquestrador.redator import SISTEMA_REDACAO
    assert "Nunca fale do material" in SISTEMA_REDACAO
    assert "diga isso com honestidade e mostre o que elas dizem" not in SISTEMA_REDACAO


# 3. Continuação depois do "não sei"


def test_reescrita_nao_recebe_as_mensagens_fixas_do_assistente():
    recebido = []

    def llm(sistema, usuario):
        recebido.append(json.loads(usuario)["historico"])
        return None

    historico = [
        Mensagem("usuario", "tem algum benefício em treinar em jejum?"),
        Mensagem("assistente", "Não encontrei nas fontes uma resposta para isso.",
                 areas=[AREA_SAUDE_FISICA, MARCA_MENSAGEM_FIXA]),
        Mensagem("usuario", "e caminhada?"),
        Mensagem("assistente", "A OMS recomenda atividade física regular.", area=AREA_SAUDE_FISICA,
                 areas=[AREA_SAUDE_FISICA]),
    ]
    reescrever("tá mas eu posso fazer então?", historico, llm)
    assert "treinar em jejum" in recebido[0]
    assert "Não encontrei" not in recebido[0]
    assert "A OMS recomenda" in recebido[0]


def test_lacuna_do_agente_fica_no_historico_mas_nao_vai_para_a_reescrita(tmp_path):
    agentes = {AREA_NUTRICAO: AgenteFalso(AREA_NUTRICAO),
               AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA, abstencao=True)}
    llm = LLMQueRegistra()
    servico = _servico(tmp_path, agentes, llm)
    servico.enviar(AREA_SAUDE_FISICA, "u1", "c1", "tem algum benefício em treinar em jejum?")
    servico.enviar(AREA_SAUDE_FISICA, "u1", "c1", "tá mas eu posso fazer então?")
    guardadas = servico.historico.recentes("u1", "c1", 10)
    assert any(m.papel == "assistente" and m.fixa for m in guardadas)
    assert "treinar em jejum" in llm.historicos[-1]
    assert "Não encontrei" not in llm.historicos[-1]
    # A área continua valendo para o Histórico de cada Agente.
    assert all(m.e_da_area(AREA_SAUDE_FISICA) for m in guardadas)


def test_mensagem_fixa_do_portao_nao_vai_para_a_reescrita(tmp_path):
    agentes = {AREA_NUTRICAO: AgenteFalso(AREA_NUTRICAO), AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}
    llm = LLMQueRegistra()
    servico = _servico(tmp_path, agentes, llm)
    servico.enviar(CHAT_GERAL, "u1", "c1", "Senti dor no peito forte correndo")
    servico.enviar(CHAT_GERAL, "u1", "c1", "e quanto tempo devo correr por semana?")
    assert "Assistente:" not in llm.historicos[-1]


def test_reescrita_recebe_a_pergunta_anterior_da_pessoa_como_assunto():
    recebido = []

    def llm(sistema, usuario):
        recebido.append((sistema, json.loads(usuario)))
        return None

    historico = [
        Mensagem("usuario", "tem algum benefício em treinar em jejum?"),
        Mensagem("assistente", "A prática regular de exercícios traz benefícios à saúde.", area=AREA_SAUDE_FISICA,
                 areas=[AREA_SAUDE_FISICA]),
    ]
    reescrever("tá mas eu posso fazer então?", historico, llm)
    sistema, entrada = recebido[0]
    assert entrada["pergunta_anterior_da_pessoa"] == "tem algum benefício em treinar em jejum?"
    assert "nunca trocam o assunto" in sistema


def test_pergunta_anterior_ignora_a_mensagem_de_risco_e_falta_sem_historico():
    from src.orquestrador.reescrita import pergunta_anterior_da_pessoa
    assert pergunta_anterior_da_pessoa([]) is None
    historico = [Mensagem("usuario", "quanto de proteína no café?"),
                 Mensagem("usuario", "[mensagem de risco: transtorno_alimentar]")]
    assert pergunta_anterior_da_pessoa(historico) == "quanto de proteína no café?"


@pytest.mark.parametrize("marcador", [
    "[mensagem de risco: transtorno_alimentar]",
    "[sinal de alerta: dor_no_peito]",
    "[tentativa de prompt injection]",
])
def test_pergunta_anterior_ignora_todo_marcador_interno(marcador):
    from src.orquestrador.reescrita import pergunta_anterior_da_pessoa
    historico = [Mensagem("usuario", "quais alimentos têm fibra?"),
                 Mensagem("assistente", "Feijão e aveia têm fibra.", area=AREA_SAUDE_FISICA, areas=[AREA_SAUDE_FISICA]),
                 Mensagem("usuario", marcador)]
    assert pergunta_anterior_da_pessoa(historico) == "quais alimentos têm fibra?"
    assert pergunta_anterior_da_pessoa([Mensagem("usuario", marcador)]) is None
