"""R26: las reglas que quitan trozos, y la guarda de 500 m de `incremento.py`, en los 8 incendios de R16 (fuera de
muestra), con su verdad de EMS de la misma imagen. La tabla parcial de R24 dice que la parte «lejos» de R18 pierde
el 61 % en Trancoso: aquí se mira si la guarda de cercanía, que es un subconjunto de esa parte, cae igual.

Por caso: lo que pierde cada regla en % de lo que la cadena acierta de EMS (R05 §4 (b)) y el sobrante quitado.
La verdad, como `medir.py` de R16: `r09_ref` con las capas de EMS de cada activación (la última versión).

Uso: cd backend && uv run python ../research/prototipos/r26-revision/r16_guarda.py [id…] [-o x.jsonl]
"""

import argparse
import functools
import json
import re

import comun
import incremento
import r16_incendios as I
import r18_regla
import r19_regla
import r20_regla
import r22_reglas
import r25_regla_trozos_claros as r25
import shapely

from tests.acceptance import r09_ref
from wildfire.inputs import InputFile, load

I.DATOS = comun.EXT / "r16-generalizacion"
FORMATOS = {"png-lineal": 20.0, "cb-por-defecto": 20.0, "cb-por-defecto-jpg": 20.0, "cb-por-defecto-60m": 60.0}


@functools.cache
def _capa(base, product, layer):
    """`_capa` de R16: la última versión de cada capa, simplificada a 2 m."""
    fs = sorted(
        (base / product).rglob(f"*_{layer}_v*.json"), key=lambda p: int(re.search(r"_v(\d+)\.json$", p.name).group(1))
    )
    feats = [x for x in (json.loads(fs[-1].read_text())["features"] if fs else []) if x.get("geometry")]
    geoms = [shapely.geometry.shape(x["geometry"]) for x in feats]
    if layer != "observedEventP":
        geoms = [g.simplify(1.8e-5, preserve_topology=True) for g in geoms]
    return geoms, [x["properties"] for x in feats]


def caso(f, formato, escala):
    carpeta = I.casos(f, "evento") / formato
    imgs = [next(carpeta.glob(f"{n}.*")) for n in ("true_color", "swir")]
    scene = load([InputFile(p.name, p.read_bytes()) for p in imgs], escala)
    dets = {}
    for d in comun.REGISTRY:
        dets[d.kind] = comun.check_requirements(d, scene) or d.detect(
            scene, comun.DetectionContext(detections=dict(dets))
        )
    base_ems = I.DATOS / "ems" / f["ems"]
    r09_ref.ems_layer = lambda p, layer: _capa(base_ems, p, layer)
    t = r09_ref.ems_ground_truth(carpeta, f["productos"], scene.valid)
    T, _, _ = r09_ref.case_grid(carpeta)
    px_ha = abs(T.determinant) / 1e4
    d, fire = dets["burned_area"], dets["active_fire"].mask
    base, level, e = d.mask, d.level, scene.filter_scale_m
    ref = t["burned"] & t["domain"]
    acierto = max(int((base & ref).sum()), 1)
    sobra = base & t["domain"] & ~ref
    b = scene.bands
    q = {
        "r18": r18_regla.quitar_sueltos(base, level, fire, e).quitado,
        "r18_solo_lejos": r18_regla.quitar_sueltos(base, level, fire, e, min_ha=0.0).quitado,
        "r18_solo_pequenos": r18_regla.quitar_sueltos(base, level, fire, e, lejos_m=float("inf")).quitado,
        "r19": r19_regla.trozos_viejos(base, b["B8A"], b["B12"]),
        "r20": r20_regla.trozo_debil(base, fire, b)[1],
        "r22": base & ~r22_reglas.trozo_sin_carbon_semilla_cerca(b, scene.valid, e, fire, base)[1],
        "r25": base & ~r25.trozos_claros(scene, dets),
    }
    q17 = comun.cadena(scene, fire, **comun.ganchos_r17())
    q["r17"] = base & ~q17  # lo que añade (si añade) no cuenta aquí
    g500 = incremento.lejos_de_probable(base, level, fire, e, 500.0)
    for n in ("r19", "r20", "r22", "r25"):
        q[f"{n}_guarda_500m"] = q[n] & g500
    q["r19_r22_guarda_500m"] = q["r19_guarda_500m"] | q["r22_guarda_500m"]
    q["r18_pequenos+tres_guarda_500m"] = (
        q["r18_solo_pequenos"] | q["r19_guarda_500m"] | q["r20_guarda_500m"] | q["r22_guarda_500m"]
    )
    fila = {
        "id": f["id"],
        "formato": formato,
        "escala": escala,
        "iou": round(r09_ref.burned_area_metrics(base, t)["iou"], 3),
        "acierto_ha": round(acierto * px_ha, 1),
        "sobra_ha": round(float(sobra.sum()) * px_ha, 1),
        "fuego_px": int(fire.sum()),
        "probable_px": int((level == 3).sum()),
    }
    for n, m in q.items():
        fila[n] = {
            "pct": round(100 * float((m & ref).sum()) / acierto, 3),
            "ref_ha": round(float((m & ref).sum()) * px_ha, 1),
            "sobra_ha": round(float((m & sobra).sum()) * px_ha, 1),
        }
    return fila


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*")
    ap.add_argument("-o", default="r16_guarda.jsonl")
    a = ap.parse_args()
    for f in I.INCENDIOS:
        if f.get("en_muestra") or (a.ids and f["id"] not in a.ids):
            continue
        for formato, res in FORMATOS.items():
            for escala in (None, res):
                if formato.endswith("60m") and escala is None:
                    continue  # sin escala supone 60 m: lo mismo
                fila = caso(f, formato, escala)
                with (comun.SALIDA / a.o).open("a") as out:
                    out.write(json.dumps(fila, ensure_ascii=False) + "\n")
                print(
                    json.dumps(
                        {k: (v["pct"] if isinstance(v, dict) else v) for k, v in fila.items()}, ensure_ascii=False
                    ),
                    flush=True,
                )
