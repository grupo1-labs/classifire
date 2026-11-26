"""API: las imágenes para el mapa (extra `map_images`), en EPSG:3857 y con sus esquinas en lon/lat."""

import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from tests.helpers import png_pair
from tests.inputs.test_geotiff_pair import geotiff
from wildfire.api import create_app

# 60 × 40 px de 20 m en la UTM 30N, cerca de Madrid. Mitad izquierda roja y derecha azul en la True
# Color; en la SWIR, al revés.
H, W = 40, 60
TRUE_COLOR = np.zeros((H, W, 3), np.uint8)
TRUE_COLOR[:, : W // 2] = (200, 30, 30)
TRUE_COLOR[:, W // 2 :] = (30, 30, 200)
SWIR = TRUE_COLOR[:, ::-1].copy()


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(results_dir=tmp_path))


def map_images_extra(analysis: dict) -> dict:
    return next(e for e in analysis["extras"] if e["name"] == "map_images")


def post_geotiff(client) -> dict:
    files = {
        "true_color": ("tc.tif", geotiff(TRUE_COLOR), "image/tiff"),
        "swir": ("sw.tif", geotiff(SWIR), "image/tiff"),
    }
    r = client.post("/api/analyses", files=files)
    assert r.status_code == 200, r.text
    return client.get(f"/api/analyses/{r.json()['id']}").json()


def fetch_image(client, analysis_id: str, path: str) -> np.ndarray:
    r = client.get(f"/api/analyses/{analysis_id}/{path}")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(r.content)) as image:
        return np.asarray(image.convert("RGBA"))


def test_con_georreferencia_deja_las_dos_imagenes_en_3857_con_sus_esquinas_y_se_sirven(client):
    analysis = post_geotiff(client)
    extra = map_images_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("done", None)
    images = analysis["map_images"]
    footprint = np.array(analysis["georeference"]["corners_lonlat"])
    for role, source in (("true_color", TRUE_COLOR), ("swir", SWIR)):
        image = images[role]
        (west, north), (east, north2), (east2, south), (west2, south2) = image["corners_lonlat"]
        # En EPSG:3857 la imagen es un rectángulo en lon/lat: la fuente `image` de MapLibre es exacta.
        assert (west, east, north, south) == (west2, east2, north2, south2)
        # Cubre la huella (salvo redondeo), con como mucho un píxel de margen (20 m ≈ 0,0003°).
        eps = 1e-9
        assert west <= footprint[:, 0].min() + eps and east >= footprint[:, 0].max() - eps
        assert south <= footprint[:, 1].min() + eps and north >= footprint[:, 1].max() - eps
        assert footprint[:, 0].min() - west < 3e-4 and east - footprint[:, 0].max() < 3e-4
        assert footprint[:, 1].min() - south < 3e-4 and north - footprint[:, 1].max() < 3e-4
        pixels = fetch_image(client, analysis["id"], image["path"])
        h, w = pixels.shape[:2]
        # Los colores siguen en su sitio: el cuarto izquierdo, como la izquierda de la imagen (el visor
        # enseña el TIFF en JPEG, así que con algo de margen).
        for x, source_x in ((w // 4, W // 4), (3 * w // 4, 3 * W // 4)):
            got = pixels[h // 2, x, :3].astype(int)
            np.testing.assert_allclose(got, source[H // 2, source_x], atol=12)
        assert pixels[h // 2, w // 2, 3] == 255
    assert images["true_color"]["path"] != images["swir"]["path"]


def test_fuera_de_la_imagen_es_transparente(client):
    # La UTM, girada respecto a 3857: las esquinas del rectángulo quedan sin imagen.
    analysis = post_geotiff(client)
    pixels = fetch_image(client, analysis["id"], analysis["map_images"]["true_color"]["path"])
    alpha = pixels[..., 3]
    assert set(np.unique(alpha)) <= {0, 255}  # el alfa va sin pérdidas
    assert (alpha == 0).any()


def test_sin_georreferencia_no_aplica(client):
    tc, sw = png_pair()
    files = {"true_color": ("tc.png", tc, "image/png"), "swir": ("sw.png", sw, "image/png")}
    analysis = client.post("/api/analyses", files=files).json()
    extra = map_images_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("not_applicable", "necesita georreferencia")
    assert analysis["map_images"] is None
