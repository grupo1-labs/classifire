"""R19: miniatura de la cicatriz vieja (Las Navas 2025) junto al quemado fresco (El Barraco 2026), 16 jul.

Uso (desde backend/): uv run python ../research/prototipos/r19-cicatriz-vieja/miniatura.py
Escribe cicatriz-vs-fresco-16jul.png en esta carpeta: arriba True Color, abajo SWIR (B12-B8A-B04), con el
contorno del área quemada final de la cadena de F1.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from datos import CASOS, OUT

CASO = CASOS / "sierra-oeste-2026-07-16" / "png-lineal"
RECORTES = {"Las Navas 2025 (vieja)": (365, 2655), "El Barraco 2026 (fresco)": (830, 1490)}  # centro (fila, col)
LADO, ZOOM = 110, 2


def main():
    d = np.load(OUT / "pix" / "sierra-oeste-2026-07-16__png-lineal.npz")
    H, W = (int(x) for x in d["shape"])
    q = np.zeros((H, W), bool)
    q[d["r"][d["final"]], d["c"][d["final"]]] = True
    borde = q & ~ndi.binary_erosion(q)
    imgs = {k: np.asarray(Image.open(CASO / f"{k}.png").convert("RGB")) for k in ("true_color", "swir")}
    cols = []
    for nombre, (r, c) in RECORTES.items():
        filas = []
        for k in ("true_color", "swir"):
            a = imgs[k][r - LADO // 2:r + LADO // 2, c - LADO // 2:c + LADO // 2].copy()
            a[borde[r - LADO // 2:r + LADO // 2, c - LADO // 2:c + LADO // 2]] = (255, 255, 0)
            filas.append(Image.fromarray(a).resize((LADO * ZOOM, LADO * ZOOM), Image.NEAREST))
        col = Image.new("RGB", (LADO * ZOOM, 2 * LADO * ZOOM + 18), "white")
        ImageDraw.Draw(col).text((4, 3), nombre, fill="black")
        col.paste(filas[0], (0, 18))
        col.paste(filas[1], (0, 18 + LADO * ZOOM))
        cols.append(col)
    out = Image.new("RGB", (sum(c.width for c in cols) + 6 * (len(cols) - 1), cols[0].height), "white")
    x = 0
    for c in cols:
        out.paste(c, (x, 0))
        x += c.width + 6
    out.save(AQUI / "cicatriz-vs-fresco-16jul.png", optimize=True)


if __name__ == "__main__":
    main()
