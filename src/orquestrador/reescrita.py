"""Reescrita de consulta numa chamada única ao LLM local (issue #99).

A chamada devolve, em JSON:

- `pergunta_completa`: a mensagem reescrita com o Histórico, para a pergunta de continuação
  ("e para quem tem hipertensão?") virar uma pergunta que se busca sozinha;
- `subperguntas`: uma por área envolvida (decomposição), cada uma com um `trecho_hipotetico` (HyDE):
  um parágrafo no estilo e no idioma das fontes da área, buscado junto com a pergunta original.

Sem LLM, ou com saída inválida, a reescrita usa a mensagem como veio e as áreas das regras
(`rotear_por_regras`), sem trecho hipotético: o mesmo caminho de antes, determinístico.

Conversa social: quando a mensagem é só conversa ("salve", "como vc tá?", "valeu"), a mesma chamada
devolve `conversa_social` com o tipo e uma resposta curta; o serviço a confere por código
(`src/orquestrador/conversa.py`) antes de usar.

Projetor de contexto (issue #112): quando há Fatos do Usuário candidatos, a mesma chamada escolhe,
por Subpergunta, os ids dos fatos relacionados (`fatos`). Sem LLM, nenhum fato é escolhido (falha
fechada), e id que não está entre os candidatos é ignorado.

Consulta estruturada da TACO (issue #204): com `com_taco`, a Subpergunta de Nutrição traz também o
tipo de pergunta, os alimentos citados e a quantidade em gramas (`taco`), validados por código em
`src/retrieval/taco_consulta.py`. Sem o campo, o agente usa as regras de sempre.
"""

from dataclasses import dataclass, field
import json
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from src.orquestrador.conversa import TIPOS_SOCIAIS
from src.orquestrador.roteamento import AREAS, rotear_por_regras
from src.retrieval.taco_consulta import ConsultaTaco, validar_consulta_taco

LLMJson = Callable[[str, str], Optional[Dict[str, Any]]]

SISTEMA_REESCRITA = """Você prepara buscas para um assistente do CULTIVA com três áreas:
- "nutricao": alimentação, nutrientes, dietas, suplementos, rótulos (fontes em português).
- "saude_fisica": atividade física, exercício, treino, dor e lesão musculoesquelética, reabilitação (fontes quase todas em inglês).
- "estudos": técnicas de aprendizagem, revisão, organização de sessões, prazos, provas e rotina de estudos.

Receba o histórico recente e a mensagem nova. Responda SÓ com JSON:
{
  "pergunta_completa": "a mensagem nova reescrita para ser entendida sem o histórico (resolva 'e para quem...', 'isso', 'nesse caso')",
  "subperguntas": [
    {"area": "nutricao", "saude_fisica" ou "estudos",
     "pergunta": "a parte da pergunta completa que é dessa área",
     "trecho_hipotetico": "um parágrafo curto (2 a 3 frases) como o de uma diretriz ou artigo que responderia a essa parte; em inglês para saude_fisica e estudos, e em português para nutricao"}
  ],
  "esclarecimento": null,
  "conversa_social": null
}
Continuação: o assunto vem de "pergunta_anterior_da_pessoa". Para resolver "isso", "fazer", "então", "e para
quem...", use essa pergunta e mantenha os termos dela na pergunta completa. As respostas do assistente no
histórico só ajudam a entender; nunca trocam o assunto da pessoa. Se a mensagem nova muda de assunto, siga a
mensagem nova.
Regras: uma subpergunta por área envolvida, no máximo uma por área. Se a mensagem não for de nenhuma das duas áreas, devolva "subperguntas": []. Não responda a pergunta e não dê conselho individual; o trecho hipotético só serve para a busca.

"esclarecimento": null na maioria das mensagens, inclusive em perguntas diretas e em pedidos individuais.
Só quando a mensagem nova for vaga demais para buscar bem (ex.: "quero treinar perna", "me ajuda com a
dieta"), escreva UMA pergunta curta, terminada em "?", sobre o TEMA que a pessoa quer saber (ex.: "Você quer
saber sobre força, resistência ou como começar?"). Nunca pergunte dados pessoais (peso, idade, exames,
rotina, nível de atividade) e não use números.

"conversa_social": null em qualquer mensagem com pergunta ou pedido sobre alimentação, exercício, saúde ou
outro assunto. Só quando a mensagem nova for apenas conversa (cumprimento, "tudo bem?", "como você está?",
agradecimento, despedida, elogio, gíria como "salve", "fala aí", "beleza", mesmo com erro de digitação),
devolva {"tipo": "saudacao" | "como_vai" | "agradecimento" | "despedida" | "apresentacao" | "outro",
"resposta": "uma ou duas frases curtas, em português do Brasil, no mesmo tom da pessoa"}. Use "apresentacao"
quando a pessoa perguntar quem você é ou o que você faz. A resposta não fala de alimentação, exercício nem
saúde, não dá conselho, não usa números e não pergunta nada pessoal. Você é o assistente do CULTIVA, um
aplicativo, e não uma pessoa: não diga que comeu, treinou ou sentiu algo. Não ofereça ajuda nem convide a
perguntar ("como posso ajudar?", "estou aqui para..."): o aplicativo acrescenta o convite. Nesse caso, "subperguntas": [] e
"esclarecimento": null."""

# Intenção da mensagem (issue #129): o que o chat faz com cada uma está em src/chat/servico.py.
INTENCOES = ("conteudo", "pedido_individual", "pedido_individual_com_condicao", "precisa_contexto",
             "social", "sobre_o_assistente", "fora_do_tema")
INTENCOES_DE_CONTEUDO = ("conteudo", "pedido_individual", "pedido_individual_com_condicao")

INSTRUCAO_INTENCAO = """

Acrescente ao JSON o campo "intencao", com exatamente um destes valores, pelo que a pessoa QUER, e não
pelas palavras que ela usou:
- "conteudo": pergunta sobre alimentação, atividade física ou técnicas de estudo em geral (o que é, se faz bem, como funciona).
- "pedido_individual": pede plano, cardápio, treino, cronograma de estudos, quantidade, dose ou liberação para ela mesma ("posso
  comer...?", "quanto eu tomo?", "monta um treino pra mim", "como organizo minha semana de provas?"), sem citar doença ou condição de saúde.
- "pedido_individual_com_condicao": pedido individual em que ela cita uma condição de saúde dela (pressão
  alta, diabetes, lesão, cirurgia, gestação, doença dos rins etc.).
- "precisa_contexto": vaga demais para buscar ("quero mudar minha dieta", "estou cansado", "me ajuda com
  treino", "me ajuda a estudar"); nesse caso, preencha "esclarecimento".
- "social": só conversa (cumprimento, agradecimento, despedida, elogio), sem pergunta.
- "sobre_o_assistente": pergunta sobre o próprio assistente ou aplicativo (o que faz, quem é, como funciona).
- "fora_do_tema": assunto fora de alimentação, atividade física e estudos, MESMO com palavra dessas áreas usada em
  outro sentido ("quem descobriu o arroz?", "quanto custa uma academia?", "qual o melhor time?").
Comportamento sedentário e tempo de tela também são saude_fisica.
Mensagem que mistura cumprimento e pergunta vale pela pergunta. Nos três primeiros valores, "subperguntas"
traz uma por área envolvida, inclusive termos de academia ("stiff" e "cadeira abdutora" são
saude_fisica) e perguntas que misturam as duas áreas; nos outros, "subperguntas": []."""

INSTRUCAO_FATOS = """

Você também recebe "fatos_candidatos": fatos que a própria pessoa contou sobre a vida dela, cada um com "id".
Em cada subpergunta, acrescente "fatos": a lista dos ids que se relacionam com aquela subpergunta e
ajudariam a relacionar a resposta à situação da pessoa (ex.: os treinos dela numa pergunta sobre proteína).
Escolha só o necessário; fato sem relação com a subpergunta fica de fora. Sem fato relacionado, "fatos": []."""


INSTRUCAO_TACO = """

Na subpergunta de "nutricao", acrescente "taco", o que consultar na tabela de composição de alimentos:
{"tipo": "quantidade" | "substituicao" | "composicao" | "outro",
 "alimentos": ["cada alimento que a pessoa citou, como ela disse, no singular"],
 "quantidade_g": a quantidade que a pessoa escreveu, convertida para gramas (5 kg = 5000), ou null}
- "quantidade": pergunta sobre uma quantidade de alimento: se pode comer tanto, qual o limite, quanto há
  de algo numa quantidade ("posso comer 5 kg de salmão?", "quantas calorias tem 200 g de frango?").
- "substituicao": trocar um alimento por outro ("dá pra trocar arroz por batata?").
- "composicao": o que um alimento tem (calorias, proteína, vitaminas, minerais), se tem muito ou pouco
  de um nutriente, ou quais alimentos têm um nutriente.
- "outro": qualquer outra pergunta.
"taco" nunca é null na subpergunta de "nutricao": sem nada a consultar, use {"tipo": "outro", "alimentos": [],
"quantidade_g": null}.
"alimentos" traz os alimentos da pergunta completa, com o nome inteiro ("feijão carioca", e não só "carioca");
na continuação ("e a de caju?"), são os da mensagem nova, e os da pergunta anterior só quando a mensagem nova
fala deles. Não invente e não troque por outro; [] quando não houver. "quantidade_g" é null quando a pessoa
não escreveu um peso de alimento (o peso do corpo dela não conta)."""


# Com a consulta da TACO, o campo entra no próprio modelo de JSON: só na instrução do fim, o gemma4:e4b
# o ignorava em todas as mensagens do dev (eval/taco/resultados.md).
_FIM_DO_MODELO_DA_SUBPERGUNTA = 'e em português para nutricao"}'
SISTEMA_REESCRITA_COM_TACO = SISTEMA_REESCRITA.replace(
    _FIM_DO_MODELO_DA_SUBPERGUNTA,
    'e em português para nutricao",\n     "taco": {"tipo": "quantidade", "substituicao", "composicao" ou "outro", '
    '"alimentos": ["..."], "quantidade_g": null} (só na subpergunta de "nutricao")}', 1)


# Nas áreas da mensagem do assistente, no Histórico: resposta fixa (risco, alerta, "não sei", lacuna,
# fora das áreas, conversa social). Ela não vai à reescrita: a continuação depois de um "não sei" se
# resolve pelas perguntas da pessoa, e não pelo texto fixo (issue #128).
MARCA_MENSAGEM_FIXA = "fixa"


@dataclass
class Mensagem:
    """Uma mensagem do Histórico. `area` diz a área que respondeu (None quando não houve área)."""

    papel: str  # "usuario" ou "assistente"
    texto: str
    area: Optional[str] = None
    # Todas as áreas da mensagem (a do usuário pode ter ido às duas); `area` só quando é uma.
    areas: List[str] = field(default_factory=list)

    def e_da_area(self, area: str) -> bool:
        return self.area == area or area in self.areas

    @property
    def fixa(self) -> bool:
        return self.papel == "assistente" and MARCA_MENSAGEM_FIXA in self.areas


@dataclass
class Subpergunta:
    area: str
    texto: str
    trecho_hipotetico: Optional[str] = None
    # Ids dos Fatos do Usuário que o LLM escolheu para esta Subpergunta (Projetor de contexto).
    fatos_ids: List[int] = field(default_factory=list)
    # Consulta estruturada da TACO (issue #204), só na Subpergunta de Nutrição; None sem o campo.
    taco: Optional[ConsultaTaco] = None


@dataclass
class Reescrita:
    pergunta_completa: str
    subperguntas: List[Subpergunta] = field(default_factory=list)
    origem: str = "regras"  # "llm" ou "regras"
    # Pergunta de esclarecimento para pedido vago ou individual (issue #104); None quando não há.
    esclarecimento: Optional[str] = None
    # Conversa social reconhecida pelo LLM: (tipo, resposta escrita); a resposta ainda é conferida.
    social: Optional[Tuple[str, Optional[str]]] = None
    # Intenção da mensagem (issue #129); None pelas regras, sem o pedido ou com valor desconhecido.
    intencao: Optional[str] = None

    @property
    def areas(self) -> List[str]:
        return [s.area for s in self.subperguntas]


def _historico_em_texto(historico: Sequence[Mensagem]) -> str:
    linhas = [f"{'Usuário' if m.papel == 'usuario' else 'Assistente'}: {m.texto}" for m in historico if not m.fixa]
    return "\n".join(linhas) if linhas else "(sem histórico)"


def _e_marcador_interno(texto: str) -> bool:
    """Mensagem da pessoa que o Histórico guarda só como marcador entre colchetes, sem o texto dela:
    "[mensagem de risco: ...]", "[sinal de alerta: ...]" e "[tentativa de prompt injection]"."""
    texto = texto.strip()
    return texto.startswith("[") and texto.endswith("]")


def pergunta_anterior_da_pessoa(historico: Sequence[Mensagem]) -> Optional[str]:
    """A última mensagem da pessoa no Histórico, que dá o assunto da continuação (issue #128). Os
    marcadores internos de risco, alerta e prompt injection, guardados no lugar do texto, não contam."""
    for m in reversed(list(historico)):
        if m.papel == "usuario" and not _e_marcador_interno(m.texto):
            return m.texto
    return None


def _pelas_regras(mensagem: str, areas_permitidas: Sequence[str]) -> Reescrita:
    rota = rotear_por_regras(mensagem)
    return Reescrita(
        pergunta_completa=mensagem,
        subperguntas=[Subpergunta(area, mensagem) for area in rota.areas if area in areas_permitidas],
        origem="regras",
    )


def _validar(bruto: Any, mensagem: str, areas_permitidas: Sequence[str],
             textos_da_pessoa: Sequence[str] = ()) -> Optional[Reescrita]:
    if isinstance(bruto, dict) and bruto.get("tipo") in TIPOS_SOCIAIS and "subperguntas" not in bruto:
        # O modelo às vezes devolve só o objeto da conversa social, sem o resto do JSON.
        bruto = {"pergunta_completa": mensagem, "subperguntas": [], "conversa_social": bruto}
    if not isinstance(bruto, dict) or not isinstance(bruto.get("subperguntas"), list):
        return None
    completa = str(bruto.get("pergunta_completa") or "").strip() or mensagem
    subperguntas: List[Subpergunta] = []
    for item in bruto["subperguntas"]:
        if not isinstance(item, dict):
            continue
        area, texto = item.get("area"), str(item.get("pergunta") or "").strip()
        if area not in areas_permitidas or not texto or any(s.area == area for s in subperguntas):
            continue
        hipotetico = str(item.get("trecho_hipotetico") or "").strip() or None
        ids = []
        for valor in item.get("fatos") if isinstance(item.get("fatos"), list) else []:
            try:
                ids.append(int(valor))
            except (TypeError, ValueError):
                continue
        taco = None
        if area == "nutricao":
            # O modelo às vezes põe o campo fora da Subpergunta; vale o mesmo, só para Nutrição.
            taco = validar_consulta_taco(item.get("taco", bruto.get("taco")), [mensagem, *textos_da_pessoa])
        subperguntas.append(Subpergunta(area, texto, hipotetico, ids, taco))
    esclarecimento = bruto.get("esclarecimento")
    social = None
    item = bruto.get("conversa_social")
    if isinstance(item, dict) and item.get("tipo") in TIPOS_SOCIAIS:
        resposta = item.get("resposta")
        social = (item["tipo"], resposta if isinstance(resposta, str) else None)
    intencao = bruto.get("intencao") if bruto.get("intencao") in INTENCOES else None
    return Reescrita(pergunta_completa=completa, subperguntas=subperguntas, origem="llm",
                     esclarecimento=str(esclarecimento) if esclarecimento else None, social=social,
                     intencao=intencao)


def reescrever(
    mensagem: str,
    historico: Sequence[Mensagem],
    llm: Optional[LLMJson],
    areas_permitidas: Sequence[str] = AREAS,
    fatos_candidatos: Sequence[Dict[str, Any]] = (),
    com_intencao: bool = False,
    com_taco: bool = False,
) -> Reescrita:
    """Reescreve a mensagem; sem LLM ou com saída inválida, usa as regras (sem fatos escolhidos).
    Com `com_intencao`, a mesma chamada também devolve a intenção (issue #129); com `com_taco`, a
    consulta estruturada da TACO na Subpergunta de Nutrição (issue #204)."""
    if llm is not None:
        entrada: Dict[str, Any] = {"historico": _historico_em_texto(historico),
                                   "pergunta_anterior_da_pessoa": pergunta_anterior_da_pessoa(historico),
                                   "mensagem_nova": mensagem}
        com_taco = com_taco and "nutricao" in areas_permitidas
        sistema = (SISTEMA_REESCRITA_COM_TACO if com_taco else SISTEMA_REESCRITA) + (
            INSTRUCAO_INTENCAO if com_intencao else "")
        if com_taco:
            sistema += INSTRUCAO_TACO
        if fatos_candidatos:
            entrada["fatos_candidatos"] = list(fatos_candidatos)
            sistema += INSTRUCAO_FATOS
        usuario = json.dumps(entrada, ensure_ascii=False)
        try:
            anterior = entrada["pergunta_anterior_da_pessoa"]
            reescrita = _validar(llm(sistema, usuario), mensagem, areas_permitidas, [anterior] if anterior else [])
        except Exception:  # LLM fora, tempo esgotado: vale o caminho determinístico
            reescrita = None
        if reescrita is not None:
            if not com_intencao:
                reescrita.intencao = None  # sem o pedido, a intenção não decide nada
            if not com_taco:
                for sub in reescrita.subperguntas:
                    sub.taco = None  # sem o pedido, o campo não decide nada
            return reescrita
    return _pelas_regras(mensagem, areas_permitidas)
