# =============================================================================
# Funções compartilhadas pelas páginas do Observatório DSIP-MT.
# As páginas leem somente dados_site/ (gerado por scripts/01_preparar_dados.R).
# readr não é usado: a política de Controle de Aplicativos do Windows bloqueia a
# DLL do tzdb; a leitura de CSV usa data.table::fread.
# Os gráficos são SVG gerados aqui (sem biblioteca JavaScript), para páginas leves.
# =============================================================================

suppressPackageStartupMessages({
  library(dplyr); library(htmltools); library(reactable); library(leaflet); library(sf)
})

RAIZ <- Sys.getenv("QUARTO_PROJECT_DIR", unset = ".")
source(file.path(RAIZ, "R", "idioma.R"))
source(file.path(RAIZ, "R", "notas.R"))
ds   <- function(...) file.path(RAIZ, "dados_site", ...)
# fread mantém dobradas as aspas internas do CSV; aqui voltam a ser simples
ler  <- function(f, ...) tibble::as_tibble(data.table::fread(f, encoding = "UTF-8", integer64 = "double", ...)) |>
  mutate(across(where(is.character), \(v) gsub('""', '"', v, fixed = TRUE)))
# Dados gerados com a pasta de teste (DSIP_TRAT) só são renderizados com a mesma variável definida: evita publicar o teste.
if (file.exists(ds("BASES_DE_TESTE")) && !nzchar(Sys.getenv("DSIP_TRAT")))
  stop("dados_site/ foi gerado com a pasta de teste (DSIP_TRAT). Rode scripts/01_preparar_dados.R com as bases oficiais, ",
       "ou defina DSIP_TRAT para renderizar o teste.")

IND  <- ler(ds("indicadores.csv"), na.strings = "")
IND$nota <- sub("{SOBREPOSICAO}", frase_sobreposicao(), IND$nota, fixed = TRUE)
MUN  <- ler(ds("municipios.csv"))
SER  <- readRDS(ds("serie.rds"))          # sem IFDM e ISDEL, cuja série não é distribuída (download = 0)
ATUAL  <- ler(ds("atualizacoes.csv"), na.strings = "")   # indicadores com anos posteriores aos dos Relatórios Parciais I
REGRAS <- ler(ds("regras_series.csv"))     # anos exibidos por indicador (tabela única em scripts/01_preparar_dados.R)
ULT  <- readRDS(ds("ultimos.rds"))
GEO  <- readRDS(ds("geo_mt.rds"))
PN   <- MUN$id_municipio[MUN$pn13]
M13  <- MUN[MUN$pn13, ] |> arrange(municipio, .locale = "pt")   # ordem alfabética do português: Cáceres antes de Curvelândia

DIMS <- c(D1 = "Perfil econômico-produtivo", D2 = "Áreas de especial interesse",
          D3 = "Perfil sociodemográfico", D4 = "Perfil ambiental",
          D5 = "Infraestrutura", D6 = "Gestão pública")

COR <- c(mun = "#1E2761", pn = "#2E86AB", mt = "#9CA3AF", bom = "#1b7f4b", ruim = "#b42318")

# ---- Formatação pt-BR -------------------------------------------------------
num <- function(x, d = 0) ifelse(is.na(x), "—",
  formatC(x, format = "f", digits = d, big.mark = ".", decimal.mark = ","))

escala <- function(x, prefixo = "") {
  a <- abs(x)
  ifelse(is.na(x), "—",
  ifelse(a >= 1e9, paste0(prefixo, num(x / 1e9, 1), " bi"),
  ifelse(a >= 1e6, paste0(prefixo, num(x / 1e6, 1), " mi"),
  ifelse(a >= 1e4, paste0(prefixo, num(x / 1e3, 1), " mil"),
         paste0(prefixo, num(x, 0))))))
}

fmt_valor <- function(x, fmt) {
  switch(fmt,
    int = num(x, 0), dec1 = num(x, 1), dec2 = num(x, 2), dec3 = num(x, 3),
    pct1 = ifelse(is.na(x), "—", paste0(num(x, 1), "%")),
    pct2 = ifelse(is.na(x), "—", paste0(num(x, 2), "%")),
    brl = escala(x, "R$ "), brl_mil = escala(x * 1000, "R$ "), usd = escala(x, "US$ "),
    num(x, 2))
}
# Valor em escala "natural" (reais, não milhares de reais) e formato correspondente
escala_natural <- function(r) if (r$fmt == "brl_mil") list(f = 1000, fmt = "brl") else list(f = 1, fmt = r$fmt)

fmt_eixo <- function(v) {
  a <- max(abs(v), na.rm = TRUE)
  if (a >= 1e9) return(paste0(num(v / 1e9, 1), " bi"))
  if (a >= 1e6) return(paste0(num(v / 1e6, 1), " mi"))
  if (a >= 1e4) return(paste0(num(v / 1e3, 0), " mil"))
  d <- if (all(abs(v - round(v)) < 1e-9)) 0 else if (a >= 10) 1 else 2
  num(v, d)
}

esc <- function(x) { x <- gsub("&", "&amp;", x, fixed = TRUE); x <- gsub("<", "&lt;", x, fixed = TRUE)
  x <- gsub(">", "&gt;", x, fixed = TRUE); gsub("\"", "&quot;", x, fixed = TRUE) }

info_ind <- function(id) IND[IND$id == id, ]
# Ordem de exibição e tema de cada indicador dentro da dimensão (dados_site/temas.csv)
TEMAS <- ler(ds("temas.csv")); IND$tema <- TEMAS$tema[match(IND$id, TEMAS$id)]
ids_dim <- function(dim) { x <- TEMAS$id[TEMAS$dim == dim]; x[x %in% IND$id] }
# Nome do tema, escrito acima do primeiro indicador de cada grupo nas tabelas
linha_tema <- function(id, ids) { t <- IND$tema[match(ids, IND$id)]; i <- match(id, ids)
  if (i == 1 || t[i] != t[i - 1]) sprintf('<div class="tema-linha">%s</div>', esc(t[i])) else "" }
# Unidade exibida nas páginas e fichas: os valores em mil reais aparecem convertidos (formato brl_mil). Os CSV mantêm a unidade da base.
unidade_pag <- function(r) if (r$fmt == "brl_mil") sub("^R[$] mil", "R$", r$unidade) else r$unidade
# Rótulo de quem não tem valor: com último ano delimitado em REGRAS, a base pode ter dado posterior, não exibido
txt_sem_dado <- function(id) {
  a <- REGRAS$ano_max[REGRAS$id == id]
  if (length(a) == 1 && !is.na(a)) return(paste("Sem dado até", a))
  # Onde a nota diz que o valor pode ser omitido, "Sem registro" sugeriria ausência de casos
  if (any(grepl("Fica sem valor", IND$nota[IND$id == id], fixed = TRUE))) "Sem valor divulgado" else "Sem registro"
}
# Selo das fontes complementares (não integram os Relatórios Parciais I): OST/Sebrae e Google Earth Engine
selo_ost <- function(r) {
  if (identical(r$origem, "sebrae") && r$id %in% ATUAL$id) return(' <span class="selo-ost" data-tip="Dado complementar identificado no Observatório Setorial Territorial do Sebrae (OST) e obtido diretamente na Anatel; fonte na nota">OST</span>')
  if (identical(r$origem, "sebrae")) return(' <span class="selo-ost" data-tip="Dado complementar obtido via Observatório Setorial Territorial do Sebrae (OST); fonte original na nota">OST</span>')
  if (identical(r$origem, "compl")) return(' <span class="selo-compl" data-tip="Indicador acrescentado depois dos Relatórios Parciais I; fonte oficial na nota">COMPL</span>')
  if (identical(r$origem, "gee")) return(' <span class="selo-gee" data-tip="Dado complementar calculado pela equipe do projeto no Google Earth Engine; fonte original na nota">GEE</span>')
  ""
}
selo_tag <- function(origem) if (length(origem) != 1 || is.na(origem)) NULL else
  switch(origem, sebrae = span(class = "selo-ost", "OST"), gee = span(class = "selo-gee", "GEE"), compl = span(class = "selo-compl", "COMPL"), NULL)
url_ind  <- function(id, prefixo = "../indicadores/") paste0(prefixo, id, ".html")

# ---- Consultas -------------------------------------------------------------
ultimo <- function(id, mun_id) {
  u <- ULT$ultimos[ULT$ultimos$indicador == id & ULT$ultimos$id_municipio == mun_id, ]
  if (nrow(u) == 0) list(valor = NA_real_, ano = NA_integer_) else list(valor = u$valor, ano = u$ano)
}
# Ano de referência do indicador (NA quando a base é retrato único, sem coluna de ano)
ano_ref <- function(id) { a <- ULT$ano_ref$ano_ref[ULT$ano_ref$indicador == id]; if (length(a) == 1) a else NA_integer_ }
# Valores do ano de referência: só eles entram em mediana, máximo, mínimo, posição e total
do_ano_ref <- function(u, id) { a <- ano_ref(id); if (is.na(a)) u else u[u$ano %in% a, ] }
tem_serie <- function(id) !identical(as.integer(info_ind(id)$download), 0L)

# O município sem valor no ano de referência mantém o próprio último valor, com o ano dele, e fica fora da posição.
resumo_ind <- function(id, mun_id) {
  u  <- do_ano_ref(ULT$ultimos[ULT$ultimos$indicador == id, ], id)
  u  <- u[!is.na(u$valor), ]
  up <- u[u$id_municipio %in% PN, ]
  me <- ultimo(id, mun_id)
  comparavel <- mun_id %in% u$id_municipio
  list(valor = me$valor, ano = me$ano, ano_ref = ano_ref(id), comparavel = comparavel,
       pos = if (comparavel) sum(up$valor > me$valor) + 1L else NA_integer_,
       n_pn = nrow(up), n_mt = nrow(u), med_pn = median(up$valor), med_mt = median(u$valor), soma_pn = sum(up$valor),
       vals_pn = setNames(up$valor, up$id_municipio))
}
txt_municipios <- function(n) paste(n, if (n == 1) "município" else "municípios")
# Municípios do recorte com valor igual a zero no ano de referência. A base arredonda o percentual de território protegido
# em duas casas; nele vale a área, para não contar como zero o município com poucos hectares protegidos.
zeros_pn <- function(id) {
  v <- resumo_ind(if (id == "perc_territorio_protegido") "area_protegida_total_ha" else id, PN[1])$vals_pn
  names(v)[v == 0]
}
# Posição entre os municípios do recorte, do maior para o menor valor. O empate em zero não é apresentado como colocação.
txt_posicao <- function(id, mun_id, s) {
  outros <- if (isTRUE(s$valor == 0) && as.character(mun_id) %in% (z <- zeros_pn(id))) length(z) - 1L else 0L
  if (outros == 1) "empatado em zero com outro município" else if (outros > 1) paste("empatado em zero com outros", outros, "municípios")
  else sprintf("%dº maior de %d", s$pos, s$n_pn)
}

# Situação em relação à mediana do PN-13, considerando o sentido do indicador
situacao <- function(valor, mediana, sentido, comparavel = TRUE) {
  if (!comparavel || is.na(valor) || is.na(mediana)) return(list(txt = "—", cls = "sit-neutra"))
  if (isTRUE(all.equal(valor, mediana))) return(list(txt = "= mediana", cls = "sit-neutra"))
  acima <- valor > mediana
  txt <- if (acima) "▲ acima" else "▼ abaixo"
  cls <- if (is.na(sentido) || sentido == 0) "sit-neutra"
         else if ((acima && sentido > 0) || (!acima && sentido < 0)) "sit-boa" else "sit-ruim"
  list(txt = txt, cls = cls)
}

# ---- SVG: minissérie, posição entre os 13 e gráfico de linhas ---------------
svg_sparkline <- function(x, y, w = 110, h = 28, cor = COR[["mun"]]) {
  ok <- is.finite(y); x <- x[ok]; y <- y[ok]
  if (length(y) < 2) return("")
  o <- order(x); x <- x[o]; y <- y[o]
  xr <- range(x); yr <- range(y); if (diff(yr) == 0) yr <- yr + c(-1, 1)
  px <- 3 + (x - xr[1]) / diff(xr) * (w - 6); py <- h - 3 - (y - yr[1]) / diff(yr) * (h - 6)
  sprintf('<svg class="spark" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="Série %d–%d"><title>Série %d–%d</title><polyline fill="none" stroke="%s" stroke-width="1.6" points="%s"/><circle cx="%.1f" cy="%.1f" r="2.4" fill="%s"/></svg>',
          w, h, w, h, xr[1], xr[2], xr[1], xr[2], cor,
          paste(sprintf("%.1f,%.1f", px, py), collapse = " "), tail(px, 1), tail(py, 1), cor)
}

svg_posicao <- function(vals, destaque, med_mt, fmt, w = 130, h = 26) {
  vals <- vals[is.finite(vals)]
  if (length(vals) < 2 || !destaque %in% names(vals)) return("")
  r <- range(c(vals, med_mt), na.rm = TRUE); if (diff(r) == 0) r <- r + c(-1, 1)
  sx <- function(v) 6 + (v - r[1]) / diff(r) * (w - 12)
  nomes <- MUN$municipio[match(as.integer(names(vals)), MUN$id_municipio)]
  outros <- names(vals) != destaque
  pts <- paste(sprintf('<circle cx="%.1f" cy="13" r="3.4" fill="#b8c4d6" stroke="transparent" stroke-width="6" data-tip="%s: %s"/>',
                       sx(vals[outros]), esc(nomes[outros]), fmt_valor(vals[outros], fmt)), collapse = "")
  mt <- if (is.finite(med_mt)) sprintf('<line x1="%.1f" x2="%.1f" y1="4" y2="22" stroke="#6b7280" stroke-dasharray="2,2" data-tip="Mediana MT: %s"/>',
                                       sx(med_mt), sx(med_mt), fmt_valor(med_mt, fmt)) else ""
  eu <- sprintf('<circle cx="%.1f" cy="13" r="5.5" fill="%s" stroke="#fff" stroke-width="1.5" data-tip="%s: %s"/>',
                sx(vals[[destaque]]), COR[["mun"]], esc(nomes[!outros]), fmt_valor(vals[[destaque]], fmt))
  sprintf('<svg class="strip" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="Posição entre os municípios do Pantanal Norte"><line x1="6" x2="%d" y1="13" y2="13" stroke="#e5e7eb" stroke-width="2"/>%s%s%s</svg>',
          w, h, w, h, w - 6, mt, pts, eu)
}

# series: lista de list(nome, cor, larg, dash, x, y)
# rot_x: função que converte os valores do eixo x em rótulos (padrão: o próprio ano); xt_fixos: marcas fixas do eixo x
svg_linhas <- function(series, fmt, titulo = "", w = 680, h = 260, rot_x = NULL, xt_fixos = NULL, y0 = FALSE) {
  ys <- unlist(lapply(series, `[[`, "y")); xs <- unlist(lapply(series, `[[`, "x"))
  ys <- ys[is.finite(ys)]
  if (length(ys) < 2) return("")
  lab_x <- function(v) if (is.null(rot_x)) as.character(as.integer(v)) else rot_x(v)
  pl <- 62; pr <- 14; pt <- 12; pb <- 26
  xr <- range(xs); if (diff(xr) == 0) xr <- xr + c(-1, 1)
  yt <- pretty(range(if (y0) c(0, ys) else ys), n = 5); yr <- range(yt)
  sx <- function(x) pl + (x - xr[1]) / diff(xr) * (w - pl - pr)
  sy <- function(y) h - pb - (y - yr[1]) / diff(yr) * (h - pt - pb)
  grade <- paste(sprintf('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#eef0f4"/><text x="%d" y="%.1f" text-anchor="end" font-size="11" fill="#6b7280">%s</text>',
                         pl, w - pr, sy(yt), sy(yt), pl - 6, sy(yt) + 4, fmt_eixo(yt)), collapse = "")
  xt <- if (is.null(xt_fixos)) { xt <- pretty(xr, n = 6); xt[xt >= xr[1] & xt <= xr[2] & xt == round(xt)] } else xt_fixos
  eixo_x <- paste(sprintf('<text x="%.1f" y="%d" text-anchor="middle" font-size="11" fill="#6b7280">%s</text>',
                          sx(xt), h - 8, lab_x(xt)), collapse = "")
  zero <- if (yr[1] < 0 && yr[2] > 0) sprintf('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#9ca3af"/>', pl, w - pr, sy(0), sy(0)) else ""
  linhas <- vapply(series, function(s) {
    ok <- is.finite(s$y); o <- order(s$x); x <- s$x[o]; y <- s$y[o]; ok <- ok[o]
    if (sum(ok) == 0) return("")
    seg <- paste0(ifelse(c(TRUE, !ok[-length(ok)]) & ok, "M", "L")[ok], sprintf("%.1f %.1f", sx(x[ok]), sy(y[ok])), collapse = " ")
    pts <- paste(sprintf('<circle class="pt" cx="%.1f" cy="%.1f" r="%s" fill="%s" stroke="transparent" stroke-width="9" data-tip="%s · %s: %s"/>',
                         sx(x[ok]), sy(y[ok]), if (s$larg >= 2.5) "3" else "2.2", s$cor, esc(s$nome), lab_x(x[ok]),
                         fmt_valor(y[ok], fmt)), collapse = "")
    sprintf('<g class="serie"><path class="linha" d="%s" fill="none" stroke="%s" stroke-width="%s" %s data-tip="%s"/>%s</g>', seg, s$cor, s$larg,
            if (nzchar(s$dash)) sprintf('stroke-dasharray="%s"', s$dash) else "", esc(s$nome), pts)
  }, character(1))
  series_leg <- Filter(function(s) !isFALSE(s$leg), series)
  if (length(series_leg) < length(series)) series_leg <- c(list(list(nome = "Municípios do PN-13 (um por linha)", cor = "#cfd8e6", larg = 1.5, dash = "")), series_leg)
  leg <- paste(vapply(series_leg, function(s) sprintf('<span class="leg-item"><svg width="22" height="8"><line x1="0" x2="22" y1="4" y2="4" stroke="%s" stroke-width="%s" %s/></svg>%s</span>',
                                                  s$cor, s$larg, if (nzchar(s$dash)) sprintf('stroke-dasharray="%s"', s$dash) else "", esc(s$nome)), character(1)), collapse = "")
  sprintf('<figure class="grafico-svg"><svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="%s">%s%s%s%s</svg><figcaption class="legenda-svg">%s</figcaption></figure>',
          w, h, esc(titulo), grade, zero, eixo_x, paste(linhas, collapse = ""), leg)
}

serie_mun_medianas <- function(id, mun_id, nome_mun) {
  r <- info_ind(id); e <- escala_natural(r)
  s <- SER[SER$indicador == id & !is.na(SER$ano), ]
  me <- s[s$id_municipio == mun_id, c("ano", "valor")]
  if (nrow(me) < 2) return("")
  meds <- s |> filter(ano >= min(me$ano), ano <= max(me$ano)) |> group_by(ano) |>
    summarise(pn = median(valor[id_municipio %in% PN], na.rm = TRUE), mt = median(valor, na.rm = TRUE), .groups = "drop")
  svg_linhas(list(
    list(nome = nome_mun, cor = COR[["mun"]], larg = 2.8, dash = "", x = me$ano, y = me$valor * e$f),
    list(nome = "Mediana PN-13", cor = COR[["pn"]], larg = 1.8, dash = "6,4", x = meds$ano, y = meds$pn * e$f),
    list(nome = "Mediana MT", cor = COR[["mt"]], larg = 1.8, dash = "2,3", x = meds$ano, y = meds$mt * e$f)),
    fmt = e$fmt, titulo = paste0(r$rotulo, " — ", nome_mun))
}

# ---- Cartões de indicador ---------------------------------------------------
kpi <- function(id, mun_id) {
  r <- info_ind(id); s <- resumo_ind(id, mun_id)
  comp <- if (isTRUE(r$soma == 1) && s$soma_pn > 0 && s$comparavel) {
    sprintf("%s%% do total do Pantanal Norte", num(100 * s$valor / s$soma_pn, 1))
  } else {
    sprintf("Medianas%s: PN-13 %s · MT %s", if (is.na(s$ano_ref)) "" else paste(" de", s$ano_ref), fmt_valor(s$med_pn, r$fmt), fmt_valor(s$med_mt, r$fmt))
  }
  sit <- situacao(s$valor, s$med_pn, r$sentido, s$comparavel)
  div(class = "kpi",
      div(class = "kpi-rotulo", a(href = url_ind(id), r$rotulo)),
      div(class = "kpi-valor", fmt_valor(s$valor, r$fmt)),
      div(class = "kpi-meta", paste0(unidade_pag(r), if (!is.na(s$ano)) paste0(" · ", s$ano) else "")),
      div(class = "kpi-comp", comp,
          if (!isTRUE(r$soma == 1) && sit$cls != "sit-neutra") span(class = paste("sit", sit$cls), sit$txt)))
}

grade_kpis <- function(mun_id) div(class = "kpi-grade", lapply(IND$id[IND$kpi == 1], kpi, mun_id = mun_id))

# ---- Tabela por dimensão (perfil municipal) ----------------------------------
tabela_dim <- function(dim, mun_id, nome_mun) {
  ids <- ids_dim(dim)
  linhas <- lapply(ids, function(id) {
    r <- info_ind(id); s <- resumo_ind(id, mun_id); sit <- situacao(s$valor, s$med_pn, r$sentido, s$comparavel)
    de_ano <- if (is.na(s$ano_ref)) "" else paste0(" (", s$ano_ref, ")")
    ser <- SER[SER$indicador == id & SER$id_municipio == mun_id & !is.na(SER$ano), ]
    nota <- if (!is.na(r$nota) && nzchar(r$nota)) sprintf(' <span class="nota-i" title="%s">ⓘ</span>', esc(r$nota)) else ""
    tibble(
      id = id,
      Indicador = sprintf('%s<a href="%s">%s</a>%s%s<div class="sub">%s</div>', linha_tema(id, ids), url_ind(id), esc(r$rotulo), selo_ost(r), nota, esc(unidade_pag(r))),
      Valor = sprintf('<b>%s</b><div class="sub">%s</div>', fmt_valor(s$valor, r$fmt), ifelse(is.na(s$ano), "", s$ano)),
      Posicao = sprintf('%s<div class="sub">%s</div>', svg_posicao(s$vals_pn, as.character(mun_id), s$med_mt, r$fmt),
                        if (!is.na(s$pos)) txt_posicao(id, mun_id, s)
                        else if (is.na(s$valor)) "" else paste("sem dado em", s$ano_ref)),
      Serie = svg_sparkline(ser$ano, ser$valor),
      PN = sprintf('<span class="sit %s">%s</span><div class="sub">mediana %s%s</div>', sit$cls, sit$txt, fmt_valor(s$med_pn, r$fmt), de_ano),
      MT = sprintf('%s<div class="sub">%s</div>', fmt_valor(s$med_mt, r$fmt), txt_municipios(s$n_mt)),
      nota_txt = ifelse(is.na(r$nota), "", r$nota))
  })
  d <- bind_rows(linhas)
  reactable(d, compact = TRUE, highlight = TRUE, sortable = FALSE, pagination = FALSE, wrap = TRUE,
            class = "tabela-dim", defaultColDef = colDef(vAlign = "bottom"),   # alinha os valores ao indicador, e não ao nome do tema
            columns = list(
              id = colDef(show = FALSE), nota_txt = colDef(show = FALSE),
              Indicador = colDef(html = TRUE, minWidth = 200),
              Valor = colDef(html = TRUE, align = "right", minWidth = 90),
              Posicao = colDef(name = "Posição no PN-13", html = TRUE, align = "center", minWidth = 145),
              Serie = colDef(name = "Série", html = TRUE, align = "center", minWidth = 120),
              PN = colDef(name = "Frente ao PN-13", html = TRUE, align = "center", minWidth = 110),
              MT = colDef(name = "Mediana MT", html = TRUE, align = "right", minWidth = 90)),
            # O gráfico é uma cadeia SVG; o reactable só a interpreta como HTML quando o detalhe
            # vem como texto com html = TRUE (dentro de uma tag, ele a escapa e mostra o código).
            details = colDef(name = "", width = 45, html = TRUE, vAlign = "bottom", details = function(i) {
              g <- serie_mun_medianas(d$id[i], mun_id, nome_mun)
              as.character(div(class = "detalhe-ind",
                  if (nzchar(g)) HTML(g)
                  else p(class = "sub", if (!tem_serie(d$id[i])) "A série histórica deste índice é divulgada pela instituição responsável, indicada na nota."
                                        else if (is.na(ultimo(d$id[i], mun_id)$valor)) paste(txt_sem_dado(d$id[i]), "para o município.")
                                        else "Indicador sem série histórica para o município."),
                  if (nzchar(d$nota_txt[i])) p(class = "nota-fonte", strong("Nota: "), d$nota_txt[i]),
                  p(class = "nota-fonte", a(href = url_ind(d$id[i]), "Indicador para todos os municípios de Mato Grosso →"))))
            }))
}

# ---- Navegação entre municípios ---------------------------------------------
navegacao_municipio <- function(mun_id) {
  i <- match(mun_id, M13$id_municipio)
  ant <- M13[ifelse(i == 1, nrow(M13), i - 1), ]; prox <- M13[ifelse(i == nrow(M13), 1, i + 1), ]
  div(class = "nav-mun",
      a(class = "btn btn-sm btn-outline-primary", href = paste0(ant$slug, ".html"), paste("←", ant$municipio)),
      tags$select(class = "form-select form-select-sm", `aria-label` = "Ir para outro município",
                  onchange = "if (this.value) window.location = this.value",
                  lapply(seq_len(nrow(M13)), function(j) tags$option(value = paste0(M13$slug[j], ".html"),
                         selected = if (M13$id_municipio[j] == mun_id) NA else NULL, M13$municipio[j]))),
      a(class = "btn btn-sm btn-outline-primary", href = paste0(prox$slug, ".html"), paste(prox$municipio, "→")))
}

# ---- Mapas (sem camada de fundo externa) --------------------------------------
mapa_vazio <- function(altura) leaflet(height = altura, options = leafletOptions(zoomSnap = 0.25, attributionControl = TRUE))

js_clique <- function(prefixo) sprintf("function(el, x) { var map = this; map.eachLayer(function(l) {
  if (l.options && l.options.layerId) { l.on('click', function() { window.location = '%s' + l.options.layerId + '.html'; });
    l.on('mouseover', function() { l.setStyle({weight: 2.5}); }); l.on('mouseout', function() { l.setStyle({weight: 1}); }); } }); }", prefixo)

limites_pn <- function() { bb <- st_bbox(GEO[GEO$grupo == "pantanal_norte", ]); as.numeric(bb) }

mapa_municipio <- function(mun_id = NULL, altura = 360, prefixo = "") {
  g <- GEO
  fora <- g[g$grupo != "pantanal_norte", ]; pn <- g[g$grupo == "pantanal_norte", ]
  cor_pn <- ifelse(!is.null(mun_id) & pn$id_municipio %in% mun_id, COR[["mun"]], "#7FAEDB")
  bb <- limites_pn()
  mapa_vazio(altura) |>
    addPolygons(data = fora, fillColor = ifelse(fora$grupo == "polo_metropolitano", "#F2B8B5", "#E8EBF0"),
                fillOpacity = 1, color = "#ffffff", weight = 0.6, label = ~municipio) |>
    addPolygons(data = pn, layerId = ~slug, fillColor = cor_pn, fillOpacity = 1, color = "#ffffff", weight = 1,
                label = ~paste0(municipio, " — clique para abrir o perfil")) |>
    fitBounds(bb[1] - 0.3, bb[2] - 0.3, bb[3] + 0.3, bb[4] + 0.3) |>
    htmlwidgets::onRender(js_clique(prefixo))
}

# As classes de cor usam só os valores do ano de referência; o valor de ano anterior aparece em cinza, com o ano na legenda flutuante.
COR_ANTES <- "#A3A9B5"
COR_SEM_DADO <- "#D9D6CD"   # distinto da classe mais clara das escalas, que pode ser zero
antes_ref <- function(id) { u <- ULT$ultimos[ULT$ultimos$indicador == id, ]; ar <- ano_ref(id); if (is.na(ar)) 0L else sum(!u$ano %in% ar) }
nota_mapa <- function(id) {
  n <- antes_ref(id); if (n == 0) return("")
  paste0(" As classes de cor consideram os valores de ", ano_ref(id), "; em cinza, ", if (n == 1) "o município cujo último valor é" else paste("os", n, "municípios cujo último valor é"), " de ano anterior.")
}
mapa_indicador <- function(id, altura = 460, prefixo = "../municipios/") {
  r <- info_ind(id); ar <- ano_ref(id); n_antes <- antes_ref(id)
  u <- ULT$ultimos[ULT$ultimos$indicador == id, c("id_municipio", "valor", "ano")]
  g <- left_join(GEO, u, by = "id_municipio")
  antes <- !is.na(ar) & !is.na(g$valor) & !g$ano %in% ar
  v <- ifelse(antes, NA, g$valor)
  br <- unique(quantile(v, probs = seq(0, 1, 0.2), na.rm = TRUE))
  pal_nome <- if (isTRUE(r$sentido < 0)) "Reds" else "Blues"
  pal <- if (length(br) >= 4) colorBin(pal_nome, domain = v, bins = br, na.color = COR_SEM_DADO)
         else colorNumeric(pal_nome, domain = v, na.color = COR_SEM_DADO)
  rot <- sprintf("<b>%s</b><br>%s%s", esc(g$municipio), fmt_valor(g$valor, r$fmt),
                 ifelse(is.na(g$ano), "", paste0(" (", g$ano, ")")))
  pn <- g$grupo == "pantanal_norte"
  cor <- ifelse(antes, COR_ANTES, pal(v))
  bb <- st_bbox(g)
  m <- mapa_vazio(altura) |>
    addPolygons(data = g[!pn, ], fillColor = cor[!pn], fillOpacity = 0.9, color = "#ffffff", weight = 0.5,
                label = lapply(rot[!pn], HTML)) |>
    addPolygons(data = g[pn, ], layerId = ~slug, fillColor = cor[pn], fillOpacity = 0.95, color = COR[["mun"]], weight = 1.6,
                label = lapply(paste0(rot[pn], "<br><i>Pantanal Norte — clique para abrir o perfil</i>"), HTML)) |>
    addLegend("topright", pal = pal, values = v, title = esc(paste0(unidade_pag(r), if (!is.na(ar)) paste0(" (", ar, ")"))), opacity = 0.9,
              na.label = "sem dado",
              labFormat = function(type, cuts, p) {
                if (type == "bin") { n <- length(cuts); paste0(fmt_valor(cuts[-n], r$fmt), " – ", fmt_valor(cuts[-1], r$fmt)) }
                else fmt_valor(cuts, r$fmt) }) |>
    fitBounds(bb[["xmin"]], bb[["ymin"]], bb[["xmax"]], bb[["ymax"]]) |>
    htmlwidgets::onRender(js_clique(prefixo))
  if (n_antes > 0) m <- addLegend(m, "topright", colors = COR_ANTES, labels = paste("valor anterior a", ar), opacity = 0.9)
  # na escala contínua, "sem dado" ficaria sobre os números da legenda; a regra o leva para baixo da escala
  if (length(br) < 4 && anyNA(v)) m <- htmlwidgets::prependContent(m, tags$style(".info.legend br { clear: both; }"))
  m
}

# ---- Página de indicador ------------------------------------------------------
ranking_pn13 <- function(id, prefixo = "../municipios/") {
  r <- info_ind(id); e <- escala_natural(r)
  s <- resumo_ind(id, PN[1]); ar <- ano_ref(id)
  todos <- ULT$ultimos[ULT$ultimos$indicador == id & ULT$ultimos$id_municipio %in% PN, ] |>
    left_join(select(MUN, id_municipio, municipio, slug), by = "id_municipio") |>
    arrange(desc(valor))
  u <- do_ano_ref(todos, id)
  antes <- todos[!todos$id_municipio %in% u$id_municipio, ] |> arrange(municipio)
  sem <- setdiff(M13$municipio, todos$municipio)
  if (nrow(u) == 0) return(p("Sem dados para o Pantanal Norte."))
  w <- 680; lh <- 24; pl <- 190; pr <- 110; h <- nrow(u) * lh + 44
  vv <- u$valor * e$f; lim <- range(c(0, vv, s$med_pn * e$f, s$med_mt * e$f), na.rm = TRUE)
  sx <- function(x) pl + (x - lim[1]) / diff(lim) * (w - pl - pr)
  barras <- paste(sprintf('<a href="%s%s.html"><text x="%d" y="%.1f" text-anchor="end" font-size="12" fill="#1f2937">%s</text></a><rect x="%.1f" y="%.1f" width="%.1f" height="%d" fill="%s" data-tip="%s: %s%s"/><text x="%.1f" y="%.1f" font-size="11" fill="#374151">%s</text>',
                          prefixo, u$slug, pl - 8, (seq_len(nrow(u)) - 1) * lh + 17, esc(u$municipio),
                          pmin(sx(0), sx(vv)), (seq_len(nrow(u)) - 1) * lh + 5, abs(sx(vv) - sx(0)), lh - 8, COR[["pn"]],
                          esc(u$municipio), fmt_valor(u$valor, r$fmt), ifelse(is.na(u$ano), "", paste0(" (", u$ano, ")")),
                          pmax(sx(0), sx(vv)) + 5, (seq_len(nrow(u)) - 1) * lh + 17, fmt_valor(u$valor, r$fmt)), collapse = "")
  ref <- function(v, cor, rot, dy) if (is.finite(v)) sprintf('<line x1="%.1f" x2="%.1f" y1="0" y2="%d" stroke="%s" stroke-dasharray="4,3" stroke-width="1.5"/><text x="%.1f" y="%d" font-size="11" fill="%s" text-anchor="middle">%s</text>',
                                                          sx(v), sx(v), h - 26 + dy, cor, sx(v), h - 14 + dy, cor, rot) else ""
  svg <- sprintf('<svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="Ranking dos municípios do Pantanal Norte">%s%s%s</svg>',
                 w, h, barras, ref(s$med_pn * e$f, COR[["pn"]], "mediana PN-13", 0), ref(s$med_mt * e$f, "#6b7280", "mediana MT", 13))
  tagList(HTML(svg),
    if (nrow(antes)) p(class = "nota-fonte", sprintf("Sem dado em %s, com o último valor disponível entre parênteses: %s.", ar,
      paste(sprintf("%s (%s em %s)", antes$municipio, fmt_valor(antes$valor, r$fmt), antes$ano), collapse = "; "))),
    if (length(sem)) p(class = "nota-fonte", paste0(txt_sem_dado(id), ": ", paste(sem, collapse = ", "), ".")))
}

series_pn13 <- function(id) {
  if (id %in% REGRAS$id[REGRAS$sem_evolucao %in% TRUE]) return("")
  r <- info_ind(id); e <- escala_natural(r)
  s <- SER[SER$indicador == id & !is.na(SER$ano), ]
  if (n_distinct(s$ano) < 2) return("")
  meds <- s |> group_by(ano) |> summarise(pn = median(valor[id_municipio %in% PN], na.rm = TRUE),
                                          mt = median(valor, na.rm = TRUE), .groups = "drop")
  fin <- lapply(PN, function(m) { x <- s[s$id_municipio == m, ]
    list(nome = MUN$municipio[MUN$id_municipio == m], cor = "#cfd8e6", larg = 1, dash = "", leg = FALSE, x = x$ano, y = x$valor * e$f) })
  svg_linhas(c(fin, list(
    list(nome = "Mediana PN-13", cor = COR[["pn"]], larg = 3, dash = "", x = meds$ano, y = meds$pn * e$f),
    list(nome = "Mediana MT", cor = COR[["mun"]], larg = 2, dash = "2,3", x = meds$ano, y = meds$mt * e$f))),
    fmt = e$fmt, titulo = paste0(r$rotulo, " — municípios do Pantanal Norte e medianas"))
}

tabela_indicador <- function(id) {
  r <- info_ind(id)
  u <- ULT$ultimos[ULT$ultimos$indicador == id, ] |>
    left_join(select(MUN, id_municipio, municipio, grupo, slug), by = "id_municipio") |>
    mutate(Grupo = recode(grupo, pantanal_norte = "Pantanal Norte", polo_metropolitano = "Polo Metropolitano", resto_mt = "Resto de MT"),
           ordem = grupo != "pantanal_norte") |>
    arrange(ordem, desc(valor))
  d <- transmute(u, Município = municipio, slug, Grupo, Valor = valor, Ano = ano)
  reactable(d, searchable = TRUE, compact = TRUE, striped = TRUE, defaultPageSize = 13,
            showPageSizeOptions = TRUE, pageSizeOptions = c(13, 50, 141),
            columns = list(slug = colDef(show = FALSE),
              Município = colDef(minWidth = 170, cell = function(v, i)
                if (d$Grupo[i] == "Pantanal Norte") a(href = paste0("../municipios/", d$slug[i], ".html"), v) else v),
              Valor = colDef(align = "right", cell = function(v) fmt_valor(v, r$fmt)),
              Ano = colDef(align = "center", minWidth = 60)))
}

# ---- Resumo da dimensão (páginas D1–D6) ----------------------------------------
resumo_dimensao <- function(dim, prefixo = "../indicadores/") {
  ids <- ids_dim(dim)
  d <- bind_rows(lapply(ids, function(id) {
    r <- info_ind(id)
    s <- resumo_ind(id, PN[1]); v <- s$vals_pn
    # valor extremo e quem o tem; em caso de empate entre três ou mais municípios, o número deles
    extremo <- function(x) {
      if (!length(v)) return("—")
      quem <- names(v)[v == x]; if (isTRUE(x == 0)) quem <- intersect(quem, zeros_pn(id))
      m <- sort(MUN$municipio[match(as.integer(quem), MUN$id_municipio)])
      sprintf("%s<div class='sub'>%s</div>", fmt_valor(x, r$fmt), esc(if (length(m) > 2) txt_municipios(length(m)) else paste(m, collapse = " e ")))
    }
    med <- function(m, n) sprintf("%s<div class='sub'>%s</div>", fmt_valor(m, r$fmt), txt_municipios(n))
    tibble(Indicador = sprintf('%s<a href="%s%s.html">%s</a>%s<div class="sub">%s</div>', linha_tema(id, ids), prefixo, id, esc(r$rotulo), selo_ost(r), esc(unidade_pag(r))),
           Ano = if (is.na(s$ano_ref)) "retrato único" else as.character(s$ano_ref),
           `Mediana PN-13` = med(s$med_pn, s$n_pn), `Mediana MT` = med(s$med_mt, s$n_mt),
           Maior = extremo(max(v)), Menor = extremo(min(v)))
  }))
  reactable(d, compact = TRUE, pagination = FALSE, sortable = FALSE, wrap = TRUE, defaultColDef = colDef(vAlign = "bottom"),
            columns = list(Indicador = colDef(html = TRUE, minWidth = 220), Ano = colDef(align = "center", minWidth = 60),
                           `Mediana PN-13` = colDef(html = TRUE, align = "right"), `Mediana MT` = colDef(html = TRUE, align = "right"),
                           Maior = colDef(html = TRUE, align = "right", name = "Maior no PN-13"),
                           Menor = colDef(html = TRUE, align = "right", name = "Menor no PN-13")))
}

fonte_rodape <- function() {
  p(class = "nota-fonte",
    "Fonte: bases tratadas da Fase I do Projeto DSIP-MT (IBGE, RAIS/MTE, CAGED, BCB/SICOR, PPM/PAM, ",
    "ComexStat, INEP, DATASUS, PRODES/INPE, MapBiomas, SNIS, SEPLAG-MT/Energisa, Siconfi/STN, FIRJAN e outras) e, ",
    "nos indicadores com selo e nas séries atualizadas, as fontes indicadas na nota de cada um. ",
    "As medianas, os extremos e as posições consideram apenas os municípios com dado no ano de referência de cada indicador, ",
    "e o município sem dado nesse ano mantém o próprio último valor, com o ano a que se refere. Os procedimentos encontram-se descritos em ",
    a(href = "../dados/index.html", "Dados"), " e nas notas metodológicas disponíveis na ",
    a(href = "../biblioteca/index.html", "Biblioteca"), ".")
}

# ---- Texto das páginas de dimensão ----------------------------------------------
# Os números das páginas D1 a D6 são calculados na renderização, a partir das bases publicadas em arquivos/dados.
GRUPOS <- c(pn = "pantanal_norte", polo = "polo_metropolitano", resto = "resto_mt")
base_site <- function(f) {
  x <- ler(file.path(RAIZ, "arquivos", "dados", f))
  # Anos posteriores aos dos Relatórios Parciais I: as linhas da série atualizada substituem as da base no mesmo município e ano
  s <- file.path(RAIZ, "arquivos", "dados", "complementares", paste0("serie__", f))
  if (file.exists(s)) {
    # Tabela de retrato (sem coluna ano: Cadastro Ambiental Rural, áreas protegidas): a posição nova substitui a anterior do município
    y <- ler(s); y <- y[, intersect(names(y), names(x))]; chave <- intersect(c("id_municipio", "ano"), names(y))
    fixas <- setdiff(names(x), c(names(y), "municipio", "grupo", "subgrupo", "pantanal_norte"))
    if (!"ano" %in% chave && length(fixas)) y <- left_join(y, x[, c("id_municipio", intersect(fixas, "area_municipio_km2"))], by = "id_municipio")
    x <- bind_rows(anti_join(x, y, by = chave), y) |> arrange(across(all_of(chave)))
  }
  x$grupo <- MUN$grupo[match(x$id_municipio, MUN$id_municipio)]
  if ("municipio" %in% names(x)) x$municipio <- MUN$municipio[match(x$id_municipio, MUN$id_municipio)]
  x[!is.na(x$grupo), ]
}
do_ano <- function(x, a) x[x$ano %in% a, ]
do_grupo <- function(x, g = "pn") if (g == "mt") x else x[x$grupo == GRUPOS[[g]], ]
soma <- function(x, v, g = "pn") sum(do_grupo(x, g)[[v]], na.rm = TRUE)
media <- function(x, v, g = "pn") mean(do_grupo(x, g)[[v]], na.rm = TRUE)
pond <- function(x, v, peso, g = "pn") { d <- do_grupo(x, g); d <- d[!is.na(d[[v]]) & !is.na(d[[peso]]), ]; weighted.mean(d[[v]], d[[peso]]) }
extremo_pn <- function(x, v, f = which.max) { d <- do_grupo(x); d[f(d[[v]]), ] }
pct <- function(x, d = 1) paste0(num(x, d), "%")
bi <- function(x, d = 1) paste(num(x / 1e9, d), if (abs(x) < 2e9) "bilhão" else "bilhões")
mi <- function(x, d = 1) if (abs(x) >= 1e9) bi(x, d) else paste(num(x / 1e6, d), if (abs(x) < 2e6) "milhão" else "milhões")
POR_EXTENSO <- c("um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze", "treze")
# Interrompe a renderização quando a base deixa de sustentar uma afirmação do texto (a frase deve então ser revista).
exigir <- function(...) { x <- list(...); for (n in names(x)) if (!isTRUE(x[[n]])) stop("Texto a rever, pois a base não o sustenta: ", n) }
# Lista das bases da dimensão, no fim das páginas D1 a D6. extra: base de outra dimensão, usada por um indicador desta.
lista_bases <- function(dim, extra = character(0)) {
  dir <- "../arquivos/dados"; loc <- file.path(RAIZ, "arquivos", "dados")
  cat_b <- ler(file.path(loc, "CATALOGO_BASES_TRATADAS.csv"))
  arqs <- c(cat_b$arquivo[startsWith(cat_b$dimensao, paste0(dim, "_"))], extra)
  linhas <- vapply(arqs, function(a) {
    i <- cat_b[cat_b$arquivo == a, ]; stopifnot(nrow(i) == 1, file.exists(file.path(loc, a)))
    kb <- file.size(file.path(loc, a)) / 1024
    paste0("- [", a, "](", dir, "/", a, ") — ", paste(c(paste(num(i$n_linhas), "linhas"), if (!is.na(i$anos_min_max) && nzchar(i$anos_min_max)) sub("-", "–", i$anos_min_max),
           if (kb < 1024) paste(num(kb), "KB") else paste(num(kb / 1024, 1), "MB")), collapse = "; "))
  }, "")
  dic <- unique(c(dim, substr(cat_b$dimensao[cat_b$arquivo %in% extra], 1, 2)))
  cat(paste(c(linhas, sprintf("- [dicionario_%s.csv](%s/dicionarios/dicionario_%s.csv) — dicionário de variáveis da dimensão %s", dic, dir, dic, dic)), collapse = "\n"), "\n", sep = "")
}
# Item de lista com o número de páginas lido do próprio PDF
link_pdf <- function(arquivo, titulo) {
  n <- pdftools::pdf_info(file.path(RAIZ, "arquivos", "relatorios", arquivo))$pages
  sprintf("[%s (PDF, %d páginas)](../arquivos/relatorios/%s)", titulo, n, arquivo)
}
