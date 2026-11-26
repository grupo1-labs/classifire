"""El fuego activo muy lejos del incendio principal (`far_fire_pixels`, en `core/analysis.py`).

Con «Solo el incendio principal», el fuego activo a más de FAR_FIRE_KM de las partes del perímetro del
incendio (lo quemado de 50 ha o más) sale de su capa, también el de nivel alto, que el área quemada guarda
porque ancla. El 16 oct, en
Ávila-Madrid, un tejado a 40 km del incendio salía como fuego de nivel alto. Los focos de delante del frente,
bajo el humo, a menos de 7 km, se quedan.
"""

import numpy as np

from wildfire.core.analysis import FAR_FIRE_KM, far_fire_pixels

SCALE_M = 20.0  # metros por píxel: 10 km son 500 px


def _scene(height: int = 1200, width: int = 2000) -> tuple[np.ndarray, np.ndarray]:
    """Lo quemado, un bloque a la izquierda; y el fuego, vacío."""
    burned = np.zeros((height, width), np.bool_)
    burned[500:700, 100:300] = True
    return burned, np.zeros_like(burned)


def test_un_foco_a_mas_de_10_km_del_perimetro_sale() -> None:
    burned, fire = _scene()
    fire[600, 1700:1703] = True  # a 1400 px (28 km) del borde de lo quemado
    far = far_fire_pixels(fire, burned, SCALE_M)
    assert set(far.tolist()) == set(np.flatnonzero(fire).tolist())


def test_los_focos_cerca_del_incendio_se_quedan_aunque_esten_fuera_de_lo_quemado() -> None:
    burned, fire = _scene()
    fire[600, 290:300] = True  # sobre lo quemado
    fire[600, 600:604] = True  # a 300 px (6 km): un foco de delante del frente, bajo el humo
    assert far_fire_pixels(fire, burned, SCALE_M).size == 0


def test_un_trozo_que_llega_a_menos_de_10_km_se_queda_entero() -> None:
    """Por trozo, no por píxel: una línea de fuego que empieza cerca y se aleja no se corta."""
    burned, fire = _scene()
    fire[600, 700:1100] = True  # de 8 km a 16 km
    assert far_fire_pixels(fire, burned, SCALE_M).size == 0


def test_lo_quemado_pequeno_junto_al_foco_lejano_no_lo_ancla() -> None:
    """Como el tejado de Ávila-Madrid, que sale también como área quemada (1,3 ha) y ancla trocitos: la
    referencia son las partes del perímetro del incendio, las de 50 ha o más."""
    burned, fire = _scene()
    fire[600, 1700:1703] = True
    burned[595:606, 1695:1706] = True  # 11 × 11 px a 20 m: 4,8 ha bajo el foco
    burned[640:645, 1750:1755] = True  # y un trocito a 1 km
    far = far_fire_pixels(fire, burned, SCALE_M)
    assert set(far.tolist()) == set(np.flatnonzero(fire).tolist())


def test_sin_lo_quemado_o_sin_escala_no_quita_nada() -> None:
    burned, fire = _scene()
    fire[600, 1700:1703] = True
    assert far_fire_pixels(fire, np.zeros_like(burned), SCALE_M).size == 0
    assert far_fire_pixels(fire, burned, None).size == 0


def test_el_umbral_es_el_del_modulo() -> None:
    burned, fire = _scene()
    limite_px = int(FAR_FIRE_KM * 1000 / SCALE_M)
    fire[600, 300 + limite_px - 40] = True  # justo por dentro, con margen de la reducción
    fire[100, 300 + limite_px + 400] = True  # bien por fuera
    far = far_fire_pixels(fire, burned, SCALE_M)
    assert far.tolist() == [100 * fire.shape[1] + 300 + limite_px + 400]
