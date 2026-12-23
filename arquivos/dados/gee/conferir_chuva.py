"""
conferir_chuva.py — Confere a chuva do CHIRPS v3 no Pantanal Norte com o CHIRPS v2 e o ERA5-Land (reanálise do ECMWF).

  python conferir_chuva.py era5 1981 1995     # consulta o Earth Engine por período e grava 01_brutos/era5_pn13_<ini>_<fim>.csv
  python conferir_chuva.py juntar             # 02_tratados/gee_chuva_conferencia_pn13.csv (mm por ano, média do recorte)
O ERA5-Land usa o contorno dos 13 municípios simplificado em 0,01°; os dois CHIRPS, a média municipal ponderada pela área.
"""
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

import coletar_gee as c

ATIVO = "ECMWF/ERA5_LAND/MONTHLY_AGGR"


def era5(a0, a1):
    import ee
    c.iniciar("dsip-mt")
    ids = pd.read_csv(os.path.join(c.TRATADOS, "gee_fogo_agua_anual.csv")).query("pn13 == 1")["id_municipio"].unique()
    g = c.municipios()
    g = g[g["id_municipio"].isin(ids)].copy()
    g["geometry"] = g.geometry.simplify(0.01)
    u = ee.Geometry(json.loads(json.dumps(g.union_all().__geo_interface__)))
    ic = ee.ImageCollection(ATIVO).select("total_precipitation_sum")

    def um(a):
        a = ee.Number(a)
        i = ic.filterDate(ee.Date.fromYMD(a, 1, 1), ee.Date.fromYMD(a.add(1), 1, 1))
        v = i.sum().reduceRegion(ee.Reducer.mean(), u, 11132).values().get(0)
        return ee.Feature(None, {"ano": a, "meses": i.size(), "era5_land_mm": ee.Number(v).multiply(1000)})
    fs = ee.FeatureCollection(ee.List.sequence(a0, a1).map(um)).getInfo()["features"]
    d = pd.DataFrame([f["properties"] for f in fs])[["ano", "meses", "era5_land_mm"]]
    assert (d["meses"] == 12).all()
    d.to_csv(os.path.join(c.BRUTOS, f"era5_pn13_{a0}_{a1}.csv"), index=False)
    print(a0, a1, len(d), "anos")


def juntar():
    e = pd.concat([pd.read_csv(f) for f in glob.glob(os.path.join(c.BRUTOS, "era5_pn13_*.csv"))]).drop(columns="meses")
    e["ano"] = e["ano"].astype(int)
    assert e["ano"].is_unique
    h = pd.read_csv(os.path.join(c.TRATADOS, "gee_chuva_anual.csv")).query("pn13 == 1")
    p = pd.read_csv(os.path.join(c.TRATADOS, "gee_fogo_agua_anual.csv"))[["id_municipio", "area_municipio_km2"]].drop_duplicates()
    h = h.merge(p, on="id_municipio").merge(pd.read_csv(os.path.join(c.BRUTOS, "gee2_chuva_v2.csv")), on=["id_municipio", "ano"])
    w = pd.DataFrame([{"ano": a, "chirps_v3_mm": np.average(d["chuva_anual_mm"], weights=d["area_municipio_km2"]),
                       "chirps_v2_mm": np.average(d["chuva_v2_mm"], weights=d["area_municipio_km2"])} for a, d in h.groupby("ano")])
    w = w.merge(e, on="ano", how="outer").round(1)
    assert len(w) == 45 and not w.isna().any().any()
    w.to_csv(os.path.join(c.TRATADOS, "gee_chuva_conferencia_pn13.csv"), index=False, encoding="utf-8")
    print(w.set_index("ano").corr().round(3).to_string())


if __name__ == "__main__":
    if sys.argv[1:2] == ["era5"] and len(sys.argv) == 4:
        era5(int(sys.argv[2]), int(sys.argv[3]))
    elif sys.argv[1:] == ["juntar"]:
        juntar()
    else:
        sys.exit(__doc__)
