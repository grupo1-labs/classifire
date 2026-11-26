"""Lo común de R17: cargar un caso como el jueves, la cadena de área quemada de F1 con ganchos para probar
reglas, y la verdad (EMS en la Sierra Oeste, EFFIS en Tres Cantos, fuegos conocidos el 16 jul).

Se ejecuta desde backend/: `cd backend && uv run python ../research/prototipos/r17-orillas/<script>.py`.
"""

import functools
import json
import sys
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from scipy import ndimage as ndi
from shapely.geometry import shape as gshape

warnings.filterwarnings("ignore")
AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
sys.path[:0] = [str(AQUI), str(REPO / "backend"), str(REPO / "backend/src")]

from tests.acceptance import r09_ref  # noqa: E402
from tests.acceptance.cases import EMS, EMSR900  # noqa: E402
from tests.acceptance.ems import far_from_ems  # noqa: E402
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements  # noqa: E402
from wildfire.core.detectors import burned_area as ba  # noqa: E402
from wildfire.core.detectors.nbr import THRESHOLD  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

EXT = REPO / "data/external"
CASOS = EXT / "casos"
R17 = EXT / "r17-casos"

# fecha → (carpeta de casos, grupo). El 16 jul es el control, con dos incendios reales conocidos.
ESCENAS = {
    "16jul": (CASOS / "sierra-oeste-2026-07-16", R17 / "2026-07-16_S2A", "muestra"),
    "24jul": (CASOS / "sierra-oeste-2026-07-24", R17 / "2026-07-24_S2C", "muestra"),
    "26jul": (CASOS / "sierra-oeste-2026-07-26", R17 / "2026-07-26_S2A", "muestra"),
    "29jul": (None, R17 / "2026-07-29_S2B", "fuera"),
    "2ago": (None, R17 / "2026-08-02_S2A", "fuera"),
    "8ago": (None, R17 / "2026-08-08_S2B", "fuera"),
    "tc13ago": (CASOS / "tres-cantos-2025-08-13", R17 / "2025-08-13_S2B", "fuera"),
}
ENTRADAS = {"png-lineal": "png-lineal", "cb-por-defecto": "cb-por-defecto", "jpg": "cb-por-defecto-jpg",
            "60m": "cb-por-defecto-60m"}

# Incendios reales del 16 jul (sondeo del 14 oct y R05 §2): centro(s) y radio en m.
CONOCIDOS_16JUL = {
    "El Barraco 2026": ([(40.4439, -4.6134)], 1200),
    "Las Navas 2025": ([(40.5635, -4.3404), (40.54318, -4.33997), (40.57231, -4.34481)], 1500),
    "Navaluenga 2025": ([(40.4313, -4.7264)], 2500),
    "Navalacruz 2021": ([(40.5026, -4.8346)], 2500),
}


def carpeta(fecha, entrada):
    base, propia, _ = ESCENAS[fecha]
    nombre = ENTRADAS[entrada]
    if base is not None and (base / nombre / "caso.json").exists():
        return base / nombre
    return propia / nombre


@dataclass
class Caso:
    fecha: str
    entrada: str
    folder: Path
    scene: object
    fire: np.ndarray
    smoke: np.ndarray
    app_burned: np.ndarray
    T: object
    crs: object
    shape: tuple
    px_ha: float
    scale_m: float


def cargar(fecha, entrada):
    folder = carpeta(fecha, entrada)
    ext = "jpg" if (folder / "swir.jpg").exists() else "png"
    files = [folder / f"true_color.{ext}", folder / f"swir.{ext}"]
    scale = 60.0 if entrada == "60m" else 20.0
    scene = load([InputFile(p.name, p.read_bytes()) for p in files], scale)
    dets = {}
    for d in REGISTRY:
        dets[d.kind] = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
    T, crs, shape = r09_ref.case_grid(folder)
    return Caso(fecha, entrada, folder, scene, dets["active_fire"].mask, dets["smoke"].mask,
                dets["burned_area"].mask, T, crs, shape, abs(T.determinant) / 1e4, scale)


# ------------------------------------------------------------------ la cadena de F1 con ganchos

def cadena(scene, fire, quitar_pixel=None, quitar_trozo=None, no_cerrar=None, main_fire_only=True,
           devolver_etapas=False):
    """`BurnedArea.detect` paso a paso (backend/src/wildfire/core/detectors/burned_area.py), con tres ganchos:

    - `quitar_pixel(bandas, quemado)` → máscara que sale antes de los trozos (como `nbr_indefinido`);
    - `quitar_trozo(componentes, bandas)` → por trozo, los que salen (como `componente_sin_carbon`);
    - `no_cerrar(bandas)` → máscara donde el cierre no puede añadir píxeles.

    `bandas` = dict con B02, B03, B04, B8A, B12 (las del relleno de lo dibujado para B04, B8A y B12), dominio,
    fuego y escala. Sin ganchos da lo mismo que la aplicación (lo comprueba `test_cadena_igual`)."""
    domain, (b04, b8a, b12) = ba._fill_overlay(scene)
    total = b8a + b12
    nbr = np.divide(b8a - b12, total, out=np.zeros_like(total), where=total > 0)
    burned = domain & (nbr < THRESHOLD) & (total >= ba.UNDEFINED_SUM)
    bandas = dict(B02=scene.bands["B02"], B03=scene.bands["B03"], B04=b04, B8A=b8a, B12=b12, nbr=nbr,
                  domain=domain, fire=fire, scale_m=scene.filter_scale_m, valid=scene.valid)
    etapas = {"nbr": burned.copy()}
    if quitar_pixel is not None:
        burned &= ~quitar_pixel(bandas, burned)
    etapas["pixel"] = burned.copy()
    comps = ba._components(burned, fire, b04, b8a)
    keep = ~ba._without_char(comps)
    if quitar_trozo is not None:
        keep &= ~quitar_trozo(comps, bandas)
    if main_fire_only and keep.any():
        far = ba._far_from_main_fire(comps, fire, scene.width, scene.filter_scale_m) & keep
        keep &= ~far
    burned = np.zeros_like(burned)
    burned.flat[comps.pixels[keep[comps.label]]] = True
    etapas["filtros"] = burned.copy()
    closed = ba._close(burned, domain, scene.filter_scale_m)
    if no_cerrar is not None:
        closed &= ~(no_cerrar(bandas) & ~burned)
    etapas["cierre"] = closed
    return (closed, etapas, bandas) if devolver_etapas else closed


# ------------------------------------------------------------------ la verdad

@functools.cache
def _ems_quemado_geoms():
    return tuple(gshape(f["geometry"]) for p in EMSR900 for path in sorted((EMS / p).glob("*_observedEventA_v1.json"))
                 for f in json.loads(path.read_text(encoding="utf-8"))["features"] if f.get("geometry"))


def _proyectar(geoms, crs, src="OGC:CRS84"):
    to = Transformer.from_crs(src, crs, always_xy=True)
    return [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for g in geoms]


def quemado_ems(c):
    """Quemado de cualquier producto de EMSR900 (regla del centro), como `comun.quemado_ems` de R05."""
    return rasterize(_proyectar(_ems_quemado_geoms(), c.crs), c.shape, transform=c.T, dtype="uint8").astype(bool)


def verdad(c):
    """(real, fp): lo que es quemado real y lo que es falso positivo seguro, en la malla del caso.

    - Sierra Oeste: real = quemado de EMS (cualquier fecha); fp = a más de 100 m de EMS (`far_from_ems`).
      El 16 jul, antes del gran incendio, real = los trozos de los incendios conocidos (El Barraco y las
      cicatrices), y fp = todo lo demás.
    - Tres Cantos: real = EFFIS 2025 si está en caché; fp = a más de 100 m de él."""
    if c.fecha.startswith("tc"):
        q = effis_tc(c)
        return q, ndi.distance_transform_edt(~q) * c.scale_m > 100
    lejos = far_from_ems(c.T, c.crs, c.shape)
    if c.fecha == "16jul":
        return conocidos(c), ~conocidos(c)  # antes del gran incendio: todo lo demás sobra
    return quemado_ems(c), lejos


def conocidos(c):
    to = Transformer.from_crs("EPSG:4326", c.crs, always_xy=True)
    inv = ~c.T
    yy, xx = np.mgrid[0:c.shape[0], 0:c.shape[1]]
    m = np.zeros(c.shape, bool)
    for pts, rad in CONOCIDOS_16JUL.values():
        for lat, lon in pts:
            x, y = inv * to.transform(lon, lat)
            m |= np.hypot(xx - x, yy - y) * c.scale_m <= rad
    return m


EFFIS_CACHE = EXT / "r17-effis"
CACHE = EXT / "r17-cache"


def verdad_cache(c):
    """(real, fp, agua de WorldCover) del caso, guardados en data/external/r17-cache: EMS son 340 MB de JSON."""
    f = CACHE / f"{c.fecha}-{c.shape[0]}x{c.shape[1]}.npz"  # la misma malla, la misma verdad
    if not f.exists():  # las primeras se guardaron por entrada: vale cualquiera con la misma malla
        for viejo in sorted(CACHE.glob(f"{c.fecha}-*.npz")):
            with np.load(viejo) as z:
                if z["real"].shape == c.shape:
                    f = viejo
                    break
    if f.exists():
        z = np.load(f)
        return z["real"], z["fp"], z["wc"]
    real, fp = verdad(c)
    wc = worldcover_agua(c)
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(f, real=real, fp=fp, wc=wc)
    return real, fp, wc


def effis_tc(c):
    import rasterio
    from rasterio.warp import Resampling, reproject
    f = EFFIS_CACHE / "effis_2025_tc.tif"
    out = np.zeros(c.shape, np.uint8)
    with rasterio.open(f) as s:
        reproject(rasterio.band(s, 1), out, dst_transform=c.T, dst_crs=c.crs, resampling=Resampling.nearest)
    return out > 0


# ------------------------------------------------------------------ agua de referencia (solo para medir)

def worldcover_agua(c):
    import rasterio
    from rasterio.warp import Resampling, reproject
    zona = "tres-cantos-2025" if c.fecha.startswith("tc") else "sierra-oeste-2026"
    out = np.zeros(c.shape, np.uint8)
    with rasterio.open(EXT / "auxiliares" / zona / "worldcover.tif") as s:
        reproject(rasterio.band(s, 1), out, dst_transform=c.T, dst_crs=c.crs, resampling=Resampling.mode)
    return out == 80
