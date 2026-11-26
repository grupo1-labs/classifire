"""R29: las variantes, congeladas, en todas las baterías, con métricas propias (las de la aceptación de F1).

Uso, desde backend/: `uv run python ../research/prototipos/r29-revision-reglas/evaluar.py <bateria> <salida.jsonl>`
con <bateria> = sierra | r16 | r22 | madrid. Una línea JSON por caso, formato y escala.
Variantes: f1 (la app de hoy), r17 y r18 (las de la noche), v2 (`orilla_v2`), peq (`sueltos_pequenos`) y sus sumas.
"""
import functools
import importlib.util
import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
AQUI = Path(__file__).resolve().parent
P = AQUI.parent
REPO = P.parents[1]
sys.path[:0] = [str(AQUI), str(P / "r17-orillas"), str(P / "r18-trozos-sueltos"), str(P / "r16-generalizacion"),
                str(REPO / "backend"), str(REPO / "backend/src")]
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from pyproj import Transformer  # noqa: E402
from rasterio.features import rasterize  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402
from shapely.geometry import shape  # noqa: E402

import comun  # noqa: E402  R17: la cadena de F1 con ganchos y las carpetas de Sierra Oeste
import medir as m17  # noqa: E402  R17: los ganchos de la regla original
import regla as r18  # noqa: E402
import reglas_v2 as v2  # noqa: E402
from tests.acceptance import r09_ref  # noqa: E402
from tests.acceptance.cases import EMS, EMSR900  # noqa: E402
from tests.acceptance.ems import far_from_ems  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

VARIANTES = ("f1", "r17", "v2", "r18", "peq", "r17+r18", "v2+peq")
CASOS = ("png-lineal", "cb-por-defecto-jpg", "cb-por-defecto-60m")


def escena_de(carpeta, escala):
    ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
    scene = load([InputFile(q.name, q.read_bytes()) for q in (carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}")],
                 escala)
    dets = {}
    for d in comun.REGISTRY:
        dets[d.kind] = comun.check_requirements(d, scene) or d.detect(scene, comun.DetectionContext(detections=dict(dets)))
    return scene, dets


def variantes(scene, dets):
    fire, ba, esc = dets["active_fire"].mask, dets["burned_area"], scene.filter_scale_m

    def nivel(m):
        return np.where(m, np.where(ba.level > 0, ba.level, 2), 0).astype(ba.level.dtype)

    out = {"f1": ba.mask,
           "r17": comun.cadena(scene, fire, **m17.ganchos_orilla_de_agua()),
           "v2": comun.cadena(scene, fire, **v2.ganchos_orilla_v2()),
           "r18": r18.quitar_sueltos(ba.mask, ba.level, fire, esc).mask,
           "peq": v2.sueltos_pequenos(ba.mask, ba.level, fire, esc).mask}
    out["r17+r18"] = r18.quitar_sueltos(out["r17"], nivel(out["r17"]), fire, esc).mask
    out["v2+peq"] = v2.sueltos_pequenos(out["v2"], nivel(out["v2"]), fire, esc).mask
    return out


def medir(var, pxha, real=None, sobra=None):
    """Por variante: ha, ha añadidas frente a F1 y, si hay referencia, quemado real perdido (y su % de lo que F1
    ya acertaba) y sobrante quitado."""
    f1 = var["f1"]
    res = {}
    for k, m in var.items():
        r = dict(ha=m.sum() * pxha, anade_ha=(m & ~f1).sum() * pxha)
        if real is not None:
            perdido = (f1 & ~m & real).sum()
            r.update(real_perdido_ha=perdido * pxha, perdida_pct=perdido / max((f1 & real).sum(), 1) * 100)
        if sobra is not None:
            r.update(sobra_quitada_ha=(f1 & ~m & sobra).sum() * pxha, sobra_f1_ha=(f1 & sobra).sum() * pxha)
        res[k] = {a: round(float(b), 3) for a, b in r.items()}
    return res


@functools.cache
def _emsr900_geoms():
    """Todo el quemado de EMSR900 (unos 340 MB de JSON): se lee una vez."""
    return [shape(f["geometry"]) for prod in EMSR900 for path in sorted((EMS / prod).glob("*_observedEventA_v1.json"))
            for f in json.loads(path.read_text(encoding="utf-8"))["features"] if f.get("geometry")]


def _emsr900_real(T, crs, shp):
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    gs = [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for g in _emsr900_geoms()]
    return rasterize(gs, shp, transform=T, dtype="uint8").astype(bool)


def sierra():
    """Sierra Oeste, ya vista: real = quemado de cualquier producto de EMSR900; sobra = a > 100 m de todo EMSR900
    (como R05 y R17). El 16 jul es el control: su «real» es lo que arderá después, así que no se mide pérdida; se
    mide lo que se quita de El Barraco, que ardía ese día."""
    for fecha in ("16jul", "24jul", "26jul", "29jul", "2ago", "8ago"):
        for entrada in ("png-lineal", "jpg", "60m"):
            carpeta = comun.carpeta(fecha, entrada)
            for escala in ((60.0 if entrada == "60m" else 20.0), None):
                scene, dets = escena_de(carpeta, escala)
                var = variantes(scene, dets)
                T, crs, shp = r09_ref.case_grid(carpeta)
                pxha = abs(T.determinant) / 1e4
                sobra = far_from_ems(T, str(crs), shp)
                fila = dict(bateria="sierra", caso=fecha, formato=entrada, escala=escala or "sin")
                if fecha == "16jul":
                    to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
                    x, y = ~T * to.transform(-4.6134, 40.4439)
                    yy, xx = np.mgrid[:shp[0], :shp[1]]
                    barraco = np.hypot(xx - x, yy - y) * abs(T.a) <= 1500
                    fila["variantes"] = medir(var, pxha, real=barraco, sobra=sobra)
                else:
                    fila["variantes"] = medir(var, pxha, real=_emsr900_real(T, crs, shp) & scene.valid, sobra=sobra)
                yield fila


def r16():
    """Los 8 incendios de R16 (vistos en la revisión: Aragón y Trancoso dieron las variantes), con la verdad del
    dominio de EMS como la aceptación, y sus controles."""
    import incendios as inc
    spec = importlib.util.spec_from_file_location("medir_r16", P / "r16-generalizacion/medir.py")
    m16 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m16)
    for f in inc.INCENDIOS:
        if f["id"].startswith("sierra"):
            continue
        m16.ems_de(f)
        for dia in ("evento", "control"):
            for caso in CASOS:
                carpeta = inc.casos(f, dia) / caso
                if not carpeta.exists():
                    continue
                for escala in ((60.0 if "60m" in caso else 20.0), None):
                    scene, dets = escena_de(carpeta, escala)
                    var = variantes(scene, dets)
                    T = r09_ref.case_grid(carpeta)[0]
                    pxha = abs(T.determinant) / 1e4
                    fila = dict(bateria="r16", caso=f"{f['id']}:{dia}", formato=caso, escala=escala or "sin")
                    if dia == "evento":
                        t = r09_ref.ems_ground_truth(carpeta, f["productos"], scene.valid)
                        lejos = ndi.distance_transform_edt(~t["burned"]) > 2
                        fila["variantes"] = medir(var, pxha, real=t["burned"], sobra=t["domain"] & ~t["burned"] & lejos)
                    else:
                        fila["variantes"] = medir(var, pxha)
                    yield fila


def r22():
    """Las 15 trampas de R22, sin incendio (agosto y julio): todo lo marcado como quemado es sobrante."""
    base = REPO / "data/external/r22-trampas"
    for conjunto in ("casos", "casos-julio"):
        for sitio in sorted(p.name for p in (base / conjunto).iterdir() if p.is_dir()):
            for caso in CASOS:
                carpeta = base / conjunto / sitio / caso
                if not (carpeta / "caso.json").exists():
                    continue
                for escala in ((60.0 if "60m" in caso else 20.0), None):
                    scene, dets = escena_de(carpeta, escala)
                    var = variantes(scene, dets)
                    pxha = abs(r09_ref.case_grid(carpeta)[0].determinant) / 1e4
                    yield dict(bateria="r22", caso=f"{sitio}:{conjunto}", formato=caso, escala=escala or "sin",
                               variantes=medir(var, pxha))


if __name__ == "__main__":
    bateria, salida = sys.argv[1], Path(sys.argv[2])
    with salida.open("w") as fh:
        for fila in {"sierra": sierra, "r16": r16, "r22": r22}[bateria]():
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
            fh.flush()
            print(fila["caso"], fila["formato"], fila["escala"], flush=True)
