"""
coletar_gee.py — Área queimada e superfície de água (MapBiomas) por município de Mato Grosso,
calculadas no Google Earth Engine. Projeto DSIP-MT, piloto de dezembro de 2026.

Etapas (rodar nesta ordem, a partir de qualquer pasta):
  python coletar_gee.py teste    # só Poconé: mede o custo (EECU) e confere o cálculo
  python coletar_gee.py enviar   # envia as três exportações (anual 141 mun., mensal PN-13, MODIS)
  python coletar_gee.py aguardar # acompanha as tarefas até terminarem e registra o custo
  python coletar_gee.py baixar   # baixa os CSV exportados (Google Drive) para 01_brutos/
  python coletar_gee.py tratar   # gera 02_tratados/ e o dicionário

Opções: --projeto (padrão dsip-mt).
Requisitos: earthengine-api, geopandas, pandas; login feito com `earthengine authenticate`.
As exportações vão para a pasta DSIP-MT_GEE_exportacoes do Google Drive da conta autenticada.
"""
import argparse
import datetime as dt
import io
import json
import os
import sys
import time
import warnings

import ee
import geopandas as gpd
import pandas as pd

warnings.filterwarnings("ignore", message=".*restricted mode.*")

AQUI = os.path.dirname(os.path.abspath(__file__))
PROJETO = os.path.abspath(os.path.join(AQUI, "..", "..", ".."))
MALHA = os.path.join(PROJETO, "07_Entrega_Fase_I", "01_Bases_Brutas", "dados_coletados", "shapefiles", "municipios_mt.gpkg")
MUN_REF = os.path.join(PROJETO, "07_Entrega_Fase_I", "02_Bases_Tratadas", "painel_mestre", "municipios_ref.csv")
BRUTOS = os.path.join(AQUI, "01_brutos")
TRATADOS = os.path.join(AQUI, "02_tratados")
TAREFAS = os.path.join(AQUI, "tarefas.json")
PROVENIENCIA = os.path.join(AQUI, "proveniencia_gee.json")
PASTA_DRIVE = "DSIP-MT_GEE_exportacoes"

MB = "projects/mapbiomas-public/assets/brazil"
FOGO = f"{MB}/fire/collection5_1/mapbiomas_fire_collection51_annual_burned_v1"
AGUA = f"{MB}/water/collection5/mapbiomas_brazil_collection5_water_annual_v4"
AGUA_MENSAL = f"{MB}/water/collection5/mapbiomas_brazil_collection5_water_monthly_v4"
MODIS = "MODIS/061/MCD64A1"
ANOS = list(range(1985, 2026))          # MapBiomas Água col. 5 e Fogo col. 5.1: 1985–2025
ANOS_MODIS = list(range(2001, 2026))    # MCD64A1 começa em nov./2000
POCONE = 5106505
TILE_SCALE = 4


# ---------------------------------------------------------------------------
def iniciar(projeto):
    ee.Initialize(project=projeto)


def municipios():
    """Malha do IBGE usada na Fase I (141 municípios), com o grupo PN-13."""
    g = gpd.read_file(MALHA).to_crs(4326)
    g["id_municipio"] = g["code_muni"].astype(int)
    ref = pd.read_csv(MUN_REF, encoding="utf-8")
    ref["id_municipio"] = ref["id_municipio"].astype(int)
    g = g.merge(ref[["id_municipio", "grupo"]], on="id_municipio", how="left")
    g["pn13"] = (g["grupo"] == "pantanal_norte").astype(int)
    assert len(g) == 141 and g["pn13"].sum() == 13, "malha ou lista do PN-13 inesperada"
    return g[["id_municipio", "name_muni", "pn13", "geometry"]].rename(columns={"name_muni": "municipio"})


def para_ee(g):
    """GeoDataFrame -> ee.FeatureCollection, com arestas planas (como no SIG), sem simplificar."""
    feats = []
    for _, r in g.iterrows():
        geom = ee.Geometry(r.geometry.__geo_interface__, "EPSG:4326", False)
        feats.append(ee.Feature(geom, {"id_municipio": int(r.id_municipio), "municipio": r.municipio, "pn13": int(r.pn13)}))
    return ee.FeatureCollection(feats)


def grade_mapbiomas():
    """Grade de 30 m comum às camadas do MapBiomas (conferida: Água anual, Água mensal e Fogo alinhadas)."""
    p = ee.Image(AGUA).select(0).projection().getInfo()
    return p["crs"], p["transform"]


def imagem_anual(anos):
    area = ee.Image.pixelArea().divide(1e6)  # km² de cada pixel
    fogo, agua = ee.Image(FOGO), ee.Image(AGUA)
    bandas = [area.rename("area_km2")]
    for a in anos:
        bandas.append(fogo.select(f"burned_area_{a}").unmask(0).eq(1).multiply(area).rename(f"fogo_{a}"))
        bandas.append(agua.select(f"classification_{a}").unmask(0).eq(1).multiply(area).rename(f"agua_{a}"))
    return ee.Image.cat(bandas)


def tabela_anual(fc, crs, transform, anos=ANOS):
    return imagem_anual(anos).reduceRegions(
        collection=fc, reducer=ee.Reducer.sum(), crs=crs, crsTransform=transform, tileScale=TILE_SCALE
    ).map(lambda f: f.setGeometry(None))


def tabela_mensal(fc, crs, transform, anos=ANOS):
    area = ee.Image.pixelArea().divide(1e6)
    col = ee.ImageCollection(AGUA_MENSAL).filter(ee.Filter.inList("year", anos))

    def por_mes(img):
        im = img.select("water_monthly").unmask(0).gt(0).multiply(area)
        red = im.reduceRegions(collection=fc, reducer=ee.Reducer.sum().setOutputs(["agua_km2"]),
                               crs=crs, crsTransform=transform, tileScale=TILE_SCALE)
        return red.map(lambda f: f.set({"ano": img.get("year"), "mes": img.get("month")}).setGeometry(None))

    return col.map(por_mes).flatten()


def tabela_modis(fc, anos=ANOS_MODIS):
    """Verificação independente: área queimada anual do MODIS MCD64A1 (500 m)."""
    area = ee.Image.pixelArea().divide(1e6)
    col = ee.ImageCollection(MODIS).select("BurnDate")
    bandas = []
    for a in anos:
        q = col.filterDate(f"{a}-01-01", f"{a + 1}-01-01").max().unmask(0).gt(0)
        bandas.append(q.multiply(area).rename(f"modis_{a}"))
    proj = col.first().projection()
    return ee.Image.cat(bandas).reduceRegions(
        collection=fc, reducer=ee.Reducer.sum(), crs=proj, scale=463.3127165279165, tileScale=TILE_SCALE
    ).map(lambda f: f.setGeometry(None))


def exportar(tab, nome, colunas):
    t = ee.batch.Export.table.toDrive(collection=tab, description=nome, folder=PASTA_DRIVE,
                                      fileNamePrefix=nome, fileFormat="CSV", selectors=colunas)
    t.start()
    print(f"  tarefa {nome}: {t.id}")
    return {"nome": nome, "id": t.id, "enviada": dt.datetime.now().isoformat(timespec="seconds")}


# ---------------------------------------------------------------------------
def ler_json(f, padrao):
    return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else padrao


def gravar_json(obj, f):
    with open(f, "w", encoding="utf-8") as h:
        json.dump(obj, h, ensure_ascii=False, indent=1)


def proveniencia_base(projeto, crs, transform):
    info = ee.Dictionary({
        "fogo": ee.Image(FOGO).get("system:version"),
        "agua": ee.Image(AGUA).get("system:version"),
        "agua_mensal_n": ee.ImageCollection(AGUA_MENSAL).size(),
        "modis_n": ee.ImageCollection(MODIS).size(),
    }).getInfo()
    return {
        "projeto_gee": projeto,
        "data_execucao": dt.date.today().isoformat(),
        "earthengine_api": ee.__version__,
        "malha": "IBGE (geobr), arquivo municipios_mt.gpkg da Fase I; 141 municípios; arestas planas em EPSG:4326; sem simplificação",
        "ativos": {
            FOGO: {"system:version": info["fogo"], "bandas": "burned_area_AAAA (1 = queimado)", "uso": "área queimada anual"},
            AGUA: {"system:version": info["agua"], "bandas": "classification_AAAA (1 = água)", "uso": "superfície de água anual"},
            AGUA_MENSAL: {"imagens": info["agua_mensal_n"], "banda": "water_monthly (>0 = água no mês)", "uso": "água mês a mês, PN-13"},
            MODIS: {"imagens": info["modis_n"], "banda": "BurnDate (>0 = queimado)", "uso": "verificação independente da área queimada"},
        },
        "calculo": {
            "area": "ee.Image.pixelArea() em km², somada por município (redutor sum, ponderado pela fração do pixel na borda)",
            "mapbiomas": {"crs": crs, "crsTransform": transform, "tileScale": TILE_SCALE, "bestEffort": False},
            "modis": {"crs": "projeção nativa SR-ORG:6974", "scale": 463.3127165279165, "tileScale": TILE_SCALE},
            "anos_mapbiomas": [ANOS[0], ANOS[-1]],
            "anos_modis": [ANOS_MODIS[0], ANOS_MODIS[-1]],
        },
        "tarefas": [],
    }


# ---------------------------------------------------------------------------
def etapa_teste(projeto):
    """Poconé, um ano por camada, de forma interativa; e uma exportação curta para medir o custo."""
    iniciar(projeto)
    crs, tr = grade_mapbiomas()
    g = municipios()
    p = para_ee(g[g.id_municipio == POCONE])
    r = imagem_anual([2020]).reduceRegion(ee.Reducer.sum(), p.geometry(), crs=crs, crsTransform=tr,
                                          maxPixels=1e9, tileScale=TILE_SCALE).getInfo()
    area_ibge = g[g.id_municipio == POCONE].to_crs(5880).area.iloc[0] / 1e6
    print(f"Poconé 2020: área (pixels) {r['area_km2']:.1f} km² | área IBGE (EPSG:5880) {area_ibge:.1f} km²")
    print(f"             queimada {r['fogo_2020']:.1f} km² | água {r['agua_2020']:.1f} km²")
    reg = exportar(tabela_anual(p, crs, tr), "teste_pocone_anual", ["id_municipio", "municipio", "area_km2"]
                   + [f"{c}_{a}" for a in ANOS for c in ("fogo", "agua")])
    tar = ler_json(TAREFAS, [])
    tar.append(reg | {"teste": True})
    gravar_json(tar, TAREFAS)


def etapa_enviar(projeto):
    iniciar(projeto)
    crs, tr = grade_mapbiomas()
    g = municipios()
    fc = para_ee(g)
    fc13 = para_ee(g[g.pn13 == 1])
    prov = proveniencia_base(projeto, crs, tr)
    regs = [
        exportar(tabela_anual(fc, crs, tr), "gee_mapbiomas_anual_mt",
                 ["id_municipio", "municipio", "pn13", "area_km2"] + [f"{c}_{a}" for a in ANOS for c in ("fogo", "agua")]),
        exportar(tabela_mensal(fc13, crs, tr), "gee_mapbiomas_agua_mensal_pn13",
                 ["id_municipio", "municipio", "ano", "mes", "agua_km2"]),
        exportar(tabela_modis(fc), "gee_modis_queimada_anual_mt",
                 ["id_municipio", "municipio", "pn13"] + [f"modis_{a}" for a in ANOS_MODIS]),
    ]
    prov["tarefas"] = regs
    gravar_json(prov, PROVENIENCIA)
    gravar_json(ler_json(TAREFAS, []) + regs, TAREFAS)


def etapa_aguardar(projeto, intervalo=60, limite_horas=3.0):
    iniciar(projeto)
    tar = ler_json(TAREFAS, [])
    pend = [t for t in tar if t.get("estado") not in ("SUCCEEDED", "COMPLETED", "FAILED", "CANCELLED")]
    t0 = time.time()
    while pend:
        if time.time() - t0 > limite_horas * 3600:
            print(f"Limite de {limite_horas} h atingido; tarefas ainda pendentes: {[t['nome'] for t in pend]}", flush=True)
            sys.exit(2)
        for t in pend:
            op = ee.data.getOperation(f"projects/{projeto}/operations/{t['id']}")
            md = op.get("metadata", {})
            t["estado"] = md.get("state")
            t["eecu_segundos"] = md.get("batchEecuUsageSeconds")
            if op.get("done"):
                t["fim"] = md.get("endTime")
                if "error" in op:
                    t["estado"] = "FAILED"
                    t["erro"] = op["error"].get("message")
        gravar_json(tar, TAREFAS)
        resumo = " | ".join(f"{t['nome']}: {t['estado']} ({t.get('eecu_segundos') or 0:.0f} EECU-s)" for t in tar)
        print(dt.datetime.now().strftime("%H:%M:%S"), resumo, flush=True)
        pend = [t for t in tar if t.get("estado") not in ("SUCCEEDED", "COMPLETED", "FAILED", "CANCELLED")]
        if pend:
            time.sleep(intervalo)
    prov = ler_json(PROVENIENCIA, None)
    if prov:
        ids = {t["id"]: t for t in tar}
        prov["tarefas"] = [ids.get(t["id"], t) for t in prov["tarefas"]]
        gravar_json(prov, PROVENIENCIA)


def sessao_drive():
    import google.auth.transport.requests
    import google.oauth2.credentials
    d = json.load(open(os.path.expanduser("~/.config/earthengine/credentials")))
    cred = google.oauth2.credentials.Credentials(
        None, refresh_token=d["refresh_token"], token_uri="https://oauth2.googleapis.com/token",
        client_id=ee.oauth.CLIENT_ID, client_secret=ee.oauth.CLIENT_SECRET, scopes=d.get("scopes"))
    return google.auth.transport.requests.AuthorizedSession(cred)


def etapa_baixar(_projeto):
    os.makedirs(BRUTOS, exist_ok=True)
    s = sessao_drive()
    # só a pasta das exportações: a pasta do projeto também é sincronizada com o Drive e tem arquivos de mesmo nome
    r = s.get("https://www.googleapis.com/drive/v3/files", params={
        "q": f"name = '{PASTA_DRIVE}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false", "fields": "files(id)"})
    r.raise_for_status()
    pastas = " or ".join(f"'{x['id']}' in parents" for x in r.json()["files"])
    for t in ler_json(TAREFAS, []):
        if t.get("estado") not in ("SUCCEEDED", "COMPLETED"):
            continue
        q = f"name = '{t['nome']}.csv' and ({pastas}) and trashed = false"
        r = s.get("https://www.googleapis.com/drive/v3/files",
                  params={"q": q, "orderBy": "modifiedTime desc", "fields": "files(id,name,modifiedTime,size)"})
        r.raise_for_status()
        fs = r.json().get("files", [])
        if not fs:
            print(f"  {t['nome']}.csv ainda não está no Drive")
            continue
        c = s.get(f"https://www.googleapis.com/drive/v3/files/{fs[0]['id']}", params={"alt": "media"})
        c.raise_for_status()
        destino = os.path.join(BRUTOS, f"{t['nome']}.csv")
        with open(destino, "wb") as h:
            h.write(c.content)
        print(f"  {t['nome']}.csv: {len(c.content):,} bytes (Drive, {fs[0]['modifiedTime']})")


def nomes_oficiais(df):
    """Troca os nomes da malha (geobr) pelos do painel mestre da Fase I, usados no site."""
    ref = pd.read_csv(MUN_REF, encoding="utf-8")
    mapa = dict(zip(ref["id_municipio"].astype(int), ref["municipio"]))
    df = df.copy()
    df["municipio"] = df["id_municipio"].astype(int).map(mapa).fillna(df["municipio"])
    return df


def etapa_tratar(_projeto):
    os.makedirs(TRATADOS, exist_ok=True)
    a = nomes_oficiais(pd.read_csv(os.path.join(BRUTOS, "gee_mapbiomas_anual_mt.csv"), encoding="utf-8"))
    assert len(a) == 141, len(a)
    longo = a.melt(id_vars=["id_municipio", "municipio", "pn13", "area_km2"], var_name="var", value_name="km2")
    longo[["camada", "ano"]] = longo["var"].str.split("_", expand=True)
    longo["ano"] = longo["ano"].astype(int)
    anual = longo.pivot_table(index=["id_municipio", "municipio", "pn13", "area_km2", "ano"], columns="camada",
                              values="km2").reset_index()
    anual = anual.rename(columns={"area_km2": "area_municipio_km2", "fogo": "area_queimada_km2", "agua": "superficie_agua_km2"})
    anual["area_queimada_pct"] = 100 * anual["area_queimada_km2"] / anual["area_municipio_km2"]
    anual["superficie_agua_pct"] = 100 * anual["superficie_agua_km2"] / anual["area_municipio_km2"]

    md = pd.read_csv(os.path.join(BRUTOS, "gee_modis_queimada_anual_mt.csv"), encoding="utf-8")
    md = md.melt(id_vars=["id_municipio", "municipio", "pn13"], var_name="var", value_name="modis_area_queimada_km2")
    md["ano"] = md["var"].str.replace("modis_", "").astype(int)
    anual = anual.merge(md[["id_municipio", "ano", "modis_area_queimada_km2"]], on=["id_municipio", "ano"], how="left")
    cols = ["id_municipio", "municipio", "pn13", "ano", "area_municipio_km2", "area_queimada_km2", "area_queimada_pct",
            "superficie_agua_km2", "superficie_agua_pct", "modis_area_queimada_km2"]
    anual = anual[cols].sort_values(["id_municipio", "ano"])
    for c in cols[4:]:
        anual[c] = anual[c].round(4)
    anual.to_csv(os.path.join(TRATADOS, "gee_fogo_agua_anual.csv"), index=False, encoding="utf-8")

    m = nomes_oficiais(pd.read_csv(os.path.join(BRUTOS, "gee_mapbiomas_agua_mensal_pn13.csv"), encoding="utf-8"))
    m["mes"] = m["mes"].astype(int)
    m = m.merge(anual[["id_municipio", "ano", "area_municipio_km2"]].drop_duplicates(), on=["id_municipio", "ano"], how="left")
    m["agua_pct"] = 100 * m["agua_km2"] / m["area_municipio_km2"]
    m = m[["id_municipio", "municipio", "ano", "mes", "agua_km2", "agua_pct"]].sort_values(["id_municipio", "ano", "mes"])
    m[["agua_km2", "agua_pct"]] = m[["agua_km2", "agua_pct"]].round(4)
    m.to_csv(os.path.join(TRATADOS, "gee_agua_mensal_pn13.csv"), index=False, encoding="utf-8")

    def pulso(x):
        imax, imin = x["agua_km2"].idxmax(), x["agua_km2"].idxmin()
        return pd.Series({"agua_max_mes_km2": x.loc[imax, "agua_km2"], "mes_max": int(x.loc[imax, "mes"]),
                          "agua_min_mes_km2": x.loc[imin, "agua_km2"], "mes_min": int(x.loc[imin, "mes"]),
                          "amplitude_km2": x.loc[imax, "agua_km2"] - x.loc[imin, "agua_km2"]})
    p = m.groupby(["id_municipio", "municipio", "ano"]).apply(pulso, include_groups=False).reset_index()
    for c in ("agua_max_mes_km2", "agua_min_mes_km2", "amplitude_km2"):
        p[c] = p[c].round(4)
    p.to_csv(os.path.join(TRATADOS, "gee_pulso_inundacao_pn13.csv"), index=False, encoding="utf-8")

    dic = [
        ("gee_fogo_agua_anual.csv", "area_municipio_km2", "Área do município somada pixel a pixel na grade de 30 m do MapBiomas", "km²", "Cálculo próprio (Earth Engine)"),
        ("gee_fogo_agua_anual.csv", "area_queimada_km2", "Área queimada no ano", "km²", "MapBiomas Fogo, Coleção 5.1"),
        ("gee_fogo_agua_anual.csv", "area_queimada_pct", "Área queimada no ano sobre a área do município", "%", "MapBiomas Fogo, Coleção 5.1"),
        ("gee_fogo_agua_anual.csv", "superficie_agua_km2", "Superfície de água anual (no Pantanal, água em pelo menos 1 mês; nos demais biomas, em pelo menos 6 meses)", "km²", "MapBiomas Água, Coleção 5"),
        ("gee_fogo_agua_anual.csv", "superficie_agua_pct", "Superfície de água anual sobre a área do município", "%", "MapBiomas Água, Coleção 5"),
        ("gee_fogo_agua_anual.csv", "modis_area_queimada_km2", "Área queimada no ano segundo o MODIS (500 m), usada só para verificação", "km²", "NASA MODIS MCD64A1 v6.1"),
        ("gee_agua_mensal_pn13.csv", "agua_km2", "Área com água no mês (PN-13)", "km²", "MapBiomas Água, Coleção 5 (mensal)"),
        ("gee_agua_mensal_pn13.csv", "agua_pct", "Área com água no mês sobre a área do município", "%", "MapBiomas Água, Coleção 5 (mensal)"),
        ("gee_pulso_inundacao_pn13.csv", "agua_max_mes_km2", "Maior área com água entre os 12 meses do ano (cheia)", "km²", "MapBiomas Água, Coleção 5 (mensal)"),
        ("gee_pulso_inundacao_pn13.csv", "mes_max", "Mês da maior área com água", "mês (1–12)", "MapBiomas Água, Coleção 5 (mensal)"),
        ("gee_pulso_inundacao_pn13.csv", "agua_min_mes_km2", "Menor área com água entre os 12 meses do ano (seca)", "km²", "MapBiomas Água, Coleção 5 (mensal)"),
        ("gee_pulso_inundacao_pn13.csv", "mes_min", "Mês da menor área com água", "mês (1–12)", "MapBiomas Água, Coleção 5 (mensal)"),
        ("gee_pulso_inundacao_pn13.csv", "amplitude_km2", "Diferença entre a cheia e a seca no ano", "km²", "MapBiomas Água, Coleção 5 (mensal)"),
    ]
    pd.DataFrame(dic, columns=["arquivo", "variavel", "descricao", "unidade", "fonte_original"]).to_csv(
        os.path.join(TRATADOS, "dicionario_gee.csv"), index=False, encoding="utf-8")
    print(f"  anual: {len(anual)} linhas | mensal: {len(m)} | pulso: {len(p)}")


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("etapa", choices=["teste", "enviar", "aguardar", "baixar", "tratar"])
    ap.add_argument("--projeto", default="dsip-mt")
    a = ap.parse_args()
    {"teste": etapa_teste, "enviar": etapa_enviar, "aguardar": etapa_aguardar,
     "baixar": etapa_baixar, "tratar": etapa_tratar}[a.etapa](a.projeto)
    sys.exit(0)
