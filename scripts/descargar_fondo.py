# /// script
# requires-python = ">=3.11"
# dependencies = ["pmtiles>=3.4", "pillow>=10", "numpy", "scipy", "rasterio>=1.4", "opencv-python-headless"]
# ///
"""Descarga la ortofoto PNOA del WMTS del IGN para las zonas de nuestras escenas (data/external/sentinel2/) y la
empaqueta en un PMTiles: el fondo de mapa sin conexión. Deja también sus zooms bajos para la URL pública.

Uso (desde la raíz del repo):
    uv run scripts/descargar_fondo.py              # si se corta, se relanza y sigue
    uv run scripts/descargar_fondo.py --comprobar  # abre el PMTiles y pide una tesela de cada zona a z10 y a z14
    uv run --no-project --with pytest pytest -q scripts/test_descargar_fondo.py  # sus pruebas

Del IGN solo se pide z14. Hasta z13, su WMTS sirve otra imagen («Imágenes de satélite Sentinel y ortofotos PNOA»,
dice su GetCapabilities), más clara y saturada: en la Sierra Oeste, color medio (107, 105, 77) hasta z13 y
(69, 73, 60) desde z14. Por eso los zooms 0–13 se construyen reduciendo z14, y el fondo tiene los mismos colores
a cualquier zoom. Por encima de z14, el mapa amplía z14 (unos 7 m por píxel).

Cada zona es la caja `bbox_wgs84` de sus escenas con una orla de ORLA_KM. En los últimos FUNDIDO_KM de la orla,
la ortofoto se disuelve hasta ser transparente en su borde, con una curva en S y las esquinas redondeadas, para
que no corte en seco contra lo que haya debajo. Las teselas van en WebP con esa transparencia: fuera de la zona,
nada, y no negro.

Las hojas del mosaico PNOA, vuelos de distintas fechas, se ven como rectángulos de otro tono. Se igualan con una escena
Sentinel-2 de una sola pasada, de antes del fuego y sin nubes (REFERENCIAS): de la diferencia de tono entre las dos,
un filtro bilateral grande deja solo lo que va por bloques, y eso se le quita a cada tesela de z14 antes de hacer la
pirámide (`igualar_hojas`). La ortofoto conserva su detalle y sus colores por debajo de ~1–2 km.

Escribe:
    data/external/fondo/teselas/14/<x>/<y>.jpg  la caché de la descarga: lo que ya está no se vuelve a pedir
    data/external/fondo/pnoa.pmtiles            de z0 a z14, con la atribución en los metadatos (fuera de git)
    frontend/public/fondo/<zona>/               de z9 a z13 de cada zona de la URL pública (ZONAS_WEB), con menos
                                                calidad porque va en git, y fondo/zonas.json, el índice con la caja de
                                                cada una: la web pone la de la zona de la imagen
    frontend/public/fondo/<zona>/correccion.webp  la corrección de tono de la zona en la malla de z14 (`campo_web`),
                                                con la que la web iguala las teselas del IGN desde z14

Para cubrir una zona nueva, se baja su escena con descargar_escenas.py y se vuelve a lanzar este script: solo pide
lo nuevo. Con --zonas, solo esas zonas (las demás no van al PMTiles):
    uv run scripts/descargar_fondo.py --zonas sierra-oeste-2026 tres-cantos-2025 la-mierla-2026 niebla-2026
"""

import argparse
import io
import json
import math
import shutil
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import groupby
from pathlib import Path
from urllib.request import Request, urlopen

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "data" / "external"
ESCENAS = DATOS / "sentinel2"
CACHE = DATOS / "fondo" / "teselas"
PMTILES = DATOS / "fondo" / "pnoa.pmtiles"
WEB = RAIZ / "frontend" / "public" / "fondo"
# Capa y cuadrícula sacadas del GetCapabilities: https://www.ign.es/wmts/pnoa-ma?request=GetCapabilities&service=WMTS
WMTS = (
    "https://www.ign.es/wmts/pnoa-ma?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0"
    "&LAYER=OI.OrthoimageCoverage&STYLE=default&TILEMATRIXSET=GoogleMapsCompatible"
    "&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&FORMAT=image/jpeg"
)
AGENTE = "indra-challenge/1.0 (equipo del III Malackathon, ETSII UMA)"
ATRIBUCION = "© Instituto Geográfico Nacional (PNOA, CC-BY 4.0)"
JPEG = b"\xff\xd8"  # cómo empieza un JPEG; un error del servicio llega como XML
ZOOM_IGN = 14  # el único zoom que se pide al IGN; los de debajo se construyen reduciéndolo
ZOOMS_WEB = range(9, 14)  # los de la URL pública: desde z14, la web pide el WMTS del IGN
# Las zonas de la URL pública (la de la galería, frontend/public/results/) y su caja: la de sus escenas con su orla
# o, para los pares oficiales de otras zonas, la huella de su imagen (`georeference.corners_lonlat` del precalculado)
# con la misma orla: sus escenas de referencia, a 60 m, cubren mucho más de lo que enseña la galería, y lo de la web
# va en el repo.
ZONAS_WEB = {
    "sierra-oeste-2026": None,
    "la-mierla-2026": (-3.4205, 40.9252, -2.6961, 41.2628),
    "niebla-2026": (-6.8413, 37.3996, -6.479, 37.5774),
}
ORLA_KM = 13  # la ortofoto llega 13 km más allá de la escena (su malla UTM se sale ~1 km de la caja)...
FUNDIDO_KM = 10  # ...y en los últimos 10 km de esa orla se disuelve hasta ser transparente en su borde
KM_POR_GRADO = 111.32  # de latitud; los de longitud, por el coseno de la latitud
CALIDAD = 82  # la de los WebP del PMTiles, como en la maqueta
CALIDAD_WEB = 55  # la de la URL pública, que va en el repo: la Sierra Oeste de z9 a z13, 7,6 MB (a 82, 13,7 MB)
WEB_MAX = 16_000_000  # bytes que puede ocupar en el repo: 8 MB la Sierra Oeste y los pares
# oficiales de Niebla y La Mierla
HILOS = 4  # peticiones a la vez: pocas, para no cargar el servicio del IGN
# La referencia de tono de cada zona, relativa a data/external/: escenas Sentinel-2 de antes del fuego, sin nubes ni
# humo, que cubran la caja de la zona con su orla. Si son varias pasadas, cada punto toma la primera que lo ve, y las
# demás se igualan antes a ella en lo que comparten (`referencia_en`). Las de la Sierra Oeste, bajadas para esto (el
# 16 jul tiene el humo de El Barraco y no cubre la orla): el 3 jul (S2A, 0 % de nubes) solo ve el este de la caja, y
# el 4 jul (S2C) el resto. Sirven también para Tres Cantos. Las de La Mierla, las mismas fechas (la del 6 jul de su
# biblioteca tiene cúmulos, y sus sombras se calcaban):
#     uv run scripts/descargar_escenas.py data/external/fondo/referencia/sierra-oeste-2026 2026-07-03 2026-07-04 \
#         --bbox -5.11 40.02 -3.35 40.85 --resolucion 60
#     uv run scripts/descargar_escenas.py data/external/fondo/referencia/la-mierla-2026 2026-07-03 2026-07-04 \
#         --bbox -3.93 40.57 -2.22 41.63 --resolucion 60
_SIERRA_OESTE = (
    "fondo/referencia/sierra-oeste-2026/2026-07-03_S2A/bandas.tif",
    "fondo/referencia/sierra-oeste-2026/2026-07-04_S2C/bandas.tif",
)
REFERENCIAS = {
    "sierra-oeste-2026": _SIERRA_OESTE,
    "tres-cantos-2025": _SIERRA_OESTE,
    "la-mierla-2026": (
        "fondo/referencia/la-mierla-2026/2026-07-03_S2A/bandas.tif",
        "fondo/referencia/la-mierla-2026/2026-07-04_S2C/bandas.tif",
    ),
    "niebla-2026": ("sentinel2/niebla-2026/2026-08-05_S2A/bandas.tif",),
}
DIVISOR_TONO = 8  # el mosaico de la corrección: cada tesela de z14 en 32 × 32 px (~58 m por píxel)
SIGMA_ESPACIO = 20  # px de ese mosaico (~1,2 km): de ahí para abajo, el tono es el de la ortofoto
SIGMA_TONO = 0.08  # el salto de tono (log) que el filtro bilateral respeta: el de una hoja
SCL_SIN_REFERENCIA = (0, 1, 2, 3, 8, 9, 10)  # sin dato, saturado, sombras (oscuras y de nube), nubes y cirros
# Las sombras de las nubes caen desplazadas y la SCL no las marca enteras: alrededor de cada nube, tampoco (~500 m).
MARGEN_NUBES_PX = 8
# La corrección (log) por nivel de la imagen que la web usa para igualar las teselas del IGN desde z14: 128 es
# 0, y de 0 a 255, del −47 % al +88 %, de sobra para las hojas (del −28 % al +50 %).
ESCALA_CORRECCION = 0.005
# Esa imagen, en WebP con pérdida: las tres zonas, 0,4 MB, con 3 niveles (1,5 %) de error en el p99. En PNG, 3,5 MB, que
# con las teselas no caben en WEB_MAX; y en PNG a media resolución, 1,3 MB, justo.
CALIDAD_CORRECCION = 95
ESPERAS = (2, 4, 8, 16)  # segundos entre reintentos de una tesela
SEGUIDAS = 8  # teselas fallidas seguidas que hacen parar: el servicio no responde o nos bloquea


def tesela(lon, lat, z):
    """La tesela (x, y) de la cuadrícula GoogleMapsCompatible del zoom z que contiene el punto.

    >>> tesela(-3.70, 40.42, 1), tesela(-3.70, 40.42, 2)  # Madrid: cuadrante noroeste
    ((0, 0), (1, 1))
    >>> tesela(-4.95, 40.60, 10), tesela(-4.05, 40.15, 10)  # esquinas de la Sierra Oeste
    ((497, 385), (500, 387))
    """
    n = 2**z
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2
    return int((lon + 180) / 360 * n), int(y * n)


def teselas(cajas, z):
    """Las teselas (z, x, y) del zoom z que cubren las cajas (oeste, sur, este, norte), sin repetir.

    >>> sierra, tres_cantos = (-4.95, 40.15, -4.05, 40.60), (-3.82, 40.54, -3.52, 40.72)
    >>> teselas([sierra, tres_cantos], 0)  # las dos zonas comparten la única tesela del z0
    [(0, 0, 0)]
    >>> len(teselas([sierra], 10))  # columnas 497–500 por filas 385–387
    12
    """
    todas = set()
    for oeste, sur, este, norte in cajas:
        (x0, y0), (x1, y1) = tesela(oeste, norte, z), tesela(este, sur, z)
        todas.update((z, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1))
    return sorted(todas)


def orla(caja, km):
    """La caja (oeste, sur, este, norte) con `km` más por cada lado.

    >>> [round(grados, 3) for grados in orla((-4.95, 40.15, -4.05, 40.60), 13)]  # la Sierra Oeste
    [-5.103, 40.033, -3.897, 40.717]
    """
    oeste, sur, este, norte = caja
    lon, lat = km / (KM_POR_GRADO * math.cos(math.radians((sur + norte) / 2))), km / KM_POR_GRADO
    return oeste - lon, sur - lat, este + lon, norte + lat


def huellas():
    """Las zonas de las escenas descargadas: su nombre (la carpeta) y la caja de sus escenas con la orla."""
    zonas = set()
    for meta in ESCENAS.glob("*/*/metadatos.json"):
        zonas.add((meta.parent.parent.name, orla(json.loads(meta.read_text())["bbox_wgs84"], ORLA_KM)))
    if not zonas:
        raise SystemExit(f"No hay escenas en {ESCENAS}: bájalas antes (docs/preparacion.md §4).")
    return sorted(zonas)


def ruta(z, x, y):
    return CACHE / str(z) / str(x) / f"{y}.jpg"


def bajar(z, x, y):
    """Baja una tesela a la caché. Escribe un temporal y lo renombra: un corte no deja teselas a medias."""
    peticion = Request(WMTS.format(z=z, x=x, y=y), headers={"User-Agent": AGENTE})
    for espera in (*ESPERAS, None):
        try:
            with urlopen(peticion, timeout=60) as respuesta:
                datos = respuesta.read()
            if not datos.startswith(JPEG):
                raise ValueError("la respuesta no es un JPEG")
            break
        except Exception as error:  # red, HTTP, tiempo agotado o respuesta rara: se reintenta igual
            if espera is None:
                raise RuntimeError(f"la tesela {z}/{x}/{y} falla tras {len(ESPERAS) + 1} intentos: {error}") from error
            time.sleep(espera)
    destino = ruta(z, x, y)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_suffix(".tmp")
    temporal.write_bytes(datos)
    temporal.replace(destino)


def descargar(pendientes):
    """Baja las teselas, HILOS a la vez. Una tesela que falla tras los reintentos se apunta y se sigue
    (el IGN da algún 502 suelto, que al rato se arregla); si fallan SEGUIDAS seguidas, lanza RuntimeError
    y no empieza ninguna más, aunque las que ya estaban en curso acaban sus intentos: no se insiste a un
    servicio que no responde o que nos bloquea."""
    inicio, seguidas = time.monotonic(), 0
    hilos = ThreadPoolExecutor(HILOS)
    try:
        futuros = [hilos.submit(bajar, *t) for t in pendientes]
        for hechas, futuro in enumerate(as_completed(futuros), 1):
            try:
                futuro.result()
                seguidas = 0
            except RuntimeError as error:
                seguidas += 1
                print(f"  {error}", flush=True)
                if seguidas == SEGUIDAS:
                    raise RuntimeError(f"{SEGUIDAS} teselas seguidas fallan; la última: {error}") from error
            if hechas % 500 == 0 or hechas == len(futuros):
                ritmo = hechas / (time.monotonic() - inicio)
                print(f"  {hechas}/{len(futuros)} teselas ({ritmo:.1f}/s)", flush=True)
    finally:
        hilos.shutdown(cancel_futures=True)


def alfa(lon, lat, cajas):
    """La opacidad de la ortofoto en (lon, lat), de 0 a 1, con números o con matrices de numpy: 1 dentro de las cajas
    y, en los últimos FUNDIDO_KM de cada una, una curva en S hasta 0 en su borde, con las esquinas redondeadas (la
    distancia hacia dentro de un rectángulo de esquinas redondeadas, como `alfa_suave` en la maqueta). Donde
    se tocan dos cajas, la más opaca."""
    import numpy as np  # solo aquí: las pruebas cargan el módulo sin numpy

    opacidad = 0
    for oeste, sur, este, norte in cajas:
        km_x, km_y = KM_POR_GRADO * math.cos(math.radians((sur + norte) / 2)), KM_POR_GRADO
        # Cuánto se sale el punto, en km, del rectángulo interior: el de la caja sin el fundido
        qx = np.abs(lon - (oeste + este) / 2) * km_x - ((este - oeste) / 2 * km_x - FUNDIDO_KM)
        qy = np.abs(lat - (sur + norte) / 2) * km_y - ((norte - sur) / 2 * km_y - FUNDIDO_KM)
        hasta_el_borde = FUNDIDO_KM - np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) - np.minimum(np.maximum(qx, qy), 0)
        t = np.clip(hasta_el_borde / FUNDIDO_KM, 0, 1)
        opacidad = np.maximum(opacidad, t * t * (3 - 2 * t))
    return opacidad


def igualar_hojas(pnoa, ok, referencia, valida):
    """La corrección de tono (log, por canal) que iguala las hojas del mosaico `pnoa` (alto × ancho × 3, de 0 a 255)
    con `referencia`, la misma malla de una escena de una sola pasada. `ok`: donde hay ortofoto; `valida`: donde la
    referencia vale (sin nubes ni sombras, dentro de la escena). R = log(referencia) − log(pnoa), suavizados un poco;
    donde no vale, el de alrededor (convolución normalizada) y, lejos de lo que vale, menguando hasta 0. Un filtro
    bilateral grande deja de R solo lo que va por bloques: respeta los saltos de las hojas y promedia lo del paisaje.
    Sin cambiar el tono medio: su media, donde la referencia vale, es 0."""
    import cv2  # solo aquí: las pruebas cargan el módulo sin OpenCV ni SciPy
    import numpy as np
    from scipy import ndimage

    suave = lambda imagen: ndimage.gaussian_filter(imagen, (2, 2, 0))  # noqa: E731
    R = np.log(suave(referencia) + 8) - np.log(suave(pnoa) + 8)
    peso = ndimage.gaussian_filter(valida.astype(np.float32), 12)
    relleno = ndimage.gaussian_filter(np.where(valida[..., None], R, 0), (12, 12, 0))
    relleno /= np.maximum(peso, 1e-6)[..., None]
    R = np.nan_to_num(np.where(valida[..., None], R, relleno * np.clip(peso / 0.3, 0, 1)[..., None]))
    alto, ancho = R.shape[:2]
    # El bilateral, a la mitad de resolución: el mismo radio, cuatro veces menos píxeles. Tres pasadas.
    mitad = cv2.resize(R.astype(np.float32), (max(1, ancho // 2), max(1, alto // 2)), interpolation=cv2.INTER_AREA)
    for _ in range(3):
        mitad = cv2.bilateralFilter(mitad, d=0, sigmaColor=SIGMA_TONO, sigmaSpace=SIGMA_ESPACIO / 2)
    C = cv2.resize(mitad, (ancho, alto), interpolation=cv2.INTER_LINEAR).reshape(alto, ancho, 3)
    if (valida & ok).any():
        C -= C[valida & ok].mean(0)
    return C.astype(np.float32)


def _pasada_en(lon, lat, tif):
    """Una escena Sentinel-2 `tif` (bandas.tif de descargar_escenas.py) en los puntos lon × lat: su True Color, con un
    render sencillo (para el tono por bloques basta), y dónde vale (dentro de la escena y sin las clases de
    SCL_SIN_REFERENCIA, con 2 px de margen y MARGEN_NUBES_PX alrededor de las nubes)."""
    import numpy as np
    import rasterio
    from rasterio.warp import transform
    from scipy import ndimage

    LON, LAT = np.meshgrid(lon, lat)
    with rasterio.open(tif) as escena:
        xs, ys = transform("EPSG:4326", escena.crs, LON.ravel().tolist(), LAT.ravel().tolist())
        filas, columnas = rasterio.transform.rowcol(escena.transform, xs, ys)
        filas, columnas = np.array(filas).reshape(LON.shape), np.array(columnas).reshape(LON.shape)
        dentro = (filas >= 0) & (filas < escena.height) & (columnas >= 0) & (columnas < escena.width)
        filas, columnas = np.clip(filas, 0, escena.height - 1), np.clip(columnas, 0, escena.width - 1)
        nombres = [d or "" for d in escena.descriptions]
        bandas = escena.read([nombres.index(b) + 1 for b in ("B04", "B03", "B02")]).astype(np.float32)
        reflectancia = np.moveaxis(bandas[:, filas, columnas], 0, -1) / (1e4 if bandas.max() > 10 else 1.0)
        scl = escena.read(nombres.index("SCL") + 1)[filas, columnas] if "SCL" in nombres else None
    malo = False
    if scl is not None:
        nubes = ndimage.binary_dilation(np.isin(scl, (8, 9, 10)), iterations=MARGEN_NUBES_PX)
        malo = nubes | ndimage.binary_dilation(np.isin(scl, SCL_SIN_REFERENCIA), iterations=2)
    valida = dentro & ~malo & (reflectancia.min(-1) > 0)
    return np.clip(reflectancia * 2.5, 0, 1) ** (1 / 2.2) * 255, valida


def referencia_en(lon, lat, tifs):
    """Las pasadas `tifs` en los puntos lon × lat (`_pasada_en`), juntas: cada punto, de la primera que lo ve. Cada
    pasada se iguala antes a lo que ya hay en lo que comparten (una ganancia por canal, la mediana de los cocientes):
    si no, su diferencia de tono sería una costura nueva justo donde cambia de pasada."""
    import numpy as np

    referencia, valida = None, None
    for tif in tifs:
        rgb, vale = _pasada_en(lon, lat, tif)
        if referencia is None:
            referencia, valida = rgb, vale
            continue
        comun = valida & vale
        if comun.sum() > 100:
            rgb = rgb * np.median(referencia[comun] / np.maximum(rgb[comun], 1), axis=0)
        nuevo = vale & ~valida
        referencia[nuevo], valida = rgb[nuevo], valida | vale
    return referencia, valida


class Correccion:
    """La corrección de tono de una zona, en su mosaico de teselas de z14 reducidas a S × S px (`igualar_hojas`)."""

    def __init__(self, x0, y0, campo):
        self.x0, self.y0, self.campo = x0, y0, campo
        self.S = 256 // DIVISOR_TONO

    def tesela(self, x, y):
        """La corrección en los 256 × 256 px de la tesela (x, y) de z14, bilineal desde el mosaico; None si no es suya."""
        import numpy as np
        from PIL import Image

        i, j = (y - self.y0) * self.S, (x - self.x0) * self.S
        alto, ancho = self.campo.shape[:2]
        if not (0 <= i < alto and 0 <= j < ancho):
            return None
        # Con un píxel de más a cada lado, para que el bilineal case con las teselas vecinas.
        filas = np.clip(np.arange(i - 1, i + self.S + 1), 0, alto - 1)
        columnas = np.clip(np.arange(j - 1, j + self.S + 1), 0, ancho - 1)
        trozo = self.campo[np.ix_(filas, columnas)]
        grande = (self.S + 2) * DIVISOR_TONO
        canales = [
            np.asarray(Image.fromarray(trozo[..., c]).resize((grande, grande), Image.Resampling.BILINEAR))
            for c in range(3)
        ]
        return np.stack(canales, -1)[DIVISOR_TONO:-DIVISOR_TONO, DIVISOR_TONO:-DIVISOR_TONO]


CORRECCIONES = []  # las de las zonas, que pone main antes de hacer la pirámide


def correcciones(zonas):
    """La corrección de tono de cada zona con referencia en REFERENCIAS: su mosaico reducido desde la caché de z14,
    la referencia en su malla y `igualar_hojas`. Sin la referencia bajada, la zona va sin corregir, y lo dice."""
    import numpy as np
    from PIL import Image

    hechas = []
    for zona, caja in zonas:
        tifs = [DATOS / tif for tif in REFERENCIAS.get(zona, ())]
        faltan = [str(tif) for tif in tifs if not tif.exists()]
        if not tifs or faltan:
            print(f"{zona}: sin referencia de tono ({', '.join(faltan) or 'ninguna en REFERENCIAS'}): las hojas del "
                  "mosaico van sin igualar.", flush=True)
            continue
        todas = teselas([caja], ZOOM_IGN)
        xs, ys = [x for _, x, _ in todas], [y for _, _, y in todas]
        x0, y0, S = min(xs), min(ys), 256 // DIVISOR_TONO
        pnoa = np.zeros(((max(ys) - y0 + 1) * S, (max(xs) - x0 + 1) * S, 3), np.float32)
        ok = np.zeros(pnoa.shape[:2], bool)
        for _, x, y in todas:
            if ruta(ZOOM_IGN, x, y).exists():
                reducida = Image.open(ruta(ZOOM_IGN, x, y)).convert("RGB").resize((S, S), Image.Resampling.BOX)
                i, j = (y - y0) * S, (x - x0) * S
                pnoa[i : i + S, j : j + S], ok[i : i + S, j : j + S] = np.asarray(reducida, np.float32), True
        n = 2**ZOOM_IGN
        lon = (x0 + (np.arange(pnoa.shape[1]) + 0.5) / S) / n * 360 - 180
        lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y0 + (np.arange(pnoa.shape[0]) + 0.5) / S) / n))))
        referencia, valida = referencia_en(lon, lat, tifs)
        campo = igualar_hojas(pnoa, ok, referencia, valida & ok)
        p1, p99 = np.percentile(campo[ok].mean(-1), [1, 99])
        print(f"{zona}: tono igualado con {' y '.join(tif.parent.name for tif in tifs)} (referencia en el {100 * (valida & ok).sum() / ok.sum():.0f} %"
              f" de la ortofoto; corrección del {100 * (np.exp(p1) - 1):+.0f} % al {100 * (np.exp(p99) - 1):+.0f} %)",
              flush=True)
        hechas.append(Correccion(x0, y0, campo))
    return hechas


def campo_web(todas):
    """La corrección de tono de las teselas de z14 `todas` para la URL pública, en su malla: S × S px por tesela
    (S = 256 // DIVISOR_TONO), de la primera de CORRECCIONES que llega a cada una, como en `tesela_fundida`. Con ella, la
    web iguala las teselas del IGN desde z14, como las suyas hasta z13. Da la tesela de arriba a la izquierda y
    el campo en 8 bits, 128 + corrección / ESCALA_CORRECCION (128 donde no llega ninguna); None si no llega ninguna."""
    import numpy as np

    xs, ys = [x for _, x, _ in todas], [y for _, _, y in todas]
    x0, y0, S = min(xs), min(ys), 256 // DIVISOR_TONO
    campo = np.zeros(((max(ys) - y0 + 1) * S, (max(xs) - x0 + 1) * S, 3), np.float32)
    llega = False
    for _, x, y in todas:
        for c in CORRECCIONES:
            i, j = (y - c.y0) * S, (x - c.x0) * S
            if 0 <= i < c.campo.shape[0] and 0 <= j < c.campo.shape[1]:
                campo[(y - y0) * S : (y - y0 + 1) * S, (x - x0) * S : (x - x0 + 1) * S] = c.campo[i : i + S, j : j + S]
                llega = True
                break
    if not llega:
        return None
    return x0, y0, np.clip(np.round(128 + campo / ESCALA_CORRECCION), 0, 255).astype(np.uint8)


def webp_campo(codigo):
    """Un campo de `campo_web` como WebP RGB, con CALIDAD_CORRECCION."""
    from PIL import Image

    salida = io.BytesIO()
    Image.fromarray(codigo, "RGB").save(salida, "WEBP", quality=CALIDAD_CORRECCION, method=6)
    return salida.getvalue()


def tesela_fundida(x, y, cajas):
    """La tesela de ZOOM_IGN de la caché con la opacidad de `alfa` en cada píxel, o None si es transparente entera."""
    import numpy as np  # solo aquí: las pruebas cargan el módulo sin numpy ni Pillow
    from PIL import Image

    n, centros = 2**ZOOM_IGN, (np.arange(256) + 0.5) / 256
    lon = (x + centros) / n * 360 - 180
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + centros) / n))))
    opacidad = np.round(alfa(lon[np.newaxis, :], lat[:, np.newaxis], cajas) * 255).astype(np.uint8)
    if not opacidad.any():
        return None
    imagen = Image.open(ruta(ZOOM_IGN, x, y)).convert("RGB")
    correccion = next((c for c in (c.tesela(x, y) for c in CORRECCIONES) if c is not None), None)
    if correccion is not None:  # las hojas del mosaico, igualadas (`igualar_hojas`)
        rgb = np.exp(np.log(np.asarray(imagen, np.float32) + 8) + correccion) - 8
        imagen = Image.fromarray(np.clip(rgb + 0.5, 0, 255).astype(np.uint8))
    if opacidad.min() < 255:
        imagen.putalpha(Image.fromarray(opacidad))
    return imagen


def reducir(hijas):
    """La tesela de un zoom a partir de sus hijas del zoom de encima, {(columna, fila): imagen}, con la columna y la
    fila 0 o 1: las junta en 512 × 512 y las reduce a 256 × 256. La hija que falta queda transparente, no negra.
    Pillow reduce las RGBA premultiplicadas: si no, lo medio transparente se mezclaría con el negro que hay debajo de
    lo transparente y el borde saldría con un halo oscuro."""
    from PIL import Image  # solo aquí: las pruebas cargan el módulo sin Pillow

    lienzo = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    for (columna, fila), hija in hijas.items():
        lienzo.paste(hija, (columna * 256, fila * 256))
    return lienzo.resize((256, 256), Image.Resampling.LANCZOS)


def webp(imagen, calidad, esfuerzo):
    """La tesela en WebP, con su transparencia; sin canal alfa si es opaca entera, que ocupa menos. El esfuerzo (el
    `method` de libwebp, de 0 a 6): más, más lento y un poco más pequeño. La transparencia, con alpha_quality 95: con
    100, sin pérdidas, tarda cuatro veces más, y en una tesela del fundido sale igual."""
    if imagen.mode == "RGBA" and imagen.getextrema()[3][0] == 255:
        imagen = imagen.convert("RGB")
    datos = io.BytesIO()
    imagen.save(datos, "WEBP", quality=calidad, method=esfuerzo, alpha_quality=95)
    return datos.getvalue()


def piramide(cajas, presentes):
    """Las teselas de las cajas, (z, x, y, imagen): las de ZOOM_IGN de la caché, fundidas y, debajo, hasta z0, cada una
    reduciendo sus hijas. Va de madre en madre: las de ZOOM_IGN, las que más ocupan, no están nunca todas en memoria.
    Las transparentes enteras no salen."""

    def madre(xy):
        return xy[0] // 2, xy[1] // 2

    nivel = (((x, y), tesela_fundida(x, y, cajas)) for _, x, y in sorted(presentes, key=lambda t: madre(t[1:])))
    for z in range(ZOOM_IGN, -1, -1):
        madres = []
        for xy_madre, hermanas in groupby(nivel, key=lambda tesela: madre(tesela[0])):
            hijas = {}
            for (x, y), imagen in hermanas:
                if imagen is not None:
                    yield z, x, y, imagen
                    hijas[x % 2, y % 2] = imagen
            if hijas and z > 0:
                madres.append((xy_madre, reducir(hijas)))
        nivel = sorted(madres, key=lambda tesela: madre(tesela[0]))


def codificar(imagenes, calidad=CALIDAD, esfuerzo=4):
    """Las teselas (z, x, y, imagen) en WebP, {(z, x, y): datos}. En hilos: Pillow suelta el GIL al codificar, y con 16
    núcleos va unas diez veces más rápido. Cada imagen se codifica una sola vez: Pillow guarda los parámetros de `save`
    en la propia imagen, y dos `save` a la vez de la misma imagen se pisan la calidad."""
    with ThreadPoolExecutor() as hilos:
        futuros = {(z, x, y): hilos.submit(webp, imagen, calidad, esfuerzo) for z, x, y, imagen in imagenes}
    return {t: futuro.result() for t, futuro in futuros.items()}


def limites(cajas):
    """La caja (oeste, sur, este, norte) que cubre todas."""
    oeste, sur, este, norte = zip(*cajas, strict=True)
    return min(oeste), min(sur), max(este), max(norte)


def empaquetar(construidas, cajas):
    """Escribe el PMTiles con las teselas, ordenadas por su identificador."""
    from pmtiles.tile import Compression, TileType, zxy_to_tileid  # solo aquí: las pruebas no la necesitan
    from pmtiles.writer import Writer

    # El escritor junta las teselas en un temporal: en disco, junto al PMTiles, y no en /tmp, que puede estar en RAM
    tempfile.tempdir = str(PMTILES.parent)
    temporal = PMTILES.with_suffix(".tmp")
    oeste, sur, este, norte = limites(cajas)
    with temporal.open("wb") as f:
        escritor = Writer(f)
        for tile_id, t in sorted((zxy_to_tileid(*t), t) for t in construidas):
            escritor.write_tile(tile_id, construidas[t])
        cabecera = {
            "tile_type": TileType.WEBP,
            "tile_compression": Compression.NONE,
            "min_lon_e7": round(oeste * 1e7),
            "min_lat_e7": round(sur * 1e7),
            "max_lon_e7": round(este * 1e7),
            "max_lat_e7": round(norte * 1e7),
        }
        metadatos = {
            "name": "Ortofoto PNOA",
            "attribution": ATRIBUCION,
            "description": f"WMTS PNOA-MA del IGN (capa OI.OrthoimageCoverage), recortado a las zonas de nuestras "
            f"escenas Sentinel-2 con una orla de {ORLA_KM} km que se disuelve en sus últimos {FUNDIDO_KM} km. "
            f"z{ZOOM_IGN} es la del IGN; los zooms de debajo, z{ZOOM_IGN} reducida, porque ahí el IGN sirve otra "
            "imagen (Sentinel-2) de otros colores. WebP con transparencia.",
        }
        escritor.finalize(cabecera, metadatos)
    temporal.replace(PMTILES)  # de golpe: un corte no deja un PMTiles roto


def publicar(zonas):
    """Rehace WEB, la carpeta de la URL pública: de cada zona (`zonas`, su nombre y su caja), los ZOOMS_WEB con
    CALIDAD_WEB, de su propia pirámide (sin lo que asome de otra zona cuya orla se solape, que cortaría en seco donde
    acaban estas teselas), en WEB/<zona>/; y el índice WEB/zonas.json, con la caja de cada una. Una caja por zona: con
    una sola para todas, la web pediría las teselas de toda la caja que une Huelva con Guadalajara. Solo la cambia
    entera y válida: si no hay zonas o faltan teselas suyas, no la toca y lo dice; si no caben en WEB_MAX, tampoco, y
    para con un error. La cambia de golpe, con dos renombrados: la nueva se escribe fuera de public/, que Vite publica
    entero, y un corte no deja nada a medias en la web."""
    if not zonas:
        print(f"{WEB}: no la toco; no hay escenas de {', '.join(sorted(ZONAS_WEB))}.", flush=True)
        return
    web, campos = {}, {}
    for zona, caja in zonas:
        todas = teselas([caja], ZOOM_IGN)
        faltan = sum(not ruta(*t).exists() for t in todas)
        if faltan:
            print(f"{WEB}: no la toco; faltan {faltan} teselas de z{ZOOM_IGN} de {zona}.", flush=True)
            return
        propias = codificar((t for t in piramide([caja], todas) if t[0] in ZOOMS_WEB), CALIDAD_WEB, esfuerzo=6)
        web.update({(zona, *t): datos for t, datos in propias.items()})
        if (campo := campo_web(todas)) is not None:
            x0, y0, codigo = campo
            campos[zona] = (x0, y0, webp_campo(codigo))
    tamaño = sum(map(len, web.values())) + sum(len(datos) for _, _, datos in campos.values())
    if tamaño > WEB_MAX:
        raise SystemExit(f"{WEB}: no la toco; de z{ZOOMS_WEB[0]} a z{ZOOMS_WEB[-1]} ocuparía {tamaño / 1e6:.1f} MB, "
                         f"más de los {WEB_MAX / 1e6:.0f} MB que caben en el repo.")
    nueva, vieja = WEB.parents[1] / ".fondo-nuevo", WEB.parents[1] / ".fondo-viejo"
    for resto in (nueva, vieja):  # de un corte anterior
        shutil.rmtree(resto, ignore_errors=True)
    for (zona, z, x, y), datos in web.items():
        destino = nueva / zona / str(z) / str(x) / f"{y}.webp"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(datos)
    for zona, (_, _, datos) in campos.items():
        (nueva / zona / "correccion.webp").write_bytes(datos)
    indice = {
        "name": "Ortofoto PNOA",
        "attribution": ATRIBUCION,
        "zonas": [
            {
                "zona": zona,
                "tiles": [f"/fondo/{zona}/{{z}}/{{x}}/{{y}}.webp"],
                "minzoom": ZOOMS_WEB[0],
                "maxzoom": ZOOMS_WEB[-1],
                "bounds": [round(grados, 5) for grados in limites([caja])],
                **(
                    {
                        "correccion": {
                            "imagen": f"/fondo/{zona}/correccion.webp",
                            "z": ZOOM_IGN,
                            "x0": campos[zona][0],
                            "y0": campos[zona][1],
                            "px": 256 // DIVISOR_TONO,
                            "escala": ESCALA_CORRECCION,
                        }
                    }
                    if zona in campos
                    else {}
                ),
            }
            for zona, caja in zonas
        ],
    }
    nueva.mkdir(parents=True, exist_ok=True)
    (nueva / "zonas.json").write_text(json.dumps(indice, ensure_ascii=False, indent=1) + "\n")
    WEB.parent.mkdir(parents=True, exist_ok=True)
    if WEB.exists():
        WEB.rename(vieja)
    nueva.rename(WEB)
    shutil.rmtree(vieja, ignore_errors=True)
    print(f"{WEB}: {len(web)} teselas de z{ZOOMS_WEB[0]} a z{ZOOMS_WEB[-1]} de {', '.join(z for z, _ in zonas)}, "
          f"{tamaño / 1e6:.1f} MB", flush=True)


def comprobar(zonas):
    """Abre el PMTiles y pide la tesela del centro de cada zona a z10 y a ZOOM_IGN. Devuelve 1 si falta algo."""
    from pmtiles.reader import MmapSource, Reader

    if not PMTILES.exists():
        raise SystemExit(f"No hay PMTiles en {PMTILES}: créalo con uv run scripts/descargar_fondo.py")
    with PMTILES.open("rb") as f:
        lector = Reader(MmapSource(f))
        cabecera, metadatos = lector.header(), lector.metadata()
        print(
            f"{PMTILES}: {PMTILES.stat().st_size / 1e6:.0f} MB, {cabecera['addressed_tiles_count']} teselas "
            f"de z{cabecera['min_zoom']} a z{cabecera['max_zoom']}; atribución: {metadatos.get('attribution')}"
        )
        fallos = metadatos.get("attribution") != ATRIBUCION
        for zona, (oeste, sur, este, norte) in zonas:
            for z in (10, ZOOM_IGN):
                x, y = tesela((oeste + este) / 2, (sur + norte) / 2, z)
                datos = lector.get(z, x, y)
                ok = bool(datos) and datos[8:12] == b"WEBP"
                fallos = fallos or not ok
                print(f"  {zona} z{z}/{x}/{y}: {f'WebP de {len(datos)} B' if ok else 'FALTA'}")
    return 1 if fallos else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--comprobar", action="store_true", help="solo comprueba el PMTiles ya hecho")
    p.add_argument("--zonas", nargs="+", metavar="ZONA", help="solo estas zonas de data/external/sentinel2/")
    args = p.parse_args()
    zonas = huellas()
    if args.zonas:
        desconocidas = set(args.zonas) - {zona for zona, _ in zonas}
        if desconocidas:
            raise SystemExit(f"No hay escenas de {', '.join(sorted(desconocidas))} en {ESCENAS}.")
        zonas = [(zona, caja) for zona, caja in zonas if zona in args.zonas]
    if args.comprobar:
        raise SystemExit(comprobar(zonas))

    cajas = [caja for _, caja in zonas]
    todas = teselas(cajas, ZOOM_IGN)
    pendientes = [t for t in todas if not ruta(*t).exists()]
    print(f"{', '.join(sorted({zona for zona, _ in zonas}))}: {len(todas)} teselas a z{ZOOM_IGN}; "
          f"por bajar, {len(pendientes)}", flush=True)
    inicio = time.monotonic()
    try:
        descargar(pendientes)
    except RuntimeError as error:
        print(f"Paro para no forzar al IGN: {error}", flush=True)
    print(f"Descarga: {(time.monotonic() - inicio) / 60:.1f} min", flush=True)

    presentes = [t for t in todas if ruta(*t).exists()]
    if not presentes:
        raise SystemExit("No hay ninguna tesela: el IGN no responde. Vuelve a intentarlo más tarde.")
    inicio = time.monotonic()
    CORRECCIONES[:] = correcciones(zonas)
    construidas = codificar(piramide(cajas, presentes))
    empaquetar(construidas, cajas)
    print(f"{PMTILES}: {len(construidas)} teselas de z0 a z{ZOOM_IGN}, {PMTILES.stat().st_size / 1e6:.0f} MB, "
          f"en {time.monotonic() - inicio:.0f} s", flush=True)
    publicar([(zona, orla(ZONAS_WEB[zona], ORLA_KM) if ZONAS_WEB[zona] else caja)
              for zona, caja in zonas if zona in ZONAS_WEB])
    if len(presentes) < len(todas):
        raise SystemExit(
            f"El PMTiles está incompleto, sin {len(todas) - len(presentes)} de {len(todas)} teselas: vuelve a lanzar "
            "el comando más tarde y pedirá solo las que faltan."
        )


if __name__ == "__main__":
    main()
