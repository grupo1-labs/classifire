"""Zonas sintéticas de propagación, escritas como las deja `scripts/descargar_propagacion.py` en
`data/external/propagacion/<zona>/`: `zona.json`, `combustible.tif`, `relieve.tif` y `meteo.json`."""

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds

from wildfire.core.measures.ground import LONLAT, Ground, reproject

CRS = "EPSG:32630"
ORIGIN = (
    400_000.0,
    4_470_000.0,
)  # la esquina superior izquierda de la malla, en la UTM 30N (cerca de Madrid)
RES = 100.0
WEATHER_START = datetime(2026, 7, 22, 0, 0, tzinfo=UTC)
START = datetime(2026, 7, 24, 11, 20, tzinfo=UTC)  # la hora de la imagen del 24 jul

# Una variable meteorológica según la hora (en horas desde WEATHER_START): la misma en todos los puntos
Field = Callable[[int], float]


def write_zone(
    folder: Path,
    shape: tuple[int, int] = (41, 41),
    fuel: np.ndarray | int = 1,
    elevation: np.ndarray | float = 500.0,
    hours: int = 120,
    wind_speed: Field | float = 0.0,
    wind_from: Field | float | list[float] = 0.0,
    temperature: float = 30.0,
    humidity: Field | float = 20.0,
    start_offset_h: int = 0,
    fuel_source: str | None = None,
) -> Path:
    """Escribe la zona en `folder` y la devuelve. La rejilla meteorológica es de 2 × 2 puntos que rodean la
    malla. Cada variable es un valor fijo, una función de la hora o, la dirección, una lista con la de cada
    punto (en su orden: latitudes de sur a norte y, en cada una, longitudes de oeste a este). La meteorología
    empieza `start_offset_h` horas después de WEATHER_START (antes, si es negativo), y la hora de las
    funciones se cuenta desde WEATHER_START."""
    folder.mkdir(parents=True, exist_ok=True)
    height, width = shape
    transform = from_origin(*ORIGIN, RES, RES)
    profile = {
        "driver": "GTiff",
        "crs": CRS,
        "transform": transform,
        "width": width,
        "height": height,
        "count": 1,
    }
    with rasterio.open(folder / "combustible.tif", "w", **profile, dtype="uint8") as dst:
        dst.write(np.broadcast_to(np.asarray(fuel, np.uint8), shape), 1)
        if fuel_source is not None:
            dst.update_tags(fuente=fuel_source)  # como el script: la fuente va en el propio combustible
    with rasterio.open(folder / "relieve.tif", "w", **profile, dtype="float32") as dst:
        dst.write(np.broadcast_to(np.asarray(elevation, np.float32), shape), 1)
    west, south, east, north = transform_bounds(
        CRS, "EPSG:4326", ORIGIN[0], ORIGIN[1] - height * RES, ORIGIN[0] + width * RES, ORIGIN[1]
    )
    meta = {"zone": folder.name, "bbox": [west, south, east, north], "attribution": "zona de prueba"}
    (folder / "zona.json").write_text(
        json.dumps(meta if fuel_source is None else {**meta, "fuel": fuel_source})
    )
    lats, lons = [south - 0.05, north + 0.05], [west - 0.05, east + 0.05]

    def series(value: Field | float | list[float], point: int) -> list[float]:
        if isinstance(value, list):
            return [value[point]] * hours
        hours_from = range(start_offset_h, start_offset_h + hours)
        return [float(value(h)) if callable(value) else float(value) for h in hours_from]

    points = range(len(lats) * len(lons))
    weather = {
        "source": {"attribution": "meteorología de prueba"},
        "lats": lats,
        "lons": lons,
        "start": (WEATHER_START + timedelta(hours=start_offset_h)).strftime("%Y-%m-%dT%H:%M"),
        "wind_speed_10m": [series(wind_speed, p) for p in points],
        "wind_direction_10m": [series(wind_from, p) for p in points],
        "temperature_2m": [series(temperature, p) for p in points],
        "relative_humidity_2m": [series(humidity, p) for p in points],
    }
    (folder / "meteo.json").write_text(json.dumps(weather))
    return folder


def cell_center(row: int, col: int) -> tuple[float, float]:
    """El centro de una celda de la malla de la zona, en la UTM."""
    return ORIGIN[0] + (col + 0.5) * RES, ORIGIN[1] - (row + 0.5) * RES


def cell_lonlat(row: int, col: int) -> tuple[float, float]:
    """El centro de una celda de la malla de la zona, en lon/lat."""
    lon, lat = reproject(CRS, LONLAT, np.array([cell_center(row, col)]))[0]
    return float(lon), float(lat)


def image_ground(pixel_m: float = 20.0) -> Ground:
    """La cuadrícula de una imagen en la UTM de la zona, con píxeles de `pixel_m` y la misma esquina."""
    return Ground(
        crs=CRS,
        transform=(pixel_m, 0.0, ORIGIN[0], 0.0, -pixel_m, ORIGIN[1]),
        utm=CRS,
        pixel_size_m=(pixel_m, pixel_m),
        pixel_area_m2=pixel_m * pixel_m,
    )
