"""R20: la regla en las tres exportaciones reales de Copernicus Browser del 24 jul (data/cb-exportaciones/), sin
escala, como llegarían el jueves. Mide lo mismo que verificar.py, y además lo que quita con las bandas
rellenadas bajo lo dibujado encima (las que usa la cadena, `burned_area._fill_overlay`) en vez de
`scene.bands`.

Uso, desde backend/: uv run python ../research/prototipos/r20-pasto-seco/exportaciones.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import tabla
from regla import trozo_debil
from tests.acceptance import r09_ref
from wildfire.core.detectors.burned_area import _fill_overlay
from wildfire.inputs import InputFile, load

EXPORTS = tabla.REPO / "data/cb-exportaciones/2026-07-24"


def uno(nombre):
    folder = EXPORTS / nombre
    ext = "jpg" if nombre.endswith("jpg") else "png"
    scene = load([InputFile(p.name, p.read_bytes()) for p in (folder / f"true_color.{ext}", folder / f"swir.{ext}")])
    dets = tabla.detect(scene)
    ba, fire = dets["burned_area"], dets["active_fire"].mask
    T, crs, shape = r09_ref.case_grid(folder)
    q, fp, ajeno = tabla.etiquetas("so-0724", folder, scene, T, crs, shape)
    px_ha = abs(T.a * T.e - T.b * T.d) / 1e4
    ha = lambda m: round(float(m.sum() * px_ha), 2)
    _, (b04, b8a, b12) = _fill_overlay(scene)
    r = {"fp_ha": ha(fp & ba.mask), "q_detectado_ha": ha(q & ba.mask), "overlay_px": int(scene.overlay.sum())
         if scene.overlay is not None else 0}
    for variante, bands in (("scene_bands", scene.bands), ("rellenadas", {"B8A": b8a, "B12": b12})):
        limpio, quitado = trozo_debil(ba.mask, fire, bands)
        q_det = (q & ba.mask).sum()
        r[variante] = {"fp_quitado_ha": ha(fp & quitado), "q_perdido_ha": ha(q & quitado),
                       "perdida_pct": round(100 * float((q & quitado).sum() / q_det), 3),
                       "ajeno_quitado_ha": ha(ajeno & quitado), "quitado_ha": ha(quitado)}
        t = r09_ref.ems_ground_truth(folder, ("AOI03_DEL_M0",), scene.valid)
        for etiqueta, m in (("antes", ba.mask), ("despues", limpio)):
            x = r09_ref.burned_area_metrics(m, t)
            r[variante][etiqueta] = {k: round(float(x[k]), 4) for k in ("iou", "ce", "oe")}
    print(nombre, json.dumps(r), flush=True)
    return r


if __name__ == "__main__":
    res = {n: uno(n) for n in ("analitica-png", "basica-png", "basica-jpg")}
    (HERE / "exportaciones.json").write_text(json.dumps(res, indent=1))
