"""Contrato de un extra (ADR 0008): declara qué necesita, dice si aplica y, si aplica, se ejecuta. Y lo que
comparten los extras: las capas del análisis como máscaras, la zona bajada que cubre una caja y el comando que
baja los datos de una imagen."""

import json
import math
import re
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

import numpy as np

from wildfire.core.detectors.base import LEVEL_CODES, LevelArray
from wildfire.core.measures.ground import Box
from wildfire.core.models import Analysis, ExternalSource, LayerKind
from wildfire.core.scene import Scene

# Cómo se nombra cada fuente externa en los motivos.
SOURCE_NAMES: dict[ExternalSource, str] = {
    "reference_library": "la biblioteca de referencia",
    "ems": "Copernicus EMS",
    "basemap": "el fondo de mapa",
    "settlements": "los núcleos de población",
    "previous_scene": "la escena anterior",
}


@dataclass(frozen=True)
class Requirements:
    """Lo que un extra necesita: las fuentes externas permitidas y, de la escena, georreferencia o bandas.
    `without_georeference`: el motivo de «no aplica» si le falta la georreferencia."""

    external_sources: tuple[ExternalSource, ...] = ()
    georeference: bool = False
    bands: tuple[str, ...] = ()
    without_georeference: str = "necesita georreferencia"


@dataclass(frozen=True)
class NotApplicable:
    """El extra no aplica. `reason` va tras "no aplica: ", en minúscula; `command`, el que lo arregla."""

    reason: str
    command: str | None = None

    @property
    def text(self) -> str:
        """El motivo del contrato, con el comando si lo hay."""
        return self.reason if self.command is None else f"{self.reason}. Para arreglarlo: {self.command}"


@dataclass(frozen=True)
class ExtraContext:
    """Lo que un extra recibe además de la escena y el análisis.

    - `folder`: la carpeta del análisis, para los archivos que escriba (p. ej., las imágenes del mapa).
    - `main_fire_only`: la opción del análisis, para volver a analizar la escena igual (ADR 0009).
    """

    folder: Path
    main_fire_only: bool


@dataclass(frozen=True)
class Applied:
    """Lo que deja un extra que se ha ejecutado: el análisis nuevo y, si la cambia, la escena con la que
    siguen los demás (el registro le pone la georreferencia). Del análisis, el ejecutor conserva lo suyo y
    lo de la petición: `id`, `timings`, `extras` y `external_sources`."""

    analysis: Analysis
    scene: Scene | None = None


class ExtraPiece(Protocol):
    """Un extra (la pieza): lo que lo produce. Su estado en el análisis es `models.Extra`."""

    @property
    def name(self) -> str:
        """El nombre del contrato (`models.Extra.name`)."""
        ...

    @property
    def requirements(self) -> Requirements: ...

    @property
    def budget_s(self) -> float | None:
        """Segundos. Si los pasa, se avisa en su motivo, pero no se corta."""
        ...

    def check(self, scene: Scene) -> NotApplicable | None:
        """Lo que le falta además de los requisitos (p. ej., la biblioteca sin preparar). Tiene que ser
        barato: se llama antes de escribir el resultado básico."""
        ...

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied | NotApplicable: ...


def check_sources(extra: ExtraPiece, allowed: Collection[ExternalSource]) -> NotApplicable | None:
    """ "No aplica" si alguna fuente externa que necesita no está permitida."""
    missing = [SOURCE_NAMES[s] for s in extra.requirements.external_sources if s not in allowed]
    if missing:
        return NotApplicable(f"necesita permiso para usar {' y '.join(missing)} (datos externos)")
    return None


def check_extra(extra: ExtraPiece, scene: Scene, allowed: Collection[ExternalSource]) -> NotApplicable | None:
    """Si aplica (None) o por qué no: las fuentes permitidas, lo que necesita de la escena y lo suyo."""
    if (missing := check_sources(extra, allowed)) is not None:
        return missing
    req = extra.requirements
    if req.georeference and scene.georeference is None:
        return NotApplicable(req.without_georeference)
    bands = [b for b in req.bands if b not in scene.bands]
    if bands:
        return NotApplicable(f"falta la banda {', '.join(bands)} en la escena")
    return extra.check(scene)


def layer_levels(analysis: Analysis, kind: LayerKind, shape: tuple[int, int]) -> LevelArray:
    """El nivel (`LEVEL_CODES`) de cada píxel de la capa: el del contorno en píxeles que cubre su centro; 0
    fuera de ellos o si no aplica. Reproduce exacta la detección: el centro de un píxel nunca cae en el borde
    de un contorno de *marching squares* al nivel 0,5, y los contornos de una capa no se solapan."""
    from rasterio.features import rasterize  # pyright: ignore[reportUnknownVariableType]

    layer = next((layer for layer in analysis.layers if layer.kind == kind), None)
    if layer is None or layer.contours is None or not layer.contours.pixel.features:
        return np.zeros(shape, np.uint8)
    shapes = [
        (feature.geometry.model_dump(), LEVEL_CODES[feature.properties.level])
        for feature in layer.contours.pixel.features
    ]
    return cast(LevelArray, rasterize(shapes, out_shape=shape, dtype="uint8"))


def zones_covering(folder: Path, box: Box) -> list[Path]:
    """Las zonas bajadas en `folder` (los GeoJSON de `scripts/descargar_*.py`), por nombre, cuya caja (`bbox`)
    cubre `box`, en lon/lat. De cada archivo se lee solo su caja, que los scripts escriben arriba: una zona
    puede pesar decenas de MB. Una cuya caja no se puede leer no cubre nada; una copia cortada más abajo la
    descubre quien la lee entera, que pasa a la siguiente."""
    found: list[Path] = []
    for path in sorted(folder.glob("*.geojson")):
        try:
            west, south, east, north = _head_bbox(path)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if (
            west <= box.west + 1e-6
            and south <= box.south + 1e-6
            and east >= box.east - 1e-6
            and north >= box.north - 1e-6
        ):
            found.append(path)
    return found


def _head_bbox(path: Path) -> list[float]:
    """La caja de una zona: la de su cabecera o, si no está arriba, la del archivo entero."""
    with path.open(encoding="utf-8") as file:
        found = re.search(r'"bbox"\s*:\s*\[([^\]]*)\]', file.read(4096))
    if found:
        return [float(value) for value in found[1].split(",")]
    return [float(value) for value in json.loads(path.read_text(encoding="utf-8"))["bbox"]]


def download_zone(footprint: Box) -> tuple[str, str]:
    """Para el comando que baja los datos de una imagen: su caja, redondeada hacia fuera a la milésima de
    grado (unos 100 m), y un nombre de zona por su centro, p. ej. `zona-40.37N-4.40O`."""
    west, south = (math.floor(v * 1000) / 1000 for v in (footprint.west, footprint.south))
    east, north = (math.ceil(v * 1000) / 1000 for v in (footprint.east, footprint.north))
    lon, lat = (west + east) / 2, (south + north) / 2
    zone = f"zona-{abs(lat):.2f}{'N' if lat >= 0 else 'S'}-{abs(lon):.2f}{'E' if lon >= 0 else 'O'}"
    return f"{west:.3f} {south:.3f} {east:.3f} {north:.3f}", zone
