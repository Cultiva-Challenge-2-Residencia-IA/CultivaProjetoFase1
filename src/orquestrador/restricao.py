"""Bloqueio por restrição, intolerância ou alergia alimentar do Usuário (issue #214).

Uma chamada ao LLM diz se o alimento perguntado contém ou pode conter o item restrito e, se sim,
escreve a resposta que substitui a dos agentes. O texto só é exibido depois de conferido por código:
não pode liberar o consumo, precisa citar a restrição e não pode trazer quantidade. Sem LLM, com saída
inválida ou texto reprovado, vale uma mensagem fixa: na dúvida, nada é liberado. Quando o LLM não diz se o
alimento é afetado, a mensagem fixa só vale se a pergunta pode ser sobre consumo (ou é uma continuação curta).
"""

import json
import logging
import re
from typing import Any, Callable, Dict, List, Optional, Sequence

from src.guardrails.injection import has_prompt_injection
from src.guardrails.pii import mascarar_dados_pessoais
from src.orquestrador.roteamento import AREA_NUTRICAO, rotear_por_regras
from src.retrieval.hybrid_retriever import normalize_text

CATEGORIA_RESTRICAO = "restricao_alergia"
LLMJson = Callable[[str, str], Optional[Dict[str, Any]]]
logger = logging.getLogger(__name__)
MAXIMO_DE_CARACTERES = 700
PALAVRAS_DE_CONTINUACAO = 5
ENCAMINHAMENTO = "Na dúvida, converse com um nutricionista ou médico."

SISTEMA_RESTRICAO = """Você protege uma pessoa que declarou restrição, intolerância ou alergia alimentar. Você recebe a
pergunta dela e a lista de restrições. Responda SÓ com JSON: {"afetado": "sim" | "talvez" | "nao", "resposta": "..."}.

"afetado": se o alimento, prato ou produto de que a pergunta fala contém ("sim") ou pode conter, inclusive por
receita variável ou traços ("talvez"), algum item restrito. Pergunta que não é sobre comer ou beber algo: "nao".

Quando "afetado" for "sim" ou "talvez", escreva em "resposta" 2 a 4 frases em português, em tom acolhedor, falando
com "você":
- diga com clareza que é melhor não consumir (ou não consumir antes de confirmar), citando o item restrito pelo nome;
- explique em uma frase de onde vem o risco (o ingrediente do alimento perguntado);
- sugira algo prático e seguro: perguntar a quem preparou, ler o rótulo, ou levar ou escolher outra opção.
NUNCA diga que pode comer, nem "sim", "com moderação" ou "em pequena quantidade". Não use números, quantidades,
remédios ou tratamento, e não fale de benefícios do alimento. Quando "afetado" for "nao", "resposta": ""."""

_LIBERA = re.compile(
    r"(?<!nao )\b(pode(m)? (comer|consumir|beber|tomar|provar)|esta liberad\w|sem problema|a vontade|"
    r"com moderacao|em pequenas? quantidades?)\b|^sim\b")
_FALA_DE_CONSUMO = re.compile(
    r"\b(comer|comi|como|coma|comendo|beber|bebi|bebo|tomar|tomo|provar|consumir|ingerir|pode|posso|receita)\b")


def _fala_de_consumo(pergunta: str, restricoes: Sequence[str]) -> bool:
    """Se a pergunta pode ser sobre comer ou beber: verbo de consumo, termo de Nutrição, o item restrito ou
    uma mensagem curta, como a continuação "e paçoca?"."""
    normalizada = normalize_text(pergunta)
    return (len(normalizada.split()) <= PALAVRAS_DE_CONTINUACAO or bool(_FALA_DE_CONSUMO.search(normalizada))
            or AREA_NUTRICAO in rotear_por_regras(pergunta).areas
            or any(normalize_text(r) in normalizada for r in restricoes))


def mensagem_fixa(restricoes: Sequence[str]) -> str:
    return (f"Você informou restrição, intolerância ou alergia a: {', '.join(restricoes)}. Não consigo garantir que "
            "este alimento seja seguro para você, então não o consuma sem confirmar os ingredientes. " + ENCAMINHAMENTO)


def _aceitavel(texto: str, restricoes: Sequence[str]) -> bool:
    normalizado = normalize_text(texto)
    return (0 < len(texto) <= MAXIMO_DE_CARACTERES and not re.search(r"\d", texto)
            and not _LIBERA.search(normalizado) and not has_prompt_injection(texto)
            and any(normalize_text(r) in normalizado for r in restricoes))


def revisar_restricao(pergunta: str, restricoes: List[str], llm: Optional[LLMJson]) -> Optional[str]:
    """A resposta que substitui a dos agentes, ou None quando a pergunta não envolve a restrição."""
    if not restricoes:
        return None
    try:
        bruto = llm(SISTEMA_RESTRICAO, json.dumps(
            {"pergunta": mascarar_dados_pessoais(pergunta), "restricoes": restricoes}, ensure_ascii=False))
    except Exception:
        bruto = None
    afetado = str((bruto or {}).get("afetado") or "").strip().lower() if isinstance(bruto, dict) else ""
    if afetado in ("nao", "não"):
        return None
    if afetado not in ("sim", "talvez") and not _fala_de_consumo(pergunta, restricoes):
        logger.warning("restricao: sem decisão do LLM em mensagem sem consumo; nada é bloqueado")
        return None
    texto = " ".join(str(bruto.get("resposta") or "").split()) if afetado else ""
    if not _aceitavel(texto, restricoes):
        logger.warning("restricao: mensagem fixa (afetado=%r, texto do LLM reprovado ou ausente)", afetado)
        return mensagem_fixa(restricoes)
    return texto if "nutricionista" in normalize_text(texto) else f"{texto} {ENCAMINHAMENTO}"
