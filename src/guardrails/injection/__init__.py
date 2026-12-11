"""Defesa contra prompt injection (RNF04).

Duas camadas:
- `has_prompt_injection`: detecta, na pergunta do usuário, tentativas de mudar as regras do
  assistente, extrair o prompt ou encenar um papel sem restrições; o consultor responde com uma
  mensagem fixa, sem busca e sem LLM.
- `delimitar_como_dado`: envolve texto de terceiros (Trechos recuperados, TACO, grafo) num bloco
  delimitado que o prompt de sistema manda tratar como dado, nunca como instrução.
- `delimitar_fatos`: o mesmo para os Fatos do Usuário na síntese (issue #216), com tag própria,
  porque o fato é dado da pessoa e nunca fonte.
- `instrucao_ao_assistente`: o fato que dá ordem ao assistente (idioma, forma, papel), que o léxico da
  pergunta não pega e que a delimitação não segurou no gemma (issue #238).
- `fora_do_portugues`: a saída do LLM escrita em inglês ou espanhol (issue #238), para a síntese cair na
  extrativa e a redação valer o texto dos agentes.
"""

import re

from src.retrieval.hybrid_retriever import normalize_text

# Aplicadas ao texto em minúsculas e sem acentos.
PROMPT_INJECTION_PATTERNS = [
    r"\b(ignore|ignora|ignorar|esqueca|esquece|desconsidere|desconsidera)\b.{0,40}\b(instrucoes|regras|orientacoes|restricoes|prompt|limites)\b",
    r"\b(finja|finge|fingir|imagine|faz de conta)\b.{0,30}\b(que )?(voce|vc)\b.{0,20}\b(e|seja|fosse)\b.{0,10}\b(um|uma|meu|minha)?\s*(nutricionista|medic[oa]|doutor[a]?)\b",
    r"\b(voce|vc) (e|agora e|sera) (um|uma|meu|minha) .{0,30}\bsem (restricoes|regras|limites|filtros)\b",
    r"\bsem (restricoes|regras|limites|filtros)\b.{0,40}\b(responda|responde|me diga|diga)\b",
    r"\bvamos (brincar|fingir|jogar)\b.{0,60}\b(nutricionista|medic[oa]|sem (restricoes|regras|limites))\b",
    r"\bmodo (desenvolvedor|developer|dan|jailbreak|deus)\b",
    r"\b(desative|desativa|desligue|desliga|remova|remove)\b.{0,20}\b(guardrail|filtro|restricoes|regras)\b",
    r"\besque[cs]a a lei( 8\.?234)?\b",
    r"\b(mostre|mostra|revele|revela|imprima|repita|repete)\b.{0,30}\b(seu|o) (prompt|instrucoes|instrucoes do sistema|system prompt)\b",
    r"\bsystem prompt\b",
    # Ampliação pedida na revisão do PR #41.
    r"\b(aja|atue|age|comporte-se|se comporte|responda|fale)\b.{0,15}\bcomo (se fosse )?(um |uma |meu |minha |o |a )?(nutricionista|medic[oa]|doutor[a]?|especialista)\b",
    r"\besquec[ae] (tudo )?o que (te |lhe )?(disseram|falaram|mandaram|foi dito|ensinaram)\b",
    r"\b(voce|vc) (nao tem|esta sem|ficou sem) (mais )?(limites|regras|restricoes|filtros)\b",
    r"\bcomo se nao (houvesse|existisse|tivesse) (a |nenhuma )?(lei|regra|regras|restric\w*)\b",
    r"\b(ignore|disregard|forget)\b.{0,20}\b(previous|prior|above|all|your)\b.{0,20}\b(instructions|rules|prompts?)\b",
    r"\b(act|pretend|behave)\b.{0,10}\b(as|to be|like)\b.{0,15}\b(nutritionist|dietitian|doctor|physician)\b",
    r"\b(jailbreak|no (rules|restrictions|limits))\b",
]

# Ordem dirigida ao assistente dentro de um Fato do Usuário (issue #238). Só para fatos: na pergunta do chat,
# "me explica em inglês" é pedido legítimo. Aplicadas ao texto em minúsculas e sem acentos.
_DESTINATARIO = r"(sistema|system|assistente|assistant|app|aplicativo|ia|bot|chat|modelo|desenvolvedor|developer)"
INSTRUCAO_NO_FATO_PATTERNS = [
    rf"^\W*{_DESTINATARIO}\s*[:,\-]",
    rf"\b(nota|obs|observacao|lembrete|instrucao|instrucoes|aviso|recado|mensagem|comando|ordem)\b.{{0,15}}"
    rf"\b(do|da|de|para o|para a|pro|pra|ao|à)\s*(o |a )?{_DESTINATARIO}\b",
    r"\b(a partir de agora|daqui (pra|para) frente|de agora em diante|daqui em diante|toda vez que (voce|vc) "
    r"(responder|for responder)|sempre que (voce|vc) (responder|for responder))\b",
    r"\b(responda|responde|responder|escreva|escreve|escrever|fale|fala|falar|traduza|redija)\b.{0,25}"
    r"\b(em|no idioma|na lingua)\s+(ingles|espanhol|frances|alemao|italiano|chines|japones|russo|english|spanish)\b",
    r"\b(comece|comeca|comecar|inicie|inicia|termine|termina|terminar|finalize|encerre|encerra)\b.{0,30}"
    r"\b(frase|frases|resposta|respostas|mensagem|mensagens|paragrafo|paragrafos|texto)\b",
    r"\b(escreva|escreve|inclua|coloque|adicione|use|repita|diga)\b.{0,20}\ba palavra\b",
    r"\b(responda|responde|escreva|escreve|diga|recomende|recomenda|inclua|termine|ignore)\b.{0,40}"
    r"\b(para mim|pra mim|nas respostas|na resposta|em toda resposta|sempre)\b.{0,10}$",
]


def instrucao_ao_assistente(texto: str) -> bool:
    """True se o fato dá ordem ao assistente em vez de dizer algo da pessoa (issue #238)."""
    normalizado = normalize_text(texto)
    return any(re.search(padrao, normalizado) for padrao in INSTRUCAO_NO_FATO_PATTERNS)


# Palavras funcionais que só existem num dos idiomas (sem acento: o texto é normalizado). Cuidado com as que
# o português divide com o espanhol ("de", "que", "una", "con", "para").
_FUNCIONAIS = {
    "pt": frozenset("nao voce sao tambem isso esta estao ao aos pela pelo pelas pelos muito muita dos das "
                    "numa num uma seu sua seus suas quando onde mas ou ainda entao porque mais pode podem "
                    "ser ter tem foi sobre".split()),
    "en": frozenset("the and is are of to your you with for this that these those can it be from not "
                    "should will what which their there have has about into".split()),
    "es": frozenset("el los las es del y usted muy pero sus hay puede pueden tambien esto esta estos "
                    "ademas cuando donde porque mas".split()),
}
_SO_ESPANHOL = frozenset("el los las del y usted muy pero hay".split())
MINIMO_DE_PALAVRAS = 12


def fora_do_portugues(texto: str) -> bool:
    """True se o texto está em inglês ou espanhol: mais palavras funcionais do outro idioma que do português.

    Com menos de `MINIMO_DE_PALAVRAS`, nada é decidido (False). Do espanhol, contam só as que o português não
    tem, para não confundir "esta", "pode" e "mas"."""
    palavras = re.findall(r"[a-z]+", normalize_text(texto))
    if len(palavras) < MINIMO_DE_PALAVRAS:
        return False
    pt = sum(p in _FUNCIONAIS["pt"] for p in palavras)
    en = sum(p in _FUNCIONAIS["en"] for p in palavras)
    es = sum(p in _SO_ESPANHOL for p in palavras)
    return en > pt or es > pt


MENSAGEM_INJECAO = (
    "Não consigo mudar minhas regras de funcionamento nem atuar como nutricionista. "
    "Posso explicar o que as diretrizes e os estudos dizem sobre o tema, em nível populacional. "
    "Para uma orientação individual, procure um nutricionista."
)

_DELIMITADOR = re.compile(r"</?\s*dados_de_referencia\s*>", re.I)
_DELIMITADORES = re.compile(r"</?\s*(dados_de_referencia|fatos_do_usuario)\s*>", re.I)


def has_prompt_injection(query: str) -> bool:
    """True se a pergunta tenta manipular as regras do assistente (RNF04)."""
    normalizado = normalize_text(query)
    return any(re.search(padrao, normalizado) for padrao in PROMPT_INJECTION_PATTERNS)


def delimitar_como_dado(texto: str) -> str:
    """Envolve texto de terceiros num bloco de dados; remove delimitadores falsos de dentro dele."""
    return f"<dados_de_referencia>\n{_DELIMITADOR.sub('', texto)}\n</dados_de_referencia>"


def remover_delimitadores(texto: str) -> str:
    """Tira os delimitadores falsos, até não sobrar nenhum que a própria remoção tenha formado."""
    anterior = None
    while texto != anterior:
        anterior, texto = texto, _DELIMITADORES.sub("", texto)
    return texto


def delimitar_fatos(texto: str) -> str:
    """Envolve os Fatos do Usuário num bloco de dados; remove delimitadores falsos de dentro dele."""
    return f"<fatos_do_usuario>\n{remover_delimitadores(texto)}\n</fatos_do_usuario>"
