# Observatório DSIP-MT

Site de resultados do Projeto Diretrizes para o Desenvolvimento Sustentável e Inclusivo do Pantanal Matogrossense (DSIP-MT) — Convênio 984799/2025 SUDECO–UNEMAT.

Publicado em: https://daniellindomar.github.io/dsip-mt/

## Como atualizar

1. **Preparar os dados** (lê as bases tratadas da Fase I no Google Drive e grava `dados_site/` e `arquivos/`). Rodar pelo PowerShell, na raiz do repositório:

   ```powershell
   & "C:\Program Files\R\R-4.6.0\bin\Rscript.exe" scripts/01_preparar_dados.R
   & "C:\Program Files\R\R-4.6.0\bin\Rscript.exe" scripts/02_preparar_revisao.R
   python scripts/03_extrair_figuras.py
   & "C:\Program Files\R\R-4.6.0\bin\Rscript.exe" scripts/04_gerar_fichas.R
   python scripts/05_preparar_bibliometria.py
   ```

   A pasta do projeto é lida da variável de ambiente `DSIP_PROJETO` ou, sem ela, da primeira linha de `_local/pasta_do_projeto.txt`, arquivo que fica fora do repositório (`.gitignore`). Nenhum script traz o caminho escrito.

   O script 01 aceita outra pasta de bases, com a mesma estrutura de `02_Bases_Tratadas`, para teste: `$env:DSIP_TRAT = "C:/caminho/da/pasta"`. Sem a variável, usa a pasta oficial. No teste, o script grava a marca `dados_site/BASES_DE_TESTE`, e as páginas só são renderizadas com a mesma variável definida. **Antes de publicar**, rodar o script 01 sem a variável (o que retira a marca) e conferir que `dados_site/BASES_DE_TESTE` não existe.

   O script 05 lê `06_Pesquisa/05_Site_Observatorio/_insumos_bibliometria_ernandes/` (material de Ernandes Sobreira Oliveira Junior, copiado do Drive da coordenação) e grava as figuras de `revisao/bibliometria.qmd` e os arquivos de `arquivos/revisao/bibliometria/`. Os dois PDFs `arquivos/relatorios/Bibliometria_*.pdf` são exportados pelo Word a partir dos `.docx` originais.

2. **Renderizar e conferir localmente:** `quarto preview`

3. **Publicar:** `quarto publish gh-pages` (renderiza e envia o HTML para o ramo `gh-pages`). Com mais de uma conta do GitHub salva no computador, o envio pode falhar com "could not read Username"; o ramo local fica pronto, e basta enviá-lo com `git -c credential.username=<conta> push origin gh-pages`.

4. Registrar a mudança em "Novidades" (`index.qmd`) e fazer commit no ramo `main`.

## Estrutura

| Pasta/arquivo | Conteúdo |
|---|---|
| `scripts/` | Preparação de dados (Drive → repositório) e extração das figuras dos relatórios |
| `dados_site/` | Dados usados na renderização (`indicadores.csv` define os indicadores, os rótulos, as unidades e as notas) |
| `dados_site/regras_series.csv` | Anos exibidos por indicador; gerado da tabela `REGRAS` do script 01 e mostrado na página Dados |
| `dados_site/fontes_publicas.csv` | Texto público de licença, redistribuição e observação de cada fonte (editado à mão) |
| `dados_site/dicionarios_complemento.csv` | Descrição de variáveis que faltam nos dicionários de origem (editado à mão) |
| `dados_site/dicionarios_notas.csv` | Notas acrescentadas à descrição de origem de uma variável, como a do ano parcial (editado à mão) |
| `dados_site/revisao_fontes.csv` | Referência pública de cada fonte do Anexo B, na coluna "Base" da FOFA municipal (editado à mão; o script 02 para se faltar uma fonte) |
| `dados_site/_leiame_sebrae.md`, `_leiame_gee.md` | LEIA-ME públicos dos dados complementares, redigidos para o site; `leiame_origem.csv` guarda o md5 do LEIA-ME de origem |
| `arquivos/` | Downloads publicados: PDFs, bases CSV, dicionários, malha GeoJSON |
| `R/funcoes.R` | Funções compartilhadas (formatação pt-BR, cartões, tabelas, gráficos, mapa) |
| `municipios/_perfil.qmd` | Modelo das 13 páginas de município (as páginas `<slug>.qmd` são geradas pelo script 01) |
| `dimensoes/`, `revisao/`, `dados/`, `biblioteca/` | Demais seções |

## Regras de cálculo

- **Ano de referência:** o mais recente em que o número de municípios do Pantanal Norte com dado alcança ao menos 80% do máximo da série. Medianas, máximos, mínimos, totais e posições usam só os valores desse ano, e o número de municípios que entram em cada mediana aparece ao lado dela.
- **Município sem dado no ano de referência:** mostra o próprio último valor, com o ano dele, sem posição, sem cor e sem comparação com a mediana.
- **Ano parcial não aparece como cheio.** A tabela `REGRAS`, no início do script 01, define o primeiro e o último ano de cada indicador e o motivo. Quando o ano se completar, basta mudar `ano_max`. As bases para *download* mantêm os anos parciais.
- **Ano único:** a coluna `ano_unico` da mesma tabela restringe a um só ano o indicador cuja série não se compara de um ano para outro. Na coluna `ano_col` de `indicadores.csv`, um ano com quatro algarismos vale para a base que não traz coluna de ano.
- **Zero de quem não exportou:** nas exportações, o município sem registro no ano entra com zero (coluna `zero` da mesma tabela).
- **Total do recorte só com Rondonópolis:** o script para se um indicador com soma não tiver Rondonópolis no ano de referência.
- **Texto das páginas D1 a D6:** os números são calculados na renderização, a partir de `arquivos/dados/`. A função `exigir()` interrompe a renderização quando a base deixa de sustentar uma frase; nesse caso, revisar a frase.
- **Posição e empate:** municípios com o mesmo valor ocupam a mesma posição, e o empate em zero aparece como tal, sem colocação (`txt_posicao()`). No percentual de território protegido, que a base arredonda em duas casas, o zero é conferido pela área.
- **Mapa do indicador:** as classes de cor usam só os valores do ano de referência; o município com valor de ano anterior aparece em cinza.
- **IDHM:** 1970 e 1980 ficam fora, por outra metodologia. A edição de 1991 só entra quando a base a traz para os 141 municípios.
- **Área protegida:** a frase sobre a sobreposição entre unidade de conservação e terra indígena é lida da própria base (`frase_sobreposicao()`). O script para se as bases de D2 e D4 divergirem.
- **Rodovias:** o município com 0 km de malha principal mapeada fica sem percentual pavimentado.
- **CadasTur:** os leitos de hospedagem vêm do Ministério do Turismo e usam a posição de um só trimestre. Os leitos e as unidades habitacionais da base do Observatório do Sebrae não são publicados: nela, o valor anual é a soma das posições trimestrais, cujo número varia de um a quatro por ano.
- **Unidade:** o valor em mil reais aparece convertido nas páginas e nas fichas (`unidade_pag()`); os CSV mantêm a unidade da base.
- **Catálogo das bases:** medido pelo script 01 nos arquivos publicados, e não copiado da origem.
- **Notas dos dicionários:** com a coluna `indicador` preenchida, a nota vale enquanto a base tiver anos fora do intervalo de `REGRAS`; ao aumentar `ano_max`, ela sai sozinha. O script para se a variável não existir no dicionário.
- **Agências bancárias:** ESTBAN do Banco Central, posição de dezembro (`D1_PESM/agencias_bancarias_estban.csv`). A tabela do Observatório do Sebrae não é usada nem publicada.

## Regras de conteúdo

O site descreve o dado como ele é, sem a história das revisões e sem anotação interna de trabalho. A tabela de fontes e licenças usa só o texto de `fontes_publicas.csv`; o script para se uma fonte com restrição não tiver texto público e avisa quando faltar o de fonte livre. Os LEIA-ME de origem do Sebrae e do Earth Engine têm anotações de trabalho e não são copiados; se um deles mudar, o script avisa para rever o texto público.

IFDM (FIRJAN) e ISDEL (Sebrae), com `download = 0` em `indicadores.csv`: o site exibe o último valor de cada município, com citação. A série não é gravada em `serie.rds`, nem desenhada em gráfico, nem oferecida para *download*.

Não publicar: textos integrais de artigos de terceiros (PDFs do corpus), campos `abstract`/`keywords` do BibTeX, microdados com informação pessoal, IDs do Google Drive, e as bases do IFDM e do ISDEL (redistribuição depende da FIRJAN e do Sebrae). Mapas com dados de rodovias levam "© OpenStreetMap contributors".

## Observação técnica

`readr` não é usado: a política de Controle de Aplicativos do Windows bloqueia a DLL do pacote `tzdb`. A leitura de CSV usa `data.table::fread`.
