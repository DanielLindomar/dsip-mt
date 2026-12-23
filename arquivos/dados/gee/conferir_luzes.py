"""
conferir_luzes.py — Confere as luzes noturnas anuais com a mediana dos 12 compostos mensais (VIIRS), no PN-13 e nos demais municípios.

  python conferir_luzes.py      # 02_tratados/gee_luzes_conferencia.csv (radiância x área, soma por grupo de municípios)
A mediana dos meses descarta clarões passageiros, como os de queimadas, que inflam a média mensal nos anos de muito fogo.
Usa o contorno municipal simplificado em 0,01° e radiância acima de 1 nW/cm²/sr. Os compostos mensais começam em 2014.
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

import coletar_gee as c
import coletar_gee_ampliado as a2


def main():
    import ee
    c.iniciar("dsip-mt")
    z = pd.read_csv(os.path.join(c.TRATADOS, "gee_luzes_noturnas.csv"))
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry(json.loads(json.dumps(r.geometry.simplify(0.01).__geo_interface__))),
                                          {"id_municipio": int(r.id_municipio)}) for r in c.municipios().itertuples()])

    def um(a):
        r = ee.ImageCollection(a2.LUZ_MES).select("avg_rad").filterDate(f"{a}-01-01", f"{a + 1}-01-01").median()
        img = r.updateMask(r.gt(1)).unmask(0).multiply(ee.Image.pixelArea().divide(1e6))
        for tentativa in range(4):
            try:
                fs = img.reduceRegions(fc, ee.Reducer.sum(), 463.83).getInfo()["features"]
                return [{"id_municipio": f["properties"]["id_municipio"], "ano": a, "luz_mediana_mensal": f["properties"]["sum"]} for f in fs]
            except ee.EEException:
                if tentativa == 3:
                    raise
                time.sleep(10)
    with ThreadPoolExecutor(2) as ex:
        m = pd.DataFrame([x for p in ex.map(um, a2.ANOS_LUZ_MES) for x in p])
    d = z.merge(m, on=["id_municipio", "ano"])
    assert len(d) == 141 * len(a2.ANOS_LUZ_MES), len(d)
    t = d.groupby(["pn13", "ano"])[["luz_soma", "luz_mediana_mensal"]].sum().round(1).rename(columns={"luz_soma": "luz_anual"}).reset_index()
    t.to_csv(os.path.join(c.TRATADOS, "gee_luzes_conferencia.csv"), index=False, encoding="utf-8")
    t["razao"] = (t["luz_anual"] / t["luz_mediana_mensal"]).round(3)
    print(t.to_string(index=False))


if __name__ == "__main__":
    main()
