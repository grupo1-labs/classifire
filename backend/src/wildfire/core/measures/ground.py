"""El terreno de una escena con georreferencia (ADR 0009): la UTM local, el píxel en metros y lon/lat.

- Las áreas y las longitudes se miden en la zona UTM del centro de la huella (la de la imagen), nunca en
  EPSG:3857, que infla el área ×1,7 en Madrid, ni en grados.
- Es cálculo puro: rasterio (que trae PROJ) solo transforma coordenadas, sin leer archivos. Se importa al
  usarlo, en el camino con georreferencia: el escenario 1 no paga su carga.
"""

from dataclasses import dataclass
from typing import NamedTuple, cast

import numpy as np
import numpy.typing as npt

from wildfire.core.measures.vectorize import Polygon
from wildfire.core.scene import Scene

Points = npt.NDArray[np.float64]  # (n, 2): x, y
Transform = tuple[float, float, float, float, float, float]

LONLAT = "EPSG:4326"


def utm_crs(lon: float, lat: float) -> str:
    """La zona UTM (WGS 84) de un punto."""
    zone = int((lon + 180) // 6) % 60 + 1
    return f"EPSG:{(32600 if lat >= 0 else 32700) + zone}"


def reproject(src: str, dst: str, points: Points) -> Points:
    if src == dst:
        return points
    from rasterio.warp import transform  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]

    xs, ys = cast(tuple[list[float], list[float]], transform(src, dst, points[:, 0], points[:, 1]))
    return np.column_stack([xs, ys])


def _apply(transform: Transform, xy: Points) -> Points:
    """La afín de rasterio: de píxeles continuos de la cuadrícula (el píxel c cubre [c, c + 1)) al CRS."""
    a, b, c, d, e, f = transform
    return np.column_stack([a * xy[:, 0] + b * xy[:, 1] + c, d * xy[:, 0] + e * xy[:, 1] + f])


@dataclass(frozen=True)
class Ground:
    """El terreno de la escena: su CRS y su afín, la UTM local y el píxel del centro de la huella en ella.

    `pixel_size_m` es el ancho y el alto de ese píxel, y `pixel_area_m2` su área: en EPSG:4326 el píxel no
    es cuadrado, y una afín del registro puede no ser rectangular.

    shortcut: todos los píxeles miden como el del centro; en EPSG:4326 el área cambia ±0,35 % de arriba
    abajo de la analítica del 24 jul. Si hiciera falta más, un área por fila.
    """

    crs: str
    transform: Transform
    utm: str
    pixel_size_m: tuple[float, float]
    pixel_area_m2: float

    @property
    def scale_m(self) -> float:
        """La escala de la escena: la media de los dos lados del píxel del centro."""
        return (self.pixel_size_m[0] + self.pixel_size_m[1]) / 2

    def lonlat(self, xy: Points) -> Points:
        """De píxeles continuos de la cuadrícula a lon/lat (EPSG:4326)."""
        return reproject(self.crs, LONLAT, _apply(self.transform, xy))

    def utm_xy(self, xy: Points) -> Points:
        """De píxeles continuos de la cuadrícula a metros en la UTM local."""
        return reproject(self.crs, self.utm, _apply(self.transform, xy))

    def pixels(self, lonlat: Points) -> Points:
        """De lon/lat a píxeles continuos de la cuadrícula: lo contrario de `lonlat`."""
        a, b, c, d, e, f = self.transform
        inverse = np.linalg.inv(np.array([[a, b], [d, e]]))
        return (reproject(LONLAT, self.crs, lonlat) - (c, f)) @ inverse.T

    def polygons_lonlat(self, polygons: list[Polygon]) -> list[Polygon]:
        """Los mismos polígonos en lon/lat, con todos los vértices de una vez."""
        rings = [ring for polygon in polygons for ring in polygon]
        if not rings:
            return []
        moved = iter(np.split(self.lonlat(np.concatenate(rings)), np.cumsum([len(r) for r in rings])[:-1]))
        return [[next(moved) for _ in polygon] for polygon in polygons]


class Box(NamedTuple):
    """Una caja en grados."""

    west: float
    south: float
    east: float
    north: float


def lonlat_box(lonlat: Points) -> Box:
    """La caja de unos puntos en lon/lat."""
    (west, south), (east, north) = lonlat.min(axis=0).tolist(), lonlat.max(axis=0).tolist()
    return Box(west, south, east, north)


def footprint(scene: Scene, ground: Ground) -> Box:
    """La caja en lon/lat de las cuatro esquinas de la imagen."""
    w, h = scene.width, scene.height
    return lonlat_box(ground.lonlat(np.array([[0.0, 0.0], [w, 0.0], [w, h], [0.0, h]])))


def bearings(start: Points, end: Points) -> npt.NDArray[np.float64]:
    """El rumbo inicial de cada punto de `start` al suyo de `end` (lon/lat), en grados desde el norte
    geográfico y en sentido horario, sobre la esfera: se aparta del elipsoide menos de 0,2°, y el norte de la
    cuadrícula UTM, hasta ~2° en el borde del huso."""
    lon1, lat1 = np.radians(start).T
    lon2, lat2 = np.radians(end).T
    dlon = lon2 - lon1
    y = np.sin(dlon) * np.cos(lat2)
    x = np.cos(lat1) * np.sin(lat2) - np.sin(lat1) * np.cos(lat2) * np.cos(dlon)
    return np.degrees(np.arctan2(y, x)) % 360


def ground_of(scene: Scene) -> Ground | None:
    """El terreno de la escena, o None sin georreferencia."""
    geo = scene.georeference
    if geo is None:
        return None
    cx, cy = scene.width / 2, scene.height / 2
    lon, lat = reproject(geo.crs, LONLAT, _apply(geo.transform, np.array([[cx, cy]])))[0]
    utm = utm_crs(float(lon), float(lat))
    # Los lados del píxel del centro en la UTM, por diferencias centradas: las columnas de la jacobiana.
    sides = np.array([[cx - 0.5, cy], [cx + 0.5, cy], [cx, cy - 0.5], [cx, cy + 0.5]])
    p = reproject(geo.crs, utm, _apply(geo.transform, sides))
    dx, dy = p[1] - p[0], p[3] - p[2]
    size = (float(np.hypot(*dx)), float(np.hypot(*dy)))
    return Ground(geo.crs, geo.transform, utm, size, float(abs(dx[0] * dy[1] - dx[1] * dy[0])))
