"""API: qué hay cerca del frente activo (extra `nearby`), con unas bandas sintéticas y unos núcleos de
prueba colocados a distancias conocidas del frente."""

import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tests.helpers import png_pair
from tests.inputs.test_bands import UTM, UTM_20M, bands_tif, dn_of
from wildfire import pipeline
from wildfire.api import create_app
from wildfire.core.measures.ground import LONLAT, reproject
from wildfire.extras import NearbyExtra

BANDS = ("B02", "B03", "B04", "B8A", "B12")
# Vegetación sana; la semilla física de fuego activo (B12 ≥ 0,35 y B12/B8A = 6), que también es quemado; y el
# quemado con carbón (NBR = −0,33), sin fuego.
VEGETATION = {"B02": 0.04, "B03": 0.07, "B04": 0.05, "B8A": 0.3, "B12": 0.1}
LEGEND = {".": {}, "F": {"B12": 0.6, "B8A": 0.1}, "Q": {"B8A": 0.1, "B12": 0.2}}

# 80 × 60 px de 20 m en la UTM 30N (la afín de `UTM_20M`). El fuego (filas 20–29, columnas 30–49) da a la
# vegetación solo por el norte: al oeste, al este y al sur tiene lo quemado (filas 20–49, columnas 10–69). El
# frente activo es su borde norte, en y = 4 496 200 − 20 × 20 = 4 495 800 m, de x = 334 500 a 334 900 m.
H, W = 60, 80
FIRE = np.s_[20:30, 30:50]
BURNED = np.s_[20:50, 10:70]
X0, Y0 = UTM_20M[2], UTM_20M[5]
FRONT_Y = Y0 - 20 * 20
MIDDLE_X = X0 + 20 * 40
BURNED_SOUTH_Y = Y0 - 50 * 20

# El norte geográfico, no el de la cuadrícula: a 4,95° O, la cuadrícula de la UTM 30N (meridiano central
# 3° O) gira γ = atan(tan(−1,95°) · sen(40,6°)) = −1,27°: lo que queda al norte de la cuadrícula va a 358,7°.
GRID_NORTH_DEG = 358.73


def scene_dn(fire: bool = True, burned=BURNED) -> np.ndarray:
    """Los DN de las bandas: vegetación, lo quemado (`burned`) y, si `fire`, el fuego encima."""
    grid = np.full((H, W), ".", "<U1")
    grid[burned] = "Q"
    if fire:
        grid[FIRE] = "F"
    refl = np.stack([np.full((H, W), VEGETATION[band], np.float32) for band in BANDS])
    for char, bands in LEGEND.items():
        for band, value in bands.items():
            refl[BANDS.index(band)][grid == char] = value
    return dn_of(refl)


def lonlat(x: float, y: float) -> list[float]:
    return reproject(UTM, LONLAT, np.array([[x, y]]))[0].tolist()


def settlement(name: str, x: float, y: float, population: int) -> dict:
    return {
        "type": "Feature",
        "id": name,
        "geometry": {"type": "Point", "coordinates": lonlat(x, y)},
        "properties": {
            "name": name,
            "kind": "NUCL",
            "population": population,
            "population_year": 2024,
            "ine_code": name,
            "source": "IGN · INE 2024",
        },
    }


SETTLEMENTS = [
    settlement("Norte", MIDDLE_X, FRONT_Y + 1000, 1234),
    # A 1400 m del borde sur del fuego, que no es frente: se mide desde el borde norte, a 1600 m.
    settlement("Sur", MIDDLE_X, BURNED_SOUTH_Y - 1000, 0),
    settlement("Dentro", X0 + 20 * 15.5, Y0 - 20 * 40.5, 87),  # en lo quemado, al oeste del fuego
    settlement("Lejos", MIDDLE_X, FRONT_Y + 11_000, 50_000),
]
SOURCE = {
    "name": "IGN, IGR Poblaciones: núcleos de población (API Features, colección nuc)",
    "attribution": "© Instituto Geográfico Nacional (IGR Poblaciones, CC BY 4.0); habitantes del INE",
    "population": "Nomenclátor del INE de 2024",
}


def write_zone(folder: Path, features: list[dict], bbox: list[float] | None = None) -> None:
    """Una zona como la que deja `scripts/descargar_nucleos.py`, con su caja (por defecto, la imagen y 0,3°
    más por cada lado, de sobra para los 10 km de margen)."""
    west, north = lonlat(X0, Y0)
    east, south = lonlat(X0 + 20 * W, Y0 - 20 * H)
    box = bbox or [west - 0.3, south - 0.3, east + 0.3, north + 0.3]
    zone = {
        "type": "FeatureCollection",
        "name": "prueba",
        "bbox": box,
        "source": SOURCE,
        "features": features,
    }
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "prueba.geojson").write_text(json.dumps(zone, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(results_dir=tmp_path / "resultados"))


@pytest.fixture
def settlements(tmp_path, monkeypatch) -> Path:
    folder = tmp_path / "nucleos"
    monkeypatch.setattr(pipeline, "EXTRAS", (NearbyExtra(folder=folder),))
    return folder


def post_bands(client, dn: np.ndarray, sources=("settlements",)) -> dict:
    files = [("files", ("bandas.tif", bands_tif(dn, BANDS), "image/tiff"))]
    r = client.post("/api/analyses", files=files, data={"external_sources": list(sources)})
    assert r.status_code == 200, r.text
    return client.get(f"/api/analyses/{r.json()['id']}").json()


def nearby_extra(analysis: dict) -> dict:
    return next(e for e in analysis["extras"] if e["name"] == "nearby")


def test_los_nucleos_a_10_km_del_frente_activo_salen_con_su_distancia_su_rumbo_y_su_poblacion(
    client, settlements
):
    write_zone(settlements, SETTLEMENTS)
    analysis = post_bands(client, scene_dn())
    extra = nearby_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("done", None)
    nearby = analysis["nearby"]
    assert nearby["radius_m"] == 10_000
    assert nearby["attribution"] == (
        "© Instituto Geográfico Nacional (IGR Poblaciones, CC BY 4.0); habitantes del INE "
        "(Nomenclátor del INE de 2024)"
    )
    # Del más cercano al más lejano; a más de 10 km, fuera.
    found = {s["name"]: s for s in nearby["settlements"]}
    assert [s["name"] for s in nearby["settlements"]] == ["Dentro", "Norte", "Sur"]

    north = found["Norte"]
    # Un píxel de horquilla: lo que se mueve el frente al mover su borde 1 px.
    assert north["distance"] == {"value": 1000.0, "unit": "m", "range": [980.0, 1020.0], "bound": None}
    assert north["bearing_deg"] == pytest.approx(GRID_NORTH_DEG, abs=0.1)
    assert north["front_lonlat"] == pytest.approx(lonlat(MIDDLE_X, FRONT_Y), abs=1e-6)
    assert north["lonlat"] == pytest.approx(lonlat(MIDDLE_X, FRONT_Y + 1000), abs=1e-6)
    assert (north["population"], north["population_year"], north["in_burned_area"]) == (1234, 2024, False)

    south = found["Sur"]
    assert south["distance"]["value"] == 1600.0  # desde el frente, no desde el borde sur del fuego
    assert south["bearing_deg"] == pytest.approx(GRID_NORTH_DEG - 180, abs=0.1)
    assert (south["population"], south["in_burned_area"]) == (0, False)

    assert found["Dentro"]["in_burned_area"] is True


@pytest.mark.parametrize(
    "dn",
    [
        scene_dn(fire=False),
        # Hay fuego, pero todo su borde da a lo quemado: no avanza hacia nada sin arder.
        scene_dn(burned=np.s_[10:50, 10:70]),
    ],
    ids=["sin fuego", "fuego rodeado de lo quemado"],
)
def test_sin_frente_activo_no_aplica(client, settlements, dn):
    write_zone(settlements, SETTLEMENTS)
    analysis = post_bands(client, dn)
    extra = nearby_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("not_applicable", "no hay frente activo del que medir")
    assert analysis["nearby"] is None


def download_script():
    """`scripts/descargar_nucleos.py`, para usar su caja con margen: la del archivo que deja su comando."""
    path = Path(__file__).resolve().parents[3] / "scripts" / "descargar_nucleos.py"
    spec = importlib.util.spec_from_file_location("descargar_nucleos", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sin_los_nucleos_de_la_zona_no_aplica_y_su_comando_lo_arregla(client, settlements):
    first = post_bands(client, scene_dn())
    extra = nearby_extra(first)
    assert extra["status"] == "not_applicable"
    found = re.fullmatch(
        r"faltan los núcleos de población de la zona\. Para arreglarlo: uv run scripts/descargar_nucleos\.py "
        r"--bbox (\S+) (\S+) (\S+) (\S+) --zona zona-\d+\.\d\dN-\d+\.\d\dO",  # el nombre, por el centro
        extra["reason"],
    )
    assert found, extra["reason"]
    west, south, east, north = (float(v) for v in found.groups())
    # La caja de la imagen, redondeada hacia fuera a la milésima de grado (unos 100 m).
    corners = [lonlat(X0 + 20 * x, Y0 - 20 * y) for x, y in ((0, 0), (W, 0), (W, H), (0, H))]
    lons, lats = [c[0] for c in corners], [c[1] for c in corners]
    assert min(lons) - 0.001 <= west <= min(lons) and max(lons) <= east <= max(lons) + 0.001
    assert min(lats) - 0.001 <= south <= min(lats) and max(lats) <= north <= max(lats) + 0.001

    # Lo que deja el comando: la zona con la caja del comando y su margen. La subida siguiente ya la usa.
    write_zone(
        settlements, SETTLEMENTS, bbox=list(download_script().caja_con_margen((west, south, east, north)))
    )
    again = client.post(
        "/api/analyses",
        files=[("files", ("bandas.tif", bands_tif(scene_dn(), BANDS), "image/tiff"))],
        data={"external_sources": ["settlements"]},
    ).json()
    assert again["id"] == first["id"]
    later = client.get(f"/api/analyses/{first['id']}").json()
    assert nearby_extra(later)["status"] == "done"
    assert [s["name"] for s in later["nearby"]["settlements"]] == ["Dentro", "Norte", "Sur"]


def test_una_zona_que_no_cubre_los_10_km_alrededor_del_frente_no_sirve(client, settlements):
    west, north = lonlat(X0, Y0)
    east, south = lonlat(X0 + 20 * W, Y0 - 20 * H)
    write_zone(settlements, SETTLEMENTS, bbox=[west - 0.05, south - 0.05, east + 0.05, north + 0.05])  # ~5 km
    extra = nearby_extra(post_bands(client, scene_dn()))
    assert extra["status"] == "not_applicable"
    assert extra["reason"].startswith("faltan los núcleos de población de la zona. Para arreglarlo: ")


def test_sin_permiso_para_los_nucleos_no_aplica(client, settlements):
    write_zone(settlements, SETTLEMENTS)
    analysis = post_bands(client, scene_dn(), sources=())
    assert nearby_extra(analysis) == {
        "name": "nearby",
        "status": "not_applicable",
        "reason": "necesita permiso para usar los núcleos de población (datos externos)",
        "seconds": None,
    }


def test_sin_georreferencia_no_aplica(client, settlements):
    write_zone(settlements, SETTLEMENTS)
    tc, sw = png_pair()
    files = {"true_color": ("tc.png", tc, "image/png"), "swir": ("sw.png", sw, "image/png")}
    analysis = client.post("/api/analyses", files=files, data={"external_sources": ["settlements"]}).json()
    extra = nearby_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("not_applicable", "necesita georreferencia")
    assert analysis["nearby"] is None


# --- Con datos reales -------------------------------------------------------------------------------------

# Los núcleos de los productos GRA de EMS (EMSR900) para el incendio de la Sierra Oeste: cada AOI lleva el
# nombre del núcleo con edificios dañados (Brieva, el AOI01, es otro incendio, en Segovia).
EMS_GRA = ("Villa del Prado", "Piedralaves", "San Martín de Valdeiglesias", "Navas del Rey", "La Rinconada")
COMPASS = ("N", "NE", "E", "SE", "S", "SO", "O", "NO")


def real_settlements(zone: str) -> Path:
    from wildfire.extras.nearby import SETTLEMENTS_DIR

    if not (SETTLEMENTS_DIR / f"{zone}.geojson").exists():
        pytest.fail(
            f"falta {SETTLEMENTS_DIR / zone}.geojson: uv run scripts/descargar_nucleos.py", pytrace=False
        )
    return SETTLEMENTS_DIR


def analyze_real(case, tmp_path: Path, sources: tuple[str, ...], date: str | None = None) -> dict:
    from wildfire.inputs import InputFile
    from wildfire.pipeline import AnalysisOptions, parse_date, parse_external_sources, run_analysis

    case.require()
    files = [InputFile(path.name, path.read_bytes()) for path in case.files]
    options = AnalysisOptions(
        external_sources=parse_external_sources(sources), date=None if date is None else parse_date(date)
    )
    return json.loads(run_analysis(files, None, tmp_path / "analisis", options=options).model_dump_json())


def compass(bearing: float) -> str:
    return COMPASS[round(bearing / 45) % 8]


def assert_geodesics(settlements: list[dict]) -> None:
    """La distancia y el rumbo de cada núcleo, frente a la geodésica del elipsoide (PROJ, el motor de QGIS)
    entre su punto y el del frente: la UTM local y la esfera se apartan menos de 1 m y de 0,2°."""
    from pyproj import Geod

    geod = Geod(ellps="WGS84")
    for s in settlements:
        azimuth, _, meters = geod.inv(*s["front_lonlat"], *s["lonlat"])  # pyright: ignore[reportUnknownMemberType]
        assert s["distance"]["value"] == pytest.approx(meters, abs=1 + meters * 5e-4), s["name"]
        assert (s["bearing_deg"] - azimuth + 180) % 360 - 180 == pytest.approx(0, abs=0.2), s["name"]


@pytest.mark.slow
@pytest.mark.parametrize(
    ("case", "sources", "date"),
    [
        ("bandas", ("settlements",), None),
        # La exportación analítica real, sin coordenadas: la sitúa el registro (el caso «en el mapa» de la
        # galería).
        ("analitica-png", ("reference_library", "settlements"), "2026-07-24"),
    ],
    ids=["bandas", "png-situado-en-el-mapa"],
)
def test_el_24_jul_pelayos_de_la_presa_es_el_mas_cercano_y_salen_los_nucleos_de_ems(
    tmp_path, case, sources, date
):
    from tests.acceptance import cases

    real_settlements("sierra-oeste-2026")
    found = cases.bands("sierra-oeste-2026-07-24") if case == "bandas" else cases.exported(case, "png")
    analysis = analyze_real(found, tmp_path, sources, date)
    extra = nearby_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("done", None)
    assert extra["seconds"] < 1
    settlements = analysis["nearby"]["settlements"]
    first = settlements[0]
    assert first["name"] == "Pelayos de la Presa"
    assert 600 <= first["distance"]["value"] <= 800 and compass(first["bearing_deg"]) == "NO"
    assert set(EMS_GRA) <= {s["name"] for s in settlements}
    assert_geodesics(settlements)


@pytest.mark.slow
def test_en_tres_cantos_el_13_ago_no_hay_frente_activo_del_que_medir(tmp_path):
    from tests.acceptance import cases

    real_settlements("tres-cantos-2025")
    analysis = analyze_real(cases.bands("tres-cantos-2025-08-13"), tmp_path, ("settlements",))
    extra = nearby_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("not_applicable", "no hay frente activo del que medir")
