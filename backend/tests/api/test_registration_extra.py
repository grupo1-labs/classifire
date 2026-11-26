"""API: situar en el mapa (extra `registration`, ADR 0009) con una biblioteca de prueba pequeña."""

import re
import shutil
from pathlib import Path

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from rasterio.transform import Affine

from tests.helpers import png_bytes
from tests.inputs.test_geotiff_pair import geotiff
from tests.registration.synthetic import REFERENCE_TRANSFORM, UTM, rgb, similarity, texture, warp
from tests.registration.test_library import CANTOS, SIERRA, write_scene
from wildfire import pipeline
from wildfire.api import create_app
from wildfire.extras import MapImagesExtra, RegistrationExtra
from wildfire.registration import prepare_library

# La imagen: la textura de la referencia a 60 m/px (×3), girada 1° y desplazada, como una exportación.
QUERY = rgb(warp(texture(), similarity(3.0, 1.0, 120.3, 90.7), 400, 280))
NOT_PREPARED = (
    "la biblioteca de referencia no está preparada (falta Sierra sintética). "
    "Para arreglarlo: wildfire library prepare"
)


@pytest.fixture(scope="module")
def prepared(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("biblioteca")
    write_scene(root / "sentinel2" / SIERRA.scene, texture())
    prepare_library([SIERRA], root / "sentinel2", root / "preparada")
    return root / "preparada"


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(results_dir=tmp_path))


def use_library(monkeypatch, prepared_dir: Path) -> None:
    extras = (RegistrationExtra(entries=[SIERRA], prepared_dir=prepared_dir), MapImagesExtra())
    monkeypatch.setattr(pipeline, "EXTRAS", extras)


def post(client, image: np.ndarray, **data):
    png = png_bytes(image)
    files = {"true_color": ("tc.png", png, "image/png"), "swir": ("sw.png", png, "image/png")}
    return client.post("/api/analyses", files=files, data=data)


def registration(analysis: dict) -> dict:
    return next(e for e in analysis["extras"] if e["name"] == "registration")


def test_si_reconoce_la_zona_vuelve_a_analizar_con_la_georreferencia_y_el_mismo_identificador(
    client, monkeypatch, prepared
):
    use_library(monkeypatch, prepared)
    created = post(client, QUERY, external_sources=["reference_library"], date="2026-07-24").json()
    assert registration(created)["status"] == "pending"
    assert created["georeference"] is None
    assert created["input_quality"]["georeference"]["status"] == "missing"

    later = client.get(f"/api/analyses/{created['id']}").json()
    extra = registration(later)
    assert (extra["status"], extra["reason"]) == ("done", None)
    assert extra["seconds"] > 0
    geo = later["georeference"]
    assert (geo["source"], geo["reference_scene"]) == ("registration", "Sierra sintética")
    assert geo["inliers"] >= 25
    assert geo["residual_m"] < 20  # un píxel de la referencia
    item = later["input_quality"]["georeference"]
    assert item["status"] == "approximate"
    assert item["value"].startswith("registro contra Sierra sintética, residuo ")
    # La escala real: 60 m/px en la UTM, la de la imagen (±1 %).
    assert later["scale_m"] == pytest.approx(60, rel=0.01)
    assert later["input_quality"]["scale"]["status"] == "approximate"
    # Las medidas pasan de píxeles a hectáreas, y los contornos ganan su lon/lat.
    assert {layer["measures"]["area"]["unit"] for layer in created["layers"]} == {"px2"}
    assert {layer["measures"]["area"]["unit"] for layer in later["layers"]} == {"ha"}
    assert all(layer["contours"]["lonlat"] is not None for layer in later["layers"])
    # Se reescribe el mismo análisis: el identificador y los tiempos del resultado básico no cambian.
    assert later["id"] == created["id"]
    assert later["timings"] == created["timings"]
    assert later["external_sources"] == ["reference_library"]
    # La hora de paso por la zona que ha encontrado: la de la Sierra Oeste.
    assert later["acquisition_date"] == {
        "value": "2026-07-24",
        "source": "declared",
        "time": {"utc": "11:15:00", "source": "approximate"},
    }


def test_si_no_reconoce_la_zona_no_aplica_y_sigue_como_el_escenario_1(client, monkeypatch, prepared):
    use_library(monkeypatch, prepared)
    other = rgb(warp(texture(seed=7), similarity(3.0, 0.0, 100.0, 100.0), 400, 280))
    created = post(client, other, external_sources=["reference_library"]).json()
    later = client.get(f"/api/analyses/{created['id']}").json()
    extra = registration(later)
    assert extra["status"] == "not_applicable"
    assert extra["reason"].startswith("no reconozco la zona (mejor candidata: Sierra sintética, con ")
    assert later["georeference"] is None
    assert later["layers"] == created["layers"]


def test_sin_preparar_la_biblioteca_no_aplica_con_el_comando_que_la_prepara(client, monkeypatch, tmp_path):
    use_library(monkeypatch, tmp_path / "sin-preparar")
    created = post(client, QUERY, external_sources=["reference_library"]).json()
    assert registration(created) == {
        "name": "registration",
        "status": "not_applicable",
        "reason": NOT_PREPARED,
        "seconds": None,
    }


def test_si_se_prepara_la_biblioteca_entre_dos_subidas_del_mismo_par_la_segunda_lo_situa_en_el_mapa(
    client, monkeypatch, prepared, tmp_path
):
    library = tmp_path / "biblioteca"
    use_library(monkeypatch, library)
    first = post(client, QUERY, external_sources=["reference_library"]).json()
    assert registration(first)["reason"] == NOT_PREPARED

    shutil.copytree(prepared, library)  # lo que deja `wildfire library prepare`
    again = post(client, QUERY, external_sources=["reference_library"]).json()
    assert again["id"] == first["id"]
    assert registration(again)["status"] == "pending"  # así la web lo consulta hasta que acabe
    later = client.get(f"/api/analyses/{first['id']}").json()
    assert registration(later)["status"] == "done"
    assert later["georeference"]["source"] == "registration"


def test_si_se_anade_la_zona_a_la_biblioteca_entre_dos_subidas_del_mismo_par_la_segunda_lo_situa_en_el_mapa(
    client, monkeypatch, prepared
):
    # Una biblioteca sin esa zona (aquí, sin ninguna); añadirla es ponerla en la lista y prepararla.
    without_zone = (RegistrationExtra(entries=[], prepared_dir=prepared), MapImagesExtra())
    monkeypatch.setattr(pipeline, "EXTRAS", without_zone)
    first = post(client, QUERY, external_sources=["reference_library"]).json()
    rejected = registration(client.get(f"/api/analyses/{first['id']}").json())
    assert (rejected["status"], rejected["reason"][:22]) == ("not_applicable", "no reconozco la zona (")

    use_library(monkeypatch, prepared)
    again = post(client, QUERY, external_sources=["reference_library"]).json()
    assert registration(again)["status"] == "pending"
    later = client.get(f"/api/analyses/{first['id']}").json()
    assert later["georeference"]["reference_scene"] == "Sierra sintética"


def half_library(monkeypatch, entries, prepared_dir: Path) -> None:
    """Una lista con una zona añadida que en esta máquina aún no se ha preparado (Tres Cantos)."""
    extras = (RegistrationExtra(entries=entries, prepared_dir=prepared_dir), MapImagesExtra())
    monkeypatch.setattr(pipeline, "EXTRAS", extras)


def test_con_la_biblioteca_a_medias_situa_contra_lo_preparado(client, monkeypatch, prepared):
    # La zona que falta va delante: se salta, y la de siempre se sigue situando en el mapa.
    half_library(monkeypatch, [CANTOS, SIERRA], prepared)
    created = post(client, QUERY, external_sources=["reference_library"]).json()
    assert registration(created)["status"] == "pending"
    later = client.get(f"/api/analyses/{created['id']}").json()
    assert (registration(later)["status"], registration(later)["reason"]) == ("done", None)
    assert later["georeference"]["reference_scene"] == "Sierra sintética"


def test_con_la_biblioteca_a_medias_si_no_reconoce_la_zona_dice_tambien_lo_que_falta(
    client, monkeypatch, prepared
):
    half_library(monkeypatch, [SIERRA, CANTOS], prepared)
    other = rgb(warp(texture(seed=7), similarity(3.0, 0.0, 100.0, 100.0), 400, 280))
    created = post(client, other, external_sources=["reference_library"]).json()
    extra = registration(client.get(f"/api/analyses/{created['id']}").json())
    assert extra["status"] == "not_applicable"
    assert extra["reason"].startswith("no reconozco la zona (mejor candidata: Sierra sintética, con ")
    assert extra["reason"].endswith(
        "; la biblioteca de referencia no está preparada (falta Tres Cantos sintética). "
        "Para arreglarlo: wildfire library prepare"
    )


def test_sin_permiso_para_la_biblioteca_no_aplica(client, monkeypatch, prepared):
    use_library(monkeypatch, prepared)
    extra = registration(post(client, QUERY).json())
    assert extra["status"] == "not_applicable"
    assert extra["reason"] == "necesita permiso para usar la biblioteca de referencia (datos externos)"


def test_una_imagen_demasiado_pequena_no_se_intenta_situar(client, monkeypatch, prepared):
    use_library(monkeypatch, prepared)
    extra = registration(post(client, QUERY[:50, :80], external_sources=["reference_library"]).json())
    assert extra["status"] == "not_applicable"
    assert extra["reason"] == "la imagen es demasiado pequeña para situarla en el mapa (80 × 50 px)"


def test_una_escena_que_ya_trae_georreferencia_no_se_vuelve_a_situar(client, monkeypatch, prepared):
    use_library(monkeypatch, prepared)
    tif = geotiff(QUERY)
    files = {"true_color": ("tc.tif", tif, "image/tiff"), "swir": ("sw.tif", tif, "image/tiff")}
    created = client.post("/api/analyses", files=files, data={"external_sources": ["all"]}).json()
    extra = registration(created)
    assert (extra["status"], extra["reason"]) == ("not_applicable", "la escena ya trae georreferencia")
    assert created["georeference"]["source"] == "file"


def write_permanent_water(folder: Path) -> None:
    """El agua permanente de JRC Global Surface Water, de mentira: una zona que cubre la
    referencia sintética entera, con 400 ha de agua el 95 % del tiempo (las filas 400 a 500 y las columnas 600
    a 700 de la referencia, de 20 m), dentro de lo que cubre la imagen situada."""
    occurrence = np.zeros((1000, 1400), np.uint8)
    occurrence[400:500, 600:700] = 95
    path = folder / "sierra" / "occurrence.tif"
    path.parent.mkdir(parents=True)
    profile = {"driver": "GTiff", "count": 1, "dtype": "uint8", "nodata": 255, "crs": UTM}
    transform = Affine(*REFERENCE_TRANSFORM)
    with rasterio.open(path, "w", width=1400, height=1000, transform=transform, **profile) as f:
        f.write(occurrence, 1)


def water_layer(analysis: dict) -> dict:
    return next(layer for layer in analysis["context_layers"] if layer["kind"] == "water")


def situate(client, monkeypatch, prepared, water_dir: Path) -> dict:
    registration_extra = RegistrationExtra(entries=[SIERRA], prepared_dir=prepared, water_dir=water_dir)
    monkeypatch.setattr(pipeline, "EXTRAS", (registration_extra, MapImagesExtra()))
    created = post(client, QUERY, external_sources=["reference_library"]).json()
    later = client.get(f"/api/analyses/{created['id']}").json()
    assert registration(later)["status"] == "done"
    return later


def test_al_situar_en_el_mapa_el_agua_suma_el_agua_permanente_de_gsw(client, monkeypatch, prepared, tmp_path):
    write_permanent_water(tmp_path / "agua")
    later = situate(client, monkeypatch, prepared, tmp_path / "agua")
    water = water_layer(later)
    assert "agua permanente de JRC Global Surface Water" in water["method"]
    assert water["area"]["unit"] == "ha" and water["area"]["value"] >= 350  # las 400 ha, menos su borde
    assert not any("Global Surface Water" in warning for warning in later["warnings"])


def test_al_situar_en_el_mapa_sin_el_agua_permanente_de_la_zona_lo_avisa_con_su_comando(
    client, monkeypatch, prepared, tmp_path
):
    later = situate(client, monkeypatch, prepared, tmp_path / "agua")
    assert "Global Surface Water" not in water_layer(later)["method"]
    [warning] = [warning for warning in later["warnings"] if "Global Surface Water" in warning]
    assert re.fullmatch(
        r"Sin el agua permanente de JRC Global Surface Water: faltan los datos de la zona\. Para arreglarlo: "
        r"uv run scripts/descargar_agua\.py --bbox \S+ \S+ \S+ \S+ --zona zona-\d+\.\d\dN-\d+\.\d\dO\.",
        warning,
    ), warning
