"""El perímetro del incendio (GLOSSARY): la línea que rodea el área quemada.

Es el borde exterior del área quemada que va en un comunicado, no todos sus anillos:

1. un cierre de 150 m, redondeado a píxeles con la escala de los filtros, une lo que está cerca;
2. se rellenan los huecos de menos de 50 ha, salvo los que tienen 1 ha de agua o más;
3. la línea no cruza el agua (el cierre no la rellena) ni sale de los píxeles con imagen. Con la imagen
   situada, el agua permanente de JRC Global Surface Water también es agua;
4. solo rodea las partes de 50 ha o más. Lo demás sigue dibujado como área quemada y se cuenta aparte.

Las hectáreas no salen de lo que encierra la línea, sino del área quemada (`measure`).

Todo va en una malla de trabajo, como el humo: celdas de 1 px hasta 2500 px de lado, y más grandes en una
imagen mayor (4 px en Ávila-Madrid, de 9930 px). En la imagen entera, el cierre, los huecos y los contornos
costaban 2 s con Ávila-Madrid; en celdas de 4 px, unas décimas.

- Una celda es quemada si tiene algún píxel quemado. El agua se mira en su píxel central, y la imagen, en
  todos sus píxeles.
- La línea va por el borde de las celdas de sus partes y de las que tienen lo quemado de ellas a media celda
  o menos: así encierra todo lo quemado de sus partes, aunque corte en diagonal las esquinas de sus celdas.
  Esa media celda puede tapar un poco de agua o de lo que no es imagen junto a lo quemado.
- Lo que queda fuera de la línea se cuenta en los píxeles de la imagen.
"""

import math
from dataclasses import dataclass
from typing import cast

import numpy as np
import numpy.typing as npt
import shapely
from scipy import ndimage as ndi  # pyright: ignore[reportMissingTypeStubs]
from shapely.geometry.polygon import orient

from wildfire.core.detectors.active_fire import dilate, erode
from wildfire.core.detectors.burned_area import UNDEFINED_SUM
from wildfire.core.measures import LONLAT_DECIMALS, PIXEL_DECIMALS, area_measure
from wildfire.core.measures.components import EIGHT
from wildfire.core.measures.ground import ground_of
from wildfire.core.measures.vectorize import Polygon, mask_to_polygons, perimeter, to_coordinates
from wildfire.core.models import FirePerimeter, Measure, MultiPolygon
from wildfire.core.scene import BoolArray, Scene

Indices = npt.NDArray[np.intp]
Labels = npt.NDArray[np.int32]

CLOSING_M = 150  # redondeado a píxeles con la escala de los filtros: 12 px a 12,35 m/px y 2 px a 60 m/px
MIN_PART_HA = 50  # las partes que rodea la línea y los huecos que rellena
HOLE_WATER_HA = 1  # un hueco con esta agua o más no se rellena
WORK_MAX_SIDE = 2500  # el lado mayor de la malla de trabajo, en celdas

_WATER = f"{UNDEFINED_SUM:g}".replace(".", ",")
PERMANENT_WATER = (
    " Con la imagen situada, el agua permanente de JRC Global Surface Water también es agua, y la línea no"
    " la tapa ni un píxel."
)
METHOD = (
    f"Borde exterior del área quemada. Un cierre de {CLOSING_M} m une lo cercano y se rellenan los huecos de "
    f"menos de {MIN_PART_HA} ha, salvo los que tienen {HOLE_WATER_HA} ha de agua o más; la línea no cruza el "
    f"agua (B8A + B12 < {_WATER}) ni sale de la imagen. Solo rodea las partes de {MIN_PART_HA} ha o más: lo "
    "quemado fuera de ellas se cuenta aparte."
)


@dataclass(frozen=True)
class _Grid:
    """La malla de trabajo: celdas de `step` × `step` px de la imagen, `shape` filas y columnas de celdas.
    La última fila y la última columna pueden salirse de la imagen."""

    step: int
    shape: tuple[int, int]

    @classmethod
    def of(cls, height: int, width: int) -> "_Grid":
        """La de una imagen: celdas de 1 px hasta `WORK_MAX_SIDE` px de lado; si no, de un número par de
        píxeles, para que media celda sea un número entero (`cells_near`)."""
        step = math.ceil(max(height, width) / WORK_MAX_SIDE)
        step = 1 if step == 1 else step + step % 2
        return cls(step, (math.ceil(height / step), math.ceil(width / step)))

    def cells(self, rows: Indices, cols: Indices) -> BoolArray:
        """Las celdas de unos píxeles (`rows`, `cols`)."""
        cells = np.zeros(self.shape, np.bool_)
        cells[rows // self.step, cols // self.step] = True
        return cells

    def cells_near(self, rows: Indices, cols: Indices) -> BoolArray:
        """Las celdas con alguno de los píxeles a media celda o menos: la suya y, hacia la esquina más
        cercana, la de arriba o la de abajo, la de un lado y la de la diagonal.

        El contorno de unas celdas corta en diagonal medio lado de cada esquina; con estas, nunca deja fuera
        uno de los píxeles: el que cae en una esquina marca las tres celdas de alrededor, y la esquina deja
        de serlo. Con celdas de 1 px no hace falta: el corte no llega al centro del píxel."""
        cells = self.cells(rows, cols)
        if self.step == 1:
            return cells
        half = self.step // 2
        cell_rows, cell_cols = rows // self.step, cols // self.step
        side_rows = np.clip(cell_rows + np.where(rows % self.step < half, -1, 1), 0, self.shape[0] - 1)
        side_cols = np.clip(cell_cols + np.where(cols % self.step < half, -1, 1), 0, self.shape[1] - 1)
        cells[side_rows, cell_cols] = True
        cells[cell_rows, side_cols] = True
        cells[side_rows, side_cols] = True
        return cells

    def cells_of(self, mask: BoolArray) -> BoolArray:
        """Las celdas con algún píxel de la máscara."""
        return self.cells(*np.divmod(np.flatnonzero(mask), mask.shape[1]))

    def sample[T: np.generic](self, values: npt.NDArray[T]) -> npt.NDArray[T]:
        """El valor del píxel central de cada celda. Si la última se sale de la imagen y su centro también,
        el de la celda de al lado."""
        half = self.step // 2
        centers = values[half :: self.step, half :: self.step]
        missing = (self.shape[0] - centers.shape[0], self.shape[1] - centers.shape[1])
        return np.pad(centers, ((0, missing[0]), (0, missing[1])), mode="edge") if any(missing) else centers


def fire_perimeter(burned: BoolArray, scene: Scene) -> FirePerimeter | None:
    """La línea alrededor del área quemada `burned` de la escena; None sin ninguna parte de 50 ha o más."""
    height, width = burned.shape
    rows, cols = np.divmod(np.flatnonzero(burned), width)
    if not rows.size:
        return None
    grid = _Grid.of(height, width)
    step = grid.step
    cell_ha = (scene.filter_scale_m * step) ** 2 / 1e4
    radius = round(CLOSING_M / (scene.filter_scale_m * step))
    image = _image_cells(scene, grid)
    water = _water_cells(scene, grid)
    cell_rows, cell_cols = rows // step, cols // step  # la celda de cada píxel quemado
    cells = np.zeros(grid.shape, np.bool_)
    cells[cell_rows, cell_cols] = True
    filled = _fill_small_holes(_close(cells, image & ~water, radius), water, image, cell_ha)
    labels, count = cast(tuple[Labels, int], ndi.label(filled, EIGHT))  # pyright: ignore[reportUnknownMemberType]
    big = np.bincount(labels.ravel(), minlength=count + 1) >= MIN_PART_HA / cell_ha
    big[0] = False
    inside = big[labels[cell_rows, cell_cols]]  # por píxel quemado: si su parte va dentro
    if not inside.any():
        return None
    # Lo que rodea la línea: las partes y, en celdas de más de 1 px, media celda alrededor de su quemado.
    # Basta el de las celdas del borde: dentro, las de alrededor ya son de la parte. Esa media celda puede
    # cerrar huecos de una celda: se rellenan como los demás.
    drawn = big[labels]
    if step > 1:
        edge = (drawn & ~erode(drawn, 1))[cell_rows, cell_cols] & inside
        drawn = _fill_small_holes(drawn | grid.cells_near(rows[edge], cols[edge]), water, image, cell_ha)

    polygons = _to_image(mask_to_polygons(np.pad(drawn, 1, mode="edge"), (-1, -1)), step, width, height)
    if scene.permanent_water is not None:
        hole_px = HOLE_WATER_HA * 1e4 / scene.filter_scale_m**2
        polygons = _off_permanent_water(polygons, drawn, grid, scene.permanent_water, hole_px)
    ground = ground_of(scene)
    side = scene.scale_m if ground is None else ground.scale_m
    area = ground.pixel_area_m2 if ground is not None else None if side is None else side**2
    outside = ~inside
    lonlat = None
    if ground is not None:
        lonlat = MultiPolygon(coordinates=to_coordinates(ground.polygons_lonlat(polygons), LONLAT_DECIMALS))
    min_px = MIN_PART_HA * 1e4 / scene.filter_scale_m**2
    return FirePerimeter(
        pixel=MultiPolygon(coordinates=to_coordinates(polygons, PIXEL_DECIMALS)),
        lonlat=lonlat,
        length=_length(polygons, drawn, image, side),
        parts=len(polygons),  # un exterior por parte: el contorno une también las celdas en diagonal
        outside=area_measure(
            int(np.count_nonzero(outside)), area, _area_range(rows[outside], cols[outside], scene.has_image)
        ),
        method=f"{METHOD}{PERMANENT_WATER if scene.permanent_water is not None else ''} "
        f"{_in_pixels(scene, radius * step, min_px, step)}",
    )


def _off_permanent_water(
    polygons: list[Polygon], drawn: BoolArray, grid: _Grid, permanent: BoolArray, hole_px: float
) -> list[Polygon]:
    """Los polígonos de la línea sin el agua permanente que tapan, al píxel. En celdas de más de
    1 px, una celda con quemado en la orilla asoma sobre el agua, y de cerca la línea iba por el agua: en el
    brazo de San Juan junto a Costa de Madrid, hasta 6 px. Solo se mira dentro de las celdas de la línea que
    tienen agua permanente. Un hueco que abre el agua de dentro, de menos de `hole_px` (1 ha), se vuelve a
    cerrar, como en la regla de los huecos; y un resto suelto de menos de eso, en el agua, sale."""
    over = drawn & grid.cells_of(permanent)
    if not over.any():
        return polygons
    step = grid.step
    rows, cols = np.nonzero(over)
    top, left = int(rows.min()), int(cols.min())
    bottom, right = int(rows.max()) + 1, int(cols.max()) + 1
    height, width = permanent.shape
    cells = np.repeat(np.repeat(over[top:bottom, left:right], step, axis=0), step, axis=1)
    window = np.s_[top * step : min(bottom * step, height), left * step : min(right * step, width)]
    rows_in, cols_in = window[0].stop - window[0].start, window[1].stop - window[1].start
    covered = cells[:rows_in, :cols_in] & permanent[window]
    water = shapely.union_all(
        [shapely.Polygon(p[0], p[1:]) for p in mask_to_polygons(covered, (left * step, top * step))]
    )
    line = shapely.difference(shapely.MultiPolygon([shapely.Polygon(p[0], p[1:]) for p in polygons]), water)
    kept: list[Polygon] = []
    for part in shapely.get_parts(line):
        if not isinstance(part, shapely.Polygon) or part.area < hole_px:  # un resto suelto en el agua
            continue
        holes = [hole for hole in part.interiors if shapely.Polygon(hole).area >= hole_px]
        # El exterior con área positiva y los huecos con negativa, como los de las celdas.
        part = orient(shapely.Polygon(part.exterior, holes), 1.0)
        kept.append([np.asarray(part.exterior.coords), *(np.asarray(hole.coords) for hole in part.interiors)])
    return kept


def _image_cells(scene: Scene, grid: _Grid) -> BoolArray:
    """Las celdas con imagen en todos sus píxeles de dentro de la imagen: por las demás no pasa el cierre ni
    se rellena un hueco. Lo que una celda del borde se sale de la imagen lo recorta `_to_image`."""
    has_image = scene.has_image
    if has_image.all():
        return np.ones(grid.shape, np.bool_)
    return ~grid.cells_of(~has_image)


def _water_cells(scene: Scene, grid: _Grid) -> BoolArray:
    """Las celdas de agua: su píxel central es el agua que el área quemada ya no marca, B8A + B12 < 0,1
    (`nbr_indefinido`), y es válido; o, con la imagen situada, es agua permanente. Sin las
    dos bandas no se sabe dónde está la primera."""
    bands = scene.bands
    water = np.zeros(grid.shape, np.bool_)
    if "B8A" in bands and "B12" in bands:
        total = grid.sample(bands["B8A"]) + grid.sample(bands["B12"])
        water = grid.sample(scene.valid) & (total < UNDEFINED_SUM)
    if scene.permanent_water is not None:
        water = water | grid.sample(scene.permanent_water)
    return water


def _close(mask: BoolArray, allowed: BoolArray, radius: int) -> BoolArray:
    """La máscara más lo que le añade un cierre de `radius` celdas en cuadrado, solo en `allowed`."""
    if radius < 1:
        return mask
    return mask | (erode(dilate(mask, radius), radius) & allowed)


def _fill_small_holes(mask: BoolArray, water: BoolArray, image: BoolArray, cell_ha: float) -> BoolArray:
    """La máscara con sus huecos de menos de 50 ha rellenos, salvo los que tienen 1 ha de agua o más, y solo
    en las celdas con imagen. Un hueco es un trozo del fondo, en 4-vecindad porque la máscara va en 8, que no
    toca el borde: lo que lo toca está abierto por fuera."""
    background, count = cast(tuple[Labels, int], ndi.label(~mask))  # pyright: ignore[reportUnknownMemberType]
    fill = np.bincount(background.ravel(), minlength=count + 1) < MIN_PART_HA / cell_ha
    fill &= np.bincount(background[water], minlength=count + 1) < HOLE_WATER_HA / cell_ha
    fill[0] = False
    fill[np.concatenate((background[0], background[-1], background[:, 0], background[:, -1]))] = False
    return mask | (fill[background] & image)


def _to_image(polygons: list[Polygon], step: int, width: int, height: int) -> list[Polygon]:
    """Los polígonos de las celdas en píxeles de la imagen, sin salir de ella. Llegan con una celda más por
    cada lado, la del borde repetida: así la línea va por el borde de la imagen, sin cortar en diagonal la
    esquina de una celda del borde, donde puede haber un píxel quemado. La última celda también puede
    pasarse."""
    limit = np.array([width, height], np.float64)
    return [[np.clip(ring * step, 0, limit) for ring in polygon] for polygon in polygons]


def _length(polygons: list[Polygon], parts: BoolArray, image: BoolArray, side: float | None) -> Measure:
    """La longitud de la línea, con la horquilla de moverla 1 px hacia dentro y hacia fuera, sin cota: la
    línea está definida, no es un borde natural. En m con escala o georreferencia; en px sin ellas.

    En celdas de más de 1 px, la línea se mueve una celda, y lo que cambia, contado en celdas y no en
    píxeles, es lo que cambiaría al moverla 1 px."""
    pixels = sum(float(np.hypot(*np.diff(ring, axis=0).T).sum()) for polygon in polygons for ring in polygon)
    inner, outer = _moved(parts, image)
    now = perimeter(parts)
    moved = [pixels + perimeter(inner) - now, pixels + perimeter(outer) - now]
    low, high = min(pixels, *moved), max(pixels, *moved)
    k = 1.0 if side is None else side
    unit = "px" if side is None else "m"
    return Measure(value=pixels * k, unit=unit, range=(low * k, high * k), bound=None)


def _moved(mask: BoolArray, allowed: BoolArray) -> tuple[BoolArray, BoolArray]:
    """La máscara con su borde 1 celda hacia dentro y hacia fuera (3×3), como la horquilla del área
    (`measures.area_range`): no se dilata fuera de `allowed`, y fuera de la malla no se erosiona."""
    padded = np.pad(mask, 1, constant_values=True)
    rows = padded[:-2] & padded[1:-1] & padded[2:]
    inner = rows[:, :-2] & rows[:, 1:-1] & rows[:, 2:]
    return inner, mask | (dilate(mask, 1) & allowed)


def _area_range(rows: Indices, cols: Indices, has_image: BoolArray) -> tuple[int, int]:
    """`measures.area_range` de unos píxeles sueltos (`rows`, `cols`, en el orden de la imagen): su área
    erosionada y dilatada 1 px (3×3). No se dilata fuera de los píxeles con imagen, y por fuera de la imagen
    no se erosiona ni se dilata. Con los píxeles, y no con una máscara de la imagen entera: lo que queda
    fuera de la línea es poco y está repartido por toda la imagen."""
    if not rows.size:
        return 0, 0
    height, width = has_image.shape
    offsets = np.array([(dr, dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)])
    near_rows, near_cols = rows[:, None] + offsets[:, 0], cols[:, None] + offsets[:, 1]
    inside = (near_rows >= 0) & (near_rows < height) & (near_cols >= 0) & (near_cols < width)
    near = near_rows * width + near_cols
    flat = rows * width + cols  # ordenados, como los da `flatnonzero`
    positions = cast(Indices, np.searchsorted(flat, near))
    found = flat[np.minimum(positions, flat.size - 1)] == near
    eroded = int(np.count_nonzero((found | ~inside).all(axis=1)))
    grown = np.unique(near[inside])
    return eroded, int(np.count_nonzero(has_image.ravel()[grown]))


def _in_pixels(scene: Scene, closing_px: int, min_px: float, step: int) -> str:
    """El cierre y las partes en píxeles, con la escala de los filtros (la real o la supuesta) y, si no es
    de 1 px, la celda de la malla de trabajo."""
    scale = f"{round(scene.filter_scale_m, 2):g}".replace(".", ",")
    where = f"A {scale} m/px" if scene.scale_m is not None else f"Con los {scale} m/px supuestos"
    grid = "" if step == 1 else f", en celdas de {step} px"
    return f"{where}{grid}, el cierre es de {closing_px} px y {MIN_PART_HA} ha son {round(min_px)} px."
