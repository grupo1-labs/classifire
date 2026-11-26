# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "pillow>=10", "scipy"]
# ///
"""Diagnóstico de R01: de dónde sale la pérdida de la regla de fuego con la SWIR de
Copernicus Browser (hcv), si ayuda tratar el B12 saturado como semilla, y qué parte del
daño del JPEG viene del submuestreo de color.

Uso (desde la raíz del repo):
    uv run research/prototipos/r1-render/diagnostico.py data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A
"""

import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

import render
from experimento import _cociente_fuego, comparar_mascaras, leer_bandas, nbr, regla_fuego


def regla_fuego_con_saturados(r12, r8a, b12_saturado):
    """La regla del benchmark, pero un B12 en 255 (ρ12 ≥ 0,79, solo se sabe la cota) es semilla."""
    q, validos = _cociente_fuego(r12, r8a)
    semillas = (((r12 >= 0.35) & (q >= 4)) | b12_saturado) & validos
    candidatos = (((r12 >= 0.25) & (q >= 2)) | b12_saturado) & validos
    fuego = ndimage.binary_dilation(semillas, iterations=2, mask=candidatos) | semillas
    etiquetas, n = ndimage.label(fuego, structure=np.ones((3, 3)))
    tamanos = ndimage.sum(fuego, etiquetas, range(1, n + 1))
    return np.isin(etiquetas, 1 + np.flatnonzero(tamanos >= 2))


def jpeg(rgb, **opciones):
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, "JPEG", **opciones)
    return np.asarray(Image.open(buf).convert("RGB"))


def main():
    for escena in map(Path, sys.argv[1:]):
        refl, validos = leer_bandas(escena / "bandas.tif")
        r12, r8a = refl["B12"], refl["B8A"]
        fuego = regla_fuego(r12, r8a)
        nbr_b = nbr(r8a, r12)
        swir = render.a_8bit(render.hcv(np.stack([r12, r8a, refl["B04"]], axis=-1)))
        techo = render.inv_hcv(np.array([255]))[0][0]

        def medir(nombre, e12, e8a, mascara=None):
            f = comparar_mascaras(regla_fuego(e12, e8a) if mascara is None else mascara, fuego, validos)
            iou = "—" if f["iou"] is None else f"{f['iou']:.3f}"
            diferencia = np.abs(nbr(e8a, e12) - nbr_b)
            muestra = diferencia[validos & np.isfinite(diferencia)]
            mae = f"{muestra.mean():.4f}" if muestra.size else "—"
            print(f"| {escena.name} | {nombre} | {f['px_bandas']}/{f['px_png']} | {iou} | "
                  f"{mae} |")

        medir(f"bandas con techo {techo:.3f} (solo saturación)", np.minimum(r12, techo), np.minimum(r8a, techo))
        est = render.inv_hcv(swir)[0]
        medir("PNG hcv (saturación + cuantización)", est[..., 0], est[..., 1])
        medir("PNG hcv, B12 = 255 cuenta como semilla", est[..., 0], est[..., 1],
              regla_fuego_con_saturados(est[..., 0], est[..., 1], swir[..., 0] == 255))
        for nombre, opciones in (("JPEG 90, 4:2:0 (por defecto)", {"quality": 90}),
                                 ("JPEG 90, 4:4:4 (sin submuestreo)", {"quality": 90, "subsampling": 0}),
                                 ("JPEG 95, 4:4:4", {"quality": 95, "subsampling": 0})):
            est = render.inv_hcv(jpeg(swir, **opciones))[0]
            medir(nombre, est[..., 0], est[..., 1])


if __name__ == "__main__":
    print("| escena | variante | fuego px bandas/estimado | fuego IoU | NBR MAE |")
    print("|---|---|---|---|---|")
    main()
