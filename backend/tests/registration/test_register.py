"""Seam del registro (escena y biblioteca → georreferencia), con escenas sintéticas.

Las pruebas de R07 portadas al seam: convenciones de medio píxel, afinado, rechazo de espejos y giros
grandes, y elección del CRS; y el orden, la imagen que se registra y los tamaños distintos.

Llamar a `register` es caro, así que en la suite rápida se quedan cuatro representativas (situar,
rechazar, pasar de la SWIR a la True Color y elegir el CRS de una exportación en 4326) y la regla del
norte arriba, que no lo llama. El resto va a `slow` (`make check-full`).
"""

import dataclasses

import numpy as np
import pytest

from tests.registration.synthetic import (
    UTM,
    error_m,
    export,
    reference,
    rgb,
    similarity,
    texture,
    truth,
    warp,
)
from wildfire.registration import PreparedImage, Registration, Rejection, prepare_reference, register
from wildfire.registration.method import plausible

# Como una exportación de Copernicus Browser: tres veces más gruesa que la referencia y girada 1°
A = similarity(3.0, 1.0, 120.3, 90.7)
W, H = 400, 280


@pytest.fixture(scope="module")
def sierra():
    return reference("Sierra sintética", texture())


@pytest.fixture(scope="module")
def query():
    return rgb(warp(texture(), A, W, H))


@pytest.fixture(scope="module")
def unknown():
    """Una imagen que no está en ninguna referencia."""
    return rgb(texture(H, W, seed=3))


def test_situa_una_imagen_de_60_m_por_pixel_a_menos_de_un_cuarto_de_pixel(sierra, query):
    # Sin el afinado, el error es de unos 14 m
    result = register(query, query, [sierra])
    assert isinstance(result, Registration)
    assert result.reference_scene == "Sierra sintética"
    assert error_m(result, truth(A), W, H).max() < 5  # un cuarto de los 20 m de la referencia
    # Lo que enseña la ficha: los inliers del afinado y su residuo, en metros (el ruido de SIFT a 60 m/px)
    assert result.inliers >= 25
    assert 1 < result.residual_m < 15


@pytest.mark.slow
def test_el_residuo_va_en_metros_aunque_la_referencia_este_en_grados(query):
    # R13: el residuo se medía en las unidades de la referencia. Píxeles de 0,00025° × 0,0002°, unos 21 m.
    gray = texture()
    degrees = prepare_reference("Sierra en grados", rgb(gray), rgb(gray), "EPSG:4326",
                                (0.00025, 0.0, -4.6, 0.0, -0.0002, 40.5))  # fmt: skip
    result = register(query, query, [degrees])
    assert isinstance(result, Registration)
    assert 1 < result.residual_m < 15


@pytest.mark.slow
def test_si_el_afinado_no_encuentra_nada_se_queda_el_grueso(sierra, query):
    # La referencia sin textura donde la busca el afinado: el grueso basta, con su error de unos 14 m
    blank = {name: PreparedImage(np.zeros_like(image.gray), image.features)
             for name, image in (("swir", sierra.swir), ("true_color", sierra.true_color))}  # fmt: skip
    result = register(query, query, [dataclasses.replace(sierra, **blank)])
    assert isinstance(result, Registration)
    assert result.inliers == result.attempts[-1].inliers
    assert error_m(result, truth(A), W, H).max() < 30


@pytest.mark.slow
def test_situa_una_imagen_mayor_que_el_lado_de_trabajo_sin_desfase_de_medio_pixel(sierra):
    # A 10 m por píxel y 2000 px de ancho: se reduce para emparejar. Un desfase de medio píxel en la
    # reducción o en la deformación del afinado da de 3 a 5 m.
    a = similarity(0.5, 1.0, 200.3, 150.7)
    big = rgb(warp(texture(), a, 2000, 1400))
    result = register(big, big, [sierra])
    assert isinstance(result, Registration)
    assert error_m(result, truth(a), 2000, 1400).max() < 1


def test_rechaza_una_imagen_de_otra_zona_y_dice_la_mejor_candidata(sierra, unknown):
    result = register(unknown, unknown, [sierra])
    assert isinstance(result, Rejection)
    assert result.best_candidate == "Sierra sintética"
    assert result.best_inliers < 25
    assert result.reason == (
        f"no reconozco la zona (mejor candidata: Sierra sintética, con {result.best_inliers} inliers)"
    )


@pytest.mark.slow
def test_rechaza_una_imagen_girada_aunque_cuadre_y_dice_por_que(sierra):
    image = rgb(warp(texture(), similarity(1.0, 40.0, 350.0, 50.0), 700, 500))
    result = register(image, image, [sierra])
    assert isinstance(result, Rejection)
    assert result.best_inliers >= 25
    assert result.reason == (
        f"la imagen cuadra con Sierra sintética ({result.best_inliers} inliers), pero no con el norte "
        "arriba: está girada, en espejo o deformada"
    )


@pytest.mark.slow
def test_rechaza_una_imagen_en_espejo(sierra):
    image = warp(texture(), similarity(1.3, 1.0, 250.3, 180.7), 700, 500)
    assert isinstance(register(rgb(image[:, ::-1]), rgb(image[:, ::-1]), [sierra]), Rejection)


@pytest.mark.parametrize(
    ("name", "matrix", "expected"),
    [
        ("sin cambios", np.eye(3), True),
        ("tres veces más gruesa y girada 10°", similarity(3.0, 10.0, 5.0, 5.0), True),
        (
            "en espejo de arriba abajo",
            np.diag([1.0, -1.0, 1.0]),
            False,
        ),  # el de izquierda a derecha es un giro de 180°
        ("girada 40°", similarity(1.0, 40.0, 0.0, 0.0), False),
        ("un eje tres veces el otro", np.diag([3.0, 1.0, 1.0]), False),
    ],
)
def test_solo_es_plausible_una_imagen_con_el_norte_arriba(name, matrix, expected):
    # La regla de R07, directamente: por register no se llega al espejo (SIFT no empareja una imagen con su
    # reflejo, así que se rechaza antes por los inliers) ni a una razón de escalas fuera de rango.
    assert plausible(matrix) is expected, name


@pytest.mark.slow
def test_no_acepta_menos_de_25_inliers_aunque_la_posicion_cuadre(sierra):
    # Un recorte diminuto de la referencia: empareja bien, pero con unos 13 inliers
    tiny = rgb(warp(texture(), similarity(2.0, 0.0, 600.3, 400.7), 52, 52))
    result = register(tiny, tiny, [sierra])
    assert isinstance(result, Rejection)
    assert 0 < result.best_inliers < 25


@pytest.mark.slow
def test_prueba_las_escenas_en_orden_y_para_en_la_primera_aceptada(sierra, query):
    other = reference("Otra zona", texture(800, 1000, seed=2))
    copy = dataclasses.replace(sierra, name="Sierra copia")
    result = register(query, query, [other, sierra, copy])
    assert isinstance(result, Registration)
    assert result.reference_scene == "Sierra sintética"
    assert [(t.reference_scene, t.image, t.accepted) for t in result.attempts] == [
        ("Otra zona", "swir", False),
        ("Sierra sintética", "swir", True),
    ]


def test_registra_la_swir_y_si_no_se_acepta_la_true_color(sierra, query, unknown):
    result = register(query, unknown, [sierra])
    assert isinstance(result, Registration)
    assert result.image == "true_color"
    assert [(t.image, t.accepted) for t in result.attempts] == [("swir", False), ("true_color", True)]
    assert error_m(result, truth(A), W, H).max() < 5


@pytest.mark.slow
def test_con_otra_composicion_swir_registra_directamente_la_true_color(sierra, query):
    # El registro solo se validó con B12-B8A-B04; la True Color es igual en todas las composiciones
    result = register(query, query, [sierra], swir_composite="B12-B11-B8A")
    assert isinstance(result, Registration)
    assert [(t.image, t.accepted) for t in result.attempts] == [("true_color", True)]


@pytest.mark.slow
def test_con_tamanos_distintos_da_la_georreferencia_en_la_rejilla_de_la_swir(sierra, unknown):
    # La True Color al doble de tamaño que la SWIR (variante tamanos-distintos), y se registra ella
    true_color = rgb(warp(texture(), A @ np.diag([0.5, 0.5, 1.0]), 2 * W, 2 * H))
    result = register(true_color, unknown, [sierra])
    assert isinstance(result, Registration)
    assert result.image == "true_color"
    assert error_m(result, truth(A), W, H).max() < 5


@pytest.fixture(scope="module")
def wide():
    """Una referencia de 52 × 36 km: en esa huella, 4326 y 3857 ya no son afines respecto a la UTM."""
    gray = texture(1800, 2600, seed=4)
    return gray, reference("Sierra ancha", gray)


@pytest.mark.parametrize(
    "crs",
    [
        "EPSG:4326",
        pytest.param("EPSG:3857", marks=pytest.mark.slow),
        pytest.param(UTM, marks=pytest.mark.slow),
    ],
)
def test_elige_el_crs_de_la_exportacion(wide, crs):
    gray, scene = wide
    image, true = export(gray, crs, 620, 430)
    result = register(rgb(image), rgb(image), [scene])
    assert isinstance(result, Registration)
    assert result.crs == crs
    assert error_m(result, true, 620, 430).max() < 10
