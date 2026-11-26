"""Contrato de un detector: recibe una escena (y su contexto) y devuelve una detección o "no aplica"."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol, cast

import numpy as np
import numpy.typing as npt

from wildfire.core.models import IntensityClass, LayerKind, Level, Reason, SmokeDirection
from wildfire.core.scene import BoolArray, FloatArray, Scene

LevelArray = npt.NDArray[np.uint8]
# Código de `INTENSITY_CODES` por píxel: otra dimensión que el nivel, con su propio nombre.
IntensityArray = npt.NDArray[np.uint8]

# Código de cada nivel en `Detection.level` (0 = sin detección).
LEVEL_CODES: Mapping[Level, int] = {"low": 1, "nominal": 2, "high": 3}
# Código de cada clase en `RelativeIntensity.classes` (0 = sin detección). No son niveles.
INTENSITY_CODES: Mapping[IntensityClass, int] = {"low": 1, "medium": 2, "high": 3}

# Cercanía al incendio principal, activada salvo que se pida lo contrario. Si Indra quiere todo
# lo quemado, se cambia aquí y lo siguen el análisis, la API, la CLI y la huella.
DEFAULT_MAIN_FIRE_ONLY = True


@dataclass(frozen=True)
class Requirements:
    """Lo que un detector necesita de la escena."""

    bands: tuple[str, ...] = ()
    needs_scale: bool = False
    needs_measured_reflectance: bool = False


@dataclass(frozen=True)
class RelativeIntensity:
    """La intensidad relativa de una detección de fuego activo (R03 §6).

    - `classes`: código de `INTENSITY_CODES` por píxel, en todos los detectados y solo en ellos. None si no
      hay clases: entonces `reason` dice por qué, y los trozos se ordenan solo por tamaño.
    - `method`: cómo salen las clases y el orden, en castellano.
    """

    method: str
    classes: IntensityArray | None
    reason: str | None = None

    def __post_init__(self) -> None:
        if (self.classes is None) == (self.reason is None):
            raise ValueError("sin clases hace falta el motivo, y con clases sobra")


@dataclass(frozen=True)
class FarFire:
    """El fuego activo lejos del incendio principal, que excluye el área quemada al anclarlo (glosario,
    «Incendio principal»): sus píxeles, por su índice plano, y el aviso que los cuenta. El análisis los quita
    de la capa del fuego activo y pone el aviso en ella. Van por índice, y no en una máscara, porque son pocos
    en una imagen de hasta 61 Mpx: quitarlos así no recorre la imagen."""

    pixels: npt.NDArray[np.intp]
    warning: str


@dataclass(frozen=True)
class Detection:
    """Dónde está algo. Los detectores no miden ni vectorizan: lo hace el paso común.

    - `mask`: píxeles detectados.
    - `level`: código de `LEVEL_CODES` por píxel; 0 fuera de la máscara.
    - `reason_masks`: los píxeles de cada motivo (lista cerrada del contrato). Solo marcan píxeles detectados
      que no son de nivel alto. Las medidas parten cada nivel en una zona por conjunto de motivos, que los
      lista en el orden de este diccionario.
    - `score`: 0–1 por píxel, opcional. Ordena, pero no es una probabilidad.
    - `warnings`: avisos de la capa, en castellano (p. ej., "Sin pluma clara").
    - `warn_fragmented`: si las medidas avisan de la delimitación fragmentada (el área cambia más de un 30 %
      al mover el borde 1 px). El fuego activo no: es fino por naturaleza, así que avisaría siempre, y sus
      niveles ya dicen cuánto nos fiamos.
    - `smoke_direction`: la del detector de humo, si hay pluma; el análisis la copia a `smoke_direction`.
    - `intensity`: la del detector de fuego activo; las medidas la llevan a `Layer.intensity`.
    - `far_fire`: la del detector de área quemada, si deja fuera fuego activo lejos del incendio principal.
    """

    mask: BoolArray
    level: LevelArray
    method: str
    reason_masks: Mapping[Reason, BoolArray] = field(default_factory=dict[Reason, BoolArray])
    score: FloatArray | None = None
    warnings: Sequence[str] = ()
    warn_fragmented: bool = True
    smoke_direction: SmokeDirection | None = None
    intensity: RelativeIntensity | None = None
    far_fire: FarFire | None = None

    def __post_init__(self) -> None:
        if self.level.shape != self.mask.shape:
            raise ValueError("level y mask deben tener la misma forma")
        if self.far_fire is not None and bool(np.any(self.far_fire.pixels >= self.mask.size)):
            raise ValueError("el fuego lejano debe caer dentro de la imagen")
        if bool(np.any((self.level > 0) != self.mask)):
            raise ValueError("cada píxel detectado necesita un nivel, y solo ellos")
        classes = None if self.intensity is None else self.intensity.classes
        if classes is not None and (
            classes.shape != self.mask.shape or bool(np.any((classes > 0) != self.mask))
        ):
            raise ValueError("cada píxel detectado necesita una clase de intensidad, y solo ellos")
        if not self.reason_masks:
            return
        forbidden = ~self.mask | (self.level == LEVEL_CODES["high"])
        for reason, where in self.reason_masks.items():
            if where.dtype != np.bool_ or where.shape != self.mask.shape:
                raise ValueError(f"el motivo {reason} necesita una máscara booleana de la forma de mask")
            if bool(np.any(where & forbidden)):
                raise ValueError(
                    f"el motivo {reason} solo puede marcar píxeles detectados que no sean de nivel alto"
                )

    def without(self, far_fire: FarFire) -> "Detection":
        """La detección sin el fuego lejano en nada de lo que va por píxel, y con su aviso tras los suyos."""
        clear = _Clear(far_fire.pixels)
        intensity = self.intensity
        if intensity is not None and intensity.classes is not None:
            intensity = replace(intensity, classes=clear(intensity.classes))
        return replace(
            self,
            mask=clear(self.mask),
            level=clear(self.level),
            reason_masks={reason: clear(where) for reason, where in self.reason_masks.items()},
            score=None if self.score is None else clear(self.score),
            warnings=(*self.warnings, far_fire.warning),
            intensity=intensity,
        )


@dataclass(frozen=True)
class _Clear:
    """Pone a 0 unos píxeles (por su índice plano) en una copia de cada matriz, sin recorrer la imagen: copiar
    cuesta menos. La matriz que no tiene nada en ellos se comparte, y la que llega dos veces (el motivo `jpeg`
    es la misma máscara que `growth_only`) se copia una."""

    pixels: npt.NDArray[np.intp]
    done: dict[int, npt.NDArray[np.generic]] = field(default_factory=dict[int, npt.NDArray[np.generic]])

    def __call__[T: np.generic](self, values: npt.NDArray[T]) -> npt.NDArray[T]:
        if id(values) not in self.done:
            cleared = values
            if values.flat[self.pixels].any():
                cleared = values.copy()
                cleared.flat[self.pixels] = 0
            self.done[id(values)] = cleared
        return cast(npt.NDArray[T], self.done[id(values)])


@dataclass(frozen=True)
class NotApplicable:
    """El detector no puede trabajar con esta escena; `reason` dice por qué, en castellano."""

    reason: str


@dataclass(frozen=True)
class DetectionContext:
    """Lo que un detector recibe además de la escena.

    - `main_fire_only`: opción del análisis. Si es True, lo quemado lejos del incendio principal se
      excluye y se cuenta en un aviso; si es False, no se excluye nada.
    - `detections`: lo que ya han detectado los detectores anteriores del registro, por capa. El fuego
      activo va antes que el área quemada, que lo usa de ancla. Falta la capa que no aplica.
    """

    main_fire_only: bool = DEFAULT_MAIN_FIRE_ONLY
    detections: Mapping[LayerKind, Detection] = field(default_factory=dict[LayerKind, Detection])


class HasRequirements(Protocol):
    """Lo mínimo para comprobar requisitos: también lo cumplen el detector vacío y el de referencia, fuera
    del registro."""

    @property
    def requirements(self) -> Requirements: ...


class Detector(HasRequirements, Protocol):
    @property
    def name(self) -> str: ...

    @property
    def kind(self) -> LayerKind: ...

    def detect(self, scene: Scene, context: DetectionContext) -> Detection | NotApplicable: ...


def check_requirements(detector: HasRequirements, scene: Scene) -> NotApplicable | None:
    """ "No aplica" con su motivo si a la escena le falta algo que el detector declara."""
    req = detector.requirements
    missing = [b for b in req.bands if b not in scene.bands]
    if missing:
        return NotApplicable(f"Falta la banda {', '.join(missing)} en la escena.")
    if req.needs_scale and scene.scale_m is None:
        return NotApplicable("Necesita la escala (metros por píxel) y la escena no la tiene.")
    if req.needs_measured_reflectance and scene.radiometry != "measured":
        return NotApplicable("Necesita la reflectancia real y la escena solo tiene una aproximada.")
    return None
