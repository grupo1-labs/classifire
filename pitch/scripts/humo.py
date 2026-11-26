# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow>=10"]
# ///
"""Cuánto tapa el humo de la imagen real (alfa) en cada punto de la caja del humo (SMOKE_BOX de
pitch/src/scene/smokeVolume.ts), a 40 m, sacado de las imágenes del 26 jul con separar() de
sin_humo.py. Dentro de la escena manda su imagen de 20 m; fuera, el entorno (80 m), solo en lo que es
de la pasada de la escena (S2A, 11:20 UTC). El penacho de la presentación lo usa para saber dónde es denso el humo y hasta
dónde llega su cola.

    uv run pitch/scripts/humo.py

Lee la escena de data/external/sentinel2/ y el SWIR del entorno de pitch/public/textures/ (ver
entorno.py). Escribe pitch/public/textures/humo-26jul-alfa.jpg.
"""
from pathlib import Path

import numpy as np
from PIL import Image
from sin_humo import leer, separar

REPO = Path(__file__).resolve().parents[2]
ESCENA = REPO / "data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A"
TEXTURAS = REPO / "pitch/public/textures"

CAJA = (-390.0, -1180.0, 720.0, 260.0)  # SMOKE_BOX: oeste, sur, este, norte (unidades de 100 m)
PASO = 0.4  # 40 m
ESCENA_LIMITES = (-386.4, -256.4, 386.4, 256.4)
ENTORNO_LIMITES = (-1571.8, -1205.0, 1533.8, 1290.4)  # SURROUNDINGS de coords.ts
FUNDIDO = 30.0  # lo que se funde la escena con el entorno en su borde (unidades)


def recortar(imagen, limites, recorte, tamano):
    """La parte `recorte` (oeste, sur, este, norte) de una imagen que cubre `limites`, a `tamano` px."""
    w, h = imagen.size
    o, s, e, n = limites
    ro, rs, re, rn = recorte
    caja = ((ro - o) / (e - o) * w, (n - rn) / (n - s) * h, (re - o) / (e - o) * w, (n - rs) / (n - s) * h)
    return imagen.resize(tamano, Image.BILINEAR, box=caja)


def a_imagen(arr):
    return Image.fromarray((np.clip(arr, 0, 1) * 255).round().astype("uint8"))


def main():
    ancho, alto = round((CAJA[2] - CAJA[0]) / PASO), round((CAJA[3] - CAJA[1]) / PASO)

    print("entorno (80 m)")
    margen = (CAJA[0] - 20, CAJA[1] - 20, CAJA[2] + 20, CAJA[3] + 20)
    tam_margen = (round((margen[2] - margen[0]) / 0.8), round((margen[3] - margen[1]) / 0.8))
    tc = np.asarray(recortar(Image.open(TEXTURAS / "entorno-26jul.jpg").convert("RGB"), ENTORNO_LIMITES, margen, tam_margen), "float32") / 255
    sw = np.asarray(recortar(Image.open(TEXTURAS / "entorno-26jul-swir.jpg").convert("RGB"), ENTORNO_LIMITES, margen, tam_margen), "float32") / 255
    _, alfa_e, _ = separar(tc, sw)
    alfa = np.asarray(recortar(a_imagen(alfa_e), margen, CAJA, (ancho, alto)), "float32") / 255
    pasada = np.asarray(recortar(Image.open(TEXTURAS / "entorno-26jul-pasada.png").convert("L"), ENTORNO_LIMITES, CAJA, (ancho, alto)), "float32") / 255
    alfa *= np.clip((pasada - 0.5) / 0.45, 0, 1)

    print("escena (20 m)")
    _, alfa_s, _ = separar(leer(ESCENA / "true_color.png"), leer(ESCENA / "swir.png"))
    o, s, e, n = ESCENA_LIMITES
    x0, y0 = round((o - CAJA[0]) / PASO), round((CAJA[3] - n) / PASO)
    tam = (round((e - o) / PASO), round((n - s) / PASO))
    alfa_s = np.asarray(a_imagen(alfa_s).resize(tam, Image.BOX), "float32") / 255
    # la escena manda dentro y se funde con el entorno en su borde
    u = np.minimum(np.arange(tam[0]), np.arange(tam[0])[::-1]) * PASO / FUNDIDO
    v = np.minimum(np.arange(tam[1]), np.arange(tam[1])[::-1]) * PASO / FUNDIDO
    peso = np.clip(np.minimum(u[None, :], v[:, None]), 0, 1)
    zona = (slice(y0, y0 + tam[1]), slice(x0, x0 + tam[0]))
    alfa[zona] = alfa[zona] * (1 - peso) + alfa_s * peso

    a_imagen(alfa).save(TEXTURAS / "humo-26jul-alfa.jpg", quality=92)
    print(f"{ancho} x {alto} px; alfa > 0,2 en el {100 * (alfa > 0.2).mean():.1f} % de la caja")


if __name__ == "__main__":
    main()
