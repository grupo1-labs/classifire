"""La ciudad (extra `urban`): la capa de contexto de las zonas residenciales, industriales y
comerciales de OpenStreetMap, con la imagen situada en el mapa.

- Sin la imagen situada no aplica: desde la imagen sola, una ciudad no se distingue bien del suelo desnudo.
- Los contornos salen de `data/external/ciudades/<zona>.geojson`, los que baja
  `scripts/descargar_ciudades.py`: después, sin conexión. Sirve la primera zona, por nombre, cuya caja cubre
  la imagen entera: con una que cubriera solo una parte, la capa diría «sin ciudad» donde faltan los datos.
  Una copia cortada se salta.
- Cada polígono va a la cuadrícula de la imagen con su georreferencia, y es de la ciudad el píxel con imagen
  debajo cuyo centro cae en alguno. Los que se solapan se juntan; un hueco (un parque dentro de lo
  residencial) queda fuera, salvo que lo cubra otro polígono.
- La máscara pasa al contrato como el agua (`core.analysis.context_layer`): su contorno en píxeles y en
  lon/lat y su área con la horquilla de mover el borde 1 px. No cuenta en las medidas del incendio.

rasterio se importa al usarlo, como en el resto del camino con georreferencia.
"""

import json
from pathlib import Path
from typing import Any, cast

import numpy as np

from wildfire.core.analysis import context_layer
from wildfire.core.detectors import ContextDetection
from wildfire.core.measures.ground import Box, Ground, footprint, ground_of
from wildfire.core.models import Analysis
from wildfire.core.scene import BoolArray, Scene
from wildfire.extras.base import (
    Applied,
    ExtraContext,
    NotApplicable,
    Requirements,
    download_zone,
    zones_covering,
)

CITIES_DIR = Path(__file__).resolve().parents[4] / "data" / "external" / "ciudades"
NO_GEOREFERENCE = "necesita la imagen situada en el mapa"
NO_ZONE = "faltan los contornos de la ciudad de la zona"
METHOD = (
    "La ciudad de OpenStreetMap: sus zonas residenciales, industriales y comerciales (landuse residential, "
    "industrial, commercial y retail), llevadas a la cuadrícula de la imagen situada en el mapa. Es "
    "contexto: no cuenta en las medidas del incendio."
)
PolygonCoordinates = list[list[list[float]]]  # un polígono en GeoJSON: su exterior y sus huecos


class UrbanExtra:
    """El extra. `folder`: dónde están las zonas bajadas (por defecto, `data/external/ciudades/`); las pruebas
    usan otra."""

    name = "urban"
    # Con permiso para los núcleos de población: la ciudad es dónde vive la gente, como ellos. Sin la imagen
    # situada, «no aplica» lo dice con sus palabras.
    requirements = Requirements(
        external_sources=("settlements",), georeference=True, without_georeference=NO_GEOREFERENCE
    )
    budget_s: float | None = 3.0  # 0,8–0,9 s con Ávila-Madrid sola; hasta 2,1 s con la máquina cargada

    def __init__(self, folder: Path | None = None) -> None:
        self.folder = CITIES_DIR if folder is None else folder

    def check(self, scene: Scene) -> NotApplicable | None:
        """Una zona bajada que cubre la imagen: de cada zona solo lee su caja."""
        found = self._zones(scene)
        return found if isinstance(found, NotApplicable) else None

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied | NotApplicable:
        found = self._zones(scene)
        if isinstance(found, NotApplicable):
            return found
        ground, paths = found
        zone = _first_readable(paths)
        if zone is None:  # las que cubren la imagen están cortadas: el comando baja otra
            return NotApplicable(NO_ZONE, _download_command(footprint(scene, ground)))
        mask = _on_grid(zone["features"], ground, scene.has_image)
        method = f"{METHOD} Datos: {_attribution(zone.get('source', {}))}."
        layer = context_layer("urban", ContextDetection(mask=mask, method=method), scene)
        layers = [*(kept for kept in analysis.context_layers if kept.kind != "urban"), layer]
        return Applied(analysis.model_copy(update={"context_layers": layers}))

    def _zones(self, scene: Scene) -> tuple[Ground, list[Path]] | NotApplicable:
        """El terreno de la imagen y las zonas que la cubren, o por qué no las hay."""
        ground = ground_of(scene)
        if ground is None:  # lo comprueba `check_extra`; aquí, para el tipo
            return NotApplicable(NO_GEOREFERENCE)
        box = footprint(scene, ground)
        paths = zones_covering(self.folder, box)
        return (ground, paths) if paths else NotApplicable(NO_ZONE, _download_command(box))


def _first_readable(paths: list[Path]) -> dict[str, Any] | None:
    """La primera zona que se lee entera, o None: una copia cortada se salta."""
    for path in paths:
        try:
            zone = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(zone, dict) and isinstance(zone.get("features"), list):
            return cast(dict[str, Any], zone)
    return None


def _on_grid(features: list[dict[str, Any]], ground: Ground, has_image: BoolArray) -> BoolArray:
    """Los píxeles con imagen debajo cuyo centro cae en algún polígono. Todos los vértices pasan a píxeles de
    una vez; lo que queda fuera de la imagen lo recorta GDAL al rasterizar."""
    from rasterio.features import rasterize  # pyright: ignore[reportUnknownVariableType]

    polygons = [polygon for f in features for polygon in _polygons(f["geometry"])]
    if not polygons:
        return np.zeros(has_image.shape, np.bool_)
    flat = [np.asarray(ring, np.float64)[:, :2] for polygon in polygons for ring in polygon]
    moved = iter(np.split(ground.pixels(np.concatenate(flat)), np.cumsum([len(r) for r in flat])[:-1]))
    # Los anillos van como arrays: pasarlos a listas costaba 0,3 s de los 0,5 s con Ávila-Madrid.
    shapes = [({"type": "Polygon", "coordinates": [next(moved) for _ in polygon]}, 1) for polygon in polygons]
    drawn = cast(np.ndarray, rasterize(shapes, out_shape=has_image.shape, dtype="uint8"))
    return (drawn > 0) & has_image


def _polygons(geometry: dict[str, Any]) -> list[PolygonCoordinates]:
    """Los polígonos de una geometría de la zona: uno si es un Polygon, sus partes si es un MultiPolygon."""
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return list(geometry["coordinates"])
    return []


def _attribution(source: dict[str, Any]) -> str:
    """La cita de la fuente de la zona, con su licencia y la fecha de los datos de OSM, si las trae."""
    text = str(source.get("attribution") or source.get("name") or "OpenStreetMap")
    if source.get("license"):
        text = f"{text} ({source['license']})"
    if source.get("osm_base"):
        text = f"{text}, del {str(source['osm_base'])[:10]}"
    return text


def _download_command(box: Box) -> str:
    """El comando que baja los contornos de la imagen: su caja, redondeada hacia fuera, y un nombre por su
    centro. El script le suma el margen."""
    bbox, zone = download_zone(box)
    return f"uv run scripts/descargar_ciudades.py --bbox {bbox} --zona {zone}"
