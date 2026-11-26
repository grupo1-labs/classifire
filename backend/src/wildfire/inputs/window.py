"""La ventana (`window`): leer solo una caja de una entrada enorme ("Entradas enormes").

- Se escribe `px:x0,y0,x1,y1` (columnas y filas de la rejilla de la escena, la de la SWIR o la de 20 m; el
  final no entra) o `lonlat:lon0,lat0,lon1,lat1` (dos esquinas opuestas, en grados).
- Solo la leen las cargas de GeoTIFF y de bandas: con rasterio, cada archivo lee la misma zona del terreno.
- Lo que cae fuera de la imagen se descarta; una ventana que no toca la imagen no se admite.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from wildfire.inputs.errors import UnsupportedInput

if TYPE_CHECKING:
    from rasterio.io import DatasetReader
    from rasterio.windows import Window as RasterWindow

WindowKind = Literal["px", "lonlat"]
_NUMBER = r"-?[0-9]+(?:\.[0-9]+)?"
_PATTERN = re.compile(rf"^(px|lonlat):({_NUMBER}),({_NUMBER}),({_NUMBER}),({_NUMBER})$")
FORMAT_HINT = "Va como px:x0,y0,x1,y1 (columnas y filas) o lonlat:lon0,lat0,lon1,lat1 (grados)."

Bounds = tuple[float, float, float, float]  # izquierda, abajo, derecha, arriba, en el CRS del archivo


@dataclass(frozen=True)
class Window:
    """Una caja en píxeles de la rejilla de la escena o en longitud y latitud. Su texto entra en la huella."""

    kind: WindowKind
    box: tuple[float, float, float, float]

    def __str__(self) -> str:
        return f"{self.kind}:{','.join(_number(v) for v in self.box)}"


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def parse_window(text: str) -> Window:
    """La ventana a partir de su texto. Las esquinas pueden ir en cualquier orden."""
    match = _PATTERN.match(text.replace(" ", ""))
    if match is None:
        raise UnsupportedInput(f"Ventana no válida: {text}. {FORMAT_HINT}")
    kind: WindowKind = "px" if match[1] == "px" else "lonlat"
    x0, y0, x1, y1 = (float(v) for v in match.groups()[1:])
    if kind == "px" and not all(v.is_integer() for v in (x0, y0, x1, y1)):
        raise UnsupportedInput(f"Ventana no válida: {text}. En píxeles, van números enteros.")
    box = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
    if box[0] == box[2] or box[1] == box[3]:
        raise UnsupportedInput(f"Ventana no válida: {text}. La caja está vacía.")
    return Window(kind, box)


def grid_window(window: Window, src: "DatasetReader") -> "RasterWindow":
    """La ventana en píxeles enteros de la rejilla de `src` (la de la escena), recortada a la imagen. Una caja
    en lon/lat se lleva al CRS del archivo y se amplía hasta el píxel entero."""
    import math

    from rasterio.warp import transform_bounds
    from rasterio.windows import Window as RasterWindow
    from rasterio.windows import from_bounds

    if window.kind == "px":
        col0, row0, col1, row1 = window.box
    else:
        left, bottom, right, top = transform_bounds("EPSG:4326", src.crs, *window.box)
        w = from_bounds(left, bottom, right, top, src.transform)
        col0, row0 = math.floor(w.col_off), math.floor(w.row_off)
        col1, row1 = math.ceil(w.col_off + w.width), math.ceil(w.row_off + w.height)
    col0, row0 = max(int(col0), 0), max(int(row0), 0)
    col1, row1 = min(int(col1), src.width), min(int(row1), src.height)
    if col1 <= col0 or row1 <= row0:
        raise UnsupportedInput(f"La ventana {window} no toca la imagen ({src.width}×{src.height} px).")
    return RasterWindow.from_slices((row0, row1), (col0, col1))


def ground_bounds(grid: "RasterWindow", src: "DatasetReader") -> Bounds:
    """La caja del terreno que cubre una ventana de la rejilla de `src`."""
    from rasterio.windows import bounds

    return bounds(grid, src.transform)


def file_window(area: Bounds, src: "DatasetReader") -> "RasterWindow":
    """La misma caja del terreno en la rejilla de otro archivo (otra resolución, el mismo origen)."""
    from rasterio.windows import from_bounds

    return from_bounds(*area, src.transform).round_offsets().round_lengths()
