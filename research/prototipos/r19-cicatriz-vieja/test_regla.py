"""Pruebas de la regla de R19 con escenas sintéticas.

Uso (desde esta carpeta): uv run --no-project --with numpy --with scipy --with pytest pytest -q test_regla.py
"""

import numpy as np

from regla import NIR_MIN, SWIR_MIN, trozos_viejos

FRESCO = (0.12, 0.20)  # (B8A, B12) de mediana del quemado de EMS
VIEJO = (0.21, 0.29)  # Las Navas 2025 un año después
VEGETACION = (0.30, 0.15)


def escena():
    """Dos trozos quemados en vegetación: uno con carbón y otro como una cicatriz vieja."""
    q = np.zeros((20, 30), bool)
    b8a = np.full(q.shape, VEGETACION[0], np.float32)
    b12 = np.full(q.shape, VEGETACION[1], np.float32)
    for (filas, cols), (nir, swir) in (((slice(2, 8), slice(2, 10)), FRESCO), ((slice(10, 18), slice(15, 28)), VIEJO)):
        q[filas, cols] = True
        b8a[filas, cols] = nir
        b12[filas, cols] = swir
    return q, b8a, b12


def test_sin_quemado_no_quita_nada():
    q = np.zeros((5, 5), bool)
    assert not trozos_viejos(q, np.zeros((5, 5)), np.zeros((5, 5))).any()


def test_quita_el_trozo_sin_carbon_y_deja_el_fresco():
    q, b8a, b12 = escena()
    v = trozos_viejos(q, b8a, b12)
    assert v[10:18, 15:28].all()
    assert not v[2:8, 2:10].any()
    assert not (v & ~q).any()  # nunca quita fuera de lo quemado


def test_hacen_falta_los_dos_rasgos():
    """El trozo principal de un incendio de días puede tener el NIR alto (2 ago) o el SWIR alto (24 jul), no los dos."""
    q, b8a, b12 = escena()
    b8a[10:18, 15:28] = FRESCO[0]  # SWIR de suelo, pero NIR de carbón
    assert not trozos_viejos(q, b8a, b12).any()
    q, b8a, b12 = escena()
    b12[10:18, 15:28] = FRESCO[1]  # NIR de rebrote, pero SWIR de carbón
    assert not trozos_viejos(q, b8a, b12).any()


def test_decide_por_la_mediana_del_trozo_no_por_el_pixel():
    """Un borde de baja severidad (como una cicatriz vieja) pegado a un núcleo con carbón se queda con él."""
    q, b8a, b12 = escena()
    b8a[2:8, 8:10], b12[2:8, 8:10] = VIEJO  # 12 de 48 píxeles del trozo fresco
    assert not trozos_viejos(q, b8a, b12)[2:8, 2:10].any()


def test_los_vecinos_en_diagonal_son_el_mismo_trozo():
    q = np.zeros((6, 6), bool)
    b8a = np.full(q.shape, FRESCO[0], np.float32)
    b12 = np.full(q.shape, FRESCO[1], np.float32)
    q[0:3, 0:3] = True
    q[3, 3] = True  # un píxel en diagonal, como una cicatriz vieja: va con el trozo fresco y se queda
    b8a[3, 3], b12[3, 3] = VIEJO
    assert not trozos_viejos(q, b8a, b12).any()


def test_umbrales_estrictos():
    q = np.ones((3, 3), bool)
    lim = np.full((3, 3), NIR_MIN, np.float32), np.full((3, 3), SWIR_MIN, np.float32)
    assert not trozos_viejos(q, *lim).any()
    assert trozos_viejos(q, lim[0] + 0.01, lim[1] + 0.01).all()
