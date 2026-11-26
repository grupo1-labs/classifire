# /// script
# requires-python = ">=3.11"
# dependencies = ["pystac-client>=0.8", "odc-stac>=0.3.10", "rasterio>=1.4", "pillow>=10", "shapely>=2",
#                 "pyproj>=3.6", "scipy>=1.11", "numpy"]
# ///
"""La batería «oficial» de R32/R33: el formato oficial del reto sobre escenas ya conocidas.

El formato «oficial-10m» es el de los pares de Indra (data/reto/LEEME.md; leído de sus cabeceras, sin abrir los
píxeles): JPEG de 8 bits, calidad 90 y croma 4:2:0, 2500×1546 px, a 10 m (B8A, B12 y SCL de 20 m por vecino más
próximo, el remuestreo por defecto de Sentinel Hub), True Color «L2A optimized» y SWIR B12-B8A-B04 con
HighlightCompress, los dos renders por defecto de Copernicus Browser (las funciones de scripts/generar_casos.py, sin
editarlo). Para comparar, el mismo recorte a 20 m en «cb-por-defecto-jpg», como generar_casos.py.

Pasos, desde la raíz del repo (DATOS = data/external/r32-agua/oficial; los rásters solo están en el minipc):
  1. uv run research/prototipos/r32-agua-externa/formato-oficial/generar.py sitios
         la lista de escenas (sitios.json, junto a este script): Sierra Oeste, R16 y R25.
  2. cd backend && uv run python ../research/prototipos/r32-agua-externa/formato-oficial/generar.py referencias
         DATOS/referencias/<sitio>__<fecha>.geojson (EPSG:4326). Cada máquina hace las que tiene: R25 necesita
         data/external/r25-madrid (portátil); R16 y Sierra Oeste, r16-generalizacion y ems-emsr900.
  3. uv run .../generar.py descargar [--procesos 4] [--solo sitio/fecha ...]
         elige la ventana (abajo) y baja por STAC (Earth Search, sin cuenta) solo ese recorte a 10 m:
         DATOS/escenas/<sitio>/<fecha>_<SAT>/bandas.tif (B02 B03 B04 B08 B8A B11 B12 SCL, ×10000) y metadatos.json.
  4. uv run .../generar.py casos      → DATOS/casos/<sitio>/<fecha>_<SAT>/{oficial-10m,cb-por-defecto-jpg}
  5. cd backend && uv run python ../research/.../generar.py comprobar
         carga cada caso con wildfire.inputs.load y su triaje: comprobacion.json (el render que reconoce la app).
  6. uv run .../generar.py manifiesto --congelada "2026-10-15 HH:MM"   → casos.json con los sha256.

Otra batería (la de embalses) usa los pasos 3 a 6 con --sitios <su lista.json> --datos <su carpeta> y, en el 6,
--salida <su manifiesto.json>. Cada entrada de su lista: {"sitio", "tipo": "incendio"|"sequia", "fecha",
"plataforma": "S2A"|"S2B"|"S2C"|null, "embalse", "referencia": ruta GeoJSON EPSG:4326 o null, "tipo_referencia",
"caja_lonlat": [o, s, e, n] (sin referencia, la ventana se centra en ella), "notas"}.

La ventana (2500×1546 px a 10 m, esquinas en múltiplos de 60 m de la UTM de la tesela): con referencia, entre las
posiciones (paso de 100 m) con ≤ 1 % sin dato que dejan el quemado entero a ≥ 1 km del borde (si no cabe, el 99 % del
máximo que cabe), la que más agua (SCL = 6) a ≤ 5 km del quemado encierra; si la entrada trae «ancla», además debe
contener entero el mayor cuerpo de agua a ≤ radio_km del punto (Sierra Oeste: el Burguillo). Sin referencia,
centrada en caja_lonlat. «ventana_de» reutiliza la de otra fecha.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
P = REPO / "research/prototipos"
DATOS = REPO / "data/external/r32-agua/oficial"
SITIOS = AQUI / "sitios.json"
ANCHO, ALTO, PX = 2500, 1546, 10  # el tamaño de Niebla y La Mierla oficiales (cabeceras de data/reto)
JPEG_OFICIAL = dict(quality=90, subsampling="4:2:0")  # cuantización de calidad 90 y croma 4:2:0 (cabeceras)
FORMATOS = ("oficial-10m", "cb-por-defecto-jpg")
EL_BARRACO = (-4.6134, 40.4439)  # research/prototipos/r29-revision-reglas/evaluar.py
MARGEN_M, AGUA_CERCA_M = 1000, 5000  # el quemado, a ≥ 1 km del borde; el agua que cuenta, a ≤ 5 km de él


def _modulo(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def rel(p):
    return str(Path(p).resolve().relative_to(REPO))


def leer_sitios(ruta):
    return json.loads(Path(ruta).read_text())["escenas"]


# ------------------------------------------------------------------ 1. la lista de escenas

def cmd_sitios(args):
    inc16 = _modulo("incendios_r16", P / "r16-generalizacion/incendios.py")
    r25 = json.loads((P / "r25-madrid/incendios.json").read_text())["incendios"]
    ref = lambda sitio, fecha: rel(DATOS / "referencias" / f"{sitio}__{fecha}.geojson")  # noqa: E731
    escenas = []
    # Sierra Oeste, de diseño: la misma ventana (la del 26 jul, con el Burguillo entero) para las tres fechas
    caja_so = [-4.95, 40.15, -4.05, 40.60]
    # 26 jul en S2A, como comun.ESCENAS de R17 y la batería «sierra» del arnés: la pasada S2B (la de EMS) no llega
    # al Burguillo
    for fecha, sat, tipo in (("2026-07-26", "S2A", "incendio"), ("2026-07-16", "S2A", "sequia"),
                             ("2026-08-08", "S2B", "incendio")):
        e = dict(sitio="sierra-oeste-2026", bateria_origen="sierra (diseño)", tipo=tipo, fecha=fecha, plataforma=sat,
                 embalse="El Burguillo", caja_lonlat=caja_so,
                 ancla=dict(lonlat=list(EL_BARRACO), radio_km=10))
        if tipo == "incendio":
            e.update(referencia=ref(e["sitio"], fecha), tipo_referencia="ems",
                     fuente=dict(ems_dir="data/external/ems-emsr900", productos="todos", recortar_a_caja=True),
                     notas="De diseño (cuenta para el beneficio, no como prueba). Referencia: todo el quemado de "
                           "EMSR900 (los 18 productos), como la batería «sierra» del arnés y R29/R31, recortado a la "
                           "caja de Sierra Oeste y a la ventana. 26 jul: S2A, como R17 y el arnés (la S2B, la de EMS, no llega al "
                           "Burguillo).")
        else:
            e.update(referencia=None, tipo_referencia="ninguna",
                     notas="Control del 16 jul, de diseño: sin el incendio principal. El Barraco sí arde (pequeño y "
                           "sin referencia de EMS): con «sequia» el arnés lo cuenta como sobra.")
        if fecha != "2026-07-26":
            e["ventana_de"] = "sierra-oeste-2026/2026-07-26"
        escenas.append(e)
    # R16: el día del evento, en la pasada de R16 (la carpeta de su escena dice el satélite)
    for f in inc16.INCENDIOS:
        if f["id"].startswith("sierra"):
            continue
        sat = inc16.SATELITE.get((f["id"], "evento"))
        escenas.append(dict(
            sitio=f["id"], bateria_origen="r16", tipo="incendio", fecha=f["fecha"], plataforma=sat or SAT_R16[f["id"]],
            embalse=None, referencia=ref(f["id"], f["fecha"]), tipo_referencia="ems",
            fuente=dict(ems_dir=f"data/external/r16-generalizacion/ems/{f['ems']}", productos=f["productos"],
                        simplificar_grados=1.8e-5),
            notas=f"{f['ems']} {'+'.join(f['productos'])} (observedEventA, la última versión, simplificada a 2 m como "
                  f"R16). {f['paisaje']}. La referencia solo cubre el AOI de EMS."))
    # R25: las escenas con incendio que no van aparte, en la pasada de R25
    for inc in r25:
        if inc.get("reserva"):
            continue
        for esc in inc["escenas"]:
            if esc["papel"] != "incendio" or esc.get("aparte"):
                continue
            e = dict(sitio=inc["id"], bateria_origen="madrid (R25)", tipo="incendio", fecha=esc["fecha"],
                     plataforma=SAT_R25[(inc["id"], esc["fecha"])], embalse=EMBALSE_R25.get(inc["id"]),
                     referencia=ref(inc["id"], esc["fecha"]))
            if esc.get("ems"):
                e.update(tipo_referencia="ems", fuente=dict(ems_dir=EMS_R25[inc["ems_activacion"]],
                                                            productos=esc["ems"]),
                         notas=f"{inc['nombre']}. EMS {inc['ems_activacion']} {'+'.join(esc['ems'])}, como R25.")
                if inc["id"] == "la-mierla-2026":
                    e["notas"] += (" Misma escena que el par oficial de desarrollo de La Mierla (21 jul): el oficial "
                                   "no se usa; este es nuestro propio recorte.")
            else:
                e.update(tipo_referencia="effis", fuente=dict(effis_ids=inc["effis"]),
                         notas=f"{inc['nombre']}. EFFIS {inc['effis']}, como R25 (que además quita lo que está a "
                               "≤ 100 m de otros incendios de EFFIS anteriores; aquí no).")
            escenas.append(e)
    SITIOS.write_text(json.dumps({"escenas": escenas}, indent=1, ensure_ascii=False))
    print(f"{len(escenas)} escenas en {rel(SITIOS)}")


# El satélite de cada escena, el de las carpetas de R16 y R25 (el mismo día puede pasar más de uno)
SAT_R16 = {"aragon-2026": "S2C", "castellon-2026": "S2A", "trancoso-2025": "S2C", "ferreruela-2025": "S2B",
           "varnavas-2024": "S2B", "evros-2023": "S2A", "tenerife-2023": "S2A", "huelva-2026": "S2B"}
SAT_R25 = {("valmojado-2025", "2025-07-21"): "S2B", ("loeches-2024", "2024-08-05"): "S2B",
           ("zarzalejo-2020", "2020-08-04"): "S2A", ("vegas-de-matute-2026", "2026-08-18"): "S2B",
           ("puentes-viejas-2026", "2026-07-21"): "S2C", ("la-mierla-2026", "2026-07-21"): "S2C",
           ("brieva-2026", "2026-07-24"): "S2C", ("brieva-2026", "2026-07-23"): "S2A",
           ("toledo-2019", "2019-07-01"): "S2A"}
EMS_R25 = {"EMSR900": "data/external/ems-emsr900", "EMSR898": "data/external/r25-madrid/ems-emsr898"}  # R25 comun
EMBALSE_R25 = {"puentes-viejas-2026": "Puentes Viejas"}


# ------------------------------------------------------------------ 2. las referencias en GeoJSON EPSG:4326

def _capa_ems(base, producto, capa="observedEventA"):
    """La última versión de la capa (como _capa de R16: _v2 a veces en una subcarpeta)."""
    import re

    from shapely.geometry import shape
    fs = sorted((base / producto).rglob(f"*_{capa}_v*.json"),
                key=lambda p: int(re.search(r"_v(\d+)\.json$", p.name).group(1)))
    feats = json.loads(fs[-1].read_text())["features"] if fs else []
    return [shape(x["geometry"]) for x in feats if x.get("geometry")], (fs[-1] if fs else None)


def cmd_referencias(args):
    import shapely
    from shapely.geometry import box, mapping
    for e in leer_sitios(args.sitios):
        if not e.get("referencia") or (args.solo and f"{e['sitio']}/{e['fecha']}" not in args.solo):
            continue
        salida = REPO / e["referencia"]
        if salida.exists() and not args.rehacer:
            print(f"ya está {e['referencia']}")
            continue
        f = e["fuente"]
        if "effis_ids" in f:
            ruta = REPO / "data/external/r25-madrid/effis"
            if not ruta.exists():
                print(f"sin {rel(ruta)} en esta máquina: {e['sitio']} {e['fecha']} se hace en el portátil")
                continue
            c25 = _modulo("r25_comun", P / "r25-madrid/comun.py")
            geoms = [a["geom"] for a in c25.effis_todos() if a["id"] in f["effis_ids"]]
            origen = [f"EFFIS {i}" for i in f["effis_ids"]]
        else:
            base = REPO / f["ems_dir"]
            if not base.exists():
                print(f"sin {f['ems_dir']} en esta máquina: {e['sitio']} {e['fecha']} se hace en la otra")
                continue
            productos = sorted(p.name for p in base.iterdir() if p.is_dir()) if f["productos"] == "todos" \
                else f["productos"]
            geoms, origen = [], []
            for prod in productos:
                g, fichero = _capa_ems(base, prod)
                geoms += g
                if fichero:
                    origen.append(rel(fichero))
            if f.get("simplificar_grados"):
                geoms = [g.simplify(f["simplificar_grados"], preserve_topology=True) for g in geoms]
        if f.get("recortar_a_caja"):
            # la caja del sitio o, si su ventana ya está elegida, la ventana con ~2,5 km de margen (365 MB -> menos)
            hecha = _escena_hecha({**e, **dict(zip(("sitio", "fecha"), e.get("ventana_de", "/").split("/")))}
                                  if e.get("ventana_de") else e, Path(args.datos).resolve())
            caja_r = e["caja_lonlat"]
            if hecha:
                v = json.loads((REPO / hecha[1]["carpeta"] / "metadatos.json").read_text())["caja_lonlat"]
                caja_r = [v[0] - 0.03, v[1] - 0.03, v[2] + 0.03, v[3] + 0.03]
            caja = box(*caja_r)
            geoms = [shapely.clip_by_rect(g, *caja_r) for g in geoms if g.intersects(caja)]
            geoms = [g for g in geoms if not g.is_empty]
            origen.append(f"recortado a {[round(x, 4) for x in caja_r]}")
        if f["productos"] == "todos":
            # shortcut: los 18 productos de EMSR900 se solapan y unirlos tarda >6 min; se guardan sin unir (al
            # rasterizar da lo mismo: un píxel es quemado si su centro cae en alguno)
            partes = geoms
        else:
            partes = [shapely.unary_union([g.buffer(0) if not g.is_valid else g for g in geoms])]
        props = {"sitio": e["sitio"], "fecha": e["fecha"], "tipo_referencia": e["tipo_referencia"], "origen": origen}
        salida.parent.mkdir(parents=True, exist_ok=True)
        salida.write_text(json.dumps({"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": mapping(g), "properties": props} for g in partes]}))
        print(f"{e['referencia']}: {len(geoms)} polígonos, {salida.stat().st_size / 1e6:.1f} MB")


# ------------------------------------------------------------------ 3. la ventana y las bandas a 10 m

def _items(fecha, bbox, plataforma):
    from pystac_client import Client
    de = _modulo("descargar_escenas", REPO / "scripts/descargar_escenas.py")
    items = Client.open(de.STAC).search(collections=[de.COLECCION], bbox=bbox, datetime=fecha).item_collection()
    items = [it for it in items
             if plataforma is None or it.properties["platform"].replace("sentinel-", "S").upper() == plataforma]
    if not items:
        raise RuntimeError(f"{fecha} {plataforma}: sin escenas en {bbox}")
    return de, items


def _epsg(items, lon):
    """El CRS de la tesela más repetida (sin reproyectar dentro de una tesela); si no viene, la UTM de lon."""
    from collections import Counter
    codigos = [it.properties.get("proj:code") or (f"EPSG:{it.properties['proj:epsg']}"
                                                  if it.properties.get("proj:epsg") else None) for it in items]
    codigos = [c for c in codigos if c]
    return Counter(codigos).most_common(1)[0][0] if codigos else f"EPSG:{32600 + int((lon + 180) // 6) + 1}"


def _caja_utm(caja_lonlat, crs):
    from pyproj import Transformer
    t = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    return t.transform_bounds(*caja_lonlat)


def _caja_lonlat(T, crs, ancho, alto):
    from pyproj import Transformer
    x0, y0 = T.c, T.f
    return [round(v, 5) for v in Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform_bounds(
        x0, y0 - alto * PX, x0 + ancho * PX, y0)]


def _integral(m):
    return np.pad(m.astype(np.int64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))


def _suma(ii, R, C, h, w):
    """La suma de la máscara en las ventanas h×w con esquina (R, C), con su imagen integral."""
    return ii[R + h, C + w] - ii[R, C + w] - ii[R + h, C] + ii[R, C]


def elegir_ventana(e, de, items, crs):
    """(x0, y0) en metros de la UTM: la esquina superior izquierda de la ventana, en múltiplos de 60 m, e info."""
    from odc.stac import load
    from pyproj import Transformer
    from rasterio.features import rasterize
    from scipy import ndimage as ndi
    from shapely.geometry import shape
    W, H = ANCHO * PX, ALTO * PX
    info = {}
    if not e.get("referencia"):
        cx, cy = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(
            (e["caja_lonlat"][0] + e["caja_lonlat"][2]) / 2, (e["caja_lonlat"][1] + e["caja_lonlat"][3]) / 2)
        info["regla"] = "centrada en caja_lonlat (sin referencia)"
        return math.floor((cx - W / 2) / 60) * 60, math.ceil((cy + H / 2) / 60) * 60, info
    gj = json.loads((REPO / e["referencia"]).read_text())
    import shapely
    a_utm = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    ref = [shapely.transform(shape(f["geometry"]), lambda xy: np.column_stack(a_utm.transform(xy[:, 0], xy[:, 1])))
           for f in gj["features"]]
    minx = min(g.bounds[0] for g in ref) - W
    miny = min(g.bounds[1] for g in ref) - H
    maxx = max(g.bounds[2] for g in ref) + W
    maxy = max(g.bounds[3] for g in ref) + H
    a_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    bbox = a_ll.transform_bounds(minx, miny, maxx, maxy)
    ds = load(items, bands=["scl"], bbox=bbox, crs=crs, resolution=20, groupby="solar_day").isel(time=0)
    scl = ds["scl"].values
    T = ds.odc.geobox.affine
    agua, sin_dato = scl == 6, scl == 0
    quemado = rasterize(ref, scl.shape, transform=T, dtype="uint8").astype(bool)
    h, w, paso, mg = H // 20, W // 20, 5, MARGEN_M // 20
    # el agua que cuenta: la que está a ≤ 5 km del quemado (los embalses del incendio, no el mar de al lado)
    agua_cerca = agua & (ndi.distance_transform_edt(~quemado, sampling=20) <= AGUA_CERCA_M)
    R, C = np.meshgrid(np.arange(0, scl.shape[0] - h + 1, paso), np.arange(0, scl.shape[1] - w + 1, paso),
                       indexing="ij")
    iq, ia, inn = _integral(quemado), _integral(agua_cerca), _integral(sin_dato)
    q = _suma(iq, R, C, h, w)
    q_in = _suma(iq, R + mg, C + mg, h - 2 * mg, w - 2 * mg)  # el quemado a ≥ 1 km del borde
    a = _suma(ia, R, C, h, w)
    n = _suma(inn, R, C, h, w)
    ok = n <= 0.01 * h * w
    if not ok.any():
        ok = n <= n.min() + 0.01 * h * w
    if e.get("ancla"):
        lon, lat = e["ancla"]["lonlat"]
        x, y = ~T * Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(lon, lat)
        lab, k = ndi.label(agua)
        yy, xx = np.ogrid[:agua.shape[0], :agua.shape[1]]
        cerca = np.hypot(xx - x, yy - y) * 20 <= e["ancla"]["radio_km"] * 1000
        tam = np.bincount(lab[cerca & agua], minlength=k + 1)
        tam[0] = 0
        if tam.max() > 0:
            filas, cols = np.nonzero(lab == tam.argmax())
            dentro = (R <= filas.min()) & (R + h > filas.max()) & (C <= cols.min()) & (C + w > cols.max())
            info["ancla_agua_ha"] = round(float(tam.max()) * 0.04, 1)
            if (ok & dentro).any():
                ok &= dentro
            else:
                info["ancla"] = "no cabe con ≤ 1 % sin dato: se ignora"
        else:
            info["ancla"] = "sin agua a ≤ radio_km del punto (¿sin dato?): se ignora"
    ok &= q_in >= 0.99 * q_in[ok].max()
    i = np.flatnonzero(ok.ravel())[np.argmax(a.ravel()[ok.ravel()])]
    r, c = R.ravel()[i], C.ravel()[i]
    x0, y0 = T * (c, r)
    info.update(regla="el quemado entero a ≥ 1 km del borde (o el 99 % del máximo que cabe) y, entre esas, la que más "
                      "agua (SCL = 6) a ≤ 5 km del quemado encierra",
                quemado_en_ventana_ha=round(float(q.ravel()[i]) * 0.04, 1),
                quemado_total_ha=round(float(quemado.sum()) * 0.04, 1),
                agua_scl_a_5km_ha=round(float(a.ravel()[i]) * 0.04, 1),
                sin_dato_pct=round(float(n.ravel()[i]) / (h * w) * 100, 2))
    return math.floor(x0 / 60) * 60, math.ceil(y0 / 60) * 60, info


def descargar_escena(e, datos, ventanas):
    from odc.geo.geobox import GeoBox
    from odc.stac import load
    from rasterio.transform import Affine
    clave = f"{e['sitio']}/{e['fecha']}"
    caja = e.get("caja_lonlat")
    if e.get("referencia"):
        gj = json.loads((REPO / e["referencia"]).read_text())
        from shapely.geometry import shape
        b = np.array([shape(f["geometry"]).bounds for f in gj["features"]])
        caja = [b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()]
    de, items = _items(e["fecha"], caja, e.get("plataforma"))
    crs = _epsg(items, (caja[0] + caja[2]) / 2)
    if e.get("ventana_de"):
        v = ventanas[e["ventana_de"]]
        crs, (x0, y0), info = v["crs"], v["esquina_utm"], {"regla": f"la de {e['ventana_de']}"}
    else:
        x0, y0, info = elegir_ventana(e, de, items, crs)
    T = Affine(PX, 0, x0, 0, -PX, y0)
    caja_v = _caja_lonlat(T, crs, ANCHO, ALTO)
    de, items = _items(e["fecha"], caja_v, e.get("plataforma"))  # las teselas que tocan la ventana
    gbox = GeoBox((ALTO, ANCHO), T, crs)
    for intento in range(3):
        try:
            ds = load(items, bands=list(de.ASSETS), geobox=gbox, groupby="solar_day").isel(time=0)
            break
        except Exception as err:  # noqa: BLE001  la red: se reintenta dos veces
            if intento == 2:
                raise
            print(f"{clave}: reintento ({err})")
    escalas = {a: de.escala_offset(items[0], a) for a in de.ASSETS if a != "scl"}
    refl = {de.ASSETS[a]: de.a_reflectancia(ds[a].values, *escalas[a]) for a in escalas}
    sat = items[0].properties["platform"].replace("sentinel-", "S").upper()
    carpeta = datos / "escenas" / e["sitio"] / f"{e['fecha']}_{sat}"
    carpeta.mkdir(parents=True, exist_ok=True)
    perfil = dict(driver="GTiff", width=ANCHO, height=ALTO, crs=crs, transform=T, compress="deflate", tiled=True)
    nombres = list(refl)
    capas = [np.nan_to_num(np.clip(refl[b] * 10000, 1, 65535)).astype("uint16") for b in nombres]
    de.guardar_tif(carpeta / "bandas.tif", capas + [ds["scl"].values.astype("uint16")], {**perfil, "nodata": 0},
                   nombres + ["SCL"], {"ACQUISITION_DATETIME": de.hora_de_adquisicion(items)})
    sin_dato = float((ds["scl"].values == 0).mean() * 100)
    meta = {"coleccion": de.COLECCION, "stac": de.STAC, "crs": crs, "resolucion_m": PX, "tamano_px": [ANCHO, ALTO],
            "esquina_utm": [x0, y0], "caja_lonlat": caja_v, "remuestreo_20m": "vecino más próximo (odc-stac)",
            "ventana": info, "sin_dato_pct": round(sin_dato, 2), "escena": e,
            "productos": [{"id": it.id, "hora_utc": it.datetime.isoformat(), "plataforma": it.properties.get("platform"),
                           "tesela": it.properties.get("grid:code"), "nubes_pct": it.properties.get("eo:cloud_cover")}
                          for it in items]}
    (carpeta / "metadatos.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
    print(f"{clave} -> {rel(carpeta)}  {info}  sin dato {sin_dato:.2f} %", flush=True)
    return clave, {"crs": crs, "esquina_utm": [x0, y0], "carpeta": rel(carpeta)}


def _escena_hecha(e, datos):
    for c in sorted((datos / "escenas" / e["sitio"]).glob(f"{e['fecha']}_*/metadatos.json")):
        m = json.loads(c.read_text())
        return f"{e['sitio']}/{e['fecha']}", {"crs": m["crs"], "esquina_utm": m["esquina_utm"], "carpeta": rel(c.parent)}
    return None


def cmd_descargar(args):
    datos = Path(args.datos).resolve()
    escenas = [e for e in leer_sitios(args.sitios) if not args.solo or f"{e['sitio']}/{e['fecha']}" in args.solo]
    ventanas = {}
    for e in escenas:
        hecha = _escena_hecha(e, datos)
        if hecha:
            ventanas[hecha[0]] = hecha[1]
    # primero las que dan ventana a otras, luego el resto en paralelo
    pendientes = [e for e in escenas if f"{e['sitio']}/{e['fecha']}" not in ventanas]
    madres = [e for e in pendientes if not e.get("ventana_de")]
    hijas = [e for e in pendientes if e.get("ventana_de")]
    for grupo in (madres, hijas):
        with ProcessPoolExecutor(args.procesos) as ex:
            futuros = [ex.submit(descargar_escena, e, datos, ventanas) for e in grupo]
            for e, fu in zip(grupo, futuros):
                try:
                    k, v = fu.result()
                    ventanas[k] = v
                except Exception as err:  # noqa: BLE001  una escena que falla no para las demás
                    print(f"FALLA {e['sitio']}/{e['fecha']}: {type(err).__name__}: {err}", flush=True)


# ------------------------------------------------------------------ 4. los casos

def cmd_casos(args):
    gc = _modulo("generar_casos", REPO / "scripts/generar_casos.py")
    datos = Path(args.datos).resolve()
    renders = dict(true_color="B04-B03-B02 L2A optimized de Copernicus Browser",
                   swir="B12-B8A-B04 HighlightCompressVisualizer(0, 0.4): lineal x2,5 hasta 0,368 y comprimido "
                        "hasta 0,8")
    for bandas in sorted(datos.glob("escenas/*/*/bandas.tif")):
        escena = bandas.parent
        if not (escena / "metadatos.json").exists():  # descarga a medias: metadatos.json se escribe al final
            continue
        if args.solo and f"{escena.parent.name}/{escena.name[:10]}" not in args.solo:
            continue
        if not args.rehacer and all((datos / "casos" / escena.relative_to(datos / "escenas") / f / "caso.json").exists()
                                    for f in FORMATOS):
            continue
        salida = datos / "casos" / escena.relative_to(datos / "escenas")
        refl = gc.leer_reflectancia(bandas)
        base = {"escena": rel(escena), "ganancia": gc.GANANCIA, **renders}
        # oficial-10m: los píxeles de 10 m tal cual
        tc, sw = gc.a_8bit(gc.cb_optimizado(refl, gc.TRUE_COLOR)), gc.a_8bit(gc.highlight_compress(refl, gc.SWIR))
        c = salida / "oficial-10m"
        for nombre, rgb in (("true_color", tc), ("swir", sw)):
            gc.guardar(c, nombre, rgb, "JPEG", **JPEG_OFICIAL)
        (c / "caso.json").write_text(json.dumps({**base, "formato": "JPEG", "resolucion_m": 10, "calidad_jpeg": 90,
                                                 "submuestreo_croma": "4:2:0",
                                                 "remuestreo_20m": "vecino más próximo (B8A, B11, B12 y SCL)",
                                                 "como": "el formato de los pares oficiales (data/reto/LEEME.md)"},
                                                indent=2, ensure_ascii=False))
        # cb-por-defecto-jpg a 20 m: un píxel de cada bloque de 2×2 (las de 20 m vuelven a su valor nativo; las de
        # 10 m, por vecino más próximo, como descargar_escenas.py a 20 m) y JPEG 90 como generar_casos.py
        refl20 = {b: v[1::2, 1::2] for b, v in refl.items()}
        tc, sw = gc.a_8bit(gc.cb_optimizado(refl20, gc.TRUE_COLOR)), gc.a_8bit(gc.highlight_compress(refl20, gc.SWIR))
        c = salida / "cb-por-defecto-jpg"
        for nombre, rgb in (("true_color", tc), ("swir", sw)):
            gc.guardar(c, nombre, rgb, "JPEG", quality=90)
        (c / "caso.json").write_text(json.dumps({**base, "formato": "JPEG", "resolucion_m": 20, "calidad_jpeg": 90,
                                                 "reduccion": "un píxel de cada 2×2 de 10 m ([1::2, 1::2])"},
                                                indent=2, ensure_ascii=False))
        print(f"{rel(salida)}: {', '.join(FORMATOS)}", flush=True)


# ------------------------------------------------------------------ 5. el render que reconoce la app

def cmd_comprobar(args):
    from wildfire.inputs import InputFile, load
    from wildfire.inputs.triage import triage
    datos = Path(args.datos).resolve()
    filas = []
    for caso in sorted(datos.glob("casos/*/*/*/caso.json")):
        c = caso.parent
        if args.solo and f"{c.parent.parent.name}/{c.parent.name[:10]}" not in args.solo:
            continue
        archivos = [InputFile(q.name, q.read_bytes()) for q in (c / "true_color.jpg", c / "swir.jpg")]
        scene = load(archivos, None)
        rep = triage(*archivos)
        fila = dict(caso=rel(c), tamano=list(scene.valid.shape[::-1]),
                    true_color=[scene.true_color_render.name, scene.true_color_render.status],
                    swir=[scene.swir_render.name, scene.swir_render.status],
                    triaje=[rep.renders.true_color.name, rep.renders.swir.name] if rep.renders else None,
                    b04_cuadra=rep.b04_matches, avisos=list(rep.warnings))
        fila["como_el_oficial"] = (fila["true_color"] == ["cb_optimized", "detected"]
                                   and fila["swir"] == ["hcv", "detected"])
        filas.append(fila)
        print(json.dumps(fila, ensure_ascii=False), flush=True)
    (AQUI / args.salida).write_text(json.dumps(filas, indent=1, ensure_ascii=False))
    print(f"{sum(f['como_el_oficial'] for f in filas)}/{len(filas)} casos con True Color L2A optimizada y SWIR "
          f"HighlightCompress detectados")


# ------------------------------------------------------------------ 6. el manifiesto congelado

def _sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as fh:
        for trozo in iter(lambda: fh.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def cmd_manifiesto(args):
    datos = Path(args.datos).resolve()
    sitios, casos, sha = [], [], {}
    for e in leer_sitios(args.sitios):
        hecha = _escena_hecha(e, datos)
        if not hecha:
            print(f"sin escena: {e['sitio']}/{e['fecha']}")
            continue
        escena = REPO / hecha[1]["carpeta"]
        meta = json.loads((escena / "metadatos.json").read_text())
        ref = e.get("referencia")
        if ref and not (REPO / ref).exists():
            print(f"sin referencia en esta máquina: {ref}")
            continue
        notas = e.get("notas", "")
        notas += f" Ventana: {meta['ventana'].get('regla')}; {json.dumps(meta['ventana'], ensure_ascii=False)}."
        notas += f" Sin dato: {meta['sin_dato_pct']} %. Productos: {', '.join(p['id'] for p in meta['productos'])}."
        sitios.append(dict(sitio=e["sitio"], tipo=e["tipo"], embalse=e.get("embalse"), caja_lonlat=meta["caja_lonlat"],
                           crs=meta["crs"], fecha=e["fecha"], referencia=ref, tipo_referencia=e["tipo_referencia"],
                           notas=notas.strip()))
        bandas = escena / "bandas.tif"
        sha[rel(bandas)] = _sha256(bandas)
        if ref:
            sha[ref] = _sha256(REPO / ref)
        for formato in FORMATOS:
            carpeta = datos / "casos" / escena.relative_to(datos / "escenas") / formato
            if not (carpeta / "caso.json").exists():
                print(f"sin caso: {rel(carpeta)}")
                continue
            casos.append(dict(id=f"{e['sitio']}/{e['fecha']}/{formato}", sitio=e["sitio"], tipo=e["tipo"],
                              fecha=e["fecha"], formato=formato, carpeta=rel(carpeta), bandas=rel(bandas),
                              referencia=ref, tipo_referencia=e["tipo_referencia"]))
            for q in sorted(carpeta.iterdir()):
                sha[rel(q)] = _sha256(q)
    manifiesto = {
        "congelada": args.congelada,
        "criterio_de_seleccion": (
            "Batería «oficial»: el formato de los pares oficiales (JPEG 8 bits, calidad 90, croma 4:2:0, 2500×1546 px "
            "a 10 m, True Color L2A optimized y SWIR B12-B8A-B04 HighlightCompress de Copernicus Browser) sobre las "
            "escenas ya conocidas: Sierra Oeste (de diseño: 16 jul de control, 26 jul y 8 ago, con la ventana que "
            "contiene el Burguillo), los 8 incendios de R16 (el día del evento) y las 8 escenas con incendio de R25 "
            "(sin las «aparte» ni las reservas). Referencias, las de R16 (EMS), R25 (EFFIS o EMS) y EMSR900 en Sierra "
            "Oeste. Ventana: con referencia, entre las posiciones con ≤ 1 % sin dato que dejan el quemado entero a "
            "≥ 1 km del borde (si no cabe, el 99 % del máximo que cabe), la que más agua (SCL = 6) a ≤ 5 km del "
            "quemado encierra. Cada escena da «oficial-10m» y, para comparar, el mismo "
            "recorte a 20 m en «cb-por-defecto-jpg». Elegida sin ejecutar ningún detector: solo catálogos, "
            "perímetros y la SCL. La escala no va en el caso: se mide sin escala (la app supone 60 m) y con la del "
            "formato (10 m en oficial-10m; 20 m en cb-por-defecto-jpg)."),
        "sitios": sitios, "casos": casos, "sha256": sha}
    salida = Path(args.salida) if args.salida else AQUI / "casos.json"
    salida.write_text(json.dumps(manifiesto, indent=1, ensure_ascii=False))
    print(f"{len(sitios)} escenas, {len(casos)} casos, {len(sha)} archivos con sha256 -> {salida}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("paso", choices=["sitios", "referencias", "descargar", "casos", "comprobar", "manifiesto"])
    p.add_argument("--sitios", default=str(SITIOS))
    p.add_argument("--datos", default=str(DATOS))
    p.add_argument("--procesos", type=int, default=2)
    p.add_argument("--solo", nargs="*", help="sitio/fecha")
    p.add_argument("--rehacer", action="store_true")
    p.add_argument("--congelada", help="AAAA-MM-DD HH:MM")
    p.add_argument("--salida", help="comprobar: nombre junto a este script; manifiesto: ruta del JSON")
    args = p.parse_args()
    if args.paso == "comprobar" and not args.salida:
        args.salida = "comprobacion.json"
    if args.paso == "manifiesto" and not args.congelada:
        p.error("manifiesto necesita --congelada")
    {"sitios": cmd_sitios, "referencias": cmd_referencias, "descargar": cmd_descargar, "casos": cmd_casos,
     "comprobar": cmd_comprobar, "manifiesto": cmd_manifiesto}[args.paso](args)


if __name__ == "__main__":
    sys.exit(main())
