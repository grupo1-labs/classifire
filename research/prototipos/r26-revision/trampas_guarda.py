"""R26: en las trampas sin incendio de R22 (agosto y julio), ¿cuánto quitan R19 y R22 enteras y con la guarda de 500 m?
Sin incendio todo lo marcado es falso positivo; la guarda solo deja actuar lejos de un trozo «probable», y si la
escena no tiene ninguno no actúa (como la parte «lejos» de R18).

Uso: cd backend && uv run python ../research/prototipos/r26-revision/trampas_guarda.py [-o x.jsonl]
"""

import argparse
import json

import comun
import incremento
import r19_regla
import r22_reglas

from wildfire.inputs import InputFile, load

TRAMPAS = comun.EXT / "r22-trampas"
FORMATOS = {"png-lineal": 20.0, "cb-por-defecto-jpg": 20.0, "cb-por-defecto-60m": 60.0}


def caso(carpeta, escala):
    imgs = [next(carpeta.glob(f"{n}.*")) for n in ("true_color", "swir")]
    scene = load([InputFile(p.name, p.read_bytes()) for p in imgs], escala)
    dets = {}
    for d in comun.REGISTRY:
        dets[d.kind] = comun.check_requirements(d, scene) or d.detect(
            scene, comun.DetectionContext(detections=dict(dets))
        )
    d, fire = dets["burned_area"], dets["active_fire"].mask
    base, level, e, b = d.mask, d.level, scene.filter_scale_m, scene.bands
    px_ha = (scene.filter_scale_m if scene.scale_m else escala) ** 2 / 1e4
    g = incremento.lejos_de_probable(base, level, fire, e, 500.0)
    q19 = r19_regla.trozos_viejos(base, b["B8A"], b["B12"])
    q22 = base & ~r22_reglas.trozo_sin_carbon_semilla_cerca(b, scene.valid, e, fire, base)[1]
    ha = lambda m: round(float(m.sum()) * px_ha, 1)  # noqa: E731
    return {
        "base_ha": ha(base),
        "probable_px": int((level == 3).sum()),
        "r19": ha(q19),
        "r22": ha(q22),
        "r19_r22": ha(q19 | q22),
        "r19_r22_guarda_500m": ha((q19 | q22) & g),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", default="trampas_guarda.jsonl")
    a = ap.parse_args()
    for conjunto in ("casos", "casos-julio"):
        for sitio in sorted(p.name for p in (TRAMPAS / conjunto).iterdir() if p.is_dir()):
            for formato, escala in FORMATOS.items():
                carpeta = TRAMPAS / conjunto / sitio / formato
                if not carpeta.exists():
                    continue
                fila = {"conjunto": conjunto, "sitio": sitio, "formato": formato} | caso(carpeta, escala)
                with (comun.SALIDA / a.o).open("a") as f:
                    f.write(json.dumps(fila, ensure_ascii=False) + "\n")
                print(json.dumps(fila, ensure_ascii=False), flush=True)
