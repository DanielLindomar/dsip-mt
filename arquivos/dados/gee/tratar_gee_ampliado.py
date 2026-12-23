"""
tratar_gee_ampliado.py — Trata e confere a segunda rodada de indicadores do Earth Engine (coletar_gee_ampliado.py).

  python tratar_gee_ampliado.py tratar     # 01_brutos/gee2_*.csv -> 02_tratados/gee_*.csv e dicionario_gee.csv
  python tratar_gee_ampliado.py conferir   # verificações cruzadas; não altera arquivos
Camadas ainda não baixadas são puladas com aviso. Rodar depois de "coletar_gee.py tratar", que regrava o dicionário.
"""
import os
import sys

import pandas as pd

import coletar_gee as c

BR, TR = c.BRUTOS, c.TRATADOS
FASE1 = os.path.abspath(os.path.join(c.AQUI, "..", "..", "..", "07_Entrega_Fase_I"))

# Legenda oficial da Coleção 11 do MapBiomas (códigos por grupo)
NATIVA = [1, 3, 4, 5, 6, 7, 49, 10, 11, 12, 29, 32, 50, 77, 84]
PASTAGEM = [15]
LAVOURA = [18, 19, 39, 20, 40, 62, 41, 36, 46, 47, 35, 48]
NORMAL = (1991, 2020)          # normal climatológica de referência
CHAVE = ["id_municipio", "ano"]


def bruto(nome):
    f = os.path.join(BR, f"gee2_{nome}.csv")
    if not os.path.exists(f):
        print(f"  [pulada] {nome}: arquivo ainda não baixado")
        return None
    return pd.read_csv(f)


def base():
    """Município, marca do PN-13 e área na grade de 30 m, das bases do piloto."""
    a = pd.read_csv(os.path.join(TR, "gee_fogo_agua_anual.csv"), encoding="utf-8")
    return a[["id_municipio", "municipio", "pn13", "area_municipio_km2"]].drop_duplicates("id_municipio")


def grade(anos):
    """Todos os municípios em todos os anos: classe ausente no mapa significa área zero."""
    b = base()
    return b.merge(pd.DataFrame({"ano": list(anos)}), how="cross")


def soma(d, classes, nome):
    return d[d["classe"].isin(classes)].groupby(CHAVE)["area_km2"].sum().rename(nome).reset_index()


def junta(g, partes):
    for p in partes:
        g = g.merge(p, on=CHAVE, how="left")
    novas = [x for x in g.columns if x not in ("id_municipio", "municipio", "pn13", "area_municipio_km2", "ano")]
    g[novas] = g[novas].fillna(0.0)
    return g


def pct(num, den):
    return (100 * num / den).where(den > 0)


def grava(df, arq):
    df = df.sort_values(CHAVE)
    nums = [x for x in df.columns if df[x].dtype == float]
    df[nums] = df[nums].round(4)
    df.to_csv(os.path.join(TR, arq), index=False, encoding="utf-8")
    print(f"  {arq}: {len(df)} linhas, anos {df['ano'].min()}–{df['ano'].max()}, vazios {int(df[nums].isna().sum().sum())}")


def uso():
    d = bruto("uso")
    if d is None:
        return
    g = junta(grade(sorted(d["ano"].unique())), [soma(d, PASTAGEM, "pastagem_km2"), soma(d, LAVOURA, "lavoura_km2"), soma(d, [39], "soja_km2"),
              soma(d, NATIVA, "veg_nativa_km2"), soma(d, [21], "mosaico_usos_km2"), soma(d, [0], "nao_mapeado_km2")])
    for v in ("pastagem", "lavoura", "veg_nativa"):
        g[f"{v}_pct"] = pct(g[f"{v}_km2"], g["area_municipio_km2"])
    grava(g, "gee_uso_terra_anual.csv")


def vigor():
    d = bruto("vigor")
    if d is None:
        return
    g = junta(grade(sorted(d["ano"].unique())), [soma(d, [k], n) for k, n in ((1, "vigor_baixo_km2"), (2, "vigor_medio_km2"), (3, "vigor_alto_km2"))])
    tot = g["vigor_baixo_km2"] + g["vigor_medio_km2"] + g["vigor_alto_km2"]
    g["pastagem_avaliada_km2"] = tot
    g["pastagem_baixo_vigor_pct"] = pct(g["vigor_baixo_km2"], tot)
    g["pastagem_alto_vigor_pct"] = pct(g["vigor_alto_km2"], tot)
    grava(g, "gee_vigor_pastagem.csv")


def mineracao():
    d = bruto("mineracao")
    if d is None:
        return
    # código de 4 dígitos: tipo (1 garimpo, 2 industrial), cobertura (1 solo exposto, 2 revegetação), substância (15 = ouro)
    d = d.assign(tipo=d["classe"] // 1000, sub=d["classe"] % 100)

    def s(m, n):
        return d[m].groupby(CHAVE)["area_km2"].sum().rename(n).reset_index()
    g = junta(grade(c.ANOS), [s(d["classe"] > 0, "mineracao_km2"), s(d["tipo"] == 1, "garimpo_km2"),
                              s(d["tipo"] == 2, "mineracao_industrial_km2"), s(d["sub"] == 15, "mineracao_ouro_km2")])
    grava(g, "gee_mineracao_anual.csv")


def fogo_cobertura():
    d = bruto("fogo_cobertura")
    if d is None:
        return
    d = d.assign(tudo=1)
    tot = d[d["classe"] > 0].groupby(CHAVE)["area_km2"].sum().rename("queimada_total_km2").reset_index()
    g = junta(grade(c.ANOS), [tot, soma(d, NATIVA, "queimada_nativa_km2"), soma(d, PASTAGEM, "queimada_pastagem_km2"),
                              soma(d, LAVOURA, "queimada_lavoura_km2")])
    g["queimada_nativa_pct_territorio"] = pct(g["queimada_nativa_km2"], g["area_municipio_km2"])
    g["queimada_nativa_pct_fogo"] = pct(g["queimada_nativa_km2"], g["queimada_total_km2"])
    grava(g, "gee_fogo_cobertura_anual.csv")


def recorrencia():
    d = bruto("recorrencia")
    if d is None:
        return
    d = d[d["classe"] > 0]

    def s(m, n):
        return d[m].groupby(CHAVE)["area_km2"].sum().rename(n).reset_index()
    g = junta(grade([2025]), [s(d["classe"] >= 1, "queimado_1x_km2"), s(d["classe"] >= 3, "queimado_3x_km2"), s(d["classe"] >= 10, "queimado_10x_km2")])
    for k in ("1x", "3x", "10x"):
        g[f"queimado_{k}_pct"] = pct(g[f"queimado_{k}_km2"], g["area_municipio_km2"])
    grava(g, "gee_fogo_recorrencia.csv")


def chuva():
    d = bruto("chuva_mensal")
    if d is None:
        return
    d["mes"] = d["mes"].astype(int)
    m = base().merge(d, on="id_municipio").drop(columns=["area_municipio_km2"])
    grava(m[["id_municipio", "municipio", "pn13", "ano", "mes", "chuva_mm"]], "gee_chuva_mensal.csv")
    a = d.groupby(CHAVE)["chuva_mm"].agg(chuva_anual_mm="sum", meses="count").reset_index()
    assert (a["meses"] == 12).all(), "ano com menos de 12 meses"
    seca = d[d["mes"].between(5, 9)].groupby(CHAVE)["chuva_mm"].sum().rename("chuva_mai_set_mm").reset_index()
    nor = a[a["ano"].between(*NORMAL)].groupby("id_municipio")["chuva_anual_mm"].mean().rename("chuva_normal_mm").reset_index()
    a = base().merge(a.drop(columns="meses"), on="id_municipio").merge(seca, on=CHAVE).merge(nor, on="id_municipio")
    a["chuva_desvio_pct"] = 100 * (a["chuva_anual_mm"] / a["chuva_normal_mm"] - 1)
    grava(a.drop(columns="area_municipio_km2"), "gee_chuva_anual.csv")


def corpos():
    d = bruto("corpos_agua")
    if d is None:
        return
    g = junta(grade(c.ANOS), [soma(d, [1], "agua_natural_km2"), soma(d, [4], "agua_hidreletrica_km2"),
                              soma(d, [3], "agua_reservatorio_km2"), soma(d, [6], "agua_aquicultura_km2")])
    g["agua_antropica_km2"] = g[["agua_hidreletrica_km2", "agua_reservatorio_km2", "agua_aquicultura_km2"]].sum(axis=1)
    g["agua_antropica_pct"] = pct(g["agua_antropica_km2"], g["agua_antropica_km2"] + g["agua_natural_km2"])
    grava(g, "gee_corpos_agua_anual.csv")


def luzes():
    d = bruto("luzes")
    if d is None:
        return
    d = base().merge(d, on="id_municipio")
    d["luz_media"] = d["luz_soma"] / d["area_km2"]
    d["area_iluminada_pct"] = 100 * d["area_iluminada_km2"] / d["area_km2"]
    grava(d[["id_municipio", "municipio", "pn13", "ano", "luz_soma", "luz_media", "area_iluminada_km2", "area_iluminada_pct"]], "gee_luzes_noturnas.csv")


def pm25():
    # publica-se a estimativa por satélite de 1 km; o CAMS (gee2_pm25.csv) serve só à conferência (conferir_pm25.py)
    d = bruto("pm25_satelite")
    if d is None:
        return
    d = base().merge(d, on="id_municipio").drop(columns="area_municipio_km2")
    grava(d[["id_municipio", "municipio", "pn13", "ano", "pm25_media"]], "gee_pm25_anual.csv")


def saude():
    # o mapa original omite unidades em parte dos municípios: só se publica o tempo corrigido pelas sedes (ver LEIA-ME)
    d, o = bruto("tempo_saude_sedes"), bruto("tempo_saude")
    if d is None or o is None:
        return
    d = base().merge(d, on="id_municipio")
    d["ano"] = 2019
    d["tempo_saude_min"] = d["pop_x_min"] / d["pop_com_tempo"]
    d["pop_mais_30min_pct"] = 100 * d["pop_mais_30"] / d["pop_com_tempo"]
    d["pop_mais_60min_pct"] = 100 * d["pop_mais_60"] / d["pop_com_tempo"]
    d["pop_coberta_pct"] = 100 * d["pop_com_tempo"] / d["pop"]
    d["populacao_modelo"] = d["pop"].astype(float)
    o["tempo_mapa_original_min"] = o["pop_x_min"] / o["pop_com_tempo"]
    d = d.merge(o[["id_municipio", "tempo_mapa_original_min"]], on="id_municipio")
    grava(d[["id_municipio", "municipio", "pn13", "ano", "tempo_saude_min", "pop_mais_30min_pct", "pop_mais_60min_pct", "pop_coberta_pct",
             "populacao_modelo", "tempo_mapa_original_min"]], "gee_tempo_saude.csv")


MB11, F51, A5 = "MapBiomas, Coleção 11", "MapBiomas Fogo, Coleção 5.1", "MapBiomas Água, Coleção 5"
VI, PS, MAP = "NOAA/VIIRS, compostos anuais V2.1 (2013–2021) e V2.2 (2022–2025)", "Universidade de Washington em St. Louis (ACAG), SatPM2.5 V6.GL.02", "Malaria Atlas Project (2019) e WorldPop R2025A (população de 2022)"
CH = "CHIRPS v3 (Climate Hazards Center, UCSB)"
DIC = [
    ("gee_uso_terra_anual.csv", "pastagem_km2", "Área de pastagem (classe 15)", "km²", MB11),
    ("gee_uso_terra_anual.csv", "pastagem_pct", "Pastagem sobre a área do município", "%", MB11),
    ("gee_uso_terra_anual.csv", "lavoura_km2", "Área de lavoura temporária e perene (classe 18 e subclasses)", "km²", MB11),
    ("gee_uso_terra_anual.csv", "lavoura_pct", "Lavoura sobre a área do município", "%", MB11),
    ("gee_uso_terra_anual.csv", "soja_km2", "Área de soja (classe 39)", "km²", MB11),
    ("gee_uso_terra_anual.csv", "veg_nativa_km2", "Vegetação nativa: florestal, savânica, campestre, alagável e afloramento rochoso", "km²", MB11),
    ("gee_uso_terra_anual.csv", "veg_nativa_pct", "Vegetação nativa sobre a área do município", "%", MB11),
    ("gee_uso_terra_anual.csv", "mosaico_usos_km2", "Mosaico de usos: agropecuária sem distinção entre pastagem e lavoura (classe 21)", "km²", MB11),
    ("gee_uso_terra_anual.csv", "nao_mapeado_km2", "Área sem classe no mapa", "km²", MB11),
    ("gee_vigor_pastagem.csv", "vigor_baixo_km2", "Pastagem com baixo vigor vegetativo", "km²", MB11),
    ("gee_vigor_pastagem.csv", "vigor_medio_km2", "Pastagem com médio vigor vegetativo", "km²", MB11),
    ("gee_vigor_pastagem.csv", "vigor_alto_km2", "Pastagem com alto vigor vegetativo", "km²", MB11),
    ("gee_vigor_pastagem.csv", "pastagem_avaliada_km2", "Pastagem com vigor classificado", "km²", MB11),
    ("gee_vigor_pastagem.csv", "pastagem_baixo_vigor_pct", "Pastagem com baixo vigor sobre a pastagem avaliada", "%", MB11),
    ("gee_vigor_pastagem.csv", "pastagem_alto_vigor_pct", "Pastagem com alto vigor sobre a pastagem avaliada", "%", MB11),
    ("gee_mineracao_anual.csv", "mineracao_km2", "Área de mineração (garimpo e industrial, incluída a área em revegetação)", "km²", MB11),
    ("gee_mineracao_anual.csv", "garimpo_km2", "Área de garimpo", "km²", MB11),
    ("gee_mineracao_anual.csv", "mineracao_industrial_km2", "Área de mineração industrial", "km²", MB11),
    ("gee_mineracao_anual.csv", "mineracao_ouro_km2", "Área de mineração em processos minerários de ouro", "km²", MB11 + "; ANM/SIGMINE"),
    ("gee_fogo_cobertura_anual.csv", "queimada_total_km2", "Área queimada no ano, todas as classes", "km²", F51),
    ("gee_fogo_cobertura_anual.csv", "queimada_nativa_km2", "Vegetação nativa queimada no ano", "km²", F51),
    ("gee_fogo_cobertura_anual.csv", "queimada_pastagem_km2", "Pastagem queimada no ano", "km²", F51),
    ("gee_fogo_cobertura_anual.csv", "queimada_lavoura_km2", "Lavoura queimada no ano", "km²", F51),
    ("gee_fogo_cobertura_anual.csv", "queimada_nativa_pct_territorio", "Vegetação nativa queimada sobre a área do município", "%", F51),
    ("gee_fogo_cobertura_anual.csv", "queimada_nativa_pct_fogo", "Vegetação nativa sobre o total queimado no ano", "%", F51),
    ("gee_fogo_recorrencia.csv", "queimado_1x_pct", "Território queimado ao menos uma vez, 1985–2025", "%", F51),
    ("gee_fogo_recorrencia.csv", "queimado_3x_pct", "Território queimado em três ou mais anos, 1985–2025", "%", F51),
    ("gee_fogo_recorrencia.csv", "queimado_10x_pct", "Território queimado em dez ou mais anos, 1985–2025", "%", F51),
    ("gee_chuva_mensal.csv", "chuva_mm", "Chuva no mês, média do município", "mm", CH),
    ("gee_chuva_anual.csv", "chuva_anual_mm", "Chuva no ano, média do município", "mm", CH),
    ("gee_chuva_anual.csv", "chuva_mai_set_mm", "Chuva de maio a setembro", "mm", CH),
    ("gee_chuva_anual.csv", "chuva_normal_mm", "Média anual de 1991 a 2020", "mm", CH),
    ("gee_chuva_anual.csv", "chuva_desvio_pct", "Desvio da chuva do ano em relação à média de 1991–2020", "%", CH),
    ("gee_chuva_conferencia_pn13.csv", "chirps_v3_mm", "Chuva no ano, média dos 13 municípios ponderada pela área", "mm", CH),
    ("gee_chuva_conferencia_pn13.csv", "chirps_v2_mm", "Chuva no ano pela versão anterior, média dos 13 municípios ponderada pela área; só para conferência", "mm", "CHIRPS v2 (Climate Hazards Center, UCSB)"),
    ("gee_chuva_conferencia_pn13.csv", "era5_land_mm", "Chuva no ano pela reanálise, média do recorte; só para conferência", "mm", "ERA5-Land (Copernicus/ECMWF)"),
    ("gee_corpos_agua_anual.csv", "agua_natural_km2", "Superfície de água em corpos naturais", "km²", A5),
    ("gee_corpos_agua_anual.csv", "agua_hidreletrica_km2", "Superfície de água em reservatórios de hidrelétricas", "km²", A5),
    ("gee_corpos_agua_anual.csv", "agua_reservatorio_km2", "Superfície de água em outros reservatórios", "km²", A5),
    ("gee_corpos_agua_anual.csv", "agua_aquicultura_km2", "Superfície de água em aquicultura", "km²", A5),
    ("gee_corpos_agua_anual.csv", "agua_antropica_km2", "Superfície de água em corpos antrópicos (hidrelétricas, reservatórios e aquicultura)", "km²", A5),
    ("gee_corpos_agua_anual.csv", "agua_antropica_pct", "Corpos antrópicos sobre a superfície de água", "%", A5),
    ("gee_luzes_noturnas.csv", "luz_soma", "Radiância noturna somada (radiância x área)", "nW/cm²/sr x km²", VI),
    ("gee_luzes_noturnas.csv", "luz_media", "Radiância noturna média do município", "nW/cm²/sr", VI),
    ("gee_luzes_noturnas.csv", "area_iluminada_km2", "Área com luz noturna detectada", "km²", VI),
    ("gee_luzes_noturnas.csv", "area_iluminada_pct", "Área com luz noturna detectada sobre a área do município", "%", VI),
    ("gee_luzes_conferencia.csv", "luz_anual", "Radiância noturna somada por grupo (PN-13 e demais municípios), compostos anuais", "nW/cm²/sr x km²", VI),
    ("gee_luzes_conferencia.csv", "luz_mediana_mensal", "Radiância noturna somada por grupo (PN-13 e demais municípios), mediana dos 12 compostos mensais; só para conferência", "nW/cm²/sr x km²", "NOAA/VIIRS, compostos mensais V1"),
    ("gee_pm25_anual.csv", "pm25_media", "PM2,5 junto ao solo, média do ano e do município (estimativa por satélite calibrada com estações)", "µg/m³", PS),
    ("gee_pm25_conferencia_pn13.csv", "satelite_1km", "PM2,5, média do ano nos 13 municípios, ponderada pela área", "µg/m³", PS),
    ("gee_pm25_conferencia_pn13.csv", "merra2", "PM2,5 pela reanálise, média do ano no recorte; só para conferência", "µg/m³", "MERRA-2 (NASA/GMAO)"),
    ("gee_pm25_conferencia_pn13.csv", "merra2_jul_out", "PM2,5 pela reanálise, média de julho a outubro no recorte; só para conferência", "µg/m³", "MERRA-2 (NASA/GMAO)"),
    ("gee_pm25_conferencia_pn13.csv", "cams", "PM2,5 pelo modelo de previsão, média do ano no recorte; só para conferência", "µg/m³", "ECMWF/CAMS"),
    ("gee_pm25_conferencia_pn13.csv", "cams_jul_out", "PM2,5 pelo modelo de previsão, média de julho a outubro no recorte; só para conferência", "µg/m³", "ECMWF/CAMS"),
    ("gee_tempo_saude.csv", "tempo_saude_min", "Tempo médio de viagem motorizada até a unidade de saúde mais próxima, ponderado pela população (modelo; mapa do MAP completado com as sedes municipais)", "minutos", MAP),
    ("gee_tempo_saude.csv", "pop_mais_30min_pct", "População a mais de 30 minutos da unidade de saúde mais próxima (modelo)", "%", MAP),
    ("gee_tempo_saude.csv", "pop_mais_60min_pct", "População a mais de 60 minutos da unidade de saúde mais próxima (modelo)", "%", MAP),
    ("gee_tempo_saude.csv", "pop_coberta_pct", "População em área com tempo de viagem estimado", "%", MAP),
    ("gee_tempo_saude.csv", "populacao_modelo", "População do município na grade do WorldPop (2022), peso das médias", "pessoas", "WorldPop R2025A"),
    ("gee_tempo_saude.csv", "tempo_mapa_original_min", "Tempo médio pelo mapa original, sem a inclusão das sedes municipais; só para conferência", "minutos", MAP),
]


def tratar():
    for f in (uso, vigor, mineracao, fogo_cobertura, recorrencia, chuva, corpos, luzes, pm25, saude):
        f()
    arq = os.path.join(TR, "dicionario_gee.csv")
    d = pd.read_csv(arq, encoding="utf-8")
    novo = pd.DataFrame(DIC, columns=list(d.columns))
    d = pd.concat([d[~d["arquivo"].isin(novo["arquivo"])], novo], ignore_index=True)
    d = d[d["arquivo"].map(lambda x: x in set(novo["arquivo"]) or os.path.exists(os.path.join(TR, x)))]
    d.to_csv(arq, index=False, encoding="utf-8")
    for a, v in zip(novo["arquivo"], novo["variavel"]):
        f = os.path.join(TR, a)
        if os.path.exists(f):
            assert v in pd.read_csv(f, nrows=1).columns, (a, v)
    print(f"  dicionario_gee.csv: {len(d)} variáveis")


# ---------------------------------------------------------------------------
def ler(arq):
    f = os.path.join(TR, arq)
    return pd.read_csv(f, encoding="utf-8") if os.path.exists(f) else None


def compara(rot, x, y):
    dif = (x - y).abs()
    print(f"  {rot}: n={len(x)} | soma {x.sum():,.1f} x {y.sum():,.1f} | maior diferença {dif.max():.4f} | r={x.corr(y):.4f}")


def conferir():
    p = ler("gee_fogo_agua_anual.csv")
    d = bruto("uso")
    if d is not None:
        t = d.groupby(CHAVE)["area_km2"].sum().rename("t").reset_index().merge(p, on=CHAVE)
        compara("uso: soma das classes x área municipal (km²)", t["t"], t["area_municipio_km2"])
        conhecidas = set(NATIVA + PASTAGEM + LAVOURA + [0, 9, 21, 23, 24, 25, 30, 31, 33, 75, 91])
        print("  uso: classes fora da legenda:", sorted(set(d["classe"]) - conhecidas) or "nenhuma")
    u = ler("gee_uso_terra_anual.csv")
    if u is not None:
        f1 = pd.read_csv(os.path.join(FASE1, "02_Bases_Tratadas", "por_dimensao", "D4_PAM", "d4_uso_terra.csv"), encoding="utf-8")
        m = u.merge(f1[["id_municipio", "ano", "perc_natural", "perc_agropecuaria"]], on=CHAVE)
        compara("vegetação nativa % x Fase I (coleção anterior)", m["veg_nativa_pct"], m["perc_natural"])
        for a in (2000, 2010, 2021):
            x = m[m["ano"] == a]
            print(f"    {a}: média {x['veg_nativa_pct'].mean():.1f} x {x['perc_natural'].mean():.1f}")
        b = pd.read_csv(os.path.join(FASE1, "01_Bases_Brutas", "dados_coletados", "C27_mapbiomas_uso_terra.csv"))
        b = b[b["id_classe"] == 15].rename(columns={"area": "past_f1"})
        m = u.merge(b[["id_municipio", "ano", "past_f1"]], on=CHAVE)
        compara("pastagem km² x Fase I (coleção anterior)", m["pastagem_km2"], m["past_f1"])
    v = ler("gee_vigor_pastagem.csv")
    if v is not None and u is not None:
        m = v.merge(u[CHAVE + ["pastagem_km2"]], on=CHAVE)
        compara("vigor: pastagem avaliada x pastagem do uso (km²)", m["pastagem_avaliada_km2"], m["pastagem_km2"])
    g = ler("gee_mineracao_anual.csv")
    if g is not None and d is not None:
        m = g.merge(soma(d, [30], "c30"), on=CHAVE, how="left").fillna({"c30": 0})
        compara("mineração x classe 30 do uso (km²)", m["mineracao_km2"], m["c30"])
        m["outros"] = m["mineracao_km2"] - m["garimpo_km2"] - m["mineracao_industrial_km2"]
        print(f"    mineração sem tipo: {m['outros'].abs().max():.4f} km²")
    f = ler("gee_fogo_cobertura_anual.csv")
    if f is not None:
        m = f.merge(p[CHAVE + ["area_queimada_km2"]], on=CHAVE)
        compara("queimada por classe x piloto (km²)", m["queimada_total_km2"], m["area_queimada_km2"])
    r = ler("gee_fogo_recorrencia.csv")
    d = bruto("recorrencia")
    if r is not None and d is not None:
        s = d.assign(x=d["classe"] * d["area_km2"]).groupby("id_municipio")["x"].sum().rename("x").reset_index()
        q = p.groupby("id_municipio")["area_queimada_km2"].sum().rename("q").reset_index().merge(s, on="id_municipio")
        compara("recorrência: soma (vezes x área) x soma anual do piloto (km²)", q["x"], q["q"])
    a = ler("gee_corpos_agua_anual.csv")
    if a is not None:
        m = a.merge(p[CHAVE + ["superficie_agua_km2"]], on=CHAVE)
        compara("corpos d'água x superfície de água do piloto (km²)", m["agua_natural_km2"] + m["agua_antropica_km2"], m["superficie_agua_km2"])
        print("    classes:", sorted(bruto("corpos_agua")["classe"].unique()))
    h, h2 = ler("gee_chuva_anual.csv"), bruto("chuva_v2")
    if h is not None and h2 is not None:
        m = h.merge(h2, on=CHAVE)
        compara("chuva v3 x v2 (mm)", m["chuva_anual_mm"], m["chuva_v2_mm"])
        x = m[m["pn13"] == 1].groupby("ano")[["chuva_anual_mm", "chuva_v2_mm"]].mean()
        print(f"    PN-13, média anual: v3 {x['chuva_anual_mm'].mean():.0f} | v2 {x['chuva_v2_mm'].mean():.0f} | r por ano {x.corr().iloc[0, 1]:.3f}")
    z, zm = ler("gee_luzes_noturnas.csv"), bruto("luzes_mensais")
    if z is not None and zm is not None:
        x = z.merge(zm, on=CHAVE)
        t = x.groupby("ano")[["luz_soma", "luz_mensal_soma"]].sum()
        t["razao"] = t["luz_soma"] / t["luz_mensal_soma"]
        print("  luzes, MT: composto anual, média dos mensais e razão entre eles (mudança em 2022 indicaria quebra de versão)")
        print(t.round(3).to_string())
    k = ler("gee_pm25_anual.csv")
    if k is not None:
        print("  PM2,5 por ano, média simples dos municípios (fora e dentro do PN-13); conferência com MERRA-2 e CAMS em conferir_pm25.py")
        print(k.groupby(["ano", "pn13"])["pm25_media"].mean().unstack().round(1).to_string())
    s = ler("gee_tempo_saude.csv")
    if s is not None:
        print("  tempo até saúde: população coberta, mínimo", s["pop_coberta_pct"].min())
        if "tempo_mapa_original_min" in s:
            q = s["tempo_mapa_original_min"] - s["tempo_saude_min"]
            print(f"    correção pelas sedes: {int((q > 5).sum())} municípios com queda acima de 5 min; maior queda {q.max():.0f}; aumento máximo {-q.min():.3f} (esperado ~0)")
        print(s[["tempo_saude_min", "pop_mais_30min_pct", "pop_mais_60min_pct"]].describe().round(1).to_string())


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("tratar", "conferir"):
        sys.exit(__doc__)
    {"tratar": tratar, "conferir": conferir}[sys.argv[1]]()
