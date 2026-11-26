"""La imagen sin humo (extra `smoke_free`): la True Color con el suelo de debajo del humo reconstruido
desde el SWIR, como una imagen más del mapa. Es para mirar: no es una foto y nunca se analiza.

La técnica es la de `pitch/scripts/sin_humo.py`, con nuestras máscaras de humo y de fuego activo (las capas
del análisis) en vez de las suyas, que salen de los colores:

- El SWIR (B12 y B8A, el rojo y el verde de su imagen) atraviesa el humo, así que una regresión SWIR → True
  Color ajustada donde el suelo se ve predice el suelo de debajo. Se ve: con dato, fuera del fuego y a más de
  300 m del humo.
- En el humo detectado va siempre la predicción. Alrededor, hasta 4 km, solo donde la imagen se aparta de ella
  como lo haría el humo: la neblina, más clara que lo predicho y mucho más en azul que en rojo (así dispersan
  los aerosoles), y las sombras del humo, más oscuras (el SWIR tampoco las ve). La neblina fina queda fuera de
  la máscara de humo, que exige un residuo azul claro. En el último kilómetro se apaga, para que no se vea el
  borde; más lejos, la True Color tal cual.
- En el fuego activo el SWIR satura y la regresión lo saca salmón, así que no se predice: bajo el humo va el
  color del área quemada que se ve; fuera del humo, el fuego tal cual.
- Sin humo detectado, la imagen es la True Color.

Se calcula en la cuadrícula del análisis, con las dos imágenes del visor, y se mezcla con la True Color a su
tamaño (la de unas bandas a 10 m es el doble): sale con sus colores, sea cual sea su render, y con su detalle
fuera del humo.
"""

import io
import math
from typing import cast

import numpy as np
import numpy.typing as npt
from PIL import Image, ImageFilter
from scipy import ndimage as ndi  # pyright: ignore[reportMissingTypeStubs]

from wildfire.core.measures.ground import ground_of
from wildfire.core.models import Analysis
from wildfire.core.scene import BoolArray, FloatArray, OriginalImage, Scene
from wildfire.extras.base import Applied, ExtraContext, NotApplicable, Requirements, layer_levels
from wildfire.extras.map_images import write_map_image

RGB = npt.NDArray[np.uint8]
Gray = npt.NDArray[np.uint8]
Coefficients = npt.NDArray[np.float64]

MAP_FILE = "map_smoke_free.webp"
# El ajuste, lejos del humo: a más de 300 m, la franja del pitch (1/250 del ancho de su escena de 20 m).
FIT_MARGIN_M = 300.0
# La neblina y las sombras del humo, hasta 4 km del humo detectado y apagándose en el último kilómetro.
# Elegido en la Sierra Oeste del 24 jul frente al 29 jul: la neblina de alrededor se aparta de él
# 16,0 DN de media y la reconstruida, 11,8, lo mismo que bajo el humo.
HAZE_ZONE_M = 4000.0
HAZE_FADE_M = 1000.0
# La distancia al humo se mide en celdas de unos 60 m, las de la máscara de humo (`core.detectors.smoke`).
WORK_CELL_M = 60.0
FIT_SAMPLE = 300_000  # los píxeles del ajuste, al azar con una semilla fija
MIN_FIT_PIXELS = 1000
PREDICT_CHUNK = 1 << 20  # se predice por trozos de 1 Mpx, para no crear los rasgos de toda la zona a la vez
# Los umbrales del pitch, en colores de 0 a 1: desde dónde cuenta y en cuánto llega al todo.
HAZE_MIN_BLUE, HAZE_RAMP, HAZE_MIN_BLUE_OVER_RED = 0.03, 0.08, 0.03
SHADOW_MIN_DARKER, SHADOW_RAMP = 0.04, 0.08
LUMINANCE = np.array([0.2126, 0.7152, 0.0722], np.float32)
TO_UNIT = np.float32(1 / 255)  # de 8 bits a 0–1
WEIGHT_BLUR_PX = 1.5
# El fuego bajo el humo: la mediana del área quemada que se ve; con menos de 100 px, el suelo carbonizado del
# pitch.
MIN_BURNED_PIXELS = 100
CHARRED = np.array([0.09, 0.07, 0.055], np.float32)
NO_MAP_IMAGES = "necesita las imágenes del mapa, que no se han preparado"
NO_SMOKE_LAYER = "necesita la capa de humo, que no aplica"
NO_CLEAN_GROUND = "el humo tapa casi toda la imagen: no queda suelo a la vista con el que reconstruirla"


class SmokeFreeExtra:
    name = "smoke_free"
    requirements = Requirements(georeference=True)
    budget_s: float | None = 10.0

    def check(self, scene: Scene) -> NotApplicable | None:
        return None

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied | NotApplicable:
        ground, geo = ground_of(scene), scene.georeference
        if ground is None or geo is None:  # lo comprueba `check_extra`; aquí, para el tipo
            return NotApplicable("necesita georreferencia")
        if analysis.map_images is None:
            return NotApplicable(NO_MAP_IMAGES)
        if not any(layer.kind == "smoke" and layer.status == "ok" for layer in analysis.layers):
            return NotApplicable(NO_SMOKE_LAYER)
        shape = (scene.height, scene.width)
        smoke, fire, burned = (
            layer_levels(analysis, kind, shape) > 0 for kind in ("smoke", "active_fire", "burned_area")
        )
        image = remove_smoke(
            _rgb(scene.true_color),
            _resized(_rgb(scene.swir), shape),
            smoke=smoke,
            fire=fire,
            burned=burned,
            valid=scene.valid,
            scale_m=ground.scale_m,
        )
        if image is None:
            return NotApplicable(NO_CLEAN_GROUND)
        # Como la True Color del mapa: la imagen del visor estirada sobre la cuadrícula.
        smoke_free = write_map_image(image, None, geo, (scene.width, scene.height), context.folder / MAP_FILE)
        map_images = analysis.map_images.model_copy(update={"smoke_free": smoke_free})
        return Applied(analysis.model_copy(update={"map_images": map_images}))


def remove_smoke(
    true_color: RGB,
    swir: RGB,
    *,
    smoke: BoolArray,
    fire: BoolArray,
    burned: BoolArray,
    valid: BoolArray,
    scale_m: float,
) -> RGB | None:
    """La True Color (alto, ancho, 3) sin humo, de su tamaño. La SWIR (B12, B8A y B04) y las máscaras del
    humo, el fuego activo, el área quemada y lo que tiene dato van en la cuadrícula del análisis, con sus
    metros por píxel. None si no queda suelo a la vista con el que ajustar la regresión. Fuera de la zona del
    humo, la True Color tal cual."""
    if not smoke.any():
        return true_color.copy()
    found = _target_and_weight(
        _resized(true_color, smoke.shape),
        swir,
        smoke=smoke,
        fire=fire,
        burned=burned,
        valid=valid,
        scale_m=scale_m,
    )
    if found is None:
        return None
    target, weight = found
    size = true_color.shape[:2]
    return _blend(true_color, _resized(target, size), _resized(weight, size))


def _target_and_weight(
    tc: RGB,
    swir: RGB,
    *,
    smoke: BoolArray,
    fire: BoolArray,
    burned: BoolArray,
    valid: BoolArray,
    scale_m: float,
) -> tuple[RGB, Gray] | None:
    """En la cuadrícula, lo que va en cada píxel si se sustituye entero (`target`) y cuánto se sustituye (de
    0 a 255), o None sin suelo a la vista para el ajuste."""
    distance = _distance_m(smoke, scale_m)
    ground_seen = (distance > FIT_MARGIN_M) & ~fire & valid
    coefficients = _fit(tc, swir, ground_seen)
    if coefficients is None:
        return None
    near = (distance < HAZE_ZONE_M) & valid  # lo único que puede cambiar
    seen = tc[near].astype(np.float32) * TO_UNIT
    ground = _predict(swir[near].astype(np.float32) * TO_UNIT, coefficients)
    excess = seen - ground  # lo que la imagen se aparta del suelo que predice la SWIR
    haze = np.clip((excess[:, 2] - HAZE_MIN_BLUE) / HAZE_RAMP, 0, 1)
    haze *= np.clip((excess[:, 2] - excess[:, 0]) / HAZE_MIN_BLUE_OVER_RED, 0, 1)
    shadow = np.clip((-(excess @ LUMINANCE) - SHADOW_MIN_DARKER) / SHADOW_RAMP, 0, 1)
    fade = np.clip((HAZE_ZONE_M - distance[near]) / HAZE_FADE_M, 0, 1)
    weight = np.zeros(smoke.shape, np.float32)
    weight[near] = np.maximum(haze, shadow) * fade
    weight[smoke] = 1
    on_fire, under_smoke = fire[near], smoke[near]
    ground[on_fire & under_smoke] = _burned_color(tc, burned & ground_seen)
    ground[on_fire & ~under_smoke] = seen[on_fire & ~under_smoke]
    target = tc.copy()
    target[near] = np.round(ground * 255).astype(np.uint8)
    return target, _blur(weight, WEIGHT_BLUR_PX)


def _rgb(original: OriginalImage) -> RGB:
    """Una imagen del visor en RGB, a su tamaño."""
    with Image.open(io.BytesIO(original.data)) as decoded:
        return np.asarray(decoded.convert("RGB"))


def _resized(image: npt.NDArray[np.uint8], size: tuple[int, ...]) -> npt.NDArray[np.uint8]:
    """Una imagen de 8 bits, en color o en gris, al tamaño (alto, ancho), con interpolación bilineal; la misma
    si ya lo tiene."""
    height, width = size[:2]
    if image.shape[:2] == (height, width):
        return image
    return np.asarray(Image.fromarray(image).resize((width, height), Image.Resampling.BILINEAR))


def _distance_m(smoke: BoolArray, scale_m: float) -> FloatArray:
    """La distancia de cada píxel al humo, en metros, medida en celdas de unos 60 m: una celda es humo si lo
    es alguno de sus píxeles. Hay humo (`remove_smoke`)."""
    step = max(1, round(WORK_CELL_M / scale_m))
    h, w = smoke.shape
    rows, cols = math.ceil(h / step), math.ceil(w / step)
    padded = np.zeros((rows * step, cols * step), np.bool_)
    padded[:h, :w] = smoke
    cells = padded.reshape(rows, step, cols, step).any(axis=(1, 3))
    distance = cast(FloatArray, ndi.distance_transform_edt(~cells, sampling=step * scale_m))  # pyright: ignore[reportUnknownMemberType]
    return distance.astype(np.float32)[np.arange(h) // step][:, np.arange(w) // step]


def _features(swir: FloatArray) -> FloatArray:
    """Los rasgos cúbicos de B12 y B8A, el rojo y el verde de la SWIR (de 0 a 1), como en el pitch. B04, el
    azul, queda fuera: el humo lo dispersa."""
    r, g = swir[:, 0], swir[:, 1]
    return np.stack([np.ones_like(r), r, g, r * r, g * g, r * g, r**3, g**3, r * r * g, r * g * g], axis=1)


def _fit(true_color: RGB, swir: RGB, ground_seen: BoolArray) -> Coefficients | None:
    """Los coeficientes de la regresión SWIR → True Color, por mínimos cuadrados en hasta `FIT_SAMPLE` píxeles
    donde el suelo se ve, al azar; None con menos de `MIN_FIT_PIXELS`."""
    found = np.flatnonzero(ground_seen)
    if found.size < MIN_FIT_PIXELS:
        return None
    sample = np.random.default_rng(0).choice(found, min(FIT_SAMPLE, found.size), replace=False)
    x = _features(swir.reshape(-1, 3)[sample].astype(np.float32) * TO_UNIT)
    y = true_color.reshape(-1, 3)[sample].astype(np.float32) * TO_UNIT
    coefficients, *_ = np.linalg.lstsq(x, y, rcond=None)
    return np.asarray(coefficients, np.float64)


def _predict(swir: FloatArray, coefficients: Coefficients) -> FloatArray:
    """La True Color que predice la SWIR (n, 3), de 0 a 1."""
    predicted = np.empty((len(swir), 3), np.float32)
    for start in range(0, len(swir), PREDICT_CHUNK):
        chunk = slice(start, start + PREDICT_CHUNK)
        predicted[chunk] = _features(swir[chunk]) @ coefficients
    return np.clip(predicted, 0, 1, out=predicted)


def _burned_color(true_color: RGB, burned_seen: BoolArray) -> FloatArray:
    """El color del área quemada que se ve (de 0 a 1): su mediana, o el suelo carbonizado del pitch si hay muy
    poca."""
    if np.count_nonzero(burned_seen) < MIN_BURNED_PIXELS:
        return CHARRED
    return np.median(true_color[burned_seen], axis=0).astype(np.float32) * TO_UNIT


def _blur(weight: FloatArray, radius: float) -> Gray:
    """Un suavizado gaussiano de un peso de 0 a 1, en 8 bits (de 0 a 255) como en el pitch."""
    image = Image.fromarray((weight * 255 + 0.5).astype(np.uint8))
    return np.asarray(image.filter(ImageFilter.GaussianBlur(radius)))


def _blend(true_color: RGB, target: RGB, weight: Gray) -> RGB:
    """La True Color hacia `target` según `weight` (de 0 a 255), en enteros: con 0, la True Color exacta.
    Canal a canal, para no reservar la imagen entera en 16 bits."""
    keep, take = 255 - weight.astype(np.uint16), weight.astype(np.uint16)
    blended = np.empty_like(true_color)
    for channel in range(3):
        blended[..., channel] = (true_color[..., channel] * keep + target[..., channel] * take + 127) // 255
    return blended
