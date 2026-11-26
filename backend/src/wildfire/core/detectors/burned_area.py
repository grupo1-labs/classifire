"""Área quemada limpia del escenario 1 ("Área quemada").

La cadena del escenario 1 de R05 (`research/prototipos/r5-falsos-positivos/cadena.py`), con sus umbrales,
sobre la reflectancia y en este orden, con el carbón absoluto de R22 tras el cierre y, al final, la regla de
los trozos sueltos de R18:

1. `superposicion_rellenar`: cada píxel de lo dibujado encima toma las bandas del píxel sin dibujo más
   cercano y, con ellas, su clase y su nivel, si ese píxel es válido. Si es el relleno sin dato, se queda
   fuera como él; la barra cuenta como dibujo al buscar el vecino (R05, `rellenar_superposicion`). Desde
   aquí, el área quemada trabaja sobre los píxeles válidos y lo rellenado.
2. `nbr_indefinido`: el NBR del detector de referencia (< −0,1), salvo donde B8A + B12 < 0,1 (agua y
   sombras), donde el cociente no significa nada. Con la imagen situada, tampoco en el agua permanente de
   JRC Global Surface Water (`Scene.permanent_water`): el agua con humo encima ya no baja de ese umbral y
   tiene el NBR negativo. Queda fuera del dominio, así que tampoco la rellena el cierre. Sin la guarda de
   500 m alrededor del fuego que se probó antes: aquella iba con el agua máxima, que tiene orilla seca; la
   permanente no se quema.
3. `cercania_evento`: fuera los trozos a más de 5 km del incendio principal. Lo anclan lo seguro: el fuego
   activo de nivel alto y el trozo mayor, y un trozo de ≥ 30 ha con carbón como él si queda encadenado, a
   5 km o menos de ellos o de otro encadenado. Sin escala, el de ≥ 30 ha ancla solo: los 5 km supuestos
   pueden ser menos en el terreno (3 km a 12 m/px), y la cadena partiría una cicatriz. Sin fuego activo de
   nivel alto, el trozo que ancla es el mayor con carbón, el mayor que no quitan los pasos 4 y 6, cada trozo
   por sí solo y antes del cierre, y solo si mide 30 ha o más. Un aviso cuenta lo que vuelve al desactivar la
   cercanía: los trozos que no quitan ya el paso 4 ni, cada uno por sí solo, el 6. El fuego activo a más de
   5 km del incendio principal (el ancla y lo quemado que se queda) también sale, con su aviso: el análisis lo
   quita de su capa (`Detection.far_fire`). Sin escala no sale: quitaría llamas reales.
4. `componente_sin_carbon`: fuera los trozos que no tocan el fuego activo, con menos carbón que los que sí.
5. `cierre_40m`: un cierre de 40 m devuelve los huecos pequeños, como posible.
6. `trozo_sin_carbon_semilla_cerca` de R22: fuera los trozos, ya con el cierre, sin
   carbón en absoluto: su BAI en el cuantil 0,9 no llega a 100. De uno que toca una semilla física de fuego
   activo se queda lo que está a 500 m o menos de ella: un punto caliente en una ciudad no salva el barrio.
   Quita pasto seco, rastrojo, tejados, tierra arada y las minas que no son oscuras como el carbón, también
   sin fuego activo, cuando el paso 4 no tiene con qué comparar. Va después del cierre porque antes el
   área quemada aún está partida en trozos de baja severidad, sin carbón: ahí perdía hasta un 3,24 % del
   incendio. El umbral es de reflectancia absoluta: con el render de una de las dos imágenes supuesto, no
   actúa (R26), y el método lo dice.
7. Los trozos sueltos (R18, `quitar_sueltos` con `atenuar`) pasan a bajo, sin salir del
   área quemada: los trozos, ya con el cierre, todo posibles, sin fuego activo a 1 px y de menos de 1 ha o a
   más de 1 km de todo trozo con probable. La web los dibuja sin relleno y deja ocultarlos; el área los sigue
   contando.

Sin nada que ancle (ni fuego activo de nivel alto ni un trozo con carbón de 30 ha o más), la imagen no muestra
un incendio: no hay incendio principal, así que el paso 3 no quita nada, y todo lo marcado
pasa a bajo, con un aviso. Antes, sin fuego de nivel alto, anclaba el trozo mayor, tuviera carbón o no. En las
imágenes sin incendio de R35 (rastrojo, tierra arada, una mina), no lo tenía: anclaba, el paso 6 lo quitaba
después, y el aviso del paso 3 hablaba de un incendio principal que no se veía. Con un trozo así mayor que la
cicatriz y a más de 5 km de ella, la cicatriz salía por lejana. Con fuego de nivel alto sigue anclando el
trozo mayor.

Con B11 medida (unas bandas en bruto) es la cadena E3 de R05: la misma sin el paso 1. No hace falta quitarlo:
unas bandas no traen nada dibujado encima, así que no actúa ("Bandas en bruto y cadena E3").

Los niveles van por tramos de NBR, como en el detector de referencia: probable por debajo de −0,25 y
posible hasta −0,1. Bajo, los trozos sueltos y, sin incendio, todo.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import NamedTuple, cast

import numpy as np
import numpy.typing as npt
from scipy import ndimage as ndi  # pyright: ignore[reportMissingTypeStubs]
from scipy.sparse import coo_matrix  # pyright: ignore[reportMissingTypeStubs]
from scipy.sparse.csgraph import connected_components  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]
from scipy.spatial import KDTree  # pyright: ignore[reportMissingTypeStubs]

from wildfire.core.detectors.active_fire import (
    EIGHT,
    SEED_B12,
    SEED_RATIO,
    SWIR_RENDER_ASSUMED_WARNING,
    bounding_box,
    dilate,
    erode,
    uses_e3,
)
from wildfire.core.detectors.base import (
    LEVEL_CODES,
    Detection,
    DetectionContext,
    FarFire,
    LevelArray,
    NotApplicable,
    Requirements,
)
from wildfire.core.detectors.nbr import PROBABLE, THRESHOLD
from wildfire.core.models import LayerKind
from wildfire.core.scene import ASSUMED_SCALE_M, BoolArray, FloatArray, Scene

Labels = npt.NDArray[np.int32]
Indices = npt.NDArray[np.intp]

# Los umbrales de R05 (falsos-positivos.md §4 y `tabla_umbrales` de resultados_cadena.json).
UNDEFINED_SUM = 0.1  # `nbr_indefinido`: el mayor valor redondo sin quemado de EMS el 24 jul
MAIN_FIRE_RADIUS_M = 5000  # `cercania_evento`: el menor radio que no sube la omisión el 26 jul
# Un trozo así, con carbón y encadenado, ancla el incendio principal: lo menor de EFFIS. Sin fuego activo de
# nivel alto, ancla el trozo mayor con carbón, y solo si mide esto.
ANCHOR_MIN_HA = 30
CHAR_RATIO = 0.3  # con carbón: la mitad del trozo con BAI ≥ 0,3 × la mediana del trozo de referencia
CLOSING_M = 40  # `cierre_40m`: redondeado a píxeles, 2 px a 20 m y 1 px a 60 m
LOOSE_SMALL_HA = 1  # un trozo suelto, de R18 (trozos-sueltos.md §4): por debajo, pequeño…
LOOSE_FAR_M = 1000  # … o, a más de esto de todo trozo con probable, lejos
# `trozo_sin_carbon_semilla_cerca` de R22 (trampas-sin-incendio.md §4): un trozo tiene carbón si su BAI en el
# cuantil 0,9 llega a 100, a 0,1 del punto del carbón en el plano rojo–NIR.
CHAR_QUANTILE = 0.9
CHAR_MIN_BAI = 100
SEED_RADIUS_M = 500  # de un trozo sin carbón con una semilla física de fuego, lo que se queda a su alrededor


def _anchor_px(scale_m: float) -> float:
    """Los píxeles de 30 ha con una escala: 750 a 20 m/px."""
    return ANCHOR_MIN_HA * 1e4 / scale_m**2


def _closing_px(scale_m: float) -> int:
    """El radio del cierre de 40 m en píxeles con una escala, redondeado: 2 px a 20 m y 0 (sin cierre) a
    100 m."""
    return round(CLOSING_M / scale_m)


# Las dos cadenas comparten los pasos: E3 solo quita el relleno de lo dibujado encima, que unas bandas no
# traen.
_UNTIL_CLOSING = (
    "NBR = (B8A − B12) / (B8A + B12) < −0,1, salvo el agua y las sombras (B8A + B12 < 0,1). Se quitan los "
    "trozos a más de 5 km del incendio principal, salvo que se desactive la cercanía: lo anclan el fuego "
    "activo de nivel alto, el trozo mayor y los de 30 ha o más con carbón como él, encadenados a 5 km o "
    "menos si se conoce la escala. También se quitan los que no tocan el fuego activo con menos "
    "carbón (BAI) que él. Un cierre de 40 m, redondeado a píxeles "
    f"({_closing_px(ASSUMED_SCALE_M)} px sin escala), devuelve los huecos pequeños."
)
_WITHOUT_CHAR = (
    "Después, se quitan los trozos sin carbón (R22): su décima parte más carbonizada no llega a BAI 100. De "
    "uno con una semilla física de fuego activo encima se queda lo que está a 500 m o menos de ella."
)
# El umbral del carbón es de reflectancia absoluta: con otro render no vale (R26).
_WITHOUT_CHAR_SKIPPED = (
    "Con el render de la True Color o de la SWIR supuesto, no se quitan los trozos sin carbón (R22: su "
    "décima parte más carbonizada no llega a BAI 100), porque el umbral es de reflectancia absoluta."
)
_LEVELS = (
    "Probable: NBR < −0,25; posible: el resto y lo que añade el cierre; bajo: los trozos sueltos, todo "
    "posibles, sin fuego activo a 1 px y de menos de 1 ha o a más de 1 km de todo trozo con probable."
)

_NO_MAIN_FIRE = (
    f"Sin fuego activo de nivel alto, ancla el trozo mayor con carbón, y solo si mide {ANCHOR_MIN_HA} ha o "
    f"más ({round(_anchor_px(ASSUMED_SCALE_M))} px sin escala). Sin nada que ancle no hay incendio: todo es "
    "bajo."
)
_CHAIN = "Cadena del escenario 1 de R05 sobre la reflectancia"
METHOD = f"{_CHAIN}: {_UNTIL_CLOSING} {_WITHOUT_CHAR} {_LEVELS} {_NO_MAIN_FIRE}"
METHOD_RENDER_ASSUMED = f"{_CHAIN}: {_UNTIL_CLOSING} {_WITHOUT_CHAR_SKIPPED} {_LEVELS} {_NO_MAIN_FIRE}"
PERMANENT_WATER = (
    "Con la imagen situada, el agua permanente de JRC Global Surface Water (agua el 90 % de los meses o más) "
    "no es quemado, ni la rellena el cierre."
)
METHOD_E3 = (
    "Cadena E3 de R05 sobre la reflectancia medida de las bandas: "
    f"{_UNTIL_CLOSING} {_WITHOUT_CHAR} {_LEVELS} {_NO_MAIN_FIRE}"
)
NO_MAIN_FIRE_WARNING = (
    f"Sin incendio: ni fuego activo de nivel alto ni un trozo con carbón de {ANCHOR_MIN_HA} ha o más. Lo "
    "marcado queda en nivel bajo."
)


class Pieces(NamedTuple):
    """Los trozos (8-vecindad) de una máscara como una lista de píxeles, más la imagen de sus etiquetas
    (`labels`: 0 fuera y el trozo + 1 dentro). Los demás campos, como en `Components`."""

    labels: Labels
    pixels: Indices
    label: Labels
    sizes: Indices


class Components(NamedTuple):
    """Los trozos de lo quemado como una lista de píxeles: las cuentas por trozo no recorren la imagen entera.

    - `pixels`: el índice plano de cada píxel quemado, y `label`, su trozo (de 0 en adelante, sin fondo).
    - `sizes`: los píxeles de cada trozo.
    - `bai`: el BAI de cada píxel quemado.
    - `on_fire`: por trozo, si tiene fuego activo encima.
    """

    pixels: Indices
    label: Labels
    sizes: Indices
    bai: FloatArray
    on_fire: BoolArray


class MainFire(NamedTuple):
    """Lo que la cercanía deja fuera del incendio principal: por trozo de lo quemado, si está lejos (`far`), y
    el fuego activo lejos, con su aviso (`far_fire`)."""

    far: BoolArray
    far_fire: FarFire | None


@dataclass(frozen=True)
class BurnedArea:
    name: str = "nbr-clean"
    kind: LayerKind = "burned_area"
    # B8A y B12 para el NBR, y B04 y B8A para el carbón (BAI).
    requirements: Requirements = field(default_factory=lambda: Requirements(bands=("B04", "B8A", "B12")))

    def detect(self, scene: Scene, context: DetectionContext) -> Detection | NotApplicable:
        domain, (b04, b8a, b12) = _fill_overlay(scene)
        if scene.permanent_water is not None:  # sin `&=`: el dominio puede ser `scene.valid`
            domain = domain & ~scene.permanent_water
        total = b8a + b12
        nbr = np.divide(b8a - b12, total, out=np.zeros_like(total), where=total > 0)
        burned = domain & (nbr < THRESHOLD) & (total >= UNDEFINED_SUM)
        fire_detection = context.detections.get("active_fire")
        fire = high_fire = np.zeros_like(burned)
        if fire_detection is not None:
            fire, high_fire = fire_detection.mask, fire_detection.level == LEVEL_CODES["high"]
        components = _components(burned, fire, b04, b8a)

        # El carbón compara con todo el fuego activo, también el lejano: sale igual antes o después de la
        # cercanía.
        keep = ~_without_char(components)
        # Por trozo y sin el cierre, si tiene carbón en absoluto (R22). Es de reflectancia absoluta: con un
        # render supuesto no actúa (R26), y cuenta como que sí.
        render_assumed = scene.true_color_render_assumed or scene.swir_render_assumed
        label, bai, sizes = components.label, components.bai, components.sizes
        charred = np.ones_like(keep) if render_assumed else _charred(label, bai, sizes)
        # Con fuego de nivel alto, ancla con él el trozo mayor. Sin él, el mayor con
        # carbón, y solo con 30 ha o más: sin ninguno no hay incendio principal.
        high = bool(high_fire.any())
        if high:
            anchor = _anchor(sizes, np.ones_like(keep), 0)
        else:
            anchor = _anchor(sizes, keep & charred, _anchor_px(scene.filter_scale_m))
        no_main_fire = anchor is None and not high
        warnings = [SWIR_RENDER_ASSUMED_WARNING] if scene.swir_render_assumed else []
        far_fire = None
        if context.main_fire_only and not no_main_fire:
            known_scale = scene.scale_m is not None
            main = _main_fire(
                components,
                burned,
                fire,
                high_fire,
                keep,
                anchor,
                scene.filter_scale_m,
                known_scale=known_scale,
            )
            far = main.far & keep
            keep &= ~far
            # El aviso solo cuenta lo que vuelve al desactivar la cercanía: ni lo que quita el carbón de R05
            # ni lo que quitaría el de R22. Un trozo lejano no tiene una semilla encima, que es fuego de nivel
            # alto y lo anclaría.
            far &= charred
            if far.any():
                warnings.append(_far_warning(int(far.sum()), int(components.sizes[far].sum())))
            far_fire = main.far_fire
        burned = np.zeros_like(burned)
        burned.flat[components.pixels[keep[components.label]]] = True

        closed = _close(burned, domain, scene.filter_scale_m)
        if not render_assumed:
            closed = _charred_or_seeded(closed, (b04, b8a, b12), fire, scene.filter_scale_m)
            burned &= closed
        level = np.zeros(closed.shape, np.uint8)
        if no_main_fire:
            level[closed] = LEVEL_CODES["low"]
            if closed.any():
                warnings.append(NO_MAIN_FIRE_WARNING)
        else:
            level[closed] = LEVEL_CODES["nominal"]  # posible, también lo que añade el cierre
            level[burned & (nbr < PROBABLE)] = LEVEL_CODES["high"]
            loose = _loose_component_pixels(closed, level, fire, scene.filter_scale_m)
            level.flat[loose] = LEVEL_CODES["low"]
        method = METHOD_E3 if uses_e3(scene) else METHOD_RENDER_ASSUMED if render_assumed else METHOD
        if scene.permanent_water is not None:
            method = f"{method} {PERMANENT_WATER}"
        return Detection(
            mask=closed,
            level=level,
            method=method,
            reason_masks={"gap_filled": closed & ~burned},  # lo que añade el cierre
            warnings=tuple(warnings),
            far_fire=far_fire,
        )


def _fill_overlay(scene: Scene) -> tuple[BoolArray, tuple[FloatArray, FloatArray, FloatArray]]:
    """`superposicion_rellenar`: el dominio del área quemada y sus bandas (B04, B8A y B12). Cada píxel de lo
    dibujado encima toma el píxel sin dibujo más cercano si es válido; si es el relleno sin dato, se queda
    fuera como él. Sin nada dibujado, o sin nada válido de donde tomarlo, la escena tal cual.

    Como en R05, la barra cuenta como dibujo al buscar el vecino, y después se queda fuera: la fila que
    oscurece, que la carga marca como dibujada encima, toma la imagen de debajo. Solo la descarga básica
    trae lo dibujado encima, y su barra son las filas de arriba sin imagen."""
    bands = (scene.bands["B04"], scene.bands["B8A"], scene.bands["B12"])
    if scene.overlay is None or not scene.overlay.any() or not scene.valid.any():
        return scene.valid, bands
    bar = int(np.argmax(scene.has_image.any(axis=1)))
    drawn = scene.overlay.copy()
    drawn[:bar] = True
    nearest = cast(
        npt.NDArray[np.int32],
        ndi.distance_transform_edt(  # pyright: ignore[reportUnknownMemberType]
            drawn, return_distances=False, return_indices=True
        ),
    )
    rows, cols = nearest[0], nearest[1]  # fuera de lo dibujado y de la barra, el propio píxel
    b04, b8a, b12 = (band[rows, cols] for band in bands)
    domain = scene.valid[rows, cols]
    domain[:bar] = False
    return domain, (b04, b8a, b12)


def _pieces(mask: BoolArray) -> Pieces:
    """Los trozos de una máscara. Sus píxeles salen de la máscara, no de las etiquetas: recorrer la matriz
    booleana cuesta la décima parte (Ávila-Madrid, 88 → 9 ms)."""
    labels, count = cast(tuple[Labels, int], ndi.label(mask, EIGHT))  # pyright: ignore[reportUnknownMemberType]
    pixels = np.flatnonzero(mask)
    label = labels.ravel()[pixels] - 1
    return Pieces(labels, pixels, label, np.bincount(label, minlength=count))


def _components(burned: BoolArray, fire: BoolArray, b04: FloatArray, b8a: FloatArray) -> Components:
    labels, pixels, label, sizes = _pieces(burned)
    on_fire = np.zeros(sizes.size, np.bool_)
    on_fire[labels[fire & burned] - 1] = True
    return Components(pixels, label, sizes, _bai(b04, b8a, pixels), on_fire)


def _bai(b04: FloatArray, b8a: FloatArray, pixels: Indices) -> FloatArray:
    """El BAI de Chuvieco et al. (2002) de unos píxeles, por su índice plano, como en R05: la inversa de la
    distancia al punto del carbón (rojo 0,1; NIR 0,06). Cuanto más alto, más carbón."""
    red, nir = b04.ravel()[pixels], b8a.ravel()[pixels]
    return (1 / np.maximum((0.1 - red) ** 2 + (0.06 - nir) ** 2, 1e-6)).astype(np.float32, copy=False)


def _charred(label: Labels, bai: FloatArray, sizes: Indices) -> BoolArray:
    """Por trozo, si tiene carbón en absoluto (R22, `trozo_sin_carbon`): su BAI en el cuantil 0,9 llega a 100.
    `label` y `bai` van por píxel de los trozos, y `sizes`, por trozo.

    El cuantil de R22 es el valor ordenado en la posición round(0,9 · (n − 1)): llega a 100 si a lo sumo esa
    posición de valores queda por debajo. Así no hay que ordenar nada."""
    position = np.round(CHAR_QUANTILE * (sizes - 1))
    return np.bincount(label[bai >= CHAR_MIN_BAI], minlength=sizes.size) >= sizes - position


def _with_char(components: Components, reference: BoolArray) -> BoolArray:
    """Por trozo, si tiene carbón como la referencia (sus píxeles, en la lista): la mitad de sus píxeles con
    BAI ≥ 0,3 × la mediana de la referencia (R05, `cicatriz.sin_carbon`)."""
    charred = components.bai >= CHAR_RATIO * np.median(components.bai[reference])
    return np.bincount(components.label[charred], minlength=components.sizes.size) >= 0.5 * components.sizes


def _anchor(sizes: Indices, eligible: BoolArray, min_px: float) -> int | None:
    """El trozo mayor de los que no quita el carbón (`eligible`), si mide `min_px` o más: el que ancla el
    incendio principal. None si no hay ninguno."""
    if not eligible.any():
        return None
    piece = int(np.flatnonzero(eligible)[np.argmax(sizes[eligible])])
    return piece if sizes[piece] >= min_px else None


def _main_fire(
    components: Components,
    burned: BoolArray,
    fire: BoolArray,
    high_fire: BoolArray,
    keep: BoolArray,
    anchor: int | None,
    scale_m: float,
    *,
    known_scale: bool,
) -> MainFire:
    """`cercania_evento`. El ancla es el fuego activo de nivel alto y el trozo `anchor`: el mayor o, sin fuego
    de nivel alto, el mayor con carbón. Un trozo de ≥ 30 ha con carbón como el suyo también ancla si queda
    encadenado: a 5 km o menos del ancla o de otro encadenado.
    Sin escala conocida (`known_scale`), los 5 km supuestos pueden ser menos en el terreno (3 km a 12 m/px),
    y la cercanía es la de antes: ancla todo el fuego activo, un trozo de ≥ 30 ha con carbón
    ancla solo y no sale ningún fuego. Con la regla nueva, sin escala, se perdía lo quemado real de
    cicatrices partidas, como en Tenerife 2023 con los 60 m/px supuestos de antes. La regla nueva vale sin
    escala cuando, con los 20 m/px supuestos, ningún caso de las baterías de prueba pierda
    más del 1 %: aún no se ha medido.

    - Un trozo de fuego activo está lejos si no tiene ningún píxel a 5 km o menos del incendio principal: el
      ancla y lo quemado que se queda (`keep`, sin lo lejano). Nunca es de nivel alto, que es ancla.
    - Un trozo de lo quemado está lejos si no tiene ningún píxel a 5 km o menos del ancla ni fuego activo
      que se quede encima: con el de nivel alto nunca lo está, y con el de nivel bajo, según su fuego.

    Sin ancla (ni fuego de nivel alto ni `anchor`) no hay incendio principal, y nada está lejos.

    Los árboles k-d llevan solo el borde de cada trozo, donde cae siempre su píxel más cercano a otro
    trozo: con los trozos enteros tarda el triple. Hay uno por ronda de la cadena, con lo que se une al ancla
    en ella: ningún píxel entra en dos árboles, y ningún trozo consulta dos veces el mismo."""
    height, width = burned.shape
    radius = MAIN_FIRE_RADIUS_M / scale_m
    anchor_fire = high_fire if known_scale else fire
    sizes, label, pixels = components.sizes, components.label, components.pixels
    edge = _edge(burned).ravel()[pixels]  # por píxel de la lista, si está en el borde de su trozo
    on_anchor_fire = np.zeros(sizes.size, np.bool_)
    on_anchor_fire[label[anchor_fire.ravel()[pixels]]] = True
    anchored = np.zeros(sizes.size, np.bool_)
    chainable = np.zeros(sizes.size, np.bool_)
    if anchor is not None:
        chainable = _with_char(components, label == anchor) & (sizes >= _anchor_px(scale_m))
        anchored[anchor] = True
        anchored |= chainable & (
            on_anchor_fire | (not known_scale)
        )  # con fuego de nivel alto encima, a 0 m del ancla
    trees: list[KDTree] = []
    joined = np.concatenate((pixels[anchored[label] & edge], np.flatnonzero(anchor_fire)))
    while joined.size:  # cada ronda, un árbol con lo que se acaba de unir al ancla
        trees.append(_tree(joined, width))
        pending = (chainable & ~anchored)[label] & edge
        chained = _near(trees[-1:], pixels[pending], label[pending], anchored, width, radius) & ~anchored
        anchored |= chained
        joined = pixels[chained[label] & edge]
    if not trees:
        return MainFire(np.zeros(sizes.size, np.bool_), None)
    # Los encadenables que no se han unido ya han consultado todos los árboles: están lejos.
    rest = (~(anchored | on_anchor_fire | chainable))[label] & edge
    near = _near(trees, pixels[rest], label[rest], anchored | on_anchor_fire, width, radius)

    fire_pixels = np.flatnonzero(fire)
    piece = _fire_components(fire_pixels, (height, width))
    # El trozo quemado bajo cada píxel de fuego, o -1 si no cae sobre lo quemado.
    under = np.full(fire_pixels.size, -1, np.intp)
    if pixels.size:
        at = np.minimum(np.searchsorted(pixels, fire_pixels), pixels.size - 1)
        on_burned = pixels[at] == fire_pixels
        under[on_burned] = label[at[on_burned]]
    on_burned = under >= 0
    main = anchored | (near & keep)
    fire_near = np.zeros(int(piece.max(initial=-1)) + 1, np.bool_)
    fire_near[piece[on_burned][main[under[on_burned]]]] = True  # a 0 m, aunque caiga lejos del borde
    fire_near = _near(trees, fire_pixels, piece, fire_near, width, radius)
    stays = (main & ~anchored)[label] & edge  # lo quemado que se queda y no está en los árboles
    if not fire_near.all() and stays.any():
        fire_near = _near([_tree(pixels[stays], width)], fire_pixels, piece, fire_near, width, radius)
    # Un trozo con fuego del incendio principal encima tampoco está lejos: se quedan los dos.
    near[under[on_burned & fire_near[piece]]] = True
    far = ~fire_near[piece]
    if not known_scale or not far.any():
        return MainFire(~near, None)
    warning = _far_fire_warning(int(np.unique(piece[far]).size), int(far.sum()))
    return MainFire(~near, FarFire(fire_pixels[far], warning))


def _edge(burned: BoolArray) -> BoolArray:
    """Lo quemado con algún vecino (8-vecindad) sin quemar: el borde de cada trozo. El píxel de un trozo más
    cercano a otro siempre está en él: si no, el vecino que va hacia el otro estaría más cerca."""
    crop = bounding_box(burned, 1)
    edge = np.zeros_like(burned)
    if crop is not None:
        edge[crop] = burned[crop] & ~erode(burned[crop], 1)
    return edge


def _tree(pixels: Indices, width: int) -> KDTree:
    """El árbol k-d de unos píxeles, por su índice plano: la distancia es la euclídea de R05, sin recorrer la
    imagen entera con la transformada de distancia. Sin equilibrar ni compactar se construye en la mitad de
    tiempo (los bordes de Ávila-Madrid, 46 → 22 ms), y las consultas, exactas, tardan lo mismo."""
    return KDTree(np.column_stack(np.divmod(pixels, width)), balanced_tree=False, compact_nodes=False)


def _near(
    trees: Sequence[KDTree], pixels: Indices, owner: Labels, near: BoolArray, width: int, radius: float
) -> BoolArray:
    """`near` más los trozos con algún píxel a `radius` px o menos de algún árbol: `pixels` van por su índice
    plano, y `owner` es el trozo de cada uno. Cada árbol solo consulta los trozos que aún no están cerca."""
    near = near.copy()
    for tree in trees:
        pending = ~near[owner]
        if not pending.any():
            break
        points = np.column_stack(np.divmod(pixels[pending], width))
        distance = cast(
            npt.NDArray[np.float64],
            tree.query(points, distance_upper_bound=radius + 1)[0],  # pyright: ignore[reportUnknownMemberType]
        )
        near[owner[pending][distance <= radius]] = True
    return near


def _fire_components(pixels: Indices, shape: tuple[int, int]) -> Labels:
    """El trozo (8-vecindad) de cada píxel de la lista, por su índice plano y en orden. Une cada píxel con sus
    vecinos de la lista, sin recorrer la imagen: el fuego activo tiene pocos píxeles repartidos por toda ella,
    y `ndimage.label` en su caja tarda 40 veces más."""
    if not pixels.size:
        return np.zeros(0, np.int32)
    height, width = shape
    rows, cols = np.divmod(pixels, width)
    first: list[Indices] = []
    second: list[Indices] = []
    for dr, dc in ((0, 1), (1, -1), (1, 0), (1, 1)):  # los vecinos de delante; los de detrás los ponen ellos
        r, c = rows + dr, cols + dc
        neighbour = r * width + c
        at = np.minimum(np.searchsorted(pixels, neighbour), pixels.size - 1)
        linked = (r < height) & (c >= 0) & (c < width) & (pixels[at] == neighbour)
        first.append(np.flatnonzero(linked))
        second.append(at[linked])
    i, j = np.concatenate(first), np.concatenate(second)
    graph = coo_matrix((np.ones(i.size, np.bool_), (i, j)), shape=(pixels.size, pixels.size))
    return cast(Labels, connected_components(graph, directed=False)[1])  # pyright: ignore[reportUnknownArgumentType]


def _far_warning(components: int, pixels: int) -> str:
    """Lo que excluye la cercanía, p. ej. "3 trozos lejanos (412 px) fuera del incendio principal"."""
    if components == 1:
        return f"1 trozo lejano ({pixels} px) fuera del incendio principal"
    return f"{components} trozos lejanos ({pixels} px) fuera del incendio principal"


def _far_fire_warning(components: int, pixels: int) -> str:
    """El fuego activo que excluye la cercanía, p. ej. "3 trozos de fuego activo sin nivel alto (12 px) fuera
    del incendio principal". Va en la capa del fuego activo."""
    trozos = "1 trozo" if components == 1 else f"{components} trozos"
    return f"{trozos} de fuego activo sin nivel alto ({pixels} px) fuera del incendio principal"


def _without_char(components: Components) -> BoolArray:
    """`componente_sin_carbon`: por trozo, los que no tocan el fuego activo y tienen menos carbón que los que
    sí. Sin fuego activo sobre lo quemado no quita nada."""
    burning = components.on_fire
    if not burning.any():
        return np.zeros_like(burning)
    return ~burning & ~_with_char(components, burning[components.label])


def _charred_or_seeded(
    closed: BoolArray, bands: tuple[FloatArray, FloatArray, FloatArray], fire: BoolArray, scale_m: float
) -> BoolArray:
    """`trozo_sin_carbon_semilla_cerca` de R22: lo cerrado que se queda, sin los trozos (8-vecindad) sin
    carbón, los que no llegan a BAI 100 en el cuantil 0,9. De uno que toca una semilla física de fuego activo
    (las constantes del detector de fuego, sobre `bands`: B04, B8A y B12), se queda lo que está a 500 m o
    menos de una semilla cualquiera. R22 medía la distancia en la caja de los trozos tocados, con las semillas
    de dentro; aquí cuentan todas, también una de fuera de la caja."""
    b04, b8a, b12 = bands
    labels, pixels, label, sizes = _pieces(closed)
    stays = _charred(label, _bai(b04, b8a, pixels), sizes)[label]  # por píxel de lo cerrado
    fire_pixels = np.flatnonzero(fire)
    swir12, swir8a = b12.ravel()[fire_pixels], b8a.ravel()[fire_pixels]
    seeds = fire_pixels[(swir12 >= SEED_B12) & (swir12 >= SEED_RATIO * swir8a)]
    under = labels.ravel()[seeds]
    seeded = np.zeros(sizes.size, np.bool_)
    seeded[under[under > 0] - 1] = True
    pending = np.flatnonzero(seeded[label] & ~stays)
    if pending.size:
        width, radius = closed.shape[1], SEED_RADIUS_M / scale_m
        distance = cast(
            npt.NDArray[np.float64],
            _tree(seeds, width).query(  # pyright: ignore[reportUnknownMemberType]
                np.column_stack(np.divmod(pixels[pending], width)), distance_upper_bound=radius + 1
            )[0],
        )
        stays[pending[distance <= radius]] = True
    kept = np.zeros_like(closed)
    kept.flat[pixels[stays]] = True
    return kept


def _loose_component_pixels(closed: BoolArray, level: LevelArray, fire: BoolArray, scale_m: float) -> Indices:
    """Los píxeles de los trozos sueltos (glosario), por su índice plano: `quitar_sueltos` de R18. Un trozo
    (8-vecindad) de lo quemado, ya con el cierre, es suelto si es todo posible, no tiene fuego activo a 1 px
    y, además, mide menos de 1 ha o está a más de 1 km de todo trozo con probable. Sin ningún trozo con
    probable, lo de lejos no actúa: no hay ancla.

    La distancia va, como en la cercanía, con un árbol k-d del borde de los trozos con probable, y solo la
    consultan los bordes de los trozos que no son ya pequeños."""
    labels, pixels, label, sizes = _pieces(closed)
    probable = np.zeros(sizes.size, np.bool_)
    probable[label[level.ravel()[pixels] == LEVEL_CODES["high"]]] = True
    candidate = ~probable & ~_touching_fire(labels, sizes.size, fire)
    loose = candidate & (sizes * scale_m**2 / 1e4 < LOOSE_SMALL_HA)
    large = candidate & ~loose
    if large.any() and probable.any():
        width = closed.shape[1]
        edge = _edge(closed).ravel()[pixels]
        tree = _tree(pixels[probable[label] & edge], width)
        pending = large[label] & edge
        none = np.zeros(sizes.size, np.bool_)
        near = _near([tree], pixels[pending], label[pending], none, width, LOOSE_FAR_M / scale_m)
        loose |= large & ~near
    return pixels[loose[label]]


def _touching_fire(labels: Labels, count: int, fire: BoolArray) -> BoolArray:
    """Por trozo, si tiene fuego activo encima o a 1 px (8-vecindad). Se miran los vecinos de cada píxel de
    fuego, que son pocos, sin dilatar la imagen entera."""
    height, width = labels.shape
    rows, cols = np.divmod(np.flatnonzero(fire), width)
    touching = np.zeros(count + 1, np.bool_)
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            r, c = rows + dr, cols + dc
            inside = (r >= 0) & (r < height) & (c >= 0) & (c < width)
            touching[labels[r[inside], c[inside]]] = True
    return touching[1:]


def _close(burned: BoolArray, domain: BoolArray, scale_m: float) -> BoolArray:
    """`cierre_40m`: lo quemado más su cierre de 40 m, redondeado a píxeles, sin salir del dominio.

    El cierre de R05 son `radius` pasadas de 3×3; aquí, la dilatación y la erosión del cuadrado entero, con
    fuera de la imagen vacío: el mismo resultado. Van en la caja de lo quemado más el radio, donde cabe el
    cierre entero, y no en la imagen entera."""
    radius = _closing_px(scale_m)
    if radius < 1:
        return burned
    crop = bounding_box(burned, radius)
    if crop is None:
        return burned
    closed = np.zeros_like(burned)
    closed[crop] = (burned[crop] | erode(dilate(burned[crop], radius), radius)) & domain[crop]
    return closed
