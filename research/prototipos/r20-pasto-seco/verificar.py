"""R20: verificación de punta a punta de la regla recomendada (`regla.trozo_debil`).

Corre el análisis de cada caso, aplica la función pura a su máscara de área quemada y mide sobre píxeles,
sin pasar por la tabla: ha de error quitadas, ha de quemado de referencia perdidas, su %, el tiempo de la
regla y, en muestra (24 y 26 jul), IoU, CE y OE frente a EMS antes y después (r09_ref).

Uso, desde backend/: uv run python ../research/prototipos/r20-pasto-seco/verificar.py [escena…]
Escribe verificar.json junto al script (se fusiona con lo que ya hubiera).
"""

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import tabla
from regla import trozo_debil
from tests.acceptance import r09_ref
from wildfire.inputs import InputFile, load

OUT = HERE / "verificar.json"


def uno(escena, formato):
    folder = tabla.CASOS / escena / formato
    ext = "jpg" if formato.endswith("jpg") else "png"
    scale = tabla.FORMATOS[formato]
    t0 = time.perf_counter()
    scene = load([InputFile(p.name, p.read_bytes()) for p in (folder / f"true_color.{ext}", folder / f"swir.{ext}")],
                 scale)
    dets = tabla.detect(scene)
    t_an = time.perf_counter() - t0
    ba, fire = dets["burned_area"], dets["active_fire"].mask
    t1 = time.perf_counter()
    limpio, quitado = trozo_debil(ba.mask, fire, scene.bands)
    t_regla = time.perf_counter() - t1
    T, crs, shape = r09_ref.case_grid(folder)
    q, fp, ajeno = tabla.etiquetas(escena, folder, scene, T, crs, shape)
    px_ha = scale**2 / 1e4
    ha = lambda m: round(float(m.sum() * px_ha), 2)
    q_det = (q & ba.mask).sum()
    r = {"fp_ha": ha(fp & ba.mask), "fp_quitado_ha": ha(fp & quitado), "q_detectado_ha": ha(q & ba.mask),
         "q_perdido_ha": ha(q & quitado), "perdida_pct": round(100 * float((q & quitado).sum() / q_det), 3) if q_det else 0.0,
         "ajeno_quitado_ha": ha(ajeno & quitado), "quitado_ha": ha(quitado),
         "segundos_analisis": round(t_an, 2), "segundos_regla": round(t_regla, 3)}
    productos = tabla.ESCENAS[escena][2]
    if productos:
        t = r09_ref.ems_ground_truth(folder, productos, scene.valid)
        for nombre, m in (("antes", ba.mask), ("despues", limpio)):
            x = r09_ref.burned_area_metrics(m, t)
            r[nombre] = {k: round(float(x[k]), 4) for k in ("iou", "ce", "oe") if k in x}
    print(escena, formato, json.dumps(r), flush=True)
    return r


def main(escenas):
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    for e in escenas:
        for f in tabla.FORMATOS:
            res[f"{e}/{f}"] = uno(e, f)
            OUT.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:] or list(tabla.ESCENAS))
