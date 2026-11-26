"""API: el área nueva desde la escena anterior (extra `new_burned_area`), con unas bandas sintéticas
de ahora y una escena anterior de prueba, en la misma malla, con lo que ya estaba quemado, nubes y un trozo
sin dato."""

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tests.api.test_map_images import fetch_image
from tests.helpers import png_pair
from tests.inputs.synthetic import cb_optimized, to_dn
from tests.inputs.test_bands import UTM, UTM_20M, bands_tif, dn_of
from wildfire import pipeline
from wildfire.api import create_app
from wildfire.core.analysis import analyze
from wildfire.core.detectors import DetectionContext, NotApplicable, Requirements
from wildfire.core.measures.ground import LONLAT, reproject
from wildfire.core.models import ImageRef, Images, LayerKind
from wildfire.core.scene import Scene
from wildfire.core.timing import Stopwatch
from wildfire.extras import ExtraContext, MapImagesExtra, NewBurnedAreaExtra
from wildfire.extras import NotApplicable as ExtraNotApplicable
from wildfire.inputs import InputFile, load

NOW_BANDS = ("B02", "B03", "B04", "B8A", "B12")
THEN_BANDS = (*NOW_BANDS, "SCL")
NOW_TAGS = {"ACQUISITION_DATETIME": "2026-07-24T11:20:00Z"}
THEN_TAGS = {"ACQUISITION_DATETIME": "2026-07-23T11:10:20Z"}
# Vegetación sana; la semilla física de fuego activo (B12 ≥ 0,35 y B12/B8A = 6), que también es quemado; el
# quemado con carbón (NBR = −0,33), sin fuego; y una nube, clara en todas las bandas (NBR = +0,16).
VEGETATION = {"B02": 0.04, "B03": 0.07, "B04": 0.05, "B8A": 0.3, "B12": 0.1}
LEGEND = {
    ".": {},
    "F": {"B12": 0.6, "B8A": 0.1},
    "Q": {"B8A": 0.1, "B12": 0.2},
    "N": {"B02": 0.5, "B03": 0.5, "B04": 0.5, "B8A": 0.55, "B12": 0.4},
}
SCL = {".": 4, "F": 4, "Q": 4, "N": 9}  # la clase 9 de la SCL: nube de probabilidad alta

# 80 × 60 px de 20 m en la UTM 30N (la afín de `UTM_20M`): 0,04 ha por píxel.
H, W = 60, 80
X0, Y0 = UTM_20M[2], UTM_20M[5]
# Ahora (24 jul): lo quemado y, encima, el fuego.
BURNED_NOW = np.s_[20:50, 10:70]
FIRE = np.s_[20:30, 45:55]
# Entonces (23 jul): lo que ya estaba quemado, una nube sobre lo que hoy está quemado y la esquina sureste
# fuera de su pasada, sin dato.
BURNED_THEN = np.s_[20:50, 10:40]
CLOUD_THEN = np.s_[20:35, 60:70]
NO_DATA_THEN = np.s_[35:60, 60:80]
# Lo que sale: el área nueva, columnas 40–59 (30 × 20 px = 24 ha), y lo que no se vio entonces, columnas 60–69
# (30 × 10 px = 12 ha: 6 bajo la nube y 6 sin dato).
# El norte y el este de la cuadrícula, desde el norte geográfico: la cuadrícula de la UTM 30N gira −1,27° a
# 4,95° O (ver test_nearby.py).
GRID_NORTH_DEG, GRID_EAST_DEG = 358.73, 88.73


def dn_from(grid: np.ndarray, bands: tuple[str, ...]) -> np.ndarray:
    """Los DN de las bandas de una cuadrícula de letras de `LEGEND`; la SCL, de `SCL`."""
    refl = np.stack([np.full(grid.shape, VEGETATION.get(band, 0.0), np.float32) for band in bands])
    for char, values in LEGEND.items():
        for band, value in values.items():
            refl[bands.index(band)][grid == char] = value
    dn = dn_of(refl)
    if "SCL" in bands:
        dn[bands.index("SCL")] = np.vectorize(SCL.get)(grid)
    return dn


def now_dn() -> np.ndarray:
    grid = np.full((H, W), ".", "<U1")
    grid[BURNED_NOW] = "Q"
    grid[FIRE] = "F"
    return dn_from(grid, NOW_BANDS)


def then_dn() -> np.ndarray:
    grid = np.full((H, W), ".", "<U1")
    grid[BURNED_THEN] = "Q"
    grid[CLOUD_THEN] = "N"
    dn = dn_from(grid, THEN_BANDS)
    dn[:, NO_DATA_THEN[0], NO_DATA_THEN[1]] = 0
    return dn


def write_scene(
    folder: Path, name: str, dn: np.ndarray, tags: dict[str, str], transform=UTM_20M, bands=THEN_BANDS
) -> None:
    """Una escena como las que deja `scripts/descargar_escenas.py`: `<zona>/<fecha>_<satélite>/bandas.tif`."""
    path = folder / name / "bandas.tif"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bands_tif(dn, bands, transform=transform, tags=tags))


def lonlat(x: float, y: float) -> list[float]:
    return reproject(UTM, LONLAT, np.array([[x, y]]))[0].tolist()


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(results_dir=tmp_path / "resultados"))


@pytest.fixture
def scenes(tmp_path, monkeypatch) -> Path:
    folder = tmp_path / "sentinel2"
    monkeypatch.setattr(pipeline, "EXTRAS", (MapImagesExtra(), NewBurnedAreaExtra(folder=folder)))
    return folder


def post_bands(
    client, dn: np.ndarray, sources=("previous_scene",), tags=NOW_TAGS, date: str | None = None
) -> dict:
    files = [("files", ("bandas.tif", bands_tif(dn, NOW_BANDS, tags=tags), "image/tiff"))]
    data: dict = {"external_sources": list(sources)} | ({} if date is None else {"date": date})
    r = client.post("/api/analyses", files=files, data=data)
    assert r.status_code == 200, r.text
    return client.get(f"/api/analyses/{r.json()['id']}").json()


def new_area_extra(analysis: dict) -> dict:
    return next(e for e in analysis["extras"] if e["name"] == "new_burned_area")


def test_el_area_nueva_es_lo_quemado_que_la_escena_anterior_vio_sin_quemar_y_lo_que_no_vio_va_aparte(
    client, scenes
):
    write_scene(scenes, "prueba/2026-07-23_S2A", then_dn(), THEN_TAGS)
    analysis = post_bands(client, now_dn())
    extra = new_area_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("done", None)
    new = analysis["new_burned_area"]
    assert new["previous_scene"] == {
        "name": "prueba/2026-07-23_S2A",
        "acquisition_date": {
            "value": "2026-07-23",
            "source": "file",
            "time": {"utc": "11:10:20", "source": "file"},
        },
    }
    # 30 × 20 px; la horquilla, con el borde 1 px hacia dentro (28 × 18) y hacia fuera (32 × 22).
    area = new["measures"]["area"]
    assert (area["value"], area["unit"]) == (pytest.approx(24.0), "ha")
    assert area["range"] == pytest.approx([20.16, 28.16])

    unseen = new["unseen"]
    assert unseen["area"]["value"] == pytest.approx(12.0)  # 30 × 10 px
    assert unseen["area"]["range"] == pytest.approx([8.96, 15.36])  # 28 × 8 y 32 × 12
    assert unseen["no_data_area"]["value"] == pytest.approx(6.0)
    assert unseen["cloud_area"]["value"] == pytest.approx(6.0)

    # Del centro de lo que ya estaba quemado (columna 25, fila 35) al del área nueva (columna 50): al este.
    direction = new["direction"]
    assert direction["toward_deg"] == pytest.approx(GRID_EAST_DEG, abs=0.1)
    assert direction["from_lonlat"] == pytest.approx(lonlat(X0 + 20 * 25, Y0 - 20 * 35), abs=1e-6)
    assert direction["to_lonlat"] == pytest.approx(lonlat(X0 + 20 * 50, Y0 - 20 * 35), abs=1e-6)


def test_deja_la_true_color_de_la_escena_anterior_como_imagen_del_mapa(client, scenes):
    write_scene(scenes, "prueba/2026-07-23_S2A", then_dn(), THEN_TAGS)
    analysis = post_bands(client, now_dn())
    images = analysis["map_images"]
    before = images["previous_true_color"]
    # En la cuadrícula de la imagen: las mismas esquinas en el mapa, para compararlas con la cortina.
    assert before["corners_lonlat"] == images["true_color"]["corners_lonlat"]
    assert before["path"] not in (images["true_color"]["path"], images["swir"]["path"])
    pixels = fetch_image(client, analysis["id"], before["path"])
    h, w = pixels.shape[:2]

    def at(col: float, row: float) -> np.ndarray:
        """El píxel de la imagen del mapa donde cae el centro de un píxel de la cuadrícula (casi al norte)."""
        return pixels[int((row + 0.5) / H * h), int((col + 0.5) / W * w)].astype(int)

    assert at(70, 50)[3] == 0  # sin dato el 23: transparente
    cloud, vegetation = at(65, 27), at(20, 10)
    assert cloud[3] == vegetation[3] == 255
    assert cloud[:3].min() > 200  # la nube del 23, que hoy no está
    # La vegetación, con el L2A optimizado, como las bandas de ahora (en WebP, con algo de margen).
    expected = to_dn(cb_optimized(np.array([VEGETATION["B04"], VEGETATION["B03"], VEGETATION["B02"]])))
    np.testing.assert_allclose(vegetation[:3], expected, atol=12)


def test_sin_la_fecha_de_la_imagen_no_aplica_y_con_la_fecha_declarada_si(client, scenes):
    write_scene(scenes, "prueba/2026-07-23_S2A", then_dn(), THEN_TAGS)
    analysis = post_bands(client, now_dn(), tags=None)
    extra = new_area_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("not_applicable", "necesita la fecha de la imagen")
    assert analysis["new_burned_area"] is None
    assert analysis["map_images"]["previous_true_color"] is None

    declared = post_bands(client, now_dn(), tags=None, date="2026-07-24")
    assert new_area_extra(declared)["status"] == "done"
    assert declared["new_burned_area"]["previous_scene"]["name"] == "prueba/2026-07-23_S2A"


def test_toma_la_escena_mas_reciente_de_un_dia_anterior_que_cubre_la_imagen(client, scenes):
    far = (20.0, 0.0, X0 + 100_000, 0.0, -20.0, Y0)  # 100 km al este: no toca la imagen
    corner = (20.0, 0.0, X0 + 1200, 0.0, -20.0, Y0 - 900)  # solo cubre 400 × 300 m de su esquina sureste
    for name, moment, transform in (
        ("prueba/2026-07-16_S2A", "2026-07-16T11:20:24Z", UTM_20M),
        ("prueba/2026-07-23_S2B", "2026-07-23T10:50:00Z", UTM_20M),
        ("prueba/2026-07-23_S2A", "2026-07-23T11:10:20Z", UTM_20M),  # la de hora más tardía del 23
        ("lejos/2026-07-23_S2C", "2026-07-23T11:30:00Z", far),
        ("vecina/2026-07-23_S2C", "2026-07-23T11:40:00Z", corner),  # de otra zona, que apenas la toca
        ("prueba/2026-07-24_S2B", "2026-07-24T11:10:00Z", UTM_20M),  # el mismo día, aunque antes: no
        ("prueba/2026-07-26_S2A", "2026-07-26T11:20:00Z", UTM_20M),
    ):
        write_scene(scenes, name, then_dn(), {"ACQUISITION_DATETIME": moment}, transform)
    # Sin la SCL no se sabe lo que no vio: no sirve.
    without_scl = then_dn()[: len(NOW_BANDS)]
    write_scene(
        scenes,
        "otra/2026-07-23_S2B",
        without_scl,
        {"ACQUISITION_DATETIME": "2026-07-23T11:50:00Z"},
        bands=NOW_BANDS,
    )
    analysis = post_bands(client, now_dn())
    assert analysis["new_burned_area"]["previous_scene"]["name"] == "prueba/2026-07-23_S2A"


def test_sin_escena_anterior_no_aplica_y_su_comando_lo_arregla(client, scenes):
    # Las del mismo día o de después no son anteriores.
    write_scene(scenes, "prueba/2026-07-24_S2B", then_dn(), {"ACQUISITION_DATETIME": "2026-07-24T11:10:00Z"})
    write_scene(scenes, "prueba/2026-07-26_S2A", then_dn(), {"ACQUISITION_DATETIME": "2026-07-26T11:20:00Z"})
    first = post_bands(client, now_dn())
    extra = new_area_extra(first)
    assert extra["status"] == "not_applicable"
    found = re.fullmatch(
        r"falta una escena Sentinel-2 anterior de la zona\. Para arreglarlo: "
        r"uv run scripts/descargar_escenas\.py data/external/sentinel2/(zona-\d+\.\d\dN-\d+\.\d\dO) "
        r"2026-07-19 2026-07-20 2026-07-21 2026-07-22 2026-07-23 --bbox (\S+) (\S+) (\S+) (\S+)",
        extra["reason"],
    )
    assert found, extra["reason"]
    zone, (west, south, east, north) = found[1], (float(v) for v in found.groups()[1:])
    # La caja de la imagen, redondeada hacia fuera a la milésima de grado (unos 100 m).
    corners = [lonlat(X0 + 20 * x, Y0 - 20 * y) for x, y in ((0, 0), (W, 0), (W, H), (0, H))]
    lons, lats = [c[0] for c in corners], [c[1] for c in corners]
    assert min(lons) - 0.001 <= west <= min(lons) and max(lons) <= east <= max(lons) + 0.001
    assert min(lats) - 0.001 <= south <= min(lats) and max(lats) <= north <= max(lats) + 0.001

    # Lo que deja el comando: cada día con pasada, en la carpeta de la zona. La subida siguiente ya la usa.
    write_scene(scenes, f"{zone}/2026-07-23_S2A", then_dn(), THEN_TAGS)
    again = client.post(
        "/api/analyses",
        files=[("files", ("bandas.tif", bands_tif(now_dn(), NOW_BANDS, tags=NOW_TAGS), "image/tiff"))],
        data={"external_sources": ["previous_scene"]},
    ).json()
    assert again["id"] == first["id"]
    later = client.get(f"/api/analyses/{first['id']}").json()
    assert new_area_extra(later)["status"] == "done"
    assert later["new_burned_area"]["previous_scene"]["name"] == f"{zone}/2026-07-23_S2A"


def test_una_escena_anterior_en_otra_malla_se_lleva_a_la_de_la_imagen(client, scenes):
    """A 10 m, empezando 200 m al oeste y al norte de la imagen y acabando en su columna 65: cada píxel de la
    imagen es la media de 2 × 2, y lo que queda fuera de la escena anterior no tiene dato."""
    canvas = np.full((len(THEN_BANDS), 2 * H + 20, 2 * 65 + 20), 0, np.uint16)
    vegetation = then_dn()[:, :1, :1]  # un píxel de vegetación, con su SCL
    canvas[:] = vegetation
    canvas[:, 20:, 20:] = np.repeat(np.repeat(then_dn()[:, :, :65], 2, axis=1), 2, axis=2)
    write_scene(
        scenes, "prueba/2026-07-23_S2A", canvas, THEN_TAGS, (10.0, 0.0, X0 - 200, 0.0, -10.0, Y0 + 200)
    )
    new = post_bands(client, now_dn())["new_burned_area"]
    assert new["measures"]["area"]["value"] == pytest.approx(24.0)
    # La nube, solo hasta la columna 64; de la 65 a la 69, fuera de la escena: sin dato.
    unseen = new["unseen"]
    assert unseen["area"]["value"] == pytest.approx(12.0)
    assert unseen["cloud_area"]["value"] == pytest.approx(3.0)
    assert unseen["no_data_area"]["value"] == pytest.approx(9.0)
    assert new["direction"]["toward_deg"] == pytest.approx(GRID_EAST_DEG, abs=0.1)


def test_sin_permiso_para_la_escena_anterior_no_aplica(client, scenes):
    write_scene(scenes, "prueba/2026-07-23_S2A", then_dn(), THEN_TAGS)
    analysis = post_bands(client, now_dn(), sources=())
    assert new_area_extra(analysis) == {
        "name": "new_burned_area",
        "status": "not_applicable",
        "reason": "necesita permiso para usar la escena anterior (datos externos)",
        "seconds": None,
    }


def test_sin_georreferencia_no_aplica(client, scenes):
    write_scene(scenes, "prueba/2026-07-23_S2A", then_dn(), THEN_TAGS)
    tc, sw = png_pair()
    files = {"true_color": ("tc.png", tc, "image/png"), "swir": ("sw.png", sw, "image/png")}
    data = {"external_sources": ["previous_scene"], "date": "2026-07-24"}
    analysis = client.post("/api/analyses", files=files, data=data).json()
    extra = new_area_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("not_applicable", "necesita georreferencia")
    assert analysis["new_burned_area"] is None


def test_lo_que_veia_quemado_bajo_una_nube_de_su_scl_se_vio(client, scenes):
    """Sobre un incendio la SCL toma el humo por nube y el fuego por cirro: lo que el detector ve quemado
    debajo no es nuevo ni queda sin ver."""
    dn = then_dn()
    dn[THEN_BANDS.index("SCL"), 20:30, 10:20] = 10  # cirro, sobre lo que ya estaba quemado
    write_scene(scenes, "prueba/2026-07-23_S2A", dn, THEN_TAGS)
    new = post_bands(client, now_dn())["new_burned_area"]
    assert new["measures"]["area"]["value"] == pytest.approx(24.0)
    assert new["unseen"]["area"]["value"] == pytest.approx(12.0)


def test_si_el_incendio_empieza_despues_de_la_escena_anterior_no_hay_rumbo(client, scenes):
    """Como en Tres Cantos: lo poco que el detector ya veía quemado (menos de 30 ha, lo menor que cartografía
    EFFIS) no es un incendio del que medir hacia dónde ha crecido."""
    grid = np.full((H, W), ".", "<U1")
    grid[20:22, 10:20] = "Q"  # 20 px, 0,8 ha, de los 1800 de ahora
    write_scene(scenes, "prueba/2026-07-23_S2A", dn_from(grid, THEN_BANDS), THEN_TAGS)
    new = post_bands(client, now_dn())["new_burned_area"]
    assert new["measures"]["area"]["value"] == pytest.approx(1780 * 0.04)
    assert new["unseen"]["area"]["value"] == 0
    assert new["direction"] is None


def two_fires(height: int, width: int, east: tuple[slice, slice]) -> tuple[np.ndarray, np.ndarray]:
    """Ahora y entonces: el incendio del oeste (columnas 2–31) ya ardía en su mitad sur (31,2 ha) y ha crecido
    otro tanto hacia el norte; el del este (`east`), entero nuevo."""
    now = np.full((height, width), ".", "<U1")
    now[4:56, 2:32] = "Q"
    now[east] = "Q"
    then = np.full((height, width), ".", "<U1")
    then[30:56, 2:32] = "Q"
    return now, then


@pytest.mark.parametrize(
    ("height", "width", "east"),
    [
        (H, W, np.s_[4:56, 40:78]),
        # Tan grande que lo que ya ardía es menos del 5 % de lo que se compara: el oeste da igual su rumbo.
        (120, 200, np.s_[4:116, 40:196]),
    ],
    ids=["el-del-este-mayor", "el-del-este-mucho-mayor"],
)
def test_el_rumbo_es_el_del_incendio_con_mas_area_nueva_de_los_que_ya_ardian(
    client, scenes, height, width, east
):
    """El del este, entero nuevo, no tiene de dónde medir. El rumbo es el del oeste, sin mezclar los centros
    de los dos incendios."""
    now, then = two_fires(height, width, east)
    write_scene(scenes, "prueba/2026-07-23_S2A", dn_from(then, THEN_BANDS), THEN_TAGS)
    new = post_bands(client, dn_from(now, NOW_BANDS))["new_burned_area"]
    direction = new["direction"]
    assert direction["toward_deg"] == pytest.approx(GRID_NORTH_DEG, abs=0.1)
    # Del centro de su mitad sur (fila 43) al de su mitad norte (fila 17), en la columna 17.
    assert direction["from_lonlat"] == pytest.approx(lonlat(X0 + 20 * 17, Y0 - 20 * 43), abs=1e-6)
    assert direction["to_lonlat"] == pytest.approx(lonlat(X0 + 20 * 17, Y0 - 20 * 17), abs=1e-6)


def test_si_ha_crecido_hacia_todos_lados_no_hay_rumbo(client, scenes):
    """Un anillo nuevo alrededor de lo que ya ardía (31,4 ha): los dos centros caen en el mismo sitio."""
    now, then = np.full((H, W), ".", "<U1"), np.full((H, W), ".", "<U1")
    now[6:54, 16:64] = "Q"
    then[16:44, 26:54] = "Q"
    write_scene(scenes, "prueba/2026-07-23_S2A", dn_from(then, THEN_BANDS), THEN_TAGS)
    new = post_bands(client, dn_from(now, NOW_BANDS))["new_burned_area"]
    assert new["measures"]["area"]["value"] == pytest.approx((48 * 48 - 28 * 28) * 0.04)
    assert new["direction"] is None


@dataclass(frozen=True)
class NotApplicableBurnedArea:
    """Un detector de área quemada que no aplica: con las cargas actuales no pasa, porque todas traen sus
    bandas."""

    name: str = "prueba"
    kind: LayerKind = "burned_area"
    requirements: Requirements = field(default_factory=Requirements)

    def detect(self, scene: Scene, context: DetectionContext) -> NotApplicable:
        return NotApplicable("Falta la banda B12 en la escena.")


def test_sin_area_quemada_en_la_imagen_no_aplica(scenes, tmp_path):
    """No es «0 ha nuevas»: sin el área quemada de ahora no hay nada de lo que restar."""
    write_scene(scenes, "prueba/2026-07-23_S2A", then_dn(), THEN_TAGS)
    scene = load([InputFile("bandas.tif", bands_tif(now_dn(), NOW_BANDS, tags=NOW_TAGS))])
    images = Images(
        true_color=ImageRef(path="t", width=W, height=H), swir=ImageRef(path="s", width=W, height=H)
    )
    analysis = analyze(
        scene,
        analysis_id="0" * 16,
        images=images,
        stopwatch=Stopwatch(),
        detectors=(NotApplicableBurnedArea(),),
    )
    context = ExtraContext(folder=tmp_path, main_fire_only=True)
    found = NewBurnedAreaExtra(folder=scenes).run(scene, analysis, context)
    assert found == ExtraNotApplicable("necesita el área quemada de la imagen, que no aplica")


# --- Con datos reales -------------------------------------------------------------------------------------

DOWNLOAD = (
    "falta {path}. Bájalo desde la raíz del repo (docs/preparacion.md §4): "
    "uv run scripts/descargar_escenas.py data/external/sentinel2/{zone} {day}"
)


def real_scene(name: str) -> Path:
    """Una escena anterior de data/external/sentinel2/, la que tomará el extra."""
    from wildfire.extras.new_burned_area import SCENE_FILE, SCENES_DIR

    path = SCENES_DIR / name / SCENE_FILE
    if not path.exists():
        zone, folder = name.split("/")
        pytest.fail(DOWNLOAD.format(path=path, zone=zone, day=folder[:10]), pytrace=False)
    return path


def analyze_case(case, tmp_path: Path, sources=("previous_scene",), date: str | None = None):
    from tests.api.test_nearby import analyze_real
    from wildfire.core.models import Analysis

    return Analysis.model_validate(analyze_real(case, tmp_path, sources, date))


def json_of(analysis) -> dict:
    import json

    return json.loads(analysis.model_dump_json())


def pixels(features, analysis) -> np.ndarray:
    from tests.acceptance.cases import drawn

    return drawn(features, (analysis.grid.height, analysis.grid.width))


def burned_ha(analysis) -> float:
    """Las hectáreas del área quemada del análisis."""
    layer = next(layer for layer in analysis.layers if layer.kind == "burned_area")
    assert layer.measures is not None
    return layer.measures.area.value


def burned_pixels(analysis) -> np.ndarray:
    """El área quemada del análisis, como la pinta la web."""
    layer = next(layer for layer in analysis.layers if layer.kind == "burned_area")
    assert layer.contours is not None
    return pixels(layer.contours.pixel.features, analysis)


def compass(bearing: float) -> str:
    return ("N", "NE", "E", "SE", "S", "SO", "O", "NO")[round(bearing / 45) % 8]


@pytest.mark.slow
@pytest.mark.parametrize(
    ("case", "sources", "date"),
    [
        ("bandas", ("previous_scene",), None),
        # La exportación analítica real, sin coordenadas: la sitúa el registro (el caso «en el mapa»).
        ("analitica-png", ("reference_library", "previous_scene"), "2026-07-24"),
    ],
    ids=["bandas", "png-situado-en-el-mapa"],
)
def test_sierra_oeste_del_23_al_24_jul_con_lo_que_no_se_vio_el_23(tmp_path, case, sources, date):
    """El 23 jul, Sentinel-2A solo pasó por la mitad este de la escena, con algunas nubes. El área nueva es la
    de esa mitad; el resto de lo quemado el 24 queda sin ver entonces."""
    from tests.acceptance import cases

    then = real_scene("sierra-oeste-2026/2026-07-23_S2A")
    found = cases.bands("sierra-oeste-2026-07-24") if case == "bandas" else cases.exported(case, "png")
    analysis = analyze_case(found, tmp_path, sources, date)
    extra = new_area_extra(json_of(analysis))
    assert (extra["status"], extra["reason"]) == ("done", None)
    assert extra["seconds"] < 10
    new = analysis.new_burned_area
    assert new is not None and new.previous_scene.name == "sierra-oeste-2026/2026-07-23_S2A"
    assert analysis.map_images is not None and analysis.map_images.previous_true_color is not None
    unseen = new.unseen
    assert 3000 <= new.measures.area.value <= 6500 and unseen.cloud_area.value > 0
    assert new.measures.area.value + unseen.area.value <= burned_ha(analysis)
    # El rumbo, el del incendio de Villa del Prado, que ya ardía el 23 (el AOI02 de EMS) y creció hacia el NE.
    direction = new.direction
    assert direction is not None and compass(direction.toward_deg) == "NE"
    lon, lat = direction.from_lonlat
    assert -4.40 <= lon <= -4.29 and 40.24 <= lat <= 40.30
    if case == "bandas":
        # En la misma malla: sin dato es justo lo quemado el 24 donde la escena del 23 no tiene dato.
        import rasterio

        with rasterio.open(then) as src:
            no_data = (src.read() == 0).any(axis=0) | np.isin(src.read(src.count), (0, 1))
        burned = burned_pixels(analysis)
        assert unseen.no_data_area.value == pytest.approx(np.count_nonzero(burned & no_data) * 0.04, abs=0.5)


@pytest.mark.slow
def test_tres_cantos_del_10_al_13_ago_el_area_nueva_es_la_cicatriz_entera(tmp_path):
    """El incendio empezó el 11 ago: lo nuevo es casi todo, y sin rumbo. El 10 ago pasaron dos satélites: la
    escena anterior es la de hora más tardía."""
    from tests.acceptance import cases

    real_scene("tres-cantos-2025/2025-08-10_S2A")
    real_scene("tres-cantos-2025/2025-08-10_S2B")
    analysis = analyze_case(cases.bands("tres-cantos-2025-08-13"), tmp_path)
    extra = new_area_extra(json_of(analysis))
    assert extra["status"] == "done" and extra["seconds"] < 10
    new = analysis.new_burned_area
    assert new is not None and new.previous_scene.name == "tres-cantos-2025/2025-08-10_S2A"
    assert new.measures.area.value >= 0.95 * burned_ha(analysis)
    assert new.unseen.area.value == 0 and new.direction is None


@pytest.mark.slow
def test_del_24_al_26_jul_el_area_nueva_se_parece_a_la_de_ems(tmp_path):
    """La referencia externa: donde EMS delinea La Atalaya el 24 jul (AOI03 M0) y el 26 jul (AOI03 M2), las
    dos con Sentinel-2, lo que añade la segunda. El 23 jul no se puede: EMS delinea ese día otro AOI (Villa
    del Prado), que no se solapa con el del 24."""
    from rasterio.transform import Affine

    from tests.acceptance import cases, r09_ref

    real_scene("sierra-oeste-2026/2026-07-24_S2C")
    for product in ("AOI03_DEL_M0", "AOI03_DEL_M2"):
        cases.require_ems(product)
    analysis = analyze_case(cases.bands("sierra-oeste-2026-07-26"), tmp_path)
    new = analysis.new_burned_area
    assert new is not None and new.previous_scene.name == "sierra-oeste-2026/2026-07-24_S2C"
    geo = analysis.georeference
    assert geo is not None
    shape = (analysis.grid.height, analysis.grid.width)
    grid, valid = (Affine(*geo.transform), geo.crs, shape), np.ones(shape, bool)
    (domain_24, burned_24), (domain_26, burned_26) = (
        (np.asarray(truth["domain"], bool), np.asarray(truth["burned"], bool))
        for truth in (r09_ref.ems_ground_truth_on(grid, [p], valid) for p in ("AOI03_DEL_M0", "AOI03_DEL_M2"))
    )
    # Donde existen las dos y la escena anterior vio.
    domain = domain_24 & domain_26 & ~pixels(new.unseen.contours.pixel.features, analysis)
    ems_new = burned_26 & ~burned_24 & domain
    ours = pixels(new.contours.pixel.features, analysis) & domain
    iou = np.count_nonzero(ours & ems_new) / np.count_nonzero(ours | ems_new)
    assert iou >= 0.45  # 0,547 el 15 oct; el área quemada del 26 frente a EMS, en ese dominio: 0,582
    # Lo que EMS ya daba quemado el 24, casi nunca nuevo.
    old = burned_24 & domain_24
    assert np.count_nonzero(ours & old) <= 0.05 * np.count_nonzero(old)
