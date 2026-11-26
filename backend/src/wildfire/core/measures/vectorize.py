"""De máscara a polígonos en coordenadas de la imagen (x = columna, y = fila, origen arriba).

Los contornos siguen los bordes de los píxeles por *marching squares* al nivel 0,5, con
8-vecindad para lo detectado (igual que los trozos). Las esquinas quedan recortadas medio
píxel en diagonal: el área de la cifra sale del recuento de píxeles, no del polígono.

Todo va en numpy, scipy y las funciones vectorizadas de shapely: una mancha real tiene decenas
de miles de anillos y un bucle de Python por anillo, o por vértice, se come el presupuesto de 10 s.
"""

from typing import cast

import numpy as np
import numpy.typing as npt
import shapely
from scipy.sparse import csr_array  # pyright: ignore[reportMissingTypeStubs]
from scipy.sparse.csgraph import depth_first_order  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]

from wildfire.core.scene import BoolArray

Ring = npt.NDArray[np.float64]
Polygon = list[Ring]  # el exterior y sus agujeros
Coordinates = list[list[list[tuple[float, float]]]]

SQRT2_HALF = float(np.sqrt(2) / 2)
STRIPE_GAP = 2  # las filas vacías que separan dos franjas (`stripes`)


def bounding_box(mask: BoolArray, margin: int = 0) -> tuple[slice, slice] | None:
    """Las filas y las columnas de la caja de la máscara, más `margin` px por cada lado sin salir de la
    imagen; None si la máscara está vacía."""
    rows, cols = np.flatnonzero(mask.any(axis=1)), np.flatnonzero(mask.any(axis=0))
    if not len(rows):
        return None
    height, width = mask.shape
    return (
        slice(max(int(rows[0]) - margin, 0), min(int(rows[-1]) + 1 + margin, height)),
        slice(max(int(cols[0]) - margin, 0), min(int(cols[-1]) + 1 + margin, width)),
    )


def stripes(mask: BoolArray) -> list[tuple[slice, slice]]:
    """Las franjas de filas de la máscara: los tramos de filas con algo, separados por `STRIPE_GAP` filas
    vacías o más, cada uno con su caja de columnas, más 1 px por cada lado sin salir de la imagen.

    Con dos filas vacías entre una y otra, sus cajas con ese margen no se solapan: nada de la máscara cruza
    de una franja a otra, ni un trozo, ni un anillo, ni la erosión o la dilatación de 1 px de la horquilla.
    Así se puede medir cada una por separado y sumar, en vez de recorrer la caja de toda la máscara, que en
    una capa dispersa va de punta a punta de la imagen."""
    rows = np.flatnonzero(mask.any(axis=1))
    if not len(rows):
        return []
    cuts = np.flatnonzero(np.diff(rows) > STRIPE_GAP)
    starts, stops = [rows[0], *rows[cuts + 1]], [*rows[cuts] + 1, rows[-1] + 1]
    height, width = mask.shape
    result: list[tuple[slice, slice]] = []
    for start, stop in zip(starts, stops, strict=True):
        cols = np.flatnonzero(mask[start:stop].any(axis=0))
        result.append(
            (
                slice(max(int(start) - 1, 0), min(int(stop) + 1, height)),
                slice(max(int(cols[0]) - 1, 0), min(int(cols[-1]) + 2, width)),
            )
        )
    return result


# --- Marching squares en numpy -------------------------------------------------------------------------
# Sale lo mismo que con `skimage.measure.find_contours(máscara, 0.5, fully_connected="high")`, anillo a anillo
# y vértice a vértice: el mismo orden, el mismo vértice de inicio y el mismo sentido. scikit-image ensambla
# los segmentos en Python, y con las decenas de miles de anillos de un área quemada real tardaba 1,5 s.
#
# El caso de una celda de 2×2 píxeles suma 1 si está detectado el de arriba a la izquierda, 2 si lo está el
# de arriba a la derecha, 4 el de abajo a la izquierda y 8 el de abajo a la derecha. Sus segmentos van del
# punto medio de un lado de la celda al de otro, con lo detectado a la derecha, y en el orden en que los
# emite scikit-image. En las dos sillas (6 y 9), lo detectado queda unido en diagonal, como en los trozos.
TOP, BOTTOM, LEFT, RIGHT = 0, 1, 2, 3
_SEGMENTS: dict[int, list[tuple[int, int]]] = {
    1: [(TOP, LEFT)], 2: [(RIGHT, TOP)], 3: [(RIGHT, LEFT)], 4: [(LEFT, BOTTOM)], 5: [(TOP, BOTTOM)],
    6: [(LEFT, TOP), (RIGHT, BOTTOM)], 7: [(RIGHT, BOTTOM)], 8: [(BOTTOM, RIGHT)],
    9: [(TOP, RIGHT), (BOTTOM, LEFT)], 10: [(BOTTOM, TOP)], 11: [(BOTTOM, LEFT)], 12: [(LEFT, RIGHT)],
    13: [(TOP, RIGHT)], 14: [(LEFT, TOP)],
}  # fmt: skip
_OPPOSITE = np.array([BOTTOM, TOP, RIGHT, LEFT])
# El punto medio de cada lado de la celda, en (fila, columna) desde su píxel de arriba a la izquierda.
_MIDPOINT = np.array([[0, 0.5], [1, 0.5], [0.5, 0], [0.5, 1]])


def _segment_tables() -> tuple[npt.NDArray[np.intp], npt.NDArray[np.intp], npt.NDArray[np.intp]]:
    """Por caso: cuántos segmentos tiene, y el lado de salida y el de llegada del primero y del segundo (−1
    si no lo hay)."""
    count = np.zeros(16, np.intp)
    start, end = np.full((2, 16), -1, np.intp), np.full((2, 16), -1, np.intp)
    for case, segments in _SEGMENTS.items():
        count[case] = len(segments)
        for k, (a, b) in enumerate(segments):
            start[k, case], end[k, case] = a, b
    return count, start, end


_COUNT, _START, _END = _segment_tables()


def _cycles(following: npt.NDArray[np.intp]) -> tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]]:
    """Los ciclos de `following` (el segmento que sigue a cada uno), uno detrás de otro, y su longitud.

    Van como en scikit-image: por su primer segmento emitido, y cada uno desde el último, el que lo cierra.
    Los saca un recorrido en profundidad con una espina de nodos auxiliares: el auxiliar i va primero al
    segmento i y después al auxiliar i + 1. Así se recorre entero el ciclo de cada segmento sin visitar, en
    su orden, sin bucles de Python."""
    n = len(following)
    spine = np.column_stack([np.arange(n), np.arange(n + 1, 2 * n + 1)]).ravel()[:-1]
    indptr = np.concatenate([np.arange(n + 1), n + 2 * np.arange(1, n), [3 * n - 1]])
    graph = csr_array((np.ones(3 * n - 1, np.int8), np.concatenate([following, spine]), indptr))
    visit = cast(npt.NDArray[np.intp], depth_first_order(graph, n, return_predecessors=False))
    is_segment = visit < n
    order = visit[is_segment]
    # Cada ciclo empieza justo después de un auxiliar, en su segmento de menor índice.
    starts = np.flatnonzero((is_segment & ~np.r_[False, is_segment[:-1]])[is_segment])
    lengths = np.diff(np.r_[starts, len(order)])
    cycle = np.repeat(np.arange(len(starts)), lengths)
    # Cada ciclo, girado para que empiece en su último segmento emitido, el de mayor índice.
    shift = np.flatnonzero(order == np.maximum.reduceat(order, starts)[cycle]) - starts
    position = np.arange(len(order)) - starts[cycle]  # la de cada segmento dentro de su ciclo
    return order[starts[cycle] + (position + shift[cycle]) % lengths[cycle]], lengths


def _marching_squares(padded: BoolArray) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.intp]]:
    """Los anillos de una máscara con un borde vacío de 1 px, abiertos y uno detrás de otro: sus vértices
    (fila, columna), con el píxel (f, c) centrado en (f, c), y cuántos tiene cada uno."""
    p = padded.view(np.uint8)
    pairs = p[:, :-1] | p[:, 1:] << 1  # cada píxel con el de su derecha: los bits 1 y 2 de una celda
    case = (pairs[:-1] | pairs[1:] << 2).ravel()  # y la pareja de debajo, los bits 4 y 8
    cells = np.flatnonzero(case - 1 < 14)  # sin los casos 0 y 15, sin borde: en uint8, 0 − 1 da 255
    if not len(cells):
        return np.empty((0, 2)), np.empty(0, np.intp)
    cases = case[cells].astype(np.intp)
    counts = _COUNT[cases]
    first = np.cumsum(counts) - counts  # el primer segmento de cada celda
    cell = np.repeat(np.arange(len(cells)), counts)  # la celda de cada segmento, en el orden de emisión
    end = _END[np.arange(len(cell)) - first[cell], cases[cell]]
    # El segmento siguiente sale de la celda vecina por el lado por el que llega este: el primero de la
    # celda o, si es una silla, el que sale por ese lado.
    width = p.shape[1] - 1  # celdas por fila
    # A la celda de arriba, a la de abajo, a la de la izquierda y a la de la derecha.
    step = np.array([-width, width, -1, 1])
    neighbor = np.searchsorted(cells, cells[cell] + step[end])
    following = first[neighbor] + (_START[1, cases[neighbor]] == _OPPOSITE[end])
    segments, lengths = _cycles(following)
    row, col = np.divmod(cells[cell[segments]], width)
    return np.column_stack([row, col]) + _MIDPOINT[end[segments]], lengths


def _drop_collinear(flat: Ring, lengths: npt.NDArray[np.intp]) -> list[Ring]:
    """Quita los vértices en mitad de un tramo recto (casi todos, en bordes de píxel), en todos los anillos a
    la vez: `flat` son los anillos abiertos, uno detrás de otro, con `lengths` vértices cada uno. Devuelve
    los anillos cerrados (el primer punto repetido al final)."""
    starts = np.cumsum(lengths) - lengths
    idx = np.arange(len(flat))
    first = np.repeat(starts, lengths)
    last = first + np.repeat(lengths, lengths) - 1
    prev = flat[np.where(idx == first, last, idx - 1)]
    nxt = flat[np.where(idx == last, first, idx + 1)]
    cross = (flat[:, 0] - prev[:, 0]) * (nxt[:, 1] - flat[:, 1]) - (flat[:, 1] - prev[:, 1]) * (
        nxt[:, 0] - flat[:, 0]
    )
    keep = np.abs(cross) > 1e-9
    kept, counts = flat[keep], np.add.reduceat(keep, starts)
    ends = np.cumsum(counts)
    # Cada anillo se cierra con su primer vértice detrás del último, todos a la vez.
    closed = np.insert(kept, ends, kept[ends - counts], axis=0)
    return np.split(closed, (ends + np.arange(1, len(ends) + 1))[:-1])


def find_rings(mask: BoolArray, origin: tuple[int, int] = (0, 0)) -> list[Ring]:
    """Anillos cerrados (x, y) de la máscara, recortada a su caja para no recorrer la imagen entera. Si
    `mask` ya es un recorte, `origin` es la columna y la fila de su esquina en la imagen."""
    box = bounding_box(mask)
    if box is None:
        return []
    rows, cols = box
    row0, col0 = origin[1] + int(rows.start), origin[0] + int(cols.start)
    points, lengths = _marching_squares(np.pad(mask[rows, cols], 1))
    # (fila, columna) con relleno de 1 y centros enteros → (x, y) con el píxel en [c, c + 1]
    return _drop_collinear(points[:, ::-1] + np.array([col0 - 0.5, row0 - 0.5]), lengths)


def _signed_areas(rings: list[Ring]) -> npt.NDArray[np.float64]:
    """Fórmula del área de Gauss para todos los anillos a la vez."""
    flat = np.concatenate(rings)
    starts = np.cumsum([0] + [len(r) for r in rings[:-1]])
    x, y = flat[:, 0], flat[:, 1]
    terms = x[:-1] * y[1:] - x[1:] * y[:-1]
    terms = np.append(terms, 0.0)
    ends = starts + np.array([len(r) for r in rings]) - 1
    terms[ends] = 0.0  # el último punto de un anillo no se une con el primero del siguiente
    return np.add.reduceat(terms, starts) / 2


def _polygons(rings: list[Ring]) -> npt.NDArray[np.object_]:
    """Polígonos sin agujeros, todos de una vez (los anillos tienen longitudes distintas)."""
    indices = np.repeat(np.arange(len(rings)), [len(r) for r in rings])
    linear = shapely.linearrings(np.concatenate(rings), indices=indices)
    return cast(npt.NDArray[np.object_], shapely.polygons(linear))


def mask_to_polygons(mask: BoolArray, origin: tuple[int, int] = (0, 0)) -> list[Polygon]:
    """Los polígonos de la máscara: cada uno, su exterior y sus agujeros (anillos cerrados en píxeles de la
    imagen; `origin` como en `find_rings`)."""
    rings = find_rings(mask, origin)
    if not rings:
        return []
    signed = _signed_areas(rings)
    # El anillo de mayor área siempre es exterior: su signo dice la orientación de los exteriores.
    outer_sign = np.sign(signed[np.argmax(np.abs(signed))])
    is_outer = np.sign(signed) == outer_sign
    outer_idx, hole_idx = np.flatnonzero(is_outer), np.flatnonzero(~is_outer)
    holes_of: dict[int, list[int]] = {}
    if len(hole_idx):
        outers = _polygons([rings[i] for i in outer_idx])
        # Un vértice del anillo del agujero y no un punto de su superficie, que puede caer en una isla de
        # dentro. Ningún anillo toca a otro: el vértice está dentro de su exterior y fuera de sus islas.
        # La consulta va al revés (cada exterior frente a un árbol de puntos) porque así shapely prepara el
        # exterior: con los miles de agujeros del área quemada, comprobar cada punto contra un anillo enorme
        # sin preparar se llevaba ~0,3 s.
        points = cast(npt.NDArray[np.object_], shapely.points(np.array([rings[i][0] for i in hole_idx])))
        outer_pos, hole_pos = shapely.STRtree(points).query(outers, predicate="contains")
        # Si varios exteriores contienen el agujero (islas dentro de agujeros), el más pequeño.
        order = np.lexsort((np.abs(signed[outer_idx[outer_pos]]), hole_pos))
        hole_pos, outer_pos = hole_pos[order], outer_pos[order]
        first = np.unique(hole_pos, return_index=True)[1]
        for h, o in zip(hole_pos[first], outer_pos[first], strict=True):
            holes_of.setdefault(int(outer_idx[o]), []).append(int(hole_idx[h]))

    return [[rings[int(o)], *(rings[h] for h in holes_of.get(int(o), []))] for o in outer_idx]


def to_coordinates(polygons: list[Polygon], decimals: int) -> Coordinates:
    """Coordenadas GeoJSON de un MultiPolygon, redondeadas. Todos los vértices pasan a tuplas de una vez."""
    rings = [ring for polygon in polygons for ring in polygon]
    if not rings:
        return []
    rounded = cast(list[list[float]], np.round(np.concatenate(rings), decimals).tolist())
    points = cast(list[tuple[float, float]], list(map(tuple, rounded)))
    ends = iter(np.cumsum([len(ring) for ring in rings]).tolist())
    start = 0
    coordinates: Coordinates = []
    for polygon in polygons:
        coordinates.append([])
        for _ in polygon:
            end = next(ends)
            coordinates[-1].append(points[start:end])
            start = end
    return coordinates


def perimeter_cells(mask: BoolArray) -> npt.NDArray[np.int64]:
    """Las celdas de 2×2 por las que pasan los contornos de *marching squares*: las de una esquina sola (1 o
    3 de 4), las de dos vecinos en línea y las de dos en diagonal. Son cuentas enteras: las de dos máscaras
    que no se tocan se suman sin redondeo."""
    m = np.pad(mask, 1).view(np.uint8)
    a, b, c, d = m[:-1, :-1], m[:-1, 1:], m[1:, :-1], m[1:, 1:]
    n = a + b + c + d
    pairs = n == 2
    diagonal = np.count_nonzero(pairs & (a == d))
    corners = np.count_nonzero(n == 1) + np.count_nonzero(n == 3)
    return np.array([corners, np.count_nonzero(pairs) - diagonal, diagonal], np.int64)


def cells_length(cells: npt.NDArray[np.int64]) -> float:
    """La longitud de esas celdas: una esquina sola aporta √2/2; dos vecinos en línea, 1; dos en diagonal,
    2 × √2/2."""
    corners, straight, diagonal = (int(x) for x in cells)
    return corners * SQRT2_HALF + straight + 2 * diagonal * SQRT2_HALF


def perimeter(mask: BoolArray) -> float:
    """Longitud de los contornos de *marching squares* sin construirlos, por celdas de 2×2."""
    return cells_length(perimeter_cells(mask))
