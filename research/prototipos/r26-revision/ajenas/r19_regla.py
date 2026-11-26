"""R19: la regla de la cicatriz vieja, como función pura para que R24 la pase por escenas nuevas.

Se aplica sobre el área quemada que ya da la cadena de F1 y solo usa lo que trae el escenario 1: B8A y B12 de la
imagen SWIR (B12-B8A-B04), en reflectancia.

    viejos = trozos_viejos(quemado, b8a, b12)     # máscara de los trozos que parecen cicatriz vieja
    quemado_limpio = quemado & ~viejos

Un trozo (8 vecinos) es cicatriz vieja si la mediana de B8A supera 0,18 **y** la de B12 supera 0,27.

Física. El carbón fresco oscurece el NIR y el SWIR: el quemado de EMS da medianas por trozo de B8A 0,10–0,15 y
B12 0,18–0,24 (p5–p95 por ha). Una cicatriz de 1 a 7 años ya no tiene carbón: el rebrote devuelve el NIR
(B8A 0,18–0,25) y el suelo seco y desnudo sube el SWIR (B12 0,24–0,33). El NBR sigue por debajo de −0,1
porque suben los dos, por eso el NBR solo no las separa. Cada rasgo solo tiene un precipicio (el trozo principal del incendio de 9 días, el
2 ago, tiene B8A 0,15–0,18; el del 24 o 26 jul, B12 hasta 0,24); pedir los dos a la vez los aleja.

Umbrales: a medio camino entre el p99 del quemado de EMS y la mediana de la cicatriz vieja, por ha
(`evaluar.umbrales_medios`). Con las fechas de muestra (16, 24 y 26 jul) salen 0,17 / 0,26, los que se validaron
fuera de muestra; con las 8 fechas, 0,18 / 0,27, los de aquí, que alejan los dos precipicios y son los que debe
pasar R24 por escenas nuevas. Ver research/teledeteccion/cicatriz-vieja.md.
"""

import numpy as np
from scipy import ndimage as ndi

EIGHT = np.ones((3, 3), bool)
NIR_MIN = 0.18  # mediana de B8A por trozo: por encima, el trozo ya no tiene carbón
SWIR_MIN = 0.27  # mediana de B12 por trozo: por encima, suelo seco y desnudo


def medianas_por_trozo(lab, n, *bandas):
    """La mediana de cada banda en cada trozo 1..n de `lab`, sobre la lista de píxeles (no la imagen entera:
    `ndi.median` tarda ~4 s en una escena de 2564 × 3864 px; así, ~0,5 s)."""
    pix = np.flatnonzero(lab)
    g0 = lab.ravel()[pix] - 1
    out = []
    for banda in bandas:
        v = np.asarray(banda, np.float32).ravel()[pix]
        orden = np.lexsort((v, g0))
        g, v = g0[orden], v[orden]
        ini = np.searchsorted(g, np.arange(n))
        fin = np.searchsorted(g, np.arange(n), side="right")
        out.append((v[ini + (fin - ini - 1) // 2] + v[ini + (fin - ini) // 2]) / 2)
    return out


def trozos_viejos(quemado, b8a, b12, nir_min=NIR_MIN, swir_min=SWIR_MIN):
    """Los trozos (8 vecinos) de `quemado` cuya mediana de B8A supera `nir_min` y la de B12, `swir_min`.

    - `quemado`: máscara booleana del área quemada.
    - `b8a`, `b12`: reflectancia (0–1) en la misma malla.
    Devuelve una máscara booleana con los píxeles de esos trozos; sin quemado, vacía. Decide el trozo entero, no
    el píxel: por píxel, el borde de baja severidad de un quemado fresco es igual que una cicatriz vieja.
    """
    quemado = np.asarray(quemado, bool)
    lab, n = ndi.label(quemado, EIGHT)
    if n == 0:
        return np.zeros_like(quemado)
    nir, swir = medianas_por_trozo(lab, n, b8a, b12)
    viejo = np.r_[False, (nir > nir_min) & (swir > swir_min)]
    return viejo[lab]
