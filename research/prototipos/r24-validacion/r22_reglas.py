"""Reglas candidatas de R22 contra las trampas sin incendio. Funciones puras, con la firma de la batería:

    regla(bandas, valido, escala_m, fuego, quemado) -> (fuego, quemado)

`bandas` es la reflectancia de la escena (dict con B02, B03, B04, B8A y B12; B11 con bandas en bruto); `fuego` y
`quemado`, las máscaras de los detectores de F1. Ninguna regla añade píxeles. Todas quitan trozos enteros, salvo `trozo_sin_carbon_semilla_cerca`, que de un trozo sin
carbón con semilla deja lo cercano a ella.

**La recomendada es `trozo_sin_carbon_semilla_cerca`** (research/teledeteccion/trampas-sin-incendio.md §4).

- `identidad`: no cambia nada (la línea base de la batería).
- `trozo_sin_carbon` (y `_70`, `_85`, `_120`, `_150`): quita los trozos cuyo cuantil 0,9 del BAI no llega a 100 (u otro
  umbral), salvo los que tocan fuego activo. `trozo_sin_carbon_semilla`: igual, pero solo protege una semilla física
  de fuego; `trozo_sin_carbon_semilla_cerca`, solo lo que está a 500 m o menos de la semilla;
  `trozo_sin_carbon_sin_excepcion`, sin protección.
- `trozo_sin_nucleo`: quita los trozos de área quemada sin núcleo probable, con menos del `FRACCION_NUCLEO` de sus
  píxeles con NBR < −0,25 (el tramo probable de F0). Es la histéresis de R05 por fracción, no por un píxel semilla.
- `sin_fuego_sin_nucleo`: la anterior, solo cuando la escena no tiene fuego activo. Con fuego activo ya actúa el
  carbón de R05 (`componente_sin_carbon`), que mide el carbón contra el del fuego; sin fuego no tiene referencia y
  no quita nada: esta regla le da una referencia fija.
"""
import numpy as np
from scipy import ndimage as ndi

OCHO = np.ones((3, 3), bool)
PROBABLE = -0.25  # el tramo probable de F0 (wildfire.core.detectors.nbr.PROBABLE)
FRACCION_NUCLEO = 0.10


def nbr(bandas):
    s = bandas["B8A"] + bandas["B12"]
    return np.divide(bandas["B8A"] - bandas["B12"], s, out=np.zeros_like(s), where=s > 0)


def fraccion_por_trozo(quemado, marca):
    """Etiquetas de los trozos de `quemado` (8-vecindad) y, por etiqueta (índice 0 = fondo), la fracción de sus
    píxeles en `marca`."""
    lab, n = ndi.label(quemado, OCHO)
    tam = np.bincount(lab.ravel(), minlength=n + 1)
    con = np.bincount(lab[marca & quemado], minlength=n + 1)
    return lab, con / np.maximum(tam, 1)


def identidad(bandas, valido, escala_m, fuego, quemado):
    return fuego, quemado


def trozo_sin_nucleo(bandas, valido, escala_m, fuego, quemado, fraccion=FRACCION_NUCLEO):
    lab, frac = fraccion_por_trozo(quemado, nbr(bandas) < PROBABLE)
    quedan = frac >= fraccion
    quedan[0] = False
    return fuego, quemado & quedan[lab]


def sin_fuego_sin_nucleo(bandas, valido, escala_m, fuego, quemado, fraccion=FRACCION_NUCLEO):
    if fuego.any():
        return fuego, quemado
    return trozo_sin_nucleo(bandas, valido, escala_m, fuego, quemado, fraccion)


# ---- Carbón absoluto: un trozo es una cicatriz si al menos su décima parte más carbonizada tiene carbón.
CUANTIL_CARBON = 0.9
BAI_MINIMO = 100.0  # BAI de Chuvieco: 1 / distancia² al punto del carbón (rojo 0,1; NIR 0,06); 100 = a 0,1


def bai(bandas):
    return 1 / np.maximum((0.1 - bandas["B04"]) ** 2 + (0.06 - bandas["B8A"]) ** 2, 1e-6)


def cuantil_por_trozo(lab, valores, q):
    """Por etiqueta (índice 0 = fondo, a 0), el cuantil `q` de `valores` en el trozo."""
    n = int(lab.max())
    out = np.zeros(n + 1)
    if n == 0:
        return out
    idx = np.flatnonzero(lab)
    orden = np.lexsort((valores.ravel()[idx], lab.ravel()[idx]))
    et, v = lab.ravel()[idx][orden], valores.ravel()[idx][orden]
    inicio = np.searchsorted(et, np.arange(1, n + 1))
    tam = np.bincount(et, minlength=n + 1)[1:]
    pos = inicio + np.minimum((q * (tam - 1)).round().astype(int), tam - 1)
    out[1:] = v[pos]
    return out


def trozo_sin_carbon(bandas, valido, escala_m, fuego, quemado, bai_minimo=BAI_MINIMO, q=CUANTIL_CARBON):
    """Quita los trozos de área quemada cuyo BAI en el cuantil `q` no llega a `bai_minimo`, salvo los que tocan el
    fuego activo (esos ya los mira el carbón relativo de R05)."""
    lab, _ = ndi.label(quemado, OCHO)
    carbon = cuantil_por_trozo(lab, bai(bandas), q)
    quedan = carbon >= bai_minimo
    quedan[np.unique(lab[fuego & quemado])] = True
    quedan[0] = False
    return fuego, quemado & quedan[lab]


def sin_fuego_sin_carbon(bandas, valido, escala_m, fuego, quemado, bai_minimo=BAI_MINIMO, q=CUANTIL_CARBON):
    if fuego.any():
        return fuego, quemado
    return trozo_sin_carbon(bandas, valido, escala_m, fuego, quemado, bai_minimo, q)


def trozo_sin_carbon_150(bandas, valido, escala_m, fuego, quemado):
    return trozo_sin_carbon(bandas, valido, escala_m, fuego, quemado, bai_minimo=150.0)


def trozo_sin_carbon_70(bandas, valido, escala_m, fuego, quemado):
    return trozo_sin_carbon(bandas, valido, escala_m, fuego, quemado, bai_minimo=70.0)


def trozo_sin_carbon_85(bandas, valido, escala_m, fuego, quemado):
    return trozo_sin_carbon(bandas, valido, escala_m, fuego, quemado, bai_minimo=85.0)


def trozo_sin_carbon_120(bandas, valido, escala_m, fuego, quemado):
    return trozo_sin_carbon(bandas, valido, escala_m, fuego, quemado, bai_minimo=120.0)


# ---- Variantes de la excepción del fuego. El JPEG fabrica fuego en bajo encima de trozos sin carbón (8 ago, 326 ha
# con el cuantil 0,9 del BAI en 71) y la excepción los protege.
SEMILLA_B12, SEMILLA_COCIENTE = 0.35, 4  # la semilla física de R01 (active_fire.SEED_B12, SEED_RATIO)


def trozo_sin_carbon_sin_excepcion(bandas, valido, escala_m, fuego, quemado, bai_minimo=BAI_MINIMO, q=CUANTIL_CARBON):
    """`trozo_sin_carbon` también sobre los trozos que tocan fuego."""
    lab, _ = ndi.label(quemado, OCHO)
    quedan = cuantil_por_trozo(lab, bai(bandas), q) >= bai_minimo
    quedan[0] = False
    return fuego, quemado & quedan[lab]


def trozo_sin_carbon_semilla(bandas, valido, escala_m, fuego, quemado, bai_minimo=BAI_MINIMO, q=CUANTIL_CARBON):
    """`trozo_sin_carbon`, que solo respeta los trozos que tocan una semilla física de fuego (B12 ≥ 0,35 y
    B12 ≥ 4·B8A): el crecimiento y el 255 sin firma, que el JPEG fabrica, ya no protegen."""
    lab, _ = ndi.label(quemado, OCHO)
    quedan = cuantil_por_trozo(lab, bai(bandas), q) >= bai_minimo
    semilla = fuego & (bandas["B12"] >= SEMILLA_B12) & (bandas["B12"] >= SEMILLA_COCIENTE * bandas["B8A"])
    quedan[np.unique(lab[semilla & quemado])] = True
    quedan[0] = False
    return fuego, quemado & quedan[lab]


RADIO_SEMILLA_M = 500.0


def trozo_sin_carbon_semilla_cerca(bandas, valido, escala_m, fuego, quemado, bai_minimo=BAI_MINIMO, q=CUANTIL_CARBON,
                                   radio_m=RADIO_SEMILLA_M):
    """`trozo_sin_carbon_semilla`, pero de un trozo sin carbón que toca una semilla solo se queda lo que está a
    `radio_m` o menos de ella: un punto caliente en una ciudad (Madrid, 29 jul) ya no salva 750 ha de tejados."""
    lab, _ = ndi.label(quemado, OCHO)
    con_carbon = cuantil_por_trozo(lab, bai(bandas), q) >= bai_minimo
    con_carbon[0] = False
    semilla = fuego & (bandas["B12"] >= SEMILLA_B12) & (bandas["B12"] >= SEMILLA_COCIENTE * bandas["B8A"])
    salida = quemado & con_carbon[lab]
    tocados = np.unique(lab[semilla & quemado & ~con_carbon[lab]])
    tocados = tocados[tocados > 0]
    if tocados.size:
        trozos = np.isin(lab, tocados)
        filas, cols = np.flatnonzero(trozos.any(axis=1)), np.flatnonzero(trozos.any(axis=0))
        caja = (slice(filas[0], filas[-1] + 1), slice(cols[0], cols[-1] + 1))  # la semilla que cuenta está dentro
        cerca = ndi.distance_transform_edt(~semilla[caja]) * escala_m <= radio_m
        salida[caja] |= trozos[caja] & cerca
    return fuego, salida
