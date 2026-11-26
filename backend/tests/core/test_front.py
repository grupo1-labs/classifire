"""El frente activo: el borde del fuego que da a lo que aún no ha ardido, y su longitud con horquilla."""

import math

import numpy as np
import pytest
import shapely

from wildfire.core.measures.front import FrontLines, active_front
from wildfire.core.measures.vectorize import perimeter

HALF_DIAGONAL = math.sqrt(2) / 2  # el tramo que corta la esquina de un píxel


def masks(*rows: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """El fuego, el área quemada y lo válido que dibujan las filas, un carácter por píxel: "F", fuego dentro
    de lo quemado (como sale del detector); "q", quemado sin fuego; ".", vegetación sin arder; "x", sin imagen
    válida."""
    chars = np.array([list(row) for row in rows])
    fire = chars == "F"
    return fire, fire | (chars == "q"), chars != "x"


def lines_of(*rows: str) -> list[list[tuple[float, float]]]:
    front = active_front(*masks(*rows))
    return [[(float(x), float(y)) for x, y in line] for line in front.lines]


def drawn_length(front: FrontLines) -> float:
    """Lo que miden las líneas tal como se dibujarían."""
    return sum(shapely.LineString(line).length for line in front.lines)


def marked(pixels: np.ndarray) -> list[str]:
    """Los píxeles del frente como filas: "#" los marcados."""
    return ["".join("#" if p else "." for p in row) for row in pixels]


# Un fuego de 2 × 4 px en el borde de un área quemada: detrás (a la izquierda), arriba y abajo hay quemado,
# y solo su lado derecho da a la vegetación.
FIRE_AT_THE_EDGE = (
    "qqqqqq....",
    "qqqqqq....",
    "qqqqqq....",
    "qqqqFF....",
    "qqqqFF....",
    "qqqqFF....",
    "qqqqFF....",
    "qqqqqq....",
    "qqqqqq....",
    "qqqqqq....",
)


def test_un_fuego_pegado_a_un_quemado_solo_tiene_frente_en_su_lado_libre():
    # El píxel de la columna 5 cubre x de 5 a 6: el borde derecho del fuego es la vertical x = 6, de centro a
    # centro de las filas 3 a 6 (como el contorno de la capa de fuego).
    assert lines_of(*FIRE_AT_THE_EDGE) == [[(6.0, 3.5), (6.0, 6.5)]]


def test_la_longitud_del_frente_es_la_de_su_linea_y_no_el_perimetro():
    fire, burned, valid = masks(*FIRE_AT_THE_EDGE)
    front = active_front(fire, burned, valid)
    assert front.length_px == pytest.approx(3)
    assert front.length_px == pytest.approx(drawn_length(front))
    assert perimeter(fire) > 2 * front.length_px


def test_los_pixeles_del_frente_son_los_de_fuego_que_pisa_su_linea():
    front = active_front(*masks(*FIRE_AT_THE_EDGE))
    assert marked(front.pixels)[2:8] == [
        "..........",
        ".....#....",
        ".....#....",
        ".....#....",
        ".....#....",
        "..........",
    ]
    assert not front.pixels[:2].any() and not front.pixels[8:].any()


def test_la_horquilla_mueve_1_px_el_borde_de_lo_quemado():
    # Hacia fuera, lo quemado de las filas 2 y 7 tapa las esquinas del lado libre y solo queda el tramo del
    # medio; hacia dentro, esas dos esquinas quedan libres y el frente las rodea.
    front = active_front(*masks(*FIRE_AT_THE_EDGE))
    assert front.range_px == pytest.approx((1, 3 + math.sqrt(2)))


def test_lo_quemado_no_encoge_contra_lo_que_no_tiene_imagen():
    # Como la horquilla del área: el borde de lo quemado solo se mueve hacia lo que se ve sin quemar.
    rows = (
        "qqqqqq",
        "qFFFFq",
        "qqqqqq",
        "xxxxxx",
    )
    front = active_front(*masks(*rows))
    assert (front.length_px, front.range_px) == (0, (0, 0))


def test_un_fuego_rodeado_de_vegetacion_es_todo_frente():
    rows = (
        "......",
        "..FF..",
        "..FF..",
        "......",
    )
    fire, burned, valid = masks(*rows)
    front = active_front(fire, burned, valid)
    (line,) = front.lines
    assert tuple(line[0]) == tuple(line[-1])  # una línea cerrada
    assert front.length_px == pytest.approx(perimeter(fire))
    assert front.length_px == pytest.approx(drawn_length(front))


def test_en_una_celda_con_el_fuego_en_diagonal_cada_tramo_mira_su_esquina():
    # El fuego une en diagonal las filas 1 y 2. En la celda que comparten, un tramo corta la esquina quemada
    # (la "q") y otro la libre: solo el primero deja de ser frente, con los dos que rodean la "q", y la línea
    # sigue entera.
    rows = (
        "........",
        "..Fq....",
        "...F....",
        "........",
    )
    fire, burned, valid = masks(*rows)
    front = active_front(fire, burned, valid)
    assert len(front.lines) == 1
    assert front.length_px == pytest.approx(perimeter(fire) - 3 * HALF_DIAGONAL)
    assert front.length_px == pytest.approx(drawn_length(front))


def test_un_fuego_metido_en_lo_quemado_no_tiene_frente():
    rows = (
        "qqqqqq",
        "qqFFqq",
        "qqFFqq",
        "qqqqqq",
    )
    front = active_front(*masks(*rows))
    assert not front.lines
    assert front.length_px == 0
    assert not front.pixels.any()


def test_el_borde_de_la_imagen_y_lo_que_no_es_valido_no_son_frente():
    # El fuego da arriba al borde de la imagen y a la derecha a un relleno sin dato: no se sabe si avanza.
    rows = (
        "qqFFxx",
        "qqFFxx",
        "qqqqqq",
    )
    front = active_front(*masks(*rows))
    assert not front.lines
    assert front.range_px == (0, 0)


def test_sin_fuego_no_hay_frente():
    front = active_front(*masks("qq..", "qq.."))
    assert (len(front.lines), front.length_px, front.range_px) == (0, 0, (0, 0))
    assert front.pixels.shape == (2, 4) and not front.pixels.any()


def test_un_tramo_seguido_del_frente_es_una_sola_linea_aunque_el_contorno_empiece_en_medio():
    # Una franja de fuego con quemado detrás, que solo le toca el centro del lado de abajo: el frente va de un
    # lado a otro del quemado por arriba y por los dos extremos, de una vez.
    rows = (
        "..........",
        ".FFFFFFFF.",
        "...qqqq...",
        "qqqqqqqqqq",
    )
    front = active_front(*masks(*rows))
    (line,) = front.lines
    assert line[0][1] > 1.5 and line[-1][1] > 1.5  # empieza y acaba en el lado de abajo, junto a lo quemado
    assert min(y for _, y in line) == pytest.approx(1)
