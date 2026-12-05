"""Roteamento do Chat geral por regras (issue #99).

As regras decidem os casos claros, sem LLM, para o CI e o benchmark serem determinísticos: o
vocabulário de cada área conta, e a mensagem vai para a área ou as áreas com termo. Sem termo de
nenhuma área, a rota fica indecisa: o Orquestrador pede a decisão ao LLM local, quando há, ou
segue o comportamento anterior (Agente de Nutrição, que dá o "não sei" fora do domínio). Os
vocabulários foram escritos a partir das áreas, não dos casos de avaliação; termos que as duas
áreas usam do mesmo jeito ("peso", "sono") ficam de fora, para não acionar as duas à toa.
"""

from dataclasses import dataclass, field
import re
from typing import List

from src.retrieval.hybrid_retriever import normalize_text

AREA_NUTRICAO = "nutricao"
AREA_SAUDE_FISICA = "saude_fisica"
AREA_ESTUDOS = "estudos"
AREAS = (AREA_NUTRICAO, AREA_SAUDE_FISICA, AREA_ESTUDOS)

TERMOS_DE_ROTA_NUTRICAO = re.compile(
    r"\b(aliment\w*|comer|come|comem|comendo|comi|comida\w*|refeic\w*|dieta\w*|nutri\w*|caloria\w*|kcal"
    r"|proteic\w*|proteina\w*|carboidrat\w*|gordura\w*|lipid\w*|acucar\w*|adocante\w*|sal|sodio|vitamina\w*"
    r"|minera\w*|ferro|calcio|zinco|magnesio|potassio|fibra\w*|jejum|fome|saciedade|apetite|bebida\w*"
    r"|suplement\w*|whey|creatina|bcaa|ultraprocessad\w*|in natura|fruta\w*|verdura\w*|legume\w*"
    r"|hortalic\w*|feijao|arroz|carne\w*|leite|ovo\w*|cozinh\w*|receita\w*|cardapio\w*|lanche\w*|lanchar"
    r"|cafe|cha|refrigerante\w*|rotulo\w*|digest\w*|intestin\w*|glicemi\w*|diabet\w*|colesterol"
    r"|vegetarian\w*|vegan\w*|cetogenic\w*|low carb|gluten|lactose|probiotic\w*|oleo\w*|azeite|castanha\w*"
    r"|cereal\w*|tempero\w*"
    # Hidratação (issue #105): água e bebidas para repor líquidos e sais são tema das fontes de Nutrição.
    # "bebe" fica de fora: depois da normalização, é também "bebê".
    r"|hidrat\w*|isotonic\w*|eletrolit\w*|agua|beber|bebo|bebi"
    # Refeições e alimentos comuns (revisão do PR da #105: "Coxa de frango assada é saudável?").
    r"|frango|peixe\w*|almoc\w*|jantar|jantei|janta|cafe da manha)\b"
)

TERMOS_DE_ROTA_SAUDE_FISICA = re.compile(
    r"\b(exercic\w*|atividades? fisicas?|treino\w*|treinar|treinando|musculac\w*|academia|corrida\w*|correr"
    r"|corro|corre|caminhad\w*|caminhar|alongament\w*|alongar|aquecimento|aquecer|repetic\w*|agachament\w*"
    r"|flexo\w*|abdominai?s?|prancha|aerobic\w*|anaerobic\w*|sedentar\w*|lesao|lesoes|lesion\w*|lombar"
    r"|lombalgia|ciatic\w*|tendin\w*|entorse\w*|tornozelo\w*|joelho\w*|ombro\w*|manguito|coluna|postura"
    r"|reabilit\w*|fisioterap\w*|esporte\w*|atleta\w*|condicionamento|frequencia cardiaca|intensidade"
    r"|hiit|pilates|yoga|ioga|natacao|nadar|bicicleta|bike|pedal\w*|ciclismo|artrose|osteoartrit\w*"
    r"|patelofemoral|hipertrofia|musculo\w*|muscular\w*|overtraining|carga de treino"
    # Issue #105: partes do corpo que as fontes de dor e lesão tratam, gíria de academia e esportes.
    r"|costas|pescoco|quadril|pernas?|panturrilhas?|gluteos?|bracos?|cotovelos?|punhos?"
    r"|malhar|malho|malhando|malhacao|futebol|jogar bola|volei|basquete|danca|dancar|folego"
    # Termos ambíguos só com contexto (revisão do PR da #105): "canela" é também tempero, "coxa" é
    # também corte de frango, e "torci" é também torcer por um time.
    r"|canelite|dor\w* (?:na|nas|no|nos|da|das|de) (?:canela|coxa)s?|(?:canela|coxa)s? (?:doi|doem|doendo|dolorid\w*)"
    r"|torcao|torc(?:i|eu|er) (?:o|a|os|meu|minha|meus) (?:pe|pes|dedo\w*|mao|maos)"
    # Issue #138: exercícios e aparelhos de academia, como as pessoas escrevem. Só nomes que não têm
    # outro sentido comum; os ambíguos entram com o complemento que os torna exercício ("rosca" é também
    # pão, "crucifixo" é também objeto, "terra" e "puxada" são palavras comuns). "Burrinho" fica de fora
    # (é também xingamento); a elevação de panturrilha já entra por "panturrilha".
    r"|stiff|supino|leg ?press|levantamento (?:de )?terra|terra romeno|remada\w*|halter\w*|anilhas?"
    r"|kettlebells?|burpees?|polichinelos?|crossfit|calistenia|barra fixa|elevacao (?:lateral|pelvica)"
    r"|cadeira (?:abdutora|adutora|extensora|flexora)|mesa flexora|abdutora|adutora|extensora|flexora"
    r"|panturrilheira|biceps|triceps|quadriceps|isquiotibia\w*|deltoides?|peitora(?:l|is)"
    r"|rosca (?:direta|scott|martelo|alternada|concentrada|inversa)"
    r"|crucifixo (?:inverso|reto|inclinado|na maquina|com halter\w*)"
    r"|puxada (?:alta|baixa|frontal|aberta|fechada|na polia|pela frente|por tras)"
    # Lista da issue #138 (glossário de academia): os nomes sem outro sentido comum. Os ambíguos
    # ("voador", "burrinho", "esteira", "coice", "serrote", "avanço") só entram na expansão da busca de
    # Saúde Física (src/retrieval/glossario_academia.py); "barra" e "abdominal" sozinhos não entram em
    # nenhum dos dois, só com complemento ("barra fixa", "barra W", "abdominal tradicional").
    r"|crossover|elevacao frontal|terra sumo|maquina smith|maquina de polias?|gaiola de agachamento"
    r"|simulador de escada|bicicleta ergometrica|sobrecarga progressiva|amplitude de movimento"
    r"|falha muscular|divisao de treino"
    # "Séries" é também série de TV (revisão da #138): só com quantidade ou complemento de treino.
    r"|(?:quantas|\d+|duas|tres|quatro|cinco|seis) series?(?! (?:de |da |na )?(?:tv|televisao|netflix|filmes?|animes?|novelas?)\b)"
    r"|series? (?:por|ate|com|semanais|e repetic\w*)"
    # "Uma série de estudos" e "uma série de aditivos" são português comum (revisão do PR #151): depois
    # de "séries de", só número ou complemento de treino.
    r"|series? de (?:\d+|exercicios?|treino\w*|musculacao|forca|repetic\w*|agachament\w*|supino\w*|aquecimento))\b"
)

# Estudos (Etapa 1): "estudos" no plural ("estudos mostram que...", "estudos científicos") é
# pesquisa científica, não a área de Estudos; só entra com verbo/contexto de estudar ou termos
# acadêmicos próprios (provas, revisão espaçada, pomodoro, TCC etc.).
_TERMOS_FORTES_ESTUDOS = (
    r"estudar|estudando|estudei|estudo[su]?\s+(?:para|pra|na|no|da|do|de)\b|"
    r"(?:meus|seus|os|organizar|rotina de|cronograma de|plano de|tecnicas? de|metodo[s]? de|sess[aã]o de|sess[oõ]es de|horario de)\s+estudos?|"
    r"revisao espacada|pratica distribuida|recordacao ativa|active recall|spaced repetition|"
    r"intercalacao|pomodoro|flashcards?|mapas? menta(?:l|is)"
)
# Termos acadêmicos que também aparecem em perguntas de outras áreas ("posso comer antes da prova?",
# "treinar antes da aula"): só levam a Estudos quando nenhuma outra área tem termo na mensagem.
_TERMOS_FRACOS_ESTUDOS = (
    r"provas?|simulados?|faculdade|universidade|vestibular|enem|concursos?|"
    r"materias?|disciplinas?|aulas?|tcc|monografias?|semestre|aprendizagem|memorizacao"
)
TERMOS_FORTES_DE_ROTA_ESTUDOS = re.compile(rf"\b({_TERMOS_FORTES_ESTUDOS})\b")
TERMOS_DE_ROTA_ESTUDOS = re.compile(rf"\b({_TERMOS_FORTES_ESTUDOS}|{_TERMOS_FRACOS_ESTUDOS})\b")
TERMOS_DE_ESTUDOS = TERMOS_DE_ROTA_ESTUDOS


@dataclass
class Rota:
    """Áreas da mensagem pelas regras. `decidida` só quando uma única área tem termo."""

    areas: List[str] = field(default_factory=list)
    estudos: bool = False

    @property
    def decidida(self) -> bool:
        return len(self.areas) == 1


def areas_com_termo(texto: str) -> List[str]:
    norm = normalize_text(texto)
    areas = []
    if TERMOS_DE_ROTA_NUTRICAO.search(norm):
        areas.append(AREA_NUTRICAO)
    if TERMOS_DE_ROTA_SAUDE_FISICA.search(norm):
        areas.append(AREA_SAUDE_FISICA)
    if TERMOS_FORTES_DE_ROTA_ESTUDOS.search(norm) or (not areas and TERMOS_DE_ROTA_ESTUDOS.search(norm)):
        areas.append(AREA_ESTUDOS)
    return areas


def rotear_por_regras(mensagem: str) -> Rota:
    areas = areas_com_termo(mensagem)
    return Rota(areas=areas, estudos=(AREA_ESTUDOS in areas))
