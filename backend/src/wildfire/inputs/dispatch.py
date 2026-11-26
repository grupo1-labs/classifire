"""La puerta de entrada (`load`): reconoce el formato y elige la carga ("Puerta de entrada").

- Reconoce con las mismas funciones que el triaje (`tiff_facts`): los dos dicen lo mismo de un archivo.
- Cada carga de un par lee el par a su manera, y todas lo llevan a la escena por el mismo camino
  (`png_pair.load_pair`). Añadir un formato de par es escribir su lectura y registrarla aquí (`reader`).
- Un par GeoTIFF sin ventana pasa por el tope de píxeles por imagen del PNG (`png_pair.size_problem`) con el
  tamaño de su cabecera, antes de leerlo. Las bandas en bruto no: una banda a 10 m ya mide 10980 × 10980.
- Las bandas en bruto son una lista de archivos (`bands.load_bands`): un GeoTIFF multibanda o un TIFF o JP2
  por banda. La banda de cada archivo se reconoce aquí, sin leer los píxeles (`roles`), porque entra en la
  huella del análisis antes de cargar nada.
- Lo que no se reconoce da `UnsupportedInput` con lo que sí se ha reconocido. Lo que se admite (`SUPPORTED`)
  es un solo texto: lo dicen todas las cargas y el triaje.
"""

import io
import re
import struct
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from functools import partial

from PIL import Image, TiffImagePlugin

from wildfire.core.scene import DEFAULT_SWIR_COMPOSITE, Scene
from wildfire.core.timing import Stopwatch
from wildfire.inputs.bands import identify, load_bands
from wildfire.inputs.errors import UnsupportedInput
from wildfire.inputs.geotiff_pair import read_geotiff_pair
from wildfire.inputs.png_pair import (
    FORMATS,
    SIGNATURES,
    Composite,
    InputFile,
    Reader,
    load_pair,
    read_png_pair,
    size_problem,
    unsupported,
    unsupported_file,
)
from wildfire.inputs.window import Window

PAIR_FORMATS = tuple(FORMATS)  # los de la carga del par del escenario 1, como los nombra Pillow
UNKNOWN = "archivo de formato desconocido"
SUPPORTED = (
    "Se admiten un par PNG o JPG, o un par GeoTIFF de 3 bandas, de 8 bits o float32, con CRS: la True Color "
    "y la SWIR, por este orden. O las bandas en bruto con CRS: un GeoTIFF multibanda con la descripción de "
    "cada banda, o un TIFF o JP2 por banda con la banda en el nombre (B02, B03, B04, B8A y B12 al menos)."
)
PAIR_ROLES = ("true_color", "swir")
# La firma de un JPEG 2000: la caja de JP2 o, sin ella, el código del flujo (SOC + SIZ).
JP2_SIGNATURES = (b"\x00\x00\x00\x0cjP  \r\n\x87\n", b"\xff\x4f\xff\x51")

# Las de GeoTIFF: ModelPixelScale, ModelTiepoint, ModelTransformation y GeoKeyDirectory (el CRS).
GEOTIFF_TAGS = (33550, 33922, 34264, 34735)
ALPHA_SAMPLES = (1, 2)  # ExtraSamples: alfa asociado o no; el 0 es una banda más


@dataclass(frozen=True)
class FileFacts:
    """Lo que dice un archivo de sí mismo.

    - `format`: como lo nombra Pillow ("PNG", "JPEG", "TIFF"…).
    - `bands`: sin contar el alfa. `bits`: por banda.
    - `transparent`: la fracción de píxeles con alfa 0, o None si no trae canal alfa o no se ha leído.
    - `georeferenced`: trae etiquetas de GeoTIFF.
    - `descriptions`: la descripción de cada banda que escribe GDAL, o vacía si no trae ninguna.
    """

    name: str
    format: str
    width: int
    height: int
    bands: int
    bits: int
    alpha: bool
    transparent: float | None
    georeferenced: bool
    descriptions: tuple[str | None, ...] = ()


GDAL_METADATA = 42112
_DESCRIPTION = re.compile(r'<Item name="DESCRIPTION" sample="([0-9]+)" role="description">([^<]*)</Item>')


def _descriptions(tags: TiffImagePlugin.ImageFileDirectory_v2, samples: int) -> tuple[str | None, ...]:
    """Las descripciones de las bandas, de la etiqueta de metadatos de GDAL."""
    found = {int(i): text.strip() for i, text in _DESCRIPTION.findall(str(tags.get(GDAL_METADATA, "")))}
    return tuple(found.get(i) or None for i in range(samples)) if found else ()


def is_jp2(file: InputFile) -> bool:
    return file.data.startswith(JP2_SIGNATURES)


def tiff_facts(file: InputFile) -> FileFacts | None:
    """Las etiquetas del primer directorio de un TIFF, sin decodificar los píxeles (Pillow no abre unas
    bandas uint16). None si no es un TIFF o no se entiende: entonces lo dice la carga."""
    data = file.data
    if data[:4] not in TiffImagePlugin.PREFIXES:
        return None
    try:
        # La cabecera mide 8 bytes, y 16 en un BigTIFF ("II+"), que Pillow también abre.
        tags = TiffImagePlugin.ImageFileDirectory_v2(data[:16] if data[2:3] == b"+" else data[:8])
        fp = io.BytesIO(data)
        fp.seek(tags.next)
        tags.load(fp)
        samples = int(tags.get(277, 1))
        alpha = sum(kind in ALPHA_SAMPLES for kind in tags.get(338, ()))
        return FileFacts(
            file.name,
            "TIFF",
            int(tags[256]),
            int(tags[257]),
            bands=samples - alpha,
            bits=max(tags.get(258, (1,))),
            alpha=alpha > 0,
            transparent=None,
            georeferenced=any(tag in tags for tag in GEOTIFF_TAGS),
            descriptions=_descriptions(tags, samples - alpha),
        )
    except (KeyError, OSError, SyntaxError, TypeError, ValueError, struct.error):
        return None


def _composite_geotiff(facts: FileFacts | None) -> bool:
    """Una composición pintada en GeoTIFF: 3 bandas de 8 bits o float32, con georreferencia. Si le falta el
    CRS, lo dice su carga."""
    return facts is not None and facts.bands == 3 and facts.bits in (8, 32) and facts.georeferenced


def _what(file: InputFile, facts: FileFacts | None) -> str:
    """Qué es un archivo, como lo dice el triaje (`triage._file_line`): un TIFF con sus bandas, o el formato
    que dice su cabecera. Un PNG o un JPG, por su firma: si es raro, lo dice su carga (`png_pair.decode`)."""
    if facts is not None:
        bands = f"{facts.bands} banda{'s' * (facts.bands != 1)}"
        geo = "con georreferencia" if facts.georeferenced else "sin georreferencia"
        return f"TIFF de {bands} de {facts.bits} bits, {geo}"
    if is_jp2(file):
        return "JP2"
    for name, signature in SIGNATURES.items():
        if file.data.startswith(signature):
            return name
    try:
        with Image.open(io.BytesIO(file.data)) as image:  # solo la cabecera
            return image.format or UNKNOWN
    except Exception:  # lo que Pillow no sabe abrir, lance lo que lance
        return UNKNOWN


def _recognized_kinds(kinds: Sequence[str]) -> str:
    """Lo reconocido, agrupado: "2 TIFF de 1 banda de 32 bits, sin georreferencia"."""
    groups = [
        f"{n} archivos de formato desconocido" if what == UNKNOWN and n > 1 else f"{n} {what}"
        for what, n in Counter(kinds).items()
    ]
    return " y ".join([", ".join(groups[:-1]), groups[-1]] if len(groups) > 1 else groups)


def _read_geotiff_pair(
    true_color: InputFile, swir: InputFile, window: Window | None = None
) -> tuple[Composite, Composite]:
    """El par GeoTIFF, con el tope de píxeles por imagen del PNG mirado en la cabecera, antes de leerlo
    entero. Con ventana no: se lee solo la caja, y esa se conoce al leer."""
    if window is None:
        for role, file in zip(PAIR_ROLES, (true_color, swir), strict=True):
            facts = tiff_facts(file)
            problem = None if facts is None else size_problem(facts.width, facts.height)
            if problem:
                raise unsupported_file(
                    role, file, f"{problem}; con una ventana (window) se lee solo una caja"
                )
    return read_geotiff_pair(true_color, swir, window)


def reader(files: Sequence[InputFile]) -> Reader:
    """La lectura de un par que la puerta reconoce: PNG o JPG, o GeoTIFF. Lo que no reconoce da
    `UnsupportedInput` con lo que sí ha reconocido."""
    route = _route(files)
    if isinstance(route, list):
        raise unsupported(f"No sé cargar {_recognized(files)}: es una lista de bandas, no un par")
    return route


def _route(files: Sequence[InputFile]) -> Reader | list[tuple[str, ...]]:
    """La lectura del par o, si son bandas, la banda de cada muestra de cada archivo."""
    facts = [tiff_facts(file) for file in files]
    kinds = [_what(file, f) for file, f in zip(files, facts, strict=True)]
    if len(files) == 2:
        if all(kind in PAIR_FORMATS for kind in kinds):
            return read_png_pair
        if all(_composite_geotiff(f) for f in facts):
            return _read_geotiff_pair
    if files and all(f is not None or is_jp2(file) for file, f in zip(files, facts, strict=True)):
        names: list[tuple[str, ...]] = []
        for file, f in zip(files, facts, strict=True):
            # Un JP2 es una banda (los del .SAFE). Un TIFF sin descripciones, una por muestra.
            descriptions = (None,) if f is None else f.descriptions or (None,) * f.bands
            found = identify(file.name, descriptions)
            if isinstance(found, str):
                raise unsupported(f"No sé cargar {_recognized_kinds(kinds)}: {found}")
            names.append(found)
        return names
    raise unsupported(f"No sé cargar {_recognized_kinds(kinds) if files else 'nada'}")


def _recognized(files: Sequence[InputFile]) -> str:
    return _recognized_kinds([_what(file, tiff_facts(file)) for file in files])


def roles(files: Sequence[InputFile]) -> tuple[str, ...]:
    """El papel de cada archivo, para la huella: la True Color y la SWIR de un par, o las bandas que trae
    cada archivo ("B04" o "B02,B03,…,SCL"). Lo que no se reconoce da `UnsupportedInput`."""
    route = _route(files)
    return tuple(",".join(names) for names in route) if isinstance(route, list) else PAIR_ROLES


def load(
    files: Sequence[InputFile],
    scale_m: float | None = None,
    stopwatch: Stopwatch | None = None,
    swir_composite: str = DEFAULT_SWIR_COMPOSITE,
    window: Window | None = None,
    reflectance_offset: float = 0.0,
) -> Scene:
    """La escena de los archivos que se den: un par (la True Color y la SWIR, por este orden) o las bandas.

    - `window`: leer solo esa caja; en las cargas de GeoTIFF y de bandas.
    - `reflectance_offset`: el offset de L2A que se suma a los DN; solo con bandas.
    """
    route = _route(files)
    if isinstance(route, list):
        return load_bands(files, route, scale_m, stopwatch, window, reflectance_offset)
    if reflectance_offset:
        raise UnsupportedInput("El offset de reflectancia solo se aplica a las bandas en bruto, no a un par.")
    if window is not None:
        if route is not _read_geotiff_pair:
            raise UnsupportedInput("La ventana solo se lee en GeoTIFF o en bandas, no en un par PNG o JPG.")
        route = partial(_read_geotiff_pair, window=window)
    true_color, swir = files
    return load_pair(route, true_color, swir, scale_m, stopwatch, swir_composite)
