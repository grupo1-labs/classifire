"""El frente activo (`active_front`): los tramos del borde del fuego activo que dan a lo que aún no ha ardido.

El borde es el mismo que dibuja la capa de fuego: el contorno de *marching squares* al nivel 0,5, en
8-vecindad (`vectorize`). Cada tramo del contorno cae en una celda de 2×2 píxeles. Es del frente si los
píxeles sin fuego de su celda son todos imagen válida sin área quemada: el fuego da ahí a lo que aún no ha
ardido. En una celda con el fuego en diagonal, cada uno de sus dos tramos corta una esquina sin fuego, y
solo cuenta esa. El borde que da a lo quemado, al relleno sin dato, a lo dibujado encima o al borde de la
imagen no es frente. La longitud del frente nunca es el perímetro: este cuenta también el borde que da a lo
quemado.

La horquilla de la longitud mueve 1 px el borde del área quemada, como la del área (R11 §5.2): hacia fuera
(menos frente) y hacia dentro (más frente). El borde que se mueve es el de lo quemado sin fuego: el fuego
suele estar dentro del área quemada, y al crecer con él lo taparía entero. Al encoger, solo cede ante lo que
se ve sin arder, nunca ante el borde de la imagen ni ante lo que no tiene imagen válida.

No llega al análisis: no pasa la validación frente a las líneas de EMS. La aceptación del
escenario 1 lo mide en cada día del incendio.
"""

from dataclasses import dataclass
from typing import cast

import numpy as np
import numpy.typing as npt
from skimage import measure as skm

from wildfire.core.detectors.active_fire import dilate
from wildfire.core.measures.vectorize import bounding_box
from wildfire.core.scene import BoolArray

Line = npt.NDArray[np.float64]  # (n, 2): x, y en píxeles de la imagen (el píxel c cubre [c, c + 1])
Points = npt.NDArray[np.float64]  # (n, 2): fila y columna en la máscara con 1 px de relleno
Indices = tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]]  # filas y columnas, una por tramo, con relleno

# El borde del recorte: 1 px de celdas alrededor del fuego y 1 px más para mover el borde de lo quemado.
_MARGIN = 2


@dataclass(frozen=True)
class FrontLines:
    """Las líneas del frente y su longitud en píxeles, con la horquilla de mover 1 px el borde de lo
    quemado. Una línea abierta empieza y acaba donde el borde del fuego deja de dar a lo que no ha ardido;
    una cerrada (un fuego rodeado de vegetación) repite su primer vértice al final. `pixels` son los píxeles
    de fuego que pisa la línea, en la imagen entera: lo que se compara con las líneas de EMS (R09)."""

    lines: tuple[Line, ...]
    length_px: float
    range_px: tuple[float, float]
    pixels: BoolArray


@dataclass(frozen=True)
class _Segments:
    """Los tramos de todos los contornos del fuego, en la máscara con 1 px de relleno."""

    contours: list[Points]  # cerrados: el primer vértice se repite al final
    start: Points  # de dónde sale cada tramo
    end: Points  # adónde llega
    cell: Indices  # su celda de 2×2, por el píxel de arriba a la izquierda
    corner: Indices  # el píxel más cercano a su punto medio
    diagonal: npt.NDArray[np.bool_]  # si su celda tiene el fuego en diagonal


def active_front(fire: BoolArray, burned: BoolArray, valid: BoolArray) -> FrontLines:
    """El frente activo del fuego frente al área quemada. `valid` es lo que tiene imagen válida debajo
    (`Scene.valid`): del borde que da a lo que no lo es no se sabe si avanza, y no cuenta.

    Todo va en la caja del fuego más 2 px, no en la imagen entera, como las medidas."""
    pixels = np.zeros_like(fire)
    crop = bounding_box(fire, _MARGIN)
    if crop is None:
        return FrontLines(lines=(), length_px=0.0, range_px=(0.0, 0.0), pixels=pixels)
    # Con 1 px de relleno sin fuego, sin quemar y sin imagen válida: el borde de la imagen no es frente.
    fire, burned, valid = (np.pad(mask[crop], 1) for mask in (fire, burned, valid))
    unburned = valid & ~burned & ~fire  # lo que se ve sin arder
    segments = _segments(fire)
    front = _faces(segments, fire, unburned)
    lengths = np.hypot(*(segments.end - segments.start).T)
    low, high = (
        float(lengths[_faces(segments, fire, free)].sum())
        for free in (
            unburned & ~dilate(burned & ~fire, 1),  # lo quemado crece 1 px: menos frente
            valid & ~fire & dilate(unburned, 1),  # encoge 1 px hacia lo que se ve sin arder: más frente
        )
    )
    # De la máscara con relleno a la imagen: el relleno resta 1 px y el centro del píxel c está en c + 0,5.
    origin = np.array([crop[0].start, crop[1].start], np.float64) - 0.5
    pixels[crop] = _touched(segments, front, fire)
    return FrontLines(
        lines=_lines(segments.contours, front, origin),
        length_px=float(lengths[front].sum()),
        range_px=(low, high),
        pixels=pixels,
    )


def _segments(fire: BoolArray) -> _Segments:
    """Los tramos del contorno del fuego (con su relleno), de cada vértice al siguiente del mismo contorno,
    todos a la vez. Con todos los vértices, también los de en medio de un tramo recto: cada tramo cae en una
    sola celda."""
    contours = cast(
        list[Points],
        skm.find_contours(fire.astype(np.float32), 0.5, fully_connected="high"),  # pyright: ignore[reportUnknownMemberType]
    )
    points = np.concatenate(contours)
    opens = np.ones(len(points) - 1, bool)  # si el vértice abre un tramo: el último de cada contorno, no
    opens[np.cumsum([len(c) for c in contours])[:-1] - 1] = False
    start, end = points[:-1][opens], points[1:][opens]
    # Los vértices caen en mitad de los lados entre centros de píxel; el punto medio, dentro de la celda.
    middle = (start + end) / 2
    row, col = np.floor(middle).astype(np.intp).T
    a, b, c, d = (fire[pixel] for pixel in _corners((row, col)))
    diagonal = (a & d & ~b & ~c) | (b & c & ~a & ~d)
    corner_row, corner_col = np.floor(middle + 0.5).astype(np.intp).T
    return _Segments(contours, start, end, (row, col), (corner_row, corner_col), diagonal)


def _corners(cell: Indices) -> tuple[Indices, Indices, Indices, Indices]:
    """Los cuatro píxeles de cada celda: arriba a la izquierda, arriba a la derecha, abajo a la izquierda y
    abajo a la derecha."""
    row, col = cell
    return (row, col), (row, col + 1), (row + 1, col), (row + 1, col + 1)


def _faces(segments: _Segments, fire: BoolArray, free: BoolArray) -> npt.NDArray[np.bool_]:
    """Por tramo, si da a lo que no ha ardido (`free`): todos los píxeles sin fuego de su celda lo son. En una
    celda con el fuego en diagonal, solo la esquina que corta el tramo, la más cercana a su punto medio. Solo
    se miran las celdas de los tramos, no la máscara entera."""
    cell_free = np.logical_and.reduce([fire[pixel] | free[pixel] for pixel in _corners(segments.cell)])
    return np.where(segments.diagonal, free[segments.corner], cell_free)


def _touched(segments: _Segments, front: npt.NDArray[np.bool_], fire: BoolArray) -> BoolArray:
    """Los píxeles de fuego que pisan los tramos del frente, en el recorte sin su relleno. Cada vértice está
    entre dos centros de píxel, uno con fuego y otro sin él: se marcan los dos y el fuego se queda con el
    suyo."""
    ends = np.concatenate([segments.start[front], segments.end[front]])
    marked = np.zeros_like(fire)
    for side in (np.floor(ends), np.ceil(ends)):
        row, col = side.astype(np.intp).T
        marked[row, col] = True
    return (marked & fire)[1:-1, 1:-1]


def _lines(contours: list[Points], front: npt.NDArray[np.bool_], origin: Points) -> tuple[Line, ...]:
    """Los tramos seguidos del frente de cada contorno, unidos en líneas (x, y) en píxeles de la imagen.
    `front` dice, tramo a tramo y contorno tras contorno, si es del frente."""
    lines: list[Line] = []
    start = 0
    for contour in contours:
        flags, start = front[start : start + len(contour) - 1], start + len(contour) - 1
        if not flags.any():  # la mayoría: así no se recorren
            continue
        # Se recorre desde un tramo que no es del frente, si lo hay: así ninguna línea queda partida entre el
        # final y el principio del contorno. Si todo es frente, sale la línea cerrada.
        shift = int(np.argmin(flags))
        flags = np.roll(flags, -shift)
        ring = np.concatenate([contour[shift:-1], contour[: shift + 1]]) + origin
        edges = np.diff(np.concatenate([[False], flags, [False]]).astype(np.int8))
        for begin, stop in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1), strict=True):
            lines.append(_simplify(ring[begin : stop + 1, ::-1]))
    return tuple(lines)


def _simplify(line: Line) -> Line:
    """Quita los vértices en mitad de un tramo recto y deja los extremos."""
    if len(line) <= 2:
        return line
    before, here, after = line[:-2], line[1:-1], line[2:]
    a, b = here - before, after - here
    turns = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 1e-9
    return np.concatenate([line[:1], here[turns], line[-1:]])
