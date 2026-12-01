"""Coletor de fontes por domínios confiáveis (issue #106), com transporte falso: o CI não usa a rede."""

import hashlib
import json
from pathlib import Path
import shutil
import sys

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "corpus/scripts"))

import coletar_fonte  # noqa: E402
from coletor_rede import (ColetaFalhou, DominioNaoPermitido, ListaDeDominios, Resposta, baixar,  # noqa: E402
                          detectar_formato)



def _pdf_de_teste() -> bytes:
    import pymupdf
    with pymupdf.open() as documento:
        documento.new_page().insert_text((72, 72), "Documento de teste do coletor")
        return documento.tobytes()


PDF = _pdf_de_teste()
MANIFESTO = """version: 1
sources:
  - id: fonte-existente
    title: Fonte existente
    institutions:
      - Ministério da Saúde
    year: 2020
    version: "2020-1ed"
    source_type: diretriz
    source: https://bvsms.saude.gov.br/existente.pdf
    license: pendente
    original_path: corpus/nutricao/originais/existente.pdf
    sha256: abc
    approval_status: aprovado

# Comentário do fim, que precisa ficar intacto.
#   linha 2 do comentário.
"""


class TransporteFalso:
    def __init__(self, respostas):
        self.respostas = respostas
        self.pedidas = []

    def __call__(self, url, tempo_limite, limite):
        self.pedidas.append(url)
        if url not in self.respostas:
            raise AssertionError(f"Requisição inesperada: {url}")
        return self.respostas[url]


def _ok(corpo, tipo="application/pdf"):
    return Resposta(200, {"content-type": tipo}, corpo)


def _redireciona(destino):
    return Resposta(302, {"location": destino}, b"")


@pytest.fixture
def lista():
    return ListaDeDominios.carregar(RAIZ / "corpus/fontes_confiaveis.yaml")


@pytest.fixture
def raiz(tmp_path):
    (tmp_path / "corpus/nutricao/originais").mkdir(parents=True)
    (tmp_path / "corpus/saudefisica/originais").mkdir(parents=True)
    (tmp_path / "corpus/saudefisica/originais/07-algo.pdf").write_bytes(b"%PDF-1.4 x")
    (tmp_path / "corpus/manifest.yaml").write_text(MANIFESTO, encoding="utf-8")
    shutil.copy(RAIZ / "corpus/fontes_confiaveis.yaml", tmp_path / "corpus/fontes_confiaveis.yaml")
    return tmp_path


def _args_coletar(*extras):
    return ["coletar", "--area", "saude_fisica", "--id", "nova-fonte", "--titulo", "Guia novo",
            "--instituicao", "Ministério da Saúde", "--ano", "2021", "--versao", "2021-1ed",
            "--tipo", "diretriz", *extras]


# Lista de domínios -------------------------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "https://iris.who.int/server/api/core/bitstreams/x/content",
    "https://who.int/publications/x.pdf",
    "https://bvsms.saude.gov.br/bvs/publicacoes/guia.pdf",
    "https://www.gov.br/saude/pt-br/guia.pdf",
    "https://www.nice.org.uk/guidance/ng59",
    "https://www.nhs.uk/live-well/exercise/",
    "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC1/fullTextXML",
    "https://pmc.ncbi.nlm.nih.gov/articles/PMC1/",
    "https://www.cdc.gov/physical-activity-basics/guidelines/adults.html",
    "https://WWW.CDC.GOV./x",
])
def test_lista_aceita_dominios_confiaveis(lista, url):
    assert lista.permitido(url)


@pytest.mark.parametrize("url", [
    "http://who.int/x.pdf",                          # sem HTTPS
    "https://evilwho.int/x.pdf",                     # não é subdomínio
    "https://who.int.exemplo.com/x.pdf",             # sufixo enganoso
    "https://www.gov.br/educacao/x.pdf",             # gov.br fora de /saude/
    "https://www.gov.br/saude/../educacao/x.pdf",    # caminho com ..
    "https://www.gov.br/saude/%2e%2e/educacao/x.pdf",
    "https://usuario:senha@who.int/x.pdf",
    "https://who.int:8443/x.pdf",
    "https://trust.nhs.uk/x.pdf",                    # só o portal nacional do NHS
    "https://www.ebi.ac.uk/outra-coisa/x",
    "https://doi.org/10.1/abc",
    "https://scielo.br/x.pdf",                       # pendente de decisão (RN16, issue #47)
    "https://www.gov.br/saude/..%5ceducacao/x.pdf",  # barra invertida codificada, normalizada pelo servidor
    "https://www.gov.br/saude/..\\educacao/x.pdf",
])
def test_lista_recusa_o_resto(lista, url):
    assert not lista.permitido(url)
    with pytest.raises(DominioNaoPermitido):
        lista.regra(url)


def test_redirecionamento_para_fora_da_lista_e_recusado_antes_da_requisicao(lista):
    transporte = TransporteFalso({"https://who.int/a.pdf": _redireciona("https://editora.exemplo.com/a.pdf")})
    with pytest.raises(DominioNaoPermitido):
        baixar("https://who.int/a.pdf", lista, transporte)
    assert transporte.pedidas == ["https://who.int/a.pdf"]


def test_redirecionamento_dentro_da_lista_e_registrado(lista):
    transporte = TransporteFalso({
        "https://apps.who.int/iris/a.pdf": _redireciona("https://iris.who.int/a.pdf"),
        "https://iris.who.int/a.pdf": _ok(PDF),
    })
    download = baixar("https://apps.who.int/iris/a.pdf", lista, transporte)
    assert download.url_final == "https://iris.who.int/a.pdf"
    assert [s["status"] for s in download.saltos] == [302, 200]


def test_redirecionamentos_em_laco_tem_limite(lista):
    transporte = TransporteFalso({"https://who.int/a": _redireciona("https://who.int/a")})
    with pytest.raises(ColetaFalhou):
        baixar("https://who.int/a", lista, transporte, max_saltos=3)


def test_formato_detecta_pdf_html_jats_e_recusa_o_resto():
    assert detectar_formato(PDF) == "pdf"
    assert detectar_formato(b"\xef\xbb\xbf<!DOCTYPE html><html></html>") == "html"
    assert detectar_formato(b'<?xml version="1.0"?>\n<!DOCTYPE article><article></article>') == "jats"
    with pytest.raises(ColetaFalhou):
        detectar_formato(b'{"erro": "nao encontrado"}')


# Coleta -----------------------------------------------------------------------------------------

def test_coletar_grava_original_registro_e_entrada_pendente_sem_tocar_no_resto(raiz):
    url = "https://bvsms.saude.gov.br/bvs/publicacoes/guia_novo.pdf"
    transporte = TransporteFalso({url: _ok(PDF)})
    antes = (raiz / "corpus/manifest.yaml").read_text(encoding="utf-8")
    assert coletar_fonte.main(_args_coletar("--url", url, "--formato", "pdf", "--motivo", "lacuna de teste"),
                              raiz, transporte) == 0

    depois = (raiz / "corpus/manifest.yaml").read_text(encoding="utf-8")
    cabeca, rodape = antes.split("\n# Comentário")
    assert depois.startswith(cabeca) and depois.endswith("# Comentário" + rodape)
    manifesto = yaml.safe_load(depois)
    assert len(manifesto["sources"]) == 2
    nova = manifesto["sources"][-1]
    assert nova["kind"] == "original_only" and nova["approval_status"] == "pendente"
    assert nova["area"] == "saude_fisica" and nova["license"] == "pendente"
    assert nova["original_path"] == "corpus/saudefisica/originais/08-nova-fonte.pdf"
    assert nova["sha256"] == hashlib.sha256(PDF).hexdigest()
    assert nova["retrieved_on"] and nova["download_url"] == url
    assert "lacuna de teste" in nova["acquisition_note"]
    assert (raiz / nova["original_path"]).read_bytes() == PDF
    registro = json.loads((raiz / nova["acquisition_log"]).read_text(encoding="utf-8"))
    assert registro["sha256"] == nova["sha256"] and registro["url_final"] == url
    assert registro["lista_de_dominios"]["sha256"] == hashlib.sha256(
        (raiz / "corpus/fontes_confiaveis.yaml").read_bytes()).hexdigest()
    # Nada de Trechos nem índice.
    assert not (raiz / "corpus/saudefisica/rag").exists()


def test_coletar_de_novo_o_mesmo_original_e_recusado(raiz):
    url = "https://bvsms.saude.gov.br/a.pdf"
    transporte = TransporteFalso({url: _ok(PDF)})
    coletar_fonte.main(_args_coletar("--url", url, "--formato", "pdf"), raiz, transporte)
    manifesto = (raiz / "corpus/manifest.yaml").read_text(encoding="utf-8")
    argv = _args_coletar("--url", url, "--formato", "pdf")
    argv[argv.index("nova-fonte")] = "outro-id"
    with pytest.raises(coletar_fonte.ConflitoNoManifesto):
        coletar_fonte.main(argv, raiz, transporte)
    assert (raiz / "corpus/manifest.yaml").read_text(encoding="utf-8") == manifesto
    assert sorted(p.name for p in (raiz / "corpus/saudefisica/originais").iterdir()) == [
        "07-algo.pdf", "08-nova-fonte.pdf"]


def test_dominio_fora_da_lista_e_recusado_sem_requisicao(raiz):
    transporte = TransporteFalso({})
    with pytest.raises(DominioNaoPermitido):
        coletar_fonte.main(_args_coletar("--url", "https://exemplo.com/a.pdf", "--formato", "pdf"), raiz, transporte)
    assert transporte.pedidas == []
    assert (raiz / "corpus/manifest.yaml").read_text(encoding="utf-8") == MANIFESTO


def test_pagina_html_no_lugar_do_pdf_e_recusada(raiz):
    url = "https://iris.who.int/bitstream/handle/1/a.pdf"
    transporte = TransporteFalso({url: _ok(b"<!DOCTYPE html><html><ds-app></ds-app></html>", "text/html")})
    with pytest.raises(ColetaFalhou):
        coletar_fonte.main(_args_coletar("--url", url, "--formato", "pdf"), raiz, transporte)
    assert (raiz / "corpus/manifest.yaml").read_text(encoding="utf-8") == MANIFESTO


def test_coletar_pelo_europe_pmc_traz_metadados_e_licenca_da_api(raiz):
    busca = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=PMCID%3APMC123&resultType=core&format=json&pageSize=1"
    xml = b'<?xml version="1.0"?>\n<article><front/></article>'
    transporte = TransporteFalso({
        busca: _ok(json.dumps({"resultList": {"result": [{
            "title": "Artigo aberto.", "pubYear": "2024", "doi": "10.1/x", "license": "cc by",
            "isOpenAccess": "Y", "authorList": {"author": [{"fullName": "Silva A"}]},
            "journalInfo": {"journal": {"title": "Revista"}}}]}}).encode(), "application/json"),
        "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC123/fullTextXML": _ok(xml, "application/xml"),
    })
    argv = ["coletar", "--area", "saude_fisica", "--id", "artigo-aberto", "--instituicao", "Universidade X",
            "--versao", "2024-article-en", "--tipo", "revisao", "--pmcid", "pmc123"]
    assert coletar_fonte.main(argv, raiz, transporte) == 0
    nova = yaml.safe_load((raiz / "corpus/manifest.yaml").read_text(encoding="utf-8"))["sources"][-1]
    assert nova["title"] == "Artigo aberto" and nova["year"] == 2024 and nova["pmcid"] == "PMC123"
    assert nova["license"] == "CC-BY" and "Europe PMC" in nova["license_evidence"]["description"]
    assert nova["original_path"].endswith(".xml")


def test_catalogar_confere_o_hash_do_arquivo_local(raiz):
    local = raiz / "corpus/saudefisica/originais/21-guia.pdf"
    local.write_bytes(PDF)
    url = "https://bvsms.saude.gov.br/bvs/publicacoes/guia.pdf"
    argv = ["catalogar", "--arquivo", "corpus/saudefisica/originais/21-guia.pdf", "--id", "guia",
            "--titulo", "Guia", "--instituicao", "Ministério da Saúde", "--ano", "2021",
            "--versao", "2021-1ed", "--tipo", "diretriz", "--url", url,
            "--licenca", "CC-BY-NC-SA-4.0", "--evidencia-licenca", "Créditos do PDF", "--pagina-licenca", "4"]
    assert coletar_fonte.main(argv, raiz, TransporteFalso({url: _ok(PDF)})) == 0
    nova = yaml.safe_load((raiz / "corpus/manifest.yaml").read_text(encoding="utf-8"))["sources"][-1]
    assert nova["original_path"] == "corpus/saudefisica/originais/21-guia.pdf"
    assert nova["license_evidence"] == {"pdf_page": 4, "description": "Créditos do PDF"}
    assert "já estava na pasta" in nova["acquisition_note"]
    assert local.read_bytes() == PDF


def test_catalogar_com_arquivo_diferente_do_oficial_nao_registra(raiz):
    local = raiz / "corpus/saudefisica/originais/21-guia.pdf"
    local.write_bytes(PDF + b"alterado")
    url = "https://bvsms.saude.gov.br/guia.pdf"
    argv = ["catalogar", "--arquivo", str(local), "--id", "guia", "--titulo", "Guia",
            "--instituicao", "MS", "--ano", "2021", "--versao", "v", "--tipo", "diretriz", "--url", url]
    with pytest.raises(ColetaFalhou):
        coletar_fonte.main(argv, raiz, TransporteFalso({url: _ok(PDF)}))
    assert (raiz / "corpus/manifest.yaml").read_text(encoding="utf-8") == MANIFESTO
    assert not (raiz / "corpus/saudefisica/relatorios/coletas").exists()


def test_metadados_obrigatorios_ausentes_nao_gravam_nada(raiz):
    url = "https://bvsms.saude.gov.br/a.pdf"
    argv = ["coletar", "--area", "nutricao", "--id", "x", "--versao", "v", "--tipo", "diretriz",
            "--url", url, "--formato", "pdf"]
    with pytest.raises(ValueError, match="title"):
        coletar_fonte.main(argv, raiz, TransporteFalso({url: _ok(PDF)}))
    assert list((raiz / "corpus/nutricao/originais").iterdir()) == []


def test_buscar_grava_registro_sem_baixar_documentos(raiz):
    url = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=resistance+training+legs"
           "&resultType=core&format=json&pageSize=5")
    resposta = {"hitCount": 42, "resultList": {"result": [{
        "pmcid": "PMC9", "title": "Leg | training", "pubYear": "2023", "isOpenAccess": "Y", "license": "cc by"}]}}
    transporte = TransporteFalso({url: _ok(json.dumps(resposta).encode(), "application/json")})
    argv = ["buscar", "--base", "europepmc", "--consulta", "resistance training legs", "--area", "saude_fisica",
            "--maximo", "5", "--lacuna", "treino de força para membros inferiores"]
    assert coletar_fonte.main(argv, raiz, transporte) == 0
    registros = list((raiz / "corpus/saudefisica/relatorios/buscas").glob("*-europepmc-resistance-training-legs.md"))
    assert len(registros) == 1
    texto = registros[0].read_text(encoding="utf-8")
    assert "`resistance training legs`" in texto and "42" in texto and "Leg \\| training" in texto
    assert transporte.pedidas == [url]


def test_manifesto_real_continua_aceitando_a_insercao(tmp_path):
    """A inserção funciona no manifesto do repositório (comentários no fim, estilo das entradas)."""
    copia = tmp_path / "manifest.yaml"
    shutil.copy(RAIZ / "corpus/manifest.yaml", copia)
    entrada = {"id": "teste-insercao", "kind": "original_only", "title": "T", "institutions": ["X"], "year": 2020,
               "version": "v", "source_type": "diretriz", "source": "https://who.int/x", "license": "pendente",
               "original_path": "corpus/nutricao/originais/teste.pdf", "sha256": "0" * 64,
               "approval_status": "pendente"}
    coletar_fonte.acrescentar_ao_manifesto(copia, entrada)
    fontes = yaml.safe_load(copia.read_text(encoding="utf-8"))["sources"]
    assert fontes[-1]["id"] == "teste-insercao"
    with pytest.raises(ValueError):
        coletar_fonte.acrescentar_ao_manifesto(copia, {**entrada, "id": "outra", "approval_status": "aprovado"})


@pytest.mark.parametrize("identificador", ["../../fora", "Nova-Fonte", "nova_fonte", "nova fonte", "-nova", "nova-"])
def test_id_fora_do_kebab_case_e_recusado_antes_de_gravar(raiz, identificador):
    url = "https://bvsms.saude.gov.br/a.pdf"
    argv = _args_coletar("--url", url, "--formato", "pdf")
    argv[argv.index("nova-fonte")] = identificador
    manifesto = (raiz / "corpus/manifest.yaml").read_text(encoding="utf-8")
    with pytest.raises(SystemExit):
        coletar_fonte.main(argv, raiz, TransporteFalso({url: _ok(PDF)}))
    assert (raiz / "corpus/manifest.yaml").read_text(encoding="utf-8") == manifesto


def test_download_lento_demais_e_interrompido_pelo_tempo_total():
    import coletor_rede

    class RespostaLenta:
        status, headers = 200, {}

        def __init__(self):
            self.lidos = 0

        def read(self, n):
            self.lidos += 1
            return b"x" if self.lidos < 1000 else b""

    relogio = iter(range(0, 10_000, 5))  # cada leitura "leva" 5 s
    with pytest.raises(coletor_rede.ColetaFalhou, match="tempo total"):
        coletor_rede.ler_com_prazo(RespostaLenta(), limite=10_000, prazo=60.0, relogio=lambda: next(relogio))
