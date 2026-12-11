"""Abas multimodais da interface de teste (issues #95, #96 e #155): PDF, rótulo, foto de documento e áudio.

Chama as funções de `src/multimodal/` em processo, como as abas de chat chamam o serviço. O arquivo
enviado é lido só em memória (RNF26). A formatação fica aqui, sem depender do Gradio, para ser testada.
"""

from pathlib import Path
from typing import Any, Callable, List, Optional, Sequence

from src.multimodal import audio as _audio
from src.multimodal.imagem import (MAX_BYTES_IMAGEM, MAX_FOTOS, ImagemInvalida, ler_rotulo, perguntar_fotos,
                                   resumir_fotos)
from src.multimodal.pdf import MAX_BYTES, PDFInvalido, perguntar_pdf, resumir_pdf
from src.orquestrador.roteamento import AREA_NUTRICAO, rotear_por_regras

ERROS = (PDFInvalido, ImagemInvalida, _audio.AudioInvalido, _audio.TranscricaoIndisponivel)
Buscar = Callable[[str], list]


def buscar_por_area(servico: Any) -> Buscar:
    """Trechos do corpus da área da pergunta (roteamento por regras); sem termo de área, Nutrição."""
    def buscar(pergunta: str) -> list:
        areas = rotear_por_regras(pergunta).areas or [AREA_NUTRICAO]
        return [t for area in areas if area in servico.agentes
                for t in servico.agentes[area].retriever.retrieve(pergunta, top_k=3)]
    return buscar


def _ler(caminho: Optional[str], limite: int, o_que: str) -> bytes:
    if not caminho:
        raise ValueError(f"Envie {o_que}.")
    arquivo = Path(caminho)
    if arquivo.stat().st_size > limite:
        raise ValueError(f"Arquivo maior que {limite // (1024 * 1024)} MB.")
    return arquivo.read_bytes()


def _fonte(rotulos: Sequence[str]) -> str:
    return ", ".join(f"`{r}`" for r in rotulos)


def formatar_documento(resultado: Any) -> str:
    """Resumo ou resposta de PDF ou foto de documento, com a fonte e a citação literal de cada frase."""
    if resultado.resposta_fixa:
        return resultado.resposta_fixa
    linhas = []
    for item in resultado.frases:
        fontes = f" [{_fonte(item['fontes'])}]" if item["fontes"] else ""
        citacao = f"\n  > {item['citacao']}" if item["citacao"] else ""
        linhas.append(f"- {item['frase']}{fontes}{citacao}")
    if not linhas:
        linhas.append("Nenhuma frase passou pela checagem de citação.")
    if resultado.paginas_escaneadas:
        linhas.append(f"\nPáginas sem texto (escaneadas): {', '.join(map(str, resultado.paginas_escaneadas))}.")
    if resultado.frases_removidas:
        removidas = "\n".join(f"- `{f['motivo']}`: {f['frase']}" for f in resultado.frases_removidas)
        linhas.append(f"\n<details><summary>{len(resultado.frases_removidas)} frase(s) removida(s) pela "
                      f"checagem</summary>\n\n{removidas}\n\n</details>")
    linhas.extend(f"\n*{aviso}*" for aviso in resultado.avisos)
    linhas.append(f"\n{resultado.paginas} página(s), modelo `{resultado.modelo}`, {resultado.segundos:.1f} s. "
                  "Nada foi salvo: a confirmação é do usuário (RF-A10).")
    return "\n".join(linhas)


def formatar_rotulo(resultado: Any) -> str:
    """Tabela do rótulo (só valores confirmados pelo OCR e pela visão) e a explicação com citação."""
    if resultado.resposta_fixa:
        return resultado.resposta_fixa
    cabecalho = f"Porção: {resultado.porcao}" if resultado.porcao else "Porção não confirmada"
    linhas = [cabecalho, "", f"| Nutriente | por {resultado.base} | por porção |", "|---|---|---|"]
    for n in resultado.nutrientes:
        valor = lambda v: f"{v} {n['unidade']}" if v is not None else "não confirmado"  # noqa: E731
        linhas.append(f"| {n['nutriente']} | {valor(n['por_100'])} | {valor(n['por_porcao'])} |")
    if resultado.alto_em:
        linhas.append(f"\nSelo ALTO EM: {', '.join(resultado.alto_em)}")
    if resultado.explicacao:
        linhas.append("\n**O que as fontes dizem**")
        for item in resultado.explicacao:
            linhas.append(f"- {item['frase']} [{_fonte(item['fontes'])}]\n  > {item['citacao']}")
    if resultado.divergencias:
        detalhe = "\n".join(f"- {d['campo']} ({d['coluna']}): OCR `{d['ocr']}`, visão `{d['visao']}`"
                            for d in resultado.divergencias)
        linhas.append(f"\n<details><summary>{len(resultado.divergencias)} divergência(s) entre OCR e visão"
                      f"</summary>\n\n{detalhe}\n\n</details>")
    linhas.extend(f"\n*{aviso}*" for aviso in resultado.avisos)
    linhas.append(f"\nmodelo `{resultado.modelo}`, {resultado.segundos:.1f} s.")
    return "\n".join(linhas)


def _seguro(funcao: Callable[[], str]) -> str:
    try:
        return funcao()
    except (ValueError, *ERROS) as erro:
        return f"Erro: {erro}"


def resumo_pdf(caminho: Optional[str]) -> str:
    return _seguro(lambda: formatar_documento(resumir_pdf(_ler(caminho, MAX_BYTES, "um PDF"))))


def pergunta_pdf(caminho: Optional[str], pergunta: str, servico: Any) -> str:
    def rodar() -> str:
        if not (pergunta or "").strip():
            raise ValueError("Escreva a pergunta.")
        dados = _ler(caminho, MAX_BYTES, "um PDF")
        return formatar_documento(perguntar_pdf(dados, pergunta, buscar=buscar_por_area(servico),
                                                risco_llm=servico.risco_llm))
    return _seguro(rodar)


def rotulo(caminho: Optional[str], servico: Any) -> str:
    return _seguro(lambda: formatar_rotulo(
        ler_rotulo(_ler(caminho, MAX_BYTES_IMAGEM, "a foto do rótulo"), buscar_por_area(servico))))


def _fotos(caminhos: Optional[List[str]]) -> List[bytes]:
    if not caminhos:
        raise ValueError("Envie pelo menos uma foto.")
    if len(caminhos) > MAX_FOTOS:
        raise ValueError(f"Envie no máximo {MAX_FOTOS} fotos.")
    return [_ler(c, MAX_BYTES_IMAGEM, "a foto") for c in caminhos]


def resumo_fotos(caminhos: Optional[List[str]]) -> str:
    return _seguro(lambda: formatar_documento(resumir_fotos(_fotos(caminhos))))


def pergunta_fotos(caminhos: Optional[List[str]], pergunta: str, servico: Any) -> str:
    def rodar() -> str:
        if not (pergunta or "").strip():
            raise ValueError("Escreva a pergunta.")
        return formatar_documento(perguntar_fotos(_fotos(caminhos), pergunta, buscar=buscar_por_area(servico),
                                                  risco_llm=servico.risco_llm))
    return _seguro(rodar)


def transcrever_audio(caminho: Optional[str], servico: Any, transcritor: Optional[_audio.Transcritor] = None):
    """(texto para a caixa editável, mensagem). Com portão, a caixa fica vazia e só vale a mensagem fixa."""
    try:
        dados = _ler(caminho, _audio.MAX_BYTES, "um áudio")
        resultado = _audio.transcrever_audio(dados, transcritor or _audio.transcritor_whisper(),
                                             getattr(servico, "risco_llm", None))
    except (ValueError, *ERROS) as erro:
        return "", f"Erro: {erro}"
    if resultado.resposta_fixa:
        return "", resultado.resposta_fixa
    return resultado.transcricao, (f"*{resultado.avisos[0]}*\n\n{resultado.duracao_segundos:.0f} s de áudio, "
                                   f"modelo `{resultado.modelo}`, {resultado.segundos:.1f} s.")


def confirmar_audio(texto: str, servico: Any) -> str:
    try:
        resposta = _audio.confirmar_texto(texto, getattr(servico, "risco_llm", None))
    except _audio.AudioInvalido as erro:
        return f"Erro: {erro}"
    if not resposta["confirmado"]:
        return resposta["resposta_fixa"]
    return f"Confirmado (nada foi salvo; no App, o registro seria gravado agora):\n\n> {resposta['texto']}"


def montar_abas(gr: Any, servico: Any) -> None:
    """Cria as abas dentro de um `gr.Blocks` aberto."""
    with gr.Tab("PDF"):
        gr.Markdown("Resumo e pergunta sobre um PDF (até 10 MB). Cada frase mostra a página `D<n>` e a citação "
                    "literal; frase sem citação verificável não aparece. Só dados sintéticos.")
        arquivo = gr.File(label="PDF", file_types=[".pdf"], type="filepath")
        pergunta = gr.Textbox(label="Pergunta (deixe vazia para resumir)")
        saida = gr.Markdown()

        def pdf(caminho, texto):
            return pergunta_pdf(caminho, texto, servico) if (texto or "").strip() else resumo_pdf(caminho)
        gr.Button("Enviar").click(pdf, [arquivo, pergunta], saida)
    with gr.Tab("Rótulo"):
        gr.Markdown("Foto da tabela nutricional (PNG ou JPEG, até 10 MB). Um valor só aparece quando o OCR e a "
                    "visão do modelo concordam. Foto de prato não é avaliada.")
        foto = gr.File(label="Foto do rótulo", file_types=[".png", ".jpg", ".jpeg"], type="filepath")
        saida_rotulo = gr.Markdown()
        gr.Button("Ler rótulo").click(lambda caminho: rotulo(caminho, servico), foto, saida_rotulo)
    with gr.Tab("Foto de documento"):
        gr.Markdown(f"Até {MAX_FOTOS} fotos de um documento impresso, uma por página, no fluxo do PDF.")
        fotos = gr.File(label="Fotos", file_types=[".png", ".jpg", ".jpeg"], file_count="multiple",
                        type="filepath")
        pergunta_foto = gr.Textbox(label="Pergunta (deixe vazia para resumir)")
        saida_foto = gr.Markdown()

        def documento(caminhos, texto):
            return pergunta_fotos(caminhos, texto, servico) if (texto or "").strip() else resumo_fotos(caminhos)
        gr.Button("Enviar").click(documento, [fotos, pergunta_foto], saida_foto)
    with gr.Tab("Áudio"):
        gr.Markdown(f"Só para depuração (a interface real é o App). Até {_audio.MAX_SEGUNDOS // 60} minutos, "
                    "transcrito localmente; nada é salvo. Corrija o texto e confirme, ou descarte.")
        entrada = gr.Audio(label="Microfone ou arquivo", sources=["microphone", "upload"], type="filepath")
        caixa = gr.Textbox(label="Transcrição (editável)", lines=4)
        saida_audio = gr.Markdown()
        gr.Button("Transcrever").click(lambda caminho: transcrever_audio(caminho, servico), entrada,
                                       [caixa, saida_audio])
        with gr.Row():
            gr.Button("Confirmar").click(lambda texto: confirmar_audio(texto, servico), caixa, saida_audio)
            gr.Button("Descartar").click(lambda: ("", "Transcrição descartada."), None, [caixa, saida_audio])
