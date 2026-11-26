"""El agua de la propia imagen, la capa de contexto, con sus huecos
y sus bahías, en escenas dibujadas diminutas.

Cada escena se dibuja con un carácter por píxel (ver `LEGEND`), y el agua se lee igual: "~" agua y "." lo
demás.
"""

import math
from dataclasses import replace
from typing import NamedTuple

import numpy as np
import pytest
import shapely
import shapely.geometry

from tests.helpers import make_scene
from wildfire.core.analysis import analyze
from wildfire.core.detectors import LEVEL_CODES, BurnedArea, Detection, DetectionContext, Water
from wildfire.core.detectors.active_fire import SWIR_RENDER_ASSUMED_WARNING
from wildfire.core.detectors.water import ContextDetection
from wildfire.core.models import Analysis, ImageRef, Images, Measure
from wildfire.core.scene import ASSUMED_SCALE_M, Georeference, OriginalImage, Render, Scene
from wildfire.core.timing import Stopwatch

# Vegetación sana: NBR = 0,5.
LAND = {"B8A": 0.3, "B12": 0.1}


class Pixel(NamedTuple):
    """Un píxel dibujado: sus B8A y B12 y si es válido."""

    bands: dict[str, float]
    valid: bool = True


LEGEND: dict[str, Pixel] = {
    ".": Pixel(LAND),
    # Agua de embalse: oscura en el NIR y en el SWIR, con NBR = 0,2.
    "w": Pixel({"B8A": 0.03, "B12": 0.02}),
    # La ceniza negra de cereal de Aragón (R29): tan oscura como el agua, pero con NBR = −0,34.
    "a": Pixel({"B8A": 0.027, "B12": 0.055}),
    # El agua negra del Burguillo en el JPEG oficial de Ávila-Madrid (brazo norte, x = 2552): el NIR casi en 0
    # y el SWIR en su suelo, así que su NBR, −0,67, es ruido.
    "n": Pixel({"B8A": 0.005, "B12": 0.025}),
    # El agua medio oscura de los huecos del Burguillo: el NIR algo por encima de 0,015 y
    # el SWIR en su suelo, así que su NBR, −0,33, no pasa la guarda; B8A + B12 = 0,06.
    "o": Pixel({"B8A": 0.02, "B12": 0.04}),
    # Quemado: lo que el área quemada puede marcar como probable, con NBR = −0,33 y B8A + B12 = 0,3.
    "q": Pixel({"B8A": 0.1, "B12": 0.2}),
    "x": Pixel({"B8A": 0.03, "B12": 0.02}, valid=False),  # sin dato, con firma de agua
}


def draw(*rows: str, scale_m: float | None = None, swir_render: Render | None = None) -> Scene:
    """La escena que dibujan las filas, con los dos renders detectados, como los pares oficiales."""
    shape = (len(rows), len(rows[0]))
    bands = {band: np.full(shape, value, np.float32) for band, value in LAND.items()}
    valid = np.ones(shape, bool)
    for r, row in enumerate(rows):
        for c, char in enumerate(row):
            pixel = LEGEND[char]
            for band, value in pixel.bands.items():
                bands[band][r, c] = value
            valid[r, c] = pixel.valid
    h, w = shape
    return replace(
        make_scene(bands, valid=valid, scale_m=scale_m),
        render=None,
        true_color=OriginalImage("tc.jpg", "jpeg", b"", w, h, Render("cb_optimized", "detected")),
        swir=OriginalImage("sw.jpg", "jpeg", b"", w, h, swir_render or Render("hcv", "detected")),
    )


def read(found: ContextDetection) -> list[str]:
    return ["".join("~" if water else "." for water in row) for row in found.mask]


def marked(*rows: str) -> np.ndarray:
    """Una máscara dibujada: "#" es sí."""
    return np.array([[char == "#" for char in row] for row in rows])


def test_con_la_imagen_situada_el_agua_permanente_de_la_escena_tambien_es_agua():
    # El brazo de San Juan junto a Costa de Madrid: agua que en la imagen no parece agua
    # (aquí, tierra, y un píxel con firma de quemado), pero que JRC Global Surface Water da por permanente. A
    # 20 m/px, 1 ha son 25 px: el agua de la imagen sola (16 px) no llega; con la permanente, sí. No entra lo
    # que no tiene imagen. Lo de la firma de quemado, sí: el área quemada no marca el agua permanente.
    rows = (
        "..........",
        ".wwww.....",
        ".wwww.....",
        ".wwwwq....",
        ".wwww.x...",
        "..........",
    )
    permanent = marked(
        "..........",
        ".....####.",
        ".....####.",
        ".....####.",
        ".....####.",
        "..........",
    )
    alone = Water().detect(draw(*rows, scale_m=20))
    assert read(alone) == ["." * 10] * 6 and "Global Surface Water" not in alone.method
    found = Water().detect(replace(draw(*rows, scale_m=20), permanent_water=permanent))
    assert read(found) == [
        "..........",
        ".~~~~~~~~.",
        ".~~~~~~~~.",
        ".~~~~~~~~.",
        ".~~~~~.~~.",
        "..........",
    ]
    assert "agua permanente de JRC Global Surface Water" in found.method


def test_el_agua_sale():
    # A 20 m/px, 1 ha son 25 px: la masa de 5 × 5 llega justo.
    scene = draw(
        ".......",
        ".wwwww.",
        ".wwwww.",
        ".wwwww.",
        ".wwwww.",
        ".wwwww.",
        ".......",
        scale_m=20,
    )
    assert read(Water().detect(scene)) == [
        ".......",
        ".~~~~~.",
        ".~~~~~.",
        ".~~~~~.",
        ".~~~~~.",
        ".~~~~~.",
        ".......",
    ]


def test_la_ceniza_oscura_con_nbr_bajo_no_es_agua():
    rows = (
        ".......",
        ".aaaaa.",
        ".aaaaa.",
        ".aaaaa.",
        ".aaaaa.",
        ".aaaaa.",
        ".......",
    )
    assert read(Water().detect(draw(*rows, scale_m=20))) == ["......."] * 7


def test_una_masa_de_menos_de_1_ha_no_es_agua():
    # A 20 m/px, 1 ha son 25 px. La masa de arriba tiene 24; la de abajo, 24 y uno que la toca en diagonal.
    rows = (
        "..........",
        ".wwwwww...",
        ".wwwwww...",
        ".wwwwww...",
        ".wwwwww...",
        "..........",
        ".wwwwww...",
        ".wwwwww...",
        ".wwwwww...",
        ".wwwwww...",
        ".......w..",
        "..........",
    )
    assert read(Water().detect(draw(*rows, scale_m=20))) == [
        "..........",
        "..........",
        "..........",
        "..........",
        "..........",
        "..........",
        ".~~~~~~...",
        ".~~~~~~...",
        ".~~~~~~...",
        ".~~~~~~...",
        ".......~..",
        "..........",
    ]


def test_sin_escala_la_hectarea_sale_de_la_escala_supuesta():
    need = math.ceil(1e4 / ASSUMED_SCALE_M**2)  # los píxeles de 1 ha con la escala de los filtros
    rows = (
        "." * (need + 2),
        "." + "w" * need + ".",
        "." * (need + 2),
        "." + "w" * (need - 1) + "..",
        "." * (need + 2),
    )
    assert read(Water().detect(draw(*rows))) == [
        "." * (need + 2),
        "." + "~" * need + ".",
        "." * (need + 2),
        "." * (need + 2),
        "." * (need + 2),
    ]


def test_el_agua_negra_con_el_nir_casi_en_cero_si_es_agua():
    rows = (
        ".......",
        ".nnnnn.",
        ".nnnnn.",
        ".nnnnn.",
        ".nnnnn.",
        ".nnnnn.",
        ".......",
    )
    assert read(Water().detect(draw(*rows, scale_m=20))) == [
        ".......",
        ".~~~~~.",
        ".~~~~~.",
        ".~~~~~.",
        ".~~~~~.",
        ".~~~~~.",
        ".......",
    ]


def test_el_agua_medio_oscura_rodeada_de_agua_es_agua():
    # Los huecos del Burguillo en Ávila-Madrid: agua medio oscura cuyo NBR no pasa la guarda, dentro del
    # agua. A 20 m/px, 1 ha son 25 px: el hueco de 6 × 6 (1,4 ha) también es agua, y no una isla.
    rows = (
        "............",
        ".wwwwwwwwww.",
        ".wowwwwwwww.",
        ".wwwoooooow.",
        ".wwwoooooow.",
        ".wwwoooooow.",
        ".wwwoooooow.",
        ".wwwoooooow.",
        ".wwwoooooow.",
        ".wwwwwwwwww.",
        "............",
    )
    assert read(Water().detect(draw(*rows, scale_m=20))) == [
        "............",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        "............",
    ]


def test_una_bahia_oscura_con_la_mitad_o_mas_de_su_borde_en_el_agua_es_agua():
    # Las bahías del Burguillo: agua medio oscura que toca la orilla. La de arriba tiene
    # 8 de los 12 lados de su borde en el agua; abajo, el trozo de 1 px, 2 de 4 (la mitad), y el de 2 px, 2
    # de 6, que no llega.
    rows = (
        "............",
        ".wwwwwwwwww.",
        ".wwwwwwwwww.",
        ".wwwwoowwww.",
        ".wwwwoowwww.",
        ".wwwwoowwww.",
        ".....oo.....",
        "............",
    )
    assert read(Water().detect(draw(*rows, scale_m=20))) == [
        "............",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        ".~~~~~~~~~~.",
        ".....~~.....",
        "............",
    ]
    rows = (
        "........",
        ".wwwwww.",
        ".wwwwww.",
        ".wwwwww.",
        ".wwwwww.",
        ".oo.ow..",
        "........",
    )
    assert read(Water().detect(draw(*rows, scale_m=20))) == [
        "........",
        ".~~~~~~.",
        ".~~~~~~.",
        ".~~~~~~.",
        ".~~~~~~.",
        "....~~..",
        "........",
    ]


def test_la_ceniza_negra_de_la_orilla_con_la_mayor_parte_de_su_borde_en_tierra_no_es_agua():
    # Una franja de ceniza negra en la orilla: 5 de los 14 lados de su borde dan al agua.
    rows = (
        "...........",
        ".wwwwwwwww.",
        ".wwwwwwwww.",
        ".wwwwwwwww.",
        "..aaaaa....",
        "..aaaaa....",
        "...........",
    )
    assert read(Water().detect(draw(*rows, scale_m=20))) == [
        "...........",
        ".~~~~~~~~~.",
        ".~~~~~~~~~.",
        ".~~~~~~~~~.",
        "...........",
        "...........",
        "...........",
    ]


def test_una_isla_de_1_ha_o_mas_sigue_fuera_y_una_menor_no():
    # A 20 m/px, 1 ha son 25 px: la isla de 5 × 5 se queda fuera del agua; el islote de 2 × 2, no. La capa
    # no dibuja nada de menos de 1 ha, ni agua ni islas.
    rows = (
        "...............",
        ".wwwwwwwwwwwww.",
        ".w.....wwwwwww.",
        ".w.....www..ww.",
        ".w.....www..ww.",
        ".w.....wwwwwww.",
        ".w.....wwwwwww.",
        ".wwwwwwwwwwwww.",
        "...............",
    )
    assert read(Water().detect(draw(*rows, scale_m=20))) == [
        "...............",
        ".~~~~~~~~~~~~~.",
        ".~.....~~~~~~~.",
        ".~.....~~~~~~~.",
        ".~.....~~~~~~~.",
        ".~.....~~~~~~~.",
        ".~.....~~~~~~~.",
        ".~~~~~~~~~~~~~.",
        "...............",
    ]


def test_un_hueco_se_rellena_sin_lo_que_puede_ser_area_quemada_probable():
    # Un islote quemado de 3 px (menos de 1 ha) con agua medio oscura: el agua toma el hueco, salvo lo
    # quemado.
    rows = (
        ".........",
        ".wwwwwww.",
        ".wwqqwww.",
        ".wwqowww.",
        ".wwwwwww.",
        ".wwwwwww.",
        ".........",
    )
    assert read(Water().detect(draw(*rows, scale_m=20))) == [
        ".........",
        ".~~~~~~~.",
        ".~~..~~~.",
        ".~~.~~~~.",
        ".~~~~~~~.",
        ".~~~~~~~.",
        ".........",
    ]


def test_lo_que_no_tiene_dato_dentro_del_agua_es_agua_y_lo_dibujado_encima_no():
    # En Ávila-Madrid, el agua más negra sale (0, 0, 0) en la True Color, y la carga la da por sin dato.
    # Lo dibujado encima, en cambio, toma en el área quemada las bandas del píxel sin dibujo más cercano.
    rows = (
        ".........",
        ".wwwwwww.",
        ".wxwwwxw.",
        ".wwwwwww.",
        ".wwwwwww.",
        ".wwwwwww.",
        ".........",
    )
    drawn = np.zeros((len(rows), len(rows[0])), np.bool_)
    drawn[2, 6] = True  # el segundo sin dato, dibujado encima
    scene = replace(draw(*rows, scale_m=20), overlay=drawn)
    assert read(Water().detect(scene)) == [
        ".........",
        ".~~~~~~~.",
        ".~~~~~.~.",
        ".~~~~~~~.",
        ".~~~~~~~.",
        ".~~~~~~~.",
        ".........",
    ]


def test_solo_es_agua_lo_valido():
    # Lo que no es válido no es agua, salvo dentro del agua (los huecos), ni junta las masas de los lados:
    # cada una tiene 10 px, menos de 1 ha.
    rows = (
        ".......",
        ".wwxww.",
        ".wwxww.",
        ".wwxww.",
        ".wwxww.",
        ".wwxww.",
        ".......",
    )
    assert read(Water().detect(draw(*rows, scale_m=20))) == ["......."] * 7


def test_con_el_render_de_la_swir_supuesto_avisa_como_las_demas_capas():
    rows = (".....", ".www.", ".....")
    detected = Water().detect(draw(*rows, scale_m=100))
    assumed = Water().detect(draw(*rows, scale_m=100, swir_render=Render("hcv", "assumed")))
    assert (list(detected.warnings), list(assumed.warnings)) == ([], [SWIR_RENDER_ASSUMED_WARNING])
    assert read(assumed) == read(detected) == [".....", ".~~~.", "....."]


def analyze_alone(scene: Scene) -> Analysis:
    """El análisis de la escena sin los detectores del incendio: solo las capas de contexto."""
    images = Images(
        true_color=ImageRef(path="true_color.jpg", width=scene.width, height=scene.height),
        swir=ImageRef(path="swir.jpg", width=scene.width, height=scene.height),
    )
    return analyze(scene, analysis_id="0" * 16, images=images, stopwatch=Stopwatch(), detectors=())


# Un bloque de agua de 2 × 3 px: su contorno sigue los bordes de los píxeles, con las esquinas recortadas
# medio píxel en diagonal, como las demás capas.
BLOCK = (".....", ".www.", ".www.", ".....")
BLOCK_OUTLINE = shapely.Polygon(
    [(1.5, 1), (3.5, 1), (4, 1.5), (4, 2.5), (3.5, 3), (1.5, 3), (1, 2.5), (1, 1.5)]
)


def test_el_analisis_trae_el_agua_como_capa_de_contexto_y_no_como_capa_del_incendio():
    analysis = analyze_alone(draw(*BLOCK, scale_m=100))  # a 100 m/px, 1 px es 1 ha
    assert analysis.layers == []
    [water] = analysis.context_layers
    assert (water.kind, water.status, water.reason, water.warnings) == ("water", "ok", None, [])
    assert water.method
    assert water.pixel is not None and shapely.geometry.shape(water.pixel.model_dump()).equals(BLOCK_OUTLINE)
    assert water.lonlat is None  # sin georreferencia
    # El área, con la horquilla de mover el borde 1 px: 0 px erosionado y 4 × 5 = 20 px dilatado.
    assert water.area == Measure(value=6.0, unit="ha", range=(0.0, 20.0), bound=None)


def test_con_georreferencia_el_agua_va_tambien_en_lon_lat():
    # 0,001° por píxel desde (−4°, 40°): el bloque va de −3,999° a −3,996° y de 39,997° a 39,999°.
    georeference = Georeference(crs="EPSG:4326", transform=(0.001, 0, -4.0, 0, -0.001, 40.0), source="file")
    analysis = analyze_alone(replace(draw(*BLOCK), georeference=georeference))
    [water] = analysis.context_layers
    assert water.lonlat is not None
    bounds = shapely.geometry.shape(water.lonlat.model_dump()).bounds
    assert bounds == pytest.approx((-3.999, 39.997, -3.996, 39.999))
    assert water.area is not None and water.area.unit == "ha"


def test_sin_b8a_el_agua_no_aplica_y_dice_por_que():
    scene = make_scene({"B12": np.zeros((3, 4))})
    [water] = analyze_alone(scene).context_layers
    reason = "Falta la banda B8A en la escena."
    assert (water.kind, water.status, water.reason) == ("water", "not_applicable", reason)
    assert (water.pixel, water.lonlat, water.area) == (None, None, None)


def test_el_agua_nunca_pisa_el_area_quemada_probable():
    # Bandas al azar en lo oscuro, donde se tocan el agua, la ceniza y el quemado: lo probable pide
    # NBR < −0,25 y B8A + B12 ≥ 0,1, y el agua, NBR > −0,2 o B8A < 0,015, con lo que B8A + B12 < 0,085.
    rng = np.random.default_rng(46)
    shape = (60, 80)
    bands = {band: rng.uniform(0, 0.15, shape) for band in ("B04", "B8A", "B12")}
    scene = replace(draw(*["." * shape[1]] * shape[0], scale_m=1000), bands=make_scene(bands).bands)
    water = Water().detect(scene).mask  # a 1000 m/px, cada píxel es una masa de más de 1 ha
    burned = BurnedArea().detect(scene, DetectionContext(main_fire_only=False))
    assert isinstance(burned, Detection)
    probable = burned.level == LEVEL_CODES["high"]
    assert water.any() and probable.any()
    assert not (water & probable).any()


def test_el_agua_permanente_tampoco_pisa_el_area_quemada_probable():
    # Motas al azar en lo oscuro y en lo quemado, todas en agua permanente de la escena situada.
    # El agua las toma todas, donde hay imagen, y el área quemada no marca ninguna. Lo
    # quemado de la derecha, de 300 ha y con carbón, ancla el incendio principal.
    rng = np.random.default_rng(52)
    shape = (60, 80)
    bands = {band: np.full(shape, value) for band, value in {"B04": 0.05, **LAND}.items()}
    bands["B8A"][:, 60:], bands["B12"][:, 60:] = 0.1, 0.2
    specks = np.zeros(shape, np.bool_)
    specks[1:59, 1:59] = True
    for band in ("B8A", "B12"):
        bands[band][specks] = rng.uniform(0, 0.25, np.count_nonzero(specks))
    scene = replace(draw(*["." * shape[1]] * shape[0], scale_m=50), bands=make_scene(bands).bands)
    scene = replace(scene, permanent_water=specks)
    water = Water().detect(scene).mask
    burned = BurnedArea().detect(scene, DetectionContext(main_fire_only=False))
    assert isinstance(burned, Detection)
    assert water[specks].all()
    assert not burned.mask[specks].any() and (burned.level == LEVEL_CODES["high"]).any()


def test_al_rellenar_los_huecos_el_agua_tampoco_pisa_el_area_quemada_probable():
    # Un embalse con motas al azar en lo oscuro, cada una un hueco de 1 px. A 50 m/px, 1 ha son 4 px: el
    # agua rellena las motas, que no llegan a isla, y lo quemado de la derecha, de 300 ha y con carbón, ancla
    # el incendio principal.
    rng = np.random.default_rng(49)
    shape = (60, 80)
    bands = {band: np.full(shape, value) for band, value in {"B04": 0.05, **LEGEND["w"].bands}.items()}
    bands["B8A"][:, 60:], bands["B12"][:, 60:] = 0.1, 0.2
    specks = np.zeros(shape, np.bool_)
    specks[1:59:2, 1:59:2] = True
    for band in ("B8A", "B12"):
        bands[band][specks] = rng.uniform(0, 0.15, np.count_nonzero(specks))
    scene = replace(draw(*["." * shape[1]] * shape[0], scale_m=50), bands=make_scene(bands).bands)
    water = Water().detect(scene).mask
    burned = BurnedArea().detect(scene, DetectionContext(main_fire_only=False))
    assert isinstance(burned, Detection)
    probable = burned.level == LEVEL_CODES["high"]
    lit = bands["B8A"] + bands["B12"] >= 0.1  # lo que el agua no toma sin rellenar los huecos
    assert (water & specks & lit).any() and (probable & specks).any()
    assert not (water & probable).any()
