"""R28: lo que la semilla nueva de lineal mueve en el área quemada, que usa el fuego activo de ancla.

Pasa la cadena de F1 (fuego activo, área quemada y humo, con `DetectionContext` como el registro) con el
fuego de hoy (`base`) y con el de R28 (`lin20h`: la semilla del 255 con B8A ≤ 0,20 en lineal, y sus trozos
nuevos solo con humo de F1 a la distancia de asociación del humo). Mide el área quemada:
- el día del incendio, frente a EMS: IoU, CE, OE y error de área (`r09_ref`);
- en los controles y en las trampas de R22, las ha marcadas.

Solo `png-lineal` y `jpg`: en los demás renders la variante no cambia nada.

Uso, desde backend/:  uv run python ../research/prototipos/r28-fuego/medir_cadena.py [-o salida.json]
"""

import argparse
import dataclasses
import json
import sys
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import fuego  # noqa: E402
import medir_fuego as m  # noqa: E402
from incendios import INCENDIOS, casos  # noqa: E402
from wildfire.core.detectors import BurnedArea, DetectionContext  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

CASOS = ("png-lineal", "jpg")


def cadena(scene, variante):
    """Fuego y área quemada como el registro, con el fuego de hoy o el de R28."""
    fire_det = m.af.ActiveFire().detect(scene, DetectionContext(detections={}))
    if variante == "lin20h":
        with m.variante(0.20):
            nuevo = m.af.ActiveFire().detect(scene, DetectionContext(detections={}))
        humo, radio = m.humo_y_radio(scene)
        mask = fuego.con_humo(nuevo.mask, fire_det.mask, humo, radio)
        # Los motivos solo pueden marcar lo detectado; la intensidad no la lee el área quemada.
        fire_det = dataclasses.replace(nuevo, mask=mask, level=np.where(mask, nuevo.level, 0).astype(np.uint8),
                                       reason_masks={k: v & mask for k, v in nuevo.reason_masks.items()},
                                       intensity=None)
    burned = BurnedArea().detect(scene, DetectionContext(detections={"active_fire": fire_det}))
    return fire_det.mask & scene.valid, burned.mask & scene.has_image


def filas_de(grupo, sitio, dia, carpeta, f):
    out = []
    for escala in (None, 20.0):
        scene = load([InputFile(p.name, p.read_bytes()) for p in m.archivos(carpeta)], escala)
        if not (scene.swir_render and scene.swir_render.name == "linear"):
            continue
        T, crs, shape = m.r09_ref.case_grid(carpeta)
        px_ha = abs(T.determinant) / 1e4
        t = m.r09_ref.ems_ground_truth(carpeta, f["productos"], scene.valid) if (f and dia == "evento") else None
        for variante in ("base", "lin20h"):
            fire, burned = cadena(scene, variante)
            fila = dict(grupo=grupo, sitio=sitio, dia=dia, caso=carpeta.name, escala=escala, variante=variante,
                        fuego_px=int(fire.sum()), quemado_ha=round(int(burned.sum()) * px_ha, 2))
            if t is not None:
                mt = m.r09_ref.burned_area_metrics(burned, t)
                fila.update({k: (None if v != v else round(float(v), 4)) for k, v in mt.items()})
            out.append(fila)
        b, v = out[-2], out[-1]
        print(f"{grupo:4} {sitio:20} {dia:7} {carpeta.name:11} {str(escala):5} quemado {b['quemado_ha']:9.1f} → "
              f"{v['quemado_ha']:9.1f} ha  IoU {b.get('iou')} → {v.get('iou')}", flush=True)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--grupos", default="r16,r22")
    p.add_argument("-o", type=Path, default=m.REPO / "data/external/r28-fuego/medir_cadena.json")
    a = p.parse_args()
    filas = []
    if "r16" in a.grupos:
        for f in INCENDIOS:
            m.apuntar_ems(f)
            for dia in ("evento", "control"):
                for caso in CASOS:
                    c = casos(f, dia) / caso
                    if c.exists():
                        filas += filas_de("so" if "escenas_dir" in f else "r16", f["id"], dia, c, f)
            a.o.write_text(json.dumps(filas, indent=1, ensure_ascii=False))
    if "r22" in a.grupos:
        for conjunto, dia in (("casos", "agosto"), ("casos-julio", "julio")):
            for sitio in sorted(x.name for x in (m.R22 / conjunto).iterdir()):
                for caso in CASOS:
                    c = m.R22 / conjunto / sitio / caso
                    if c.exists():
                        filas += filas_de("r22", sitio, dia, c, None)
    a.o.write_text(json.dumps(filas, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
