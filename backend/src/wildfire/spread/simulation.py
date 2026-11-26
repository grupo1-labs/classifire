"""La propagación potencial desde el fuego activo: el tiempo de llegada a cada celda de la zona en las horas
siguientes a la imagen, con el modelo de R04 (`modelo.py`) y la meteorología de esas horas.

Es `calibrar.simular` de R04 con el protocolo de la app (R04 §6):

- Siembra: las celdas de 100 m con algún píxel de fuego activo, a la hora de la imagen. Quedan cerradas las
  que no tienen combustible y las que ya estaban quemadas (la mitad de su área o más), salvo las semillas.
- Pasos en las horas UTC en punto: en cada uno, el viento y la humedad del combustible muerto de su centro,
  también en el primero y el último, que son parciales. El viento se interpola entre los puntos de la
  rejilla (bilineal, por componentes) y entre horas (lineal); la humedad es la de la media de la zona.
- k = 0,8017, la de la rejilla fina calibrada con EMS en el 26→27 y transferida al 24→25 (R04 §3.3). Es un
  factor efectivo de ese episodio: en otro incendio se usa igual, y se dice.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast

import numpy as np
import numpy.typing as npt
from scipy import ndimage as ndi  # pyright: ignore[reportMissingTypeStubs]

from wildfire.core.measures.ground import Ground, Points
from wildfire.core.measures.vectorize import find_rings
from wildfire.core.scene import BoolArray
from wildfire.spread import modelo
from wildfire.spread.zone import HOURS, FloatArray, Zone, spin_up_start

K = 0.8017
# La sensibilidad (R04 §6): los dos candidatos de la rejilla gruesa, casi empatados en la calibración, que en
# el 24→25 dan Jaccard 0,25–0,31 y el área ×0,86–1,90. No es un intervalo de confianza.
K_SENSITIVITY = (0.5477, 0.8888)
WAF = 0.4  # el viento a media llama frente al de 6,1 m (R04)
LIVE_MOISTURE = (0.30, 0.75)  # herbácea (curada) y leñosa a finales de julio (R04 §1.3)
BURNED_SHARE = 0.5  # una celda ya quemada, a partir de esta parte de su área
EIGHT = np.ones((3, 3), bool)


@dataclass(frozen=True)
class Isochrone:
    """Hasta dónde llega el fuego `hour` horas después de la imagen: los anillos en lon/lat (cerrados, con el
    primer punto repetido al final) que rodean lo alcanzado y lo ya quemado que lo toca."""

    hour: int
    rings: list[Points]


@dataclass(frozen=True)
class Spread:
    """El tiempo de llegada (`arrival_min`, minutos desde `start`) a cada celda de la malla de la zona, con
    la k `k`; infinito donde no llega en `hours`. Las semillas valen 0. `burned`, las celdas ya quemadas al
    empezar."""

    zone: Zone
    start: datetime
    hours: float
    k: float
    arrival_min: FloatArray
    burned: BoolArray

    @property
    def reaches_edge(self) -> bool:
        """Si el fuego llega al borde de la zona antes de `hours`: más allá se corta, y las isocronas
        también."""
        a = self.arrival_min
        return bool(np.isfinite(np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])).any())

    def new_area_ha(self, hour: float) -> float:
        """La superficie que alcanza el fuego hasta esa hora, sin las semillas."""
        new = (self.arrival_min > 0) & (self.arrival_min <= hour * 60)
        return float(new.sum()) * self.zone.res_m**2 / 1e4

    def isochrones(self, hours: Iterable[int] | None = None) -> list[Isochrone]:
        """Las isocronas de esas horas (por defecto, cada hora hasta `hours`). Rodean lo alcanzado y lo ya
        quemado que lo toca, en 8-vecindad: lo que separa una cosa de la otra no es un frente."""
        isochrones: list[Isochrone] = []
        for hour in range(1, math.floor(self.hours) + 1) if hours is None else hours:
            reached = self.arrival_min <= hour * 60
            labels, _ = cast(tuple[npt.NDArray[np.int32], int], ndi.label(reached | self.burned, EIGHT))  # pyright: ignore[reportUnknownMemberType]
            touching = np.unique(labels[reached])
            rings = find_rings(np.isin(labels, touching[touching > 0]))
            isochrones.append(Isochrone(hour, _rings_lonlat(self.zone.ground, rings)))
        return isochrones


@dataclass(frozen=True)
class PotentialSpread:
    """La propagación potencial con la k de R04 (`central`) y, para enseñar su sensibilidad, con las dos de
    `K_SENSITIVITY` (`low` y `high`)."""

    central: Spread
    low: Spread
    high: Spread


def potential_spread(
    zone: Zone,
    ground: Ground,
    fire: BoolArray,
    start: datetime,
    *,
    burned: BoolArray | None = None,
    hours: float = HOURS,
) -> PotentialSpread:
    """`simulate` con la k de R04 y con las dos de su sensibilidad, que comparten los campos de cada paso."""
    simulation = _Simulation(zone, ground, fire, burned, start, hours)
    low, high = K_SENSITIVITY
    return PotentialSpread(simulation.run(K), simulation.run(low), simulation.run(high))


def simulate(
    zone: Zone,
    ground: Ground,
    fire: BoolArray,
    start: datetime,
    *,
    burned: BoolArray | None = None,
    hours: float = HOURS,
    k: float = K,
) -> Spread:
    """La propagación desde el fuego activo `fire`, una máscara en la cuadrícula de `ground`, a la hora
    `start` (con zona horaria; sin ella, UTC). `burned`, en la misma cuadrícula, lo ya quemado: no vuelve a
    arder."""
    return _Simulation(zone, ground, fire, burned, start, hours).run(k)


class _Simulation:
    """Lo que comparten las propagaciones de una misma siembra con distintas k: la malla del modelo, las
    semillas, lo cerrado y los campos de cada paso con k = 1 (k solo escala la velocidad)."""

    def __init__(
        self,
        zone: Zone,
        ground: Ground,
        fire: BoolArray,
        burned: BoolArray | None,
        start: datetime,
        hours: float,
    ) -> None:
        start = start.astimezone(UTC) if start.tzinfo else start.replace(tzinfo=UTC)
        if not zone.covers(start, hours):
            raise ValueError(
                f"la meteorología de la zona {zone.name} no cubre {hours} h desde {start:%Y-%m-%d %H:%M} UTC"
            )
        self.zone, self.start, self.hours = zone, start, hours
        self.seeds = _pixels_per_cell(zone, ground, fire) > 0
        self.burned = np.zeros(zone.shape, bool)
        if burned is not None:
            share = _pixels_per_cell(zone, ground, burned) * ground.pixel_area_m2 / zone.res_m**2
            self.burned = (share >= BURNED_SHARE) & ~self.seeds
        self.closed = self.burned | (zone.fuel == modelo.NO_COMBUSTIBLE)
        self.mesh = modelo.Malla(zone.elevation, zone.res_m)
        weather = zone.weather
        self.t0_h = (start - weather.start) / timedelta(hours=1)
        self.weights, self.points = _bilinear(zone, weather.lats, weather.lons)
        speed, wind_from = weather.wind_speed, np.radians(weather.wind_from)
        self.u, self.v = -speed * np.sin(wind_from), -speed * np.cos(wind_from)  # hacia donde sopla
        # La humedad del muerto, hora a hora desde el arranque, con la temperatura y la HR medias de la zona
        self.spin_up_h = round((spin_up_start(start) - weather.start) / timedelta(hours=1))
        temperature, humidity = (v.mean(0)[self.spin_up_h :] for v in (weather.temperature, weather.humidity))
        self.dead_moisture = modelo.humedad_muerta(temperature, humidity)
        self.field_cache: dict[float, tuple[FloatArray, ...]] = {}

    def run(self, k: float) -> Spread:
        t0, end = self.t0_h, self.hours * 60.0
        arrival = np.where(self.seeds, 0.0, np.inf)
        steps = (math.ceil(t0) - t0) * 60 + 60 * np.arange(math.ceil(self.hours) + 2)  # en las horas en punto

        def fields(t: float) -> tuple[FloatArray, ...]:
            r, *rest = self._fields(self._step_center(t))
            return (r * k, *rest)

        arrival = modelo.propagar(self.mesh, arrival, self.closed, end, fields, steps)
        return Spread(self.zone, self.start, self.hours, k, arrival, self.burned)

    def _step_center(self, t: float) -> float:
        """El centro (en horas desde el principio de la meteorología) del paso que empieza `t` minutos después
        de la imagen: acaba en la siguiente hora en punto o al final."""
        begin = self.t0_h + t / 60
        finish = min(math.floor(begin + 1e-9) + 1, self.t0_h + self.hours)
        return (begin + finish) / 2

    def _fields(self, hour: float) -> tuple[FloatArray, ...]:
        """La elipse de `modelo.frente` en cada celda a esa hora, con k = 1."""
        key = round(hour, 4)
        if key not in self.field_cache:
            fuel = self.zone.fuel
            table = modelo.tabla_rothermel(np.unique(fuel), self._moisture(hour))
            speed, wind_from = self._wind(hour)
            self.field_cache[key] = modelo.frente(
                table, fuel, speed, wind_from, self.mesh.pendiente, self.mesh.subida, WAF
            )
        return self.field_cache[key]

    def _wind(self, hour: float) -> tuple[FloatArray, FloatArray]:
        """El viento a 10 m (km/h) y de donde sopla (grados) en cada celda a una hora fraccionaria: por
        componentes, para que entre 350° y 10° salga el norte y no el sur."""
        h0 = int(np.clip(np.floor(hour), 0, self.u.shape[1] - 2))
        f = float(np.clip(hour - h0, 0, 1))
        pairs = list(zip(self.weights, self.points, strict=True))
        u = sum(w * ((1 - f) * self.u[i, h0] + f * self.u[i, h0 + 1]) for w, i in pairs)
        v = sum(w * ((1 - f) * self.v[i, h0] + f * self.v[i, h0 + 1]) for w, i in pairs)
        return np.hypot(u, v), (np.degrees(np.arctan2(-u, -v)) + 360) % 360

    def _moisture(self, hour: float) -> tuple[float, ...]:
        """Las humedades de `modelo.rothermel`: las del muerto de 1, 10 y 100 h a la hora más cercana, y las
        del vivo."""
        h = int(np.clip(round(hour) - self.spin_up_h, 0, len(self.dead_moisture) - 1))
        return (*(float(m) for m in self.dead_moisture[h]), *LIVE_MOISTURE)


def _pixels_per_cell(zone: Zone, ground: Ground, mask: BoolArray) -> npt.NDArray[np.int64]:
    """Cuántos píxeles de la máscara (en la cuadrícula de `ground`) tienen el centro en cada celda de la
    zona."""
    height, width = zone.shape
    rows, cols = np.nonzero(mask)
    if not len(rows):
        return np.zeros((height, width), np.int64)
    centers = np.column_stack([cols + 0.5, rows + 0.5]).astype(np.float64)
    col, row = np.floor(zone.ground.pixels(ground.lonlat(centers))).T
    inside = (row >= 0) & (row < height) & (col >= 0) & (col < width)
    index = row[inside].astype(np.int64) * width + col[inside].astype(np.int64)
    return np.bincount(index, minlength=height * width).reshape(height, width)


def _rings_lonlat(ground: Ground, rings: list[Points]) -> list[Points]:
    """Los anillos en píxeles continuos de la cuadrícula de `ground`, en lon/lat, todos los vértices de una
    vez."""
    if not rings:
        return []
    lonlat = ground.lonlat(np.concatenate(rings))
    return np.split(lonlat, np.cumsum([len(ring) for ring in rings])[:-1])


def _bilinear(zone: Zone, lats: FloatArray, lons: FloatArray) -> tuple[FloatArray, npt.NDArray[np.int64]]:
    """Los pesos y los puntos de la rejilla meteorológica (4 de cada) que interpolan cada celda de la zona."""
    height, width = zone.shape
    rows, cols = np.mgrid[0:height, 0:width]
    centers = np.column_stack([cols.ravel() + 0.5, rows.ravel() + 0.5]).astype(np.float64)
    lon, lat = zone.ground.lonlat(centers).T.reshape(2, height, width)
    fi = (lat - lats[0]) / (lats[1] - lats[0]) if len(lats) > 1 else np.zeros_like(lat)
    fj = (lon - lons[0]) / (lons[1] - lons[0]) if len(lons) > 1 else np.zeros_like(lon)
    i0 = np.clip(np.floor(fi).astype(np.int64), 0, max(len(lats) - 2, 0))
    j0 = np.clip(np.floor(fj).astype(np.int64), 0, max(len(lons) - 2, 0))
    di, dj = np.clip(fi - i0, 0, 1), np.clip(fj - j0, 0, 1)
    i1, j1 = np.minimum(i0 + 1, len(lats) - 1), np.minimum(j0 + 1, len(lons) - 1)
    n = len(lons)
    points = np.stack([i0 * n + j0, i1 * n + j0, i0 * n + j1, i1 * n + j1])
    weights = np.stack([(1 - di) * (1 - dj), di * (1 - dj), (1 - di) * dj, di * dj])
    return weights, points
