# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "pyproj", "shapely>=2", "scipy", "pyogrio"]
# ///
"""R32: las fuentes GLOBALES del agua y del vaso de los embalses, sin cuenta. Se descargan una vez por caja y
después dan una máscara en la rejilla de cualquier escena, sin conexión.

Fuentes (clave → archivo en data/external/r32-agua/fuentes/<sitio>/):
  gsw_occurrence, gsw_max_extent, gsw_recurrence, gsw_seasonality (.tif)  JRC Global Surface Water v1.4, 1984-2021
  worldcover (2021, v200) y worldcover2020 (v100) (.tif)                    ESA WorldCover, 10 m
  hrl_waw2018 (.tif)                                                        HRL Water & Wetness 2018 de CLMS, 10 m (EEA)
  osm (.geojson)                         OSM, del extracto diario de Geofabrik (capa gis_osm_water_a_free_1): natural=water,
                                         water=reservoir, landuse=reservoir, riverbank… (Overpass, saturado el 15 oct)
  hydrolakes, gdw, geodar (.geojson)     polígonos de HydroLAKES v1.0, Global Dam Watch v1.0 y GeoDAR v1.1
Los nombres gsw_occurrence.tif, gsw_max_extent.tif y worldcover.tif son los que busca el arnés
(arnes._fuentes_agua) para la verdad «cerca del agua».

Descargar (desde backend/; pyogrio solo hace falta para recortar los shapefiles de osm, hydrolakes, gdw y geodar):
  uv run --with pyogrio python ../research/prototipos/r32-agua-externa/fuentes-globales/fuentes_globales.py \
      --bateria todas|sierra|tres-cantos|r16|r22|madrid|oficiales|lagos [--fuentes gsw_occurrence osm ...] \
      [--procesos 4] [--rehacer]
  ... fuentes_globales.py --sitio otro --caja OESTE SUR ESTE NORTE
  ... fuentes_globales.py --escribir-sitios     (rehace sitios.json; necesita data/external/r25-madrid)
  ... fuentes_globales.py --resumen             (tabla de lo descargado en esta máquina)
  ... fuentes_globales.py --agua salida.json    (ha de agua de cada fuente en cada sitio descargado)
Las cajas de las baterías están en sitios.json; las de «lagos», en ../bateria/SITIOS.json.

En código, sin conexión:
  import fuentes_globales as fg
  m = fg.mascara("gsw_max_extent", crs, transform, (alto, ancho), sitio="sierra-oeste-2026", margen_m=20)
"""
import argparse
import importlib.util
import json
import math
import os
import subprocess
import sys
import threading
import time
import urllib.parse
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
P = AQUI.parents[1]  # research/prototipos
REPO = P.parents[1]
EXT = REPO / "data/external"
DESTINO = EXT / "r32-agua/fuentes"
CRUDO = EXT / "r32-agua/crudo"
SITIOS = AQUI / "sitios.json"
LAGOS = P / "r32-agua-externa/bateria/SITIOS.json"
UA = "indra-challenge-r32/1.0 (investigacion, hackathon)"

GSW = "https://storage.googleapis.com/global-surface-water/downloads2021/{ds}/{ds}_{lon}_{lat}v1_4_2021.tif"
WORLDCOVER = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/{v}/{a}/map/"
              "ESA_WorldCover_10m_{a}_{v}_{ns}{lat:02d}{ew}{lon:03d}_Map.tif")
HRL = ("https://image.discomap.eea.europa.eu/arcgis/rest/services/GioLandPublic/HRL_WaterWetness_2018/ImageServer/"
       "exportImage")
_UN_GEOFABRIK = threading.Lock()
GEOFABRIK = "https://download.geofabrik.de/index-v1.json"
SHP = {  # clave → (zip en crudo/, URL sin cuenta, capa de polígonos dentro del zip, sin extensión)
    "hydrolakes": ("HydroLAKES_polys_v10_shp.zip", "https://data.hydrosheds.org/file/hydrolakes/HydroLAKES_polys_v10_shp.zip",
                   "HydroLAKES_polys_v10_shp/HydroLAKES_polys_v10"),
    "gdw": ("GDW_v1_0_shp.zip", "https://ndownloader.figshare.com/files/47913754", "GDW_v1_0_shp/GDW_reservoirs_v1_0"),
    "geodar": ("GeoDAR_v10_v11.zip", "https://zenodo.org/api/records/6163413/files/GeoDAR_v10_v11.zip/content",
               "GeoDAR_v10_v11/GeoDAR_v11_reservoirs"),
}
GSW_CAPAS = {"gsw_occurrence": "occurrence", "gsw_max_extent": "extent", "gsw_recurrence": "recurrence",
             "gsw_seasonality": "seasonality"}
WC_VERSIONES = {"worldcover": ("v200", 2021), "worldcover2020": ("v100", 2020)}
RASTER = (*GSW_CAPAS, *WC_VERSIONES, "hrl_waw2018")
VECTOR = ("osm", *SHP)
TODAS = RASTER + VECTOR
# Umbrales por defecto de `mascara`: lo que cuenta como agua o vaso en cada fuente.
POR_DEFECTO = {"gsw_occurrence": dict(minimo=1), "gsw_recurrence": dict(minimo=1), "gsw_seasonality": dict(minimo=1),
               "worldcover": dict(clases=(80,)), "worldcover2020": dict(clases=(80,)), "hrl_waw2018": dict(clases=(1, 2))}
ZONAS = {"sierra-oeste-2026": (-4.95, 40.15, -4.05, 40.60), "tres-cantos-2025": (-3.82, 40.54, -3.52, 40.72)}  # descargar_escenas
MARGEN = 0.02  # grados (~2 km) alrededor de la caja de cada sitio: la rejilla de un caso puede salirse un poco
# Las oficiales, con los nombres de sitio de fuentes-calculadas; cajas aproximadas (la exacta la da el examen).
OFICIALES = {"oficial-avila-madrid": (-4.85, 40.05, -3.40, 40.85), "oficial-niebla": (-6.95, 37.20, -6.45, 37.50)}


def archivo(fuente):
    return f"{fuente}.tif" if fuente in RASTER else f"{fuente}.geojson"


def _escribir(ruta, escribir):
    """Escribe con un nombre temporal y lo cambia de golpe: el arnés firma las fuentes por su fecha de cambio."""
    tmp = ruta.with_name(f".{ruta.name}.{os.getpid()}.tmp")
    escribir(tmp)
    os.replace(tmp, ruta)


def _leer_url(url, intentos=4, datos=None, cabeceras=()):
    """Cuerpo de la respuesta con curl (el WFS de EFFIS y Overpass cortan a veces; se reintenta)."""
    orden = ["curl", "-sSfL", "-m", "300", "-A", UA, *sum((["-H", c] for c in cabeceras), [])]
    if datos is not None:
        orden += ["--data-urlencode", datos]
    for i in range(intentos):
        r = subprocess.run([*orden, url], capture_output=True)
        if r.returncode == 0 and r.stdout:
            return r.stdout
        if i == intentos - 1:
            raise RuntimeError(f"{url}: {r.stderr.decode().strip()[:300]}")
        time.sleep(3 * (i + 1))


# ------------------------------------------------------------------ descargar

def _teselas_gsw(ds, caja):
    """Las teselas de 10° de GSW se nombran por su esquina noroeste: 10W_50N cubre 10 O-0 y 40 N-50 N (como R21)."""
    o, s, e, n = caja
    return [GSW.format(ds=ds, lon=f"{abs(lo)}{'W' if lo < 0 else 'E'}", lat=f"{abs(la)}{'N' if la >= 0 else 'S'}")
            for la in range(math.ceil(s / 10) * 10, math.ceil(n / 10) * 10 + 10, 10) if la - 10 < n
            for lo in range(math.floor(o / 10) * 10, math.floor(e / 10) * 10 + 10, 10) if lo < e]


def _teselas_worldcover(v, a, caja):
    """Las de WorldCover son de 3° y se nombran por su esquina suroeste (como R21)."""
    o, s, e, n = caja
    return [WORLDCOVER.format(v=v, a=a, ns="N" if la >= 0 else "S", lat=abs(la), ew="E" if lo >= 0 else "W", lon=abs(lo))
            for la in range(math.floor(s / 3) * 3, math.ceil(n / 3) * 3, 3)
            for lo in range(math.floor(o / 3) * 3, math.ceil(e / 3) * 3, 3)]


def _recortar_cog(urls, caja, ruta):
    """Mosaico de COG remotos recortado a la caja, en su malla lon/lat original (alineada a la de las teselas)."""
    import rasterio
    from rasterio.merge import merge
    fuentes = [rasterio.open("/vsicurl/" + u) for u in urls]
    try:
        datos, T = merge(fuentes, bounds=caja, res=fuentes[0].res, target_aligned_pixels=True)
        perfil = fuentes[0].profile | {"driver": "GTiff", "height": datos.shape[1], "width": datos.shape[2],
                                       "transform": T, "compress": "deflate", "tiled": True, "blockxsize": 512,
                                       "blockysize": 512}
    finally:
        for f in fuentes:
            f.close()

    def escribir(tmp):
        with rasterio.open(tmp, "w", **perfil) as d:
            d.write(datos)
    _escribir(ruta, escribir)
    return dict(url=urls, forma=list(datos.shape[1:]))


def _hrl(caja, ruta, res=10.0, lado=4000):
    """HRL Water & Wetness 2018 (10 m) por el exportImage del ImageServer público de la EEA, en EPSG:3035 y por
    trozos de `lado` px (el servidor da como mucho 15000 × 4100)."""
    import rasterio
    from rasterio.transform import Affine
    from rasterio.warp import transform_bounds
    x0, y0, x1, y1 = transform_bounds("EPSG:4326", "EPSG:3035", *caja, densify_pts=21)
    x0, y0, x1, y1 = (math.floor(x0 / res) * res, math.floor(y0 / res) * res, math.ceil(x1 / res) * res,
                      math.ceil(y1 / res) * res)
    W, H = round((x1 - x0) / res), round((y1 - y0) / res)
    out = np.full((H, W), 255, np.uint8)
    urls = []
    for f0 in range(0, H, lado):
        for c0 in range(0, W, lado):
            w, h = min(lado, W - c0), min(lado, H - f0)
            bx0, by1 = x0 + c0 * res, y1 - f0 * res
            q = dict(bbox=f"{bx0},{by1 - h * res},{bx0 + w * res},{by1}", bboxSR=3035, imageSR=3035, size=f"{w},{h}",
                     format="tiff", pixelType="U8", interpolation="RSP_NearestNeighbor", f="image")
            url = HRL + "?" + urllib.parse.urlencode(q)
            urls.append(url)
            with rasterio.MemoryFile(_leer_url(url)) as mf, mf.open() as s:
                assert (s.width, s.height) == (w, h), f"HRL devolvió {s.width}×{s.height} y se pidió {w}×{h}"
                out[f0:f0 + h, c0:c0 + w] = s.read(1)
    perfil = dict(driver="GTiff", dtype="uint8", count=1, width=W, height=H, crs="EPSG:3035",
                  transform=Affine(res, 0, x0, 0, -res, y1), nodata=255, compress="deflate", tiled=True,
                  blockxsize=512, blockysize=512)

    def escribir(tmp):
        with rasterio.open(tmp, "w", **perfil) as d:
            d.write(out, 1)
    _escribir(ruta, escribir)
    clases, n = np.unique(out, return_counts=True)
    return dict(url=urls[0] if len(urls) == 1 else urls, forma=[H, W], clases_px=dict(zip(map(int, clases), map(int, n))))


def _regiones_geofabrik(caja):
    """Las regiones hoja de Geofabrik con shapefile que tocan la caja (España va por comunidades: su shapefile de
    país es de 2021)."""
    from shapely.geometry import box, shape
    ruta = CRUDO / "geofabrik/index-v1.json"
    with _UN_GEOFABRIK:
        if not ruta.exists():
            ruta.parent.mkdir(parents=True, exist_ok=True)
            _escribir(ruta, lambda tmp: tmp.write_bytes(_leer_url(GEOFABRIK)))
    marco = box(*caja)
    tocadas = {f["properties"]["id"]: f["properties"] for f in json.loads(ruta.read_text())["features"]
               if f.get("geometry") and "shp" in f["properties"].get("urls", {}) and shape(f["geometry"]).intersects(marco)}
    padres = {r.get("parent") for r in tocadas.values()}
    return [r for i, r in tocadas.items() if i not in padres]


def _agua_geofabrik(region):
    """La capa de polígonos de agua (gis_osm_water_a_free_1) de una región, bajada y descomprimida una vez."""
    carpeta = CRUDO / "geofabrik" / region["id"]
    shp = carpeta / "gis_osm_water_a_free_1.shp"
    with _UN_GEOFABRIK:
        if not shp.exists():
            z = CRUDO / "geofabrik" / f"{region['id']}-free.shp.zip"
            if not z.exists():
                _escribir(z, lambda tmp: subprocess.run(["curl", "-sSfL", "-A", UA, "-o", str(tmp), region["urls"]["shp"]],
                                                        check=True))
            with zipfile.ZipFile(z) as zf:
                for m in zf.namelist():
                    if m.startswith("gis_osm_water_a_free_1."):
                        zf.extract(m, carpeta)
    return shp


def _osm(caja, ruta):
    """El agua de OSM (natural=water, water=reservoir, landuse=reservoir, riverbank…) del extracto diario de Geofabrik.
    Overpass estaba saturado el 15 oct (502 y 504 en overpass-api.de y maps.mail.ru): no se usa."""
    import pyogrio
    import shapely
    feats, vistos, urls = [], set(), []
    for region in _regiones_geofabrik(caja):
        meta, _, geoms, campos = pyogrio.raw.read(_agua_geofabrik(region), bbox=tuple(caja))
        urls.append(region["urls"]["shp"])
        col = {c: campos[i] for i, c in enumerate(meta["fields"])}
        for i, wkb in enumerate(geoms):
            if wkb is None or col["osm_id"][i] in vistos:
                continue
            vistos.add(col["osm_id"][i])
            feats.append(dict(type="Feature", geometry=json.loads(shapely.to_geojson(shapely.from_wkb(wkb))),
                              properties=dict(id=str(col["osm_id"][i]), fclass=str(col["fclass"][i]),
                                              name=None if col["name"][i] is None else str(col["name"][i]))))
    if not urls:
        raise RuntimeError("ninguna región de Geofabrik con shapefile toca la caja")
    _escribir(ruta, lambda tmp: tmp.write_text(json.dumps(dict(type="FeatureCollection", features=feats))))
    return dict(url=urls, capa="gis_osm_water_a_free_1", poligonos=len(feats),
                clases={c: sum(f["properties"]["fclass"] == c for f in feats) for c in {f["properties"]["fclass"] for f in feats}})


def _shapefile(clave):
    """La capa de polígonos de `clave`, descomprimida una vez en crudo/ (el zip se baja si no está)."""
    nombre, url, capa = SHP[clave]
    shp = CRUDO / (capa + ".shp")
    if shp.exists():
        return shp
    z = CRUDO / nombre
    if not z.exists():
        CRUDO.mkdir(parents=True, exist_ok=True)
        _escribir(z, lambda tmp: tmp.write_bytes(_leer_url(url)))
    with zipfile.ZipFile(z) as zf:
        for m in zf.namelist():
            if m.startswith(capa + "."):
                zf.extract(m, CRUDO)
    return shp


def _vector(clave, caja, ruta):
    import pyogrio
    import shapely
    from pyproj import Transformer
    from rasterio.warp import transform_bounds
    shp = _shapefile(clave)
    crs = pyogrio.read_info(shp)["crs"] or "EPSG:4326"  # GeoDAR viene en World Cylindrical Equal Area
    bbox = tuple(caja) if crs == "EPSG:4326" else transform_bounds("EPSG:4326", crs, *caja, densify_pts=21)
    meta, _, geoms, campos = pyogrio.raw.read(shp, bbox=bbox)
    a_lonlat = None if crs == "EPSG:4326" else Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    feats = []
    for i, wkb in enumerate(geoms):
        if wkb is None:
            continue
        g = shapely.from_wkb(wkb)
        if a_lonlat is not None:
            g = shapely.transform(g, lambda xy: np.column_stack(a_lonlat.transform(xy[:, 0], xy[:, 1])))
        props = {c: (v.item() if hasattr(v, "item") else v) for c, v in zip(meta["fields"], (f[i] for f in campos))}
        feats.append(dict(type="Feature", geometry=json.loads(shapely.to_geojson(g)), properties=props))
    _escribir(ruta, lambda tmp: tmp.write_text(json.dumps(dict(type="FeatureCollection", features=feats), default=str)))
    return dict(url=SHP[clave][1], capa=SHP[clave][2], poligonos=len(feats))


def descargar(fuente, caja_lonlat, destino):
    """Guarda `fuente` recortada a `caja_lonlat` (oeste, sur, este, norte) en la carpeta `destino`. Devuelve sus
    metadatos (URL, forma o polígonos, bytes y segundos)."""
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    ruta, caja = destino / archivo(fuente), tuple(float(x) for x in caja_lonlat)
    t = time.perf_counter()
    if fuente in GSW_CAPAS:
        meta = _recortar_cog(_teselas_gsw(GSW_CAPAS[fuente], caja), caja, ruta)
    elif fuente in WC_VERSIONES:
        meta = _recortar_cog(_teselas_worldcover(*WC_VERSIONES[fuente], caja), caja, ruta)
    elif fuente == "hrl_waw2018":
        meta = _hrl(caja, ruta)
    elif fuente == "osm":
        meta = _osm(caja, ruta)
    elif fuente in SHP:
        meta = _vector(fuente, caja, ruta)
    else:
        raise ValueError(f"fuente desconocida: {fuente} (hay {', '.join(TODAS)})")
    return meta | dict(archivo=ruta.name, bytes=ruta.stat().st_size, segundos=round(time.perf_counter() - t, 1),
                       descargado=datetime.now(timezone.utc).isoformat(timespec="seconds"))


def descargar_sitio(sitio, caja, fuentes=TODAS, rehacer=False):
    """Todas las `fuentes` de un sitio, con MARGEN grados más por cada lado; anota cada una (o su error) en
    <sitio>/globales.json."""
    caja = [round(caja[0] - MARGEN, 4), round(caja[1] - MARGEN, 4), round(caja[2] + MARGEN, 4), round(caja[3] + MARGEN, 4)]
    carpeta = DESTINO / sitio
    carpeta.mkdir(parents=True, exist_ok=True)
    indice = carpeta / "globales.json"
    previo = json.loads(indice.read_text()) if indice.exists() else {}
    if previo.get("caja") and [round(x, 4) for x in previo["caja"]] != [round(x, 4) for x in caja]:
        print(f"{sitio}: la caja cambia de {previo['caja']} a {list(caja)}: se rehace todo", flush=True)
        previo, rehacer = {}, True
    estado = dict(previo.get("fuentes", {}))
    for f in fuentes:
        ya = carpeta / archivo(f)
        if not rehacer and ya.exists():  # no se reescribe: el arnés firma las fuentes por su fecha de cambio
            estado.setdefault(f, dict(archivo=ya.name, bytes=ya.stat().st_size, previo=True))
            estado[f].pop("error", None)
            continue
        try:
            estado[f] = descargar(f, caja, carpeta)
            print(f"{sitio}/{f}: {estado[f]['bytes'] / 1e6:.1f} MB en {estado[f]['segundos']} s", flush=True)
        except Exception as err:  # noqa: BLE001  una fuente que falla no para las demás: queda anotada
            estado[f] = dict(error=f"{type(err).__name__}: {err}"[:500])
            print(f"{sitio}/{f}: ERROR {estado[f]['error']}", flush=True)
        _escribir(indice, lambda tmp: tmp.write_text(json.dumps(dict(sitio=sitio, caja=list(caja), fuentes=estado),
                                                                indent=1, ensure_ascii=False, default=str)))
    _escribir(indice, lambda tmp: tmp.write_text(json.dumps(dict(sitio=sitio, caja=list(caja), fuentes=estado),
                                                            indent=1, ensure_ascii=False, default=str)))
    return estado


# ------------------------------------------------------------------ máscara en la rejilla de una escena

def _caja_xy(transform, shape):
    """(oeste, sur, este, norte) de la rejilla, en su CRS."""
    from rasterio.transform import array_bounds
    return array_bounds(shape[0], shape[1], transform)


def _caja_de(crs, transform, shape):
    from rasterio.warp import transform_bounds
    return transform_bounds(crs, "EPSG:4326", *_caja_xy(transform, shape), densify_pts=21)


def _sitio_para(fuente, crs, transform, shape):
    """La carpeta descargada con `fuente` cuya caja cubre más de la rejilla (y cuánto cubre, de 0 a 1)."""
    o, s, e, n = _caja_de(crs, transform, shape)
    area = max((e - o) * (n - s), 1e-12)
    mejor, cubre = None, 0.0
    for indice in sorted(DESTINO.glob("*/globales.json")):
        if not (indice.parent / archivo(fuente)).exists():
            continue
        co, cs, ce, cn = json.loads(indice.read_text())["caja"]
        f = max(0.0, min(e, ce) - max(o, co)) * max(0.0, min(n, cn) - max(s, cs)) / area
        if f > cubre:
            mejor, cubre = indice.parent.name, f
    return mejor, cubre


def _agua_raster(fuente, valores, umbral):
    u = POR_DEFECTO.get(fuente, {}) | umbral
    if fuente == "gsw_max_extent":
        return valores == 1
    if fuente in ("gsw_occurrence", "gsw_recurrence"):
        return (valores >= u["minimo"]) & (valores <= 100)
    if fuente == "gsw_seasonality":
        return (valores >= u["minimo"]) & (valores <= 12)
    return np.isin(valores, u["clases"])


def _es_agua(fuente, props):
    """En osm, lo que no es humedal ni glaciar (Geofabrik mete los humedales en la capa del agua)."""
    c = props.get("fclass") or ""
    return fuente != "osm" or not (c.startswith("wetland") or c == "glacier")


def _es_embalse(fuente, props):
    if fuente == "osm":
        return props.get("fclass") == "reservoir"  # Geofabrik: landuse=reservoir o water=reservoir
    if fuente == "hydrolakes":
        return props.get("Lake_type") == 2
    return True  # gdw y geodar solo traen embalses


def mascara(fuente, crs, transform, shape, sitio=None, margen_m=0.0, remuestreo="nearest", solo_embalses=False,
            **umbral):
    """Máscara bool `shape` del agua o del vaso de `fuente` en la rejilla (crs, transform), leída de lo descargado.

    - Umbrales (por defecto, POR_DEFECTO): `minimo` en gsw_occurrence y gsw_recurrence (%, 1) y gsw_seasonality
      (meses, 1); `clases` en worldcover* ((80,)) y hrl_waw2018 ((1, 2): agua permanente y temporal).
    - Vectores (osm, hydrolakes, gdw, geodar): los polígonos con la regla del centro del píxel (osm, sin humedales
      ni glaciares); `solo_embalses`
      deja en osm fclass = reservoir (landuse o water=reservoir) y en hydrolakes Lake_type = 2.
    - `margen_m`: la ensancha esos metros. `remuestreo`: "nearest" o "max" (un píxel grande con algo de agua).
    - `sitio=None`: la carpeta descargada que más cubre; si no cubre toda la rejilla, avisa (fuera queda sin agua).
    """
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import reproject, transform_bounds
    from rasterio.windows import Window, from_bounds
    shape = tuple(int(x) for x in shape)
    if sitio is None:
        sitio, cubre = _sitio_para(fuente, crs, transform, shape)
        if sitio is None:
            raise FileNotFoundError(f"no hay {fuente} descargada que cubra la rejilla")
        if cubre < 0.999:
            print(f"aviso: {fuente} de {sitio} cubre el {cubre:.1%} de la rejilla", file=sys.stderr)
    ruta = DESTINO / sitio / archivo(fuente)
    if fuente in RASTER:
        with rasterio.open(ruta) as s:
            b = transform_bounds(crs, s.crs, *_caja_xy(transform, shape), densify_pts=21)
            v = from_bounds(*b, s.transform)
            v = Window(math.floor(v.col_off) - 2, math.floor(v.row_off) - 2, math.ceil(v.width) + 5, math.ceil(v.height) + 5)
            valores = s.read(1, window=v, boundless=True, fill_value=0)
            src_T, src_crs = s.window_transform(v), s.crs
        agua = _agua_raster(fuente, valores, umbral).astype(np.uint8)
        out = np.zeros(shape, np.uint8)
        reproject(agua, out, src_transform=src_T, src_crs=src_crs, dst_transform=transform, dst_crs=crs,
                  resampling=getattr(Resampling, remuestreo))
        m = out > 0
    else:
        import shapely
        from pyproj import Transformer
        from rasterio.features import rasterize
        from shapely.geometry import box, shape as geom
        o, s_, e, n = _caja_de(crs, transform, shape)
        marco = box(o, s_, e, n).buffer(0.01)
        gs = [geom(f["geometry"]) for f in json.loads(ruta.read_text())["features"]
              if (_es_embalse(fuente, f["properties"]) if solo_embalses else _es_agua(fuente, f["properties"]))]
        gs = [g for g in gs if g.intersects(marco)]
        to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        gs = [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for g in gs]
        m = (rasterize(gs, shape, transform=transform, all_touched=remuestreo == "max", dtype="uint8").astype(bool)
             if gs else np.zeros(shape, bool))
    return ensanchar(m, margen_m, transform) if margen_m > 0 and m.any() else m


def ensanchar(m, metros, transform):
    """`m` ensanchada `metros` (distancia euclídea exacta), calculada trozo a trozo en la caja de cada mancha más el
    margen: igual que la distancia en toda la rejilla y unas 7 veces más rápida con poca agua (0,38 s frente a 2,68 s
    con GSW a 9930 × 6141, medido en el portátil)."""
    from scipy import ndimage as ndi
    py, px = math.hypot(transform.b, transform.e), math.hypot(transform.a, transform.d)
    ry, rx = math.ceil(metros / py) + 1, math.ceil(metros / px) + 1
    lab, _ = ndi.label(m)
    out = m.copy()
    for f, c in ndi.find_objects(lab):
        s = (slice(max(f.start - ry, 0), f.stop + ry), slice(max(c.start - rx, 0), c.stop + rx))
        out[s] |= ndi.distance_transform_edt(~m[s], sampling=(py, px)) <= metros
    return out


# ------------------------------------------------------------------ los sitios de las baterías

def _cargar(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


def escribir_sitios():
    """sitios.json con la caja de cada sitio de las baterías, con los nombres de sitio del arnés (caso.sitio)."""
    out = {s: dict(caja=list(c), baterias=["sierra", "nubladas"] if s.startswith("sierra") else ["tres-cantos"])
           for s, c in ZONAS.items()}
    inc16 = _cargar("r16_incendios", P / "r16-generalizacion/incendios.py")
    for f in inc16.INCENDIOS:
        if not f["id"].startswith("sierra"):
            out[f["id"]] = dict(caja=list(f["bbox"]), baterias=["r16"])
    sys.path.insert(0, str(P / "r22-trampas"))
    import sitios as s22
    for s in s22.SITIOS:
        out[s] = dict(caja=list(s22.bbox(s)), baterias=["r22"])
    c25 = _cargar("r25_comun", P / "r25-madrid/comun.py")
    for inc in c25.incendios(con_reservas=True):
        out[inc["id"]] = dict(caja=c25.caja(inc), baterias=["madrid"])
    for s, c in OFICIALES.items():
        out[s] = dict(caja=list(c), baterias=["oficiales"])
    out["oficial-la-mierla"] = dict(caja=out["la-mierla-2026"]["caja"], baterias=["oficiales"])
    SITIOS.write_text(json.dumps(dict(_leeme="Cajas (oeste, sur, este, norte; lon/lat) de los sitios de cada batería, "
                                      "con el nombre de sitio del arnés. Las oficiales son aproximadas.", sitios=out),
                                 indent=1, ensure_ascii=False))
    return out


def _sitios_lagos():
    """Las cajas de ../bateria/SITIOS.json, la acepte en {sitio: caja}, {sitio: {caja|bbox}} o una lista."""
    if not LAGOS.exists():
        raise SystemExit(f"aún no existe {LAGOS}")
    d = json.loads(LAGOS.read_text())
    filas = d.get("sitios", d) + d.get("reservas", []) if isinstance(d, dict) and "sitios" in d else d
    if isinstance(filas, dict):
        filas = [dict(sitio=k, **(v if isinstance(v, dict) else dict(caja=v))) for k, v in filas.items()
                 if not k.startswith("_")]
    out = {}
    for f in filas:
        nombre = f.get("sitio") or f.get("id") or f.get("nombre")
        caja = f.get("caja") or f.get("caja_lonlat") or f.get("bbox")
        if nombre and caja:
            out[nombre] = dict(caja=[float(x) for x in caja], baterias=["lagos"])
    return out


def sitios_de(bateria):
    todos = json.loads(SITIOS.read_text())["sitios"]
    if bateria == "lagos":
        return _sitios_lagos()
    if bateria == "todas":
        extra = _sitios_lagos() if LAGOS.exists() else {}
        return todos | {k: v for k, v in extra.items() if k not in todos}
    return {k: v for k, v in todos.items() if bateria in v["baterias"]}


def resumen():
    """Tabla Markdown, por fuente, de lo descargado en esta máquina: sitios con ella, errores y tamaño."""
    filas = {f: [] for f in TODAS}
    for indice in sorted(DESTINO.glob("*/globales.json")):
        for f, e in json.loads(indice.read_text())["fuentes"].items():
            filas.setdefault(f, []).append((indice.parent.name, e))
    lineas = ["| fuente | sitios | errores | MB en total | mayor (sitio) | segundos máx. |", "|---|---|---|---|---|---|"]
    for f, lista in filas.items():
        ok = [(s, e) for s, e in lista if "error" not in e]
        mayor = max(ok, key=lambda x: x[1]["bytes"], default=None)
        lineas.append(f"| {f} | {len(ok)} | {len(lista) - len(ok)} | {sum(e['bytes'] for _, e in ok) / 1e6:.1f} | "
                      + (f"{mayor[1]['bytes'] / 1e6:.1f} ({mayor[0]})" if mayor else "—") + " | "
                      + f"{max((e.get('segundos', 0) for _, e in ok), default=0)} |")
    return "\n".join(lineas)


def agua_por_sitio(res=30.0):
    """Hectáreas de agua o vaso de cada fuente (umbrales por defecto) en la caja de cada sitio descargado, en una
    rejilla UTM de `res` m: la comprobación de que cada descarga trae algo y de cuánto difieren las fuentes."""
    from pyproj import Transformer
    from rasterio.transform import Affine
    out = {}
    for indice in sorted(DESTINO.glob("*/globales.json")):
        d = json.loads(indice.read_text())
        o, s, e, n = d["caja"]
        crs = f"EPSG:{(32600 if s >= 0 else 32700) + int(((o + e) / 2 + 180) // 6) + 1}"
        xs, ys = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform([o, e, o, e], [s, s, n, n])
        T = Affine(res, 0, min(xs), 0, -res, max(ys))
        forma = (int((max(ys) - min(ys)) / res), int((max(xs) - min(xs)) / res))
        out[d["sitio"]] = {f: (round(float(mascara(f, crs, T, forma, sitio=d["sitio"]).sum() * res * res / 1e4), 1)
                               if "error" not in e_ else None) for f, e_ in d["fuentes"].items()}
        print(d["sitio"], out[d["sitio"]], flush=True)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bateria", choices=("todas", "sierra", "tres-cantos", "r16", "r22", "madrid", "oficiales", "lagos"))
    p.add_argument("--sitio", action="append", help="un sitio de sitios.json, o uno nuevo con --caja")
    p.add_argument("--caja", nargs=4, type=float, metavar=("OESTE", "SUR", "ESTE", "NORTE"))
    p.add_argument("--fuentes", nargs="+", default=list(TODAS), choices=TODAS)
    p.add_argument("--procesos", type=int, default=3, help="sitios a la vez")
    p.add_argument("--rehacer", action="store_true")
    p.add_argument("--escribir-sitios", action="store_true")
    p.add_argument("--resumen", action="store_true", help="la tabla de lo descargado en esta máquina")
    p.add_argument("--agua", help="escribe en este JSON las ha de agua de cada fuente en cada sitio descargado")
    a = p.parse_args()
    if a.resumen:
        print(resumen())
        return
    if a.agua:
        Path(a.agua).write_text(json.dumps(agua_por_sitio(), indent=1, ensure_ascii=False))
        return
    if a.escribir_sitios:
        print(json.dumps(escribir_sitios(), ensure_ascii=False)[:2000])
        return
    sitios = sitios_de(a.bateria) if a.bateria else {}
    for s in a.sitio or []:
        sitios[s] = dict(caja=a.caja) if a.caja else (json.loads(SITIOS.read_text())["sitios"].get(s) or _sitios_lagos()[s])
    if not sitios:
        p.error("di --bateria o --sitio")
    print(f"{len(sitios)} sitios × {len(a.fuentes)} fuentes", flush=True)
    with ThreadPoolExecutor(a.procesos) as ex:
        estados = dict(zip(sitios, ex.map(lambda kv: descargar_sitio(kv[0], kv[1]["caja"], a.fuentes, a.rehacer),
                                          sitios.items())))
    malos = {f"{s}/{f}": e["error"] for s, st in estados.items() for f, e in st.items() if "error" in e}
    print(f"hecho: {len(estados)} sitios; {len(malos)} fuentes con error", flush=True)
    for k, v in malos.items():
        print(f"  {k}: {v}", flush=True)


if __name__ == "__main__":
    main()
