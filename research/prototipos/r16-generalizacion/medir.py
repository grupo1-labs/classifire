"""R16: el análisis de F1 (escenario 1, la cadena de la CLI) en incendios de otros sitios, frente a Copernicus EMS.

Por cada incendio de `incendios.py`, su día de EMS y su control, cada caso de formato y cada escala (sin escala
y con la de su resolución), mide:

- frente a EMS (el día del incendio): IoU, CE, OE y error de área de R09 (`r09_ref`), y el recall de las llamas
  de EMS a 40 m si las hay;
- lo que sobra: en el dominio de EMS, el área quemada a más de 40 m del borde de EMS; fuera del dominio, todo lo
  marcado; en el control, todo lo marcado. Cada trozo (8-conexo) recibe una explicación (`explicar`) y se separa
  lo real pero ajeno de lo que es error nuestro;
- el fuego activo lejos (> 100 m) de lo quemado de EMS;
- con `--regla modulo:funcion`, lo que quita una regla de limpieza: ha de falso positivo quitadas y ha de quemado
  de EMS perdidas, como R05. La regla recibe `(scene, detections)` (la escena cargada y las detecciones del
  registro, por capa) y devuelve `{"burned_area": máscara a quitar, "active_fire": máscara a quitar}`; una capa
  que falta no se toca. Ejemplo: `--regla reglas:quitar_trozos_pequenos_posibles`.

Uso, desde backend/ (para importar `wildfire` y `tests.acceptance`):
    uv run python ../research/prototipos/r16-generalizacion/medir.py [--incendios id,…] [--casos c,…]
        [--regla mod:func] [--cli] [-o salida.json]

Los datos: `descargar_todo.sh`, `descargar_ems_del.py`, `generar_todos.sh` y `auxiliares.py`.
"""

import argparse
import functools
import importlib
import json
import re
import sys
import time
import warnings
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parents[2] / "backend"))
warnings.filterwarnings("ignore")

from incendios import DATOS, INCENDIOS, casos, escena  # noqa: E402
from tests.acceptance import r09_ref  # noqa: E402
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements  # noqa: E402
from wildfire.core.detectors.base import LEVEL_CODES  # noqa: E402
from wildfire.core.detectors.burned_area import THRESHOLD as UMBRAL_NBR  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

CASOS = ("png-lineal", "cb-por-defecto", "cb-por-defecto-jpg", "cb-por-defecto-60m")
BORDE_M = 40  # la franja del borde de EMS que no se cuenta como sobrante (R05, el sondeo)
LEJOS_M = 100  # fuego lejos de EMS
WC = {10: "arbolado", 20: "matorral", 30: "pasto", 40: "cultivo", 50: "urbano", 60: "suelo desnudo",
      70: "nieve", 80: "agua", 90: "humedal", 95: "manglar", 100: "musgo", 0: "sin dato"}
# Las explicaciones, por orden de prioridad, y si son reales (ajenas al incendio de EMS) o error nuestro.
REAL = {"mismo incendio fuera del dominio", "quemado reciente que EMS no delimita", "cicatriz vieja (EFFIS)",
        "cicatriz de este año, ya en el control (EFFIS)", "cicatriz sin EFFIS, ya en el control (mayoría probable)"}
# EFFIS publica un ráster por año sin fecha: lo de este año puede ser un incendio anterior al control (real) o lo
# que este mismo incendio quemará después (error nuestro). Se cuenta aparte, como dudoso.
DUDOSO = {"quemado de EFFIS de este año, sin fecha (dudoso)"}


def ems_de(f):
    """Apunta `r09_ref` a la carpeta de EMS del incendio. Toma la última versión de cada capa (EMSR686 y
    EMSR837 traen `_v2`, a veces en una subcarpeta)."""
    base = DATOS / "ems" / f["ems"] if "ems_dir" not in f else Path(f["ems_dir"])

    def ems_layer(product, layer):
        return _capa(base, product, layer)

    r09_ref.ems_layer = ems_layer
    return ems_layer


@functools.cache
def _capa(base, product, layer):
    """Una capa de EMS, leída una vez y simplificada a 2 m (1,8e-5°): las de EMSR896 traen millones de
    vértices y rasterizarlas costaba un minuto por fila; a 2 m no cambia la fracción quemada a 5 m."""
    fs = sorted((base / product).rglob(f"*_{layer}_v*.json"),
                key=lambda p: int(re.search(r"_v(\d+)\.json$", p.name).group(1)))
    feats = json.loads(fs[-1].read_text())["features"] if fs else []
    feats = [x for x in feats if x.get("geometry")]
    geoms = [shapely.geometry.shape(x["geometry"]) for x in feats]
    if layer != "observedEventP":
        geoms = [g.simplify(1.8e-5, preserve_topology=True) for g in geoms]
    return geoms, [x["properties"] for x in feats]


def detectar(scene):
    dets = {}
    for d in REGISTRY:
        dets[d.kind] = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
    return dets


def cerca_de(mask, T, metros):
    """Píxeles a ≤ `metros` de la máscara."""
    if not mask.any():
        return np.zeros(mask.shape, bool)
    return ndi.distance_transform_edt(~mask, sampling=(abs(T.e), abs(T.a))) <= metros


def auxiliares_en(f, T, crs, shape):
    """Las capas de `auxiliares.py` (malla de la escena a 20 m) muestreadas en la malla del caso por el centro."""
    aux = dict(np.load(DATOS / "aux" / f"{f['id']}.npz"))
    import rasterio
    with rasterio.open(escena(f, "evento") / "bandas.tif") as s:
        Ts, H, W = s.transform, s.height, s.width
    rr, cc = np.mgrid[0:shape[0], 0:shape[1]]
    x, y = T * (cc + 0.5, rr + 0.5)
    c, r = ~Ts * (x, y)
    r, c = np.clip(r.astype(int), 0, H - 1), np.clip(c.astype(int), 0, W - 1)
    return {k: v[r, c] for k, v in aux.items()}


def explicar(trozo, zona, dia, aux, cerca_ems, futuro, en_control, ano, level):
    """La explicación de un trozo sobrante (índices de sus píxeles), en orden de prioridad. «Ya en el control»: el
    trozo se marca también en el control (o es el control); «mayoría probable»: NBR < −0,25 en más de la mitad."""
    m = lambda a: float(np.mean(a[trozo]))  # noqa: E731
    ya = dia == "control" or (en_control is not None and m(en_control) >= 0.5)
    probable = float(np.mean(level[trozo] == LEVEL_CODES["high"])) >= 0.5
    wc = WC.get(Counter(aux["wc"][trozo].tolist()).most_common(1)[0][0], "otro")
    nbr_ev, nbr_ct = aux["nbr_ev"][trozo].astype(np.float32), aux["nbr_ct"][trozo].astype(np.float32)
    dnbr = float(np.mean(nbr_ct - nbr_ev))
    effis = aux["effis"][trozo]
    if zona == "fuera" and m(cerca_ems) >= 0.5:
        return "mismo incendio fuera del dominio", wc
    if dia == "evento" and dnbr >= 0.27 and float(np.mean(nbr_ev)) < 0.1 and wc != "cultivo":
        return "quemado reciente que EMS no delimita", wc
    if np.mean((effis > 0) & (effis < ano)) >= 0.5:
        return "cicatriz vieja (EFFIS)", wc
    if np.mean(effis == ano) >= 0.5 and float(np.mean(nbr_ct)) < 0.05:
        if ya and probable:
            return "cicatriz de este año, ya en el control (EFFIS)", wc
        return "quemado de EFFIS de este año, sin fecha (dudoso)", wc
    if m(aux["_agua40"]) >= 0.3:
        return "agua y orillas", wc
    if np.mean(np.isin(aux["scl_ev" if dia == "evento" else "scl_ct"][trozo], (3, 8, 9, 10))) >= 0.5:
        return "nube, sombra o humo (SCL)", wc
    if ya and probable:  # antes que «arderá después»: El Barraco ya ardía el 16 jul y EMS lo cubre el 26 jul
        return "cicatriz sin EFFIS, ya en el control (mayoría probable)", wc
    if dia == "control" and m(futuro) >= 0.5:
        return "zona que arderá después", wc
    if dia == "evento" and dnbr >= 0.27 and wc == "cultivo":
        return "cultivo con cambio fuerte (¿cosecha o quema de rastrojo?)", wc
    if dia == "evento" and en_control is not None and m(en_control) >= 0.5:
        return f"estable (también en el control): {wc}", wc
    return f"{'cambio reciente' if dia == 'evento' else 'superficie'}: {wc}", wc


def catalogar(sobra, zona, dia, level, aux, T, crs, cerca_ems, futuro, en_control, ano, guardar_trozos, clave):
    lab, n = ndi.label(sobra, structure=np.ones((3, 3)))
    px_ha = abs(T.determinant) / 1e4
    por = defaultdict(lambda: dict(ha=0.0, trozos=0, px_posible=0, px=0, ha_trozos_menos_1ha=0.0))
    trozos = []
    to_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        rr, cc = np.nonzero(lab[sl] == i)
        rr, cc = rr + sl[0].start, cc + sl[1].start
        idx = (rr, cc)
        cat, wc = explicar(idx, zona, dia, aux, cerca_ems, futuro, en_control, ano, level)
        _EXPL[(clave[0], dia, zona, i)] = cat
        e = por[cat]
        e["ha"] += len(rr) * px_ha
        e["trozos"] += 1
        e["px"] += len(rr)
        e["px_posible"] += int(np.count_nonzero(level[idx] != LEVEL_CODES["high"]))
        if len(rr) * px_ha < 1:
            e["ha_trozos_menos_1ha"] += len(rr) * px_ha
        if guardar_trozos and len(rr) * px_ha >= 1:
            lon, lat = to_ll.transform(*(T * (cc.mean() + 0.5, rr.mean() + 0.5)))
            trozos.append(dict(zona=zona, explicacion=cat, wc=wc, ha=round(len(rr) * px_ha, 2),
                               posible=round(float(np.mean(level[idx] != LEVEL_CODES["high"])), 3),
                               lon=round(lon, 5), lat=round(lat, 5), fila=int(rr.mean()), col=int(cc.mean()),
                               caja=[int(rr.min()), int(cc.min()), int(rr.max()), int(cc.max())],
                               dnbr=round(float(np.mean(aux["nbr_ct"][idx].astype(np.float32)
                                                        - aux["nbr_ev"][idx].astype(np.float32))), 3)))
    return {k: {**v, "ha": round(v["ha"], 2), "ha_trozos_menos_1ha": round(v["ha_trozos_menos_1ha"], 2)}
            for k, v in por.items()}, trozos


def desglose_falta(fn, smoke, scene, aux, px_ha):
    """El quemado de EMS que no marcamos, por causa (exclusivas, en este orden), con el NBR de la imagen de 8 bits."""
    b8a, b12 = scene.bands["B8A"], scene.bands["B12"]
    nbr = np.divide(b8a - b12, b8a + b12, out=np.zeros_like(b8a), where=(b8a + b12) > 0)
    nube = np.isin(aux["scl_ev"], (3, 8, 9, 10))
    causas = {"bajo el humo que detectamos": smoke, "nube o sombra (SCL)": nube,
              f"NBR < {UMBRAL_NBR:g}: lo quitan los filtros": nbr < UMBRAL_NBR,
              f"quemado leve: {UMBRAL_NBR:g} ≤ NBR < 0,1": nbr < 0.1, "sin señal: NBR ≥ 0,1": np.ones(fn.shape, bool)}
    resto, out = fn.copy(), {}
    for k, m in causas.items():
        out[k] = round(int((resto & m).sum()) * px_ha, 2)
        resto &= ~m
    return out


def reglas_de(texto):
    """[(nombre, función)] de "mod:func,mod:func"."""
    out = []
    for x in filter(None, texto.split(",")):
        mod, func = x.split(":")
        out.append((x, getattr(importlib.import_module(mod), func)))
    return out


def medir(f, dia, caso, escala, reglas, guardar_trozos, control_masks):
    _EXPL.clear()
    carpeta = casos(f, dia) / caso
    ext = "jpg" if caso.endswith("jpg") else "png"
    archivos = [carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}"]
    t0 = time.perf_counter()
    scene = load([InputFile(p.name, p.read_bytes()) for p in archivos], escala)
    dets = detectar(scene)
    segundos = time.perf_counter() - t0
    burned, fire = dets["burned_area"].mask & scene.has_image, dets["active_fire"].mask & scene.valid
    level = dets["burned_area"].level
    T, crs, shape = r09_ref.case_grid(carpeta)
    px_ha = abs(T.determinant) / 1e4
    ems_de(f)
    t = r09_ref.ems_ground_truth(carpeta, f["productos"], scene.valid)
    dom, ref = t["domain"], t["burned"]
    # Todo lo quemado de EMS de esos productos, sin recortar al dominio (para lo de fuera y lo que arderá).
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    geoms = [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1])))
             for p in f["productos"] for g in r09_ref.ems_layer(p, "observedEventA")[0]]
    ems_todo = rasterize(geoms, shape, transform=T, all_touched=True, dtype="uint8").astype(bool) if geoms else \
        np.zeros(shape, bool)
    cerca_ems = cerca_de(ems_todo, T, LEJOS_M)
    aux = auxiliares_en(f, T, crs, shape)
    aux["_agua40"] = cerca_de((aux["scl_ev"] == 6) | (aux["scl_ct"] == 6) | (aux["wc"] == 80), T, BORDE_M)
    ano = int(f["fecha"][:4])
    lejos_borde = ~cerca_de(ref, T, BORDE_M)
    fila = dict(incendio=f["id"], dia=dia, caso=caso, escala=escala, segundos=round(segundos, 2),
                px_m=round(abs(T.a), 2), quemado_ha=round(int(burned.sum()) * px_ha, 2),
                fuego_ha=round(int(fire.sum()) * px_ha, 2))
    en_control = control_masks.get((f["id"], caso, escala))
    if dia == "evento":
        mt = r09_ref.burned_area_metrics(burned, t)
        fila.update({k: (None if v != v else round(v, 4)) for k, v in mt.items()})
        fl = r09_ref.hotspot_metrics(fire, t, radii=(40,))
        fila["llamas_ems"] = fl["n_ref"]
        fila["recall_llamas_40m"] = fl[40]["recall"] if fl["n_ref"] else None
        tp, fn = burned & ref, ref & ~burned
        fila["borde_sobra_ha"] = round(int((burned & dom & ~ref & ~lejos_borde).sum()) * px_ha, 2)
        fila["falta_ha"] = round(int(fn.sum()) * px_ha, 2)
        smoke = dets["smoke"].mask if "smoke" in dets and hasattr(dets["smoke"], "mask") else np.zeros(shape, bool)
        fila["falta_bajo_humo_ha"] = round(int((fn & smoke).sum()) * px_ha, 2)
        fila["falta_desglose"] = desglose_falta(fn, smoke, scene, aux, px_ha)
        sobra = {"dominio": burned & dom & ~ref & lejos_borde, "fuera": burned & ~dom}
        fila["fuego_lejos_ems_px"] = int((fire & ~cerca_ems).sum())
    else:
        sobra = {"todo": burned}
        fila["fuego_lejos_ems_px"] = int((fire & ~cerca_ems).sum())
    fila["sobra"], fila["trozos"] = {}, []
    for zona, m in sobra.items():
        cat, tr = catalogar(m, zona, dia, level, aux, T, crs, cerca_ems, ems_todo, en_control, ano, guardar_trozos,
                            (f["id"],))
        fila["sobra"][zona] = cat
        fila["trozos"] += tr
    # Fuego: por trozo, cerca o lejos de lo quemado de EMS (también de lo que arderá, en el control).
    lab, n = ndi.label(fire, structure=np.ones((3, 3)))
    fila["fuego_trozos"] = int(n)
    fila["fuego_trozos_lejos"] = len(set(np.unique(lab[fire & ~cerca_ems]).tolist()) - {0})
    for nombre, regla in reglas:
        quitar = regla(scene, dets)
        qb = quitar.get("burned_area", np.zeros(shape, bool)) & burned
        qf = quitar.get("active_fire", np.zeros(shape, bool)) & fire
        r = dict(quitado_ha=round(int(qb.sum()) * px_ha, 2), fuego_quitado_px=int(qf.sum()))
        if dia == "evento":
            r["fp_quitado_dominio_ha"] = round(int((qb & sobra["dominio"]).sum()) * px_ha, 2)
            r["fp_quitado_fuera_ha"] = round(int((qb & sobra["fuera"]).sum()) * px_ha, 2)
            r["ems_perdido_ha"] = round(int((qb & ref).sum()) * px_ha, 2)
            r["ems_perdido_pct"] = round(100 * int((qb & ref).sum()) / max(int(ref.sum()), 1), 3)
            r["llamas_perdidas"] = 0
            if fila["llamas_ems"]:
                fl2 = r09_ref.hotspot_metrics(fire & ~qf, t, radii=(40,))
                r["llamas_perdidas"] = round((fila["recall_llamas_40m"] - fl2[40]["recall"]) * fl["n_ref"])
            mt2 = r09_ref.burned_area_metrics(burned & ~qb, t)
            r.update({f"{k}_tras": (None if v != v else round(float(v), 4)) for k, v in mt2.items()
                      if k in ("iou", "ce", "oe")})
        # Lo quitado, por explicación del catálogo: qué tipos de sobrante ataca la regla.
        r["por_explicacion"] = quitado_por_explicacion(qb, sobra, fila, px_ha)
        fila.setdefault("reglas", {})[nombre] = r
    return fila, burned


def quitado_por_explicacion(qb, sobra, fila, px_ha):
    """Las ha que quita la regla del sobrante, repartidas por la explicación de su trozo (se vuelve a etiquetar
    cada trozo del sobrante; lo que quita dentro de EMS va aparte, como «quemado de EMS»)."""
    out = defaultdict(float)
    for zona, m in sobra.items():
        lab, _ = ndi.label(m, structure=np.ones((3, 3)))
        for i in np.unique(lab[qb & m]):
            if i:
                out[_EXPL.get((fila["incendio"], fila["dia"], zona, int(i)), "?")] += int((qb & (lab == i)).sum()) * px_ha
    return {k: round(v, 2) for k, v in out.items()}


_EXPL = {}  # (incendio, día, zona, etiqueta del trozo) -> explicación, lo rellena catalogar en la misma fila


def cli_coincide(f, caso, escala):
    """Comprueba que la CLI da lo mismo que la carga y los detectores de aquí: el área quemada de sus contornos."""
    import tempfile

    from tests.acceptance.cases import layer_mask
    from wildfire.cli import main as cli
    from wildfire.core.models import Analysis
    carpeta = casos(f, "evento") / caso
    ext = "jpg" if caso.endswith("jpg") else "png"
    with tempfile.TemporaryDirectory() as tmp:
        args = ["analyze", str(carpeta / f"true_color.{ext}"), str(carpeta / f"swir.{ext}"),
                *([] if escala is None else ["--scale-m", str(escala)]), "--external", "none", "-o", tmp]
        t0 = time.perf_counter()
        assert cli(args) == 0
        seg = time.perf_counter() - t0
        a = Analysis.model_validate_json((Path(tmp) / "analysis.json").read_text())
    return layer_mask(a, "burned_area"), seg


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--incendios", default="", help="ids separados por comas (por defecto, todos)")
    p.add_argument("--casos", default=",".join(CASOS))
    p.add_argument("--regla", default="", help="modulo:funcion de una o más reglas, separadas por comas")
    p.add_argument("--cli", action="store_true", help="comprobar con la CLI el área quemada del png-lineal")
    p.add_argument("-o", "--salida", type=Path, default=AQUI / "resultados.json")
    a = p.parse_args()
    reglas = reglas_de(a.regla)
    ids = [x for x in a.incendios.split(",") if x]
    filas = []
    for f in INCENDIOS:
        if ids and f["id"] not in ids:
            continue
        control_masks = {}
        for dia in ("control", "evento"):  # el control primero: el día del incendio mira qué era ya estable
            for caso in a.casos.split(","):
                res = 60.0 if "60m" in caso else 20.0
                for escala in (None, res):
                    fila, burned = medir(f, dia, caso, escala, reglas, caso == "png-lineal" and escala is None,
                                         control_masks)
                    if dia == "control":
                        control_masks[(f["id"], caso, escala)] = burned
                    filas.append(fila)
                    print(f"{f['id']:16} {dia:8} {caso:20} {str(escala):5} quemado {fila['quemado_ha']:9.1f} ha"
                          f" IoU {fila.get('iou')} CE {fila.get('ce')} OE {fila.get('oe')}"
                          f" err {fila.get('area_err_pct')} fuego {fila['fuego_ha']} ha"
                          f" lejos {fila['fuego_lejos_ems_px']} px  {fila['segundos']} s"
                          + "".join(f" | {k}: quita {v['quitado_ha']} ha, EMS perdido {v.get('ems_perdido_pct')} %"
                                    for k, v in fila.get("reglas", {}).items()), flush=True)
        if a.cli:
            m, seg = cli_coincide(f, "png-lineal", None)
            mio = next(x for x in filas if x["incendio"] == f["id"] and x["dia"] == "evento"
                       and x["caso"] == "png-lineal" and x["escala"] is None)
            px_ha = mio["px_m"] ** 2 / 1e4
            mio["cli_quemado_ha"], mio["cli_segundos"] = round(int(m.sum()) * px_ha, 2), round(seg, 2)
            print(f"  CLI: quemado {mio['cli_quemado_ha']} ha (aquí {mio['quemado_ha']}), {seg:.1f} s", flush=True)
        a.salida.write_text(json.dumps(filas, indent=1, ensure_ascii=False))
    a.salida.write_text(json.dumps(filas, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
