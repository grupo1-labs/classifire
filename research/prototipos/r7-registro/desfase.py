# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "opencv-python-headless>=4.10", "rasterio>=1.4"]
# ///
"""Desfase geométrico real entre fechas de una misma rejilla: SIFT a resolución completa sobre una
banda nativa de 20 m (B8A) y otra de 10 m remuestreada (B04), afín con umbral de 1 px.

Uso (desde la raíz del repo):
    uv run research/prototipos/r7-registro/desfase.py data/external/sentinel2/sierra-oeste-2026 2026-07-16_S2A

Imprime, para cada fecha, cuánto hay que mover sus píxeles para que caigan sobre la referencia.
"""

import sys
from pathlib import Path

import numpy as np
import rasterio

import registro as R


def banda(escena, nombre):
    with rasterio.open(escena / "bandas.tif") as src:
        b = src.read(list(src.descriptions).index(nombre) + 1).astype(np.float32)
    return R.gris(np.repeat(np.clip(b / 10000 * 2.5 * 255, 0, 255)[..., None], 3, axis=-1))


def main():
    carpeta, ref = Path(sys.argv[1]), sys.argv[2]
    m = R.sift(40000, 40000)
    print("| Banda | Fecha | Inliers | dx (px) | dy (px) | Desfase (m) |\n|---|---|---|---|---|---|")
    for nombre in ("B8A", "B04"):
        r = banda(carpeta / ref, nombre)
        rr = m.extraer(r, referencia=True)
        for escena in sorted(p for p in carpeta.iterdir() if p.name != ref):
            reg = R.registrar(m, banda(escena, nombre), r, rr, lado=10_000, lado_ref=10_000, umbral=1.0)
            dx, dy = reg.H[0, 2], reg.H[1, 2]
            print(f"| {nombre} | {escena.name} | {reg.inliers} | {dx:+.2f} | {dy:+.2f} | {20 * np.hypot(dx, dy):.1f} |")


if __name__ == "__main__":
    main()
