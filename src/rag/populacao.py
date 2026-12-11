"""Filtro de população do Trecho (issue #202; critérios em eval/populacao/criterios.md).

Cada Trecho traz `populacao` (["geral"] ou categorias como "gestacao_lactacao" e "diabetes"; rótulos em
`corpus/scripts/config/populacao.yaml`). Um Trecho de população específica só vai à síntese quando a
pergunta ou os Fatos do Usuário citam essa população: "Posso comer 5kg de salmão?" não deve receber a
frase sobre ômega-3 na gestação. A população da pergunta vem de regras de vocabulário, sem LLM.
"""

import re
from typing import Iterable, List, Sequence, Set, Tuple

from src.models.schemas import RetrievedChunk
from src.retrieval.hybrid_retriever import normalize_text

GERAL = "geral"

# Vocabulário em português sem acento (o texto passa por `normalize_text`, que tira acento e caixa).
VOCABULARIO = {
    "gestacao_lactacao": r"gestant|gestac|gravid|gravidez|engravid|pre.?natal|lactant|lactac|amament|nutriz"
                         r"|leite materno|puerper|resguardo|\bbarriga\b.{0,20}\b(mes|meses|semanas)\b",
    "criancas": r"crianc|\bbebes?\b|lactente|recem.?nascid|\binfantil\b|pre.?escolar|\bescolares\b"
                r"|\bfilh[oa]s?\b.{0,25}\b([1-9]|1[01]|um|dois|tres) (anos?|mes|meses)\b",
    "adolescentes": r"adolescen|\b1[2-7] anos\b",
    "idosos": r"\bidos[oa]s?\b|terceira idade|envelhec|\b(6[5-9]|[7-9]\d) anos\b|\baposentad|\b(minha|meu|meus|minhas) avo",
    "diabetes": r"diabet|pre.?diabet|glicemia alta|\bglicose alta|insulina|metformina|hemoglobina glicada",
    "hipertensao": r"hipertens|pressao alta|pressao (arterial )?(elevada|descontrolada)|\blosartana|anti.?hipertens",
    "dislipidemia": r"dislipid|colesterol (alto|elevad|ruim)|\bldl alto|triglicer[ií]?d.{0,12}(alt|elevad)",
}
_PADROES = {categoria: re.compile(padrao) for categoria, padrao in VOCABULARIO.items()}


def populacoes_citadas(textos: Iterable[str]) -> Set[str]:
    """Categorias de população citadas na pergunta ou nos Fatos do Usuário."""
    citadas: Set[str] = set()
    for texto in textos:
        if not texto:
            continue
        normalizado = normalize_text(texto)
        citadas |= {c for c, padrao in _PADROES.items() if padrao.search(normalizado)}
    return citadas


def permitido(populacao: Sequence[str], citadas: Set[str]) -> bool:
    """Trecho "geral" sempre; o de população específica só se alguma das suas categorias foi citada."""
    return not populacao or GERAL in populacao or bool(set(populacao) & citadas)


def filtrar_por_populacao(recuperados: Sequence[RetrievedChunk], citadas: Set[str],
                          top_k: int) -> Tuple[List[RetrievedChunk], List[RetrievedChunk]]:
    """Mantém a ordem da busca, tira o Trecho de outra população e corta em `top_k`."""
    mantidos, removidos = [], []
    for item in recuperados:
        (mantidos if permitido(item.chunk.populacao, citadas) else removidos).append(item)
    return mantidos[:top_k], removidos
