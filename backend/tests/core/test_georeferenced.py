"""Núcleo con georreferencia: hectáreas y metros en la UTM local, contornos y centros en lon/lat (ADR 0009).

El oráculo de las coordenadas es pyproj, independiente del camino de la aplicación (rasterio).
"""

from dataclasses import replace

import numpy as np
import pytest

from tests.helpers import make_scene
from wildfire.core.analysis import NO_SCALE_WARNING, analyze, input_quality
from wildfire.core.detectors import LEVEL_CODES, Detection
from wildfire.core.measures import measure
from wildfire.core.models import Analysis, ImageRef, Images
from wildfire.core.scene import Georeference, Scene
from wildfire.core.timing import Stopwatch

HIGH = LEVEL_CODES["high"]

# La rejilla de 20 m de la escena del 24 jul (EPSG:32630), con su esquina.
UTM = "EPSG:32630"
UTM_20M = (20.0, 0.0, 333900.0, 0.0, -20.0, 4496200.0)


def detection(level: np.ndarray) -> Detection:
    return Detection(mask=level > 0, level=level.astype(np.uint8), method="prueba")


def square(n: int, size: int) -> np.ndarray:
    """Un cuadrado de `size` px centrado en una imagen de n × n."""
    a = np.zeros((n, n), np.uint8)
    o = (n - size) // 2
    a[o : o + size, o : o + size] = HIGH
    return a


def georeferenced(
    n: int, crs: str, transform, scale_m: float | None = None, registration: Georeference | None = None
) -> Scene:
    """Una escena de n × n con georreferencia: del archivo, o la del registro que se dé."""
    scene = make_scene({"B12": np.zeros((n, n))}, scale_m=scale_m)
    return replace(scene, georeference=registration or Georeference(crs, transform, "file"))


def analyzed(scene: Scene) -> Analysis:
    images = Images(
        true_color=ImageRef(path="true_color.png", width=scene.width, height=scene.height),
        swir=ImageRef(path="swir.png", width=scene.width, height=scene.height),
    )
    return analyze(scene, analysis_id="0" * 16, images=images, stopwatch=Stopwatch(), detectors=())


def test_un_cuadrado_de_1000_m_en_utm_de_20_m_da_100_ha_con_su_horquilla():
    m = measure(detection(square(100, 50)), georeferenced(100, UTM, UTM_20M)).measures
    assert m.area.unit == "ha" and m.area.value == pytest.approx(100)
    # La horquilla mueve el borde 1 px: de 48 × 48 a 52 × 52 px de 400 m².
    assert m.area.range == pytest.approx((92.16, 108.16))
    # 4000 m menos las cuatro esquinas, que el contorno corta medio píxel en diagonal (20 − 10·√2 m cada una).
    assert m.perimeter.unit == "m" and m.perimeter.value == pytest.approx(4000 - 4 * (20 - 10 * np.sqrt(2)))


def oracle_lonlat(crs: str, transform, xy: np.ndarray) -> np.ndarray:
    """Píxeles continuos → lon/lat con la afín escrita aquí y pyproj."""
    from pyproj import Transformer

    a, b, c, d, e, f = transform
    x, y = a * xy[:, 0] + b * xy[:, 1] + c, d * xy[:, 0] + e * xy[:, 1] + f
    lon, lat = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform(x, y)
    return np.column_stack([lon, lat])


def test_en_utm_los_contornos_y_los_centros_caen_en_su_lon_lat():
    measured = measure(detection(square(100, 50)), georeferenced(100, UTM, UTM_20M))
    (pixel,) = measured.contours.pixel.features
    assert measured.contours.lonlat is not None
    (lonlat,) = measured.contours.lonlat.features
    assert lonlat.properties == pixel.properties
    ring_px = np.array(pixel.geometry.coordinates[0][0])
    ring = np.array(lonlat.geometry.coordinates[0][0])
    assert ring == pytest.approx(oracle_lonlat(UTM, UTM_20M, ring_px), abs=1e-6)  # ~0,1 m
    # El centro del cuadrado (filas y columnas 25..74) es la esquina de píxel (50, 50): (334900, 4495200).
    (component,) = measured.measures.components
    assert component.centroid_lonlat == pytest.approx(
        tuple(oracle_lonlat(UTM, UTM_20M, np.array([[50, 50]]))[0])
    )
    assert component.centroid_lonlat == pytest.approx((-4.951, 40.591), abs=1e-3)  # la Sierra Oeste


# El píxel de la analítica del 24 jul (EPSG:4326, ~68,56 × 68,37 m) y el de la básica (EPSG:3857, zoom 11),
# con la esquina cerca de Madrid.
DEGREES_4326 = (0.0008074951171875004, 0.0, -4.5, 0.0, -0.0006158532041406515, 40.4)
METERS_3857 = (76.43702828517625, 0.0, -500000.0, 0.0, -76.43702828517625, 4925000.0)


def geodesic_area_ha(crs: str, transform, x0: float, y0: float, x1: float, y1: float) -> float:
    """El área sobre el elipsoide del rectángulo de píxeles [x0, x1] × [y0, y1]."""
    from pyproj import Geod

    corners = oracle_lonlat(crs, transform, np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]))
    area, _ = Geod(ellps="WGS84").polygon_area_perimeter(corners[:, 0], corners[:, 1])
    return abs(area) / 1e4


@pytest.mark.parametrize(("crs", "transform"), [("EPSG:4326", DEGREES_4326), ("EPSG:3857", METERS_3857)])
def test_en_4326_y_3857_los_contornos_y_los_centros_tambien_caen_en_su_lon_lat(crs, transform):
    measured = measure(detection(square(100, 50)), georeferenced(100, crs, transform))
    assert measured.contours.lonlat is not None
    ring_px = np.array(measured.contours.pixel.features[0].geometry.coordinates[0][0])
    ring = np.array(measured.contours.lonlat.features[0].geometry.coordinates[0][0])
    assert ring == pytest.approx(oracle_lonlat(crs, transform, ring_px), abs=1e-6)
    (component,) = measured.measures.components
    center = oracle_lonlat(crs, transform, np.array([[50, 50]]))[0]
    assert component.centroid_lonlat == pytest.approx(tuple(center))
    if crs == "EPSG:4326":  # en grados, el lon/lat es la propia afín
        a, _, c, _, e, f = transform
        assert component.centroid_lonlat == pytest.approx((c + 50 * a, f + 50 * e))


@pytest.mark.parametrize(
    ("crs", "transform", "inflated_ha"),
    [("EPSG:4326", DEGREES_4326, None), ("EPSG:3857", METERS_3857, (50 * 76.43702828517625) ** 2 / 1e4)],
)
def test_en_4326_y_3857_el_area_se_mide_en_la_utm_local(crs, transform, inflated_ha):
    m = measure(detection(square(100, 50)), georeferenced(100, crs, transform)).measures
    assert m.area.unit == "ha"
    # La UTM y el elipsoide difieren un 0,04 % aquí (el factor de escala de la UTM, a 1,5° del meridiano).
    assert m.area.value == pytest.approx(geodesic_area_ha(crs, transform, 25, 25, 75, 75), rel=1e-3)
    if inflated_ha is not None:
        assert inflated_ha / m.area.value == pytest.approx(1.72, abs=0.01)  # lo que daría medir en 3857


def test_la_escala_sale_de_la_georreferencia_aunque_se_declare_otra():
    plain = analyzed(georeferenced(100, UTM, UTM_20M))
    assert (plain.scale_m, plain.assumed_scale_m) == (20, None)
    assert NO_SCALE_WARNING not in plain.warnings
    assert (plain.input_quality.scale.status, plain.input_quality.scale.value) == ("known", "20 m/px")
    close = analyzed(georeferenced(100, UTM, UTM_20M, scale_m=20.9))  # 4,5 %: cuadra
    assert close.scale_m == 20 and not close.warnings
    far = analyzed(georeferenced(100, UTM, UTM_20M, scale_m=22))  # 10 %: gana la georreferencia, con aviso
    assert far.scale_m == 20
    assert far.warnings == [
        "La escala declarada (22 m/px) no cuadra con la de la georreferencia (20 m/px): "
        "se usa la de la georreferencia."
    ]


def test_la_ficha_saca_la_escala_de_la_georreferencia_sin_pasar_por_el_analisis():
    quality = input_quality(georeferenced(100, UTM, UTM_20M, scale_m=25))  # el triaje la llama así
    assert (quality.scale.status, quality.scale.value) == ("known", "20 m/px")


def test_en_4326_la_escala_es_la_media_de_los_lados_del_pixel_del_centro():
    from pyproj import Geod

    corners = oracle_lonlat(
        "EPSG:4326", DEGREES_4326, np.array([[49.5, 50], [50.5, 50], [50, 49.5], [50, 50.5]])
    )
    geod = Geod(ellps="WGS84")
    width = geod.inv(*corners[0], *corners[1])[2]
    height = geod.inv(*corners[2], *corners[3])[2]
    assert (width, height) == pytest.approx((68.6, 68.4), abs=0.1)  # no es cuadrado
    analysis = analyzed(georeferenced(100, "EPSG:4326", DEGREES_4326))
    assert analysis.scale_m == pytest.approx((width + height) / 2, rel=1e-3)


def test_la_ficha_y_la_georreferencia_del_analisis_dicen_que_sale_del_archivo():
    analysis = analyzed(georeferenced(100, UTM, UTM_20M))
    item = analysis.input_quality.georeference
    assert (item.status, item.value) == ("known", "EPSG:32630, del archivo")
    geo = analysis.georeference
    assert geo is not None
    assert (geo.source, geo.crs, geo.transform) == ("file", UTM, UTM_20M)
    assert (geo.residual_m, geo.inliers, geo.reference_scene) == (None, None, None)
    expected = oracle_lonlat(UTM, UTM_20M, np.array([[0, 0], [100, 0], [100, 100], [0, 100]]))
    assert np.array(geo.corners_lonlat) == pytest.approx(expected, abs=1e-9)


def test_sin_georreferencia_todo_sigue_como_en_el_escenario_1():
    analysis = analyzed(make_scene({"B12": np.zeros((10, 10))}, scale_m=20))
    assert analysis.georeference is None
    assert analysis.input_quality.georeference.status == "missing"
    assert analysis.scale_m == 20


@pytest.mark.parametrize(("residual_m", "warns"), [(12.4, False), (75.0, True)])
def test_la_ficha_del_registro_es_aproximada_y_avisa_si_el_residuo_pasa_de_un_pixel(residual_m, warns):
    # El ajuste puede salir en 3857 aunque la imagen no venga de ahí: la ficha no lo presenta como su CRS.
    fit = Georeference("EPSG:3857", METERS_3857, "registration", residual_m, 40, "Sierra Oeste 16 jul")
    analysis = analyzed(georeferenced(100, "EPSG:3857", METERS_3857, registration=fit))
    item = analysis.input_quality.georeference
    expected = f"registro contra Sierra Oeste 16 jul, residuo {round(residual_m)} m, 40 inliers"
    assert (item.status, item.value) == ("approximate", expected)
    assert "EPSG" not in (item.value or "") + (item.note or "")
    assert analysis.input_quality.scale.status == "approximate"
    geo = analysis.georeference
    assert geo is not None
    assert (geo.source, geo.residual_m, geo.inliers) == ("registration", residual_m, 40)
    # Un píxel mide ~58 m sobre el terreno en esta rejilla de 3857: solo 75 m pasa de un píxel.
    assert any("residuo" in w for w in analysis.warnings) is warns
