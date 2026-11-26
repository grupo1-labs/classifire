# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4"]
# ///
"""Descarga los datos de la propagación potencial (R04) de una zona a data/external/propagacion/<zona>/: el
combustible, el relieve y la meteorología horaria, en la malla de 100 m de la zona. Los lee `wildfire.spread`,
sin conexión.

Uso (desde la raíz del repo):
    uv run scripts/descargar_propagacion.py          # cada zona de data/external/sentinel2/ con sus fechas
    uv run scripts/descargar_propagacion.py --zona sierra-oeste-2026 --fecha 2026-07-24
    uv run scripts/descargar_propagacion.py --bbox -4.95 40.15 -4.05 40.6 --zona otra --fecha 2026-10-15
    uv run scripts/descargar_propagacion.py --combustible worldcover  # si el WFS del MFE no responde
    uv run --no-project --with pytest pytest -q scripts/test_descargar_propagacion.py  # sus pruebas

Fuentes, todas públicas y sin cuenta (R04, §1):
- Combustible: el Mapa Forestal de España, la «foto fija» del IEPNB (© MITECO), por su WFS. De cada polígono, el
  modelo de Rothermel (`id_modcomb`, los 13 de Anderson) y la clase (`id_clamfe`), a 20 m por el centro del píxel.
  Donde no trae modelo, las reglas de R04 (`combustible_mfe`) con ESA WorldCover 2021 v200 (CC BY 4.0): cultivo y
  desarbolado, 1 (pasto); artificial y agua, sin combustible; sin dato o sin polígono, el modelo más frecuente del
  propio MFE en esa clase de WorldCover. A 100 m, el modelo más frecuente de cada celda.
  Con --combustible worldcover, el plan B de R04 (`combustible_wc`), sin el MFE: el modelo sale de la clase de
  WorldCover y de la altura del dosel de ETH Global Canopy Height 2020 (CC BY 4.0). Con la k de R04, el 24→25 da
  un Jaccard parecido, pero el área ×2,25 en vez de ×1,65: WorldCover ve pasto donde el MFE ve jaral. La zona lo
  apunta (`fuel` en zona.json), y volver a lanzar sin la opción rehace el combustible con el MFE.
- Relieve: el Copernicus DEM GLO-30 (AWS), bilineal a 20 m, y la media de cada celda de 100 m. Si la hoja ya está
  en la caché de scripts/descargar_relieve.py, se lee de allí.
- Meteorología: el viento a 10 m, la temperatura y la humedad relativa horarios de ECMWF IFS (9 km), de Open-Meteo
  (CC BY 4.0), en UTC y en una rejilla de 0,1° que cubre la zona. Va de dos días antes de la primera fecha (para la
  humedad del combustible muerto) a dos días después de la última. Para fechas pasadas, la API de archivo, como R04;
  si la ventana acaba después de hoy, la de «historical forecast», que da el mismo modelo con unos días de
  pronóstico.

Cada zona por defecto es una carpeta de data/external/sentinel2/. Su malla es la de sus escenas (R07), de 20 m,
agrupada de 5 en 5 desde su esquina, como en R04, y sus fechas son las de sus escenas. Si la escena no mide un
número entero de celdas, la última fila y la última columna se alargan hasta completarlas: la zona cubre la escena
entera. Con --bbox, la caja de la imagen con MARGEN_KM más por cada lado, en la UTM de su centro: el fuego de 24 h
puede salirse de la imagen.

Lo que ya está no se vuelve a pedir: el combustible y el relieve, si existen; la meteorología, si cubre las fechas
(si no, se pide la unión de lo que había y lo nuevo). La zona vale cuando tiene `zona.json`, que se escribe lo
último: una descarga cortada no se usa.

Escribe en data/external/propagacion/<zona>/ (fuera de git):
    combustible.tif   el modelo de Anderson de cada celda de 100 m (uint8; 0, sin combustible)
    relieve.tif       la altura de cada celda, en m (float32)
    meteo.json        la meteorología: una serie horaria por punto de la rejilla
    zona.json         su caja en lon/lat, las fechas que cubre, de dónde sale el combustible y la cita de las fuentes
    mfe.jsonl.gz      la caché de los polígonos del MFE, uno por línea: rehace el combustible sin volver a pedir el MFE
"""

import argparse
import gzip
import json
import math
import sys
import time
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "data" / "external"
ESCENAS = DATOS / "sentinel2"
SALIDA = DATOS / "propagacion"
CACHE_RELIEVE = DATOS / "relieve" / "glo30"  # la de scripts/descargar_relieve.py
MDT = "https://copernicus-dem-30m.s3.amazonaws.com/{nombre}/{nombre}.tif"
WORLDCOVER = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
              "ESA_WorldCover_10m_2021_v200_{hoja}_Map.tif")
DOSEL = ("https://libdrive.ethz.ch/index.php/s/cO8or7iOe5dT2Rt/download?path=%2F3deg_cogs&files="
         "ETH_GlobalCanopyHeight_10m_2020_{hoja}_Map.tif")
MFE = "https://geoserver.iepnb.es/geoserver/wfs"
METEO = "https://archive-api.open-meteo.com/v1/archive"
METEO_FUTURO = "https://historical-forecast-api.open-meteo.com/v1/forecast"
AGENTE = "indra-challenge/1.0 (equipo del III Malackathon, ETSII UMA)"
COMBUSTIBLES = {  # de dónde sale el combustible, con su cita
    "mfe": "Combustible: Mapa Forestal de España, foto fija del IEPNB (© MITECO), completado con ESA WorldCover "
           "2021 (CC BY 4.0)",
    "worldcover": "Combustible (plan B de R04): ESA WorldCover 2021 (CC BY 4.0) y la altura del dosel de ETH Global "
                  "Canopy Height 2020 (CC BY 4.0)",
}
ATRIBUCION = (
    "Relieve: Copernicus DEM GLO-30 (© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided "
    "under COPERNICUS by the European Union and ESA). Meteorología: Open-Meteo.com (CC BY 4.0), modelo ECMWF IFS"
)

FINA, RES = 20, 100  # m: la malla en la que se leen las capas y la del modelo
GRUPO = RES // FINA
MARGEN_KM = 10
KM_POR_GRADO = 111.32  # de latitud, y de longitud en el ecuador
POR_PAGINA = 2000  # polígonos del MFE por petición
MODELO = "ecmwf_ifs"
VARIABLES = ("wind_speed_10m", "wind_direction_10m", "temperature_2m", "relative_humidity_2m")
PASO_METEO = 0.1  # grados entre los puntos de la rejilla meteorológica, como R04
PUNTOS_POR_PETICION = 100
PAUSA_METEO = 12  # s entre peticiones: Open-Meteo cuenta cada punto como una llamada (600 por minuto)
DIAS_ANTES = DIAS_DESPUES = 2
ESPERAS = (2, 4, 8, 16)  # s entre reintentos de una petición
ESPERA_LIMITE = 65  # s, si Open-Meteo dice que se ha pasado el límite por minuto (429)


class SinDatos(Exception):
    """Un servicio no responde o no da lo que se le pide: se dice y se para, sin traza. `consejo`, lo que se
    puede hacer además de relanzar."""

    consejo = ""


# ---------- cuentas ----------

def caja_con_margen(caja, km):
    """La caja (oeste, sur, este, norte) con `km` más por cada lado. En longitud, el grado se mide en el paralelo
    más alejado del ecuador, donde es más corto: así el margen nunca baja de `km`.

    >>> [round(v, 4) for v in caja_con_margen((-4.95, 40.15, -4.05, 40.6), 10)]  # la Sierra Oeste
    [-5.0683, 40.0602, -3.9317, 40.6898]
    """
    oeste, sur, este, norte = caja
    dlat = km / KM_POR_GRADO
    dlon = km / (KM_POR_GRADO * math.cos(math.radians(max(abs(sur), abs(norte)))))
    return oeste - dlon, sur - dlat, este + dlon, norte + dlat


def epsg_utm(lon, lat):
    """La UTM (WGS 84) de un punto.

    >>> epsg_utm(-4.4, 40.4), epsg_utm(-7.9, 42.8), epsg_utm(2.2, 41.4)  # Madrid, Ourense y Barcelona
    (32630, 32629, 32631)
    """
    return (32600 if lat >= 0 else 32700) + int((lon + 180) // 6) % 60 + 1


def hojas(caja, paso, nombre):
    """Los nombres de las hojas de `paso` grados, por su esquina suroeste, que tocan la caja.

    >>> hojas((-4.96, 40.14, -4.04, 40.61), 1, glo30)  # la Sierra Oeste en el GLO-30
    ['N40_00_W005_00']
    >>> hojas((-4.96, 39.9, -2.9, 40.61), 3, worldcover)
    ['N39W006', 'N39W003']
    """
    oeste, sur, este, norte = caja
    return [nombre(lat, lon)
            for lat in range(math.floor(sur / paso) * paso, math.ceil(norte / paso) * paso, paso)
            for lon in range(math.floor(oeste / paso) * paso, math.ceil(este / paso) * paso, paso)]


def glo30(lat, lon):
    return f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}_00_{'E' if lon >= 0 else 'W'}{abs(lon):03d}_00"


def worldcover(lat, lon):
    return f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}{'E' if lon >= 0 else 'W'}{abs(lon):03d}"


def puntos_meteo(caja, paso=PASO_METEO):
    """Las latitudes y las longitudes de la rejilla meteorológica que cubre la caja, como las pedía R04.

    >>> puntos_meteo((-4.963, 40.138, -4.043, 40.612))  # la malla de la Sierra Oeste: 7 × 11 puntos
    ([40.1, 40.2, 40.3, 40.4, 40.5, 40.6, 40.7], [-5.0, -4.9, -4.8, -4.7, -4.6, -4.5, -4.4, -4.3, -4.2, -4.1, -4.0])
    """
    import numpy as np

    oeste, sur, este, norte = caja
    lats = np.round(np.arange(math.floor(sur / paso) * paso, norte + paso, paso), 3)
    lons = np.round(np.arange(math.floor(oeste / paso) * paso, este + paso, paso), 3)
    return [float(v) for v in lats], [float(v) for v in lons]


def ventana(fechas):
    """Del primer día al último de la meteorología de esas fechas: dos antes y dos después.

    >>> ventana([date(2026, 7, 24), date(2026, 7, 16)])
    (datetime.date(2026, 7, 14), datetime.date(2026, 7, 26))
    """
    return min(fechas) - timedelta(days=DIAS_ANTES), max(fechas) + timedelta(days=DIAS_DESPUES)


def agrupar(a, como):
    """De la malla de 20 m a la de 100 m, de GRUPO en GRUPO desde la esquina (la última fila y columna sueltas
    se quedan fuera), como `reducir` de R04: la media, o el valor más frecuente (en un empate, el menor).

    >>> import numpy as np
    >>> agrupar(np.arange(100.0).reshape(10, 10), "media").tolist()
    [[22.0, 27.0], [72.0, 77.0]]
    >>> a = np.zeros((5, 6), int); a[:2] = 7; a[2:4, :3] = 2; a[4] = 3
    >>> agrupar(a, "moda").tolist()  # 10 de 7, 6 de 2, 5 de 3 y 4 de 0
    [[7]]
    """
    import numpy as np

    ny, nx = (s // GRUPO * GRUPO for s in a.shape)
    b = a[:ny, :nx].reshape(ny // GRUPO, GRUPO, nx // GRUPO, GRUPO)
    if como == "media":
        return b.mean(axis=(1, 3))
    valores = np.unique(b)
    cuentas = np.stack([(b == v).sum(axis=(1, 3)) for v in valores])
    return valores[cuentas.argmax(0)]


def combustible_mfe(mfe, wc):
    """El modelo de Rothermel/ICONA del Mapa Forestal de España (`id_modcomb`, los 13 de Anderson), a 20 m. Donde
    el MFE no lo da: cultivos y desarbolado → 1 (rastrojo, pasto seco); artificial y agua → sin combustible; sin
    dato o sin polígono → el modelo más frecuente del propio MFE para esa clase de WorldCover en la zona. El agua de
    WorldCover no arde aunque el MFE diga otra cosa. Es `combustible_mfe` de R04 (calibrar.py), tal cual.

    >>> import numpy as np
    >>> mfe = {"id_modcomb": np.array([[7, 0, 0, 999, 0, 4]]), "id_clamfe": np.array([[100, 140, 300, 100, 0, 100]])}
    >>> combustible_mfe(mfe, np.array([[10, 40, 50, 10, 10, 80]])).tolist()
    [[7, 1, 0, 7, 7, 0]]
    """
    import numpy as np

    mc, clase = mfe["id_modcomb"].astype(int), mfe["id_clamfe"]
    cod = np.where((mc >= 1) & (mc <= 13), mc, -1)
    cod[(mc == 0) & np.isin(clase, (140, 200))] = 1
    cod[(mc == 0) & np.isin(clase, (300, 500))] = 0
    validos = cod > 0
    for c in np.unique(wc):
        hay = validos & (wc == c)
        moda = np.bincount(cod[hay]).argmax() if hay.any() else 0
        cod[(cod < 0) & (wc == c)] = moda if c not in (50, 60, 80) else 0
    cod[wc == 80] = 0  # agua en WorldCover 2021 (embalses llenos): no arde aunque el MFE diga otra cosa
    return np.maximum(cod, 0)


def combustible_wc(wc, dosel):
    """El plan B de R04 sin el MFE (`combustible_wc` de calibrar.py, tal cual): el modelo de Anderson desde la clase
    de ESA WorldCover y la altura del dosel de ETH (m). WorldCover infravalora el matorral: buena parte de su
    pastizal es jaral (R04 §1.1), así que el fuego corre más que con el MFE.

    >>> import numpy as np
    >>> wc, dosel = np.array([[10, 10, 20, 20, 30, 30, 40, 50, 80]]), np.array([[8, 2, 4, 1, 3, 0, 0, 9, 0]])
    >>> combustible_wc(wc, dosel).tolist()
    [[7, 6, 4, 6, 2, 1, 1, 0, 0]]
    """
    import numpy as np

    cod = np.zeros(wc.shape, int)
    alto = dosel >= 5
    cod[(wc == 10) & alto] = 7  # arbolado con sotobosque de matorral (pinar, encinar)
    cod[(wc == 10) & ~alto] = 6  # arbolado bajo o claro: matorral
    cod[wc == 20] = np.where(dosel[wc == 20] >= 3, 4, 6)  # matorral alto (jaral denso) / matorral
    cod[wc == 30] = np.where(dosel[wc == 30] >= 3, 2, 1)  # pasto con arbolado o matorral (dehesa) / pasto
    cod[np.isin(wc, (40, 90))] = 1  # rastrojo de cereal, humedal seco
    return cod  # 50 urbano, 60 suelo desnudo, 80 agua…: sin combustible


# ---------- mallas ----------

def malla_de_escenas(zona):
    """La malla de 20 m de las escenas de la zona (todas la comparten, R07), o None si no hay ninguna."""
    import rasterio

    for ruta in sorted((ESCENAS / zona).glob("*/bandas.tif")):
        with rasterio.open(ruta) as fuente:
            if fuente.res == (FINA, FINA) and fuente.transform.b == fuente.transform.d == 0:
                return {"crs": fuente.crs, "transform": fuente.transform, "width": fuente.width,
                        "height": fuente.height}
    return None


def fechas_de_escenas(zona):
    """Las fechas de las escenas de la zona, por el nombre de su carpeta (AAAA-MM-DD_satélite)."""
    return sorted({date.fromisoformat(meta.parent.name[:10]) for meta in (ESCENAS / zona).glob("*/metadatos.json")})


def malla_de_caja(caja):
    """Una malla de 20 m en la UTM del centro de la caja, con las esquinas en múltiplos de 100 m, que cubre la caja
    con MARGEN_KM más por cada lado."""
    from rasterio.crs import CRS
    from rasterio.transform import from_origin
    from rasterio.warp import transform_bounds

    oeste, sur, este, norte = caja_con_margen(caja, MARGEN_KM)
    crs = CRS.from_epsg(epsg_utm((oeste + este) / 2, (sur + norte) / 2))
    xmin, ymin, xmax, ymax = transform_bounds("EPSG:4326", crs, oeste, sur, este, norte, densify_pts=21)
    x0, y0 = math.floor(xmin / RES) * RES, math.floor(ymin / RES) * RES
    x1, y1 = math.ceil(xmax / RES) * RES, math.ceil(ymax / RES) * RES
    return {"crs": crs, "transform": from_origin(x0, y1, FINA, FINA), "width": (x1 - x0) // FINA,
            "height": (y1 - y0) // FINA}


def completar(fina):
    """La malla de 20 m con la última fila y la última columna alargadas hasta completar una celda de 100 m."""
    return {**fina, "width": -(-fina["width"] // GRUPO) * GRUPO, "height": -(-fina["height"] // GRUPO) * GRUPO}


def malla_gruesa(fina):
    """La malla de 100 m de una de 20 m: la misma esquina, sin la última fila y columna sueltas."""
    from rasterio.transform import Affine

    t = fina["transform"]
    return {"crs": fina["crs"], "transform": Affine(RES, 0, t.c, 0, -RES, t.f),
            "width": fina["width"] // GRUPO, "height": fina["height"] // GRUPO}


def hacia_fuera(caja, decimales=6):
    """La caja redondeada hacia fuera: sigue cubriendo lo que cubría.

    >>> hacia_fuera((-4.1234567, 40.1234561, -4.0000001, 40.9999999))
    [-4.123457, 40.123456, -4.0, 41.0]
    """
    f = 10**decimales
    oeste, sur, este, norte = caja
    return [math.floor(oeste * f) / f, math.floor(sur * f) / f, math.ceil(este * f) / f, math.ceil(norte * f) / f]


def caja_lonlat(malla):
    """La caja en lon/lat de la malla."""
    from rasterio.transform import array_bounds
    from rasterio.warp import transform_bounds

    return transform_bounds(malla["crs"], "EPSG:4326", *array_bounds(malla["height"], malla["width"],
                                                                      malla["transform"]))


# ---------- red ----------

def pedir(url, que):
    """El cuerpo de una petición GET, con reintentos. `que` nombra el servicio en el error."""
    for espera in (*ESPERAS, None):
        try:
            with urlopen(Request(url, headers={"User-Agent": AGENTE}), timeout=600) as respuesta:
                return respuesta.read()
        except Exception as error:  # red, HTTP o tiempo agotado: se reintenta igual
            if isinstance(error, HTTPError) and error.code == 429:
                time.sleep(ESPERA_LIMITE)
                continue
            if isinstance(error, HTTPError) and 400 <= error.code < 500:
                raise SinDatos(f"{que} rechaza la petición ({error})") from error
            if espera is None:
                raise SinDatos(f"{que} no responde ({error})") from error
            time.sleep(espera)
    raise SinDatos(f"{que} sigue diciendo que se ha pasado el límite de peticiones")


def leer_en_malla(fuente, malla, remuestreo, nodata):
    """Una capa (un COG remoto por HTTP o un archivo) llevada a la malla: solo se leen los bloques que caen en
    ella. None si no existe (una hoja del GLO-30 en el mar da 404)."""
    import numpy as np
    import rasterio
    from rasterio.errors import RasterioIOError
    from rasterio.vrt import WarpedVRT

    ruta = f"/vsicurl/{fuente}" if str(fuente).startswith("http") else str(fuente)
    entorno = {"GDAL_HTTP_MAX_RETRY": 4, "GDAL_HTTP_RETRY_DELAY": 2, "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
               "GDAL_HTTP_USERAGENT": AGENTE}
    try:
        with rasterio.Env(**entorno), rasterio.open(ruta) as src, WarpedVRT(
                src, crs=malla["crs"], transform=malla["transform"], width=malla["width"],
                height=malla["height"], resampling=remuestreo, nodata=nodata) as vrt:
            return vrt.read(1).astype(np.float32)
    except RasterioIOError as error:
        if "404" in str(error) or "No such file" in str(error):
            return None
        raise SinDatos(f"no puedo leer {fuente} ({error})") from error


# ---------- capas ----------

def mosaico(fuentes, fina, remuestreo, nodata):
    """Las hojas `fuentes` (COG remotos o archivos) llevadas a la malla y juntas, como `a_malla` de R04: `nodata`
    donde ninguna tiene dato. Devuelve también cuántas se han leído: una hoja que no existe no cuenta."""
    import numpy as np

    juntas, leidas = np.full((fina["height"], fina["width"]), nodata, np.float32), 0
    for fuente in fuentes:
        hoja = leer_en_malla(fuente, fina, remuestreo, nodata)
        if hoja is not None:
            juntas, leidas = np.where(hoja != nodata, hoja, juntas), leidas + 1
    return juntas, leidas


def relieve(fina, caja):
    """La altura de cada celda de 100 m (m): el GLO-30 bilineal a 20 m y la media. Sin dato, la media de la zona,
    como R04."""
    import numpy as np
    from rasterio.enums import Resampling

    fuentes = []
    for hoja in hojas(caja, 1, glo30):
        nombre = f"Copernicus_DSM_COG_10_{hoja}_DEM"
        if not (CACHE_RELIEVE / f"{nombre}.404").exists():  # el mar, según la caché de descargar_relieve.py
            local = CACHE_RELIEVE / f"{nombre}.tif"
            fuentes.append(local if local.exists() else MDT.format(nombre=nombre))
    alturas, _ = mosaico(fuentes, fina, Resampling.bilinear, -9999)
    media = agrupar(np.where(alturas == -9999, np.nan, alturas), "media")
    if np.isnan(media).all():
        raise SinDatos("el GLO-30 no tiene relieve en la zona")
    return np.nan_to_num(media, nan=float(np.nanmean(media))).astype(np.float32)


def clases_worldcover(fina, caja):
    """La clase de ESA WorldCover 2021 de cada píxel de 20 m (la más frecuente); 0 sin dato."""
    from rasterio.enums import Resampling

    clases, _ = mosaico([WORLDCOVER.format(hoja=hoja) for hoja in hojas(caja, 3, worldcover)], fina,
                        Resampling.mode, 0)
    return clases.astype("int64")


def altura_dosel(fina, caja):
    """La altura del dosel de ETH Global Canopy Height 2020 (m) de cada píxel de 20 m, la media; 0 sin dato. Sin
    ninguna hoja, no sigue: el plan B pondría matorral bajo en todo el arbolado."""
    import numpy as np
    from rasterio.enums import Resampling

    hojas_dosel = [DOSEL.format(hoja=hoja) for hoja in hojas(caja, 3, worldcover)]  # las de 3° de WorldCover
    alturas, leidas = mosaico(hojas_dosel, fina, Resampling.average, 255)
    if not leidas:
        raise SinDatos("no hay altura del dosel de ETH para la zona")
    return np.where(alturas == 255, 0, alturas)


def bajar_mfe(caja, epsg, cache):
    """Los polígonos del MFE que tocan la caja, por páginas, a la caché: uno por línea, con su modelo y su clase,
    en la ETRS89/UTM de la malla (con la WGS 84/UTM difiere menos de 1 m). Se escribe un temporal y se renombra: un
    corte no deja una caché a medias, ni un temporal."""
    oeste, sur, este, norte = caja
    total, hechos = None, 0
    with escritura_atomica(cache) as temporal:
        with gzip.open(temporal, "wt", encoding="utf-8") as salida:
            while total is None or hechos < total:
                consulta = {"service": "WFS", "version": "2.0.0", "request": "GetFeature",
                            "typeNames": "foto_fija_mfe:ff_uso", "outputFormat": "application/json",
                            "srsName": f"urn:ogc:def:crs:EPSG::{epsg}", "sortBy": "objectid", "count": POR_PAGINA,
                            "startIndex": hechos, "propertyName": "id_modcomb,id_clamfe,geom",
                            "bbox": f"{sur},{oeste},{norte},{este},urn:ogc:def:crs:EPSG::4326"}
                try:
                    pagina = json.loads(pedir(f"{MFE}?{urlencode(consulta)}", "El WFS del Mapa Forestal (IEPNB)"))
                except ValueError as error:
                    raise SinDatos(f"El WFS del Mapa Forestal (IEPNB) da algo que no es JSON ({error})") from error
                lote = pagina.get("features") or []
                total = int(pagina["numberMatched"]) if str(pagina.get("numberMatched", "")).isdigit() else None
                for feature in lote:
                    if feature.get("geometry"):
                        propiedades = feature.get("properties") or {}
                        salida.write(json.dumps({"geometry": feature["geometry"],
                                                 "id_modcomb": int(propiedades.get("id_modcomb") or 0),
                                                 "id_clamfe": int(propiedades.get("id_clamfe") or 0)}) + "\n")
                hechos += len(lote)
                if not lote:
                    break
                print(f"  MFE: {hechos}{f' de {total}' if total else ''} polígonos", flush=True)
        if total is not None and hechos < total:
            raise SinDatos(f"El WFS del Mapa Forestal (IEPNB) ha dado {hechos} de los {total} polígonos de la zona")
    return hechos


def capas_mfe(fina, cache):
    """`id_modcomb` e `id_clamfe` del MFE a 20 m, por el centro del píxel (0 sin polígono), desde la caché, de
    POR_PAGINA en POR_PAGINA polígonos: el MFE de una zona ocupa cientos de MB en memoria."""
    import numpy as np
    from rasterio.features import rasterize

    forma = (fina["height"], fina["width"])
    capas = {atributo: np.zeros(forma, np.int32) for atributo in ("id_modcomb", "id_clamfe")}

    def quemar(lote):
        for atributo, capa in capas.items():
            rasterize(((f["geometry"], f[atributo]) for f in lote), out=capa, transform=fina["transform"])

    lote = []
    with gzip.open(cache, "rt", encoding="utf-8") as entrada:
        for linea in entrada:
            lote.append(json.loads(linea))
            if len(lote) == POR_PAGINA:
                quemar(lote)
                lote = []
    if lote:
        quemar(lote)
    return capas


def combustible(fina, caja, carpeta, fuente):
    """El modelo de Anderson de cada celda de 100 m: el más frecuente de los de 20 m de `combustible_mfe` o, con la
    fuente "worldcover", de `combustible_wc`."""
    import numpy as np

    if fuente == "worldcover":
        codigos = combustible_wc(clases_worldcover(fina, caja), altura_dosel(fina, caja))
        return agrupar(codigos, "moda").astype(np.uint8)
    cache = carpeta / "mfe.jsonl.gz"
    if not cache.exists():
        epsg = 25800 + fina["crs"].to_epsg() % 100  # la ETRS89/UTM del mismo huso
        try:
            if bajar_mfe(caja, epsg, cache) == 0:
                cache.unlink()
                raise SinDatos("el Mapa Forestal (IEPNB) no tiene ningún polígono en la zona: ¿está fuera de España?")
        except SinDatos as error:
            error.consejo = (" o, para no esperar, con --combustible worldcover: el plan B de R04, con WorldCover y la "
                             "altura del dosel, en el que el fuego corre más")
            raise
    codigos = combustible_mfe(capas_mfe(fina, cache), clases_worldcover(fina, caja))
    return agrupar(codigos, "moda").astype(np.uint8)


def bajar_meteo(caja, inicio, fin):
    """La meteorología horaria de la rejilla que cubre la caja, del día `inicio` a las 00:00 al `fin` a las 23:00
    (UTC), de PUNTOS_POR_PETICION en PUNTOS_POR_PETICION puntos."""
    import numpy as np

    lats, lons = puntos_meteo(caja)
    la, lo = (g.ravel().tolist() for g in np.meshgrid(lats, lons, indexing="ij"))
    api = METEO if fin <= date.today() else METEO_FUTURO
    horas = [str(h) for h in np.arange(np.datetime64(f"{inicio}T00:00"), np.datetime64(f"{fin + timedelta(days=1)}T00:00"),
                                        np.timedelta64(1, "h"))]  # como las da Open-Meteo: 2026-07-22T00:00
    puntos = []
    for i in range(0, len(la), PUNTOS_POR_PETICION):
        if i:
            time.sleep(PAUSA_METEO)
        consulta = {"latitude": ",".join(map(str, la[i:i + PUNTOS_POR_PETICION])),
                    "longitude": ",".join(map(str, lo[i:i + PUNTOS_POR_PETICION])),
                    "start_date": inicio.isoformat(), "end_date": fin.isoformat(), "hourly": ",".join(VARIABLES),
                    "models": MODELO, "wind_speed_unit": "kmh", "timezone": "GMT"}
        try:
            lote = json.loads(pedir(f"{api}?{urlencode(consulta)}", "Open-Meteo"))
        except ValueError as error:
            raise SinDatos(f"Open-Meteo da algo que no es JSON ({error})") from error
        puntos += lote if isinstance(lote, list) else [lote]
    if len(puntos) != len(la):
        raise SinDatos(f"Open-Meteo da {len(puntos)} puntos de los {len(la)} pedidos")
    for punto in puntos:
        horario = punto.get("hourly", {})
        if (punto.get("utc_offset_seconds") != 0 or punto.get("hourly_units", {}).get("wind_speed_10m") != "km/h"
                or horario.get("time") != horas):
            raise SinDatos("Open-Meteo no da las horas en UTC o el viento en km/h")
        if any(v is None for variable in VARIABLES for v in horario.get(variable) or [None]):
            raise SinDatos(f"Open-Meteo aún no tiene la meteorología de {inicio} a {fin} completa")
    return {
        "source": {"name": f"Open-Meteo, ECMWF IFS ({MODELO}), {'archivo' if api == METEO else 'historical forecast'}",
                   "url": api, "license": "CC BY 4.0", "attribution": "Open-Meteo.com (CC BY 4.0), ECMWF IFS",
                   "retrieved": date.today().isoformat()},
        "lats": lats,
        "lons": lons,
        "start": horas[0],
        **{variable: [punto["hourly"][variable] for punto in puntos] for variable in VARIABLES},
    }


def ventana_de(meteo):
    """Del primer día al último de una meteorología ya bajada (empieza a las 00:00 y acaba a las 23:00).

    >>> ventana_de({"start": "2026-07-22T00:00", "wind_speed_10m": [[0.0] * 120]})
    (datetime.date(2026, 7, 22), datetime.date(2026, 7, 26))
    """
    inicio = date.fromisoformat(meteo["start"][:10])
    return inicio, inicio + timedelta(days=(len(meteo[VARIABLES[0]][0]) - 1) // 24)


# ---------- la zona ----------

@contextmanager
def escritura_atomica(ruta):
    """Un temporal junto a `ruta` que la sustituye de golpe al acabar. Si algo falla o se corta (Ctrl-C), se borra:
    nunca queda un archivo a medias ni un temporal suelto."""
    temporal = ruta.with_suffix(".tmp")
    try:
        yield temporal
        temporal.replace(ruta)
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise


def escribir_raster(ruta, datos, malla, dtype, **etiquetas):
    import rasterio

    with escritura_atomica(ruta) as temporal, rasterio.open(
            temporal, "w", driver="GTiff", crs=malla["crs"], transform=malla["transform"], width=malla["width"],
            height=malla["height"], count=1, dtype=dtype, compress="deflate") as destino:
        destino.write(datos.astype(dtype), 1)
        destino.update_tags(**etiquetas)


def escribir_json(ruta, datos):
    with escritura_atomica(ruta) as temporal:
        temporal.write_text(json.dumps(datos, ensure_ascii=False))


def preparar(nombre, fina, caja_meteo, fechas, fuente="mfe"):
    """Baja lo que falta de la zona y escribe su `zona.json`: el relieve, la meteorología y, lo último, el
    combustible, que pide el WFS del MFE, el más lento. `fina`, su malla de 20 m, hace falta si falta el combustible
    o el relieve; `caja_meteo`, la caja de la rejilla meteorológica; `fuente`, la del combustible (un combustible
    de la otra se rehace)."""
    import rasterio

    carpeta = SALIDA / nombre
    carpeta.mkdir(parents=True, exist_ok=True)
    inicio_zona = time.monotonic()
    faltan = [f for f in ("relieve.tif", "combustible.tif") if not (carpeta / f).exists()]
    if "combustible.tif" not in faltan:
        with rasterio.open(carpeta / "combustible.tif") as hecho:
            if hecho.tags().get("fuente", "mfe") != fuente:
                faltan.append("combustible.tif")
    if faltan and fina is None:
        raise SinDatos(f"a la zona {nombre} le falta el combustible o el relieve: rehazla con --bbox")
    if "relieve.tif" in faltan:
        escribir_raster(carpeta / "relieve.tif", relieve(fina, caja_meteo), malla_gruesa(fina), "float32")
        print(f"{nombre}: relieve hecho", flush=True)
    inicio, fin = ventana(fechas)
    ruta_meteo, pedir_meteo = carpeta / "meteo.json", True
    if ruta_meteo.exists():
        hecha = json.loads(ruta_meteo.read_text())
        if [hecha["lats"], hecha["lons"]] == list(puntos_meteo(caja_meteo)):  # de otra rejilla no cuenta
            desde, hasta = ventana_de(hecha)
            pedir_meteo = not (desde <= inicio and fin <= hasta)
            inicio, fin = min(inicio, desde), max(fin, hasta)  # si no la cubre, se pide la unión
    if pedir_meteo:
        escribir_json(ruta_meteo, bajar_meteo(caja_meteo, inicio, fin))
        print(f"{nombre}: meteorología del {inicio} al {fin}", flush=True)
    if "combustible.tif" in faltan:
        escribir_raster(carpeta / "combustible.tif", combustible(fina, caja_meteo, carpeta, fuente),
                        malla_gruesa(fina), "uint8", fuente=fuente)
        print(f"{nombre}: combustible hecho ({fuente})", flush=True)
    with rasterio.open(carpeta / "combustible.tif") as hecho:
        gruesa = {"crs": hecho.crs, "transform": hecho.transform, "width": hecho.width, "height": hecho.height}
        fuente = hecho.tags().get("fuente", "mfe")
    escribir_json(carpeta / "zona.json", {
        "zone": nombre,
        "bbox": hacia_fuera(caja_lonlat(gruesa)),
        "meteo_bbox": list(caja_meteo),
        "crs": f"EPSG:{gruesa['crs'].to_epsg()}",
        "dates": [inicio.isoformat(), fin.isoformat()],
        "fuel": fuente,
        "attribution": f"{COMBUSTIBLES[fuente]}. {ATRIBUCION}",
        "created": date.today().isoformat(),
    })
    tamano = sum(f.stat().st_size for f in carpeta.iterdir() if f.is_file())
    sin_cache = tamano - sum(f.stat().st_size for f in carpeta.glob("mfe.jsonl.gz"))
    print(f"{nombre}: {gruesa['height']} × {gruesa['width']} celdas de {RES} m; {tamano / 1e6:.1f} MB "
          f"({sin_cache / 1e6:.1f} MB sin la caché del MFE) en {carpeta}; {time.monotonic() - inicio_zona:.0f} s",
          flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bbox", nargs=4, type=float, metavar=("OESTE", "SUR", "ESTE", "NORTE"),
                   help="caja en grados WGS84, la de la imagen: el script le suma MARGEN_KM")
    p.add_argument("--zona", help="nombre de la zona: una carpeta de data/external/sentinel2/ o, con --bbox, el "
                                  "de la carpeta de salida")
    p.add_argument("--fecha", action="append", type=date.fromisoformat, default=[], metavar="AAAA-MM-DD",
                   help="la fecha de la imagen; se repite. Sin ella, las de las escenas de la zona")
    p.add_argument("--combustible", choices=tuple(COMBUSTIBLES), default="mfe",
                   help="de dónde sale el combustible: el MFE (por defecto) o, si su WFS no responde, el plan B de "
                        "R04 con WorldCover y la altura del dosel, en el que el fuego corre más")
    args = p.parse_args()
    if args.bbox and not args.zona:
        p.error("--bbox va con --zona")
    if args.bbox and not args.fecha:
        p.error("--bbox va con --fecha")
    if args.bbox:
        oeste, sur, este, norte = args.bbox
        if not (-180 <= oeste < este <= 180 and -85 <= sur < norte <= 85):
            p.error("--bbox va oeste sur este norte, en grados, con el oeste menor que el este y el sur menor que el "
                    "norte")
    if args.zona and ("/" in args.zona or args.zona.startswith(".")):
        p.error("--zona es un nombre, no una ruta")

    try:
        if args.bbox:
            fina = malla_de_caja(args.bbox)
            trabajos = [(args.zona, fina, caja_lonlat(fina), args.fecha)]
        else:
            nombres = [args.zona] if args.zona else sorted(c.name for c in ESCENAS.glob("*") if c.is_dir())
            trabajos = []
            for nombre in nombres:
                fina = malla_de_escenas(nombre)
                hecha = SALIDA / nombre / "zona.json"
                if fina is not None:
                    caja = caja_lonlat(fina)  # la de la escena: la rejilla meteorológica de R04
                    fina = completar(fina)
                elif hecha.exists():  # una zona de --bbox: solo puede faltar meteorología
                    caja = tuple(json.loads(hecha.read_text())["meteo_bbox"])
                else:
                    raise SinDatos(f"no hay escenas de {nombre} en {ESCENAS} ni una zona ya bajada: usa --bbox")
                fechas = args.fecha or fechas_de_escenas(nombre)
                if not fechas:
                    raise SinDatos(f"no sé las fechas de {nombre}: usa --fecha")
                trabajos.append((nombre, fina, caja, fechas))
            if not trabajos:
                raise SinDatos(f"no hay escenas en {ESCENAS}: bájalas antes (docs/preparacion.md §4) o usa --bbox")
        for nombre, fina, caja, fechas in trabajos:
            preparar(nombre, fina, caja, fechas, args.combustible)
    except SinDatos as error:
        sys.exit(f"{error}. Lo ya bajado se conserva: vuelve a lanzar el comando más tarde{error.consejo}.")


if __name__ == "__main__":
    main()
