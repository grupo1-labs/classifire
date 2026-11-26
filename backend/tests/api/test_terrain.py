"""Seam de API: el relieve sin conexión de la vista 3D, el PMTiles que deja `scripts/descargar_relieve.py`.

Como el fondo de mapa: la web lo lee a trozos, con peticiones Range. Sin el archivo, 404, y la web pasa a las
teselas de relieve en línea."""

import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from wildfire.api import create_app
from wildfire.api.app import terrain_file_from_env

URL = "/api/terrain.pmtiles"
DOWNLOAD_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "descargar_relieve.py"


@pytest.fixture
def archive(tmp_path):
    """Un archivo que empieza como un PMTiles v3 y sigue con 1024 B en los que cada byte dice su posición."""
    path = tmp_path / "relieve.pmtiles"
    path.write_bytes(b"PMTiles\x03" + bytes(range(256)) * 4)
    return path


def test_una_peticion_range_devuelve_206_con_el_trozo_pedido(tmp_path, archive):
    client = TestClient(create_app(results_dir=tmp_path, terrain_file=archive))
    r = client.get(URL, headers={"Range": "bytes=108-171"})
    assert r.status_code == 206
    assert r.content == bytes(range(100, 164))
    assert r.headers["content-range"] == "bytes 108-171/1032"


def test_sin_archivo_404_y_se_sirve_en_cuanto_aparece(tmp_path):
    path = tmp_path / "relieve.pmtiles"
    client = TestClient(create_app(results_dir=tmp_path, terrain_file=path))
    r = client.get(URL, headers={"Range": "bytes=0-16383"})
    assert r.status_code == 404
    assert r.json()["detail"] == "No hay relieve sin conexión."
    path.write_bytes(b"PMTiles\x03")  # p. ej., termina `descargar_relieve.py` con el servidor en marcha
    assert client.get(URL, headers={"Range": "bytes=0-16383"}).status_code == 206


def test_no_se_confunde_con_el_fondo(tmp_path, archive):
    basemap = tmp_path / "pnoa.pmtiles"
    basemap.write_bytes(b"PMTiles\x03fondo")
    client = TestClient(create_app(results_dir=tmp_path, basemap_file=basemap, terrain_file=archive))
    assert client.get(URL, headers={"Range": "bytes=8-12"}).content == bytes(range(5))
    assert client.get("/api/basemap.pmtiles", headers={"Range": "bytes=8-12"}).content == b"fondo"


def test_la_ruta_se_cambia_con_WILDFIRE_TERRAIN(tmp_path, archive, monkeypatch):
    monkeypatch.setenv("WILDFIRE_TERRAIN", str(archive))
    client = TestClient(create_app(results_dir=tmp_path))
    assert client.get(URL, headers={"Range": "bytes=0-6"}).content == b"PMTiles"


def test_por_defecto_es_el_que_escribe_descargar_relieve(monkeypatch):
    spec = importlib.util.spec_from_file_location("descargar_relieve", DOWNLOAD_SCRIPT)
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)  # sin efectos: solo define constantes y funciones
    monkeypatch.delenv("WILDFIRE_TERRAIN", raising=False)
    assert terrain_file_from_env() == script.PMTILES
