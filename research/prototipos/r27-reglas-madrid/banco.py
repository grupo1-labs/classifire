"""R27: las reglas candidatas de la noche (R16–R23) y la de R25, tal cual, sobre la cadena de F1 de hoy.

Copia de `research/prototipos/r24-validacion/banco.py` (R24) con dos cambios:

- las reglas se cargan de los prototipos originales del repo (`r17-orillas/reglas.py`…), no de las copias de R24
  (son iguales byte a byte salvo un import de R20);
- se añade la regla de R25, `trozos_claros` (`research/prototipos/r25-madrid/regla_trozos_claros.py`).

Cada caso se carga y se detecta una vez (`analizar`); `variantes` aplica cada regla sola y las combinaciones de
`COMBINACIONES`. R17 va dentro de la cadena (sus tres ganchos), así que rehace el área quemada con `cadena`; las
demás van sobre la máscara final, después del cierre. El nivel se mantiene como en F1: una regla que quita deja su
nivel a 0; lo que añade R23 entra como «posible».
"""

import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
PROTOS = AQUI.parent
REPO = AQUI.parents[2]
sys.path.insert(0, str(REPO / "backend"))

from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements  # noqa: E402
from wildfire.core.detectors import burned_area as ba  # noqa: E402
from wildfire.core.detectors.base import LEVEL_CODES  # noqa: E402
from wildfire.core.detectors.nbr import PROBABLE, THRESHOLD  # noqa: E402

ALTO, POSIBLE = LEVEL_CODES["high"], LEVEL_CODES["nominal"]


def _modulo(nombre, ruta):
    """Carga un prototipo por ruta con un nombre único (tres de ellos se llaman `reglas.py`)."""
    sys.path.insert(0, str(ruta.parent))  # R20 importa `rasgos` de su carpeta
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.path.remove(str(ruta.parent))
    return mod


def _r25():
    """R25 aún puede estar solo en otro worktree si no se ha subido."""
    for base in (PROTOS, Path("~/noche/r25/wt/research/prototipos")):
        if (base / "r25-madrid/regla_trozos_claros.py").exists():
            return base / "r25-madrid"
    raise FileNotFoundError("r25-madrid/regla_trozos_claros.py")


R25_DIR = _r25()
r17 = _modulo("r17_reglas", PROTOS / "r17-orillas/reglas.py")
r18 = _modulo("r18_regla", PROTOS / "r18-trozos-sueltos/regla.py")
r19 = _modulo("r19_regla", PROTOS / "r19-cicatriz-vieja/regla.py")
r20 = _modulo("r20_regla", PROTOS / "r20-pasto-seco/regla.py")
r22 = _modulo("r22_reglas", PROTOS / "r22-trampas/reglas.py")
r23 = _modulo("r23_reglas", PROTOS / "r23-omision/reglas.py")
r25 = _modulo("r25_trozos_claros", R25_DIR / "regla_trozos_claros.py")


@dataclass(frozen=True)
class Estado:
    """El área quemada en un punto de la secuencia: máscara y nivel."""

    mask: np.ndarray
    level: np.ndarray


@dataclass
class Caso:
    scene: object
    fire: np.ndarray
    smoke: np.ndarray
    base: Estado  # la salida del detector de F1, tal cual
    domain: np.ndarray
    nbr: np.ndarray  # el de lo rellenado, como F1
    suma: np.ndarray
    scale_m: float
    _r17: Estado | None = None


def detectar(scene):
    dets = {}
    for d in REGISTRY:
        r = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
        if hasattr(r, "mask"):
            dets[d.kind] = r
    return dets


def analizar(scene, dets):
    burned = dets["burned_area"]
    fire = dets["active_fire"].mask if "active_fire" in dets else np.zeros(scene.valid.shape, bool)
    smoke = dets["smoke"].mask if "smoke" in dets else np.zeros(scene.valid.shape, bool)
    domain, (b04, b8a, b12) = ba._fill_overlay(scene)
    suma = b8a + b12
    nbr = np.divide(b8a - b12, suma, out=np.zeros_like(suma), where=suma > 0)
    return Caso(
        scene,
        fire,
        smoke,
        Estado(burned.mask.copy(), burned.level.copy()),
        domain,
        nbr,
        suma,
        scene.filter_scale_m,
    )


def cadena(c: Caso, orilla=False, main_fire_only=True):
    """`BurnedArea.detect` paso a paso (copia de `comun.cadena` de R17, vía R24), con los ganchos de R17."""
    scene, fire = c.scene, c.fire
    domain, (b04, b8a, b12) = ba._fill_overlay(scene)
    nbr, total = c.nbr, c.suma
    burned = domain & (nbr < THRESHOLD) & (total >= ba.UNDEFINED_SUM)
    o = r17.orilla_de_agua(b04, b8a, b12, domain, fire, scene.filter_scale_m) if orilla else None
    if o is not None:
        burned &= ~o.quitar
    comps = ba._components(burned, fire, b04, b8a)
    keep = ~ba._without_char(comps)
    if o is not None:
        keep &= ~r17.trozos_de_orilla(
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


def comprobar_cadena(c: Caso):
    """La copia de la cadena sin ganchos da lo mismo que el detector de F1."""
    e = cadena(c)
    return bool((e.mask == c.base.mask).all() and (e.level == c.base.level).all())


# ---------------------------------------------------------------- las reglas, con una firma común
# regla(caso, estado) -> estado nuevo. R17 no es una regla sobre la máscara: es la cadena con ganchos.


def _quitar(e: Estado, quitar):
    quitar = quitar & e.mask
    return Estado(e.mask & ~quitar, np.where(quitar, 0, e.level).astype(e.level.dtype))


def regla_r18(c, e):
    return _quitar(e, r18.quitar_sueltos(e.mask, e.level, c.fire, c.scale_m).quitado)


def regla_r18p(c, e):
    """Solo la parte «< 1 ha» de R18 (la regla de R16)."""
    return _quitar(e, r18.quitar_sueltos(e.mask, e.level, c.fire, c.scale_m, lejos_m=float("inf")).quitado)


def regla_r18l(c, e):
    """Solo la parte «a más de 1 km de un probable» de R18."""
    return _quitar(e, r18.quitar_sueltos(e.mask, e.level, c.fire, c.scale_m, min_ha=0.0).quitado)


def regla_r19(c, e):
    b = c.scene.bands
    return _quitar(e, r19.trozos_viejos(e.mask, b["B8A"], b["B12"]))


def regla_r20(c, e):
    return _quitar(e, r20.trozo_debil(e.mask, c.fire, c.scene.bands)[1])


def regla_r22(c, e):
    _, q = r22.trozo_sin_carbon_semilla_cerca(
        c.scene.bands, c.scene.valid, c.scale_m, c.fire.copy(), e.mask.copy()
    )
    return _quitar(e, e.mask & ~q)


def regla_r23(c, e):
    nueva = r23.recuperar_borde(e.mask, c.nbr, c.suma, c.domain, c.scale_m)
    level = e.level.copy()
    level[nueva & ~e.mask] = POSIBLE
    return Estado(nueva, level)


def regla_r25(c, e, brillo_max=r25.BRILLO_MAX):
    b = c.scene.bands
    queda = r25.quitar_claros(
        e.mask, c.fire, c.smoke, b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], brillo_max=brillo_max
    )
    return _quitar(e, e.mask & ~queda)


def regla_r25_013(c, e):
    """La variante de 0,13 que R25 recomienda si F1 la adopta antes de R24 (pregunta 2 de R25)."""
    return regla_r25(c, e, 0.13)


REGLAS = {
    "R18": regla_r18,
    "R18p": regla_r18p,
    "R18l": regla_r18l,
    "R19": regla_r19,
    "R20": regla_r20,
    "R22": regla_r22,
    "R23": regla_r23,
    "R25": regla_r25,
    "R25b": regla_r25_013,
}
SOLAS = ["R17", "R18", "R18p", "R18l", "R19", "R20", "R22", "R23", "R25", "R25b"]
# Las combinaciones: la recomendación de R24 (R19 → R22, y R23 al final), lo que añadiría R25 o la parte «< 1 ha»
# de R18 encima, y todas las que quitan juntas (como R24: R17 dentro, R19, R22, R20, R18).
COMBINACIONES = [
    ["R19", "R22"],
    ["R19", "R22", "R23"],
    ["R19", "R22", "R25"],
    ["R19", "R22", "R25", "R23"],
    ["R19", "R22", "R18p"],
    ["R17", "R19", "R22", "R20", "R18"],
]


def _r19_con(f):
    return lambda c, e: _quitar(
        e,
        r19.trozos_viejos(
            e.mask,
            c.scene.bands["B8A"],
            c.scene.bands["B12"],
            nir_min=r19.NIR_MIN * f,
            swir_min=r19.SWIR_MIN * f,
        ),
    )


def _r22_con(f):
    def regla(c, e):
        _, q = r22.trozo_sin_carbon_semilla_cerca(
            c.scene.bands,
            c.scene.valid,
            c.scale_m,
            c.fire.copy(),
            e.mask.copy(),
            bai_minimo=r22.BAI_MINIMO * f,
        )
        return _quitar(e, e.mask & ~q)

    return regla


# Sensibilidad (no es un reajuste: mide el margen). R19 a ±10 % (su sesión avisa de un precipicio cerca) y R22 a
# ±20 % del BAI mínimo (≈ ±10 % de distancia al punto del carbón). Quitan más: R19 × 0,9 y R22 × 1,2.
REGLAS.update(
    {"R19x0.9": _r19_con(0.9), "R19x1.1": _r19_con(1.1), "R22x0.8": _r22_con(0.8), "R22x1.2": _r22_con(1.2)}
)
SENSIBILIDAD = [
    ["R19x0.9"],
    ["R19x1.1"],
    ["R22x0.8"],
    ["R22x1.2"],
    ["R19", "R22"],
    ["R19x0.9", "R22x1.2"],
    ["R19x1.1", "R22x0.8"],
]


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


def variantes(c: Caso, tiempos=None, sensibilidad=False):
    """{nombre: Estado}: cada regla sola y las combinaciones (o, con `sensibilidad`, las de SENSIBILIDAD).
    `tiempos`, si se da, recibe los segundos de cada regla sola."""
    import time

    if sensibilidad:
        return {"+".join(comb): secuencia(c, comb) for comb in SENSIBILIDAD}
    out = {}
    for n in SOLAS:
        t0 = time.perf_counter()
        out[n] = secuencia(c, [n])
        if tiempos is not None:
            tiempos[n] = round(time.perf_counter() - t0, 3)
    for comb in COMBINACIONES:
        out["+".join(comb)] = secuencia(c, comb)
    return out
