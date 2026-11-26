"""Miniaturas de lo marcado: True Color | SWIR | True Color con el fuego (rojo) y el quemado (amarillo:
probable; naranja: posible). Escala 1:1 en píxeles del caso, recorte cuadrado alrededor de un punto.

Uso (desde backend/): uv run python ../research/prototipos/r22-trampas/miniaturas.py <sitio> <caso> <escala|-> \
        <fila> <col> <lado_px> <salida.png> [--regla modulo:funcion]
Con fila y col = -1, la escena entera reducida a 600 px de lado.
"""
import argparse
import importlib
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bateria as b  # noqa: E402
from wildfire.core.detectors.base import LEVEL_CODES  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402


def mascaras(sitio, caso, escala, regla=None):
    carpeta = b.DATOS / "casos" / sitio / caso
    archivos = b.archivos_de(carpeta)
    scene = load([InputFile(p.name, p.read_bytes()) for p in archivos], escala)
    d = b.detectar(scene)
    fuego, quemado, nivel = d["active_fire"].mask, d["burned_area"].mask, d["burned_area"].level
    if regla:
        fuego, quemado = regla(scene.bands, scene.valid, scene.filter_scale_m, fuego.copy(), quemado.copy())
    png = carpeta.parent / "png-lineal"  # las bandas no traen imagen: se enseña el render lineal
    tc = np.asarray(Image.open(next((carpeta if len(archivos) == 2 else png).glob("true_color.*"))).convert("RGB"))
    sw = np.asarray(Image.open(next((carpeta if len(archivos) == 2 else png).glob("swir.*"))).convert("RGB"))
    return tc, sw, fuego, quemado, nivel


def lamina(tc, sw, fuego, quemado, nivel, fila, col, lado):
    h, w = fuego.shape
    if fila < 0:
        sl = (slice(0, h), slice(0, w))
    else:
        r0, c0 = max(0, min(h - lado, fila - lado // 2)), max(0, min(w - lado, col - lado // 2))
        sl = (slice(r0, r0 + lado), slice(c0, c0 + lado))
    a, s = tc[sl].copy(), sw[sl]
    m = a.copy()
    q, f, lv = quemado[sl], fuego[sl], nivel[sl]
    m[q & (lv == LEVEL_CODES["high"])] = (255, 230, 0)
    m[q & (lv != LEVEL_CODES["high"])] = (255, 140, 0)
    m[f] = (255, 0, 0)
    sep = np.full((a.shape[0], 4, 3), 255, np.uint8)
    img = Image.fromarray(np.hstack([a, sep, s, sep, m]))
    if fila < 0:
        img.thumbnail((1800, 600))
    elif lado < 200:
        img = img.resize((img.width * 2, img.height * 2), Image.NEAREST)
    return img


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("sitio", "caso", "escala", "fila", "col", "lado", "salida"):
        p.add_argument(k)
    p.add_argument("--regla")
    a = p.parse_args()
    regla = None
    if a.regla:
        mod, fn = a.regla.split(":")
        regla = getattr(importlib.import_module(mod), fn)
    esc = None if a.escala == "-" else float(a.escala)
    img = lamina(*mascaras(a.sitio, a.caso, esc, regla), int(a.fila), int(a.col), int(a.lado))
    img.save(a.salida, optimize=True)
