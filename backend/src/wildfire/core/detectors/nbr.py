"""Detector de referencia de área quemada: NBR por umbral (R09 §5–6) con dos niveles (R11 §5.1).

Es la línea base que todo detector posterior debe superar, no el detector final.
"""

from dataclasses import dataclass, field

import numpy as np

from wildfire.core.detectors.base import LEVEL_CODES, Detection, Requirements
from wildfire.core.models import LayerKind
from wildfire.core.scene import Scene

THRESHOLD = -0.1  # R09: el mejor de un barrido de −0,2 a 0,1 sobre la verdad del 24 jul
PROBABLE = -0.25  # R11 §5.1: por debajo, "probable" (`high`); entre los dos, "posible" (`nominal`)

METHOD = "Línea base: NBR = (B8A − B12) / (B8A + B12) < −0,1 sobre los píxeles válidos (R09)."
OPTIMISTIC_WARNING = (
    "Línea base con umbral optimista: −0,1 se eligió sobre la misma verdad de EMS con la que "
    "se compara (R09) y no se ha validado en otra escena."
)


@dataclass(frozen=True)
class NbrBurnedArea:
    name: str = "nbr-reference"
    kind: LayerKind = "burned_area"
    requirements: Requirements = field(default_factory=lambda: Requirements(bands=("B8A", "B12")))

    def detect(self, scene: Scene) -> Detection:
        b8a, b12 = scene.bands["B8A"], scene.bands["B12"]
        total = b8a + b12
        nbr = np.divide(b8a - b12, total, out=np.zeros_like(total), where=total > 0)
        mask = scene.valid & (total > 0) & (nbr < THRESHOLD)
        level = np.zeros(mask.shape, np.uint8)
        level[mask] = LEVEL_CODES["nominal"]
        level[mask & (nbr < PROBABLE)] = LEVEL_CODES["high"]
        return Detection(mask=mask, level=level, method=METHOD, warnings=(OPTIMISTIC_WARNING,))
