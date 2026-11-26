"""Una regla de ejemplo para `bateria.py --regla`: muestra la firma que espera la batería. No es una propuesta
de R25.

`sin_trozos_posibles(scene, detections)`: quita del área quemada los trozos (8-vecindad) que son todo
«posible» y miden menos de 1 ha, salvo que toquen el fuego activo. Es la idea de histéresis por nivel de R18,
sin ajustar.
"""

import numpy as np
from scipy import ndimage as ndi

from wildfire.core.detectors import LEVEL_CODES

MIN_HA = 1.0
EIGHT = np.ones((3, 3), bool)


def quitar_posibles(burned, level, fire, px_m, min_ha=MIN_HA):
    """Función pura: la máscara sin los trozos todo «posible» de menos de `min_ha` que no tocan el fuego."""
    lab, n = ndi.label(burned, EIGHT)
    if n == 0:
        return burned.copy()
    idx = lab[burned]
    tam = np.bincount(idx, minlength=n + 1)
    probable = np.bincount(idx, weights=level[burned] == LEVEL_CODES["high"], minlength=n + 1) > 0
    con_fuego = np.zeros(n + 1, bool)
    con_fuego[np.unique(lab[fire & burned])] = True
    quitar = ~probable & ~con_fuego & (tam * px_m**2 / 1e4 < min_ha)
    quitar[0] = False
    return burned & ~quitar[lab]


def sin_trozos_posibles(scene, detections):
    d = detections["burned_area"]
    return quitar_posibles(d.mask, d.level, detections["active_fire"].mask, scene.filter_scale_m)
