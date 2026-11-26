"""Las carreteras afectadas con el par oficial de Ávila-Madrid situado por registro, lenta: con
nuestro perímetro del incendio y con el de Copernicus EMS del 26 jul, en el dominio que EMS analizó, y el
tiempo de la lógica.

- El par se analiza por la CLI con la biblioteca de referencia, como en el reto. Las carreteras son las de la
  zona de la Sierra Oeste que baja `scripts/descargar_carreteras.py`.
- Las dos líneas salen igual: la nuestra es la del análisis, y la de EMS, la misma
  función (`fire_perimeter`) sobre su área quemada (AOI02_DEL_M2 y AOI03_DEL_M2), con la escena situada.
- El dominio de EMS es su AOI dentro de las huellas de sus imágenes, sin lo que no analizó. Una carretera la
  corta una línea si alguno de sus cortes cae en él. Una vía sin `ref` ni `name` va sola, y una misma
  carretera sin nombre puede llegar en varias: se cuentan aparte las que tienen nombre.

Medido el 15 oct a las 17:40 en el PC de desarrollo: de las carreteras con nombre, 25 las cortan las dos
líneas, 2 solo la nuestra y 4 solo la de EMS; con las vías sin nombre, 35, 13 y 11. `affected_roads` tarda
0,2 s.
"""

import dataclasses
import json
import time
from pathlib import Path
from typing import cast

import numpy as np
import pytest
import shapely
from rasterio.features import rasterize

from tests.acceptance.cases import EMS, REPO
from wildfire.cli import main as cli
from wildfire.core.measures.fire_perimeter import fire_perimeter
from wildfire.core.measures.ground import Ground, ground_of, lonlat_box
from wildfire.core.measures.vectorize import Polygon
from wildfire.core.models import Analysis, Layer, MultiPolygon
from wildfire.core.scene import BoolArray, Georeference, Scene
from wildfire.extras.base import layer_levels
from wildfire.inputs import InputFile, load
from wildfire.roads import ROADS_DIR, AffectedRoad, affected_roads, find_zone, with_margin

pytestmark = pytest.mark.slow

PAIR = REPO / "data/reto/madrid-avila"
ZONE = ROADS_DIR / "sierra-oeste-2026.geojson"
PRODUCTS = ("AOI02_DEL_M2", "AOI03_DEL_M2")
LOGIC_BUDGET_S = 1.5  # la lógica, con las máscaras y los polígonos ya hechos: unas 6 veces lo medido


def _files() -> list[Path]:
    return sorted(PAIR.glob("*_True_color.jpg")) + sorted(PAIR.glob("*_SWIR.jpg"))


@pytest.fixture(scope="module")
def analysis(tmp_path_factory: pytest.TempPathFactory) -> Analysis:
    if not ZONE.exists():
        pytest.skip(f"falta la zona: uv run scripts/descargar_carreteras.py ({ZONE})")
    out = tmp_path_factory.mktemp("avila-madrid")
    args = ["analyze", *map(str, _files()), "--external", "reference_library", "--date", "2026-07-26"]
    assert cli([*args, "-o", str(out)]) == 0
    result = Analysis.model_validate_json((out / "analysis.json").read_text(encoding="utf-8"))
    assert result.georeference is not None, "el registro no ha situado Ávila-Madrid"
    return result


@pytest.fixture(scope="module")
def scene(analysis: Analysis) -> Scene:
    """La escena del par con la georreferencia y la escala del registro: la del análisis situado."""
    geo = analysis.georeference
    assert geo is not None
    loaded = load([InputFile(path.name, path.read_bytes()) for path in _files()], None)
    a, b, c, d, e, f = geo.transform
    situated = Georeference(geo.crs, (a, b, c, d, e, f), "registration")
    return dataclasses.replace(loaded, georeference=situated, scale_m=analysis.scale_m)


def polygons(multi: MultiPolygon) -> list[Polygon]:
    """Un MultiPolygon del contrato como los polígonos que recibe la lógica: exterior y huecos."""
    return [[np.asarray(ring, np.float64) for ring in part] for part in multi.coordinates]


def layer(analysis: Analysis, kind: str) -> Layer:
    return next(layer for layer in analysis.layers if layer.kind == kind)


def ems_layer(name: str) -> list[shapely.Geometry]:
    geometries: list[shapely.Geometry] = []
    for product in PRODUCTS:
        path = next((EMS / product).glob(f"*_{name}_v1.json"), None)
        if path is None:
            if name == "notAnalysedA":
                continue
            pytest.skip(f"falta {name} de EMS {product}: uv run scripts/descargar_ems.py EMSR900 {EMS}")
        features = json.loads(Path(path).read_text(encoding="utf-8"))["features"]
        geometries += [shapely.geometry.shape(feature["geometry"]) for feature in features]
    return geometries


def cut(roads: list[AffectedRoad], ground: Ground, domain: BoolArray) -> set[str]:
    """Las carreteras con algún corte en el dominio: por su `ref`, su `name` o, sin ninguno, su vía."""
    found: set[str] = set()
    for road in roads:
        if not road.crossings_lonlat:
            continue
        col, row = np.floor(ground.pixels(np.array(road.crossings_lonlat))).astype(int).T
        inside = (row >= 0) & (row < domain.shape[0]) & (col >= 0) & (col < domain.shape[1])
        if domain[row[inside], col[inside]].any():
            found.add(road.ref or road.name or f"vía {road.ways[0]}")
    return found


def named(keys: set[str]) -> set[str]:
    return {key for key in keys if not key.startswith("vía ")}


def test_las_carreteras_que_corta_nuestro_perimetro_las_corta_tambien_el_de_ems(
    analysis: Analysis, scene: Scene
):
    ground = ground_of(scene)
    assert ground is not None
    shape = (scene.height, scene.width)
    burned = layer_levels(analysis, "burned_area", shape) > 0
    ours_fp = layer(analysis, "burned_area").fire_perimeter
    assert ours_fp is not None
    perimeter = polygons(ours_fp.pixel)
    fire_contours = layer(analysis, "active_fire").contours
    assert fire_contours is not None
    fire = [polygon for feature in fire_contours.pixel.features for polygon in polygons(feature.geometry)]

    # La caja del perímetro del incendio, con el margen del script, la cubre la zona de la Sierra Oeste
    rings = np.concatenate([ring for polygon in perimeter for ring in polygon])
    zone = find_zone(ROADS_DIR, with_margin(lonlat_box(ground.lonlat(rings))))
    assert zone is not None and zone.name == "sierra-oeste-2026"

    start = time.perf_counter()
    ours = affected_roads(zone.roads, ground, perimeter, burned, fire)
    elapsed = time.perf_counter() - start

    def raster(geometries: list[shapely.Geometry]) -> BoolArray:
        pixels = [shapely.transform(g, ground.pixels) for g in geometries]
        return cast(np.ndarray, rasterize([(g, 1) for g in pixels], out_shape=shape, dtype="uint8")) > 0

    not_analysed = ems_layer("notAnalysedA")
    domain = raster(ems_layer("areaOfInterestA")) & raster(ems_layer("imageFootprintA"))
    if not_analysed:
        domain &= ~raster(not_analysed)
    ems_burned = raster(ems_layer("observedEventA"))
    ems_fp = fire_perimeter(ems_burned, scene)
    assert ems_fp is not None
    ems = affected_roads(zone.roads, ground, polygons(ems_fp.pixel), ems_burned, [])

    by_us, by_ems = cut(ours, ground, domain), cut(ems, ground, domain)
    assert {"M-501", "AV-502", "AV-902", "N-403"} <= by_us & by_ems  # las principales del incendio
    assert len(named(by_us) - by_ems) <= 4  # el 15 oct, 2
    assert len(named(by_us) & by_ems) >= 0.75 * len(named(by_ems))  # el 15 oct, 25 de 29
    assert len(by_us & by_ems) >= 0.65 * len(by_ems)  # con las vías sin nombre, 35 de 46
    assert elapsed < LOGIC_BUDGET_S
