# =============================================================================
# 01_preparar_dados.R — Observatório DSIP-MT
# Lê as bases tratadas da Fase I no Google Drive (fonte oficial) e grava no
# repositório apenas o que é publicável e o que as páginas usam na renderização.
#
# Rodar a partir da raiz do repositório (PowerShell):
#   & "C:\Program Files\R\R-4.6.0\bin\Rscript.exe" scripts/01_preparar_dados.R
# (Não rodar pelo Bash do Git: o R falha com o caminho do Google Drive.)
#
# Teste com outra pasta de bases (mesma estrutura de 02_Bases_Tratadas):
#   $env:DSIP_TRAT = "C:/caminho/da/pasta"
# Nesse caso grava-se a marca dados_site/BASES_DE_TESTE, e as páginas só são
# renderizadas com a mesma variável definida (ver R/funcoes.R). A execução
# seguinte sem a variável volta à pasta oficial e retira a marca.
# =============================================================================

suppressPackageStartupMessages({
  library(dplyr); library(tidyr); library(stringr); library(purrr); library(sf); library(data.table)
})

# Pasta do projeto: variável DSIP_PROJETO ou _local/pasta_do_projeto.txt, que fica fora do repositório
DRIVE <- Sys.getenv("DSIP_PROJETO")
if (!nzchar(DRIVE) && file.exists("_local/pasta_do_projeto.txt")) {
  DRIVE <- trimws(readLines("_local/pasta_do_projeto.txt", n = 1, encoding = "UTF-8", warn = FALSE))
}
if (!nzchar(DRIVE) || !dir.exists(DRIVE)) {
  stop("Informe a pasta do projeto em DSIP_PROJETO ou em _local/pasta_do_projeto.txt.")
}
TRAT_OFICIAL <- file.path(DRIVE, "07_Entrega_Fase_I/02_Bases_Tratadas")
TRAT  <- Sys.getenv("DSIP_TRAT")
if (!nzchar(TRAT)) TRAT <- TRAT_OFICIAL
EM_TESTE <- normalizePath(TRAT, "/", mustWork = FALSE) != normalizePath(TRAT_OFICIAL, "/", mustWork = FALSE)
REL   <- file.path(DRIVE, "07_Entrega_Fase_I/03_Relatorios")
BRUT  <- file.path(DRIVE, "07_Entrega_Fase_I/01_Bases_Brutas")
ECON  <- file.path(DRIVE, "06_Pesquisa/02_Revisao_FOFA/04_Entrega_Area_Economica")
OST   <- file.path(DRIVE, "06_Pesquisa/01_Coleta_Dados/Sebrae_Observatorio")   # dados complementares (OST/Sebrae)
GEE   <- file.path(DRIVE, "06_Pesquisa/01_Coleta_Dados/Earth_Engine")          # dados complementares (MapBiomas via Earth Engine)
COMP  <- file.path(DRIVE, "06_Pesquisa/02_Analise/Dados/complementares")       # anos novos das séries e indicadores acrescentados depois da Fase I

stopifnot(dir.exists(TRAT))
dir.create("dados_site", showWarnings = FALSE)
for (d in c("arquivos/relatorios", "arquivos/dados", "arquivos/dados/dicionarios", "arquivos/geo"))
  dir.create(d, recursive = TRUE, showWarnings = FALSE)

msg <- function(...) cat(sprintf(...), "\n")
# readr não é usado: a política de Controle de Aplicativos do Windows bloqueia a DLL do tzdb.
ler <- function(f, ...) tibble::as_tibble(data.table::fread(f, encoding = "UTF-8", integer64 = "double", ...))
gravar <- function(x, f) data.table::fwrite(x, f, na = "")
MARCA_TESTE <- "dados_site/BASES_DE_TESTE"
if (EM_TESTE) writeLines("Arquivos gerados com a pasta de teste indicada em DSIP_TRAT. Não publicar.", MARCA_TESTE)
msg("Pasta das bases: %s", if (EM_TESTE) paste(TRAT, "(TESTE)") else "oficial")

# ---- 1. Municípios ----------------------------------------------------------
slugify <- function(x) {
  x <- iconv(x, to = "ASCII//TRANSLIT")
  x <- tolower(gsub("[^A-Za-z0-9]+", "-", x))
  gsub("(^-|-$)", "", x)
}
mun <- ler(file.path(TRAT, "painel_mestre/municipios_ref.csv")) |>
  mutate(id_municipio = as.integer(id_municipio), slug = slugify(municipio),
         pn13 = grupo == "pantanal_norte")
stopifnot(nrow(mun) == 141, sum(mun$pn13) == 13)
gravar(mun, "dados_site/municipios.csv")
msg("Municípios: %d (PN-13: %d)", nrow(mun), sum(mun$pn13))

# ---- 2. Indicadores em formato longo ----------------------------------------
ind <- ler("dados_site/indicadores.csv", na.strings = "")
tem <- ler("dados_site/temas.csv")   # tema e ordem de exibição de cada indicador
if (anyDuplicated(tem$id) || !setequal(tem$id, ind$id) || any(tem$dim != ind$dim[match(tem$id, ind$id)]))
  stop("dados_site/temas.csv não corresponde a indicadores.csv: ", paste(c(setdiff(ind$id, tem$id), setdiff(tem$id, ind$id)), collapse = ", "))

# ---- Regras de ano por indicador (tabela única) ---------------------------------
# ano_unico: fica apenas esse ano, porque a base repete o valor nos demais ou porque a série não se compara de um ano para outro.
# ano_min / ano_max: primeiro e último ano exibidos. Quando a coleta de um ano se completar,
#   basta aumentar ano_max nesta tabela; o ano de referência é recalculado adiante.
# zero: ausência de registro significa zero na fonte (o município não exportou). As linhas que faltam
#   entram com zero para os 141 municípios, em todos os anos da série.
# sem_evolucao: a página mantém o último valor de cada município, mas não traça a evolução nem as medianas de cada ano.
# motivo: texto público, exibido na página Dados.
# IDHM: 1970 e 1980 seguem a metodologia antiga. A edição de 1991 só é comparável quando a base a traz para os 141 municípios
#   (Atlas 2013); com cobertura menor, os valores de 1991 também são os da metodologia antiga.
idhm_91 <- ler(file.path(TRAT, "por_dimensao/D3_PSDM/d3_idhm.csv")) |> filter(ano == 1991, !is.na(idhm))
IDHM_MIN <- if (n_distinct(idhm_91$id_municipio) == nrow(mun)) 1991 else 2000
REGRAS <- tibble::tribble(
  ~id,                        ~ano_min, ~ano_max, ~ano_unico, ~zero, ~motivo,
  "saldo_anual",                    NA,     2025,         NA, FALSE, "Os registros de 2026 são parciais.",
  "valor_exp_fob_usd",              NA,     2025,         NA,  TRUE, "Os registros de 2026 são parciais.",
  "n_destinos_exp",                 NA,     2025,         NA,  TRUE, "Os registros de 2026 são parciais.",
  "credito_real_brl",               NA,     2024,         NA, FALSE, "Os registros de 2025 abrangem apenas os meses de janeiro a agosto.",
  "valor_bioeconomia_brl2024",    2013,       NA,         NA, FALSE, "A aquicultura passa a ser pesquisada pelo IBGE em 2013; a soma dos três componentes só é comparável a partir desse ano.",
  "valor_aquicultura_brl2024",    2013,       NA,         NA, FALSE, "A aquicultura passa a ser pesquisada pelo IBGE em 2013.",
  "aberturas_por_1000_hab",         NA,     2025,         NA, FALSE, "Os registros de 2026 são parciais.",
  "empresas_cadastur",              NA,     2025,         NA, FALSE, "Os registros de 2026 são parciais.",
  "empregos_turismo",               NA,     2017,         NA, FALSE, "A edição de 2019 não traz valores para Rondonópolis.",
  "visitas_nacionais_est",          NA,     2017,         NA, FALSE, "A edição de 2019 não traz valores para Rondonópolis.",
  "idhm",                     IDHM_MIN,       NA,         NA, FALSE, "As edições anteriores seguem outra metodologia do índice e não são comparáveis.",
  "taxa_urbanizacao",               NA,       NA,       2022, FALSE, "Valor do Censo 2022.",
  "cagr_pop_2010_2025",             NA,       NA,       2025, FALSE, "Taxa única, relativa ao período de 2010 a 2025.",
  "cobertura_aps",                2022,       NA,         NA, FALSE, "Até 2021, a capacidade informada não corresponde às equipes contadas em 17 municípios do estado.",
  "tempo_integral",                 NA,       NA,       2025, FALSE, "A série anual oscila por mudança de registro na rede estadual e não permite ler tendência.",
  "cobertura_5g",                   NA,       NA,       2025, FALSE, "Os dados de 2024 usam a população e os limites municipais anteriores ao Censo 2022 e não se comparam com os de 2025.",
  "cobertura_4g5g_pct",             NA,       NA,       2025, FALSE, "O valor de 2025 usa a população do Censo 2022, e os anteriores, a população anterior ao Censo; os anos não se comparam.",
  "pessoal_mil_hab",                NA,       NA,       2025, FALSE, "A declaração das prefeituras oscila muito de um ano para outro, sem explicação na fonte.",
  "pessoal_sem_vinculo",            NA,       NA,       2025, FALSE, "A declaração das prefeituras oscila muito de um ano para outro, sem explicação na fonte.")
# passo: intervalo, em anos, entre os valores exibidos, contado a partir do último. Médias de três anos são exibidas sem sobreposição,
#   porque a diferença entre médias vizinhas permitiria deduzir contagens de um a quatro casos, que não são divulgadas por município.
REGRAS <- bind_rows(mutate(REGRAS, passo = NA_real_), tibble(id = c("hanseniase_media3", "tuberculose_media3", "mort_cronicas", "obitos_agressao_media3"), zero = FALSE, passo = 3,
  motivo = "Médias de três anos exibidas sem sobreposição. O município em que a média permite deduzir contagem de um a quatro casos fica sem valor."),
  tibble(id = "residuos_inadequados", zero = FALSE, sem_evolucao = TRUE,
         motivo = "O grupo de municípios que respondeu à pesquisa mudou de 2024 para 2025, e as medianas dos dois anos não se comparam."))
stopifnot(!anyDuplicated(REGRAS$id), all(REGRAS$id %in% ind$id))
gravar(REGRAS, "dados_site/regras_series.csv")

aplicar_regras <- function(x, id) {
  g <- REGRAS[REGRAS$id == id, ]
  if (nrow(g) == 0) return(x)
  if (!is.na(g$ano_unico)) x <- x[x$ano %in% g$ano_unico, ]
  if (!is.na(g$ano_min)) x <- x[x$ano >= g$ano_min, ]
  if (!is.na(g$ano_max)) x <- x[x$ano <= g$ano_max, ]
  if (!is.na(g$passo)) x <- x[(max(x$ano) - x$ano) %% g$passo == 0, ]
  if (g$zero) {
    grade <- tidyr::expand_grid(id_municipio = mun$id_municipio, ano = sort(unique(x$ano)))
    x <- left_join(grade, x, by = c("id_municipio", "ano")) |> mutate(indicador = id, valor = coalesce(valor, 0))
  }
  x
}

# Anos novos das séries da Fase I: dados_site/atualizacoes.csv diz, por indicador, a tabela e a coluna das bases complementares.
# As linhas da atualização substituem as da base no mesmo município e ano (os anos que a base trazia parciais). Os arquivos da Fase I
# oferecidos para download não mudam. ano_col: coluna do ano na tabela nova (em branco, "ano"). modo = "troca": a série nova
# substitui a anterior por inteiro (outra coleção do mapa ou outra posição do cadastro, que não se emenda com a antiga).
ATUAL <- ler("dados_site/atualizacoes.csv", na.strings = "")
stopifnot(!anyDuplicated(ATUAL[c("id", "tabela")]), all(ATUAL$id %in% ind$id))
atualizar <- function(out, id) {
  for (k in which(ATUAL$id == id)) {   # um indicador pode ter duas tabelas: a dos anos novos e a dos anos anteriores ao início da série
    a <- ATUAL[k, ]
    y <- ler(file.path(COMP, a$tabela)); ac <- if (is.na(a$ano_col)) "ano" else a$ano_col
    if (!all(c(a$variavel, ac) %in% names(y))) stop("Variável ausente: ", a$variavel, " ou ", ac, " em ", a$tabela)
    novo <- tibble(id_municipio = as.integer(y$id_municipio), indicador = id, ano = as.integer(y[[ac]]), valor = suppressWarnings(as.numeric(y[[a$variavel]])))
    out <- if (identical(a$modo, "troca")) novo else bind_rows(anti_join(out, novo, by = c("id_municipio", "ano")), novo)
  }
  out
}

ler_ind <- function(i) {
  r <- ind[i, ]
  x <- ler(if (identical(r$origem, "sebrae")) file.path(OST, "02_tratados", r$arquivo)
           else if (identical(r$origem, "gee")) file.path(GEE, "02_tratados", r$arquivo)
           else if (identical(r$origem, "compl")) file.path(COMP, r$arquivo)
           else file.path(TRAT, "por_dimensao", r$arquivo))
  if (!r$variavel %in% names(x)) stop("Variável ausente: ", r$variavel, " em ", r$arquivo)
  # ano_col: coluna do ano na base ou, quando a base não a traz, o próprio ano, em quatro algarismos
  ano <- if (is.na(r$ano_col) || r$ano_col == "") NA_integer_ else if (grepl("^[0-9]{4}$", r$ano_col)) as.integer(r$ano_col)
         else suppressWarnings(as.integer(x[[r$ano_col]]))
  # Sem rodovia das classes mapeadas (0 km), a base traz 0% pavimentado; a razão não se calcula, e o município fica sem dado.
  if (r$id == "perc_pavimentado") x[[r$variavel]][x$km_total %in% 0] <- NA
  out <- tibble(id_municipio = as.integer(x$id_municipio), indicador = r$id,
                ano = ano, valor = suppressWarnings(as.numeric(x[[r$variavel]])))
  distinct(aplicar_regras(atualizar(out, r$id), r$id), id_municipio, indicador, ano, .keep_all = TRUE)
}
serie <- map_dfr(seq_len(nrow(ind)), ler_ind) |> filter(!is.na(valor))
fora <- setdiff(unique(serie$id_municipio), mun$id_municipio)
if (length(fora)) msg("Códigos fora dos 141 municípios do projeto (descartados): %s", paste(fora, collapse = ", "))
serie <- filter(serie, id_municipio %in% mun$id_municipio)
# IFDM (FIRJAN) e ISDEL (Sebrae) têm download = 0 em indicadores.csv: a série completa não é gravada no repositório nem
# usada nas páginas. Fica apenas o último valor de cada município (ultimos.rds), exibido com a citação da fonte.
RESTRITOS <- ind$id[ind$download == 0]
serie_pub <- filter(serie, !indicador %in% RESTRITOS)
saveRDS(serie_pub, "dados_site/serie.rds")
msg("Série longa: %d linhas, %d indicadores (sem a série de %s)", nrow(serie_pub), n_distinct(serie_pub$indicador), paste(RESTRITOS, collapse = " e "))

# As bases de D2 e D4 trazem o mesmo total de área protegida; o texto do site descreve as duas com uma só frase (R/funcoes.R)
ap2 <- ler(file.path(TRAT, "por_dimensao/D2_AEISM/d2_ig_ativos.csv")); ap4 <- ler(file.path(TRAT, "por_dimensao/D4_PAM/d4_areas_protegidas.csv"))
ap4 <- ap4[match(ap2$id_municipio, ap4$id_municipio), ]
dif <- abs(pmin(100, ap2$area_protegida_total_ha / ap4$area_municipio_km2) - ap4$perc_territorio_protegido)   # ha por km² = % do território
if (anyNA(dif) || max(dif) > 0.02) stop("Área protegida diferente entre d2_ig_ativos.csv e d4_areas_protegidas.csv: até ", round(max(dif, na.rm = TRUE), 2), " pontos percentuais")

# ---- 3. Ano de referência e último valor ------------------------------------
# Ano de referência = ano mais recente em que pelo menos 80% do máximo de
# municípios do PN-13 com dado naquele indicador têm valor.
pn_ids <- mun$id_municipio[mun$pn13]
ano_ref <- serie |>
  filter(id_municipio %in% pn_ids) |>
  count(indicador, ano) |>
  group_by(indicador) |>
  filter(n >= 0.8 * max(n)) |>
  summarise(ano_ref = if (all(is.na(ano))) NA_integer_ else max(ano, na.rm = TRUE), .groups = "drop")

ultimos <- serie |>
  left_join(ano_ref, by = "indicador") |>
  filter(is.na(ano_ref) | is.na(ano) | ano <= ano_ref) |>
  group_by(indicador, id_municipio) |>
  slice_max(order_by = coalesce(ano, 0L), n = 1, with_ties = FALSE) |>
  ungroup()
# Total do Pantanal Norte só é exibido com Rondonópolis: sem ele, a soma não representa o recorte.
sem_roo <- setdiff(ind$id[ind$soma == 1], ultimos |> left_join(ano_ref, by = "indicador", suffix = c("", "_r")) |>
                     filter(id_municipio == 5107602, is.na(ano_ref) | ano == ano_ref) |> pull(indicador))
if (length(sem_roo)) stop("Indicador com total do recorte e sem Rondonópolis no ano de referência: ", paste(sem_roo, collapse = ", "))
saveRDS(list(ano_ref = ano_ref, ultimos = ultimos), "dados_site/ultimos.rds")
msg("Últimos valores: %d linhas", nrow(ultimos))

# Médias do IFDM por componente, citadas no texto da D6 (médias de grupo; o valor municipal por componente não é gravado)
ifdm <- ler(file.path(TRAT, "por_dimensao/D6_PGPM/d6_ifdm.csv"))
ar_ifdm <- ano_ref$ano_ref[ano_ref$indicador == "ifdm_geral"]
ifdm |> mutate(id_municipio = as.integer(id_municipio)) |>
  filter(ano == ar_ifdm, id_municipio %in% pn_ids) |>
  summarise(across(c(ifdm_geral, ifdm_emprego_renda, ifdm_educacao, ifdm_saude), \(v) mean(v, na.rm = TRUE)), n = n()) |>
  mutate(ano = ar_ifdm, grupo = "pantanal_norte") |> gravar("dados_site/ifdm_medias_pn13.csv")

# ---- 4. Malha municipal simplificada -----------------------------------------
geo <- st_read(file.path(BRUT, "dados_coletados/shapefiles/municipios_mt.gpkg"), quiet = TRUE) |>
  st_transform(5880) |> st_simplify(dTolerance = 700, preserveTopology = TRUE) |>
  st_transform(4326) |>
  mutate(id_municipio = as.integer(code_muni)) |>
  select(id_municipio) |>
  left_join(select(mun, id_municipio, municipio, grupo, slug), by = "id_municipio")
# Coordenadas com 3 casas decimais (~100 m): suficiente para mapas estaduais e reduz o peso das páginas
st_geometry(geo) <- st_sfc(lapply(st_geometry(geo), function(g) {
  st_multipolygon(lapply(unclass(st_cast(g, "MULTIPOLYGON")), function(pol) lapply(pol, function(anel) round(anel, 3))))
}), crs = 4326)
geo <- st_make_valid(geo)
saveRDS(geo, "dados_site/geo_mt.rds")
if (file.exists("arquivos/geo/mt_municipios.geojson")) file.remove("arquivos/geo/mt_municipios.geojson")
st_write(geo, "arquivos/geo/mt_municipios.geojson", quiet = TRUE)
msg("Malha: %d polígonos", nrow(geo))

# ---- 5. Downloads: relatórios em PDF -----------------------------------------
pdfs <- c(list.files(file.path(REL, "PDF"), "\\.pdf$", full.names = TRUE),
          list.files(file.path(REL, "Notas_Metodologicas"), "\\.pdf$", full.names = TRUE),
          file.path(REL, "SINTESE_EXECUTIVA_Parciais_I.pdf"),
          list.files(file.path(ECON, "01_Relatorios/PDF"), "\\.pdf$", full.names = TRUE))
ok <- file.copy(pdfs, "arquivos/relatorios", overwrite = TRUE)
msg("PDFs copiados: %d de %d", sum(ok), length(pdfs))

# ---- 6. Downloads: bases tratadas (sem IFDM, cuja redistribuição depende da FIRJAN)
csvs <- list.files(file.path(TRAT, "por_dimensao"), "\\.csv$", recursive = TRUE, full.names = TRUE)
csvs <- c(csvs, list.files(file.path(TRAT, "painel_mestre"), "\\.csv$", full.names = TRUE))
csvs <- csvs[!grepl("_backup", csvs) & basename(csvs) != "d6_ifdm.csv"]
for (f in csvs) {
  x <- ler(f, colClasses = "character")
  x <- select(x, -any_of(grep("ifdm|rank_uf|rank_br", names(x), value = TRUE)))
  gravar(x, file.path("arquivos/dados", basename(f)))
}
velhos <- setdiff(list.files("arquivos/dados", "[.]csv$"), c(basename(csvs), "CATALOGO_BASES_TRATADAS.csv"))
if (length(velhos)) { invisible(file.remove(file.path("arquivos/dados", velhos))); msg("Retirados de arquivos/dados: %s", paste(velhos, collapse = ", ")) }

# Descrições que faltam nos dicionários de origem. A linha só entra se o dicionário ainda não descrever a variável.
COMPL <- ler("dados_site/dicionarios_complemento.csv")
completar <- function(d, conj) {
  novas <- anti_join(filter(COMPL, conjunto == conj), d, by = c("arquivo", "variavel")) |> select(all_of(names(d)))
  if (nrow(novas) == 0) return(d)
  bind_rows(d, novas) |> mutate(o = match(arquivo, unique(arquivo))) |> arrange(o) |> select(-o)
}
# Notas acrescentadas à descrição de origem (dados_site/dicionarios_notas.csv, editado à mão). Colunas:
#   indicador: se preenchido, a nota só entra enquanto a base publicada tiver anos fora do intervalo que REGRAS define para ele;
#              {ano_min} e {ano_max} recebem os limites da regra.
#   ja_diz: expressão que, presente na descrição de origem, dispensa a nota.   substitui = 1: a nota toma o lugar da descrição.
NOTAS_DIC <- ler("dados_site/dicionarios_notas.csv", na.strings = "")
anotar <- function(d) {
  for (i in which(NOTAS_DIC$arquivo %in% d$arquivo)) {
    n <- NOTAS_DIC[i, ]; k <- which(d$arquivo == n$arquivo & d$variavel == n$variavel)
    if (length(k) != 1) stop("dicionarios_notas.csv: variável não encontrada no dicionário: ", n$arquivo, " / ", n$variavel)
    if (!is.na(n$ja_diz) && grepl(n$ja_diz, d$descricao[k])) next
    txt <- n$nota
    if (!is.na(n$indicador)) {
      g <- REGRAS[REGRAS$id == n$indicador, ]; stopifnot(nrow(g) == 1)
      a <- ler(file.path("arquivos/dados", n$arquivo), select = "ano")$ano
      if (!any(a > g$ano_max, a < g$ano_min, na.rm = TRUE)) next
      txt <- gsub("{ano_max}", g$ano_max, gsub("{ano_min}", g$ano_min, txt, fixed = TRUE), fixed = TRUE)
    }
    d$descricao[k] <- if (n$substitui == 1) txt else paste(sub("[.]?$", ".", d$descricao[k]), txt)
  }
  d
}
# Texto público da D6: a descrição de origem remete a C16b_tratamento_declaracoes.csv, que não é publicado no site
publico_d6 <- function(v) {
  v <- gsub("nesta versão", "nesta base", v, fixed = TRUE)
  v <- gsub("sem declaração ou declaração defeituosa", "sem declaração ou com declaração incompleta ou inconsistente", v, fixed = TRUE)
  v <- gsub("com valor defeituoso", "com valor inconsistente", v, fixed = TRUE)
  v <- gsub(" (lista em C16b_tratamento_declaracoes.csv)", "", v, fixed = TRUE)
  v <- gsub("declaração defeituosa", "declaração incompleta ou inconsistente", v, fixed = TRUE)
  v <- gsub("sem esses impostos ou defeituosa", "sem esses impostos, incompleta ou inconsistente", v, fixed = TRUE)
  v <- gsub("sem o total ou defeituosa", "sem o total, incompleta ou inconsistente", v, fixed = TRUE)
  v <- gsub("não traz o total ou é defeituosa", "não traz o total ou é incompleta ou inconsistente", v, fixed = TRUE)
  gsub("quando o FPM é defeituoso", "quando o valor do FPM é inconsistente", v, fixed = TRUE)
}
dics <- list.files(file.path(TRAT, "dicionarios_variaveis"), "\\.csv$", full.names = TRUE)
for (f in dics) {
  # fread mantém dobradas as aspas internas do CSV; sem o ajuste, a gravação as dobraria de novo
  d <- ler(f) |> mutate(across(where(is.character), \(v) gsub('""', '"', v, fixed = TRUE))) |>
    filter(!(arquivo == "d6_ifdm.csv" | grepl("ifdm|rank_uf|rank_br", variavel))) |>
    completar(sub("[.]csv$", "", basename(f))) |> anotar() |>
    mutate(across(where(is.character), publico_d6))
  stopifnot(!any(grepl("defeituos|nesta versão", unlist(d))))
  gravar(d, file.path("arquivos/dados/dicionarios", basename(f)))
}
# Catálogo: medido nos próprios arquivos publicados, que podem ter menos colunas que os de origem (sem as do IFDM)
medir <- function(f) {
  x <- ler(file.path("arquivos/dados", basename(f)), colClasses = "character", na.strings = c("NA", ""))
  tem_ano <- "ano" %in% names(x); na <- vapply(x, \(v) mean(is.na(v)), 0); alta <- na[na > 0.5]
  dec <- function(v, d) format(round(v, d), nsmall = d, trim = TRUE)
  tibble(dimensao = basename(dirname(f)), arquivo = basename(f), n_linhas = nrow(x), n_colunas = ncol(x),
         chave_detectada = if (tem_ano) "id_municipio × ano" else "id_municipio (estatica)",
         chave_unica = if (anyDuplicated(x[, c("id_municipio", if (tem_ano) "ano")])) "False" else "True",
         anos_min_max = if (tem_ano) paste(range(as.integer(x$ano)), collapse = "-") else NA,
         n_municipios_distintos = n_distinct(x$id_municipio), pct_celulas_na = dec(100 * mean(is.na(x)), 2),
         colunas_na_maior_50pct = if (length(alta)) paste0(names(alta), " (", dec(100 * alta, 1), "%)", collapse = "; ") else NA,
         colunas = paste(names(x), collapse = ";"))
}
map_dfr(csvs, medir) |> arrange(dimensao, arquivo) |> gravar("arquivos/dados/CATALOGO_BASES_TRATADAS.csv")

# Fontes e licenças: o arquivo de origem tem anotações de trabalho. O texto público (licença, redistribuição e observação)
# está em dados_site/fontes_publicas.csv, redigido para o site; da origem vêm só o código, o nome e a fonte oficial.
fp <- ler("dados_site/fontes_publicas.csv", na.strings = "")
fo <- ler(file.path(BRUT, "FONTES_E_LICENCAS.csv")) |> filter(!grepl("-RAW$", codigo_base), codigo_base != "TRILHA") |>   # TRILHA: fontes usadas só na conferência

  mutate(arquivo_base = trimws(sub(" — .*$", "", nome_base)), nome_base = gsub("\\s*\\(CANÔNICO\\)", "", nome_base))
fl <- fo |> left_join(fp, by = c("codigo_base", "arquivo_base")) |>
  transmute(codigo_base, nome_base = sub("declarações defeituosas", "declarações incompletas ou inconsistentes", sub("^.*? — ", "", nome_base, perl = TRUE), fixed = TRUE), fonte_oficial = coalesce(fonte_publica, fonte_oficial),
            licenca = coalesce(licenca_publica, "Dado público (uso livre com citação da fonte)"),
            redistribuicao = coalesce(redistribuicao_publica, "Permitida, com citação da fonte"), observacao = observacao_publica)
sem_texto <- fo[!paste(fo$codigo_base, fo$arquivo_base) %in% paste(fp$codigo_base, fp$arquivo_base), ]
if (any(sem_texto$restricao_redistribuicao != "livre")) stop("Fonte com restrição e sem texto público em dados_site/fontes_publicas.csv: ",
                                                              paste(sem_texto$arquivo_base, collapse = "; "))
if (nrow(sem_texto)) msg("AVISO: fonte sem texto público em dados_site/fontes_publicas.csv: %s", paste(sem_texto$arquivo_base, collapse = "; "))
gravar(fl, "dados_site/fontes_licencas.csv")
msg("Bases copiadas: %d CSV + %d dicionários", length(csvs), length(dics))

# ---- 6b. Dados complementares do OST/Sebrae (sem o ISDEL, índice do Sebrae) --
dir.create("arquivos/dados/sebrae", recursive = TRUE, showWarnings = FALSE)
ost <- list.files(file.path(OST, "02_tratados"), "^sebrae_.*[.]csv$", full.names = TRUE)
# As agências bancárias vêm da ESTBAN (Banco Central), em D1_PESM/agencias_bancarias_estban.csv; a tabela do OST não é publicada.
OST_FORA <- c("sebrae_isdel.csv", "sebrae_agencias_bancarias.csv")
ost <- ost[!basename(ost) %in% OST_FORA]
velhos <- setdiff(list.files("arquivos/dados/sebrae", "^sebrae_.*[.]csv$"), basename(ost))
if (length(velhos)) invisible(file.remove(file.path("arquivos/dados/sebrae", velhos)))
file.copy(ost, "arquivos/dados/sebrae", overwrite = TRUE)
# CadasTur: na fonte, o valor anual de leitos e de unidades habitacionais é a soma das posições trimestrais disponíveis, cujo número
# varia de um a quatro por ano. Não equivale à capacidade de hospedagem nem se compara entre anos; essas colunas não são publicadas.
CADASTUR_FORA <- c("leitos", "unidades_habitacionais", "leitos_por_1000_hab")
ler(file.path(OST, "02_tratados", "sebrae_turismo_cadastur.csv"), colClasses = "character") |> select(-all_of(CADASTUR_FORA)) |>
  gravar("arquivos/dados/sebrae/sebrae_turismo_cadastur.csv")
dic_ost <- ler(file.path(OST, "02_tratados", "dicionario_sebrae.csv")) |> completar("sebrae") |>
  filter(!arquivo %in% OST_FORA, !(arquivo == "sebrae_turismo_cadastur.csv" & variavel %in% CADASTUR_FORA)) |> anotar()
gravar(dic_ost, "arquivos/dados/sebrae/dicionario_sebrae.csv")
# LEIA-ME públicos: redigidos para o site em dados_site/_leiame_sebrae.md e _leiame_gee.md. Os de origem têm anotações de trabalho e não são
# copiados; se um deles mudar (md5 diferente do registrado em leiame_origem.csv), o script avisa para rever o texto público.
# O sublinhado no início do nome evita que o Quarto os transforme em páginas do site.
conferir_leiame <- function(origem, publico) {
  reg <- ler("dados_site/leiame_origem.csv"); md5 <- unname(tools::md5sum(origem))
  if (!identical(md5, reg$md5[reg$publico == publico])) msg("AVISO: o LEIA-ME de origem mudou; rever dados_site/%s e registrar o md5 %s em leiame_origem.csv", publico, md5)
  l <- readLines(file.path("dados_site", publico), encoding = "UTF-8")
  ruim <- grep("@|Drive|EECU|01_brutos|tarefas|congelad|07_Entrega|uso interno|repetir a coleta|agencias_bancarias|HTTP 500", l, value = TRUE)
  if (length(ruim)) stop("Anotação interna em dados_site/", publico, ": ", ruim[1])
  l
}
cob <- function(f) { x <- ler(f); i <- unique(as.integer(x$id_municipio)); sprintf("%d / %d", sum(i %in% mun$id_municipio), sum(i %in% pn_ids)) }
lm <- conferir_leiame(file.path(OST, "LEIA-ME.md"), "_leiame_sebrae.md")
for (f in ost) { i <- grep(paste0("^\\| ", basename(f), " "), lm); stopifnot(length(i) == 1); lm[i] <- sub("\\| [0-9]+ / [0-9]+ \\|", paste0("| ", cob(f), " |"), lm[i]) }
writeLines(enc2utf8(lm), "arquivos/dados/sebrae/LEIA-ME.md", useBytes = TRUE)
file.copy(file.path(OST, "consultas.csv"), "dados_site/ost_consultas.csv", overwrite = TRUE)
# Contexto turístico para os perfis (região turística e cluster do Mapa do Turismo; categorização)
tm <- ler(file.path(OST, "02_tratados", "sebrae_turismo_mapa.csv")) |> group_by(id_municipio) |>
  slice_max(ano, n = 1, with_ties = FALSE) |> ungroup() |>
  transmute(id_municipio, ano_mapa = ano, regiao_turistica = trimws(gsub("[[:space:]]+", " ", regiao_turistica)), cluster_mtur)
tc <- ler(file.path(OST, "02_tratados", "sebrae_turismo_categorizacao.csv")) |> select(id_municipio, categoria_turistica)
gravar(left_join(tm, tc, by = "id_municipio"), "dados_site/turismo_info.csv")
msg("OST/Sebrae: %d bases copiadas (fora: %s)", length(ost), paste(OST_FORA, collapse = ", "))

# ---- 6c. Dados complementares do Google Earth Engine (MapBiomas, CHIRPS, VIIRS, SatPM2.5 e Malaria Atlas Project) ----
dir.create("arquivos/dados/gee", recursive = TRUE, showWarnings = FALSE)
gee <- list.files(file.path(GEE, "02_tratados"), "^(gee_.*|dicionario_gee)[.]csv$", full.names = TRUE)
file.copy(gee, "arquivos/dados/gee", overwrite = TRUE)
ler(file.path(GEE, "02_tratados", "dicionario_gee.csv")) |> completar("gee") |> gravar("arquivos/dados/gee/dicionario_gee.csv")
# Toda coluna publicada precisa de descrição (as chaves id_municipio, municipio e ano são descritas na página Dados)
for (p in c("sebrae", "gee")) {
  dd <- ler(file.path("arquivos/dados", p, paste0("dicionario_", p, ".csv")))
  for (f in list.files(file.path("arquivos/dados", p), paste0("^", p, "_.*[.]csv$"), full.names = TRUE)) {
    falta <- setdiff(names(ler(f, nrows = 1)), c("id_municipio", "municipio", "ano", dd$variavel[dd$arquivo == basename(f)]))
    if (length(falta)) stop("Coluna sem descrição em ", basename(f), ": ", paste(falta, collapse = ", "))
  }
}
file.copy(file.path(GEE, c("coletar_gee.py", "coletar_gee_ampliado.py", "tratar_gee_ampliado.py", "conferir_chuva.py", "conferir_pm25.py", "conferir_luzes.py", "sedes_municipais_mt.csv")),
          "arquivos/dados/gee", overwrite = TRUE)
writeLines(enc2utf8(conferir_leiame(file.path(GEE, "LEIA-ME.md"), "_leiame_gee.md")), "arquivos/dados/gee/LEIA-ME.md", useBytes = TRUE)
# Proveniência: ativos, versões e parâmetros de cálculo; o registro das tarefas (fila e custo) é controle interno e fica fora.
# O corte é feito no texto, para não alterar a precisão dos números.
for (p in c("proveniencia_gee.json", "proveniencia_gee_ampliado.json")) {
  l <- readLines(file.path(GEE, p), encoding = "UTF-8", warn = FALSE)
  i <- which(l == ' "tarefas": ['); stopifnot(length(i) == 1); f <- i + which(l[-seq_len(i)] %in% c(" ]", " ],"))[1]
  l <- l[-c(i:f, grep('^ "projeto_gee":', l))]
  n <- length(l); stopifnot(l[n] == "}"); l[n - 1] <- sub(",$", "", l[n - 1])
  stopifnot(jsonlite::validate(paste(l, collapse = "\n")))
  writeLines(enc2utf8(l), file.path("arquivos/dados/gee", p), useBytes = TRUE)
}
# séries do PN-13 usadas nos gráficos da página D4
file.copy(file.path(GEE, "02_tratados", c("gee_fogo_agua_anual.csv", "gee_agua_mensal_pn13.csv", "gee_pulso_inundacao_pn13.csv")),
          "dados_site", overwrite = TRUE)
msg("Earth Engine: %d bases copiadas", length(gee))

# ---- 6d. Séries atualizadas e indicadores acrescentados depois da Fase I -----
# Só séries (serie__) e indicadores (ind__). Coluna marcada "nao" em publicar_no_site ou em pode_redistribuir não é publicada.
dir.create("arquivos/dados/complementares", recursive = TRUE, showWarnings = FALSE)
dic_c <- ler(file.path(COMP, "dicionario_complementares.csv")) |> mutate(across(where(is.character), \(v) gsub('""', '"', v, fixed = TRUE))) |>
  filter(grepl("^(serie|ind)__", arquivo))
fora_c <- filter(dic_c, publicar_no_site == "nao" | pode_redistribuir == "nao")
dic_c <- anti_join(dic_c, fora_c, by = c("arquivo", "variavel"))
comp <- list.files(COMP, "^(serie|ind)__.*[.]csv$", recursive = TRUE, full.names = TRUE)
comp <- comp[basename(comp) %in% dic_c$arquivo]
velhos <- setdiff(list.files("arquivos/dados/complementares", "^(serie|ind)__.*[.]csv$"), basename(comp))
if (length(velhos)) invisible(file.remove(file.path("arquivos/dados/complementares", velhos)))
for (f in comp) ler(f, colClasses = "character") |> select(-any_of(fora_c$variavel[fora_c$arquivo == basename(f)])) |>
  mutate(across(any_of("situacao"), publico_d6)) |>
  gravar(file.path("arquivos/dados/complementares", basename(f)))
dic_c |> select(tema, arquivo, variavel, rotulo, descricao, unidade, fonte, periodo, cobertura_mt, cobertura_pn13, comparabilidade, licenca) |>
  gravar("arquivos/dados/complementares/dicionario_complementares.csv")
msg("Complementares: %d tabelas, %d colunas (fora: %d colunas)", length(comp), nrow(dic_c), nrow(fora_c))

# ---- 8. Páginas de município (13 arquivos gerados a partir de _perfil.qmd) --
for (i in which(mun$pn13)) {
  m <- mun[i, ]
  txt <- c("---",
           sprintf('title: "%s"', m$municipio),
           sprintf('description: "Perfil do município de %s (MT) no Pantanal Norte — Projeto DSIP-MT"', m$municipio),
           "toc: false", "page-layout: full", "---", "",
           "```{r}", "#| include: false", sprintf("MUN_ID <- %dL", m$id_municipio), "```", "",
           "{{< include _perfil.qmd >}}", "")
  writeLines(txt, file.path("municipios", paste0(m$slug, ".qmd")), useBytes = FALSE)
}

# ---- 8b. Páginas de indicador (uma por indicador, geradas a partir de _indicador.qmd)
dir.create("indicadores", showWarnings = FALSE)
for (f in list.files("indicadores", "[.]qmd$", full.names = TRUE)) if (!startsWith(basename(f), "_") && basename(f) != "index.qmd") file.remove(f)
for (i in seq_len(nrow(ind))) {
  r <- ind[i, ]
  txt <- c("---", sprintf('title: "%s"', r$rotulo),
           # nas páginas, os valores em mil reais aparecem convertidos (formato brl_mil)
           sprintf('description: "%s — %s. Mapa dos 141 municípios de Mato Grosso e ranking do Pantanal Norte."', r$dim, sub("[.]$", "", if (r$fmt == "brl_mil") sub("^R[$] mil", "R$", r$unidade) else r$unidade)),
           "toc: false", "page-layout: full", "---", "",
           "```{r}", "#| include: false", sprintf('IND_ID <- "%s"', r$id), "```", "",
           "{{< include _indicador.qmd >}}", "")
  writeLines(txt, file.path("indicadores", paste0(r$id, ".qmd")))
}
msg("Páginas de indicador geradas: %d", nrow(ind))
msg("Páginas de município geradas: %d", sum(mun$pn13))

# ---- 9. CSV de indicadores por município (sem IFDM, que depende da FIRJAN) --
dir.create("arquivos/municipios", recursive = TRUE, showWarnings = FALSE)
source("R/notas.R")
nota_pub <- sub("{SOBREPOSICAO}", frase_sobreposicao(ler("arquivos/dados/d2_ig_ativos.csv")), ind$nota, fixed = TRUE)
stopifnot(!any(grepl("{", nota_pub, fixed = TRUE)))
for (i in which(mun$pn13)) {
  m <- mun[i, ]
  x <- serie_pub |>
    filter(id_municipio == m$id_municipio, indicador %in% ind$id[ind$download == 1]) |>
    left_join(mutate(select(ind, indicador = id, dimensao = dim, rotulo, unidade), nota = nota_pub), by = "indicador") |>
    transmute(id_municipio, municipio = m$municipio, dimensao, indicador, rotulo, unidade, ano, valor, nota) |>   # nota: fonte e ressalvas
    arrange(dimensao, indicador, ano)
  gravar(x, file.path("arquivos/municipios", paste0(m$slug, "_indicadores.csv")))
}
msg("CSV por município: %d", sum(mun$pn13))
# A marca só sai quando a execução com as bases oficiais chega ao fim
if (!EM_TESTE && file.exists(MARCA_TESTE)) invisible(file.remove(MARCA_TESTE))
msg("Concluído.")
