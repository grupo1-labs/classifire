"""R24: las reglas candidatas de la noche (R16–R23), tal cual, enchufadas sobre la cadena de F1 de hoy.

Cada caso se carga y se detecta una vez (`analizar`). Después `variantes` aplica cada regla sola, la secuencia
acumulada en el orden propuesto y la secuencia completa sin cada una (para ver qué aporta y si se solapan).

Las reglas son copias sin cambios de los prototipos de la noche (`r1N_*.py`), con un adaptador por regla:

- R17 `orilla_de_agua` va dentro de la cadena (sus tres ganchos: por píxel, por trozo y en el cierre), así que
  rehace el área quemada con `cadena` (una copia de `comun.cadena` de R17). Las demás van sobre la máscara final,
  después del cierre, como pidieron sus sesiones.
- R16 `trozos_pequenos_posibles`, R18 `quitar_sueltos`, R19 `trozos_viejos`, R20 `trozo_debil`,
  R22 `trozo_sin_carbon_semilla_cerca`: quitan.
- R23 `recuperar_borde`: añade (lo añadido es «posible»).

El nivel se mantiene como en F1: «probable» lo que sale del NBR < −0,25 antes del cierre; «posible» el resto.
Una regla que quita deja su nivel a 0; lo que añade R23 entra como «posible».
"""

import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(REPO / "backend"))

import r16_reglas  # noqa: E402
import r17_reglas  # noqa: E402
import r18_regla  # noqa: E402
import r19_regla  # noqa: E402
import r20_regla  # noqa: E402
import r22_reglas  # noqa: E402
import r23_reglas  # noqa: E402

from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements  # noqa: E402
from wildfire.core.detectors import burned_area as ba  # noqa: E402
from wildfire.core.detectors.base import LEVEL_CODES  # noqa: E402
from wildfire.core.detectors.nbr import PROBABLE, THRESHOLD  # noqa: E402

ALTO, POSIBLE = LEVEL_CODES["high"], LEVEL_CODES["nominal"]


@dataclass(frozen=True)
class Estado:
    """El área quemada en un punto de la secuencia: máscara y nivel."""

    mask: np.ndarray
    level: np.ndarray


@dataclass
class Caso:
    scene: object
    fire: np.ndarray
    base: Estado  # la salida del detector de F1, tal cual
    domain: np.ndarray
    nbr: np.ndarray  # el de lo rellenado, como F1
    suma: np.ndarray
    scale_m: float
    _r17: Estado | None = None


def detectar(scene):
    dets = {}
    for d in REGISTRY:
        dets[d.kind] = check_requirements(d, scene) or d.detect(
            scene, DetectionContext(detections=dict(dets))
        )
    return dets


def analizar(scene, dets=None):
    dets = dets or detectar(scene)
    burned = dets["burned_area"]
    fire = (
        dets["active_fire"].mask
        if hasattr(dets["active_fire"], "mask")
        else np.zeros(scene.valid.shape, bool)
    )
    domain, (b04, b8a, b12) = ba._fill_overlay(scene)
    suma = b8a + b12
    nbr = np.divide(b8a - b12, suma, out=np.zeros_like(suma), where=suma > 0)
    return Caso(
        scene, fire, Estado(burned.mask.copy(), burned.level.copy()), domain, nbr, suma, scene.filter_scale_m
    ), dets


def cadena(c: Caso, orilla=False, main_fire_only=True):
    """`BurnedArea.detect` paso a paso (copia de `comun.cadena` de R17), con los ganchos de `orilla_de_agua`."""
    scene, fire = c.scene, c.fire
    domain, (b04, b8a, b12) = ba._fill_overlay(scene)
    nbr, total = c.nbr, c.suma
    burned = domain & (nbr < THRESHOLD) & (total >= ba.UNDEFINED_SUM)
    o = r17_reglas.orilla_de_agua(b04, b8a, b12, domain, fire, scene.filter_scale_m) if orilla else None
    if o is not None:
        burned &= ~o.quitar
    comps = ba._components(burned, fire, b04, b8a)
    keep = ~ba._without_char(comps)
    if o is not None:
        keep &= ~r17_reglas.trozos_de_orilla(
            comps.label, comps.sizes, o.franja_trozo.ravel()[comps.pixels], comps.on_fire
        )
    if main_fire_only and keep.any():
        keep &= ~(ba._far_from_main_fire(comps, fire, scene.width, scene.filter_scale_m) & keep)
    burned = np.zeros_like(burned)
    burned.flat[comps.pixels[keep[comps.label]]] = True
    closed = ba._close(burned, domain, scene.filter_scale_m)
    if o is not None:
        closed &= ~(o.no_cerrar & ~burned)
    level = np.zeros(closed.shape, np.uint8)
    level[closed] = POSIBLE
    level[burned & (nbr < PROBABLE)] = ALTO
    return Estado(closed, level)


# ---------------------------------------------------------------- las reglas, con una firma común
# regla(caso, estado) -> estado nuevo. R17 no es una regla sobre la máscara: es la cadena con ganchos.


def _quitar(e: Estado, quitar):
    quitar = quitar & e.mask
    return Estado(e.mask & ~quitar, np.where(quitar, 0, e.level).astype(e.level.dtype))


def r16(c, e):
    return _quitar(e, r16_reglas.trozos_pequenos_posibles(e.mask, e.level, c.scale_m))


def r18(c, e):
    return _quitar(e, r18_regla.quitar_sueltos(e.mask, e.level, c.fire, c.scale_m).quitado)


def r18_pequenos(c, e):
    """Solo la parte «< 1 ha» de R18 (sin la de lejos)."""
    return _quitar(
        e, r18_regla.quitar_sueltos(e.mask, e.level, c.fire, c.scale_m, lejos_m=float("inf")).quitado
    )


def r18_lejos(c, e):
    """Solo la parte «a más de 1 km de un probable» de R18 (sin la de tamaño)."""
    return _quitar(e, r18_regla.quitar_sueltos(e.mask, e.level, c.fire, c.scale_m, min_ha=0.0).quitado)


def r19(c, e):
    b = c.scene.bands
    return _quitar(e, r19_regla.trozos_viejos(e.mask, b["B8A"], b["B12"]))


def r20(c, e):
    return _quitar(e, r20_regla.trozo_debil(e.mask, c.fire, c.scene.bands)[1])


def r22(c, e):
    _, q = r22_reglas.trozo_sin_carbon_semilla_cerca(
        c.scene.bands, c.scene.valid, c.scale_m, c.fire.copy(), e.mask.copy()
    )
    return _quitar(e, e.mask & ~q)


def r23(c, e):
    nueva = r23_reglas.recuperar_borde(e.mask, c.nbr, c.suma, c.domain, c.scale_m)
    level = e.level.copy()
    level[nueva & ~e.mask] = POSIBLE
    return Estado(nueva, level)


REGLAS = {
    "R16": r16,
    "R18": r18,
    "R18p": r18_pequenos,
    "R18l": r18_lejos,
    "R19": r19,
    "R20": r20,
    "R22": r22,
    "R23": r23,
}
# El orden propuesto: R17 dentro de la cadena; después las que deciden por el color del trozo (R19, R22, R20),
# R18 al final de las que quitan (mira el tamaño y el nivel de lo que queda) y R23, que añade, la última.
ORDEN = ["R17", "R19", "R22", "R20", "R18", "R23"]
QUITAN = ["R17", "R19", "R22", "R20", "R18"]


def r17_estado(c: Caso):
    if c._r17 is None:
        c._r17 = cadena(c, orilla=True)
    return c._r17


def secuencia(c: Caso, nombres):
    e = r17_estado(c) if "R17" in nombres else c.base
    for n in nombres:
        if n != "R17":
            e = REGLAS[n](c, e)
    return e


def variantes(c: Caso):
    """{nombre: Estado}: cada regla sola, la secuencia acumulada en ORDEN y la completa (de las que quitan, con
    R23 al final) sin cada una."""
    out = {}
    for n in ["R16", *ORDEN]:
        out[n] = secuencia(c, [n])
    for i in range(2, len(ORDEN) + 1):
        out["+".join(ORDEN[:i])] = secuencia(c, ORDEN[:i])
    for n in QUITAN:
        out[f"todas-sin-{n}"] = secuencia(c, [x for x in QUITAN if x != n])
    for extra in EXTRAS:
        out["+".join(extra)] = secuencia(c, extra)
    return out


# Combinaciones y órdenes que no salen de ORDEN: las partes de R18, R18 antes que las demás y las que aguantan.
EXTRAS = [
    ["R18p"],
    ["R18l"],
    ["R19", "R22"],
    ["R19", "R22", "R23"],
    ["R19", "R22", "R18p"],
    ["R17", "R19", "R22", "R18p"],
    ["R18", "R19", "R22", "R20"],
    ["R19", "R22", "R20", "R18"],
]


def comprobar_cadena(c: Caso):
    """La copia de la cadena sin ganchos da lo mismo que el detector de F1."""
    e = cadena(c)
    return bool((e.mask == c.base.mask).all() and (e.level == c.base.level).all())


__all__ = ["Caso", "Estado", "analizar", "cadena", "comprobar_cadena", "replace", "secuencia", "variantes"]
