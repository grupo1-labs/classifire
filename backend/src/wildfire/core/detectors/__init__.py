"""Registro de detectores que recorre el análisis, en orden: cada uno recibe lo que ya detectaron."""

from collections.abc import Sequence

from wildfire.core.detectors.active_fire import ActiveFire
from wildfire.core.detectors.base import (
    DEFAULT_MAIN_FIRE_ONLY,
    INTENSITY_CODES,
    LEVEL_CODES,
    Detection,
    DetectionContext,
    Detector,
    NotApplicable,
    RelativeIntensity,
    Requirements,
    check_requirements,
)
from wildfire.core.detectors.burned_area import BurnedArea
from wildfire.core.detectors.empty import EmptyDetector
from wildfire.core.detectors.nbr import NbrBurnedArea
from wildfire.core.detectors.smoke import Smoke
from wildfire.core.detectors.water import ContextDetection, Water

# Uno por capa, cada uno en su módulo. El fuego activo va antes que el área quemada, que lo usa de ancla.
# El detector vacío y el de referencia (NBR por umbral) siguen disponibles para las pruebas y la línea base,
# fuera del registro: no reciben contexto, así que se llaman directamente (`detect(scene)`).
REGISTRY: Sequence[Detector] = (ActiveFire(), BurnedArea(), Smoke())
# Las capas de contexto, aparte: no son del incendio, así que no leen lo que detectan los
# del registro ni cambian nada suyo.
CONTEXT_REGISTRY: Sequence[Water] = (Water(),)

__all__ = [
    "CONTEXT_REGISTRY",
    "DEFAULT_MAIN_FIRE_ONLY",
    "INTENSITY_CODES",
    "LEVEL_CODES",
    "REGISTRY",
    "ActiveFire",
    "BurnedArea",
    "ContextDetection",
    "Detection",
    "DetectionContext",
    "Detector",
    "EmptyDetector",
    "NbrBurnedArea",
    "NotApplicable",
    "RelativeIntensity",
    "Requirements",
    "Smoke",
    "Water",
    "check_requirements",
]
