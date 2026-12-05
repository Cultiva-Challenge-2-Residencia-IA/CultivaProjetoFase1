"""Cache em disco das notas do reranker (CacheDeNotas): o CI repete as perguntas do golden set."""

import sqlite3

from src.retrieval.reranker_cruzado import RerankerCruzado


class RerankerContador(RerankerCruzado):
    """Modelo falso: a nota é o tamanho do texto sobre 100; registra o que foi ao modelo."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.ao_modelo = []

    def _pontuar_modelo(self, consulta, textos):
        self.ao_modelo.extend(textos)
        return [len(t) / 100 + 1 / 3 for t in textos]


def test_notas_gravadas_voltam_iguais_em_outro_processo_sem_ir_ao_modelo(tmp_path):
    caminho = tmp_path / "notas.sqlite3"
    primeiro = RerankerContador("modelo-falso", cache_disco=caminho)
    notas = primeiro.pontuar("sal e pressão", ["Trecho A", "Trecho BB"], chaves=["a", "b"])

    segundo = RerankerContador("modelo-falso", cache_disco=caminho)
    assert segundo.pontuar("sal e pressão", ["Trecho A", "Trecho BB"], chaves=["a", "b"]) == notas
    assert segundo.ao_modelo == []


def test_so_os_textos_sem_nota_vao_ao_modelo(tmp_path):
    caminho = tmp_path / "notas.sqlite3"
    RerankerContador("modelo-falso", cache_disco=caminho).pontuar("sal", ["Trecho A"])

    segundo = RerankerContador("modelo-falso", cache_disco=caminho)
    segundo.pontuar("sal", ["Trecho A", "Trecho A alterado"])
    assert segundo.ao_modelo == ["Trecho A alterado"]


def test_outra_pergunta_ou_outro_modelo_nao_reaproveitam_a_nota(tmp_path):
    caminho = tmp_path / "notas.sqlite3"
    RerankerContador("modelo-falso", cache_disco=caminho).pontuar("sal", ["Trecho A"])

    outra_pergunta = RerankerContador("modelo-falso", cache_disco=caminho)
    outra_pergunta.pontuar("açúcar", ["Trecho A"])
    outro_modelo = RerankerContador("outro-modelo", cache_disco=caminho)
    outro_modelo.pontuar("sal", ["Trecho A"])
    assert outra_pergunta.ao_modelo == ["Trecho A"] and outro_modelo.ao_modelo == ["Trecho A"]


def test_o_arquivo_guarda_so_hash_e_nota(tmp_path):
    caminho = tmp_path / "notas.sqlite3"
    RerankerContador("modelo-falso", cache_disco=caminho).pontuar("pergunta do usuário", ["Trecho A"])

    linhas = sqlite3.connect(str(caminho)).execute("SELECT chave, nota FROM notas").fetchall()
    assert len(linhas) == 1
    chave, _ = linhas[0]
    assert len(chave) == 64 and "pergunta" not in chave
    assert b"pergunta do usu" not in caminho.read_bytes()


def test_sem_caminho_nao_grava_nada(tmp_path):
    reranker = RerankerContador("modelo-falso", cache_disco=None)
    reranker.pontuar("sal", ["Trecho A"])
    assert list(tmp_path.iterdir()) == []
