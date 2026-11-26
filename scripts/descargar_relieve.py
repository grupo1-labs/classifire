# /// script
# requires-python = ">=3.11"
# dependencies = ["rasterio>=1.4", "numpy", "pillow>=10", "pmtiles>=3.4"]
# ///
"""Descarga el Copernicus DEM de las zonas de nuestras escenas (data/external/sentinel2/) y lo empaqueta en un PMTiles
de teselas de relieve: el relieve de la vista 3D sin conexión, con el detalle cerca de las escenas y, alrededor, un
relieve amplio que llega hasta el horizonte.

Uso (desde la raíz del repo):
    uv run scripts/descargar_relieve.py              # si se corta, se relanza y sigue
    uv run scripts/descargar_relieve.py --bbox -4.95 40.15 -4.05 40.6  # otra zona más: oeste sur este norte
    uv run scripts/descargar_relieve.py --comprobar  # abre el PMTiles y da la altura del centro de cada zona
    uv run --no-project --with pytest pytest -q scripts/test_descargar_relieve.py  # sus pruebas

Fuente: el Copernicus DEM (ESA), en el S3 de AWS sin cuenta, en hojas de 1° × 1°: el GLO-30, a 1" (~30 m), en COG de
unos 40 MB cada una, y el GLO-90, a 3" (~90 m), de unos 5 MB. Se bajan enteras a una caché, así que el PMTiles se
puede rehacer sin red. Donde no hay hoja (el mar), 0 m. Si otra no baja tras sus reintentos, no escribe el PMTiles,
que tendría un pozo a 0 m. Es un modelo de superficie: lleva la altura de los árboles y los edificios. Con la Sierra
Oeste, Tres Cantos, La Mierla y Niebla (15 oct): 22 hojas del GLO-30 (0,8 GB de caché) y 135 del GLO-90 (115 con
tierra, 0,4 GB), y el PMTiles, 170 MB (25 MB el relieve amplio), en ~50 s.

Cada zona es la caja `bbox_wgs84` de sus escenas, o la de --bbox. El PMTiles lleva dos relieves:
- El de detalle, de z10 a z12, del GLO-30: en la zona con una orla de ORLA_KM, y solo en las teselas de z10 que la
  tocan. En los últimos FUNDIDO_KM de la orla se funde con el relieve amplio, con una curva en S y las esquinas
  redondeadas (como el borde de la ortofoto de descargar_fondo.py).
- El amplio, de z0 a z9, del GLO-90: en la zona con una orla de ORLA_AMPLIA_KM, para que el relieve siga hasta el
  horizonte de la vista 3D, bajo la niebla. En los últimos FUNDIDO_KM baja hasta 0 m, la altura de fuera: sin muro.
Más cerca de z9 fuera del detalle, el mapa amplía la de z9: la web responde 404 a las teselas que faltan, y MapLibre
usa la de un zoom menor (`frontend/src/map/terrain.ts`). El PMTiles apunta en sus metadatos la caja del detalle de
cada zona (`zonas`), ORLA_KM, FUNDIDO_KM y ORLA_AMPLIA_KM.

Las teselas de relieve son Terrarium (la altura es R × 256 + G + B / 256 − 32768) en PNG de 256 × 256, al cuarto de
metro: a z12, un píxel mide ~29 m a la latitud de Madrid, el detalle del GLO-30, y a z9, ~230 m. Por encima de z12,
el mapa amplía z12.

Escribe:
    data/external/relieve/glo30/ y glo90/   la caché de la descarga: lo que ya está no se vuelve a pedir
    data/external/relieve/relieve.pmtiles   de z0 a z12, con la atribución en los metadatos (fuera de git)

Atribución: © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the
European Union and ESA; all rights reserved.
"""

import argparse
import io
import json
import math
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import groupby
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "data" / "external"
ESCENAS = DATOS / "sentinel2"
PMTILES = DATOS / "relieve" / "relieve.pmtiles"
# El Copernicus DEM a 30 m (GLO-30) y a 90 m (GLO-90): su S3, el código de su resolución en el nombre de cada hoja y
# su caché
GLO = {
    30: {"s3": "https://copernicus-dem-30m.s3.amazonaws.com", "codigo": 10, "cache": DATOS / "relieve" / "glo30"},
    90: {"s3": "https://copernicus-dem-90m.s3.amazonaws.com", "codigo": 30, "cache": DATOS / "relieve" / "glo90"},
}
AGENTE = "indra-challenge/1.0 (equipo del III Malackathon, ETSII UMA)"
ATRIBUCION = (
    "Copernicus DEM GLO-30 y GLO-90: © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided "
    "under COPERNICUS by the European Union and ESA; all rights reserved"
)
TIFF = (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")  # cómo empieza un TIFF; un error del servicio llega como XML
ZOOM = 12  # el más alto: a z12, ~29 m por píxel a la latitud de Madrid, el detalle del GLO-30
ZOOM_DETALLE = 10  # desde z10, el relieve de detalle, solo cerca de las escenas; por debajo, el amplio
ORLA_KM = 50  # el detalle llega 50 km más allá de la escena...
FUNDIDO_KM = 20  # ...y en sus últimos 20 km se funde con el amplio, que en sus últimos 20 km baja a 0 m: sin muro
ORLA_AMPLIA_KM = 150  # el relieve amplio llega 150 km más allá de la escena...
# ...y cubre además la Península, Baleares y el Estrecho: así, en la vista 3D alejada (a 80°, hasta ~1.000 km), acaba en
# la costa, donde el suelo plano de fuera es el mar. La niebla de MapLibre apenas cubre a 300 km de una cámara alejada.
PENINSULA = (-9.9, 35.6, 4.6, 44.0)
PASO_M = 0.25  # la precisión de las alturas en las teselas
KM_POR_GRADO = 111.32  # de latitud; los de longitud, por el coseno de la latitud
RADIO = 6378137  # de la Tierra en Web Mercator, en m
HILOS = 4  # hojas que se bajan a la vez
ESPERAS = (2, 4, 8, 16)  # segundos entre reintentos de una hoja


def tesela(lon, lat, z):
    """La tesela (x, y) de la cuadrícula Web Mercator del zoom z que contiene el punto.

    >>> tesela(-3.70, 40.42, 1), tesela(-3.70, 40.42, 2)  # Madrid: cuadrante noroeste
    ((0, 0), (1, 1))
    >>> tesela(-4.95, 40.60, 10), tesela(-4.05, 40.15, 10)  # esquinas de la Sierra Oeste
    ((497, 385), (500, 387))
    """
    n = 2**z
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2
    return int((lon + 180) / 360 * n), int(y * n)


def teselas(caja, z):
    """Las teselas (x, y) del zoom z que cubren la caja (oeste, sur, este, norte).

    >>> teselas((-4.95, 40.15, -4.05, 40.60), 10)[:3], len(teselas((-4.95, 40.15, -4.05, 40.60), 10))
    ([(497, 385), (497, 386), (497, 387)], 12)
    """
    oeste, sur, este, norte = caja
    (x0, y0), (x1, y1) = tesela(oeste, norte, z), tesela(este, sur, z)
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def orla(caja, km):
    """La caja (oeste, sur, este, norte) con `km` más por cada lado.

    >>> [round(grados, 3) for grados in orla((-4.95, 40.15, -4.05, 40.60), 50)]  # la Sierra Oeste
    [-5.54, 39.701, -3.46, 41.049]
    """
    oeste, sur, este, norte = caja
    lon, lat = km / (KM_POR_GRADO * math.cos(math.radians((sur + norte) / 2))), km / KM_POR_GRADO
    return oeste - lon, sur - lat, este + lon, norte + lat


def limites(cajas):
    """La caja (oeste, sur, este, norte) que cubre todas."""
    oeste, sur, este, norte = zip(*cajas, strict=True)
    return min(oeste), min(sur), max(este), max(norte)


def hojas(cajas):
    """Las hojas del Copernicus DEM que tocan las cajas (oeste, sur, este, norte), sin repetir. Son de 1° × 1° y se
    llaman por su esquina suroeste.

    >>> hojas([(-4.89, 39.95, -3.71, 40.85)])
    ['N39_00_W004_00', 'N39_00_W005_00', 'N40_00_W004_00', 'N40_00_W005_00']
    >>> hojas([(0.5, -0.5, 1.5, 0.5), (0.2, 0.2, 0.8, 1.0)])  # a los dos lados del ecuador y de Greenwich
    ['N00_00_E000_00', 'N00_00_E001_00', 'S01_00_E000_00', 'S01_00_E001_00']
    """
    todas = set()
    for oeste, sur, este, norte in cajas:
        todas.update(
            f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}_00_{'E' if lon >= 0 else 'W'}{abs(lon):03d}_00"
            for lat in range(math.floor(sur), math.ceil(norte))
            for lon in range(math.floor(oeste), math.ceil(este))
        )
    return sorted(todas)


def nombre(glo, hoja):
    """El nombre de una hoja del GLO-30 o del GLO-90 (`glo`, 30 o 90) en su S3.

    >>> nombre(30, "N40_00_W005_00"), nombre(90, "N40_00_W005_00")
    ('Copernicus_DSM_COG_10_N40_00_W005_00_DEM', 'Copernicus_DSM_COG_30_N40_00_W005_00_DEM')
    """
    return f"Copernicus_DSM_COG_{GLO[glo]['codigo']}_{hoja}_DEM"


def ruta(glo, hoja):
    return GLO[glo]["cache"] / f"{nombre(glo, hoja)}.tif"


def ruta_404(glo, hoja):
    """El archivo vacío que dice que el Copernicus DEM no tiene la hoja (un 404: el mar), para no volver a pedirla."""
    return GLO[glo]["cache"] / f"{nombre(glo, hoja)}.404"


def zonas():
    """Las zonas de las escenas descargadas, {nombre (la carpeta): la caja que cubre sus escenas}."""
    cajas = {}
    for meta in ESCENAS.glob("*/*/metadatos.json"):
        cajas.setdefault(meta.parent.parent.name, []).append(json.loads(meta.read_text())["bbox_wgs84"])
    return {zona: limites(lista) for zona, lista in sorted(cajas.items())}


def bajar(glo, hoja):
    """Baja una hoja del GLO-30 o del GLO-90 a su caché. Escribe un temporal y lo renombra: un corte no deja hojas a
    medias. Si el Copernicus DEM no la tiene (un 404: el mar), deja su `ruta_404`."""
    peticion = Request(f"{GLO[glo]['s3']}/{nombre(glo, hoja)}/{nombre(glo, hoja)}.tif", headers={"User-Agent": AGENTE})
    for espera in (*ESPERAS, None):
        try:
            with urlopen(peticion, timeout=120) as respuesta:
                datos = respuesta.read()
            if datos[:4] not in TIFF:
                raise ValueError("la respuesta no es un TIFF")
            break
        except Exception as error:  # red, HTTP, tiempo agotado o respuesta rara: se reintenta igual
            if isinstance(error, HTTPError) and error.code == 404:
                ruta_404(glo, hoja).parent.mkdir(parents=True, exist_ok=True)
                ruta_404(glo, hoja).touch()
                return
            if espera is None:
                intentos = len(ESPERAS) + 1
                raise RuntimeError(f"la hoja {hoja} del GLO-{glo} falla tras {intentos} intentos: {error}") from error
            time.sleep(espera)
    destino = ruta(glo, hoja)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_suffix(".tmp")
    temporal.write_bytes(datos)
    temporal.replace(destino)


def descargar(pendientes):
    """Baja las hojas, pares (glo, hoja), HILOS a la vez, y devuelve los errores de las que fallan tras sus reintentos.
    Las demás quedan en la caché. Si se corta (Ctrl-C), no empieza ninguna más: las que se estaban bajando acaban."""
    errores = []
    hilos = ThreadPoolExecutor(HILOS)
    try:
        futuros = [hilos.submit(bajar, glo, hoja) for glo, hoja in pendientes]
        for hechas, futuro in enumerate(as_completed(futuros), 1):
            try:
                futuro.result()
            except RuntimeError as error:
                errores.append(str(error))
            print(f"  {hechas}/{len(futuros)} hojas del Copernicus DEM", flush=True)
    finally:
        hilos.shutdown(cancel_futures=True)
    return errores


def mosaico(glo, lista):
    """Las hojas del GLO-30 o del GLO-90 de la caché juntas en una sola imagen, un VRT de GDAL: no copia nada, y la
    reproyección lee de cada hoja solo lo que necesita. Donde no hay hoja (el mar), 0 m."""
    import rasterio

    fuentes = []  # (archivo, ancho, alto, transformada), con la transformada de píxeles a grados
    for hoja in lista:
        if ruta(glo, hoja).exists():
            with rasterio.open(ruta(glo, hoja)) as fuente:
                fuentes.append((ruta(glo, hoja), fuente.width, fuente.height, fuente.transform))
    if not fuentes:
        raise SystemExit(f"El GLO-{glo} no tiene ninguna hoja en estas zonas: son mar.")
    paso_x, paso_y = min(t.a for *_, t in fuentes), min(-t.e for *_, t in fuentes)
    oeste, norte = min(t.c for *_, t in fuentes), max(t.f for *_, t in fuentes)
    este = max(t.c + ancho * t.a for _, ancho, _, t in fuentes)
    sur = min(t.f + alto * t.e for _, _, alto, t in fuentes)
    piezas = "".join(
        f'<SimpleSource><SourceFilename relativeToVRT="0">{escape(str(archivo))}</SourceFilename>'
        f"<SourceBand>1</SourceBand>"
        f'<SrcRect xOff="0" yOff="0" xSize="{ancho}" ySize="{alto}"/>'
        f'<DstRect xOff="{round((t.c - oeste) / paso_x)}" yOff="{round((norte - t.f) / paso_y)}" '
        f'xSize="{round(ancho * t.a / paso_x)}" ySize="{round(alto * -t.e / paso_y)}"/></SimpleSource>'
        for archivo, ancho, alto, t in fuentes
    )
    return (
        f'<VRTDataset rasterXSize="{round((este - oeste) / paso_x)}" rasterYSize="{round((norte - sur) / paso_y)}">'
        f'<SRS dataAxisToSRSAxisMapping="2,1">EPSG:4326</SRS>'
        f"<GeoTransform>{oeste!r}, {paso_x!r}, 0, {norte!r}, 0, {-paso_y!r}</GeoTransform>"
        f'<VRTRasterBand dataType="Float32" band="1">{piezas}</VRTRasterBand></VRTDataset>'
    )


def fundido(lon, lat, cajas):
    """El peso de las cajas en (lon, lat), de 0 a 1, con números o con matrices de numpy: 1 dentro de las cajas y, en
    los últimos FUNDIDO_KM de cada una, una curva en S hasta 0 en su borde, con las esquinas redondeadas (la distancia
    hacia dentro de un rectángulo de esquinas redondeadas, como `alfa` en descargar_fondo.py, que funde así el borde
    de la ortofoto). Donde se tocan dos cajas, la mayor. Es lo que queda del GLO-30 en el detalle y del GLO-90 en el
    relieve amplio."""
    import numpy as np  # solo aquí: las pruebas cargan el módulo sin numpy

    queda = 0
    for oeste, sur, este, norte in cajas:
        km_x, km_y = KM_POR_GRADO * math.cos(math.radians((sur + norte) / 2)), KM_POR_GRADO
        # Cuánto se sale el punto, en km, del rectángulo interior: el de la caja sin el fundido
        qx = np.abs(lon - (oeste + este) / 2) * km_x - ((este - oeste) / 2 * km_x - FUNDIDO_KM)
        qy = np.abs(lat - (sur + norte) / 2) * km_y - ((norte - sur) / 2 * km_y - FUNDIDO_KM)
        hasta_el_borde = FUNDIDO_KM - np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) - np.minimum(np.maximum(qx, qy), 0)
        t = np.clip(hasta_el_borde / FUNDIDO_KM, 0, 1)
        queda = np.maximum(queda, t * t * (3 - 2 * t))
    return queda


def centros(z, x, y):
    """Las longitudes (una fila) y las latitudes (una columna) de los centros de los píxeles de la tesela (z, x, y)."""
    import numpy as np

    n, partes = 2**z, (np.arange(256) + 0.5) / 256
    lon = (x + partes) / n * 360 - 180
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + partes) / n))))
    return lon[np.newaxis, :], lat[:, np.newaxis]


def reproyectar(dem, z, x, y, remuestreo="bilinear"):
    """Las alturas de la tesela (z, x, y), 256 × 256 en m: las del mosaico (un dataset de rasterio), reproyectadas con
    interpolación bilineal o, si la tesela tiene píxeles mayores que los del mosaico, con su media (`average`)."""
    import numpy as np
    import rasterio
    from rasterio.transform import from_bounds
    from rasterio.warp import Resampling, reproject

    lado = 2 * math.pi * RADIO / 2**z
    oeste, norte = -math.pi * RADIO + x * lado, math.pi * RADIO - y * lado
    destino = np.zeros((256, 256), "float32")
    malla = from_bounds(oeste, norte - lado, oeste + lado, norte, 256, 256)
    reproject(rasterio.band(dem, 1), destino, dst_transform=malla, dst_crs="EPSG:3857",
              resampling=Resampling[remuestreo])
    return destino


def alturas_amplias(glo90, z, x, y, cajas_amplias):
    """Las alturas del relieve amplio en la tesela: las del GLO-90, por lo que deja `fundido` de las cajas amplias.
    None si son 0 m enteras."""
    queda = fundido(*centros(z, x, y), cajas_amplias)
    if not queda.any():
        return None
    return reproyectar(glo90, z, x, y, "average") * queda


def alturas_detalle(glo30, glo90, z, x, y, cajas_detalle, cajas_amplias):
    """Las alturas del relieve de detalle en la tesela: las del GLO-30 dentro de las cajas del detalle (cada zona con
    ORLA_KM) y, en sus últimos FUNDIDO_KM, fundidas con las del relieve amplio, que son las que quedan fuera."""
    lon, lat = centros(z, x, y)
    peso = fundido(lon, lat, cajas_detalle)  # el del GLO-30: 1 dentro, 0 fuera
    alturas = 0
    if peso.any():
        alturas = alturas + peso * reproyectar(glo30, z, x, y)
    if (peso < 1).any():
        alturas = alturas + (1 - peso) * reproyectar(glo90, z, x, y) * fundido(lon, lat, cajas_amplias)
    return alturas


def reducir(hijas):
    """La tesela de un zoom a partir de sus hijas del zoom de encima, {(columna, fila): alturas}, con la columna y la
    fila 0 o 1: la media de cada 2 × 2 píxeles. La hija que falta o que es None cuenta como 0 m; si todas lo son,
    None."""
    import numpy as np

    if all(hija is None for hija in hijas.values()):
        return None
    lienzo = np.zeros((512, 512), "float32")
    for (columna, fila), hija in hijas.items():
        if hija is not None:
            lienzo[fila * 256:(fila + 1) * 256, columna * 256:(columna + 1) * 256] = hija
    return lienzo.reshape(256, 2, 256, 2).mean(axis=(1, 3))


def piramide(primeras, arriba, abajo, alturas):
    """Las teselas (z, x, y, alturas) de un relieve: las (x, y) `primeras` del zoom `arriba`, con `alturas(z, x, y)`,
    y debajo, hasta el zoom `abajo`, cada una reduciendo sus hijas. Va de madre en madre: las de arriba, las que más
    ocupan, no están nunca todas en memoria."""

    def madre(xy):
        return xy[0] // 2, xy[1] // 2

    nivel = ((xy, alturas(arriba, *xy)) for xy in sorted(primeras, key=madre))
    for z in range(arriba, abajo - 1, -1):
        madres = []
        for xy_madre, hermanas in groupby(nivel, key=lambda tesela: madre(tesela[0])):
            hijas = {}
            for (x, y), alturas_xy in hermanas:
                yield z, x, y, alturas_xy
                hijas[x % 2, y % 2] = alturas_xy
            if z > abajo:
                madres.append((xy_madre, reducir(hijas)))
        nivel = sorted(madres, key=lambda tesela: madre(tesela[0]))


def teselas_detalle(cajas_detalle):
    """Las teselas de ZOOM del relieve de detalle: las de cada tesela de ZOOM_DETALLE que toca una caja del detalle,
    enteras. Así, cada tesela de ZOOM_DETALLE a ZOOM que hay tiene sus cuatro hijas, y las que reducen no tienen
    huecos.

    >>> len(teselas_detalle([(-4.0, 40.0, -3.99, 40.01)]))  # una tesela de z10, con sus 16 de z12
    16
    """
    lado = 2 ** (ZOOM - ZOOM_DETALLE)
    return sorted({(x * lado + i, y * lado + j) for caja in cajas_detalle for x, y in teselas(caja, ZOOM_DETALLE)
                   for i in range(lado) for j in range(lado)})


def todas(glo30, glo90, cajas_detalle, cajas_amplias):
    """Las teselas (z, x, y, alturas) del PMTiles: las del detalle, de ZOOM a ZOOM_DETALLE, en las teselas de
    ZOOM_DETALLE que tocan sus cajas, y las del relieve amplio, de ZOOM_DETALLE − 1 a z0, en las que tocan las
    cajas amplias."""
    yield from piramide(teselas_detalle(cajas_detalle), ZOOM, ZOOM_DETALLE,
                        lambda z, x, y: alturas_detalle(glo30, glo90, z, x, y, cajas_detalle, cajas_amplias))
    primeras = {xy for caja in cajas_amplias for xy in teselas(caja, ZOOM_DETALLE - 1)}
    yield from piramide(primeras, ZOOM_DETALLE - 1, 0,
                        lambda z, x, y: alturas_amplias(glo90, z, x, y, cajas_amplias))


def terrarium(alturas):
    """Las alturas en m (una matriz) como imagen RGB Terrarium, la codificación que lee MapLibre: la altura es
    R × 256 + G + B / 256 − 32768. Al cuarto de metro (PASO_M): más fino no aporta nada a un modelo de 30 m, y con
    todos los decimales la tesela ocupa el doble."""
    import numpy as np

    por_metro = round(1 / PASO_M)
    pasos = np.clip(np.round((np.nan_to_num(alturas) + 32768) * por_metro), 0, 65536 * por_metro - 1).astype(np.int64)
    metros = pasos // por_metro
    return np.stack([metros // 256, metros % 256, pasos % por_metro * (256 // por_metro)], axis=-1).astype(np.uint8)


def decodificar(datos):
    """Las alturas en m de una tesela Terrarium en PNG: lo que hace MapLibre al leerla."""
    import numpy as np
    from PIL import Image

    rgb = np.asarray(Image.open(io.BytesIO(datos)).convert("RGB")).astype("float64")
    return rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768


def png(alturas):
    """La tesela en PNG; con None, a 0 m."""
    import numpy as np
    from PIL import Image

    datos = io.BytesIO()
    Image.fromarray(terrarium(np.zeros((256, 256)) if alturas is None else alturas), "RGB").save(datos, "PNG")
    return datos.getvalue()


def codificar(todas):
    """Las teselas (z, x, y, alturas) en PNG, {(z, x, y): datos}. En hilos: Pillow suelta el GIL al comprimir."""
    with ThreadPoolExecutor() as hilos:
        futuros = {(z, x, y): hilos.submit(png, alturas) for z, x, y, alturas in todas}
    return {t: futuro.result() for t, futuro in futuros.items()}


def empaquetar(construidas, detalle_de, cajas_amplias):
    """Escribe el PMTiles con las teselas, ordenadas por su identificador, y apunta en sus metadatos la caja del
    detalle de cada zona, `detalle_de` ({zona: (oeste, sur, este, norte)}). Su caja es la de todas las amplias."""
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer

    # El escritor junta las teselas en un temporal: en disco, junto al PMTiles, y no en /tmp, que puede estar en RAM
    tempfile.tempdir = str(PMTILES.parent)
    temporal = PMTILES.with_suffix(".tmp")
    oeste, sur, este, norte = limites(cajas_amplias)
    with temporal.open("wb") as f:
        escritor = Writer(f)
        for tile_id, t in sorted((zxy_to_tileid(*t), t) for t in construidas):
            escritor.write_tile(tile_id, construidas[t])
        cabecera = {
            "tile_type": TileType.PNG,
            "tile_compression": Compression.NONE,
            "min_lon_e7": round(oeste * 1e7),
            "min_lat_e7": round(sur * 1e7),
            "max_lon_e7": round(este * 1e7),
            "max_lat_e7": round(norte * 1e7),
        }
        metadatos = {
            "name": "Relieve (Copernicus DEM GLO-30 y GLO-90)",
            "attribution": ATRIBUCION,
            "encoding": "terrarium",
            "description": "Copernicus DEM en teselas de relieve Terrarium, al cuarto de metro: el GLO-30 de "
                           f"z{ZOOM_DETALLE} a z{ZOOM} cerca de las zonas, y el GLO-90 de z0 a z{ZOOM_DETALLE - 1}, "
                           "más lejos.",
            "zonas": {zona: [round(grados, 5) for grados in caja] for zona, caja in detalle_de.items()},
            "orla_km": ORLA_KM,
            "fundido_km": FUNDIDO_KM,
            "orla_amplia_km": ORLA_AMPLIA_KM,
        }
        escritor.finalize(cabecera, metadatos)
    temporal.replace(PMTILES)  # de golpe: un corte no deja un PMTiles roto


def comprobar():
    """Abre el PMTiles y decodifica, de cada zona de sus metadatos, la tesela de su centro a z10 y a ZOOM, y la del
    relieve amplio a z9, 100 km al norte del centro. Devuelve 1 si falta algo."""
    from pmtiles.reader import MmapSource, Reader

    if not PMTILES.exists():
        raise SystemExit(f"No hay PMTiles en {PMTILES}: créalo con uv run scripts/descargar_relieve.py")
    with PMTILES.open("rb") as f:
        lector = Reader(MmapSource(f))
        cabecera, metadatos = lector.header(), lector.metadata()
        print(
            f"{PMTILES}: {PMTILES.stat().st_size / 1e6:.0f} MB, {cabecera['addressed_tiles_count']} teselas "
            f"de z{cabecera['min_zoom']} a z{cabecera['max_zoom']}, {metadatos.get('encoding')}; "
            f"atribución: {metadatos.get('attribution')}"
        )
        fallos = metadatos.get("attribution") != ATRIBUCION or metadatos.get("encoding") != "terrarium"
        for zona, (oeste, sur, este, norte) in metadatos.get("zonas", {}).items():
            lon, lat = (oeste + este) / 2, (sur + norte) / 2
            for z, donde, al_norte in ((ZOOM_DETALLE, "en el centro", 0), (ZOOM, "en el centro", 0),
                                       (ZOOM_DETALLE - 1, "a 100 km al norte", 100 / KM_POR_GRADO)):
                px, py = tesela(lon, lat + al_norte, z + 8)  # el píxel, en todo el mundo
                datos = lector.get(z, px // 256, py // 256)
                if not datos:
                    fallos = True
                    print(f"  {zona} z{z}/{px // 256}/{py // 256}: FALTA")
                    continue
                alturas = decodificar(datos)
                print(f"  {zona} z{z}/{px // 256}/{py // 256}: {alturas[py % 256, px % 256]:.0f} m {donde}; "
                      f"en la tesela, de {alturas.min():.0f} a {alturas.max():.0f} m")
    return 1 if fallos else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bbox", nargs=4, type=float, action="append", default=[],
                   metavar=("OESTE", "SUR", "ESTE", "NORTE"),
                   help="otra zona, en grados WGS84 (la caja de la imagen), además de las de las escenas; se repite")
    p.add_argument("--comprobar", action="store_true", help="solo comprueba el PMTiles ya hecho")
    args = p.parse_args()
    for oeste, sur, este, norte in args.bbox:
        if not (-180 <= oeste < este <= 180 and -85 <= sur < norte <= 85):
            p.error(f"--bbox {oeste:g} {sur:g} {este:g} {norte:g}: va oeste sur este norte, en grados, con el oeste "
                    "menor que el este y el sur menor que el norte")
    if args.comprobar:
        raise SystemExit(comprobar())
    from rasterio.io import MemoryFile

    imagenes = zonas() | {"bbox " + " ".join(f"{grados:g}" for grados in caja): tuple(caja) for caja in args.bbox}
    if not imagenes:
        raise SystemExit(f"No hay escenas en {ESCENAS}: bájalas antes (docs/preparacion.md §4) o usa --bbox.")
    detalle_de = {zona: orla(caja, ORLA_KM) for zona, caja in imagenes.items()}
    cajas_amplias = [PENINSULA, *(orla(caja, ORLA_AMPLIA_KM) for caja in imagenes.values())]
    necesarias = {30: hojas(detalle_de.values()), 90: hojas(cajas_amplias)}
    pendientes = [(glo, hoja) for glo, lista in necesarias.items() for hoja in lista
                  if not ruta(glo, hoja).exists() and not ruta_404(glo, hoja).exists()]
    print(f"{', '.join(detalle_de)}: {len(necesarias[30])} hojas del GLO-30 y {len(necesarias[90])} del GLO-90; "
          f"por bajar, {len(pendientes)}", flush=True)
    inicio = time.monotonic()
    errores = descargar(pendientes)
    print(f"Descarga: {time.monotonic() - inicio:.0f} s", flush=True)
    if errores:
        raise SystemExit("\n".join(errores) + "\nSin ellas, el relieve tendría un pozo a 0 m, así que no escribo el "
                         "PMTiles: vuelve a lanzar el comando más tarde y pedirá solo las que faltan.")

    PMTILES.parent.mkdir(parents=True, exist_ok=True)
    inicio = time.monotonic()
    with (MemoryFile(mosaico(30, necesarias[30]).encode(), ext=".vrt") as vrt30, vrt30.open() as glo30,
          MemoryFile(mosaico(90, necesarias[90]).encode(), ext=".vrt") as vrt90, vrt90.open() as glo90):
        construidas = codificar(todas(glo30, glo90, list(detalle_de.values()), cajas_amplias))
    empaquetar(construidas, detalle_de, cajas_amplias)
    print(f"{PMTILES}: {len(construidas)} teselas de z0 a z{ZOOM}, {PMTILES.stat().st_size / 1e6:.0f} MB, "
          f"en {time.monotonic() - inicio:.0f} s", flush=True)

if __name__ == "__main__":
    main()
