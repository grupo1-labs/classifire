"""Las bandas en bruto (escenario 3): un GeoTIFF multibanda o un archivo por banda, TIFF o JP2.

- Cada banda se reconoce por la descripción del archivo (nuestros `bandas.tif` la traen: B02 … B12 y SCL)
  o, si el archivo es de una banda, por su nombre (`T30TVK_20260724T105629_B04_10m.jp2`, `B04.tif` o el
  `red.tif` de las COG de Earth Search).
- La escena va en la rejilla de 20 m, la de la B12. Las bandas de 10 m se promedian en bloques de 2×2, como
  en `bandas.tif`, y se analiza a 20 m (R08).
- Radiometría `measured`: reflectancia = (DN + `reflectance_offset`) / 10 000. El offset vale 0, como
  nuestros `bandas.tif` y las COG de Earth Search; un `.SAFE` de baseline ≥ 04.00 lleva −1000
  (docs/preparacion.md).
- El 0 marca lo que no es válido, en cualquier banda. La saturación sale de la clase 1 de la SCL si viene
  (la SCL no dice qué banda: vale para todas) y, si no, del máximo del tipo de dato. No hay recorte: no hay
  render que invertir.
- Las imágenes que se ven se generan con los renders por defecto de Copernicus Browser: la True Color con
  el L2A optimizado, a 10 m si vienen sus tres bandas a 10 m, y la SWIR (B12-B8A-B04) con hcv.
- La fecha de adquisición, y su hora si viene, se leen de los metadatos (`acquisition`), nunca la de creación
  del archivo.
"""

import io
import re
import warnings
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import PurePath
from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt
from PIL import Image

from wildfire.core.models import AcquisitionDate
from wildfire.core.scene import BoolArray, FloatArray, Georeference, ImageFormat, OriginalImage, Scene
from wildfire.core.timing import Stopwatch
from wildfire.inputs.acquisition import acquisition_date, first_known
from wildfire.inputs.errors import UnsupportedInput
from wildfire.inputs.png_pair import check_scale, unsupported
from wildfire.inputs.render import render_cb_optimized, render_hcv
from wildfire.inputs.window import Window, file_window, grid_window, ground_bounds

if TYPE_CHECKING:
    from rasterio.io import DatasetReader
    from rasterio.windows import Window as RasterWindow

    from wildfire.inputs.png_pair import InputFile

REFLECTANCE_SCALE = 10000
SCL = "SCL"
SCL_SATURATED = 1  # SATURATED_OR_DEFECTIVE
REQUIRED = ("B02", "B03", "B04", "B8A", "B12")  # las de las dos imágenes y las de los detectores (esc. 1)
GRID_BAND = "B12"  # la rejilla de la escena: la de la SWIR, a 20 m
TRUE_COLOR = ("B04", "B03", "B02")
SWIR = ("B12", "B8A", "B04")
VIEWER_JPEG_QUALITY = 95

# Los nombres de las bandas en las COG de Earth Search (element84), que no llevan el de Sentinel-2.
ALIASES = {
    "coastal": "B01",
    "blue": "B02",
    "green": "B03",
    "red": "B04",
    "rededge1": "B05",
    "rededge2": "B06",
    "rededge3": "B07",
    "nir": "B08",
    "nir08": "B8A",
    "nir09": "B09",
    "swir16": "B11",
    "swir22": "B12",
    "scl": SCL,
}
_BAND = re.compile(r"(?<![a-z0-9])(?:b(8a|0?[1-9]|1[0-2])|(scl))(?![a-z0-9])", re.IGNORECASE)


def band_name(text: str) -> str | None:
    """La banda que nombra un texto (una descripción o el nombre de un archivo), o None si no nombra una
    sola."""
    text = text.strip()
    stem = PurePath(text).stem.lower()
    if stem in ALIASES:
        return ALIASES[stem]
    found = {_normalized(m[1], m[2]) for m in _BAND.finditer(PurePath(text).stem)}
    return found.pop() if len(found) == 1 else None


def _normalized(number: str | None, scl: str | None) -> str:
    if scl:
        return SCL
    assert number is not None
    return "B8A" if number.upper() == "8A" else f"B{int(number):02d}"


def identify(file_name: str, descriptions: Sequence[str | None]) -> tuple[str, ...] | str:
    """La banda de cada muestra del archivo, o el motivo por el que no se reconocen.

    Por la descripción; si el archivo es de una banda y no la trae, por el nombre del archivo."""
    if len(descriptions) == 1 and not descriptions[0]:
        name = band_name(file_name)
        return (name,) if name else f"no reconozco la banda de {file_name} por su nombre"
    if not all(descriptions):
        return f"{file_name} no dice qué banda es cada una"
    names = tuple(band_name(d or "") for d in descriptions)
    if None in names:
        unknown = ", ".join(d or "" for d, n in zip(descriptions, names, strict=True) if n is None)
        return f"no reconozco las bandas {unknown} de {file_name}"
    return tuple(n for n in names if n is not None)


@dataclass(frozen=True)
class _Band:
    """Una banda leída en su resolución: sus DN, sin dato y saturación ya en la rejilla de la escena."""

    dn: npt.NDArray[np.integer]
    factor: int  # 1 a 20 m; 2 a 10 m
    file: "InputFile"
    format: ImageFormat


def _fail(problem: str) -> UnsupportedInput:
    return unsupported(problem)


def _check_georeferenced(src: "DatasetReader", name: str) -> None:
    from rasterio.errors import NotGeoreferencedWarning

    if src.crs is None:
        raise _fail(f"{name} no trae CRS")
    if not (src.crs.is_projected or src.crs.is_geographic):
        raise _fail(f"{name} trae un CRS que no se sitúa en el mapa: no es proyectado ni geográfico")
    with warnings.catch_warnings():  # sin afín, rasterio avisa y da la identidad: se rechaza aquí
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        if src.transform.is_identity:
            raise _fail(f"{name} no trae la afín: no se sabe dónde cae cada píxel")
    if not np.issubdtype(np.dtype(src.dtypes[0]), np.unsignedinteger):
        raise _fail(f"{name} es de tipo {src.dtypes[0]}: las bandas van en enteros sin signo (DN)")


def _acquisition_date(sources: Sequence["DatasetReader"]) -> AcquisitionDate | None:
    return first_known(acquisition_date(src.tags()) for src in sources)


def _blocks(a: npt.NDArray[np.generic], factor: int) -> npt.NDArray[np.generic]:
    """(alto·f, ancho·f) → (alto, ancho, f·f): los píxeles de 10 m de cada píxel de 20 m."""
    h, w = a.shape[0] // factor, a.shape[1] // factor
    return a.reshape(h, factor, w, factor).swapaxes(1, 2).reshape(h, w, factor * factor)


def _to_grid_mean(dn: npt.NDArray[np.integer], factor: int) -> FloatArray:
    if factor == 1:
        return dn.astype(np.float32)
    return _blocks(dn, factor).astype(np.float32).mean(axis=2, dtype=np.float32)


def _to_grid_any(mask: BoolArray, factor: int) -> BoolArray:
    return mask if factor == 1 else _blocks(mask, factor).any(axis=2)


def _jpeg(rgb: npt.NDArray[np.uint8]) -> bytes:
    """Sin submuestreo del color (4:4:4): el fuego son puntos de pocos píxeles."""
    buf = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(rgb.transpose(1, 2, 0))).save(
        buf, "JPEG", quality=VIEWER_JPEG_QUALITY, subsampling=0
    )
    return buf.getvalue()


def band_format(file: "InputFile") -> ImageFormat:
    """El formato de un archivo de bandas: JP2 o TIFF (la puerta no deja pasar otro)."""
    from wildfire.inputs.dispatch import is_jp2

    return "jp2" if is_jp2(file) else "tiff"


def _image_name(bands: Sequence[_Band]) -> str:
    names = list(dict.fromkeys(b.file.name for b in bands))
    return " + ".join(names)


def load_bands(
    files: Sequence["InputFile"],
    names: Sequence[tuple[str, ...]],
    scale_m: float | None = None,
    stopwatch: Stopwatch | None = None,
    window: Window | None = None,
    reflectance_offset: float = 0.0,
) -> Scene:
    """La escena de las bandas. `names`: la banda de cada muestra de cada archivo (`identify`). La escala que
    se declara pasa por la misma regla que la del par (`check_scale`), aunque el archivo traiga la suya."""
    from rasterio.errors import RasterioIOError
    from rasterio.io import MemoryFile

    check_scale(scale_m)
    sw = stopwatch or Stopwatch()
    where: dict[str, tuple[int, int]] = {}  # banda → (archivo, muestra de 1 en adelante)
    for i, file_names in enumerate(names):
        for j, name in enumerate(file_names):
            if name in where:
                raise _fail(
                    f"La banda {name} llega dos veces ({files[where[name][0]].name} y {files[i].name})"
                )
            where[name] = (i, j + 1)
    if missing := [b for b in REQUIRED if b not in where]:
        raise _fail(f"Faltan las bandas {', '.join(missing)}: hacen falta {', '.join(REQUIRED)}")

    memories: list[MemoryFile] = []
    try:
        with sw.stage("read"):
            sources = []
            for file in files:
                memory = MemoryFile(file.data)
                memories.append(memory)
                try:
                    src = memory.open()
                except RasterioIOError as e:
                    raise _fail(f"{file.name} no se puede leer: no es un GeoTIFF ni un JP2 válido") from e
                _check_georeferenced(src, file.name)
                sources.append(src)
            read = _read_all(files, sources, where, window)
            grid_src, grid_window_ = read.grid
        with sw.stage("scene"):
            return _scene(read, grid_src, grid_window_, sources, scale_m, reflectance_offset)
    finally:
        for memory in memories:
            memory.close()


@dataclass(frozen=True)
class _Read:
    bands: dict[str, _Band]
    grid: tuple["DatasetReader", "RasterWindow"]


def _read_all(
    files: Sequence["InputFile"],
    sources: Sequence["DatasetReader"],
    where: dict[str, tuple[int, int]],
    window: Window | None,
) -> _Read:
    from rasterio.windows import Window as RasterWindow

    grid_index = where[GRID_BAND][0]
    grid_src = sources[grid_index]
    grid = (
        grid_window(window, grid_src)
        if window is not None
        else RasterWindow.from_slices((0, grid_src.height), (0, grid_src.width))
    )
    area = ground_bounds(grid, grid_src)
    grid_res = abs(grid_src.transform.a)
    by_file: dict[int, list[tuple[str, int]]] = {}
    for name, (i, sample) in where.items():
        by_file.setdefault(i, []).append((name, sample))
    bands: dict[str, _Band] = {}
    for i, entries in by_file.items():
        src, file = sources[i], files[i]
        if src.crs != grid_src.crs:
            raise _fail(f"{file.name} va en otro CRS que la B12 ({src.crs} y {grid_src.crs})")
        ratio = grid_res / abs(src.transform.a)
        factor = round(ratio)
        if factor not in (1, 2) or abs(ratio - factor) > 1e-6:
            res = f"{abs(src.transform.a):g}"
            raise _fail(f"{file.name} va a {res} de píxel y la B12 a {grid_res:g}: solo se admiten 10 y 20 m")
        own = file_window(area, src)
        expected = (int(grid.height) * factor, int(grid.width) * factor)
        inside = own.col_off >= 0 and own.row_off >= 0
        inside &= own.col_off + own.width <= src.width and own.row_off + own.height <= src.height
        if not inside or (int(own.height), int(own.width)) != expected:
            raise _fail(f"{file.name} no cubre la misma zona que la B12")
        stack = src.read([s for _, s in entries], window=own)
        for (name, _), dn in zip(entries, stack, strict=True):
            bands[name] = _Band(dn, factor, file, band_format(file))
    return _Read(bands, (grid_src, grid))


def _scene(
    read: _Read,
    grid_src: "DatasetReader",
    grid: "RasterWindow",
    sources: Sequence["DatasetReader"],
    scale_m: float | None,
    offset: float,
) -> Scene:
    from rasterio.windows import transform as window_transform

    bands = read.bands
    shape = (int(grid.height), int(grid.width))
    invalid = np.zeros(shape, np.bool_)
    for b in bands.values():
        invalid |= _to_grid_any(b.dn == 0, b.factor)
    scl = bands.get(SCL)
    reflectance: dict[str, FloatArray] = {}
    saturated: dict[str, BoolArray] = {}
    k = np.float32(1 / REFLECTANCE_SCALE)
    for name, b in bands.items():
        if name == SCL:
            continue
        refl = _to_grid_mean(b.dn, b.factor)
        if offset:
            refl += np.float32(offset)
        refl *= k
        reflectance[name] = refl
        if scl is None:
            saturated[name] = _to_grid_any(b.dn == np.iinfo(b.dn.dtype).max, b.factor)
    if scl is not None:
        scl_saturated = _to_grid_any(scl.dn == SCL_SATURATED, scl.factor)
        saturated = {name: scl_saturated for name in reflectance}

    # Las imágenes: la True Color a 10 m si vienen sus tres bandas a 10 m; si no, a 20 m.
    tc_bands, swir_bands = [bands[n] for n in TRUE_COLOR], [bands[n] for n in SWIR]

    def true_color() -> OriginalImage:
        if all(b.factor == 2 for b in tc_bands):
            refl = np.stack([(b.dn.astype(np.float32) + np.float32(offset)) * k for b in tc_bands])
            no_data = np.logical_or.reduce([b.dn == 0 for b in tc_bands])
        else:
            refl, no_data = np.stack([reflectance[n] for n in TRUE_COLOR]), invalid
        rgb = render_cb_optimized(refl)
        rgb[:, no_data] = 0
        return OriginalImage(
            _image_name(tc_bands), tc_bands[0].format, _jpeg(rgb), rgb.shape[2], rgb.shape[1]
        )

    def swir() -> OriginalImage:
        rgb = render_hcv(np.stack([reflectance[n] for n in SWIR]))
        rgb[:, invalid] = 0
        return OriginalImage(_image_name(swir_bands), swir_bands[0].format, _jpeg(rgb), shape[1], shape[0])

    # A la vez: numpy y Pillow sueltan el GIL (~0,4 s menos con 3864 × 2564 px).
    with ThreadPoolExecutor(2) as pool:
        tc_image, swir_image = pool.submit(true_color), pool.submit(swir)
        images = tc_image.result(), swir_image.result()
    a, b, c, d, e, f = tuple(window_transform(grid, grid_src.transform))[:6]
    return Scene(
        bands=reflectance,
        valid=~invalid,
        clipped={},
        saturated=saturated,
        radiometry="measured",
        render=None,
        georeference=Georeference(grid_src.crs.to_string(), (a, b, c, d, e, f), "file"),
        scale_m=scale_m,
        true_color=images[0],
        swir=images[1],
        acquisition_date=_acquisition_date(sources),
    )
