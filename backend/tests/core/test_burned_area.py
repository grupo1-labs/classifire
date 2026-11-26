"""Área quemada limpia del escenario 1 con escenas sintéticas diminutas: la cadena de R05 y sus tres niveles.

Cada escena se dibuja con un carácter por píxel (ver `LEGEND`) y el resultado se lee igual: "P" probable,
"p" posible, "b" bajo y "." sin quemar. Un píxel con nivel está en la máscara (`Detection` lo exige).
"""

from dataclasses import replace
from typing import NamedTuple

import numpy as np
import pytest

from tests.helpers import make_scene
from wildfire.core.analysis import analyze
from wildfire.core.detectors import LEVEL_CODES, REGISTRY, BurnedArea, Detection, DetectionContext
from wildfire.core.detectors.active_fire import SWIR_RENDER_ASSUMED_WARNING
from wildfire.core.detectors.base import LevelArray
from wildfire.core.models import ImageRef, Images
from wildfire.core.scene import ImageFormat, OriginalImage, Render, Scene
from wildfire.core.timing import Stopwatch

# Vegetación sana en las cinco bandas de los dos PNG: NBR = 0,5.
VEGETATION = {"B02": 0.04, "B03": 0.07, "B04": 0.05, "B8A": 0.3, "B12": 0.1}
CHARRED = {"B8A": 0.1, "B12": 0.2}  # NBR = −0,33 y, con el B04 de la vegetación, BAI = 244: carbón
# NBR = −0,17, pero lejos del punto del carbón (BAI = 13 < 0,3 × 244 y < 100): suelo claro o pasto seco.
SOIL = {"B04": 0.3, "B8A": 0.25, "B12": 0.35}
HIGH, NOMINAL, LOW = LEVEL_CODES["high"], LEVEL_CODES["nominal"], LEVEL_CODES["low"]


class Pixel(NamedTuple):
    """Un píxel dibujado: las bandas que cambian sobre la vegetación y sus marcas."""

    bands: dict[str, float]
    fire: int = 0  # el nivel con el que lo marca el detector de fuego activo (0 = sin fuego)
    valid: bool = True
    overlay: bool = False


LEGEND: dict[str, Pixel] = {
    ".": Pixel({}),
    "Q": Pixel(CHARRED),  # quemado probable: NBR < −0,25
    # Quemado posible: NBR = −0,14; BAI = 123, con carbón como el probable (R05) y en absoluto (≥ 100, R22).
    "q": Pixel({"B04": 0.1, "B8A": 0.15, "B12": 0.2}),
    "F": Pixel(CHARRED, fire=HIGH),  # fuego activo de nivel alto sobre lo quemado
    "f": Pixel({}, fire=HIGH),  # fuego activo de nivel alto sobre la vegetación, fuera de lo quemado
    "L": Pixel(CHARRED, fire=LOW),  # fuego activo de nivel bajo (un tejado) sobre lo quemado
    "l": Pixel({}, fire=LOW),  # fuego activo de nivel bajo sobre la vegetación
    # Semilla física de fuego activo (B12 ≥ 0,35 y B12/B8A = 6 ≥ 4), para el detector del registro.
    # También es quemado: NBR = −0,71, con carbón.
    "S": Pixel({"B12": 0.6, "B8A": 0.1}),
    "s": Pixel(SOIL),
    "X": Pixel({"B12": 0.6, "B8A": 0.1}, fire=HIGH),  # la semilla física con su fuego activo de nivel alto
    "g": Pixel(SOIL, fire=NOMINAL),  # fuego activo de crecimiento (nivel medio) sobre el suelo: sin semilla
    "t": Pixel(SOIL, fire=LOW),  # un tejado: fuego activo de nivel bajo sobre el suelo, sin carbón
    # Agua: NBR = −0,2, pero B8A + B12 = 0,05 < 0,1, donde el NBR no significa nada.
    "w": Pixel({"B8A": 0.02, "B12": 0.03}),
    # Lo dibujado encima: un rótulo blanco (NBR = 0)…
    "@": Pixel({"B04": 1.0, "B8A": 1.0, "B12": 1.0}, valid=False, overlay=True),
    # … y uno oscuro que, leído tal cual, sería quemado con carbón (NBR = −0,33 y BAI = 86).
    "&": Pixel({"B04": 0.0, **CHARRED}, valid=False, overlay=True),
    "#": Pixel(CHARRED, valid=False),  # sin dato (relleno o barra), con firma de quemado
}

LEVEL_CHARS = {0: ".", LEVEL_CODES["low"]: "b", LEVEL_CODES["nominal"]: "p", LEVEL_CODES["high"]: "P"}


def draw(
    *rows: str,
    fmt: ImageFormat = "png",
    true_color_render: Render | None = None,
    swir_render: Render | None = None,
    scale_m: float | None = None,
) -> tuple[Scene, LevelArray]:
    """La escena que dibujan las filas y el fuego activo que hay en ella, con su nivel. Por defecto, la
    exportación de Copernicus Browser en PNG, con los dos renders detectados y sin escala (se suponen
    20 m/px)."""
    shape = (len(rows), len(rows[0]))
    bands = {band: np.full(shape, value, np.float32) for band, value in VEGETATION.items()}
    fire, valid, overlay = np.zeros(shape, np.uint8), np.ones(shape, bool), np.zeros(shape, bool)
    for r, row in enumerate(rows):
        for c, char in enumerate(row):
            pixel = LEGEND[char]
            for band, value in pixel.bands.items():
                bands[band][r, c] = value
            fire[r, c], valid[r, c], overlay[r, c] = pixel.fire, pixel.valid, pixel.overlay
    h, w = shape
    scene = replace(
        make_scene(bands, valid=valid, scale_m=scale_m),
        render=None,
        true_color=OriginalImage(
            f"tc.{fmt}", fmt, b"", w, h, true_color_render or Render("cb_optimized", "detected")
        ),
        swir=OriginalImage(f"sw.{fmt}", fmt, b"", w, h, swir_render or Render("hcv", "detected")),
        overlay=overlay if overlay.any() else None,
    )
    return scene, fire


def detect(scene: Scene, fire: LevelArray, main_fire_only: bool = True) -> Detection:
    """El área quemada con el fuego activo que le daría el registro, con su nivel."""
    context = DetectionContext(
        main_fire_only=main_fire_only,
        detections={"active_fire": Detection(mask=fire > 0, level=fire, method="prueba")},
    )
    result = BurnedArea().detect(scene, context)
    assert isinstance(result, Detection)
    return result


def read(detection: Detection) -> list[str]:
    return ["".join(LEVEL_CHARS[int(v)] for v in row) for row in detection.level]


def gap_filled(detection: Detection) -> list[str]:
    """Dónde lleva el motivo `gap_filled`: "x" en sus píxeles."""
    where = detection.reason_masks.get("gap_filled", np.zeros_like(detection.mask))
    return ["".join("x" if marked else "." for marked in row) for row in where]


def test_un_hueco_pequeno_se_cierra_y_sale_como_posible_con_su_motivo():
    rows = (
        "........",
        ".FQQqqq.",
        ".QQ.q.q.",
        ".QQQqqq.",
        "........",
    )
    # A 60 m/px, el cierre de 40 m es de 1 px.
    scene, fire = draw(*rows, scale_m=60)
    detection = detect(scene, fire)
    assert read(detection) == [
        "........",
        ".PPPppp.",
        ".PPpppp.",
        ".PPPppp.",
        "........",
    ]
    # Solo lo que añade el cierre lleva el motivo; el resto de lo posible, ninguno.
    assert gap_filled(detection) == [
        "........",
        "........",
        "...x.x..",
        "........",
        "........",
    ]
    # A 100 m/px, 40 m no llegan a 1 px: no hay cierre ni motivo.
    scene, fire = draw(*rows, scale_m=100)
    detection = detect(scene, fire)
    assert read(detection)[2] == ".PP.p.p."
    assert gap_filled(detection) == ["........"] * 5


def test_sin_escala_el_cierre_de_40_m_es_de_2_px_y_cierra_un_hueco_de_4_px_y_no_uno_de_5():
    # Se suponen 20 m/px. A los 60 m/px de antes, el cierre era de 1 px y no lo cerraba.
    empty = "." * 25
    row = "..FQQQ....QQQQ.....QQQQ.."
    scene, fire = draw(empty, empty, row, empty, empty)
    detection = detect(scene, fire)
    assert read(detection)[2] == "..PPPPppppPPPP.....PPPP.."
    assert gap_filled(detection)[2] == "......xxxx..............."
    assert "Un cierre de 40 m, redondeado a píxeles (2 px sin escala)" in detection.method
    scene, fire = draw(empty, empty, row, empty, empty, scale_m=60)
    assert read(detect(scene, fire))[2] == "..PPPP....PPPP.....PPPP.."


def test_a_10_m_por_pixel_el_cierre_de_40_m_cierra_un_hueco_de_8_px_y_no_uno_de_9():
    empty = "." * 37
    scene, fire = draw(*[empty] * 4, "....FQQQ........QQQQ.........QQQQ....", *[empty] * 4, scale_m=10)
    detection = detect(scene, fire)
    assert read(detection) == [*[empty] * 4, "....PPPPppppppppPPPP.........PPPP....", *[empty] * 4]
    assert gap_filled(detection)[4] == "........xxxxxxxx....................."


def test_un_hueco_en_el_borde_de_la_imagen_no_se_cierra_porque_fuera_esta_vacio():
    # A 60 m/px, el cierre de 40 m es de 1 px: se cierra el hueco de dentro, no el del borde.
    scene, fire = draw(
        "QQQQQ...",
        ".QQ.Q...",
        "FQQQQ...",
        "........",
        scale_m=60,
    )
    assert read(detect(scene, fire)) == [
        "PPPPP...",
        ".PPpP...",
        "PPPPP...",
        "........",
    ]


def test_lo_dibujado_encima_toma_la_clase_y_el_nivel_del_pixel_sin_dibujo_mas_cercano():
    scene, fire = draw(
        "............",
        ".QQQQQQQ....",
        ".QQ@@@@@@@@.",  # un rótulo de 3 px de alto, más de lo que cierra el cierre, cruza el trozo…
        ".QQ@@@@@@@@.",
        ".FQ@@@@@@@@.",
        ".QQQQQQQ....",
        ".QQQ#QQQ....",  # … que tiene un píxel sin dato
        "............",
        "........&&&.",  # un rótulo oscuro sobre la vegetación
        "............",
    )
    # Ni el rótulo agujerea el trozo ni el oscuro fabrica quemado. El píxel sin dato no se rellena ni se
    # cierra: debajo no hay imagen.
    assert read(detect(scene, fire)) == [
        "............",
        ".PPPPPPP....",
        ".PPPPPPP....",
        ".PPPPPPP....",
        ".PPPPPPP....",
        ".PPPPPPP....",
        ".PPP.PPP....",
        "............",
        "............",
        "............",
    ]


def test_un_rotulo_sobre_el_relleno_sin_dato_no_toma_lo_quemado_del_pixel_valido_mas_cercano():
    # El rótulo cruza el borde de la imagen. Lo que tapa la imagen toma su vecino sin dibujo, quemado; lo que
    # cae sobre el relleno tiene más cerca el relleno que la imagen, y como él se queda fuera (R05).
    scene, fire = draw(
        "#####QQQQ.",
        "##@@@@@@F.",
        "#####QQQQ.",
        "#####QQQQ.",
    )
    assert read(detect(scene, fire)) == [
        ".....PPPP.",
        ".....PPPP.",
        ".....PPPP.",
        ".....PPPP.",
    ]


def test_la_fila_que_oscurece_la_barra_toma_la_imagen_de_debajo_y_la_barra_se_queda_fuera():
    # La carga marca como dibujada encima la fila bajo la barra de la descarga básica, que la barra oscurece.
    # Al buscar el vecino sin dibujo, la barra cuenta como dibujo (R05): la fila toma la imagen, no la barra.
    scene, fire = draw(
        "##########",
        "##########",
        "@@@@@@@@@@",
        "QQ@@QQQQQQ",
        "QQ@@QFQQQQ",
        "QQQQQQQQQQ",
    )
    assert read(detect(scene, fire)) == [
        "..........",
        "..........",
        "PPPPPPPPPP",
        "PPPPPPPPPP",
        "PPPPPPPPPP",
        "PPPPPPPPPP",
    ]


@pytest.mark.parametrize("fmt", ["png", "jpeg"])
def test_el_nivel_va_por_tramos_de_nbr_y_con_jpeg_no_se_rebaja(fmt: ImageFormat):
    scene, fire = draw(
        "........",
        ".FQQqq..",
        ".QQQqq..",
        "........",
        fmt=fmt,
    )
    assert read(detect(scene, fire)) == [
        "........",
        ".PPPpp..",
        ".PPPpp..",
        "........",
    ]


def test_un_trozo_sin_carbon_y_sin_fuego_se_quita():
    scene, fire = draw(
        "............",
        ".FQQ....sss.",
        ".QQQ....sss.",
        "............",
        "............",
        "............",
        ".qqq........",
        ".qqq........",
        scale_m=60,  # el cierre de 40 m es de 1 px: no junta los trozos
    )
    # El suelo tiene mucho menos carbón que el trozo con fuego activo encima y se quita; el posible, aunque
    # no toque el fuego, tiene carbón como ese trozo y se queda.
    assert read(detect(scene, fire)) == [
        "............",
        ".PPP........",
        ".PPP........",
        "............",
        "............",
        "............",
        ".ppp........",
        ".ppp........",
    ]


def test_con_el_fuego_activo_fuera_de_lo_quemado_no_se_quita_nada_por_falta_de_carbon():
    # Tampoco se compara con el trozo mayor (la variante `sin_carbon_o_mayor` de R05, que no se eligió). El de
    # la izquierda tiene carbón en su décima parte más carbonizada (R22), pero no en la mitad de sus píxeles,
    # como pide R05: con el fuego encima de lo quemado, se quitaría.
    scene, fire = draw(
        "............",
        ".sqs....QQQ.",
        ".sqs....QQQ.",
        "........QQQf",  # el fuego toca lo quemado, pero no cae encima
        "............",
        scale_m=60,  # el cierre de 40 m es de 1 px: no junta los trozos
    )
    assert read(detect(scene, fire)) == [
        "............",
        ".ppp....PPP.",
        ".ppp....PPP.",
        "........PPP.",
        "............",
    ]
    scene, fire = draw("............", ".sqs....QQQ.", ".sqs....QQQ.", "........QQF.", "............")
    assert read(detect(scene, fire))[1:3] == ["........PPP."] * 2


def test_con_la_imagen_situada_el_agua_permanente_no_es_quemado_ni_la_rellena_el_cierre():
    # El brazo de San Juan junto a Costa de Madrid: con el humo del frente encima, el
    # agua ya no baja de B8A + B12 < 0,1 y tiene el NBR negativo, así que salía quemada. Aquí, las columnas 4
    # y 5 son agua permanente de GSW con firma de quemado: no se marcan, y sin escala el cierre de 2 px no las
    # rellena.
    rows = (
        "..........",
        ".FQQQQQQQ.",
        ".QQQQQQQQ.",
        ".QQQQQQQQ.",
        "..........",
    )
    scene, fire = draw(*rows)
    assert read(detect(scene, fire))[1] == ".PPPPPPPP."
    permanent = np.zeros(scene.valid.shape, bool)
    permanent[:, 4:6] = True
    assert read(detect(replace(scene, permanent_water=permanent), fire)) == [
        "..........",
        ".PPP..PPP.",
        ".PPP..PPP.",
        ".PPP..PPP.",
        "..........",
    ]


def test_el_agua_no_es_quemado_ni_ancla_el_incendio_principal_aunque_su_nbr_y_su_bai_lo_parezcan():
    # A 500 m/px, 5 km son 10 px. El embalse (100 ha, con BAI de carbón) va fuera antes de la cercanía, así
    # que no ancla su orilla: el píxel quemado a 3,6 px del agua y a 12,2 del trozo con el fuego queda fuera
    # (R05, Valmayor el 26 jul).
    scene, fire = draw(
        "FQ..............ww",
        "QQ..............ww",
        "..................",
        ".............Q....",
        scale_m=500,
    )
    detection = detect(scene, fire)
    assert read(detection) == [
        "PP................",
        "PP................",
        "..................",
        "..................",
    ]
    assert detection.warnings == ("1 trozo lejano (1 px) fuera del incendio principal",)


# A 500 m/px, 5 km son 10 px, 30 ha son 1,2 px y el cierre de 40 m no llega a 1 px.
AROUND_THE_MAIN_FIRE = (
    "..........................",
    ".FQQ......................",
    ".QQQ......Q...............",  # cerca: a 7 px del trozo con el fuego
    ".QQQ......................",
    "..........................",
    "..........................",
    "..........................",
    "........................Q.",  # lejos: a 21 px del fuego y a 23 del otro ancla
    "..........................",
    "..........................",
    "..........................",
    "..........................",
    "..........................",
    "..........................",
    "..........................",
    # A la izquierda, a 12 px del trozo mayor: 2 px (50 ha) con carbón, pero sin encadenar no ancla. A la
    # derecha, a 19 px de él.
    ".QQ..................Q....",
)


def test_lo_quemado_lejos_del_incendio_principal_queda_fuera_y_se_cuenta_en_un_aviso():
    scene, fire = draw(*AROUND_THE_MAIN_FIRE, scale_m=500)
    detection = detect(scene, fire)
    assert read(detection) == [
        "..........................",
        ".PPP......................",
        ".PPP......P...............",
        ".PPP......................",
        "..........................",
        "..........................",
        "..........................",
        "..........................",
        "..........................",
        "..........................",
        "..........................",
        "..........................",
        "..........................",
        "..........................",
        "..........................",
        "..........................",
    ]
    assert detection.warnings == ("3 trozos lejanos (4 px) fuera del incendio principal",)


def test_a_5_km_justos_un_trozo_aun_es_del_incendio_principal():
    # A 500 m/px, 5 km son 10 px: arriba, a 10 px justos del fuego; abajo, a 10,4 px.
    scene, fire = draw(
        "F.........Q.",
        "............",
        "............",
        "..........Q.",
        scale_m=500,
    )
    detection = detect(scene, fire)
    assert read(detection) == [
        "P.........P.",
        "............",
        "............",
        "............",
    ]
    assert detection.warnings == ("1 trozo lejano (1 px) fuera del incendio principal",)


def test_el_fuego_activo_ancla_lo_que_tiene_a_5_km_aunque_este_lejos_del_trozo_mayor():
    # A 500 m/px, 5 km son 10 px. El fuego cae en un píxel quemado (25 ha: no ancla por tamaño) a 15 px del
    # trozo mayor. El píxel de abajo está a 2 px del fuego y a 15,1 del mayor.
    scene, fire = draw(
        ".QQ.................",
        ".QQ..............F..",
        "....................",
        ".................Q..",
        scale_m=500,
    )
    detection = detect(scene, fire)
    assert read(detection) == [
        ".PP.................",
        ".PP..............P..",
        "....................",
        ".................P..",
    ]
    assert detection.warnings == ()


def test_un_trozo_con_solo_fuego_de_nivel_bajo_lejos_del_ancla_sale_con_su_fuego_y_los_dos_avisos():
    # A 300 m/px, 5 km son 16,7 px. El tejado, 2 px quemados (18 ha) con fuego de nivel bajo encima, está a
    # 18 px del trozo mayor y a 20,1 del fuego de nivel alto: el nivel bajo no ancla, así que sale él y sale
    # su fuego.
    scene, fire = draw(
        ".FQQ......................",
        ".QQQ......................",
        ".QQQ.................LL...",
        scale_m=300,
    )
    detection = detect(scene, fire)
    assert read(detection) == [
        ".PPP......................",
        ".PPP......................",
        ".PPP......................",
    ]
    assert detection.warnings == ("1 trozo lejano (2 px) fuera del incendio principal",)
    assert detection.far_fire is not None
    assert detection.far_fire.pixels.tolist() == np.flatnonzero(fire == LOW).tolist()
    assert detection.far_fire.warning == (
        "1 trozo de fuego activo sin nivel alto (2 px) fuera del incendio principal"
    )


def test_el_fuego_de_nivel_bajo_junto_al_trozo_mayor_se_queda():
    # A 300 m/px, 5 km son 16,7 px: el fuego de nivel bajo sobre el trozo mayor y el de al lado, a 8 px.
    scene, fire = draw(
        ".FQQ............",
        ".QLQ............",
        ".QQQ.......l....",
        scale_m=300,
    )
    detection = detect(scene, fire)
    assert read(detection) == [".PPP............"] * 3
    assert detection.warnings == ()
    assert detection.far_fire is None


def test_el_fuego_a_5_km_o_menos_de_lo_quemado_que_se_queda_es_del_incendio_principal_y_lo_que_tiene_debajo():
    # A 300 m/px, 5 km son 16,7 px. El píxel quemado está a 13 px del trozo mayor: se queda. El primer fuego
    # de nivel bajo está a 21 px del mayor, pero a 8 de ese píxel: se queda, y con él lo quemado de debajo,
    # aunque esté a más de 5 km del ancla. El segundo, a 18 px de él: salen el fuego y lo quemado.
    scene, fire = draw(
        ".FQQ...............................",
        ".QQQ...............................",
        ".QQQ............Q.......L.........L",
        scale_m=300,
    )
    detection = detect(scene, fire)
    assert read(detection)[2] == ".PPP............P.......P.........."
    assert detection.warnings == ("1 trozo lejano (1 px) fuera del incendio principal",)
    assert detection.far_fire is not None
    assert detection.far_fire.pixels.tolist() == [3 * 35 - 1]
    assert detection.far_fire.warning == (
        "1 trozo de fuego activo sin nivel alto (1 px) fuera del incendio principal"
    )


def test_sin_nada_quemado_ancla_el_fuego_de_nivel_alto_y_sin_el_no_hay_incendio_principal():
    # A 300 m/px, 5 km son 16,7 px: el fuego de nivel bajo está a 20 px del de nivel alto, y sale.
    scene, fire = draw("f...................l", scale_m=300)
    detection = detect(scene, fire)
    assert not detection.mask.any()
    assert detection.far_fire is not None
    assert detection.far_fire.pixels.tolist() == [20]
    # Sin fuego de nivel alto ni nada quemado no hay ancla: nada está lejos.
    scene, fire = draw("l...................l", scale_m=300)
    assert detect(scene, fire).far_fire is None


def test_sin_escala_un_trozo_de_30_ha_ancla_aunque_no_quede_encadenado():
    # A 20 m/px, 5 km son 250 px y 30 ha, 750 px. El trozo de 780 px (31 ha) está a 261 px del mayor, y el
    # píxel suelto, a 101 px de él. Con la escala declarada no quedan encadenados y salen; sin escala, a los
    # mismos 20 m/px supuestos, los 5 km pueden ser menos en el terreno y partir una cicatriz, así que el
    # trozo ancla solo, como antes.
    rows = ["F" + "Q" * 29 + "." * 260 + "Q" * 26 + "." * 100 + "Q" + "." * 3]
    rows += ["Q" * 30 + "." * 260 + "Q" * 26 + "." * 104] * 29
    scene, fire = draw(*rows, scale_m=20)
    detection = detect(scene, fire)
    assert detection.warnings == ("2 trozos lejanos (781 px) fuera del incendio principal",)
    assert int(detection.mask.sum()) == 900
    scene, fire = draw(*rows)
    detection = detect(scene, fire)
    assert detection.warnings == ()
    assert int(detection.mask.sum()) == 1681


def test_sin_escala_el_ancla_es_la_de_antes_y_el_fuego_de_nivel_bajo_tambien_ancla():
    # A los 20 m/px supuestos, 5 km son 250 px: el tejado está a 261 px del trozo mayor. Sin escala ancla todo
    # el fuego, como antes: el tejado se queda, con su fuego. Con la escala declarada, salen los
    # dos.
    scene, fire = draw("FQQ" + "." * 260 + "L")
    detection = detect(scene, fire)
    assert read(detection) == ["PPP" + "." * 260 + "P"]
    assert (detection.warnings, detection.far_fire) == ((), None)
    scene, fire = draw("FQQ" + "." * 260 + "L", scale_m=20)
    detection = detect(scene, fire)
    assert read(detection) == ["PPP" + "." * 261]
    assert detection.far_fire is not None
    assert (detection.warnings, detection.far_fire.pixels.tolist()) == (
        ("1 trozo lejano (1 px) fuera del incendio principal",),
        [263],
    )


def test_un_trozo_de_30_ha_lejos_de_todo_ya_no_ancla_y_encadenado_si():
    # A 500 m/px, 5 km son 10 px y 30 ha son 1,2 px: cada "QQ" mide 50 ha y tiene carbón como el mayor. A
    # la izquierda van encadenados, cada uno a 9 px del anterior, y el último ancla el píxel de abajo, a 27 px
    # del mayor. A la derecha, el de 50 ha está a 18 px de todo: no ancla, y salen él y el píxel a 4 px.
    rows = [".FQQ.......................", ".QQQ.......................", ".QQQ......................."]
    rows += ["." * 27] * 8 + [".QQ........................"] + ["." * 27] * 8
    rows += [".QQ.................QQ...Q."] + ["." * 27] * 8 + ["..Q........................"]
    scene, fire = draw(*rows, scale_m=500)
    detection = detect(scene, fire)
    kept = [row.replace("QQ...Q", "......") for row in rows]
    assert read(detection) == [row.replace("F", "P").replace("Q", "P") for row in kept]
    assert detection.warnings == ("2 trozos lejanos (3 px) fuera del incendio principal",)
    assert detection.far_fire is None


def test_con_la_cercania_desactivada_no_se_excluye_nada():
    scene, fire = draw(*AROUND_THE_MAIN_FIRE, scale_m=500)
    detection = detect(scene, fire, main_fire_only=False)
    assert read(detection) == [row.replace("F", "P").replace("Q", "P") for row in AROUND_THE_MAIN_FIRE]
    assert detection.warnings == ()
    # Tampoco el fuego de nivel bajo lejos del ancla, ni el trozo quemado que tiene debajo.
    scene, fire = draw(".FQQ......................", ".QQQ.................LL...", scale_m=300)
    detection = detect(scene, fire, main_fire_only=False)
    assert read(detection) == [".PPP......................", ".PPP.................PP..."]
    assert (detection.warnings, detection.far_fire) == ((), None)


def test_por_el_registro_el_fuego_detectado_ancla_el_incendio_principal_y_el_aviso_llega_a_la_capa():
    # A 300 m/px, 5 km son 16,7 px y 30 ha son 3,3 px. El fuego cae en un trozo de 2 px (18 ha) a 25 px del
    # trozo mayor: sin ese fuego, el trozo quedaría fuera, como el píxel suelto de la esquina.
    scene, _ = draw(
        ".............................Q",
        ".QQQQ.........................",
        ".QQQQ.........................",
        ".QQQQ.........................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "........................SS....",
        "..............................",
        scale_m=300,
    )
    images = Images(
        true_color=ImageRef(path="true_color.png", width=scene.width, height=scene.height),
        swir=ImageRef(path="swir.png", width=scene.width, height=scene.height),
    )
    analysis = analyze(scene, analysis_id="0" * 16, images=images, stopwatch=Stopwatch(), detectors=REGISTRY)
    (layer,) = [x for x in analysis.layers if x.kind == "burned_area"]
    assert layer.measures is not None
    assert layer.measures.area.value == pytest.approx((12 + 2) * 9)  # 9 ha por píxel
    assert "1 trozo lejano (1 px) fuera del incendio principal" in layer.warnings


def test_con_el_render_del_swir_supuesto_la_capa_lleva_el_aviso_del_fuego_activo():
    rows = (".FQ.", ".QQ.")
    scene, fire = draw(*rows, swir_render=Render("hcv", "assumed"))
    assert detect(scene, fire).warnings == (SWIR_RENDER_ASSUMED_WARNING,)
    scene, fire = draw(*rows)  # detectado
    assert detect(scene, fire).warnings == ()


def test_un_trozo_grande_sin_carbon_no_ancla_el_incendio_principal():
    # A 500 m/px, el suelo mide 3 px (75 ha), pero no tiene carbón: no ancla. El píxel con carbón, a 2 px del
    # suelo y a 11,4 del trozo con el fuego, queda fuera. Al suelo lo quita la falta de carbón: no se cuenta.
    scene, fire = draw(
        ".FQQ..........",
        ".QQQ..........",
        ".QQQ..........",
        "..............",
        "..............",
        "..............",
        "..............",
        "..............",
        "..............",
        "..............",
        "..............",
        "..........Q...",
        "..............",
        "..........sss.",
        scale_m=500,
    )
    assert detect(scene, fire).warnings == ("1 trozo lejano (1 px) fuera del incendio principal",)


def test_el_aviso_de_la_cercania_no_cuenta_los_trozos_que_ya_quita_la_falta_de_carbon():
    # A 500 m/px, 5 km son 10 px: los dos trozos de abajo están lejos del incendio principal. El suelo, sin
    # carbón, se quita también sin la cercanía. El aviso solo cuenta lo que vuelve al desactivarla.
    rows = (
        ".FQQ..............",
        ".QQQ..............",
        ".QQQ..............",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..................",
        "..........sss.....",
        "..................",
        "...............Q..",
    )
    scene, fire = draw(*rows, scale_m=500)
    detection = detect(scene, fire)
    assert detection.warnings == ("1 trozo lejano (1 px) fuera del incendio principal",)
    assert read(detection)[13:] == ["." * 18] * 3
    assert read(detect(scene, fire, main_fire_only=False))[13:] == [
        "..................",
        "..................",
        "...............P..",
    ]


def test_el_aviso_de_la_cercania_no_cuenta_los_trozos_lejanos_sin_carbon_en_absoluto():
    # Sin fuego activo, el carbón de R05 no quita nada; el de R22, sí. A 500 m/px, el suelo y el píxel de
    # abajo están lejos del trozo mayor, pero al desactivar la cercanía el suelo no vuelve: no tiene carbón.
    rows = (".QQQ..............", ".QQQ..............", ".QQQ..............", *["." * 18] * 10)
    rows += ("..........sss.....", "..................", "...............Q..")
    scene, fire = draw(*rows, scale_m=500)
    assert detect(scene, fire).warnings == ("1 trozo lejano (1 px) fuera del incendio principal",)
    assert read(detect(scene, fire, main_fire_only=False))[13:] == [
        "..................",
        "..................",
        "...............P..",
    ]
    # Con el render de la SWIR supuesto, el carbón de R22 no actúa: el suelo también volvería, y se cuenta.
    scene, fire = draw(*rows, scale_m=500, swir_render=Render("hcv", "assumed"))
    assert detect(scene, fire).warnings == (
        SWIR_RENDER_ASSUMED_WARNING,
        "2 trozos lejanos (4 px) fuera del incendio principal",
    )


def test_un_trozo_suelto_pasa_a_nivel_bajo_y_sigue_en_el_area_quemada():
    # A 60 m/px, 1 ha son 2,8 px. El píxel posible, a 5 px del trozo con el fuego, mide 0,36 ha, es todo
    # posible y no tiene fuego a 1 px: es suelto. No se borra: pasa a bajo.
    scene, fire = draw(
        "..........",
        ".FQQ......",
        ".QQQ......",
        ".QQQ....q.",
        "..........",
        scale_m=60,
    )
    assert read(detect(scene, fire)) == [
        "..........",
        ".PPP......",
        ".PPP......",
        ".PPP....b.",
        "..........",
    ]


def test_un_trozo_pequeno_con_algun_probable_o_con_fuego_a_1_px_no_es_suelto():
    # A 60 m/px, los dos miden menos de 1 ha. El de arriba tiene fuego activo (de nivel bajo, sobre la
    # vegetación) en la diagonal; el de abajo, un píxel probable.
    scene, fire = draw(
        "..............",
        ".FQQ..........",
        ".QQQ......l...",
        ".QQQ.....q....",
        "..............",
        "......qQ......",
        "..............",
        scale_m=60,
    )
    assert read(detect(scene, fire)) == [
        "..............",
        ".PPP..........",
        ".PPP..........",
        ".PPP.....p....",
        "..............",
        "......pP......",
        "..............",
    ]


def test_el_fuego_a_2_px_ya_no_protege_un_trozo_pequeno():
    # A 60 m/px, el píxel posible (0,36 ha) tiene fuego activo a 2 px: no lo toca, así que es suelto.
    scene, fire = draw(
        "FQQ.........",
        "QQQ.........",
        "............",
        "......q.l...",
        scale_m=60,
    )
    assert read(detect(scene, fire))[3] == "......b....."


def test_el_fuego_en_un_borde_de_la_imagen_no_toca_el_borde_de_enfrente():
    # El fuego de la columna 0 no tiene vecinos en la última: el píxel posible de allí es suelto.
    scene, fire = draw(
        "FQQ.......",
        "QQQ.......",
        "..........",
        "l........q",
    )
    assert read(detect(scene, fire))[3] == ".........b"


def test_un_trozo_que_el_cierre_une_a_otro_con_probable_no_es_suelto():
    # A 60 m/px, el cierre de 40 m es de 1 px: une el píxel posible al trozo con el fuego, y la regla mira
    # los trozos ya con el cierre.
    scene, fire = draw("........", ".FQQ.q..", "........", scale_m=60)
    detection = detect(scene, fire)
    assert read(detection)[1] == ".PPPpp.."
    assert gap_filled(detection)[1] == "....x..."


def test_un_trozo_de_1_ha_o_mas_a_mas_de_1_km_de_todo_probable_es_suelto_y_a_1_km_justos_no():
    # A 100 m/px, 1 ha es 1 px: ninguno es pequeño. El de arriba está a 10 px justos (1 km) del trozo con el
    # fuego; el de abajo, a 10,4 px.
    scene, fire = draw(
        "FQ.........q.....",
        "QQ...............",
        ".................",
        ".................",
        "...........q.....",
        scale_m=100,
    )
    assert read(detect(scene, fire)) == [
        "PP.........p.....",
        "PP...............",
        ".................",
        ".................",
        "...........b.....",
    ]


def test_sin_ningun_trozo_con_probable_solo_es_suelto_el_pequeno():
    # A 60 m/px, 1 ha son 2,8 px y 1 km, 16,7 px. Nada es probable: sin ancla, el trozo de 3 px (1,08 ha) a
    # 20 px del que toca el fuego no está lejos de nada. El píxel suelto (0,36 ha) es pequeño.
    scene, fire = draw(
        "fqqq......................",
        ".qqq......................",
        "..........................",
        ".......................qqq",
        "..........................",
        "............q.............",
        scale_m=60,
    )
    assert read(detect(scene, fire)) == [
        ".ppp......................",
        ".ppp......................",
        "..........................",
        ".......................ppp",
        "..........................",
        "............b.............",
    ]


def test_el_area_quemada_sigue_contando_los_trozos_sueltos_y_cada_nivel_acumula_los_mas_seguros():
    # A 100 m/px, cada píxel es 1 ha. El trozo con el fuego tiene 6 ha probables y 1 posible; el píxel de
    # abajo, a 11,7 px (1,17 km) de él, es suelto. El área de la capa los cuenta todos: no pierde nada.
    scene, _ = draw(
        "SSQq.............",
        "QQQ..............",
        ".................",
        ".................",
        "..............q..",
        scale_m=100,
    )
    images = Images(
        true_color=ImageRef(path="true_color.png", width=scene.width, height=scene.height),
        swir=ImageRef(path="swir.png", width=scene.width, height=scene.height),
    )
    analysis = analyze(scene, analysis_id="0" * 16, images=images, stopwatch=Stopwatch(), detectors=REGISTRY)
    (layer,) = [x for x in analysis.layers if x.kind == "burned_area"]
    assert layer.measures is not None
    assert layer.measures.area.value == pytest.approx(8)
    by_level = layer.measures.by_level
    assert [x.level for x in by_level] == ["high", "nominal", "low"]
    assert [x.area.value for x in by_level] == pytest.approx([6, 7, 8])


def test_sin_incendio_no_hay_perimetro_del_incendio():
    # A 100 m/px, dos trozos de 28 ha con carbón a 2 px: ninguno ancla, así que no hay incendio y todo es
    # bajo. El cierre de 150 m del perímetro los juntaría en una parte de más de 50 ha, pero sin incendio no
    # hay línea que lo rodee.
    scene, _ = draw("." * 18, *[".QQQQQQQ..QQQQQQQ."] * 4, "." * 18, scale_m=100)
    images = Images(
        true_color=ImageRef(path="true_color.png", width=scene.width, height=scene.height),
        swir=ImageRef(path="swir.png", width=scene.width, height=scene.height),
    )
    analysis = analyze(scene, analysis_id="0" * 16, images=images, stopwatch=Stopwatch(), detectors=REGISTRY)
    (layer,) = [x for x in analysis.layers if x.kind == "burned_area"]
    assert layer.measures is not None
    assert [x.level for x in layer.measures.by_level] == ["low"]
    assert layer.measures.area.value == pytest.approx(56)
    assert layer.fire_perimeter is None


def test_sin_fuego_activo_un_trozo_sin_carbon_se_quita_y_uno_con_carbon_se_queda():
    # Sin fuego activo, el carbón de R05 no tiene con qué comparar. El de R22 es absoluto: el suelo (BAI 13)
    # no llega a 100 en su décima parte más carbonizada y se quita; el quemado con carbón (BAI 244), no. Sin
    # fuego de nivel alto ni 30 ha con carbón, lo que se queda es bajo.
    scene, fire = draw(
        "............",
        ".QQQ....sss.",
        ".QQQ....sss.",
        "............",
    )
    assert read(detect(scene, fire)) == [
        "............",
        ".bbb........",
        ".bbb........",
        "............",
    ]


def test_basta_algo_mas_de_la_decima_parte_del_trozo_con_carbon_11_pixeles_de_100_lo_salvan_y_10_no():
    # El cuantil 0,9 de 100 píxeles es el 90.º menor (posición 89): con 11 de carbón cae en uno de ellos, y
    # con 10, en el suelo. Cada trozo se mide solo: a 60 m/px, el cierre de 1 px no los une. El que se queda
    # mide 36 ha con carbón: ancla, y hay incendio aunque no haya fuego.
    rows = ["." * 25, ".QQQQQQQQQQ...QQQQQQQQQQ.", ".Qsssssssss...ssssssssss."]
    rows += [".ssssssssss...ssssssssss."] * 8 + ["." * 25]
    scene, fire = draw(*rows, scale_m=60)
    assert read(detect(scene, fire)) == [
        row[:12].replace("Q", "P").replace("s", "p") + "." * 13 for row in rows
    ]
    # Con 6 píxeles, la posición es round(4,5) = 4, redondeada al par como en R22: hacen falta 2 de carbón.
    # A 100 m/px no hay cierre que una los dos trozos. Sin incendio (6 ha con carbón), todo es bajo.
    detection = detect(*draw("QQssss.......", ".............", "Qsssss.......", scale_m=100))
    assert read(detection) == ["bbbbbb.......", ".............", "............."]


def test_un_trozo_sin_carbon_con_una_semilla_fisica_de_fuego_se_queda_y_con_solo_crecimiento_no():
    # A los 20 m/px supuestos, 500 m son 25 px: el trozo de la semilla cabe entero. El crecimiento (y el 255
    # sin firma, que fabrica el JPEG) no prueba que el trozo haya ardido.
    scene, fire = draw(
        "...........",
        ".sXs...sgs.",
        ".sss...sss.",
        "...........",
    )
    assert read(detect(scene, fire)) == [
        "...........",
        ".pPp.......",
        ".ppp.......",
        "...........",
    ]


def test_de_un_trozo_sin_carbon_la_semilla_solo_salva_lo_que_esta_a_500_m_o_menos_de_ella():
    # A 100 m/px, 500 m son 5 px: en la fila de la semilla llega a la columna 5; en la de abajo, a la 4
    # (√26 = 5,1 px). Un punto caliente en una ciudad no salva el barrio entero (R22, Madrid el 29 jul).
    scene, fire = draw("Xsssssssss", "ssssssssss", scale_m=100)
    assert read(detect(scene, fire)) == ["Pppppp....", "ppppp....."]


def test_un_trozo_sin_carbon_que_el_cierre_une_a_uno_con_carbon_se_queda_con_el():
    # El paso va después del cierre: a 60 m/px, el cierre de 1 px une el suelo al quemado con carbón, y la
    # décima parte más carbonizada del trozo que forman tiene carbón (R22: antes del cierre perdía hasta un
    # 3,24 % del incendio). A 100 m/px no hay cierre y el suelo se quita. Sin incendio, todo es bajo.
    rows = ("..........", ".QQQ.sss..", ".QQQ.sss..", ".QQQ.sss..", "..........")
    assert read(detect(*draw(*rows, scale_m=60))) == ["..........", *[".bbbbbbb.."] * 3, ".........."]
    assert read(detect(*draw(*rows, scale_m=100))) == ["..........", *[".bbb......"] * 3, ".........."]


def test_sin_nada_quemado_ni_fuego_no_sale_nada():
    detection = detect(*draw("......", "......"))
    assert not detection.mask.any()
    assert (detection.warnings, detection.far_fire) == ((), None)


# Una imagen sin incendio: a 100 m/px, 1 px es 1 ha, 30 ha son 30 px y 5 km, 50 px. El
# trozo de la izquierda (6 ha) tiene carbón; el píxel de la derecha está a 54 px de él, y el tejado, a 18.
WITHOUT_FIRE = ("QQQ" + "." * 17 + "l" + "." * 35 + "Q.", "QQQ" + "." * 55)


def test_sin_fuego_de_nivel_alto_ni_un_trozo_con_carbon_de_30_ha_todo_sale_en_nivel_bajo_y_no_hay_incendio():
    # Lo marcado no ancla un incendio principal: nada está lejos, todo se queda y todo es bajo. El fuego de
    # nivel bajo (un tejado) no cuenta como fuego.
    detection = detect(*draw(*WITHOUT_FIRE, scale_m=100))
    assert read(detection) == ["bbb" + "." * 53 + "b.", "bbb" + "." * 55]
    assert detection.warnings == (
        "Sin incendio: ni fuego activo de nivel alto ni un trozo con carbón de 30 ha o más. Lo marcado queda "
        "en nivel bajo.",
    )
    assert detection.far_fire is None
    rule = "Sin fuego activo de nivel alto, ancla el trozo mayor con carbón, y solo si mide 30 ha o más"
    assert f"{rule} (750 px sin escala)" in detection.method
    # Con la cercanía desactivada, lo mismo: el nivel no depende de ella.
    assert read(detect(*draw(*WITHOUT_FIRE, scale_m=100), main_fire_only=False)) == read(detection)


def test_con_fuego_de_nivel_alto_lo_quemado_con_carbon_junto_a_el_no_baja():
    # El mismo trozo de 6 ha, ahora con fuego de nivel alto encima: hay incendio, y lo lejano sale.
    detection = detect(*draw("F" + WITHOUT_FIRE[0][1:], WITHOUT_FIRE[1], scale_m=100))
    assert read(detection) == ["PPP" + "." * 55] * 2
    assert detection.warnings == ("1 trozo lejano (1 px) fuera del incendio principal",)


def test_sin_fuego_de_nivel_alto_basta_un_trozo_con_carbon_de_30_ha_y_con_29_no_hay_incendio():
    # A 100 m/px, el trozo de 3 × 10 px mide 30 ha: hay incendio, ancla, y el píxel a 52 px sale por lejano.
    rows = ["Q" * 10 + "." * 51 + "Q", "Q" * 10 + "." * 52, "Q" * 10 + "." * 52]
    detection = detect(*draw(*rows, scale_m=100))
    assert read(detection) == ["P" * 10 + "." * 52] * 3
    assert detection.warnings == ("1 trozo lejano (1 px) fuera del incendio principal",)
    rows[2] = "Q" * 9 + "." * 53  # 29 ha
    assert read(detect(*draw(*rows, scale_m=100))) == [row.replace("Q", "b") for row in rows]


def test_el_trozo_mayor_con_carbon_ancla_aunque_haya_uno_mayor_sin_carbon_lejos():
    # Sin fuego de nivel alto, a 100 m/px: el suelo (60 ha, sin carbón) es el trozo mayor, y la cicatriz
    # (30 ha con carbón) está a 52 px (5,2 km). Ancla la cicatriz: antes anclaba el suelo, la cicatriz salía
    # por lejana y el paso de R22 quitaba después el suelo, así que no quedaba nada.
    rows = ["s" * 10 + "." * 52 + "Q" * 10] * 3 + ["s" * 10 + "." * 62] * 3
    detection = detect(*draw(*rows, scale_m=100))
    assert read(detection) == ["." * 62 + "P" * 10] * 3 + ["." * 72] * 3
    assert detection.warnings == ()


def test_con_el_render_supuesto_no_se_mira_el_carbon_de_r22_para_anclar():
    # Con la True Color supuesta, el umbral del carbón no vale: el suelo (30 ha a 100 m/px) ancla, hay
    # incendio y sale como posible. Con los dos renders detectados, el paso de R22 lo quita y no queda nada.
    rows = ["s" * 10] * 3
    assumed = Render("cb_optimized", "assumed")
    assert read(detect(*draw(*rows, scale_m=100, true_color_render=assumed))) == ["p" * 10] * 3
    detection = detect(*draw(*rows, scale_m=100))
    assert (read(detection), detection.warnings) == (["." * 10] * 3, ())


def test_un_trozo_que_quita_el_carbon_de_r05_no_ancla():
    # A 100 m/px, el tejado quemado (fuego de nivel bajo sobre carbón) da la referencia de R05. El trozo de
    # 40 ha tiene 8 píxeles con carbón: le bastan para el de R22 (más de la décima parte), pero no para el de
    # R05 (la mitad), que lo quita. No ancla: no hay incendio, y el tejado queda en nivel bajo.
    rows = ["L" + "." * 12, "." * 13, "..QQQQQQQQ...", *["..ssssssss..."] * 4]
    detection = detect(*draw(*rows, scale_m=100))
    assert read(detection) == ["b" + "." * 12, *["." * 13] * 6]


def test_un_trozo_sin_carbon_no_hace_un_incendio_aunque_sea_el_mayor():
    # A 100 m/px, el suelo (40 ha) es el trozo mayor, sin carbón: el paso de R22 lo quita. Antes anclaba el
    # incendio principal y dejaba fuera el trozo con carbón (2 ha, a 52 px), y el aviso hablaba de un incendio
    # que no salía (las zonas sin incendio de R35).
    rows = ("s" * 10 + "." * 51 + "QQ", *["s" * 10 + "." * 53] * 3)
    detection = detect(*draw(*rows, scale_m=100))
    assert read(detection) == ["." * 61 + "bb", *["." * 63] * 3]
    assert detection.warnings == (
        "Sin incendio: ni fuego activo de nivel alto ni un trozo con carbón de 30 ha o más. Lo marcado queda "
        "en nivel bajo.",
    )


@pytest.mark.parametrize("scale_m", [None, 20])
def test_quitar_los_trozos_sin_carbon_no_anade_nada(scale_m: float | None):
    # Escenas al azar, como en R22: con los dos renders detectados sale lo mismo que con la True Color
    # supuesta, cuando el paso no actúa, menos algunos trozos o partes de ellos.
    assumed = Render("cb_optimized", "assumed")
    removed = 0
    for seed in range(5):
        rng = np.random.default_rng(seed)
        scene, _ = draw(*["." * 30] * 30, scale_m=scale_m)
        scene = replace(
            scene, bands={band: rng.uniform(0.01, 0.6, (30, 30)).astype(np.float32) for band in VEGETATION}
        )
        fire = np.where(rng.random((30, 30)) < 0.03, rng.choice([LOW, NOMINAL, HIGH], (30, 30)), 0)
        fire = fire.astype(np.uint8)
        on = detect(scene, fire)
        off = detect(replace(scene, true_color=replace(scene.true_color, render=assumed)), fire)
        assert not (on.mask & ~off.mask).any()
        removed += int((off.mask & ~on.mask).sum())
    assert removed > 0  # el paso ha actuado


def test_quitar_los_trozos_sin_carbon_no_cambia_el_fuego_lejano():
    # A 300 m/px, 5 km son 16,7 px: el tejado, sin carbón y con fuego de nivel bajo, está a 18 px del trozo
    # mayor. Su fuego sale igual con el paso (los dos renders detectados) que sin él (True Color supuesta).
    rows = (".FQQ......................", ".QQQ......................", ".QQQ.................tt...")
    on = detect(*draw(*rows, scale_m=300))
    off = detect(*draw(*rows, scale_m=300, true_color_render=Render("cb_optimized", "assumed")))
    assert on.far_fire is not None and off.far_fire is not None
    assert on.far_fire.pixels.tolist() == off.far_fire.pixels.tolist() == [2 * 26 + 21, 2 * 26 + 22]


@pytest.mark.parametrize(
    ("true_color_render", "swir_render"),
    [(Render("cb_optimized", "assumed"), None), (None, Render("hcv", "assumed"))],
)
def test_con_el_render_de_una_imagen_supuesto_no_se_quitan_los_trozos_sin_carbon_y_el_metodo_lo_dice(
    true_color_render: Render | None, swir_render: Render | None
):
    # El BAI de 100 y la semilla son de reflectancia absoluta: con otro render no valen (R26). Con el fuego
    # fuera de lo quemado, el carbón de R05 no tiene con qué comparar y nada más quita el suelo. El fuego es
    # de nivel alto, para que haya incendio.
    # A los 20 m/px supuestos, el suelo (0,24 ha) es un trozo suelto: se queda, de nivel bajo.
    rows = ("fQQQ....sss.", ".QQQ....sss.")
    detection = detect(*draw(*rows, true_color_render=true_color_render, swir_render=swir_render))
    assert read(detection) == [".PPP....bbb."] * 2
    assert "no se quitan los trozos sin carbón" in detection.method
    detection = detect(*draw(*rows))  # los dos detectados
    assert read(detection) == [".PPP........"] * 2
    assert "no se quitan los trozos sin carbón" not in detection.method


def test_con_las_matrices_en_orden_fortran_sale_lo_mismo():
    scene, fire = draw(".......", ".FQQQQ.", ".QQ.QQ.", ".QQQQQ.", ".......")
    fortran = replace(
        scene,
        bands={band: np.asfortranarray(values) for band, values in scene.bands.items()},
        valid=np.asfortranarray(scene.valid),
    )
    assert read(detect(fortran, np.asfortranarray(fire))) == [
        ".......",
        ".PPPPP.",
        ".PPpPP.",
        ".PPPPP.",
        ".......",
    ]
