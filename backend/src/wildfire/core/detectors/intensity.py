"""Intensidad relativa del fuego activo (R03 §6 y §8): tres clases por el B12 invertido de la SWIR.

En la SWIR por defecto de Copernicus Browser (`hcv`), B12 es fino hasta ρ = 0,368 (DN 234), va en escalones
de 0,021 hasta 0,79 y el 255 es una cota (ρ ≥ 0,79). Las tres clases siguen esos tramos, y su FRP mediana por
píxel de 20 m va de ~0,015 a ~0,045 y a ~0,2 MW: la clase alta reúne casi toda la potencia. Por trozo, contar
sus 255 ordena los frentes (Spearman 0,70–0,83 frente a SLSTR en celdas de 3 km). Es un orden dentro de la
imagen, no una medida: ni temperatura ni potencia.

Con `hcv`, solo el 255 invierte a ρ ≥ 0,79 (el 254 da 0,78), así que la regla se escribe sobre la
reflectancia y vale igual para unas bandas en bruto, que no tienen 255.
"""

import numpy as np

from wildfire.core.detectors.base import INTENSITY_CODES, IntensityArray, RelativeIntensity
from wildfire.core.scene import BoolArray, FloatArray

# R03 §6: baja, ρ < 0,37 (DN ≤ 234 con hcv); media, hasta 0,79 (DN 235–254); alta, el 255 (ρ ≥ 0,79).
MEDIUM_B12 = 0.37
HIGH_B12 = 0.79

METHOD = (
    "Intensidad relativa por el B12 de la SWIR (R03): alta, ρ ≥ 0,79 (el 255 de la SWIR por defecto); media, "
    "ρ ≥ 0,37 (DN 235–254); baja, el resto del fuego. Los trozos más intensos, por su número de píxeles de "
    "clase alta (Spearman 0,70–0,83 frente a SLSTR en celdas de 3 km). Ordena el fuego de la imagen: ni "
    "temperatura ni potencia."
)
METHOD_BY_SIZE = (
    "Intensidad relativa sin clases: los trozos más intensos, solo por tamaño (R03). Ordena el fuego de la "
    "imagen: ni temperatura ni potencia."
)
JPEG_REASON = (
    "SWIR en JPEG: la compresión baja los 255, así que no hay clases de intensidad y los trozos van solo por "
    "tamaño, con poca confianza."
)
LINEAR_REASON = (
    "SWIR en render lineal: el 255 solo dice ρ ≥ 0,4, no la clase alta, así que no hay clases de intensidad "
    "y los trozos van solo por tamaño."
)


def relative_intensity(
    b12: FloatArray, fire: BoolArray, *, swir_jpeg: bool, clipped_is_high: bool
) -> RelativeIntensity:
    """Las clases de intensidad del fuego, o por qué no las hay: con la SWIR en JPEG (R03: el orden por los
    255 deja de valer) o cuando un 255 no llega a la clase alta (`clipped_is_high`, falso en render lineal).
    Lo decide el detector de fuego activo, que lee lo mismo para sembrar con el 255."""
    if swir_jpeg:
        return RelativeIntensity(method=METHOD_BY_SIZE, classes=None, reason=JPEG_REASON)
    if not clipped_is_high:
        return RelativeIntensity(method=METHOD_BY_SIZE, classes=None, reason=LINEAR_REASON)
    values = b12[fire]  # solo los píxeles del fuego, no la imagen entera
    codes = np.full(values.shape, INTENSITY_CODES["low"], np.uint8)
    codes[values >= MEDIUM_B12] = INTENSITY_CODES["medium"]
    codes[values >= HIGH_B12] = INTENSITY_CODES["high"]
    classes: IntensityArray = np.zeros(fire.shape, np.uint8)
    classes[fire] = codes
    return RelativeIntensity(method=METHOD, classes=classes)
