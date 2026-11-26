"""R18: corre la cadena de F1 en cada caso y guarda, por trozo de área quemada, su tabla y su verdad.

Uso, desde backend/ (usa el entorno de la aplicación y sus ayudas de aceptación):
    uv run python ../research/prototipos/r18-trozos-sueltos/medir.py [--solo <subcadena>]

Escribe un .npz por caso y escala en data/external/r18-resultados/. `evaluar.py` los lee y prueba las reglas
sin volver a correr nada. La verdad, por píxel y en este orden:

- `real`: en muestra, el quemado de EMS de la misma adquisición (R09, en su dominio); fuera de muestra, el de
  cualquier producto y fecha de EMSR900 (`comun.quemado_ems` de R05); en Tres Cantos, una verdad
  aproximada: dNBR del 10 al 13 ago 2025 ≥ 0,27 en las bandas (Key y Benson, quemado moderado).
- `ems_cualquiera`: el quemado de cualquier fecha de EMSR900, aparte, también en muestra.
- `borde`: en muestra, dentro del dominio y a ≤ 40 m del quemado de EMS (resolución, no error físico).
- `ajeno`: a menos del radio de un incendio ajeno conocido (El Barraco 2026, Las Navas y Navaluenga 2025,
  Navalacruz 2021; el sondeo del 14 oct). Quemado real, pero no de este encargo.
- `error`: en muestra, dentro del dominio a > 40 m del quemado; y, en todas, fuera del dominio a > 100 m de
  todo EMSR900 (`ems.far_from_ems`) y lejos del quemado aproximado de Tres Cantos. El 16 jul (control, antes
  del incendio) todo lo que no es ajeno es error, también lo que arderá después.
- `gris`: el resto (cerca de EMS sin ser de la misma fecha, zonas no analizadas…).
"""

import argparse
import functools
import hashlib
import json
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
sys.path[:0] = [str(AQUI), str(REPO / "backend")]

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
import shapely  # noqa: E402
import shapely.geometry  # noqa: E402
from pyproj import Transformer  # noqa: E402
from rasterio.features import rasterize  # noqa: E402
from regla import trozos  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402

from tests.acceptance import r09_ref  # noqa: E402
from tests.acceptance.cases import EMSR900  # noqa: E402
from tests.acceptance.ems import far_from_ems  # noqa: E402
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

CASOS = REPO / "data/external/r18-casos"
SALIDA = REPO / "data/external/r18-resultados"
S2 = REPO / "data/external/sentinel2"

# fecha: (carpeta de casos, productos de EMS de la misma adquisición o None, muestra)
FECHAS = {
    "16jul": ("sierra-oeste-2026-07-16", None, "muestra"),  # control
    "24jul": ("sierra-oeste-2026-07-24", ("AOI03_DEL_M0",), "muestra"),
    "26jul": ("sierra-oeste-2026-07-26", ("AOI02_DEL_M2", "AOI03_DEL_M2"), "muestra"),
    "29jul": ("sierra-oeste-2026-07-29", None, "fuera"),
    "2ago": ("sierra-oeste-2026-08-02", None, "fuera"),
    "8ago": ("sierra-oeste-2026-08-08", None, "fuera"),
    "trescantos": ("tres-cantos-2025-08-13", None, "fuera"),
}
FORMATOS = {"png-lineal": 20.0, "cb-por-defecto": 20.0, "cb-por-defecto-jpg": 20.0, "jpg": 20.0,
            "cb-por-defecto-60m": 60.0}
CLASES = ("real", "ems_cualquiera", "borde", "ajeno", "error", "gris")

AJENOS = {  # sondeo.py del 14 oct (R05 §2): (lat, lon) y radio en m
    "El Barraco 2026": ([(40.4439, -4.6134)], 1200),
    "Las Navas 2025": ([(40.5635, -4.3404), (40.54318, -4.33997), (40.57231, -4.34481)], 1500),
    "Navaluenga 2025": ([(40.4313, -4.7264)], 2500),
    "Navalacruz 2021": ([(40.5026, -4.8346)], 2500),
}
DNBR_TRES_CANTOS = 0.27


def detectar(carpeta: Path, escala):
    # el orden importa: primero el True Color y luego la SWIR, como en la subida
    imgs = [next(carpeta.glob(f"{n}.*")) for n in ("true_color", "swir")]
    scene = load([InputFile(p.name, p.read_bytes()) for p in imgs], escala)
    dets = {}
    for d in REGISTRY:
        r = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
        dets[d.kind] = r
    return scene, dets


@functools.cache
def _quemado_ems_geoms():
    # como `ems._areas`: AOI05_GRA_M1 trae áreas quemadas sin geometría
    return [shapely.geometry.shape(f["geometry"]) for p in EMSR900
            for path in sorted((r09_ref.EMS / p).glob("*_observedEventA_v1.json"))
            for f in json.loads(path.read_text(encoding="utf-8"))["features"] if f.get("geometry")]


def quemado_ems(T, crs, shape):
    """El quemado de cualquier producto y fecha de EMSR900, regla del centro (R05, `comun.quemado_ems`)."""
    fwd = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    gs = shapely.transform(np.array(_quemado_ems_geoms(), dtype=object),
                           lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1])))
    return rasterize(list(gs), shape, transform=T, dtype="uint8").astype(bool)


def ajenos(T, crs, shape):
    to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    inv = ~T
    px_m = abs(T.a)
    out = np.zeros(shape, bool)
    for pts, radio in AJENOS.values():
        for lat, lon in pts:
            x, y = inv * to.transform(lon, lat)
            out |= np.hypot(xx + 0.5 - x, yy + 0.5 - y) <= radio / px_m
    return out


def _nbr(path):
    with rasterio.open(path) as s:
        d = {n: s.read(i).astype("float32") / 1e4 for i, n in enumerate(s.descriptions, 1)}
    b8a, b12 = d["B8A"], d["B12"]
    return np.where(b8a + b12 > 0, (b8a - b12) / np.maximum(b8a + b12, 1e-6), np.nan)


@functools.cache
def _dnbr_tres_cantos():
    pre = _nbr(S2 / "tres-cantos-2025/2025-08-10_S2B/bandas.tif")
    post = _nbr(S2 / "tres-cantos-2025/2025-08-13_S2B/bandas.tif")
    return np.nan_to_num(pre - post) >= DNBR_TRES_CANTOS


def _en_cache(nombre, T, crs, shape, calcular):
    """Rasterizar todo EMSR900 tarda ~2 min por malla, y todas las fechas de una zona comparten malla."""
    clave = hashlib.sha1(repr((tuple(T)[:6], str(crs), shape)).encode()).hexdigest()[:12]
    ruta = SALIDA / "cache" / f"{nombre}-{clave}.npy"
    if ruta.exists():
        return np.load(ruta)
    m = calcular(T, crs, shape)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    np.save(ruta, m)
    return m


def verdad(fecha, carpeta, valid):
    _, productos, _ = FECHAS[fecha]
    T, crs, shape = r09_ref.case_grid(carpeta)
    lejos = _en_cache("lejos", T, crs, shape, far_from_ems)
    cualquiera = _en_cache("quemado", T, crs, shape, quemado_ems)
    clases = {c: np.zeros(shape, bool) for c in CLASES}
    clases["ems_cualquiera"] = cualquiera
    aj = ajenos(T, crs, shape)
    if fecha == "trescantos":
        real = _dnbr_tres_cantos()
        if real.shape != shape:  # 60 m: el caso trae su recorte y su malla; vecino del centro de cada bloque
            caso = json.loads((carpeta / "caso.json").read_text())
            ox, oy = caso["recorte_px_origen"]
            real = ndi.uniform_filter(real.astype(float), 3)[oy + 1::3, ox + 1::3][: shape[0], : shape[1]] >= 0.5
        clases["real"] = real
        clases["error"] = ndi.distance_transform_edt(~real) * abs(T.a) > 100
        return clases, None
    if productos:
        t = r09_ref.ems_ground_truth(carpeta, productos, valid)
        dom, ref = t["domain"], t["burned"]
        cerca = ndi.distance_transform_edt(~ref) * t["px_m"] <= 40
        clases["real"] = ref
        clases["borde"] = dom & ~ref & cerca
        clases["error"] = (dom & ~ref & ~cerca) | (~dom & lejos & ~aj)
        clases["ajeno"] = ~dom & aj & ~ref
        return clases, float(t["a_ref_ha"])
    if fecha == "16jul":
        clases["ajeno"] = aj
        clases["error"] = ~aj
        return clases, None
    clases["real"] = cualquiera
    clases["ajeno"] = aj & ~cualquiera
    clases["error"] = lejos & ~aj
    return clases, None


def medir(fecha, formato, escala):
    carpeta = CASOS / FECHAS[fecha][0] / formato
    t0 = time.perf_counter()
    scene, dets = detectar(carpeta, escala)
    seg = time.perf_counter() - t0
    b, f = dets["burned_area"], dets["active_fire"]
    fuego = getattr(f, "mask", np.zeros_like(b.mask))
    tz = trozos(b.mask, b.level, fuego)
    clases, a_ref = verdad(fecha, carpeta, scene.valid)
    por_clase = {c: np.bincount(tz.etiquetas[m & b.mask], minlength=tz.n + 1)[1:] for c, m in clases.items()}
    # el quemado real que la cadena no ve: para medir la pérdida como fracción de lo que había
    real_total = int(clases["real"].sum())
    nombre = f"{fecha}_{formato}_{'sin-escala' if escala is None else f'{escala:g}m'}"
    SALIDA.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        SALIDA / f"{nombre}.npz",
        px=tz.px, probables=tz.probables, toca_fuego=tz.toca_fuego, dist_fuego_px=tz.dist_fuego_px,
        dist_mayor_px=tz.dist_mayor_px, dist_probable_px=tz.dist_probable_px,
        **{f"c_{c}": v for c, v in por_clase.items()},
        escala_filtros_m=scene.filter_scale_m, px_m=abs(r09_ref.case_grid(carpeta)[0].a),
        real_total_px=real_total, fuego_px=int(fuego.sum()), a_ref_ha=np.nan if a_ref is None else a_ref,
        segundos_deteccion=seg,
    )
    print(f"{nombre}: {tz.n} trozos, {b.mask.sum()} px, fuego {fuego.sum()} px, {seg:.1f} s", flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--solo", default="")
    p.add_argument("--fechas", nargs="*", default=list(FECHAS))
    p.add_argument("--rehacer", action="store_true", help="vuelve a medir aunque ya esté el .npz")
    a = p.parse_args()
    for fecha in a.fechas:
        for formato, res in FORMATOS.items():
            for escala in (res, None):
                nombre = f"{fecha}_{formato}_{'sin-escala' if escala is None else f'{escala:g}m'}"
                if a.solo in nombre and (a.rehacer or not (SALIDA / f"{nombre}.npz").exists()):
                    medir(fecha, formato, escala)


if __name__ == "__main__":
    main()
