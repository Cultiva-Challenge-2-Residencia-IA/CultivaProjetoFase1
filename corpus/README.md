# Corpus científico de Nutrição

Esta etapa obtém os PDFs oficiais e produz transcrições em Markdown, com marcadores e links a todas as páginas dos originais. Documentos sem decisão registrada permanecem com aprovação pendente; conversão e conferência amostral não tornam uma fonte elegível para responder aos usuários.

O corpus científico é separado dos dados pessoais. Não colocar aqui perfis, registros de hábitos/saúde, conversas, fotos, áudios ou PDFs pessoais enviados por usuários do aplicativo. A inclusão bibliográfica solicitada nesta tarefa não incorpora registros pessoais ao corpus.

## Fontes e procedência

### Estudos — novos documentos indicados em 10/12/2026

Pashler et al. (2007) já constava no catálogo e foi preservado sem duplicação. Foram convertidos pelo pipeline local Boruchovitch (2014), Joly et al. (2015), a revisão sobre procrastinação acadêmica (2008–2017), o *Guia de Técnicas para a Gestão do Tempo de Estudos* e o guia traduzido de Rapaport.

**Situação em 11/12/2026:** após limpeza de capas, cabeçalhos editoriais, bios e seções de referências via `corpus/scripts/config/rag.yaml`, conferência das 10 páginas com aviso de Rapaport contra o PDF (`corpus/scripts/config/rapaport-como-estudar-guia-breve-pt.yaml`, `page_notes`) e regeneração dos Trechos, todas as **5 fontes convertidas** (`boruchovitch-autorregulacao-aprendizagem-2014`, `joly-competencia-estudo-exatas-2015`, `procrastinacao-academica-estudantes-universitarios-revisao-2018`, `guia-tecnicas-gestao-tempo-estudos` e `rapaport-como-estudar-guia-breve-pt`) passaram a `approval_status: aprovado` por decisão do solicitante em 11/12/2026 (somando +246 Trechos; **9 fontes e 919 Trechos aprovados em Estudos**). Licenças não confirmadas seguem como `pendente` dentro do aceite de risco acadêmico de 06/11/2026.

Nova tentativa de aquisição das 3 fontes `original_pendente` em 11/12/2026 não obteve PDFs: `lima-silva-procrastinacao-ansiedade-2021` recebeu HTTP 403 (`text/html`) do PePSIC, e `educapes-oficina-estudando-textos-academicos` e `educapes-metodos-tecnicas-estudo` receberam HTTP 200 com 0 bytes do servidor eduCAPES. Por autorização do solicitante em 11/12/2026, essas 3 entradas permanecem como `original_pendente` e foram substituídas por 3 fontes CC-BY em JATS XML coletadas via `coletar_fonte.py` no Europe PMC, convertidas via `convert_jats.py` e aprovadas: `leppink-cognitive-load-theory-2015` (`PMC4456454`, 41 Trechos), `wiechmann-note-taking-comprehension-2022` (`PMC9247713`, 33 Trechos) e `xie-short-video-academic-procrastination-2023` (`PMC10756502`, 50 Trechos) — totalizando **12 fontes e 1.043 Trechos aprovados em Estudos**.

**Rapaport, acentos (11/12/2026):** o PDF, gerado em LaTeX, guarda os acentos soltos da letra (`n˜ao`, `introduc¸˜ao`, `vocˆe`), e os acentos de maiúsculas no início de frase aparecem deslocados em `<sup>` (`E muito f´acil<sup>´</sup>`). Os 87 Trechos aprovados antes desta correção tinham 402 tis e 214 cedilhas soltos, o que impedia a busca lexical de achar "não" ou "ação". A correção está em `replacements` no `corpus/scripts/config/rapaport-como-estudar-guia-breve-pt.yaml`, com contagem exata por página; o algoritmo da página 17, que vinha com as palavras coladas, foi transcrito sem acrescentar palavras. O sumário (páginas 3 e 4) saiu dos Trechos, que passaram a 79, sem nenhum acento solto. A cobertura lexical do relatório cai abaixo de 98% nessas páginas porque a camada de texto do PDF tem as palavras partidas no acento. O autor no manifesto foi corrigido para William J. Rapaport, como na capa.

Não foi possível obter nesta execução o artigo Lima-Silva et al. via PePSIC (HTTP 403) nem os dois PDFs eduCAPES (a resposta recebida pelo downloader não era PDF). Permanecem catalogados, sem originais ou conversões; não entram nos Trechos. Repetir a aquisição e conferir autores, edição e licença no original antes de aprovar.

O catálogo é [`manifest.yaml`](manifest.yaml), mantendo `version: 1` e `sources`. Os campos `id`, `source`, `license` e `version` foram preservados e complementados com título, instituições, ano/edição, endereço efetivo de download, caminhos, SHA-256 e status.

| Documento | Edição obtida | Páginas físicas do PDF | Origem utilizada |
|---|---|---:|---|
| Guia alimentar para a população brasileira | 2ª edição, 1ª reimpressão, Ministério da Saúde, 2014 | 158 | [BVS / Ministério da Saúde](https://bvsms.saude.gov.br/bvs/publicacoes/guia_alimentar_populacao_brasileira_2ed.pdf) |
| Fascículo 1 — bases teóricas e metodológicas e protocolo para a população adulta | 1ª edição, versão eletrônica, Ministério da Saúde e USP, 2021 | 28 | [BVS / Ministério da Saúde](https://bvsms.saude.gov.br/bvs/publicacoes/protocolos_guia_alimentar_fasciculo1.pdf) |
| Martins et al. — Participação crescente de produtos ultraprocessados na dieta brasileira (1987-2009) | Rev Saúde Pública 47(4):656-665, 2013 | 10 | [SciELO](https://www.scielo.br/j/rsp/a/VxDyNppnrq8vv6jQtZfSsRP/?lang=pt) |
| Souza e Backes — Autopercepção do consumo alimentar e adesão aos Dez Passos para Alimentação Saudável entre universitários de Porto Alegre | Ciênc Saúde Coletiva 25(11):4463-4472, 2020 | 10 | [SciELO](https://www.scielo.br/j/csc/a/ZzMLsShvSMNPwPttjKqtGSC/?lang=pt) |
| Guia alimentar de dietas vegetarianas para adultos | SVB, Eric Slywitch, 2012; número de edição não identificado | 66 | Arquivo `guia-alimentar.pdf` fornecido pelo solicitante em 05/11/2026 |
| Conhecimento nutricional e suplementação alimentar por praticantes de exercícios físicos | Moreira e Rodrigues, Rev Bras Med Esporte, 20(5):370–373, 2014 | 4 | [SciELO](https://www.scielo.br/j/rbme/a/6jY5gFm9DgdYjjGx7TsNQ5R/?format=pdf&lang=pt), obtido em 05/11/2026 |
| Effects of intermittent fasting on metabolism in men | Azevedo, Ikeoka e Caramelli, Rev Assoc Med Bras, 59(2):167-173, 2013 | 7 | [SciELO](https://www.scielo.br/j/ramb/a/t4WdR3Hf36jwhLdtywQ77vf/?lang=en), obtido em 05/11/2026 |
| Perfil dos estudantes que cursam enfermagem: qualidade de vida, sono e hábitos alimentares | Salvi, Mendes e Martino, Rev Bras Enferm, 73(supl. 1):e20190365, 2020 | 8 | [SciELO](https://www.scielo.br/j/reben/a/SKHWrVrjcT9ppdYJ5tHT5pL/?lang=pt), obtido em 05/11/2026 |
| Água, Hidratação e Saúde | SBAN, documento técnico, 2016 (ano inferido do PDF) | 16 | PDF fornecido pela equipe; origem pública não identificada |
| Depressão, ansiedade e estresse e o comportamento alimentar | Brisotto, Silva e Andretta, Rev Bras Ter Cogn, 18(2):153-160, 2022 | 8 | PDF fornecido pela equipe; endereço do Crossref não verificado |
| Posicionamento sobre o tratamento nutricional do sobrepeso e da obesidade | ABESO, Departamento de Nutrição, 1ª ed., 2022 | 260 | PDF fornecido pela equipe; origem pública não identificada |
| Modificações dietéticas, reposição hídrica, suplementos alimentares e drogas | SBME (editores Hernandez e Nahas), Rev Bras Med Esporte, 15(3 supl):2-12, 2009 | 10 | [SciELO](https://www.scielo.br/j/rbme/a/4Y4gRJxwpZjVT4PsXRxtH9k/?lang=pt), obtido em 05/11/2026 |
| Contribuições da psicologia e da nutrição para a mudança do comportamento alimentar | França et al., Estud Psicol (Natal), 17(2):337-345, 2012 | 9 | [SciELO](https://www.scielo.br/j/epsic/a/rTfZMqP9HwXxBhjdFkwBmBC/?lang=pt), obtido em 05/11/2026 |
| Barreiras percebidas para o consumo de frutas e de verduras ou legumes em adultos brasileiros | Santos et al., Ciênc Saúde Coletiva, 24(7):2461-2470, 2019 | 10 | [SciELO](https://www.scielo.br/j/csc/a/LSm9mRVdJnBCpF7zvPXxsSP/?lang=pt), obtido em 05/11/2026 |
| Fatores associados ao consumo de frutas e hortaliças no Brasil, 2006 | Jaime et al., Rev Saúde Pública, 43(supl 2):57-64, 2009 | 8 | [SciELO](https://www.scielo.br/j/rsp/a/nSLrmKkbfjXMF4XbhgGcqcx/?lang=pt), obtido em 05/11/2026 |
| Uma nova classificação de alimentos baseada na extensão e propósito do seu processamento | Monteiro et al., Cad Saúde Pública, 26(11):2039-2049, 2010 | 11 | [SciELO](https://www.scielo.br/j/csp/a/fQWy8tBbJkMFhGq6gPzsGkb/?lang=pt), obtido em 05/11/2026 |
| Alimentos ultraprocessados e perfil nutricional da dieta no Brasil | Louzada et al., Rev Saúde Pública, 49:38, 2015 | 11 | [SciELO](https://www.scielo.br/j/rsp/a/dm9XvfGy88W3WwQGBKrRnXh/?lang=pt), obtido em 05/11/2026 |
| Impacto de alimentos ultraprocessados sobre o teor de micronutrientes da dieta no Brasil | Louzada et al., Rev Saúde Pública, 49:45, 2015 | 8 | [SciELO](https://www.scielo.br/j/rsp/a/ffxtXJygXWTrgxwyHgvqFKz/?lang=pt), obtido em 05/11/2026 |
| Ingestão dietética e fatores associados ao consumo alimentar de universitários brasileiros: uma revisão | Rossetti, Segur Aliment Nutr, 22(2), 2015 | 8 | [Portal da revista](https://periodicos.sbu.unicamp.br/ojs/index.php/san/article/view/8642509), obtido em 05/11/2026 |
| Código de Ética e de Conduta do Nutricionista (Resolução CFN nº 599/2018) | Conselho Federal de Nutricionistas, 2018 | 19 | [CFN](http://www.cfn.org.br/wp-content/uploads/2018/04/codigo-de-etica.pdf), obtido em 05/11/2026 |
| Relação entre sono e obesidade: uma revisão da literatura | Crispim et al., Arq Bras Endocrinol Metab, 51(7):1041-1049, 2007 | 9 | [SciELO](https://www.scielo.br/j/abem/a/GQ8CpsS5gdGW5yzrRTHz8Yt/?lang=pt), obtido em 06/11/2026 |
| Ansiedade, qualidade do sono e compulsão alimentar em adultos com sobrepeso ou obesidade | Fusco et al., Rev Esc Enferm USP, 54:e03656, 2020 | 8 | [SciELO](https://www.scielo.br/j/reeusp/a/VbCfRCz8XWkBF7bTnXhS44G/?lang=pt), obtido em 06/11/2026 |

Consulta e obtenção dos dois documentos do Ministério da Saúde: **03/11/2026**. O endereço do Guia informado no pedido redirecionou para autenticação; o arquivo foi obtido na BVS oficial. A edição foi identificada na capa e nos créditos, mas não foi possível comparar seus bytes com os do endereço indisponível. As fichas catalográficas indicam 156 e 26 páginas, respectivamente; o total físico inclui páginas adicionais. Os marcadores desta conversão usam sempre a posição física no PDF, começando em 1.

Os dois PDFs do Ministério da Saúde declaram **CC-BY-NC-SA-4.0** na página física 3: atribuição, uso não comercial e compartilhamento pela mesma licença. Originais e textos derivados mantêm a atribuição aos autores institucionais e essa licença. As transformações realizadas são extração, estruturação em Markdown, OCR pontual e correções de transcrição identificadas; não há endosso do Ministério ou da USP ao CULTIVA. A compatibilidade dessa licença com o uso pretendido pelo produto permanece **pendente**; esta atualização aprova somente Martins e Souza e Backes.

Os dois artigos científicos têm licenças próprias, registradas em `manifest.yaml`: Souza e Backes (2020) é **CC-BY-4.0** (evidência na página física 10 do PDF) e Martins et al. (2013) é **CC-BY-NC-3.0**, conforme a página do artigo no SciELO, pois o PDF não traz a licença impressa. A equipe registrou ambos como `revisado`/`aprovado`, com licença `compatível` somente para o uso acadêmico interno atual; isso não autoriza produto ou vitrine paga futura.

O artigo de Martins et al. usa a classificação por extensão e propósito do processamento (base da NOVA), mas **não é o artigo original da classificação** (Monteiro et al., 2010, Cadernos de Saúde Pública). A revisão sistemática de Perez et al. (2021) citada no pedido inicial não foi localizada no Crossref e por isso não foi catalogada.

### Guia da SVB (inclusão de 05/11/2026)

O PDF recebido é o **Guia alimentar de dietas vegetarianas para adultos**, de **Eric Slywitch**, publicado pela **SVB em 2012**, conforme capa e créditos (páginas 1 e 3). Não há identificação de autoria conjunta com a SBAN; o posicionamento SBAN mencionado no pedido continua **não obtido**. Não classificar este arquivo como esse posicionamento. O número de edição não foi identificado.

O original recebido foi preservado byte a byte. Os endereços oficiais indexados [old.svb.org.br](https://old.svb.org.br/livros/guia-alimentar.pdf) e [veg.svb.org.br](https://veg.svb.org.br/livros/guia-alimentar.pdf) retornaram HTTP 404 na tentativa de download; a equivalência com uma cópia online permanece não confirmada. O manifesto registra a origem recebida e essa limitação, sem URL de download funcional presumida.

A página 3 declara uma **permissão própria de reprodução parcial ou total com citação da fonte, sem venda ou qualquer fim comercial**. Não atribuir Creative Commons a esta fonte. Para o uso acadêmico interno atual, a equipe registrou a compatibilidade limitada ao texto literal da permissão; produto ou vitrine paga permanece bloqueado.

A relação com a adaptação a preferências vegetarianas é uma **hipótese de utilidade**, não resultado demonstrado pela conversão nem aprovação do requisito. O guia é de 2012 e contém conteúdo destinado a profissionais, inclusive prescrição nutricional: atualização científica, elegibilidade e compatibilidade com os limites educativos do produto exigem avaliação própria. Nenhuma recomendação clínica foi atualizada ou validada nesta transcrição.

Para regenerar apenas esta fonte, com o original já preservado:

```bash
corpus/.venv/bin/python corpus/scripts/convert_pdfs.py --source guia-dietas-vegetarianas-svb-2012 --overwrite
```

Foram extraídas todas as 66 páginas pela camada textual com PyMuPDF Layout, sem OCR: a única página abaixo do limiar de texto (66) é uma contracapa decorativa com os dizeres presentes na camada nativa, conferida visualmente. Não foi necessária instalação de dependências nem alteração dos scripts. A configuração `scripts/config/svb-2012.yaml` registra decisões e a correção literal de uma quebra de URL. Isso não elimina a necessidade de revisão integral de figuras, tabelas e hierarquia dos títulos.

### Artigo de Moreira e Rodrigues (inclusão de 05/11/2026)

**Referência:** Moreira, Fernanda Pedrotti; Rodrigues, Kelly Lameiro. Conhecimento nutricional e suplementação alimentar por praticantes de exercícios físicos. *Revista Brasileira de Medicina do Esporte*, 20(5):370–373, 2014. DOI: [10.1590/1517-86922014200500795](https://doi.org/10.1590/1517-86922014200500795). O PDF baixado da SciELO é idêntico, por SHA-256, ao anexo recebido; preservado sem modificar os bytes. Os marcadores físicos 1–4 correspondem às páginas impressas 370–373.

**Justificativa de inclusão solicitada:** “Contribui para contextualizar o consumo de suplementos, a autoindicação e a necessidade de orientação nutricional. Apoia as respostas educativas do CULTIVA relacionadas à RN02 e ao encaminhamento para profissionais.” É uma finalidade proposta para curadoria; conversão não comprova atendimento ao requisito nem aprovação da fonte.

O título anterior informado pelo solicitante não foi encontrado no manifesto ou na documentação local inspecionada, portanto não houve registro local a substituir. Não foi alterado o repositório externo de documentação.

**Limite da evidência:** estudo transversal descritivo com 60 frequentadores de uma academia de Pelotas; excluiu atletas de rendimento e pessoas que recebiam orientação nutricional (página física 2). Não é prova dos riscos de todos os suplementos nem estabelece causalidade ou representatividade de todos os praticantes. O encaminhamento e a restrição de prescrição continuam definidos pelas regras do produto, independentemente deste estudo. **Divergência de numeração:** nas [regras originais consultadas em 05/11/2026](https://github.com/Cultiva-Challenge-2-Residencia-IA/Documentacao-Cultiva/blob/main/docs/regras-de-negocio.md), RN02 é o alerta de orientação profissional; o bloqueio de prescrição consta na RN01. O pedido o atribuiu à RN02. A justificativa foi mantida literalmente; nenhuma regra foi renumerada ou modificada. A aprovação formal dos requisitos continua não confirmada.

**Licença:** a [página do artigo na SciELO](https://www.scielo.br/j/rbme/a/6jY5gFm9DgdYjjGx7TsNQ5R/?lang=pt) declara Creative Commons Atribuição Não Comercial e vincula [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/); o PDF não exibe o aviso. Esta transcrição mantém atribuição às autoras; alterações são estruturação, recomposição de tabela/gráfico e correções de extração registradas. Não há endosso das autoras ao CULTIVA. Compatibilidade com o uso pretendido permanece pendente.

**Conversão e conferência:** extração nativa com o conversor existente; conferidas as quatro páginas renderizadas, as quatro tabelas (células, percentuais, unidades, sinais e valores de p), os resumos nos três idiomas, a Figura 1, a continuidade dos parágrafos em colunas, conclusões e referências 1–21. Dois cabeçalhos de tabela saíram corrompidos; a página 3 foi recomposta por ajuste literal. Figura 1 transcrita em tabela (Baixo 33,3; Moderado 51,7; Alto 15), mantendo a escala e o link ao PDF. Corrigidos falso tachado do rodapé, quebra espúria de musculação, continuidade da referência 11 e espaço de URL. OCR apenas no brasão da página 1 foi impreciso e ficou no relatório, sem contaminar o corpo da transcrição. Sem exportar imagens; conferências visuais ficaram em `/tmp`.

**Resultados desfavoráveis preservados:** os resultados informam 78,9% de homens (páginas 1–2), enquanto a discussão informa 75,9% para n=15 (página 3); a Tabela 3 mantém 17/19 e 89,95%, embora a divisão resulte em aproximadamente 89,47%. Os números publicados não foram corrigidos nem harmonizados. Alertas lexicais incluem palavras hifenizadas, referências sobrescritas e notas com sinais matemáticos; cobertura lexical não mede fidelidade semântica. Brasão circular, geometria do gráfico, espaçamento e hierarquia visual não estão integralmente representados em Markdown. Os URLs históricos das referências não foram validados.

Para regenerar somente este artigo (ajustes em `scripts/config/moreira-rodrigues-2014.yaml` e `scripts/ajustes/moreira-rodrigues-p003.md`):

```bash
corpus/.venv/bin/python corpus/scripts/convert_pdfs.py --source moreira-rodrigues-conhecimento-nutricional-suplementacao-2014 --download-ocr --overwrite
```

Para Martins e Souza e Backes, a revisão humana e a aprovação para o escopo acadêmico interno foram registradas no relatório do issue #8. Isso não equivale a aprovação jurídica, científica ampla ou autorização para uso comercial pelo produto.

### Artigos do jejum intermitente e do sono dos estudantes (inclusão de 05/11/2026)

Os dois PDFs foram obtidos no SciELO pelo DOI e convertidos pelo pipeline padrão, sem OCR. Os `.md` transcritos que a equipe já tinha não foram usados, para manter a cadeia de hashes a partir do original.

- **Azevedo et al. (2013)** é uma revisão narrativa **em inglês**, com resumo em português. A busca por palavras com perguntas em português só a alcança pelo resumo em português. O PDF imprime "© 2013 Elsevier Editora Ltda. All rights reserved", enquanto a página do SciELO declara **CC-BY-NC-4.0**; a divergência está registrada no manifesto e a licença segue pendente de análise. A evidência é majoritariamente de modelos animais, e o artigo não autoriza orientar jejum individual (RN01).
- **Salvi et al. (2020)** é um estudo transversal com 195 estudantes de enfermagem (87,1% mulheres) sobre sono, qualidade de vida e hábitos alimentares. Licença **CC-BY-4.0**, conforme a página do SciELO. Não se generaliza para todos os universitários.


### Documentos recebidos da equipe (inclusão de 05/11/2026)

Os três PDFs vieram da branch `feat/nutricao-rag-mvp` (pasta `docs/nutricao/`), foram preservados byte a byte e reconvertidos pelo pipeline padrão. Os `.md` transcritos por outro conversor não foram usados, porque não têm marcadores de página nem relatório. A conversão fez OCR de 2 páginas da SBAN e 32 da ABESO (quase todas folhas de abertura de capítulo, sem texto).

- **Licença pendente nos três.** Nenhum PDF declara licença, e a origem pública de dois deles não foi identificada. O da ABESO é um livro com ficha catalográfica e ISBN, tratado como obra com direitos reservados até confirmação. Como o repositório é público, convém confirmar a permissão antes de manter os PDFs nele.
- **SBAN, Água, Hidratação e Saúde:** os rótulos de página do PDF trazem o nome de arquivo "Nestle_Folheto_Aguas_MaterialCientifico", o que sugere material produzido para a Nestlé. Patrocínio e conflito de interesse não foram esclarecidos e precisam ser avaliados antes da aprovação (RN16).
- **Brisotto et al.:** estudo transversal com 209 adultos; não demonstra causalidade.
- **ABESO:** documento para profissionais, com condutas dietéticas e prescrição nutricional. Preservar o conteúdo não autoriza o aplicativo a prescrever (RN01).
- **Limpeza para o RAG:** o descarte de referências termina no título do capítulo seguinte (`resume_after_skip` em `scripts/config/rag.yaml`), porque os capítulos da ABESO não têm título marcado e a regra anterior descartava o início deles.


### Nove fontes complementares (inclusão de 05/11/2026)

Buscadas para cobrir a lista de fontes do projeto. Os PDFs vêm do SciELO (licença conferida na página de cada artigo), do portal da revista (Rossetti) e do CFN. Vários títulos da lista original não foram localizados, e foram trocados por artigos verificáveis do mesmo tema; o critério de cada troca está nas notas `purpose_note` do manifesto.

- **Códigos e diretrizes:** o Código de Ética do CFN (Resolução 599/2018) e a diretriz da SBME de 2009 são documentos para profissionais e definem limites que o produto não pode ultrapassar (RN01). O PDF do CFN que a busca indicava como "Código de Ética" era um material de treinamento de fiscais; usei a cartilha oficial do CFN. Fontes secundárias informam que a **Resolução CFN nº 856/2026 revoga a 599/2018** e traz uma seção sobre inteligência artificial; o texto oficial não foi localizado no site do CFN, então não foi catalogado, e a vigência precisa ser confirmada.
- **Licenças:** CC-BY-NC (4.0 ou 3.0) em sete artigos e CC-BY-4.0 em um (Santos et al.), todas conforme a página do artigo, pois os PDFs não trazem a licença impressa. O código do CFN fica com licença `pendente`: é ato oficial, mas a interpretação sobre direitos autorais precisa de confirmação. Todas as licenças não comerciais seguem pendentes de análise frente à RN12.
- **Sono e alimentação:** o título "O impacto da privação de sono e fadiga no comportamento alimentar" (Revista de Nutrição) não foi localizado. Entraram, em português, Crispim et al. (2007), revisão sobre sono e obesidade, e Fusco et al. (2020), sobre ansiedade, sono e compulsão alimentar em adultos.
- **Não localizado:** o texto exato "Comportamento alimentar e suas interfaces com a saúde e o estresse". O estudo de Penaforte et al. (Demetra, 2016), sobre estresse e comportamento alimentar de universitários, foi identificado, mas o servidor da revista não respondeu para o download.

### Nove fontes para lacunas do corpus (inclusão de 20/11/2026)

PDFs reunidos pelo autor da inclusão para cobrir temas perguntados e ausentes do corpus: kombucha, hipertensão, dislipidemias, diabetes, rótulos, suplementos e mitos alimentares. **Todas entram com `approval_status: pendente`**, então não chegam ao RAG até uma revisão de aprovação.

- **Fontes:**
  - Gabe e Jaime (Rev Saúde Pública, 2026), sobre conhecimento em alimentação e adesão ao Guia (NutriNet-Brasil);
  - "Desmistificando dúvidas sobre alimentação e nutrição" (Ministério da Saúde e UFMG, 2016);
  - Protocolo de uso do Guia Alimentar, volume 3: orientação alimentar de adultos com hipertensão (Ministério da Saúde e UnB, 2022);
  - Diretriz Brasileira de Dislipidemias e Prevenção da Aterosclerose (SBC, 2025);
  - Diretriz Brasileira de Hipertensão Arterial (SBC, SBH e SBN, 2025);
  - Fraiz et al. (Fermentation, 2025), revisão sistemática sobre kombucha, **em inglês** (`language: en`);
  - Perguntas e respostas da Anvisa sobre rotulagem nutricional (4ª edição, 2024) e sobre suplementos alimentares (9ª edição, 2025);
  - Terapia nutricional no pré-diabetes e no diabetes tipo 2 (Diretriz SBD 2023, versão web).
- **Licenças, conforme o próprio PDF:**
  - CC BY-NC-SA 4.0 no material do Ministério da Saúde e da UFMG e no protocolo de hipertensão;
  - CC BY 4.0 na revisão de kombucha;
  - "Licença de Atribuição Creative Commons", sem versão impressa, em Gabe e Jaime e nas duas diretrizes da SBC;
  - sem licença declarada nos dois documentos da Anvisa e na diretriz da SBD (`license: pendente`, `risco_aceito_uso_academico_sem_fins_lucrativos`). O aceite de risco de 06/11/2026 vale também para essas três (decisão da equipe registrada em 24/11/2026).
- **Escopo:**
  - as diretrizes da SBC, da SBD e o protocolo de hipertensão são documentos para profissionais e tratam de diagnóstico e de remédios. Preservá-los não autoriza o aplicativo a diagnosticar nem a prescrever (RN01);
  - na aprovação, avaliar restringir os Trechos das diretrizes da SBC às seções de alimentação e estilo de vida (`skip_pages`).
- **Ressalvas da origem:**
  - a URL exata do PDF de rotulagem da Anvisa não foi localizada, e a origem registrada é a pasta de publicações;
  - o PDF da SBD é a impressão da página web pelo navegador e traz duas datas de revisão; uma segunda impressão idêntica foi descartada;
  - os documentos da Anvisa podem mudar com as consultas públicas de 2025. Confirmar a vigência antes de aprovar.
- **Conversão:**
  - sem OCR, exceto 7 páginas quase vazias (capas e separadores do material do Ministério da Saúde e do protocolo);
  - a maior parte dos alertas de cobertura lexical vem de tabelas (`<br>` dentro das células) e de números de citação colados às palavras. A perda real fica em tabelas e quadros com texto girado, como o formulário de marcadores do protocolo (página 10) e quadros de remédios da diretriz de hipertensão;
  - capas, equipes, declarações de conflito de interesse, sumários, siglas, índices e referências ficam fora dos Trechos (`scripts/config/rag.yaml`).
- **Windows:** com `core.autocrlf=true`, o Git grava os Markdown com CRLF e o `verify_corpus.py` acusa edição. Os scripts também gravam CRLF no Windows. Nesta inclusão, os derivados foram gerados com LF, como no restante do repositório. Até a #88, o `prepare_rag.py` gravava o `jsonl_path` do `geracao.json` com a barra do sistema, e no Windows saía `corpus\nutricao\rag\…`, que o Linux do CI não acha. Agora ele grava sempre com `/`, e o `verify_trechos.py` acusa caminho com `\` também no Windows.


## Decisão sobre licenças e uso das fontes

**Registrada em 06/11/2026, a pedido de Felipe de Jesus Rodrigues (Grupo 12).**

**Decisão.** O repositório mantém os PDFs originais, os Markdown e os Trechos de todas as fontes do corpus, inclusive as de licença ausente, ambígua ou em conflito, e a equipe **assume o risco** de fazê-lo. Em 12/11/2026, a equipe decidiu também manter o repositório **público** com esses arquivos, dentro do mesmo aceite.

**Justificativa.** O CULTIVA é um **projeto de aprendizado** da Residência em Inteligência Artificial, **sem fins lucrativos**, sem cobrança e sem exploração comercial. As fontes foram obtidas de acesso gratuito, e o uso é educacional: apoiar a prática de um RAG com citação de fonte. As licenças não comerciais (CC BY-NC, CC BY-NC-SA e a permissão da SVB) são compatíveis com esse uso enquanto ele não for comercial.

**O que isso não é.** Aceitar o risco não é uma licença nem um parecer jurídico. Para as fontes sem licença declarada, vale o padrão de direitos reservados, e o respaldo é a finalidade acadêmica e a baixa probabilidade de reclamação, não uma permissão do titular. Ser gratuito para baixar não equivale a ser livre para redistribuir.

**Situação por fonte** (campo `intended_use_license_review` do `manifest.yaml`):

| Situação | Fontes |
|---|---|
| `compativel_cc_by` | Souza e Backes (2020), Salvi et al. (2020), Santos et al. (2019) |
| `compativel_uso_nao_comercial` | Guia Alimentar, Fascículo 1, Guia da SVB, Moreira e Rodrigues, Martins et al., SBME, França et al., Jaime et al., Monteiro et al., Louzada et al. (duas), Rossetti |
| `risco_aceito_uso_academico_sem_fins_lucrativos` | SBAN (Água, Hidratação e Saúde), Brisotto et al., ABESO (2022), Azevedo et al. (PDF com direitos reservados da Elsevier, página do SciELO com CC BY-NC), Código de Ética do CFN (ato oficial, interpretação a confirmar) |

**Condições do aceite.**

- Manter a atribuição completa dos autores e da instituição e o link da fonte nas respostas (RN04, RN17).
- **Retirar o arquivo e os derivados do repositório sem discussão** se o titular dos direitos pedir. Quem receber o pedido deve registrá-lo aqui.
- Não usar o corpus, o Markdown nem os Trechos fora deste projeto, nem em produto comercial.
- Os derivados do Guia e do Fascículo (CC BY-NC-SA 4.0) permanecem sob a mesma licença.
- O aceite de risco não aprova nenhuma fonte por si só: a aprovação é outra decisão (veja "Aprovação das fontes"). Martins et al. e Souza e Backes foram aprovadas em `nutricao/relatorios/revisao-issue-8.md`; outras 19 fontes, em `nutricao/relatorios/revisao-aprovacao-corpus.md`. A SBAN segue `pendente`.

**Quando reavaliar.** Antes de qualquer cobrança ou monetização, de ativar a vitrine paga de profissionais (RN12), de abrir o aplicativo a usuários externos em produção ou de distribuir o corpus fora deste repositório. Também se algum titular se manifestar. Alternativas já identificadas: a ABESO tem versão em inglês sob CC BY 4.0 (DOI 10.1186/s13098-023-01037-6), e é possível pedir autorização de reprodução à ABESO, à SBAN e à revista do Brisotto.

## Aprovação das fontes

Decisões de 06/11/2026.

- **Status único.** A elegibilidade de uma fonte é o `approval_status` do manifesto, com `pendente` ou `aprovado`. O `review_status` foi abolido: não aparece mais no manifesto, nos Markdown, nos relatórios nem nos Trechos. O `conversion_status` continua descrevendo a conversão.
- **O que `aprovado` significa.** A fonte foi conferida e pode alimentar o RAG. Não é aprovação jurídica nem científica ampla. A **licença não entra no gate**: fica em `intended_use_license_review` e vale o aceite de risco da seção anterior.
- **Quem aprova.** Qualquer pessoa do projeto.
- **Como.** Todas as fontes de uma vez, em um PR de aprovação do corpus depois de uma revisão geral. Exceção registrada: Martins et al. e Souza e Backes foram aprovadas antes, no PR #25 (issue #8).
- **Situação em 08/11/2026.** O PR de aprovação do corpus aprovou 19 fontes, duas com ressalva em `data_quality_note` (Guia da SVB: origem online não confirmada; Código do CFN: vigência não confirmada). A **SBAN (Água, Hidratação e Saúde) segue `pendente`** por conflito de interesse evidente (material aparentemente produzido para a Nestlé, RN16). Com isso, 21 das 22 fontes estão aprovadas. Revisão e método em [`nutricao/relatorios/revisao-aprovacao-corpus.md`](nutricao/relatorios/revisao-aprovacao-corpus.md).
- **Situação em 03/12/2026.** O mantenedor (feliperodri0) aprovou as 10 fontes de Nutrição que estavam `pendente` com Trechos gerados: a SBAN e as 9 incluídas em 20/11/2026. Com isso, as 31 fontes de Nutrição com Trechos estão aprovadas. As ressalvas que pediam decisão antes da aprovação continuam registradas no manifesto: patrocínio da SBAN (RN16), vigência das perguntas e respostas da Anvisa. Os Trechos das duas diretrizes da SBC ficam restritos às páginas de alimentação e estilo de vida (`skip_pages`, revisão do PR #152), porque o resto trata de diagnóstico e de remédios. As medições de busca estão em `eval/relevancia/resultados.md`, seção 9. ACSM 2015 e ACC 2026 seguem `kind: original_only` e `pendente`.
- **Critério mínimo.** Checklist curta (origem verificável, documento vigente, sem conflito de interesse evidente e escopo adequado) e conferência de uma amostra de páginas contra o PDF, incluindo as de tabela.
- **Páginas inconfiáveis.** As que a revisão apontar como inconfiáveis saem dos Trechos com `skip_pages` em `scripts/config/rag.yaml`, e a ressalva vai em `data_quality_note` no manifesto.
- **Regeneração.** O `convert_pdfs.py` recusa fonte aprovada. Para regenerar uma, volte o `approval_status` para `pendente` e reaprove depois.
- **Configurações por fonte (issue #26, 19/11/2026).** As 22 fontes têm `conversion_config`; a da ABESO está no item seguinte. As 17 configurações novas registram em `page_notes` o que foi conferido em cada página com aviso: a revisão de 08/11, a comparação de números do PDF com o Markdown ou a decisão de `skip_pages`. Também registram em `sparse_page_decisions` o uso do texto nativo nas capas e contracapas do CFN e numa página sem conteúdo da SBAN, porque nelas o OCR só gerava caracteres espúrios. As 16 fontes aprovadas voltaram a `pendente` para a conversão e foram reaprovadas no mesmo PR: os Trechos ficaram idênticos (as notas de conversão não entram nos Trechos).
- **Tachado falso (issue #69, 19/11/2026).**
  - **CFN:** nas páginas 7 a 18, um colchete decorativo da camada nativa vinha com tachado (`~~[~~`) no cabeçalho corrido e no rodapé com o número da página. Os `replacements` (com `count` exato) tiram o colchete e o rodapé inteiro.
  - **ABESO:** nas páginas 184 e 218, o tachado partia palavras ("qu ~~e a~~ cafeína", "bastant ~~e h~~ eterogêneos"), refeitas por `replacements`.
  - **Efeito:** nenhum Trecho tem mais `~~`. Mudaram o texto de 16 Trechos (14 sem o ruído e 2 da p17 do CFN redivididos, com o conteúdo da página idêntico); v1, v2, risco e abstenção ficaram iguais.
- **Caixa do texto (issue #27, 19/11/2026).**
  - **Causa:** o `to_markdown` do PyMuPDF perde a caixa em fontes com versalete e no início de frases. No Guia, saía "PREfIRA SEmPRE AlImENToS" e "também", onde o PDF tem "Prefira sempre alimentos" e "Também".
  - **Correção:** a opção `restore_case_from_native` alinha as palavras do Markdown com o texto nativo da página e usa a caixa do nativo quando ela é regular. Ela não rebaixa maiúsculas corretas e não importa a caixa irregular do próprio nativo, como "SAÚde" na capa.
  - **Resultado no Guia:** os Trechos com frase em minúscula depois de ponto caíram de 195 para 6, e os com palavra em caixa irregular, de 63 para 25 (sobram nomes compostos e siglas, mais seis palavras em que o próprio nativo é irregular).
  - **Crispim:** a capitular e a primeira linha da página 1, extraídas fora de ordem, foram refeitas por `replacements`.
  - **Reaprovação:** as 21 fontes aprovadas passaram por `pendente` para a regeneração, porque o script mudou. Só os Markdown do Guia e do Crispim mudaram.
  - **SBME (issue #72, 21/11/2026):** a opção também foi ligada na SBME, onde saía "sUPleMeNTOs alIMeNTaRes" e "aUMeNTO". Os títulos que ela não alcança (vêm em outra posição no texto nativo e o alinhamento não os acha) foram refeitos por `replacements` com a caixa do nativo, inclusive "IV." nas páginas 7, 9 e 10 (na 8 o próprio PDF tem "Iv."). Os descartes da fonte em `rag.yaml` (créditos e cabeçalho corrido) passaram para a caixa nova. Os Trechos com palavra em caixa irregular no texto ou na seção, fora siglas e nomes (NaCl, mEq, hGH, McArdle, "aTUE" como no PDF), caíram de 35 para 0; os 103 Trechos mantêm id e conteúdo, só com a caixa mudada, e v1, v2 e o gate ficaram iguais.
  - **Saúde Física:** os seis candidatos em PDF (`kind: original_only`, ainda `pendente`) também foram reconvertidos com o script novo, depois da mesclagem da `main`. A opção não vale para eles; só mudaram o hash do script nos relatórios e o texto de OCR das figuras sem decisão de página no WHO 2020 e no WHO 2023 (caracteres espúrios que variam com a versão do Tesseract).
- **Configuração da ABESO (issue #26, 19/11/2026).**
  - **Notas:** `page_notes` nas 71 páginas com aviso: alertas de tokenização (palavras coladas a citações, palavras de cabeçalho intercaladas em palavras hifenizadas), com todos os números decimais do PDF presentes no Markdown.
  - **OCR:** `sparse_page_decisions` nas 32 páginas que passavam por OCR (separadores em branco, folhas de rosto e contracapa), que agora usam o texto nativo. O título da seção de 37 Trechos ficou melhor ("CAPÍTULO 3 MICROBIOTA…", acentos do capítulo 10), e um `replacement` na página 251 junta número e nome do capítulo 11.
  - **Página 225 fora dos Trechos:** a continuação da Tabela 5, com as doses pós-bariátrica, saía com as colunas misturadas, e a página foi para `skip_pages`, com `data_quality_note` no manifesto.
  - **Benchmarks:** v1, v2, risco e abstenção sem mudança.
- **Registro.** A revisão fica em `nutricao/relatorios/` (por exemplo, `revisao-issue-8.md`). O `verify_corpus.py` não aprova nada: só confere que os Trechos copiam o status atual do manifesto.

## Organização

```text
corpus/
  manifest.yaml
  nutricao/
    originais/       # PDFs obtidos, sem alteração dos bytes
    markdown/       # .md convertidos, ainda pendentes de revisão
    relatorios/     # JSON por documento: diagnóstico por página e hashes
  scripts/
    convert_pdfs.py
    prepare_rag.py
    verify_corpus.py
    verify_trechos.py
    requirements.txt
    config/         # decisões de OCR e correções vinculadas ao SHA-256
    ajustes/        # transcrições pontuais de páginas problemáticas
  saudefisica/
    originais/      # fontes prioritárias obtidas no formato publicado
    markdown/       # candidatas convertidas; ainda sem Trechos ou RAG
    relatorios/     # relatórios por página das conversões
```

## Saúde Física — fontes do RAG (issue #99)

Desde 24/11/2026, **18 fontes de Saúde Física estão no RAG**, com `approval_status: aprovado` pelo mantenedor (feliperodri0, issue #99), depois da conferência dos derivados contra os originais:

- as oito com original obtido entre as onze prioritárias (abaixo), antes `kind: original_only`;
- as fontes 11 a 19 do commit de organização do corpus de Saúde Física (275f6eb), catalogadas a partir de `saudefisica/inventario_corpus_saude_fisica.md`: OMS *At a Glance* 2020, relatório científico do HHS 2018 (779 páginas, inteiro), NHS (atividade física para adultos e aquecimento), NICE NG59 e NG226, Cochrane de exercício na dor lombar crônica (HTML em português), infográfico da diretriz patelofemoral da JOSPT e diretriz de entorse de tornozelo da JOSPT. Os derivados desse commit tinham sido gerados fora do pipeline (hashes de script desconhecidos, metadados incompletos e, na NG59 e na NG226, original diferente do convertido) e foram **regenerados** pelos scripts do repositório.

Ficaram de fora: a página pública da diretriz patelofemoral (`18-...-cpg-2019.html`, só links e autores, sem conteúdo; o infográfico entra no lugar), o HTML em inglês da Cochrane, o anexo de tabelas da OMS (20) e o guia do Ministério da Saúde para gestores (21), catalogados em 01/12/2026 pelo coletor da issue #106 como candidatos `pendente`, ainda sem Trechos (seção "Coletor de fontes e registro de lacunas"), e as duas fontes sem original (ACSM 2015, ACC 2026), que continuam `kind: original_only`.

- **Área:** `area: saude_fisica` no manifesto. Os Trechos vão para `corpus/saudefisica/rag/` (a pasta `rag/` da área de cada fonte); o registro de geração continua único, em `corpus/nutricao/rag/geracao.json`.
- **ACSM 2026 (`kind: jats`):** o PDF e a página do PubMed Central respondem com desafio reCAPTCHA e o PDF do Europe PMC com 403; o texto integral de acesso aberto (CC BY-NC-ND 4.0) veio em JATS XML pela API REST oficial do Europe PMC e é convertido pelo `convert_jats.py` (uma seção por `<sec>`, tabelas em linhas, figuras pela legenda; Trechos por seção, como o HTML). Conferido e aprovado pelo mantenedor junto com as outras.
- **Fontes HTML (`kind: html`):** `skip_pages` do `rag.yaml` vale como número de **seção** nessas fontes e muda se a página ganhar um título de nível 2; prefira `drop_paragraphs`.
- **Fontes HTML (`kind: html`):** convertidas pelo `convert_html.py` (com `content_selector` no manifesto) e cortadas por **seção** (título de nível 2), sem página: `pagina_pdf` nulo e id `<fonte>-s###-NN`. O `verify_corpus.py` confere original, Markdown e script, e aceita o BOM UTF-8 dos originais.
- **Idioma:** 16 das 18 fontes estão em inglês; o agente responde em português e cita o trecho no idioma original.
- **Tamanho:** cerca de 4.570 Trechos (90 do ACSM 2026); o relatório do HHS sozinho tem cerca de 2.300. O retriever limita 2 Trechos por documento por resposta.

### Artigos de treino de força, hipertrofia e recuperação (issue #115, 26/11/2026)

Onze artigos recebidos da equipe em PDF, numerados de 22 a 32 em `saudefisica/originais/`: Currier et al. 2023, Position Stand da IUSCA 2021, Kassiano et al. 2022, Moesgaard et al. 2022, Refalo et al. 2023, Bernárdez-Vázquez et al. 2022, Robinson et al. 2024, Schoenfeld e Grgic 2020, Schumann et al. 2022, Singer et al. 2024 e o consenso de sono de Walsh et al. 2021. Foram **aprovados pelo mantenedor (feliperodri0) em 26/11/2026** e entram no RAG de Saúde Física (849 Trechos, depois da limpeza de referências abaixo).

- **Licenças**, lidas no próprio PDF e registradas com a página em `license_evidence`: CC BY em cinco (IUSCA, Refalo, Bernárdez-Vázquez, Schumann, Singer), CC BY-NC 4.0 em duas (Currier, Schoenfeld e Grgic) e restritas em quatro (Moesgaard e Robinson, licença exclusiva da Springer Nature; Kassiano, copyright da NSCA; Walsh, BMJ sem licença aberta). As restritas entram pelo aceite de risco de 06/11 e pela decisão de 12/11, com `intended_use_license_review: risco_aceito_uso_academico_sem_fins_lucrativos`.
- **Kassiano et al.:** o DOI não aparece no PDF; foi conferido no Crossref (10.1519/JSC.0000000000004258) e registrado no `source`.
- **Referências e metadados editoriais** (revisão do PR #116): o título "References" para a seção, mas o título seguinte a reabria, e bibliografia, financiamento, conflitos, ORCID e afiliações viravam Trechos. O `rag.yaml` tira as páginas que são só referências (`skip_pages`) e, na página do título, as entradas de referência e os parágrafos editoriais (`drop_paragraphs`, lista comum às onze fontes). Os Trechos caíram de 933 para 849; os que ainda têm muitas citações são texto com citação no corpo ou tabela de estudos incluídos. O cabeçalho corrido do BMJ continua grudado a um parágrafo do Walsh (p. 3), junto com conteúdo, e não foi retirado.
- **Conversão:** todas têm texto nativo, sem OCR. A cobertura lexical ficou abaixo de 98% em páginas de tabela (Currier p. 2, 6, 8 e 9; Kassiano p. 4 e 5; Bernárdez-Vázquez p. 3; Robinson p. 9 e 10; Walsh p. 9) e de forma leve em todas as páginas do IUSCA e do Walsh (91% a 97%), pelo cabeçalho repetido e por palavras hifenizadas. Essas páginas são as primeiras a conferir na revisão por amostra.
- **Referências nos Trechos:** as listas de referências desses artigos ainda viram Trechos (por exemplo, Walsh p. 11 a 13 e Bernárdez-Vázquez p. 11 e 12), porque o `rag.yaml` não tem `skip_pages` nem `drop_paragraphs` para eles. Pela convenção do `rag.yaml`, referências, capas e afiliações ficam fora dos Trechos; o ajuste está pendente (revisão do PR #116).

### Prioridades originais (19/11/2026)

| Prioridade | Estado | Observação de obtenção |
|---|---|---|
| Guia brasileiro (2021) | Original obtido + Markdown candidato | PDF oficial do Ministério da Saúde; 52 páginas. |
| WHO Guidelines (2020) | Original obtido + Markdown candidato | PDF oficial em inglês; 104 páginas. |
| Physical Activity — WHO | Original HTML + Markdown candidato | Página oficial consultada em 19/11/2026; pode mudar no endereço de origem. |
| ACSM Resistance Training Position Stand (2026, PMID 41843416) | Original JATS XML + Markdown + Trechos (aprovado, 24/11/2026) | PDF e página do PMC com desafio anti-bot; texto integral obtido pela API do Europe PMC (`kind: jats`). Substitui o item ACSM de 2009. Licença CC BY-NC-ND 4.0. |
| ACSM Preparticipation Screening (2015) | Pendente | PubMed fornece referência e resumo; texto integral não obtido em acesso aberto. |
| ACC Exercise Prescriptions (2026) | Pendente | Página integral do editor retornou HTTP 403. |
| IOC Load and Injury (2016, parte 1) | Original obtido + Markdown candidato | PDF em cópia do Oslo Sports Trauma Research Center; 13 páginas. |
| IOC Load and Illness (2016, parte 2) | Original obtido + Markdown candidato | PDF no repositório da University of Pretoria; 11 páginas, com uma tabela que requer conferência visual na página 2. |
| JOSPT Low Back Pain CPG (2021) | Original HTML + Markdown candidato | HTML integral do manuscrito público no PubMed Central; o PDF acionou desafio anti-bot. Contém 32 tabelas e imagens, que exigem conferência no HTML. |
| WHO Package of Interventions, Module 2 (2023) | Original obtido + Markdown candidato | PDF oficial da OMS; 108 páginas. |
| JOSPT Rotator Cuff Tendinopathy (2025) | Original obtido + Markdown candidato | PDF hospedado pela IFSPT; 40 páginas. O PDF contém aviso de uso pessoal e reserva de outros usos mediante permissão. |

Licenças e termos permanecem registrados no manifesto para rastreabilidade. Pelo aceite de risco de 06/11/2026 e pela decisão de publicação de 12/11/2026, licença ausente, restritiva ou em conflito **não bloqueia a aquisição, conversão, aprovação ou manutenção pública dos arquivos neste projeto acadêmico sem fins lucrativos**. Esse aceite não declara que o titular concedeu autorização nem se estende a uso comercial, vitrine paga ou distribuição fora do projeto; se um titular solicitar remoção, o arquivo e seus derivados saem do repositório. A cópia JOSPT do manguito traz aviso de uso pessoal, a licença do ACSM 2026 é CC BY-NC-ND e três fontes estão com `license: pendente` (`who-physical-activity-factsheet-2024`, `ioc-load-sport-injury-2016` e `jospt-low-back-pain-cpg-revision-2021`); esses termos ficam documentados e, por decisão da equipe reafirmada em 24/11/2026 (revisão do PR #100), não funcionam como impedimento no escopo aceito. Os arquivos de repositórios institucionais são distinguidos dos endpoints do editor. O manuscrito HTML de dor lombar é diferente da versão final diagramada.

O diretório `markdown/` contém **candidatos à revisão**, conforme esta etapa autorizada. Não interpretar sua presença ali como revisão concluída. As orientações anteriores em `docs/contexto-projeto.md` registram a situação antes da obtenção dos documentos; seus arquivos locais foram preservados.

## Dependências e execução

Ambiente utilizado: Python **3.11**, PyMuPDF/PyMuPDF4LLM **2.1**, PyYAML **6.0.3**, Pillow **13.0.0**, BeautifulSoup **4.14.3**, Markdownify **1.2.0** e dependências fixadas em `scripts/requirements.txt`. PyMuPDF inclui renderização, análise local de layout e suporte a OCR via MuPDF/Tesseract. A conversão HTML extrai os elementos indicados por `content_selector` no manifesto e preserva tabelas em Markdown quando possível; figuras não são copiadas. Não são necessários Poppler, serviço de OCR remoto, chave de API ou LLM generativo. `curl` é usado apenas quando há download solicitado. Para OCR é necessário o modelo português `por.traineddata`, baixado do repositório oficial `tesseract-ocr/tessdata_fast` e validado por SHA-256.

Na raiz do repositório:

```bash
python3 -m venv corpus/.venv
corpus/.venv/bin/python -m pip install -r corpus/scripts/requirements.txt

# Primeira execução: baixa apenas PDFs/modelo OCR ausentes.
corpus/.venv/bin/python corpus/scripts/convert_pdfs.py --download --download-ocr

# Os derivados já estão entregues neste checkout. Para regenerá-los:
corpus/.venv/bin/python corpus/scripts/convert_pdfs.py --download-ocr --overwrite

# Candidatos em PDF que ainda forem kind: original_only: só Markdown e relatório, sem Trechos.
# Rode depois de qualquer mudança no convert_pdfs.py (issue #87); --source <id> também aceita um candidato.
corpus/.venv/bin/python corpus/scripts/convert_pdfs.py --candidatos --overwrite

# Fontes HTML (kind: html) e JATS XML (kind: jats), uma de cada vez (exige approval_status pendente):
corpus/.venv/bin/python corpus/scripts/convert_html.py --source <id> --overwrite
corpus/.venv/bin/python corpus/scripts/convert_jats.py --source <id> --overwrite

# Verificação dos artefatos locais:
corpus/.venv/bin/python corpus/scripts/verify_corpus.py

# Converte um original HTML sem substituir o arquivo de origem:
corpus/.venv/bin/python corpus/scripts/convert_html.py \
  --source who-physical-activity-factsheet-2024
```

Após obter o modelo OCR em `corpus/.cache/tessdata/`, a conversão pode rodar offline, sem as opções `--download` e `--download-ocr`. Para usar outro diretório, informar `--tessdata /caminho/tessdata`. O modelo esperado tem SHA-256 `c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb`; se o endereço remoto mudar de conteúdo, o processo falha em vez de usar silenciosamente outro modelo. O ambiente e o cache estão ignorados pelo Git.

Para converter somente uma fonte:

```bash
corpus/.venv/bin/python corpus/scripts/convert_pdfs.py \
  --source protocolos-guia-alimentar-fasciculo1-2021 --overwrite
```

Sem `--overwrite`, saídas existentes são recusadas. Com essa opção, apenas Markdown e relatório da fonte selecionada são regenerados; **não a utilize sobre revisão manual ainda não preservada**. Originais existentes nunca são substituídos; divergência de hash exige investigar a edição e atualizar conscientemente o catálogo. O script não modifica o manifesto nem aprova fontes. Novos ajustes devem ficar em `scripts/config/` ou `scripts/ajustes/`, para sobreviver à regeneração.

Imagens de conferência são renderizadas apenas em diretório temporário fora do repositório. O conversor não exporta imagens; os links `#page=N` permitem consultar figuras e diagramas no PDF original.

## Método e rastreabilidade

1. Verificar assinatura PDF, integridade por SHA-256, quantidade de páginas e correspondência dos ajustes com o original.
2. Extrair todas as páginas com PyMuPDF Layout, mantendo cabeçalhos, rodapés e texto em figuras; sem exportar PNGs. Gerar títulos, parágrafos, listas e tabelas; sem resumir ou produzir orientações novas.
3. Sinalizar páginas com menos de 150 caracteres nativos. A inspeção visual distingue páginas de fotografia/transição de texto que precisa de OCR. As decisões dos PDFs cadastrados estão nas configurações. Em novos documentos, páginas esparsas sem decisão explícita passam por OCR integral e recebem aviso de revisão.
4. Aplicar OCR em regiões delimitadas quando há texto visual ausente da camada nativa. Resultados auxiliares imprecisos ficam no relatório, sem se misturar às orientações. O selo da capa do Guia foi transcrito literalmente após falha do OCR, com registro explícito.
5. Aplicar correções pontuais vinculadas ao hash do PDF. Substituições estritas falham se o trecho esperado mudar. As páginas recompostas ficam em `scripts/ajustes/`, e o link da página leva ao PDF original para conferência. Ajustes de estrutura não implicam revisão humana concluída.
6. Acrescentar `<!-- PDF_PAGE: N -->`, âncora `pagina-pdf-NNN` e link ao original em cada página. Notas editoriais são identificadas como notas de conversão.
7. Produzir relatório com OCR bruto, avisos, diferenças lexicais, ajustes, hashes de scripts/configurações/arquivos e versões das ferramentas. Só gravar os derivados após concluir todas as páginas da fonte.

A comparação lexical conta palavras da camada nativa que não aparecem no texto extraído e sinaliza cobertura inferior a 98%. **Esse limiar é apenas diagnóstico**, não critério de aprovação. Duplicações ocultas no PDF, palavras partidas, mudanças de caixa e rótulos compartilhados em tabelas produzem falsos alertas; cobertura alta também não prova ordem, relações ou fidelidade semântica. Toda diferença fica registrada no JSON, inclusive abaixo do limiar.

## Conferência amostral e limitações

Amostra técnica comparada com páginas renderizadas; não é revisão humana integral. As páginas abaixo são físicas, sem descontar capas.

| Documento / páginas | Verificação e resultado |
|---|---|
| Guia, 1 e 3 | Capa, edição e licença identificadas. Selo sem texto nativo teve OCR sem resultado útil; texto literal incluído por transcrição pontual e imagem disponível no PDF original. |
| Guia, 51 | Dois blocos de orientação e parágrafos confrontados com a imagem; conteúdo textual preservado na amostra. |
| Guia, 52 | A extração inicial misturava rótulos do diagrama. Recompostos os três grupos de alimentos em tabelas, com link à página original para conferir as correspondências. |
| Guia, 148 | Conferidas as três colunas e as sete linhas da tabela de participantes/contribuições. Totais **436** usuários e **3125** contribuições preservados; capitalização automática de versaletes difere da aparência do original. |
| Fascículo, 3 e 7 | Licença e Quadro 1 conferidos. Preservadas três colunas e quatro grupos de alimentos; corrigidos espaços indevidos entre palavras. |
| Fascículo, 16–18 | Título, sequência de cinco instruções, opções do formulário e ramos SIM/NÃO do fluxograma conferidos. O extrator inicial duplicava números e perdia opções; transcrições pontuais corrigem esses casos. As setas e a geometria original permanecem no PDF original. |
| Fascículo, 19 e 22 | Conferidos títulos e as orientações da amostra; a faixa **6 a 12 horas** da página 19 foi preservada. Corrigidas ordem dos títulos e marcas de tachado produzidas por barras decorativas. |
| SVB, 1, 3 e 66 | Conferidas capa, autoria, permissão de reprodução e contracapa. O título decorativo duplicado na camada nativa aparece uma vez no Markdown; mantido o alerta lexical no relatório. |
| SVB, 23 | Os oito pares da Tabela 9 foram preservados como blocos sequenciais; bordas e cores ficam no PDF. |
| SVB, 47 | Conferidos parágrafos, três colunas e cinco linhas de medidas caseiras, inclusive 125,0 g, 202,5 g, 1½ e 3½. |
| SVB, 57 | Conferidas referências 1–20; corrigido espaço introduzido em URL quebrado entre linhas. Links históricos não tiveram disponibilidade validada. |

### Revisão técnica do issue #8

O relatório [`relatorios/revisao-issue-8.md`](nutricao/relatorios/revisao-issue-8.md) registra a revisão técnica das páginas físicas 5–7 de Martins et al. (2013) e 4, 7 e 8 de Souza e Backes (2020), além das evidências de licença, limitações de extração, recomendações e decisões em aberto. A conferência visual humana e a aprovação dessas duas fontes foram registradas para o escopo acadêmico interno, sem vantagem comercial. Isso não resolve a compatibilidade jurídica ou comercial de produto ou vitrine paga futura.

Os alertas mais relevantes são a degradação estrutural das tabelas de Martins nas páginas 5–7, a cobertura lexical de 93,2% na página 7 de Souza e Backes e a cobertura de 77,7% na página 8. Esses artefatos não devem ser usados para cálculo, dados estruturados, RAG ou citação precisa sem conferência no PDF original.

O relatório também contém o registro da conferência humana página a página e o checklist de rastreabilidade para licença e uso pretendido. A licença CC BY-NC 3.0 catalogada para Martins continua bloqueada para vitrine paga/uso comercial até análise jurídica ou autorização escrita; a CC BY 4.0 de Souza e Backes permite uso comercial em princípio, mas qualquer exploração futura exige nova análise dos elementos de terceiros. Esses limites não constituem aprovação jurídica.

O escopo atual está delimitado a trabalho acadêmico interno, sem vantagem comercial. Para Martins e demais fontes com restrição NC, o uso acadêmico é compatível apenas em princípio e sob os termos da licença; o bloqueio para produto ou vitrine paga futura permanece. A CC-BY-NC-SA-4.0 exige atribuição, não comercialidade e compartilhamento pela mesma licença em adaptações. A permissão própria da SVB deve ser respeitada literalmente (reprodução com citação, sem venda ou fim comercial) e não deve ser tratada como Creative Commons.

Limitações registradas para revisão:

- **SVB: páginas 1, 3, 23, 47, 57 e 66** têm notas de conferência/limitações no relatório. As demais páginas não receberam revisão visual integral. Tabelas foram detectadas em 33 páginas; isso não comprova fidelidade de todas as células. A fonte permanece pendente de revisão, aprovação científica e análise do uso da licença.
- **Guia: páginas 1, 3, 4, 52, 148 e 158.** Selo/contracapa, ordem dos créditos em colunas, continuidade do sumário, diagrama e capitalização da tabela. O OCR dos logotipos da página 158 não é fiel; consultar imagem/PDF.
- **Fascículo: páginas 3, 4, 7, 8, 16–24 e 28.** Créditos, sumário, tabelas, títulos, fluxograma e elementos gráficos. A miniatura da capa na página 8 e logotipos da página 28 não tiveram transcrição OCR confiável. Na página 24, palavras partidas da camada nativa produzem alertas que precisam ser conferidos no original.
- Fotografias, marcas, códigos de barras e a disposição das figuras continuam preservados nos PDFs originais, sem exportação para PNG ou descrição semântica gerada. Selos curvos e letras muito pequenas não têm transcrição automática integral. A estrutura hierárquica de títulos e a ordem em páginas complexas são inferidas e exigem revisão.
- Os créditos públicos das publicações foram mantidos. A separação de dados pessoais se refere aos usuários do CULTIVA, não à supressão de atribuição bibliográfica.
- O Fascículo é destinado à orientação por profissionais. Preservar seu conteúdo documental não autoriza o aplicativo a executar prescrições ou protocolos individualizados.

Os relatórios mantêm esses resultados desfavoráveis e os alertas de cobertura. A conclusão da conversão não demonstra adequação do corpus para uso pelo produto.

## Preparação para o RAG

Os `.md` convertidos preservam a conversão fiel e não são indexados diretamente. O `scripts/prepare_rag.py` gera, para cada fonte, um arquivo `nutricao/rag/<nome>.jsonl` com um Trecho por linha:

```bash
corpus/.venv/bin/python corpus/scripts/prepare_rag.py                       # todas as fontes
corpus/.venv/bin/python corpus/scripts/prepare_rag.py --source <id-da-fonte> # uma fonte
```

Campos: `id`, `fonte_id`, `titulo_fonte`, `instituicoes`, `ano`, `tipo_fonte`, `fonte_url`, `doi`, `pagina_pdf`, `secao`, `texto`, `licenca`, `approval_status`, `area` e `populacao`. O `populacao` (issue #202) vem de `scripts/config/populacao.yaml`, juntado à seção da fonte no `rag.yaml`: mudar um rótulo exige regenerar os Trechos da fonte, como qualquer mudança no `rag.yaml`. Sem regra, o Trecho é `["geral"]`. O formato é o do [`schemas/trecho.schema.json`](schemas/trecho.schema.json) e do [ADR 0002](../docs/adrs/0002-contrato-corpus-retriever.md), validado no CI por `tests/test_contrato.py`. O `tipo_fonte` vem do `source_type` do manifesto (`diretriz`, `norma`, `metanalise`, `revisao` ou `estudo`), obrigatório em toda fonte. Fontes sem PDF (`kind: resumo_pubmed`) geram Trechos sem página, num único JSONL indicado em `rag_path`. Nenhuma fonte usa esse tipo hoje: os resumos do PubMed ficaram fora da entrega de 09/11/2026 (issue #28). O `pagina_pdf` é a posição física no PDF, a mesma dos marcadores e dos links do Markdown, para a citação apontar a página.

O que o script faz:

- Remove front matter, marcadores de página, links, notas de conversão, HTML (`<sup>`, `<br>`), formatação Markdown, numeração solta e cabeçalhos/rodapés repetidos (parágrafo curto presente em 4 ou mais páginas; linhas de tabela não entram nessa regra, para preservar cabeçalhos de coluna).
- Descarta seções de Referências/Bibliografia, Sumário/Índice, Colaboradores e Abstract, inclusive com numeração no título (ex.: "9. BIBLIOGRAFIA"). Metadados editoriais por fonte (autores, afiliações, resumo em inglês) são descartados por `scripts/config/rag.yaml`.
- Repara ligaturas quebradas pela extração ("signifi cativo" vira "significativo").
- Divide em Trechos de cerca de 1000 caracteres (máximo de 1400 nos parágrafos longos), **sem atravessar página nem seção**. Tabelas ficam com uma linha por linha.
- Confere o SHA-256 do `.md` contra o relatório e gera saída determinística: rodar de novo produz arquivos idênticos.
- Registra em `nutricao/rag/geracao.json`, por fonte, o SHA-256 do JSONL e de tudo de que ele depende: o `.md` (ou o JSON de origem, nos resumos do PubMed), o próprio `prepare_rag.py` e a seção da fonte no `rag.yaml`. Sem `--source`, o registro é refeito do zero; com `--source`, só a entrada da fonte muda.

O `verify_corpus.py` chama o `scripts/verify_trechos.py`, que falha, dizendo qual fonte regenerar, quando:

- uma fonte do manifesto não tem JSONL, ou um JSONL não corresponde a nenhuma fonte;
- o JSONL foi editado à mão, ou o `.md`, o `prepare_rag.py` ou a seção da fonte no `rag.yaml` mudaram depois da geração;
- algum campo copiado do manifesto (`approval_status`, `licenca`, título, instituições, ano, tipo, URL, DOI) diverge do manifesto atual;
- um Trecho aponta `pagina_pdf` fora do intervalo de páginas do PDF, ou o `id` não corresponde à fonte e à página.

Consequência prática: ao mudar o `approval_status` de uma fonte, ou qualquer campo dela no manifesto, rode `prepare_rag.py --source <id>` no mesmo PR. A mesma regra vale para mudanças no `prepare_rag.py` (regenerar todas) ou no `rag.yaml`.

Limitações:

- Um parágrafo que continua na página seguinte é cortado na quebra de página. Cada metade vira Trecho de sua página.
- A seção (`secao`) vem dos títulos que o extrator identificou. Em páginas de duas colunas ou com caixas ela pode estar imprecisa.
- Os superscritos (`<sup>`) são removidos, o que também apaga expoentes legítimos como m².
- Os Trechos copiam o `approval_status` do manifesto. Quem indexa deve respeitar os status por fonte e não deve apresentar fontes pendentes como aprovadas.
- Não há embeddings nem índice: este passo só prepara o texto.

## Busca e seleção de novas fontes

O protocolo para localizar candidatos, registrar buscas e selecionar fontes está em [`protocolo-busca-selecao.md`](protocolo-busca-selecao.md). O modelo de registro e a busca piloto PubMed ficam em [`nutricao/relatorios/buscas/`](nutricao/relatorios/buscas/). O protocolo complementa a checklist abaixo: resultado de busca e triagem não equivalem a revisão, aprovação ou inclusão no manifesto.

## Coletor de fontes e registro de lacunas (issue #106)

A decisão da issue #106 é **não** usar busca na web em tempo real nas respostas (contraria o RN04 e o RN17 e mandaria a pergunta a um serviço externo, ADR 0003) e, em vez disso, ampliar o corpus com curadoria. O fluxo tem três partes:

1. **Registro de lacunas** (`src/chat/lacunas.py`). Cada resposta de Agente de área que termina em "não sei" (fora do domínio, lacuna de relevância ou `llm_sem_base`) vira uma linha no SQLite do Histórico, com a pergunta mascarada, a área, o tipo e a data. A curadoria exporta com `uv run python -m src.chat.lacunas exportar` e descreve a lacuna **com as próprias palavras** no registro de busca: perguntas de Usuários não vão para issues, PRs nem para o corpus (RNF05).
2. **Coletor** (`scripts/coletar_fonte.py`), restrito aos domínios de [`fontes_confiaveis.yaml`](fontes_confiaveis.yaml): OMS (inclusive o IRIS), Ministério da Saúde (`saude.gov.br` e `www.gov.br/saude/`), NICE, NHS (só `www.nhs.uk`), ACSM, PubMed, PubMed Central, Europe PMC e CDC. Só HTTPS, e cada redirecionamento é conferido: um link que leva para fora da lista (por exemplo, um DOI que cai no site de uma editora) é recusado. Mudar a lista é decisão da equipe, registrada no PR; o SciELO, citado no RN16, ainda está fora (pendência do protocolo da issue #47).
   - `buscar --base europepmc|pubmed --consulta "..." --area ... [--lacuna "..."]` grava um registro de busca em `<área>/relatorios/buscas/` (string exata, data, total e registros, com acesso aberto e licença informados pela base). Não baixa nada; a triagem segue o [modelo de registro](nutricao/relatorios/buscas/modelo-registro.md).
   - `coletar` baixa o original por `--url` (com `--formato pdf|html|jats`), `--pmcid` (texto integral em JATS XML pela API REST do Europe PMC, como no ACSM 2026) ou `--iris-handle` (PDF pela API do IRIS da OMS, conferido também pelo MD5 do repositório). Recusa página HTML no lugar do PDF esperado, PDF que não abre e qualquer fonte que já esteja no manifesto (mesmo id, caminho ou SHA-256).
   - `catalogar --arquivo <original já na pasta> --url|--iris-handle ...` baixa de novo da fonte oficial e só registra se o SHA-256 coincidir; o arquivo local nunca é sobrescrito.
   - Em ambos, o original fica em `<área>/originais/` (em Saúde Física, com o próximo número livre), o registro da coleta (URLs de cada salto, cabeçalhos, data e hora, SHA-256 e a versão da lista de domínios) em `<área>/relatorios/coletas/<id>.json`, e a entrada no manifesto como `kind: original_only`, `approval_status: pendente`, com `retrieved_on`, `license` (a conferida no documento com `--licenca` e `--evidencia-licenca`, senão a informada pela API, senão `pendente`), `acquisition_note` e `acquisition_log`. O coletor só **acrescenta** entradas ao manifesto, nunca altera as existentes. Com `--declarar-derivados` (PDF), declara também o Markdown e o relatório candidatos, gerados depois com `convert_pdfs.py --source <id> --overwrite`.
   - O ambiente do corpus precisa do `certifi` (`requirements.txt`): o Python do python.org no macOS vem sem certificados raiz. A verificação do HTTPS nunca é desligada.
3. **Aprovação humana**, pelo protocolo da seção "Aprovação das fontes" (checklist, conflito de interesse, amostra de páginas). Só então a fonte muda de `kind` e o `prepare_rag.py` gera os Trechos. O coletor nunca grava Trechos nem índice.

**Fontes 20 e 21 (01/12/2026).** O anexo de tabelas de evidência do Módulo 2 da OMS (`who-rehabilitation-musculoskeletal-annex-2023`, 110 páginas, CC BY-NC-SA 3.0 IGO na página 2, handle IRIS 10665/370393) e o guia do Ministério da Saúde para gestores e profissionais (`ms-guia-atividade-fisica-gestores-profissionais-2021`, 20 páginas, CC BY-NC-SA 4.0 na página 4) já estavam em `saudefisica/originais/` desde o commit de organização do corpus de Saúde Física. Foram catalogados com `catalogar`: o download oficial teve o mesmo SHA-256 dos arquivos da pasta. Os Markdown e relatórios antigos, gerados fora do pipeline, foram **regenerados** como candidatos pelo `convert_pdfs.py`. Seguem `pendente`, sem Trechos, até a revisão.

## Como incluir outro documento

Para documentos dos domínios da lista, o coletor (seção anterior) faz os passos 1 a 3 e registra a coleta. O caminho manual abaixo continua valendo para os demais.

1. Obter o PDF de origem verificável; manter seus bytes em `nutricao/originais/`, com nome que identifique a edição. Conferir a licença no próprio documento e registrar a página da evidência; usar `pendente` quando desconhecida.
2. Adicionar uma entrada em `manifest.yaml`, reaproveitando os campos existentes. Informar `id`, `title`, `institutions`, `year`, `edition`, `version`, `source_type`, `source`, `license`, `original_path`, `markdown_path` e `report_path`; registrar `sha256` e `pdf_pages` após inspeção. Usar `approval_status: pendente`. Não copiar a licença das fontes atuais por suposição.
3. Se o arquivo estiver ausente e houver autorização de obtenção, preencher `download_url` para usar `--download`. A assinatura PDF impede aceitar uma página HTML de login como documento.
4. Executar a conversão com `--source ID`. Inspecionar os alertas de pouco texto e os layouts mistos: a presença de texto nativo não exclui texto dentro de imagens. Adicionar, quando necessário, `conversion_config` seguindo os exemplos e vinculando o arquivo ao SHA-256 do PDF.
5. Conferir páginas com OCR, tabelas, unidades, referências e colunas. Registrar perdas por página; manter ajustes literais reproduzíveis e pendências explícitas. Aprovação científica e análise de uso/licença são decisões separadas da extração.
