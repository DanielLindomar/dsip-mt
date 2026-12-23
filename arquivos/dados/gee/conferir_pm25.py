"""
conferir_pm25.py — Confere o PM2,5 do Pantanal Norte (estimativa por satélite, 1 km) com a reanálise MERRA-2 (NASA) e o CAMS.

  python conferir_pm25.py merra 1998 2005     # consulta o Earth Engine por período e grava 01_brutos/merra2_pn13_<ini>_<fim>.csv
  python conferir_pm25.py juntar              # 02_tratados/gee_pm25_conferencia_pn13.csv (µg/m³ por ano, média do recorte)
MERRA-2: PM2,5 = poeira fina + sal marinho fino + carbono negro + 1,4 x carbono orgânico + 1,375 x sulfato, na média de dois
horários por dia (05h30 e 17h30 UTC), sobre o contorno dos 13 municípios simplificado em 0,02°.
"""
import glob
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

import coletar_gee as c

ATIVO = "NASA/GSFC/MERRA/aer/2"
PESO = {"DUSMASS25": 1.0, "SSSMASS25": 1.0, "BCSMASS": 1.0, "OCSMASS": 1.4, "SO4SMASS": 1.375}
HORAS = (5, 17)


def merra(a0, a1, horas=HORAS, meses=range(1, 13), gravar=True):
    import ee
    c.iniciar("dsip-mt")
    ids = pd.read_csv(os.path.join(c.TRATADOS, "gee_fogo_agua_anual.csv")).query("pn13 == 1")["id_municipio"].unique()
    g = c.municipios()
    u = g[g["id_municipio"].isin(ids)].geometry.simplify(0.02).union_all()
    reg = ee.Geometry(json.loads(json.dumps(u.__geo_interface__)))
    filtro = ee.Filter.Or(*[ee.Filter.calendarRange(h, h, "hour") for h in horas])

    def um(am):
        a, m = am
        d = ee.Date.fromYMD(a, m, 1)
        im = ee.ImageCollection(ATIVO).filterDate(d, d.advance(1, "month")).filter(filtro).select(list(PESO)).mean()
        for tentativa in range(4):
            try:
                v = im.reduceRegion(ee.Reducer.mean(), reg, 20000).getInfo()
                return {"ano": a, "mes": m, "merra2": 1e9 * sum(p * v[b] for b, p in PESO.items())}
            except ee.EEException:
                if tentativa == 3:
                    raise
                time.sleep(10)
    with ThreadPoolExecutor(2) as ex:
        d = pd.DataFrame(ex.map(um, [(a, m) for a in range(a0, a1 + 1) for m in meses]))
    if gravar:
        d.to_csv(os.path.join(c.BRUTOS, f"merra2_pn13_{a0}_{a1}.csv"), index=False)
    print(d.shape[0], "meses", flush=True)
    return d


def juntar():
    m = pd.concat([pd.read_csv(f) for f in glob.glob(os.path.join(c.BRUTOS, "merra2_pn13_*.csv"))]).drop_duplicates(["ano", "mes"])
    assert (m.groupby("ano")["mes"].count() == 12).all()
    area = pd.read_csv(os.path.join(c.TRATADOS, "gee_fogo_agua_anual.csv")).query("pn13 == 1 and ano == 2025").set_index("id_municipio")["area_municipio_km2"]

    def media(arq, col):
        d = pd.read_csv(os.path.join(c.BRUTOS, arq))
        d = d[d["id_municipio"].isin(area.index)]
        return d.groupby("ano").apply(lambda x: np.average(x[col], weights=x["id_municipio"].map(area)))
    t = pd.DataFrame({"satelite_1km": media("gee2_pm25_satelite.csv", "pm25_media"), "merra2": m.groupby("ano")["merra2"].mean(),
                      "merra2_jul_out": m[m["mes"].between(7, 10)].groupby("ano")["merra2"].mean(),
                      "cams": media("gee2_pm25.csv", "pm25_media"), "cams_jul_out": media("gee2_pm25.csv", "pm25_jul_out")})
    t.index.name = "ano"
    t.round(2).to_csv(os.path.join(c.TRATADOS, "gee_pm25_conferencia_pn13.csv"), encoding="utf-8")
    print(t.round(1).to_string())
    print(t.corr().round(2).to_string())


if __name__ == "__main__":
    if sys.argv[1] == "merra":
        merra(int(sys.argv[2]), int(sys.argv[3]))
    else:
        juntar()
