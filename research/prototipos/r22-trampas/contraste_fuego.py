"""Contraste de cada trozo de fuego activo con su entorno: el B12 máximo del trozo menos la mediana del B12 en un
anillo de 2 a 6 px a su alrededor (sin fuego). En los sitios trampa (todo el fuego es artefacto, salvo la antorcha
de Escombreras) y en Sierra Oeste y Tres Cantos (el fuego es real en un 99 %, sondeo del 14 oct).

Uso (desde backend/): uv run python ../research/prototipos/r22-trampas/contraste_fuego.py
Escribe data/external/r22-trampas/contraste_fuego.csv.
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


def contrastes(bandas, fuego, dentro=2, fuera=6):
    lab, n = ndi.label(fuego, b.OCHO)
    b12 = bandas["B12"]
    out = []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        s = tuple(slice(max(x.start - fuera, 0), x.stop + fuera) for x in sl)
        m = lab[s] == i
        anillo = ndi.binary_dilation(m, np.ones((2 * fuera + 1,) * 2)) & ~ndi.binary_dilation(m, np.ones((2 * dentro + 1,) * 2)) & ~fuego[s]
        fondo = float(np.median(b12[s][anillo])) if anillo.any() else 0.0
        out.append(dict(px=int(m.sum()), b12_max=float(b12[s][m].max()), fondo=fondo,
                        contraste=float(b12[s][m].max() - fondo), cociente=float(b12[s][m].max() / max(fondo, 1e-3))))
    return out


if __name__ == "__main__":
    filas = []
    fuentes = [(s, b.DATOS / "casos" / s, "trampa") for s in SITIOS]
    fuentes += [(k, v, "sierra") for k, v in {**verdad.SIERRA, **verdad.TRES_CANTOS}.items()]
    for nombre, carpeta, grupo in fuentes:
        for caso, escalas in b.CASOS.items():
            c = carpeta / caso
            if not c.exists():
                c = verdad.CASOS_SO / verdad.NOMBRE_SO.get(nombre, "") / caso
            if not c.exists():
                continue
            esc = escalas[-1]
            sc = load([InputFile(p.name, p.read_bytes()) for p in b.archivos_de(c)], esc)
            d = b.detectar(sc)
            for f in contrastes(sc.bands, d["active_fire"].mask):
                filas.append(dict(origen=nombre, grupo=grupo, caso=caso, **f))
        print(nombre, flush=True)
    with open(b.DATOS / "contraste_fuego.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
