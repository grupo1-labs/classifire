"""API: la ciudad, la capa de contexto que trae el extra `urban`, con unas bandas sintéticas situadas
en el mapa y una zona de prueba con polígonos colocados en píxeles conocidos."""

import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from rasterio.features import rasterize

from tests.helpers import png_pair
from tests.inputs.test_bands import UTM, UTM_20M, bands_tif, dn_of
from wildfire import pipeline
from wildfire.api import create_app
from wildfire.core.measures.ground import LONLAT, reproject
from wildfire.extras import UrbanExtra

BANDS = ("B02", "B03", "B04", "B8A", "B12")
VEGETATION = {"B02": 0.04, "B03": 0.07, "B04": 0.05, "B8A": 0.3, "B12": 0.1}
WATER = {"B8A": 0.03, "B12": 0.02}  # el agua propia de R31: B8A < 0,08, B12 < 0,07 y NBR > −0,2

# 80 × 60 px de 20 m en la UTM 30N (la afín de `UTM_20M`): un píxel son 400 m², 0,04 ha.
H, W = 60, 80
X0, Y0 = UTM_20M[2], UTM_20M[5]
WATER_BLOCK = np.s_[10:20, 60:70]  # 4 ha de agua: la capa de contexto que ya trae el resultado básico


def lonlat(col: float, row: float) -> list[float]:
    """El punto de la esquina (columna, fila) de la cuadrícula, en lon/lat."""
    return reproject(UTM, LONLAT, np.array([[X0 + 20 * col, Y0 - 20 * row]]))[0].tolist()


def ring(cols: tuple[int, int], rows: tuple[int, int]) -> list[list[float]]:
    """El anillo en lon/lat de las columnas y las filas [inicio, fin) de la cuadrícula."""
    (c0, c1), (r0, r1) = cols, rows
    return [lonlat(c0, r0), lonlat(c1, r0), lonlat(c1, r1), lonlat(c0, r1), lonlat(c0, r0)]


def feature(osm_id: str, landuse: str, geometry: dict) -> dict:
    properties = {"landuse": landuse, "name": None}
    return {"type": "Feature", "id": osm_id, "geometry": geometry, "properties": properties}


def polygon(*rings: list[list[float]]) -> dict:
    return {"type": "Polygon", "coordinates": list(rings)}


# Lo que trae OSM: zonas que se solapan (un centro comercial dentro de lo residencial), una con un hueco (un
# parque), una que sale de la imagen, otra fuera de ella y una de una relación, con dos partes.
FEATURES = [
    feature("way/1", "residential", polygon(ring((10, 30), (10, 20)))),
    feature("way/2", "retail", polygon(ring((25, 35), (10, 20)))),
    feature("way/3", "industrial", polygon(ring((40, 70), (30, 50)), ring((50, 60), (35, 45)))),
    feature("way/4", "commercial", polygon(ring((70, 90), (0, 10)))),
    feature("way/5", "residential", polygon(ring((200, 210), (200, 210)))),
    feature(
        "relation/6",
        "residential",
        {"type": "MultiPolygon", "coordinates": [[ring((0, 5), (50, 60))], [ring((10, 15), (50, 60))]]},
    ),
]
URBAN = np.zeros((H, W), bool)
URBAN[10:20, 10:35] = True  # la residencial y la comercial, juntas: 250 px
URBAN[30:50, 40:70] = True
URBAN[35:45, 50:60] = False  # el hueco: 500 px
URBAN[0:10, 70:80] = True  # hasta el borde de la imagen: 100 px
URBAN[50:60, 0:5] = URBAN[50:60, 10:15] = True  # las dos partes de la relación: 100 px
URBAN_HA = 950 * 0.04
SOURCE = {
    "name": "OpenStreetMap: zonas residenciales, industriales y comerciales (Overpass API)",
    "url": "https://www.openstreetmap.org/copyright",
    "license": "ODbL 1.0",
    "attribution": "© colaboradores de OpenStreetMap",
    "landuse": ["residential", "industrial", "commercial", "retail"],
    "osm_base": "2026-10-15T17:54:21Z",
}


def scene_dn() -> np.ndarray:
    refl = np.stack([np.full((H, W), VEGETATION[band], np.float32) for band in BANDS])
    for band, value in WATER.items():
        refl[BANDS.index(band)][WATER_BLOCK] = value
    return dn_of(refl)


def write_zone(folder: Path, features: list[dict], bbox: list[float] | None = None) -> None:
    """Una zona como la que deja `scripts/descargar_ciudades.py`, con su caja (por defecto, la imagen y 0,01°
    más por cada lado)."""
    west, north = lonlat(0, 0)
    east, south = lonlat(W, H)
    box = bbox or [west - 0.01, south - 0.01, east + 0.01, north + 0.01]
    zone = {"type": "FeatureCollection", "name": "prueba", "bbox": box, "source": SOURCE}
    zone["features"] = features
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "prueba.geojson").write_text(json.dumps(zone, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(results_dir=tmp_path / "resultados"))


@pytest.fixture
def zones(tmp_path, monkeypatch) -> Path:
    folder = tmp_path / "ciudades"
    monkeypatch.setattr(pipeline, "EXTRAS", (UrbanExtra(folder=folder),))
    return folder


def post_bands(client, sources=("settlements",)) -> dict:
    files = [("files", ("bandas.tif", bands_tif(scene_dn(), BANDS), "image/tiff"))]
    r = client.post("/api/analyses", files=files, data={"external_sources": list(sources)})
    assert r.status_code == 200, r.text
    return client.get(f"/api/analyses/{r.json()['id']}").json()


def urban_extra(analysis: dict) -> dict:
    return next(e for e in analysis["extras"] if e["name"] == "urban")


def context(analysis: dict) -> dict[str, dict]:
    return {layer["kind"]: layer for layer in analysis["context_layers"]}


def drawn(multipolygon: dict) -> np.ndarray:
    """Los píxeles cuyo centro cae en el contorno en píxeles: la máscara que dibuja la capa."""
    shapes = [({"type": "Polygon", "coordinates": rings}, 1) for rings in multipolygon["coordinates"]]
    if not shapes:
        return np.zeros((H, W), bool)
    return np.asarray(rasterize(shapes, out_shape=(H, W), dtype="uint8"), bool)


def test_con_la_imagen_situada_la_ciudad_sale_como_capa_de_contexto_sin_quitar_el_agua(client, zones):
    write_zone(zones, FEATURES)
    analysis = post_bands(client)
    extra = urban_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("done", None)
    assert [layer["kind"] for layer in analysis["context_layers"]] == ["water", "urban"]
    water, urban = context(analysis)["water"], context(analysis)["urban"]
    assert water["area"]["value"] == pytest.approx(4.0)  # el agua, como la dejó el resultado básico
    assert (urban["status"], urban["reason"]) == ("ok", None)
    # Los polígonos de OSM, en la cuadrícula de la imagen: juntos, con su hueco y recortados por su borde.
    assert np.array_equal(drawn(urban["pixel"]), URBAN)
    assert urban["area"]["unit"] == "ha"
    assert urban["area"]["value"] == pytest.approx(URBAN_HA)
    low, high = urban["area"]["range"]
    assert low < URBAN_HA < high
    # En lon/lat, dentro de la caja de la imagen. La cuadrícula UTM va girada respecto a lon/lat: la caja sale
    # de sus cuatro esquinas.
    points = np.array([p for rings in urban["lonlat"]["coordinates"] for r in rings for p in r])
    corners = np.array([lonlat(c, r) for c, r in ((0, 0), (W, 0), (W, H), (0, H))])
    margin = 0.0003  # ~1 px
    assert (points.min(axis=0) >= corners.min(axis=0) - margin).all()
    assert (points.max(axis=0) <= corners.max(axis=0) + margin).all()
    assert "OpenStreetMap" in urban["method"]
    assert "© colaboradores de OpenStreetMap (ODbL 1.0)" in urban["method"]
    assert "2026-10-15" in urban["method"]  # la fecha de los datos de OSM
    assert urban["warnings"] == []


def test_una_zona_sin_ciudad_en_la_imagen_da_la_capa_vacia_y_no_no_aplica(client, zones):
    write_zone(zones, [FEATURES[4]])  # solo la que queda fuera de la imagen
    analysis = post_bands(client)
    assert urban_extra(analysis)["status"] == "done"
    urban = context(analysis)["urban"]
    assert (urban["status"], urban["pixel"]["coordinates"], urban["area"]["value"]) == ("ok", [], 0)


def cut_copy(zones: Path, name: str) -> None:
    """Una copia cortada de la zona de prueba, como la que deja una copia entre portátiles a medias: su caja
    sigue arriba, entera."""
    whole = (zones / "prueba.geojson").read_text(encoding="utf-8")
    (zones / name).write_text(whole[: len(whole) // 2], encoding="utf-8")


def test_una_copia_cortada_de_la_zona_se_salta(client, zones):
    write_zone(zones, FEATURES)
    cut_copy(zones, "a-cortada.geojson")  # por nombre, va antes que la entera
    analysis = post_bands(client)
    assert urban_extra(analysis)["status"] == "done"
    assert np.array_equal(drawn(context(analysis)["urban"]["pixel"]), URBAN)


def test_con_solo_una_copia_cortada_no_aplica_y_da_el_comando(client, zones):
    write_zone(zones, FEATURES)
    cut_copy(zones, "a-cortada.geojson")
    (zones / "prueba.geojson").unlink()
    extra = urban_extra(post_bands(client))
    assert extra["status"] == "not_applicable"
    assert extra["reason"].startswith("faltan los contornos de la ciudad de la zona. Para arreglarlo: ")


def test_sin_la_imagen_situada_en_el_mapa_no_aplica_y_lo_dice(client, zones):
    write_zone(zones, FEATURES)
    tc, sw = png_pair()
    files = {"true_color": ("tc.png", tc, "image/png"), "swir": ("sw.png", sw, "image/png")}
    analysis = client.post("/api/analyses", files=files, data={"external_sources": ["settlements"]}).json()
    assert urban_extra(analysis) == {
        "name": "urban",
        "status": "not_applicable",
        "reason": "necesita la imagen situada en el mapa",
        "seconds": None,
    }
    assert "urban" not in context(analysis)


def test_sin_permiso_para_los_nucleos_de_poblacion_no_aplica(client, zones):
    write_zone(zones, FEATURES)
    analysis = post_bands(client, sources=())
    reason = "necesita permiso para usar los núcleos de población (datos externos)"
    assert urban_extra(analysis)["reason"] == reason
    assert "urban" not in context(analysis)


def download_script():
    """`scripts/descargar_ciudades.py`, para usar su caja con margen: la del archivo que deja su comando."""
    path = Path(__file__).resolve().parents[3] / "scripts" / "descargar_ciudades.py"
    spec = importlib.util.spec_from_file_location("descargar_ciudades", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sin_la_zona_no_aplica_y_su_comando_la_baja(client, zones):
    first = post_bands(client)
    extra = urban_extra(first)
    assert extra["status"] == "not_applicable"
    found = re.fullmatch(
        r"faltan los contornos de la ciudad de la zona\. Para arreglarlo: "
        r"uv run scripts/descargar_ciudades\.py --bbox (\S+) (\S+) (\S+) (\S+) "
        r"--zona zona-\d+\.\d\dN-\d+\.\d\dO",  # el nombre, por el centro
        extra["reason"],
    )
    assert found, extra["reason"]
    west, south, east, north = (float(v) for v in found.groups())
    # La caja de la imagen, redondeada hacia fuera a la milésima de grado (unos 100 m).
    corners = [lonlat(c, r) for c, r in ((0, 0), (W, 0), (W, H), (0, H))]
    lons, lats = [c[0] for c in corners], [c[1] for c in corners]
    assert min(lons) - 0.001 <= west <= min(lons) and max(lons) <= east <= max(lons) + 0.001
    assert min(lats) - 0.001 <= south <= min(lats) and max(lats) <= north <= max(lats) + 0.001

    # Lo que deja el comando: la zona con la caja del comando y su margen. La subida siguiente ya la usa.
    write_zone(zones, FEATURES, bbox=list(download_script().caja_con_margen((west, south, east, north))))
    again = client.post(
        "/api/analyses",
        files=[("files", ("bandas.tif", bands_tif(scene_dn(), BANDS), "image/tiff"))],
        data={"external_sources": ["settlements"]},
    ).json()
    assert again["id"] == first["id"]
    later = client.get(f"/api/analyses/{first['id']}").json()
    assert urban_extra(later)["status"] == "done"
    assert np.array_equal(drawn(context(later)["urban"]["pixel"]), URBAN)


def test_una_zona_que_no_cubre_la_imagen_entera_no_sirve(client, zones):
    west, north = lonlat(0, 0)
    east, south = lonlat(W / 2, H)  # la mitad oeste
    write_zone(zones, FEATURES, bbox=[west - 0.01, south - 0.01, east, north + 0.01])
    extra = urban_extra(post_bands(client))
    assert extra["status"] == "not_applicable"
    assert extra["reason"].startswith("faltan los contornos de la ciudad de la zona. Para arreglarlo: ")


# --- Con datos reales -------------------------------------------------------------------------------------

# Los pueblos del incendio, con sus puntos del IGN (`data/external/nucleos/`), y Madrid, al este de la imagen
# (la Puerta del Sol).
PLACES = {
    "San Martín de Valdeiglesias": (-4.397571425, 40.36193144),
    "Pelayos de la Presa": (-4.334255954, 40.35927087),
    "Navas del Rey": (-4.251577277, 40.38409945),
    "Madrid": (-3.7038, 40.4168),
}


@pytest.mark.slow
def test_en_avila_madrid_situado_salen_los_pueblos_del_incendio_y_madrid(tmp_path, monkeypatch):
    from tests.acceptance.cases import REPO
    from wildfire.extras import RegistrationExtra
    from wildfire.inputs import InputFile
    from wildfire.pipeline import AnalysisOptions, parse_date, parse_external_sources, run_analysis

    monkeypatch.setattr(pipeline, "EXTRAS", (RegistrationExtra(), UrbanExtra()))
    pair = REPO / "data/reto/madrid-avila"
    paths = sorted(pair.glob("*_True_color.jpg")) + sorted(pair.glob("*_SWIR.jpg"))
    options = AnalysisOptions(
        external_sources=parse_external_sources(["reference_library", "settlements"]),
        date=parse_date("2026-07-26"),
    )
    files = [InputFile(path.name, path.read_bytes()) for path in paths]
    analysis = json.loads(run_analysis(files, None, tmp_path / "analisis", options=options).model_dump_json())
    assert analysis["georeference"] is not None, "el registro no ha situado Ávila-Madrid"
    extra = urban_extra(analysis)
    if extra["status"] != "done":
        pytest.fail(f"la ciudad: {extra['status']}, {extra['reason']}", pytrace=False)
    assert extra["reason"] is None  # bajo su presupuesto
    urban = context(analysis)["urban"]
    height, width = analysis["grid"]["height"], analysis["grid"]["width"]
    shapes = [({"type": "Polygon", "coordinates": rings}, 1) for rings in urban["pixel"]["coordinates"]]
    mask = np.asarray(rasterize(shapes, out_shape=(height, width), dtype="uint8"), bool)
    geo = analysis["georeference"]
    a, b, c, d, e, f = geo["transform"]
    xy = reproject(LONLAT, geo["crs"], np.array(list(PLACES.values())))
    cols, rows = np.floor((xy - (c, f)) @ np.linalg.inv(np.array([[a, b], [d, e]])).T).astype(int).T
    assert {name: bool(mask[row, col]) for name, col, row in zip(PLACES, cols, rows, strict=True)} == {
        name: True for name in PLACES
    }
