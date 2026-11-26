"""Lo que la aceptación añade a la verdad de EMS de R09 (`r09_ref.py`): lo que queda lejos de EMS, para el
control; un rumbo respecto al norte llevado a la imagen, para el sondeo de R06; y el área quemada en lon/lat
frente a EMS en la UTM local, para una imagen situada en el mapa."""

import functools
import json
import math
from collections.abc import Sequence
from typing import cast

import numpy as np
import shapely
from pyproj import Geod, Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy import ndimage as ndi
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from tests.acceptance import r09_ref
from tests.acceptance.cases import EMS, EMSR900
from wildfire.core.measures.ground import utm_crs

Transform = tuple[float, float, float, float, float, float]

FAR_FROM_EMS_M = 100


@functools.cache
def _areas() -> np.ndarray:
    """Las áreas quemadas y las zonas no analizadas de todo EMSR900, en CRS84. Son unos 340 MB de JSON: se
    leen una vez por sesión."""
    return np.array(
        [
            shape(f["geometry"])
            for product in EMSR900
            for layer in ("observedEventA", "notAnalysedA")
            for path in sorted((EMS / product).glob(f"*_{layer}_v1.json"))
            for f in json.loads(path.read_text(encoding="utf-8"))["features"]
            if f.get("geometry")  # AOI05_GRA_M1 trae áreas quemadas sin geometría
        ],
        dtype=object,
    )


@functools.cache
def far_from_ems(transform: Affine, crs: str, shape_: tuple[int, int]) -> np.ndarray:
    """Los píxeles de la malla a más de 100 m de toda área quemada o zona no analizada de EMSR900, de
    cualquier producto y fecha, rasterizadas con `all_touched`. El área quemada solo crece, así que el
    fuego de ahí no es de este incendio. Es `comun.fuera_de_ems` de R05, salvo que R05 cuenta 5 px, 100 m a
    20 m/px: aquí son 100 m también a 60 m/px. Una vez por malla."""
    to_grid = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    areas = shapely.transform(_areas(), lambda xy: np.column_stack(to_grid.transform(xy[:, 0], xy[:, 1])))
    raster = rasterize(list(areas), shape_, transform=transform, all_touched=True, dtype="uint8")
    assert raster is not None
    sides_m = (math.hypot(transform.b, transform.e), math.hypot(transform.a, transform.d))  # (alto, ancho)
    return cast(np.ndarray, ndi.distance_transform_edt(raster == 0, sampling=sides_m)) > FAR_FROM_EMS_M


def image_bearing(transform: Affine, crs: str, at_px: tuple[float, float], true_deg: float) -> float:
    """Un rumbo respecto al norte verdadero, llevado a la imagen (0 = arriba, sentido horario) en el punto
    `at_px` (x, y): cuenta el giro de la malla respecto a los meridianos (la convergencia de la UTM) y su
    estiramiento."""
    lon, lat = Transformer.from_crs(crs, "OGC:CRS84", always_xy=True).transform(*(transform @ at_px))
    lon2, lat2, _ = Geod(ellps="WGS84").fwd(lon, lat, true_deg, 1000.0)
    x, y = ~transform @ Transformer.from_crs("OGC:CRS84", crs, always_xy=True).transform(lon2, lat2)
    return math.degrees(math.atan2(x - at_px[0], at_px[1] - y)) % 360


def angle_gap(a: float, b: float) -> float:
    """La diferencia entre dos rumbos, en grados (0–180)."""
    return abs((a - b + 180) % 360 - 180)


def _apply(
    transform: Transform | Affine, cols: np.ndarray, rows: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    a, b, c, d, e, f = tuple(transform)[:6]
    return a * cols + b * rows + c, d * cols + e * rows + f


def pixel_grid_in_utm(crs: str, transform: Transform, width: int, height: int) -> tuple[Affine, str]:
    """La rejilla de la imagen en la UTM local de su centro: la afín de sus píxeles a esa UTM, exacta en el
    píxel del centro. Todos los píxeles miden como él, como en la ficha."""
    u, v = width / 2, height / 2
    cols, rows = np.array([u, u + 1, u]), np.array([v, v, v + 1])
    x, y = _apply(transform, cols, rows)
    lon, lat = Transformer.from_crs(crs, "OGC:CRS84", always_xy=True).transform(x[0], y[0])
    utm = utm_crs(lon, lat)
    xu, yu = (np.asarray(w) for w in Transformer.from_crs(crs, utm, always_xy=True).transform(x, y))
    (a, d), (b, e) = (xu[1] - xu[0], yu[1] - yu[0]), (xu[2] - xu[0], yu[2] - yu[0])
    return Affine(a, b, xu[0] - a * u - b * v, d, e, yu[0] - d * u - e * v), utm


def burned_area_in_utm(
    burned: Sequence[BaseGeometry], valid: np.ndarray, crs: str, transform: Transform, products: Sequence[str]
) -> dict[str, float]:
    """El área quemada (polígonos en lon/lat) frente a EMS, con las métricas de R09 en la UTM local y en
    hectáreas.

    La malla es la rejilla de la imagen llevada a la UTM local (`pixel_grid_in_utm`) y recortada a la caja del
    AOI de EMS: R09 agrega EMS al píxel de la imagen, y así lo sigue haciendo con la imagen situada por su
    georreferencia (`crs` y `transform`, la del análisis). `valid`, lo válido de la imagen en su rejilla, se
    lleva a la malla por el centro de cada celda. Sin solape con el AOI, las métricas de R09 sin dominio (IoU
    NaN)."""
    height, width = valid.shape
    grid, utm = pixel_grid_in_utm(crs, transform, width, height)
    to_utm = Transformer.from_crs("OGC:CRS84", utm, always_xy=True)

    def project(geometries: Sequence[BaseGeometry]) -> list[BaseGeometry]:
        move = lambda xy: np.column_stack(to_utm.transform(xy[:, 0], xy[:, 1]))  # noqa: E731
        return [shapely.transform(g, move) for g in geometries]

    aoi = shapely.union_all(
        project([g for p in products for g in r09_ref.ems_layer(p, "areaOfInterestA")[0]])
    )
    inverse = ~grid
    c0, r0, c1, r1 = shapely.transform(
        aoi, lambda xy: np.column_stack(_apply(inverse, xy[:, 0], xy[:, 1]))
    ).bounds
    c0, r0 = max(0, math.floor(c0)), max(0, math.floor(r0))
    c1, r1 = min(width, math.ceil(c1)), min(height, math.ceil(r1))
    shape_ = (max(0, r1 - r0), max(0, c1 - c0))
    window = grid @ Affine.translation(c0, r0)
    if not all(shape_):
        empty = np.zeros((1, 1), bool)
        truth = r09_ref.ems_ground_truth_on((window, utm, (1, 1)), list(products), empty)
        return r09_ref.burned_area_metrics(empty, truth)

    # Lo válido, en el centro de cada celda: de la UTM a la georreferencia de la imagen y a su píxel.
    rows, cols = (i.ravel() + 0.5 for i in np.mgrid[0 : shape_[0], 0 : shape_[1]])
    xs, ys = (
        np.asarray(w)
        for w in Transformer.from_crs(utm, crs, always_xy=True).transform(*_apply(window, cols, rows))
    )
    col, row = (np.floor(w).astype(int) for w in _apply(~Affine(*transform), xs, ys))
    inside = (row >= 0) & (row < height) & (col >= 0) & (col < width)
    valid_cells = np.zeros(row.size, bool)
    valid_cells[inside] = valid[row[inside], col[inside]]

    predicted = np.zeros(shape_, bool)
    if burned:
        raster = rasterize(project(burned), out_shape=shape_, transform=window, dtype="uint8")
        assert raster is not None
        predicted = raster.astype(bool)
    truth = r09_ref.ems_ground_truth_on((window, utm, shape_), list(products), valid_cells.reshape(shape_))
    return r09_ref.burned_area_metrics(predicted, truth)
