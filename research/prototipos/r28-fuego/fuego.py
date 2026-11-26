"""R28: el fuego activo con la SWIR en render lineal, para F1 (fuego-fuera-de-sierra-oeste.md).

El problema. Hoy (`active_fire._fire`), un B12 en 255 siembra fuego si B8A ≤ 0,30, pero no con la SWIR en
render lineal, donde el 255 solo dice ρ12 ≥ 0,4. Y la semilla física (ρ12 ≥ 0,35 y ρ12 ≥ 4·ρ8A) lee el B12
recortado a 0,4, así que pide ρ8A ≤ 0,1. En las llamas de EMS de fuera de Sierra Oeste con ρ12 ≥ 0,4, la
mediana de ρ8A va de 0,15 a 0,23 según el incendio (firma.csv), y en lineal casi ninguna siembra: 9 de 338.

El arreglo recomendado, en dos piezas puras:
1. `semilla_255`: en lineal, el 255 también siembra, con B8A ≤ 0,20 (el cociente real es entonces ≥ 2, el del
   candidato de R01). En hcv sigue el 0,30 de R05.
2. `con_humo`: un trozo de fuego que solo existe por esa semilla (no toca el fuego de hoy) se queda solo si
   el humo de F1 está a la distancia con la que el humo acepta su frente (`smoke.ASSOCIATION_PX` px de su
   malla de trabajo). Sin esto, un tejado, una cantera, la pumita de Tenerife o la termosolar de Guadix,
   que llegan a ρ12 = 0,4 con poco infrarrojo cercano y no emiten, salen como fuego.

Descartado: `semilla_brillante` (ρ12 ≥ 0,40 y ρ8A ≤ 0,20 en cualquier render). En hcv la termosolar de Guadix
tiene humo propio para el detector de humo y la condición del humo no la frena.
"""

import numpy as np
from scipy import ndimage as ndi

# El tope de B8A con el que un B12 en 255 siembra fuego, por render de la SWIR. hcv: el de R05
# (`semilla_255_b8a`, CLIPPED_SEED_B8A). lineal: R28.
TOPE_B8A_DEL_255 = {"hcv": 0.30, "linear": 0.20}
OCHO = np.ones((3, 3), bool)  # los trozos del detector


def tope_b8a_del_255(render: str | None) -> float:
    """El tope de B8A del 255 para la SWIR en ese render. Lo que no es lineal va como hoy
    (`clipped_b12_is_high` da True): con el de hcv. Sin render (unas bandas en bruto) no hay 255, y da igual
    lo que devuelva."""
    return TOPE_B8A_DEL_255["linear" if render == "linear" else "hcv"]


def semilla_255(
    b12_recortado: np.ndarray, b8a: np.ndarray, valido: np.ndarray, render: str | None
) -> np.ndarray:
    """Los píxeles que siembra un B12 en 255: recortado, válido y con B8A ≤ el tope de su render."""
    return valido & b12_recortado & (b8a <= tope_b8a_del_255(render))


def con_humo(
    fuego_nuevo: np.ndarray, fuego_base: np.ndarray, humo: np.ndarray, radio_px: int | None
) -> np.ndarray:
    """El fuego con la semilla nueva, salvo los trozos que solo existen por ella (no tocan `fuego_base`, el
    fuego sin la semilla nueva) y no tienen humo a `radio_px` o menos, en cuadrado. Con `radio_px` None basta
    con que la escena tenga humo (variante medida y descartada). Una llama echa humo; un tejado que llega a
    ρ12 = 0,4, no."""
    lab, n = ndi.label(fuego_nuevo, OCHO)
    if not n:
        return fuego_nuevo
    keep = np.bincount(lab[fuego_base & fuego_nuevo], minlength=n + 1) > 0
    if humo.any():
        if radio_px is None:
            keep[:] = True
        else:
            cerca = ndi.maximum_filter(humo, size=2 * radio_px + 1)
            keep |= np.bincount(lab[cerca & fuego_nuevo], minlength=n + 1) > 0
    keep[0] = False
    return keep[lab]


# Descartada (ver arriba). En lineal, ρ12 ≥ 0,40 es el 255 (0,4 = 255 / 255 / 2,5): es `semilla_255` con el
# tope de lineal. La holgura de 1e-6 deja dentro el 255 de lineal, que la inversa da como 0,4 en float32, y
# fuera el 254 (0,398).
BRILLANTE_B12, BRILLANTE_B8A = 0.4 - 1e-6, 0.20


def semilla_brillante(
    b12: np.ndarray, b8a: np.ndarray, valido: np.ndarray, tope_b8a: float = BRILLANTE_B8A
) -> np.ndarray:
    """Los píxeles válidos con ρ12 ≥ 0,40 y ρ8A ≤ `tope_b8a`."""
    return valido & (b12 >= BRILLANTE_B12) & (b8a <= tope_b8a)
