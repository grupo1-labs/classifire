"""Escena común (`Scene`): el formato al que se convierte cualquier entrada.

Los detectores solo ven escenas.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import numpy.typing as npt

from wildfire.core.models import AcquisitionDate, GeoreferenceSource

FloatArray = npt.NDArray[np.float32]
BoolArray = npt.NDArray[np.bool_]

Radiometry = Literal["approximate", "measured"]
ImageFormat = Literal["png", "jpeg", "tiff", "jp2"]  # el formato en que llegó la imagen
# "linear" (×2,5), "hcv" (la SWIR por defecto de Copernicus Browser), "hoc" (Highlight Optimized) o
# "cb_optimized" (la True Color L2A optimizada por defecto). R01 los llama lineal, hcv, hoc y cb_optimizado.
RenderName = Literal["linear", "hcv", "hoc", "cb_optimized"]
RenderStatus = Literal["detected", "assumed"]

# Escala supuesta: sin escala, los pasos que miden distancias suponen 20 m/px, la resolución de B12 y B8A,
# que cae entre lo que miden los pares oficiales: 12,35 m/px Ávila-Madrid, 12,8 Niebla y 24,3 La Mierla.
# Los 60 m/px de antes, los de la exportación por defecto (R05 §6), fallaban ×2,5–5 con
# ellos. Nunca convierte las medidas.
ASSUMED_SCALE_M = 20.0

# Composición de la SWIR: la declara quien sube las imágenes, sin detección automática. Solo se admite
# la de por defecto de Copernicus Browser; otras (A5) quedan fuera.
SWIR_COMPOSITES = ("B12-B8A-B04",)
DEFAULT_SWIR_COMPOSITE = SWIR_COMPOSITES[0]


@dataclass(frozen=True)
class Georeference:
    """CRS, transformada afín (orden de rasterio: a, b, c, d, e, f) y de dónde salen (ADR 0009).

    Con `registration`, también el residuo en metros (no es el error absoluto), los inliers y la escena
    de referencia; con las otras fuentes, los tres quedan en None.
    """

    crs: str
    transform: tuple[float, float, float, float, float, float]
    source: GeoreferenceSource
    residual_m: float | None = None
    inliers: int | None = None
    reference_scene: str | None = None


@dataclass(frozen=True)
class Render:
    """El render que generó una imagen y si se ha detectado en ella o se supone (R01 dio "desconocido")."""

    name: RenderName
    status: RenderStatus


@dataclass(frozen=True)
class OriginalImage:
    """Una de las dos imágenes tal como llegó, para enseñarla en el visor.

    - `data`: lo que enseña el visor. Un PNG o un JPG, tal cual; un TIFF, que el navegador no sabe abrir,
      pasado a JPEG desde su render en 8 bits.
    - `render`: el suyo, si la carga lo sabe. Los detectores lo leen con `Scene.true_color_render` y
      `Scene.swir_render`, que también cubren las cargas que solo dan uno común.
    """

    name: str
    format: ImageFormat
    data: bytes = field(repr=False)
    width: int
    height: int
    render: Render | None = None


@dataclass(frozen=True)
class Scene:
    """Bandas alineadas en una sola cuadrícula (la de la SWIR), con sus máscaras.

    - `bands`: reflectancia `float32` por nombre de banda de Sentinel-2, sin tope superior.
    - `valid`: píxeles con dato (el negro de relleno no es válido).
    - `clipped`: por banda, el render llevó el valor a 255, o a su tope en float32 (solo se sabe que era ≥ el
      tope). En la True Color L2A optimizada (`cb_optimized`), B04, B03 y B02 llevan la misma máscara: algún
      canal en 0 o en 255, porque el realce de color mezcla los canales y el píxel entero es poco fiable.
    - `saturated`: por banda, el sensor llegó a su máximo.
    - `radiometry`, `georeference` y `scale_m` son tres datos independientes.
    - `acquisition_date`: la fecha de la imagen, declarada o leída de los metadatos de adquisición; o None.
    - `render`: el render común que se supone para las imágenes que no traen el suyo. Solo lo dan las
      escenas de prueba (`tests/helpers.make_scene`): las cargas lo dejan en None, porque cada imagen trae
      el suyo (`OriginalImage.render`) o no hay render (bandas originales).
    - `swir_composite`: la composición declarada de la SWIR (p. ej., "B12-B8A-B04").
    - `overlay`: lo dibujado encima que tapa la imagen (rótulos, escala y créditos de la descarga básica),
      o None. Ninguno de sus píxeles es válido, así que ningún detector detecta nada ahí; el área quemada
      puede rellenarlo desde sus vecinos (R05). La barra superior no entra: debajo no hay imagen.
    - `permanent_water`: el agua permanente de JRC Global Surface Water en la cuadrícula de la escena (agua
      el 90 % de los meses o más), que pone el extra de situar en el mapa antes de volver a analizar
     ; o None, sin la imagen situada o sin sus datos. Son datos externos: sin ellos, todo
      sale igual (ADR 0004).
    - `warnings`: avisos de la carga, en castellano y con la frase entera (p. ej., lo que excluye de la
      descarga básica). El análisis los pone delante de los demás.
    """

    bands: Mapping[str, FloatArray]
    valid: BoolArray
    clipped: Mapping[str, BoolArray]
    saturated: Mapping[str, BoolArray]
    radiometry: Radiometry
    render: RenderName | None
    georeference: Georeference | None
    scale_m: float | None
    true_color: OriginalImage
    swir: OriginalImage
    input_variant: str | None = None
    swir_composite: str = DEFAULT_SWIR_COMPOSITE
    overlay: BoolArray | None = None
    warnings: tuple[str, ...] = ()
    acquisition_date: AcquisitionDate | None = None
    permanent_water: BoolArray | None = None

    def __post_init__(self) -> None:
        shape = self.valid.shape
        if len(shape) != 2 or self.valid.dtype != np.bool_:
            raise ValueError("valid debe ser una máscara booleana 2D")
        for name, band in self.bands.items():
            if band.shape != shape or band.dtype != np.float32:
                raise ValueError(f"la banda {name} debe ser float32 de {shape}")
        optional = {"lo dibujado encima": self.overlay, "el agua permanente": self.permanent_water}
        others: Mapping[str, BoolArray] = {name: mask for name, mask in optional.items() if mask is not None}
        for masks in (self.clipped, self.saturated, others):
            for name, mask in masks.items():
                if mask.shape != shape or mask.dtype != np.bool_:
                    raise ValueError(f"la máscara de {name} debe ser booleana de {shape}")
        if self.overlay is not None and bool(np.any(self.overlay & self.valid)):
            raise ValueError("lo dibujado encima no puede ser válido: tapa la imagen")
        if self.scale_m is not None and not (np.isfinite(self.scale_m) and self.scale_m > 0):
            raise ValueError("la escala debe ser un número positivo de metros por píxel")

    @property
    def has_image(self) -> BoolArray:
        """Los píxeles con imagen debajo: los válidos y los que tapa lo dibujado encima. Fuera quedan el
        relleno sin dato y la barra de la descarga básica."""
        return self.valid if self.overlay is None else self.valid | self.overlay

    @property
    def height(self) -> int:
        return int(self.valid.shape[0])

    @property
    def width(self) -> int:
        return int(self.valid.shape[1])

    @property
    def jpeg(self) -> bool:
        """Alguna de las dos imágenes llegó en JPEG: la extensión del fuego activo es poco fiable."""
        return "jpeg" in (self.true_color.format, self.swir.format)

    @property
    def true_color_render(self) -> Render | None:
        """El render de la True Color, detectado o supuesto; None si no hay render (bandas originales)."""
        return self._render_of(self.true_color)

    @property
    def swir_render(self) -> Render | None:
        """El render de la SWIR, detectado o supuesto; None si no hay render (bandas originales)."""
        return self._render_of(self.swir)

    @property
    def true_color_render_assumed(self) -> bool:
        """El visible sale de invertir una True Color cuyo render no se ha detectado: supuesto o desconocido.

        Lo que lee esa inversa puede fallar: el destello del fuego y el humo. Con bandas originales, False.
        """
        return self._render_assumed(self.true_color_render)

    @property
    def swir_render_assumed(self) -> bool:
        """B12 y B8A salen de invertir una SWIR cuyo render no se ha detectado: supuesto o desconocido.

        Lo que lee esa inversa puede fallar: los umbrales del fuego y del área quemada. Con bandas
        originales, False.
        """
        return self._render_assumed(self.swir_render)

    def _render_assumed(self, render: Render | None) -> bool:
        return self.radiometry == "approximate" and (render is None or render.status == "assumed")

    def _render_of(self, image: OriginalImage) -> Render | None:
        if image.render is not None:
            return image.render
        return None if self.render is None else Render(self.render, "assumed")

    @property
    def assumed_scale_m(self) -> float | None:
        """La escala supuesta (`ASSUMED_SCALE_M`) si nadie ha dado la escala; si la hay, None."""
        return ASSUMED_SCALE_M if self.scale_m is None else None

    @property
    def filter_scale_m(self) -> float:
        """La única escala con la que los filtros pasan metros a píxeles: la real o, si no hay, la supuesta.

        Solo para los filtros (cercanía, cierre, holgura del destello…): las medidas usan `scale_m`.
        """
        return self.scale_m if self.scale_m is not None else ASSUMED_SCALE_M
