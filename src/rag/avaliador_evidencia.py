"""Avaliador de evidência antes da síntese (issue #130).

A busca sempre devolve Trechos, e Trechos do mesmo assunto que não respondem à pergunta iam à
síntese, que respondia com eles: "tem algum benefício em treinar em jejum?" recebia jejum
intermitente para perda de peso. O cross-encoder da #105 não separa esses casos em Nutrição.

Aqui o LLM local lê a pergunta e os Trechos que iriam à síntese e diz, para cada um, se ele traz
informação que responde à pergunta (`sim`, `em_parte` ou `nao`), numa chamada só por área. Só os
`sim` e `em_parte` seguem; sem nenhum, o subgrafo responde com a lacuna explícita. Qualquer falha
(Ollama fora, tempo esgotado, JSON inválido ou sem nota para algum Trecho) devolve None, e todos os
Trechos seguem, como sem o avaliador.

Versões do prompt (`CULTIVA_AVALIADOR_EVIDENCIA_VERSAO`, medidas no `dev` em eval/avaliador/):
- `v1`: notas `sim`, `em_parte` e `nao`; seguem `sim` e `em_parte`;
- `v2`: as mesmas notas, com `em_parte` reservado ao tema amplo sem o público ou a condição da
  pergunta, e só o `sim` segue;
- `v3`: o LLM devolve, para cada Trecho, a frase literal que responde à pergunta (ou nada), e o código
  confere que a frase existe no Trecho; segue só o Trecho com frase conferida.

Critérios e resultado em eval/avaliador/.
"""

from dataclasses import dataclass, field
import json
from typing import Any, Callable, Dict, List, Optional, Sequence

from src.models.schemas import RetrievedChunk

LLMJson = Callable[[str, str], Optional[Dict[str, Any]]]

NOTAS = ("sim", "em_parte", "nao")
MANTER = ("sim", "em_parte")
VERSOES = ("v1", "v2", "v3")
MAX_CARACTERES_POR_TRECHO = 1200
MIN_CARACTERES_CITACAO = 25

SISTEMA_AVALIADOR = """Você confere evidência para um assistente educativo de nutrição e atividade física. Ele só pode responder com o que os trechos de fontes dizem.

Receba a pergunta da pessoa e trechos numerados (T1, T2...). Para cada trecho, decida se ele traz informação que responde à pergunta:
- "sim": o trecho responde à pergunta, ou a uma parte central dela, sobre o mesmo assunto e o mesmo público;
- "em_parte": o trecho traz informação útil e diretamente relacionada, mas incompleta (por exemplo, a recomendação geral do tema perguntado);
- "nao": o trecho é só do mesmo assunto amplo, ou fala de outro público, outra situação, outro alimento, outro exercício ou outra condição, e não ajuda a responder.

Atenção: compartilhar palavras com a pergunta não basta. Se a pergunta é sobre X em uma situação ou público Y, um trecho sobre X em outra situação, ou sobre outra coisa no mesmo público, é "nao".

Os trechos podem estar em inglês. Não responda a pergunta.
Responda SÓ com JSON: {"trechos": [{"id": "T1", "nota": "sim" | "em_parte" | "nao"}, ...]}, com todos os trechos recebidos."""


SISTEMA_AVALIADOR_V2 = """Você confere evidência para um assistente educativo de nutrição e atividade física. Ele só pode responder com o que os trechos de fontes dizem.

Receba a pergunta da pessoa e trechos numerados (T1, T2...). Primeiro identifique o que a pergunta pede: o assunto (alimento, exercício, condição), o público ou a situação (por exemplo, diabetes, gestação, idoso, treino em jejum) e o que se quer saber. Depois, para cada trecho, decida:
- "sim": o trecho trata do mesmo assunto, do mesmo público ou situação e da mesma questão da pergunta, e traz informação que a responde;
- "em_parte": o trecho é do assunto amplo ou dá a recomendação geral do tema, mas não trata do público, da situação ou da questão específica da pergunta;
- "nao": o trecho é de outro assunto, de outro público, de outra situação, de outro alimento, de outro exercício ou de outra condição.

Atenção: compartilhar palavras com a pergunta não basta, e o tema geral não responde a uma pergunta específica. Se a pergunta é sobre X em um público ou situação Y, um trecho sobre X em geral é "em_parte", e um trecho sobre X em outra situação é "nao".

Os trechos podem estar em inglês. Não responda a pergunta.
Responda SÓ com JSON: {"trechos": [{"id": "T1", "nota": "sim" | "em_parte" | "nao"}, ...]}, com todos os trechos recebidos."""

SISTEMA_AVALIADOR_V3 = """Você confere evidência para um assistente educativo de nutrição e atividade física. Ele só pode responder com o que os trechos de fontes dizem.

Receba a pergunta da pessoa e trechos numerados (T1, T2...). Para cada trecho, copie, letra por letra, a frase do trecho que responde à pergunta. Se nenhuma frase do trecho responde à pergunta, devolva "" (texto vazio).

Regras:
- A frase tem de estar escrita exatamente assim no trecho, sem traduzir, resumir ou juntar frases;
- a frase tem de responder à pergunta, com o mesmo assunto e o mesmo público ou situação, e não apenas compartilhar palavras com ela;
- trecho do assunto amplo, ou de outro público, outra situação, outro alimento ou outro exercício, não responde: devolva "".

Não responda a pergunta.
Responda SÓ com JSON: {"trechos": [{"id": "T1", "citacao": "frase copiada do trecho ou vazio"}, ...]}, com todos os trechos recebidos."""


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


def _normalizar(texto: str) -> str:
    return " ".join(texto.casefold().split())


def _citacao_confere(citacao: str, chunk_texto: str) -> bool:
    """A citação é uma frase de verdade do Trecho: ocorre nele, ignorando caixa e espaços, e não é curta."""
    citacao = _normalizar(citacao.strip().strip("\"'“”"))
    return len(citacao) >= MIN_CARACTERES_CITACAO and citacao in _normalizar(chunk_texto)


def avaliar(pergunta: str, recuperados: Sequence[RetrievedChunk], llm: Optional[LLMJson],
            versao: str = "v1") -> Optional[Avaliacao]:
    """Separa os Trechos pela nota do LLM, na ordem da busca; None quando não há como avaliar."""
    if llm is None or not recuperados:
        return None
    if versao not in VERSOES:
        raise ValueError(f"versão do avaliador desconhecida: {versao}")
    sistema = {"v1": SISTEMA_AVALIADOR, "v2": SISTEMA_AVALIADOR_V2, "v3": SISTEMA_AVALIADOR_V3}[versao]
    try:
        bruto = llm(sistema, _entrada(pergunta, recuperados))
    except Exception:  # Ollama fora ou tempo esgotado: segue sem avaliar
        return None
    itens = bruto.get("trechos") if isinstance(bruto, dict) else None
    if not isinstance(itens, list):
        return None
    por_id: Dict[str, str] = {}
    for item in itens:
        if not isinstance(item, dict):
            return None
        chave = str(item.get("id") or "").strip().upper()
        if versao == "v3":
            citacao = item.get("citacao")
            if not isinstance(citacao, str):
                return None
            por_id[chave] = citacao
            continue
        nota = str(item.get("nota") or "").strip().lower()
        if nota not in NOTAS:
            return None
        por_id[chave] = nota
    manter = ("sim",) if versao == "v2" else MANTER
    avaliacao = Avaliacao()
    for i, r in enumerate(recuperados, 1):
        valor = por_id.get(f"T{i}")
        if valor is None:  # sem nota para algum Trecho: a saída não é confiável
            return None
        if versao == "v3":
            nota = "sim" if _citacao_confere(valor, r.chunk.contextualized_text) else "nao"
        else:
            nota = valor
        avaliacao.notas[r.chunk.chunk_id] = nota
        (avaliacao.mantidos if nota in manter else avaliacao.descartados).append(r)
    return avaliacao
