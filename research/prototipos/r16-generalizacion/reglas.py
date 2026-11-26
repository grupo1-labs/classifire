"""Reglas de limpieza enchufables en `medir.py --regla reglas:<función>`. Cada una es pura: recibe la escena y
las detecciones del registro y devuelve, por capa, la máscara de lo que quita (no cambia nada en su entrada).

- `ninguna`: no quita nada (la línea base; sirve para probar el enchufe).
- `quitar_trozos_pequenos_posibles`: quita los trozos de área quemada (8-conexos) de menos de `MIN_HA` en los que
  ningún píxel es de nivel alto («probable»). Es la regla obvia que sugiere el sondeo del 14 oct (lo que sobra es
  casi todo «posible» y en trozos de menos de 1 ha); R16 la mide fuera de Sierra Oeste.
"""
import numpy as np
from scipy import ndimage as ndi

from wildfire.core.detectors.base import LEVEL_CODES

MIN_HA = 1.0


def ninguna(scene, detections):
    return {}


def trozos_pequenos_posibles(mask, level, px_m, min_ha=MIN_HA):
    """Los píxeles de `mask` en trozos de menos de `min_ha` hectáreas sin ningún píxel de nivel alto."""
    lab, n = ndi.label(mask, structure=np.ones((3, 3)))
    if n == 0:
        return np.zeros(mask.shape, bool)
    tam = np.bincount(lab.ravel(), minlength=n + 1)
    alto = np.bincount(lab.ravel(), weights=(level == LEVEL_CODES["high"]).ravel(), minlength=n + 1)
    quitar = (tam * px_m**2 / 1e4 < min_ha) & (alto == 0)
    quitar[0] = False
    return quitar[lab]


def quitar_trozos_pequenos_posibles(scene, detections):
    d = detections["burned_area"]
    return {"burned_area": trozos_pequenos_posibles(d.mask, d.level, scene.filter_scale_m)}


RECTO_MIN_HA = 0.5  # por debajo, cualquier trozo es casi un rectángulo: los pequeños son de R18
RECTO_RELLENO = 0.88  # una elipse de 20×10 px llena 0,83 de su rectángulo y se queda; uno girado, 0,89–0,95


def relleno_rectangulo(filas, cols):
    """Qué parte del menor rectángulo girado que lo contiene ocupa un trozo (1 = un rectángulo lleno). El
    rectángulo se calcula sobre los centros y se agranda medio píxel por lado."""
    import shapely

    if len(filas) < 3:
        return 1.0
    rect = shapely.MultiPoint(np.column_stack([cols, filas]).astype(float)).convex_hull.minimum_rotated_rectangle
    if rect.geom_type != "Polygon":
        return 1.0
    x, y = rect.exterior.coords.xy
    lados = sorted({round(float(np.hypot(x[i + 1] - x[i], y[i + 1] - y[i])), 6) for i in range(2)})
    w, h = (lados * 2)[:2]
    return len(filas) / ((w + 1) * (h + 1))


def parcelas_rectas(mask, level, px_m, min_ha=RECTO_MIN_HA, relleno=RECTO_RELLENO):
    """Los trozos de `mask` sin ningún píxel de nivel alto, de al menos `min_ha`, que llenan su rectángulo
    girado al menos en `relleno`: parcelas (cortas a hecho, cosechas, labrados), no la forma de un incendio."""
    lab, n = ndi.label(mask, structure=np.ones((3, 3)))
    quitar = np.zeros(n + 1, bool)
    alto = level == LEVEL_CODES["high"]
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        sub = lab[sl] == i
        if sub.sum() * px_m**2 / 1e4 < min_ha or alto[sl][sub].any():
            continue
        r, c = np.nonzero(sub)
        quitar[i] = relleno_rectangulo(r, c) >= relleno
    quitar[0] = False
    return quitar[lab]


def quitar_parcelas_rectas(scene, detections):
    d = detections["burned_area"]
    return {"burned_area": parcelas_rectas(d.mask, d.level, scene.filter_scale_m)}


def trozos_sin_probable(mask, level):
    """Los píxeles de `mask` en trozos (8-conexos) sin ningún píxel de nivel alto: histéresis con semilla en
    «probable» (NBR < −0,25) y crecimiento por «posible», sin límite de tamaño."""
    lab, n = ndi.label(mask, structure=np.ones((3, 3)))
    if n == 0:
        return np.zeros(mask.shape, bool)
    alto = np.bincount(lab.ravel(), weights=(level == LEVEL_CODES["high"]).ravel(), minlength=n + 1)
    quitar = alto == 0
    quitar[0] = False
    return quitar[lab]


def quitar_trozos_sin_probable(scene, detections):
    d = detections["burned_area"]
    return {"burned_area": trozos_sin_probable(d.mask, d.level)}


LEJOS_DE_PROBABLE_M = 500


def trozos_lejos_de_probable(mask, level, px_m, lejos_m=LEJOS_DE_PROBABLE_M):
    """Los trozos sin ningún píxel de nivel alto que además quedan a más de `lejos_m` metros de todo píxel de nivel
    alto: la histéresis de `trozos_sin_probable`, pero respetando el quemado leve que rodea a un núcleo probable
    (humo tenue, baja severidad) aunque no se toque con él."""
    sin = trozos_sin_probable(mask, level)
    alto = (level == LEVEL_CODES["high"]) & mask
    if not sin.any():
        return sin
    if not alto.any():
        return sin
    lejos = ndi.distance_transform_edt(~alto) * px_m > lejos_m
    lab, n = ndi.label(sin, structure=np.ones((3, 3)))
    cerca = np.bincount(lab.ravel(), weights=(~lejos).ravel(), minlength=n + 1) > 0
    quitar = ~cerca
    quitar[0] = False
    return quitar[lab]


def quitar_trozos_lejos_de_probable(scene, detections):
    d = detections["burned_area"]
    return {"burned_area": trozos_lejos_de_probable(d.mask, d.level, scene.filter_scale_m)}
