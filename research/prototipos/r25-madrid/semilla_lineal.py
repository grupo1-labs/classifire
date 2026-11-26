"""Sondeo: el fuego activo con la SWIR en render lineal. Hoy un B12 en 255 no siembra en lineal (su tope es
ρ ≥ 0,4); en La Mierla el 21 jul las llamas saturan B12 sobre un fondo con B8A de 0,1–0,3 y el cociente no llega
a 4. ¿Qué pasaría si el 255 sembrase en lineal como en CB por defecto (`semilla_255_b8a`, B8A ≤ 0,30)?

Dos variantes, sobre png-lineal a 20 m:
- `255`: los trozos (≥ 2 px, 8-vecindad) de B12 saturado con B8A ≤ 0,30 que no tocan el fuego de hoy;
- `255_junto_a_probable`: solo los que tienen, en un anillo de 2 px alrededor y fuera del 255, al menos 3 px con
  NBR < −0,25 (área quemada probable). Idea: una llama está en el borde de lo que acaba de arder; un tejado no.

Solo cuenta semillas, sin el crecimiento ni el destello. Escenas: las de R25 (con las llamas de EMS de La Mierla y
Brieva), Sierra Oeste (16, 24 y 26 jul en muestra; 29 jul, 2 y 8 ago fuera) y Tres Cantos (13 ago 2025).

Uso (desde backend/): uv run python ../research/prototipos/r25-madrid/semilla_lineal.py
Antes, los casos de Sierra Oeste fuera de muestra (desde la raíz del repo):
    for f in 2026-07-29_S2B 2026-08-02_S2A 2026-08-08_S2B; do uv run scripts/generar_casos.py \
      data/external/sentinel2/sierra-oeste-2026/$f data/external/r25-madrid/sierra-oeste-casos/$f; done
"""

import json
import warnings

import numpy as np
from scipy import ndimage as ndi

import bateria as b
from comun import AQUI, DATOS, REPO, incendios
from tests.acceptance import r09_ref
from tests.acceptance.ems import far_from_ems
from wildfire.inputs import InputFile, load

warnings.filterwarnings("ignore")
B8A_MAX = 0.30  # el de `semilla_255_b8a` (R05)
PROBABLE_NBR, ANILLO_PX, ANILLO_MIN_PX = -0.25, 2, 3
CASOS = REPO / "data/external/casos"
SIERRA = [  # (nombre, carpeta png-lineal, productos de EMS de la misma adquisición, en muestra)
    ("sierra-oeste/2026-07-16", CASOS / "sierra-oeste-2026-07-16/png-lineal", (), True),
    ("sierra-oeste/2026-07-24", CASOS / "sierra-oeste-2026-07-24/png-lineal", ("AOI03_DEL_M0",), True),
    ("sierra-oeste/2026-07-26", CASOS / "sierra-oeste-2026-07-26_S2B/png-lineal",
     ("AOI02_DEL_M2", "AOI03_DEL_M2"), True),
    *[(f"sierra-oeste/{f[:10]}", DATOS / f"sierra-oeste-casos/{f}/png-lineal", (), False)
      for f in ("2026-07-29_S2B", "2026-08-02_S2A", "2026-08-08_S2B")],
    ("tres-cantos/2025-08-13", CASOS / "tres-cantos-2025-08-13/png-lineal", (), False),
]


def semillas(scene, hoy):
    """Las dos variantes: máscaras de semillas nuevas (que no tocan el fuego de hoy)."""
    sat = scene.clipped["B12"] & (scene.bands["B8A"] <= B8A_MAX) & scene.valid
    lab, n = ndi.label(sat, b.EIGHT)
    tam = np.bincount(lab.ravel(), minlength=n + 1)
    toca = np.zeros(n + 1, bool)
    toca[np.unique(lab[hoy & sat])] = True
    nuevo = (tam >= 2) & ~toca
    nuevo[0] = False
    b8a, b12 = scene.bands["B8A"], scene.bands["B12"]
    total = b8a + b12
    nbr = np.divide(b8a - b12, total, out=np.zeros_like(total), where=total > 0)
    probable = (nbr < PROBABLE_NBR) & scene.valid & ~sat
    # Por trozo, los píxeles probables de su anillo: se dilata cada trozo con su etiqueta (máximo de etiquetas)
    dil = ndi.grey_dilation(lab, footprint=np.ones((2 * ANILLO_PX + 1,) * 2, bool))
    anillo = np.bincount(dil[probable & (lab == 0)], minlength=n + 1)
    junto = nuevo & (anillo >= ANILLO_MIN_PX)
    return {"255": nuevo[lab], "255_junto_a_probable": junto[lab]}


def medir(nombre, papel, hoy_mask, scene, ref, lejos, ems_t):
    fila = {"escena": nombre, "papel": papel, "fuego_hoy_px": int(hoy_mask.sum())}
    for var, s in semillas(scene, hoy_mask).items():
        fila[var] = {"px": int(s.sum()), "trozos": int(ndi.label(s, b.EIGHT)[1]),
                     "en_referencia_px": int((s & ref).sum()), "lejos_px": int((s & lejos).sum())}
        if ems_t is not None and len(ems_t["flames_px"]):
            for etiqueta, m in (("hoy", hoy_mask), ("con", hoy_mask | s)):
                h = r09_ref.hotspot_metrics(m, ems_t, radii=(40,))
                fila[var][f"llamas_ems_{etiqueta}"] = f"{round(h[40]['recall'] * h['n_ref'])}/{h['n_ref']}"
    print(fila, flush=True)
    return fila


def main():
    out = []
    for inc in incendios():
        for esc in inc["escenas"]:
            car = DATOS / inc["id"] / "casos" / esc["fecha"] / "png-lineal"
            scene = load([InputFile(f.name, f.read_bytes()) for f in (car / "true_color.png", car / "swir.png")], 20.0)
            hoy = b.detectar(scene)["active_fire"].mask
            v = b.vista(inc, esc, car, scene.valid)
            lejos = ~v["borde"] & ~v["ref"] & v["dominio"]
            out.append(medir(f"{inc['id']}/{esc['fecha']}", esc["papel"], hoy, scene, v["ref"], lejos, v["ems_t"]))
    for nombre, car, productos, en_muestra in SIERRA:
        if not car.exists():
            print(f"falta {car}", flush=True)
            continue
        scene = load([InputFile(f.name, f.read_bytes()) for f in (car / "true_color.png", car / "swir.png")], 20.0)
        hoy = b.detectar(scene)["active_fire"].mask
        T, crs, forma = r09_ref.case_grid(car)
        lejos = far_from_ems(T, str(crs), forma) & scene.valid if "sierra" in nombre else scene.valid.copy()
        r09_ref.EMS = REPO / "data/external/ems-emsr900"  # b.vista lo cambia para La Mierla
        ems_t = r09_ref.ems_ground_truth(car, list(productos), scene.valid) if productos else None
        ref = ems_t["burned"] if ems_t else np.zeros(forma, bool)
        papel = "en muestra" if en_muestra else "fuera de muestra"
        out.append(medir(nombre, papel, hoy, scene, ref, lejos, ems_t))
    (AQUI / "resultados_semilla_lineal.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
