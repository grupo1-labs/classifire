"""Qué le hace el incendio a cada carretera de la zona: si la corta el perímetro del incendio y en qué
puntos, cuánto recorre dentro del área quemada y si pasa junto al fuego activo, y a qué distancia.

- Todo se mide en la cuadrícula de la imagen (píxeles continuos), y las longitudes y las distancias en metros
  de la UTM local (`core.measures.ground`).
- El perímetro del incendio llega como polígonos. Un corte es el punto exacto en
  que un tramo de una vía cruza un lado de uno de sus anillos. En el borde de la imagen o fuera de ella no
  hay corte: lo de fuera no se ve.
- Lo que recorre dentro del área quemada sale de su máscara: cada tramo se parte por las líneas de la
  cuadrícula, cada trozo cae en un solo píxel y mide su parte del tramo. Lleva la horquilla de mover el borde
  1 px (3×3) hacia dentro y hacia fuera, como el área (R11 §5.2); hacia dentro, el borde de la imagen no
  erosiona.
- La distancia al fuego activo es la de la vía a sus polígonos, con la horquilla de mover su borde 1 px, como
  la de `nearby`. Junto al fuego activo es a ≤ 1 km (`NEAR_ACTIVE_FIRE_M`): de 40 a 80 veces el píxel de los
  pares oficiales (12–24 m) y el error del registro (≤ 20 m).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, NamedTuple, cast

import numpy as np
import numpy.typing as npt
import shapely

from wildfire.core.detectors.active_fire import dilate, erode
from wildfire.core.measures.ground import LONLAT, Ground, Points, reproject
from wildfire.core.measures.vectorize import Polygon, bounding_box
from wildfire.core.models import Measure
from wildfire.core.scene import BoolArray
from wildfire.roads.zone import Road, class_rank

NEAR_ACTIVE_FIRE_M = 1_000.0

RoadState = Literal["crosses_fire_perimeter", "in_burned_area", "near_active_fire"]
IntArray = npt.NDArray[np.intp]
FloatArray = npt.NDArray[np.float64]
Window = tuple[slice, slice]  # filas y columnas de la imagen


@dataclass(frozen=True)
class AffectedRoad:
    """Una carretera afectada y lo que le hace el incendio, de sus vías.

    - `ways`: los ids de OSM de sus vías afectadas, en el orden de la zona; `road_class`, la más importante de
      sus clases (`zone.CLASSES`).
    - `crossings_lonlat`: donde la corta el perímetro del incendio, vía a vía y en el sentido de cada una.
    - `burned_length`: lo que recorre dentro del área quemada, en m, con la horquilla de mover su borde 1 px.
    - `active_fire_distance`: de la carretera al fuego activo, en m, con la horquilla de mover su borde 1 px;
      None sin fuego activo.
    """

    ref: str | None
    name: str | None
    road_class: str
    ways: tuple[int, ...]
    crossings_lonlat: list[tuple[float, float]]
    burned_length: Measure
    active_fire_distance: Measure | None

    @property
    def states(self) -> tuple[RoadState, ...]:
        """Lo que le pasa: la corta el perímetro del incendio, recorre el área quemada o pasa junto al fuego
        activo (a ≤ `NEAR_ACTIVE_FIRE_M`). Al menos una cosa."""
        states: list[RoadState] = []
        if self.crossings_lonlat:
            states.append("crosses_fire_perimeter")
        if self.burned_length.value > 0:
            states.append("in_burned_area")
        if self.active_fire_distance is not None and self.active_fire_distance.value <= NEAR_ACTIVE_FIRE_M:
            states.append("near_active_fire")
        return tuple(states)


class _Lengths(NamedTuple):
    """Lo que recorre cada vía dentro del área quemada, en m: tal cual y con su borde movido 1 px hacia dentro
    y hacia fuera."""

    value: FloatArray
    inner: FloatArray
    outer: FloatArray


@dataclass(frozen=True)
class _Pieces:
    """Las vías partidas por las líneas de la cuadrícula: de cada trozo, su vía, el píxel en el que cae y su
    longitud en metros."""

    way: IntArray
    col: IntArray
    row: IntArray
    length_m: FloatArray


def affected_roads(
    roads: Sequence[Road],
    ground: Ground,
    fire_perimeter: list[Polygon],
    burned: BoolArray,
    active_fire: list[Polygon],
) -> list[AffectedRoad]:
    """Las carreteras afectadas por el incendio de una imagen situada en el mapa: primero las que pasan junto
    al fuego activo, de la más próxima a la más lejana; después, por su clase.

    `fire_perimeter` es la línea y `active_fire`, el fuego activo, los dos como polígonos en píxeles continuos
    de la imagen (su exterior y sus huecos): los del fuego son los contornos en píxeles de su capa. `burned`
    es la máscara del área quemada (`extras.base.layer_levels`)."""
    ways = [way for road in roads for way in road.ways]
    if not ways:
        return []
    sizes = np.array([len(way.lonlat) for way in ways])
    lonlat = np.concatenate([way.lonlat for way in ways])
    xy, utm = ground.pixels(lonlat), reproject(LONLAT, ground.utm, lonlat)
    vertex_way = np.repeat(np.arange(len(ways)), sizes)
    road_of_way = np.repeat(np.arange(len(roads)), [len(road.ways) for road in roads])

    lengths = _burned_lengths(burned, xy, utm, sizes, vertex_way)
    crossing_way, crossing_xy = _crossings(xy, sizes, fire_perimeter, burned.shape)
    by_area = (np.bincount(crossing_way, minlength=len(ways)) > 0) | (lengths.value > 0)
    lines = cast(npt.NDArray[np.object_], shapely.linestrings(utm, indices=vertex_way))
    distance = _fire_distance(_ground_polygons(active_fire, ground), lines, road_of_way, by_area)
    hit = by_area | (distance <= NEAR_ACTIVE_FIRE_M if distance is not None else False)
    crossings = ground.lonlat(crossing_xy) if len(crossing_xy) else crossing_xy
    side = ground.scale_m  # mover el borde 1 px

    affected: list[AffectedRoad] = []
    stops = np.cumsum([len(road.ways) for road in roads]).tolist()
    for road, stop in zip(roads, stops, strict=True):
        own = slice(stop - len(road.ways), stop)  # sus vías, seguidas en la lista de todas
        if not hit[own].any():
            continue
        hit_ways = [way for way, is_hit in zip(road.ways, hit[own], strict=True) if is_hit]
        d = None if distance is None else float(distance[own].min())
        mine = (crossing_way >= own.start) & (crossing_way < own.stop)  # sus cortes, también seguidos
        affected.append(
            AffectedRoad(
                ref=road.ref,
                name=road.name,
                road_class=min((way.highway for way in hit_ways), key=class_rank),
                ways=tuple(way.id for way in hit_ways),
                crossings_lonlat=[(lon, lat) for lon, lat in crossings[mine].tolist()],
                burned_length=Measure(
                    value=float(lengths.value[own].sum()),
                    unit="m",
                    range=(float(lengths.inner[own].sum()), float(lengths.outer[own].sum())),
                    bound=None,
                ),
                active_fire_distance=None
                if d is None
                else Measure(value=d, unit="m", range=(max(d - side, 0.0), d + side), bound=None),
            )
        )
    return sorted(affected, key=_sort_key)


def _sort_key(road: AffectedRoad) -> tuple[bool, float, int, str, int]:
    """Primero las que pasan junto al fuego activo, de la más próxima a la más lejana; después, por su clase,
    su referencia o su nombre y su primera vía."""
    near = "near_active_fire" in road.states
    distance = road.active_fire_distance.value if near and road.active_fire_distance is not None else 0.0
    return (not near, distance, class_rank(road.road_class), road.ref or road.name or "", road.ways[0])


def _segment_starts(sizes: IntArray) -> IntArray:
    """El primer vértice de cada tramo (dos vértices seguidos de una misma vía), en el orden de las vías."""
    starts = np.ones(int(sizes.sum()), bool)
    starts[np.cumsum(sizes) - 1] = False  # el último vértice de una vía no abre tramo
    return np.flatnonzero(starts)


def _burned_lengths(
    burned: BoolArray, xy: Points, utm: Points, sizes: IntArray, vertex_way: IntArray
) -> _Lengths:
    """Lo que recorre cada vía dentro del área quemada, con su horquilla. Solo se parten las vías que tocan la
    ventana de lo quemado."""
    count = len(sizes)
    window = _window(burned, xy)
    if window is None:
        return _Lengths(np.zeros(count), np.zeros(count), np.zeros(count))
    chosen = _touching(xy, vertex_way, count, window)
    keep = chosen[vertex_way]
    pieces = _pieces(xy[keep], utm[keep], sizes[chosen], np.flatnonzero(chosen))
    level = burned[window]
    inner = erode(np.pad(level, 1, constant_values=True), 1)[1:-1, 1:-1]
    value, low, high = (
        np.bincount(pieces.way, weights=pieces.length_m * _at(mask, window, pieces), minlength=count)
        for mask in (level, inner, dilate(level, 1))
    )
    return _Lengths(value, low, high)


def _window(burned: BoolArray, xy: Points) -> Window | None:
    """Donde se mide lo quemado: su caja, con 1 px más por cada lado para mover el borde, recortada a la de
    los vértices de las vías con 2 px más, sin salir de la imagen; None si no queda nada. Fuera de la primera
    caja, la máscara no tiene nada; dentro de la segunda, el 3×3 de cada trozo cae entero en la ventana."""
    box = bounding_box(burned, 1)
    if box is None:
        return None
    rows, cols = box
    height, width = burned.shape
    (x0, y0), (x1, y1) = np.floor(xy.min(axis=0)) - 2, np.ceil(xy.max(axis=0)) + 2
    r0, r1 = max(int(rows.start), int(y0), 0), min(int(rows.stop), int(y1), height)
    c0, c1 = max(int(cols.start), int(x0), 0), min(int(cols.stop), int(x1), width)
    if r0 >= r1 or c0 >= c1:
        return None
    return slice(r0, r1), slice(c0, c1)


def _touching(xy: Points, vertex_way: IntArray, count: int, window: Window) -> npt.NDArray[np.bool_]:
    """Las vías cuya caja en píxeles toca la ventana: las demás no la cruzan."""
    rows, cols = window
    low = np.full((count, 2), np.inf)
    high = np.full((count, 2), -np.inf)
    np.minimum.at(low, vertex_way, xy)
    np.maximum.at(high, vertex_way, xy)
    return (
        (high[:, 0] >= cols.start)
        & (low[:, 0] <= cols.stop)
        & (high[:, 1] >= rows.start)
        & (low[:, 1] <= rows.stop)
    )


def _pieces(xy: Points, utm: Points, sizes: IntArray, way_ids: IntArray) -> _Pieces:
    """Los tramos de las vías partidos por las líneas de la cuadrícula: x o y enteros, estrictamente entre sus
    dos extremos. `way_ids` es el número de cada vía en la lista de todas."""
    first = _segment_starts(sizes)
    p0, p1 = xy[first], xy[first + 1]
    segment_m = np.hypot(*(utm[first + 1] - utm[first]).T)
    segment_way = np.repeat(way_ids, sizes - 1)
    n = len(first)
    ts, segments = [np.zeros(n), np.ones(n)], [np.arange(n), np.arange(n)]
    for axis in (0, 1):
        a0, a1 = p0[:, axis], p1[:, axis]
        low = np.floor(np.minimum(a0, a1))
        count = np.maximum(np.ceil(np.maximum(a0, a1)) - low - 1, 0).astype(np.intp)
        segment = np.repeat(np.arange(n), count)
        k = np.repeat(low + 1, count) + np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
        ts.append((k - a0[segment]) / (a1 - a0)[segment])
        segments.append(segment)
    t, segment = np.concatenate(ts), np.concatenate(segments)
    order = np.lexsort((t, segment))
    t, segment = t[order], segment[order]
    # Un trozo va de un corte al siguiente del mismo tramo. Los de longitud nula (el tramo pasa por la esquina
    # de un píxel) no cuentan: su píxel no es ninguno de los dos que separa.
    same = (segment[:-1] == segment[1:]) & (t[1:] - t[:-1] > 1e-12)
    t0, t1, s = t[:-1][same], t[1:][same], segment[:-1][same]
    middle = p0[s] + (p1[s] - p0[s]) * ((t0 + t1) / 2)[:, None]
    return _Pieces(
        way=segment_way[s],
        col=np.floor(middle[:, 0]).astype(np.intp),
        row=np.floor(middle[:, 1]).astype(np.intp),
        length_m=(t1 - t0) * segment_m[s],
    )


def _at(mask: BoolArray, window: Window, pieces: _Pieces) -> npt.NDArray[np.bool_]:
    """Si cada trozo cae en un píxel de la máscara de la ventana; fuera de ella, no."""
    rows, cols = window
    inside = (
        (pieces.row >= rows.start)
        & (pieces.row < rows.stop)
        & (pieces.col >= cols.start)
        & (pieces.col < cols.stop)
    )
    values = np.zeros(len(pieces.way), bool)
    values[inside] = mask[pieces.row[inside] - rows.start, pieces.col[inside] - cols.start]
    return values


def _crossings(
    xy: Points, sizes: IntArray, fire_perimeter: list[Polygon], shape: tuple[int, int]
) -> tuple[IntArray, Points]:
    """Dónde cruza cada vía la línea, en píxeles continuos: los puntos en que sus tramos cortan los lados de
    los anillos del perímetro, por vía y en el sentido de cada una. Un tramo paralelo a un lado no lo corta.
    Un punto en el vértice de un anillo o de una vía sale una vez."""
    rings = [ring for polygon in fire_perimeter for ring in polygon]
    if not rings:
        return np.zeros(0, np.intp), np.zeros((0, 2))
    a = np.concatenate([ring[:-1] for ring in rings])  # cada lado va de a a b
    b = np.concatenate([ring[1:] for ring in rings])
    first = _segment_starts(sizes)
    p, q = xy[first], xy[first + 1]  # cada tramo va de p a q
    sides = cast(npt.NDArray[np.object_], shapely.linestrings(np.stack([a, b], axis=1)))
    segments = cast(npt.NDArray[np.object_], shapely.linestrings(np.stack([p, q], axis=1)))
    pairs = shapely.STRtree(sides).query(segments, predicate="intersects")
    segment, edge = cast(tuple[IntArray, IntArray], (pairs[0], pairs[1]))
    r, s, ap = q[segment] - p[segment], b[edge] - a[edge], a[edge] - p[segment]
    denominator = r[:, 0] * s[:, 1] - r[:, 1] * s[:, 0]
    parallel = denominator == 0
    denominator[parallel] = 1.0
    t = (ap[:, 0] * s[:, 1] - ap[:, 1] * s[:, 0]) / denominator  # a lo largo del tramo
    u = (ap[:, 0] * r[:, 1] - ap[:, 1] * r[:, 0]) / denominator  # a lo largo del lado
    cut = ~parallel & (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1)
    segment, t = segment[cut], t[cut]
    point = p[segment] + r[cut] * t[:, None]
    height, width = shape
    seen = (point[:, 0] > 0) & (point[:, 0] < width) & (point[:, 1] > 0) & (point[:, 1] < height)
    order = np.lexsort((t[seen], segment[seen]))
    way = np.repeat(np.arange(len(sizes)), sizes - 1)[segment[seen][order]]
    point = point[seen][order]
    single = np.ones(len(point), bool)
    single[1:] = (way[1:] != way[:-1]) | (np.hypot(*(point[1:] - point[:-1]).T) > 1e-9)
    return way[single], point[single]


def _fire_distance(
    fire: list[shapely.Polygon], lines: npt.NDArray[np.object_], road_of_way: IntArray, by_area: BoolArray
) -> FloatArray | None:
    """La distancia de cada vía (en la UTM local) al fuego activo: la de las que están a
    ≤ `NEAR_ACTIVE_FIRE_M` y la de todas las vías de las carreteras que ya afecta el área (`by_area`), que dan
    la de su carretera. Las demás, infinito. None sin fuego activo."""
    if not fire:
        return None
    tree = shapely.STRtree(fire)
    distance = np.full(len(lines), np.inf)
    (line, _), nearest = cast(
        tuple[IntArray, FloatArray],
        tree.query_nearest(lines, max_distance=NEAR_ACTIVE_FIRE_M, return_distance=True, all_matches=False),
    )
    np.minimum.at(distance, line, nearest)
    rest = np.flatnonzero(np.isin(road_of_way, road_of_way[by_area]) & np.isinf(distance))
    if len(rest):
        (line, _), nearest = cast(
            tuple[IntArray, FloatArray],
            tree.query_nearest(lines[rest], return_distance=True, all_matches=False),
        )
        np.minimum.at(distance, rest[line], nearest)
    return distance


def _ground_polygons(polygons: list[Polygon], ground: Ground) -> list[shapely.Polygon]:
    """Los polígonos en píxeles continuos, como polígonos de shapely en la UTM local, con todos los vértices
    de una vez."""
    rings = [ring for polygon in polygons for ring in polygon]
    if not rings:
        return []
    moved = iter(np.split(ground.utm_xy(np.concatenate(rings)), np.cumsum([len(r) for r in rings])[:-1]))
    shapes: list[shapely.Polygon] = []
    for polygon in polygons:
        shell = next(moved)
        shapes.append(shapely.Polygon(shell, [next(moved) for _ in polygon[1:]]))
    return shapes
