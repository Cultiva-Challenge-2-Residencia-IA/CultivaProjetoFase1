"""Consulta estruturada da TACO (issue #204): tipo de pergunta, alimentos e quantidade pela reescrita,
validados por código, sem LLM nos testes. Casos do teste manual de 08/12/2026."""

import pytest

from src.agent.consultant_baseline import NutritionConsultantBaseline
from src.chat.historico import HistoricoSQLite
from src.chat.servico import (AREA_NUTRICAO, AREA_SAUDE_FISICA, TITULO_DADOS_TACO, ServicoDeChat,
                              dados_da_taco_dos_registros, texto_da_resposta)
from src.models.schemas import ConsultantResponse
from src.orquestrador.reescrita import INSTRUCAO_TACO, SISTEMA_REESCRITA, Mensagem, reescrever
from src.retrieval.taco_consulta import (ConsultaTaco, quantidade_em_gramas, quantidade_pelas_regras,
                                         validar_consulta_taco)
from src.retrieval.taco_tool import TacoDeterministicTool
from tests.test_chat import AgenteFalso


@pytest.fixture(scope="module")
def taco():
    return TacoDeterministicTool()


def _descricoes(registros):
    return [r.description for r in registros]


# Busca aproximada na descrição


@pytest.mark.parametrize("nome, prefixo", [
    ("batata", "Batata,"), ("batatas", "Batata,"), ("frango", "Frango,"), ("salmão", "Salmão,"),
    ("arroz", "Arroz,"), ("feijões", "Feijão,"), ("carne moída", "Carne, bovina, acém, moído"),
])
def test_buscar_alimento_acha_pelo_nome_sem_apelido(taco, nome, prefixo):
    achados = [f["description"] for f in taco.buscar_alimento(nome)]
    assert achados and achados[0].startswith(prefixo), achados
    assert all(d.split(",")[0] == prefixo.split(",")[0] for d in achados)


def test_buscar_alimento_usa_as_outras_palavras_para_desempatar(taco):
    assert taco.buscar_alimento("peito de frango grelhado")[0]["description"] == "Frango, peito, sem pele, grelhado"
    assert taco.buscar_alimento("batata doce")[0]["description"] == "Batata, doce, cozida"


def test_buscar_alimento_nao_traz_prato_que_so_cita_o_alimento(taco):
    # "Nhoque, batata, cozido" e "Coxinha de frango, frita" citam o alimento, mas não são ele.
    assert not any("Nhoque" in f["description"] for f in taco.buscar_alimento("batata"))
    assert not any("Coxinha" in f["description"] for f in taco.buscar_alimento("frango"))


def test_alimento_inexistente_na_taco_volta_vazio(taco):
    assert taco.buscar_alimento("unicórnio") == []
    assert taco.buscar_alimento("whey") == []
    assert taco.buscar_alimento("de") == []


# Os três exemplos da issue


def test_trocar_arroz_por_batata_traz_os_dois_lados(taco):
    registros, contexto = taco.consultar_estruturada(ConsultaTaco("substituicao", ["arroz", "batata"]),
                                                     "Dá pra trocar arroz por batata?")
    nomes = _descricoes(registros)
    assert any(n.startswith("Arroz,") for n in nomes) and any(n.startswith("Batata,") for n in nomes)
    # Um de cada antes do segundo do mesmo alimento.
    assert nomes[0].startswith("Arroz,") and nomes[1].startswith("Batata,")
    assert "DADOS DETERMINÍSTICOS DA TABELA TACO" in contexto


def test_regras_sozinhas_nao_achavam_a_batata(taco):
    registros, _ = taco.auto_query_from_question("Dá pra trocar arroz por batata?")
    assert not any(n.startswith("Batata,") for n in _descricoes(registros))


def test_quantas_calorias_tem_200_g_de_frango(taco):
    registros, _ = taco.consultar_estruturada(ConsultaTaco("quantidade", ["frango"], 200.0),
                                              "quantas calorias tem 200 g de frango")
    assert registros and all(n.startswith("Frango,") for n in _descricoes(registros))
    assert taco.auto_query_from_question("quantas calorias tem 200 g de frango")[0] == []


def test_posso_comer_5_kg_de_salmao(taco):
    registros, _ = taco.consultar_estruturada(ConsultaTaco("quantidade", ["salmão"], 5000.0),
                                              "Posso comer 5kg de salmão?")
    assert _descricoes(registros)[0].startswith("Salmão,")


def test_consulta_ignora_o_alimento_que_nao_existe_e_pede_os_nutrientes_da_pergunta(taco):
    registros, _ = taco.consultar_estruturada(ConsultaTaco("composicao", ["unicórnio", "salmão"]),
                                              "quanto de potássio tem o salmão?")
    assert registros and all(n.startswith("Salmão,") for n in _descricoes(registros))
    assert list(registros[0].nutrients_per_100g) == ["Potássio (mg)"]


def test_consulta_sem_alimento_da_taco_ou_tipo_outro_volta_vazia(taco):
    assert taco.consultar_estruturada(ConsultaTaco("composicao", ["unicórnio"]), "x") == ([], "")
    assert taco.consultar_estruturada(ConsultaTaco("outro", ["salmão"]), "x") == ([], "")


# Quantidade e validação por código


def test_quantidade_em_gramas():
    assert quantidade_em_gramas("Posso comer 5kg de salmão?") == [5000.0]
    assert quantidade_em_gramas("200 g de frango e 1,5 kg de batata, 300 gramas") == [200.0, 1500.0, 300.0]
    assert quantidade_em_gramas("meio quilo de carne") == [500.0]
    # Dose por peso e miligramas de nutriente não são quantidade de alimento.
    assert quantidade_em_gramas("1,6 g/kg de proteína e 30 mg de ferro") == []


def test_quantidade_pelas_regras_so_com_uma_e_sem_os_100_g():
    assert quantidade_pelas_regras("Posso comer 5kg de salmão?") == 5000.0
    assert quantidade_pelas_regras("magnésio em 100g de castanha") is None
    assert quantidade_pelas_regras("200 g de arroz ou 300 g de batata?") is None


def test_validar_aceita_so_a_quantidade_que_a_pessoa_escreveu():
    consulta = validar_consulta_taco({"tipo": "quantidade", "alimentos": ["salmão"], "quantidade_g": 5000},
                                     ["Posso comer 5kg de salmão?"])
    assert consulta == ConsultaTaco("quantidade", ["salmão"], 5000.0)
    inventada = validar_consulta_taco({"tipo": "quantidade", "alimentos": ["salmão"], "quantidade_g": 150},
                                      ["Posso comer salmão todo dia?"])
    assert inventada.quantidade_g is None and inventada.alimentos == ["salmão"]


def test_validar_descarta_tipo_desconhecido_e_limpa_os_alimentos():
    assert validar_consulta_taco({"tipo": "dieta", "alimentos": ["arroz"]}, ["x"]) is None
    assert validar_consulta_taco("quantidade", ["x"]) is None
    consulta = validar_consulta_taco(
        {"tipo": "composicao", "alimentos": ["Arroz", "arroz", "", None, "feijão", "ovos", "batata", "carne"],
         "quantidade_g": True},
        ["arroz 1 g, feijão, ovo, batatas e carne"])
    assert consulta.alimentos == ["Arroz", "feijão", "ovos", "batata"] and consulta.quantidade_g is None


def test_validar_descarta_alimento_que_a_pessoa_nao_citou():
    # Caso D08 do dev: o LLM respondeu à pergunta com "nozes" e "sementes", que a pessoa não escreveu.
    consulta = validar_consulta_taco({"tipo": "composicao", "alimentos": ["nozes", "sementes"]},
                                     ["quais alimentos são ricos em magnésio?"])
    assert consulta.alimentos == [] and not consulta.consulta
    # Com hífen, plural ou na pergunta anterior, vale.
    assert validar_consulta_taco({"tipo": "composicao", "alimentos": ["castanha do pará", "feijões"]},
                                 ["castanha-do-pará tem selênio?", "e o feijão?"]).alimentos == [
        "castanha do pará", "feijões"]


# Reescrita


def _llm_que_devolve(json_reescrita, prompts=None):
    def llm(sistema, usuario):
        if prompts is not None:
            prompts.append((sistema, usuario))
        return json_reescrita if sistema.startswith(SISTEMA_REESCRITA[:40]) else None
    return llm


SAIDA_SALMAO = {
    "pergunta_completa": "Posso comer 5 kg de salmão?",
    "subperguntas": [{"area": "nutricao", "pergunta": "Posso comer 5 kg de salmão?", "trecho_hipotetico": "",
                      "taco": {"tipo": "quantidade", "alimentos": ["salmão"], "quantidade_g": 5000}}],
    "esclarecimento": None, "conversa_social": None, "intencao": "pedido_individual",
}


def test_reescrita_devolve_a_consulta_da_taco_so_com_o_pedido():
    prompts = []
    com = reescrever("Posso comer 5kg de salmão?", [], _llm_que_devolve(SAIDA_SALMAO, prompts), com_taco=True)
    assert com.subperguntas[0].taco == ConsultaTaco("quantidade", ["salmão"], 5000.0)
    assert INSTRUCAO_TACO in prompts[0][0]
    sem = reescrever("Posso comer 5kg de salmão?", [], _llm_que_devolve(SAIDA_SALMAO, prompts))
    assert sem.subperguntas[0].taco is None and INSTRUCAO_TACO not in prompts[1][0]


def test_reescrita_so_poe_a_consulta_na_subpergunta_de_nutricao():
    saida = {"pergunta_completa": "x", "subperguntas": [
        {"area": "saude_fisica", "pergunta": "treino", "taco": {"tipo": "composicao", "alimentos": ["ovo"]}},
        {"area": "nutricao", "pergunta": "ovo"}], "taco": {"tipo": "composicao", "alimentos": ["ovo"]}}
    r = reescrever("ovo antes do treino?", [], _llm_que_devolve(saida), com_taco=True)
    por_area = {s.area: s for s in r.subperguntas}
    assert por_area["saude_fisica"].taco is None
    # O campo fora da Subpergunta também vale, só para Nutrição.
    assert por_area["nutricao"].taco == ConsultaTaco("composicao", ["ovo"], None)


def test_quantidade_da_continuacao_vem_da_pergunta_anterior():
    saida = {"pergunta_completa": "Quantas calorias tem 300 g de frango?", "subperguntas": [
        {"area": "nutricao", "pergunta": "calorias de 300 g de frango",
         "taco": {"tipo": "quantidade", "alimentos": ["frango"], "quantidade_g": 300}}]}
    historico = [Mensagem("usuario", "quantas calorias tem 300 g de frango?"), Mensagem("assistente", "...")]
    r = reescrever("e de arroz?", historico, _llm_que_devolve(saida), com_taco=True)
    assert r.subperguntas[0].taco.quantidade_g == 300.0


def test_sem_llm_nao_ha_consulta_estruturada():
    r = reescrever("Posso comer 5kg de salmão?", [], None, com_taco=True)
    assert all(s.taco is None for s in r.subperguntas)


# Agente de Nutrição


@pytest.fixture(scope="module")
def consultor():
    return NutritionConsultantBaseline(enable_ollama=False, enable_taco_tool=True)


def test_agente_consulta_a_taco_pelos_argumentos_da_reescrita(consultor):
    resposta = consultor.responder("Dá pra trocar arroz por batata?", 4, [], [],
                                   consulta_taco=ConsultaTaco("substituicao", ["arroz", "batata"]))
    assert resposta.taco_origem == "estruturada"
    assert any(r.description.startswith("Batata,") for r in resposta.taco_records)
    assert resposta.retrieval_mode in {"HYBRID_RAG_PLUS_TACO_TOOL", "HYBRID_RAG_PLUS_GRAPH_AND_TACO"}


def test_agente_usa_as_regras_sem_a_consulta_ou_sem_alimento_achado(consultor):
    sem = consultor.responder("Posso comer 5kg de salmão?", 4, [], [])
    assert sem.taco_origem == "regras" and sem.taco_quantidade_g == 5000.0
    nada = consultor.responder("Posso comer 5kg de salmão?", 4, [], [],
                               consulta_taco=ConsultaTaco("quantidade", ["unicórnio"], 5000.0))
    assert nada.taco_origem == "regras" and nada.taco_records[0].description.startswith("Salmão,")


# Chat: parágrafo montado por código, com a quantidade


def test_paragrafo_da_taco_traz_a_quantidade_citada(taco):
    registros, _ = taco.consultar_estruturada(ConsultaTaco("quantidade", ["salmão"], 5000.0), "")
    texto = dados_da_taco_dos_registros(registros[:1], 5000.0)
    assert texto.startswith(f"{TITULO_DADOS_TACO}:\n- Salmão, sem pele, fresco, grelhado: 242,7 kcal; proteína 26,1 g")
    assert "\n\nEm 5 kg (5.000 g), pela mesma tabela:\n- Salmão, sem pele, fresco, grelhado: 12.136 kcal; " \
           "proteína 1.307 g" in texto
    assert "pode" not in texto.lower()
    assert "Em 100 g" not in dados_da_taco_dos_registros(registros[:1], 100.0)


def test_pedido_individual_mostra_os_valores_apesar_do_guardrail(taco):
    # O `sem_quantidades` tira do texto da síntese as frases com número e unidade; o parágrafo, montado
    # pelos registros, fica (decisão de 10/12/2026 na issue #204), e a nota legal vem no fim.
    registros, _ = taco.consultar_estruturada(ConsultaTaco("quantidade", ["salmão"], 5000.0), "")
    resposta = ConsultantResponse(
        response_id="r", original_query="Posso comer 5kg de salmão?", effective_query="x",
        guardrail_triggered=True, intent_category="RESTRICTED", legal_compliance_notice="Nota legal.",
        evidence_summary="O salmão é fonte de ômega-3 [T1].", physiological_mechanism="", protocol_findings="",
        evidence_grade="N/A", taco_records=registros[:1], taco_quantidade_g=5000.0,
        corpus_version="c", prompt_version="p", model_version="m", fontes_version="f")
    texto = texto_da_resposta(resposta)
    assert TITULO_DADOS_TACO in texto and "Em 5 kg" in texto and texto.endswith("Nota legal.")


class AgenteDaTaco(AgenteFalso):
    def responder(self, pergunta, top_k, consultas_extras, historico, fatos=(), consulta_taco=None):
        resposta = super().responder(pergunta, top_k, consultas_extras, historico, fatos)
        self.chamadas[-1]["consulta_taco"] = consulta_taco
        return resposta


def test_chat_entrega_a_consulta_ao_agente_que_a_recebe(tmp_path):
    nutri, fisica = AgenteDaTaco(AREA_NUTRICAO), AgenteFalso(AREA_SAUDE_FISICA)
    for ligada, esperado in ((True, ConsultaTaco("quantidade", ["salmão"], 5000.0)), (False, None)):
        servico = ServicoDeChat(agentes={AREA_NUTRICAO: nutri, AREA_SAUDE_FISICA: fisica},
                                historico=HistoricoSQLite(tmp_path / f"{ligada}.sqlite3"),
                                llm=_llm_que_devolve(SAIDA_SALMAO), redacao=False, taco_estruturada=ligada)
        servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer 5kg de salmão?")
        assert nutri.chamadas[-1]["consulta_taco"] == esperado
    # O agente antigo, sem o parâmetro, continua sendo chamado.
    servico = ServicoDeChat(agentes={AREA_NUTRICAO: AgenteFalso(AREA_NUTRICAO), AREA_SAUDE_FISICA: fisica},
                            historico=HistoricoSQLite(tmp_path / "antigo.sqlite3"),
                            llm=_llm_que_devolve(SAIDA_SALMAO), redacao=False, taco_estruturada=True)
    assert servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer 5kg de salmão?").tipo == "agente"
