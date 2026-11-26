"""Las ayudas de `ems.py` sin los datos de EMS de data/external/ (como mucho, un EMS sintético): van en las
pruebas rápidas."""

import json
import math

import numpy as np
import pytest
from pyproj import Proj, Transformer
from rasterio.transform import Affine
from shapely.geometry import Polygon, mapping

from tests.acceptance import r09_ref
from tests.acceptance.ems import angle_gap, burned_area_in_utm, image_bearing


@pytest.mark.parametrize("true_deg", [0.0, 90.0, 219.45])
def test_un_rumbo_en_una_imagen_utm_gira_lo_que_la_convergencia_de_proj(true_deg):
    """En la UTM, al oeste de su meridiano central, la cuadrícula gira respecto al norte verdadero."""
    lon, lat = -4.4, 40.4  # la Sierra Oeste, en la zona 30
    x, y = Transformer.from_crs("OGC:CRS84", "EPSG:32630", always_xy=True).transform(lon, lat)
    convergence = Proj("EPSG:32630").get_factors(lon, lat).meridian_convergence

    bearing = image_bearing(Affine(20, 0, x, 0, -20, y), "EPSG:32630", (0.0, 0.0), true_deg)

    assert angle_gap(bearing, true_deg - convergence) < 0.001


def test_la_diferencia_entre_dos_rumbos_da_la_vuelta():
    assert angle_gap(355.0, 5.0) == 10.0
    assert angle_gap(58.7, 40.5) == pytest.approx(18.2)


# --- El área quemada frente a EMS en la UTM local (escenario 2), con un EMS sintético ---

WIDTH, HEIGHT = 100, 80
SQUARE = (20, 20, 60, 60)  # col0, fila0, col1, fila1: 40 × 40 px
AOI = (5, 5, 95, 75)
ALL_VALID = np.ones((HEIGHT, WIDTH), bool)
# Girada 0,2 rad y con píxeles de 20 × 25 m, para que la afín no sea simétrica.
ROTATED_UTM = ("EPSG:32630", (20 * math.cos(0.2), 25 * math.sin(0.2), 400_000.0,
                              20 * math.sin(0.2), -25 * math.cos(0.2), 4_470_000.0))  # fmt: skip
WEB_MERCATOR = ("EPSG:3857", (76.4, 0.0, -490_000.0, 0.0, -76.5, 4_925_000.0))  # como la descarga básica
GEOREFERENCES = pytest.mark.parametrize("georef", [ROTATED_UTM, WEB_MERCATOR], ids=["utm-girada", "3857"])


def box_lonlat(crs: str, transform: tuple, box: tuple[float, float, float, float]) -> Polygon:
    """Una caja de la imagen (col0, fila0, col1, fila1) en lon/lat."""
    a, b, c, d, e, f = transform
    c0, r0, c1, r1 = box
    cols, rows = np.array([c0, c1, c1, c0]), np.array([r0, r0, r1, r1])
    lon, lat = Transformer.from_crs(crs, "OGC:CRS84", always_xy=True).transform(
        a * cols + b * rows + c, d * cols + e * rows + f
    )
    return Polygon(zip(lon, lat, strict=True))


@pytest.fixture
def ems(tmp_path, monkeypatch):
    """Escribe un producto de EMS sintético, con su AOI y su huella en la caja que se le dé, y lo devuelve."""
    monkeypatch.setattr(r09_ref, "EMS", tmp_path)

    def write(burned: Polygon, aoi: Polygon) -> str:
        product = "AOI99_DEL_M0"
        (tmp_path / product).mkdir()
        layers = {
            "observedEventA": [(burned, {})],
            "areaOfInterestA": [(aoi, {})],
            "imageFootprintA": [(aoi, {"obj_type": "Image Footprint"})],
        }
        for layer, features in layers.items():
            collection = {"type": "FeatureCollection", "features": [
                {"type": "Feature", "geometry": mapping(g), "properties": p} for g, p in features
            ]}  # fmt: skip
            (tmp_path / product / f"EMSR999_{product}_{layer}_v1.json").write_text(json.dumps(collection))
        return product

    return write


def pixel_area_m2(crs: str, transform: tuple) -> float:
    """El área de un píxel del centro de la imagen en la UTM 30N."""
    a, b, c, d, e, f = transform
    u, v = WIDTH / 2, HEIGHT / 2
    cols, rows = np.array([u, u + 1, u]), np.array([v, v, v + 1])
    x, y = Transformer.from_crs(crs, "EPSG:32630", always_xy=True).transform(
        a * cols + b * rows + c, d * cols + e * rows + f
    )
    return abs((x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0]))


@GEOREFERENCES
def test_el_mismo_cuadrado_que_ems_da_iou_1_y_su_area_en_hectareas(ems, georef):
    crs, transform = georef
    product = ems(box_lonlat(crs, transform, SQUARE), box_lonlat(crs, transform, AOI))

    m = burned_area_in_utm([box_lonlat(crs, transform, SQUARE)], ALL_VALID, crs, transform, [product])

    assert m["iou"] == 1.0
    assert m["a_ref_ha"] == pytest.approx(40 * 40 * pixel_area_m2(crs, transform) / 1e4)
    assert m["area_err_pct"] == pytest.approx(0.0, abs=1e-9)


@GEOREFERENCES
def test_medio_cuadrado_desplazado_da_un_tercio(ems, georef):
    crs, transform = georef
    product = ems(box_lonlat(crs, transform, SQUARE), box_lonlat(crs, transform, AOI))
    shifted = box_lonlat(crs, transform, (40, 20, 80, 60))  # 20 px a la derecha en la imagen

    m = burned_area_in_utm([shifted], ALL_VALID, crs, transform, [product])

    assert m["iou"] == pytest.approx(1 / 3)


@GEOREFERENCES
def test_lo_que_no_es_valido_en_la_imagen_queda_fuera_del_dominio(ems, georef):
    """La mitad izquierda de la imagen sin dato: con la imagen girada, la máscara se lleva bien a la malla."""
    crs, transform = georef
    product = ems(box_lonlat(crs, transform, SQUARE), box_lonlat(crs, transform, AOI))
    valid = ALL_VALID.copy()
    valid[:, :40] = False

    m = burned_area_in_utm([box_lonlat(crs, transform, SQUARE)], valid, crs, transform, [product])

    assert m["iou"] == 1.0
    assert m["a_ref_ha"] == pytest.approx(20 * 40 * pixel_area_m2(crs, transform) / 1e4)


def test_sin_solape_con_el_aoi_no_hay_metricas(ems):
    crs, transform = ROTATED_UTM
    elsewhere = box_lonlat(crs, transform, (1000, 1000, 1040, 1040))  # fuera de la imagen
    product = ems(elsewhere, elsewhere)

    m = burned_area_in_utm([box_lonlat(crs, transform, SQUARE)], ALL_VALID, crs, transform, [product])

    assert math.isnan(m["iou"]) and m["a_ref_ha"] == 0.0
