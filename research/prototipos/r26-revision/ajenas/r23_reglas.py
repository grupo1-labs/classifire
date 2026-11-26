"""Recuperaciones de R23: funciones puras que solo miran las dos imágenes (escenario 1).

Cada una recibe la máscara final del área quemada de F1 y lo que sale de las dos imágenes (NBR, B8A + B12, el
fuego activo, el humo y el dominio), y devuelve la máscara nueva. No leen archivos ni EMS. La distancia va en
píxeles: quien llama la saca de la escala (`px(m, escala_m)`); sin escala, F1 supone 20 m/px.

- `histeresis_fuera`: umbral más suave junto a lo ya marcado, creciendo como mucho `max_px` píxeles.
- `crecer_bajo_humo`: lo mismo, solo bajo el humo y junto a lo marcado o al fuego activo.
- `rellenar_huecos`: los huecos interiores pequeños de lo marcado.
- `contraste_local`: lo que cae mucho por debajo del NBR del fondo sin quemar de su entorno, junto a lo marcado.
- `en_trozos_grandes`: cualquiera de las anteriores, solo alrededor de los trozos grandes.

`recuperar_borde` es la que se propone (subpíxel en el borde de los trozos de ≥ 30 ha); las demás quedan medidas.
- `borde_subpixel`: en el borde, el píxel mixto se decide por la fracción de quemado que da el NBR entre el
  quemado y el no quemado de su vecindad.
"""

import numpy as np
from scipy import ndimage as ndi

OCHO = np.ones((3, 3), bool)
SUMA_MIN = 0.1  # `nbr_indefinido` de F1: con B8A + B12 < 0,1 el NBR no significa nada


def px(metros, escala_m):
    """Metros → píxeles enteros (al menos 1)."""
    return max(1, round(metros / escala_m))


def _crecer(semilla, permitido, max_px):
    """Lo de `permitido` a ≤ max_px pasos (8-vecindad, sin salir de `permitido`) de la semilla. max_px = 0: sin
    límite (todo lo conectado)."""
    if max_px == 0:
        lab, _ = ndi.label(permitido | semilla, OCHO)
        tocan = np.unique(lab[semilla])
        return np.isin(lab, tocan[tocan > 0]) & permitido
    return ndi.binary_dilation(semilla, OCHO, iterations=max_px, mask=permitido | semilla) & permitido


def histeresis_fuera(quemado, nbr, suma, dominio, umbral=-0.05, max_px=2):
    """Añade los píxeles con NBR < umbral (y B8A + B12 ≥ 0,1) a ≤ max_px pasos de lo marcado."""
    blando = dominio & (nbr < umbral) & (suma >= SUMA_MIN) & ~quemado
    return quemado | _crecer(quemado, blando, max_px)


def crecer_bajo_humo(quemado, nbr, suma, dominio, humo, fuego, umbral=0.0, max_px=0):
    """Bajo el humo, añade lo de NBR < umbral conectado a lo marcado o al fuego activo."""
    blando = dominio & humo & (nbr < umbral) & (suma >= SUMA_MIN) & ~quemado
    return quemado | _crecer(quemado | fuego, blando, max_px)


def borde_subpixel(quemado, nbr, suma, dominio, radio_px=3, anillo_px=1, quitar=False, minimo=0.5):
    """Decide los píxeles del borde (a ≤ anillo_px del límite, por fuera; y por dentro si `quitar`) por su fracción
    de quemado: f = (NBR_sin − NBR) / (NBR_sin − NBR_quemado), con las medianas locales (ventana de lado
    2·radio_px + 1) del quemado lejos del borde y del sin quemar lejos del borde. Marca f ≥ minimo."""
    lado = 2 * radio_px + 1
    fuera_borde = ndi.binary_dilation(quemado, OCHO, iterations=anillo_px) & ~quemado
    dentro_borde = quemado & ~ndi.binary_erosion(quemado, OCHO, iterations=anillo_px)
    nucleo_q = quemado & ~dentro_borde & (suma >= SUMA_MIN)
    nucleo_s = dominio & ~quemado & ~fuera_borde & (suma >= SUMA_MIN)
    # Medias locales (la mediana sale cara): suma de NBR / recuento en la ventana
    def media(m):
        n = ndi.uniform_filter(m.astype(np.float32), lado)
        s = ndi.uniform_filter(np.where(m, nbr, 0).astype(np.float32), lado)
        return np.divide(s, n, out=np.full(nbr.shape, np.nan, np.float32), where=n > 1e-6)
    nq, ns = media(nucleo_q), media(nucleo_s)
    contraste = ns - nq
    f = np.divide(ns - nbr, contraste, out=np.full(nbr.shape, np.nan, np.float32), where=contraste > 0.1)
    decide = ~np.isnan(f) & dominio & (suma >= SUMA_MIN)
    out = quemado | (fuera_borde & decide & (f >= minimo))
    if quitar:
        out &= ~(dentro_borde & decide & (f < minimo))
    return out


def rellenar_huecos(quemado, dominio, max_px):
    """Rellena los huecos interiores de lo marcado (rodeados del todo, en 4-vecindad del fondo) de ≤ max_px píxeles
    y dentro del dominio. Son las islas sin quemar que EMS mete en el perímetro."""
    hueco = ndi.binary_fill_holes(quemado) & ~quemado
    lab, n = ndi.label(hueco)
    if not n:
        return quemado
    tam = np.bincount(lab.ravel())
    pequeno = tam <= max_px
    pequeno[0] = False
    return quemado | (pequeno[lab] & dominio)


def en_trozos_grandes(quemado, min_px, regla, *args, **kwargs):
    """Aplica `regla(quemado, ...)` solo a los trozos de lo marcado de ≥ min_px píxeles (8-vecindad): lo que añade
    no sale de los trozos pequeños, que son casi todos falsos positivos (el 88–92 % de lo que sobra mide < 1 ha).
    Los trozos pequeños se conservan tal cual."""
    lab, n = ndi.label(quemado, OCHO)
    if not n:
        return quemado
    tam = np.bincount(lab.ravel())
    grande = tam >= min_px
    grande[0] = False
    grandes = grande[lab]
    return quemado | (regla(grandes, *args, **kwargs) & ~grandes)


def contraste_local(quemado, nbr, suma, dominio, radio_px=50, delta=0.15, max_px=0, anillo_px=10):
    """Añade lo que cae `delta` por debajo del NBR medio del fondo sin marcar de su entorno (ventana de lado
    2·radio_px + 1), conectado a lo marcado (como mucho max_px pasos; 0 = sin límite). Busca el quemado de poca
    severidad del arbolado: su NBR sigue siendo positivo, pero cae mucho frente al bosque de alrededor. El fondo
    no cuenta lo que está a ≤ anillo_px de lo marcado, que es justo donde está ese quemado."""
    lado = 2 * radio_px + 1
    sin = dominio & ~quemado & (suma >= SUMA_MIN)
    fondo_m = sin & ~ndi.binary_dilation(quemado, OCHO, iterations=anillo_px)
    n = ndi.uniform_filter(fondo_m.astype(np.float32), lado)
    s = ndi.uniform_filter(np.where(fondo_m, nbr, 0).astype(np.float32), lado)
    fondo = np.divide(s, n, out=np.full(nbr.shape, np.nan, np.float32), where=n > 0.05)
    blando = sin & ~np.isnan(fondo) & (nbr < fondo - delta)
    return quemado | _crecer(quemado, blando, max_px)


# La regla que propone R23 (omision-frente-a-ems.md §5), con sus constantes en metros y hectáreas.
BORDE_RADIO_M = 100  # la vecindad que da el NBR del quemado y del sin quemar alrededor del píxel del borde
BORDE_FRACCION = 0.5  # la regla del centro de R09: un píxel es quemado si lo es al menos la mitad
BORDE_TROZO_MIN_HA = 30  # solo el borde de los trozos grandes (el ancla de la cercanía de F1 usa los mismos 30 ha)


def recuperar_borde(quemado, nbr, suma, dominio, escala_m):
    """Añade, por fuera del borde de los trozos de ≥ 30 ha, el píxel mixto que es quemado en más de la mitad según
    su NBR entre el quemado y el sin quemar de su vecindad (100 m). Nunca quita nada. Lo añadido es «posible».
    `escala_m`: la de los filtros de F1 (sin escala, la supuesta de 20 m/px)."""
    trozo_px = max(1, round(BORDE_TROZO_MIN_HA * 1e4 / escala_m**2))
    radio = px(BORDE_RADIO_M, escala_m)
    lab, n = ndi.label(quemado, OCHO)
    tam = np.bincount(lab.ravel())
    tam[0] = 0
    if not n or tam.max() < trozo_px:
        return quemado
    # Se calcula solo en la caja de los trozos grandes, con margen para la ventana: da lo mismo en menos tiempo
    filas, cols = np.nonzero(np.isin(lab, np.flatnonzero(tam >= trozo_px)))
    m = 2 * radio + 3
    caja = (slice(max(filas.min() - m, 0), filas.max() + m + 1), slice(max(cols.min() - m, 0), cols.max() + m + 1))
    out = quemado.copy()
    out[caja] = en_trozos_grandes(quemado[caja], trozo_px, borde_subpixel, nbr[caja], suma[caja], dominio[caja],
                                  radio, 1, False, BORDE_FRACCION)
    return out
