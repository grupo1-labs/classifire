"""Fuego activo del escenario 1 con escenas sintéticas diminutas: la cadena de R05 y los niveles de R11.

Cada escena se dibuja con un carácter por píxel (ver `LEGEND`) y el resultado se lee igual: "A" alto,
"M" medio, "B" bajo y "." sin fuego.
"""

from dataclasses import replace
from typing import NamedTuple

import numpy as np
import pytest

from tests.helpers import make_scene
from wildfire.core.analysis import analyze
from wildfire.core.detectors import (
    LEVEL_CODES,
    REGISTRY,
    ActiveFire,
    Detection,
    DetectionContext,
    Detector,
    NotApplicable,
)
from wildfire.core.measures import FRAGMENTED_WARNING
from wildfire.core.models import Analysis, ImageRef, Images, Reason
from wildfire.core.scene import ImageFormat, OriginalImage, Render, Scene
from wildfire.core.timing import Stopwatch

# Vegetación sana en las cinco bandas de los dos PNG.
VEGETATION = {"B02": 0.04, "B03": 0.07, "B04": 0.05, "B8A": 0.3, "B12": 0.1}
SEED = {"B12": 0.6, "B8A": 0.1}  # B12 ≥ 0,35 y B12/B8A = 6 ≥ 4
WHITE = {"B02": 1.2, "B03": 1.2, "B04": 1.2}


class Pixel(NamedTuple):
    """Un píxel dibujado: las bandas que cambian sobre la vegetación y sus marcas en la escena."""

    bands: dict[str, float]
    b12_clipped: bool = False
    valid: bool = True
    overlay: bool = False


LEGEND: dict[str, Pixel] = {
    ".": Pixel({}),
    "S": Pixel(SEED),  # semilla física
    "s": Pixel({"B12": 0.36, "B8A": 0.08}),  # semilla justa: B12 = 0,36 y B12/B8A = 4,5
    "u": Pixel({"B12": 0.34, "B8A": 0.01}),  # B12/B8A = 34, pero B12 < 0,35: no es semilla
    "q": Pixel({"B12": 0.60, "B8A": 0.16}),  # B12 alto, pero B12/B8A = 3,75 < 4: no es semilla
    # Candidato: B12 ≥ 0,25 y B12/B8A = 2,5 ≥ 2, sin llegar a semilla.
    "c": Pixel({"B12": 0.3, "B8A": 0.12}),
    "k": Pixel({"B12": 0.26, "B8A": 0.12}),  # candidato justo: B12 = 0,26 y B12/B8A = 2,2
    "n": Pixel({"B12": 0.24, "B8A": 0.01}),  # B12 < 0,25: no es candidato
    "r": Pixel({"B12": 0.50, "B8A": 0.26}),  # B12/B8A = 1,9 < 2: no es candidato
    # B12 en 255 (con hcv, ρ ≥ 0,79). Con firma física (B12/B8A = 5,3 ≥ 4)…
    "F": Pixel({"B12": 0.8, "B8A": 0.15}, b12_clipped=True),
    # … o sin ella (B12/B8A = 3,2), pero con el B8A de fondo de llama (≤ 0,30).
    "R": Pixel({"B12": 0.8, "B8A": 0.25}, b12_clipped=True),
    # … o con un B8A que no es de llama (> 0,30): un tejado o un suelo claro.
    "T": Pixel({"B12": 0.8, "B8A": 0.5}, b12_clipped=True),
    # Destello: visible ≥ 1, un reflejo especular (una superficie lambertiana no pasa de 1).
    "*": Pixel(WHITE),
    "a": Pixel({"B02": 1.0}),  # en el azul y justo en 1
    "v": Pixel({"B03": 1.2}),  # en el verde
    "#": Pixel(SEED, valid=False),  # sin dato, con la firma de una semilla física
    "@": Pixel(WHITE, valid=False, overlay=True),  # un rótulo blanco dibujado encima
}

LEVEL_CHARS = {0: ".", LEVEL_CODES["low"]: "B", LEVEL_CODES["nominal"]: "M", LEVEL_CODES["high"]: "A"}


def draw(
    *rows: str, fmt: ImageFormat = "png", swir_render: Render | None = None, scale_m: float | None = None
) -> Scene:
    """La escena que dibujan las filas. Por defecto, la exportación de Copernicus Browser en PNG, con los
    renders detectados (True Color L2A optimizado y SWIR hcv) y sin escala."""
    shape = (len(rows), len(rows[0]))
    bands = {band: np.full(shape, value, np.float32) for band, value in VEGETATION.items()}
    b12_clipped, valid, overlay = np.zeros(shape, bool), np.ones(shape, bool), np.zeros(shape, bool)
    for r, row in enumerate(rows):
        for c, char in enumerate(row):
            pixel = LEGEND[char]
            for band, value in pixel.bands.items():
                bands[band][r, c] = value
            b12_clipped[r, c], valid[r, c], overlay[r, c] = pixel.b12_clipped, pixel.valid, pixel.overlay
    scene = make_scene(bands, valid=valid, scale_m=scale_m, clipped={"B12": b12_clipped})
    h, w = shape
    return replace(
        scene,
        true_color=OriginalImage(f"tc.{fmt}", fmt, b"", w, h, Render("cb_optimized", "detected")),
        swir=OriginalImage(f"sw.{fmt}", fmt, b"", w, h, swir_render or Render("hcv", "detected")),
        overlay=overlay if overlay.any() else None,
    )


def detect(scene: Scene) -> Detection:
    result = ActiveFire().detect(scene, DetectionContext())
    assert not isinstance(result, NotApplicable), result.reason
    return result


def analyze_with(scene: Scene, *detectors: Detector) -> Analysis:
    h, w = scene.valid.shape
    images = Images(
        true_color=ImageRef(path="true_color.png", width=w, height=h),
        swir=ImageRef(path="swir.png", width=w, height=h),
    )
    return analyze(scene, analysis_id="0" * 16, images=images, stopwatch=Stopwatch(), detectors=detectors)


def levels(detection: Detection) -> list[str]:
    return ["".join(LEVEL_CHARS[int(code)] for code in row) for row in detection.level]


def reasons(detection: Detection) -> dict[Reason, list[str]]:
    """Dónde va cada motivo, dibujado como la escena: "x" en sus píxeles. Solo los motivos con algún píxel."""
    return {
        reason: ["".join("x" if marked else "." for marked in row) for row in where]
        for reason, where in detection.reason_masks.items()
        if where.any()
    }


# --- Qué es fuego: la cadena del escenario 1 de R05 -------------------------------


def test_una_semilla_fisica_es_fuego_de_nivel_alto_sin_motivos():
    detection = detect(
        draw(
            "......",
            "..SS..",
            "..SS..",
            "......",
        )
    )
    assert levels(detection) == [
        "......",
        "..AA..",
        "..AA..",
        "......",
    ]
    assert detection.mask.sum() == 4
    assert reasons(detection) == {}


def test_el_crecimiento_alrededor_de_una_semilla_es_nivel_medio_y_llega_a_2_px():
    detection = detect(
        draw(
            "..........",
            ".SScccc...",
            ".SS.......",
            "..........",
        )
    )
    assert levels(detection) == [
        "..........",
        ".AAMM.....",
        ".AA.......",
        "..........",
    ]
    assert reasons(detection) == {
        "growth_only": [
            "..........",
            "...xx.....",
            "..........",
            "..........",
        ]
    }


def test_la_semilla_fisica_pide_b12_de_0_35_y_cociente_de_4_a_la_vez():
    detection = detect(
        draw(
            "..........",
            ".ss.......",
            "..........",
            ".uu....qq.",
            "..........",
        )
    )
    assert levels(detection) == [
        "..........",
        ".AA.......",
        "..........",
        "..........",
        "..........",
    ]


def test_el_fuego_crece_en_cruz_por_los_candidatos_y_no_en_diagonal():
    # Arriba, dos candidatos justos: crece 2 px. Al lado, uno con B12 < 0,25 y otro con cociente < 2; en
    # diagonal, un candidato al que no se llega por los lados.
    detection = detect(
        draw(
            "..........",
            "....k.....",
            "....k.....",
            "...rSSn...",
            "......c...",
            "..........",
        )
    )
    assert levels(detection) == [
        "..........",
        "....M.....",
        "....M.....",
        "....AA....",
        "..........",
        "..........",
    ]


def test_el_fuego_crece_hasta_el_borde_de_la_imagen():
    detection = detect(
        draw(
            "Scc...",
            "S.....",
            "c.....",
            "c.....",
        )
    )
    assert levels(detection) == [
        "AMM...",
        "A.....",
        "M.....",
        "M.....",
    ]


def test_sin_marca_de_recorte_del_b12_no_hay_semilla_de_recorte():
    # Las bandas en bruto (escenario 3) no pasan por un render, así que su carga no marca recorte.
    scene = replace(draw("......", "..SS..", "......"), clipped={})
    assert levels(detect(scene)) == ["......", "..AA..", "......"]


def test_un_pixel_suelto_no_es_fuego_pero_dos_juntos_si():
    detection = detect(
        draw(
            ".........",
            ".S....Sc.",
            ".........",
        )
    )
    assert levels(detection) == [
        ".........",
        "......AM.",
        ".........",
    ]


def test_un_b12_en_255_solo_siembra_con_el_b8a_de_una_llama():
    detection = detect(
        draw(
            "........",
            ".RR..TT.",
            "........",
        )
    )
    assert levels(detection) == [
        "........",
        ".BB.....",
        "........",
    ]


def test_con_la_swir_lineal_un_b12_en_255_no_siembra():
    # En lineal, un 255 solo dice ρ ≥ 0,4, y no fuego; con hcv, ρ ≥ 0,79. Lo que crece de una semilla
    # física sigue siendo fuego, de nivel bajo por el recorte.
    rows = ("..........", ".RR...SSR.", "..........")
    assert levels(detect(draw(*rows))) == ["..........", ".BB...AAB.", ".........."]
    linear = draw(*rows, swir_render=Render("linear", "detected"))
    assert levels(detect(linear)) == ["..........", "......AAB.", ".........."]


GLINTS = (
    "............",
    ".SSc....SS..",
    ".SS.....SS..",
    "...*.......*",
    "............",
)


def test_el_destello_quita_el_trozo_entero_con_un_reflejo_a_menos_de_40_m():
    # A 60 m/px, la holgura de 40 m es 1 px. El reflejo de la izquierda está a 1 px del trozo (en diagonal)
    # y se lo lleva entero, con su crecimiento; el de la derecha, a 2 px, no.
    assert levels(detect(draw(*GLINTS, scale_m=60))) == [
        "............",
        "........AA..",
        "........AA..",
        "............",
        "............",
    ]


def test_la_holgura_del_destello_pasa_a_pixeles_con_la_escala_real_o_la_supuesta():
    # A 20 m/px, los 40 m son 2 px: los dos reflejos se llevan su trozo. Sin escala se suponen esos 20 m/px.
    assert levels(detect(draw(*GLINTS, scale_m=20))) == ["............"] * 5
    detection = detect(draw(*GLINTS))
    assert levels(detection) == ["............"] * 5
    assert "redondeados a píxeles enteros: 2 px sin escala" in detection.method


def test_a_10_m_por_pixel_la_holgura_del_destello_es_de_4_px():
    # El reflejo de la izquierda está a 4 px del trozo y se lo lleva; el de la derecha, a 5 px, no.
    detection = detect(draw("...................", ".SS...*.....SS....*", "...................", scale_m=10))
    assert levels(detection) == [
        "...................",
        "............AA.....",
        "...................",
    ]


def test_el_destello_mira_las_tres_bandas_del_visible_tambien_en_diagonal():
    # A 60 m/px, 1 px de holgura: el reflejo en el azul (en diagonal) y el del verde se llevan su trozo.
    detection = detect(
        draw(
            "...........",
            ".SS........",
            "...a.......",
            "...........",
            ".SSv....SS.",
            "...........",
            scale_m=60,
        )
    )
    assert levels(detection) == [
        "...........",
        "...........",
        "...........",
        "...........",
        "........AA.",
        "...........",
    ]


def test_lo_que_no_es_valido_no_siembra_no_crece_ni_hace_de_destello():
    detection = detect(
        draw(
            "............",
            ".##cc...SS#.",
            "........SS@.",
            "............",
        )
    )
    assert levels(detection) == [
        "............",
        "........AA..",
        "........AA..",
        "............",
    ]


# --- El nivel: R11 sobre lo que queda ---------------------------------------------


def test_un_b12_en_255_sin_firma_fisica_es_nivel_bajo_por_el_recorte():
    detection = detect(
        draw(
            "..........",
            ".FF...RR..",
            "..........",
        )
    )
    assert levels(detection) == [
        "..........",
        ".AA...BB..",
        "..........",
    ]
    assert reasons(detection) == {"clipped": ["..........", "......xx..", ".........."]}


def test_con_jpeg_el_crecimiento_pasa_a_nivel_bajo_y_la_semilla_sigue_en_alto():
    detection = detect(
        draw(
            "..........",
            ".SScccc...",
            ".SS.......",
            "..........",
            fmt="jpeg",
        )
    )
    assert levels(detection) == [
        "..........",
        ".AABB.....",
        ".AA.......",
        "..........",
    ]
    growth = [
        "..........",
        "...xx.....",
        "..........",
        "..........",
    ]
    assert reasons(detection) == {"growth_only": growth, "jpeg": growth}


def test_con_jpeg_el_nivel_bajo_separa_el_solo_recorte_del_crecimiento():
    # Cada píxel lleva sus motivos: el recorte, `clipped`; el crecimiento, `growth_only` y `jpeg`.
    detection = detect(draw("..........", ".SSc..RR..", "..........", fmt="jpeg"))
    assert levels(detection) == ["..........", ".AAB..BB..", ".........."]
    growth = ["..........", "...x......", ".........."]
    assert reasons(detection) == {
        "clipped": ["..........", "......xx..", ".........."],
        "growth_only": growth,
        "jpeg": growth,
    }


@pytest.mark.parametrize(
    ("true_color", "swir", "growth", "growth_reasons"),
    [("jpeg", "png", "M", ["growth_only"]), ("png", "jpeg", "B", ["growth_only", "jpeg"])],
    ids=["true-color-en-jpeg", "swir-en-jpeg"],
)
def test_el_nivel_del_crecimiento_lo_decide_el_formato_de_la_swir(
    true_color: ImageFormat, swir: ImageFormat, growth: str, growth_reasons: list[Reason]
):
    # El crecimiento solo lee la SWIR (B12 y B8A): una True Color en JPEG no lo rebaja.
    scene = draw("........", ".SScc...", "........")
    scene = replace(
        scene, true_color=replace(scene.true_color, format=true_color), swir=replace(scene.swir, format=swir)
    )
    detection = detect(scene)
    assert levels(detection) == ["........", f".AA{growth * 2}...", "........"]
    assert reasons(detection) == {reason: ["........", "...xx...", "........"] for reason in growth_reasons}


# --- En el análisis ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("fmt", "zones", "areas"),
    [
        # El área de cada nivel es la acumulada: ese nivel y los más seguros.
        (
            "png",
            [("high", []), ("low", ["clipped"]), ("nominal", ["growth_only"])],
            {"high": 2, "nominal": 3, "low": 5},
        ),
        # Con JPEG, el nivel bajo tiene dos zonas: el visor da el porqué de la que se toca.
        (
            "jpeg",
            [("high", []), ("low", ["clipped"]), ("low", ["growth_only", "jpeg"])],
            {"high": 2, "low": 5},
        ),
    ],
)
def test_el_fuego_del_registro_llega_al_analisis_con_sus_niveles_y_el_porque_de_cada_zona(
    fmt: ImageFormat, zones, areas
):
    fire = next(d for d in REGISTRY if d.kind == "active_fire")
    analysis = analyze_with(
        draw(
            "..........",
            ".SSc..RR..",
            "..........",
            fmt=fmt,
        ),
        fire,
    )
    (layer,) = analysis.layers
    assert layer.status == "ok"
    assert "semilla" in layer.method
    assert layer.contours is not None and layer.measures is not None
    # Lo que lee el visor al tocar una zona: su nivel y sus motivos.
    assert sorted((f.properties.level, f.properties.reasons) for f in layer.contours.pixel.features) == zones
    assert {x.level: x.area.value for x in layer.measures.by_level} == areas


def test_la_capa_de_fuego_no_avisa_de_delimitacion_fragmentada_y_la_de_area_quemada_si():
    # Dos trozos de 2 px de fuego, que también son quemado: al mover el borde 1 px, el área de las dos capas
    # cambia mucho más de un 30 %. El fuego es fino por naturaleza, y sus niveles ya dicen cuánto nos fiamos.
    scene = draw(
        "........",
        ".SS.....",
        "........",
        ".....SS.",
        "........",
    )
    layers = {layer.kind: layer for layer in analyze_with(scene, *REGISTRY).layers}
    assert FRAGMENTED_WARNING not in layers["active_fire"].warnings
    assert FRAGMENTED_WARNING in layers["burned_area"].warnings


def test_sin_las_bandas_visibles_no_aplica_porque_el_destello_las_necesita():
    scene = make_scene({"B12": np.full((3, 4), 0.6), "B8A": np.full((3, 4), 0.1)})
    (layer,) = analyze_with(scene, ActiveFire()).layers
    assert layer.status == "not_applicable"
    assert layer.reason == "Falta la banda B02, B03, B04 en la escena."


# --- Los avisos de los renders ----------------------------------------------------

SWIR_ASSUMED_WARNING = "Render del SWIR supuesto, no detectado: si la imagen usa otro, los umbrales no valen."
TRUE_COLOR_ASSUMED_WARNING = (
    "Render de la True Color supuesto, no detectado: el filtro de destellos puede fallar."
)
DETECTED_SWIR = Render("hcv", "detected")


def test_con_el_render_de_la_swir_supuesto_la_capa_lo_avisa():
    rows = ("......", "..SS..", "......")
    assumed = detect(draw(*rows, swir_render=Render("hcv", "assumed")))
    assert list(assumed.warnings) == [SWIR_ASSUMED_WARNING]
    assert list(detect(draw(*rows)).warnings) == []


def with_renders(scene: Scene, true_color: Render | None, swir: Render | None) -> Scene:
    """La escena con el render de cada imagen; con None, la imagen no trae el suyo."""
    return replace(
        scene, true_color=replace(scene.true_color, render=true_color), swir=replace(scene.swir, render=swir)
    )


# El destello lee el visible, que sale de invertir la True Color: avisa con la misma condición que el humo
# provisional (test_smoke.py), porque los dos dependen de esa inversa.
@pytest.mark.parametrize(
    ("change", "warnings"),
    [
        (lambda s: s, []),  # el de `draw`: L2A optimizado, detectado
        (
            lambda s: with_renders(s, Render("cb_optimized", "assumed"), DETECTED_SWIR),
            [TRUE_COLOR_ASSUMED_WARNING],
        ),
        # Reflectancia aproximada de un render que nadie conoce.
        (lambda s: with_renders(replace(s, render=None), None, DETECTED_SWIR), [TRUE_COLOR_ASSUMED_WARNING]),
        # El render común supuesto, el lineal de las escenas de prueba: va detrás del aviso de la SWIR.
        (lambda s: with_renders(s, None, None), [SWIR_ASSUMED_WARNING, TRUE_COLOR_ASSUMED_WARNING]),
        # Bandas originales: reflectancia real y sin render.
        (lambda s: with_renders(replace(s, radiometry="measured", render=None), None, None), []),
    ],
    ids=["detectado", "supuesto", "desconocido", "comun-supuesto", "bandas-originales"],
)
def test_sin_el_render_de_la_true_color_detectado_el_fuego_avisa_de_que_el_destello_puede_fallar(
    change, warnings
):
    assert list(detect(change(draw("......", "..SS..", "......"))).warnings) == warnings


def test_con_la_reflectancia_aproximada_y_la_swir_sin_render_conocido_el_fuego_avisa_como_con_la_true_color():
    scene = draw("......", "..SS..", "......")
    unknown = with_renders(replace(scene, render=None), scene.true_color.render, None)
    assert list(detect(unknown).warnings) == [SWIR_ASSUMED_WARNING]


# --- Con el 24 jul real -----------------------------------------------------------


@pytest.mark.slow
def test_con_el_png_lineal_del_24_jul_se_ven_los_tres_niveles():
    from tests.acceptance.cases import FIRE  # cargan rasterio: solo en las lentas
    from wildfire.inputs import InputFile, load_png_pair

    FIRE.require()
    scene = load_png_pair(
        InputFile("true_color.png", (FIRE.folder / "true_color.png").read_bytes()),
        InputFile("swir.png", (FIRE.folder / "swir.png").read_bytes()),
    )
    fire = next(d for d in REGISTRY if d.kind == "active_fire")
    (layer,) = analyze_with(scene, fire).layers
    assert layer.contours is not None and layer.measures is not None
    areas = {x.level: x.area.value for x in layer.measures.by_level}
    print("\n24 jul, png-lineal, áreas acumuladas:", areas, "px")
    zones = {(f.properties.level, tuple(f.properties.reasons)) for f in layer.contours.pixel.features}
    assert zones == {("high", ()), ("nominal", ("growth_only",)), ("low", ("clipped",))}
