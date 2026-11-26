"""Las carreteras de una zona, las que baja `scripts/descargar_carreteras.py` a
`data/external/carreteras/<zona>.geojson`: una línea por vía de OpenStreetMap, en lon/lat, con su clase
(`highway`), su `ref` y su `name`, y arriba su caja (`bbox`, la pedida con su margen) y la cita de la fuente.

Una carretera junta sus vías: por su `ref` (M-501) o, si no tiene, por su `name`. Una vía sin ninguno de los
dos es una carretera sola.
"""

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from wildfire.core.measures.ground import Box, Points

ROADS_DIR = Path(__file__).resolve().parents[4] / "data" / "external" / "carreteras"
# Las clases de `highway` que baja el script, de la más importante a la menos, cada enlace tras su vía.
CLASSES = (
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
    "tertiary",
    "tertiary_link",
    "unclassified",
)
MARGIN_M = 2_000.0  # el que suma el script a la caja que se le pide (`MARGEN_KM`)
KM_PER_DEGREE = 111.32  # de latitud, y de longitud en el ecuador


@dataclass(frozen=True)
class Way:
    """Una vía de OSM: su id, su clase y sus vértices en lon/lat."""

    id: int
    highway: str
    lonlat: Points


@dataclass(frozen=True)
class Road:
    """Una carretera: sus vías, en el orden del archivo. `ref` es la que las junta, si la hay; `name`, el de
    la mayor parte de su recorrido (a igual longitud, el primero). Con `ref`, el más repetido suele ser el de
    la calle de un pueblo que cruza, partida en muchas vías cortas."""

    ref: str | None
    name: str | None
    ways: tuple[Way, ...]


@dataclass(frozen=True)
class RoadZone:
    """Las carreteras de una zona bajada, con la cita de su fuente y su licencia."""

    name: str
    attribution: str
    roads: tuple[Road, ...]


def class_rank(highway: str) -> int:
    """El puesto de la clase en `CLASSES`: 0, la más importante. Una que no está va detrás de todas."""
    return CLASSES.index(highway) if highway in CLASSES else len(CLASSES)


def with_margin(box: Box, metres: float = MARGIN_M) -> Box:
    """La caja con `metres` más por cada lado, con la cuenta de `caja_con_margen` en
    `scripts/descargar_carreteras.py`: en longitud, el grado se mide en el paralelo más alejado del ecuador,
    donde es más corto. Una zona bajada con `--bbox` de una caja cubre esa caja con este margen."""
    km = metres / 1000
    dlat = km / KM_PER_DEGREE
    dlon = km / (KM_PER_DEGREE * math.cos(math.radians(max(abs(box.south), abs(box.north)))))
    return Box(box.west - dlon, box.south - dlat, box.east + dlon, box.north + dlat)


def find_zone(root: Path, box: Box) -> RoadZone | None:
    """La primera zona bajada en `root`, por nombre, cuya caja cubre `box` (en lon/lat), o None. Una zona que
    no se puede leer (p. ej., una descarga cortada) no cubre nada. De cada archivo se lee solo su caja, que el
    script escribe arriba: entero, solo el que la cubre."""
    for path in sorted(root.glob("*.geojson")):
        try:
            west, south, east, north = _head_bbox(path)
            if (
                west <= box.west + 1e-6
                and south <= box.south + 1e-6
                and east >= box.east - 1e-6
                and north >= box.north - 1e-6
            ):
                return load_zone(path)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def _head_bbox(path: Path) -> list[float]:
    """La caja de una zona: la de su cabecera o, si no está arriba, la del archivo entero."""
    with path.open(encoding="utf-8") as file:
        found = re.search(r'"bbox"\s*:\s*\[([^\]]*)\]', file.read(4096))
    if found:
        return [float(value) for value in found[1].split(",")]
    return list(json.loads(path.read_text(encoding="utf-8"))["bbox"])


def load_zone(path: Path) -> RoadZone:
    """Lee la zona de su GeoJSON."""
    return _zone(path, json.loads(path.read_text(encoding="utf-8")))


def _length_m(lonlat: Points) -> float:
    """La longitud aproximada de una vía, en metros: con el grado de longitud de su latitud media. Basta para
    comparar las vías de una carretera."""
    km_per_lon = KM_PER_DEGREE * math.cos(math.radians(float(lonlat[:, 1].mean())))
    steps = np.diff(lonlat, axis=0) * (km_per_lon, KM_PER_DEGREE)
    return float(np.hypot(steps[:, 0], steps[:, 1]).sum()) * 1000


def _zone(path: Path, data: dict[str, Any]) -> RoadZone:
    source = data.get("source", {})
    attribution = source.get("attribution") or source.get("name") or path.name
    if source.get("license"):
        attribution = f"{attribution} ({source['license']})"
    groups: dict[tuple[str, str], list[tuple[Way, str | None]]] = {}
    for feature in data["features"]:
        coordinates = feature["geometry"]["coordinates"]
        if len(coordinates) < 2:
            continue
        props = feature["properties"]
        way = Way(int(feature["id"]), str(props["highway"]), np.asarray(coordinates, np.float64)[:, :2])
        ref, name = props.get("ref"), props.get("name")
        key = ("ref", ref) if ref else ("name", name) if name else ("way", str(way.id))
        groups.setdefault(key, []).append((way, name))
    roads: list[Road] = []
    for (kind, value), members in groups.items():
        lengths: dict[str, float] = {}  # lo que recorre cada nombre, en el orden del archivo
        for way, name in members:
            if name:
                lengths[name] = lengths.get(name, 0.0) + _length_m(way.lonlat)
        roads.append(
            Road(
                ref=value if kind == "ref" else None,
                name=max(lengths, key=lambda name: lengths[name]) if lengths else None,
                ways=tuple(way for way, _ in members),
            )
        )
    return RoadZone(
        name=str(data.get("name", path.stem)),
        attribution=str(attribution),
        roads=tuple(roads),
    )
