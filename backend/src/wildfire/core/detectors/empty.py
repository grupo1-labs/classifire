"""Detector vacío: no marca nada. Sirvió para montar la cadena de punta a punta antes de tener detectores."""

from dataclasses import dataclass, field

import numpy as np

from wildfire.core.detectors.base import Detection, Requirements
from wildfire.core.models import LayerKind
from wildfire.core.scene import Scene


@dataclass(frozen=True)
class EmptyDetector:
    name: str = "empty"
    kind: LayerKind = "burned_area"
    requirements: Requirements = field(default_factory=Requirements)

    def detect(self, scene: Scene) -> Detection:
        shape = scene.valid.shape
        return Detection(
            mask=np.zeros(shape, np.bool_),
            level=np.zeros(shape, np.uint8),
            method="Detector vacío: no marca ningún píxel.",
        )
