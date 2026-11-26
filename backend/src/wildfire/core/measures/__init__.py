"""Paso común de medidas: de una detección salen sus contornos y sus cifras con unidad.

Lo hace igual para todos los detectores, que no miden ni vectorizan.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Self

import numpy as np
import numpy.typing as npt

from wildfire.core.detectors.base import (
    INTENSITY_CODES,
    LEVEL_CODES,
    Detection,
    LevelArray,
    RelativeIntensity,
)
from wildfire.core.measures.components import Components, ComponentStats
from wildfire.core.measures.ground import Ground, ground_of
from wildfire.core.measures.vectorize import (
    cells_length,
    mask_to_polygons,
    perimeter_cells,
    stripes,
    to_coordinates,
)
from wildfire.core.models import (
    INTENSITY_CLASSES,
    LEVELS,
    Bound,
    Component,
    Contours,
    Feature,
    FeatureCollection,
    FeatureProperties,
    IntenseComponent,
    Intensity,
    IntensityArea,
    IntensityClass,
    LayerMeasures,
    Level,
    LevelArea,
    Measure,
    MultiPolygon,
)
from wildfire.core.scene import BoolArray, Scene

MAX_COMPONENTS = 50
MAX_INTENSE_COMPONENTS = 5  # "los 5 trozos más intensos" (R03 §8)
PIXEL_DECIMALS = 2
LONLAT_DECIMALS = 6  # ~0,1 m
FRAGMENTED_LIMIT = 0.30
FRAGMENTED_WARNING = (
    "Delimitación fragmentada: el área cambia más de un 30 % al mover el borde 1 px (horquilla de R11)."
)

Totals = npt.NDArray[np.int64]  # los píxeles de una máscara, y erosionados y dilatados 1 px (su horquilla)


@dataclass(frozen=True)
class _Stripe:
    """Una franja de la detección (`stripes`), donde se mide: su ventana y su esquina en la imagen y, en esa
    ventana, la detección, su nivel por píxel, los motivos de cada píxel (el bit i dice si lleva el motivo
    i), los píxeles con imagen (los de la horquilla) y sus trozos."""

    window: tuple[slice, slice]
    origin: tuple[int, int]
    mask: BoolArray
    levels: LevelArray
    reason_bits: npt.NDArray[np.uint8]
    has_image: BoolArray
    components: Components

    @classmethod
    def of(cls, window: tuple[slice, slice], detection: Detection, has_image: BoolArray) -> Self:
        mask = detection.mask[window]
        reason_bits = np.zeros(mask.shape, np.uint8)
        for i, where in enumerate(detection.reason_masks.values()):
            reason_bits[where[window]] |= 1 << i
        origin = (int(window[1].start), int(window[0].start))  # columna y fila de su esquina
        components = Components.of(mask, origin)
        return cls(window, origin, mask, detection.level[window], reason_bits, has_image[window], components)

    def totals(self, mask: BoolArray) -> Totals:
        """Los píxeles de una máscara de la franja y su horquilla."""
        return np.array([_count(mask), *area_range(mask, self.has_image)], np.int64)

    def zones(self, code: int) -> dict[int, BoolArray]:
        """El nivel de este código partido en una zona por conjunto de motivos: la máscara de cada una, por
        sus bits de motivos."""
        level = self.levels == code
        bits: list[int] = np.flatnonzero(np.bincount(self.reason_bits[level])).tolist()
        return {b: level if len(bits) == 1 else level & (self.reason_bits == b) for b in bits}


@dataclass(frozen=True)
class MeasuredLayer:
    contours: Contours
    measures: LayerMeasures
    warnings: list[str]
    intensity: Intensity | None = None


def _sum(totals: Iterable[Totals]) -> Totals:
    """Las cuentas de todas las franjas: nada cruza de una a otra, así que se suman."""
    return sum(totals, np.zeros(3, np.int64))


def area_measure(pixels: float, pixel_area_m2: float | None, range_px: tuple[float, float]) -> Measure:
    """Área en px² sin escala o en hectáreas con el área de un píxel, con su horquilla."""
    if pixel_area_m2 is None:
        return Measure(value=pixels, unit="px2", range=range_px, bound=None)
    k = pixel_area_m2 / 1e4
    return Measure(value=pixels * k, unit="ha", range=(range_px[0] * k, range_px[1] * k), bound=None)


def length_measure(pixels: float, pixel_m: float | None, bound: Bound) -> Measure:
    """Longitud en px sin escala o en metros con el lado de un píxel, con su cota."""
    if pixel_m is None:
        return Measure(value=pixels, unit="px", range=None, bound=bound)
    return Measure(value=pixels * pixel_m, unit="m", range=None, bound=bound)


def _count(mask: BoolArray) -> int:
    return int(np.count_nonzero(mask))


def area_range(mask: BoolArray, has_image: BoolArray) -> tuple[int, int]:
    """Área erosionada y dilatada 1 px (3×3, R11 §5.2). No se dilata fuera de los píxeles con imagen
    (`Scene.has_image`): sí sobre lo dibujado encima, que el área quemada puede rellenar; no sobre el
    relleno sin dato ni sobre la barra. Fuera de la imagen no se erosiona ni se dilata.

    El 3×3 es separable: las filas vecinas y luego las columnas, con la máscara desplazada. Da lo mismo que
    `ndimage.binary_erosion` y `binary_dilation` en una fracción del tiempo. Vale para la imagen entera o para
    un recorte con al menos 1 px sin detección por cada lado que no sea el borde de la imagen, como el de
    `measure()` o la ventana de un trozo: el borde del recorte cuenta como el de la imagen."""
    padded = np.pad(mask, 1, constant_values=True)
    rows = padded[:-2] & padded[1:-1] & padded[2:]
    eroded = rows[:, :-2] & rows[:, 1:-1] & rows[:, 2:]
    padded = np.pad(mask, 1)
    rows = padded[:-2] | padded[1:-1] | padded[2:]
    dilated = rows[:, :-2] | rows[:, 1:-1] | rows[:, 2:]
    return _count(eroded), _count(dilated & has_image)


def _area(totals: Totals, pixel_area_m2: float | None) -> Measure:
    pixels, low, high = (int(x) for x in totals)
    return area_measure(pixels, pixel_area_m2, (low, high))


def _cumulative(
    parts: list[_Stripe],
    codes: list[LevelArray],
    present: list[int],
    layer: Totals,
    pixel_area_m2: float | None,
) -> list[Measure]:
    """El área acumulada de cada código presente (un nivel o una clase de intensidad, en `codes` por franja):
    la de los píxeles con ese código o uno mayor, con la horquilla de esa máscara, porque mover 1 px el borde
    de uno suelto lo mezcla con los de al lado. Todo lo detectado lleva código, así que el más bajo presente
    es la capa entera (`layer`), ya medida."""
    return [
        _area(
            layer
            if code == min(present)
            else _sum(p.totals(c >= code) for p, c in zip(parts, codes, strict=True)),
            pixel_area_m2,
        )
        for code in present
    ]


def measure(detection: Detection, scene: Scene) -> MeasuredLayer:
    """Contornos, área con horquilla, perímetro con su cota, área acumulada por nivel y trozos.

    Cada nivel se parte en una zona por conjunto de motivos: juntas son la máscara del nivel, y cada una lleva
    los motivos de sus píxeles. Con georreferencia, en la UTM local (`ground`); si no, con la escala
    declarada, o en píxeles.

    Se mide por franjas de filas (`stripes`), cada una en su caja más 1 px, y no en la imagen entera ni en la
    caja de toda la detección: la de una capa dispersa va de punta a punta de la imagen. Nada cruza de una
    franja a otra, así que las cuentas se suman, los polígonos y los trozos se juntan, y sale lo mismo que de
    una vez.
    """
    ground = ground_of(scene)
    side = scene.scale_m if ground is None else ground.scale_m
    area = ground.pixel_area_m2 if ground is not None else None if side is None else side**2
    has_image = scene.has_image
    parts = [_Stripe.of(window, detection, has_image) for window in stripes(detection.mask)]
    layer = _sum(part.totals(part.mask) for part in parts)
    reasons = list(detection.reason_masks)

    features: list[Feature] = []
    lonlat: list[Feature] = []
    by_level: list[LevelArea] = []
    zones_of = {level: [part.zones(LEVEL_CODES[level]) for part in parts] for level in LEVELS}
    present: list[Level] = [level for level in LEVELS if any(zones_of[level])]
    # El área de cada nivel es la de ese nivel y los más seguros: los niveles no se suman.
    cumulative = _cumulative(parts, [p.levels for p in parts], [LEVEL_CODES[x] for x in present], layer, area)
    for level, level_area in zip(present, cumulative, strict=True):
        by_level.append(LevelArea(level=level, area=level_area))
        zones = zones_of[level]
        for bits in sorted({b for zone in zones for b in zone}):
            polygons = [
                polygon
                for part, zone in zip(parts, zones, strict=True)
                if bits in zone
                for polygon in mask_to_polygons(zone[bits], part.origin)
            ]
            properties = FeatureProperties(
                level=level, reasons=[r for i, r in enumerate(reasons) if bits >> i & 1]
            )
            geometry = MultiPolygon(coordinates=to_coordinates(polygons, PIXEL_DECIMALS))
            features.append(Feature(geometry=geometry, properties=properties))
            if ground is not None:
                geometry = MultiPolygon(
                    coordinates=to_coordinates(ground.polygons_lonlat(polygons), LONLAT_DECIMALS)
                )
                lonlat.append(Feature(geometry=geometry, properties=properties))

    found = [(part, c) for part in parts for c in part.components.largest(MAX_COMPONENTS)]
    biggest = _largest(found, MAX_COMPONENTS)
    components = _components(biggest, ground, area)

    pixels, low, high = (int(x) for x in layer)
    warnings: list[str] = []
    if detection.warn_fragmented and pixels and max(high - pixels, pixels - low) / pixels > FRAGMENTED_LIMIT:
        warnings.append(FRAGMENTED_WARNING)
    return MeasuredLayer(
        contours=Contours(
            pixel=FeatureCollection(features=features),
            lonlat=None if ground is None else FeatureCollection(features=lonlat),
        ),
        measures=LayerMeasures(
            area=_area(layer, area),
            # Un mínimo: medido más fino, un borde natural sale más largo (la prueba lo justifica).
            perimeter=length_measure(
                cells_length(_sum(perimeter_cells(p.mask) for p in parts)), side, "lower"
            ),
            by_level=by_level,
            component_count=sum(part.components.count for part in parts),
            components=components,
        ),
        warnings=warnings,
        intensity=None
        if detection.intensity is None
        else _intensity(detection.intensity, parts, layer, biggest, components, ground, area),
    )


Found = list[tuple[_Stripe, ComponentStats]]  # trozos de varias franjas, cada uno con la suya


def _largest(found: Found, limit: int) -> Found:
    """Los `limit` primeros de los trozos de todas las franjas, en el orden de `Components.largest`. Llegan
    por franjas y, en cada una, en ese orden: a igualdad, el orden estable deja el de lectura."""
    return sorted(found, key=lambda f: (-(f[1].ranked_pixels or 0), -f[1].pixels))[:limit]


def _components(found: Found, ground: Ground | None, pixel_area_m2: float | None) -> list[Component]:
    """Los trozos del contrato: su área con horquilla, su centro (también en lon/lat, con georreferencia) y su
    caja."""
    centers: list[tuple[float, float] | None] = [None] * len(found)
    if ground is not None and found:
        points = ground.lonlat(np.array([c.centroid for _, c in found])).tolist()
        centers = [(lon, lat) for lon, lat in points]
    return [
        Component(
            area=area_measure(c.pixels, pixel_area_m2, area_range(c.mask, part.has_image[c.window])),
            centroid_px=c.centroid,
            centroid_lonlat=center,
            bbox_px=c.bbox,
        )
        for (part, c), center in zip(found, centers, strict=True)
    ]


def _intensity(
    intensity: RelativeIntensity,
    parts: list[_Stripe],
    layer: Totals,
    biggest: Found,
    measured: list[Component],
    ground: Ground | None,
    pixel_area_m2: float | None,
) -> Intensity:
    """La intensidad relativa en el contrato: el área acumulada de cada clase (la de esa clase y las más
    intensas, como los niveles) y los trozos más intensos, por su número de píxeles de clase alta. Sin clases,
    solo los trozos, por tamaño: los primeros de los más grandes de la capa (`biggest`), ya medidos."""
    most, components = biggest[:MAX_INTENSE_COMPONENTS], measured[:MAX_INTENSE_COMPONENTS]
    by_class: list[IntensityArea] = []
    if intensity.classes is not None:
        codes = [intensity.classes[part.window] for part in parts]
        present: list[IntensityClass] = [
            name for name in INTENSITY_CLASSES if any((c == INTENSITY_CODES[name]).any() for c in codes)
        ]
        cumulative = _cumulative(parts, codes, [INTENSITY_CODES[x] for x in present], layer, pixel_area_m2)
        by_class = [IntensityArea(intensity=x, area=a) for x, a in zip(present, cumulative, strict=True)]
        high = INTENSITY_CODES["high"]
        most = _largest(
            [
                (part, c)
                for part, classes in zip(parts, codes, strict=True)
                for c in part.components.largest(MAX_INTENSE_COMPONENTS, rank_by=classes == high)
            ],
            MAX_INTENSE_COMPONENTS,
        )
        components = _components(most, ground, pixel_area_m2)
    return Intensity(
        method=intensity.method,
        reason=intensity.reason,
        by_class=by_class,
        most_intense=[
            IntenseComponent(**dict(component), high_pixels=c.ranked_pixels)
            for (_, c), component in zip(most, components, strict=True)
        ],
    )
