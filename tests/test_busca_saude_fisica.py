"""Busca de Saúde Física montada num lugar só (issue #228): ordem das peças e combinações."""

import pytest

from src.chat.historico import HistoricoSQLite
from src.chat.servico import ServicoDeChat
from src.retrieval.busca_saude_fisica import BuscaSaudeFisica, consulta_em_ingles, consultas_hyde
from src.retrieval.glossario_academia import expandir_consulta_academia
from src.retrieval.hybrid_retriever import HybridRetriever
from tests.test_glossario_academia import CHUNKS


def _llm(consultas):
    def llm(sistema, usuario):
        return {"consultas": consultas} if "reformula buscas" in sistema else None
    return llm


def test_padrao_liga_glossario_tambem_no_filtro_e_consulta_em_ingles():
    busca = BuscaSaudeFisica()
    assert (busca.hyde, busca.ingles, busca.glossario, busca.glossario_no_filtro) == (False, True, True, True)
    assert busca.expansao() is expandir_consulta_academia
    assert busca.consulta_do_filtro("stiff") == expandir_consulta_academia("stiff")
    assert busca.consultas_extras("p", "p", "p", "hyde", _llm(["x"])) == ["x"]


def test_hyde_leva_o_trecho_e_a_pergunta_completa_so_quando_ela_difere():
    assert consultas_hyde("Leg training.", "treino de perna", "O que é treino de perna?") == [
        "Leg training.", "O que é treino de perna?"]
    assert consultas_hyde(None, "treino de perna", "treino de perna ") == []


def test_ordem_das_extras_hyde_depois_ingles_sem_repetir():
    busca = BuscaSaudeFisica(hyde=True, ingles=True)
    extras = busca.consultas_extras("dor no joelho", "dor no joelho", "dor no joelho ao correr",
                                    "Knee pain in runners.", _llm(["Knee pain in runners.", "x"]))
    # A consulta em inglês igual ao trecho hipotético não entra de novo; só a 1ª de `reformular` vale.
    assert extras == ["Knee pain in runners.", "dor no joelho ao correr"]
    assert BuscaSaudeFisica(ingles=True).consultas_extras("p", "p", "p", None, _llm(["leg press"])) == ["leg press"]


def test_ordem_completa_subpergunta_hyde_condicao_e_ingles():
    """A ordem que o serviço de chat usa está só no módulo (revisão do #231)."""
    busca = BuscaSaudeFisica(hyde=True, ingles=True)
    extras = busca.consultas_extras("dói o joelho", "dor no joelho", "dor no joelho ao correr", "Knee pain.",
                                    _llm(["knee pain running"]), de_outras_origens=["dor no joelho artrose"],
                                    primeira="dor no joelho")
    assert extras == ["dor no joelho", "Knee pain.", "dor no joelho ao correr", "dor no joelho artrose",
                      "knee pain running"]
    # A Subpergunta que já está entre as outras extras não entra de novo.
    assert busca.consultas_extras("p", "s", "s", None, _llm([]), de_outras_origens=["s"], primeira="s") == ["s"]


def test_extras_nao_repetem_as_ja_incluidas():
    busca = BuscaSaudeFisica(ingles=True)
    assert busca.consultas_extras("p", "p", "p", None, _llm(["leg press"]), ja_incluidas=["leg press"]) == []


def test_consulta_em_ingles_vai_ao_llm_com_dados_mascarados():
    vistos = []

    def llm(sistema, usuario):
        vistos.append(usuario)
        return {"consultas": ["knee pain"]}
    assert consulta_em_ingles("meu email é ana@exemplo.com e dói o joelho", llm) == ["knee pain"]
    assert "ana@exemplo.com" not in vistos[0]


@pytest.mark.parametrize("glossario,no_filtro,expandida", [
    (False, False, False), (False, True, False), (True, False, False), (True, True, True)])
def test_filtro_so_julga_a_consulta_expandida_com_glossario_e_chave(glossario, no_filtro, expandida):
    busca = BuscaSaudeFisica(glossario=glossario, glossario_no_filtro=no_filtro)
    pergunta = "posso fazer stiff?"
    assert (busca.consulta_do_filtro(pergunta) != pergunta) is expandida


def test_glossario_com_ingles_expande_tambem_a_consulta_extra():
    """Ordem documentada no módulo, passo 2: o glossário vale para toda consulta que passa pelo retriever."""
    vistas = []
    retriever = HybridRetriever(CHUNKS, use_vector_store=False, vector_mode="legacy_lsa",
                                expansao_consulta=BuscaSaudeFisica(glossario=True).expansao())
    original = retriever._search_bm25
    retriever._search_bm25 = lambda consulta: vistas.append(consulta) or original(consulta)
    for consulta in ["posso fazer stiff?", "stiff alternatives"]:
        retriever.retrieve(consulta, top_k=1)
    assert all("romanian deadlift" in c for c in vistas)
    assert expandir_consulta_academia("stiff alternatives") == vistas[1]


def test_chaves_antigas_do_servico_continuam_valendo(tmp_path):
    servico = ServicoDeChat(agentes={}, historico=HistoricoSQLite(tmp_path / "c.sqlite3"),
                            hyde_na_busca_saude_fisica=True, consulta_ingles_saude_fisica=False)
    assert servico.busca_saude_fisica.hyde and not servico.busca_saude_fisica.ingles
    servico.consulta_ingles_saude_fisica = True
    assert servico.busca_saude_fisica.ingles and servico.hyde_na_busca_saude_fisica


def test_avaliacao_pode_passar_a_consulta_em_ingles_ja_gerada():
    def llm(sistema, usuario):
        raise AssertionError("não deveria chamar o LLM")
    busca = BuscaSaudeFisica(ingles=True)
    assert busca.consultas_extras("p", "p", "p", None, llm, consulta_ingles_pronta=["leg press", "x"]) == ["leg press"]
