"""Los datos de propagación de una zona, los que baja `scripts/descargar_propagacion.py` a
`data/external/propagacion/<zona>/`:

- `combustible.tif`: el modelo de combustible de Anderson (1–13) de cada celda de 100 m, 0 sin combustible;
  del Mapa Forestal de España, completado con ESA WorldCover como en R04 (`combustible_mfe`).
- `relieve.tif`: la altura de cada celda (m), del Copernicus DEM GLO-30, en la misma malla.
- `meteo.json`: el viento a 10 m, la temperatura y la humedad relativa horarios (UTC) de Open-Meteo (ECMWF
  IFS) en una rejilla de puntos que cubre la zona.
- `zona.json`: su caja en lon/lat, de dónde sale el combustible (`fuel`: "mfe" o, el plan B de R04,
  "worldcover") y la cita de las fuentes.

La malla es una UTM con el norte arriba. rasterio se importa al leer, como en el resto del camino con
georreferencia.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Literal, cast, get_args

import numpy as np
import numpy.typing as npt

from wildfire.core.measures.ground import Box, Ground, Transform

ZONES_DIR = Path(__file__).resolve().parents[4] / "data" / "external" / "propagacion"
HOURS = 24  # el horizonte de la propagación potencial
# La humedad del combustible muerto parte de un valor fijo a las 00:00 UTC de estos días antes de la imagen y
# se acerca a la de equilibrio con retardos de 1, 10 y 100 h: como R04, que empezaba el 22 jul para la del 24.
SPIN_UP_DAYS = 2

FloatArray = npt.NDArray[np.float64]
# De dónde sale el combustible: el Mapa Forestal (MFE) o, si su WFS no responde, el plan B de R04 (WorldCover
# y la altura del dosel), en el que el fuego corre más
FuelSource = Literal["mfe", "worldcover"]


@dataclass(frozen=True)
class Weather:
    """La meteorología horaria de la zona en una rejilla de puntos regular. Cada variable es (puntos, horas),
    con los puntos por latitud, de sur a norte, y en cada una por longitud, de oeste a este."""

    lats: FloatArray
    lons: FloatArray
    start: datetime  # la primera hora, en UTC
    wind_speed: FloatArray  # km/h, a 10 m
    wind_from: FloatArray  # grados desde el norte: de donde sopla
    temperature: FloatArray  # °C, a 2 m
    humidity: FloatArray  # %, la relativa a 2 m

    @property
    def end(self) -> datetime:
        """La última hora con datos."""
        return self.start + timedelta(hours=self.wind_speed.shape[1] - 1)


@dataclass(frozen=True)
class Zone:
    """Una zona bajada: la malla de 100 m (`crs` y `transform`) con su combustible y su relieve, la
    meteorología, su caja en lon/lat, la cita de sus fuentes y de dónde sale el combustible: "mfe", el Mapa
    Forestal, o "worldcover", el plan B de R04, en el que el fuego corre más."""

    name: str
    crs: str
    transform: Transform
    fuel: npt.NDArray[np.int64]
    elevation: FloatArray
    weather: Weather
    box: Box
    attribution: str
    fuel_source: FuelSource = "mfe"

    @property
    def shape(self) -> tuple[int, int]:
        return (int(self.fuel.shape[0]), int(self.fuel.shape[1]))

    @property
    def res_m(self) -> float:
        return float(self.transform[0])

    @property
    def ground(self) -> Ground:
        """La malla como el terreno de una escena: de sus píxeles continuos a lon/lat, y al revés."""
        res = self.res_m
        return Ground(self.crs, self.transform, self.crs, (res, res), res * res)

    def covers(self, start: datetime, hours: float = HOURS) -> bool:
        """Si la meteorología cubre una propagación de `hours` desde `start` (en UTC), con los días de antes
        para la humedad del combustible muerto (`spin_up_start`)."""
        return self.weather.start <= spin_up_start(start) and self.weather.end >= start + timedelta(
            hours=hours
        )


def spin_up_start(start: datetime) -> datetime:
    """Desde cuándo se calcula la humedad del combustible muerto para una imagen tomada en `start` (en
    UTC)."""
    return datetime.combine(start.date() - timedelta(days=SPIN_UP_DAYS), time(0), UTC)


def find_zone(root: Path, box: Box, start: datetime, hours: float = HOURS) -> Zone | None:
    """La primera zona bajada en `root`, por nombre, cuya malla cubre la caja `box` (en lon/lat) y cuya
    meteorología cubre `hours` desde `start` (con zona horaria; sin ella, UTC). Una zona que no se puede leer
    (p. ej., una descarga cortada) no cubre nada."""
    start = start.astimezone(UTC) if start.tzinfo else start.replace(tzinfo=UTC)
    folders = sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []
    for folder in folders:
        try:
            west, south, east, north = json.loads((folder / "zona.json").read_text(encoding="utf-8"))["bbox"]
            if not (west <= box.west and south <= box.south and east >= box.east and north >= box.north):
                continue
            zone = load_zone(folder)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if zone.covers(start, hours):
            return zone
    return None


def load_zone(folder: Path) -> Zone:
    """Lee la zona de su carpeta."""
    import rasterio

    meta = json.loads((folder / "zona.json").read_text(encoding="utf-8"))
    with rasterio.open(folder / "combustible.tif") as src:
        fuel = src.read(1).astype(np.int64)
        crs, transform = str(src.crs), src.transform
        # La fuente va en el propio combustible, que se sustituye de golpe con ella; zona.json se reescribe
        # después
        source = src.tags().get("fuente") or meta.get("fuel", "mfe")
    if source not in get_args(FuelSource):
        raise ValueError(f"la zona {folder.name} tiene un combustible de fuente desconocida: {source}")
    with rasterio.open(folder / "relieve.tif") as src:
        elevation = src.read(1).astype(np.float64)
    data = json.loads((folder / "meteo.json").read_text(encoding="utf-8"))
    start = datetime.fromisoformat(data["start"]).replace(tzinfo=UTC)
    weather = Weather(
        lats=np.asarray(data["lats"], np.float64),
        lons=np.asarray(data["lons"], np.float64),
        start=start,
        wind_speed=np.asarray(data["wind_speed_10m"], np.float64),
        wind_from=np.asarray(data["wind_direction_10m"], np.float64),
        temperature=np.asarray(data["temperature_2m"], np.float64),
        humidity=np.asarray(data["relative_humidity_2m"], np.float64),
    )
    a, b, c, d, e, f = (float(v) for v in tuple(transform)[:6])
    return Zone(
        name=str(meta.get("zone", folder.name)),
        crs=crs,
        transform=(a, b, c, d, e, f),
        fuel=fuel,
        elevation=elevation,
        weather=weather,
        box=Box(*(float(v) for v in meta["bbox"])),
        attribution=str(meta.get("attribution", folder.name)),
        fuel_source=cast(FuelSource, source),
    )
