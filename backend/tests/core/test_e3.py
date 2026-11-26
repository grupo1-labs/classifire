"""La cadena E3 de R05 con escenas sintéticas diminutas: con B11 medida, los detectores la eligen solos.

Cada escena se dibuja con un carácter por píxel (ver `LEGEND`) y el resultado se lee igual: "A" alto,
"M" medio, "B" bajo y "." sin detección. Por defecto, la escena es la de unas bandas en bruto: radiometría
medida, sin render, a 20 m y con B11.
"""

from dataclasses import replace

import numpy as np

from tests.helpers import make_scene
from wildfire.core.detectors import (
    LEVEL_CODES,
    ActiveFire,
    BurnedArea,
    Detection,
    DetectionContext,
    NotApplicable,
)
from wildfire.core.models import Reason
from wildfire.core.scene import OriginalImage, Scene

# Vegetación sana: B12 < B11, como cualquier superficie que solo refleja el sol.
VEGETATION = {"B02": 0.04, "B03": 0.07, "B04": 0.05, "B8A": 0.3, "B11": 0.2, "B12": 0.1}

LEGEND: dict[str, dict[str, float]] = {
    ".": {},
    # Semilla de R01 (B12 ≥ 0,35 y B12/B8A = 6) que emite: B12/B11 = 2 ≥ 1,4 (HOTMAP).
    "E": {"B12": 0.6, "B8A": 0.1, "B11": 0.3},
    # La misma semilla de R01, pero sin emisión: B12/B11 = 1,09 < 1,4. Un reflejo, no una llama.
    "R": {"B12": 0.6, "B8A": 0.1, "B11": 0.55},
    # Candidato de R01 (B12 ≥ 0,25 y B12/B8A = 2,5), sin emisión: B12/B11 = 1,2. El borde de una llama.
    "c": {"B12": 0.3, "B8A": 0.12, "B11": 0.25},
    # Destello: visible ≥ 1, un reflejo especular.
    "*": {"B02": 1.2, "B03": 1.2, "B04": 1.2},
}

LEVEL_CHARS = {0: ".", LEVEL_CODES["low"]: "B", LEVEL_CODES["nominal"]: "M", LEVEL_CODES["high"]: "A"}


def draw(*rows: str, measured: bool = True, with_b11: bool = True) -> Scene:
    """La escena que dibujan las filas. Con `measured=False`, la reflectancia aproximada de dos PNG, sin
    escala: su B11 sería la de una SWIR B12-B11-B8A. Con `with_b11=False`, sin B11 aunque se dibuje."""
    shape = (len(rows), len(rows[0]))
    bands = {band: np.full(shape, value, np.float32) for band, value in VEGETATION.items()}
    for r, row in enumerate(rows):
        for c, char in enumerate(row):
            for band, value in LEGEND[char].items():
                bands[band][r, c] = value
    if not with_b11:
        del bands["B11"]
    if not measured:
        return make_scene(bands)
    h, w = shape
    return replace(
        make_scene(bands, scale_m=20.0),
        radiometry="measured",
        render=None,
        true_color=OriginalImage("bandas.tif", "tiff", b"", w, h),
        swir=OriginalImage("bandas.tif", "tiff", b"", w, h),
    )


def detect_fire(scene: Scene) -> Detection:
    result = ActiveFire().detect(scene, DetectionContext())
    assert not isinstance(result, NotApplicable), result.reason
    return result


def detect_burned(scene: Scene) -> Detection:
    result = BurnedArea().detect(scene, DetectionContext())
    assert not isinstance(result, NotApplicable), result.reason
    return result


def levels(detection: Detection) -> list[str]:
    return ["".join(LEVEL_CHARS[int(code)] for code in row) for row in detection.level]


def reasons(detection: Detection) -> dict[Reason, list[str]]:
    """Dónde va cada motivo, dibujado como la escena: "x" en sus píxeles. Solo los motivos con algún píxel."""
    return {
        reason: ["".join("x" if marked else "." for marked in row) for row in where]
        for reason, where in detection.reason_masks.items()
        if where.any()
    }


# --- Qué cadena: la elige la escena, no el escenario -------------------------------

REFLECTION = ("......", "..RR..", "..RR..", "......")


def test_con_b11_medida_un_reflejo_sin_emision_no_es_fuego():
    assert levels(detect_fire(draw(*REFLECTION))) == [
        "......",
        "......",
        "......",
        "......",
    ]


def test_sin_b11_o_con_b11_aproximada_sigue_la_cadena_de_f1():
    # La regla de R01 no mira B11: el mismo reflejo es fuego en la cadena del escenario 1. El B11 de una SWIR
    # B12-B11-B8A no vale para el cociente: hace falta la reflectancia medida.
    expected = ["......", "..AA..", "..AA..", "......"]
    assert levels(detect_fire(draw(*REFLECTION, with_b11=False))) == expected
    assert levels(detect_fire(draw(*REFLECTION, measured=False))) == expected


# --- El fuego activo: `b12_b11` y el destello sobre la regla de R01 ------------------


def test_un_trozo_con_algun_pixel_que_emite_es_fuego_entero_con_los_niveles_y_motivos_de_f1():
    # Basta un píxel con B12 ≥ 1,4·B11: el resto del trozo no emite y se queda. Alto, la semilla física;
    # medio, el crecimiento, con su motivo, como en el escenario 1.
    detection = detect_fire(
        draw(
            "........",
            ".cERRc..",
            "..RR....",
            "........",
        )
    )
    assert levels(detection) == [
        "........",
        ".MAAAM..",
        "..AA....",
        "........",
    ]
    assert reasons(detection) == {
        "growth_only": [
            "........",
            ".x...x..",
            "........",
            "........",
        ]
    }


def test_con_b11_medida_un_trozo_junto_a_un_destello_no_es_fuego_aunque_emita():
    # E3 conserva el destello de la cadena del escenario 1: a 20 m, la holgura es de 2 px.
    assert levels(
        detect_fire(
            draw(
                "........",
                ".EE.*...",
                ".EE.....",
                "........",
            )
        )
    ) == [
        "........",
        "........",
        "........",
        "........",
    ]


# --- La ficha dice qué cadena se ha usado ------------------------------------------


def test_el_metodo_de_cada_capa_nombra_la_cadena_e3_solo_cuando_la_usa():
    e3 = draw(*REFLECTION)
    f1 = draw(*REFLECTION, with_b11=False)
    assert "E3" in detect_fire(e3).method and "B11" in detect_fire(e3).method
    assert "E3" in detect_burned(e3).method
    assert "E3" not in detect_fire(f1).method and "E3" not in detect_burned(f1).method
