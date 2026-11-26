"""El agua permanente de JRC Global Surface Water en la cuadrícula de una escena situada.

La pone el extra de situar en el mapa en la escena (`Scene.permanent_water`) antes de volver a analizar, y el
detector del agua la une a la de la imagen. Así entra el agua que en la imagen no parece agua: el brazo de San
Juan junto a Costa de Madrid, el agua bajo el humo o bajo una nube fina.

- Los datos son los que deja `scripts/descargar_agua.py` en `data/external/agua/<zona>/occurrence.tif`: la
  capa `occurrence` de GSW v1.4, el porcentaje de los meses con agua de 1984 a 2021 (255, sin dato). Después,
  sin conexión. Sirve la primera zona, por nombre, que cubre la imagen entera; una que no se lee se salta.
- Es agua permanente lo que llega al 90 %: en verano los embalses bajan, y con menos entraría la orilla seca.
- Va a la cuadrícula de la escena por el vecino más próximo. El detector del agua la cuenta solo donde hay
  imagen.
- Se le suma el agua a mano de `water_exceptions.geojson`: polígonos en lon/lat, cada uno con su motivo,
  para lo que GSW no da por permanente y hay que enseñar bien (el brazo de San Juan junto a Costa
  de Madrid, de temporada en GSW, que se enseña en la demo). Solo con el agua de GSW de la zona; va en git,
  así que un análisis en directo da lo mismo que el precalculado.

rasterio se importa al usarlo, como en el resto del camino con georreferencia.
"""

from pathlib import Path
from typing import cast

import numpy as np
import numpy.typing as npt

from wildfire.core.measures.ground import Box, footprint, ground_of
from wildfire.core.scene import BoolArray, Georeference, Scene
from wildfire.extras.base import NotApplicable, download_zone

WATER_DIR = Path(__file__).resolve().parents[4] / "data" / "external" / "agua"
OCCURRENCE_FILE = "occurrence.tif"
PERMANENT_PERCENT = 90  # agua al menos el 90 % de los meses de 1984 a 2021
NO_DATA = 255
NO_GEOREFERENCE = "necesita la imagen situada en el mapa"
NO_ZONE = "faltan los datos de la zona"
EXCEPTIONS_FILE = Path(__file__).with_name("water_exceptions.geojson")  # el agua a mano


def permanent_water(
    scene: Scene, folder: Path = WATER_DIR, exceptions: Path = EXCEPTIONS_FILE
) -> BoolArray | NotApplicable:
    """El agua permanente de GSW en la cuadrícula de la escena situada, con el agua a mano de `exceptions`, o
    por qué no la hay: sin la imagen situada, o sin una zona bajada que la cubra entera, con el comando que la
    baja."""
    geo, ground = scene.georeference, ground_of(scene)
    if geo is None or ground is None:
        return NotApplicable(NO_GEOREFERENCE)
    box = footprint(scene, ground)
    shape = (scene.height, scene.width)
    for path in sorted(folder.glob(f"*/{OCCURRENCE_FILE}")):
        found = _on_grid(path, geo, shape, box)
        if found is not None:
            return found | _by_hand(exceptions, geo, shape)
    bbox, zone = download_zone(box)
    return NotApplicable(NO_ZONE, f"uv run scripts/descargar_agua.py --bbox {bbox} --zona {zone}")


def _by_hand(path: Path, geo: Georeference, shape: tuple[int, int]) -> BoolArray:
    """El agua a mano de `path` (GeoJSON en lon/lat) en la cuadrícula: los píxeles con el centro dentro de sus
    polígonos. Vacía sin el archivo."""
    import json

    from rasterio.features import rasterize
    from rasterio.transform import Affine
    from rasterio.warp import transform_geom

    if not path.exists():
        return np.zeros(shape, np.bool_)
    features = json.loads(path.read_text(encoding="utf-8")).get("features", [])
    shapes = [(transform_geom("EPSG:4326", geo.crs, feature["geometry"]), 1) for feature in features]
    if not shapes:
        return np.zeros(shape, np.bool_)
    drawn = cast(
        npt.NDArray[np.uint8],
        rasterize(shapes, out_shape=shape, transform=Affine(*geo.transform), fill=0, dtype="uint8"),
    )
    return cast(BoolArray, drawn > 0)


def _on_grid(path: Path, geo: Georeference, shape: tuple[int, int], box: Box) -> BoolArray | None:
    """El agua permanente de una zona en la cuadrícula, o None si la zona no cubre la imagen o no se lee. Solo
    se lee la ventana de la imagen, con 2 px más por cada lado."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.errors import RasterioError
    from rasterio.transform import Affine
    from rasterio.warp import reproject, transform_bounds
    from rasterio.windows import from_bounds

    height, width = shape
    transform = Affine(*geo.transform)
    corners = np.array([transform @ corner for corner in ((0, 0), (width, 0), (width, height), (0, height))])
    (left, bottom), (right, top) = corners.min(axis=0), corners.max(axis=0)
    try:
        with rasterio.open(path) as source:
            west, south, east, north = transform_bounds(source.crs, "EPSG:4326", *source.bounds)
            if west > box.west or south > box.south or east < box.east or north < box.north:
                return None
            x0, y0, x1, y1 = transform_bounds(geo.crs, source.crs, left, bottom, right, top, densify_pts=21)
            dx, dy = 2 * abs(source.res[0]), 2 * abs(source.res[1])
            near = from_bounds(x0 - dx, y0 - dy, x1 + dx, y1 + dy, transform=source.transform)
            window = near.round_offsets().round_lengths()
            occurrence = source.read(1, window=window, boundless=True, fill_value=NO_DATA)
            source_transform, source_crs = source.window_transform(window), source.crs
    except (OSError, ValueError, RasterioError):  # una copia cortada, sin su georreferencia o sin sus datos
        return None
    permanent = ((occurrence >= PERMANENT_PERCENT) & (occurrence <= 100)).astype(np.uint8)
    out = np.zeros(shape, np.uint8)
    reproject(
        permanent,
        out,
        src_transform=source_transform,
        src_crs=source_crs,
        dst_transform=transform,
        dst_crs=geo.crs,
        resampling=Resampling.nearest,
        num_threads=2,  # 0,38 s con un hilo en Ávila-Madrid (9930 × 6141)
    )
    return cast(BoolArray, out > 0)
