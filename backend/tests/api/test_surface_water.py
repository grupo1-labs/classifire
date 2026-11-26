"""El agua permanente de JRC Global Surface Water en la cuadrícula de una escena situada,
con un ráster de GSW de mentira con zonas en píxeles conocidos."""

import json
import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine

from tests.helpers import make_scene
from tests.inputs.test_bands import UTM, UTM_20M
from wildfire.core.measures.ground import LONLAT, reproject
from wildfire.core.scene import Georeference, Scene
from wildfire.extras.base import NotApplicable
from wildfire.extras.surface_water import permanent_water

# 80 × 60 px de 20 m en la UTM 30N (la afín de `UTM_20M`).
H, W = 60, 80
X0, Y0 = UTM_20M[2], UTM_20M[5]
PERMANENT = (np.s_[2:8, 20:40], np.s_[48:52, 20:30])  # agua el 95 % y el 100 % del tiempo
SEASONAL = np.s_[2:8, 50:58]  # agua el 60 % del tiempo: no es permanente
NO_DATA = np.s_[30:35, 30:35]  # 255, sin dato
MARGIN = 5  # px de GSW alrededor de la imagen
COMMAND = r"uv run scripts/descargar_agua\.py --bbox \S+ \S+ \S+ \S+ --zona zona-\d+\.\d\dN-\d+\.\d\dO"


def situated() -> Scene:
    scene = make_scene({"B8A": np.full((H, W), 0.3), "B12": np.full((H, W), 0.1)}, scale_m=20)
    return replace(scene, georeference=Georeference(crs=UTM, transform=UTM_20M, source="file"))


def write(path: Path, occurrence: np.ndarray, transform: Affine, crs: str = UTM) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = {"driver": "GTiff", "dtype": "uint8", "count": 1, "nodata": 255, "crs": crs}
    height, width = occurrence.shape
    with rasterio.open(path, "w", width=width, height=height, transform=transform, **profile) as f:
        f.write(occurrence, 1)


def write_zone(folder: Path, name: str = "prueba", columns: int | None = None) -> None:
    """Una zona como la que deja `scripts/descargar_agua.py`, en la misma cuadrícula que la imagen y 5 px más
    por cada lado; con `columns`, solo esas columnas."""
    occurrence = np.zeros((H + 2 * MARGIN, W + 2 * MARGIN), np.uint8)
    inner = occurrence[MARGIN:-MARGIN, MARGIN:-MARGIN]
    inner[PERMANENT[0]], inner[PERMANENT[1]], inner[SEASONAL], inner[NO_DATA] = 95, 100, 60, 255
    transform = Affine(20.0, 0.0, X0 - 20 * MARGIN, 0.0, -20.0, Y0 + 20 * MARGIN)
    write(folder / name / "occurrence.tif", occurrence[:, :columns], transform)


def expected() -> np.ndarray:
    mask = np.zeros((H, W), bool)
    for block in PERMANENT:
        mask[block] = True
    return mask


def test_el_agua_permanente_es_lo_que_tiene_agua_el_90_por_ciento_del_tiempo_o_mas(tmp_path):
    write_zone(tmp_path)
    found = permanent_water(situated(), tmp_path)
    assert isinstance(found, np.ndarray)
    assert np.array_equal(found, expected())


def test_de_un_raster_en_lon_lat_como_los_de_gsw_pasa_a_la_cuadricula_por_el_vecino_mas_proximo(tmp_path):
    # GSW va en lon/lat, a 0,00025°. Aquí, 0,0001° (unos 8 × 11 m): un bloque del 95 % que cubre de la columna
    # 20 a la 40 y de la fila 10 a la 30, en una zona que cubre la imagen con margen.
    corners = reproject(UTM, LONLAT, np.array([[X0 - 200, Y0 + 200], [X0 + 20 * W + 200, Y0 - 20 * H - 200]]))
    (west, north), (east, south) = corners
    step = 0.0001
    occurrence = np.zeros((round((north - south) / step), round((east - west) / step)), np.uint8)
    (bw, bn), (be, bs) = reproject(UTM, LONLAT, np.array([[X0 + 400, Y0 - 200], [X0 + 800, Y0 - 600]]))
    rows = slice(round((north - bn) / step), round((north - bs) / step))
    cols = slice(round((bw - west) / step), round((be - west) / step))
    occurrence[rows, cols] = 95
    write(tmp_path / "lonlat" / "occurrence.tif", occurrence, Affine(step, 0, west, 0, -step, north), LONLAT)
    found = permanent_water(situated(), tmp_path)
    assert isinstance(found, np.ndarray)
    # El centro del bloque sale; su borde, a un píxel; lo de fuera, no. La cuadrícula UTM va girada ~1°
    # respecto a la de lon/lat.
    assert found[12:28, 22:38].all()
    assert not found[:8].any() and not found[32:].any()
    assert not found[:, :18].any() and not found[:, 42:].any()


def test_sin_la_imagen_situada_no_hay_agua_permanente(tmp_path):
    write_zone(tmp_path)
    scene = make_scene({"B8A": np.full((H, W), 0.3), "B12": np.full((H, W), 0.1)})
    assert permanent_water(scene, tmp_path) == NotApplicable("necesita la imagen situada en el mapa")


# Sin zona, o con una a la que le faltan las 5 últimas columnas de la imagen.
@pytest.mark.parametrize("columns", [None, W])
def test_sin_una_zona_que_cubra_la_imagen_entera_lo_dice_con_el_comando_que_la_baja(tmp_path, columns):
    if columns is not None:
        write_zone(tmp_path, columns=columns)
    found = permanent_water(situated(), tmp_path)
    assert isinstance(found, NotApplicable)
    assert re.fullmatch(f"faltan los datos de la zona\\. Para arreglarlo: {COMMAND}", found.text), found.text


def test_una_zona_que_no_se_lee_se_salta(tmp_path):
    write_zone(tmp_path, name="b-buena")
    cut = tmp_path / "a-cortada" / "occurrence.tif"
    cut.parent.mkdir()
    cut.write_bytes((tmp_path / "b-buena" / "occurrence.tif").read_bytes()[:300])
    found = permanent_water(situated(), tmp_path)
    assert isinstance(found, np.ndarray) and np.array_equal(found, expected())


def write_exceptions(path: Path, rows: slice, cols: slice) -> Path:
    """Un polígono a mano, en lon/lat, que cubre esas filas y columnas de la imagen."""
    x0, x1 = X0 + 20 * cols.start, X0 + 20 * cols.stop
    y0, y1 = Y0 - 20 * rows.start, Y0 - 20 * rows.stop
    ring = reproject(UTM, LONLAT, np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]))
    feature = {
        "type": "Feature",
        "properties": {"motivo": "prueba"},
        "geometry": {"type": "Polygon", "coordinates": [ring.tolist()]},
    }
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [feature]}))
    return path


def test_el_agua_a_mano_se_suma_a_la_de_gsw(tmp_path):
    """El brazo de Costa de Madrid, de temporada en GSW: se corrige a mano para la demo."""
    write_zone(tmp_path)
    exceptions = write_exceptions(tmp_path / "a-mano.geojson", slice(40, 46), slice(60, 70))
    found = permanent_water(situated(), tmp_path, exceptions)
    assert isinstance(found, np.ndarray)
    hand = np.zeros((H, W), bool)
    hand[40:46, 60:70] = True
    assert np.array_equal(found, expected() | hand)


def test_sin_el_agua_de_gsw_de_la_zona_el_agua_a_mano_no_basta(tmp_path):
    exceptions = write_exceptions(tmp_path / "a-mano.geojson", slice(40, 46), slice(60, 70))
    assert isinstance(permanent_water(situated(), tmp_path, exceptions), NotApplicable)


def test_el_agua_a_mano_del_repositorio_es_un_geojson_en_lon_lat():
    from wildfire.extras.surface_water import EXCEPTIONS_FILE

    data = json.loads(EXCEPTIONS_FILE.read_text())
    assert data["type"] == "FeatureCollection" and data["features"]
    for feature in data["features"]:
        assert feature["geometry"]["type"] in ("Polygon", "MultiPolygon") and feature["properties"]["motivo"]
