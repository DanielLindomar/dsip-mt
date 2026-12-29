# Dados complementares — Observatório Setorial Territorial do Sebrae (OST)

Coleta em 30/09/2026 para os 141 municípios de Mato Grosso (Projeto DSIP-MT).

## Origem

- Plataforma: Observatório Setorial Territorial do Sebrae — https://observatorio.sebrae.com.br/ (desenvolvido pela Datawheel).
- Acesso: API pública Tesseract OLAP do OST (`https://apiv2-observatorio.sebrae.com.br/tesseract/`), filtro `State:51` (Mato Grosso).
- A chave `id_municipio` é o código IBGE de 7 dígitos, igual à das bases tratadas do projeto. Os indicadores por habitante usam a população do IBGE (`d3_demografico.csv`) do mesmo ano ou, na falta deste, do ano vizinho.

## Termos de uso

O OST declara "Todos os direitos reservados" e não publica licença de reuso. Os dados abaixo vêm, em sua maioria, de fontes oficiais públicas (ANATEL, MTur, Receita Federal, PNCP, MJSP/Sinesp e IBGE), republicadas pelo OST. As condições de uso são as seguintes:

- **Fontes oficiais públicas:** podem ser usadas e redistribuídas com citação da fonte original e da forma de acesso ("via Observatório Sebrae").
- **ISDEL** (índice calculado pelo próprio Sebrae): o site exibe apenas o valor mais recente de cada município, com a citação "© Sebrae". A base não é distribuída, pois a redistribuição depende de autorização do Sebrae.

## Arquivos

Bases no formato id_municipio × ano.

| Base tratada | Fonte original | Anos | Cobertura MT / PN-13 | Observação |
|---|---|---|---|---|
| sebrae_conectividade.csv | ANATEL — Índice Brasileiro de Conectividade (IBC) e componentes | 2021–2024 | 141 / 13 | IBC de 0 a 100 |
| sebrae_turismo_cadastur.csv | MTur — CadasTur (prestadores de serviços turísticos) | 2017–2026 | 132 / 12 | Prestadores, contados uma só vez no ano; 2026 parcial |
| sebrae_turismo_mapa.csv | MTur — Mapa do Turismo Brasileiro (economia do turismo) | 2016–2019 | 141 / 13 | Empregos e estabelecimentos do turismo, visitas estimadas, arrecadação; região turística e cluster (A–E) |
| sebrae_turismo_categorizacao.csv | MTur — categorização dos municípios turísticos | retrato | 59 / 7 | Categoria e 10 índices |
| sebrae_empresas_ativas.csv | Receita Federal — CNPJ (situação "Ativa") | retrato em 30/09/2026 | 141 / 13 | Por porte (MEI, ME, EPP, demais) e grande setor |
| sebrae_aberturas_empresas.csv | Receita Federal — CNPJ (data de início de atividade) | 2000–2026 | 141 / 13 | Todas as situações cadastrais atuais; 2026 parcial (até set.) |
| sebrae_compras_publicas.csv | PNCP — compras públicas homologadas (comprador no município) | 2023–2026 | 27 / 2 | Cobertura de poucos municípios; não serve à comparação |
| sebrae_homicidios.csv | MJSP — Sinesp (homicídios) | 2018–2022 | 141 / 13 | Taxa por 100 mil hab. calculada com a população do IBGE. Traz todas as contagens, inclusive as de um a quatro casos, por se tratar de estatística policial já pública |
| sebrae_censo_ocupacao.csv | IBGE — Censo 2022 (condição de ocupação) | 2022 | 141 / 13 | Taxas de desocupação e de participação |

**CadasTur.** O número de trimestres informados na fonte varia de um a quatro por ano, e o ano com mais trimestres pode reunir mais prestadores. O total anual de leitos e de unidades habitacionais é, na fonte, a soma das posições trimestrais; como não equivale à capacidade de hospedagem, essas variáveis não constam da base.

**Temas sem base.** Os dados da agricultura familiar (MDA — CAF) estavam indisponíveis na fonte na data da coleta. A média municipal do ENEM não consta das bases porque sua escala muda a partir de 2020 (de cerca de 500 para cerca de 330 pontos), o que impede a leitura da série. O índice de complexidade econômica não tem recorte municipal.

## Uso no projeto

Os indicadores selecionados entram no Observatório DSIP-MT (https://daniellindomar.github.io/dsip-mt/) nas dimensões D1 (empresas, ISDEL), D2 (turismo), D3 (homicídios, ocupação) e D5 (conectividade), identificados como "OST" e com a fonte original na nota.
