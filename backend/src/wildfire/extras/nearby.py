"""Qué hay cerca del frente activo (extra `nearby`): los núcleos de población a ≤ 10 km del frente
activo, con la distancia desde su punto más próximo, el rumbo de ese punto al núcleo, sus habitantes y si caen
en lo quemado.

- El frente activo es el de `core.measures.front`, con el fuego y el área quemada que dibuja el
  análisis. Sus máscaras salen de rasterizar los contornos en píxeles, que las reproducen exactas: el centro
  de un píxel nunca cae en el borde de un contorno de *marching squares* al nivel 0,5.
- Los núcleos salen de `data/external/nucleos/<zona>.geojson`, los que baja `scripts/descargar_nucleos.py`:
  después, sin conexión. Sirve la primera zona, por nombre, cuya caja cubre los 10 km alrededor del frente.
- La distancia se mide en la UTM local. El rumbo, en lon/lat sobre la esfera, va desde el norte geográfico:
  el de la cuadrícula de la UTM se aparta hasta ~2° en el borde del huso, y la esfera, menos de 0,2° del
  elipsoide.

rasterio se importa al usarlo, como en el resto del camino con georreferencia.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, cast

import numpy as np
import numpy.typing as npt
import shapely

from wildfire.core.measures.front import Line, active_front
from wildfire.core.measures.ground import (
    LONLAT,
    Box,
    Ground,
    Points,
    bearings,
    footprint,
    ground_of,
    lonlat_box,
    reproject,
)
from wildfire.core.models import Analysis, Measure, Nearby, NearbySettlement
from wildfire.core.scene import BoolArray, Scene
from wildfire.extras.base import (
    Applied,
    ExtraContext,
    NotApplicable,
    Requirements,
    download_zone,
    layer_levels,
)

SETTLEMENTS_DIR = Path(__file__).resolve().parents[4] / "data" / "external" / "nucleos"
RADIUS_M = 10_000.0
KM_PER_DEGREE = 111.32  # de latitud, y de longitud en el ecuador
NO_FRONT = "no hay frente activo del que medir"
NO_ZONE = "faltan los núcleos de población de la zona"
Geometries = npt.NDArray[np.object_]


class _Place(NamedTuple):
    """Un núcleo de una zona bajada, menos su punto."""

    name: str
    population: int | None
    population_year: int | None


@dataclass(frozen=True)
class _Zone:
    """Los núcleos de una zona bajada, en el orden del archivo: sus puntos en lon/lat, en un array, y lo
    demás. `attribution`, la cita de su fuente."""

    attribution: str
    lonlat: Points
    places: list[_Place]


class NearbyExtra:
    """El extra. `folder`: dónde están las zonas bajadas (por defecto, `data/external/nucleos/`); las pruebas
    usan otra."""

    name = "nearby"
    requirements = Requirements(external_sources=("settlements",), georeference=True)
    budget_s: float | None = 1.0

    def __init__(self, folder: Path | None = None) -> None:
        self.folder = SETTLEMENTS_DIR if folder is None else folder

    def check(self, scene: Scene) -> NotApplicable | None:
        """Nada más: la zona tiene que cubrir los 10 km alrededor del frente activo, y el frente lo mide
        `run`. No basta con la imagen: una zona por defecto de `scripts/descargar_nucleos.py` sale de la caja
        de la escena, y la imagen sobresale de ella hasta ~1,3 km (es una cuadrícula UTM que la cubre, girada
        por la convergencia de los meridianos)."""
        return None

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied | NotApplicable:
        ground = ground_of(scene)
        if ground is None:  # lo comprueba `check_extra`; aquí, para el tipo
            return NotApplicable("necesita georreferencia")
        shape = (scene.height, scene.width)
        burned = layer_levels(analysis, "burned_area", shape) > 0
        front = active_front(layer_levels(analysis, "active_fire", shape) > 0, burned, scene.valid)
        if not front.lines:
            return NotApplicable(NO_FRONT)
        path = _zone_file(self.folder, _with_radius(lonlat_box(ground.lonlat(np.concatenate(front.lines)))))
        if path is None:  # el comando baja la imagen con su margen, que cubre los 10 km alrededor del frente
            return NotApplicable(NO_ZONE, _download_command(footprint(scene, ground)))
        zone = _read_zone(path)
        settlements = _nearby(front.lines, burned, ground, zone)
        nearby = Nearby(radius_m=RADIUS_M, attribution=zone.attribution, settlements=settlements)
        return Applied(analysis.model_copy(update={"nearby": nearby}))


def _nearby(
    lines: tuple[Line, ...], burned: BoolArray, ground: Ground, zone: _Zone
) -> list[NearbySettlement]:
    """Los núcleos de la zona a ≤ `RADIUS_M` de las líneas del frente (en píxeles), del más próximo al más
    lejano."""
    vertices = ground.utm_xy(np.concatenate(lines))
    line_of = np.repeat(np.arange(len(lines)), [len(line) for line in lines])
    front = shapely.multilinestrings(cast(Geometries, shapely.linestrings(vertices, indices=line_of)))
    places = reproject(LONLAT, ground.utm, zone.lonlat)
    # Fuera de la caja del frente con el radio de margen, ninguno puede estar a ≤ 10 km.
    low, high = vertices.min(axis=0) - RADIUS_M, vertices.max(axis=0) + RADIUS_M
    candidates = np.flatnonzero(((places >= low) & (places <= high)).all(axis=1))
    points = cast(Geometries, shapely.points(places[candidates]))
    distances = shapely.distance(points, front)
    close = distances <= RADIUS_M
    index, distances = candidates[close], distances[close]
    if not len(index):
        return []
    # Cada línea más corta va del núcleo a su punto más próximo del frente.
    on_front = shapely.get_coordinates(shapely.shortest_line(points[close], front))[1::2]
    front_lonlat = reproject(ground.utm, LONLAT, on_front)
    to_settlements = bearings(front_lonlat, zone.lonlat[index])
    in_burned = _in_mask(burned, ground.pixels(zone.lonlat[index]))
    side = ground.scale_m  # mover el frente 1 px
    settlements: list[NearbySettlement] = []
    for i, d, bearing, (lon, lat), inside in zip(
        index.tolist(),
        distances.tolist(),
        to_settlements.tolist(),
        front_lonlat.tolist(),
        in_burned,
        strict=True,
    ):
        place = zone.places[i]
        settlements.append(
            NearbySettlement(
                name=place.name,
                lonlat=(float(zone.lonlat[i, 0]), float(zone.lonlat[i, 1])),
                distance=Measure(
                    value=round(d), unit="m", range=(round(max(d - side, 0.0)), round(d + side)), bound=None
                ),
                bearing_deg=bearing,
                front_lonlat=(lon, lat),
                population=place.population,
                population_year=place.population_year,
                in_burned_area=bool(inside),
            )
        )
    return sorted(settlements, key=lambda s: (s.distance.value, s.name))


def _in_mask(mask: BoolArray, xy: Points) -> npt.NDArray[np.bool_]:
    """Si cada punto (x, y en píxeles continuos) cae en un píxel de la máscara; fuera de la imagen, no."""
    col, row = np.floor(xy).astype(np.intp).T
    height, width = mask.shape
    inside = (row >= 0) & (row < height) & (col >= 0) & (col < width)
    found = np.zeros(len(xy), bool)
    found[inside] = mask[row[inside], col[inside]]
    return found


def _with_radius(box: Box) -> Box:
    """La caja con `RADIUS_M` más por cada lado, con la cuenta de `caja_con_margen` en
    `scripts/descargar_nucleos.py`: en longitud, el grado se mide en el paralelo más alejado del ecuador,
    donde es más corto."""
    km = RADIUS_M / 1000
    dlat = km / KM_PER_DEGREE
    dlon = km / (KM_PER_DEGREE * math.cos(math.radians(max(abs(box.south), abs(box.north)))))
    return Box(box.west - dlon, box.south - dlat, box.east + dlon, box.north + dlat)


def _zone_file(folder: Path, box: Box) -> Path | None:
    """La primera zona bajada, por nombre, cuya caja cubre `box`. Una que no se puede leer no cubre nada."""
    west, south, east, north = box
    for path in sorted(folder.glob("*.geojson")):
        try:
            w, s, e, n = json.loads(path.read_text(encoding="utf-8"))["bbox"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if w <= west + 1e-6 and s <= south + 1e-6 and e >= east - 1e-6 and n >= north - 1e-6:
            return path
    return None


def _read_zone(path: Path) -> _Zone:
    data = json.loads(path.read_text(encoding="utf-8"))
    features = data["features"]
    source = data.get("source", {})
    attribution = source.get("attribution") or source.get("name") or path.name
    if source.get("population"):
        attribution = f"{attribution} ({source['population']})"
    return _Zone(
        attribution=attribution,
        lonlat=np.array([f["geometry"]["coordinates"][:2] for f in features], np.float64).reshape(-1, 2),
        places=[
            _Place(p["name"], p.get("population"), p.get("population_year"))
            for p in (f["properties"] for f in features)
        ],
    )


def _download_command(box: Box) -> str:
    """El comando que baja los núcleos de la imagen: su caja, redondeada hacia fuera, y un nombre por su
    centro. El script le suma el margen."""
    bbox, zone = download_zone(box)
    return f"uv run scripts/descargar_nucleos.py --bbox {bbox} --zona {zone}"
