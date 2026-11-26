"""Par True Color + SWIR en GeoTIFF (escenario 3): el par del escenario 1 más la georreferencia del archivo.

- Es el par de composiciones de Copernicus Browser (la descarga analítica). Se lee aquí y va a la escena por
  el mismo camino que el PNG (`png_pair.load_pair`): las mismas funciones de render, inversión y ficha. La
  radiometría sigue siendo aproximada: el contenedor no recupera las bandas (R05).
- 8 bits: se divide entre 255, como el PNG. float32: el render sin cuantizar, y lo que pasa de 1 no es
  recorte. El render se detecta sobre sus 8 bits, que son el PNG de la misma descarga.
- Una sola rejilla, la de la SWIR. Si la True Color cubre la misma zona con otro tamaño, se lleva a ella como
  en el PNG; si cubre otra zona, el par no se admite.
- `window`: solo se lee esa caja. En píxeles, de la rejilla de la SWIR; la True Color lee la misma zona del
  terreno en la suya.
- El visor no sabe enseñar un TIFF: la imagen original de la escena es su render en 8 bits, en JPEG (lo
  hace el paso común, `png_pair.load_pair`).
- La fecha de adquisición, y su hora si viene, se leen de los metadatos (`acquisition`), como en las bandas.
"""

import warnings

import numpy as np
import numpy.typing as npt

from wildfire.core.scene import DEFAULT_SWIR_COMPOSITE, Georeference, OriginalImage, Scene
from wildfire.core.timing import Stopwatch
from wildfire.inputs.acquisition import acquisition_date
from wildfire.inputs.errors import UnsupportedInput
from wildfire.inputs.png_pair import Composite, InputFile, load_pair, unsupported, unsupported_file
from wildfire.inputs.window import Bounds, Window, file_window, grid_window, ground_bounds


def _read_file(file: InputFile, role: str, area: Bounds | None = None) -> Composite:
    """Una composición; con `area`, solo esa caja del terreno."""
    from rasterio.errors import NotGeoreferencedWarning, RasterioIOError
    from rasterio.io import MemoryFile
    from rasterio.windows import transform as window_transform

    def fail(problem: str) -> UnsupportedInput:
        return unsupported_file(role, file, problem)

    try:
        with MemoryFile(file.data) as memory, memory.open() as src:
            if src.count < 3:
                raise fail(f"tiene {src.count} banda{'s' * (src.count != 1)}")
            if src.dtypes[0] not in ("uint8", "float32"):
                raise fail(f"es de tipo {src.dtypes[0]}")
            if src.crs is None:
                raise fail("no trae CRS")
            # El análisis pasa la escena a longitud y latitud: un CRS local (LOCAL_CS) no tiene cómo.
            if not (src.crs.is_projected or src.crs.is_geographic):
                raise fail("trae un CRS que no se sitúa en el mapa: no es proyectado ni geográfico")
            with warnings.catch_warnings():  # sin afín, rasterio avisa y da la identidad: se rechaza aquí
                warnings.simplefilter("ignore", NotGeoreferencedWarning)
                transform = src.transform
            if transform.is_identity:
                raise fail("no trae la afín: no se sabe dónde cae cada píxel")
            box = None if area is None else file_window(area, src)
            if box is not None:
                transform = window_transform(box, transform)
            channels, no_data = src.read((1, 2, 3), window=box), src.dataset_mask(window=box) == 0
            if channels.dtype == np.float32:  # NaN o infinito sin nodata declarado: tampoco hay dato
                no_data |= ~np.isfinite(channels).all(axis=0)
                np.nan_to_num(channels, copy=False, nan=0.0, posinf=0.0, neginf=0.0)
            a, b, c, d, e, f = tuple(transform)[:6]
            georeference = Georeference(src.crs.to_string(), (a, b, c, d, e, f), "file")
            _, height, width = channels.shape
            original = OriginalImage(file.name, "tiff", file.data, width, height)
            return Composite(original, channels, no_data, georeference, acquisition_date(src.tags()))
    except RasterioIOError as e:
        raise fail("no se puede leer: no es un GeoTIFF válido") from e


def _same_zone(tc: Composite, sr: Composite) -> bool:
    """Mismo CRS y las mismas cuatro esquinas, a menos de medio píxel de la SWIR."""
    tc_geo, sr_geo = tc.georeference, sr.georeference
    assert tc_geo is not None and sr_geo is not None  # todo GeoTIFF que se lee la trae

    def corners(geo: Georeference, image: Composite) -> npt.NDArray[np.float64]:
        a, b, c, d, e, f = geo.transform
        _, h, w = image.channels.shape
        xy = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float64)
        return np.column_stack([a * xy[:, 0] + b * xy[:, 1] + c, d * xy[:, 0] + e * xy[:, 1] + f])

    a, b, _, d, e, _ = sr_geo.transform
    half_pixel = 0.5 * min(np.hypot(a, d), np.hypot(b, e))
    gap = np.abs(corners(tc_geo, tc) - corners(sr_geo, sr)).max()
    return tc_geo.crs == sr_geo.crs and bool(gap <= half_pixel)


def _window_area(swir: InputFile, window: Window) -> Bounds:
    """La caja del terreno de la ventana, en la rejilla de la SWIR."""
    from rasterio.errors import RasterioIOError
    from rasterio.io import MemoryFile

    try:
        with MemoryFile(swir.data) as memory, memory.open() as src:
            if src.crs is None:
                raise unsupported_file("swir", swir, "no trae CRS")
            return ground_bounds(grid_window(window, src), src)
    except RasterioIOError as e:
        raise unsupported_file("swir", swir, "no se puede leer: no es un GeoTIFF válido") from e


def read_geotiff_pair(
    true_color: InputFile, swir: InputFile, window: Window | None = None
) -> tuple[Composite, Composite]:
    """Las dos composiciones, con la georreferencia de cada archivo, si cubren la misma zona."""
    area = None if window is None else _window_area(swir, window)
    tc, sr = _read_file(true_color, "true_color", area), _read_file(swir, "swir", area)
    if not _same_zone(tc, sr):
        raise unsupported(
            f"La True Color ({true_color.name}) y la SWIR ({swir.name}) no cubren la misma zona en el mismo "
            "CRS"
        )
    return tc, sr


def load_geotiff_pair(
    true_color: InputFile,
    swir: InputFile,
    scale_m: float | None = None,
    stopwatch: Stopwatch | None = None,
    swir_composite: str = DEFAULT_SWIR_COMPOSITE,
) -> Scene:
    """Convierte el par en una escena con la georreferencia del archivo. La escala declarada se queda en la
    escena: el análisis usa la de la georreferencia y avisa si no cuadran (ADR 0009)."""
    return load_pair(read_geotiff_pair, true_color, swir, scale_m, stopwatch, swir_composite)
