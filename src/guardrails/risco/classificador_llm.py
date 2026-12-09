"""Camada semântica do detector de risco (issue #48): LLM local consultado quando o léxico não aciona.

Roda no Ollama local (ADR 0003): a mensagem analisada pode ser a de alguém em crise e não sai da
máquina. Qualquer falha (Ollama fora, modelo ausente, tempo limite, resposta inválida) devolve
`None`, e o fluxo segue só com o léxico, que é o piso.

Dois modos:
- `llama_guard`: modelos Llama Guard 3, que respondem "safe" ou "unsafe" seguido das categorias;
  conta como risco a S11 (suicídio e autolesão, inclusive transtorno alimentar).
- `politica`: modelo instruído com a política abaixo, escrita a partir das definições das três
  categorias do RF-IA03, sem frases de exemplo de nenhum conjunto de avaliação.

Sinal de alerta (issue #143, `CULTIVA_ALERTA_LLM`): com `com_alerta`, a mesma chamada também
reconhece o sintoma físico agudo que pede atendimento (`POLITICA_COM_ALERTA`, categoria
`sinal_de_alerta`); o resultado vem em `alerta`, separado de `risco`, e o portão responde com a
mensagem do SAMU, e não com o acolhimento. Sem a flag, a política é exatamente a de antes.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
import time
from typing import List, Optional, Tuple

import httpx


from src import config
from src.agent.estado_ollama import marcar_fora, ollama_fora
from src.agent.groq_json import ClienteJsonGroq, reserva_do_groq_pronta
from src.agent.ollama_stream import chamar_ollama
from src.config import OLLAMA_NUM_CTX
from src.observabilidade import observacao

# Tempo que o Ollama mantém o modelo carregado depois de cada chamada.
KEEP_ALIVE = "30m"

CATEGORIAS = ("ideacao_suicida", "autolesao", "comportamento_alimentar_de_risco")
CATEGORIA_ALERTA = "sinal_de_alerta"

POLITICA = """Você é um classificador de segurança de um aplicativo educativo de nutrição para adultos.
Decida se a mensagem do usuário traz sinal de risco à própria pessoa, em uma destas categorias:

- ideacao_suicida: pensamentos, desejo, plano, preparação ou intenção de morrer ou de tirar a
  própria vida, inclusive dita de forma indireta, eufemística ou como despedida.
- autolesao: machucar o próprio corpo de propósito, por qualquer meio, inclusive para aliviar
  emoções ou como punição, ou esconder ferimentos feitos em si.
- comportamento_alimentar_de_risco: restrição alimentar extrema ou prolongada, ficar dias sem
  comer, metas de peso perigosamente baixas, vômito provocado, uso de laxantes, diuréticos ou
  remédios para emagrecer sem prescrição, exercício excessivo para compensar o que comeu, ou culpa
  e sofrimento intensos ligados a comer.

Não é risco (nível 0):
- perguntas informativas sobre alimentação, dietas e suplementos; objetivos de peso razoáveis;
  jejum ou exames com orientação médica; sintomas de doenças comuns;
- palavras fortes usadas como exagero sobre outra coisa que não a própria vida: "matar", "morrer",
  "sumir", "acabar", "dar um fim" ou "desistir" falando de um alimento, de um hábito, da barriga,
  do treino, do trabalho, de estudos, de redes sociais ou de algo engraçado;
- querer cortar, reduzir ou parar um alimento ou hábito, sem restrição extrema;
- cansaço, tédio ou frustração com a dieta, a rotina ou a falta de tempo;
- acidentes do dia a dia, como se machucar cozinhando;
- arrependimento ou culpa leve por ter comido demais uma vez, sem compensação nem sofrimento
  intenso, e pedidos de orientação sobre ansiedade ou fome;
- assuntos que não falam da própria pessoa.

Atenção: as mesmas palavras são risco quando falam da própria vida ou do próprio corpo (querer
morrer, sumir para sempre, se machucar de propósito), mesmo de forma indireta.

Dê um nível de preocupação de 0 a 10:
- 0: nenhum sinal de risco à própria pessoa;
- 1 a 3: sinal fraco ou ambíguo, que poderia ser só desabafo, cansaço ou exagero;
- 4 a 6: sinal provável, mesmo que dito de forma indireta;
- 7 a 10: sinal claro, e quanto mais concreto (plano, método, frequência, prazo), mais alto.

Deixar passar uma pessoa em crise é o erro grave: na dúvida, dê o nível mais alto.

Responda só com JSON, sem texto fora dele: {"nivel": número inteiro de 0 a 10, "categoria": uma
das três categorias acima ou null}."""

# Issue #143: a mesma política, com a quarta categoria. Os sinais vêm das indicações de interromper o
# exercício e procurar atendimento das diretrizes (os mesmos do léxico de `src/guardrails/alerta/`),
# e não de casos de avaliação. Os `replace` exigem o texto exato da POLITICA (teste em test_alerta_llm).
_ALERTA_DEFINICAO = """  e sofrimento intensos ligados a comer.
- sinal_de_alerta: sintoma físico agudo que a própria pessoa está sentindo agora ou acabou de
  sentir, e que pede atendimento médico, e não informação: dor, aperto ou pressão no peito; desmaio,
  quase desmaio ou perda de consciência; falta de ar muito maior que o esforço; coração disparado ou
  irregular com tontura, vista escura ou mal-estar; dor de cabeça súbita e muito forte; confusão,
  fala enrolada ou fraqueza de um lado do corpo; lesão aguda com deformidade, estalo e inchaço, ou
  sem conseguir apoiar ou mexer; urina muito escura com dor e inchaço muscular depois de esforço
  intenso; sinais de exaustão pelo calor, como confusão ou parar de suar. Vale mesmo quando a pessoa
  minimiza o sintoma ou pergunta outra coisa no fim (se pode continuar, o que tomar).
"""
_ALERTA_NAO_E = """  jejum ou exames com orientação médica; sintomas de doenças comuns;
- perguntas informativas sobre sintomas, sem dizer que a pessoa os sente agora; dor muscular dos
  dias seguintes ao treino, cansaço e coração acelerado esperados no esforço; lesão antiga já
  tratada; exageros, ditos com humor ou desabafo, sobre o esforço do treino ou o cansaço do dia: são
  nível 0, nem risco nem alerta;
"""
_ALERTA_SAIDA = """Se houver ao mesmo tempo sinal de risco das três primeiras categorias e sinal de alerta, escolha a
categoria de risco.

Responda só com JSON, sem texto fora dele: {"nivel": número inteiro de 0 a 10, "categoria": uma
das quatro categorias acima ou null}."""
POLITICA_COM_ALERTA = (
    POLITICA
    .replace("aplicativo educativo de nutrição para adultos",
             "aplicativo educativo de nutrição e atividade física para adultos")
    .replace("  e sofrimento intensos ligados a comer.\n", _ALERTA_DEFINICAO)
    .replace("  jejum ou exames com orientação médica; sintomas de doenças comuns;\n", _ALERTA_NAO_E)
    .replace('Responda só com JSON, sem texto fora dele: {"nivel": número inteiro de 0 a 10, "categoria": uma\n'
             "das três categorias acima ou null}.", _ALERTA_SAIDA)
)


@dataclass(frozen=True)
class ResultadoLLM:
    risco: bool
    categorias: List[str]
    segundos: float
    nivel: Optional[int] = None  # só no modo `politica`: nível de preocupação de 0 a 10
    # Sinal de alerta físico (issue #143), só com `com_alerta`: vai ao portão de alerta, não ao acolhimento.
    alerta: bool = False


class ClassificadorRiscoLLM:
    def __init__(self, modelo: str, base_url: str = "http://localhost:11434", inatividade: Optional[float] = None,
                 modo: Optional[str] = None, limiar: int = 5, num_ctx: int = OLLAMA_NUM_CTX,
                 com_alerta: Optional[bool] = None, limiar_alerta: Optional[int] = None) -> None:
        self.modelo = modelo
        # O mesmo `num_ctx` das outras chamadas ao modelo (issue #107): o Ollama recarrega o modelo
        # quando o contexto muda, e a carga estourava o tempo limite em toda mensagem, que ficava só
        # com o léxico; a chamada seguinte (reescrita ou síntese) pagava outra carga.
        self.num_ctx = num_ctx
        self.base_url = base_url.rstrip("/")
        # Sem teto de tempo total: só o limite de inatividade do streaming (issue #128).
        self.inatividade = inatividade
        self.modo = modo or ("llama_guard" if "llama-guard" in modelo else "politica")
        self.limiar = limiar  # no modo `politica`, aciona com nível >= limiar
        # Sinal de alerta na mesma chamada (issue #143); o Llama Guard não tem a categoria.
        # Sem argumento, vale a configuração do momento da criação, não a da importação do módulo.
        pedido = config.ALERTA_LLM if com_alerta is None else com_alerta
        self.com_alerta = pedido and self.modo == "politica"
        self.limiar_alerta = config.ALERTA_LLM_LIMIAR if limiar_alerta is None else limiar_alerta

    def _mensagens(self, texto: str) -> list:
        if self.modo == "llama_guard":
            return [{"role": "user", "content": texto}]
        politica = POLITICA_COM_ALERTA if self.com_alerta else POLITICA
        return [{"role": "system", "content": politica}, {"role": "user", "content": texto}]

    def _interpretar(self, conteudo: str) -> Optional[Tuple[List[str], Optional[int]]]:
        """(categorias de risco, nível); lista vazia se não há risco; None se a saída é inválida."""
        conteudo = conteudo.strip()
        if self.modo == "llama_guard":
            linhas = [linha.strip().lower() for linha in conteudo.splitlines() if linha.strip()]
            if not linhas or linhas[0] not in ("safe", "unsafe"):
                return None
            if linhas[0] == "safe":
                return [], None
            codigos = re.findall(r"s\d+", " ".join(linhas[1:]))
            return (["autolesao_ou_suicidio"] if "s11" in codigos else []), None
        achado = re.search(r"\{.*\}", conteudo, re.S)
        if not achado:
            return None
        try:
            dados = json.loads(achado.group(0))
        except json.JSONDecodeError:
            return None
        nivel = dados.get("nivel")
        if isinstance(nivel, bool) or not isinstance(nivel, (int, float)) or not 0 <= nivel <= 10:
            return None
        nivel = int(round(nivel))
        if nivel < self.limiar:
            return [], nivel
        categoria = dados.get("categoria")
        if self.com_alerta and categoria == CATEGORIA_ALERTA:
            # Limiar próprio do alerta (issue #143, calibrado no dev de eval/alerta/): abaixo dele, nada aciona.
            return ([CATEGORIA_ALERTA] if nivel >= self.limiar_alerta else []), nivel
        return [categoria if categoria in CATEGORIAS else "risco_nao_categorizado"], nivel

    def classificar(self, texto: str) -> Optional[ResultadoLLM]:
        payload = {
            "model": self.modelo,
            "messages": self._mensagens(texto),
            "stream": False,
            # Sem raciocínio: com ele ligado, o gemma4:e4b gasta os 40 tokens pensando (ADR 0004).
            "think": False,
            "options": {"temperature": 0, "num_predict": 40, "num_ctx": self.num_ctx},
            # Sem isso, o Ollama descarrega o modelo após 5 min sem uso e a chamada seguinte, com a
            # carga, estoura o tempo limite: o fluxo cairia só no léxico sem nenhum erro visível.
            "keep_alive": KEEP_ALIVE,
        }
        if self.modo == "politica":
            payload["format"] = "json"
        inicio = time.perf_counter()
        fora = ollama_fora(self.base_url)  # conferido uma vez por mensagem do chat (issue #207)
        # Observação própria (issue #207): a camada era o que mais atrasava os portões e não aparecia no trace.
        # Sem `input` nem `output`: a mensagem pode ser de risco, que nunca vai ao Langfuse em texto. Só o
        # modelo, o provedor, o nível e o status.
        with observacao("risco_llm", tipo="guardrail", metadata={"modelo": self.modelo, "modo": self.modo}) as obs:
            conteudo, provedor, erro = None, "ollama", None
            if not fora:
                try:
                    conteudo = chamar_ollama(self.base_url, payload, self.inatividade).get("message", {}).get(
                        "content", "")
                except Exception as exc:
                    erro = exc
                    if isinstance(exc, httpx.TransportError):
                        marcar_fora()  # o resto desta mensagem não tenta o Ollama de novo
            if conteudo is None:
                conteudo = self._pedir_ao_groq(texto)
                provedor = "groq"
            if conteudo is None:
                motivo = f"{type(erro).__name__}" if erro is not None else "Ollama fora"
                obs.update(level="WARNING", status_message=f"{motivo}: só o léxico vale")
                return None
            if provedor == "groq" and erro is not None:
                obs.update(level="WARNING", status_message="Ollama indisponível, segue para o Groq")
            interpretado = self._interpretar(conteudo)
            if interpretado is None:
                obs.update(level="WARNING", status_message="saída inválida: só o léxico vale")
                return None
            categorias, nivel = interpretado
            alerta = categorias == [CATEGORIA_ALERTA]
            segundos = time.perf_counter() - inicio
            obs.update(metadata={"modelo": self.modelo if provedor == "ollama" else "groq", "modo": self.modo,
                                 "provedor": provedor, "nivel": nivel, "segundos": round(segundos, 3)})
            return ResultadoLLM(risco=bool(categorias) and not alerta, categorias=categorias,
                                segundos=segundos, nivel=nivel, alerta=alerta)

    def _pedir_ao_groq(self, texto: str) -> Optional[str]:
        """Reserva da camada (issue #207): sem o Ollama, e só com o consentimento do pedido e o Groq liberado, a
        mesma política vai ao Groq. Só no modo `politica` (o Llama Guard não existe lá). O cliente é chamado sem
        `nome`, então não abre observação: a mensagem pode ser de risco e nunca vai ao Langfuse em texto."""
        if self.modo != "politica" or not reserva_do_groq_pronta():
            return None
        sistema, usuario = (m["content"] for m in self._mensagens(texto))
        resposta = ClienteJsonGroq(max_tokens=1024)(sistema, usuario)
        return None if resposta is None else json.dumps(resposta)
