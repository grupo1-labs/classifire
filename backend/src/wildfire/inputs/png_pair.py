"""El par True Color + SWIR: su paso común a la escena y su lectura en PNG o JPG de 8 bits (escenario 1).

- True Color = B04-B03-B02 y SWIR = B12-B8A-B04. Cada carga lee el par a su manera (aquí, el PNG o el JPG
  que exporta Copernicus Browser, con o sin canal alfa; en `geotiff_pair`, el GeoTIFF) y todas lo llevan a la
  escena por el mismo camino, `load_pair`. El triaje recorre su primera mitad, `prepare_pair`.
- Una sola cuadrícula, la de la SWIR. Si la True Color llega con otro tamaño, se reescala.
- No es válido el negro de relleno ni lo que el archivo marca sin dato: un alfa con ceros es la máscara de
  válidos. Un par sin ningún píxel válido no se admite.
- El PNG o el JPG se mira en la cabecera antes de decodificar: el formato y el tope de píxeles por imagen
  (`MAX_PIXELS`). Lo que Pillow no sabe leer da `UnsupportedInput`, no un 500.
- Si el B04 de las dos imágenes no cuadra, o no hay con qué compararlo, un aviso de la carga pregunta si están
  cambiadas las imágenes. Lo dice también el triaje, que lo lee de la escena.
- La descarga básica, que solo llega en PNG o JPG, trae una barra arriba y, encima de la imagen, rótulos,
  escala y créditos (R05). Nada de eso es válido. Lo dibujado va además en `Scene.overlay`, para que el área
  quemada lo rellene, y un aviso de la carga dice qué se excluye y cuánto. Lo dibujado solo se separa si el
  B04 de las dos imágenes cuadra.
- El render de cada imagen se detecta en las dos imágenes enteras, solo con los píxeles válidos, y se
  invierte antes de cualquier umbral (R01, `render.py`). La SWIR en JPEG tiene su propio umbral del pico de
  255, porque la compresión lo sube. El 255 es recorte: solo se sabe que la reflectancia llegaba al tope del
  render.

Cualquier otro archivo da `UnsupportedInput` con un mensaje que dice qué se admite.
"""

import io
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from typing import cast
from warnings import catch_warnings

import numpy as np
import numpy.typing as npt
from PIL import Image
from scipy import ndimage as ndi

from wildfire.core.analysis import format_number
from wildfire.core.measures.components import EIGHT
from wildfire.core.models import AcquisitionDate
from wildfire.core.scene import (
    DEFAULT_SWIR_COMPOSITE,
    SWIR_COMPOSITES,
    BoolArray,
    FloatArray,
    Georeference,
    ImageFormat,
    OriginalImage,
    Scene,
)
from wildfire.core.timing import Stopwatch
from wildfire.inputs.acquisition import first_known
from wildfire.inputs.errors import UnsupportedInput
from wildfire.inputs.render import (
    HCV_KNEE,
    HCV_MAX,
    RESIDUAL_MAX,
    Channels,
    RenderDetection,
    clip_masks,
    detect_render,
    invert,
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
FORMATS: dict[str, ImageFormat] = {"PNG": "png", "JPEG": "jpeg"}
# La puerta reconoce un PNG o un JPG por su firma, sin Pillow; lo que tenga de raro lo dice `decode`.
SIGNATURES = {"PNG": PNG_SIGNATURE, "JPEG": b"\xff\xd8\xff"}
# El tope de píxeles por imagen, que se mira en la cabecera (`size_problem`). Ningún caso real se acerca: el
# mayor es la True Color a 10 m, 7728 × 5128 (39,6 Mpx), y la SWIR mayor, 3864 × 2564 (9,9 Mpx). Pillow solo
# avisa desde 89,5 Mpx y no abre de 179 Mpx en adelante.
MAX_PIXELS = 8000 * 8000
OVER_THE_CAP = f"pasa del tope de {MAX_PIXELS // 10**6} millones de píxeles por imagen"
# La escala que se admite, en m/px. Las de verdad van de 10 a 60 (la exportación por defecto, ~58–68). Fuera
# de aquí no es una de estas imágenes, y lo absurdo rompía el análisis con un 500: 1e160 desbordaba el área
# (px · escala²) y 1e-300, el filtro del destello (40 m en píxeles).
MIN_SCALE_M, MAX_SCALE_M = 1.0, 1000.0
# Lo que dicen de una escala fuera de rango todas las entradas: las cargas, la API y la CLI. La web lo escribe
# igual, con el rango que publica el OpenAPI.
SCALE_PROBLEM = (
    f"Los metros por píxel deben ser un número entre {format_number(MIN_SCALE_M)} y "
    f"{format_number(MAX_SCALE_M)}."
)

TRUE_COLOR_BANDS = ("B04", "B03", "B02")
SWIR_BANDS = ("B12", "B8A")  # el tercer canal (B04) se toma de la True Color
# La descarga básica de Copernicus Browser solo llega en PNG o JPG: un TIFF no trae barra ni rótulos.
BASIC_DOWNLOAD_FORMATS: tuple[ImageFormat, ...] = ("png", "jpeg")
# Lo que el visor (el navegador) abre tal cual. De lo demás (un TIFF) enseña el render en 8 bits, en JPEG.
VIEWER_FORMATS: tuple[ImageFormat, ...] = ("png", "jpeg")
VIEWER_JPEG_QUALITY = 95

# Los canales de una composición, (3, alto, ancho): uint8 o, de un TIFF float32, el render sin cuantizar.
CompositeChannels = Channels | FloatArray


@dataclass(frozen=True)
class InputFile:
    name: str
    data: bytes


@dataclass(frozen=True)
class Composite:
    """Una de las dos composiciones, ya leída: lo que el paso común a la escena necesita de su archivo.

    - `original`: la imagen tal como llegó: su nombre, su formato, sus bytes y su tamaño. Su render, y lo que
      enseña el visor si no sabe abrirla, los pone el paso común.
    - `channels`: (3, alto, ancho), en uint8 o, de un TIFF float32, el render sin cuantizar.
    - `no_data`: lo que el propio archivo marca sin dato (el alfa con ceros, el nodata o la máscara), o None.
    - `georeference`: la del archivo, o None.
    - `acquisition_date`: la fecha de adquisición de sus metadatos, con su hora si la traen; o None.
    """

    original: OriginalImage
    channels: CompositeChannels
    no_data: BoolArray | None = None
    georeference: Georeference | None = None
    acquisition_date: AcquisitionDate | None = None


# La lectura de un par: de los dos archivos a las dos composiciones, o `UnsupportedInput`.
Reader = Callable[[InputFile, InputFile], tuple[Composite, Composite]]


ROLE_NAMES = {"true_color": "La True Color", "swir": "La SWIR"}


def unsupported(problem: str) -> UnsupportedInput:
    """El error de lo que no se admite: qué falla y lo que admite la puerta, con el mismo texto en todas las
    cargas y en el triaje."""
    # Aquí y no arriba: la puerta (`dispatch`) importa las cargas, y este módulo cargaría antes que ella.
    from wildfire.inputs.dispatch import SUPPORTED

    return UnsupportedInput(f"{problem}. {SUPPORTED}")


def unsupported_file(role: str, file: InputFile, problem: str) -> UnsupportedInput:
    """El error de un archivo del par que su lectura no admite: cuál es y qué falla."""
    return unsupported(f"{ROLE_NAMES[role]} ({file.name}) {problem}")


def size_problem(width: int, height: int) -> str | None:
    """Lo que falla de una imagen que pasa del tope de píxeles (`MAX_PIXELS`), con el tamaño de su cabecera.
    None si cabe."""
    return f"mide {width} × {height} px: {OVER_THE_CAP}" if width * height > MAX_PIXELS else None


def decode(file: InputFile, role: str) -> Composite:
    """Una imagen PNG o JPG de 8 bits, RGB o RGBA, de hasta `MAX_PIXELS`. Si no lo es, `UnsupportedInput` con
    lo que falla. El formato y el tamaño se miran en la cabecera, antes de decodificar: un EPS no llega a
    Ghostscript, ni una cabecera enorme a la memoria."""
    try:  # todo lo que hace Pillow con el archivo
        image = Image.open(io.BytesIO(file.data))  # solo la cabecera
        fmt = FORMATS.get(image.format or "")
        too_big = size_problem(image.width, image.height)
        if fmt is not None and too_big is None:
            image.load()
            if image.mode == "P":
                image = image.convert("RGBA" if "transparency" in image.info else "RGB")
    except Image.DecompressionBombError as e:  # más de 179 Mpx: Pillow ni la abre
        raise unsupported_file(role, file, OVER_THE_CAP) from e
    except Exception as e:  # con un archivo roto, Pillow lanza de todo: struct.error, IndexError…
        raise unsupported_file(role, file, "no se puede leer: no es una imagen válida") from e
    if fmt is None:
        raise unsupported_file(role, file, f"llegó en {image.format or 'un formato desconocido'}")
    if too_big:
        raise unsupported_file(role, file, too_big)
    bit_depth = file.data[24] if file.data[:8] == PNG_SIGNATURE and len(file.data) > 24 else 8
    if bit_depth > 8:
        raise unsupported_file(role, file, f"tiene {bit_depth} bits por canal y no 8 bits")
    if image.mode not in ("RGB", "RGBA"):
        raise unsupported_file(role, file, f"no es RGB (modo {image.mode})")
    arr = np.asarray(image)
    # Canales contiguos: las tablas y las comparaciones van el doble de rápido que sobre RGB entrelazado.
    channels = np.ascontiguousarray(arr[..., :3].transpose(2, 0, 1))
    transparent = arr[..., 3] == 0 if image.mode == "RGBA" else None
    return Composite(
        OriginalImage(file.name, fmt, file.data, image.width, image.height), channels, transparent
    )


def read_png_pair(true_color: InputFile, swir: InputFile) -> tuple[Composite, Composite]:
    """Las dos imágenes a la vez: Pillow suelta el GIL al decodificar, y el par tarda un tercio menos (0,73 →
    0,49 s con 3864 × 2564). `map` da los resultados en orden: el error de la True Color sale primero."""
    with ThreadPoolExecutor(2) as pool:
        tc, sr = pool.map(decode, (true_color, swir), ("true_color", "swir"))
    return tc, sr


def _to_grid(
    image: Composite, width: int, height: int
) -> tuple[CompositeChannels, CompositeChannels, BoolArray | None]:
    """En la cuadrícula de la SWIR: los valores, con bilineal; para el recorte, el relleno y lo que no tiene
    dato, el vecino más próximo (no se mezclan). Banda a banda, con el tipo de entrada: uint8 o float32 (los
    modos "L" y "F" de Pillow)."""
    if image.channels.shape[1:] == (height, width):
        return image.channels, image.channels, image.no_data

    def resized(band: npt.NDArray[np.generic], method: Image.Resampling) -> npt.NDArray[np.generic]:
        return np.asarray(Image.fromarray(band).resize((width, height), method))

    values = cast(
        CompositeChannels, np.stack([resized(c, Image.Resampling.BILINEAR) for c in image.channels])
    )
    exact = cast(CompositeChannels, np.stack([resized(c, Image.Resampling.NEAREST) for c in image.channels]))
    if image.no_data is None:
        return values, exact, None
    return values, exact, resized(image.no_data, Image.Resampling.NEAREST).astype(np.bool_)


def _as_dn(channels: CompositeChannels) -> Channels:
    """Los 8 bits del render: los mismos en uint8; en float32, como los pasa a 8 bits Copernicus Browser."""
    if channels.dtype == np.uint8:
        return channels.astype(np.uint8, copy=False)
    return np.round(np.clip(channels, 0, 1) * 255).astype(np.uint8)


def _black(channels: CompositeChannels) -> BoolArray:
    """Relleno: los tres canales (primer eje) a cero."""
    return (channels[0] == 0) & (channels[1] == 0) & (channels[2] == 0)


def percent(fraction: float) -> str:
    """Una fracción como porcentaje con un decimal; lo que no llega al 0,1 % no se da por un 0 %."""
    value = round(100 * fraction, 1)
    return f"{format_number(value)} %" if value else "menos del 0,1 %"


def format_decimals(x: float, digits: int) -> str:
    """Un número con `digits` decimales y coma decimal: 0,0816."""
    return f"{x:.{digits}f}".replace(".", ",")


def b04_matches(renders: RenderDetection) -> bool | None:
    """Si el B04 de la True Color y el de la SWIR cuadran con algún render: el mejor residuo baja de
    `RESIDUAL_MAX` (R01), como en `detect_render`. None si no hay píxeles que comparar."""
    residual = min(renders.residuals.values())
    return bool(residual < RESIDUAL_MAX) if np.isfinite(residual) else None


def _b04_warning(renders: RenderDetection) -> str:
    """El aviso del par cuyo B04 no cuadra (`b04_matches`), o no se puede comparar. Lo dice también el
    triaje, que lo lee de la escena."""
    residual = min(renders.residuals.values())
    verdict = (
        f"no cuadra entre las dos imágenes (residuo {format_decimals(residual, 4)}; cuadra por debajo de "
        f"{format_decimals(RESIDUAL_MAX, 2)})"
        if np.isfinite(residual)
        else "no se puede comparar entre las dos imágenes (no hay píxeles que comparar)"
    )
    return (
        f"El B04 {verdict}: ¿están cambiadas las imágenes? Si no, la SWIR quizá no sea "
        f"{DEFAULT_SWIR_COMPOSITE}: hay que declarar la composición antes de analizar (--swir-composite "
        f"admite: {', '.join(SWIR_COMPOSITES)})."
    )


# La descarga básica de Copernicus Browser: la barra de arriba y lo dibujado encima (R05,
# `research/prototipos/r5-falsos-positivos/exportacion_real.py`), con sus valores. Se ajustaron con la
# exportación del 24 jul, sin validación independiente.
BAR_JUMP = 20  # salto de la mediana de luz por fila: 65–69 niveles en la básica real; ≤ 2,3 en la analítica


def _bar_rows(tc: Channels, sr: Channels, invalid: BoolArray) -> int:
    """Filas de la barra de arriba de la descarga básica (R05 `barra`), solo con las dos imágenes: el mayor
    salto hacia arriba de la mediana de luz por fila en el 10 % de arriba, si pasa de `BAR_JUMP`. 0 sin
    barra.

    La mediana va sin lo que no es válido (el relleno y lo transparente): si contara, un borde de pasada
    que cruce la mitad de una fila daría un salto de 0 a la luz de la imagen. La barra oscurece la imagen a
    la mitad: lo de debajo no se puede invertir, así que solo deja de ser válido.
    """
    # ponytail: una fila con pocos píxeles con dato da una mediana ruidosa; en los 60 pares de
    # data/external/casos, el salto más alto es de 6,3 niveles (26 jul, S2B a 60 m, bajo el borde de pasada).
    n = max(2, tc.shape[1] // 10)
    light = (tc[:, :n].mean(axis=0, dtype=np.float32) + sr[:, :n].mean(axis=0, dtype=np.float32)) / 2
    light[invalid[:n]] = np.nan
    with catch_warnings(action="ignore", category=RuntimeWarning):  # una fila sin ningún dato: sin mediana
        jumps = np.nan_to_num(np.diff(np.nanmedian(light, axis=1)))  # y sin salto
    if not jumps.size:  # una imagen de una sola fila
        return 0
    k = int(np.argmax(jumps))
    return k + 1 if jumps[k] > BAR_JUMP else 0


KNEE_REFLECTANCE = HCV_KNEE * HCV_MAX  # ρ = 0,368: por encima, la SWIR comprime (0,021 por nivel)
# Lo dibujado: la incoherencia del B04 que lo marca, bajo la rodilla y sobre ella, y el trozo mínimo en px.
# PNG: la analítica real no pasa de 0,015. JPEG: el umbral más bajo con ≤ 0,1 % de falsas alarmas en la
# analítica pasada por el JPEG 92 de Pillow; marca el 69 % de los rótulos de la básica real en JPG.
OVERLAY_THRESHOLDS: dict[ImageFormat, tuple[float, float, int]] = {
    "png": (0.02, 0.02, 1),
    "jpeg": (0.06, 0.5, 5),
}
# Lo dibujado de la básica real ocupa un 3 % de la imagen, con su margen. Si pasa del 20 %, no son rótulos:
# el B04 de las dos imágenes no cuadra lo bastante para separarlos (p. ej., la True Color con otro gamma, que
# aun así baja de `RESIDUAL_MAX`). No es más bajo porque un píxel suelto pesa 9 con el margen.
OVERLAY_MAX = 0.2


def _overlay(b04_tc: FloatArray, b04_swir: FloatArray, fmt: ImageFormat) -> BoolArray:
    """Lo dibujado encima de la descarga básica (R05 `superposicion`, sin la barra): el B04 de la True Color y
    el de la SWIR no cuadran, porque lo dibujado es igual en las dos imágenes y la imagen no. Con 1 px de
    margen, por el suavizado de los bordes."""
    low, high, min_px = OVERLAY_THRESHOLDS[fmt]
    drawn = np.abs(b04_tc - b04_swir) > np.where(np.maximum(b04_tc, b04_swir) < KNEE_REFLECTANCE, low, high)
    if min_px > 1:  # sin las motas sueltas que deja la compresión
        labels, count = cast(tuple[npt.NDArray[np.int32], int], ndi.label(drawn, EIGHT))
        drawn = (np.bincount(labels[drawn], minlength=count + 1) >= min_px)[labels]  # la etiqueta 0 cuenta 0
    return cast(BoolArray, ndi.binary_dilation(drawn, EIGHT))


def _basic_download_warning(bar_rows: int, drawn: BoolArray | None) -> str:
    """El aviso de la carga: qué se excluye de la descarga básica y cuánto. `drawn`: lo dibujado encima, o
    None si el B04 no cuadra lo bastante para buscarlo."""
    bar = f"la barra ({bar_rows} fila{'s' * (bar_rows != 1)})"
    if drawn is None:
        return (
            f"Descarga básica: se excluye {bar}, pero los rótulos no se pueden separar de la imagen "
            "(el B04 de las dos imágenes no cuadra lo bastante) y pueden dar detecciones falsas."
        )
    if not drawn.any():
        return f"Descarga básica: se excluye {bar}."
    return (
        f"Descarga básica: se excluyen {bar} y los rótulos ({percent(float(drawn.mean()))} de la imagen); "
        "el área quemada bajo los rótulos se toma de sus vecinos."
    )


@dataclass(frozen=True)
class PreparedPair:
    """La primera mitad del paso a la escena, hasta el render, que comparten las cargas y el triaje.

    - `scene`: la escena sin bandas: la cuadrícula, los válidos, lo dibujado encima, los avisos de la carga,
      la georreferencia y el render de cada imagen. Basta para la ficha de la entrada.
    - `renders`: el render de cada imagen con sus pruebas (residuos y picos), sin contar lo que no es válido.
    - `true_color`, `true_color_exact` y `swir`: los canales, (3, alto, ancho), en la cuadrícula de la SWIR,
      en uint8 o en float32, como llegaron. Si la True Color se reescaló, `true_color` es bilineal y
      `true_color_exact`, el vecino más próximo (para el recorte, que no se mezcla).
    """

    scene: Scene
    renders: RenderDetection
    true_color: CompositeChannels
    true_color_exact: CompositeChannels
    swir: CompositeChannels


def prepare_pair(tc: Composite, sr: Composite) -> PreparedPair:
    """El par en la cuadrícula de la SWIR, con lo que no es válido (el relleno, lo que el archivo marca sin
    dato y, en la descarga básica, la barra y lo dibujado encima) y el render de cada imagen. No invierte las
    bandas: solo el B04, si hay barra, para buscar lo dibujado encima."""
    _, height, width = sr.channels.shape
    tc_values, tc_exact, tc_no_data = _to_grid(tc, width, height)
    invalid = _black(tc_exact) | _black(sr.channels)
    for no_data in (tc_no_data, sr.no_data):
        if no_data is not None:
            invalid |= no_data
    if invalid.all():  # sin esto, salía un análisis correcto y vacío, sin ningún aviso
        raise UnsupportedInput(
            "No hay píxeles con datos: en cada píxel, la True Color o la SWIR es negro de relleno, "
            "transparente o sin dato."
        )
    # El render se reconoce en 8 bits: los del archivo o, en un TIFF float32, los de su PNG.
    tc_dn, sr_dn = _as_dn(tc_values), _as_dn(sr.channels)
    basic_download = all(c.original.format in BASIC_DOWNLOAD_FORMATS for c in (tc, sr))
    bar = _bar_rows(_as_dn(tc_exact), sr_dn, invalid) if basic_download else 0
    invalid[:bar] = True

    renders = detect_render(tc_dn, sr_dn, sr.original.format, ~invalid)
    overlay = None
    warnings: list[str] = []
    if bar:  # solo la descarga básica trae barra; sin ella, no se busca lo dibujado encima (R05)
        drawn = None
        # Lo dibujado se ve porque el B04 de la imagen cuadra entre las dos. Si no cuadra (p. ej., la SWIR
        # no es B12-B8A-B04), no se busca: se llevaría la imagen entera y escondería el aviso del triaje.
        if b04_matches(renders):
            # Basta con que una imagen sea JPEG: su ruido también descuadra el B04.
            fmt: ImageFormat = "jpeg" if "jpeg" in (tc.original.format, sr.original.format) else "png"
            # ponytail: la True Color se invierte aquí y otra vez en la carga (~50 ms a 1470 × 902).
            b04_tc = invert(renders.true_color.name, tc_dn)[0]
            b04_swir = invert(renders.swir.name, sr_dn[2:])[0]
            # La fila de debajo de la barra entra por el margen, y es lo que toca: la barra la oscurece en
            # parte (en la básica real, un 24 % de sus píxeles no cuadra; en la fila siguiente, un 4 %).
            drawn = _overlay(b04_tc, b04_swir, fmt) & ~invalid
            if drawn.mean() > OVERLAY_MAX:
                drawn = None
        if drawn is not None and drawn.any():
            overlay = drawn
            invalid |= drawn
            # Lo dibujado puede tener cualquier color: el render se vuelve a reconocer sin ello.
            # ponytail: si aquí cambia el render, lo dibujado no se recalcula con el nuevo; con las
            # exportaciones reales del 24 jul no cambia.
            renders = detect_render(tc_dn, sr_dn, sr.original.format, ~invalid)
        warnings.append(_basic_download_warning(bar, drawn))
    if not b04_matches(renders):  # también sin muestra
        warnings.append(_b04_warning(renders))
    scene = Scene(
        bands={},
        valid=~invalid,
        clipped={},
        saturated={},
        radiometry="approximate",
        render=None,
        georeference=sr.georeference,  # la de la cuadrícula: la de la SWIR
        scale_m=None,
        acquisition_date=first_known((sr.acquisition_date, tc.acquisition_date)),
        true_color=replace(tc.original, render=renders.true_color),
        swir=replace(sr.original, render=renders.swir),
        overlay=overlay,
        warnings=tuple(warnings),
    )
    return PreparedPair(scene, renders, tc_values, tc_exact, sr.channels)


def _with_bands(pair: PreparedPair, scale_m: float | None, swir_composite: str) -> Scene:
    """La segunda mitad: las bandas, invertidas con el render de cada imagen, y su recorte."""
    tc_render, sr_render = pair.renders.true_color.name, pair.renders.swir.name
    tc_refl, sr_refl = invert(tc_render, pair.true_color), invert(sr_render, pair.swir[:2])
    bands = {name: tc_refl[i] for i, name in enumerate(TRUE_COLOR_BANDS)}
    bands |= {name: sr_refl[i] for i, name in enumerate(SWIR_BANDS)}
    tc_clip = clip_masks(tc_render, pair.true_color_exact)
    sr_clip = clip_masks(sr_render, pair.swir[:2])
    clipped = {name: tc_clip[i] for i, name in enumerate(TRUE_COLOR_BANDS)}
    clipped |= {name: sr_clip[i] for i, name in enumerate(SWIR_BANDS)}
    no_saturation = np.zeros(pair.scene.valid.shape, np.bool_)
    return replace(
        pair.scene,
        bands=bands,
        clipped=clipped,
        saturated={name: no_saturation for name in bands},
        scale_m=scale_m,
        swir_composite=swir_composite,
    )


def _for_viewer(image: OriginalImage, channels: CompositeChannels) -> OriginalImage:
    """Un PNG o un JPG se enseñan tal cual; un TIFF, que el navegador no abre, en JPEG desde su render en 8
    bits, sin submuestreo del color (4:4:4): el fuego son puntos de pocos píxeles."""
    if image.format in VIEWER_FORMATS:
        return image
    buf = io.BytesIO()
    rgb = np.ascontiguousarray(_as_dn(channels).transpose(1, 2, 0))
    Image.fromarray(rgb).save(buf, "JPEG", quality=VIEWER_JPEG_QUALITY, subsampling=0)
    return replace(image, data=buf.getvalue())


def check_scale(scale_m: float | None) -> None:
    """La escala de todas las cargas, la del par y la de las bandas: ninguna, o de `MIN_SCALE_M` a
    `MAX_SCALE_M` m/px. Si no, `UnsupportedInput` con `SCALE_PROBLEM`."""
    if scale_m is not None and not MIN_SCALE_M <= scale_m <= MAX_SCALE_M:  # NaN tampoco pasa
        raise UnsupportedInput(SCALE_PROBLEM)


def load_pair(
    read: Reader,
    true_color: InputFile,
    swir: InputFile,
    scale_m: float | None = None,
    stopwatch: Stopwatch | None = None,
    swir_composite: str = DEFAULT_SWIR_COMPOSITE,
) -> Scene:
    """El camino de todas las cargas de un par de composiciones: lee el par con `read` y lo lleva a la escena.
    La escala (m/px) es opcional (`check_scale`); la composición la declara quien sube."""
    check_scale(scale_m)
    sw = stopwatch or Stopwatch()
    with sw.stage("read"):
        tc, sr = read(true_color, swir)
    with sw.stage("scene"):
        scene = _with_bands(prepare_pair(tc, sr), scale_m, swir_composite)
        return replace(
            scene,
            true_color=_for_viewer(scene.true_color, tc.channels),
            swir=_for_viewer(scene.swir, sr.channels),
        )


def load_png_pair(
    true_color: InputFile,
    swir: InputFile,
    scale_m: float | None = None,
    stopwatch: Stopwatch | None = None,
    swir_composite: str = DEFAULT_SWIR_COMPOSITE,
) -> Scene:
    """Convierte el par PNG o JPG en una escena. La escala (m/px) es opcional; la composición la declara quien
    sube."""
    return load_pair(read_png_pair, true_color, swir, scale_m, stopwatch, swir_composite)
