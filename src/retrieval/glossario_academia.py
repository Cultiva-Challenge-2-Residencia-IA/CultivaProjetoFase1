"""Glossário de academia da busca de Saúde Física (issue #138, camada 1).

As fontes de Saúde Física tratam de exercícios com o nome em inglês, dentro de estudos de hipertrofia
e treino de força. A pessoa escreve o nome da academia em português ("stiff", "cadeira abdutora",
"burrinho"), e a busca não acha o Trecho. Este glossário acrescenta à consulta os termos das fontes,
sem LLM: funciona no CI, é testável termo a termo e revisável pela equipe.

A base é a lista da issue #138 (enviada por um membro da equipe em 01/12/2026), com os acréscimos
propostos lá. Não acrescente termo a partir dos conjuntos de avaliação (`eval/relevancia/criterios.md`,
seção 7).

Só a consulta é expandida, e só no Agente de Saúde Física: os Trechos, o índice e os vetores não mudam,
e Nutrição não é afetada. Palavra ambígua só entra com o complemento que a torna exercício ("barra W",
e não "barra", que é também barra de cereal). Aqui ela pode ser mais solta que no vocabulário de
roteamento (`src/orquestrador/roteamento.py`), porque a pergunta já está em Saúde Física.

O glossário limita a busca, não o conteúdo: as fontes tratam de exercícios dentro de estudos, e uma
comparação direta entre duas máquinas provavelmente não existe nelas.
"""

import re
from typing import List, Pattern, Tuple

from src.retrieval.hybrid_retriever import normalize_text


def _termo(padrao: str) -> Pattern[str]:
    return re.compile(rf"\b(?:{padrao})\b")


# (padrão no texto normalizado, sem acentos e em minúsculas; termos acrescentados à consulta).
GLOSSARIO_ACADEMIA: List[Tuple[Pattern[str], str]] = [
    # Exercícios e máquinas
    (_termo(r"supino(?: reto)?"), "bench press"),
    (_termo(r"supino inclinado"), "incline bench press"),
    (_termo(r"supino (?:na )?maquina"), "chest press machine"),
    (_termo(r"voador|peck ?deck|pec ?deck"), "pec deck fly"),
    (_termo(r"crossover|cross over"), "cable crossover"),
    (_termo(r"puxada(?: alta| frontal| na polia| aberta| fechada)?|pulldown"), "lat pulldown"),
    (_termo(r"remada baixa"), "seated row"),
    (_termo(r"remada curvada"), "bent over row"),
    (_termo(r"remada unilateral|serrote"), "one-arm dumbbell row"),
    (_termo(r"remada"), "row"),
    (_termo(r"barra fixa"), "pull-up"),
    # "desenvolvimento" sozinho é também desenvolvimento motor (o Guia trata de crianças).
    (_termo(r"desenvolvimento (?:de ombros?|militar|com halter(?:es)?|na maquina|sentado)"), "shoulder press overhead press"),
    (_termo(r"elevacao lateral"), "lateral raise"),
    (_termo(r"elevacao frontal"), "front raise"),
    (_termo(r"crucifixo inverso|voador invertido"), "reverse fly"),
    (_termo(r"crucifixo"), "dumbbell fly"),
    (_termo(r"rosca(?: direta| alternada| concentrada)?"), "biceps curl"),
    (_termo(r"rosca martelo"), "hammer curl"),
    (_termo(r"rosca scott"), "preacher curl"),
    (_termo(r"triceps (?:na )?polia|triceps corda|triceps pulley"), "triceps pushdown"),
    (_termo(r"triceps testa"), "skull crusher lying triceps extension"),
    (_termo(r"agachamento(?: livre)?"), "squat"),
    (_termo(r"agachamento hack|hack"), "hack squat"),
    (_termo(r"agachamento bulgaro|bulgaro"), "bulgarian split squat"),
    (_termo(r"afundo|avanco"), "lunge"),
    (_termo(r"leg ?press|leg ?45"), "leg press"),
    (_termo(r"cadeira extensora|extensora"), "leg extension"),
    (_termo(r"cadeira flexora"), "seated leg curl"),
    (_termo(r"mesa flexora"), "lying leg curl"),
    (_termo(r"flexora"), "leg curl"),
    (_termo(r"(?:levantamento )?terra romeno|rdl"), "romanian deadlift"),
    # "stiff" em inglês é também rigidez ("stiffness"): busca como stiff-leg deadlift.
    (_termo(r"stiff"), "stiff-leg deadlift romanian deadlift"),
    (_termo(r"levantamento (?:de )?terra|deadlift"), "deadlift"),
    (_termo(r"terra sumo|sumo deadlift"), "sumo deadlift"),
    (_termo(r"elevacao pelvica|hip thrust"), "hip thrust"),
    (_termo(r"cadeira abdutora|abdutora|abducao de quadril"), "hip abduction machine"),
    (_termo(r"cadeira adutora|adutora|aducao de quadril"), "hip adduction machine"),
    (_termo(r"coice|gluteo (?:na )?polia|gluteo (?:no )?cabo"), "cable kickback glute"),
    (_termo(r"panturrilhas?"), "calf"),
    (_termo(r"elevacao de panturrilha|panturrilheira"), "calf raise"),
    (_termo(r"panturrilha em pe"), "standing calf raise"),
    (_termo(r"panturrilha sentad[oa]"), "seated calf raise"),
    (_termo(r"burrinho"), "donkey calf raise"),
    # "abdominal" sozinho é também dor ou gordura abdominal.
    (_termo(r"abdominais|abdominal (?:tradicional|supra|infra|crunch|na maquina)|fazer abdominal"), "crunch abdominal exercise"),
    (_termo(r"prancha"), "plank"),
    # Equipamentos
    (_termo(r"halter(?:es)?|halteres"), "dumbbell"),
    (_termo(r"barra w"), "ez bar"),
    (_termo(r"anilhas?"), "weight plates"),
    (_termo(r"(?:maquina )?smith"), "smith machine"),
    (_termo(r"maquina de polias?|polia|crossover"), "cable machine"),
    (_termo(r"gaiola(?: de agachamento)?"), "power rack"),
    (_termo(r"banco ajustavel"), "adjustable bench"),
    (_termo(r"esteira"), "treadmill"),
    (_termo(r"bicicleta ergometrica|bike ergometrica|ergometro"), "stationary bike cycle ergometer"),
    (_termo(r"simulador de escada|escada ergometrica"), "stair climber"),
    # Terminologia de treino
    (_termo(r"series?"), "sets"),
    (_termo(r"repeticoes|repeticao|reps?"), "repetitions"),
    (_termo(r"tempo de descanso|descanso entre (?:as )?series|intervalo entre (?:as )?series"), "rest interval rest time"),
    (_termo(r"grupos? muscular(?:es)?"), "muscle group"),
    (_termo(r"musculo[ -]alvo"), "target muscle"),
    (_termo(r"volume de treino|volume semanal"), "training volume"),
    (_termo(r"sobrecarga progressiva"), "progressive overload"),
    (_termo(r"amplitude(?: de movimento| completa| parcial)?"), "range of motion"),
    (_termo(r"falha(?: muscular| concentrica)?|ate a falha"), "muscle failure proximity to failure"),
    (_termo(r"multiarticular(?:es)?|exercicios? compostos?"), "compound multi-joint exercise"),
    (_termo(r"monoarticular(?:es)?|exercicios? isolados?"), "isolation single-joint exercise"),
    (_termo(r"divisao de treino|treino dividido|split|treino (?:abc|abcd|abcde|ab)"), "workout split training split"),
]


def termos_do_glossario(consulta: str) -> List[str]:
    """Os termos em inglês que o glossário acrescenta à consulta, sem repetição, na ordem da lista."""
    norm = normalize_text(consulta)
    termos: List[str] = []
    for padrao, expansao in GLOSSARIO_ACADEMIA:
        if padrao.search(norm) and expansao not in termos:
            termos.append(expansao)
    return termos


def expandir_consulta_academia(consulta: str) -> str:
    """A consulta com os termos das fontes acrescentados; sem termo do glossário, a mesma consulta."""
    termos = termos_do_glossario(consulta)
    return f"{consulta} {' '.join(termos)}" if termos else consulta
