# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "shapely>=2", "pyproj", "pillow>=10"]
# ///
"""R04: datos de entrada del modelo de propagación, en la malla de 20 m de las escenas de la Sierra Oeste.

Uso (desde la raíz del repo, con data/external/ regenerado; ~3 min la primera vez, necesita red):
    uv run research/prototipos/r4-propagacion/datos.py
Escribe en data/external/propagacion/ (fuera de git):
  - mdt.tif         Copernicus DEM GLO-30 (AWS, sin cuenta), bilineal a 20 m.
  - worldcover.tif  ESA WorldCover 2021 v200 (AWS, sin cuenta), moda a 20 m.
  - dosel.tif       altura del dosel de ETH Global Canopy Height 2020 (10 m, sin cuenta), media a 20 m.
  - meteo_<modelo>.json  viento, temperatura y humedad horarios del 22 al 30 jul 2026 (API de archivo de Open-Meteo)
                    en una rejilla de 0,1°: ECMWF IFS (9 km) y ERA5 (0,25°) para contrastar.
  - ems.npz         perímetros (observedEventA), frentes, llamas, huellas de imagen y zonas no analizadas de EMS
                    (AOI02 y AOI03) rasterizados a 20 m.
  - fuego.npz       fuego activo de Sentinel-2 con la regla del benchmark (R01) en las escenas del incendio.
  - mfe.geojson.gz  Mapa Forestal de España, "foto fija" del IEPNB (MITECO), WFS sin cuenta: polígonos con el modelo
                    de combustible de Rothermel/ICONA (id_modcomb), tipo estructural, cabida cubierta y especie.
  - mfe.npz         sus atributos rasterizados a 20 m.
  - perimetros.npz  perímetros de AOI03 corregidos para validar: acumulados, sin huecos y, en las fechas con
                    Sentinel-2, completados con lo que S2 ya ve quemado o ardiendo (ver perimetros()).
Los perímetros y el fuego ya están en data/external/ (EMS y escenas); el resto se baja leyendo solo los bloques
de los COG remotos que caen en la malla.
"""

import json
import math
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "r1-render"))
from diagnostico import regla_fuego_con_saturados  # noqa: E402

ESCENAS = Path("data/external/sentinel2/sierra-oeste-2026")
EMS = Path("data/external/ems-emsr900")
SALIDA = Path("data/external/propagacion")
MALLA = ESCENAS / "2026-07-24_S2C" / "bandas.tif"  # todas las escenas de la zona comparten malla (R07)
MDT = ("https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/"
       "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif")
WORLDCOVER = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
              "ESA_WorldCover_10m_2021_v200_{ns}{lat:02d}{ew}{lon:03d}_Map.tif")
DOSEL = ("https://libdrive.ethz.ch/index.php/s/cO8or7iOe5dT2Rt/download?path=%2F3deg_cogs&files="
         "ETH_GlobalCanopyHeight_10m_2020_{ns}{lat:02d}{ew}{lon:03d}_Map.tif")
MFE = ("https://geoserver.iepnb.es/geoserver/wfs?service=WFS&version=2.0.0&request=GetFeature"
       "&typeNames=foto_fija_mfe:ff_uso&outputFormat=application/json&srsName=urn:ogc:def:crs:EPSG::25830"
       "&sortBy=objectid&count={n}&startIndex={i}&bbox={s},{o},{nn},{e},urn:ogc:def:crs:EPSG::4326"
       "&propertyName=" + ",".join(("id_modcomb", "id_tipestr", "id_clamfe", "nm_fccarb", "id_sp1", "nm_hmmat",
                                    "nm_fccher", "geom")))
ATRIBUTOS_MFE = ("id_modcomb", "id_tipestr", "id_clamfe", "nm_fccarb", "id_sp1", "nm_hmmat", "nm_fccher")
METEO = "https://archive-api.open-meteo.com/v1/archive"
METEO_HF = "https://historical-forecast-api.open-meteo.com/v1/forecast"
VARIABLES = "wind_speed_10m,wind_direction_10m,wind_gusts_10m,temperature_2m,relative_humidity_2m,precipitation"
PRODUCTOS = ("AOI02_DEL_M0", "AOI02_DEL_M1", "AOI02_DEL_M2",
             "AOI03_DEL_M0", "AOI03_DEL_M1", "AOI03_DEL_M2", "AOI03_DEL_M3", "AOI03_DEL_M4")
CAPAS = {"quemado": "observedEventA", "frentes": "observedEventL", "llamas": "observedEventP",
         "huella": "imageFootprintA", "no_analizado": "notAnalysedA", "aoi": "areaOfInterestA"}
ESCENAS_FUEGO = ("2026-07-23_S2A", "2026-07-24_S2C", "2026-07-26_S2B", "2026-07-26_S2A", "2026-07-29_S2B")


def perfil():
    with rasterio.open(MALLA) as s:
        return dict(driver="GTiff", crs=s.crs, transform=s.transform, width=s.width, height=s.height, count=1,
                    compress="deflate")


def teselas(plantilla, oeste, sur, este, norte, paso):
    """URL de las teselas de `paso` grados (nombradas por su esquina suroeste) que cubren el rectángulo."""
    return [plantilla.format(ns="N" if la >= 0 else "S", lat=abs(la), ew="E" if lo >= 0 else "W", lon=abs(lo))
            for la in range(math.floor(sur / paso) * paso, math.ceil(norte / paso) * paso, paso)
            for lo in range(math.floor(oeste / paso) * paso, math.ceil(este / paso) * paso, paso)]


def a_malla(urls, p, resampling, nodata):
    """Mosaico de COG remotos llevado a la malla `p` (solo lee los bloques que caen dentro)."""
    out = np.full((p["height"], p["width"]), nodata, np.float32)
    for u in urls:
        with rasterio.open("/vsicurl/" + u) as src, WarpedVRT(
                src, crs=p["crs"], transform=p["transform"], width=p["width"], height=p["height"],
                resampling=resampling, nodata=nodata) as vrt:
            a = vrt.read(1).astype(np.float32)
        out = np.where(a != nodata, a, out)
    return out


def guardar(nombre, a, p, dtype, nodata):
    with rasterio.open(SALIDA / nombre, "w", **p, dtype=dtype, nodata=nodata) as d:
        d.write(a.astype(dtype), 1)


def rasters(p):
    caja = transform_bounds(p["crs"], "EPSG:4326", *rasterio.transform.array_bounds(p["height"], p["width"],
                                                                                   p["transform"]))
    if not (SALIDA / "mdt.tif").exists():
        guardar("mdt.tif", a_malla(teselas(MDT, *caja, 1), p, Resampling.bilinear, -9999), p, "float32", -9999)
    if not (SALIDA / "worldcover.tif").exists():
        guardar("worldcover.tif", a_malla(teselas(WORLDCOVER, *caja, 3), p, Resampling.mode, 0), p, "uint8", 0)
    if not (SALIDA / "dosel.tif").exists():  # ETH: 0-60 m, 255 = sin dato
        guardar("dosel.tif", a_malla(teselas(DOSEL, *caja, 3), p, Resampling.average, 255), p, "float32", 255)
    return caja


def meteo(caja):
    """Rejilla que cubre la malla, en tandas de hasta 100 puntos por petición (la API admite listas): ECMWF IFS
    (9 km) y ERA5 (0,25°) de la API de archivo a 0,1°, y AROME-France HD (0,01°; su dominio llega a 37,5 N) de la
    API de "historical forecast" a 0,025°."""
    oeste, sur, este, norte = caja
    for modelo, api, paso in (("ecmwf_ifs", METEO, 0.1), ("era5", METEO, 0.1),
                              ("meteofrance_arome_france_hd", METEO_HF, 0.025)):
        f = SALIDA / f"meteo_{modelo}.json"
        if f.exists():
            continue
        lats = np.round(np.arange(math.floor(sur / paso) * paso, norte + paso, paso), 3)
        lons = np.round(np.arange(math.floor(oeste / paso) * paso, este + paso, paso), 3)
        la, lo = (g.ravel() for g in np.meshgrid(lats, lons, indexing="ij"))
        puntos = []
        for i in range(0, la.size, 100):
            url = (f"{api}?latitude={','.join(map(str, la[i:i + 100]))}&longitude={','.join(map(str, lo[i:i + 100]))}"
                   f"&start_date=2026-07-22&end_date=2026-07-30&hourly={VARIABLES}&models={modelo}"
                   "&wind_speed_unit=kmh&timezone=GMT")
            for intento in range(5):  # cada punto cuenta como una llamada: límite de 600 por minuto
                try:
                    lote = json.load(urllib.request.urlopen(url, timeout=300))
                    break
                except urllib.error.HTTPError as err:
                    if err.code != 429 or intento == 4:
                        raise
                    time.sleep(65)
            puntos += lote if isinstance(lote, list) else [lote]
            time.sleep(12)
        f.write_text(json.dumps({"lats": lats.tolist(), "lons": lons.tolist(), "puntos": puntos}))


def ems(p):
    """Capas de EMS a 20 m. Polígonos por su centro; líneas y puntos tocando el píxel."""
    import shapely
    from pyproj import Transformer
    fwd = Transformer.from_crs("OGC:CRS84", p["crs"], always_xy=True)
    forma = (p["height"], p["width"])
    out = {}
    for prod in PRODUCTOS:
        for clave, capa in CAPAS.items():
            f = next((EMS / prod).glob(f"*_{capa}_v1.json"), None)
            if f is None:
                continue
            geoms = [shapely.transform(shapely.geometry.shape(x["geometry"]),
                                       lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1])))
                     for x in json.loads(f.read_text())["features"] if x["geometry"]]
            if geoms:
                out[f"{prod}/{clave}"] = rasterize(geoms, forma, transform=p["transform"], dtype="uint8",
                                                   all_touched=clave in ("frentes", "llamas")).astype(bool)
    np.savez_compressed(SALIDA / "ems.npz", **out)


def mfe(p, caja, pagina=2000):
    """Polígonos del MFE que tocan la malla (WFS paginado) y sus atributos rasterizados a 20 m (por el centro del
    píxel; 0 donde no hay polígono). ETRS89/UTM 30N y WGS84/UTM 30N difieren menos de 1 m."""
    import gzip
    f = SALIDA / "mfe.geojson.gz"
    if not f.exists():
        oeste, sur, este, norte = caja
        feats, i = [], 0
        while True:
            url = MFE.format(n=pagina, i=i, s=sur, o=oeste, nn=norte, e=este)
            lote = json.load(urllib.request.urlopen(url, timeout=600))["features"]
            feats += lote
            i += pagina
            if len(lote) < pagina:
                break
        with gzip.open(f, "wt") as g:
            json.dump({"type": "FeatureCollection", "features": feats}, g)
    feats = json.load(gzip.open(f, "rt"))["features"]
    forma = (p["height"], p["width"])
    out = {}
    for atr in ATRIBUTOS_MFE:
        pares = [(x["geometry"], int(x["properties"][atr] or 0)) for x in feats if x["geometry"]]
        out[atr] = rasterize(pares, forma, transform=p["transform"], fill=0, dtype="int32").astype(np.int16)
    np.savez_compressed(SALIDA / "mfe.npz", **out)
    return len(feats)


AOI03 = ("AOI03_DEL_M0", "AOI03_DEL_M1", "AOI03_DEL_M2", "AOI03_DEL_M3", "AOI03_DEL_M4")
# fecha de EMS → (escena con la que se completa, escena que usó EMS: solo se completa donde esta no llega)
COMPLETAR = {"AOI03_DEL_M2": ("2026-07-26_S2A", "2026-07-26_S2B")}
PREVIA = "2026-07-16_S2A"
HUECO_MAX_HA = 100  # islas interiores menores se rellenan; las mayores (embalses, pueblos) se respetan


def nbr(escena):
    with rasterio.open(ESCENAS / escena / "bandas.tif") as s:
        b = {n: s.read(i).astype(np.float32) / 10000 for i, n in enumerate(s.descriptions, 1) if n in ("B8A", "B12")}
    return (b["B8A"] - b["B12"]) / np.maximum(b["B8A"] + b["B12"], 1e-6), b["B8A"] > 0


def perimetros(umbral_dnbr=0.27, radio_m=3000):
    """Perímetros de AOI03 para validar, a 20 m. Lo quemado no se "desquema": cada fecha es la unión con las
    anteriores, y las islas interiores de menos de 100 ha (que dependen del sensor: Sentinel-2 frente a SPOT o
    WorldView) se rellenan. El 26 jul EMS delineó sobre S2B, que no cubre el oeste: allí se completa con lo que la S2A
    de las 11:20 ya ve quemado (dNBR > 0,27 desde el 16 jul) o ardiendo, a menos de 3 km del perímetro.
    Se mide qué parte de lo añadido aparece quemado en la delineación final (28 jul, sin zonas no analizadas)."""
    from scipy import ndimage as ndi
    e, f = np.load(SALIDA / "ems.npz"), np.load(SALIDA / "fuego.npz")
    agua = rasterio.open(SALIDA / "worldcover.tif").read(1) == 80
    nbr0, v0 = nbr(PREVIA)
    out, diag, acumulado = {}, {}, None
    for prod in AOI03:
        ems_hasta = e[f"{prod}/quemado"] | (acumulado if acumulado is not None else False)
        p = ems_hasta.copy()
        if prod in COMPLETAR:
            esc, ciega = COMPLETAR[prod]
            n1, v1 = nbr(esc)
            s2 = ((((nbr0 - n1) > umbral_dnbr) & v0 & v1 & ~agua) | f[esc]) & ~f[f"{ciega}/valido"]
            p |= s2 & (ndi.distance_transform_edt(~p) * 20 <= radio_m)
        huecos, n = ndi.label(ndi.binary_fill_holes(p) & ~p)
        tam = ndi.sum(np.ones(p.shape), huecos, np.arange(1, n + 1)) * 0.04
        p |= np.isin(huecos, 1 + np.flatnonzero(tam < HUECO_MAX_HA))
        anadido = p & ~ems_hasta
        diag[prod] = dict(ha_ems=float(ems_hasta.sum() * 0.04), ha_anadidas=float(anadido.sum() * 0.04),
                          confirmado_28jul=float((anadido & e["AOI03_DEL_M4/quemado"]).sum() / max(anadido.sum(), 1)))
        out[prod] = p
        acumulado = p
    np.savez_compressed(SALIDA / "perimetros.npz", **out)
    return diag


def fuego():
    out = {}
    for e in ESCENAS_FUEGO:
        with rasterio.open(ESCENAS / e / "bandas.tif") as s:
            b = {n: s.read(i).astype(np.float32) / 10000 for i, n in enumerate(s.descriptions, 1)
                 if n in ("B12", "B8A")}
        out[e] = regla_fuego_con_saturados(b["B12"], b["B8A"], np.zeros(b["B12"].shape, bool))
        out[e + "/valido"] = b["B12"] > 0
    np.savez_compressed(SALIDA / "fuego.npz", **out)


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    p = perfil()
    caja = rasters(p)
    meteo(caja)
    if not (SALIDA / "ems.npz").exists():
        ems(p)
    if not (SALIDA / "fuego.npz").exists():
        fuego()
    if not (SALIDA / "mfe.npz").exists():
        print("MFE:", mfe(p, caja), "polígonos")
    if not (SALIDA / "perimetros.npz").exists():
        print("perímetros completados con Sentinel-2:", json.dumps(perimetros()))
    for f in sorted(SALIDA.iterdir()):
        print(f"{f.name:22s} {f.stat().st_size / 1e6:8.1f} MB")


if __name__ == "__main__":
    main()
