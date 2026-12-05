#!/usr/bin/env python3
"""Coletor de candidatos ao corpus, restrito a domínios confiáveis (issue #106).

Comandos:

- `dominios`: lista os domínios permitidos (`corpus/fontes_confiaveis.yaml`).
- `verificar-url URL`: diz se a URL é aceita e por qual regra.
- `buscar`: busca no Europe PMC ou no PubMed (APIs oficiais) e grava um registro de busca no formato
  do protocolo da issue #47. Não baixa nada. A consulta é escrita por quem faz a curadoria: o
  coletor nunca envia a pergunta de um Usuário a um serviço externo (ADR 0003).
- `coletar`: baixa o original (URL, PMCID do Europe PMC ou handle do IRIS da OMS), grava os bytes em
  `corpus/<área>/originais/`, o registro da coleta em `corpus/<área>/relatorios/coletas/<id>.json` e
  acrescenta a fonte ao manifesto como `kind: original_only` e `approval_status: pendente`.
- `catalogar`: para um original que já está na pasta. Baixa de novo da URL oficial e só registra se
  o SHA-256 coincidir; o arquivo local nunca é sobrescrito.

O coletor nunca grava Trechos nem índice: fonte `original_only` não entra no `prepare_rag.py` nem no
RAG. A inclusão segue a aprovação humana do `corpus/README.md`. Ele só acrescenta entradas novas ao
manifesto (inserindo texto antes dos comentários do fim, sem regravar o resto) e nunca altera as
existentes.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Dict, List, Optional, Sequence
from urllib.parse import quote, urlencode

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from coletor_rede import (EXTENSOES, ROOT, ColetaFalhou, Download, ListaDeDominios,  # noqa: E402
                          Transporte, baixar, detectar_formato, obter_json, transporte_urllib)

PASTAS_DAS_AREAS = {"nutricao": "corpus/nutricao", "saude_fisica": "corpus/saudefisica", "estudos": "corpus/estudos"}
TIPOS_DE_FONTE = ("diretriz", "norma", "revisao", "estudo", "metanalise", "artigo_cientifico")
EUROPEPMC_REST = "https://www.ebi.ac.uk/europepmc/webservices/rest"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
IRIS_API = "https://iris.who.int/server/api"
SCRIPT = "corpus/scripts/coletar_fonte.py"


class ConflitoNoManifesto(ValueError):
    """A fonte já está no manifesto (mesmo id, mesmo arquivo ou mesmo SHA-256)."""


# Manifesto ---------------------------------------------------------------------------------------

def _como_yaml(entrada: dict) -> str:
    """Entrada no estilo do manifesto: item de `sources`, recuado em 2 espaços."""
    texto = yaml.safe_dump([entrada], allow_unicode=True, sort_keys=False, width=4096, default_flow_style=False)
    return "".join("  " + linha if linha.strip() else linha for linha in texto.splitlines(keepends=True))


def conferir_conflitos(manifesto: dict, entrada: dict) -> None:
    for fonte in manifesto["sources"]:
        if fonte["id"] == entrada["id"]:
            raise ConflitoNoManifesto(f"Já existe fonte com o id {entrada['id']!r}.")
        if fonte.get("sha256") and fonte["sha256"] == entrada["sha256"]:
            raise ConflitoNoManifesto(f"O mesmo original (SHA-256) já está no manifesto: {fonte['id']}.")
        if fonte.get("original_path") == entrada["original_path"]:
            raise ConflitoNoManifesto(f"O caminho {entrada['original_path']} já é de {fonte['id']}.")


def acrescentar_ao_manifesto(caminho: Path, entrada: dict) -> None:
    """Acrescenta uma fonte nova, `original_only` e `pendente`, sem tocar nas existentes.

    O texto é inserido depois da última fonte e antes do bloco de comentários do fim; o resto do
    arquivo fica byte a byte igual. Depois, o manifesto é lido de novo e conferido.
    """
    if entrada.get("kind") != "original_only" or entrada.get("approval_status") != "pendente":
        raise ValueError("O coletor só registra fontes kind: original_only com approval_status: pendente.")
    texto = caminho.read_text(encoding="utf-8")
    antes = yaml.safe_load(texto)
    conferir_conflitos(antes, entrada)
    linhas = texto.splitlines(keepends=True)
    ultima = max(i for i, linha in enumerate(linhas) if linha.strip() and not linha.lstrip().startswith("#"))
    if not linhas[ultima].startswith(" "):
        raise ValueError("A última linha de conteúdo do manifesto não pertence à lista sources.")
    if not linhas[ultima].endswith("\n"):
        linhas[ultima] += "\n"
    novo = "".join(linhas[: ultima + 1]) + _como_yaml(entrada) + "".join(linhas[ultima + 1:])
    depois = yaml.safe_load(novo)
    esperado = antes["sources"] + [yaml.safe_load(yaml.safe_dump(entrada, allow_unicode=True))]
    if depois.get("version") != antes.get("version") or depois["sources"] != esperado:
        raise ValueError("A inserção alteraria outras fontes do manifesto; nada foi gravado.")
    temporario = caminho.with_suffix(".yaml.tmp")
    temporario.write_text(novo, encoding="utf-8")
    temporario.replace(caminho)


# Metadados das APIs -----------------------------------------------------------------------------

def _licenca_normalizada(valor: str) -> str:
    """"cc by-nc-nd" (Europe PMC) ou "CC BY-NC-SA 3.0 IGO" (IRIS) no formato do manifesto."""
    return re.sub(r"\s+", "-", valor.strip()).upper()


def metadados_europepmc(pmcid: str, lista: ListaDeDominios, transporte: Transporte) -> dict:
    consulta = urlencode({"query": f"PMCID:{pmcid}", "resultType": "core", "format": "json", "pageSize": 1})
    dados = obter_json(f"{EUROPEPMC_REST}/search?{consulta}", lista, transporte)
    resultados = dados.get("resultList", {}).get("result", [])
    if not resultados:
        raise ColetaFalhou(f"O Europe PMC não encontrou {pmcid}.")
    r = resultados[0]
    if r.get("isOpenAccess") != "Y":
        raise ColetaFalhou(f"{pmcid} não é de acesso aberto no Europe PMC; o texto integral não é entregue.")
    meta = {
        "title": r.get("title", "").rstrip("."),
        "authors": [a["fullName"] for a in r.get("authorList", {}).get("author", []) if a.get("fullName")],
        "journal": r.get("journalInfo", {}).get("journal", {}).get("title"),
        "year": int(r["pubYear"]) if str(r.get("pubYear", "")).isdigit() else None,
        "doi": r.get("doi"),
        "pmcid": pmcid,
        "source": f"https://europepmc.org/article/PMC/{pmcid}",
    }
    if r.get("license"):
        meta["license"] = _licenca_normalizada(r["license"])
        meta["license_evidence"] = {"description": f"Registro do Europe PMC (API REST, resultType=core) informa a "
                                                   f"licença '{r['license']}' para {pmcid}."}
    return meta


def resolver_iris(handle: str, lista: ListaDeDominios, transporte: Transporte) -> tuple:
    """(URL do PDF, metadados) de um handle do IRIS da OMS (DSpace 7), pela API oficial."""
    item = obter_json(f"{IRIS_API}/pid/find?id={quote(handle, safe='/')}", lista, transporte)
    metadados = item.get("metadata", {})

    def valor(campo: str) -> Optional[str]:
        valores = metadados.get(campo) or []
        return valores[0]["value"] if valores else None

    pacotes = obter_json(f"{IRIS_API}/core/items/{item['uuid']}/bundles?embed=bitstreams", lista, transporte)
    pdfs = [b for pacote in pacotes["_embedded"]["bundles"] if pacote["name"] == "ORIGINAL"
            for b in pacote["_embedded"]["bitstreams"]["_embedded"]["bitstreams"] if b["name"].lower().endswith(".pdf")]
    if len(pdfs) > 1:
        pdfs = [b for b in pdfs if b["name"].lower().endswith("-eng.pdf")] or pdfs
    if len(pdfs) != 1:
        raise ColetaFalhou(f"O handle {handle} não tem um único PDF original; informe --url do arquivo.")
    ano = (valor("dc.date.issued") or "")[:4]
    meta = {
        "title": valor("dc.title"),
        "institutions": ["World Health Organization"],
        "year": int(ano) if ano.isdigit() else None,
        "source": f"https://iris.who.int/handle/{handle}",
        "isbn": valor("dc.identifier.isbn"),
        "arquivo_no_repositorio": pdfs[0]["name"],
        "md5_no_repositorio": pdfs[0].get("checkSum", {}).get("value"),
    }
    if valor("dc.rights"):
        meta["license"] = _licenca_normalizada(valor("dc.rights"))
        meta["license_evidence"] = {"description": f"Registro do IRIS da OMS (dc.rights) informa a licença "
                                                   f"'{valor('dc.rights')}' para o handle {handle}."}
    return pdfs[0]["_links"]["content"]["href"], meta


# Coleta -----------------------------------------------------------------------------------------

def _proximo_nome(pasta: Path, area: str, id_fonte: str, formato: str) -> str:
    extensao = EXTENSOES[formato]
    if area == "saude_fisica":  # 01-..., 02-...: o próximo número livre
        numeros = [int(m.group(1)) for p in pasta.iterdir() if (m := re.match(r"(\d+)-", p.name))]
        return f"{max(numeros, default=0) + 1:02d}-{id_fonte}{extensao}"
    return id_fonte.replace("-", "_") + extensao


def _paginas_do_pdf(corpo: bytes) -> Optional[int]:
    try:
        import pymupdf
    except ImportError:  # ambiente sem PyMuPDF: o curador preenche pdf_pages depois
        return None
    try:
        with pymupdf.open(stream=corpo, filetype="pdf") as documento:
            return len(documento)
    except Exception as erro:  # PyMuPDF levanta tipos variados para PDF corrompido
        raise ColetaFalhou("O PDF baixado não abre no PyMuPDF; nada foi gravado.") from erro


def _sha256_arquivo(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def _relativo(caminho: Path, raiz: Path) -> str:
    return caminho.resolve().relative_to(raiz.resolve()).as_posix()


def montar_entrada(args, meta: dict, download: Download, formato: str, original: Path, log: Path,
                   raiz: Path, modo: str, pdf_pages: Optional[int]) -> dict:
    """Entrada do manifesto: o que o curador informou vale sobre o que a API devolveu."""
    escolhido = {
        "title": args.titulo or meta.get("title"),
        "authors": args.autor or meta.get("authors"),
        "institutions": args.instituicao or meta.get("institutions"),
        "journal": args.periodico or meta.get("journal"),
        "year": args.ano or meta.get("year"),
        "version": args.versao,
        "source_type": args.tipo,
        "source": args.pagina_fonte or meta.get("source") or download.url_solicitada,
    }
    faltando = [nome for nome in ("title", "institutions", "year", "version", "source_type") if not escolhido[nome]]
    if faltando:
        raise ValueError("Metadados obrigatórios ausentes (informe-os na linha de comando): " + ", ".join(faltando))
    area_pasta = PASTAS_DAS_AREAS[args.area]
    entrada: Dict[str, object] = {"id": args.id}
    if args.area != "nutricao":
        entrada["area"] = args.area
    entrada["kind"] = "original_only"
    entrada["title"] = escolhido["title"]
    if escolhido["authors"]:
        entrada["authors"] = list(escolhido["authors"])
    entrada["institutions"] = list(escolhido["institutions"])
    if escolhido["journal"]:
        entrada["journal"] = escolhido["journal"]
    entrada["year"] = int(escolhido["year"])
    entrada["version"] = escolhido["version"]
    entrada["source_type"] = escolhido["source_type"]
    entrada["source"] = escolhido["source"]
    entrada["download_url"] = download.url_solicitada
    for campo in ("doi", "pmcid"):
        valor = getattr(args, campo, None) or meta.get(campo)
        if valor:
            entrada[campo] = valor
    if args.licenca:
        entrada["license"] = args.licenca
        if args.evidencia_licenca:
            evidencia: Dict[str, object] = {}
            if args.pagina_licenca:
                evidencia["pdf_page"] = args.pagina_licenca
            evidencia["description"] = args.evidencia_licenca
            entrada["license_evidence"] = evidencia
    elif meta.get("license"):
        entrada["license"] = meta["license"]
        entrada["license_evidence"] = meta["license_evidence"]
    else:
        entrada["license"] = "pendente"  # nunca supor licença
    entrada["original_path"] = _relativo(original, raiz)
    if args.declarar_derivados:
        if formato != "pdf":
            raise ValueError("--declarar-derivados só vale para PDF (convert_pdfs.py --candidatos).")
        nome = original.stem
        entrada["markdown_path"] = f"{area_pasta}/markdown/{nome}.md"
        entrada["report_path"] = f"{area_pasta}/relatorios/{nome}.json"
    entrada["sha256"] = download.sha256
    if pdf_pages:
        entrada["pdf_pages"] = pdf_pages
    entrada["retrieved_on"] = download.obtido_em[:10]
    entrada["acquisition_status"] = "original_obtido"
    nota = (f"Coletado por {SCRIPT} ({modo}) de {download.url_final}; domínio permitido: "
            f"{download.regra.host} — {download.regra.instituicao}.")
    if modo == "catalogar":
        nota += " O arquivo já estava na pasta; o SHA-256 do download coincide com o do arquivo local."
    if args.motivo:
        nota += f" Motivo: {args.motivo}"
    entrada["acquisition_note"] = nota
    entrada["acquisition_log"] = _relativo(log, raiz)
    entrada["approval_status"] = "pendente"
    entrada["intended_use_license_review"] = "pendente"
    return entrada


def registro_da_coleta(args, download: Download, formato: str, lista: ListaDeDominios, modo: str,
                       meta: dict) -> dict:
    return {
        "id": args.id,
        "modo": modo,
        "script": SCRIPT,
        "script_sha256": _sha256_arquivo(Path(__file__)),
        "lista_de_dominios": {"caminho": lista.caminho, "version": lista.version, "sha256": lista.sha256},
        "regra": {"host": download.regra.host, "instituicao": download.regra.instituicao},
        "url_solicitada": download.url_solicitada,
        "url_final": download.url_final,
        "saltos": download.saltos,
        "cabecalhos": download.cabecalhos,
        "obtido_em": download.obtido_em,
        "formato": formato,
        "tamanho_bytes": len(download.corpo),
        "sha256": download.sha256,
        "metadados_da_api": {k: v for k, v in meta.items() if k not in {"license_evidence"}},
        "motivo": args.motivo,
    }


def _origem(args, lista: ListaDeDominios, transporte: Transporte) -> tuple:
    """(URL do documento, metadados da API, formato esperado)."""
    if getattr(args, "pmcid", None):
        pmcid = args.pmcid.upper()
        if not re.fullmatch(r"PMC\d+", pmcid):
            raise ValueError(f"PMCID inválido: {args.pmcid}")
        args.pmcid = pmcid
        return f"{EUROPEPMC_REST}/{pmcid}/fullTextXML", metadados_europepmc(pmcid, lista, transporte), "jats"
    if getattr(args, "iris_handle", None):
        url, meta = resolver_iris(args.iris_handle, lista, transporte)
        return url, meta, "pdf"
    lista.regra(args.url)  # recusa antes de qualquer requisição
    return args.url, {}, args.formato


def _baixar_conferido(args, lista: ListaDeDominios, transporte: Transporte) -> tuple:
    url, meta, esperado = _origem(args, lista, transporte)
    if not esperado:
        raise ValueError("Informe --formato (pdf, html ou jats): o coletor não aceita o formato que o servidor escolher.")
    download = baixar(url, lista, transporte)
    formato = detectar_formato(download.corpo)
    if formato != esperado:
        raise ColetaFalhou(f"Esperado {esperado}, recebido {formato} de {download.url_final} "
                           "(página de login, de erro ou de desafio no lugar do documento?).")
    md5 = meta.get("md5_no_repositorio")
    if md5 and hashlib.md5(download.corpo).hexdigest() != md5:  # noqa: S324 - conferência com o repositório
        raise ColetaFalhou("O MD5 do arquivo baixado não coincide com o declarado pelo repositório.")
    return download, formato, meta


def coletar(args, raiz: Path = ROOT, transporte: Transporte = transporte_urllib) -> dict:
    lista = ListaDeDominios.carregar(raiz / "corpus/fontes_confiaveis.yaml")
    manifesto_caminho = raiz / "corpus/manifest.yaml"
    download, formato, meta = _baixar_conferido(args, lista, transporte)
    pasta = raiz / PASTAS_DAS_AREAS[args.area]
    originais = pasta / "originais"
    originais.mkdir(parents=True, exist_ok=True)
    nome = args.nome_arquivo or _proximo_nome(originais, args.area, args.id, formato)
    if Path(nome).name != nome or Path(nome).suffix.lower() != EXTENSOES[formato]:
        raise ValueError(f"Nome de arquivo inválido para {formato}: {nome}")
    original = originais / nome
    log = pasta / "relatorios/coletas" / f"{args.id}.json"
    pdf_pages = _paginas_do_pdf(download.corpo) if formato == "pdf" else None
    entrada = montar_entrada(args, meta, download, formato, original, log, raiz, "coletar", pdf_pages)
    conferir_conflitos(yaml.safe_load(manifesto_caminho.read_text(encoding="utf-8")), entrada)
    if log.exists():
        raise FileExistsError(f"Registro de coleta já existe: {log}")
    with original.open("xb") as destino:  # originais nunca são sobrescritos
        destino.write(download.corpo)
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(json.dumps(registro_da_coleta(args, download, formato, lista, "coletar", meta),
                                  ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        acrescentar_ao_manifesto(manifesto_caminho, entrada)
    except Exception:
        original.unlink(missing_ok=True)
        log.unlink(missing_ok=True)
        raise
    return entrada


def catalogar(args, raiz: Path = ROOT, transporte: Transporte = transporte_urllib) -> dict:
    lista = ListaDeDominios.carregar(raiz / "corpus/fontes_confiaveis.yaml")
    manifesto_caminho = raiz / "corpus/manifest.yaml"
    original = (raiz / args.arquivo).resolve() if not Path(args.arquivo).is_absolute() else Path(args.arquivo)
    area = next((a for a, p in PASTAS_DAS_AREAS.items() if original.parent == (raiz / p / "originais").resolve()), None)
    if area is None:
        raise ValueError("O arquivo precisa estar em corpus/nutricao/originais/ ou corpus/saudefisica/originais/.")
    if not original.is_file():
        raise FileNotFoundError(original)
    args.area = area
    formato_local = detectar_formato(original.read_bytes())
    if not (getattr(args, "pmcid", None) or getattr(args, "iris_handle", None)):
        args.formato = args.formato or formato_local
    download, formato, meta = _baixar_conferido(args, lista, transporte)
    if download.sha256 != _sha256_arquivo(original):
        raise ColetaFalhou(f"O arquivo baixado de {download.url_final} difere do arquivo local {original.name}; "
                           "nada foi registrado. Confira a versão antes de catalogar.")
    log = raiz / PASTAS_DAS_AREAS[area] / "relatorios/coletas" / f"{args.id}.json"
    pdf_pages = _paginas_do_pdf(download.corpo) if formato == "pdf" else None
    entrada = montar_entrada(args, meta, download, formato, original, log, raiz, "catalogar", pdf_pages)
    conferir_conflitos(yaml.safe_load(manifesto_caminho.read_text(encoding="utf-8")), entrada)
    if log.exists():
        raise FileExistsError(f"Registro de coleta já existe: {log}")
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps(registro_da_coleta(args, download, formato, lista, "catalogar", meta),
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        acrescentar_ao_manifesto(manifesto_caminho, entrada)
    except Exception:
        log.unlink(missing_ok=True)
        raise
    return entrada


# Busca ------------------------------------------------------------------------------------------

def buscar_europepmc(consulta: str, maximo: int, lista: ListaDeDominios, transporte: Transporte) -> tuple:
    parametros = {"query": consulta, "resultType": "core", "format": "json", "pageSize": maximo}
    url = f"{EUROPEPMC_REST}/search?{urlencode(parametros)}"
    dados = obter_json(url, lista, transporte)
    itens = []
    for r in dados.get("resultList", {}).get("result", []):
        itens.append({
            "id": r.get("pmcid") or (f"PMID:{r['pmid']}" if r.get("pmid") else r.get("id")),
            "titulo": r.get("title", ""), "ano": r.get("pubYear", ""),
            "periodico": r.get("journalInfo", {}).get("journal", {}).get("title", ""),
            "doi": r.get("doi", ""), "acesso_aberto": r.get("isOpenAccess") == "Y",
            "licenca": r.get("license", "") or "não informada",
        })
    return url, int(dados.get("hitCount", 0)), itens


def buscar_pubmed(consulta: str, maximo: int, lista: ListaDeDominios, transporte: Transporte) -> tuple:
    base = {"db": "pubmed", "retmode": "json", "tool": "cultiva-coletor"}
    url = f"{EUTILS}/esearch.fcgi?{urlencode({**base, 'term': consulta, 'retmax': maximo})}"
    busca = obter_json(url, lista, transporte)["esearchresult"]
    ids = busca.get("idlist", [])
    itens = []
    if ids:
        resumo = obter_json(f"{EUTILS}/esummary.fcgi?{urlencode({**base, 'id': ','.join(ids)})}", lista, transporte)
        for pmid in ids:
            r = resumo["result"].get(pmid, {})
            outros = {a["idtype"]: a["value"] for a in r.get("articleids", [])}
            itens.append({
                "id": f"PMID:{pmid}", "titulo": r.get("title", ""), "ano": r.get("pubdate", "")[:4],
                "periodico": r.get("fulljournalname", ""), "doi": outros.get("doi", ""),
                "acesso_aberto": "pmc" in outros, "licenca": "não informada pelo PubMed",
                "pmcid": outros.get("pmc", ""),
            })
    return url, int(busca.get("count", 0)), itens


def _celula(texto: object) -> str:
    return str(texto).replace("|", "\\|").replace("\n", " ").strip()


def registro_de_busca(base: str, consulta: str, url: str, total: int, itens: List[dict], area: str,
                      lacuna: Optional[str], agora: datetime) -> str:
    linhas = [
        f"# Busca {base}: {_celula(consulta)[:80]}",
        "",
        f"Gerado por `{SCRIPT} buscar` (issue #106). Siga o [modelo de registro]"
        "(../../../nutricao/relatorios/buscas/modelo-registro.md) para a triagem: este arquivo só registra "
        "a execução. Resultado de busca não é inclusão nem aprovação.",
        "",
        "## Identificação",
        "",
        f"- Área: {area}",
        f"- Lacuna que motivou a busca (escrita pela curadoria, sem texto de Usuário): {lacuna or 'não informada'}",
        f"- Data/hora (UTC): {agora.replace(microsecond=0).isoformat()}",
        "",
        "## Estratégia",
        "",
        f"- Base e interface: {base} (API oficial)",
        f"- URL da busca: <{url}>",
        f"- String exata executada: `{consulta}`",
        f"- Total recuperado informado pela plataforma: {total}",
        f"- Registros listados abaixo: {len(itens)} (os primeiros, na ordem da plataforma)",
        "",
        "## Registros",
        "",
        "| ID | Título | Ano | Periódico | DOI | Acesso aberto | Licença informada | Decisão |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for item in itens:
        linhas.append("| " + " | ".join(_celula(v) for v in (
            item["id"], item["titulo"], item["ano"], item["periodico"], item["doi"],
            "sim" if item["acesso_aberto"] else "não", item["licenca"], "")) + " |")
    if not itens:
        linhas.append("| (nenhum) | | | | | | | |")
    linhas += ["", "## Fluxo de seleção", "",
               "Preencher com o modelo de registro: triagem, texto integral, exclusões por motivo e candidatos.", ""]
    return "\n".join(linhas)


def buscar(args, raiz: Path = ROOT, transporte: Transporte = transporte_urllib,
           agora: Optional[datetime] = None) -> Path:
    lista = ListaDeDominios.carregar(raiz / "corpus/fontes_confiaveis.yaml")
    agora = agora or datetime.now(timezone.utc)
    funcao = buscar_europepmc if args.base == "europepmc" else buscar_pubmed
    url, total, itens = funcao(args.consulta, args.maximo, lista, transporte)
    pasta = raiz / PASTAS_DAS_AREAS[args.area] / "relatorios/buscas"
    pasta.mkdir(parents=True, exist_ok=True)
    rotulo = args.rotulo or re.sub(r"[^a-z0-9]+", "-", args.consulta.lower()).strip("-")[:40]
    destino = pasta / f"{agora:%Y-%m-%d}-{args.base}-{rotulo}.md"
    n = 2
    while destino.exists():
        destino = pasta / f"{agora:%Y-%m-%d}-{args.base}-{rotulo}-{n}.md"
        n += 1
    destino.write_text(registro_de_busca(args.base, args.consulta, url, total, itens, args.area, args.lacuna, agora),
                       encoding="utf-8")
    return destino


# Linha de comando -------------------------------------------------------------------------------

def _argumentos_de_metadados(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--id", required=True, help="Identificador novo no manifesto (kebab-case)")
    parser.add_argument("--titulo")
    parser.add_argument("--autor", action="append", help="Repita para cada autor")
    parser.add_argument("--instituicao", action="append", help="Repita para cada instituição")
    parser.add_argument("--periodico")
    parser.add_argument("--ano", type=int)
    parser.add_argument("--versao", required=True, help="Versão no formato do manifesto (ex.: 2021-1ed-pt)")
    parser.add_argument("--tipo", required=True, choices=TIPOS_DE_FONTE, help="source_type (ADR 0002)")
    parser.add_argument("--pagina-fonte", help="Página oficial da publicação (campo source)")
    parser.add_argument("--doi")
    parser.add_argument("--licenca", help="Licença conferida no próprio documento; sem ela, a da API ou 'pendente'")
    parser.add_argument("--evidencia-licenca", help="Onde a licença foi lida")
    parser.add_argument("--pagina-licenca", type=int, help="Página do PDF com a licença")
    parser.add_argument("--motivo", help="Lacuna ou pedido que motivou a coleta, escrito pela curadoria")
    parser.add_argument("--declarar-derivados", action="store_true",
                        help="Declara markdown_path e report_path do candidato em PDF; rode depois "
                             "convert_pdfs.py --source <id> --overwrite")
    parser.add_argument("--formato", choices=sorted(EXTENSOES), help="Formato esperado do documento")
    origem = parser.add_mutually_exclusive_group(required=True)
    origem.add_argument("--url", help="URL do documento, num domínio da lista")
    origem.add_argument("--pmcid", help="PMCID de acesso aberto: JATS XML pela API do Europe PMC")
    origem.add_argument("--iris-handle", help="Handle do IRIS da OMS (ex.: 10665/370393)")


def main(argv: Optional[Sequence[str]] = None, raiz: Path = ROOT, transporte: Transporte = transporte_urllib) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="comando", required=True)
    sub.add_parser("dominios", help="Lista os domínios permitidos")
    verificar = sub.add_parser("verificar-url", help="Diz se a URL é aceita")
    verificar.add_argument("url")
    p_buscar = sub.add_parser("buscar", help="Busca no Europe PMC ou no PubMed e grava o registro da busca")
    p_buscar.add_argument("--base", choices=("europepmc", "pubmed"), required=True)
    p_buscar.add_argument("--consulta", required=True, help="String de busca escrita pela curadoria")
    p_buscar.add_argument("--area", choices=sorted(PASTAS_DAS_AREAS), required=True)
    p_buscar.add_argument("--maximo", type=int, default=20)
    p_buscar.add_argument("--lacuna", help="Lacuna que motivou a busca, descrita pela curadoria")
    p_buscar.add_argument("--rotulo", help="Rótulo do arquivo do registro")
    p_coletar = sub.add_parser("coletar", help="Baixa um original e o registra como pendente")
    p_coletar.add_argument("--area", choices=sorted(PASTAS_DAS_AREAS), required=True)
    p_coletar.add_argument("--nome-arquivo", help="Nome do original (padrão: próximo número da pasta)")
    _argumentos_de_metadados(p_coletar)
    p_catalogar = sub.add_parser("catalogar", help="Registra um original já presente, conferido contra a URL oficial")
    p_catalogar.add_argument("--arquivo", required=True, help="Original em corpus/<área>/originais/")
    _argumentos_de_metadados(p_catalogar)
    args = parser.parse_args(argv)
    # O id vira nome de arquivo (registro da coleta, original): só kebab-case, sem caminho.
    if getattr(args, "id", None) is not None and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.id):
        parser.error(f"--id precisa ser kebab-case (letras minúsculas, números e hífens): {args.id!r}")

    lista = ListaDeDominios.carregar(raiz / "corpus/fontes_confiaveis.yaml")
    if args.comando == "dominios":
        for d in lista.dominios:
            alcance = f"{d.host} e subdomínios" if d.subdominios else d.host
            caminhos = f" (só {', '.join(d.caminhos)})" if d.caminhos else ""
            print(f"{alcance}{caminhos}: {d.instituicao}")
        return 0
    if args.comando == "verificar-url":
        try:
            regra = lista.regra(args.url)
        except ValueError as erro:
            print(f"RECUSADA: {erro}")
            return 1
        print(f"ACEITA: {regra.host} ({regra.instituicao})")
        return 0
    if args.comando == "buscar":
        print(f"Registro da busca: {_relativo(buscar(args, raiz, transporte), raiz)}")
        return 0
    entrada = (coletar if args.comando == "coletar" else catalogar)(args, raiz, transporte)
    print(f"Fonte {entrada['id']} registrada como pendente: {entrada['original_path']} "
          f"(SHA-256 {entrada['sha256'][:12]}…, licença: {entrada['license']}).")
    if entrada.get("markdown_path"):
        print(f"Próximo passo: corpus/.venv/bin/python corpus/scripts/convert_pdfs.py --source {entrada['id']} "
              "--overwrite e corpus/scripts/verify_corpus.py.")
    print("Aprovação: protocolo do corpus/README.md (checklist, conflito de interesse e amostra de páginas).")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, ColetaFalhou, FileExistsError, FileNotFoundError) as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        sys.exit(1)
