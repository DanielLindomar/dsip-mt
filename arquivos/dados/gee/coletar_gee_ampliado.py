"""
coletar_gee_ampliado.py — Segunda rodada de indicadores do Google Earth Engine para os 141 municípios
de Mato Grosso (Projeto DSIP-MT, dezembro de 2026). Usa a malha e as funções de coletar_gee.py.

Camadas: uso da terra, vigor da pastagem, mineração, cobertura queimada, recorrência do fogo e tipos de
corpo d'água (MapBiomas, 30 m); chuva (CHIRPS); luzes noturnas (VIIRS); PM2,5 (estimativa por
satélite da Universidade de Washington em St. Louis e CAMS); tempo de viagem até unidade de saúde (Malaria Atlas Project) ponderado pela população (WorldPop).

Etapas:
  python coletar_gee_ampliado.py teste --camada uso   # confere uma camada num município (sem --camada: lista)
  python coletar_gee_ampliado.py direto --camada pm25_satelite   # camada leve, sem fila -> 01_brutos/
  python coletar_gee_ampliado.py blocos --camada uso   # camada de classes a 30 m, sem fila, em consultas pequenas
  python coletar_gee_ampliado.py enviar [--camada x]  # envia as exportações (todas, ou só uma)
  python coletar_gee_ampliado.py aguardar             # acompanha e registra o custo
  python coletar_gee_ampliado.py baixar               # Drive -> 01_brutos/
O tratamento fica em tratar_gee_ampliado.py.
"""
import argparse
import datetime as dt
import json
import os
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import ee
import pandas as pd

import coletar_gee as c

c.TAREFAS = os.path.join(c.AQUI, "tarefas_ampliado.json")
c.PROVENIENCIA = os.path.join(c.AQUI, "proveniencia_gee_ampliado.json")

LULC = f"{c.MB}/lulc/collection11/mapbiomas_brazil_collection11"
USO = f"{LULC}_coverage_v3"
VIGOR = f"{LULC}_pasture_vigor_v1"
MINERACAO = f"{LULC}_mining_substances_v1"
FOGO51 = f"{c.MB}/fire/collection5_1/mapbiomas_fire_collection51"
FOGO_COB = f"{FOGO51}_annual_burned_coverage_v1"
FOGO_FREQ = f"{FOGO51}_fire_frequency_v1"
CORPOS = f"{c.MB}/water/collection5/mapbiomas_brazil_collection5_water_bodies_v4"
CHUVA = "UCSB-CHC/CHIRPS/V3/DAILY_RNL"
CHUVA_V2 = "UCSB-CHG/CHIRPS/DAILY"
LUZ21, LUZ22 = "NOAA/VIIRS/DNB/ANNUAL_V21", "NOAA/VIIRS/DNB/ANNUAL_V22"
LUZ_MES = "NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG"
CAMS = "ECMWF/CAMS/NRT"
PM25 = "particulate_matter_d_less_than_25_um_surface"
PM_SAT = "projects/sat-io/open-datasets/GLOBAL-SATELLITE-PM25/ANNUAL"   # V6.GL.02, Universidade de Washington em St. Louis
SAUDE = "projects/malariaatlasproject/assets/accessibility/accessibility_to_healthcare/2019"
POP = "WorldPop/GP/100m/R2025A/v1/pop"
ATRITO = "projects/malariaatlasproject/assets/accessibility/friction_surface/2019_v5_1"
CALC_SEDES = ("menor valor entre o mapa do MAP e o tempo motorizado até a sede municipal mais próxima (141 sedes de MT, "
              "todas com unidade de atendimento no CNES de 2023), por ee.Image.cumulativeCost sobre a superfície de atrito do MAP, grade de ~1 km")
ANO_POP = 2022                       # ano do Censo, para conferência

ANOS = c.ANOS
ANOS_VIGOR = list(range(2000, 2026))
ANOS_CHUVA = list(range(1981, 2026))
ANOS_LUZ = list(range(2013, 2026))
ANOS_LUZ_MES = list(range(2014, 2026))
ANOS_PM = list(range(2017, 2026))    # a série do CAMS começa em jun./2016
ANOS_PM_SAT = list(range(1998, 2023))
LIMITE_PM = 15                       # µg/m³, diretriz da OMS (2021) para a média de 24 horas


def limpa(f):
    return f.setGeometry(None)


def por_classe(fc, ativo, banda, anos, zero=False):
    """Área (km²) de cada classe do mapa, por município e ano, na grade de 30 m. zero=True conta também o sem-dado."""
    crs, tr = c.grade_mapbiomas()
    area = ee.Image.pixelArea().divide(1e6).rename("km2")
    img = ee.Image(ativo)

    def um(ano):
        cl = img.select(banda.format(ano)).rename("classe")
        cl = cl.unmask(0) if zero else cl
        red = area.addBands(cl).reduceRegions(collection=fc, reducer=ee.Reducer.sum().group(1, "classe"),
                                              crs=crs, crsTransform=tr, tileScale=c.TILE_SCALE)

        def abre(f):
            return ee.FeatureCollection(ee.List(f.get("groups")).map(lambda d: ee.Feature(None, {
                "id_municipio": f.get("id_municipio"), "ano": ano,
                "classe": ee.Dictionary(d).get("classe"), "area_km2": ee.Dictionary(d).get("sum")})))
        return red.map(abre).flatten()

    return ee.FeatureCollection([um(a) for a in anos]).flatten()


def chuva_mensal(fc, anos):
    col = ee.ImageCollection(CHUVA).select("precipitation")
    proj = col.first().projection()

    def mes(n):
        ini = ee.Date.fromYMD(anos[0], 1, 1).advance(n, "month")
        dias = col.filterDate(ini, ini.advance(1, "month"))
        red = dias.sum().reduceRegions(collection=fc, reducer=ee.Reducer.mean().setOutputs(["chuva_mm"]), crs=proj,
                                       scale=5565.974622603162, tileScale=1)
        return red.map(lambda f: limpa(f.set({"ano": ini.get("year"), "mes": ini.get("month"), "dias": dias.size()})))
    return ee.FeatureCollection(ee.List.sequence(0, 12 * len(anos) - 1).map(mes)).flatten()


def chuva_v2_anual(fc, anos):
    """Verificação: total anual da versão 2 do CHIRPS."""
    col = ee.ImageCollection(CHUVA_V2).select("precipitation")
    proj = col.first().projection()

    def um(a):
        red = col.filterDate(f"{a}-01-01", f"{a + 1}-01-01").sum().reduceRegions(
            collection=fc, reducer=ee.Reducer.mean().setOutputs(["chuva_v2_mm"]), crs=proj, scale=5565.974622603162)
        return red.map(lambda f: limpa(f.set("ano", a)))
    return ee.FeatureCollection([um(a) for a in anos]).flatten()


def luzes(fc, anos):
    """Radiância média anual (fundo e luzes efêmeras removidos) e soma radiância x área; V2.1 até 2021, V2.2 depois."""
    area = ee.Image.pixelArea().divide(1e6)
    ref = ee.ImageCollection(LUZ21).first().select("average_masked").projection()

    def um(a):
        im = ee.ImageCollection(LUZ21 if a <= 2021 else LUZ22).filterDate(f"{a}-01-01", f"{a + 1}-01-01").first()
        rad = im.select("average_masked").unmask(0)
        img = ee.Image.cat([rad.multiply(area).rename("luz_soma"), rad.gt(0).multiply(area).rename("area_iluminada_km2"),
                            area.rename("area_km2")])
        red = img.reduceRegions(collection=fc, reducer=ee.Reducer.sum(), crs=ref, scale=463.8312116386399, tileScale=2)
        return red.map(lambda f: limpa(f.set("ano", a)))
    return ee.FeatureCollection([um(a) for a in anos]).flatten()


def luzes_mensais(fc, anos):
    """Verificação da passagem V2.1 -> V2.2: média anual dos compostos mensais (produto independente dos anuais)."""
    area = ee.Image.pixelArea().divide(1e6)
    col = ee.ImageCollection(LUZ_MES).select("avg_rad")
    ref = col.first().projection()

    def um(a):
        rad = col.filterDate(f"{a}-01-01", f"{a + 1}-01-01").mean()
        rad = rad.updateMask(rad.gt(1)).unmask(0)      # sem o ruído de fundo
        red = rad.multiply(area).rename("luz_mensal_soma").reduceRegions(
            collection=fc, reducer=ee.Reducer.sum().setOutputs(["luz_mensal_soma"]), crs=ref, scale=463.8312116386399, tileScale=2)
        return red.map(lambda f: limpa(f.set("ano", a)))
    return ee.FeatureCollection([um(a) for a in anos]).flatten()


def pm25(fc, anos):
    """PM2,5 junto ao solo (µg/m³): média diária (rodada das 00 UTC, previsões de 6, 12, 18 e 24 h), depois ano a ano."""
    col = (ee.ImageCollection(CAMS).select([PM25], ["pm"]).filter(ee.Filter.eq("model_initialization_hour", 0))
           .filter(ee.Filter.inList("model_forecast_hour", [6, 12, 18, 24])))
    proj = col.first().projection()

    def um(a):
        ini = ee.Date.fromYMD(a, 1, 1)
        n = ini.advance(1, "year").difference(ini, "day")
        ano = col.filterDate(ini, ini.advance(1, "year"))

        def dia(d):
            d0 = ini.advance(d, "day")
            doDia = ano.filterDate(d0, d0.advance(1, "day"))
            return doDia.mean().multiply(1e9).set({"n": doDia.size(), "mes": d0.get("month")})
        dias = ee.ImageCollection(ee.List.sequence(0, n.subtract(1)).map(dia)).filter(ee.Filter.gt("n", 0))
        img = ee.Image.cat([
            dias.mean().rename("pm25_media"), dias.map(lambda i: i.gt(LIMITE_PM)).sum().rename("dias_acima_15"),
            dias.filter(ee.Filter.rangeContains("mes", 7, 10)).mean().rename("pm25_jul_out"), dias.max().rename("pm25_max_dia")])
        # célula de ~44 km: calcula-se em passos de 5 km para que municípios pequenos recebam a média ponderada das células
        red = img.reduceRegions(collection=fc, reducer=ee.Reducer.mean(), crs=proj, scale=5000, tileScale=1)
        return red.map(lambda f: limpa(f.set({"ano": a, "dias_validos": dias.size()})))
    return ee.FeatureCollection([um(a) for a in anos]).flatten()


def pm25_satelite(fc, anos):
    """PM2,5 junto ao solo (µg/m³) estimado por satélite e calibrado com estações: média do município, grade nativa de 0,01°."""
    col = ee.ImageCollection(PM_SAT)
    proj = col.first().projection()
    # um só reduceRegions com um ano por banda (o modo restrito limita as agregações simultâneas)
    img = ee.Image.cat([col.filter(ee.Filter.eq("system:index", f"V6GL02-a_CNNPM25_Global_{a}01-{a}12")).first().rename(f"pm_{a}") for a in anos])
    red = img.reduceRegions(collection=fc, reducer=ee.Reducer.mean().setOutputs(["mean"]) if len(anos) == 1 else ee.Reducer.mean(),
                            crs=proj, scale=proj.nominalScale())

    def abre(f):
        return ee.FeatureCollection([ee.Feature(None, {"id_municipio": f.get("id_municipio"), "ano": a,
                                                       "pm25_media": f.get("mean" if len(anos) == 1 else f"pm_{a}")}) for a in anos])
    return red.map(abre).flatten()


def tempo_saude(fc, _anos=None):
    pop = ee.ImageCollection(POP).filter(ee.Filter.eq("country", "BRA")).filter(ee.Filter.eq("year", ANO_POP)).first().select(0).unmask(0)
    t = ee.Image(SAUDE).select("accessibility")
    ok = t.gte(0).unmask(0)
    tt = t.unmask(0).multiply(ok)
    img = ee.Image.cat([pop.rename("pop"), pop.multiply(ok).rename("pop_com_tempo"), pop.multiply(tt).rename("pop_x_min"),
                        pop.multiply(ok).multiply(tt.gt(30)).rename("pop_mais_30"), pop.multiply(ok).multiply(tt.gt(60)).rename("pop_mais_60")])
    proj = ee.ImageCollection(POP).filter(ee.Filter.eq("country", "BRA")).first().select(0).projection()
    return img.reduceRegions(collection=fc, reducer=ee.Reducer.sum(), crs=proj, scale=proj.nominalScale(), tileScale=4).map(limpa)


def custo_de(fontes, atrito, alcance=400000):
    """Minutos de viagem motorizada até o pixel-fonte mais próximo, na grade de ~1 km da superfície de atrito."""
    p = atrito.projection()
    return atrito.cumulativeCost(source=fontes, maxDistance=alcance).reproject(p)


def tempo_saude_sedes(fc, _anos=None):
    """O mapa do MAP omite unidades em parte dos municípios (a própria sede fica a dezenas de minutos). Como todo
    município tem unidade registrada no CNES, as 141 sedes entram como pontos de atendimento: vale o menor dos tempos."""
    import pandas as pd
    s = pd.read_csv(os.path.join(c.AQUI, "sedes_municipais_mt.csv"))
    pts = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([r.lon, r.lat]), {"v": 1}) for r in s.itertuples()])
    atrito = ee.Image(ATRITO).select("friction")
    fontes = ee.Image(0).byte().paint(pts, 1).reproject(atrito.projection())
    sede = custo_de(fontes, atrito)
    mapa = ee.Image(SAUDE).select("accessibility")
    mapa = mapa.updateMask(mapa.gte(0))
    t = mapa.unmask(99999).min(sede.unmask(99999))
    ok = t.lt(99999)
    tt = t.multiply(ok)
    col = ee.ImageCollection(POP).filter(ee.Filter.eq("country", "BRA")).filter(ee.Filter.eq("year", ANO_POP))
    pop = col.first().select(0).unmask(0)
    proj = col.first().select(0).projection()
    img = ee.Image.cat([pop.rename("pop"), pop.multiply(ok).rename("pop_com_tempo"), pop.multiply(tt).rename("pop_x_min"),
                        pop.multiply(ok).multiply(tt.gt(30)).rename("pop_mais_30"), pop.multiply(ok).multiply(tt.gt(60)).rename("pop_mais_60")])
    return img.reduceRegions(collection=fc, reducer=ee.Reducer.sum(), crs=proj, scale=proj.nominalScale(), tileScale=4).map(limpa)


CLASSE = ["id_municipio", "ano", "classe", "area_km2"]
# nome -> (função(fc, anos), anos, anos do teste, colunas, ativos)
CAMADAS = {
    "chuva_mensal": (chuva_mensal, ANOS_CHUVA, [2020], ["id_municipio", "ano", "mes", "dias", "chuva_mm"], [CHUVA]),
    "chuva_v2": (chuva_v2_anual, ANOS_CHUVA, [2020], ["id_municipio", "ano", "chuva_v2_mm"], [CHUVA_V2]),
    "luzes": (luzes, ANOS_LUZ, [2021, 2022], ["id_municipio", "ano", "luz_soma", "area_iluminada_km2", "area_km2"], [LUZ21, LUZ22]),
    "luzes_mensais": (luzes_mensais, ANOS_LUZ_MES, [2021, 2022], ["id_municipio", "ano", "luz_mensal_soma"], [LUZ_MES]),
    "tempo_saude": (tempo_saude, [2019], [2019], ["id_municipio", "pop", "pop_com_tempo", "pop_x_min", "pop_mais_30", "pop_mais_60"], [SAUDE, POP]),
    "tempo_saude_sedes": (tempo_saude_sedes, [2019], [2019], ["id_municipio", "pop", "pop_com_tempo", "pop_x_min", "pop_mais_30", "pop_mais_60"], [SAUDE, ATRITO, POP]),
    "pm25": (pm25, ANOS_PM, [2020], ["id_municipio", "ano", "dias_validos", "pm25_media", "pm25_jul_out", "pm25_max_dia", "dias_acima_15"], [CAMS]),
    "pm25_satelite": (pm25_satelite, ANOS_PM_SAT, [2020], ["id_municipio", "ano", "pm25_media"], [PM_SAT]),
    "recorrencia": (lambda fc, a: por_classe(fc, FOGO_FREQ, "fire_frequency_1985_{}", a), [2025], [2025], CLASSE, [FOGO_FREQ]),
    "mineracao": (lambda fc, a: por_classe(fc, MINERACAO, "classification_{}", a), ANOS, [2020, 2025], CLASSE, [MINERACAO]),
    "corpos_agua": (lambda fc, a: por_classe(fc, CORPOS, "classification_{}", a), ANOS, [2020], CLASSE, [CORPOS]),
    "fogo_cobertura": (lambda fc, a: por_classe(fc, FOGO_COB, "burned_coverage_{}", a), ANOS, [2020], CLASSE, [FOGO_COB]),
    "vigor": (lambda fc, a: por_classe(fc, VIGOR, "classification_{}", a), ANOS_VIGOR, [2020], CLASSE, [VIGOR]),
    "uso": (lambda fc, a: por_classe(fc, USO, "classification_{}", a, zero=True), ANOS, [2020], CLASSE, [USO]),
}


def etapa_teste(projeto, camada, municipio):
    if not camada:
        print("camadas:", ", ".join(CAMADAS))
        return
    c.iniciar(projeto)
    g = c.municipios()
    fc = c.para_ee(g[g.id_municipio == municipio])
    fn, _, anos, cols, _ = CAMADAS[camada]
    t0 = time.time()
    linhas = [f["properties"] for f in fn(fc, anos).getInfo()["features"]]
    print(f"{camada} | município {municipio} | anos {anos} | {len(linhas)} linhas | {time.time() - t0:.0f} s")
    for r in linhas[:14]:
        print("  ", {k: (round(r[k], 3) if isinstance(r.get(k), float) else r.get(k)) for k in cols})
    if "area_km2" in cols and "classe" in cols:
        for a in anos:
            print(f"   soma {a}: {sum(r['area_km2'] for r in linhas if r['ano'] == a):.1f} km²")


def etapa_direto(projeto, camada, lote=12):
    """Camada leve: consulta interativa em lotes de municípios, sem fila, gravada em 01_brutos/ e na proveniência."""
    c.iniciar(projeto)
    g = c.municipios()
    fn, anos, _, cols, ativos = CAMADAS[camada]

    def parte(i):
        return [f["properties"] for f in fn(c.para_ee(g.iloc[i:i + lote]), anos).getInfo()["features"]]
    with ThreadPoolExecutor(2) as ex:
        linhas = [r for p in ex.map(parte, range(0, len(g), lote)) for r in p]
    d = pd.DataFrame(linhas)[cols].sort_values(cols[:2])
    assert len(d) == len(g) * len(anos) and not d.isna().any().any(), (len(d), d.isna().sum().to_dict())
    d.to_csv(os.path.join(c.BRUTOS, f"gee2_{camada}.csv"), index=False, encoding="utf-8")
    prov = c.ler_json(c.PROVENIENCIA, {"ativos": {}, "tarefas": []})
    for a in ativos:
        prov["ativos"][a] = {"camada": camada, "anos": [anos[0], anos[-1]], "atualizado_em": ee.data.getAsset(a).get("updateTime")}
    prov.setdefault("consultas_diretas", {})[camada] = {"data": dt.date.today().isoformat(), "linhas": len(d), "lote_municipios": lote}
    c.gravar_json(prov, c.PROVENIENCIA)
    print(f"{camada}: {len(d)} linhas")


# camada -> (ativo, banda, base da chave, anos por consulta, conta o sem-dado como classe 0)
BLOCOS = {
    "uso": (USO, "classification_{}", 100, 4, True),
    "fogo_cobertura": (FOGO_COB, "burned_coverage_{}", 100, 4, False),
    "corpos_agua": (CORPOS, "classification_{}", 10, 7, False),
    "vigor": (VIGOR, "classification_{}", 10, 6, False),
    "mineracao": (MINERACAO, "classification_{}", 10000, 2, False),
}


def por_chave(fc, ativo, banda, base, anos, zero, crs, tr):
    """Mesmo cálculo de por_classe, com vários anos numa só varredura: a chave de cada pixel reúne as classes dos anos
    (classe1 x base + classe2...). Depois a chave é desfeita; o resultado é idêntico (conferido em Poconé, dif. < 1e-7 km²)."""
    img, chave = ee.Image(ativo), ee.Image(0).toInt()
    for a in anos:
        chave = chave.multiply(base).add(img.select(banda.format(a)).unmask(0).toInt())
    if not zero:
        chave = chave.updateMask(chave.gt(0))
    red = ee.Image.pixelArea().divide(1e6).addBands(chave.rename("chave")).reduceRegions(
        collection=fc, reducer=ee.Reducer.sum().group(1, "chave"), crs=crs, crsTransform=tr, tileScale=2)
    linhas = {}
    for f in red.map(limpa).getInfo()["features"]:
        for d in f["properties"]["groups"]:
            v = int(d["chave"])
            for a in reversed(anos):
                v, cl = divmod(v, base)
                if cl or zero:
                    k = (f["properties"]["id_municipio"], a, cl)
                    linhas[k] = linhas.get(k, 0.0) + d["sum"]
    return [[*k, x] for k, x in linhas.items()]


def etapa_blocos(projeto, camada, area_lote=22000, limite=None):
    """Consultas interativas de poucos municípios e poucos anos, duas por vez; o andamento fica em disco e pode ser retomado."""
    c.iniciar(projeto)
    ativo, banda, base, passo, zero = BLOCOS[camada]
    anos, ativos = CAMADAS[camada][1], CAMADAS[camada][4]
    crs, tr = c.grade_mapbiomas()
    g = c.municipios()
    g["a"] = g.to_crs(5880).area / 1e6
    lotes, atual, soma = [], [], 0.0
    for i, a in g["a"].sort_values(ascending=False).items():
        if atual and soma + a > area_lote:
            lotes.append(atual)
            atual, soma = [], 0.0
        atual.append(i)
        soma += a
    lotes.append(atual)
    fcs = [c.para_ee(g.loc[x]) for x in lotes]
    pedidos = [(n, anos[j:j + passo]) for j in range(0, len(anos), passo) for n in range(len(lotes))]
    parcial = os.path.join(tempfile.gettempdir(), f"gee2_{camada}_parcial.jsonl")
    feitos = {}
    if os.path.exists(parcial):
        for ln in open(parcial, encoding="utf-8"):
            r = json.loads(ln)
            feitos[tuple(r["pedido"])] = r["linhas"]
    falta = [p for p in pedidos if (p[0], p[1][0]) not in feitos][:limite]
    print(f"{camada}: {len(pedidos)} consultas, {len(feitos)} já feitas", flush=True)
    trava, t0 = threading.Lock(), time.time()

    def consulta(n, xs, tentativa=0):
        try:
            return por_chave(fcs[n], ativo, banda, base, xs, zero, crs, tr)
        except Exception as e:      # limite de concorrência ou rede: espera; memória ou tempo: divide os anos
            m = str(e).lower()
            if ("memory" in m or "timed out" in m or "too large" in m) and len(xs) > 1:
                k = len(xs) // 2
                return consulta(n, xs[:k]) + consulta(n, xs[k:])
            if tentativa >= 6:
                raise
            time.sleep(15 * (tentativa + 1))
            return consulta(n, xs, tentativa + 1)

    def um(p):
        r = consulta(*p)
        with trava:
            feitos[(p[0], p[1][0])] = r
            with open(parcial, "a", encoding="utf-8") as h:
                h.write(json.dumps({"pedido": [p[0], p[1][0]], "linhas": r}) + "\n")
            if len(feitos) % 25 == 0:
                print(f"{dt.datetime.now():%H:%M:%S} {camada}: {len(feitos)}/{len(pedidos)} ({time.time() - t0:.0f} s)", flush=True)
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(um, falta))
    if len(feitos) < len(pedidos):
        print(f"{camada}: parcial, {len(feitos)}/{len(pedidos)} em {time.time() - t0:.0f} s")
        return
    d = pd.DataFrame([x for r in feitos.values() for x in r], columns=CLASSE).sort_values(CLASSE[:3])
    assert not d.duplicated(CLASSE[:3]).any() and set(d["ano"]) == set(anos)
    d.to_csv(os.path.join(c.BRUTOS, f"gee2_{camada}.csv"), index=False, encoding="utf-8")
    prov = c.ler_json(c.PROVENIENCIA, {"ativos": {}, "tarefas": []})
    for a in ativos:
        prov["ativos"][a] = {"camada": camada, "anos": [anos[0], anos[-1]], "atualizado_em": ee.data.getAsset(a).get("updateTime")}
    prov.setdefault("consultas_diretas", {})[camada] = {
        "data": dt.date.today().isoformat(), "linhas": len(d), "consultas": len(pedidos), "anos_por_consulta": passo,
        "calculo": "área por classe na grade nativa de 30 m, com os anos do bloco reunidos numa chave por pixel (por_chave)"}
    c.gravar_json(prov, c.PROVENIENCIA)
    os.remove(parcial)
    print(f"{camada}: concluída, {len(d)} linhas em {time.time() - t0:.0f} s")


def etapa_enviar(projeto, camada):
    c.iniciar(projeto)
    fc = c.para_ee(c.municipios())
    prov = c.ler_json(c.PROVENIENCIA, None) or {
        "projeto_gee": projeto, "data_execucao": dt.date.today().isoformat(), "earthengine_api": ee.__version__,
        "malha": "a mesma de proveniencia_gee.json (141 municípios, IBGE/geobr, sem simplificação)",
        "calculo": {
            "mapbiomas": "área por classe: ee.Image.pixelArea() somada com Reducer.sum().group(), grade nativa de 30 m, tileScale 4",
            "chuva": "soma dos dias do mês e média espacial do município, grade nativa de 0,05°",
            "luzes": "average_masked (nW/cm²/sr) x área do pixel, grade nativa de 15\"",
            "pm25": "média de 6, 12, 18 e 24 h da rodada de 00 UTC; dias acima de 15 µg/m³ (OMS, 2021)",
            "tempo_saude": f"minutos até a unidade de saúde mais próxima, transporte motorizado, 2019; população WorldPop {ANO_POP}",
            "tempo_saude_sedes": CALC_SEDES},
        "ativos": {}, "tarefas": []}
    tar = c.ler_json(c.TAREFAS, [])
    ja = {t["nome"] for t in tar}
    # sem --camada, envia só o que ainda não está registrado (o envio pode ser retomado); com --camada, reenvia
    nomes = [camada] if camada else [n for n in CAMADAS if f"gee2_{n}" not in ja and n != "pm25_satelite"]   # esta vai por "direto"
    trava = threading.Lock()

    def envia(nome):
        fn, anos, _, cols, ativos = CAMADAS[nome]
        reg = c.exportar(fn(fc, anos), f"gee2_{nome}", cols)
        with trava:                       # registra logo após o envio, para não perder o id da tarefa
            tar.append(reg)
            prov["tarefas"].append(reg)
            c.gravar_json(tar, c.TAREFAS)
            c.gravar_json(prov, c.PROVENIENCIA)
        info = {a: ee.data.getAsset(a).get("updateTime") for a in ativos}
        with trava:
            for a, quando in info.items():
                prov["ativos"][a] = {"camada": nome, "anos": [anos[0], anos[-1]], "atualizado_em": quando}
            c.gravar_json(prov, c.PROVENIENCIA)
        return nome

    with ThreadPoolExecutor(4) as ex:
        futuros = {ex.submit(envia, n): n for n in nomes}
        for f in as_completed(futuros):
            erro = f.exception()
            print(futuros[f], "ERRO " + str(erro)[:200] if erro else "enviada", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("etapa", choices=["teste", "direto", "blocos", "enviar", "aguardar", "baixar"])
    ap.add_argument("--camada", choices=list(CAMADAS))
    ap.add_argument("--municipio", type=int, default=c.POCONE)
    ap.add_argument("--projeto", default="dsip-mt")
    ap.add_argument("--horas", type=float, default=12.0)
    ap.add_argument("--limite", type=int, help="blocos: número máximo de consultas nesta rodada")
    a = ap.parse_args()
    if a.etapa == "teste":
        etapa_teste(a.projeto, a.camada, a.municipio)
    elif a.etapa == "direto":
        etapa_direto(a.projeto, a.camada)
    elif a.etapa == "blocos":
        etapa_blocos(a.projeto, a.camada, limite=a.limite)
    elif a.etapa == "enviar":
        etapa_enviar(a.projeto, a.camada)
    elif a.etapa == "aguardar":
        c.etapa_aguardar(a.projeto, limite_horas=a.horas)
    else:
        c.etapa_baixar(a.projeto)
    sys.exit(0)
