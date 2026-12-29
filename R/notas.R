# Frase da nota dos indicadores de área protegida (marca {SOBREPOSICAO} em dados_site/indicadores.csv), lida da própria base:
# o total é a união das áreas de unidade de conservação e terra indígena ou a soma das duas.
# Usada nas páginas, que a chamam sem argumento, e nos CSV por município (scripts/01_preparar_dados.R), que passam a base já lida.
frase_sobreposicao <- function(x = ler(file.path(RAIZ, "arquivos", "dados", "d2_ig_ativos.csv"))) {
  if (any(x$area_protegida_total_ha < x$area_uc_ha + x$area_ti_ha - 1, na.rm = TRUE)) "o trecho coberto por mais de uma dessas áreas conta uma só vez"
  else "o total soma as áreas, e o trecho coberto por mais de uma delas conta mais de uma vez"
}
