"""API: la imagen sin humo (extra `smoke_free`), con unas bandas sintéticas a 60 m: franjas de
vegetación y de suelo, y la pluma de R06 que sale de su frente hacia el este. El humo lo ven los detectores de
verdad."""

import io
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from tests.api.test_map_images import fetch_image
from tests.core.test_smoke import plume
from tests.inputs.synthetic import cb_optimized, to_dn
from tests.inputs.test_bands import UTM, bands_tif, dn_of
from wildfire.api import create_app
from wildfire.core.analysis import analyze
from wildfire.core.detectors import LEVEL_CODES, Detection, DetectionContext, Requirements
from wildfire.core.detectors import NotApplicable as DetectorNotApplicable
from wildfire.core.models import Analysis, ImageRef, Images, LayerKind, MapImage, MapImages
from wildfire.core.scene import Scene
from wildfire.core.timing import Stopwatch
from wildfire.extras import ExtraContext, SmokeFreeExtra
from wildfire.extras import NotApplicable as ExtraNotApplicable
from wildfire.inputs import InputFile, load

BANDS = ("B02", "B03", "B04", "B8A", "B12")
VEGETATION = {"B02": 0.04, "B03": 0.07, "B04": 0.04, "B8A": 0.30, "B12": 0.10}
# Con solo dos suelos, la recta despejada del detector de humo pierde el tramo más alto de B04 y se queda
# plana: el azul del suelo, a menos de 0,05 del de la vegetación, para que el suelo no sea humo.
SOIL = {"B02": 0.08, "B03": 0.12, "B04": 0.16, "B8A": 0.35, "B12": 0.30}
FRONT = {"B8A": 0.10, "B12": 0.60}  # la semilla física del fuego activo: B12 ≥ 0,35 y B12/B8A = 6
STRIPE = 30  # franjas verticales de 30 px: vegetación las pares y suelo las impares
SIZE = 301  # el lienzo de la pluma de R06, con el frente en el centro (150, 150)
# 60 m por píxel en la UTM 30N: la malla de trabajo del humo es la imagen tal cual, y el lienzo mide 18 km.
UTM_60M = (60.0, 0.0, 333900.0, 0.0, -60.0, 4496200.0)
UTM_30M = (30.0, 0.0, 333900.0, 0.0, -30.0, 4496200.0)


def ground_color(ground: dict[str, float]) -> np.ndarray:
    """La True Color de un suelo, con el L2A optimizado: la de las bandas que llegan."""
    return to_dn(cb_optimized(np.array([ground["B04"], ground["B03"], ground["B02"]])))


def smoky_dn(with_smoke: bool = True) -> np.ndarray:
    """Los DN de las bandas: las franjas, el frente y, si se pide, el humo, que solo añade azul (B02) como en
    las pruebas del detector: la SWIR lo atraviesa."""
    cols = np.indices((SIZE, SIZE))[1]
    soil = (cols // STRIPE) % 2 == 1
    refl = np.stack([np.where(soil, SOIL[b], VEGETATION[b]) for b in BANDS]).astype(np.float32)
    density, front = plume(90)
    for band, value in FRONT.items():
        refl[BANDS.index(band)][front] = value
    if with_smoke:
        refl[BANDS.index("B02")] += 1.25 * density
    return dn_of(refl)


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(results_dir=tmp_path))


def post_bands(client, dn: np.ndarray) -> dict:
    files = [("files", ("bandas.tif", bands_tif(dn, BANDS, transform=UTM_60M, crs=UTM), "image/tiff"))]
    r = client.post("/api/analyses", files=files)
    assert r.status_code == 200, r.text
    return client.get(f"/api/analyses/{r.json()['id']}").json()


def smoke_free_extra(analysis: dict) -> dict:
    return next(e for e in analysis["extras"] if e["name"] == "smoke_free")


def test_bajo_el_humo_sale_el_suelo_que_ve_la_swir_y_lejos_del_humo_la_true_color_tal_cual(client):
    analysis = post_bands(client, smoky_dn())
    assert next(layer for layer in analysis["layers"] if layer["kind"] == "smoke")["measures"] is not None
    extra = smoke_free_extra(analysis)
    assert (extra["status"], extra["reason"]) == ("done", None)
    images = analysis["map_images"]
    clear = images["smoke_free"]
    # Una imagen más del mapa, en la cuadrícula de la imagen: las mismas esquinas que la True Color.
    assert clear["corners_lonlat"] == images["true_color"]["corners_lonlat"]
    assert clear["path"] not in (images["true_color"]["path"], images["swir"]["path"])
    pixels = fetch_image(client, analysis["id"], clear["path"])
    true_color = fetch_image(client, analysis["id"], images["true_color"]["path"])
    h, w = pixels.shape[:2]

    def at(image: np.ndarray, col: float, row: float) -> np.ndarray:
        """El píxel de la imagen del mapa donde cae el centro de un píxel de la cuadrícula (casi al norte)."""
        return image[int((row + 0.5) / SIZE * h), int((col + 0.5) / SIZE * w)].astype(int)

    # Bajo la pluma, a 2,7 y 4,5 km del frente: la vegetación y el suelo de debajo, cada uno con su color (en
    # WebP, con algo de margen), donde la True Color es humo.
    for col, ground in ((195, VEGETATION), (225, SOIL)):
        np.testing.assert_allclose(at(pixels, col, 150)[:3], ground_color(ground), atol=12)
        assert np.abs(at(true_color, col, 150)[:3] - ground_color(ground)).max() > 40
    # A más de 7 km del humo, la True Color tal cual.
    for col, row in ((15, 150), (45, 40), (75, 260)):
        np.testing.assert_allclose(at(pixels, col, row), at(true_color, col, row), atol=6)


def test_con_la_true_color_a_mas_resolucion_la_imagen_sin_humo_sale_como_la_del_mapa(client):
    """Las bandas de la True Color a la mitad de píxel que la SWIR (a 10 m con la SWIR a 20, como las de un
    archivo por banda): la True Color del visor es el doble que la cuadrícula, y la imagen sin humo sale a su
    tamaño, con sus esquinas."""
    dn = smoky_dn()
    files = []
    for i, band in enumerate(BANDS):
        data, transform = dn[i : i + 1], UTM_60M
        if band in ("B02", "B03", "B04"):
            data, transform = np.repeat(np.repeat(data, 2, axis=1), 2, axis=2), UTM_30M
        files.append(("files", (f"{band}.tif", bands_tif(data, None, transform, crs=UTM), "image/tiff")))
    r = client.post("/api/analyses", files=files)
    assert r.status_code == 200, r.text
    analysis = client.get(f"/api/analyses/{r.json()['id']}").json()
    assert analysis["images"]["true_color"]["width"] == 2 * SIZE
    assert smoke_free_extra(analysis)["status"] == "done"
    images = analysis["map_images"]
    assert images["smoke_free"]["corners_lonlat"] == images["true_color"]["corners_lonlat"]
    clear = fetch_image(client, analysis["id"], images["smoke_free"]["path"])
    assert clear.shape == fetch_image(client, analysis["id"], images["true_color"]["path"]).shape


def test_sin_humo_la_imagen_sin_humo_es_la_true_color(client):
    analysis = post_bands(client, smoky_dn(with_smoke=False))
    assert smoke_free_extra(analysis)["status"] == "done"
    images = analysis["map_images"]
    clear = fetch_image(client, analysis["id"], images["smoke_free"]["path"])
    np.testing.assert_array_equal(clear, fetch_image(client, analysis["id"], images["true_color"]["path"]))


@dataclass(frozen=True)
class FixedSmoke:
    """Un detector de humo de prueba: no aplica o lo ve en toda la imagen."""

    applies: bool
    kind: LayerKind = "smoke"
    name: str = "prueba"
    requirements: Requirements = field(default_factory=Requirements)

    def detect(self, scene: Scene, context: DetectionContext) -> Detection | DetectorNotApplicable:
        if not self.applies:
            return DetectorNotApplicable("Falta la banda B02 en la escena.")
        everywhere = np.ones(scene.valid.shape, bool)
        return Detection(
            mask=everywhere, level=everywhere * np.uint8(LEVEL_CODES["nominal"]), method="prueba"
        )


def test_sin_la_capa_de_humo_sin_las_imagenes_del_mapa_o_con_todo_tapado_no_aplica(tmp_path):
    from wildfire.extras.smoke_free import NO_CLEAN_GROUND, NO_MAP_IMAGES, NO_SMOKE_LAYER

    scene = load([InputFile("bandas.tif", bands_tif(smoky_dn(), BANDS, transform=UTM_60M, crs=UTM))])
    image = ImageRef(path="x.png", width=SIZE, height=SIZE)
    corners = ((-4.9, 40.6), (-4.7, 40.6), (-4.7, 40.4), (-4.9, 40.4))
    map_images = MapImages(
        true_color=MapImage(path="t.webp", corners_lonlat=corners),
        swir=MapImage(path="s.webp", corners_lonlat=corners),
    )
    context = ExtraContext(folder=tmp_path, main_fire_only=True)

    def run(smoke: FixedSmoke, with_map_images: bool = True):
        analysis = analyze(
            scene,
            analysis_id="0" * 16,
            images=Images(true_color=image, swir=image),
            stopwatch=Stopwatch(),
            detectors=(smoke,),
        )
        update = {"map_images": map_images if with_map_images else None}
        return SmokeFreeExtra().run(scene, analysis.model_copy(update=update), context)

    assert run(FixedSmoke(applies=False)) == ExtraNotApplicable(NO_SMOKE_LAYER)
    assert run(FixedSmoke(applies=True)) == ExtraNotApplicable(NO_CLEAN_GROUND)
    assert run(FixedSmoke(applies=True), with_map_images=False) == ExtraNotApplicable(NO_MAP_IMAGES)


# --- La técnica, con colores de 8 bits conocidos ------------------------------------------------------------

# 100 × 400 px de 20 m (8 km de ancho): vegetación en las filas 0–49 y suelo en las 50–99, cada uno con su
# True Color y su SWIR; el humo detectado, en las columnas 0–24 (500 m).
TC_VEGETATION, TC_SOIL = (40, 70, 40), (150, 120, 90)
SWIR_VEGETATION, SWIR_SOIL = (60, 180, 20), (170, 200, 100)
FLAMES, SWIR_FLAMES = (200, 60, 30), (255, 50, 20)
BURNED_SEEN = (90, 80, 70)
SCALE_M = 20.0
HAZE, SHADOW = (10, 20, 40), (-40, -40, -40)  # más claro y mucho más azul; más oscuro


def canvas() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """La True Color, la SWIR y la máscara de humo del lienzo."""
    tc = np.zeros((100, 400, 3), np.uint8)
    sw = np.zeros((100, 400, 3), np.uint8)
    tc[:50], tc[50:] = TC_VEGETATION, TC_SOIL
    sw[:50], sw[50:] = SWIR_VEGETATION, SWIR_SOIL
    smoke = np.zeros((100, 400), bool)
    smoke[:, :25] = True
    return tc, sw, smoke


def clear_of(tc, sw, smoke, fire=None, burned=None, valid=None) -> np.ndarray:
    from wildfire.extras.smoke_free import remove_smoke

    none = np.zeros(smoke.shape, bool)
    valid = np.ones(smoke.shape, bool) if valid is None else valid
    clear = remove_smoke(
        tc,
        sw,
        smoke=smoke,
        fire=none if fire is None else fire,
        burned=none if burned is None else burned,
        valid=valid,
        scale_m=SCALE_M,
    )
    assert clear is not None
    return clear


def test_cerca_del_humo_se_quitan_la_neblina_y_las_sombras_y_lejos_no_se_toca_nada():
    tc, sw, smoke = canvas()
    patches = {"haze": np.s_[10:30, 60:80], "shadow": np.s_[60:80, 100:120]}  # a 0,7 y 1,5 km del humo
    far = {"haze": np.s_[10:30, 300:320], "shadow": np.s_[60:80, 340:360]}  # a 5,5 y 6,3 km
    for kind, change in (("haze", HAZE), ("shadow", SHADOW)):
        for where in (patches[kind], far[kind]):
            tc[where] = (tc[where].astype(int) + change).astype(np.uint8)
    # El humo denso, blanco: ni más azul ni más oscuro que el suelo. Se quita porque es humo detectado.
    tc[smoke] = (200, 200, 195)
    clear = clear_of(tc, sw, smoke)
    # Cerca, el suelo que predice la SWIR: la vegetación y el suelo de siempre.
    np.testing.assert_allclose(clear[15:25, 65:75], np.broadcast_to(TC_VEGETATION, (10, 10, 3)), atol=2)
    np.testing.assert_allclose(clear[65:75, 105:115], np.broadcast_to(TC_SOIL, (10, 10, 3)), atol=2)
    # En el humo, también.
    np.testing.assert_allclose(clear[20:30, 5:15], np.broadcast_to(TC_VEGETATION, (10, 10, 3)), atol=2)
    # Lejos, la True Color tal cual, con su neblina y su sombra: no es humo que hayamos visto.
    for where in far.values():
        np.testing.assert_array_equal(clear[where], tc[where])
    np.testing.assert_array_equal(clear[:, 230:], tc[:, 230:])


def test_entre_3_y_4_km_del_humo_la_neblina_se_quita_cada_vez_menos():
    tc, sw, smoke = canvas()
    tc[10:30, 195:215] = (tc[10:30, 195:215].astype(int) + HAZE).astype(np.uint8)  # a 3,4–3,8 km
    clear = clear_of(tc, sw, smoke)
    # En el azul, la parte de la neblina que se quita: a 3,6 km, unos dos quintos.
    hazy, ground, got = (float(color[2]) for color in (tc[20, 205], TC_VEGETATION, clear[20, 205]))
    assert 0.2 < (hazy - got) / (hazy - ground) < 0.8


def test_con_la_true_color_al_doble_sale_a_su_tamano_y_lejos_del_humo_conserva_su_detalle():
    tc, sw, smoke = canvas()
    tc[smoke] = (200, 200, 195)
    fine = np.repeat(np.repeat(tc, 2, axis=0), 2, axis=1)  # a 10 m, con la SWIR y las máscaras a 20
    fine[::2, ::2] += 8  # un detalle que la cuadrícula no tiene
    clear = clear_of(fine, sw, smoke)
    assert clear.shape == fine.shape
    np.testing.assert_array_equal(clear[:, 480:], fine[:, 480:])
    # En el humo, el suelo de la cuadrícula: la vegetación con su detalle promediado (+2).
    np.testing.assert_allclose(clear[40:60, 10:30], np.broadcast_to(TC_VEGETATION, (20, 20, 3)), atol=3)


def test_el_fuego_bajo_el_humo_se_pinta_del_color_del_area_quemada_que_se_ve_y_fuera_del_humo_no_se_toca():
    tc, sw, smoke = canvas()
    fire = np.zeros(smoke.shape, bool)
    fire[36:45, 8:17] = True  # bajo el humo
    fire[36:45, 150:159] = True  # a 2,5 km, fuera del humo
    tc[fire], sw[fire] = FLAMES, SWIR_FLAMES
    burned = np.zeros(smoke.shape, bool)
    burned[80:, 250:] = True  # el área quemada que se ve, lejos del humo
    tc[burned] = BURNED_SEEN
    sw[burned] = (120, 40, 30)
    clear = clear_of(tc, sw, smoke, fire, burned)
    np.testing.assert_allclose(clear[40, 12], BURNED_SEEN, atol=3)
    np.testing.assert_array_equal(clear[36:45, 150:159], tc[36:45, 150:159])
    # Sin área quemada a la vista, el suelo carbonizado del pitch.
    tc[burned], sw[burned] = TC_SOIL, SWIR_SOIL
    np.testing.assert_allclose(clear_of(tc, sw, smoke, fire)[40, 12], (23, 18, 14), atol=3)


def test_lo_que_no_tiene_dato_se_queda_como_esta_aunque_este_junto_al_humo():
    tc, sw, smoke = canvas()
    valid = np.ones(smoke.shape, bool)
    valid[:, 25:40] = False  # el relleno negro, pegado al humo
    tc[~valid], sw[~valid] = 0, 0
    clear = clear_of(tc, sw, smoke, valid=valid)
    np.testing.assert_array_equal(clear[:, 25:40], 0)


def test_sin_humo_la_imagen_es_la_true_color_y_si_el_humo_lo_tapa_todo_no_hay_con_que_reconstruirla():
    from wildfire.extras.smoke_free import remove_smoke

    tc, sw, smoke = canvas()
    none, everywhere = np.zeros(smoke.shape, bool), np.ones(smoke.shape, bool)
    np.testing.assert_array_equal(clear_of(tc, sw, none), tc)
    found = remove_smoke(tc, sw, smoke=everywhere, fire=none, burned=none, valid=everywhere, scale_m=SCALE_M)
    assert found is None


# --- Con datos reales -------------------------------------------------------------------------------------


def analyze_case(case, tmp_path: Path, sources: tuple[str, ...] = (), date: str | None = None) -> Analysis:
    from tests.api.test_nearby import analyze_real

    return Analysis.model_validate(analyze_real(case, tmp_path, sources, date))


def done_in_budget(analysis: Analysis) -> None:
    extra = next(e for e in analysis.extras if e.name == "smoke_free")
    assert (extra.status, extra.reason) == ("done", None)
    assert extra.seconds is not None and extra.seconds < 10


def masks(analysis: Analysis) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """El humo, el fuego activo y el área quemada del análisis, como los pinta la web."""
    from wildfire.extras.base import layer_levels

    shape = (analysis.grid.height, analysis.grid.width)
    smoke, fire, burned = (
        layer_levels(analysis, kind, shape) > 0 for kind in ("smoke", "active_fire", "burned_area")
    )
    return smoke, fire, burned


def viewer_rgb(original) -> np.ndarray:
    """Una imagen del visor, la que usa el extra: con unas bandas a 20 m, en la cuadrícula del análisis."""
    with Image.open(io.BytesIO(original.data)) as image:
        return np.asarray(image.convert("RGB"))


@pytest.mark.slow
@pytest.mark.parametrize(
    "battery",
    ["sierra-oeste-2026-07-24", "sierra-oeste-2026-07-26", "sierra-oeste-2026-07-26_S2B"],
    ids=["24-jul", "26-jul-S2A", "26-jul-S2B"],
)
def test_sierra_oeste_bajo_el_humo_sale_el_suelo_que_se_ve_el_29_jul(tmp_path, battery):
    """La referencia externa: la escena despejada más cercana, la del 29 jul, en la misma malla y con el mismo
    render, donde ese día se ve el suelo y no ha ardido entre medias. La zona de 4 km se eligió con el 24 jul;
    las dos pasadas del 26, con su propio humo, no se miraron para elegirla."""
    import rasterio
    from scipy import ndimage as ndi

    from tests.acceptance import cases
    from wildfire.extras.smoke_free import HAZE_ZONE_M, remove_smoke

    later = cases.EXTERNAL / "sentinel2/sierra-oeste-2026/2026-07-29_S2B/bandas.tif"
    if not later.exists():
        pytest.fail(f"falta {later}: docs/preparacion.md §4", pytrace=False)
    case = cases.bands(battery)
    analysis = analyze_case(case, tmp_path)
    done_in_budget(analysis)
    scene = load([InputFile(path.name, path.read_bytes()) for path in case.files])
    smoke, fire, burned = masks(analysis)
    tc = viewer_rgb(scene.true_color)
    clear = remove_smoke(
        tc, viewer_rgb(scene.swir), smoke=smoke, fire=fire, burned=burned, valid=scene.valid, scale_m=20.0
    )
    assert clear is not None

    then = load([InputFile(later.name, later.read_bytes())])
    image = ImageRef(path="x", width=then.width, height=then.height)
    then_analysis = analyze(
        then, analysis_id="0" * 16, images=Images(true_color=image, swir=image), stopwatch=Stopwatch()
    )
    then_smoke, _, then_burned = masks(then_analysis)
    with rasterio.open(later) as src:
        scl = src.read(src.descriptions.index("SCL") + 1)
    reference = viewer_rgb(then.true_color).astype(float)
    # Donde el 29 jul se ve el suelo (con dato, sin nubes ni humo) y no ha ardido entre medias.
    seen = scene.valid & then.valid & ~np.isin(scl, (0, 1, 3, 8, 9, 10)) & ~then_smoke & ~fire
    seen &= ~(then_burned & ~burned)

    def error(image: np.ndarray, where: np.ndarray) -> float:
        return float(np.abs(image.astype(float) - reference)[where].mean())

    # El 15 oct, bajo el humo, de 37,8 a 11,8 DN el 24 jul; de 53,8 a 10,1 y de 44,7 a 14,8 el 26 (S2A y S2B).
    under = smoke & seen
    assert np.count_nonzero(under) > 100_000
    assert error(clear, under) <= min(16, 0.4 * error(tc, under))
    # Alrededor, hasta 4 km: de 16,0 a 11,8; de 15,9 a 9,2, y de 21,0 a 15,9.
    near = np.asarray(ndi.distance_transform_edt(~smoke)) * 20.0 <= HAZE_ZONE_M  # pyright: ignore[reportUnknownMemberType]
    around = near & ~smoke & seen & ~burned & ~then_burned
    assert error(clear, around) <= error(tc, around) - 2


@pytest.mark.slow
def test_tres_cantos_13_ago_sin_humo_la_imagen_sin_humo_es_la_true_color(tmp_path):
    from tests.acceptance import cases

    analysis = analyze_case(cases.bands("tres-cantos-2025-08-13"), tmp_path)
    done_in_budget(analysis)
    images = analysis.map_images
    assert images is not None and images.smoke_free is not None
    folder = tmp_path / "analisis"
    with (
        Image.open(folder / images.smoke_free.path) as clear,
        Image.open(folder / images.true_color.path) as tc,
    ):
        np.testing.assert_array_equal(np.asarray(clear), np.asarray(tc))


@pytest.mark.slow
def test_la_descarga_analitica_situada_en_el_mapa_tiene_su_imagen_sin_humo(tmp_path):
    """El caso «en el mapa» de la galería: la exportación real, sin coordenadas, que sitúa el registro."""
    from tests.acceptance import cases

    analysis = analyze_case(
        cases.exported("analitica-png", "png"), tmp_path, ("reference_library",), "2026-07-24"
    )
    done_in_budget(analysis)
    images = analysis.map_images
    assert images is not None and images.smoke_free is not None
    assert images.smoke_free.corners_lonlat == images.true_color.corners_lonlat
