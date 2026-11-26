"""R24: mide las reglas de la noche, tal cual, en tres baterías, como R05: ha de falso positivo quitadas y ha de
quemado de referencia perdidas (en % de lo que la cadena de hoy ya detecta de la referencia).

- `r16`: los 8 incendios de R16 (fuera de muestra), su día de EMS y su control sin fuego. FP del día de EMS: lo
  marcado en el dominio a más de 40 m del quemado de EMS, y fuera del dominio a más de 100 m de todo quemado de
  EMS (R16, `medir.py`). En el control, todo lo marcado. Aparte, lo quitado en cicatrices de EFFIS de años
  anteriores (lo que R19 quiere quitar) con las capas de R16.
- `trampas`: los 15 sitios sin incendio de R22, en agosto y en julio. Todo lo marcado es FP.
- `sierra`: Sierra Oeste (16, 24 y 26 jul en muestra; 29 jul y 2 y 8 ago fuera) y Tres Cantos (13 y 15 ago 2025,
  fuera), con la verdad de R22 (`r22_verdad.py`, `referencia`, copia de `medir_sierra.py`).

- `exportaciones`: las tres exportaciones reales de Copernicus Browser del 24 jul, sin escala (en muestra).

Formatos: png-lineal, cb-por-defecto, su JPEG, a 60 m y a 60 m en JPEG, sin escala y con la real; en las trampas,
también las bandas en bruto a 20 m.

Uso, desde backend/:
    uv run python ../research/prototipos/r24-validacion/medir.py {r16|trampas|sierra} [--solo id,…] [--casos …]
Escribe una línea JSON por caso en data/external/r24-validacion/<batería>.jsonl y continúa donde se quedó.
"""

import argparse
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
sys.path.insert(0, str(AQUI))
warnings.filterwarnings("ignore")

import banco  # noqa: E402
from banco import REPO  # noqa: E402

from tests.acceptance import r09_ref  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

SALIDA = REPO / "data/external/r24-validacion"
FORMATOS = (
    "png-lineal",
    "cb-por-defecto",
    "cb-por-defecto-jpg",
    "cb-por-defecto-60m",
    "cb-por-defecto-60m-jpg",
)
OCHO = np.ones((3, 3), bool)


def archivos_de(carpeta):
    if (
        (carpeta / "bandas.tif").exists()
        and not (carpeta / "swir.png").exists()
        and not (carpeta / "swir.jpg").exists()
    ):
        return [carpeta / "bandas.tif"]
    return [next(carpeta.glob("true_color.*")), next(carpeta.glob("swir.*"))]


def cerca_de(mask, T, metros):
    if not mask.any():
        return np.zeros(mask.shape, bool)
    return ndi.distance_transform_edt(~mask, sampling=(abs(T.e), abs(T.a))) <= metros


# ---------------------------------------------------------------- batería de R16


def _r16():
    import r16_incendios as I

    return I


@functools.cache
def _capa_r16(base, product, layer):
    """Copia de `_capa` de R16: la última versión de cada capa, simplificada a 2 m."""
    fs = sorted(
        (base / product).rglob(f"*_{layer}_v*.json"),
        key=lambda p: int(re.search(r"_v(\d+)\.json$", p.name).group(1)),
    )
    feats = json.loads(fs[-1].read_text())["features"] if fs else []
    feats = [x for x in feats if x.get("geometry")]
    geoms = [shapely.geometry.shape(x["geometry"]) for x in feats]
    if layer != "observedEventP":
        geoms = [g.simplify(1.8e-5, preserve_topology=True) for g in geoms]
    return geoms, [x["properties"] for x in feats]


def _effis_viejo(f, T, shape):
    """Las cicatrices de EFFIS de años anteriores (capas de R16) en la malla del caso."""
    import rasterio

    I = _r16()
    aux = np.load(I.DATOS / "aux" / f"{f['id']}.npz")
    effis = aux["effis"]
    with rasterio.open(I.escena(f, "evento") / "bandas.tif") as s:
        Ts, H, W = s.transform, s.height, s.width
    rr, cc = np.mgrid[0 : shape[0], 0 : shape[1]]
    x, y = T * (cc + 0.5, rr + 0.5)
    c, r = ~Ts * (x, y)
    r, c = np.clip(r.astype(int), 0, H - 1), np.clip(c.astype(int), 0, W - 1)
    e = effis[r, c]
    return (e > 0) & (e < int(f["fecha"][:4]))


def casos_r16(solo, formatos):
    I = _r16()
    for f in I.INCENDIOS:
        if f.get("en_muestra") or (solo and f["id"] not in solo):
            continue
        for dia in ("evento", "control"):
            for caso in formatos:
                res = 60.0 if "60m" in caso else 20.0
                for escala in (None, res):
                    yield dict(
                        bateria="r16",
                        id=f["id"],
                        dia=dia,
                        muestra="fuera",
                        caso=caso,
                        escala=escala,
                        carpeta=str(I.casos(f, dia) / caso),
                    )


def ref_r16(k, scene):
    I = _r16()
    f = next(x for x in I.INCENDIOS if x["id"] == k["id"])
    carpeta = Path(k["carpeta"])
    T, crs, shape = r09_ref.case_grid(carpeta)
    viejas = _effis_viejo(f, T, shape)
    if k["dia"] == "control":
        return dict(ref=None, fp=np.ones(shape, bool), viejas=viejas, dom=None)
    base = I.DATOS / "ems" / f["ems"]
    r09_ref.ems_layer = lambda product, layer: _capa_r16(base, product, layer)
    t = r09_ref.ems_ground_truth(carpeta, f["productos"], scene.valid)
    dom, ref = t["domain"], t["burned"]
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    geoms = [
        shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1])))
        for p in f["productos"]
        for g in r09_ref.ems_layer(p, "observedEventA")[0]
    ]
    todo = (
        rasterize(geoms, shape, transform=T, all_touched=True, dtype="uint8").astype(bool)
        if geoms
        else np.zeros(shape, bool)
    )
    fp = (dom & ~ref & ~cerca_de(ref, T, 40)) | (~dom & ~cerca_de(todo, T, 100))
    return dict(ref=ref, fp=fp, viejas=viejas, dom=dom)


# ---------------------------------------------------------------- batería de R22 (trampas)


def casos_trampas(solo, formatos):
    import r22_sitios

    for conjunto, mes in (("casos", "ago"), ("casos-julio", "jul")):
        for sitio in r22_sitios.SITIOS:
            if solo and sitio not in solo:
                continue
            for caso in (*formatos, "bandas"):
                res = 60.0 if "60m" in caso else 20.0
                for escala in (20.0,) if caso == "bandas" else (None, res):
                    yield dict(
                        bateria="trampas",
                        id=sitio,
                        dia=mes,
                        muestra="fuera",
                        caso=caso,
                        escala=escala,
                        carpeta=str(REPO / "data/external/r22-trampas" / conjunto / sitio / caso),
                    )


def ref_todo_fp(k, scene):
    T, crs, shape = r09_ref.case_grid(Path(k["carpeta"]))
    return dict(ref=None, fp=np.ones(shape, bool), viejas=None, dom=None)


# ---------------------------------------------------------------- Sierra Oeste y Tres Cantos (verdad de R22)

REAL_16JUL = [((40.4439, -4.6134), 1200)]  # El Barraco ardía el 16 jul (copia de medir_sierra.py de R22)
AJENAS_16JUL = [
    ((40.5635, -4.3404), 1500),
    ((40.54318, -4.33997), 1500),
    ((40.57231, -4.34481), 1500),
    ((40.4313, -4.7264), 2500),
    ((40.5026, -4.8346), 2500),
]


def casos_sierra(solo, formatos):
    import r22_verdad as V

    for fecha, carpeta in {**V.SIERRA, **V.TRES_CANTOS}.items():
        if solo and fecha not in solo:
            continue
        for caso in formatos:
            c = carpeta / caso
            if not c.exists():
                c = V.CASOS_SO / V.NOMBRE_SO[fecha] / caso
            res = 60.0 if "60m" in caso else 20.0
            for escala in (None, res):
                yield dict(
                    bateria="sierra",
                    id=fecha,
                    dia=fecha,
                    muestra="en" if fecha in V.EN_MUESTRA else "fuera",
                    caso=caso,
                    escala=escala,
                    carpeta=str(c),
                )


def ref_sierra(k, scene):
    import r22_verdad as V

    c = Path(k["carpeta"])
    if "tres-cantos" in c.parent.name:
        return dict(ref=V.effis_tc(c), fp=V.lejos_de_effis_tc(c), viejas=None, dom=None)
    if k["id"] == "16jul":
        T, crs, shp = r09_ref.case_grid(c)
        to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        yy, xx = np.mgrid[0 : shp[0], 0 : shp[1]]

        def circulos(lista):
            m = np.zeros(shp, bool)
            for (lat, lon), rad in lista:
                x, y = ~T * to.transform(lon, lat)
                m |= np.hypot(xx - x, yy - y) * abs(T.a) <= rad
            return m

        real, ajenas = circulos(REAL_16JUL), circulos(AJENAS_16JUL)
        return dict(ref=real, fp=V.lejos_de_ems(c) & ~real & ~ajenas, viejas=ajenas, dom=None)
    return dict(ref=V.ems_cualquiera(c), fp=V.lejos_de_ems(c), viejas=None, dom=None)


def casos_exportaciones(solo, formatos):
    """Las tres exportaciones reales de Copernicus Browser del 24 jul (en muestra), sin escala, como el jueves."""
    for nombre in ("analitica-png", "basica-png", "basica-jpg"):
        yield dict(
            bateria="exportaciones",
            id="24jul",
            dia="24jul",
            muestra="en",
            caso=nombre,
            escala=None,
            carpeta=str(REPO / "data/cb-exportaciones/2026-07-24" / nombre),
        )


BATERIAS = {
    "exportaciones": (casos_exportaciones, ref_sierra),
    "r16": (casos_r16, ref_r16),
    "trampas": (casos_trampas, ref_todo_fp),
    "sierra": (casos_sierra, ref_sierra),
}


# ---------------------------------------------------------------- la medida


def _ha(m, px_ha):
    return round(float(np.count_nonzero(m)) * px_ha, 2)


def _iou(m, ref, dom):
    a, b = m & dom, ref & dom
    u = np.count_nonzero(a | b)
    return round(np.count_nonzero(a & b) / u, 4) if u else None


def medir_caso(k, comprobar=False):
    carpeta = Path(k["carpeta"])
    t0 = time.perf_counter()
    scene = load([InputFile(p.name, p.read_bytes()) for p in archivos_de(carpeta)], k["escala"])
    c, dets = banco.analizar(scene)
    t_det = time.perf_counter() - t0
    r = BATERIAS[k["bateria"]][1](k, scene)
    T = r09_ref.case_grid(carpeta)[0]
    px_ha = abs(T.a * T.e) / 1e4  # el píxel real del suelo, aunque no se declare escala
    b = c.base.mask
    ref, fp, viejas, dom = r["ref"], r["fp"], r["viejas"], r["dom"]
    fila = dict(
        k,
        segundos_deteccion=round(t_det, 2),
        px_m=round(abs(T.a), 2),
        base_ha=_ha(b, px_ha),
        base_fp_ha=_ha(b & fp, px_ha),
        fuego_px=int(c.fire.sum()),
        base_trozos=int(ndi.label(b, OCHO)[1]),
    )
    if ref is not None:
        fila["base_ref_ha"] = _ha(b & ref, px_ha)
        fila["ref_ha"] = _ha(ref, px_ha)
    if viejas is not None:
        fila["base_viejas_ha"] = _ha(b & viejas, px_ha)
    if dom is not None:
        fila["base_iou"] = _iou(b, ref, dom)
    if comprobar:
        fila["cadena_igual_a_f1"] = banco.comprobar_cadena(c)
    t1 = time.perf_counter()
    vs = banco.variantes(c)
    fila["segundos_reglas"] = round(time.perf_counter() - t1, 2)
    fila["v"] = {}
    for nombre, e in vs.items():
        q, a = b & ~e.mask, e.mask & ~b
        v = dict(
            quitado_ha=_ha(q, px_ha),
            fp_quitado_ha=_ha(q & fp, px_ha),
            anadido_ha=_ha(a, px_ha),
            anadido_fp_ha=_ha(a & fp, px_ha),
            trozos=int(ndi.label(e.mask, OCHO)[1]),
        )
        if ref is not None:
            det = np.count_nonzero(b & ref)
            v["ref_perdido_ha"] = _ha(q & ref, px_ha)
            v["ref_perdido_pct"] = round(100 * np.count_nonzero(q & ref) / det, 3) if det else 0.0
            v["anadido_ref_ha"] = _ha(a & ref, px_ha)
        if viejas is not None:
            v["viejas_quitado_ha"] = _ha(q & viejas, px_ha)
        if dom is not None:
            v["iou"] = _iou(e.mask, ref, dom)
        fila["v"][nombre] = v
    return fila


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bateria", choices=list(BATERIAS))
    p.add_argument("--solo", default="", help="ids (incendio, sitio o fecha) separados por comas")
    p.add_argument("--casos", default=",".join(FORMATOS))
    p.add_argument(
        "--comprobar", type=int, default=3, help="comprobar la cadena copiada en los N primeros casos"
    )
    a = p.parse_args()
    SALIDA.mkdir(parents=True, exist_ok=True)
    out = SALIDA / f"{a.bateria}.jsonl"
    hechos = set()
    if out.exists():
        for linea in out.read_text().splitlines():
            x = json.loads(linea)
            hechos.add((x["id"], x["dia"], x["caso"], x["escala"]))
    solo = [x for x in a.solo.split(",") if x]
    n = 0
    for k in BATERIAS[a.bateria][0](solo, a.casos.split(",")):
        if (k["id"], k["dia"], k["caso"], k["escala"]) in hechos:
            continue
        if not Path(k["carpeta"]).exists():
            print("FALTA", k["carpeta"], flush=True)
            continue
        fila = medir_caso(k, comprobar=n < a.comprobar)
        n += 1
        with out.open("a") as fh:
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
        todas = fila["v"]["R17+R19+R22+R20+R18"]
        print(
            f"{k['id']:18} {k['dia']:8} {k['caso']:22} {k['escala']!s:5} base {fila['base_ha']:8.1f} ha"
            f" FP {fila['base_fp_ha']:8.1f} | todas quitan FP {todas['fp_quitado_ha']:8.1f}"
            f" ref {todas.get('ref_perdido_pct', '-')} % | {fila['segundos_deteccion']} + {fila['segundos_reglas']} s"
            + (f" cadena={fila['cadena_igual_a_f1']}" if "cadena_igual_a_f1" in fila else ""),
            flush=True,
        )


if __name__ == "__main__":
    main()
