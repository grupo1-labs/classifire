"""El perímetro del incendio, con máscaras dibujadas."""

import math
from dataclasses import dataclass, field, replace
from typing import cast

import numpy as np
import pytest
import shapely
from rasterio.warp import transform  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]
from scipy import ndimage as ndi

from tests.helpers import make_scene
from wildfire.core.analysis import analyze
from wildfire.core.detectors import LEVEL_CODES, Detection, DetectionContext, Requirements
from wildfire.core.measures import area_range
from wildfire.core.measures.fire_perimeter import fire_perimeter
from wildfire.core.models import FirePerimeter, ImageRef, Images, LayerKind
from wildfire.core.scene import BoolArray, Georeference, Scene
from wildfire.core.timing import Stopwatch

# A 150 m/px, el cierre de 150 m es de 1 px, 50 ha son 22,2 px y un píxel de agua ya es más de 1 ha.
SCALE_M = 150
HA_PER_PX = SCALE_M**2 / 1e4

# Un píxel por carácter: "#" quemado, "." suelo sin quemar, "~" agua (B8A + B12 < 0,1) y "x" sin imagen.
BANDS = {"#": (0.10, 0.30), ".": (0.30, 0.20), "~": (0.02, 0.01), "x": (0.0, 0.0)}


def drawn(*rows: str, scale_m: float | None = SCALE_M):
    """La máscara del área quemada que dibujan las filas y su escena."""
    return painted(np.array([list(row) for row in rows]), scale_m)


def painted(chars: np.ndarray, scale_m: float | None = SCALE_M):
    """Lo mismo, con los caracteres en una matriz."""
    b8a, b12 = (np.select([chars == c for c in BANDS], [v[i] for v in BANDS.values()]) for i in (0, 1))
    scene = make_scene({"B8A": b8a, "B12": b12}, valid=chars != "x", scale_m=scale_m)
    return chars == "#", scene


def square(n: int, side: int) -> list[str]:
    """Un cuadrado quemado de `side` px en medio de una imagen de `n` × `n`."""
    o = (n - side) // 2
    return ["." * n] * o + ["." * o + "#" * side + "." * (n - o - side)] * side + ["." * n] * (n - o - side)


def enclosed(line: FirePerimeter | None, shape: tuple[int, int]) -> np.ndarray:
    """Los píxeles que encierra la línea, por su centro, como los pinta la web: cada parte, su exterior menos
    sus huecos."""
    assert line is not None
    rows, cols = np.indices(shape)
    inside = np.zeros(shape, bool)
    for polygon in line.pixel.coordinates:
        part = shapely.Polygon(polygon[0], polygon[1:])
        shapely.prepare(part)
        inside |= shapely.contains_xy(part, cols + 0.5, rows + 0.5)
    return inside


def parts_of(inside: np.ndarray) -> int:
    """Las partes de lo que encierra la línea: sus trozos en 8-vecindad."""
    return cast(tuple[np.ndarray, int], ndi.label(inside, np.ones((3, 3), bool)))[1]  # pyright: ignore[reportUnknownMemberType]


def marching_squares_length(side: int) -> float:
    """El contorno de un cuadrado de píxeles por sus centros, con las cuatro esquinas recortadas medio píxel
    en diagonal: cuatro lados de side − 1 px y cuatro diagonales de √2/2."""
    return 4 * (side - 1) + 4 * math.sqrt(2) / 2


def test_la_longitud_de_un_cuadrado_va_en_metros_con_la_horquilla_de_mover_la_linea_1_px():
    line = fire_perimeter(*drawn(*square(16, 10)))
    assert line is not None
    assert (line.parts, line.length.unit, line.length.bound) == (1, "m", None)
    assert line.length.value == pytest.approx(marching_squares_length(10) * SCALE_M)
    # 1 px hacia dentro, un cuadrado de 8; 1 px hacia fuera, uno de 12.
    low, high = line.length.range or (0, 0)
    assert (low, high) == pytest.approx(
        (marching_squares_length(8) * SCALE_M, marching_squares_length(12) * SCALE_M)
    )
    assert (line.outside.value, line.outside.unit) == (0, "ha")


def test_sin_escala_la_longitud_va_en_pixeles():
    # Con los 20 m/px supuestos, 50 ha son 1250 px: el cuadrado de 36 × 36 (1296 px) llega.
    line = fire_perimeter(*drawn(*square(44, 36), scale_m=None))
    assert line is not None
    assert (line.length.unit, line.outside.unit) == ("px", "px2")
    assert line.length.value == pytest.approx(marching_squares_length(36))


def test_un_hueco_de_menos_de_50_ha_se_rellena_y_uno_mayor_no():
    # El de la izquierda, 3 × 3 px (20 ha); el de la derecha, 5 × 5 (56 ha).
    burned, scene = drawn(
        "..................",
        ".################.",
        ".################.",
        ".##...###.....###.",
        ".##...###.....###.",
        ".##...###.....###.",
        ".########.....###.",
        ".########.....###.",
        ".################.",
        ".################.",
        "..................",
    )
    expected = burned.copy()
    expected[3:6, 3:6] = True
    assert np.array_equal(enclosed(fire_perimeter(burned, scene), burned.shape), expected)


@pytest.mark.parametrize(("water", "filled"), [(3, True), (4, False)])
def test_un_hueco_con_1_ha_de_agua_o_mas_no_se_rellena(water: int, filled: bool):
    # A 50 m/px, 1 ha son 4 px. El hueco, de 4 × 4 px (4 ha), tiene `water` px de agua.
    rows = square(20, 16)
    pond = "~" * water + "." * (4 - water)
    for i, row in enumerate(rows[8:12]):
        rows[8 + i] = row[:8] + (pond if i == 0 else "....") + row[12:]
    burned, scene = drawn(*rows, scale_m=50)
    inside = enclosed(fire_perimeter(burned, scene), burned.shape)
    assert inside[8:12, 8:12].all() == filled


@pytest.mark.parametrize(("gap", "parts"), [("..", 1), ("~~", 2), ("xx", 2)])
def test_el_cierre_une_lo_cercano_pero_no_cruza_un_rio_ni_sale_de_la_imagen(gap: str, parts: int):
    # Dos manchas de 30 px (67 ha) a 2 px: el cierre de 150 m (1 px) las une por el suelo.
    rows = ["." * 16] * 2 + [f".#####{gap}#####..."] * 6 + ["." * 16] * 2
    burned, scene = drawn(*rows)
    line = fire_perimeter(burned, scene)
    assert line is not None and line.parts == parts
    assert enclosed(line, burned.shape)[2:8, 6:8].all() == (parts == 1)


def test_con_la_imagen_situada_el_agua_permanente_cuenta_como_agua_para_la_linea():
    # El brazo de San Juan con humo, que en la imagen no parece agua: las dos manchas, a 2
    # px por el suelo, se unían con el cierre de 150 m. Con esas dos columnas de agua permanente de GSW en la
    # escena situada, la línea no las cruza.
    rows = ["." * 16] * 2 + [".#####..#####..."] * 6 + ["." * 16] * 2
    burned, scene = drawn(*rows)
    permanent = np.zeros(burned.shape, bool)
    permanent[:, 6:8] = True
    line = fire_perimeter(burned, replace(scene, permanent_water=permanent))
    assert line is not None and line.parts == 2
    assert not enclosed(line, burned.shape)[2:8, 6:8].any()


def test_una_parte_de_menos_de_50_ha_queda_fuera_y_se_cuenta_aparte():
    # El cuadrado de 8 × 8 px (144 ha) va dentro; el de 3 × 3 (20 ha), a 4 px, se queda fuera.
    burned, scene = drawn(
        *["." * 18]
        + [".########........."] * 3
        + [".########....###.."] * 3
        + [".########........."] * 2
        + ["." * 18]
    )
    line = fire_perimeter(burned, scene)
    assert line is not None and line.parts == 1
    assert not enclosed(line, burned.shape)[4:7, 13:16].any()
    # Su área, con la horquilla de mover su borde 1 px: 1 px hacia dentro y 5 × 5 hacia fuera.
    assert (line.outside.value, line.outside.unit) == (pytest.approx(9 * HA_PER_PX), "ha")
    assert line.outside.range == pytest.approx((1 * HA_PER_PX, 25 * HA_PER_PX))


def test_la_linea_nunca_encierra_lo_que_no_es_imagen():
    # Un hueco de 3 × 3 px (20 ha) con un píxel sin imagen: se rellena lo demás.
    chars = np.array([list(row) for row in square(16, 10)])
    chars[6:9, 6:9] = "."
    chars[7, 7] = "x"
    burned, scene = painted(chars)
    inside = enclosed(fire_perimeter(burned, scene), burned.shape)
    assert inside.sum() == 99 and not inside[7, 7]


def test_con_manchas_al_azar_lo_quemado_queda_dentro_de_la_linea_o_se_cuenta_fuera():
    # Manchas de formas cualesquiera, con huecos, agua y píxeles sin imagen: las curvas de nivel de un ruido.
    rng = np.random.default_rng(35)
    for _ in range(20):
        field = ndi.gaussian_filter(rng.random((50, 70)), 2)
        chars = np.where(field > np.quantile(field, 0.55), "#", ".")
        chars[(field < np.quantile(field, 0.15))] = "~"
        chars[rng.random(field.shape) < 0.01] = "x"
        burned, scene = drawn(*("".join(row) for row in chars))
        line = fire_perimeter(burned, scene)
        if line is None:
            continue
        inside = enclosed(line, burned.shape)
        assert line.outside.value == pytest.approx((burned & ~inside).sum() * HA_PER_PX)
        assert line.outside.range == pytest.approx(
            tuple(px * HA_PER_PX for px in area_range(burned & ~inside, scene.has_image))
        )
        assert not (inside & ~scene.has_image).any()
        assert line.parts == parts_of(inside)


def test_en_celdas_la_linea_no_tapa_ni_un_pixel_de_agua_permanente():
    # El brazo de Costa de Madrid: en celdas de 4 px, una celda con quemado en la orilla
    # asomaba sobre el agua permanente, y de cerca la línea iba por el agua. Ahora se recorta al píxel por la
    # orilla, y una charca permanente de menos de 1 ha dentro de lo quemado no abre un hueco, como en la regla
    # de los huecos. 5200 × 80 px a 20 m/px: celdas de 4 px; lo quemado acaba en la columna 2001.
    chars = np.full((80, 5200), ".")
    chars[10:70, 1000:2002] = "#"
    burned, scene = painted(chars, scale_m=20)
    permanent = np.zeros(burned.shape, bool)
    permanent[:, 2002:2200] = True
    permanent[38:42, 1500:1504] = True  # 16 px de 20 m: 0,64 ha
    line = fire_perimeter(burned, replace(scene, permanent_water=permanent))
    assert line is not None and line.parts == 1
    inside = enclosed(line, burned.shape)
    assert not inside[:, 2002:].any()
    assert inside[10:70, 1000:2002].all()  # lo quemado sigue dentro, también la charca
    assert len(line.pixel.coordinates[0]) == 1  # sin huecos


def test_en_una_imagen_de_mas_de_2500_px_va_en_celdas_y_sigue_encerrando_lo_quemado():
    # 5200 px de ancho: celdas de 4 px. A 20 m/px, 50 ha son 1250 px y el cierre de 150 m, 2 celdas (160 m).
    rng = np.random.default_rng(36)
    for _ in range(3):
        field = ndi.gaussian_filter(rng.random((80, 5200)), 5)
        chars = np.where(field > np.quantile(field, 0.5), "#", ".")
        chars[field < np.quantile(field, 0.1)] = "~"
        chars[:, 3000:3016] = "x"  # una franja sin imagen de cuatro celdas
        burned, scene = painted(chars, scale_m=20)
        line = fire_perimeter(burned, scene)
        assert line is not None and "en celdas de 4 px, el cierre es de 8 px" in line.method
        inside = enclosed(line, burned.shape)
        # Lo quemado de las partes queda dentro, también en las esquinas de la imagen, y lo que no, se cuenta
        # fuera.
        assert line.outside.value == pytest.approx((burned & ~inside).sum() * 20**2 / 1e4)
        low, high = area_range(burned & ~inside, scene.has_image)
        assert line.outside.range == pytest.approx((low * 20**2 / 1e4, high * 20**2 / 1e4))
        assert line.parts == parts_of(inside)
        # La línea no cruza lo que no es imagen: solo entra en las celdas que comparte con algo quemado.
        assert not inside[:, 3004:3012].any()


def test_con_georreferencia_la_linea_va_tambien_en_lon_lat_vertice_a_vertice():
    # A 20 m/px, 50 ha son 1250 px: el cuadrado de 36 × 36 llega.
    burned, scene = drawn(*square(40, 36), scale_m=20)
    utm_20m = Georeference("EPSG:32630", (20.0, 0.0, 333900.0, 0.0, -20.0, 4496200.0), "file")
    line = fire_perimeter(burned, replace(scene, georeference=utm_20m))
    assert line is not None and line.lonlat is not None
    assert line.length.value == pytest.approx(marching_squares_length(36) * 20)
    pixel, lonlat = line.pixel.coordinates, line.lonlat.coordinates
    assert [[len(ring) for ring in polygon] for polygon in lonlat] == [
        [len(ring) for ring in p] for p in pixel
    ]
    # El primer vértice, de la afín a la UTM 30N y de ahí a lon/lat.
    x, y = pixel[0][0][0]
    expected = transform("EPSG:32630", "EPSG:4326", [333900.0 + 20 * x], [4496200.0 - 20 * y])
    assert lonlat[0][0][0] == pytest.approx((expected[0][0], expected[1][0]), abs=1e-6)


def test_el_metodo_dice_el_cierre_y_las_partes_en_pixeles_con_la_escala_de_los_filtros():
    line = fire_perimeter(*drawn(*square(16, 10)))
    assert line is not None and line.method.endswith("A 150 m/px, el cierre es de 1 px y 50 ha son 22 px.")
    line = fire_perimeter(*drawn(*square(44, 36), scale_m=None))
    assert line is not None
    assert line.method.endswith("Con los 20 m/px supuestos, el cierre es de 8 px y 50 ha son 1250 px.")
    assert line.method.startswith("Borde exterior del área quemada")


def test_sin_ninguna_parte_de_50_ha_es_nula():
    assert fire_perimeter(*drawn(*square(16, 4))) is None  # 16 px: 36 ha
    assert fire_perimeter(*drawn(*["." * 6] * 6)) is None


@dataclass(frozen=True)
class Marked:
    """Un detector de prueba que marca la máscara que se le da, toda en nivel alto."""

    kind: LayerKind
    mask: BoolArray
    name: str = "marked"
    requirements: Requirements = field(default_factory=Requirements)

    def detect(self, scene: Scene, context: DetectionContext) -> Detection:
        level = (self.mask * LEVEL_CODES["high"]).astype(np.uint8)
        return Detection(mask=self.mask, level=level, method="prueba")


def test_el_analisis_pone_la_linea_en_la_capa_del_area_quemada_y_sus_hectareas_no_cambian():
    # Un cuadrado de 10 × 10 px con un hueco de 2 × 2 que la línea rellena: el área sigue sin el hueco.
    burned, scene = drawn(*square(16, 10))
    burned[7:9, 7:9] = False
    images = Images(
        true_color=ImageRef(path="true_color.png", width=16, height=16),
        swir=ImageRef(path="swir.png", width=16, height=16),
    )
    detectors = (Marked("active_fire", burned), Marked("burned_area", burned), Marked("smoke", burned))
    analysis = analyze(scene, analysis_id="0" * 16, images=images, stopwatch=Stopwatch(), detectors=detectors)
    fire, burned_area, smoke = analysis.layers
    line = burned_area.fire_perimeter
    assert line is not None and line == fire_perimeter(burned, scene)
    assert enclosed(line, burned.shape)[7:9, 7:9].all()
    assert burned_area.measures is not None
    assert burned_area.measures.area.value == pytest.approx(96 * HA_PER_PX)
    assert burned_area.measures.by_level[-1].area.value == pytest.approx(96 * HA_PER_PX)
    # Solo el área quemada: el fuego activo y el humo siguen con su perímetro.
    assert fire.fire_perimeter is None and smoke.fire_perimeter is None
