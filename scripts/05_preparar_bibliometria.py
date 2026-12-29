# -*- coding: utf-8 -*-
"""Prepara a seção "Análise bibliométrica do corpus bilíngue" (revisao/bibliometria.qmd).

Material de autoria de Ernandes Sobreira Oliveira Junior (agosto de 2026), copiado da pasta
"Dados - análises - Ernandes" do Drive da coordenação para
06_Pesquisa/05_Site_Observatorio/_insumos_bibliometria_ernandes/ (insumos deste script).

O que faz:
  1. copia as seis figuras do documento técnico para revisao/bibliometria_figuras/;
  2. grava em arquivos/revisao/bibliometria/ os arquivos pequenos (corpus reclassificado, auditoria
     por busca, base por conjunto) e um ZIP com as bases do corpus bilíngue, o script e um LEIA-ME;
  3. grava a autoria e o título nos metadados dos dois PDFs de arquivos/relatorios/.

Regras de conteúdo do site aplicadas: não entram os arquivos com resumos (RIS e BibTeX) e os
endereços de e-mail que aparecem em campos de autoria do OpenAlex são suprimidos.

Os PDFs são exportados pelo Word a partir dos .docx originais (não há LaTeX nem LibreOffice na
máquina). Nomes esperados em arquivos/relatorios/:
  Bibliometria_Comparacao_Areas_Chave_20260818.pdf   <- DSIP-MT-UNI_comparacao_entre_areas.docx
  Bibliometria_Metodo_Extracao_Dados_20260818.pdf    <- DSIPMT_Metodo_Extracao_de_Dados.docx

Uso (na raiz do repositório):  python scripts/05_preparar_bibliometria.py
"""
import io
import os
import re
import shutil
import sys
import zipfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pasta_projeto import pasta_projeto  # noqa: E402

DRIVE = pasta_projeto()
SRC = os.path.join(DRIVE, "06_Pesquisa", "05_Site_Observatorio", "_insumos_bibliometria_ernandes")
FIG = os.path.join(RAIZ, "revisao", "bibliometria_figuras")
ARQ = os.path.join(RAIZ, "arquivos", "revisao", "bibliometria")
REL = os.path.join(RAIZ, "arquivos", "relatorios")
AUTOR = "Ernandes Sobreira Oliveira Junior"

FIGURAS = [  # (arquivo de origem, nome publicado) na ordem das figuras 1 a 6 do documento
    ("U1_espurios.png", "fig1_correspondencias_espurias.png"),
    ("U2_classificacao.png", "fig2_areas_antes_depois.png"),
    ("U3_sobreposicao.png", "fig3_sobreposicao_areas.png"),
    ("U6_intersecoes.png", "fig4_base_por_intersecao.png"),
    ("U4_temporal.png", "fig5_dinamica_temporal.png"),
    ("U5_idioma.png", "fig6_idioma_citacoes.png"),
]
DIRETOS = ["DSIP-MT-UNI_corpus_reclassificado.csv", "DSIP-MT-UNI_auditoria_por_busca.csv",
           "DSIP-MT-UNI_base_por_conjunto.csv"]
NO_ZIP = ["DSIP-MT-UNI_01_corpus.csv", "DSIP-MT-UNI_02_autores_long.csv",
          "DSIP-MT-UNI_03_instituicoes_long.csv", "DSIP-MT-UNI_04_termos_long.csv",
          "DSIP-MT-UNI_05_citacoes_edgelist.csv", "DSIP-MT-UNI_06_pdfs_acesso_aberto.csv",
          "DSIP-MT-UNI_corpus_reclassificado.csv", "DSIP-MT-UNI_auditoria_por_busca.csv",
          "DSIP-MT-UNI_base_por_conjunto.csv", "DSIP-MT-UNI_script_completo.py"]
ZIP_NOME = "DSIP-MT-UNI_corpus_bibliometrico_bilingue.zip"
EMAIL = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

LEIA_ME = """CORPUS BIBLIOMÉTRICO BILÍNGUE SOBRE O PANTANAL (DSIP-MT-UNI) — 8.690 trabalhos
Projeto DSIP-MT (Convênio 984799/2025 SUDECO–UNEMAT)

Autoria: Ernandes Sobreira Oliveira Junior. Coleta e análises de agosto de 2026.
Fonte dos dados: OpenAlex (https://openalex.org), base aberta sob licença CC0.

Este corpus NÃO é o corpus da revisão sistemática do projeto. Ele reúne os trabalhos do OpenAlex
que mencionam "Pantanal" no título ou no resumo e satisfazem ao menos uma das trinta expressões do
Protocolo 1, em português ou em inglês, sem recorte temporal e sem triagem manual de relevância.
A revisão sistemática usou buscas próprias no Portal de Periódicos da CAPES, na SciELO e na Scopus
(2011–2026), com triagem e leitura dos estudos. Os números dos dois conjuntos não são comparáveis.

Arquivos (CSV com separador ponto e vírgula, UTF-8 com BOM):
  DSIP-MT-UNI_01_corpus.csv                 um trabalho por linha (8.690)
  DSIP-MT-UNI_02_autores_long.csv           autoria em formato longo, com ordem de assinatura
  DSIP-MT-UNI_03_instituicoes_long.csv      instituições e países em formato longo
  DSIP-MT-UNI_04_termos_long.csv            termos atribuídos pelo classificador do OpenAlex
  DSIP-MT-UNI_05_citacoes_edgelist.csv      arestas de citação (citante; citado)
  DSIP-MT-UNI_06_pdfs_acesso_aberto.csv     endereços dos textos em acesso aberto
  DSIP-MT-UNI_corpus_reclassificado.csv     corpus com as áreas-chave corrigidas pela auditoria
  DSIP-MT-UNI_auditoria_por_busca.csv       correspondências válidas e espúrias por expressão e idioma
  DSIP-MT-UNI_base_por_conjunto.csv         base empírica por área-chave e por interseção
  DSIP-MT-UNI_script_completo.py            script das análises e das figuras (Python)

Não constam deste pacote os arquivos RIS e BibTeX, que trazem os resumos dos trabalhos; o script os
lê e, sem eles, as etapas que dependem do resumo não são executadas. Endereços de e-mail presentes
em campos de autoria do OpenAlex foram suprimidos.

Documentos: "Comparação entre as cinco áreas-chave em um corpus bibliométrico bilíngue sobre o
Pantanal" e "Procedimentos de extração de dados bibliográficos", na Biblioteca do site
(https://daniellindomar.github.io/dsip-mt/biblioteca/).

Como citar: OLIVEIRA JUNIOR, E. S. Corpus bibliométrico bilíngue sobre o Pantanal (DSIP-MT-UNI).
Projeto DSIP-MT, Convênio 984799/2025 SUDECO–UNEMAT, ago. 2026.
"""


def ler_sem_email(caminho):
    dados = open(caminho, "rb").read()
    limpo, n = EMAIL.subn(b"", dados)
    return limpo, n


def main():
    if not os.path.isdir(SRC):
        sys.exit("Insumos não encontrados: " + SRC)
    for d in (FIG, ARQ):
        os.makedirs(d, exist_ok=True)
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))

    for origem, destino in FIGURAS:
        shutil.copyfile(os.path.join(SRC, origem), os.path.join(FIG, destino))
    print("figuras:", len(FIGURAS))

    suprimidos = 0
    conteudo = {}
    for nome in NO_ZIP:
        conteudo[nome], n = ler_sem_email(os.path.join(SRC, nome))
        suprimidos += n
    for nome in DIRETOS:
        open(os.path.join(ARQ, nome), "wb").write(conteudo[nome])

    # ZIP determinístico (data fixa), para não mudar a cada execução
    destino_zip = os.path.join(ARQ, ZIP_NOME)
    with zipfile.ZipFile(destino_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        itens = [("LEIA-ME.txt", LEIA_ME.encode("utf-8-sig"))] + [(n, conteudo[n]) for n in NO_ZIP]
        for nome, dados in itens:
            info = zipfile.ZipInfo(nome, date_time=(2026, 8, 18, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, dados)
    print("e-mails suprimidos:", suprimidos)
    print("zip: %.1f MB" % (os.path.getsize(destino_zip) / 1024 ** 2))

    # metadados dos PDFs (autoria e título), sem tocar no conteúdo
    try:
        import pypdf
    except ImportError:
        print("pypdf ausente: metadados dos PDFs não gravados")
        return
    pdfs = {
        "Bibliometria_Comparacao_Areas_Chave_20260818.pdf":
            "Comparação entre as cinco áreas-chave em um corpus bibliométrico bilíngue sobre o Pantanal",
        "Bibliometria_Metodo_Extracao_Dados_20260818.pdf":
            "Procedimentos de extração de dados bibliográficos (Protocolo 1)",
    }
    for nome, titulo in pdfs.items():
        caminho = os.path.join(REL, nome)
        if not os.path.exists(caminho):
            print("FALTA exportar pelo Word:", nome)
            continue
        leitor = pypdf.PdfReader(caminho)
        if (leitor.metadata or {}).get("/Author") == AUTOR:
            continue
        escritor = pypdf.PdfWriter(clone_from=leitor)
        escritor.add_metadata({"/Author": AUTOR, "/Title": titulo,
                               "/Subject": "Projeto DSIP-MT — Convênio 984799/2025 SUDECO–UNEMAT"})
        buf = io.BytesIO()
        escritor.write(buf)
        open(caminho, "wb").write(buf.getvalue())
        print("metadados gravados:", nome)


if __name__ == "__main__":
    main()
