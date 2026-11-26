"""Seam de la API: la web consulta `analysis.json` cada segundo mientras llegan los extras.
Con Ávila-Madrid situada en el mapa pesa 22,5 MB: con su ETag, una consulta sin cambios responde 304 sin
cuerpo, y la web no lo vuelve a bajar ni a leer."""

import pytest
from fastapi.testclient import TestClient

from tests.helpers import png_pair
from wildfire.api import create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(results_dir=tmp_path))


def analysis_url(client) -> str:
    tc, sw = png_pair()
    files = {"true_color": ("tc.png", tc, "image/png"), "swir": ("sw.png", sw, "image/png")}
    r = client.post("/api/analyses", files=files)
    assert r.status_code == 200, r.text
    return f"/api/analyses/{r.json()['id']}/analysis.json"


def test_el_analisis_lleva_su_etag_y_sin_cambios_responde_304_sin_cuerpo(client):
    url = analysis_url(client)
    first = client.get(url)
    assert first.status_code == 200
    etag = first.headers["etag"]
    assert first.headers["cache-control"] == "no-cache"

    again = client.get(url, headers={"If-None-Match": etag})
    assert again.status_code == 304
    assert again.content == b""
    assert again.headers["etag"] == etag


def test_cuando_el_analisis_cambia_cambia_su_etag_y_se_vuelve_a_bajar_entero(client, tmp_path):
    url = analysis_url(client)
    etag = client.get(url).headers["etag"]
    # Lo que hace el ejecutor de los extras al terminar uno: reescribe el archivo.
    path = next(tmp_path.rglob("analysis.json"))
    path.write_bytes(path.read_bytes() + b"\n")

    changed = client.get(url, headers={"If-None-Match": etag})
    assert changed.status_code == 200
    assert changed.headers["etag"] != etag
    assert changed.content == path.read_bytes()


def test_un_etag_que_no_es_el_suyo_baja_el_analisis(client):
    url = analysis_url(client)
    r = client.get(url, headers={"If-None-Match": '"otro"'})
    assert r.status_code == 200
    assert r.content
