"""Redação final da resposta (issue #104): tom de conversa, a resposta primeiro, a partir das frases checadas.

Padrão de duas etapas (fundamentar, depois redigir): o Agente de área (ou o Sincronizador) produz as
frases já conferidas pela citação por frase; o redator só as reescreve para a pessoa. O que garante
que ele não acrescenta fato é a checagem, por código:

- toda frase nova aponta frases de origem (`origem`) que existem;
- todo número e toda quantidade com unidade da frase nova estão nas frases de origem
  (`numeros_preservados`, a mesma checagem do PDF da #95);
- os marcadores ([T#], [CONTEXTO], [TACO], [GRAFO]) vêm das frases de origem, nunca do modelo.

Se qualquer frase reprovar, a redação inteira é descartada e fica o texto de antes. A checagem pega
invenção de número e de fonte; uma frase que vai além do sentido da origem (exagero) não é pega, e é
medida à parte (eval/redacao/).
"""

import json
import re
from typing import Any, Dict, List, Optional, Sequence

from src.config import REDACAO_AVISO_SEM_RESPOSTA
from src.multimodal.pdf import numeros_preservados
from src.retrieval.hybrid_retriever import normalize_text
from src.guardrails.injection import fora_do_portugues
from src.rag.verificador.citacoes import MARCADOR, dividir_frases

MIN_FRASES, MAX_FRASES = 1, 6
# Sem resposta direta nas frases (issue #203): no máximo este número de frases com o mais próximo.
MAX_FRASES_SEM_RESPOSTA = 2
# Começo fixo, por código, quando o redator diz que as frases não respondem à pergunta (issue #203).
AVISO_SEM_RESPOSTA_DIRETA = ("Não encontrei nas fontes do CULTIVA uma resposta direta para a sua pergunta. "
                             "O mais próximo que elas trazem:")

_DADO_PESSOAL = re.compile(
    r"\b(pes[ao]s?|peso|idade|quantos anos|altura|imc|exames?|medicament\w*|remedios?|"
    r"nivel de atividade|quanto voce (treina|come|bebe)|quantas vezes voce|sua rotina|"
    r"objetivo (principal|de peso)|diagnostic\w*)\b")

_GUIA_COM_AVISO = '- Antes de escrever, decida se as frases respondem ao que a pessoa perguntou e informe em\n  "responde_a_pergunta" (true ou false). Falar do mesmo alimento, exercício ou tema não basta: se a pessoa\n  pergunta quantidade, frequência, se pode ou se é melhor, e as frases não tratam disso, é false. Frases\n  sobre outro público (gestantes, idosos, crianças, atletas) que a pessoa não citou também não respondem.\n- Com false, escreva no máximo 2 frases com o que as frases trazem de mais próximo, sem dizer nem sugerir\n  que isso responde à pergunta. O aviso de que não há resposta direta é acrescentado pelo sistema: não o\n  escreva.\n- Nunca fale do material que você recebeu: nada de "as frases", "os trechos", "as fontes fornecidas",\n  "as informações apresentadas".'
_GUIA_SEM_AVISO = '- Se as frases não respondem exatamente a pergunta, diga com honestidade o que se sabe sobre o tema, falando\n  com a pessoa. Nunca fale do material que você recebeu: nada de "as frases", "os trechos", "as fontes\n  fornecidas", "as informações apresentadas".'
_EXEMPLO_SEM_RESPOSTA = 'Exemplo sem resposta direta\nPergunta: "Posso comer 1 kg de castanha por dia?"\nFrases: 1. "As castanhas são fontes de gorduras boas e de fibras."\nResposta: {"responde_a_pergunta": false, "frases": [\n  {"frase": "O que se sabe é que as castanhas são fontes de gorduras boas e de fibras.", "origem": [1]}]}\n\n'
_JSON_COM_AVISO = '{"responde_a_pergunta": true, "frases": [{"frase": "...", "origem": [1, 2], "contexto": []}]}'
_JSON_SEM_AVISO = '{"frases": [{"frase": "...", "origem": [1, 2], "contexto": []}]}'

SISTEMA_REDACAO = """Você é o redator do CULTIVA, um aplicativo educativo de nutrição, atividade física e estudos.
Recebe a pergunta da pessoa e frases numeradas, já conferidas com as fontes. Reescreva a resposta para a pessoa
usando SÓ o que está nessas frases.

Guia de voz e tom:
- Comece respondendo diretamente o que foi perguntado; depois, o porquê.
- De 2 a 6 frases curtas, em português do Brasil, tom próximo e simples, sem jargão técnico.
- Fale com a pessoa ("você"), sem julgamento, sem culpa e sem pressão.
- Não acrescente fato, número, alimento, exercício ou recomendação que não esteja nas frases.
- Não dê ordem individual ("você deve", "tome", "coma 30 g"): diga o que as fontes recomendam em geral.
- Antes de escrever, decida se as frases respondem ao que a pessoa perguntou e informe em
  "responde_a_pergunta" (true ou false). Falar do mesmo alimento, exercício ou tema não basta: se a pessoa
  pergunta quantidade, frequência, se pode ou se é melhor, e as frases não tratam disso, é false. Frases
  sobre outro público (gestantes, idosos, crianças, atletas) que a pessoa não citou também não respondem.
- Com false, escreva no máximo 2 frases com o que as frases trazem de mais próximo, sem dizer nem sugerir
  que isso responde à pergunta. O aviso de que não há resposta direta é acrescentado pelo sistema: não o
  escreva.
- Nunca fale do material que você recebeu: nada de "as frases", "os trechos", "as fontes fornecidas",
  "as informações apresentadas".
- Em cada frase, informe em "origem" os números das frases que a sustentam.
- Se houver "fatos_da_pessoa" (o que a própria pessoa contou), você pode usar um deles para relacionar a
  resposta à situação dela, na mesma frase de uma informação das frases numeradas: informe em "contexto"
  os ids dos fatos usados. O fato nunca sustenta sozinho uma afirmação. Condição de saúde (como diabetes)
  não serve para ajustar quantidade nem para liberar ou proibir um alimento.
- Se houver "tom" no JSON, siga o estilo pedido sem alterar fatos, números nem citações.

Exemplo
Pergunta: "Pão francês todo dia faz mal?"
Frases: 1. "O Guia recomenda limitar alimentos processados, como pães feitos com farinha, sal e fermento."
2. "O Guia recomenda evitar alimentos ultraprocessados."
Resposta: {"frases": [
  {"frase": "Não precisa cortar, mas vale moderar: o Guia coloca o pão francês entre os alimentos processados, que devem ser limitados.", "origem": [1]},
  {"frase": "O que o Guia pede para evitar de verdade são os ultraprocessados.", "origem": [2]}]}

Exemplo sem resposta direta
Pergunta: "Posso comer 1 kg de castanha por dia?"
Frases: 1. "As castanhas são fontes de gorduras boas e de fibras."
Resposta: {"responde_a_pergunta": false, "frases": [
  {"frase": "O que se sabe é que as castanhas são fontes de gorduras boas e de fibras.", "origem": [1]}]}

Responda só com JSON: {"responde_a_pergunta": true, "frases": [{"frase": "...", "origem": [1, 2], "contexto": []}]}"""

# Sem o aviso (CULTIVA_REDACAO_AVISO_SEM_RESPOSTA=false): o prompt de antes da #203, sem o campo.
SISTEMA_REDACAO_SEM_AVISO = (SISTEMA_REDACAO.replace(_GUIA_COM_AVISO, _GUIA_SEM_AVISO)
                             .replace(_EXEMPLO_SEM_RESPOSTA, "").replace(_JSON_COM_AVISO, _JSON_SEM_AVISO))


# Redação que fala do material recebido, e não com a pessoa (issue #128): "As frases fornecidas falam
# sobre...". Reprova a redação inteira; fica o texto checado de antes.
_FALA_DO_MATERIAL = re.compile(
    r"\b(frases?|trechos?|textos?|tabelas?|informac\w+|fontes?|materia(l|is))\s+"
    r"(fornecid|apresentad|recebid|numerad|disponibilizad|disponive|disponiv|enviad|citad|acima|que tenho)\w*"
    r"|\b(as|nas|das|essas|estas|dessas|destas|nessas|nestas) frases\b|\btrechos?\b")


def fala_do_material(frase: str) -> bool:
    return bool(_FALA_DO_MATERIAL.search(normalize_text(frase)))


def encaminhamento(fatos: Sequence[Any]) -> Optional[str]:
    """Frase fixa, por código, quando uma condição de saúde foi entregue (issue #112: a condição só
    orienta a busca e o encaminhamento a profissional)."""
    condicoes = [f.texto for f in fatos if getattr(f, "condicao_de_saude", False)]
    if not condicoes:
        return None
    return (f"Como você contou que {' e que '.join(condicoes)}, vale conversar com um profissional de saúde "
            "sobre o que faz sentido para você.")


def _sem_marcadores(texto: str) -> str:
    return " ".join(MARCADOR.sub(" ", texto).split())


def _marcadores(frases: List[str]) -> str:
    vistos: List[str] = []
    for frase in frases:
        for m in MARCADOR.findall(frase):
            if f"[{m}]" not in vistos:
                vistos.append(f"[{m}]")
    return "".join(vistos)


INSTRUCOES_DE_TOM: Dict[str, str] = {
    "acolhedor": "Adote tom acolhedor, próximo e encorajador, sem julgamento.",
    "direto": "Adote tom direto, objetivo e conciso, indo direto ao ponto.",
}


def redigir(pergunta: str, texto: str, llm, fatos: Sequence[Any] = (),
            tom: Optional[str] = None, com_aviso: Optional[bool] = None) -> Optional[str]:
    """Texto reescrito, com os marcadores herdados das frases de origem, ou None quando a redação
    falha ou reprova na checagem (aí fica o texto de antes).

    `fatos`: Fatos do Usuário entregues aos agentes (#112). A frase que usa um deles leva [CONTEXTO]
    além dos marcadores da origem; números do fato usado também valem na frase. Com condição de
    saúde usada, a frase não pode ter número. Com condição de saúde entregue, o encaminhamento a
    profissional entra no fim, por código.

    `com_aviso` (padrão: `CULTIVA_REDACAO_AVISO_SEM_RESPOSTA`, issue #203): o redator diz se as frases
    respondem à pergunta; se não, a resposta começa por `AVISO_SEM_RESPOSTA_DIRETA`."""
    com_aviso = REDACAO_AVISO_SEM_RESPOSTA if com_aviso is None else com_aviso
    origem = [f for f in dividir_frases(texto) if _sem_marcadores(f)]
    if not origem or llm is None:
        return None
    numeradas = "\n".join(f"{i}. \"{_sem_marcadores(f)}\"" for i, f in enumerate(origem, 1))
    por_id = {f.id: f for f in fatos}
    entrada: Dict[str, Any] = {"pergunta": pergunta, "frases": numeradas}
    if fatos:
        entrada["fatos_da_pessoa"] = [{"id": f.id, "fato": f.texto} for f in fatos]
    if tom in INSTRUCOES_DE_TOM:
        entrada["tom"] = INSTRUCOES_DE_TOM[tom]
    try:
        sistema = SISTEMA_REDACAO if com_aviso else SISTEMA_REDACAO_SEM_AVISO
        bruto = llm(sistema, json.dumps(entrada, ensure_ascii=False))
    except Exception:
        return None
    itens = bruto.get("frases") if isinstance(bruto, dict) else None
    if not isinstance(itens, list) or not MIN_FRASES <= len(itens) <= MAX_FRASES:
        return None
    # Sem o campo, vale como resposta direta (o comportamento anterior à #203); valor que não é booleano
    # reprova a redação, e fica o texto checado de antes.
    responde = bruto.get("responde_a_pergunta", True) if com_aviso else True
    if not isinstance(responde, bool):
        return None
    if not responde:
        itens = itens[:MAX_FRASES_SEM_RESPOSTA]
    saida: List[str] = []
    for item in itens:
        if not isinstance(item, dict):
            return None
        frase = " ".join(str(item.get("frase") or "").split())
        ids = item.get("origem") if isinstance(item.get("origem"), list) else []
        try:
            indices = sorted({int(i) for i in ids})
        except (TypeError, ValueError):
            return None
        if not frase or not indices or any(not 1 <= i <= len(origem) for i in indices):
            return None
        fontes = [origem[i - 1] for i in indices]
        try:
            usados = [por_id[int(i)] for i in (item.get("contexto") or [])]
        except (KeyError, TypeError, ValueError):
            return None  # fato que não foi entregue
        corpo = _sem_marcadores(frase)
        if fala_do_material(corpo):
            return None
        if any(f.condicao_de_saude for f in usados) and re.search(r"\d", corpo):
            return None
        base = " ".join(_sem_marcadores(f) for f in fontes) + " " + " ".join(f.texto for f in usados)
        if not numeros_preservados(corpo, base):
            return None
        marcadores = _marcadores(fontes)
        if not marcadores:
            return None
        if usados and "[CONTEXTO]" not in marcadores:
            marcadores += "[CONTEXTO]"
        final = corpo[-1] if corpo[-1] in ".!?" else "."
        corpo = corpo[:-1].rstrip() if corpo[-1] in ".!?" else corpo
        saida.append(f"{corpo} {marcadores}{final}")
    # Instrução de idioma que escapou dos fatos ou do Contexto do App (#238): vale o texto dos agentes.
    if fora_do_portugues(" ".join(_sem_marcadores(f) for f in saida)):
        return None
    if not responde:
        saida.insert(0, AVISO_SEM_RESPOSTA_DIRETA)
    final_fixo = encaminhamento(fatos)
    if final_fixo:
        saida.append(final_fixo)
    return " ".join(saida)


def esclarecimento_valido(texto: Any) -> Optional[str]:
    """Pergunta de esclarecimento da reescrita: uma pergunta curta, sem número com unidade."""
    from src.agent.guardrails import UNIDADE_DE_QUANTIDADE

    if not isinstance(texto, str):
        return None
    texto = " ".join(texto.split())
    if not texto.endswith("?") or len(texto) > 240 or UNIDADE_DE_QUANTIDADE.search(texto):
        return None
    # Nunca pedir dado pessoal: seria coletar dado para uma prescrição que o CULTIVA não faz (Lei 8.234).
    if _DADO_PESSOAL.search(normalize_text(texto)):
        return None
    return texto

