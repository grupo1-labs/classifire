"""Registro de extras (ADR 0008): lo que llega después del resultado básico, cada uno en su módulo.

Fuera del núcleo: un extra puede leer y escribir archivos en la carpeta del análisis. El ejecutor está
en `wildfire.pipeline`.
"""

from collections.abc import Sequence

from wildfire.extras.base import (
    SOURCE_NAMES,
    Applied,
    ExtraContext,
    ExtraPiece,
    NotApplicable,
    Requirements,
    check_extra,
    check_sources,
)
from wildfire.extras.map_images import MapImagesExtra
from wildfire.extras.nearby import NearbyExtra
from wildfire.extras.new_burned_area import NewBurnedAreaExtra
from wildfire.extras.registration import RegistrationExtra
from wildfire.extras.smoke_free import SmokeFreeExtra
from wildfire.extras.urban import UrbanExtra

# En este orden: situar en el mapa va el primero, porque cambia la escena de los demás (ADR 0008). Después,
# las imágenes del mapa, lo que hay cerca del frente activo y el área nueva, que añade una imagen a las del
# mapa. La imagen sin humo, otra imagen del mapa, es para mirar y no retrasa a los demás. La ciudad va la
# última: es contexto, y pesa (7,9 MB en el análisis de Ávila-Madrid), así que la web, que vuelve a bajar el
# análisis tras cada extra, solo la baja una vez.
REGISTRY: Sequence[ExtraPiece] = (
    RegistrationExtra(),
    MapImagesExtra(),
    NearbyExtra(),
    NewBurnedAreaExtra(),
    SmokeFreeExtra(),
    UrbanExtra(),
)

__all__ = [
    "REGISTRY",
    "SOURCE_NAMES",
    "Applied",
    "ExtraContext",
    "ExtraPiece",
    "MapImagesExtra",
    "NearbyExtra",
    "NewBurnedAreaExtra",
    "NotApplicable",
    "RegistrationExtra",
    "Requirements",
    "SmokeFreeExtra",
    "UrbanExtra",
    "check_extra",
    "check_sources",
]
