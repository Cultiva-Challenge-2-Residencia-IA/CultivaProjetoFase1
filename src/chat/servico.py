"""Serviço do Chat geral e dos Chats de área (issue #99, ADR 0005).

Para cada mensagem:

1. **Portões** (iguais nos três chats): risco (RF-IA03, léxico e a camada LLM opcional), sinal de
   alerta e prompt injection. Encerram com mensagem fixa, sem Agente de área.
2. **Histórico:** a Conversa atual e, no Chat geral, também os Chats de área do mesmo Usuário.
3. **Reescrita** (`src/orquestrador/reescrita.py`): com o LLM, pergunta completa, Subperguntas por
   área e trecho hipotético; sem LLM, a mensagem e as regras.
4. **Roteamento:** as regras decidem sempre que alguma área tem termo (uma ou as duas); sem termo,
   decide o LLM (área, as duas ou fora das áreas); sem termo e sem LLM, o Agente de Nutrição, que dá
   o "não sei" fora do domínio, como antes.
5. **Agentes de área:** cada um recebe a sua Subpergunta, o trecho hipotético como consulta extra e
   só o Histórico da área dele (RF-IA09). Um Chat de área responde só a parte da sua área e indica o
   chat certo para o resto (RF-IA06).
6. **Sincronizador** (Chat geral com duas áreas): resposta única cruzada, ou lado a lado.

Cada resposta leva o tempo de cada etapa em segundos (`tempos`; issue #107). Com duas áreas, os
Agentes rodam em paralelo quando `CULTIVA_AGENTES_EM_PARALELO` está ligado.
"""

from concurrent.futures import ThreadPoolExecutor
import contextvars
from datetime import datetime, timezone
import hashlib
from dataclasses import replace
import inspect
import logging
import re
import time
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Protocol, Sequence, Tuple

from pydantic import BaseModel, Field

from src.chat.fatos import FatosSQLite
from src.chat.lacunas import LacunasSQLite
from src.agent.contexto_externo import ESCOLHEU_EXTERNO, LIMITE_EXTERNO
from src.agent.llm_client import EXIGE_LLM
from src.config import (ACOES_PROPOSTAS, AGENTES_EM_PARALELO, FALTA_O_PLANO_NO_RELATO, REESCRITA_DESCARTA_TROCADA,
                        SEGUNDA_BUSCA_ANTES_DO_NAO_SEI, CONSULTA_INGLES_SAUDE_FISICA, FATOS_ESCOLHA, FATOS_PRAZO_DIAS, FATOS_RESTRICAO_SEMPRE_NUTRICAO,
                        HYDE_NA_BUSCA, HYDE_NA_BUSCA_SAUDE_FISICA,
                        INTENCAO_LLM, JANELA_HISTORICO, JANELA_HISTORICO_EXTERNO, ORCAMENTO_HISTORICO_TOKENS_EXTERNO, MEMORIA_PADRAO, ORCAMENTO_HISTORICO_TOKENS, REDACAO_LLM, REGISTRO_LACUNAS,
                        SUBPERGUNTA_NA_BUSCA_ESTUDOS, SUBPERGUNTA_NA_BUSCA_NUTRICAO,
                        SUBPERGUNTA_NA_BUSCA_SAUDE_FISICA, TOP_K_FINAL)
from src.agent.estado_ollama import estado_por_mensagem, marcar_fora
from src.agent.guardrails import LAW_8234_COMPLIANCE_NOTICE
from src.agents.estudos.guardrail import AVISO_ESTUDOS_SAUDE, AVISO_INTEGRIDADE_ACADEMICA
from src.agents.fisica.guardrail import AVISO_LEI_9696
from src.guardrails.injection import MENSAGEM_INJECAO, has_prompt_injection
from src.guardrails.pii import mascarar_dados_pessoais
from src.guardrails.portoes import avaliar_portoes_de_saude
from src.models.schemas import ConsultantResponse
from src.observabilidade import (
    atributos_do_trace,
    definir_texto_permitido,
    observacao,
    ocultar_contexto_app,
    ocultar_fatos,
    restaurar_texto_permitido,
    texto_do_chat_permitido,
    texto_permitido,
)
from src.orquestrador.acoes import AcaoProposta, propor_acoes
from src.orquestrador.contexto_app import ContextoDoApp, projetar_para_area
from src.orquestrador.registros import AREAS as AREAS_DOS_REGISTROS, MARCA_ORGANIZACAO, MARCA_REGISTROS, responder_registros
from src.orquestrador.conversa import resposta_social, resposta_social_valida, tipo_social
from src.orquestrador.fatos import (CATEGORIA_CONDICAO_SAUDE, FatoDoUsuario, candidatos_em_texto, com_restricoes,
                                    escolhidos, extrair_fatos, fato_seguro)
from src.orquestrador.liberacao import MENSAGEM_SEM_LIBERACAO, barrar_liberacao
from src.orquestrador.redator import AVISO_SEM_RESPOSTA_DIRETA, encaminhamento, esclarecimento_valido, redigir
from src.orquestrador.reescrita import (INSTRUCAO_FATOS_V2, INTENCOES_DE_CONTEUDO, MARCA_MENSAGEM_FIXA, LLMJson,
                                           Mensagem, Subpergunta, escolher_fatos, reescrever)
from src.orquestrador.restricao import CATEGORIA_RESTRICAO, mensagem_fixa, revisar_restricao
from src.orquestrador.roteamento import AREA_ESTUDOS, AREA_NUTRICAO, AREA_SAUDE_FISICA, AREAS, rotear_por_regras
from src.orquestrador.sincronizador import NOMES_DAS_AREAS, RespostaDeArea, sincronizar
from src.rag.abstencao import MENSAGEM_NAO_SEI
from src.rag.relevancia import INDICACAO_DO_PROFISSIONAL, PROFISSIONAL_POR_AREA
from src.retrieval.busca_saude_fisica import (BuscaSaudeFisica, SO_CONSULTAS_EXTRAS, consulta_de_recomendacao,
                                              pergunta_da_busca)
from src.rag.verificador.citacoes import (
    FRASE_SEM_BASE,
    MARCADOR,
    _SOBRESCRITOS,
    citacoes_do_texto,
    dividir_frases,
    em_notas,
    nota,
    numeracao_das_notas,
)
from src.retrieval.hybrid_retriever import normalize_text
from src.retrieval.taco_tool import CABECALHO_DADOS_TACO

logger = logging.getLogger(__name__)

CHAT_GERAL = "geral"
CHATS = (CHAT_GERAL,) + AREAS

MENSAGEM_FORA_DAS_AREAS = (
    "Não consigo ajudar com essa pergunta. O CULTIVA responde sobre Nutrição, Saúde Física e Estudos, "
    "sempre com base em fontes verificadas."
)
# Pedido só de registro, fora das áreas ("me lembra de pagar a conta amanhã"): com ação proposta, a
# recusa daria a entender que nada foi feito; o texto apresenta o cartão da ação (#180).
RESPOSTA_COM_REGISTROS_GUARDADA = "Respondi com os seus registros do App."
TIPOS_DE_ROTINA = ("registros", "organizacao")
TEXTO_SO_ACOES = "Posso anotar isso para você no app. Confira abaixo e confirme se estiver certo."
# Mensagem que, além de pedir um registro, também pergunta algo: a resposta dos agentes continua.
_PEDE_INFORMACAO = re.compile(
    r"\?|\b(me (diga|diz|explica|explique|fala|fale|conta|conte)|quero saber|queria saber|qual|quais|quanto|quanta|"
    r"como (eu )?(posso|devo|faco|fazer)|o que|posso|devo)\b")
_CONTA_REFEICAO = re.compile(
    r"\b(comi|almocei|jantei|lanchei|merendei|pulei|nao comi|deixei de comer|substitui|troquei)\b"
    r".*\b(cafe|almoco|jantar|janta|lanche|ceia|refeicao)\b|\b(almocei|jantei|lanchei|merendei)\b")
FALTA_O_PLANO = (
    "Para registrar uma refeição, preciso do seu plano alimentar. Crie o plano no agente de Nutrição e ative "
    '"Compartilhar plano e registros de Nutrição" em Perfil > Dados e privacidade.'
)
# Palavras que não dizem o assunto, para comparar a mensagem com a pergunta reescrita.
_PALAVRAS_SEM_ASSUNTO = frozenset(
    "agora ainda como com para pra pelo pela isso essa esse este esta aquilo mais menos muito muita pouco "
    "posso pode poderia fazer faco quero queria seria sobre entao tambem porque quando onde qual quais quanto "
    "quanta vezes devo deve meu minha seus suas voce estou esta tenho tem faz fica algum alguma".split())
_CONTINUACAO = re.compile(r"\s*(e|mas|ou|entao)\b")


def pede_informacao(mensagem: str) -> bool:
    return bool(_PEDE_INFORMACAO.search(normalize_text(mensagem)) or "?" in mensagem)


def conta_refeicao_sem_plano(mensagem: str, contexto: Optional[ContextoDoApp]) -> bool:
    """A pessoa conta o que fez com uma refeição, e o pedido não traz o plano para registrar."""
    plano = contexto.nutricao.refeicoes if contexto is not None and contexto.nutricao is not None else []
    return not plano and bool(_CONTA_REFEICAO.search(normalize_text(mensagem)))


def _radicais(texto: str) -> set:
    return {p[:5] for p in re.findall(r"\w+", normalize_text(texto))
            if len(p) >= 4 and p not in _PALAVRAS_SEM_ASSUNTO}


def reescrita_trocou_a_pergunta(mensagem: str, reescrita: str) -> bool:
    """A mensagem tem assunto próprio e nada dele aparece na pergunta reescrita: o LLM repetiu a anterior.
    Continuação ("e quais evitar?") e mensagem com uma palavra só de assunto ficam com a reescrita."""
    da_pessoa = _radicais(mensagem)
    if len(da_pessoa) < 2 or _CONTINUACAO.match(normalize_text(mensagem)):
        return False
    return not da_pessoa & _radicais(reescrita)


# Nota legal fixa de cada área (RN02): quando está no texto, o profissional já foi indicado (issue #219).
NOTA_LEGAL_POR_AREA = {
    AREA_NUTRICAO: LAW_8234_COMPLIANCE_NOTICE,
    AREA_SAUDE_FISICA: AVISO_LEI_9696,
    AREA_ESTUDOS: AVISO_ESTUDOS_SAUDE,
}
# Pedido individual com condição de saúde (issue #129): o encaminhamento entra por código.
ENCAMINHAMENTO_CONDICAO = (
    "Como você citou uma condição de saúde, converse com um profissional de saúde antes de mudar sua "
    "alimentação ou seus exercícios."
)


def encaminhamento_condicao(areas: Sequence[str]) -> str:
    """Mantém o texto padrão em Nutrição/Saúde Física (issue #129) e usa variante própria em Estudos."""
    if AREA_ESTUDOS not in areas:
        return ENCAMINHAMENTO_CONDICAO
    if list(areas) == [AREA_ESTUDOS]:
        return (
            "Como você citou uma condição de saúde, converse com um profissional de saúde antes de mudar "
            "sua rotina de estudos."
        )
    return (
        "Como você citou uma condição de saúde, converse com um profissional de saúde antes de mudar sua "
        "alimentação, seus exercícios ou sua rotina de estudos."
    )


# Pedido vago (intenção `precisa_contexto`) sem pergunta de esclarecimento válida da reescrita.
ESCLARECIMENTO_PADRAO = "Pode me contar um pouco mais sobre o que você quer saber?"
# Pedido vago pela segunda vez no Chat geral, ainda sem área: pede a área em vez de recusar.
ESCLARECIMENTO_DA_AREA = (
    "Ainda não entendi se a sua dúvida é sobre alimentação, atividade física ou estudos. Pode me dizer "
    "qual dessas áreas, ou mandar a pergunta com mais detalhes?"
)
# Reserva por código do encaminhamento (issue #129): condição de saúde citada em primeira pessoa, mesmo
# que o rótulo do LLM não seja `pedido_individual_com_condicao`. Léxico curto, só para o encaminhamento.
_CONDICAO_DE_SAUDE = re.compile(
    r"\b(diabet\w*|hipertens\w*|press[aã]o\s+alta|gr[aá]vida|gravidez|gesta[cç][aã]o|gestante|"
    r"doen[cç]a\s+(renal|nos\s+rins|dos\s+rins)|insufici[eê]ncia\s+renal|cirurgia|operad[oa]|c[aâ]ncer|"
    r"les[aã]o|lesionad[oa]|card[ií]ac\w*|colesterol\s+alto)\b", re.IGNORECASE)
_PRIMEIRA_PESSOA = re.compile(r"\b(eu|tenho|tive|estou|to|tô|sou|fiz|minha|meu|me)\b", re.IGNORECASE)
# Sinal de pergunta, para a salvaguarda das intenções social e sobre o assistente.
_PERGUNTA = re.compile(r"\?|\b(quanto|quantos|quantas|qual|quais|como|posso|devo|pode|o\s+que|por\s*que|"
                       r"quando|onde|vale\s+a\s+pena|faz\s+bem|faz\s+mal)\b", re.IGNORECASE)


def condicao_em_primeira_pessoa(mensagem: str) -> bool:
    return bool(_CONDICAO_DE_SAUDE.search(mensagem) and _PRIMEIRA_PESSOA.search(mensagem))
MENSAGEM_ESTUDOS = (
    "A área de Estudos ainda não tem agente no CULTIVA. Por enquanto, eu respondo sobre Nutrição e "
    "Saúde Física, sempre com base em fontes verificadas."
)


def mensagem_outra_area(area: str, *extras: str) -> str:
    outras = [area, *extras]
    if len(outras) == 1:
        nome = NOMES_DAS_AREAS[outras[0]]
        return (f"Essa parte da pergunta é da área de {nome}. Pergunte no chat de {nome} ou no chat geral, "
                "que reúne as áreas.")
    nomes = ", ".join(NOMES_DAS_AREAS[a] for a in outras[:-1]) + f" e {NOMES_DAS_AREAS[outras[-1]]}"
    return (f"Essa parte da pergunta é das áreas de {nomes}. Pergunte na aba correspondente ou no chat geral, "
            "que reúne as áreas.")


class AgenteDeArea(Protocol):
    def responder(self, pergunta: str, top_k: int, consultas_extras: List[str],
                  historico: List[Mensagem], fatos: Sequence[FatoDoUsuario] = (),
                  contexto_app: Optional[Mapping[str, Any]] = None) -> ConsultantResponse: ...


class RespostaDoChat(BaseModel):
    chat: str
    conversa_id: str
    # "risco", "alerta", "prompt_injection", "fora_das_areas", "outra_area", "agente", "sincronizada"
    # "registros" ou "organizacao" (assistente de rotina com os registros do App, sem Trechos)
    tipo: str
    texto: str  # para exibir: citações como notas (¹ ²) no fim de cada parágrafo
    texto_com_marcadores: str = ""  # o mesmo texto com os [T#] em cada frase, para auditoria (RN04)
    areas: List[str] = Field(default_factory=list)
    respostas: Dict[str, ConsultantResponse] = Field(default_factory=dict)
    modo_sincronizacao: Optional[str] = None
    citacoes: List[str] = Field(default_factory=list)
    redirecionamento: Optional[str] = None
    reescrita: Optional[str] = None  # origem da reescrita: "llm" ou "regras"
    # Fatos do Usuário entregues aos agentes nesta resposta (transparência, issue #112).
    fatos_usados: List[dict] = Field(default_factory=list)
    # Redação final (issue #104): "aceita", "recusada" (ficou o texto checado de antes) ou None.
    redacao: Optional[str] = None
    # Texto checado antes da redação, com os marcadores (auditoria e medição da #104); None sem redação aceita.
    texto_antes_da_redacao: Optional[str] = None
    # Por que o Sincronizador deixou lado a lado (issue #107); None quando integrou ou não houve duas áreas.
    motivo_sincronizacao: Optional[str] = None
    detalhes_sincronizacao: List[str] = Field(default_factory=list)  # o que a checagem apontou
    # Segundos por etapa (issue #107): "portoes", "roteamento", "agentes", "agente_<área>",
    # "sincronizador" e "total".
    tempos: Dict[str, float] = Field(default_factory=dict)
    # Intenção da mensagem dada pela reescrita (issue #129); None pelas regras.
    intencao: Optional[str] = None
    # Nomes dos campos do Contexto do App entregues por área (issue #179; nunca os valores).
    contexto_campos_entregues: Dict[str, List[str]] = Field(default_factory=dict)
    # Ações propostas (issue #180): o App mostra cada uma e só grava depois da confirmação do Usuário.
    acoes: List[AcaoProposta] = Field(default_factory=list)


def _chave_da_frase(frase: str) -> str:
    """Só as palavras: marcador, pontuação e espaços não distinguem uma frase repetida ("frase [T1]."
    e "frase." são a mesma)."""
    return " ".join(re.findall(r"\w+", MARCADOR.sub(" ", frase))).casefold()


# Frase que repete o que já foi dito, com outras palavras: sobreposição das palavras de conteúdo (radicais de 5
# letras) com uma frase anterior. É aproximada e só pega a repetição quase literal; a causa principal é tratada na
# instrução do modelo (regra 7 de src/agent/llm_client.py).
LIMIAR_DE_FRASE_PARECIDA = 0.6
MINIMO_DE_PALAVRAS_PARA_COMPARAR = 5
_PALAVRAS_VAZIAS = {"para", "como", "pela", "pelo", "pelos", "pelas", "essa", "esse", "esta", "este", "isso", "mais",
                    "muito", "entre", "sobre", "sendo", "ainda", "quando", "também", "porque", "deve", "devem"}


def _radicais_da_frase(frase: str) -> frozenset:
    palavras = re.findall(r"\w+", normalize_text(MARCADOR.sub(" ", frase)))
    return frozenset(p[:5] for p in palavras if len(p) >= 4 and p not in _PALAVRAS_VAZIAS)


def _repete_frase_anterior(radicais: frozenset, anteriores: List[frozenset]) -> bool:
    if len(radicais) < MINIMO_DE_PALAVRAS_PARA_COMPARAR:
        return False
    for outra in anteriores:
        if len(outra) >= MINIMO_DE_PALAVRAS_PARA_COMPARAR:
            if len(radicais & outra) / min(len(radicais), len(outra)) >= LIMIAR_DE_FRASE_PARECIDA:
                return True
    return False


MARCA_ESCLARECIMENTO = "esclarecimento"  # nas áreas da mensagem do assistente, no Histórico


# Síntese extrativa depois de uma falha do LLM: com fontes em inglês (artigos de Saúde Física), o
# texto copiado sairia em inglês. No chat, a pessoa recebe este aviso. Com a falha, não se sabe se os
# Trechos tratam da pergunta, então o aviso não afirma nada sobre as fontes nem as cita (issue #132: na
# régua, "grávida pode comer sushi?", sem cobertura no corpus, recebia "as fontes que tratam da sua
# pergunta estão listadas abaixo"). A falha fica no `fundamentacao_status` e no trace.
STATUS_EXTRATIVA_APOS_FALHA = {"extrativa_apos_falha_do_llm", "extrativa_apos_citacao_invalida"}
MENSAGEM_SEM_RESPOSTA_EM_PORTUGUES = (
    "Não consegui montar uma resposta confiável agora. Tente de novo em instantes. Se a dúvida for sobre "
    "o seu caso, um profissional de saúde pode orientar você.")
_PALAVRAS_PT = {"de", "que", "para", "com", "não", "uma", "do", "da", "dos", "das", "em", "por", "mais",
                "é", "são", "ou", "pode", "como", "ao", "na", "no"}
_PALAVRAS_EN = {"the", "and", "of", "to", "is", "that", "with", "are", "be", "can", "may", "this", "for",
                "in", "on", "was", "were", "it", "as", "by"}


def parece_ingles(texto: str) -> bool:
    """Heurística por palavras funcionais: mais palavras típicas do inglês que do português."""
    palavras = re.findall(r"[a-zà-ú]+", texto.lower())
    ingles = sum(p in _PALAVRAS_EN for p in palavras)
    portugues = sum(p in _PALAVRAS_PT for p in palavras)
    return ingles > portugues


def e_nao_sei(resposta: ConsultantResponse) -> bool:
    """O Agente de área não respondeu: "não sei", lacuna de relevância ou o LLM disse que não há base."""
    return bool(resposta.abstencao) or resposta.fundamentacao_status in ("llm_sem_base", "lacuna_de_relevancia")


def _so_grafo(frase: str) -> bool:
    """Frase que só o grafo causal sustenta, sem Trecho (issue #133): no chat, ela sai. O grafo é derivado
    pelo sistema, não é uma fonte que a pessoa possa conferir, e foi a causa citada da queda de
    fidelidade no `test` da régua (#118): "3 a 5 g/dia [GRAFO]", "tapioca para quem tem diabetes"."""
    marcadores = MARCADOR.findall(frase)
    return "GRAFO" in marcadores and not any(m.startswith("T") and m[1:].isdigit() for m in marcadores)


# Início do bloco com os caminhos do grafo causal (`traverse_for_query` em src/retrieval/graph_engine.py).
CABECALHO_CAMINHOS_DO_GRAFO = "CAMINHOS DO GRAFO CAUSAL DE 4 CAMADAS"


def _sem_bloco_do_grafo(campo: str) -> str:
    """Tira do campo o bloco cru com os caminhos do grafo causal (issue #133).

    A síntese extrativa acrescenta esse bloco no fim do mecanismo, e a mistura com a resposta do LLM o
    põe entre parênteses depois do mecanismo do LLM: sem marcador [GRAFO], ele escapava de `_so_grafo`
    e chegava ao chat com doses ("3g a 5g/dia") e temas sem relação com a pergunta.
    """
    inicio = campo.find(CABECALHO_CAMINHOS_DO_GRAFO)
    if inicio < 0:
        return campo
    antes = campo[:inicio].rstrip()
    if campo.rstrip().endswith(")") and antes.count("(") > antes.count(")"):
        antes += ")"  # fecha o parêntese da mistura, que terminava depois do bloco
    return antes


# Dados da TACO no chat (issue #199): o bloco cru da síntese (`CABECALHO_DADOS_TACO`, com "Energia: 242.71
# kcal | Fibra: None g | ...") vira um parágrafo legível, posto depois da redação final, para que o LLM
# não o reescreva nem o corte. A revisão do PR #141 decidiu que os valores aparecem, com a fonte.
TITULO_DADOS_TACO = "Valores da Tabela TACO, por 100 g"
FONTE_TACO_NO_CHAT = "Tabela Brasileira de Composição de Alimentos (TACO), 4ª edição — NEPA/Unicamp"
_BLOCO_TACO = re.compile(re.escape(CABECALHO_DADOS_TACO) + r"[^\n]*(?:\n- [^\n]*)*")
_ALIMENTO_TACO = re.compile(r"^- (?P<nome>.+?)(?: \[[^\]]*\])?: (?P<valores>\S.*)$")
_VALOR_TACO = re.compile(r"^(?P<nome>[^:(]+?)(?: \((?P<unidade>[^)]+)\))?: (?P<valor>\S+)(?: (?P<sufixo>\S+))?$")


def _numero_br(valor: str) -> Optional[str]:
    """242.71 -> "242,7"; 0.37 -> "0,37"; None ou texto -> None."""
    try:
        numero = float(valor)
    except ValueError:
        return None
    texto = f"{numero:.{1 if abs(numero) >= 10 else 2}f}".rstrip("0").rstrip(".")
    return texto.replace(".", ",")


def _sem_bloco_da_taco(campo: str) -> str:
    return _BLOCO_TACO.sub("", campo).strip()


def dados_da_taco_legiveis(campo: str) -> str:
    """Parágrafo legível com os dados do bloco cru da TACO; vazio sem o bloco (issue #199)."""
    bloco = _BLOCO_TACO.search(campo or "")
    if not bloco:
        return ""
    linhas = []
    for linha in bloco.group(0).splitlines()[1:]:
        alimento = _ALIMENTO_TACO.match(linha.strip())
        if not alimento:
            continue
        valores = []
        for parte in alimento.group("valores").split(" | "):
            v = _VALOR_TACO.match(parte.strip())
            numero = _numero_br(v.group("valor")) if v else None
            if numero is None:
                continue
            unidade = v.group("unidade") or v.group("sufixo") or ""
            nome = v.group("nome").strip()
            if nome.lower() == "energia":
                valores.append(f"{numero} {unidade}".strip())
            else:
                valores.append(f"{nome[:1].lower()}{nome[1:]} {numero} {unidade}".strip())
        if valores:
            linhas.append(f"- {alimento.group('nome')}: {'; '.join(valores)}")
    return f"{TITULO_DADOS_TACO}:\n" + "\n".join(linhas) if linhas else ""


def dados_da_taco_da_resposta(resposta: ConsultantResponse) -> str:
    for campo in (resposta.evidence_summary, resposta.physiological_mechanism, resposta.protocol_findings):
        legivel = dados_da_taco_legiveis(campo or "")
        if legivel:
            return legivel
    return ""


def com_indicacao_do_profissional(texto: str, areas: Sequence[str]) -> str:
    """Sem resposta direta (issue #203): a redação começa pelo aviso, e o fim indica o profissional da área,
    como a mensagem de lacuna. Não repete a indicação que o texto já traz (a nota legal, por exemplo)."""
    if not texto.startswith(AVISO_SEM_RESPOSTA_DIRETA):
        return texto
    # A nota legal da área já indica o profissional, com outra redação ("um(a) nutricionista"): sem
    # isto, o fim repetia a indicação logo depois da nota (issue #219).
    profissionais = [PROFISSIONAL_POR_AREA[a] for a in areas
                     if a in PROFISSIONAL_POR_AREA
                     and NOTA_LEGAL_POR_AREA.get(a, "\0") not in texto
                     and not (a == AREA_ESTUDOS and AVISO_INTEGRIDADE_ACADEMICA in texto)]
    profissionais = [p for n, p in enumerate(profissionais) if p not in profissionais[:n]]
    if not profissionais or all(p in texto for p in profissionais):
        return texto
    return f"{texto}\n\nPara uma orientação para o seu caso, procure {' ou '.join(profissionais)}."


def _so_frases_do_grafo(resposta: ConsultantResponse) -> bool:
    """O texto do chat virou o "não sei" porque só havia frases do grafo, sem Trecho (issue #133)."""
    return texto_da_resposta(resposta, com_nota_legal=False) == MENSAGEM_NAO_SEI and not resposta.abstencao


def citacoes_da_taco(texto: str, respostas: Iterable[ConsultantResponse]) -> List[str]:
    """Fonte da TACO quando o texto exibido usa a tabela, pelo marcador [TACO] ou pelo bloco com os dados,
    que a síntese acrescenta sem marcador (RN04, issue #133). Vale para uma área e para duas."""
    if "[TACO]" not in texto and TITULO_DADOS_TACO not in texto and CABECALHO_DADOS_TACO not in texto:
        return []
    # Nome legível, sem o identificador interno `[TACO_4ED_UNICAMP]` (issue #199).
    if any(c.startswith("[TACO_") for resposta in respostas for c in resposta.citations):
        return [FONTE_TACO_NO_CHAT]
    return []


def texto_da_resposta(resposta: ConsultantResponse, com_nota_legal: bool = True, com_taco: bool = True) -> str:
    """Texto do Agente de área, com os marcadores [T#], sem a frase fixa de campo sem base.

    Os três campos da síntese podem repetir frases (a síntese extrativa usa os mesmos Trechos no
    resumo, no mecanismo e nos protocolos): cada frase aparece uma vez só.

    Os dados da TACO vêm num parágrafo legível depois do texto (`com_taco`); sem eles, o corpo vai à
    redação final, e o chat os acrescenta depois (issue #199).
    """
    taco = dados_da_taco_da_resposta(resposta)
    vistas: set = set()
    anteriores: List[frozenset] = []
    paragrafos = []
    for campo in (resposta.evidence_summary, resposta.physiological_mechanism, resposta.protocol_findings):
        campo = _sem_bloco_do_grafo(_sem_bloco_da_taco(campo or ""))
        if not campo.strip() or campo.strip() in (FRASE_SEM_BASE, "()"):
            continue
        for bloco in campo.strip().split("\n\n"):
            # Frase a frase: a repetição pode estar dentro do próprio bloco (o LLM repete uma frase
            # no mesmo item), e não só entre campos.
            novas = []
            for frase in dividir_frases(bloco):
                if _so_grafo(frase):
                    continue
                chave = _chave_da_frase(frase)
                radicais = _radicais_da_frase(frase)
                if chave and chave not in vistas and not _repete_frase_anterior(radicais, anteriores):
                    vistas.add(chave)
                    anteriores.append(radicais)
                    novas.append(frase)
            if novas:
                paragrafos.append(" ".join(novas))
    texto = "\n\n".join(paragrafos)
    if (not texto and not taco and resposta.evidence_summary
            and resposta.evidence_summary.strip() not in ("", FRASE_SEM_BASE)):
        texto = MENSAGEM_NAO_SEI  # só havia frases do grafo, sem Trecho (issue #133)
    if resposta.fundamentacao_status in STATUS_EXTRATIVA_APOS_FALHA and parece_ingles(texto):
        texto = MENSAGEM_SEM_RESPOSTA_EM_PORTUGUES
    elif com_taco and taco:
        texto = f"{texto}\n\n{taco}" if texto else taco
    # Pedido individual (Lei 8.234/1991 ou 9.696/1998): a nota curta vem no fim (issue #118).
    if (com_nota_legal and resposta.guardrail_triggered and resposta.legal_compliance_notice
            and not resposta.prompt_injection_detected):
        # A nota já indica o profissional: a indicação do fim da mensagem de lacuna sai (issue #219).
        paragrafos_finais = texto.split("\n\n")
        if len(paragrafos_finais) > 1 and paragrafos_finais[-1].startswith(INDICACAO_DO_PROFISSIONAL):
            texto = "\n\n".join(paragrafos_finais[:-1])
        return f"{texto}\n\n{resposta.legal_compliance_notice}" if texto else resposta.legal_compliance_notice
    return texto


# Reexportadas de src.rag.verificador.citacoes (mantidas aqui para compatibilidade com callers existentes).
_SOBRESCRITOS = _SOBRESCRITOS
nota = nota
numeracao_das_notas = numeracao_das_notas
em_notas = em_notas
citacoes_do_texto = citacoes_do_texto


class ConversaDeOutroUsuario(PermissionError):
    """O `conversa_id` já pertence a outro Usuário (issue #108; a API responde 403)."""


class MemoriaNaoConsentida(Exception):
    """Perfil do onboarding exige consentimento de memória ativo (issue #179, ADR 0005)."""


FRASES_DA_RESPOSTA_NO_HISTORICO = 2


def tokens_estimados(texto: str) -> int:
    """Estimativa de tokens (cerca de 4 caracteres por token em português), sem tokenizador do modelo."""
    return (len(texto) + 3) // 4


def encurtar_resposta(texto: str) -> str:
    """Resposta do assistente no Histórico: as primeiras frases, sem marcadores de citação.

    O que o modelo precisa para entender a continuação é o assunto, não a evidência inteira.
    """
    limpo = " ".join(MARCADOR.sub("", texto).split())
    return " ".join(dividir_frases(limpo)[:FRASES_DA_RESPOSTA_NO_HISTORICO]) or limpo


def no_orcamento(mensagens: Sequence[Mensagem], orcamento: int) -> List[Mensagem]:
    """As mensagens mais recentes que cabem no orçamento de tokens, na ordem original."""
    escolhidas: List[Mensagem] = []
    usados = 0
    for m in reversed(list(mensagens)):
        texto = encurtar_resposta(m.texto) if m.papel == "assistente" else m.texto
        custo = tokens_estimados(texto)
        if usados + custo > orcamento:
            if not escolhidas:
                # A mensagem mais recente sozinha passa do orçamento (texto colado): entra cortada,
                # para a continuação não perder o contexto.
                escolhidas.append(Mensagem(m.papel, texto[: orcamento * 4], m.area, list(m.areas)))
            break
        usados += custo
        escolhidas.append(Mensagem(m.papel, texto, m.area, list(m.areas)))
    return list(reversed(escolhidas))


def _id_anonimo(usuario_id: str) -> str:
    return hashlib.sha256(usuario_id.encode("utf-8")).hexdigest()[:16]


class ServicoDeChat:
    def __init__(
        self,
        agentes: Mapping[str, AgenteDeArea],
        historico,
        llm: Optional[LLMJson] = None,
        risco_llm=None,
        janela: int = JANELA_HISTORICO,
        orcamento_historico: int = ORCAMENTO_HISTORICO_TOKENS,
        reescrita_com_llm: bool = True,
        hyde_na_busca: bool = HYDE_NA_BUSCA,
        fatos: Optional[FatosSQLite] = None,
        executar_em_segundo_plano: Optional[Callable[[Callable[[], None]], None]] = None,
        relogio: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        prazo_fatos_dias: int = FATOS_PRAZO_DIAS,
        memoria_padrao: str = MEMORIA_PADRAO,
        redacao: bool = REDACAO_LLM,
        hyde_na_busca_saude_fisica: bool = HYDE_NA_BUSCA_SAUDE_FISICA,
        agentes_em_paralelo: bool = AGENTES_EM_PARALELO,
        lacunas: Optional[LacunasSQLite] = None,
        registro_de_lacunas: bool = REGISTRO_LACUNAS,
        subpergunta_na_busca: Optional[Dict[str, bool]] = None,
        consulta_ingles_saude_fisica: bool = CONSULTA_INGLES_SAUDE_FISICA,
        intencao: bool = INTENCAO_LLM,
        exigir_llm: bool = False,
        restricao_sempre_nutricao: bool = FATOS_RESTRICAO_SEMPRE_NUTRICAO,
        fatos_escolha: str = FATOS_ESCOLHA,
        acoes_propostas: bool = ACOES_PROPOSTAS,
    ) -> None:
        self.agentes = dict(agentes)
        # Salvaguarda da issue #214 (desligada): restrição alimentar sempre vai ao Agente de Nutrição.
        self.restricao_sempre_nutricao = restricao_sempre_nutricao
        # Quem escolhe os fatos de cada Subpergunta (issue #225; CULTIVA_FATOS_ESCOLHA).
        self.fatos_escolha = fatos_escolha
        # Produto: sem LLM o chat não responde com a síntese extrativa, que quase nunca responde à pergunta
        # (levanta IaIndisponivel). Desligado nos testes e na avaliação, que medem a extrativa.
        self.exigir_llm = exigir_llm
        # Intenção na reescrita (issue #129): o LLM decide a rota; as regras ficam de reserva.
        self.intencao = intencao
        # Ações propostas (issue #180): só depois dos Portões; sem LLM, nenhuma.
        self.acoes_propostas = acoes_propostas
        self.historico = historico
        self.llm = llm
        # A reescrita só usa o LLM se a medição permitir (CULTIVA_REESCRITA_LLM); o Sincronizador usa sempre.
        self.reescrita_com_llm = reescrita_com_llm
        # Trecho hipotético como consulta extra na busca das duas áreas: desligado por padrão (medição do
        # dev da #99, que piorou Nutrição).
        self.hyde_na_busca = hyde_na_busca
        # Subpergunta da reescrita como consulta extra, por área (issue #138; CULTIVA_SUBPERGUNTA_NA_BUSCA_*).
        self.subpergunta_na_busca = dict(subpergunta_na_busca) if subpergunta_na_busca is not None else {
            AREA_NUTRICAO: SUBPERGUNTA_NA_BUSCA_NUTRICAO,
            AREA_SAUDE_FISICA: SUBPERGUNTA_NA_BUSCA_SAUDE_FISICA,
            AREA_ESTUDOS: SUBPERGUNTA_NA_BUSCA_ESTUDOS,
        }
        # Peças da busca de Saúde Física (issues #105, #222 e #228; src/retrieval/busca_saude_fisica.py).
        self.busca_saude_fisica = BuscaSaudeFisica(hyde=hyde_na_busca_saude_fisica,
                                                   ingles=consulta_ingles_saude_fisica)
        self.risco_llm = risco_llm
        self.janela = janela
        self.orcamento_historico = orcamento_historico
        # Fatos do Usuário (issue #112): no mesmo arquivo do Histórico, em tabelas próprias.
        if fatos is None and getattr(historico, "caminho", None) is not None:
            fatos = FatosSQLite(historico.caminho)
        self.fatos = fatos
        # Registro de lacunas do corpus (issue #106): mesmo arquivo do Histórico, tabela própria. A
        # tabela existe mesmo com o registro desligado, para a exclusão (LGPD, art. 18) apagar o que
        # foi gravado enquanto ele estava ligado; a chave só decide se novas lacunas são gravadas.
        if lacunas is None and getattr(historico, "caminho", None) is not None:
            lacunas = LacunasSQLite(historico.caminho)
        self.lacunas = lacunas
        self.registro_de_lacunas = registro_de_lacunas
        self.relogio = relogio
        self.prazo_fatos_dias = prazo_fatos_dias
        self.memoria_padrao = memoria_padrao
        self.redacao = redacao
        self.agentes_em_paralelo = agentes_em_paralelo
        # A extração roda depois da resposta, fora do caminho da latência; os testes passam um
        # executor síncrono.
        if executar_em_segundo_plano is None:
            executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="fatos")
            executar_em_segundo_plano = executor.submit
        self.executar_em_segundo_plano = executar_em_segundo_plano

    # Compatibilidade: as chaves antigas do serviço leem e trocam a configuração da busca de Saúde Física.
    @property
    def hyde_na_busca_saude_fisica(self) -> bool:
        return self.busca_saude_fisica.hyde

    @hyde_na_busca_saude_fisica.setter
    def hyde_na_busca_saude_fisica(self, valor: bool) -> None:
        self.busca_saude_fisica = replace(self.busca_saude_fisica, hyde=valor)

    @property
    def consulta_ingles_saude_fisica(self) -> bool:
        return self.busca_saude_fisica.ingles

    @consulta_ingles_saude_fisica.setter
    def consulta_ingles_saude_fisica(self, valor: bool) -> None:
        self.busca_saude_fisica = replace(self.busca_saude_fisica, ingles=valor)

    # Consentimento e Fatos do Usuário (issue #112, LGPD art. 11 e art. 18).
    def definir_consentimento(self, usuario_id: str, memoria: bool, saude: bool = False) -> None:
        if self.fatos is None:
            raise RuntimeError("Fatos do Usuário indisponíveis neste Histórico.")
        self.fatos.definir_consentimento(usuario_id, memoria, saude, self.relogio())

    def consentimento(self, usuario_id: str) -> tuple:
        """(memória, saúde): o registrado, ou o padrão de CULTIVA_MEMORIA_PADRAO para quem não respondeu."""
        registrado = self.fatos.consentimento(usuario_id) if self.fatos is not None else None
        if registrado is not None:
            return registrado
        if self.fatos is None:
            return (False, False)
        return (self.memoria_padrao in ("ligada", "ligada_com_saude"), self.memoria_padrao == "ligada_com_saude")

    def listar_fatos(self, usuario_id: str) -> List[FatoDoUsuario]:
        if self.fatos is None:
            return []
        # Transparência (LGPD, art. 9º): a pessoa vê tudo o que está guardado, mesmo sem consentimento.
        return self.fatos.validos(usuario_id, self.relogio(), self.prazo_fatos_dias, incluir_saude=True)

    def definir_perfil(self, usuario_id: str, itens: Sequence[tuple],
                       categorias_limpar: Sequence[str] = ()) -> List[FatoDoUsuario]:
        """Grava fatos do onboarding (`origem: perfil`); exige memória ativa e saúde para condição de saúde."""
        if self.fatos is None:
            return []
        memoria, saude = self.consentimento(usuario_id)
        if not memoria:
            raise MemoriaNaoConsentida("Aceite o consentimento de memória antes de salvar o perfil.")
        self.fatos.definir_perfil(usuario_id, itens, self.relogio(), incluir_saude=saude,
                                  categorias_limpar=categorias_limpar)
        return self.listar_fatos(usuario_id)

    def _candidatos(self, usuario_id: str) -> List[FatoDoUsuario]:
        """Fatos que podem ser entregues agora: só com consentimento, e saúde só com o aceite dela."""
        memoria, saude = self.consentimento(usuario_id)
        if not memoria or self.fatos is None:
            return []
        candidatos = self.fatos.validos(usuario_id, self.relogio(), self.prazo_fatos_dias, incluir_saude=saude)
        ocultar_fatos((f.texto, f.categoria) for f in candidatos)
        # Segunda barreira (issue #216): o que já estava gravado e dispara o detector de prompt injection não
        # chega aos prompts. Só a categoria vai ao log, nunca o texto.
        seguros = [f for f in candidatos if fato_seguro(f.texto)]
        if len(seguros) < len(candidatos):
            logger.warning("%d fato(s) do Usuário não entregue(s): possível prompt injection (categorias: %s)",
                           len(candidatos) - len(seguros),
                           sorted({f.categoria for f in candidatos if not fato_seguro(f.texto)}))
        return seguros

    def apagar_fato(self, usuario_id: str, fato_id: int) -> int:
        return self.fatos.apagar_fato(usuario_id, fato_id) if self.fatos is not None else 0

    def _extrair(self, usuario_id: str, conversa_id: str, mensagem: str) -> None:
        memoria, saude = self.consentimento(usuario_id)
        if not memoria or self.fatos is None or self.llm is None:
            return

        def tarefa() -> None:
            try:
                extraidos = extrair_fatos(mascarar_dados_pessoais(mensagem), self.llm, saude)
                ocultar_fatos((texto, categoria) for categoria, texto in extraidos)
                # O fato extraído também passa pelo detector de prompt injection (issue #216).
                extraidos = [(categoria, texto) for categoria, texto in extraidos if fato_seguro(texto)]
                # A extração roda depois: o Usuário pode ter revogado o aceite, apagado a Conversa ou a
                # conta nesse meio-tempo (LGPD, art. 18). Reconfere antes de gravar.
                ainda_memoria, ainda_saude = self.consentimento(usuario_id)
                if not ainda_memoria or self.fatos.consentimento(usuario_id) is None:
                    return
                if not self.historico.recentes(usuario_id, conversa_id, 1):
                    return
                for categoria, texto in extraidos:
                    if categoria == CATEGORIA_CONDICAO_SAUDE and not ainda_saude:
                        continue
                    self.fatos.registrar(usuario_id, conversa_id, categoria, texto, self.relogio())
            except Exception:  # sem o texto do fato no log
                logger.exception("Falha na extração de Fatos do Usuário")

        self.executar_em_segundo_plano(tarefa)

    # Exclusão (LGPD): o Usuário apaga uma Conversa ou todas as dele.
    def apagar_conversa(self, usuario_id: str, conversa_id: str) -> int:
        if self.fatos is not None:
            self.fatos.apagar_conversa(usuario_id, conversa_id)
        if self.lacunas is not None:
            self.lacunas.apagar_conversa(usuario_id, conversa_id)
        return self.historico.apagar_conversa(usuario_id, conversa_id)

    def apagar_usuario(self, usuario_id: str) -> int:
        if self.fatos is not None:
            self.fatos.apagar_usuario(usuario_id)
        if self.lacunas is not None:
            self.lacunas.apagar_usuario(usuario_id)
        return self.historico.apagar_usuario(usuario_id)

    def enviar(self, chat: str, usuario_id: str, conversa_id: str, mensagem: str,
               top_k: int = TOP_K_FINAL,
               compartilhar_texto: bool = False,
               contexto: Optional[ContextoDoApp] = None, modelo: Optional[str] = None) -> RespostaDoChat:
        """`modelo`: escolha feita no App. "externo" vai ao DeepSeek e não tenta o Ollama; sem o campo ou com
        "cultiva", nada sai, e com o Ollama fora o chat responde 503.
        Os portões de risco e de alerta respondem antes e nunca dependem do LLM."""
        # `compartilhar_texto`: o Usuário aceitou que o texto mascarado da conversa vá aos traces do Langfuse
        # (ADR 0003, decisão 8). Sem o aceite, os traces levam só metadados.
        escolha = ESCOLHEU_EXTERNO.set(modelo == "externo")
        marcas = (EXIGE_LLM.set(self.exigir_llm),
                  LIMITE_EXTERNO.set({"atingido": False}),
                  definir_texto_permitido(texto_do_chat_permitido(compartilhar_texto)))
        try:
            # Estado do Ollama por mensagem (issue #207): só no produto, que exige o LLM.
            with estado_por_mensagem(self.exigir_llm):
                if modelo == "externo":
                    marcar_fora()  # o Ollama não é tentado: tudo segue pelo provedor escolhido
                return self._enviar(chat, usuario_id, conversa_id, mensagem, top_k, contexto=contexto)
        finally:
            restaurar_texto_permitido(marcas[2])
            LIMITE_EXTERNO.reset(marcas[1])
            EXIGE_LLM.reset(marcas[0])
            ESCOLHEU_EXTERNO.reset(escolha)

    def _enviar(self, chat: str, usuario_id: str, conversa_id: str, mensagem: str, top_k: int,
                contexto: Optional[ContextoDoApp] = None) -> RespostaDoChat:
        if chat not in CHATS:
            raise ValueError(f"Chat desconhecido: {chat!r} (aceitos: {', '.join(CHATS)})")
        # Posse antes de tudo, inclusive dos portões, que também gravam no Histórico (issue #108).
        if not self.historico.reservar_conversa(usuario_id, conversa_id):
            raise ConversaDeOutroUsuario("Esta Conversa pertence a outro Usuário.")
        # Sem o consentimento do texto, a sessão do trace também não leva o id da conversa (que traz o id do Usuário).
        sessao = conversa_id if texto_permitido() else _id_anonimo(conversa_id)
        # O contexto inteiro fica oculto no trace até o fim do pedido: a redação e a saída do span raiz
        # podem repetir um valor dele (adendo ao ADR 0005, decisão 8).
        with atributos_do_trace(trace_name=f"chat_{chat}", tags=["chat", chat], session_id=sessao,
                                user_id=_id_anonimo(usuario_id)), ocultar_contexto_app(contexto):
            inicio = time.perf_counter()
            # O span raiz abre antes dos portões, para a duração do trace incluir a camada LLM do risco
            # (issue #207). A mensagem só entra no `input` depois que eles liberam: a de risco, a de alerta e
            # a de prompt injection nunca vão ao Langfuse em texto.
            with observacao("chat", input={"chat": chat}) as raiz:
                with observacao("portoes", tipo="guardrail"):
                    fixa = self._portoes(chat, usuario_id, conversa_id, mensagem)
                portoes = time.perf_counter() - inicio
                if fixa is not None:
                    fixa.tempos = {"portoes": round(portoes, 3), "total": round(portoes, 3)}
                    raiz.update(output={"tipo": fixa.tipo, "areas": fixa.areas}, metadata={"tempos": fixa.tempos})
                    return fixa
                raiz.update(input={"chat": chat, "mensagem": mensagem})
                tempos: Dict[str, float] = {"portoes": portoes}
                sinais: Dict[str, Any] = {}
                resposta = self._responder(chat, usuario_id, conversa_id, mensagem, top_k, tempos,
                                           contexto=contexto, sinais=sinais)
                # Só a mensagem que passou pelos Portões pode virar Fato do Usuário ou ação proposta.
                self._extrair(usuario_id, conversa_id, mensagem)
                if "acoes" in sinais:  # já propostas antes da mensagem fixa de fora das áreas
                    resposta.acoes = sinais["acoes"]
                elif self.acoes_propostas:
                    inicio_acoes = time.perf_counter()
                    resposta.acoes = propor_acoes(mensagem, contexto, self.llm, sinais.get("registro"))
                    tempos["acoes"] = time.perf_counter() - inicio_acoes
                if self.acoes_propostas and not pede_informacao(mensagem) and resposta.tipo not in TIPOS_DE_ROTINA:
                    # Só registro: o texto fala da ação, e não da busca nas fontes (#180).
                    if resposta.acoes:
                        resposta.texto = resposta.texto_com_marcadores = TEXTO_SO_ACOES
                        resposta.citacoes = []
                    elif FALTA_O_PLANO_NO_RELATO and conta_refeicao_sem_plano(mensagem, contexto):
                        resposta.texto = resposta.texto_com_marcadores = FALTA_O_PLANO
                        resposta.citacoes = []
                tempos["total"] = time.perf_counter() - inicio
                resposta.tempos = {etapa: round(segundos, 3) for etapa, segundos in tempos.items()}
                raiz.update(output={"tipo": resposta.tipo, "areas": resposta.areas, "texto": resposta.texto},
                            metadata={"modo_sincronizacao": resposta.modo_sincronizacao,
                                      "motivo_sincronizacao": resposta.motivo_sincronizacao,
                                      "contexto_campos_entregues": resposta.contexto_campos_entregues,
                                      # Ações propostas: só os tipos, nunca os argumentos (#180).
                                      "acoes": [a.tipo for a in resposta.acoes],
                                      "reescrita": resposta.reescrita, "tempos": resposta.tempos,
                                      # Fatos do Usuário: só contagem e categorias, nunca o texto (#112).
                                      "fatos_entregues": len(resposta.fatos_usados),
                                      "categorias_dos_fatos": sorted({f["categoria"] for f in resposta.fatos_usados})})
                return resposta

    def _fixa(self, chat: str, usuario_id: str, conversa_id: str, tipo: str, guardada: str,
              texto: str, intencao: Optional[str] = None) -> RespostaDoChat:
        self.historico.adicionar(usuario_id, conversa_id, chat, "usuario", guardada)
        # Mensagem fixa: fica no Histórico para a pessoa, mas não serve de contexto à reescrita (#128).
        self.historico.adicionar(usuario_id, conversa_id, chat, "assistente", texto, [MARCA_MENSAGEM_FIXA])
        return RespostaDoChat(chat=chat, conversa_id=conversa_id, tipo=tipo, texto=texto, texto_com_marcadores=texto,
                              intencao=intencao)

    def _portoes(self, chat: str, usuario_id: str, conversa_id: str, mensagem: str) -> Optional[RespostaDoChat]:
        # Risco e sinal de alerta (issues #9, #48, #143): ordem e camada LLM em src/guardrails/portoes.py.
        portao = avaliar_portoes_de_saude(mensagem, self.risco_llm)
        if portao.tipo == "risco":
            categorias = portao.nomes
            # A mensagem de risco não é guardada nem registrada: ficam só as categorias.
            with observacao("portao_risco", tipo="guardrail", input={"risco_categorias": categorias}):
                pass
            return self._fixa(chat, usuario_id, conversa_id, "risco",
                              f"[mensagem de risco: {', '.join(categorias)}]", portao.mensagem)
        if portao.tipo == "alerta":
            sinais = portao.nomes
            # Sintoma é dado de saúde: como no risco, ficam só os nomes dos sinais.
            return self._fixa(chat, usuario_id, conversa_id, "alerta",
                              f"[sinal de alerta: {', '.join(sinais)}]", portao.mensagem)
        if has_prompt_injection(mensagem):
            return self._fixa(chat, usuario_id, conversa_id, "prompt_injection",
                              "[tentativa de prompt injection]", MENSAGEM_INJECAO)
        return None

    def _limites_do_historico(self) -> Tuple[int, int]:
        """(mensagens, tokens): maiores quando a pessoa escolheu o modelo externo."""
        if ESCOLHEU_EXTERNO.get():
            return (max(self.janela, JANELA_HISTORICO_EXTERNO),
                    max(self.orcamento_historico, ORCAMENTO_HISTORICO_TOKENS_EXTERNO))
        return self.janela, self.orcamento_historico

    def _historico(self, chat: str, usuario_id: str, conversa_id: str) -> List[Mensagem]:
        # A Conversa atual tem prioridade no orçamento; o que sobra vai aos Chats de área (Chat geral).
        janela, orcamento = self._limites_do_historico()
        proprio = no_orcamento(self.historico.recentes(usuario_id, conversa_id, janela), orcamento)
        if chat != CHAT_GERAL:
            return proprio
        restante = orcamento - sum(tokens_estimados(m.texto) for m in proprio)
        dos_chats_de_area = no_orcamento(
            self.historico.recentes_de_chats(usuario_id, AREAS, janela, conversa_id), restante)
        return dos_chats_de_area + proprio

    def _rotear(self, chat: str, mensagem: str, historico: Sequence[Mensagem],
                candidatos: Sequence[FatoDoUsuario] = ()):
        if self.llm is not None and self.reescrita_com_llm:
            mascarado = [Mensagem(m.papel, mascarar_dados_pessoais(m.texto), m.area, list(m.areas))
                         for m in historico]
            # Com a escolha em chamada própria (issue #225), a reescrita não recebe os fatos.
            reescrita = reescrever(mascarar_dados_pessoais(mensagem), mascarado, self.llm,
                                   fatos_candidatos=() if self.fatos_escolha == "chamada" else candidatos_em_texto(candidatos),
                                   instrucao_fatos=INSTRUCAO_FATOS_V2 if self.fatos_escolha == "reescrita_v2" else None,
                                   com_intencao=self.intencao,
                                   com_registro=self.acoes_propostas)
        else:
            reescrita = reescrever(mensagem, historico, None)
        if REESCRITA_DESCARTA_TROCADA and reescrita_trocou_a_pergunta(mensagem, reescrita.pergunta_completa):
            logger.warning("A reescrita perdeu o assunto da mensagem; vale a frase da pessoa.")
            reescrita.pergunta_completa = mensagem
            for sub in reescrita.subperguntas:
                sub.texto = mensagem
        # As regras olham a mensagem e a pergunta completa: a reescrita resolve a continuação, mas às
        # vezes tira o termo de uma das áreas (medição do dev, eval/multiagentes/).
        regras = rotear_por_regras(f"{mensagem}\n{reescrita.pergunta_completa}")
        por_area = {s.area: s for s in reescrita.subperguntas}
        if reescrita.intencao is not None and reescrita.intencao not in INTENCOES_DE_CONTEUDO:
            if reescrita.subperguntas:
                # Intenção fora do conteúdo com Subperguntas: saída contraditória do LLM; valem as regras,
                # como com a intenção desligada (revisão do PR #142).
                reescrita.intencao = None
            elif self._salvaguarda(reescrita.intencao, mensagem, regras.areas):
                # O rótulo do LLM sozinho não tira dos agentes uma pergunta com termo de área (AGENTS.md).
                return reescrita, regras, [Subpergunta(a, reescrita.pergunta_completa) for a in regras.areas]
        if reescrita.intencao is not None:
            # Intenção (issue #129): o LLM decide. Fora do conteúdo, nenhum agente; no conteúdo, as áreas
            # do LLM, com as regras de reserva (LLM sem área) e de salvaguarda (termo das duas áreas).
            if reescrita.intencao not in INTENCOES_DE_CONTEUDO:
                return reescrita, regras, []
            areas = set(por_area) or set(regras.areas)
            if len(regras.areas) >= 2:
                areas |= set(regras.areas)
            subperguntas = [por_area.get(a) or Subpergunta(a, reescrita.pergunta_completa) for a in AREAS if a in areas]
            return reescrita, regras, subperguntas
        if regras.areas:
            # Termo de alguma área (de uma ou das duas): as regras decidem; o LLM só contribui com a
            # Subpergunta e o trecho hipotético de cada área (medição do dev, eval/multiagentes/).
            subperguntas = [por_area.get(a) or Subpergunta(a, reescrita.pergunta_completa) for a in regras.areas]
        elif reescrita.origem == "llm":
            subperguntas = list(reescrita.subperguntas)
        else:
            subperguntas = [Subpergunta(a, reescrita.pergunta_completa) for a in regras.areas]
        return reescrita, regras, subperguntas

    @staticmethod
    def _salvaguarda(intencao: str, mensagem: str, areas_pelas_regras: Sequence[str]) -> bool:
        """Intenção fora do conteúdo que ainda vai aos agentes, pelas regras (revisão do PR #142).

        - `fora_do_tema` com termo das duas áreas ("O que comer antes do treino?"); com termo de uma área
          só, vale o rótulo ("Quem descobriu o arroz?", "Quanto custa uma academia?").
        - `social` e `sobre_o_assistente` com termo de área e sinal de pergunta ("valeu! e quanto de
          proteina devo comer por dia?"); sem pergunta, vale o rótulo ("valeu pela dica do treino").
        """
        if not areas_pelas_regras:
            return False
        if intencao == "fora_do_tema":
            return len(areas_pelas_regras) >= 2
        if intencao in ("social", "sobre_o_assistente"):
            return bool(_PERGUNTA.search(mensagem))
        return False

    def _responder(self, chat: str, usuario_id: str, conversa_id: str, mensagem: str,
                   top_k: int, tempos: Optional[Dict[str, float]] = None,
                   contexto: Optional[ContextoDoApp] = None,
                   sinais: Optional[Dict[str, Any]] = None) -> RespostaDoChat:
        """`sinais` recebe o que a reescrita marcou para depois da resposta, como o pedido de registro (#180)."""
        tempos = {} if tempos is None else tempos
        sinais = {} if sinais is None else sinais
        # Pergunta sobre os próprios registros do App (adendo de 11/12/2026), antes da conversa social, que
        # pegaria "como está…". A resposta é o registro, e não um Trecho, então não passa pelos agentes de
        # área. O Histórico guarda só uma frase neutra: o Contexto do App é efêmero e os valores não ficam
        # no SQLite (RNF05).
        areas_dos_registros = AREAS_DOS_REGISTROS if chat == CHAT_GERAL else (chat,)
        inicio_registros = time.perf_counter()
        recentes = self.historico.recentes(usuario_id, conversa_id, 6)
        ultima_do_assistente = next((m for m in reversed(recentes) if m.papel == "assistente"), None)
        resposta_registros = responder_registros(
            mensagem, contexto, areas_dos_registros, self.llm,
            conversa_recente=[m.texto for m in recentes if m.papel == "usuario"],
            seguimento=bool(ultima_do_assistente and MARCA_REGISTROS in ultima_do_assistente.areas),
            assunto="organizacao" if ultima_do_assistente and MARCA_ORGANIZACAO in ultima_do_assistente.areas else None)
        if resposta_registros is not None:
            tempos["registros"] = time.perf_counter() - inicio_registros
            self.historico.adicionar(usuario_id, conversa_id, chat, "usuario", mensagem)
            self.historico.adicionar(usuario_id, conversa_id, chat, "assistente", RESPOSTA_COM_REGISTROS_GUARDADA,
                                     [MARCA_MENSAGEM_FIXA, MARCA_REGISTROS]
                                     + ([MARCA_ORGANIZACAO] if resposta_registros.tipo == "organizacao" else []))
            if self.acoes_propostas:
                sinais["acoes"] = resposta_registros.tarefas  # o App grava só depois da confirmação (RF-A10)
            return RespostaDoChat(chat=chat, conversa_id=conversa_id, tipo=resposta_registros.tipo,
                                  texto=resposta_registros.texto,
                                  texto_com_marcadores=resposta_registros.texto)  # sem "Considerei do app"
        # Conversa social: as regras respondem na hora na primeira mensagem da Conversa (a saudação
        # inicial não espera o LLM) e sempre que a reescrita não usa LLM; nas demais, a reescrita decide.
        social_pelas_regras = tipo_social(mensagem)
        primeira = not self.historico.recentes(usuario_id, conversa_id, 1)
        com_llm = self.llm is not None and self.reescrita_com_llm
        # A pergunta sobre o próprio assistente (#128) também é decidida pelas regras, mesmo com termo de área.
        if social_pelas_regras and (primeira or not com_llm or social_pelas_regras == "apresentacao"):
            # Com a intenção ligada (issue #129), as regras também registram a intenção que reconheceram.
            pelas_regras = None
            if self.intencao and com_llm:
                pelas_regras = "sobre_o_assistente" if social_pelas_regras == "apresentacao" else "social"
            return self._fixa(chat, usuario_id, conversa_id, "conversa", mensagem,
                              resposta_social(chat, social_pelas_regras, primeira), pelas_regras)
        historico = self._historico(chat, usuario_id, conversa_id)
        historico_proprio = self.historico.recentes(usuario_id, conversa_id, self._limites_do_historico()[0])
        # Projetor de contexto (issue #112): os candidatos vão à reescrita, que escolhe por Subpergunta.
        candidatos = self._candidatos(usuario_id) if (self.llm is not None and self.reescrita_com_llm) else []
        inicio = time.perf_counter()
        reescrita, regras, subperguntas = self._rotear(chat, mensagem, historico, candidatos)
        sinais["registro"] = reescrita.registro
        tempos["roteamento"] = time.perf_counter() - inicio
        redirecionamento = None

        # Conversa social pelo LLM, só sem termo de área nem Subpergunta; a resposta escrita passa
        # pela checagem e, se reprovar, vale a fixa do tipo.
        intencao = reescrita.intencao
        if intencao == "sobre_o_assistente" and not subperguntas:
            return self._fixa(chat, usuario_id, conversa_id, "conversa", mensagem,
                              resposta_social(chat, "apresentacao", primeira), intencao)
        social = reescrita.social
        if social is None and social_pelas_regras:
            social = (social_pelas_regras, None)  # o LLM não marcou (ou falhou): valem as regras
        if intencao == "social" and social is None:
            social = ("outro", None)
        sem_intencao_social = intencao is None and not regras.areas and not regras.estudos and not reescrita.subperguntas
        if social and ((intencao == "social" and not subperguntas) or sem_intencao_social):
            tipo = social_pelas_regras if social[0] == "outro" and social_pelas_regras else social[0]
            texto = resposta_social(chat, tipo, primeira, resposta_social_valida(social[1]))
            return self._fixa(chat, usuario_id, conversa_id, "conversa", mensagem, texto, intencao)

        # Pedido vago ou individual (issue #104): uma pergunta de esclarecimento antes dos agentes, uma
        # vez só; a mensagem seguinte segue o fluxo, com a pergunta de esclarecimento no Histórico.
        esclarecimento = esclarecimento_valido(reescrita.esclarecimento)
        if intencao is not None:
            # Com a intenção (issue #129), só o pedido vago recebe a pergunta de esclarecimento.
            esclarecimento = (esclarecimento or ESCLARECIMENTO_PADRAO) if intencao == "precisa_contexto" else None
        ultima = self.historico.recentes(usuario_id, conversa_id, 1)
        ja_perguntou = bool(ultima) and MARCA_ESCLARECIMENTO in ultima[-1].areas
        if intencao == "precisa_contexto" and ja_perguntou and not subperguntas:
            # Já perguntou uma vez: segue com as áreas que a reescrita ou as regras acharem; sem nenhuma,
            # o Chat de área manda ao próprio agente, e o Chat geral pergunta a área.
            subperguntas = list(reescrita.subperguntas) or [Subpergunta(a, reescrita.pergunta_completa)
                                                             for a in regras.areas]
            if not subperguntas and chat != CHAT_GERAL:
                subperguntas = [Subpergunta(chat, reescrita.pergunta_completa)]
            elif not subperguntas:
                self.historico.adicionar(usuario_id, conversa_id, chat, "usuario", mensagem)
                self.historico.adicionar(usuario_id, conversa_id, chat, "assistente", ESCLARECIMENTO_DA_AREA,
                                         [MARCA_ESCLARECIMENTO])
                return RespostaDoChat(chat=chat, conversa_id=conversa_id, tipo="esclarecimento",
                                      texto=ESCLARECIMENTO_DA_AREA, texto_com_marcadores=ESCLARECIMENTO_DA_AREA,
                                      reescrita=reescrita.origem, intencao=intencao)
        if esclarecimento and not ja_perguntou:
            self.historico.adicionar(usuario_id, conversa_id, chat, "usuario", mensagem)
            self.historico.adicionar(usuario_id, conversa_id, chat, "assistente", esclarecimento,
                                     [MARCA_ESCLARECIMENTO])
            return RespostaDoChat(chat=chat, conversa_id=conversa_id, tipo="esclarecimento", texto=esclarecimento,
                                  texto_com_marcadores=esclarecimento, reescrita=reescrita.origem,
                                  intencao=intencao)

        subperguntas = [s for s in subperguntas if s.area in self.agentes]
        if not subperguntas:
            sem_llm = reescrita.origem == "regras"
            if regras.estudos and AREA_ESTUDOS not in self.agentes:
                return self._fixa(chat, usuario_id, conversa_id, "fora_das_areas", mensagem, MENSAGEM_ESTUDOS, intencao)
            # Chat de área: pergunta de conteúdo sem área vai ao agente do próprio chat, como sem a intenção.
            if (chat == CHAT_GERAL and not sem_llm) or (intencao is not None and intencao not in INTENCOES_DE_CONTEUDO):
                texto = MENSAGEM_FORA_DAS_AREAS
                if self.acoes_propostas:
                    # As ações saem antes da mensagem fixa, para a recusa não acompanhar o cartão (#180).
                    inicio_acoes = time.perf_counter()
                    sinais["acoes"] = propor_acoes(mensagem, contexto, self.llm, reescrita.registro)
                    tempos["acoes"] = time.perf_counter() - inicio_acoes
                    texto = TEXTO_SO_ACOES if sinais["acoes"] else texto
                return self._fixa(chat, usuario_id, conversa_id, "fora_das_areas", mensagem, texto, intencao)
            # Sem termo de área e sem LLM: o agente do chat (no geral, o de Nutrição) responde ou dá o
            # "não sei" fora do domínio, como antes da issue #99.
            area = chat if chat != CHAT_GERAL else AREA_NUTRICAO
            subperguntas = [Subpergunta(area, reescrita.pergunta_completa)]

        varias_areas = len(subperguntas) > 1
        if chat != CHAT_GERAL:
            proprias = [s for s in subperguntas if s.area == chat]
            outras = [s.area for s in subperguntas if s.area != chat]
            if not proprias:
                texto = mensagem_outra_area(*outras)
                return self._fixa(chat, usuario_id, conversa_id, "outra_area", mensagem, texto, intencao)
            if outras:
                redirecionamento = mensagem_outra_area(*outras)
            subperguntas = proprias

        def responder_area(sub: Subpergunta):
            ids = sub.fatos_ids
            if self.fatos_escolha == "chamada" and candidatos and self.llm is not None and self.reescrita_com_llm:
                # Issue #225: uma chamada curta, só para os fatos desta Subpergunta (dados pessoais mascarados).
                ids = escolher_fatos(mascarar_dados_pessoais(sub.texto), sub.area, candidatos_em_texto(candidatos),
                                     self.llm)
            fatos = escolhidos(ids, candidatos)
            if self.restricao_sempre_nutricao and sub.area == AREA_NUTRICAO:
                fatos = com_restricoes(fatos, candidatos)
            if fatos:
                self.fatos.registrar_entregas(usuario_id, conversa_id, sub.area, fatos, self.relogio())
            # Pergunta de uma área só, sem Histórico desta Conversa: vai como o usuário escreveu, a mesma
            # busca medida como base no dev. Com continuação ou com mais de uma área, vai a Subpergunta.
            pergunta = pergunta_da_busca(mensagem, sub.texto, varias_areas, bool(historico_proprio))
            # Issue #138: a Subpergunta, quando a reescrita escreveu a pergunta de outro jeito (por exemplo,
            # com o nome do exercício em inglês), entra também, fundida por RRF com a frase da pessoa.
            primeira = None
            if (pergunta == mensagem and self.subpergunta_na_busca.get(sub.area)
                    and normalize_text(sub.texto) != normalize_text(mensagem)):
                primeira = sub.texto
            # A ordem das extras está só em src/retrieval/busca_saude_fisica.py (issue #228), a mesma das
            # avaliações. Nas outras áreas, só o HyDE geral (`hyde_na_busca`) e as extras daqui.
            busca = self.busca_saude_fisica if sub.area == AREA_SAUDE_FISICA else BuscaSaudeFisica(hyde=False,
                                                                                                    ingles=False)
            if self.hyde_na_busca:
                busca = replace(busca, hyde=True)
            extras = busca.consultas_extras(
                pergunta, sub.texto, reescrita.pergunta_completa, sub.trecho_hipotetico, self.llm,
                # Condição de saúde só orienta a busca para a evidência da população certa.
                de_outras_origens=[f"{sub.texto} {f.texto}" for f in fatos if f.condicao_de_saude],
                primeira=primeira)
            # Pergunta de tratamento (Saúde Física, com a consulta em inglês ligada): busca na linguagem de
            # recomendação das diretrizes, junto das extras, e sem a pergunta em português.
            recomendacao = (consulta_de_recomendacao(pergunta, self.llm)
                            if busca.ingles and sub.area == AREA_SAUDE_FISICA else [])
            if recomendacao:
                extras = recomendacao + [c for c in extras if c not in recomendacao]
            so_extras = SO_CONSULTAS_EXTRAS.set(bool(recomendacao))
            historico_da_area = [m for m in historico if m.e_da_area(sub.area)]
            contexto_area, campos_entregues = projetar_para_area(contexto, sub.area)
            agente = self.agentes[sub.area]
            aceita_contexto = "contexto_app" in inspect.signature(agente.responder).parameters
            inicio_area = time.perf_counter()
            with ocultar_contexto_app(contexto_area if aceita_contexto else {}):
                com_contexto = {"contexto_app": contexto_area} if contexto_area and aceita_contexto else {}
                resposta = agente.responder(pergunta, top_k, extras, historico_da_area, fatos=fatos, **com_contexto)
                SO_CONSULTAS_EXTRAS.reset(so_extras)
                # A reescrita pode misturar a pergunta anterior com a nova, e a busca da mistura não achar
                # nada: antes do "não sei", tenta uma vez com a frase da pessoa.
                if (SEGUNDA_BUSCA_ANTES_DO_NAO_SEI and e_nao_sei(resposta) and not varias_areas
                        and normalize_text(pergunta) != normalize_text(mensagem)):
                    condicoes = [f"{mensagem} {f.texto}" for f in fatos if f.condicao_de_saude]
                    segunda = agente.responder(mensagem, top_k, condicoes, historico_da_area, fatos=fatos,
                                               **com_contexto)
                    if not e_nao_sei(segunda):
                        resposta = segunda
            if not (contexto_area and aceita_contexto) or getattr(resposta, "abstencao", False) or getattr(
                resposta, "guardrail_triggered", False
            ):
                campos_entregues = []
            return resposta, time.perf_counter() - inicio_area, fatos, campos_entregues

        inicio = time.perf_counter()
        if self.agentes_em_paralelo and len(subperguntas) > 1:
            # Cada tarefa leva uma cópia do contexto, para os spans do Langfuse ficarem no mesmo trace.
            with ThreadPoolExecutor(max_workers=len(subperguntas)) as executor:
                futuros = [executor.submit(contextvars.copy_context().run, responder_area, sub)
                           for sub in subperguntas]
                resultados = [f.result() for f in futuros]
        else:
            resultados = [responder_area(sub) for sub in subperguntas]
        tempos["agentes"] = time.perf_counter() - inicio
        respostas: Dict[str, ConsultantResponse] = {}
        fatos_usados: List[FatoDoUsuario] = []
        contexto_campos_entregues: Dict[str, List[str]] = {}
        for sub, (resposta, segundos, fatos, campos_entregues) in zip(subperguntas, resultados):
            respostas[sub.area] = resposta
            tempos[f"agente_{sub.area}"] = segundos
            fatos_usados += [f for f in fatos if f not in fatos_usados]
            if campos_entregues:
                contexto_campos_entregues[sub.area] = campos_entregues

        areas = list(respostas)
        self.historico.adicionar(usuario_id, conversa_id, chat, "usuario", mensagem, areas)
        # A revisão da restrição roda antes do Histórico, para ele guardar o que foi exibido (#214).
        # Verificação de segurança, fora do Projetor de contexto: os agentes seguem recebendo só os fatos
        # escolhidos (RF-IA09); as restrições consentidas só vão à verificação, em pergunta de Nutrição.
        declaradas = ([f for f in candidatos if f.categoria == CATEGORIA_RESTRICAO]
                      if AREA_NUTRICAO in respostas else [])
        restricoes = list(dict.fromkeys(f.texto for f in declaradas))
        bloqueio = revisar_restricao(reescrita.pergunta_completa or mensagem, restricoes, self.llm)
        if bloqueio:
            self.historico.adicionar(usuario_id, conversa_id, chat, "assistente", bloqueio, list(areas))
            # A entrega fica registrada quando o LLM decidiu o bloqueio com a restrição.
            novas = [f for f in declaradas if f not in fatos_usados]
            if novas and bloqueio != mensagem_fixa(restricoes):
                self.fatos.registrar_entregas(usuario_id, conversa_id, AREA_NUTRICAO, novas, self.relogio())
        for area, resposta in ({} if bloqueio else respostas).items():
            # O "não sei" e a lacuna são mensagens fixas: não servem de contexto à reescrita (#128).
            marcas = [area, MARCA_MENSAGEM_FIXA] if e_nao_sei(resposta) else [area]
            self.historico.adicionar(usuario_id, conversa_id, chat, "assistente", texto_da_resposta(resposta), marcas)
        self._registrar_lacunas(chat, usuario_id, conversa_id, subperguntas, respostas)

        motivo, detalhes = None, []
        tom = contexto.tom if contexto is not None else None
        if len(respostas) > 1:
            inicio = time.perf_counter()
            sinc = sincronizar(
                reescrita.pergunta_completa,
                [RespostaDeArea(a, texto_da_resposta(r, com_taco=False), list(r.retrieved_chunks))
                 for a, r in respostas.items()],
                self.llm,
            )
            tempos["sincronizador"] = time.perf_counter() - inicio
            texto, tipo, modo, motivo, detalhes = sinc.texto, "sincronizada", sinc.modo, sinc.motivo, sinc.detalhes
            redacao, antes = None, None
            # Com nota legal no texto sincronizado, a redação não entra (a nota não pode ser reescrita).
            if self._pode_redigir(respostas) and not any(r.guardrail_triggered for r in respostas.values()):
                redigido = redigir(reescrita.pergunta_completa or mensagem, texto, self.llm,
                                   fatos=fatos_usados, tom=tom)
                redacao = "aceita" if redigido else "recusada"
                for area in areas:  # guardrail de saída de cada área, como na resposta de uma área
                    guardrail = getattr(self.agentes[area], "guardrail", None)
                    if redigido and guardrail is not None:
                        redigido = guardrail.sanitize_output_text(redigido)
                antes = texto if redigido else None
                texto = com_indicacao_do_profissional(redigido, areas) if redigido else texto
            # Os marcadores do texto sincronizado contam os Trechos das duas áreas num só intervalo:
            # as citações saem da mesma lista (RN04). No lado a lado, o bloco da TACO do agente de
            # Nutrição continua no texto, e a fonte entra como numa área só (issue #133).
            # Os dados da TACO entram depois da redação, legíveis, como numa área só (issue #199).
            taco = "\n\n".join(t for t in (dados_da_taco_da_resposta(r) for r in respostas.values()) if t)
            if taco:
                texto = f"{texto}\n\n{taco}"
            numeracao = numeracao_das_notas(texto, sinc.trechos)
            citacoes = citacoes_do_texto(texto, sinc.trechos) + citacoes_da_taco(texto, respostas.values())
        else:
            unica = next(iter(respostas.values()))
            tipo, modo = "agente", None
            corpo = texto_da_resposta(unica, com_nota_legal=False, com_taco=False)
            texto = texto_da_resposta(unica)
            redacao, antes = None, None
            if self._pode_redigir(respostas) and corpo.strip():
                # Redação final (issue #104): só o corpo; a nota legal segue fixa, por código.
                redigido = redigir(reescrita.pergunta_completa or mensagem, corpo, self.llm,
                                   fatos=fatos_usados, tom=tom)
                redacao = "aceita" if redigido else "recusada"
                if redigido:
                    guardrail = getattr(self.agentes[areas[0]], "guardrail", None)
                    if guardrail is not None:
                        redigido = guardrail.sanitize_output_text(redigido)
                    antes = texto
                    texto = com_indicacao_do_profissional(texto.replace(corpo, redigido), areas)
            numeracao = numeracao_das_notas(texto, unica.retrieved_chunks)
            citacoes = citacoes_do_texto(texto, unica.retrieved_chunks)
            # A TACO não é Trecho: entra como veio do agente quando o texto a usa (`citacoes_da_taco`). O
            # aviso de falha da síntese em inglês não cita fonte nenhuma (issue #132). O grafo causal não
            # aparece nas fontes: é derivado pelo sistema, e o rótulo interno não diz nada à pessoa (#133).
            if corpo != MENSAGEM_SEM_RESPOSTA_EM_PORTUGUES:
                citacoes += citacoes_da_taco(texto, [unica])
        # Condição de saúde entregue (#112): o encaminhamento a profissional entra por código, também
        # quando não houve redação (o redator já o acrescenta quando a redação é aceita).
        final_fixo = encaminhamento(fatos_usados)
        if final_fixo and redacao != "aceita":
            texto = f"{texto}\n\n{final_fixo}"
        elif not final_fixo and (intencao == "pedido_individual_com_condicao" or (
                intencao is not None and condicao_em_primeira_pessoa(mensagem))):
            texto = f"{texto}\n\n{encaminhamento_condicao(areas)}"  # condição citada na mensagem (issue #129)
        if bloqueio:
            texto, citacoes, numeracao = bloqueio, [], {}  # a resposta dos agentes não é exibida
        elif barrar_liberacao(f"{mensagem}\n{reescrita.pergunta_completa}", texto):
            logger.warning("liberacao: resposta trocada, havia sintoma ou condição e pedido de permissão")
            texto, citacoes, numeracao = MENSAGEM_SEM_LIBERACAO, [], {}
        com_marcadores = texto
        # "Considerei do app" só lista o que a resposta usou: o agente marca [CONTEXTO] na frase que usa um
        # registro. Campo entregue e não usado (ou resposta trocada por mensagem fixa) não é listado.
        # O marcador também vale para Fatos do Usuário: a frase de um fato mantém a lista como entregue.
        if "[CONTEXTO]" not in com_marcadores:
            contexto_campos_entregues = {}
        texto = em_notas(texto, numeracao)
        if redirecionamento:
            texto = f"{texto}\n\n{redirecionamento}"
            com_marcadores = f"{com_marcadores}\n\n{redirecionamento}"
        return RespostaDoChat(
            chat=chat, conversa_id=conversa_id, tipo=tipo, texto=texto, texto_com_marcadores=com_marcadores,
            areas=areas, respostas=respostas,
            modo_sincronizacao=modo, citacoes=citacoes, redirecionamento=redirecionamento,
            reescrita=reescrita.origem, fatos_usados=[f.como_dict() for f in fatos_usados], redacao=redacao,
            texto_antes_da_redacao=antes, motivo_sincronizacao=motivo, detalhes_sincronizacao=detalhes,
            intencao=intencao, contexto_campos_entregues=contexto_campos_entregues,
        )

    def _registrar_lacunas(self, chat: str, usuario_id: str, conversa_id: str, subperguntas: Sequence[Subpergunta],
                           respostas: Mapping[str, ConsultantResponse]) -> None:
        """Cada "não sei" de Agente de área vira lacuna do corpus (issue #106); falha aqui não derruba a resposta."""
        if self.lacunas is None or not self.registro_de_lacunas:
            return
        textos = {sub.area: sub.texto for sub in subperguntas}
        for area, resposta in respostas.items():
            pergunta = resposta.original_query or textos.get(area, "")
            if _so_frases_do_grafo(resposta):
                # O texto virou o "não sei" no chat (#133): conta como lacuna, embora o agente tenha respondido.
                resposta = resposta.model_copy(update={"abstencao": True})
            try:
                self.lacunas.registrar(usuario_id, conversa_id, chat, area, pergunta, resposta, self.relogio())
            except Exception:  # noqa: BLE001 - o registro é auxiliar
                logger.warning("Falha ao registrar a lacuna do corpus.", exc_info=True)

    def _pode_redigir(self, respostas: Mapping[str, ConsultantResponse]) -> bool:
        """Redação só sobre texto do LLM já checado: a síntese extrativa não é reescrita (issue #104)."""
        return (self.redacao and self.llm is not None
                and all(r.fundamentacao_status == "llm_citacoes_validas" and not _so_frases_do_grafo(r)
                        for r in respostas.values()))
