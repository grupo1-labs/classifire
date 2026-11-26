"""Elige la batería de embalses de R32 y R33 con catálogos y perímetros: no ejecuta la cadena de detección.

Mide, para cada candidato, lo que pide CRITERIO.md (escrito antes de buscar):
- la cercanía del quemado de referencia (EMS observedEventA o EFFIS) al vaso: GSW `occurrence` 1–100, trozos
  de ≥ 25 ha (OSM no respondía: Overpass daba 502/500 el 15 oct a las 11:40);
- la escena Sentinel-2 L2A de Earth Search (`sentinel-2-c1-l2a`, la de scripts/descargar_escenas.py) con su SCL
  leída en la caja: nubes, sin dato y qué parte del vaso no es agua ese día;
- que la caja no corte ninguna batería ya usada ni las zonas de las imágenes oficiales;
- en sequía, que EFFIS no tenga ningún perímetro en la caja ese año.

Uso (desde backend/; en el minipc, que tiene internet rápido):
    uv run python ../research/prototipos/r32-agua-externa/bateria/buscar.py prueba    # comprobaciones con assert
    uv run python ../research/prototipos/r32-agua-externa/bateria/buscar.py ems       # EMS 2023-2026 de España y Portugal
    uv run python ../research/prototipos/r32-agua-externa/bateria/buscar.py effis     # pistas de antes de 2023, con EFFIS
    uv run python ../research/prototipos/r32-agua-externa/bateria/buscar.py escenas   # escena y vaso de los que pasan I2 e I7
    uv run python ../research/prototipos/r32-agua-externa/bateria/buscar.py sequia    # embalses en sequía
Cachés en data/external/r32-bateria/; salidas pequeñas en esta carpeta (candidatos_*.json, escenas.json, sequia.json).
"""

import json
import math
import os
import sys
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif,.TIF")
os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "5")
os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "3")

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from rasterio.features import rasterize  # noqa: E402
from rasterio.merge import merge  # noqa: E402
from rasterio.vrt import WarpedVRT  # noqa: E402
from scipy import ndimage  # noqa: E402
from shapely.geometry import GeometryCollection, box, shape  # noqa: E402
from shapely.ops import transform  # noqa: E402

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
CACHE = REPO / "data/external/r32-bateria"
API = "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code={}"
LISTA = "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations-info/?limit=400"
GSW = "https://storage.googleapis.com/global-surface-water/downloads2021/occurrence/occurrence_{lon}_{lat}v1_4_2021.tif"
STAC = "https://earth-search.aws.element84.com/v1/search"
UA = {"User-Agent": "Mozilla/5.0"}
PASO = 0.00025  # la malla de GSW: 1/4000 de grado
NUBE = (3, 8, 9, 10)  # SCL: sombra de nube, nube media, nube alta, cirro
AGUA = 6

sys.path.insert(0, str(REPO / "research/prototipos/r16-generalizacion"))
sys.path.insert(0, str(REPO / "research/prototipos/r22-trampas"))
sys.path.insert(0, str(REPO / "research/prototipos/r21-datos-externos"))

# Las zonas de las imágenes oficiales (data/reto/LEEME.md y las notas del triaje del 15 oct): no entra nada que las corte.
OFICIALES = [
    ("oficial Ávila-Madrid", (-5.10, 39.95, -3.35, 41.00)),  # de la Sierra Oeste a Barajas, ~100 × 61 km, con margen
    ("oficial La Mierla (+30 km)", (-3.65, 40.63, -2.51, 41.54)),  # la caja de R25 de La Mierla más 30 km
    ("oficial Niebla (+30 km)", (-7.02, 37.09, -6.34, 37.63)),  # 30 km alrededor de Niebla (-6.678, 37.361)
]

# Pistas de antes de 2023 (la API pública de EMS solo sirve desde EMSR656, marzo de 2023): se buscan en EFFIS.
PISTAS_EFFIS = [
    ("pedrogao-2017", (-8.40, 39.78, -7.95, 40.08), 2017),  # Cabril
    ("aguieira-2017", (-8.40, 40.22, -8.00, 40.48), 2017),  # Aguieira, fuegos de octubre
    ("vila-de-rei-2019", (-8.30, 39.55, -7.90, 39.85), 2019),  # Castelo do Bode
    ("monchique-2018", (-8.80, 37.15, -8.35, 37.42), 2018),  # Odelouca, Bravura
    ("culebra-tera-2022", (-6.60, 41.85, -5.95, 42.12), 2022),  # Agavanzal, Valparaíso, Cernadilla
    ("tabara-2022", (-6.15, 41.62, -5.70, 41.95), 2022),  # Ricobayo
    ("hurdes-2022", (-6.55, 40.12, -5.95, 40.50), 2022),  # Gabriel y Galán, Borbollón
    ("monfrague-2022", (-6.25, 39.70, -5.65, 39.98), 2022),  # Torrejón, Alcántara
    ("bejis-2022", (-0.90, 39.78, -0.48, 40.05), 2022),  # Regajo
    ("valdeorras-2022", (-7.25, 42.22, -6.80, 42.50), 2022),  # Prada, San Martiño
    ("serra-estrela-2022", (-7.75, 40.22, -7.30, 40.55), 2022),
]

# Embalses que bajan mucho en verano (pistas del encargo y conocidas), con un punto en el agua y el año seco.
SEQUIA = [
    ("vinuela-2023", (-4.170, 36.880), 2023), ("vinuela-2024", (-4.170, 36.880), 2024),
    ("sau-2023", (2.400, 41.975), 2023), ("iznajar-2023", (-4.330, 37.260), 2023),
    ("la-serena-2023", (-5.300, 38.900), 2023), ("cijara-2023", (-4.850, 39.370), 2023),
    ("entrepenas-2023", (-2.700, 40.560), 2023), ("alqueva-2023", (-7.420, 38.300), 2023),
    ("bravura-2024", (-8.700, 37.200), 2024), ("bornos-2023", (-5.700, 36.830), 2023),
    ("negratin-2024", (-2.950, 37.570), 2024), ("santa-clara-2024", (-8.440, 37.520), 2024),
    ("valdecanas-2022", (-5.450, 39.800), 2022), ("mequinenza-2023", (0.300, 41.350), 2023),
]


def leer(url, destino=None, intentos=6):
    """GET con reintentos; guarda en `destino` si se da y lo reutiliza."""
    if destino and destino.exists():
        return destino.read_bytes()
    for i in range(intentos):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                datos = r.read()
            if b"throttled" in datos[:200]:
                raise RuntimeError("throttled")
            if destino:
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(datos)
            return datos
        except Exception:  # noqa: BLE001
            if i == intentos - 1:
                raise
            time.sleep(5 * (i + 1))


# --- Baterías ya usadas y zonas oficiales (I7, S5) ------------------------------------------------------------

def cajas_usadas():
    """(nombre, (o, s, e, n)) de todas las baterías ya usadas y de las zonas oficiales."""
    from incendios import INCENDIOS  # R16 (R28 usa la misma lista más Sierra Oeste)
    from sitios import SITIOS, bbox  # R22
    usadas = [("sierra-oeste (y nubladas R30/R31)", (-4.95, 40.15, -4.05, 40.60)),
              ("tres-cantos", (-3.82, 40.54, -3.52, 40.72))]
    usadas += [(f"R16/R28 {f['id']}", f["bbox"]) for f in INCENDIOS]
    usadas += [(f"R22 {s}", bbox(s)) for s in SITIOS]
    # R25: cajas de comun.caja() (EFFIS con margen), medidas el 15 oct con los datos del portátil
    r25 = {"valmojado-2025": (-4.209, 40.198, -3.988, 40.312), "loeches-2024": (-3.482, 40.332, -3.331, 40.421),
           "zarzalejo-2020": (-4.269, 40.441, -4.153, 40.587), "vegas-de-matute-2026": (-4.353, 40.714, -4.21, 40.831),
           "puentes-viejas-2026": (-3.676, 40.912, -3.555, 41.023), "la-mierla-2026": (-3.293, 40.903, -2.872, 41.269),
           "brieva-2026": (-4.089, 40.999, -3.89, 41.134), "toledo-2019": (-4.226, 39.816, -4.02, 39.919),
           "cadalso-2019": (-4.543, 40.212, -4.342, 40.337), "valdepenas-2022": (-3.454, 40.832, -3.304, 40.983),
           "colmenar-viejo-2024": (-3.742, 40.594, -3.619, 40.69)}
    usadas += [(f"R25 {k}", v) for k, v in r25.items()]
    return usadas + OFICIALES


def cortes(caja):
    return [n for n, c in cajas_usadas() if box(*c).intersects(box(*caja))]


# --- El vaso: GSW occurrence 1–100 ----------------------------------------------------------------------------

def teselas(caja):
    """Las teselas de 10° de GSW se nombran por su esquina noroeste: 10W_50N cubre 10 O-0 y 40 N-50 N."""
    o, s, e, n = caja
    return [GSW.format(lon=f"{abs(lo)}{'W' if lo < 0 else 'E'}", lat=f"{abs(la)}N")
            for la in range(math.ceil(s / 10) * 10, math.ceil(n / 10) * 10 + 10, 10) if la - 10 < n
            for lo in range(math.floor(o / 10) * 10, math.floor(e / 10) * 10 + 10, 10) if lo < e]


def gsw(caja):
    """occurrence de GSW recortada a la caja (o, s, e, n), con su transform; lee por ventanas, también entre teselas."""
    fuentes = [rasterio.open("/vsicurl/" + u) for u in teselas(caja)]
    try:
        datos, T = merge(fuentes, bounds=caja)
    finally:
        for f in fuentes:
            f.close()
    return datos[0], T


def metros(lat):
    """Tamaño del píxel de la malla de GSW en metros (dy, dx)."""
    return PASO * 110574, PASO * 111320 * math.cos(math.radians(lat))


def trozos(occ, ha_px, minimo=25):
    """Etiquetas del vaso (occurrence 1–100, 8-conexo) y las de los trozos de ≥ `minimo` ha."""
    etiquetas, k = ndimage.label((occ > 0) & (occ <= 100), structure=np.ones((3, 3)))
    tam = ndimage.sum(np.ones(occ.shape), etiquetas, index=np.arange(1, k + 1)) * ha_px
    return etiquetas, tam, np.flatnonzero(tam >= minimo) + 1


def cercania(quemado, margen=0.02):
    """Del quemado (shapely, lon/lat) al vaso: distancia mínima (m), ha a ≤ 60 m (y las que caen dentro del vaso) y a
    ≤ 300 m, y el trozo de vaso más cercano (ha y caja)."""
    o, s, e, n = quemado.bounds
    occ, T = gsw((o - margen, s - margen, e + margen, n + margen))
    dy, dx = metros((s + n) / 2)
    ha_px = dy * dx / 1e4
    etiquetas, tam, grandes = trozos(occ, ha_px)
    vaso = np.isin(etiquetas, grandes)
    q = rasterize(list(getattr(quemado, "geoms", [quemado])), out_shape=occ.shape, transform=T, dtype="uint8").astype(bool)
    if not vaso.any() or not q.any():
        return dict(d_min=None)
    dist, (iy, ix) = ndimage.distance_transform_edt(~vaso, sampling=(dy, dx), return_indices=True)
    dq = np.where(q, dist, np.inf)
    j = np.unravel_index(np.argmin(dq), dq.shape)
    trozo = etiquetas[iy[j], ix[j]]
    filas, cols = np.nonzero(etiquetas == trozo)
    caja_trozo = (T.c + cols.min() * T.a, T.f + (filas.max() + 1) * T.e, T.c + (cols.max() + 1) * T.a, T.f + filas.min() * T.e)
    cerca = q & (dist <= 300)
    cy, cx = np.nonzero(cerca) if cerca.any() else ([j[0]], [j[1]])
    contacto = (T.c + (np.mean(cx) + 0.5) * T.a, T.f + (np.mean(cy) + 0.5) * T.e)
    return dict(d_min=round(float(dq[j]), 1), ha_60=round(float((q & (dist <= 60)).sum() * ha_px), 1),
                ha_dentro=round(float((q & vaso).sum() * ha_px), 1),
                ha_300=round(float(cerca.sum() * ha_px), 1), ha_quemado=round(float(q.sum() * ha_px), 1),
                vaso_ha=round(float(tam[trozo - 1]), 1), vaso_caja=[round(v, 4) for v in caja_trozo],
                contacto=[round(v, 4) for v in contacto])


def caja_de(quemado, c, lado_min=20e3, lado_max=30e3):
    """Caja de 20–30 km con el incendio y la parte del vaso que toca; si no cabe, centrada en el contacto."""
    lat = c["contacto"][1]
    dy, dx = 110574, 111320 * math.cos(math.radians(lat))
    vo, vs, ve, vn = c["vaso_caja"]
    o, s, e, n = quemado.bounds
    o, s, e, n = min(o, max(vo, c["contacto"][0] - 0.1)), min(s, max(vs, lat - 0.1)), max(e, min(ve, c["contacto"][0] + 0.1)), max(n, min(vn, lat + 0.1))
    ancho, alto = (e - o) * dx + 4e3, (n - s) * dy + 4e3
    cx, cy = (o + e) / 2, (s + n) / 2
    if ancho > lado_max or alto > lado_max:
        cx, cy = c["contacto"]
    lx, ly = min(max(ancho, lado_min), lado_max) / dx / 2, min(max(alto, lado_min), lado_max) / dy / 2
    return tuple(round(v, 3) for v in (cx - lx, cy - ly, cx + lx, cy + ly))


# --- Escenas y SCL ---------------------------------------------------------------------------------------------

def stac(caja, desde, hasta):
    cuerpo = json.dumps({"collections": ["sentinel-2-c1-l2a"], "bbox": list(caja), "limit": 300,
                         "datetime": f"{desde}T00:00:00Z/{hasta}T23:59:59Z"}).encode()
    req = urllib.request.Request(STAC, data=cuerpo, headers=UA | {"Content-Type": "application/json"})
    items = json.loads(urllib.request.urlopen(req, timeout=120).read())["features"]
    pasadas = {}
    for it in items:
        p = it["properties"]
        pasadas.setdefault((p["datetime"][:10], p["platform"]), []).append(it)
    return pasadas


def scl(items, T, forma):
    """SCL de las teselas de una pasada, llevada a la malla de GSW de la caja (la primera con dato gana)."""
    alto, ancho = forma
    out = np.zeros(forma, "uint8")
    for it in items:
        with rasterio.open(it["assets"]["scl"]["href"]) as src, \
                WarpedVRT(src, crs="EPSG:4326", transform=T, width=ancho, height=alto, resampling=0, nodata=0) as v:
            a = v.read(1)
        out = np.where(out == 0, a, out)
    return out


def escena(caja, desde, hasta, vaso, ha_px, al_reves=False):
    """Pasadas de la caja, en orden (o al revés), hasta la primera con < 10 % de nubes y < 5 % sin dato; `vaso` es la
    máscara del vaso en la malla de gsw(caja). Devuelve todas las miradas, la que pasa la última."""
    occ, T = gsw(caja)
    pasadas = stac(caja, desde, hasta)
    res = []
    for (dia, sat), items in sorted(pasadas.items(), reverse=al_reves):
        nub = min(it["properties"]["eo:cloud_cover"] for it in items)
        if nub > 60:
            res.append(dict(fecha=dia, sat=sat, nubes_tesela=nub))
            continue
        a = scl(items, T, occ.shape)
        r = dict(fecha=dia, sat=sat, ids=[it["id"] for it in items],
                 nubes=round(100 * float(np.isin(a, NUBE).mean()), 2), sin_dato=round(100 * float((a == 0).mean()), 2))
        visto = vaso & ~np.isin(a, NUBE + (0,))
        r["vaso_ha"] = round(float(vaso.sum() * ha_px), 1)
        r["vaso_visto_pct"] = round(100 * float(visto.sum() / max(vaso.sum(), 1)), 1)
        r["vaso_seco_pct"] = round(100 * float((visto & (a != AGUA)).sum() / max(visto.sum(), 1)), 1)
        r["pasa"] = r["nubes"] < 10 and r["sin_dato"] < 5
        res.append(r)
        if r["pasa"]:
            break
    return res


def vaso_en(caja, vaso_caja=None, punto=None):
    """Máscara del vaso en la malla de gsw(caja): los trozos de ≥ 25 ha dentro de `vaso_caja`, o el trozo más cercano a
    `punto` (lon, lat)."""
    occ, T = gsw(caja)
    dy, dx = metros((caja[1] + caja[3]) / 2)
    ha_px = dy * dx / 1e4
    etiquetas, tam, grandes = trozos(occ, ha_px)
    yy, xx = np.mgrid[0: occ.shape[0], 0: occ.shape[1]]
    lon, lat = T.c + (xx + 0.5) * T.a, T.f + (yy + 0.5) * T.e
    if vaso_caja:
        vo, vs, ve, vn = vaso_caja
        return np.isin(etiquetas, grandes) & (lon >= vo) & (lon <= ve) & (lat >= vs) & (lat <= vn), ha_px
    d = np.hypot((lon - punto[0]) * dx / PASO, (lat - punto[1]) * dy / PASO)
    d[~np.isin(etiquetas, grandes)] = np.inf
    return etiquetas == etiquetas.flat[np.argmin(d)], ha_px


# --- EFFIS ----------------------------------------------------------------------------------------------------

def effis(caja):
    """Perímetros de EFFIS (modis.ba.poly) en la caja, con el WFS y los reintentos de R21; geometría en lon/lat."""
    from descargar import wfs  # R21
    _, d = wfs("effis", "ms:modis.ba.poly", caja)
    out = []
    for f in d.get("features", []):
        g = shape(f["geometry"])
        x, y = g.representative_point().coords[0]
        if not (caja[0] - 1 <= x <= caja[2] + 1) and (caja[0] - 1 <= y <= caja[2] + 1):
            g = transform(lambda a, b: (b, a), g)  # vino en lat, lon
        p = f["properties"]
        out.append(dict(id=p.get("id") or f.get("id"), fecha=str(p.get("FIREDATE") or "")[:10],
                        final=str(p.get("FINALDATE") or p.get("LASTUPDATE") or "")[:10],
                        ha=float(p.get("AREA_HA") or 0), municipio=p.get("COMMUNE"), geom=g))
    return out


# --- Órdenes --------------------------------------------------------------------------------------------------

def _ems_uno(a):
    out = []
    try:
        act = json.loads(leer(API.format(a["code"]), CACHE / "ems" / f"{a['code']}.json"))["results"][0]
    except Exception as exc:  # noqa: BLE001
        return [dict(ems=a["code"], error=repr(exc))]
    for aoi in act["aois"]:
        # el último DEL que trae observedEventA en JSON (el último a secas a veces no lo trae: EMSR656, EMSR667...)
        dels = [p for p in aoi["products"] if p["type"] == "DEL"
                and any("observedEventA" in l["name"] and l.get("json") for l in p["layers"])]
        if not dels:
            continue
        p = max(dels, key=lambda p: p.get("monitoringNumber") or 0)
        capa = next(l for l in p["layers"] if "observedEventA" in l["name"] and l.get("json"))
        nombre = f"AOI{aoi['number']:02d}_DEL_M{p.get('monitoringNumber') or 0}"
        img = max(p["images"], key=lambda i: i["acquisitionTime"]) if p["images"] else {}
        r = dict(id=f"{a['code']}-{nombre}", ems=a["code"], producto=nombre, aoi=aoi.get("name"),
                 evento=a["eventTime"][:10], nombre=a["name"], pais=a["countries"],
                 imagen=img.get("acquisitionTime", "")[:10], sensor=img.get("sensorName"),
                 json=capa["json"], zip=p["downloadPath"])
        try:
            gj = json.loads(leer(capa["json"], CACHE / "ems" / Path(capa["json"]).name))
            # sin unary_union: con los 231 MB de EMSR831 AOI02 tardaba minutos; los polígonos de EMS no se solapan
            q = GeometryCollection([shape(f["geometry"]) for f in gj["features"] if f.get("geometry")])
            r |= cercania(q)
            if r.get("d_min") is not None:
                r["caja"] = caja_de(q, r)
                r["cortes"] = cortes(r["caja"])
        except Exception as exc:  # noqa: BLE001
            r["error"] = repr(exc)
        out.append(r)
        print(r["id"], r.get("aoi"), r.get("imagen"), r.get("sensor"), "d_min", r.get("d_min"), "ha60", r.get("ha_60"),
              "ha300", r.get("ha_300"), "vaso", r.get("vaso_ha"), r.get("cortes"), r.get("error", ""), flush=True)
    return out


def ems_candidatos(codigos=None, paises=("Spain", "Portugal")):
    """Todas las activaciones de incendio de España y Portugal, o solo `codigos` (EMSR837,EMSR824) a un archivo aparte."""
    lista = json.loads(leer(LISTA, CACHE / "ems_lista.json"))["results"]
    acts = [a for a in lista if a["category"].lower().startswith("wild") and set(a["countries"]) & set(paises)]
    if codigos:
        acts = [a for a in acts if a["code"] in codigos.split(",")]
    print(len(acts), "activaciones", flush=True)
    res = []
    with ProcessPoolExecutor(3) as ex:  # procesos, no hilos: GDAL /vsicurl/ en hilos se atascaba
        for out in ex.map(_ems_uno, acts):
            res += out
    salida = f"candidatos_ems_{codigos.replace(',', '_')}.json" if codigos else "candidatos_ems.json"
    (AQUI / salida).write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float))


def _effis_uno(pista):
    nombre, caja, anio = pista
    out = []
    try:
        fuegos = [f for f in effis(caja) if f["fecha"][:4] == str(anio) and f["ha"] >= 300]
    except Exception as exc:  # noqa: BLE001
        return [dict(id=nombre, error=repr(exc))]
    for f in fuegos:
        q = f.pop("geom")
        r = dict(id=f"effis-{nombre}-{f['id']}", pista=nombre, effis=f["id"]) | {k: v for k, v in f.items() if k != "id"}
        try:
            r |= cercania(q)
            if r.get("d_min") is not None:
                r["caja"] = caja_de(q, r)
                r["cortes"] = cortes(r["caja"])
        except Exception as exc:  # noqa: BLE001
            r["error"] = repr(exc)
        out.append(r)
        print(r["id"], f["fecha"], f["final"], f["ha"], f["municipio"], "d_min", r.get("d_min"), "ha60", r.get("ha_60"),
              "ha300", r.get("ha_300"), "vaso", r.get("vaso_ha"), r.get("cortes"), r.get("error", ""), flush=True)
    return out


def effis_candidatos():
    res = []
    with ProcessPoolExecutor(3) as ex:
        for out in ex.map(_effis_uno, PISTAS_EFFIS):
            res += out
    (AQUI / "candidatos_effis.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float))


def _escena_incendio(c):
    desde = date.fromisoformat(c.get("imagen") or c.get("final") or c["fecha"])
    try:
        vaso, ha_px = vaso_en(tuple(c["caja"]), vaso_caja=c["vaso_caja"])
        r = escena(tuple(c["caja"]), desde, desde + timedelta(days=20), vaso, ha_px) or [dict(sin_escenas=True)]
    except Exception as exc:  # noqa: BLE001
        r = [dict(error=repr(exc))]
    print(c["id"], json.dumps(r[-1], ensure_ascii=False)[:300], flush=True)
    return c["id"], r


def escenas():
    cands = []
    for ruta in sorted(AQUI.glob("candidatos_*.json")):
        cands += json.loads(ruta.read_text())
    cands = [c for c in cands if c.get("d_min") is not None and c["d_min"] <= 300 and not c.get("cortes")]
    for c in cands:
        c.setdefault("id", f"{c.get('ems')}-{c.get('producto')}")  # los de la primera ejecución no traen id
    hechos = json.loads((AQUI / "escenas.json").read_text()) if (AQUI / "escenas.json").exists() else {}
    cands = [c for c in cands if c["id"] not in hechos or "error" in hechos[c["id"]][-1]]  # solo lo que falta
    print(len(cands), "candidatos pasan I2 e I7 y faltan", flush=True)
    with ProcessPoolExecutor(4) as ex:
        hechos |= dict(ex.map(_escena_incendio, cands))
    (AQUI / "escenas.json").write_text(json.dumps(hechos, indent=1, ensure_ascii=False, default=float))


def _sequia_uno(s):
    nombre, punto, anio = s
    lat = punto[1]
    lx, ly = 12.5e3 / (111320 * math.cos(math.radians(lat))), 12.5e3 / 110574
    caja = tuple(round(v, 3) for v in (punto[0] - lx, lat - ly, punto[0] + lx, lat + ly))  # 25 km centrada en el punto
    r = dict(id=nombre, punto=punto, anio=anio, caja=caja, cortes=cortes(caja))
    try:
        fuegos = effis(caja)
        r["effis_anio"] = [dict(fecha=f["fecha"], ha=f["ha"], municipio=f["municipio"]) for f in fuegos if f["fecha"][:4] == str(anio)]
        r["effis_antes"] = [dict(fecha=f["fecha"], ha=f["ha"]) for f in fuegos if f["fecha"][:4] == str(anio - 1)]
        vaso, ha_px = vaso_en(caja, punto=punto)
        # la pasada: la última que pasa I6 entre el 15 ago y el 15 oct, cuando los embalses están más bajos
        r["escenas"] = escena(caja, date(anio, 8, 15), date(anio, 10, 15), vaso, ha_px, al_reves=True)
    except Exception as exc:  # noqa: BLE001
        r["error"] = repr(exc)
    print(nombre, r["cortes"], "effis", len(r.get("effis_anio", [])), json.dumps((r.get("escenas") or [{}])[-1])[:250],
          r.get("error", ""), flush=True)
    return r


def sequia():
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(_sequia_uno, SEQUIA))
    (AQUI / "sequia.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float))


def prueba():
    t = teselas((-8.2, 39.8, -7.9, 40.2))
    assert len(t) == 2 and "10W_40N" in t[0] and "10W_50N" in t[1], t
    assert len(teselas((-0.5, 41.0, 0.3, 41.3))) == 2
    assert any("Niebla" in n for n in cortes((-6.9, 37.2, -6.6, 37.4)))
    assert any("Ávila-Madrid" in n for n in cortes((-4.4, 40.3, -4.1, 40.5)))
    assert cortes((-8.3, 39.85, -8.0, 40.05)) == [], cortes((-8.3, 39.85, -8.0, 40.05))
    print("prueba: bien")


if __name__ == "__main__":
    orden = sys.argv[1]
    dict(prueba=prueba, ems=ems_candidatos, effis=effis_candidatos, escenas=escenas, sequia=sequia)[orden](*sys.argv[2:])
