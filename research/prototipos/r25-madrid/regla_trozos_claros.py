"""Regla candidata de R25 (`bateria.py --regla …/regla_trozos_claros.py:trozos_claros`): quitar del área quemada los
trozos claros. Es una decisión por trozo, no por píxel.

Lo que sobra en Madrid (pueblos con teja, rastrojo y pasto agostado) es el doble de claro que el quemado y su NBR
apenas pasa el umbral (incendios-de-madrid.md §4.6). Un trozo se va si:

- la mediana de su brillo visible, (B02 + B03 + B04) / 3, pasa de 0,11;
- y la mediana de su NBR no es de quemado fuerte (> −0,2);
- y no toca el fuego activo.

Las medianas no cuentan los píxeles bajo humo, que aclara la imagen; un trozo todo bajo humo se queda. Usa la
reflectancia que da la carga del escenario 1 (`scene.bands`), sin georreferencia ni escala.

Origen de los umbrales: 0,11 sale de la curva por trozo de `firmas.py` en los incendios de Madrid (con
`png-lineal` a 20 m, por encima cae el 0,66 % del quemado acertado y el 58 % de lo que sobra); −0,2 es una cota sin
ajustar entre el NBR mediano de lo que sobra (−0,11) y el del quemado (−0,28). Madrid es, por tanto, su muestra de
ajuste: Sierra Oeste y Tres Cantos (`--lista incendios_sierra.json`) son su contraste.
"""

import numpy as np
from scipy import ndimage as ndi

BRILLO_MAX = 0.11
NBR_MIN = -0.2
EIGHT = np.ones((3, 3), bool)


def medianas(valores, etiquetas, n):
    """La mediana de `valores` por etiqueta 1..n (NaN si no tiene píxeles), como `ndi.median`, con una sola
    ordenación de los píxeles etiquetados: `ndi.median` recorre la imagen entera y tarda segundos."""
    orden = np.lexsort((valores, etiquetas))
    e, v = etiquetas[orden], valores[orden]
    inicio = np.searchsorted(e, np.arange(1, n + 1))
    cuenta = np.searchsorted(e, np.arange(1, n + 1), side="right") - inicio
    med = np.full(n, np.nan)
    ok = cuenta > 0
    med[ok] = (v[inicio[ok] + (cuenta[ok] - 1) // 2] + v[inicio[ok] + cuenta[ok] // 2]) / 2
    return med


def quitar_claros(burned, fire, smoke, b02, b03, b04, b8a, b12, brillo_max=BRILLO_MAX, nbr_min=NBR_MIN):
    """Función pura: la máscara sin los trozos claros que no tocan el fuego activo."""
    lab, n = ndi.label(burned, EIGHT)
    if n == 0:
        return burned.copy()
    libre = burned & ~smoke  # las medianas, sin el humo
    e = lab[libre]
    brillo = medianas(((b02 + b03 + b04) / 3)[libre], e, n)
    total = (b8a + b12)[libre]
    nbr = np.divide((b8a - b12)[libre], total, out=np.zeros_like(total), where=total > 0)
    nbr_med = medianas(nbr, e, n)
    con_dato = ~np.isnan(brillo)
    con_fuego = np.zeros(n + 1, bool)
    con_fuego[np.unique(lab[fire & burned])] = True
    quitar = np.zeros(n + 1, bool)
    quitar[1:] = con_dato & (np.nan_to_num(brillo) > brillo_max) & (np.nan_to_num(nbr_med, nan=-1) > nbr_min)
    quitar &= ~con_fuego
    quitar[0] = False
    return burned & ~quitar[lab]


def trozos_claros(scene, detections):
    b = scene.bands
    smoke = detections["smoke"].mask if "smoke" in detections else np.zeros(scene.valid.shape, bool)
    return quitar_claros(detections["burned_area"].mask, detections["active_fire"].mask, smoke,
                         b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"])


def trozos_claros_menos_20(scene, detections):
    """Sensibilidad de R05: el umbral de brillo un 20 % más bajo (0,088)."""
    b = scene.bands
    smoke = detections["smoke"].mask if "smoke" in detections else np.zeros(scene.valid.shape, bool)
    return quitar_claros(detections["burned_area"].mask, detections["active_fire"].mask, smoke,
                         b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], brillo_max=BRILLO_MAX * 0.8)


def trozos_claros_mas_20(scene, detections):
    """Sensibilidad de R05: el umbral de brillo un 20 % más alto (0,132)."""
    b = scene.bands
    smoke = detections["smoke"].mask if "smoke" in detections else np.zeros(scene.valid.shape, bool)
    return quitar_claros(detections["burned_area"].mask, detections["active_fire"].mask, smoke,
                         b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], brillo_max=BRILLO_MAX * 1.2)
