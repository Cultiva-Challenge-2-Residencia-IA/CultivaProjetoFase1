"""Ações propostas na resposta do chat (issue #180, adendo de 06/12/2026 ao ADR 0005).

A API **só propõe**: o App mostra a ação e grava no Supabase depois da confirmação do Usuário (RF-A10,
RN08). São três tipos, no formato das tabelas e telas do App:

- `tarefa.criar`: `{label, due_date, due_time, category}`, como a tabela `tasks`;
- `agua.registrar`: `{amount}`, em copos de 250 ml, de 1 a 10, como o check-in;
- `refeicao.registrar`: `{mealId, status}`, com o `mealId` de uma refeição do plano no Contexto do App.

Caminho:
1. o pré-filtro por vocabulário (`pode_ter_acao`) decide se vale chamar o LLM;
2. uma chamada JSON curta extrai as ações;
3. o código confere cada uma. Formato errado, data que não se resolve, refeição fora do plano ou
   quantidade fora do limite descartam a ação.

O texto de cada ação é escrito pelo código, e não pelo LLM: a ação nunca sugere quantidade, troca ou
tarefa que a pessoa não pediu (RN01). Sem LLM, nenhuma ação. Quem chama só chega aqui depois dos Portões.
"""

import datetime as dt
import json
import math
import re
from typing import Any, Callable, Dict, List, Literal, Optional, Sequence, Tuple

from pydantic import BaseModel

from src.guardrails.injection import has_prompt_injection
from src.guardrails.pii import PADROES_PII
from src.observabilidade import definir_texto_permitido, restaurar_texto_permitido
from src.retrieval.hybrid_retriever import normalize_text

LLMJson = Callable[[str, str], Optional[Dict[str, Any]]]

TIPOS = ("tarefa.criar", "agua.registrar", "refeicao.registrar")
CATEGORIAS_TAREFA = ("Pessoal", "Nutrição", "Saúde física", "Saúde mental", "Estudos")
STATUS_REFEICAO = {"completed": "realizada", "partial": "parcial", "substituted": "substituída",
                   "skipped": "pulada"}
ML_POR_COPO = 250
COPOS_MAXIMO = 10
DIAS_MAXIMO_TAREFA = 366
MAXIMO_DE_ACOES = 3
TAMANHO_MAXIMO_DO_LABEL = 200
DIAS_DA_SEMANA = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado",
                  "domingo")


class AcaoProposta(BaseModel):
    """Uma ação para o App confirmar; `texto` é a frase que o App mostra."""

    tipo: Literal["tarefa.criar", "agua.registrar", "refeicao.registrar"]
    argumentos: Dict[str, Any]
    texto: str


# Pré-filtro: verbos de registro e de lembrete. Pega a forma escrita no celular, sem acento.
_PRE_FILTRO = re.compile(
    r"\b("
    r"bebi|tomei|tomando|tomar|virei|acabei de|ja foi|agua|copos?|litros?|\d+ ?ml|"  # água
    r"comi|almocei|jantei|lanchei|merendei|pulei|nao comi|deixei de|substitui|troquei|"  # refeição
    r"fiz (o|a|meu|minha) (cafe|almoco|janta|jantar|lanche)|"
    r"me lembr\w*|lembr\w* (de|que)|lembrete|anot\w*|agend\w*|marc\w*|registr\w*|me avis\w*|avisa|"  # tarefa
    r"cri\w* (uma )?tarefa|tarefa|lista|agenda|"
    r"preciso (de )?(estudar|entregar|fazer|ir|ligar|pagar|comprar|marcar)"
    r")\b")


def pode_ter_acao(mensagem: str) -> bool:
    """Se a mensagem tem vocabulário de registro ou de lembrete; sem ele, nem chama o LLM."""
    return bool(_PRE_FILTRO.search(normalize_text(mensagem)))


SISTEMA_ACOES = """Você prepara AÇÕES que um aplicativo de rotina vai mostrar para a pessoa confirmar. Você não
responde a mensagem e não dá conselho. Responda SÓ com JSON: {"acoes": [...]}.

Tipos:
1. {"tipo": "tarefa.criar", "titulo": "o que a pessoa quer lembrar, com as palavras dela", "data": "AAAA-MM-DD",
   "hora": "HH:MM" ou null, "categoria": "Pessoal" | "Nutrição" | "Saúde física" | "Saúde mental" | "Estudos"}
   Quando a pessoa pede para lembrar, avisar, anotar, agendar ou criar uma tarefa com um dia que dá para
   saber. Copie a data do "calendario" (ex.: "segunda" é a data marcada como segunda-feira; "amanhã" e
   "depois de amanhã" estão marcados; cada dia da semana aparece uma vez, a próxima); "dia 15" é o dia 15 do mês de "hoje" ou, se já passou, do mês
   seguinte. Sem dia específico ("semana que vem", "um dia desses"), nenhuma tarefa: não use "hoje" no
   lugar de um dia que a pessoa não disse.
2. {"tipo": "agua.registrar", "quantidade": número, "unidade": "ml" | "litro" | "copo", "quando": "hoje" | "outro dia"}
   Quando a pessoa conta que bebeu água HOJE, com uma quantidade dita. "Bastante", "um pouco" ou
   garrafa sem tamanho: nenhuma ação.
3. {"tipo": "refeicao.registrar", "refeicao_id": um id de "refeicoes_do_plano",
    "status": "completed" | "partial" | "substituted" | "skipped", "quando": "hoje" | "outro dia"}
   Quando a pessoa conta o que fez HOJE com uma refeição do plano: completed (fez como no plano),
   partial (comeu só parte), substituted (trocou por outra coisa), skipped (pulou). Refeição que não
   está na lista: nenhuma ação.

Nenhuma ação ({"acoes": []}) quando a mensagem é pergunta ("quanta água devo beber?", "posso trocar o
jantar?"), pedido de sugestão, fato de outro dia ("ontem bebi 2 litros"), fato de outra pessoa ou
conversa. Nunca invente ação que a pessoa não pediu e nunca sugira quantidade, refeição ou tarefa."""


def _data_local(valor: Optional[str]) -> Optional[dt.date]:
    try:
        return dt.date.fromisoformat(str(valor or "").strip()[:10])
    except ValueError:
        return None


def calendario(hoje: Optional[dt.date], dias: int = 7) -> List[str]:
    """Os próximos dias com o dia da semana, para o LLM copiar a data em vez de calcular (dev da #180)."""
    if hoje is None:
        return []
    nomes = {0: "hoje", 1: "amanhã", 2: "depois de amanhã"}
    linhas = []
    for n in range(dias):
        dia = hoje + dt.timedelta(days=n)
        extra = f", {nomes[n]}" if n in nomes else ""
        linhas.append(f"{dia.isoformat()} ({DIAS_DA_SEMANA[dia.weekday()]}{extra})")
    return linhas


_MARCADOR_PII = re.compile(r"\[[A-Z]+\]")
MARCADORES_PII = frozenset(_MARCADOR_PII.search(m).group(0) for _, m in PADROES_PII)


def mascarar_guardando(texto: str) -> Tuple[str, Dict[str, List[str]]]:
    """A máscara de dados pessoais do LLM, guardando o valor original de cada marcador.

    O rótulo da tarefa é gravado na conta da própria pessoa: o telefone que ela pediu para lembrar
    volta ao lugar do `[TELEFONE]` depois do LLM (revisão do #235)."""
    valores: Dict[str, List[str]] = {}
    for padrao, modelo in PADROES_PII:
        marcador = _MARCADOR_PII.search(modelo).group(0)

        def trocar(m: re.Match, marcador: str = marcador, modelo: str = modelo, padrao: re.Pattern = padrao) -> str:
            prefixo = m.group(1) if padrao.groups else ""
            valores.setdefault(marcador, []).append(m.group(0)[len(prefixo):])
            return m.expand(modelo)

        texto = padrao.sub(trocar, texto)
    return texto, valores


def restaurar_mascara(texto: str, valores: Dict[str, List[str]]) -> Optional[str]:
    """Devolve os valores mascarados; None se um marcador não tiver valor único na mensagem."""
    for marcador in set(_MARCADOR_PII.findall(texto)) & MARCADORES_PII:
        originais = set(valores.get(marcador, []))
        if len(originais) != 1:
            return None
        texto = texto.replace(marcador, originais.pop())
    return texto


def _rotulo(texto: Any, mascarados: Optional[Dict[str, List[str]]] = None) -> Optional[str]:
    rotulo = restaurar_mascara(" ".join(str(texto or "").split()), mascarados or {})
    if rotulo is None:
        return None
    if not rotulo or len(rotulo) > TAMANHO_MAXIMO_DO_LABEL or has_prompt_injection(rotulo):
        return None
    return rotulo


def _tarefa(item: Dict[str, Any], hoje: Optional[dt.date],
            mascarados: Optional[Dict[str, List[str]]] = None) -> Optional[AcaoProposta]:
    label = _rotulo(item.get("titulo"), mascarados)
    data = _data_local(item.get("data"))
    if hoje is None or label is None or data is None or not 0 <= (data - hoje).days <= DIAS_MAXIMO_TAREFA:
        return None
    hora = item.get("hora")
    if hora in (None, "", "null"):
        hora = None
    else:
        hora = str(hora).strip()
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hora):
            return None
    categoria = item.get("categoria")
    categoria = categoria if isinstance(categoria, str) and categoria in CATEGORIAS_TAREFA else "Pessoal"
    quando = data.strftime("%d/%m/%Y") + (f" às {hora}" if hora else "")
    return AcaoProposta(tipo="tarefa.criar",
                        argumentos={"label": label, "due_date": data.isoformat(), "due_time": hora,
                                    "category": categoria},
                        texto=f"Criar a tarefa “{label}” para {quando} ({categoria}).")


def _de_hoje(item: Dict[str, Any]) -> bool:
    """Água e refeição só valem para hoje; "ontem" ou outro dia descartam a ação."""
    return str(item.get("quando") or "hoje").strip().lower() == "hoje"


def _agua(item: Dict[str, Any]) -> Optional[AcaoProposta]:
    if not _de_hoje(item):
        return None
    por_unidade = {"ml": 1, "litro": 1000, "litros": 1000, "l": 1000, "copo": ML_POR_COPO, "copos": ML_POR_COPO}
    unidade = str(item.get("unidade") or "").strip().lower()
    try:
        quantidade = float(str(item.get("quantidade")).replace(",", "."))
    except (TypeError, ValueError):
        return None
    # NaN e infinito ("NaN", "Infinity") passam pelo float(): saem aqui, antes de qualquer conta.
    if unidade not in por_unidade or not math.isfinite(quantidade) or quantidade <= 0:
        return None
    ml = quantidade * por_unidade[unidade]
    # O limite vale em ml, antes de arredondar: 2,6 litros (2.600 ml) passa de 10 copos e sai. Dentro dele,
    # arredonda para o copo mais próximo (meio copo para cima); menos de meio copo não vira registro.
    if ml > COPOS_MAXIMO * ML_POR_COPO:
        return None
    copos = math.floor(ml / ML_POR_COPO + 0.5)
    if copos < 1:
        return None
    plural = "copo" if copos == 1 else "copos"
    return AcaoProposta(tipo="agua.registrar", argumentos={"amount": copos},
                        texto=f"Registrar {copos} {plural} de água ({copos * ML_POR_COPO} ml).")


def _refeicao(item: Dict[str, Any], refeicoes: Dict[str, str]) -> Optional[AcaoProposta]:
    meal_id, status = str(item.get("refeicao_id") or "").strip(), item.get("status")
    if not _de_hoje(item) or meal_id not in refeicoes or not isinstance(status, str) or status not in STATUS_REFEICAO:
        return None
    return AcaoProposta(tipo="refeicao.registrar", argumentos={"mealId": meal_id, "status": status},
                        texto=f"Marcar “{refeicoes[meal_id]}” de hoje como {STATUS_REFEICAO[status]}.")


def validar_acoes(bruto: Any, hoje: Optional[dt.date], refeicoes: Dict[str, str],
                  mascarados: Optional[Dict[str, List[str]]] = None) -> List[AcaoProposta]:
    """Confere a saída do LLM; o que estiver fora do formato é descartado. `mascarados` traz os valores
    que a máscara de dados pessoais tirou da mensagem, para voltarem ao rótulo da tarefa."""
    itens = bruto.get("acoes") if isinstance(bruto, dict) else None
    acoes: List[AcaoProposta] = []
    vistas = set()
    for item in itens if isinstance(itens, list) else []:
        if not isinstance(item, dict):
            continue
        tipo = item.get("tipo")
        try:
            if tipo == "tarefa.criar":
                acao = _tarefa(item, hoje, mascarados)
            elif tipo == "agua.registrar":
                acao = _agua(item)
            elif tipo == "refeicao.registrar":
                acao = _refeicao(item, refeicoes)
            else:
                acao = None
        except (TypeError, ValueError, OverflowError):  # tipo inesperado que escapou das conferências
            acao = None
        chave = acao and (acao.tipo, json.dumps(acao.argumentos, sort_keys=True))
        if acao is not None and chave not in vistas:
            vistas.add(chave)
            acoes.append(acao)
    return acoes[:MAXIMO_DE_ACOES]


def _refeicoes_do_plano(refeicoes: Sequence[Any]) -> Dict[str, str]:
    """Id e nome das refeições do plano, sem as que disparam o portão de prompt injection."""
    plano: Dict[str, str] = {}
    for r in refeicoes:
        meal_id, nome = str(getattr(r, "id", "") or "").strip(), str(getattr(r, "nome", "") or "").strip()
        if meal_id and nome and not has_prompt_injection(meal_id) and not has_prompt_injection(nome):
            plano[meal_id] = nome
    return plano


def propor_acoes(mensagem: str, contexto: Any, llm: Optional[LLMJson],
                 registro: Optional[bool] = None) -> List[AcaoProposta]:
    """As ações da mensagem, já conferidas. `contexto` é o `ContextoDoApp` do pedido (ou None).

    O LLM das ações só é chamado se a reescrita marcou o pedido de registro (`registro`) ou se o
    pré-filtro por vocabulário disparou (segundo ciclo da #180)."""
    if llm is None or not (registro or pode_ter_acao(mensagem)):
        return []
    hoje = _data_local(getattr(contexto, "data_local", None))
    nutricao = getattr(contexto, "nutricao", None)
    refeicoes = _refeicoes_do_plano(getattr(nutricao, "refeicoes", None) or [])
    mascarada, mascarados = mascarar_guardando(mensagem)
    entrada = {
        "mensagem": mascarada,
        "calendario": calendario(hoje),
        "refeicoes_do_plano": [{"id": i, "nome": n} for i, n in refeicoes.items()],
    }
    # Só os tipos das ações vão ao Langfuse: a generation desta chamada (Ollama ou reserva do Groq) sai sem
    # entrada nem saída, mesmo com o consentimento do texto (revisão do #235).
    marca = definir_texto_permitido(False)
    try:
        bruto = llm(SISTEMA_ACOES, json.dumps(entrada, ensure_ascii=False))
    except Exception:  # LLM fora ou tempo esgotado: sem ações, a resposta segue igual
        return []
    finally:
        restaurar_texto_permitido(marca)
    try:
        return validar_acoes(bruto, hoje, refeicoes, mascarados)
    except Exception:  # noqa: BLE001 - saída inesperada do LLM nunca derruba a resposta do chat
        return []
