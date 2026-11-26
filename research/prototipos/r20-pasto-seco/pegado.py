"""R20: un vistazo al error pegado al incendio, el que no alcanza una decisión por trozo (§3 del entregable).

Para los píxeles «posible» de los trozos que no quita `trozo_debil`, mide su distancia al píxel «probable» más
cercano y cuenta, por tramos, cuánto error y cuánto quemado de referencia hay. Responde a: ¿quitar el «posible»
lejos de todo «probable» ganaría más de lo que pierde? Es exploración, no una regla validada.

Uso, desde backend/: uv run python ../research/prototipos/r20-pasto-seco/pegado.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tabla
from regla import trozo_debil
from scipy import ndimage as ndi
from tests.acceptance import r09_ref
from wildfire.inputs import InputFile, load

TRAMOS_M = (40, 60, 100, 200, 400)
CASOS = (("so-0724", "png-lineal"), ("so-0726", "png-lineal"), ("so-0802", "png-lineal"), ("so-0808", "png-lineal"),
         ("tc-0813", "png-lineal"), ("so-0726", "jpg"))


def uno(escena, formato):
    folder = tabla.CASOS / escena / formato
    ext = "jpg" if formato.endswith("jpg") else "png"
    scale = tabla.FORMATOS[formato]
    scene = load([InputFile(p.name, p.read_bytes()) for p in (folder / f"true_color.{ext}", folder / f"swir.{ext}")],
                 scale)
    dets = tabla.detect(scene)
    ba, fire = dets["burned_area"], dets["active_fire"].mask
    limpio, _ = trozo_debil(ba.mask, fire, scene.bands)
    T, crs, shape = r09_ref.case_grid(folder)
    q, fp, _ = tabla.etiquetas(escena, folder, scene, T, crs, shape)
    px_ha = scale**2 / 1e4
    probable = limpio & (ba.level == 3)
    posible = limpio & ~probable
    d = ndi.distance_transform_edt(~probable) * scale
    q_det = (q & ba.mask).sum()
    out = {"error_que_queda_ha": round(float((fp & limpio).sum() * px_ha), 1),
           "error_posible_ha": round(float((fp & posible).sum() * px_ha), 1)}
    for m in TRAMOS_M:
        lejos = posible & (d > m)
        out[f"posible_a_mas_de_{m}m"] = {"error_ha": round(float((fp & lejos).sum() * px_ha), 1),
                                         "quemado_ha": round(float((q & lejos).sum() * px_ha), 1),
                                         "perdida_pct": round(100 * float((q & lejos).sum() / q_det), 2) if q_det else 0}
    print(escena, formato, json.dumps(out), flush=True)
    return out


if __name__ == "__main__":
    res = {f"{e}/{f}": uno(e, f) for e, f in CASOS}
    (HERE / "pegado.json").write_text(json.dumps(res, indent=1))
