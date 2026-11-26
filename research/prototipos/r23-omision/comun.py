"""Base común de R23 (lo que falta frente a EMS): casos, análisis de F1, verdad y capas de diagnóstico.

Se ejecuta con el entorno del backend, desde la raíz del repo:
    uv run --project backend python research/prototipos/r23-omision/<script>.py

- El análisis es el de F1 de hoy, como el jueves: `load` de los dos archivos y los detectores del registro
  (fuego activo → área quemada → humo), con la escala dada.
- La verdad de la misma adquisición (24 y 26 jul) es la de R09 (`r09_ref.ems_ground_truth`).
- El 23 jul tiene verdad de la misma adquisición (AOI01 y AOI02 M0) y nadie la usó para ajustar umbrales: es
  fuera de muestra con IoU.
- Fuera de muestra (29 jul, 2 y 8 ago) no hay verdad de la misma adquisición: como R05, la referencia es la unión
  de todo `observedEventA` de EMSR900 (regla del centro) y lo «fuera de EMS» son los píxeles a más de 100 m de
  toda área quemada o zona no analizada (`ems.far_from_ems`).
- Tres Cantos 13 ago 2025: referencia EFFIS 2025 (la cicatriz del incendio del 11 ago) y fuera a > 100 m de ella.
- El control del 16 jul: todo lo que se añade fuera de EMS es error (salvo El Barraco, que ardía ese día).

Las capas de diagnóstico (previa, relieve, WorldCover) solo sirven para repartir la omisión por causa: ninguna
regla las usa.
"""

import json
import math
import os
import sys
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.warp import Resampling, reproject
from scipy import ndimage as ndi

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "backend"))

from tests.acceptance import r09_ref
from tests.acceptance.cases import EMS, EMSR900
from tests.acceptance.ems import far_from_ems
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements
from wildfire.core.detectors.burned_area import _fill_overlay
from wildfire.inputs import InputFile, load

EXT = REPO / "data/external"
S2 = EXT / "sentinel2"
CASOS = EXT / "r23-casos"  # los genera scripts/generar_casos.py (ver README.md de esta carpeta)
EFFIS_CACHE = EXT / "r23-effis"
AUX = EXT / "auxiliares"


@dataclass(frozen=True)
class Fecha:
    escena: str  # relativa a data/external/sentinel2
    caso: str  # carpeta en CASOS
    tipo: str  # "muestra", "fuera_exacta", "fuera", "control" o "effis"
    productos: tuple[str, ...] = ()
    previa: str | None = None
    desfase: tuple[float, float] = (0.0, 0.0)  # (dx, dy) en px de la fecha a la previa (R07)


FECHAS = {
    "16jul": Fecha("sierra-oeste-2026/2026-07-16_S2A", "sierra-oeste-2026-07-16", "control"),
    "24jul": Fecha("sierra-oeste-2026/2026-07-24_S2C", "sierra-oeste-2026-07-24", "muestra", ("AOI03_DEL_M0",),
                   "sierra-oeste-2026/2026-07-16_S2A", (0.12, -0.69)),
    "26jul": Fecha("sierra-oeste-2026/2026-07-26_S2B", "sierra-oeste-2026-07-26", "muestra",
                   ("AOI02_DEL_M2", "AOI03_DEL_M2"), "sierra-oeste-2026/2026-07-16_S2A"),
    # Verdad de la misma adquisición que nadie usó para ajustar (metodologia-operativa.md §1.2: «sin probar»)
    "23jul": Fecha("sierra-oeste-2026/2026-07-23_S2A", "sierra-oeste-2026-07-23", "fuera_exacta",
                   ("AOI01_DEL_M0", "AOI02_DEL_M0"), "sierra-oeste-2026/2026-07-16_S2A"),
    "29jul": Fecha("sierra-oeste-2026/2026-07-29_S2B", "sierra-oeste-2026-07-29", "fuera",
                   previa="sierra-oeste-2026/2026-07-16_S2A"),
    "02ago": Fecha("sierra-oeste-2026/2026-08-02_S2A", "sierra-oeste-2026-08-02", "fuera",
                   previa="sierra-oeste-2026/2026-07-16_S2A"),
    "08ago": Fecha("sierra-oeste-2026/2026-08-08_S2B", "sierra-oeste-2026-08-08", "fuera",
                   previa="sierra-oeste-2026/2026-07-16_S2A"),
    "trescantos": Fecha("tres-cantos-2025/2025-08-13_S2B", "tres-cantos-2025-08-13", "effis",
                        previa="tres-cantos-2025/2025-08-10_S2A"),
}
EN_MUESTRA = ("24jul", "26jul")
FUERA = ("23jul", "29jul", "02ago", "08ago", "trescantos")
# Formato → (carpeta del caso, extensión, escala dada en m/px)
FORMATOS = {
    "png-lineal": ("png-lineal", "png", 20.0),
    "cb-por-defecto": ("cb-por-defecto", "png", 20.0),
    "jpg": ("cb-por-defecto-jpg", "jpg", 20.0),
    "60m": ("cb-por-defecto-60m", "png", 60.0),
}


# Fuera de la batería: el camino más probable del jueves, sin escala (24,2 m/px reales; F1 supone su escala)
FORMATOS_EXTRA = {"recorte-sin-escala": ("recorte-reescalado", "png", None)}


def _formato(formato):
    return FORMATOS.get(formato) or FORMATOS_EXTRA[formato]


def carpeta(fecha, formato):
    return CASOS / FECHAS[fecha].caso / _formato(formato)[0]


def detectar(scene):
    dets = {}
    for d in REGISTRY:
        r = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
        dets[d.kind] = r
    return dets


def nd(a, b):
    s = a + b
    return np.divide(a - b, s, out=np.zeros_like(s), where=s > 0)


@dataclass
class Caso:
    """Un caso analizado: la escena, lo que detecta F1 y lo que necesitan las reglas (solo de las dos imágenes)."""

    fecha: str
    formato: str
    scene: object
    dets: dict
    dominio: np.ndarray  # píxeles válidos del área quemada (tras rellenar lo dibujado)
    b: dict  # B02, B03, B04, B8A, B12 en reflectancia (de la inversa del render)
    nbr: np.ndarray
    suma: np.ndarray  # B8A + B12
    quemado: np.ndarray  # la máscara final de F1 (con el cierre)
    sin_cierre: np.ndarray  # la misma antes del cierre de 40 m
    nivel: np.ndarray
    fuego: np.ndarray
    humo: np.ndarray
    escala_m: float  # la de los filtros de F1: la dada o, sin ella, la supuesta (20 m/px)
    malla: tuple  # (T, crs, shape)

    @property
    def ha(self):
        T = self.malla[0]
        return abs(T.a * T.e - T.b * T.d) / 1e4


@cache
def caso(fecha, formato):
    d = carpeta(fecha, formato)
    _, ext, escala = _formato(formato)
    files = [d / f"true_color.{ext}", d / f"swir.{ext}"]
    scene = load([InputFile(p.name, p.read_bytes()) for p in files], escala)
    dets = detectar(scene)
    dominio, (b04, b8a, b12) = _fill_overlay(scene)
    suma = b8a + b12
    ba = dets["burned_area"]
    smoke = dets.get("smoke")
    humo = smoke.mask if hasattr(smoke, "mask") else np.zeros_like(ba.mask)
    fire = dets.get("active_fire")
    fuego = fire.mask if hasattr(fire, "mask") else np.zeros_like(ba.mask)
    b = {k: scene.bands[k] for k in ("B02", "B03", "B04", "B8A", "B12") if k in scene.bands}
    b.update(B04=b04, B8A=b8a, B12=b12)
    # La escala de los filtros de F1: la dada o, sin ella, la supuesta
    return Caso(fecha, formato, scene, dets, dominio, b, nd(b8a, b12), suma, ba.mask, ba.mask & ~ba.reason_masks["gap_filled"],
                ba.level, fuego, humo, scene.filter_scale_m, r09_ref.case_grid(d))


# ---------------------------------------------------------------- verdad

def _lado_m(malla):
    T = malla[0]
    return math.sqrt(abs(T.a * T.e - T.b * T.d))


@dataclass
class Verdad:
    ref: np.ndarray  # quemado de referencia
    dominio: np.ndarray  # donde se evalúa IoU (muestra) o donde la referencia vale (fuera: unión de AOI)
    fuera: np.ndarray  # lejos de toda referencia: lo que se marque ahí es falso positivo
    exacta: bool  # True: misma adquisición (24/26 jul)


def _geoms(capa, productos=EMSR900):
    gs = [shapely.geometry.shape(f["geometry"]) for p in productos for path in sorted((EMS / p).glob(f"*_{capa}_v1.json"))
          for f in json.loads(path.read_text(encoding="utf-8"))["features"] if f.get("geometry")]
    return np.array(gs, dtype=object)


@cache
def _geoms_cache(capa):
    return _geoms(capa)


def _raster(gs, malla, all_touched=False):
    T, crs, shape = malla
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    gs = shapely.transform(gs, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1])))
    return rasterize(list(gs), shape, transform=T, all_touched=all_touched, dtype="uint8").astype(bool)


@cache
def verdad(fecha, formato):
    c, f = caso(fecha, formato), FECHAS[fecha]
    T, crs, shape = c.malla
    valid = c.dominio
    if f.tipo in ("muestra", "fuera_exacta"):
        t = r09_ref.ems_ground_truth(carpeta(fecha, formato), list(f.productos), valid)
        return Verdad(t["burned"], t["domain"], far_from_ems(T, str(crs), shape) & valid, True)
    if f.tipo == "effis":
        q = effis_2025(c.malla) & valid
        lejos = ndi.distance_transform_edt(~q) * _lado_m(c.malla) > 100
        return Verdad(q, valid, lejos & valid, False)
    ref = _raster_ems("observedEventA", *_clave(c.malla)) & valid
    aoi = _raster_ems("areaOfInterestA", *_clave(c.malla)) & valid
    return Verdad(ref, aoi, far_from_ems(T, str(crs), shape) & valid, False)


def _clave(malla):
    T, crs, shape = malla
    return tuple(T)[:6], str(crs), tuple(shape)


@cache
def _raster_ems(capa, T, crs, shape):
    """Una capa de todo EMSR900 en una malla, una vez por malla (las de 20 m de una zona son la misma)."""
    return _raster(_geoms_cache(capa), (Affine(*T), crs, shape))


EFFIS_URL = "https://data.effis.emergency.copernicus.eu/effis/applications/data-and-services/severity_2025.tiff"


def effis_2025(malla):
    """Lo quemado en 2025 según EFFIS (severidad > 0) en la malla. Se baja una vez la ventana de Tres Cantos."""
    f = EFFIS_CACHE / "tres-cantos-effis_2025.tif"
    if not f.exists():
        from rasterio.warp import transform_bounds
        from rasterio.windows import from_bounds
        with rasterio.open(S2 / FECHAS["trescantos"].escena / "bandas.tif") as s:
            caja = np.add(transform_bounds(s.crs, "EPSG:4326", *s.bounds), (-0.02, -0.02, 0.02, 0.02))
        with rasterio.Env(GDAL_HTTP_MULTIRANGE="YES", GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES"), \
                rasterio.open("/vsicurl/" + EFFIS_URL) as s:
            w = from_bounds(*caja, s.transform).round_offsets().round_lengths()
            a, Tw, crs_w = s.read(1, window=w), s.window_transform(w), s.crs
        f.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(f, "w", driver="GTiff", crs=crs_w, transform=Tw, width=a.shape[1], height=a.shape[0],
                           count=1, dtype=a.dtype, nodata=0, compress="deflate") as d:
            d.write(a, 1)
    T, crs, shape = malla
    out = np.zeros(shape, np.uint8)
    with rasterio.open(f) as s:
        reproject(s.read(1), out, src_transform=s.transform, src_crs=s.crs, dst_transform=T, dst_crs=crs,
                  resampling=Resampling.mode)
    return out > 0


# ---------------------------------------------------------------- capas de diagnóstico (nunca en una regla)

def a_malla(arr, src_T, src_crs, malla, resampling=Resampling.average):
    T, crs, shape = malla
    if src_T == T and tuple(arr.shape) == tuple(shape):
        return arr
    out = np.zeros(shape, np.float32)
    reproject(arr.astype(np.float32), out, src_transform=src_T, src_crs=src_crs, dst_transform=T, dst_crs=crs,
              resampling=resampling)
    return out


@cache
def _bandas(escena):
    with rasterio.open(S2 / escena / "bandas.tif") as s:
        d = {n: s.read(i).astype(np.float32) / 1e4 for i, n in enumerate(s.descriptions, 1) if n != "SCL"}
        return d, s.transform, s.crs


def dnbr(fecha, formato):
    """NBR previo − NBR actual con las bandas en bruto de las dos fechas (diagnóstico). Previa alineada con R07."""
    f, c = FECHAS[fecha], caso(fecha, formato)
    act, T, crs = _bandas(f.escena)
    pre, _, _ = _bandas(f.previa)
    dx, dy = f.desfase
    mover = (lambda a: ndi.shift(a, (-dy, -dx), order=1, mode="nearest")) if dx or dy else (lambda a: a)
    n0 = nd(mover(pre["B8A"]), mover(pre["B12"]))
    n1 = nd(act["B8A"], act["B12"])
    return a_malla(n0 - n1, T, crs, c.malla), a_malla(n1, T, crs, c.malla)


def cos_i(fecha, formato):
    f, c = FECHAS[fecha], caso(fecha, formato)
    zona, nombre = f.escena.split("/")
    with rasterio.open(AUX / zona / "mdt.tif") as s:
        z, T, crs = s.read(1).astype(np.float64), s.transform, s.crs
    sol = json.loads((AUX / zona / "sol.json").read_text())[nombre]
    gy, gx = np.gradient(z, 20.0)
    tz, az = math.radians(90 - sol["elevacion"]), math.radians(sol["azimut"])
    ci = (math.cos(tz) - math.sin(tz) * (gx * math.sin(az) - gy * math.cos(az))) / np.sqrt(1 + gx**2 + gy**2)
    return a_malla(ci, T, crs, c.malla)


def worldcover(fecha, formato):
    f, c = FECHAS[fecha], caso(fecha, formato)
    with rasterio.open(AUX / f.escena.split("/")[0] / "worldcover.tif") as s:
        return a_malla(s.read(1), s.transform, s.crs, c.malla, Resampling.mode).astype(np.uint8)


# ---------------------------------------------------------------- métricas

def metricas(pred, c, v):
    """Muestra: IoU, CE, OE en el dominio de EMS. Siempre: ha de referencia marcadas, ha fuera de EMS marcadas."""
    ha = c.ha
    r = {"ref_ha": float((pred & v.ref).sum() * ha), "fuera_ha": float((pred & v.fuera).sum() * ha),
         "total_ha": float(pred.sum() * ha)}
    if v.exacta:
        m = v.dominio
        p, t = pred[m], v.ref[m]
        tp, fp, fn = np.count_nonzero(p & t), np.count_nonzero(p & ~t), np.count_nonzero(~p & t)
        r.update(iou=tp / (tp + fp + fn), ce=fp / (tp + fp), oe=fn / (tp + fn), tp_ha=tp * ha, fp_ha=fp * ha,
                 fn_ha=fn * ha)
    return r


def comparar(base, nueva, c, v):
    """Lo que añade (o quita) una regla frente a la máscara de F1."""
    ha = c.ha
    mas, menos = nueva & ~base, base & ~nueva
    a, b = metricas(base, c, v), metricas(nueva, c, v)
    r = {"anade_ha": float(mas.sum() * ha), "quita_ha": float(menos.sum() * ha),
         "anade_ref_ha": float((mas & v.ref).sum() * ha), "anade_fuera_ha": float((mas & v.fuera).sum() * ha),
         "quita_ref_ha": float((menos & v.ref).sum() * ha), "quita_fuera_ha": float((menos & v.fuera).sum() * ha),
         "ref_base_ha": a["ref_ha"], "fuera_base_ha": a["fuera_ha"]}
    if v.exacta:
        r.update(iou_base=a["iou"], iou=b["iou"], d_iou=b["iou"] - a["iou"], ce=b["ce"], oe=b["oe"],
                 ce_base=a["ce"], oe_base=a["oe"],
                 anade_fp_dominio_ha=float((mas & v.dominio & ~v.ref).sum() * ha))
    return r


def pide_memoria():
    """Para no pasar de ~4 GB: se vacían las cachés entre fecha y fecha."""
    caso.cache_clear()
    verdad.cache_clear()
    _bandas.cache_clear()


if __name__ == "__main__":
    os.environ.setdefault("PYTHONWARNINGS", "ignore")
    c = caso("24jul", "png-lineal")
    v = verdad("24jul", "png-lineal")
    print({k: round(x, 4) for k, x in metricas(c.quemado, c, v).items()})
