"""`trozo_sin_carbon_semilla` dentro del detector de área quemada, como entraría en F1: junto a
`componente_sin_carbon` (antes de la cercanía y del cierre de 40 m), sobre los trozos del detector.

No toca backend/src: sustituye `burned_area._without_char` mientras corre `regla_integrada`, que vuelve a pasar el
detector de área quemada con el paso añadido. Para la batería y medir_sierra es una regla con escena
(`necesita_escena = True`): recibe la escena y las detecciones en vez de las bandas y las máscaras.
"""
import numpy as np

from wildfire.core.detectors import burned_area as ba
from wildfire.core.detectors.base import DetectionContext

import reglas

_original = ba._without_char
_semilla = {"mascara": None}


def _sin_carbon_absoluto(components):
    """Lo de R05 y, además, los trozos sin carbón absoluto que no tocan una semilla física."""
    quitar = _original(components)
    n = components.sizes.size
    if n == 0:
        return quitar
    # el cuantil 0,9 del BAI por trozo, sobre la lista de píxeles del detector
    orden = np.lexsort((components.bai, components.label))
    et, v = components.label[orden], components.bai[orden]
    inicio = np.searchsorted(et, np.arange(n))
    pos = inicio + np.minimum((reglas.CUANTIL_CARBON * (components.sizes - 1)).round().astype(int), components.sizes - 1)
    carbon = v[np.minimum(pos, v.size - 1)]
    semilla = _semilla["mascara"].ravel()[components.pixels]
    con_semilla = np.bincount(components.label[semilla], minlength=n) > 0
    return quitar | ((carbon < reglas.BAI_MINIMO) & ~con_semilla)


def regla_integrada(scene, dets):
    """(fuego, quemado) con el paso integrado. El fuego no cambia."""
    fuego = dets["active_fire"]
    b = scene.bands
    _semilla["mascara"] = fuego.mask & (b["B12"] >= reglas.SEMILLA_B12) & (b["B12"] >= reglas.SEMILLA_COCIENTE * b["B8A"])
    ba._without_char = _sin_carbon_absoluto
    try:
        d = ba.BurnedArea().detect(scene, DetectionContext(detections={"active_fire": fuego}))
    finally:
        ba._without_char = _original
    return fuego.mask, d.mask


regla_integrada.necesita_escena = True
