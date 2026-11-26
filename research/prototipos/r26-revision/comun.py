"""R26: lo común de la revisión. Una sola carga, una sola verdad y las reglas de R16–R23 enchufadas tal cual
(copias literales en `ajenas/`), para medirlas todas con la misma vara.

Se ejecuta desde backend/: `cd backend && uv run python ../research/prototipos/r26-revision/<script>.py`.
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

warnings.filterwarnings("ignore")
AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
sys.path[:0] = [str(AQUI / "ajenas"), str(AQUI), str(REPO / "backend"), str(REPO / "backend/src")]

from tests.acceptance import r09_ref  # noqa: E402
from tests.acceptance.cases import EMSR900  # noqa: E402
from tests.acceptance.ems import far_from_ems  # noqa: E402
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements  # noqa: E402
from wildfire.core.detectors import burned_area as ba  # noqa: E402
from wildfire.core.detectors.nbr import THRESHOLD  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

EXT = REPO / "data/external"
SALIDA = EXT / "r26-revision"

# fecha → (carpeta de casos, productos de EMS de la misma adquisición o None, grupo)
# El 23 jul tiene verdad de EMS de su misma adquisición (AOI01/AOI02 M0) y ninguna regla de R17–R22 lo usó.
FECHAS = {
    "16jul": (EXT / "r18-casos/sierra-oeste-2026-07-16", None, "control"),
    "23jul": (EXT / "r23-casos/sierra-oeste-2026-07-23", ("AOI01_DEL_M0", "AOI02_DEL_M0"), "nueva"),
    "24jul": (EXT / "r18-casos/sierra-oeste-2026-07-24", ("AOI03_DEL_M0",), "muestra"),
    "26jul": (EXT / "r18-casos/sierra-oeste-2026-07-26", ("AOI02_DEL_M2", "AOI03_DEL_M2"), "muestra"),
    # La pasada que usó EMS el 26 jul es la S2B (metodologia-operativa.md §1.2); los casos de R17, R18, R19 y R22,
    # y los de arriba, salen de la S2A. Los de la S2B, con generar_casos.py en la carpeta de R26.
    "26jul-S2B": (SALIDA / "casos/sierra-oeste-2026-07-26_S2B", ("AOI02_DEL_M2", "AOI03_DEL_M2"), "muestra"),
    "29jul": (EXT / "r18-casos/sierra-oeste-2026-07-29", None, "fuera"),
    "2ago": (EXT / "r18-casos/sierra-oeste-2026-08-02", None, "fuera"),
    "8ago": (EXT / "r18-casos/sierra-oeste-2026-08-08", None, "fuera"),
    "tc": (EXT / "r18-casos/tres-cantos-2025-08-13", None, "fuera"),
}
# formato → (carpeta, escala dada en m/px o None)
FORMATOS = {
    "png-lineal": ("png-lineal", 20.0),
    "cb-por-defecto": ("cb-por-defecto", 20.0),
    "jpg": ("cb-por-defecto-jpg", 20.0),
    "60m": ("cb-por-defecto-60m", 60.0),
    "png-sin-escala": ("png-lineal", None),
    "jpg-sin-escala": ("cb-por-defecto-jpg", None),
    "60m-jpg": ("cb-por-defecto-60m-jpg", 60.0),
    # Renders que la carga no supone bien (la batería de render de R26; casos_ganancia.py y generar_casos.py)
    "gan-2.0": ("png-ganancia-2.0", 20.0),
    "gan-3.0": ("png-ganancia-3.0", 20.0),
    "swir-b8": ("swir-b12-b8-b4", 20.0),
    "tc-cb-opt": ("true-color-cb-optimizado", 20.0),
    "recorte": ("recorte-reescalado", None),
}
NORMALES = ("png-lineal", "cb-por-defecto", "jpg", "60m", "png-sin-escala")
JPEG_EXTRA = ("jpg-sin-escala", "60m-jpg")
RENDERS = ("gan-2.0", "gan-3.0", "swir-b8", "tc-cb-opt", "recorte")
CASOS_R26 = SALIDA / "casos"
EL_BARRACO = (40.4439, -4.6134)  # ardía el 16 jul (R05 §2)


@dataclass
class Caso:
    fecha: str
    formato: str
    folder: Path
    scene: object
    dets: dict
    T: object
    crs: object
    shape: tuple
    px_ha: float  # ha reales por píxel (de la malla del caso, no de la escala dada)


def cargar(fecha, formato):
    base = FECHAS[fecha][0]
    sub, escala = FORMATOS[formato]
    folder = base / sub
    if not folder.exists():
        folder = CASOS_R26 / base.name / sub
    imgs = [next(folder.glob(f"{n}.*")) for n in ("true_color", "swir")]
    scene = load([InputFile(p.name, p.read_bytes()) for p in imgs], escala)
    dets = {}
    for d in REGISTRY:
        dets[d.kind] = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
    T, crs, shape = r09_ref.case_grid(folder)
    return Caso(fecha, formato, folder, scene, dets, T, crs, shape, abs(T.determinant) / 1e4)


# ------------------------------------------------------------------ verdad


@functools.cache
def _ems_geoms():
    out = []
    for p in EMSR900:
        for path in sorted((r09_ref.EMS / p).glob("*_observedEventA_v1.json")):
            out += [
                shapely.geometry.shape(f["geometry"])
                for f in json.loads(path.read_text())["features"]
                if f.get("geometry")
            ]
    return tuple(out)


def ems_cualquiera(c):
    """El quemado de cualquier producto y fecha de EMSR900 (regla del centro), como R05, R17 y R18."""
    fwd = Transformer.from_crs("OGC:CRS84", c.crs, always_xy=True)
    gs = [shapely.transform(g, lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1]))) for g in _ems_geoms()]
    return rasterize(gs, c.shape, transform=c.T, dtype="uint8").astype(bool)


def effis_tc(c, ruta=EXT / "r17-effis/effis_2025_tc.tif"):
    import rasterio
    from rasterio.warp import Resampling, reproject

    out = np.zeros(c.shape, np.uint8)
    with rasterio.open(ruta) as s:
        reproject(rasterio.band(s, 1), out, dst_transform=c.T, dst_crs=c.crs, resampling=Resampling.nearest)
    return out > 0


def disco(c, lat, lon, radio_m):
    to = Transformer.from_crs("EPSG:4326", c.crs, always_xy=True)
    x, y = ~c.T * to.transform(lon, lat)
    yy, xx = np.ogrid[: c.shape[0], : c.shape[1]]
    return np.hypot(xx - x, yy - y) * np.sqrt(c.px_ha * 1e4) <= radio_m


def verdad(c):
    """(real, lejos, t): t es la verdad de la misma adquisición de `r09_ref` (23, 24 y 26 jul) o None.

    - real: EMS de cualquier fecha en la Sierra Oeste (el 16 jul, El Barraco a 1,2 km); EFFIS 2025 en Tres Cantos.
    - lejos: falso positivo seguro (a más de 100 m de todo EMS o de EFFIS).
    """
    productos = FECHAS[c.fecha][1]
    if c.fecha == "tc":
        real = effis_tc(c)
        lejos = ndi.distance_transform_edt(~real) * np.sqrt(c.px_ha * 1e4) > 100
        return real, lejos, None
    lejos = far_from_ems(c.T, c.crs, c.shape)
    if c.fecha == "16jul":
        return disco(c, *EL_BARRACO, 1200), ~disco(c, *EL_BARRACO, 1200), None
    real = ems_cualquiera(c)
    if productos is None:
        return real, lejos, None
    return real, lejos, r09_ref.ems_ground_truth(c.folder, productos, c.scene.valid)


# ------------------------------------------------------------------ la cadena de F1 con los ganchos de R17


def cadena(scene, fire, quitar_pixel=None, quitar_trozo=None, no_cerrar=None):
    """`BurnedArea.detect` paso a paso, con los tres ganchos de R17 (`comun.cadena` de R17, copiada). Sin ganchos
    da lo mismo que la aplicación: lo comprueba `medir.py` en cada caso."""
    domain, (b04, b8a, b12) = ba._fill_overlay(scene)
    total = b8a + b12
    nbr = np.divide(b8a - b12, total, out=np.zeros_like(total), where=total > 0)
    burned = domain & (nbr < THRESHOLD) & (total >= ba.UNDEFINED_SUM)
    bandas = dict(
        B02=scene.bands["B02"],
        B03=scene.bands["B03"],
        B04=b04,
        B8A=b8a,
        B12=b12,
        nbr=nbr,
        domain=domain,
        fire=fire,
        scale_m=scene.filter_scale_m,
        valid=scene.valid,
    )
    if quitar_pixel is not None:
        burned &= ~quitar_pixel(bandas, burned)
    comps = ba._components(burned, fire, b04, b8a)
    keep = ~ba._without_char(comps)
    if quitar_trozo is not None:
        keep &= ~quitar_trozo(comps, bandas)
    if keep.any():
        far = ba._far_from_main_fire(comps, fire, scene.width, scene.filter_scale_m) & keep
        keep &= ~far
    burned = np.zeros_like(burned)
    burned.flat[comps.pixels[keep[comps.label]]] = True
    closed = ba._close(burned, domain, scene.filter_scale_m)
    if no_cerrar is not None:
        closed &= ~(no_cerrar(bandas) & ~burned)
    return closed


def ganchos_r17(**kw):
    import r17_reglas as R

    memo = {}

    def orilla(b):
        if "o" not in memo:
            memo["o"] = R.orilla_de_agua(b["B04"], b["B8A"], b["B12"], b["domain"], b["fire"], b["scale_m"], **kw)
        return memo["o"]

    return dict(
        quitar_pixel=lambda b, q: orilla(b).quitar,
        quitar_trozo=lambda comps, b: R.trozos_de_orilla(
            comps.label, comps.sizes, orilla(b).franja_trozo.ravel()[comps.pixels], comps.on_fire
        ),
        no_cerrar=lambda b: orilla(b).no_cerrar,
    )
