# Dados complementares — Google Earth Engine

Cálculo de dezembro de 2026 para os 141 municípios de Mato Grosso (Projeto DSIP-MT). Os dados não integram os Relatórios Parciais I (Fase I, congelados em 08/07/2026); constituem dados complementares, como os do Observatório Sebrae.

## Origem

- Plataforma: Google Earth Engine (projeto `dsip-mt`, cota não comercial).
- Mapas de origem (30 m, Landsat), todos do MapBiomas Brasil:
  - **Fogo, Coleção 5.1** — `projects/mapbiomas-public/assets/brazil/fire/collection5_1/mapbiomas_fire_collection51_annual_burned_v1` (banda `burned_area_AAAA`, valor 1 = área queimada no ano);
  - **Água, Coleção 5** — `projects/mapbiomas-public/assets/brazil/water/collection5/mapbiomas_brazil_collection5_water_annual_v4` (banda `classification_AAAA`, valor 1 = superfície de água no ano);
  - **Água, Coleção 5, mensal** — `projects/mapbiomas-public/assets/brazil/water/collection5/mapbiomas_brazil_collection5_water_monthly_v4` (uma imagem por mês; valor > 0 = água no mês).
- Verificação independente: **MODIS MCD64A1, versão 6.1** (NASA, área queimada mensal, 500 m), `MODIS/061/MCD64A1`.
- Malha municipal: a mesma da Fase I (`07_Entrega_Fase_I/01_Bases_Brutas/dados_coletados/shapefiles/municipios_mt.gpkg`, IBGE via geobr), sem simplificação, com arestas planas em EPSG:4326.
- Script: `coletar_gee.py` (Python 3.12, `earthengine-api` 1.7.56). As versões dos ativos, os parâmetros de cálculo e o custo de cada tarefa estão em `proveniencia_gee.json`; o estado das tarefas, em `tarefas.json`.

## Segunda rodada: fontes adicionais (22/12/2026)

Calculadas por `coletar_gee_ampliado.py` e tratadas por `tratar_gee_ampliado.py`, com a mesma malha municipal; versões e custo em `proveniencia_gee_ampliado.json`, estado das tarefas em `tarefas_ampliado.json`.

| Tema | Ativo no Earth Engine | Resolução | Anos |
|---|---|---|---|
| Uso da terra | `.../lulc/collection11/mapbiomas_brazil_collection11_coverage_v3` | 30 m | 1985–2025 |
| Vigor da pastagem | `.../lulc/collection11/mapbiomas_brazil_collection11_pasture_vigor_v1` | 30 m | 2000–2025 |
| Mineração (tipo e substância) | `.../lulc/collection11/mapbiomas_brazil_collection11_mining_substances_v1` | 30 m | 1985–2025 |
| Fogo por cobertura | `.../fire/collection5_1/mapbiomas_fire_collection51_annual_burned_coverage_v1` | 30 m | 1985–2025 |
| Recorrência do fogo | `.../fire/collection5_1/mapbiomas_fire_collection51_fire_frequency_v1` (banda `fire_frequency_1985_2025`) | 30 m | acumulado |
| Tipos de corpo d'água | `.../water/collection5/mapbiomas_brazil_collection5_water_bodies_v4` | 30 m | 1985–2025 |
| Chuva | `UCSB-CHC/CHIRPS/V3/DAILY_RNL`; versão 2 (`UCSB-CHG/CHIRPS/DAILY`) para verificação | 0,05° (≈ 5,5 km) | 1981–2025 |
| Luzes noturnas | `NOAA/VIIRS/DNB/ANNUAL_V21` (até 2021) e `ANNUAL_V22` (desde 2022), banda `average_masked`; compostos mensais `MONTHLY_V1/VCMSLCFG` para verificação | 15" (≈ 460 m) | 2013–2025 |
| PM2,5 | `projects/sat-io/open-datasets/GLOBAL-SATELLITE-PM25/ANNUAL` (SatPM2.5 V6.GL.02); `NASA/GSFC/MERRA/aer/2` e `ECMWF/CAMS/NRT` para verificação | 0,01° (≈ 1 km); ≈ 55 km; ≈ 44 km | 1998–2022; 1998–2025; 2017–2025 |
| Tempo até unidade de saúde | `projects/malariaatlasproject/assets/accessibility/accessibility_to_healthcare/2019`; superfície de atrito `.../accessibility/friction_surface/2019_v5_1`; população `WorldPop/GP/100m/R2025A/v1/pop` (2022) | ≈ 1 km; 100 m | 2019 |

Os caminhos iniciados por `...` completam-se com `projects/mapbiomas-public/assets/brazil`.

- **Classes do MapBiomas.** A área de cada classe é somada por município e ano com o redutor agrupado `sum().group()`, na grade nativa de 30 m; classe ausente do mapa em um ano corresponde a área zero. Pastagem é a classe 15; lavoura, a classe 18 e subclasses (19, 39, 20, 40, 62, 41, 36, 46, 47, 35, 48); vegetação nativa, as classes de floresta (3, 4, 5, 6, 7, 49) e de vegetação herbácea e arbustiva (11, 12, 29, 32, 50, 77, 84), conforme a legenda oficial da Coleção 11. O mosaico de usos (21) não entra em pastagem nem em lavoura.
- **Mineração.** O código tem quatro dígitos: tipo (1 garimpo, 2 industrial), cobertura (1 solo exposto, 2 revegetação) e substância declarada no processo minerário (15 = ouro).
- **Corpos d'água.** 1 natural; 3 reservatório; 4 hidrelétrica; 6 aquicultura.
- **Chuva.** Soma dos dias de cada mês e média espacial do município; o desvio compara o ano com a média de 1991–2020 do próprio município.
- **Luzes noturnas.** Radiância com fundo e luzes efêmeras removidos pelo produtor, multiplicada pela área do pixel e dividida pela área do município.
- **PM2,5.** Média espacial do município na estimativa anual do Atmospheric Composition Analysis Group (Universidade de Washington em St. Louis), que combina a profundidade óptica de aerossóis medida por satélite com um modelo de transporte químico e a calibra com estações de superfície. O modelo de previsão CAMS, testado inicialmente, foi mantido apenas como verificação: passa por mudanças de versão ao longo da série e altera a ordem dos municípios de um ano para outro.
- **Tempo até unidade de saúde.** Minutos de viagem motorizada até a unidade mais próxima, ponderados pela população de cada pixel. O mapa original omite unidades: em 42 dos 141 municípios, a própria sede aparecia a mais de 10 minutos da unidade mais próxima, embora o CNES de 2023 registre unidade de atendimento em todos eles. Por isso, as 141 sedes (`sedes_municipais_mt.csv`, coordenadas do cadastro municipal do DATASUS) foram incluídas como pontos de atendimento, e adota-se o menor entre o tempo do mapa e o tempo até a sede mais próxima. O cálculo do tempo foi validado contra o mapa original em 800 pontos (razão mediana de 1,003; diferença máxima de 3,5 minutos).

## Método (MapBiomas Fogo e Água, primeira rodada)

A área de cada pixel (`ee.Image.pixelArea`, em km²) é multiplicada pela máscara da camada (queimado, água) e somada por município com o redutor `sum`, na grade nativa do MapBiomas (EPSG:4326, `crsTransform` da própria coleção, cerca de 30 m), sem `bestEffort`. Os pixels cortados pela divisa municipal entram pela fração que fica dentro do município. A área do município (`area_municipio_km2`) é somada da mesma forma, e os percentuais usam essa área como denominador. As três camadas do MapBiomas estão na mesma grade de pixels (conferido em 21/12/2026). A área queimada do MODIS é a união dos 12 meses do ano (`BurnDate` > 0), somada na projeção nativa do produto.

## Execução e verificação (21/12/2026)

Quatro tarefas em lote, exportadas para o Google Drive (pasta `DSIP-MT_GEE_exportacoes`) e baixadas para `01_brutos/`: teste de Poconé (0,5 EECU-h), anual para os 141 municípios (23,4 EECU-h), mensal para o PN-13 (33,4 EECU-h) e MODIS (0,1 EECU-h), cerca de 57 EECU-h no total. O projeto operava em modo restrito por ter excedido a cota mensal, o que alongou a fila para cerca de três horas.

Verificações realizadas:

- **Linhas:** 5.781 linhas anuais (141 municípios × 41 anos), 6.396 mensais (13 × 492 meses) e 533 do pulso de inundação (13 × 41), sem valores ausentes nas variáveis do MapBiomas.
- **Área:** a área municipal somada pelos pixels difere no máximo 0,05% da área geodésica do polígono (elipsoide GRS80); soma de Mato Grosso: 903.213 km², contra 903.204 km².
- **Poconé:** o teste interativo de 2020 e a rodada completa coincidem (17.155,9 km² de área; 4.910,6 km² queimados; 581,0 km² de água).
- **MODIS:** correlação anual de r = 0,97 no PN-13 (2001–2025) e de r = 0,94 por município e ano em Mato Grosso; o MODIS registra área cerca de 1,6 vez maior, efeito da resolução de 500 m.
- **Focos INPE (AQUA, Fase I):** correlação anual de r = 0,96 no PN-13 (2003–2024); r = 0,93 por município e ano no PN-13 e r = 0,60 em Mato Grosso, onde focos de desmatamento e pequenas queimadas pesam mais.
- **Mensal × anual:** nos municípios pantaneiros a superfície anual supera o máximo mensal (mediana de 1,19 a 1,27 vez em Cáceres, Barão de Melgaço, Santo Antônio do Leverger e Poconé), coerente com o limiar de 1 mês; nos municípios fora da planície fica próxima de 1, coerente com o limiar de 6 meses.

## Execução e verificação, segunda rodada (22 e 23/12/2026)

Nove camadas foram calculadas por exportação em lote (chuva v3 e v2, luzes anuais e mensais, tempo de viagem original e corrigido, recorrência do fogo, PM2,5 do CAMS e mineração), com custo de 52,4 EECU-h. Como o projeto operava em modo restrito, com uma tarefa por vez, e a mineração ocupou a fila por oito horas e meia, as camadas anuais de 30 m (uso da terra, vigor, fogo por cobertura, corpos d'água e, para conferência, a própria mineração) passaram a consultas diretas, na etapa `blocos` de `coletar_gee_ampliado.py`: poucos municípios por consulta, duas consultas por vez, com vários anos reunidos em uma chave por pixel, desfeita após a soma. As quatro exportações equivalentes foram canceladas antes de começar e figuram como "Cancelled" em `tarefas_ampliado.json`.

Verificações realizadas (`tratar_gee_ampliado.py conferir`):

- **Consulta direta × exportação:** a mineração, calculada pelos dois caminhos nos 141 municípios e 41 anos, coincide nas 6.292 combinações de município, ano e classe (diferença máxima inferior a 1e-8 km²).
- **Uso da terra:** a soma das classes reproduz a área de cada município em todos os anos, e não há classe fora da legenda oficial. A vegetação nativa supera a da Fase I (coleção anterior) em 2,3 pontos percentuais na média de 2000 a 2021, com correlação de 0,98; a diferença chega a 35 pontos em Rio Branco e a 15 em Glória D'Oeste (2021), porque a Coleção 11 classifica como formação savânica ou campestre parte da área antes atribuída à pastagem.
- **Vigor:** a pastagem avaliada coincide com a classe 15 do uso da terra (diferença máxima de 0,02 km²).
- **Mineração:** a área em solo exposto coincide com a classe 30 do uso da terra; a diferença entre as duas medidas corresponde à área em revegetação.
- **Fogo por cobertura e recorrência:** a soma das classes e a soma das repetições reproduzem a área queimada anual da primeira rodada (diferença máxima de 0,001 km²).
- **Corpos d'água:** a soma dos tipos difere da superfície de água anual em até 12 km² (Cáceres, 1988), menos de 0,3% do total do PN-13 em cada ano.
- **Tempo de viagem:** toda a população está coberta; a inclusão das sedes reduziu o tempo em mais de cinco minutos em 50 municípios e não o aumentou em nenhum.

## Termos de uso

Os dados do MapBiomas são públicos, sob licença **CC BY 4.0**, e podem ser redistribuídos com citação. Forma de citar: "Projeto MapBiomas — Coleção 5.1 de Fogo / Coleção 5 de Água, acessadas no Google Earth Engine em dezembro de 2026". Os produtos MODIS são de uso livre, com citação de Giglio, L. et al., MCD64A1 MODIS/Terra+Aqua Burned Area Monthly L3 Global 500m SIN Grid V061, NASA EOSDIS LP DAAC.

Demais fontes, todas com redistribuição permitida mediante citação: **CHIRPS v3** (domínio público; doi:10.15780/G2JQ0P); **VIIRS, luzes noturnas anuais** (domínio público; Elvidge et al., 2021, doi:10.3390/rs13050922); **SatPM2.5 V6.GL.02** (CC BY 4.0; Shen et al., 2024, doi:10.1021/acsestair.3c00054, acessado pelo catálogo comunitário do Earth Engine: Roy et al., 2026, doi:10.1029/2026EF009796); **MERRA-2** (NASA/GMAO, uso livre), só para conferência; **CAMS**, só para conferência (licença Copernicus: "Gerado com informações do Copernicus Atmosphere Monitoring Service, 2026; nem a Comissão Europeia nem o ECMWF respondem pelo uso dado a essas informações"); **Malaria Atlas Project, tempo até unidade de saúde** (CC BY 4.0; Weiss et al., Nature Medicine, 2020); **WorldPop R2025A** (CC BY 4.0; Bondarenko et al., 2025). O **ERA5-Land**, usado apenas para conferir a chuva, provém do Copernicus Climate Change Service (Muñoz-Sabater et al., 2021, doi:10.5194/essd-13-4349-2021): contém informações modificadas do serviço, 2026, e nem a Comissão Europeia nem o ECMWF respondem pelo uso dado a elas.

## Arquivos

`01_brutos/` — tabelas exportadas pelo Earth Engine (CSV). `02_tratados/` — bases no formato id_municipio × ano (e × mês).

| Base tratada | Conteúdo | Anos | Cobertura |
|---|---|---|---|
| gee_fogo_agua_anual.csv | Área queimada e superfície de água anuais (km² e % do território); área queimada MODIS para verificação | 1985–2025 (MODIS: 2001–2025) | 141 municípios |
| gee_agua_mensal_pn13.csv | Área com água em cada mês | 1985–2025, 12 meses | PN-13 |
| gee_pulso_inundacao_pn13.csv | Por ano: maior e menor área mensal com água (cheia e seca), meses em que ocorrem e amplitude | 1985–2025 | PN-13 |
| gee_uso_terra_anual.csv | Pastagem, lavoura, soja, vegetação nativa e mosaico de usos | 1985–2025 | 141 municípios |
| gee_vigor_pastagem.csv | Pastagem por nível de vigor vegetativo | 2000–2025 | 141 municípios |
| gee_mineracao_anual.csv | Área de mineração: garimpo, industrial e em processos de ouro | 1985–2025 | 141 municípios |
| gee_fogo_cobertura_anual.csv | Área queimada em vegetação nativa, pastagem e lavoura | 1985–2025 | 141 municípios |
| gee_fogo_recorrencia.csv | Território queimado em um, três e dez ou mais anos | acumulado 1985–2025 | 141 municípios |
| gee_chuva_mensal.csv, gee_chuva_anual.csv | Chuva do mês e do ano, média de 1991–2020 e desvio | 1981–2025 | 141 municípios |
| gee_chuva_conferencia_pn13.csv | Chuva anual do recorte em três fontes (CHIRPS v3, CHIRPS v2 e ERA5-Land), por `conferir_chuva.py` | 1981–2025 | PN-13 |
| gee_corpos_agua_anual.csv | Superfície de água em corpos naturais, hidrelétricas, reservatórios e aquicultura | 1985–2025 | 141 municípios |
| gee_luzes_noturnas.csv | Radiância noturna e área iluminada | 2013–2025 | 141 municípios |
| gee_luzes_conferencia.csv | Luz noturna total por grupo: compostos anuais e mediana dos mensais, por `conferir_luzes.py` | 2014–2025 | PN-13 e demais municípios |
| gee_pm25_anual.csv | PM2,5 junto ao solo, média do ano | 1998–2022 | 141 municípios |
| gee_pm25_conferencia_pn13.csv | PM2,5 do recorte em três fontes (satélite, MERRA-2 e CAMS), por `conferir_pm25.py` | 1998–2025 | PN-13 |
| gee_tempo_saude.csv | Tempo de viagem até unidade de saúde e população a mais de 30 e 60 minutos | 2019 | 141 municípios |
| dicionario_gee.csv | Descrição de cada variável | — | — |

Na pasta principal, além dos scripts, encontra-se `sedes_municipais_mt.csv`, com as coordenadas das 141 sedes e o número de unidades de saúde do CNES em 2023, entrada do cálculo do tempo de viagem.

## Ressalvas

- **Água anual e bioma.** O MapBiomas adota limiares diferentes por bioma: no Pantanal, conta como água o pixel com água em pelo menos 1 mês do ano; no Cerrado e na Amazônia, em pelo menos 6 meses. A superfície de água dos municípios pantaneiros corresponde, portanto, à área alagada no ano e não se compara diretamente à dos municípios fora do Pantanal.
- **Meses nublados.** Os mapas mensais de água preenchem lacunas de nuvem com informação dos meses e anos vizinhos (documento de método da Coleção 5, seção 3.2); nos meses mais chuvosos, o valor depende mais desse preenchimento.
- **Coleções.** As séries usam uma única coleção de cada produto do início ao fim. Não devem ser misturadas com números de coleções anteriores (por exemplo, a Coleção de uso da terra até 2021 usada na Fase I).
- **Escala.** Os valores servem para comparar municípios e anos; não se prestam à avaliação de imóveis rurais individuais.
- **Fogo.** A área queimada mede a extensão atingida pelo fogo no ano, e não o número de focos de calor; as duas medidas respondem a perguntas distintas e podem divergir.

- **Modelos e resolução.** PM2,5 e tempo de viagem são estimativas de modelo, e não medições. A estimativa de PM2,5 é distribuída em grade de 1 km, mas parte das informações que a compõem tem resolução menor, de modo que diferenças pequenas entre municípios vizinhos não devem ser interpretadas; Mato Grosso dispõe de poucas estações para a calibração. O tempo de viagem não considera porte, especialidade ou funcionamento das unidades, nem a interrupção de estradas nas cheias. Unidades rurais ausentes do mapa original continuam ausentes, de modo que o tempo pode estar superestimado fora das sedes.
- **Chuva.** CHIRPS v3, CHIRPS v2 e ERA5-Land concordam quanto ao ano mais seco no Pantanal Norte (2020) e à chuva abaixo da média em 2019–2025 (de 18% a 28%), mas divergem quanto à redução entre 1985–1994 e 2016–2025 (10%, 19% e 28%). A correlação entre chuva e superfície de água (0,62) decorre da tendência comum: sem ela, é de 0,16, sem significância estatística.
- **Vigor da pastagem.** O vigor vegetativo é um indício de degradação, e não a sua medida em campo.
- **Luzes noturnas.** O produto mudou de versão em 2022 (V2.1 para V2.2). A continuidade foi conferida com a mediana dos compostos mensais: a razão entre as duas séries em 2022 fica no intervalo de 2014–2021 tanto no PN-13 (1,19; intervalo de 1,18 a 1,27) quanto nos demais municípios (1,26; de 1,20 a 1,35). O aumento de 2014 a 2025 é de 101% (compostos anuais) e 84% (mediana mensal) no PN-13, e de 154% e 140% nos demais. Entre 2022 e 2023 a luz dos demais municípios cresceu cerca de 25% nas duas séries, no período em que o programa estadual MT Iluminado trocou a iluminação pública por LED; parte do aumento pode decorrer dessa troca, e não de expansão econômica.
- **PM2,5.** Na média do PN-13, a estimativa por satélite e a MERRA-2 têm correlação anual de 0,93 (1998–2022). A MERRA-2 foi amostrada em dois horários por dia; em setembro de 2020, essa amostra supera em 6% a média das 24 horas. O CAMS acompanha os anos críticos (r = 0,90), mas fica abaixo das outras duas fontes desde 2021.
- **Mineração.** O mapa não informa se a atividade é autorizada.

## Uso no projeto

Os indicadores entram no Observatório DSIP-MT (https://daniellindomar.github.io/dsip-mt/) nas dimensões D1, D3 e D4, identificados pelo selo "GEE". As séries mensais do PN-13 são apresentadas na página D4, na seção sobre água e fogo, e servem também ao planejamento do trabalho de campo (calendário de cheia e seca).
