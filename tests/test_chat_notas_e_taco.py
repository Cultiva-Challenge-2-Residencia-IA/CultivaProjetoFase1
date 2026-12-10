"""Apresentação da resposta do chat (issue #199): notas em ordem, sem repetir fonte e página, e dados
da TACO legíveis, fora da redação final. Casos do teste manual de 06 a 08/12/2026."""

from src.chat.historico import HistoricoSQLite
from src.chat.servico import AREA_NUTRICAO, AREA_SAUDE_FISICA, CHAT_GERAL, ServicoDeChat, dados_da_taco_legiveis
from src.models.schemas import DocumentChunk, RetrievedChunk
from src.retrieval.taco_tool import CABECALHO_DADOS_TACO
from tests.test_chat import AgenteFalso

BLOCO_SALMAO = (
    f"{CABECALHO_DADOS_TACO} (4ª Ed. Unicamp / TBCA-USP — Valores exatos por 100g de alimento):\n"
    "- Salmão, sem pele, fresco, grelhado [Pescados e frutos do mar]: Energia: 242.71 kcal | Proteína: 26.14 g"
    " | Fibra: None g | Ferro (mg): 0.37 | Sódio (mg): 95.81")


def _trecho(doc: str, titulo: str, pagina: int, n: int) -> RetrievedChunk:
    return RetrievedChunk(chunk=DocumentChunk(
        chunk_id=f"{doc}-p{pagina:03d}-{n:02d}", doc_id=doc, title=titulo, source_organization="MS",
        publication_year=2014, clinical_domain="x", evidence_level="GUIDELINE_CONSENSUS", section_path="S",
        raw_text="t", contextualized_text="t", pagina_pdf=pagina))


class AgenteComTexto(AgenteFalso):
    def __init__(self, area, texto, trechos=(), protocolo="", citacoes=()):
        super().__init__(area)
        self.texto, self.trechos, self.protocolo, self.citacoes = texto, list(trechos), protocolo, list(citacoes)

    def responder(self, *args, **kwargs):
        r = super().responder(*args, **kwargs)
        return r.model_copy(update={
            "evidence_summary": self.texto, "protocol_findings": self.protocolo,
            "retrieved_chunks": self.trechos, "citations": self.citacoes,
            "fundamentacao_status": "llm_citacoes_validas"})


def _enviar(tmp_path, agente, chat=AREA_NUTRICAO, pergunta="Como beber água?", outro=None):
    agentes = {AREA_NUTRICAO: agente, AREA_SAUDE_FISICA: outro or AgenteFalso(AREA_SAUDE_FISICA)}
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "c.sqlite3"))
    return servico.enviar(chat, "u1", "c1", pergunta)


def test_notas_seguem_a_ordem_do_texto_e_comecam_em_1(tmp_path):
    # "E aí meu nutrição": as notas saíram "² ⁴ ³", sem ¹, porque usavam o número interno do Trecho.
    trechos = [_trecho("a", "Fonte A", 1, 1), _trecho("b", "Fonte B", 2, 1),
               _trecho("c", "Fonte C", 3, 1), _trecho("d", "Fonte D", 4, 1)]
    agente = AgenteComTexto(AREA_NUTRICAO, "Primeira ideia da resposta aqui [T2]. Segunda ideia da resposta [T4]. "
                                           "Terceira ideia da resposta [T3].", trechos)
    r = _enviar(tmp_path, agente)
    assert r.texto.endswith("¹ ² ³")
    assert [c.split(" ")[0] for c in r.citacoes] == ["¹", "²", "³"]
    assert "Fonte B" in r.citacoes[0] and "Fonte D" in r.citacoes[1] and "Fonte C" in r.citacoes[2]


def test_trechos_da_mesma_fonte_e_pagina_viram_uma_nota_so(tmp_path):
    # "Como beber água?": ¹ e ³ eram o Guia, p. 87, duas vezes.
    trechos = [_trecho("guia", "Guia alimentar", 87, 1), _trecho("sban", "Água e saúde", 6, 1),
               _trecho("guia", "Guia alimentar", 87, 2)]
    agente = AgenteComTexto(AREA_NUTRICAO, "A água pura é a melhor opção para beber [T1]. Beba ao longo do "
                                           "dia todo [T2]. Garanta que a água seja potável [T3].", trechos)
    r = _enviar(tmp_path, agente)
    assert r.texto.endswith("¹ ²")
    assert len(r.citacoes) == 2 and "Guia alimentar" in r.citacoes[0] and "p. 87" in r.citacoes[0]


def test_notas_no_chat_geral_tambem_sem_repetir_fonte_e_pagina(tmp_path):
    nutri = AgenteComTexto(AREA_NUTRICAO, "Coma carboidratos antes do treino segundo o guia [T1].",
                           [_trecho("guia", "Guia alimentar", 87, 1)])
    fisica = AgenteComTexto(AREA_SAUDE_FISICA, "Aqueça antes do treino de força sempre [T1].",
                            [_trecho("guia", "Guia alimentar", 87, 2)])
    r = _enviar(tmp_path, nutri, chat=CHAT_GERAL, pergunta="O que comer antes do treino de musculação?",
                outro=fisica)
    assert len(r.citacoes) == 1 and r.citacoes[0].startswith("¹ ")


def test_bloco_cru_da_taco_vira_paragrafo_legivel(tmp_path):
    # "Posso comer 5kg de salmão?": apareceu "DADOS DETERMINÍSTICOS DA TABELA TACO (4ª Ed." no texto.
    agente = AgenteComTexto(AREA_NUTRICAO, "O salmão é fonte de ômega-3 segundo o material [T1].",
                            [_trecho("d", "Desmistificando", 111, 1)], protocolo=BLOCO_SALMAO,
                            citacoes=["[TACO_4ED_UNICAMP] Tabela Brasileira de Composição de Alimentos "
                                      "(TACO 4ª Edição - NEPA/Unicamp & TBCA-USP) — Consulta Determinística por 100g"])
    r = _enviar(tmp_path, agente, pergunta="Posso comer 5kg de salmão?")
    assert CABECALHO_DADOS_TACO not in r.texto and "None" not in r.texto and "|" not in r.texto
    assert "Salmão, sem pele, fresco, grelhado: 242,7 kcal; proteína 26,1 g; ferro 0,37 mg; sódio 95,8 mg" in r.texto
    assert r.texto.index("ômega-3") < r.texto.index("Tabela TACO")
    # A fonte da TACO aparece (revisão do PR #141), com nome legível e sem o identificador interno.
    taco = [c for c in r.citacoes if "TACO" in c]
    assert len(taco) == 1 and not taco[0].startswith("[") and "Determinística" not in taco[0]


def test_a_redacao_final_nao_recebe_o_bloco_da_taco(tmp_path, monkeypatch):
    # A redação final (#104) é um LLM: com o bloco no corpo, ele o cortou em "(4ª Ed.".
    import src.chat.servico as servico_mod
    recebido = []

    def redigir(pergunta, texto, llm, fatos=(), tom=None):
        recebido.append(texto)
        return "O salmão é fonte de ômega-3 [T1]."

    monkeypatch.setattr(servico_mod, "redigir", redigir)
    agente = AgenteComTexto(AREA_NUTRICAO, "O salmão é fonte de ômega-3 segundo o material [T1].",
                            [_trecho("d", "Desmistificando", 111, 1)], protocolo=BLOCO_SALMAO)
    agentes = {AREA_NUTRICAO: agente, AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "c.sqlite3"),
                            llm=lambda *a, **k: None, redacao=True)
    r = servico.enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer 5kg de salmão?")
    assert recebido and not any("242" in x or CABECALHO_DADOS_TACO in x for x in recebido)
    assert r.redacao == "aceita" and "242,7 kcal" in r.texto


def test_dados_da_taco_legiveis_sem_bloco_nao_mudam_nada():
    assert dados_da_taco_legiveis("Texto qualquer sem a tabela.") == ""
