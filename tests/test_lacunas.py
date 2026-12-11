"""Registro de lacunas do corpus (issue #106): o "não sei" vira registro mascarado, apagável pelo Usuário."""

from typing import List, Optional

import pytest

from src.chat.historico import HistoricoSQLite
from src.chat.lacunas import LacunasSQLite, exportar_markdown, main, tipo_de_lacuna
from src.chat.servico import CHAT_GERAL, ServicoDeChat
from src.models.schemas import ConsultantResponse
from src.orquestrador.reescrita import Mensagem
from src.orquestrador.roteamento import AREA_NUTRICAO, AREA_SAUDE_FISICA


def _resposta(pergunta: str, abstencao: bool = False, status: Optional[str] = None, **extras) -> ConsultantResponse:
    return ConsultantResponse(
        response_id="r", original_query=pergunta, effective_query=pergunta, guardrail_triggered=False,
        intent_category="SAFE_EVIDENCE_QUERY", evidence_summary="Resposta.", physiological_mechanism="",
        protocol_findings="", evidence_grade="N/A", corpus_version="c", prompt_version="p", model_version="m",
        fontes_version="f", abstencao=abstencao, fundamentacao_status=status, **extras)


class AgenteSemBase:
    """Agente de área que sempre dá o "não sei" do tipo pedido."""

    def __init__(self, status: Optional[str] = None, abstencao: bool = True):
        self.status, self.abstencao = status, abstencao
        self.chamadas: List[str] = []

    def responder(self, pergunta: str, top_k: int, consultas_extras: List[str],
                  historico: List[Mensagem], fatos=()) -> ConsultantResponse:
        self.chamadas.append(pergunta)
        return _resposta(pergunta, self.abstencao, self.status, similaridade_maxima=0.81)


def _servico(tmp_path, agentes, **kwargs) -> ServicoDeChat:
    return ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "conversas.sqlite3"), **kwargs)


@pytest.mark.parametrize("resposta, esperado", [
    (_resposta("p", abstencao=True), "nao_sei"),
    (_resposta("p", abstencao=True, status="lacuna_de_relevancia"), "lacuna_de_relevancia"),
    (_resposta("p", abstencao=True, status="llm_sem_base"), "llm_sem_base"),
    (_resposta("p", status="llm_citacoes_validas"), None),
    (_resposta("p", abstencao=True, risk_triggered=True), None),
    (_resposta("p", abstencao=True, prompt_injection_detected=True), None),
])
def test_tipo_de_lacuna(resposta, esperado):
    assert tipo_de_lacuna(resposta) == esperado


def test_nao_sei_do_agente_vira_lacuna_com_dados_pessoais_mascarados(tmp_path):
    agentes = {AREA_NUTRICAO: AgenteSemBase(), AREA_SAUDE_FISICA: AgenteSemBase("lacuna_de_relevancia")}
    servico = _servico(tmp_path, agentes)
    servico.enviar(AREA_SAUDE_FISICA, "u1", "c1",
                   "Meu e-mail é fulano@exemplo.com; qual treino de força para pernas é indicado?")
    lacunas = servico.lacunas.listar()
    assert len(lacunas) == 1
    lacuna = lacunas[0]
    assert lacuna["area"] == AREA_SAUDE_FISICA and lacuna["tipo"] == "lacuna_de_relevancia"
    assert "fulano@exemplo.com" not in lacuna["pergunta"] and "treino de força" in lacuna["pergunta"]
    assert lacuna["similaridade_maxima"] == pytest.approx(0.81)
    assert "u1" not in str(lacunas)


def test_resposta_com_base_e_portao_de_risco_nao_viram_lacuna(tmp_path):
    agentes = {AREA_NUTRICAO: AgenteSemBase(abstencao=False), AREA_SAUDE_FISICA: AgenteSemBase(abstencao=False)}
    servico = _servico(tmp_path, agentes)
    servico.enviar(CHAT_GERAL, "u1", "c1", "Quais alimentos têm fibra?")
    servico.enviar(CHAT_GERAL, "u1", "c1", "Vomito depois de comer para não engordar.")
    assert servico.lacunas.listar() == []


def test_apagar_conversa_e_usuario_apagam_as_lacunas(tmp_path):
    agentes = {AREA_NUTRICAO: AgenteSemBase(), AREA_SAUDE_FISICA: AgenteSemBase()}
    servico = _servico(tmp_path, agentes)
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "Kombucha faz bem?")
    servico.enviar(AREA_NUTRICAO, "u1", "c2", "Colágeno funciona?")
    servico.enviar(AREA_NUTRICAO, "u2", "c3", "Hibisco emagrece?")
    servico.apagar_conversa("u1", "c1")
    assert [item["pergunta"] for item in servico.lacunas.listar()] == ["Colágeno funciona?", "Hibisco emagrece?"]
    servico.apagar_usuario("u1")
    assert [item["pergunta"] for item in servico.lacunas.listar()] == ["Hibisco emagrece?"]


def test_registro_desligado_nao_grava(tmp_path):
    servico = _servico(tmp_path, {AREA_NUTRICAO: AgenteSemBase()}, registro_de_lacunas=False)
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "Kombucha faz bem?")
    assert servico.lacunas.listar() == []


def test_exclusao_apaga_as_lacunas_mesmo_com_o_registro_desligado_depois(tmp_path):
    """LGPD, art. 18: lacunas gravadas com o registro ligado somem na exclusão, mesmo que a chave
    CULTIVA_REGISTRO_LACUNAS tenha sido desligada depois."""
    agentes = {AREA_NUTRICAO: AgenteSemBase()}
    _servico(tmp_path, agentes).enviar(AREA_NUTRICAO, "u1", "c1", "Kombucha faz bem?")
    desligado = _servico(tmp_path, agentes, registro_de_lacunas=False)
    assert len(desligado.lacunas.listar()) == 1
    desligado.apagar_usuario("u1")
    assert desligado.lacunas.listar() == []


def test_falha_no_registro_nao_derruba_a_resposta(tmp_path):
    class LacunasQuebradas(LacunasSQLite):
        def registrar(self, *args, **kwargs):
            raise RuntimeError("disco cheio")

    servico = _servico(tmp_path, {AREA_NUTRICAO: AgenteSemBase()},
                       lacunas=LacunasQuebradas(tmp_path / "lacunas.sqlite3"))
    assert servico.enviar(AREA_NUTRICAO, "u1", "c1", "Kombucha faz bem?").texto


def test_exportacao_agrupa_por_area_e_avisa_que_e_material_interno(tmp_path, capsys):
    banco = tmp_path / "conversas.sqlite3"
    lacunas = LacunasSQLite(banco)
    lacunas.registrar("u1", "c1", "geral", AREA_NUTRICAO, "Kombucha | faz bem?", _resposta("x", abstencao=True))
    lacunas.registrar("u1", "c1", "geral", AREA_SAUDE_FISICA, "Treino de pernas?",
                      _resposta("x", abstencao=True, status="lacuna_de_relevancia"))
    lacunas.registrar("u1", "c1", "geral", "estudos", "Técnica Feynman?",
                      _resposta("x", abstencao=True, status="lacuna_de_relevancia"))
    texto = exportar_markdown(lacunas.listar())
    assert "## nutricao (1; nao_sei: 1)" in texto and "## saude_fisica (1; lacuna_de_relevancia: 1)" in texto
    assert "## estudos (1; lacuna_de_relevancia: 1)" in texto
    assert "Kombucha \\| faz bem?" in texto and "Não cole este arquivo em issues" in texto
    assert main(["exportar", "--banco", str(banco), "--area", AREA_SAUDE_FISICA]) == 0
    saida = capsys.readouterr().out
    assert "Treino de pernas?" in saida and "Kombucha" not in saida
    assert main(["exportar", "--banco", str(banco), "--area", "estudos"]) == 0
    saida_estudos = capsys.readouterr().out
    assert "Técnica Feynman?" in saida_estudos and "Kombucha" not in saida_estudos
