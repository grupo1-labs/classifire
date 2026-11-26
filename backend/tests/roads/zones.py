"""Zonas sintéticas de carreteras, escritas como las deja `scripts/descargar_carreteras.py` en
`data/external/carreteras/<zona>.geojson`, y la cuadrícula de una imagen en la UTM 30N con píxeles de 10 m:
las distancias se cuentan en píxeles y salen en metros exactos."""

import json
from pathlib import Path
from typing import Any

import numpy as np

from wildfire.core.measures.ground import Ground

CRS = "EPSG:32630"
# La esquina superior izquierda de la imagen, en la UTM 30N (cerca de Madrid)
ORIGIN = (400_000.0, 4_470_000.0)
PIXEL_M = 10.0
SHAPE = (300, 300)  # 3 × 3 km
GROUND = Ground(
    crs=CRS,
    transform=(PIXEL_M, 0.0, ORIGIN[0], 0.0, -PIXEL_M, ORIGIN[1]),
    utm=CRS,
    pixel_size_m=(PIXEL_M, PIXEL_M),
    pixel_area_m2=PIXEL_M * PIXEL_M,
)
ATTRIBUTION = "© colaboradores de OpenStreetMap"


def way(
    osm_id: int,
    highway: str,
    pixels: list[tuple[float, float]],
    ref: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    """Una vía de OSM por sus vértices en píxeles continuos de la imagen (x, y), en lon/lat como en el
    GeoJSON."""
    lonlat = GROUND.lonlat(np.array(pixels, np.float64))
    return {
        "type": "Feature",
        "id": osm_id,
        "geometry": {"type": "LineString", "coordinates": lonlat.tolist()},
        "properties": {"highway": highway, "ref": ref, "name": name},
    }


def write_zone(path: Path, ways: list[dict[str, Any]], bbox: list[float] | None = None) -> Path:
    """Escribe la zona en `path` y la devuelve. Su caja, por defecto, la de la imagen con 1 km de margen."""
    if bbox is None:
        corners = GROUND.lonlat(np.array([[-100.0, -100.0], [400.0, 400.0]]))
        bbox = [*corners.min(axis=0).tolist(), *corners.max(axis=0).tolist()]
    path.parent.mkdir(parents=True, exist_ok=True)
    zone = {
        "type": "FeatureCollection",
        "name": path.stem,
        "bbox": bbox,
        "source": {
            "name": "OpenStreetMap: carreteras (Overpass API)",
            "url": "https://www.openstreetmap.org/copyright",
            "license": "ODbL 1.0",
            "attribution": ATTRIBUTION,
            "retrieved": "2026-10-15",
        },
        "features": ways,
    }
    path.write_text(json.dumps(zone, ensure_ascii=False))
    return path


def square(row0: int, row1: int, col0: int, col1: int) -> np.ndarray:
    """Una máscara de la imagen con los píxeles de esas filas y columnas (sin incluir las últimas)."""
    mask = np.zeros(SHAPE, bool)
    mask[row0:row1, col0:col1] = True
    return mask


def outline(x0: float, y0: float, x1: float, y1: float) -> list[np.ndarray]:
    """Un polígono rectangular en píxeles continuos, sin huecos: su anillo exterior, cerrado."""
    return [np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]], np.float64)]


def to_pixels(lonlat: list[tuple[float, float]]) -> np.ndarray:
    """Puntos en lon/lat, en píxeles continuos de la imagen."""
    return GROUND.pixels(np.array(lonlat, np.float64).reshape(-1, 2))
