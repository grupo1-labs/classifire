"""Seam del contrato: el esquema de la API y los tipos de la web no pueden divergir en silencio."""

import json
from dataclasses import dataclass, field, replace
from datetime import date, time
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from tests.helpers import make_scene
from wildfire.api import create_app
from wildfire.core.analysis import analyze
from wildfire.core.detectors import LEVEL_CODES, Detection, DetectionContext, Requirements
from wildfire.core.measures.fire_perimeter import fire_perimeter
from wildfire.core.models import (
    AcquisitionDate,
    AcquisitionTime,
    Analysis,
    ContextLayer,
    Contours,
    Extra,
    FeatureCollection,
    Georeference,
    ImageRef,
    Images,
    Layer,
    LayerKind,
    LayerMeasures,
    LevelArea,
    MapImage,
    MapImages,
    Measure,
    MultiPolygon,
    Nearby,
    NearbySettlement,
    NewAreaDirection,
    NewBurnedArea,
    Plume,
    PreviousScene,
    SmokeDirection,
    Unseen,
)
from wildfire.core.scene import Scene
from wildfire.core.timing import Stopwatch

REPO = Path(__file__).resolve().parents[3]
OPENAPI_FILE = REPO / "frontend" / "src" / "api" / "openapi.json"


def test_el_openapi_en_git_es_el_que_genera_la_api():
    generated = create_app(results_dir=Path("/nonexistent")).openapi()
    committed = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))
    assert generated == committed, "El contrato ha cambiado: ejecuta `make types` y sube el resultado."


def test_el_esquema_publicado_trae_lo_acordado_para_la_version_1_1_0():
    schemas = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))["components"]["schemas"]
    direction, plume = schemas["SmokeDirection"], schemas["Plume"]
    assert set(direction["required"]) == {"toward_deg", "uncertainty_deg", "reference", "plumes"}
    assert direction["properties"]["reference"]["enum"] == ["image", "true_north"]
    assert set(plume["required"]) == {"toward_deg", "uncertainty_deg", "source_px", "smoke_px"}
    reasons = schemas["FeatureProperties"]["properties"]["reasons"]["items"]["enum"]
    assert reasons == ["clipped", "jpeg", "edge", "under_smoke", "growth_only", "gap_filled"]
    # Solo añade campos, y con valor por defecto: un análisis 1.0.0 sigue siendo válido.
    analysis = schemas["Analysis"]
    assert {"smoke_direction", "assumed_scale_m"} <= set(analysis["properties"])
    assert not {"smoke_direction", "assumed_scale_m"} & set(analysis["required"])
    assert "wind_from_deg" not in json.dumps(schemas)


def test_la_direccion_del_humo_siempre_sale_entre_0_y_360():
    # La media circular de R06 (`% 360`) da 360.0 con dos plumas a 350° y 10°: es 0°, no un error que
    # tumbe el análisis. Un ángulo negativo o de más de una vuelta también se lleva a [0, 360).
    for raw, expected in ((360.0, 0.0), (-1e-15, 0.0), (-30.0, 330.0), (370.0, 10.0)):
        plume = Plume(toward_deg=raw, uncertainty_deg=30.0, source_px=(0, 0), smoke_px=(1, 1))
        direction = SmokeDirection(toward_deg=raw, uncertainty_deg=30.0, reference="image", plumes=[plume])
        assert plume.toward_deg == direction.toward_deg == pytest.approx(expected), raw


def test_una_medida_sin_horquilla_ni_cota_no_valida():
    # Nunca un número suelto: cada cifra lleva su horquilla, su cota o las dos.
    loose = {"value": 6848.0, "unit": "ha", "range": None, "bound": None}
    with pytest.raises(ValidationError, match="sin horquilla ni cota"):
        Measure.model_validate(loose)
    Measure.model_validate({**loose, "range": (6000.0, 7700.0)})
    Measure.model_validate({**loose, "unit": "m", "bound": "lower"})


@dataclass(frozen=True)
class SmokeWithPlume:
    """Un detector de humo de prueba que encuentra una pluma de 32° (la del frente sintético de R06)."""

    kind: LayerKind = "smoke"
    name: str = "plume"
    requirements: Requirements = field(default_factory=Requirements)

    def detect(self, scene: Scene, context: DetectionContext) -> Detection:
        mask = np.zeros(scene.valid.shape, bool)
        mask[0, 2:] = True
        plume = Plume(toward_deg=32.0, uncertainty_deg=30.0, source_px=(1.5, 2.5), smoke_px=(3.0, 0.5))
        direction = SmokeDirection(toward_deg=32.0, uncertainty_deg=30.0, reference="image", plumes=[plume])
        level = (mask * LEVEL_CODES["nominal"]).astype(np.uint8)
        return Detection(mask=mask, level=level, method="prueba", smoke_direction=direction)


def test_un_analisis_con_direccion_del_humo_cumple_el_contrato():
    images = Images(
        true_color=ImageRef(path="true_color.png", width=4, height=3),
        swir=ImageRef(path="swir.png", width=4, height=3),
    )
    analysis = analyze(
        make_scene({"B12": np.zeros((3, 4))}),
        analysis_id="0" * 16,
        images=images,
        stopwatch=Stopwatch(),
        detectors=(SmokeWithPlume(),),
    )
    data = json.loads(analysis.model_dump_json())
    assert data["schema_version"] == "1.9.0"
    assert data["assumed_scale_m"] == 20
    plume = {"toward_deg": 32.0, "uncertainty_deg": 30.0, "source_px": [1.5, 2.5], "smoke_px": [3.0, 0.5]}
    assert data["smoke_direction"] == {
        "toward_deg": 32.0,
        "uncertainty_deg": 30.0,
        "reference": "image",
        "plumes": [plume],
    }
    assert Analysis.model_validate(data) == analysis


def test_el_esquema_publicado_trae_lo_acordado_para_la_version_1_2_0():
    schemas = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))["components"]["schemas"]
    analysis, georeference, extra = schemas["Analysis"], schemas["Georeference"], schemas["Extra"]
    new = {"georeference", "external_sources", "acquisition_date", "map_images"}
    assert new <= set(analysis["properties"])
    assert not new & set(analysis["required"])
    sources = analysis["properties"]["external_sources"]["items"]["enum"]
    assert sources[:3] == ["reference_library", "ems", "basemap"]  # los extras añaden las suyas (1.5.0)
    assert georeference["properties"]["source"]["enum"] == ["file", "declared", "registration"]
    assert set(georeference["required"]) == {
        "source",
        "crs",
        "transform",
        "corners_lonlat",
        "residual_m",
        "inliers",
        "reference_scene",
    }
    assert schemas["AcquisitionDate"]["properties"]["source"]["enum"] == ["declared", "file"]
    assert set(schemas["MapImages"]["required"]) == {"true_color", "swir"}
    assert extra["properties"]["status"]["enum"] == ["pending", "done", "not_applicable", "failed"]
    assert "seconds" in extra["properties"] and "seconds" not in extra["required"]
    contours = schemas["Contours"]["description"]
    assert contours.startswith("Uno o más polígonos por nivel, cada uno con sus motivos.")


IMAGES = Images(
    true_color=ImageRef(path="true_color.png", width=4, height=3),
    swir=ImageRef(path="swir.png", width=4, height=3),
)
CORNERS = ((-4.2, 40.5), (-4.1, 40.5), (-4.1, 40.4), (-4.2, 40.4))


def test_un_analisis_con_georreferencia_mapa_fecha_y_extras_cumple_el_contrato_1_2_0():
    scene = replace(
        make_scene({"B12": np.zeros((3, 4))}),
        acquisition_date=AcquisitionDate(value=date(2026, 7, 24), source="declared"),
    )
    analysis = analyze(scene, analysis_id="0" * 16, images=IMAGES, stopwatch=Stopwatch(), detectors=())
    # Lo que rellenan los extras y la petición: el análisis completo de un escenario 2 situado en el mapa.
    complete = analysis.model_copy(
        update={
            "georeference": Georeference(
                source="registration",
                crs="EPSG:32630",
                transform=(20.0, 0.0, 380000.0, 0.0, -20.0, 4480000.0),
                corners_lonlat=CORNERS,
                residual_m=12.5,
                inliers=230,
                reference_scene="Sierra Oeste 16 jul",
            ),
            "external_sources": ["reference_library", "ems", "basemap"],
            "map_images": MapImages(
                true_color=MapImage(path="map_true_color.png", corners_lonlat=CORNERS),
                swir=MapImage(path="map_swir.png", corners_lonlat=CORNERS),
            ),
            "extras": [
                Extra(name="registration", status="done", reason=None, seconds=4.2),
                Extra(name="map_images", status="failed", reason="ValueError: sin memoria", seconds=0.3),
            ],
        }
    )
    data = json.loads(complete.model_dump_json())
    assert data["schema_version"] == "1.9.0"
    assert data["acquisition_date"] == {
        "value": "2026-07-24",
        "source": "declared",
        "time": {"utc": "11:15:00", "source": "approximate"},
    }
    assert data["georeference"]["corners_lonlat"][0] == [-4.2, 40.5]
    corners = [list(c) for c in CORNERS]
    assert data["map_images"]["swir"] == {"path": "map_swir.png", "corners_lonlat": corners}
    assert data["extras"][1] == {
        "name": "map_images",
        "status": "failed",
        "reason": "ValueError: sin memoria",
        "seconds": 0.3,
    }
    assert Analysis.model_validate(data) == complete


def test_un_analisis_1_1_0_sin_los_campos_nuevos_sigue_siendo_valido():
    # Sin capas: un análisis con cifras sueltas, como los de antes, ya no valida.
    analysis = analyze(
        make_scene({"B12": np.zeros((3, 4))}),
        analysis_id="0" * 16,
        images=IMAGES,
        stopwatch=Stopwatch(),
        detectors=(),
    )
    data = json.loads(
        analysis.model_copy(
            update={"extras": [Extra(name="x", status="done", reason=None)]}
        ).model_dump_json()
    )
    for key in ("georeference", "external_sources", "acquisition_date", "map_images"):
        del data[key]
    del data["extras"][0]["seconds"]
    old = Analysis.model_validate(data)
    assert old.georeference is None and old.external_sources == [] and old.acquisition_date is None
    assert old.map_images is None and old.extras[0].seconds is None


def test_el_esquema_publicado_trae_lo_acordado_para_la_version_1_3_0():
    schemas = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))["components"]["schemas"]
    layer, intensity = schemas["Layer"], schemas["Intensity"]
    assert "intensity" in layer["properties"] and "intensity" not in layer["required"]
    assert set(intensity["required"]) == {"method", "reason", "by_class", "most_intense"}
    # La intensidad es otra dimensión que el nivel: su propio tipo, que no comparte nombres con él.
    assert schemas["IntensityArea"]["properties"]["intensity"]["enum"] == ["high", "medium", "low"]
    assert schemas["FeatureProperties"]["properties"]["level"]["enum"] == ["high", "nominal", "low"]
    component = schemas["IntenseComponent"]
    assert set(component["required"]) == set(schemas["Component"]["required"]) | {"high_pixels"}


def test_una_capa_1_2_0_sin_intensidad_sigue_siendo_valida():
    layer = Layer(
        id="active_fire-seed-growth",
        kind="active_fire",
        detector="seed-growth",
        method="",
        status="not_applicable",
        reason="Falta la banda B12 en la escena.",
        contours=None,
        measures=None,
        warnings=[],
    )
    data = json.loads(layer.model_dump_json())
    assert data["intensity"] is None
    del data["intensity"]
    assert Layer.model_validate(data) == layer


def test_el_esquema_publicado_trae_lo_acordado_para_la_version_1_4_0():
    schemas = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))["components"]["schemas"]
    acquisition, hour = schemas["AcquisitionDate"], schemas["AcquisitionTime"]
    # La hora, con valor por defecto: una fecha 1.3.0 sigue siendo válida.
    assert set(acquisition["required"]) == {"value", "source"}
    assert acquisition["properties"]["time"]["anyOf"] == [
        {"$ref": "#/components/schemas/AcquisitionTime"},
        {"type": "null"},
    ]
    assert acquisition["properties"]["source"]["enum"] == ["declared", "file"]
    # La hora va siempre con su origen, que puede no ser el de la fecha.
    assert set(hour["required"]) == {"utc", "source"}
    assert (hour["properties"]["utc"]["type"], hour["properties"]["utc"]["format"]) == ("string", "time")
    assert hour["properties"]["source"]["enum"] == ["file", "declared", "approximate"]


def test_una_fecha_1_3_0_sin_hora_sigue_siendo_valida_y_una_hora_sin_su_origen_no():
    old = AcquisitionDate.model_validate({"value": "2026-07-24", "source": "declared"})
    assert old.time is None
    with pytest.raises(ValidationError):
        AcquisitionDate.model_validate({"value": "2026-07-24", "source": "file", "time": {"utc": "11:20:08"}})


def test_el_esquema_publicado_trae_lo_acordado_para_la_version_1_5_0():
    schemas = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))["components"]["schemas"]
    analysis = schemas["Analysis"]
    # Qué hay cerca, con valor por defecto: un análisis 1.4.0 sigue siendo válido.
    assert "nearby" in analysis["properties"] and "nearby" not in analysis["required"]
    sources = analysis["properties"]["external_sources"]["items"]["enum"]
    assert sources[:4] == ["reference_library", "ems", "basemap", "settlements"]  # y detrás, las de 1.6.0
    assert set(schemas["Nearby"]["required"]) == {"radius_m", "attribution", "settlements"}
    settlement = schemas["NearbySettlement"]
    assert set(settlement["required"]) == {
        "name",
        "lonlat",
        "distance",
        "bearing_deg",
        "front_lonlat",
        "population",
        "population_year",
        "in_burned_area",
    }
    assert settlement["properties"]["distance"] == {
        "$ref": "#/components/schemas/Measure",
        "description": settlement["properties"]["distance"]["description"],
    }
    bearing = settlement["properties"]["bearing_deg"]
    assert (bearing["minimum"], bearing["exclusiveMaximum"]) == (0, 360)


def test_un_analisis_1_4_0_sigue_siendo_valido_y_uno_con_lo_que_hay_cerca_cumple_el_contrato_1_5_0():
    analysis = analyze(
        make_scene({"B12": np.zeros((3, 4))}),
        analysis_id="0" * 16,
        images=IMAGES,
        stopwatch=Stopwatch(),
        detectors=(),
    )
    data = json.loads(analysis.model_dump_json())
    assert (data["schema_version"], data["nearby"]) == ("1.9.0", None)
    del data["nearby"]
    assert Analysis.model_validate(data).nearby is None

    pelayos = NearbySettlement(
        name="Pelayos de la Presa",
        lonlat=(-4.334256, 40.359271),
        distance=Measure(value=700, unit="m", range=(680, 720), bound=None),
        bearing_deg=-48.0,  # el contrato lo deja en [0, 360)
        front_lonlat=(-4.328123, 40.355031),
        population=3106,
        population_year=2024,
        in_burned_area=False,
    )
    nearby = Nearby(radius_m=10_000, attribution="IGN · INE 2024", settlements=[pelayos])
    complete = analysis.model_copy(update={"nearby": nearby})
    data = json.loads(complete.model_dump_json())
    assert data["nearby"]["settlements"][0]["bearing_deg"] == 312.0
    assert data["nearby"]["settlements"][0]["distance"] == {
        "value": 700.0,
        "unit": "m",
        "range": [680.0, 720.0],
        "bound": None,
    }
    assert Analysis.model_validate(data) == complete


def test_el_esquema_publicado_trae_lo_acordado_para_la_version_1_6_0():
    schemas = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))["components"]["schemas"]
    analysis, images = schemas["Analysis"], schemas["MapImages"]
    # El área nueva y la imagen de antes, con valor por defecto: un análisis 1.5.0 sigue siendo válido.
    assert "new_burned_area" in analysis["properties"] and "new_burned_area" not in analysis["required"]
    assert "previous_true_color" in images["properties"] and "previous_true_color" not in images["required"]
    sources = analysis["properties"]["external_sources"]["items"]["enum"]
    assert sources == ["reference_library", "ems", "basemap", "settlements", "previous_scene"]
    assert set(schemas["NewBurnedArea"]["required"]) == {
        "previous_scene",
        "method",
        "contours",
        "measures",
        "unseen",
        "direction",
    }
    assert set(schemas["PreviousScene"]["required"]) == {"name", "acquisition_date"}
    assert set(schemas["Unseen"]["required"]) == {"contours", "area", "no_data_area", "cloud_area"}
    direction = schemas["NewAreaDirection"]
    assert set(direction["required"]) == {"toward_deg", "from_lonlat", "to_lonlat"}
    toward = direction["properties"]["toward_deg"]
    assert (toward["minimum"], toward["exclusiveMaximum"]) == (0, 360)


def test_un_analisis_1_5_0_sigue_siendo_valido_y_uno_con_el_area_nueva_cumple_el_contrato_1_6_0():
    images = MapImages(
        true_color=MapImage(path="map_true_color.webp", corners_lonlat=CORNERS),
        swir=MapImage(path="map_swir.webp", corners_lonlat=CORNERS),
    )
    analysis = analyze(
        make_scene({"B12": np.zeros((3, 4))}),
        analysis_id="0" * 16,
        images=IMAGES,
        stopwatch=Stopwatch(),
        detectors=(),
    ).model_copy(update={"map_images": images})
    data = json.loads(analysis.model_dump_json())
    assert (data["schema_version"], data["new_burned_area"]) == ("1.9.0", None)
    assert data["map_images"]["previous_true_color"] is None
    del data["new_burned_area"], data["map_images"]["previous_true_color"]
    old = Analysis.model_validate(data)
    assert old.new_burned_area is None and old.map_images and old.map_images.previous_true_color is None

    area = Measure(value=24.0, unit="ha", range=(20.16, 28.16), bound=None)
    part = Measure(value=6.0, unit="ha", range=(4.16, 8.16), bound=None)
    empty = Contours(pixel=FeatureCollection(features=[]), lonlat=FeatureCollection(features=[]))
    new = NewBurnedArea(
        previous_scene=PreviousScene(
            name="sierra-oeste-2026/2026-07-23_S2A",
            acquisition_date=AcquisitionDate(
                value=date(2026, 7, 23),
                source="file",
                time=AcquisitionTime(utc=time(11, 10, 20), source="file"),
            ),
        ),
        method="Nuestro detector de área quemada sobre la escena anterior.",
        contours=empty,
        measures=LayerMeasures(
            area=area,
            perimeter=Measure(value=2000.0, unit="m", range=None, bound="lower"),
            by_level=[LevelArea(level="high", area=area)],
            component_count=1,
            components=[],
        ),
        unseen=Unseen(contours=empty, area=area, no_data_area=part, cloud_area=part),
        direction=NewAreaDirection(toward_deg=-271.25, from_lonlat=(-4.40, 40.40), to_lonlat=(-4.38, 40.40)),
    )
    before = MapImage(path="map_previous_true_color.webp", corners_lonlat=CORNERS)
    complete = analysis.model_copy(
        update={
            "new_burned_area": new,
            "map_images": images.model_copy(update={"previous_true_color": before}),
        }
    )
    data = json.loads(complete.model_dump_json())
    assert data["new_burned_area"]["direction"]["toward_deg"] == 88.75  # el contrato lo deja en [0, 360)
    assert data["new_burned_area"]["previous_scene"]["acquisition_date"]["time"]["utc"] == "11:10:20"
    assert data["map_images"]["previous_true_color"]["path"] == "map_previous_true_color.webp"
    assert Analysis.model_validate(data) == complete


def test_el_esquema_publicado_trae_lo_acordado_para_la_version_1_7_0():
    images = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))["components"]["schemas"]["MapImages"]
    # La imagen sin humo, con valor por defecto: un análisis 1.6.0 sigue siendo válido.
    assert "smoke_free" in images["properties"] and "smoke_free" not in images["required"]
    assert images["properties"]["smoke_free"]["anyOf"] == [
        {"$ref": "#/components/schemas/MapImage"},
        {"type": "null"},
    ]
    assert "no es una foto" in images["properties"]["smoke_free"]["description"]


def test_un_analisis_1_6_0_sigue_siendo_valido_y_uno_con_la_imagen_sin_humo_cumple_el_contrato_1_7_0():
    images = MapImages(
        true_color=MapImage(path="map_true_color.webp", corners_lonlat=CORNERS),
        swir=MapImage(path="map_swir.webp", corners_lonlat=CORNERS),
    )
    analysis = analyze(
        make_scene({"B12": np.zeros((3, 4))}),
        analysis_id="0" * 16,
        images=IMAGES,
        stopwatch=Stopwatch(),
        detectors=(),
    ).model_copy(update={"map_images": images})
    data = json.loads(analysis.model_dump_json())
    assert (data["schema_version"], data["map_images"]["smoke_free"]) == ("1.9.0", None)
    del data["map_images"]["smoke_free"]
    old = Analysis.model_validate(data)
    assert old.map_images and old.map_images.smoke_free is None

    clear = MapImage(path="map_smoke_free.webp", corners_lonlat=CORNERS)
    with_clear = images.model_copy(update={"smoke_free": clear})
    complete = analysis.model_copy(update={"map_images": with_clear})
    data = json.loads(complete.model_dump_json())
    assert data["map_images"]["smoke_free"] == {
        "path": "map_smoke_free.webp",
        "corners_lonlat": [list(c) for c in CORNERS],
    }
    assert Analysis.model_validate(data) == complete
    # Todas las imágenes del mapa, también la sin humo: el precálculo las reduce todas.
    assert [i.path for i in with_clear.all()] == [
        "map_true_color.webp",
        "map_swir.webp",
        "map_smoke_free.webp",
    ]


def test_el_esquema_publicado_trae_lo_acordado_para_la_version_1_8_0():
    schemas = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))["components"]["schemas"]
    layer, line = schemas["Layer"], schemas["FirePerimeter"]
    # El perímetro del incendio, con valor por defecto: un análisis 1.7.0 sigue siendo válido.
    assert "fire_perimeter" in layer["properties"] and "fire_perimeter" not in layer["required"]
    assert layer["properties"]["fire_perimeter"]["anyOf"] == [
        {"$ref": "#/components/schemas/FirePerimeter"},
        {"type": "null"},
    ]
    assert set(line["required"]) == {"pixel", "lonlat", "length", "parts", "outside", "method"}
    for name in ("length", "outside"):
        assert line["properties"][name]["$ref"] == "#/components/schemas/Measure", name
    assert line["properties"]["pixel"]["$ref"] == "#/components/schemas/MultiPolygon"


def test_un_analisis_1_7_0_sigue_siendo_valido_y_uno_con_el_perimetro_del_incendio_cumple_el_contrato_1_8_0():
    scene = make_scene({"B12": np.zeros((3, 4))}, scale_m=1000)  # a 1000 m/px, un píxel ya son 100 ha
    burned = np.zeros((3, 4), bool)
    burned[1, 1:3] = True
    detectors = (Marked(kind="burned_area", mask=burned),)
    analysis = analyze(scene, analysis_id="0" * 16, images=IMAGES, stopwatch=Stopwatch(), detectors=detectors)
    data = json.loads(analysis.model_dump_json())
    assert data["schema_version"] == "1.9.0"
    del data["layers"][0]["fire_perimeter"]
    assert Analysis.model_validate(data).layers[0].fire_perimeter is None

    line = fire_perimeter(burned, scene)
    layer = analysis.layers[0].model_copy(update={"fire_perimeter": line})
    complete = analysis.model_copy(update={"layers": [layer]})
    data = json.loads(complete.model_dump_json())
    got = data["layers"][0]["fire_perimeter"]
    assert (got["parts"], got["length"]["unit"], got["length"]["bound"], got["outside"]["value"]) == (
        1,
        "m",
        None,
        0,
    )
    assert got["lonlat"] is None and got["pixel"]["type"] == "MultiPolygon"
    assert Analysis.model_validate(data) == complete


def test_el_esquema_publicado_trae_lo_acordado_para_la_version_1_9_0():
    schemas = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))["components"]["schemas"]
    analysis, context = schemas["Analysis"], schemas["ContextLayer"]
    # Las capas de contexto, aparte de las del incendio y con valor por defecto: un análisis 1.8.0 sigue
    # siendo válido, y la web sin ellas no cambia.
    assert "context_layers" in analysis["properties"] and "context_layers" not in analysis["required"]
    assert analysis["properties"]["context_layers"]["items"] == {"$ref": "#/components/schemas/ContextLayer"}
    required = {"kind", "method", "status", "reason", "pixel", "lonlat", "area", "warnings"}
    assert set(context["required"]) == required
    assert context["properties"]["kind"]["enum"] == ["water", "urban"]
    assert context["properties"]["pixel"]["anyOf"] == [
        {"$ref": "#/components/schemas/MultiPolygon"},
        {"type": "null"},
    ]
    assert schemas["Layer"]["properties"]["kind"]["enum"] == ["active_fire", "burned_area", "smoke"]


def test_un_analisis_1_8_0_sigue_siendo_valido_y_uno_con_capas_de_contexto_cumple_el_contrato_1_9_0():
    analysis = analyze(
        make_scene({"B12": np.zeros((3, 4))}),
        analysis_id="0" * 16,
        images=IMAGES,
        stopwatch=Stopwatch(),
        detectors=(),
    )
    data = json.loads(analysis.model_dump_json())
    assert data["schema_version"] == "1.9.0"
    assert [(c["kind"], c["status"]) for c in data["context_layers"]] == [("water", "not_applicable")]
    del data["context_layers"]
    assert Analysis.model_validate(data).context_layers == []

    # La ciudad, como la rellenará su extra: con la imagen situada, en lon/lat.
    square = [[(1.0, 1.0), (3.0, 1.0), (3.0, 2.0), (1.0, 2.0), (1.0, 1.0)]]
    urban = ContextLayer(
        kind="urban",
        method="Zonas residenciales, industriales y comerciales de OpenStreetMap.",
        status="ok",
        reason=None,
        pixel=MultiPolygon(coordinates=[square]),
        lonlat=MultiPolygon(coordinates=[[[(-4.2, 40.5), (-4.1, 40.5), (-4.1, 40.4), (-4.2, 40.5)]]]),
        area=Measure(value=2.0, unit="ha", range=(0.0, 12.0), bound=None),
        warnings=[],
    )
    complete = analysis.model_copy(update={"context_layers": [*analysis.context_layers, urban]})
    data = json.loads(complete.model_dump_json())
    ring = [[1.0, 1.0], [3.0, 1.0], [3.0, 2.0], [1.0, 2.0], [1.0, 1.0]]
    assert data["context_layers"][1]["pixel"] == {"type": "MultiPolygon", "coordinates": [[ring]]}
    assert Analysis.model_validate(data) == complete


@dataclass(frozen=True)
class Marked:
    """Un detector de prueba que marca la máscara que se le da, toda en nivel alto."""

    kind: LayerKind
    mask: np.ndarray
    name: str = "marked"
    requirements: Requirements = field(default_factory=Requirements)

    def detect(self, scene: Scene, context: DetectionContext) -> Detection:
        level = (self.mask * LEVEL_CODES["high"]).astype(np.uint8)
        return Detection(mask=self.mask, level=level, method="prueba")
