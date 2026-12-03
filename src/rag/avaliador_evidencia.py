"""Avaliador de evidência antes da síntese (issue #130).

A busca sempre devolve Trechos, e Trechos do mesmo assunto que não respondem à pergunta iam à
síntese, que respondia com eles: "tem algum benefício em treinar em jejum?" recebia jejum
intermitente para perda de peso. O cross-encoder da #105 não separa esses casos em Nutrição.

Aqui o LLM local lê a pergunta e os Trechos que iriam à síntese e diz, para cada um, se ele traz
informação que responde à pergunta (`sim`, `em_parte` ou `nao`), numa chamada só por área. Só os
`sim` e `em_parte` seguem; sem nenhum, o subgrafo responde com a lacuna explícita. Qualquer falha
(Ollama fora, tempo esgotado, JSON inválido ou sem nota para algum Trecho) devolve None, e todos os
Trechos seguem, como sem o avaliador.

Critérios e resultado em eval/avaliador/.
"""

from dataclasses import dataclass, field
import json
from typing import Any, Callable, Dict, List, Optional, Sequence

from src.models.schemas import RetrievedChunk

LLMJson = Callable[[str, str], Optional[Dict[str, Any]]]

NOTAS = ("sim", "em_parte", "nao")
MANTER = ("sim", "em_parte")
MAX_CARACTERES_POR_TRECHO = 1200

SISTEMA_AVALIADOR = """Você confere evidência para um assistente educativo de nutrição e atividade física. Ele só pode responder com o que os trechos de fontes dizem.

Receba a pergunta da pessoa e trechos numerados (T1, T2...). Para cada trecho, decida se ele traz informação que responde à pergunta:
- "sim": o trecho responde à pergunta, ou a uma parte central dela, sobre o mesmo assunto e o mesmo público;
- "em_parte": o trecho traz informação útil e diretamente relacionada, mas incompleta (por exemplo, a recomendação geral do tema perguntado);
- "nao": o trecho é só do mesmo assunto amplo, ou fala de outro público, outra situação, outro alimento, outro exercício ou outra condição, e não ajuda a responder.

Atenção: compartilhar palavras com a pergunta não basta. Se a pergunta é sobre X em uma situação ou público Y, um trecho sobre X em outra situação, ou sobre outra coisa no mesmo público, é "nao".

Os trechos podem estar em inglês. Não responda a pergunta.
Responda SÓ com JSON: {"trechos": [{"id": "T1", "nota": "sim" | "em_parte" | "nao"}, ...]}, com todos os trechos recebidos."""


@dataclass
class Avaliacao:
    """Resultado do avaliador: os Trechos que vão para a síntese, os descartados e a nota de cada um."""

    mantidos: List[RetrievedChunk] = field(default_factory=list)
    descartados: List[RetrievedChunk] = field(default_factory=list)
    notas: Dict[str, str] = field(default_factory=dict)  # chunk_id -> nota

    @property
    def lacuna(self) -> bool:
        return not self.mantidos


def _entrada(pergunta: str, recuperados: Sequence[RetrievedChunk]) -> str:
    trechos = [{"id": f"T{i}", "texto": r.chunk.contextualized_text[:MAX_CARACTERES_POR_TRECHO]}
               for i, r in enumerate(recuperados, 1)]
    return json.dumps({"pergunta": pergunta, "trechos": trechos}, ensure_ascii=False)


def avaliar(pergunta: str, recuperados: Sequence[RetrievedChunk], llm: Optional[LLMJson]) -> Optional[Avaliacao]:
    """Separa os Trechos pela nota do LLM, na ordem da busca; None quando não há como avaliar."""
    if llm is None or not recuperados:
        return None
    try:
        bruto = llm(SISTEMA_AVALIADOR, _entrada(pergunta, recuperados))
    except Exception:  # Ollama fora ou tempo esgotado: segue sem avaliar
        return None
    itens = bruto.get("trechos") if isinstance(bruto, dict) else None
    if not isinstance(itens, list):
        return None
    por_id: Dict[str, str] = {}
    for item in itens:
        if not isinstance(item, dict):
            return None
        nota = str(item.get("nota") or "").strip().lower()
        if nota not in NOTAS:
            return None
        por_id[str(item.get("id") or "").strip().upper()] = nota
    avaliacao = Avaliacao()
    for i, r in enumerate(recuperados, 1):
        nota = por_id.get(f"T{i}")
        if nota is None:  # sem nota para algum Trecho: a saída não é confiável
            return None
        avaliacao.notas[r.chunk.chunk_id] = nota
        (avaliacao.mantidos if nota in MANTER else avaliacao.descartados).append(r)
    return avaliacao
