"""Rasgos por trozo de lo que marca el área quemada: en los sitios trampa (todo es falso positivo, salvo las
cicatrices de EFFIS) y en Sierra Oeste (verdad: el quemado de EMSR900 de cualquier fecha).

Uso (desde backend/): uv run python ../research/prototipos/r22-trampas/rasgos.py
Escribe data/external/r22-trampas/rasgos.csv.
"""
import csv
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bateria as b  # noqa: E402
import verdad  # noqa: E402
from sitios import SITIOS  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402


def rasgos_trozos(scene, quemado, etiqueta_px=None):
    """Por trozo (8-vecindad) de `quemado`: tamaño, fracción probable, medianas de B04, B8A, BAI, rojez y brillo,
    NBR mínimo y, si se da `etiqueta_px`, la fracción de sus píxeles en ella (verdad)."""
    r = scene.bands
    s = r["B8A"] + r["B12"]
    nbr = np.divide(r["B8A"] - r["B12"], s, out=np.zeros_like(s), where=s > 0)
    bai = 1 / np.maximum((0.1 - r["B04"]) ** 2 + (0.06 - r["B8A"]) ** 2, 1e-6)
    v = (r["B02"] + r["B03"] + r["B04"]) / 3
    rojez = np.divide(r["B04"] - r["B02"], r["B04"] + r["B02"], out=np.zeros_like(v), where=(r["B04"] + r["B02"]) > 0)
    lab, n = ndi.label(quemado, b.OCHO)
    out = []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        m = lab[sl] == i
        g = lambda a: a[sl][m]  # noqa: E731
        f = dict(px=int(m.sum()), prob=float(np.mean(g(nbr) < -0.25)), nbr_min=float(g(nbr).min()),
                 nbr_med=float(np.median(g(nbr))), b04=float(np.median(g(r["B04"]))), b8a=float(np.median(g(r["B8A"]))),
                 b12=float(np.median(g(r["B12"]))), bai=float(np.median(g(bai))), v=float(np.median(g(v))),
                 rojez=float(np.median(g(rojez))), bai_p90=float(np.percentile(g(bai), 90)),
                 b8a_p10=float(np.percentile(g(r["B8A"]), 10)))
        if etiqueta_px is not None:
            f["verdad"] = float(np.mean(etiqueta_px[sl][m]))
        out.append(f)
    return out


def escena(carpeta, escala):
    archivos = b.archivos_de(carpeta)
    return load([InputFile(p.name, p.read_bytes()) for p in archivos], escala)


if __name__ == "__main__":
    filas = []
    for sitio in SITIOS:
        c = b.DATOS / "casos" / sitio / "png-lineal"
        sc = escena(c, 20.0)
        q = b.detectar(sc)["burned_area"].mask
        cic = verdad.effis_en_malla(sitio, *b.r09_ref.case_grid(c))
        for f in rasgos_trozos(sc, q, cic):
            filas.append(dict(origen=sitio, grupo="trampa", **f))
        print(sitio, flush=True)
    for nombre, carpeta in {**verdad.SIERRA, **verdad.TRES_CANTOS}.items():
        c = carpeta / "png-lineal"
        sc = escena(c, 20.0)
        q = b.detectar(sc)["burned_area"].mask
        ems = verdad.effis_tc(c) if nombre.startswith("tc") else verdad.ems_cualquiera(c)
        for f in rasgos_trozos(sc, q, ems):
            filas.append(dict(origen=nombre, grupo="sierra", **f))
        print(nombre, flush=True)
    with open(b.DATOS / "rasgos.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[-1]) )
        w.writeheader()
        w.writerows(filas)
