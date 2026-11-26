"""Imágenes para el mapa (extra `map_images`): la True Color y la SWIR reproyectadas a EPSG:3857, con sus
esquinas en lon/lat.

En 3857 la imagen es un rectángulo con los lados en meridianos y paralelos, así que la fuente `image` de
MapLibre, que estira la imagen entre sus cuatro esquinas, la coloca exacta. Fuera de la imagen, el WebP
es transparente.

rasterio se importa al usarlo: el camino del escenario 1 no paga su carga.
"""

import io
import math
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt
from PIL import Image

from wildfire.core.measures.ground import LONLAT, reproject
from wildfire.core.models import Analysis, MapImage, MapImages
from wildfire.core.scene import Georeference, OriginalImage, Scene
from wildfire.extras.base import Applied, ExtraContext, NotApplicable, Requirements

if TYPE_CHECKING:
    from rasterio.transform import Affine

MERCATOR = "EPSG:3857"
# WebP con pérdidas y alfa: con la analítica del 24 jul, 2,7 MB y 0,4 s por imagen; en PNG, 24 MB y 0,8 s.
FILES = {"true_color": "map_true_color.webp", "swir": "map_swir.webp"}
WEBP_QUALITY = 85
# Puntos por lado al buscar la caja en 3857: con la imagen girada o una proyección curva, las esquinas solas
# pueden dejar fuera un trozo del borde.
EDGE_POINTS = 32


class MapImagesExtra:
    name = "map_images"
    requirements = Requirements(georeference=True)
    budget_s: float | None = None

    def check(self, scene: Scene) -> NotApplicable | None:
        return None

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied | NotApplicable:
        geo = scene.georeference
        if geo is None:  # lo comprueba `check_extra`; aquí, para el tipo
            return NotApplicable("necesita georreferencia")
        grid = (scene.width, scene.height)
        images = MapImages(
            true_color=_write_map_image(scene.true_color, geo, grid, context.folder / FILES["true_color"]),
            swir=_write_map_image(scene.swir, geo, grid, context.folder / FILES["swir"]),
        )
        return Applied(analysis.model_copy(update={"map_images": images}))


def _write_map_image(
    original: OriginalImage, geo: Georeference, grid: tuple[int, int], path: Path
) -> MapImage:
    """Reproyecta la imagen del visor a 3857, la escribe en `path` y da sus esquinas en lon/lat."""
    with Image.open(io.BytesIO(original.data)) as decoded:
        rgb = np.asarray(decoded.convert("RGB"))
    return write_map_image(rgb, None, geo, grid, path)


def write_map_image(
    rgb: npt.NDArray[np.uint8],
    shown: npt.NDArray[np.bool_] | None,
    geo: Georeference,
    grid: tuple[int, int],
    path: Path,
) -> MapImage:
    """Reproyecta una imagen (alto, ancho, 3) que cubre la cuadrícula `grid` (ancho, alto) a 3857, la escribe
    en `path` y da sus esquinas en lon/lat. `shown`: lo que se ve, de su tamaño; None, toda. El resto queda
    transparente."""
    from rasterio.transform import Affine
    from rasterio.warp import Resampling
    from rasterio.warp import reproject as warp  # pyright: ignore[reportUnknownVariableType]

    h, w = rgb.shape[:2]
    # La afín es de la cuadrícula; la imagen del visor puede tener otro tamaño (se estira igual).
    src_transform = Affine(*geo.transform) @ Affine.scale(grid[0] / w, grid[1] / h)
    dst_transform, width, height = _mercator_grid(src_transform, geo.crs, w, h)

    # El cuarto canal, opaco en lo que se ve: lo que queda a 0 tras reproyectar está fuera de la imagen.
    alpha = np.full((h, w), 255, np.uint8) if shown is None else np.where(shown, 255, 0).astype(np.uint8)
    source = np.concatenate([rgb, alpha[..., None]], axis=2).transpose(2, 0, 1)
    out: npt.NDArray[np.uint8] = np.zeros((4, height, width), np.uint8)
    warp(
        source=np.ascontiguousarray(source),
        destination=out,
        src_transform=src_transform,
        src_crs=geo.crs,
        dst_transform=dst_transform,
        dst_crs=MERCATOR,
        resampling=Resampling.nearest,
    )
    Image.fromarray(out.transpose(1, 2, 0), mode="RGBA").save(path, quality=WEBP_QUALITY, method=0)

    res, west, north = dst_transform.a, dst_transform.c, dst_transform.f
    (west_lon, north_lat), (east_lon, south_lat) = reproject(
        MERCATOR, LONLAT, np.array([[west, north], [west + width * res, north - height * res]])
    ).tolist()
    corners = ((west_lon, north_lat), (east_lon, north_lat), (east_lon, south_lat), (west_lon, south_lat))
    return MapImage(path=path.name, corners_lonlat=corners)


def _mercator_grid(transform: "Affine", crs: str, w: int, h: int) -> "tuple[Affine, int, int]":
    """La cuadrícula de destino en 3857: su afín, su ancho y su alto. Cubre la caja de la imagen con píxeles
    cuadrados del área del píxel del centro, para no perder ni inventar detalle."""
    from rasterio.transform import Affine

    s = np.linspace(0, 1, EDGE_POINTS)
    cx, cy = w / 2, h / 2
    points = np.concatenate(
        [
            np.column_stack([s * w, np.zeros_like(s)]),
            np.column_stack([np.full_like(s, w), s * h]),
            np.column_stack([s * w, np.full_like(s, h)]),
            np.column_stack([np.zeros_like(s), s * h]),
            [[cx, cy], [cx + 1, cy], [cx, cy + 1]],  # el píxel del centro y sus dos lados
        ]
    )
    t = transform
    moved = reproject(
        crs,
        MERCATOR,
        np.column_stack(
            [t.a * points[:, 0] + t.b * points[:, 1] + t.c, t.d * points[:, 0] + t.e * points[:, 1] + t.f]
        ),
    )
    box, (o, x, y) = moved[:-3], moved[-3:]
    dx, dy = x - o, y - o
    res = math.sqrt(abs(float(dx[0] * dy[1] - dx[1] * dy[0])))
    west, north = float(box[:, 0].min()), float(box[:, 1].max())
    width = max(1, math.ceil((float(box[:, 0].max()) - west) / res))
    height = max(1, math.ceil((north - float(box[:, 1].min())) / res))
    return Affine(res, 0, west, 0, -res, north), width, height
