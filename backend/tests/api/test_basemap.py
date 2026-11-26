"""Seam de API: el fondo de mapa sin conexión, el PMTiles de PNOA que deja `scripts/descargar_fondo.py`.

La web lo lee a trozos, con peticiones Range. Sin el archivo, 404, y la web pasa al siguiente fondo."""

import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from wildfire.api import create_app
from wildfire.api.app import basemap_file_from_env

URL = "/api/basemap.pmtiles"
DOWNLOAD_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "descargar_fondo.py"


@pytest.fixture
def archive(tmp_path):
    """Un archivo que empieza como un PMTiles v3 y sigue con 1024 B en los que cada byte dice su posición."""
    path = tmp_path / "pnoa.pmtiles"
    path.write_bytes(b"PMTiles\x03" + bytes(range(256)) * 4)
    return path


def test_una_peticion_range_devuelve_206_con_el_trozo_pedido(tmp_path, archive):
    client = TestClient(create_app(results_dir=tmp_path, basemap_file=archive))
    r = client.get(URL, headers={"Range": "bytes=108-171"})
    assert r.status_code == 206
    assert r.content == bytes(range(100, 164))
    assert r.headers["content-range"] == "bytes 108-171/1032"


def test_sin_archivo_404_y_se_sirve_en_cuanto_aparece(tmp_path):
    path = tmp_path / "pnoa.pmtiles"
    client = TestClient(create_app(results_dir=tmp_path, basemap_file=path))
    assert client.get(URL, headers={"Range": "bytes=0-16383"}).status_code == 404
    path.write_bytes(b"PMTiles\x03")  # p. ej., termina `descargar_fondo.py` con el servidor en marcha
    assert client.get(URL, headers={"Range": "bytes=0-16383"}).status_code == 206


def test_la_ruta_se_cambia_con_WILDFIRE_BASEMAP(tmp_path, archive, monkeypatch):
    monkeypatch.setenv("WILDFIRE_BASEMAP", str(archive))
    client = TestClient(create_app(results_dir=tmp_path))
    assert client.get(URL, headers={"Range": "bytes=0-6"}).content == b"PMTiles"


def test_por_defecto_es_el_que_escribe_descargar_fondo(monkeypatch):
    spec = importlib.util.spec_from_file_location("descargar_fondo", DOWNLOAD_SCRIPT)
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)  # sin efectos: solo define constantes y funciones
    monkeypatch.delenv("WILDFIRE_BASEMAP", raising=False)
    assert basemap_file_from_env() == script.PMTILES
