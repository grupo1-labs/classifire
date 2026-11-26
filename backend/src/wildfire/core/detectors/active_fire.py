"""Fuego activo del escenario 1 con tres niveles ("Fuego activo").

Qué es fuego lo decide la cadena del escenario 1 de R05, sobre la reflectancia y nunca sobre los DN:

1. La regla de semilla y candidato de R01 (la del benchmark, arXiv 2609.16199): las semillas crecen 2 pasos
   por los candidatos y se quitan los trozos de 1 px.
2. `semilla_255_b8a`: un B12 en 255 solo dice que la reflectancia llegaba al tope del render, así que solo
   siembra con el B8A del fondo de una llama. Si no, es un tejado o un suelo claro. Con la SWIR en render
   lineal no siembra nunca: ahí el tope es ρ ≥ 0,4, y no fuego (con `hcv`, ρ ≥ 0,79).
3. `destello`: se quita el trozo entero si tiene un reflejo especular cerca.

Con B11 medida (unas bandas en bruto) va la cadena E3 de R05: la regla de R01, `b12_b11`, que quita los trozos
sin ningún píxel que emita a 2,2 µm, y el destello ("Bandas en bruto y cadena E3"). La semilla del
255 no actúa: unas bandas no tienen render que las lleve a 255.

El nivel lo pone R11 sobre lo que queda: alto, la semilla física; medio, el crecimiento (`growth_only`);
bajo, el 255 sin firma física (`clipped`). Con la SWIR en JPEG, el crecimiento pasa a bajo (`growth_only` y
`jpeg`) y la semilla sigue en alto: el JPEG estropea lo que rodea a la semilla, no la semilla. El crecimiento
solo lee la SWIR: una True Color en JPEG no lo rebaja.

Aparte del nivel va la intensidad relativa (`intensity`, R03): otra dimensión, que no lo cambia.

El fuego sin nivel alto a más de 5 km del incendio principal sale de la capa, si se conoce la escala y salvo
que se desactive la cercanía. Lo decide el área quemada, que ancla el incendio principal en el fuego de nivel
alto (`burned_area`), y lo quita el análisis.
"""

import math
from dataclasses import dataclass, field
from typing import cast

import numpy as np
import numpy.typing as npt
from scipy import ndimage as ndi  # pyright: ignore[reportMissingTypeStubs]

from wildfire.core.detectors.base import (
    LEVEL_CODES,
    Detection,
    DetectionContext,
    LevelArray,
    NotApplicable,
    Requirements,
)
from wildfire.core.detectors.intensity import relative_intensity
from wildfire.core.models import LayerKind, Reason
from wildfire.core.scene import ASSUMED_SCALE_M, BoolArray, Scene

# Regla de R01 (render-a-reflectancia.md §5): la semilla y el candidato, por umbral y por cociente.
SEED_B12, SEED_RATIO = 0.35, 4
CANDIDATE_B12, CANDIDATE_RATIO = 0.25, 2
GROWTH_STEPS = 2  # por los lados, no en diagonal: la dilatación en cruz de la regla
MIN_PIXELS = 2
# R05, `semilla_255_b8a`: ajustado en el PNG del 24 jul y validado el 26 jul (falsos-positivos.md §4).
CLIPPED_SEED_B8A = 0.30
# R05, `destello`: una superficie lambertiana no pasa de 1 en el visible; un reflejo especular, sí. La
# holgura es un cuadrado de ceil(40 m / escala) px (2 px a 20 m y 1 px a 60 m), no un radio de 40 m.
GLINT_REFLECTANCE = 1.0
GLINT_MARGIN_M = 40
# R05, `b12_b11` (cadena E3): un trozo es fuego si algún píxel emite a 2,2 µm, ρ12 ≥ 1,4·ρ11 (R76 de HOTMAP,
# sin ajuste). Lo que solo refleja el sol tiene ρ12 ≲ ρ11. Se mira por trozo: en el núcleo de una llama
# intensa B12 satura y B11 sigue subiendo.
EMISSION_RATIO = 1.4

# Los trozos, en 8-vecindad como los del paso de medidas (que importa los detectores: no se importa de allí).
EIGHT = np.ones((3, 3), np.bool_)


def _glint_margin_px(scale_m: float) -> int:
    """La holgura del destello en píxeles con una escala: los 40 m hacia arriba (40 / 20 = 2 px, no 3 por el
    redondeo de la división)."""
    return math.ceil(GLINT_MARGIN_M / scale_m - 1e-9)


# Lo que comparten los métodos de las dos cadenas: la regla de R01 y el destello.
_SEED = "semilla con B12 ≥ 0,35 y B12/B8A ≥ 4"
_GROWTH = "crece 2 px por B12 ≥ 0,25 y B12/B8A ≥ 2"
_GLINT = "los que tienen un destello (visible ≥ 1) a 40 m o menos, redondeados a píxeles enteros"
_MAIN_FIRE = (
    "Con escala y salvo que se desactive la cercanía, sale el fuego sin nivel alto a más de 5 km del "
    "incendio principal, que anclan el fuego de nivel alto y el área quemada."
)
METHOD = (
    f"Regla de semilla y crecimiento sobre la reflectancia (R01): {_SEED}, o con B12 en 255 y B8A ≤ 0,30 "
    f"si la SWIR no está en render lineal; {_GROWTH}. Se quitan los trozos de 1 px y {_GLINT}: "
    f"{_glint_margin_px(ASSUMED_SCALE_M)} px sin escala (R05). Nivel alto: la semilla física; medio: el "
    "crecimiento; bajo: el 255 sin firma física y, con la SWIR en JPEG, el crecimiento (R11). "
    f"{_MAIN_FIRE}"
)
METHOD_E3 = (
    "Cadena E3 de R05, con la reflectancia medida de las bandas. Regla de semilla y crecimiento (R01): "
    f"{_SEED}; {_GROWTH}. Se quitan los trozos de 1 px, los que no tienen ningún píxel que emita "
    f"(B12 ≥ 1,4·B11, de HOTMAP) y {_GLINT}. Nivel alto: la semilla física; medio: el crecimiento (R11). "
    f"{_MAIN_FIRE}"
)
# Neutro, para cualquier capa que dependa de la SWIR: el panel lo enseña detrás del nombre de la capa.
SWIR_RENDER_ASSUMED_WARNING = (
    "Render del SWIR supuesto, no detectado: si la imagen usa otro, los umbrales no valen."
)
# El destello lee el visible de la True Color invertida: con otra inversa, no actúa (en lineal no pasa
# de 0,40) o actúa de más. Va detrás del de la SWIR.
TRUE_COLOR_RENDER_ASSUMED_WARNING = (
    "Render de la True Color supuesto, no detectado: el filtro de destellos puede fallar."
)


@dataclass(frozen=True)
class ActiveFire:
    name: str = "seed-growth"
    kind: LayerKind = "active_fire"
    # Las cinco bandas de los dos PNG: B12 y B8A para la regla, y el visible para el destello.
    requirements: Requirements = field(
        default_factory=lambda: Requirements(bands=("B12", "B8A", "B02", "B03", "B04"))
    )

    def detect(self, scene: Scene, context: DetectionContext) -> Detection | NotApplicable:
        b12, b8a = scene.bands["B12"], scene.bands["B8A"]
        b12_clipped = scene.clipped.get("B12", np.zeros(scene.valid.shape, np.bool_))
        # Lo que no es válido no siembra, no crece ni hace de destello: un rótulo blanco no es un reflejo.
        physical_seed = scene.valid & (b12 >= SEED_B12) & (b12 >= SEED_RATIO * b8a)
        e3 = uses_e3(scene)
        # Lo que dice la SWIR, una sola vez: lo leen la semilla del 255, los niveles y la intensidad.
        swir_jpeg, clipped_is_high = scene.swir.format == "jpeg", clipped_b12_is_high(scene)
        fire = _fire(scene, physical_seed, b12_clipped, e3, clipped_is_high)
        level, reasons = _levels(fire, physical_seed, b12_clipped, swir_jpeg=swir_jpeg)
        warnings: list[str] = []
        if scene.swir_render_assumed:
            warnings.append(SWIR_RENDER_ASSUMED_WARNING)
        if scene.true_color_render_assumed:
            warnings.append(TRUE_COLOR_RENDER_ASSUMED_WARNING)
        return Detection(
            mask=fire,
            level=level,
            method=METHOD_E3 if e3 else METHOD,
            reason_masks=reasons,
            warnings=warnings,
            warn_fragmented=False,  # el fuego es fino: avisaría siempre ("Fuego activo")
            intensity=relative_intensity(b12, fire, swir_jpeg=swir_jpeg, clipped_is_high=clipped_is_high),
        )


def uses_e3(scene: Scene) -> bool:
    """La cadena E3 de R05: la escena trae B11 con la reflectancia medida (unas bandas en bruto). La elige lo
    que trae la escena, no el número de escenario; si no, va la cadena del escenario 1."""
    return scene.radiometry == "measured" and "B11" in scene.bands


def clipped_b12_is_high(scene: Scene) -> bool:
    """Si un B12 en 255 dice ρ ≥ 0,79, el tope de hcv. Con la SWIR en render lineal solo dice ρ ≥ 0,4:
    ni siembra fuego ni es intensidad alta. Unas bandas no tienen render que las lleve a 255."""
    swir = scene.swir_render
    return swir is None or swir.name != "linear"


def _fire(
    scene: Scene, physical_seed: BoolArray, b12_clipped: BoolArray, e3: bool, clipped_is_high: bool
) -> BoolArray:
    """La cadena de R05: la regla de R01 con `semilla_255_b8a`, sin trozos de 1 px ni trozos junto a un
    destello. En la E3, también sin los trozos que no tienen ningún píxel que emita (`b12_b11`).

    Va en la caja de las semillas más lo que crecen y la holgura del destello, no en la imagen entera: el
    fuego no sale de ella, y un destello de fuera está más lejos que la holgura."""
    seed = physical_seed
    if clipped_is_high:  # en lineal, un 255 solo dice ρ ≥ 0,4
        seed = seed | (scene.valid & b12_clipped & (scene.bands["B8A"] <= CLIPPED_SEED_B8A))
    margin_px = _glint_margin_px(scene.filter_scale_m)
    fire = np.zeros_like(seed)
    crop = bounding_box(seed, GROWTH_STEPS + margin_px)
    if crop is None:
        return fire
    # Desde aquí, todo en la caja.
    b12, b8a = scene.bands["B12"][crop], scene.bands["B8A"][crop]
    candidate = seed[crop] | (scene.valid[crop] & (b12 >= CANDIDATE_B12) & (b12 >= CANDIDATE_RATIO * b8a))
    grown = _grow(seed[crop], candidate)
    labels, count = cast(tuple[npt.NDArray[np.int32], int], ndi.label(grown, EIGHT))  # pyright: ignore[reportUnknownMemberType]
    grown_labels = labels[grown]
    keep = np.bincount(grown_labels, minlength=count + 1) >= MIN_PIXELS  # la etiqueta 0 cuenta 0 px
    if e3:  # solo se miran los píxeles del fuego, no la caja entera
        emits = b12[grown] >= EMISSION_RATIO * scene.bands["B11"][crop][grown]
        keep &= np.bincount(grown_labels[emits], minlength=count + 1) > 0
    keep[labels[_near_glint(scene, crop, margin_px) & grown]] = False
    fire[crop] = keep[labels]
    return fire


def _grow(seed: BoolArray, candidate: BoolArray) -> BoolArray:
    """Las semillas crecen GROWTH_STEPS px por los candidatos, que las incluyen: la dilatación en cruz de la
    regla, por los lados y no en diagonal, con la máscara desplazada."""
    grown = seed
    for _ in range(GROWTH_STEPS):
        step = grown.copy()
        step[1:] |= grown[:-1]
        step[:-1] |= grown[1:]
        step[:, 1:] |= grown[:, :-1]
        step[:, :-1] |= grown[:, 1:]
        grown = step & candidate
    return grown


def _near_glint(scene: Scene, crop: tuple[slice, slice], margin_px: int) -> BoolArray:
    """En la caja, los píxeles a `margin_px` o menos, en cuadrado, de un reflejo especular: visible ≥ 1 en un
    píxel válido. Es la dilatación de R05 en una sola pasada, que no depende de cuántos reflejos haya (una
    nube saturada en la True Color también pasa de 1). Sin reflejos no hay nada que dilatar."""
    bands = scene.bands
    bright = (bands["B02"][crop] >= GLINT_REFLECTANCE) | (bands["B03"][crop] >= GLINT_REFLECTANCE)
    glint = scene.valid[crop] & (bright | (bands["B04"][crop] >= GLINT_REFLECTANCE))
    return dilate(glint, margin_px) if glint.any() else glint


def bounding_box(mask: BoolArray, margin: int) -> tuple[slice, slice] | None:
    """La caja de la máscara más `margin` px por cada lado, sin salir de la imagen; None si está vacía. Es
    `measures.vectorize.bounding_box`, que no se importa de allí: las medidas importan los detectores.

    Los detectores dilatan y erosionan en ella, no en la imagen entera, como la horquilla de las medidas."""
    rows, cols = np.flatnonzero(mask.any(axis=1)), np.flatnonzero(mask.any(axis=0))
    if not rows.size:
        return None
    height, width = mask.shape
    return (
        slice(max(int(rows[0]) - margin, 0), min(int(rows[-1]) + 1 + margin, height)),
        slice(max(int(cols[0]) - margin, 0), min(int(cols[-1]) + 1 + margin, width)),
    )


def dilate(mask: BoolArray, radius: int) -> BoolArray:
    """Los píxeles a `radius` px o menos, en cuadrado, de alguno de la máscara: `ndimage.maximum_filter` de
    lado 2·radius + 1, con fuera vacío."""
    return _square_filter(mask, radius, np.logical_or)


def erode(mask: BoolArray, radius: int) -> BoolArray:
    """Los píxeles con todo su cuadrado de lado 2·radius + 1 en la máscara: `ndimage.minimum_filter`, con
    fuera vacío. Junto al borde no queda nada."""
    return _square_filter(mask, radius, np.logical_and)


def _square_filter(mask: BoolArray, radius: int, op: np.ufunc) -> BoolArray:
    """`op` sobre cada cuadrado de lado 2·radius + 1, con fuera vacío. Es separable: las filas y luego las
    columnas, con la máscara desplazada. Cada pasada dobla el tramo, así que un radio de 40 px no pide 80."""
    shifts = _shifts(2 * radius + 1)
    rows: BoolArray = np.pad(mask, ((radius, radius), (0, 0)))
    for shift in shifts:
        rows = op(rows[:-shift], rows[shift:])
    cols: BoolArray = np.pad(rows, ((0, 0), (radius, radius)))
    for shift in shifts:
        cols = op(cols[:, :-shift], cols[:, shift:])
    return cols


def _shifts(side: int) -> list[int]:
    """Los desplazamientos que juntan tramos de 1 px en uno de `side`: los primeros doblan el tramo y el
    último completa lo que falta (5 px: 1, 2 y 1)."""
    shifts: list[int] = []
    span = 1
    while 2 * span <= side:
        shifts.append(span)
        span *= 2
    if span < side:
        shifts.append(side - span)
    return shifts


def _levels(
    fire: BoolArray, physical_seed: BoolArray, b12_clipped: BoolArray, swir_jpeg: bool
) -> tuple[LevelArray, dict[Reason, BoolArray]]:
    """Los niveles de R11 y los píxeles de cada motivo. Con la SWIR en JPEG, el nivel bajo junta el solo
    recorte (`clipped`) y el crecimiento (`growth_only` y `jpeg`), y cada píxel lleva los suyos."""
    clipped_only = fire & b12_clipped & ~physical_seed
    growth_only = fire & ~physical_seed & ~b12_clipped
    level = np.zeros(fire.shape, np.uint8)
    level[fire & physical_seed] = LEVEL_CODES["high"]
    level[growth_only] = LEVEL_CODES["low" if swir_jpeg else "nominal"]
    level[clipped_only] = LEVEL_CODES["low"]
    reasons: dict[Reason, BoolArray] = {"clipped": clipped_only, "growth_only": growth_only}
    if swir_jpeg:
        reasons["jpeg"] = growth_only
    return level, reasons
