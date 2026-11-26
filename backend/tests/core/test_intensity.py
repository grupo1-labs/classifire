"""Intensidad relativa del fuego activo (R03 §6) con escenas sintéticas diminutas: las tres clases del B12 y
los trozos más intensos.

Las escenas se dibujan con la leyenda de `test_active_fire` y las clases se leen igual: "a" alta, "m" media,
"b" baja y "." sin fuego. La intensidad es otra dimensión que el nivel: se dibuja aparte.
"""

from dataclasses import replace

import pytest

from tests.core.test_active_fire import analyze_with, detect, draw
from tests.core.test_e3 import draw as draw_bands
from wildfire.core.detectors import INTENSITY_CODES, REGISTRY, ActiveFire, Detection
from wildfire.core.models import Intensity, Layer
from wildfire.core.scene import Georeference, OriginalImage, Render, Scene

CLASS_CHARS = {
    0: ".",
    INTENSITY_CODES["low"]: "b",
    INTENSITY_CODES["medium"]: "m",
    INTENSITY_CODES["high"]: "a",
}

# Cuatro trozos: seis semillas físicas sin ningún 255, y tres con 255 (dos, tres y dos con una semilla más).
FOUR_PIECES = (
    "..............",
    ".SSSSSS.......",
    "..............",
    ".FF..FFF..FFS.",
    "..............",
)


def classes(detection: Detection) -> list[str]:
    assert detection.intensity is not None and detection.intensity.classes is not None
    return ["".join(CLASS_CHARS[int(code)] for code in row) for row in detection.intensity.classes]


def fire_layer(scene: Scene) -> Layer:
    (layer,) = analyze_with(scene, ActiveFire()).layers
    return layer


def intensity_of(scene: Scene) -> Intensity:
    intensity = fire_layer(scene).intensity
    assert intensity is not None
    return intensity


def ranking(intensity: Intensity) -> list[tuple[int | None, float]]:
    """Los trozos más intensos, en orden: sus píxeles de clase alta y su área."""
    return [(c.high_pixels, c.area.value) for c in intensity.most_intense]


# --- Las tres clases del B12 invertido ---------------------------------------------


def test_el_fuego_sale_en_tres_clases_por_el_b12_alta_con_255_media_desde_0_37_y_baja_el_resto():
    # F: B12 en 255 (ρ ≥ 0,79); S: ρ = 0,6; c: ρ = 0,3, que crece junto a la semilla.
    detection = detect(
        draw(
            "........",
            ".FSSc...",
            ".FSS....",
            "........",
        )
    )
    assert classes(detection) == [
        "........",
        ".ammb...",
        ".amm....",
        "........",
    ]


def test_la_clase_es_otra_dimension_que_el_nivel():
    # R: un 255 sin firma física, de nivel bajo (`clipped`), es de clase alta. s: una semilla justa
    # (ρ = 0,36), de nivel alto, es de clase baja. El nivel no cambia.
    detection = detect(
        draw(
            "..........",
            ".RR...ss..",
            "..........",
        )
    )
    assert classes(detection) == [
        "..........",
        ".aa...bb..",
        "..........",
    ]
    level = detection.level[1]
    assert level[1] == level[2] == 1 and level[6] == level[7] == 3  # bajo y alto, como sin intensidad


def test_con_bandas_en_bruto_la_clase_alta_es_la_reflectancia_de_0_79_sin_ningun_255():
    # Sin render no hay 255: la misma regla, con la reflectancia medida.
    scene = draw_bands(
        ".....",
        ".EEE.",
        ".....",
    )
    b12 = scene.bands["B12"].copy()
    b12[1, 1], b12[1, 3] = 0.79, 0.78
    scene = replace(scene, bands={**scene.bands, "B12": b12})
    assert classes(detect(scene)) == [
        ".....",
        ".amm.",
        ".....",
    ]


# --- En el análisis: el área de cada clase, sus contornos y los trozos más intensos -----------


def test_cada_clase_lleva_su_area_acumulada_con_horquilla_como_los_niveles():
    # Moverle 1 px el borde a una clase suelta la mezcla con las de al lado: el área de una clase cuenta
    # también las más intensas, y la de la baja es la de la capa.
    layer = fire_layer(
        draw(
            "........",
            ".FSSc...",
            ".FSS....",
            "........",
        )
    )
    assert layer.intensity is not None and layer.measures is not None
    by_class = [(item.intensity, item.area.value, item.area.unit) for item in layer.intensity.by_class]
    assert by_class == [("high", 2, "px2"), ("medium", 6, "px2"), ("low", 7, "px2")]
    assert all(item.area.range is not None for item in layer.intensity.by_class)
    assert layer.intensity.by_class[-1].area == layer.measures.area


def test_los_trozos_mas_intensos_van_por_su_numero_de_255_y_a_igualdad_por_tamano():
    intensity = intensity_of(draw(*FOUR_PIECES))
    assert intensity.reason is None
    # El más grande no tiene ningún 255: va el último.
    assert ranking(intensity) == [(3, 3), (2, 3), (2, 2), (0, 6)]
    first = intensity.most_intense[0]
    assert first.centroid_px == (6.5, 3.5) and first.bbox_px == (5, 3, 8, 4)


def test_solo_salen_los_5_trozos_mas_intensos():
    layer = fire_layer(draw("......................", ".FF.FF.FF.FF.FF.FF.FF.", "......................"))
    assert layer.measures is not None and layer.measures.component_count == 7
    assert layer.intensity is not None and len(layer.intensity.most_intense) == 5


def test_sin_fuego_no_hay_areas_ni_trozos_pero_la_intensidad_sigue_en_la_capa():
    intensity = intensity_of(draw("....", "....", "...."))
    assert intensity.by_class == [] and intensity.most_intense == []


def test_con_georreferencia_las_areas_van_en_hectareas_y_los_centros_tambien_en_lonlat():
    scene = replace(
        draw(*FOUR_PIECES),
        georeference=Georeference("EPSG:32630", (20.0, 0.0, 333900.0, 0.0, -20.0, 4496200.0), "file"),
    )
    intensity = intensity_of(scene)
    assert all(c.centroid_lonlat is not None for c in intensity.most_intense)
    assert intensity.by_class[0].area.unit == "ha"
    assert intensity.by_class[0].area.value == pytest.approx(7 * 400 / 1e4)  # 7 px de 20 m en 255


def test_solo_la_capa_de_fuego_activo_trae_intensidad():
    layers = analyze_with(draw(*FOUR_PIECES), *REGISTRY).layers
    assert [layer.kind for layer in layers if layer.intensity is not None] == ["active_fire"]


def test_el_metodo_dice_que_es_relativa_y_no_temperatura_ni_potencia():
    method = intensity_of(draw(*FOUR_PIECES)).method
    assert "relativa" in method and "ni temperatura ni potencia" in method


# --- Sin clases: la SWIR en JPEG o en render lineal ---------------------------------


def test_con_la_swir_en_jpeg_no_hay_clases_y_los_trozos_van_solo_por_tamano():
    # R03: la compresión baja los 255, y el orden por su número deja de valer (Spearman 0,02–0,88).
    detection = detect(draw(*FOUR_PIECES, fmt="jpeg"))
    assert detection.intensity is not None and detection.intensity.classes is None
    intensity = intensity_of(draw(*FOUR_PIECES, fmt="jpeg"))
    assert intensity.reason is not None and intensity.reason.startswith("SWIR en JPEG")
    assert intensity.by_class == []
    assert ranking(intensity) == [(None, 6), (None, 3), (None, 3), (None, 2)]


def test_con_solo_la_true_color_en_jpeg_si_hay_clases():
    # Las clases solo leen el B12 de la SWIR: la compresión de la True Color no las toca.
    scene = draw(*FOUR_PIECES)
    h, w = scene.valid.shape
    scene = replace(
        scene, true_color=OriginalImage("tc.jpg", "jpeg", b"", w, h, Render("cb_optimized", "detected"))
    )
    intensity = intensity_of(scene)
    assert intensity.reason is None
    assert ranking(intensity) == [(3, 3), (2, 3), (2, 2), (0, 6)]


def test_con_la_swir_en_render_lineal_no_hay_clases_porque_el_255_solo_dice_0_4():
    intensity = intensity_of(draw(*FOUR_PIECES, swir_render=Render("linear", "detected")))
    assert intensity.reason is not None and "ρ ≥ 0,4" in intensity.reason
    assert intensity.by_class == []
    assert ranking(intensity) == [(None, 6), (None, 3), (None, 3), (None, 2)]
