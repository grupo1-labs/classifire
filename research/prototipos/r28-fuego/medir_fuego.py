"""R28: el fuego activo de F1 en la batería de R16, en Sierra Oeste y en las trampas de R22, con variantes.

Por escena, caso de formato y escala, carga el caso como el jueves (`wildfire.inputs.load`) y pasa el detector
de fuego activo del registro tal cual (`base`) y con la semilla del 255 de `fuego.py` en lineal, con varios
topes de B8A (`lin15`, `lin20`, `lin25`). La variante se mete cambiando, solo durante la llamada, la semilla del
255 del módulo del detector: el resto (crecimiento, trozos de 1 px, destello, E3) es el código de F1.

Mide como la aceptación de F1 (`test_f1.py`):
- el día del incendio, el recall de las llamas de EMS a 40 m (`r09_ref.hotspot_metrics`);
- el fuego a más de 100 m del quemado de EMS: de los productos del incendio (R16) o de todo EMSR900 con sus
  zonas no analizadas (Sierra Oeste, `tests/acceptance/ems.far_from_ems`), en px y en trozos;
- en las trampas de R22 todo el fuego cuenta como falso (salvo la antorcha de Escombreras, que se dice aparte).

Uso, desde backend/:
    uv run python ../research/prototipos/r28-fuego/medir_fuego.py [--grupos r16,r22] [--casos …] [-o salida.json]
"""

import argparse
import contextlib
import functools
import json
import re
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(REPO / "backend"))
warnings.filterwarnings("ignore")

import fuego  # noqa: E402
from incendios import DATOS, INCENDIOS, casos  # noqa: E402
from tests.acceptance import ems as ems_so  # noqa: E402
from tests.acceptance import r09_ref  # noqa: E402
from wildfire.core.detectors import active_fire as af  # noqa: E402
from wildfire.core.detectors.base import DetectionContext  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

CASOS = ("png-lineal", "jpg", "cb-por-defecto", "cb-por-defecto-jpg", "cb-por-defecto-60m", "bandas")
VARIANTES = {"base": None, "lin15": 0.15, "lin20": 0.20, "lin25": 0.25}
# La semilla brillante, para cualquier render: ρ12 ≥ 0,40 y ρ8A ≤ tope (en lineal es lo mismo que `lin…`).
BRILLANTE = {"u15": 0.15, "u20": 0.20, "u25": 0.25}
# Con «h», los trozos que solo existen por la semilla nueva necesitan humo del detector de F1 cerca (`fuego.con_humo`),
# a la distancia con la que el humo asocia su frente: ASSOCIATION_PX píxeles de su malla de trabajo.
CON_HUMO = {"lin20h": ("lin20", 0.20), "lin25h": ("lin25", 0.25), "u20h": ("u20", 0.20), "u25h": ("u25", 0.25),
            # Con «e», basta con que haya humo en la escena.
            "lin20e": ("lin20", 0.20), "lin25e": ("lin25", 0.25), "u20e": ("u20", 0.20), "u25e": ("u25", 0.25)}
OCHO = np.ones((3, 3), bool)
VARIANTES_ACTIVAS = list(VARIANTES)
R22 = REPO / "data/external/r22-trampas"


@contextlib.contextmanager
def variante(tope_lineal):
    """La semilla del 255 con `tope_lineal` en lineal y la de hoy en hcv, solo dentro del bloque."""
    if tope_lineal is None:
        yield
        return
    viejo_alto, viejo_fire = af.clipped_b12_is_high, af._fire

    def _fire(scene, physical_seed, b12_clipped, e3, clipped_is_high):
        render = scene.swir_render.name if scene.swir_render else None
        af.CLIPPED_SEED_B8A = fuego.TOPE_B8A_DEL_255["hcv"] if render != "linear" else tope_lineal
        return viejo_fire(scene, physical_seed, b12_clipped, e3, True)

    af._fire = _fire
    try:
        yield
    finally:
        af._fire, af.clipped_b12_is_high = viejo_fire, viejo_alto
        af.CLIPPED_SEED_B8A = fuego.TOPE_B8A_DEL_255["hcv"]


@contextlib.contextmanager
def brillante(tope):
    """Suma a la semilla física la semilla brillante de `fuego.semilla_brillante`, solo dentro del bloque."""
    viejo_fire = af._fire

    def _fire(scene, physical_seed, b12_clipped, e3, clipped_is_high):
        extra = fuego.semilla_brillante(scene.bands["B12"], scene.bands["B8A"], scene.valid, tope)
        return viejo_fire(scene, physical_seed | extra, b12_clipped, e3, clipped_is_high)

    af._fire = _fire
    try:
        yield
    finally:
        af._fire = viejo_fire


def humo_y_radio(scene):
    from wildfire.core.detectors import smoke as sm
    det = sm.Smoke().detect(scene, DetectionContext(detections={}))
    paso, _, _ = sm._work_grid(scene)
    return det.mask, sm.ASSOCIATION_PX * paso


def detectar_fuego(scene):
    det = af.ActiveFire().detect(scene, DetectionContext(detections={}))
    return det.mask & scene.valid, det.level


@functools.cache
def _capa(base, product, layer):
    fs = sorted((Path(base) / product).rglob(f"*_{layer}_v*.json"),
                key=lambda p: int(re.search(r"_v(\d+)\.json$", p.name).group(1)))
    feats = [x for x in (json.loads(fs[-1].read_text())["features"] if fs else []) if x.get("geometry")]
    geoms = [shapely.geometry.shape(x["geometry"]) for x in feats]
    if layer != "observedEventP":  # como R16: a 2 m (EMSR896 trae millones de vértices)
        geoms = [g.simplify(1.8e-5, preserve_topology=True) for g in geoms]
    return geoms, [x["properties"] for x in feats]


def apuntar_ems(f):
    base = str(DATOS / "ems" / f["ems"] if "ems_dir" not in f else Path(f["ems_dir"]))
    r09_ref.ems_layer = lambda product, layer: _capa(base, product, layer)


def lejos_r16(f, T, crs, shape):
    """Más de 100 m del quemado de EMS de los productos del incendio (R16, `cerca_ems`)."""
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    geoms = [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1])))
             for p in f["productos"] for g in r09_ref.ems_layer(p, "observedEventA")[0]]
    if not geoms:
        return np.ones(shape, bool)
    m = rasterize(geoms, shape, transform=T, all_touched=True, dtype="uint8").astype(bool)
    return ndi.distance_transform_edt(~m, sampling=(abs(T.e), abs(T.a))) > 100


def archivos(carpeta):
    if (carpeta / "bandas.tif").exists():
        return [carpeta / "bandas.tif"]
    ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
    return [carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}"]


def escalas(caso):
    if caso == "bandas":
        return (20.0,)
    return (None, 60.0 if "60m" in caso else 20.0)


def filas_de(grupo, sitio, dia, carpeta, f, caso):
    """Una fila por escala y variante."""
    out = []
    for escala in escalas(caso):
        t0 = time.perf_counter()
        scene = load([InputFile(p.name, p.read_bytes()) for p in archivos(carpeta)], escala)
        seg_carga = time.perf_counter() - t0
        T, crs, shape = r09_ref.case_grid(carpeta)
        if f is None:
            lejos = np.ones(shape, bool)
        elif "escenas_dir" in f:
            lejos = ems_so.far_from_ems(T, str(crs), shape)
        else:
            lejos = lejos_r16(f, T, crs, shape)
        t = r09_ref.ems_ground_truth(carpeta, f["productos"], scene.valid) if (f and dia == "evento") else None
        render = scene.swir_render.name if scene.swir_render else None
        humo = None
        for nombre, tope in {**VARIANTES, **BRILLANTE, **{k: v[1] for k, v in CON_HUMO.items()}}.items():
            if nombre not in VARIANTES_ACTIVAS:
                continue
            if nombre.startswith("lin") and render != "linear":
                continue  # la variante solo cambia la SWIR en lineal
            if nombre.startswith("u") and render == "linear":
                continue  # en lineal, ρ12 ≥ 0,40 es el 255: es la `lin…` del mismo tope
            t1 = time.perf_counter()
            with (brillante(tope) if nombre.startswith("u") else variante(tope)):
                fire, level = detectar_fuego(scene)
            if nombre in CON_HUMO:
                base, _ = detectar_fuego(scene)
                if humo is None:
                    humo = humo_y_radio(scene)
                fire = fuego.con_humo(fire, base, humo[0], None if nombre.endswith("e") else humo[1])
                level = np.where(fire, level, 0)
            seg = time.perf_counter() - t1
            lab, n = ndi.label(fire, OCHO)
            fila = dict(grupo=grupo, sitio=sitio, dia=dia, caso=caso, escala=escala, render=render,
                        variante=nombre, fuego_px=int(fire.sum()), trozos=int(n),
                        lejos_px=int((fire & lejos).sum()),
                        lejos_trozos=len(set(np.unique(lab[fire & lejos]).tolist()) - {0}),
                        lejos_alto_px=int((fire & lejos & (level == 3)).sum()),
                        seg_fuego=round(seg, 3), seg_carga=round(seg_carga, 2))
            if t is not None:
                fl = r09_ref.hotspot_metrics(fire, t, radii=(40,))
                fila["llamas"] = fl["n_ref"]
                fila["halladas"] = round(fl[40]["recall"] * fl["n_ref"]) if fl["n_ref"] else None
            out.append(fila)
            print(f"{grupo:7} {sitio:20} {dia:7} {caso:20} {str(escala):5} {nombre:6} fuego {fila['fuego_px']:6}"
                  f" lejos {fila['lejos_px']:5} ({fila['lejos_trozos']:3} tr) llamas {fila.get('halladas')}/"
                  f"{fila.get('llamas')}", flush=True)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--grupos", default="r16,r22")
    p.add_argument("--incendios", default="")
    p.add_argument("--casos", default=",".join(CASOS))
    p.add_argument("--variantes", default="base,lin15,lin20,lin25")
    p.add_argument("-o", type=Path, default=REPO / "data/external/r28-fuego/medir_fuego.json")
    a = p.parse_args()
    lista = a.casos.split(",")
    VARIANTES_ACTIVAS[:] = a.variantes.split(",")
    ids = [x for x in a.incendios.split(",") if x]
    filas = []
    if "r16" in a.grupos:
        for f in INCENDIOS:
            if ids and f["id"] not in ids:
                continue
            apuntar_ems(f)
            for dia in ("evento", "control"):
                for caso in lista:
                    carpeta = casos(f, dia) / caso
                    if carpeta.exists():
                        filas += filas_de("so" if "escenas_dir" in f else "r16", f["id"], dia, carpeta, f, caso)
            a.o.parent.mkdir(parents=True, exist_ok=True)
            a.o.write_text(json.dumps(filas, indent=1, ensure_ascii=False))
    if "r22" in a.grupos:
        for conjunto, dia in (("casos", "agosto"), ("casos-julio", "julio")):
            for sitio in sorted(x.name for x in (R22 / conjunto).iterdir()):
                for caso in lista:
                    carpeta = R22 / conjunto / sitio / caso
                    if carpeta.exists():
                        filas += filas_de("r22", sitio, dia, carpeta, None, caso)
            a.o.write_text(json.dumps(filas, indent=1, ensure_ascii=False))
    a.o.write_text(json.dumps(filas, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
