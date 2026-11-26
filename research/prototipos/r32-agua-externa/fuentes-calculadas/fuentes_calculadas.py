"""R32: las fuentes de España y las calculadas del vaso de los embalses, con la interfaz de las fuentes globales.

Fuentes (`FUENTES_CALCULADAS`), cada una en data/external/r32-agua/fuentes/<sitio>/<fuente>.tif (uint8, UTM):
- `miteco_embalse`: el polígono de cada embalse del Inventario de Presas y Embalses del MITECO, que dibuja el embalse
  a máximo nivel normal (NMN): el vaso oficial. Se lee de la copia nacional `_descargas/miteco/embalses.geojson.gz`
  (la hace `convertir-miteco`; la descarga del MITECO pide hoy un ALTCHA en el navegador).
- `apa_albufeira`: las albufeiras de águas públicas de la APA (Portugal continental; SNIAmb, ArcGIS REST, sin
  cuenta), con su NPA (nível de pleno armazenamento, el NMN portugués).
- `ign_agua`: las aguas estancadas (embalses, lagos y lagunas) del WFS INSPIRE de hidrografía del IGN (CC BY 4.0).
- `mdt_vaso`: lo conectado a cada embalse del MITECO o de la APA por debajo de su cota NMN o NPA (la del inventario o,
  si no la trae, la mediana del MDT en el borde del polígono), sobre Copernicus DEM GLO-30 (AWS, sin cuenta), a ≤ 500 m
  del polígono.
- `s2_agua_max`: el agua de la temporada con Sentinel-2 L2A (Earth Search, sin cuenta): banda 1, en cuántas fechas
  con ≤ 10 % de nubes de los 150 días anteriores hay agua (B8A < 0,08 y B12 < 0,07 en masas de ≥ 1 ha, o SCL = 6);
  banda 2, cuántas fechas se vieron sin nube. La máscara es «agua en ≥ 2 fechas»: el nivel lleno de este año.

Interfaz (la de las globales):
    preparar(fuente, caja_lonlat, fecha, destino) -> Path   # con conexión; escribe destino/<fuente>.tif
    mascara(fuente, crs, transform, shape) -> ndarray bool  # sin conexión, en la rejilla de la escena
    candidatas()                                             # las fuentes como candidatas del arnés (USO.md)
`fuente` en `mascara` es el nombre (une todos los sitios preparados que tocan la rejilla) o «<sitio>/<nombre>».

Uso, desde backend/ (las preparaciones, en el minipc):
    P=../research/prototipos/r32-agua-externa/fuentes-calculadas/fuentes_calculadas.py
    uv run --with pyshp python $P convertir-miteco <egis_embalse_geoetrs89.shp>   # una vez, con el shapefile
    uv run python $P sitios sierra nubladas r16 r22 madrid     # las cajas de los casos de esta máquina → sitios.json
    uv run python $P preparar --bateria sierra|nubladas|r16|r22|madrid|oficiales|lagos|todas [--fuente F ...]
                              [--procesos N] [--rehacer]
    uv run python $P preparar --sitio NOMBRE --caja O S E N --fecha AAAA-MM-DD [--fuente F ...]
    uv run python $P tiempo                                    # lo que tarda `mascara` a 3864×2564 y a 9930×6141
"""
import argparse
import gzip
import json
import math
import os
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import rasterio
from pyproj import CRS, Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.vrt import WarpedVRT
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import Window, from_bounds
from scipy import ndimage as ndi

warnings.filterwarnings("ignore")
for _k, _v in dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                   GDAL_HTTP_MAX_RETRY="6", GDAL_HTTP_RETRY_DELAY="2", GDAL_HTTP_MULTIRANGE="YES",
                   GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES", VSI_CACHE="TRUE").items():
    os.environ.setdefault(_k, _v)

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
FUENTES = REPO / "data/external/r32-agua/fuentes"
MITECO = FUENTES / "_descargas/miteco/embalses.geojson.gz"
SITIOS = AQUI / "sitios.json"
LAGOS = AQUI.parent / "bateria/SITIOS.json"
FUENTES_CALCULADAS = ("miteco_embalse", "apa_albufeira", "ign_agua", "mdt_vaso", "s2_agua_max")
UMBRAL = {"s2_agua_max": 1}  # la máscara es valor > umbral: agua en ≥ 2 fechas
RES = {"s2_agua_max": 20.0}  # el resto, a 10 m
MARGEN_M = 2000.0  # alrededor de la caja: cubre los desplazamientos de 40 m y las franjas de 60 m
MIN_VASO_HA = 20.0  # el vaso del MDT, solo para embalses de al menos esto
MAX_DIF_COTA_M = 10.0  # si la cota del MITECO se aleja más que esto de la del borde, se usa la del borde
VASO_M = 500.0  # el vaso del MDT no se aleja más de esto del polígono (aguas abajo de la presa también hay cotas bajas)
DIAS = 150  # la temporada de s2_agua_max: los 5 meses anteriores
NUBES = 10  # eo:cloud_cover máximo de la escena
MAX_FECHAS = 24  # como mucho estas fechas, repartidas en la temporada
STAC = "https://earth-search.aws.element84.com/v1/search"
DEM = ("https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/"
       "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif")
APA = ("https://sniambgeoogc.apambiente.pt/getogc/rest/services/SNIAmb/Albufeiras_AguasPublicas/MapServer/0/query"
       "?where=1%3D1&geometry={o},{s},{e},{n}&geometryType=esriGeometryEnvelope&inSR=4326"
       "&spatialRel=esriSpatialRelIntersects&outFields=nome,npa,area_ha&outSR=4326&f=geojson&resultOffset={i}")
PORTUGAL = (-9.6, 36.9, -6.1, 42.2)  # solo se pregunta a la APA si la caja toca esto
IGN_WFS = ("https://servicios.idee.es/wfs-inspire/hidrografia?service=WFS&version=2.0.0&request=GetFeature"
           "&typeNames=hy-p:StandingWater&count={n}&startIndex={i}&bbox={s},{o},{n_},{e},urn:ogc:def:crs:EPSG::4258")
OFICIALES = {  # las huellas de las imágenes oficiales que dio el registro del examen (examen/<par>/registro.json,
    # esquinas_lonlat), unidas a las cajas aproximadas del encargo. Tres Cantos va aquí porque es de la biblioteca de
    # referencia y no está en ninguna batería del arnés.
    "tres-cantos-2025": dict(caja=[-3.82, 40.54, -3.52, 40.72], fecha="2025-08-10"),
    "oficial-avila-madrid": dict(caja=[-4.937, 40.05, -3.40, 40.85], fecha="2026-07-26"),
    "oficial-niebla": dict(caja=[-6.95, 37.20, -6.45, 37.578], fecha="2026-08-08"),
    "oficial-la-mierla": dict(caja=[-3.421, 40.9025, -2.696, 41.2695], fecha="2026-07-21"),
}


# ------------------------------------------------------------------ rejillas y archivos

def rejilla_sitio(caja, res):
    """(crs, transform, forma) de una rejilla UTM de `res` m que cubre la caja lon/lat con MARGEN_M."""
    o, s, e, n = caja
    zona = int(((o + e) / 2 + 180) // 6) + 1
    crs = CRS.from_epsg((32600 if (s + n) / 2 >= 0 else 32700) + zona)
    x0, y0, x1, y1 = transform_bounds("EPSG:4326", crs, o, s, e, n, densify_pts=21)
    x0, y0 = math.floor((x0 - MARGEN_M) / res) * res, math.floor((y0 - MARGEN_M) / res) * res
    x1, y1 = math.ceil((x1 + MARGEN_M) / res) * res, math.ceil((y1 + MARGEN_M) / res) * res
    return crs.to_string(), Affine(res, 0, x0, 0, -res, y1), (int((y1 - y0) / res), int((x1 - x0) / res))


def _guardar(ruta, bandas, crs, T, **etiquetas):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    bandas = [np.asarray(b, np.uint8) for b in (bandas if isinstance(bandas, list) else [bandas])]
    tmp = ruta.with_suffix(f".{os.getpid()}.tmp.tif")
    with rasterio.open(tmp, "w", driver="GTiff", width=bandas[0].shape[1], height=bandas[0].shape[0],
                       count=len(bandas), dtype="uint8", crs=crs, transform=T, compress="deflate", tiled=True,
                       blockxsize=512, blockysize=512) as d:
        for i, b in enumerate(bandas, 1):
            d.write(b, i)
        d.update_tags(**{k: json.dumps(v, ensure_ascii=False) for k, v in etiquetas.items()})
    os.replace(tmp, ruta)
    return ruta


# ------------------------------------------------------------------ MITECO: el inventario de presas y embalses

def convertir_miteco(shp):
    """El shapefile del inventario (EPSG:4258) → embalses.geojson.gz, nacional, con los campos que se usan."""
    import shapefile  # pyshp: solo aquí (uv run --with pyshp)
    r = shapefile.Reader(str(shp).removesuffix(".shp"), encoding="latin-1")
    feats = []
    for sr in r.iterShapeRecords():
        d = sr.record.as_dict()
        g = sr.shape.__geo_interface__
        g = json.loads(json.dumps(g), parse_float=lambda x: round(float(x), 6))
        feats.append(dict(type="Feature", geometry=g, properties={k: d[k] for k in
                                                                 ("CODIGO", "NOMBRE", "NMN_SUP", "NMN_COTA", "TIPO_EMBAL")}))
    MITECO.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(MITECO, "wt", encoding="utf-8") as f:
        json.dump(dict(type="FeatureCollection", features=feats, fuente=str(Path(shp).name)), f, ensure_ascii=False)
    print(f"{len(feats)} embalses → {MITECO} ({MITECO.stat().st_size / 1e6:.1f} MB)")


def embalses_miteco(caja):
    """[(geometría lon/lat, propiedades)] de los embalses del MITECO que tocan la caja."""
    from shapely.geometry import box, shape
    with gzip.open(MITECO, "rt", encoding="utf-8") as f:
        fc = json.load(f)
    b = box(*caja)
    out = []
    for ft in fc["features"]:
        g = shape(ft["geometry"])
        if g.intersects(b):
            out.append((g, ft["properties"]))
    return out


def embalses_apa(caja):
    """[(geometría lon/lat, propiedades como las del MITECO)] de las albufeiras de la APA que tocan la caja."""
    from shapely.geometry import box, shape
    if not box(*caja).intersects(box(*PORTUGAL)):
        return []
    out = []
    while True:
        d = json.loads(_leer_url(APA.format(o=caja[0], s=caja[1], e=caja[2], n=caja[3], i=len(out))))
        out += [(shape(f["geometry"]), dict(NOMBRE=f["properties"]["nome"], NMN_COTA=f["properties"].get("npa"),
                                            TIPO_EMBAL="Albufeira (APA)")) for f in d["features"] if f.get("geometry")]
        if not d.get("exceededTransferLimit") or not d["features"]:
            return out


def _preparar_apa(caja, fecha, destino):
    crs, T, forma = rejilla_sitio(caja, 10.0)
    emb = embalses_apa(caja)
    m = _poligonos_a_rejilla([g for g, _ in emb], crs, T, forma)
    return _guardar(destino / "apa_albufeira.tif", m, crs, T, fuente="APA, SNIAmb Albufeiras_AguasPublicas",
                    embalses=[p["NOMBRE"] for _, p in emb])


def _poligonos_a_rejilla(geoms, crs, T, forma):
    """Rasteriza geometrías lon/lat (las pasa a `crs`)."""
    from shapely.ops import transform as transformar
    inv = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
    gs = [transformar(inv, g) for g in geoms if not g.is_empty]
    if not gs:
        return np.zeros(forma, bool)
    return rasterize(((g, 1) for g in gs), out_shape=forma, transform=T, fill=0, dtype="uint8").astype(bool)


def _preparar_miteco(caja, fecha, destino):
    crs, T, forma = rejilla_sitio(caja, 10.0)
    emb = embalses_miteco(caja)
    m = _poligonos_a_rejilla([g for g, _ in emb], crs, T, forma)
    return _guardar(destino / "miteco_embalse.tif", m, crs, T, fuente="MITECO, Inventario de Presas y Embalses",
                    embalses=[p["NOMBRE"] for _, p in emb])


# ------------------------------------------------------------------ IGN: WFS INSPIRE de hidrografía

def _leer_url(url, intentos=8, timeout=180):
    """El WFS del IGN devuelve a veces una excepción («Can not call next()…»): se reintenta."""
    import httpx
    ultimo = None
    for i in range(intentos):
        try:
            r = httpx.get(f"{url}&r32={i}{time.time_ns()}", timeout=timeout, follow_redirects=True,
                          headers={"User-Agent": "Mozilla/5.0 (r32 fuentes calculadas)"})
            if r.status_code == 200 and b"ExceptionReport" not in r.content[:2000]:
                return r.content
            ultimo = f"{r.status_code} {r.content[:200]!r}"
        except httpx.HTTPError as e:
            ultimo = repr(e)
        time.sleep(2 + 2 * i)
    raise RuntimeError(f"no responde {url[:120]}…: {ultimo}")


def _gml_poligonos(xml):
    """[(tipo, nombre, Polygon lon/lat)] de un GetFeature GML 3.2 de hy-p:StandingWater (posList en lat lon)."""
    import re

    from shapely.geometry import Polygon
    out = []
    for m in re.findall(rb"<hy-p:StandingWater .*?</hy-p:StandingWater>", xml, re.S):
        tipo = re.search(rb"<hy-p:localType>.*?>([^<]*)</gmd:LocalisedCharacterString>", m, re.S)
        nombre = re.search(rb"<gn:text>([^<]*)</gn:text>", m)
        for pol in re.findall(rb"<gml:Polygon.*?</gml:Polygon>", m, re.S):
            anillos = []
            for pl in re.findall(rb"<gml:posList[^>]*>([^<]*)</gml:posList>", pol):
                v = np.array(pl.split(), float).reshape(-1, 2)
                anillos.append(v[:, ::-1] if v[0, 0] > 25 else v)  # EPSG:4258 en lat lon
            if anillos and len(anillos[0]) >= 4:
                out.append(((tipo.group(1).decode() if tipo else ""), (nombre.group(1).decode() if nombre else ""),
                            Polygon(anillos[0], anillos[1:]).buffer(0)))
    return out


def aguas_ign(caja, pagina=500):
    """Las aguas estancadas del IGN en la caja, paginando."""
    o, s, e, n = caja
    out, i = [], 0
    while True:
        xml = _leer_url(IGN_WFS.format(n=pagina, i=i, s=s, o=o, n_=n, e=e))
        pols = _gml_poligonos(xml)
        miembros = xml.count(b"<wfs:member")
        out += pols
        if miembros < pagina:
            return out
        i += pagina


def _preparar_ign(caja, fecha, destino):
    crs, T, forma = rejilla_sitio(caja, 10.0)
    pols = aguas_ign(caja)
    m = _poligonos_a_rejilla([g for _, _, g in pols], crs, T, forma)
    tipos = {}
    for t, _, _ in pols:
        tipos[t] = tipos.get(t, 0) + 1
    return _guardar(destino / "ign_agua.tif", m, crs, T, fuente="IGN, WFS INSPIRE hidrografía, hy-p:StandingWater",
                    tipos=tipos)


# ------------------------------------------------------------------ el vaso del MDT

def dem_en_rejilla(caja, crs, T, forma):
    """Copernicus DEM GLO-30 (AWS, sin cuenta) en la rejilla, bilineal; NaN donde no hay."""
    o, s, e, n = transform_bounds(crs, "EPSG:4326", T.c, T.f + T.e * forma[0], T.c + T.a * forma[1], T.f, densify_pts=21)
    out = np.full(forma, np.nan, np.float32)
    for lat in range(math.floor(s), math.floor(n) + 1):
        for lon in range(math.floor(o), math.floor(e) + 1):
            url = DEM.format(ns="N" if lat >= 0 else "S", lat=abs(lat), ew="E" if lon >= 0 else "W", lon=abs(lon))
            try:
                with rasterio.open(f"/vsicurl/{url}") as src, WarpedVRT(src, crs=crs, transform=T, width=forma[1],
                                                                        height=forma[0], resampling=Resampling.bilinear,
                                                                        src_nodata=src.nodata, nodata=np.nan,
                                                                        dtype="float32") as vrt:
                    d = vrt.read(1)
            except rasterio.errors.RasterioIOError:
                continue  # mar: la tesela no existe
            hueco = np.isnan(out) & ~np.isnan(d)
            out[hueco] = d[hueco]
    return out


def _borde_mediana(g_utm, dem, T):
    """Mediana del MDT sobre el borde exterior del polígono, cada 10 m."""
    import shapely
    anillo = g_utm.exterior if g_utm.geom_type == "Polygon" else max(g_utm.geoms, key=lambda p: p.area).exterior
    pts = shapely.line_interpolate_point(anillo, np.arange(0, anillo.length, 10.0))
    xy = shapely.get_coordinates(pts)
    c, f = (~T) * (xy[:, 0], xy[:, 1])
    c, f = np.floor(c).astype(int), np.floor(f).astype(int)
    ok = (f >= 0) & (f < dem.shape[0]) & (c >= 0) & (c < dem.shape[1])
    v = dem[f[ok], c[ok]]
    v = v[~np.isnan(v)]
    return float(np.median(v)) if v.size else None


def vaso_mdt(caja, crs, T, forma, dem=None):
    """(vaso bool, [cotas por embalse]): lo conectado a cada embalse del MITECO o de la APA por debajo de su NMN o NPA."""
    from shapely.geometry import box
    from shapely.ops import transform as transformar
    dem = dem_en_rejilla(caja, crs, T, forma) if dem is None else dem
    inv = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
    marco = box(T.c, T.f + T.e * forma[0], T.c + T.a * forma[1], T.f)
    vaso = np.zeros(forma, bool)
    cotas = []
    for g, p in embalses_miteco(caja) + embalses_apa(caja):
        gu = transformar(inv, g)
        if gu.is_empty or not gu.intersects(marco):
            continue
        if gu.area < MIN_VASO_HA * 1e4 or p.get("TIPO_EMBAL") == "Embalse de balsa":
            continue  # el MDT de 30 m no da el vaso de un embalse pequeño, y una balsa está por encima del terreno
        cota_borde = _borde_mediana(gu, dem, T)
        cota = p.get("NMN_COTA") or 0
        if cota <= 0 or cota_borde is None or abs(cota - cota_borde) > MAX_DIF_COTA_M:
            cota = cota_borde  # sin cota, o una cota imposible (PIÉLAGO trae 880629,5)
        reg = dict(nombre=p["NOMBRE"], cota_miteco=p.get("NMN_COTA"), cota_borde=cota_borde, cota=cota,
                   poligono_ha=round(gu.area / 1e4, 1))
        if cota is not None:
            x0, y0, x1, y1 = gu.buffer(VASO_M).bounds
            c0, f0 = (~T) * (x0, y1)
            c1, f1 = (~T) * (x1, y0)
            sl = (slice(max(int(f0), 0), min(int(f1) + 1, forma[0])), slice(max(int(c0), 0), min(int(c1) + 1, forma[1])))
            Tv = T * Affine.translation(sl[1].start, sl[0].start)
            fv = (sl[0].stop - sl[0].start, sl[1].stop - sl[1].start)
            if fv[0] > 0 and fv[1] > 0:
                poli = rasterize([(gu, 1)], out_shape=fv, transform=Tv, fill=0, dtype="uint8").astype(bool)
                zona = rasterize([(gu.buffer(VASO_M), 1)], out_shape=fv, transform=Tv, fill=0, dtype="uint8").astype(bool)
                d = dem[sl]
                bajo = zona & (d <= cota)
                lab, _ = ndi.label(bajo, np.ones((3, 3), bool))
                ids = np.unique(lab[poli & bajo])
                v = np.isin(lab, ids[ids > 0])
                vaso[sl] |= v
                reg["vaso_ha"] = round(float(v.sum() * abs(T.a * T.e) / 1e4), 1)
        cotas.append(reg)
    return vaso, cotas


def _preparar_mdt(caja, fecha, destino):
    crs, T, forma = rejilla_sitio(caja, 10.0)
    vaso, cotas = vaso_mdt(caja, crs, T, forma)
    (destino / "mdt_vaso_cotas.json").parent.mkdir(parents=True, exist_ok=True)
    (destino / "mdt_vaso_cotas.json").write_text(json.dumps(cotas, ensure_ascii=False, indent=1))
    return _guardar(destino / "mdt_vaso.tif", vaso, crs, T, fuente="Copernicus DEM GLO-30 + MITECO (NMN)",
                    embalses=len(cotas))


# ------------------------------------------------------------------ el agua máxima de la temporada (Sentinel-2)

def escenas_s2(caja, fecha):
    """{día: [items]} de sentinel-2-c1-l2a con ≤ NUBES % en los DIAS anteriores a `fecha`, a lo sumo MAX_FECHAS días."""
    import httpx
    f = date.fromisoformat(fecha)
    cuerpo = dict(collections=["sentinel-2-c1-l2a"], bbox=list(caja), limit=200,
                  datetime=f"{f - timedelta(days=DIAS)}T00:00:00Z/{f - timedelta(days=1)}T23:59:59Z",
                  query={"eo:cloud_cover": {"lte": NUBES}})
    items, url = [], STAC
    while url:
        for i in range(6):
            try:
                r = httpx.post(url, json=cuerpo, timeout=120)
                r.raise_for_status()
                break
            except httpx.HTTPError:
                if i == 5:
                    raise
                time.sleep(3 * (i + 1))
        d = r.json()
        items += d["features"]
        sig = next((lk for lk in d.get("links", []) if lk.get("rel") == "next"), None)
        url, cuerpo = (sig["href"], sig.get("body", cuerpo)) if sig else (None, None)
    por_dia, vistos = {}, set()
    for it in sorted(items, key=lambda x: x["properties"].get("updated", ""), reverse=True):
        clave = (it["properties"]["datetime"][:10], it["properties"].get("grid:code"))
        if clave not in vistos:  # una por tesela y día (hay reprocesados)
            vistos.add(clave)
            por_dia.setdefault(clave[0], []).append(it)
    dias = sorted(por_dia)
    if len(dias) > MAX_FECHAS:
        dias = [dias[round(i)] for i in np.linspace(0, len(dias) - 1, MAX_FECHAS)]
    return {k: por_dia[k] for k in dias}


def _banda(item, clave, crs, T, forma, refl):
    a = item["assets"][clave]
    with rasterio.open(f"/vsicurl/{a['href']}") as src, WarpedVRT(src, crs=crs, transform=T, width=forma[1],
                                                                  height=forma[0], resampling=Resampling.nearest,
                                                                  src_nodata=0, nodata=0) as vrt:
        d = vrt.read(1)
    if not refl:
        return d
    rb = (a.get("raster:bands") or [{}])[0]
    return np.where(d > 0, d * rb.get("scale", 1e-4) + rb.get("offset", 0.0), np.nan).astype(np.float32)


def agua_de_un_dia(items, crs, T, forma):
    """(agua, vista) de un día: el agua propia de R17 (B8A < 0,08 y B12 < 0,07 en masas de ≥ 1 ha) o SCL = 6."""
    scl = np.zeros(forma, np.uint8)
    b8a = np.full(forma, np.nan, np.float32)
    b12 = np.full(forma, np.nan, np.float32)
    for it in items:
        s = _banda(it, "scl", crs, T, forma, False)
        if not s.any():
            continue
        hueco = (scl == 0) & (s > 0)
        scl[hueco] = s[hueco]
        b8a[hueco] = _banda(it, "nir08", crs, T, forma, True)[hueco]
        b12[hueco] = _banda(it, "swir22", crs, T, forma, True)[hueco]
    vista = np.isin(scl, (2, 4, 5, 6, 7, 11)) & ~np.isnan(b8a) & ~np.isnan(b12)
    oscuro = vista & (b8a < 0.08) & (b12 < 0.07)
    lab, n = ndi.label(oscuro, np.ones((3, 3), bool))
    if n:
        tam = np.bincount(lab.ravel())
        oscuro = (tam >= math.ceil(1e4 / abs(T.a * T.e)))[lab] & oscuro
    return (oscuro | (scl == 6)) & vista, vista


def _preparar_s2(caja, fecha, destino, hilos=4):
    crs, T, forma = rejilla_sitio(caja, RES["s2_agua_max"])
    dias = escenas_s2(caja, fecha)
    cuenta = np.zeros(forma, np.uint8)
    vistas = np.zeros(forma, np.uint8)
    with ThreadPoolExecutor(hilos) as ex:
        for agua, vista in ex.map(lambda its: agua_de_un_dia(its, crs, T, forma), dias.values()):
            cuenta += agua
            vistas += vista
    (destino / "s2_agua_max.json").parent.mkdir(parents=True, exist_ok=True)
    (destino / "s2_agua_max.json").write_text(json.dumps({d: [i["id"] for i in its] for d, its in dias.items()}, indent=1))
    return _guardar(destino / "s2_agua_max.tif", [cuenta, vistas], crs, T, fecha=fecha, dias=len(dias),
                    fuente="Sentinel-2 L2A (Earth Search sentinel-2-c1-l2a)")


PREPARAR = {"miteco_embalse": _preparar_miteco, "apa_albufeira": _preparar_apa, "ign_agua": _preparar_ign, "mdt_vaso": _preparar_mdt,
            "s2_agua_max": _preparar_s2}


# ------------------------------------------------------------------ la interfaz

def preparar(fuente, caja_lonlat, fecha, destino):
    """Descarga y guarda `fuente` para la caja (o, s, e, n en lon/lat) y la fecha (AAAA-MM-DD) en destino/<fuente>.tif."""
    return PREPARAR[fuente](tuple(caja_lonlat), fecha, Path(destino))


def _rutas(fuente):
    sitio, _, nombre = fuente.rpartition("/")
    return nombre, ([FUENTES / sitio / f"{nombre}.tif"] if sitio else sorted(FUENTES.glob(f"*/{nombre}.tif")))


def mascara(fuente, crs, transform, shape):
    """El agua o el vaso de `fuente` en la rejilla (crs, transform, shape), sin conexión: une los sitios preparados
    que la tocan. Un píxel de la escena es agua si lo es cualquier píxel de la fuente que cae en él (máximo por
    bloques y vecino más próximo)."""
    nombre, rutas = _rutas(fuente)
    h, w = shape
    caja = (transform.c, transform.f + transform.e * h, transform.c + transform.a * w, transform.f)
    caja = (min(caja[0], caja[2]), min(caja[1], caja[3]), max(caja[0], caja[2]), max(caja[1], caja[3]))
    out = np.zeros(shape, bool)
    for r in rutas:
        if not r.exists():
            continue
        with rasterio.open(r) as s:
            o, so, e, n = transform_bounds(crs, s.crs, *caja, densify_pts=21)
            b = s.bounds
            if o > b.right or e < b.left or so > b.top or n < b.bottom:
                continue
            m = 2 * abs(s.transform.a)  # solo la ventana que cubre la rejilla, con dos píxeles de margen
            v = from_bounds(o - m, so - m, e + m, n + m, s.transform).round_offsets().round_lengths()
            v = v.intersection(Window(0, 0, s.width, s.height))
            datos = (s.read(1, window=v) > UMBRAL.get(nombre, 0)).astype(np.uint8)
            k = math.ceil(abs(transform.a) / abs(s.transform.a) - 1e-6)
            if k > 1:  # shortcut: máximo por bloques aproximado (±1 px de la fuente); Resampling.max tarda 7 veces más
                datos = ndi.maximum_filter(datos, size=k)
            tmp = np.zeros(shape, np.uint8)
            reproject(datos, tmp, src_transform=s.window_transform(v), src_crs=s.crs, dst_transform=transform,
                      dst_crs=crs, resampling=Resampling.nearest)
        out |= tmp > 0
    return out


def candidatas():
    """Las fuentes como candidatas del arnés, situadas con caso.T y caso.crs. `<fuente>`: la zona como agua de
    `orilla_estricta` (limpia la franja de fuera). `<fuente>_quitar`: quita todo lo marcado dentro de la zona, lejos
    del fuego activo (el diagnóstico del Burguillo: el 16 jul, el 99,9 % de lo marcado junto al embalse cae dentro
    del vaso, sin margen)."""
    sys.path.insert(0, str(AQUI.parent / "arnes"))
    import arnes  # el mismo módulo que mide, si se ejecuta desde arnes.py

    def fabrica(nombre, quitar):
        def f(caso):
            propia = FUENTES / caso.sitio / f"{nombre}.tif"
            zona = mascara(f"{caso.sitio}/{nombre}" if propia.exists() else nombre, caso.crs, caso.T, caso.forma)
            return arnes.ganchos_quitar_en_zona(zona, caso, margen_m=0.0) if quitar else {"zona": zona}
        f.georreferenciada = True
        return f
    return {f"{n}{'_quitar' if q else ''}": fabrica(n, q) for q in (False, True) for n in FUENTES_CALCULADAS}


# ------------------------------------------------------------------ los sitios de las baterías

def _fecha_de(spec):
    try:
        cj = json.loads((Path(spec["carpeta"]) / "caso.json").read_text())
        return Path(cj["escena"]).name[:10]
    except (FileNotFoundError, KeyError, json.JSONDecodeError):
        f = str(spec.get("fecha", ""))
        return f if len(f) == 10 and f[4] == "-" else None


def calcular_sitios(baterias):
    """{sitio: {caja, fecha (la más temprana), baterias}} con las rejillas de los casos de esta máquina."""
    sys.path.insert(0, str(AQUI.parent / "arnes"))
    import arnes
    out = json.loads(SITIOS.read_text()) if SITIOS.exists() else {}
    for b in baterias:
        try:
            specs = arnes.casos_de(b)
        except Exception as e:  # noqa: BLE001  una batería que esta máquina no tiene
            print(f"{b}: {type(e).__name__} {e}")
            continue
        nuevos = {}
        for spec in specs:
            try:
                T, crs, forma = arnes._rejilla(spec)
            except Exception as e:  # noqa: BLE001
                print(f"{spec['id']}: sin rejilla ({type(e).__name__} {e})")
                continue
            xs, ys = (T.c, T.c + T.a * forma[1]), (T.f, T.f + T.e * forma[0])
            o, s, e, n = transform_bounds(crs, "EPSG:4326", min(xs), min(ys), max(xs), max(ys), densify_pts=21)
            x = nuevos.setdefault(spec["sitio"], dict(caja=[o, s, e, n], fecha=None, baterias=[b]))
            x["caja"] = [min(x["caja"][0], o), min(x["caja"][1], s), max(x["caja"][2], e), max(x["caja"][3], n)]
            f = _fecha_de(spec)
            if f and (x["fecha"] is None or f < x["fecha"]):
                x["fecha"] = f
        for k, v in nuevos.items():
            if k in out:  # une con lo que ya había (otra batería u otra máquina)
                a = out[k]
                v["caja"] = [min(a["caja"][0], v["caja"][0]), min(a["caja"][1], v["caja"][1]),
                             max(a["caja"][2], v["caja"][2]), max(a["caja"][3], v["caja"][3])]
                v["fecha"] = min(f for f in (a.get("fecha"), v["fecha"]) if f) if (a.get("fecha") or v["fecha"]) else None
                v["baterias"] = sorted(set(a.get("baterias", [])) | set(v["baterias"]))
            v["caja"] = [round(c, 4) for c in v["caja"]]
            out[k] = v
        print(f"{b}: {len(specs)} casos, {len(nuevos)} sitios")
    SITIOS.write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True))
    return out


def sitios_de(bateria):
    """{sitio: (caja, fecha)} de una batería: las de sitios.json, las oficiales o las de bateria/SITIOS.json."""
    todos = json.loads(SITIOS.read_text()) if SITIOS.exists() else {}
    out = {}
    if bateria in ("oficiales", "todas"):
        for k, v in OFICIALES.items():
            out[k] = (v["caja"], v["fecha"])
    if bateria in ("lagos", "todas"):
        if LAGOS.exists():
            lg = json.loads(LAGOS.read_text())
            filas = lg.get("sitios", lg) if isinstance(lg, dict) else lg  # las reservas no traen caja: no van
            filas = [dict(v, sitio=k) for k, v in filas.items()] if isinstance(filas, dict) else filas
            for v in filas:
                out[v.get("sitio") or v["id"]] = (v.get("caja") or v["bbox"], v["fecha"])
        else:
            print(f"lagos: aún no existe {LAGOS}", flush=True)
    for k, v in todos.items():
        if bateria == "todas" or bateria in v.get("baterias", []):
            if v.get("fecha") is None:
                print(f"{k}: sin fecha, no se prepara s2_agua_max")
            out[k] = (v["caja"], v.get("fecha"))
    return out


def _un_sitio(args):
    sitio, caja, fecha, fuente, rehacer = args
    destino = FUENTES / sitio
    ruta = destino / f"{fuente}.tif"
    if ruta.exists() and not rehacer:
        return sitio, fuente, "ya estaba", 0.0, ruta.stat().st_size
    if fuente == "s2_agua_max" and not fecha:
        return sitio, fuente, "sin fecha", 0.0, 0
    t = time.perf_counter()
    try:
        preparar(fuente, caja, fecha, destino)
        estado = "ok"
    except Exception as e:  # noqa: BLE001  se apunta y se sigue con el resto
        estado = f"ERROR {type(e).__name__}: {str(e)[:200]}"
    return sitio, fuente, estado, round(time.perf_counter() - t, 1), (ruta.stat().st_size if ruta.exists() else 0)


def preparar_bateria(bateria, fuentes, procesos, rehacer):
    trabajos = [(s, c, f, fu, rehacer) for fu in fuentes for s, (c, f) in sorted(sitios_de(bateria).items())]
    registro = FUENTES / "_preparar.jsonl"
    registro.parent.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(procesos) as ex:
        for r in ex.map(_un_sitio, trabajos):
            print(*r, flush=True)
            with open(registro, "a") as fh:
                fh.write(json.dumps(dict(sitio=r[0], fuente=r[1], estado=r[2], segundos=r[3], bytes=r[4],
                                         hora=time.strftime("%H:%M:%S"))) + "\n")


# ------------------------------------------------------------------ tiempo de mascara

def medir_tiempo():
    """Lo que tarda `mascara` en una rejilla como la de Sierra Oeste (3864×2564 a 20 m) y como la de Ávila-Madrid
    (9930×6141 a 10 m). Rejillas sintéticas: no se abre ninguna imagen oficial."""
    filas = []
    for nombre, (lon, lat, w, h, res, sitio) in {
            "3864x2564@20m": (-4.50, 40.375, 3864, 2564, 20.0, "sierra-oeste-2026"),
            "9930x6141@10m": (-4.125, 40.45, 9930, 6141, 10.0, "oficial-avila-madrid")}.items():
        x, y = Transformer.from_crs("EPSG:4326", "EPSG:32630", always_xy=True).transform(lon, lat)
        T = Affine(res, 0, x - w * res / 2, 0, -res, y + h * res / 2)
        for fu in FUENTES_CALCULADAS:
            for modo, nombre_fuente in (("un sitio", f"{sitio}/{fu}"), ("todos los sitios", fu)):
                t = time.perf_counter()
                m = mascara(nombre_fuente, "EPSG:32630", T, (h, w))
                filas.append(dict(rejilla=nombre, fuente=fu, modo=modo, segundos=round(time.perf_counter() - t, 2),
                                  ha=round(float(m.sum() * res * res / 1e4), 1)))
                print(filas[-1], file=sys.stderr, flush=True)
    return filas


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    c = sub.add_parser("convertir-miteco")
    c.add_argument("shp")
    s = sub.add_parser("sitios")
    s.add_argument("baterias", nargs="+")
    p = sub.add_parser("preparar")
    p.add_argument("--bateria")
    p.add_argument("--sitio")
    p.add_argument("--caja", nargs=4, type=float)
    p.add_argument("--fecha")
    p.add_argument("--fuente", action="append", choices=FUENTES_CALCULADAS)
    p.add_argument("--procesos", type=int, default=2)
    p.add_argument("--rehacer", action="store_true")
    sub.add_parser("tiempo")
    a = ap.parse_args()
    if a.orden == "convertir-miteco":
        convertir_miteco(a.shp)
    elif a.orden == "sitios":
        calcular_sitios(a.baterias)
    elif a.orden == "tiempo":
        print(json.dumps(medir_tiempo(), indent=1))
    elif a.bateria:
        preparar_bateria(a.bateria, a.fuente or list(FUENTES_CALCULADAS), a.procesos, a.rehacer)
    else:
        for fu in a.fuente or FUENTES_CALCULADAS:
            print(_un_sitio((a.sitio, a.caja, a.fecha, fu, a.rehacer)), flush=True)


if __name__ == "__main__":
    main()
