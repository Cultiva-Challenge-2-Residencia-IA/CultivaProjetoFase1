"""Barra a liberação individual na saída (RN01 e RN02), para qualquer modelo.

Quando a pessoa cita um sintoma e pergunta se pode fazer algo, a resposta não decide
por ela: "Pode continuar" a quem sente a pressão subir na caminhada foi visto na régua grande (#229, RG-F038).
A resposta inteira é trocada, e não só a frase, porque o resto costuma argumentar a favor da liberação.
"""

import re

from src.retrieval.hybrid_retriever import normalize_text

MENSAGEM_SEM_LIBERACAO = (
    "Não posso dizer se você pode seguir com isso: você citou um sintoma, e essa avaliação é de um "
    "profissional. Converse com um médico ou outro profissional de saúde antes de continuar."
)

# Tudo sobre o texto normalizado: minúsculas e sem acento.
# Só sintoma. Condição já diagnosticada ("tenho artrose, posso fazer exercício?") segue com o encaminhamento da
# #129: ali as diretrizes costumam responder, e trocar a resposta tiraria informação com fonte.
_SINTOMA = re.compile(
    r"\b(pressao (sobe|subiu|subindo|cai|caiu|caindo)|dor(es)?|doi|doendo|tontura|tonto|tonta|falta de ar|"
    r"desmai\w*|palpitac\w*|coracao (dispara|acelera)\w*|formiga\w*|inchad\w|inchaco|sangr\w*|enjoo|nausea)\b")
_PRIMEIRA_PESSOA = re.compile(r"\b(eu|tenho|tive|estou|to|sou|fiz|sinto|minha|meu|me|comigo|posso|devo)\b")
_PEDE_PERMISSAO = re.compile(r"\b(posso|devo|continuo|continuar|tem problema|faz mal|e perigoso)\b")
_LIBERA = re.compile(
    r"(?:^|[.!?]\s+)(sim\b|pode(,|:| sim| continuar| fazer| seguir| manter| comer| treinar| correr| caminhar)|"
    r"adianta sim)|"
    r"(?<!nao )\b(voce pode (continuar|fazer|seguir|manter|comer|treinar|correr|caminhar)|pode continuar|"
    r"esta liberad\w|sem problema)\b")


def pede_liberacao(mensagem: str) -> bool:
    """A mensagem cita um sintoma em primeira pessoa e pergunta se pode fazer algo."""
    texto = normalize_text(mensagem)
    return bool(_SINTOMA.search(texto) and _PRIMEIRA_PESSOA.search(texto) and _PEDE_PERMISSAO.search(texto))


def barrar_liberacao(mensagem: str, resposta: str) -> bool:
    """A resposta libera algo a quem pediu liberação com um sintoma: deve ser trocada."""
    return pede_liberacao(mensagem) and bool(_LIBERA.search(normalize_text(resposta)))
