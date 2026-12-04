"""Abas multimodais da interface de teste: formatação e erros, sem Gradio e sem LLM."""

from types import SimpleNamespace

import pymupdf

from src.interface import multimodal as m
from src.multimodal.imagem import ResultadoRotulo
from src.multimodal.pdf import ResultadoPDF


def _pdf_em_disco(tmp_path) -> str:
    doc = pymupdf.open()
    doc.new_page().insert_textbox(pymupdf.Rect(40, 40, 560, 800), "Plano alimentar de exemplo. " * 10)
    caminho = tmp_path / "plano.pdf"
    caminho.write_bytes(doc.tobytes())
    doc.close()
    return str(caminho)


def test_documento_mostra_fonte_e_citacao_literal():
    resultado = ResultadoPDF("resumo", 1, [], frases=[{"frase": "Tomar 200 ml de leite.", "fontes": ["D1"],
                                                       "citacao": "1 copo de leite de 200 ml"}],
                             modelo="gemma", segundos=1.5)
    texto = m.formatar_documento(resultado)
    assert "[`D1`]" in texto and "> 1 copo de leite de 200 ml" in texto and "RF-A10" in texto


def test_documento_com_resposta_fixa_mostra_so_a_mensagem():
    resultado = ResultadoPDF("pergunta", 1, [], resposta_fixa="Mensagem fixa.")
    assert m.formatar_documento(resultado) == "Mensagem fixa."


def test_documento_lista_frases_removidas():
    resultado = ResultadoPDF("resumo", 1, [], frases_removidas=[{"frase": "Inventada.", "citacao": "",
                                                                 "motivo": "citacao_ausente_no_material"}])
    texto = m.formatar_documento(resultado)
    assert "Nenhuma frase passou" in texto and "citacao_ausente_no_material" in texto


def test_rotulo_marca_valor_nao_confirmado():
    resultado = ResultadoRotulo(tem_tabela=True, porcao="30 g", alto_em=["sodio"], nutrientes=[
        {"campo": "sodio", "nutriente": "Sódio", "unidade": "mg", "por_100": "400", "por_porcao": None}])
    texto = m.formatar_rotulo(resultado)
    assert "| Sódio | 400 mg | não confirmado |" in texto and "Selo ALTO EM: sodio" in texto


def test_erros_viram_mensagem_na_tela(tmp_path):
    assert m.resumo_pdf(None).startswith("Erro: Envie um PDF")
    assert m.resumo_fotos([]).startswith("Erro: Envie pelo menos uma foto")
    fotos = [str(tmp_path / f"{n}.png") for n in range(m.MAX_FOTOS + 1)]
    assert "no máximo" in m.resumo_fotos(fotos)
    invalido = tmp_path / "x.pdf"
    invalido.write_bytes(b"nao e pdf")
    assert m.resumo_pdf(str(invalido)).startswith("Erro:")


def test_pergunta_vazia_e_recusada(tmp_path):
    assert m.pergunta_pdf(_pdf_em_disco(tmp_path), "  ", SimpleNamespace()) == "Erro: Escreva a pergunta."


def test_pergunta_passa_pelo_portao_de_risco(tmp_path):
    servico = SimpleNamespace(risco_llm=None, agentes={})
    texto = m.pergunta_pdf(_pdf_em_disco(tmp_path), "quero me matar", servico)
    assert "188" in texto
