# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10.1", "scikit-image", "shapely>=2", "pyproj"]
# ///
"""Figuras de R02: situación de la zona común y frentes de las dos pasadas superpuestos por zonas.

Uso (desde la raíz del repo, después de velocidad.py, que deja resultados.json con el corregistro):
    uv run research/prototipos/r2-velocidad/figura.py
Escribe research/prototipos/r2-velocidad/figuras/*.png.
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from skimage.measure import find_contours

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import velocidad as V  # noqa: E402

SALIDA = AQUI / "figuras"
AZUL, NARANJA = (42, 120, 214), (235, 104, 52)  # #2a78d6 y #eb6834: los dos primeros tonos categóricos validados
# Zonas de detalle (fila0, fila1, col0, col1) en la malla de la escena
ZONAS = {"A": ("Norte del embalse", (950, 1100, 2440, 2720)), "B": ("Este del embalse", (1090, 1250, 2570, 2720)),
         "C": ("Suroeste del embalse", (1120, 1310, 2280, 2530)), "D": ("Sur", (1540, 1660, 2440, 2680))}
K = 4  # aumento de las zonas de detalle


def fuente(tam):
    return ImageFont.load_default(size=tam)


def swir(d):
    return (np.clip(np.dstack([d["B12"], d["B8A"], d["B04"]]) * 2.5, 0, 1) * 255).astype(np.uint8)


def gris(d):
    """Fondo en grises (luminancia de la composición SWIR), aclarado para que las líneas de color destaquen."""
    y = swir(d).astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    return (90 + 0.65 * y).clip(0, 255).astype(np.uint8)


def contornos(b12, T, r0, c0, despl=(0.0, 0.0)):
    """Curvas de nivel B12 = T (subpíxel) en coordenadas de la figura de detalle."""
    out = []
    for c in find_contours(b12, T):
        c = c - np.array(despl)
        out.append([((x - c0 + 0.5) * K, (y - r0 + 0.5) * K) for y, x in c])
    return out


def barra(dib, x, y, metros, px_por_m, f):
    largo = metros * px_por_m
    dib.rectangle([x, y, x + largo, y + 5], fill=(20, 20, 20))
    dib.text((x, y + 8), f"{metros} m", fill=(20, 20, 20), font=f)


def detalle(d1, d2, despl, nombre, titulo, caja, cerca_fuego):
    r0, r1, c0, c1 = caja
    m = 6  # margen para que las curvas no se corten en el borde
    # solo curvas junto al fuego: un suelo claro también pasa de B12 = 0,5, sobre todo en S2B (mira desde el lado del sol)
    sub = lambda img: (img * cerca_fuego)[r0 - m:r1 + m, c0 - m:c1 + m]  # noqa: E731
    fondo = Image.fromarray(gris(d2)[r0:r1, c0:c1]).resize(((c1 - c0) * K, (r1 - r0) * K), Image.BILINEAR).convert("RGB")
    dib = ImageDraw.Draw(fondo)  # las curvas se dibujan sobre el fondo, que recorta lo que cae fuera
    for linea in contornos(sub(d1["B12"]), V.T_PRINCIPAL, m, m):
        dib.line(linea, fill=AZUL, width=3)
    for linea in contornos(sub(d2["B12"]), V.T_PRINCIPAL, m, m, despl):
        dib.line(linea, fill=NARANJA, width=3)
    lienzo = Image.new("RGB", (fondo.width, fondo.height + 70), (252, 252, 251))
    lienzo.paste(fondo, (0, 70))
    dib = ImageDraw.Draw(lienzo)
    f, fg = fuente(16), fuente(20)
    dib.text((10, 8), f"{nombre} · {titulo}", fill=(20, 20, 20), font=fg)
    dib.line([(10, 48), (40, 48)], fill=AZUL, width=4)
    dib.text((46, 39), "S2B 11:10:11 UTC", fill=(20, 20, 20), font=f)
    dib.line([(200, 48), (230, 48)], fill=NARANJA, width=4)
    dib.text((236, 39), "S2A 11:20:25 UTC  (borde B12 = 0,5; fondo: S2A)", fill=(20, 20, 20), font=f)
    barra(dib, lienzo.width - 130, lienzo.height - 40, 500, K / V.PX_M, f)
    lienzo.save(SALIDA / f"frente_{nombre}.png", optimize=True)


def situacion(d1, d2, F1, F2):
    r0, r1, c0, c1 = 880, 1720, 2160, 2780
    img = swir(d2)[r0:r1, c0:c1].astype(np.float32)
    fuera = ~d1["valido"][r0:r1, c0:c1]  # sin pasada de S2B: oscurecido
    img[fuera] *= 0.35
    roj = (F1 | F2)[r0:r1, c0:c1]
    img[roj] = (255, 255, 0)
    k = 1.5
    im = Image.fromarray(img.astype(np.uint8)).resize((int((c1 - c0) * k), int((r1 - r0) * k)), Image.BILINEAR)
    lienzo = Image.new("RGB", (im.width, im.height + 60), (252, 252, 251))
    lienzo.paste(im, (0, 60))
    dib = ImageDraw.Draw(lienzo)
    f, fg = fuente(15), fuente(19)
    for letra, (_, (a0, a1, b0, b1)) in ZONAS.items():
        caja = [(b0 - c0) * k, (a0 - r0) * k + 60, (b1 - c0) * k, (a1 - r0) * k + 60]
        dib.rectangle(caja, outline=(255, 255, 255), width=2)
        dib.text((caja[0] + 4, caja[1] + 2), letra, fill=(255, 255, 255), font=fg)
    dib.text((8, 6), "26 jul 2026 · SWIR de S2A (11:20 UTC) · amarillo: fuego activo en alguna de las dos pasadas",
             fill=(20, 20, 20), font=f)
    dib.text((8, 30), "Oscurecido: sin pasada de S2B. A, B, C y D: zonas de detalle. Viento (Open-Meteo Best Match, 11 UTC): 10 km/h del NO",
             fill=(20, 20, 20), font=f)
    barra(dib, 20, lienzo.height - 40, 2000, k / V.PX_M, f)
    lienzo.save(SALIDA / "situacion.jpg", quality=88)  # imagen de satélite: en PNG pesa ~2 MB


def main():
    SALIDA.mkdir(exist_ok=True)
    co = json.loads((AQUI / "resultados.json").read_text())["corregistro"]
    despl = (co["dy"], co["dx"])
    d1, d2 = V.leer(V.T1), V.leer(V.T2)
    F1, F2 = V.fuego(d1), V.fuego(d2)
    situacion(d1, d2, F1, F2)
    cerca_fuego = ndi.binary_dilation(F1 | F2, iterations=3)
    for nombre, (titulo, caja) in ZONAS.items():
        detalle(d1, d2, despl, nombre, titulo, caja, cerca_fuego)
    print("figuras en", SALIDA)


if __name__ == "__main__":
    main()
