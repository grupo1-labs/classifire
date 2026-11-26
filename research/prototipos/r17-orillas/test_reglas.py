"""Pruebas de las reglas puras de R17 en escenas sintéticas. `uv run --with pytest --with scipy pytest
research/prototipos/r17-orillas/test_reglas.py` desde la raíz, o desde backend/ con su entorno."""

import numpy as np
import reglas as R

S = 20.0  # m/px


def escena(n=60):
    """Tierra seca (B8A 0,25; B12 0,15), un embalse de 20×20 px en (10:30, 10:30), una orilla de 1 px a su
    alrededor con la firma marcada (B8A 0,085; B12 0,121) y un quemado de 6×6 px en (45:51, 45:51)."""
    b8a, b12 = np.full((n, n), 0.25, np.float32), np.full((n, n), 0.15, np.float32)
    b8a[9:31, 9:31], b12[9:31, 9:31] = 0.085, 0.121  # orilla
    b8a[10:30, 10:30], b12[10:30, 10:30] = 0.045, 0.049  # agua
    b8a[45:51, 45:51], b12[45:51, 45:51] = 0.138, 0.237  # carbón
    return b8a, b12, np.ones((n, n), bool)


def test_agua_propia_ve_el_embalse_y_no_el_carbon():
    b8a, b12, valid = escena()
    agua = R.agua_propia(b8a, b12, valid, S)
    assert agua[10:30, 10:30].all() and agua.sum() == 400


def test_agua_propia_ignora_manchas_pequenas():
    b8a, b12, valid = escena()
    b8a[2:4, 50:52], b12[2:4, 50:52] = 0.04, 0.04  # 4 px = 0,16 ha
    assert not R.agua_propia(b8a, b12, valid, S)[2:4, 50:52].any()


def test_agua_propia_no_llama_agua_al_humo_sobre_carbon():
    """El humo sube el visible y algo el NIR, pero el SWIR del carbón sigue alto: no es agua."""
    b8a, b12, valid = escena()
    b8a[45:51, 45:51] = 0.07  # carbón muy oscuro en el NIR
    assert not R.agua_propia(b8a, b12, valid, S)[45:51, 45:51].any()


def test_orilla_sin_fuego_quita_la_orilla_y_no_el_quemado():
    b8a, b12, valid = escena()
    fire = np.zeros_like(valid)
    m = R.orilla_sin_fuego(b8a, b12, valid, fire, S, radio_m=40)
    assert m[9, 9:31].all() and m[30, 9:31].all()  # la orilla
    assert not m[10:30, 10:30].any()  # el agua no es franja
    assert not m[45:51, 45:51].any()  # el quemado lejos


def test_orilla_sin_fuego_respeta_el_fuego_activo():
    b8a, b12, valid = escena()
    fire = np.zeros_like(valid)
    fire[8, 20] = True
    m = R.orilla_sin_fuego(b8a, b12, valid, fire, S, radio_m=40, fuego_m=200)
    assert not m[9, 15:26].any()  # a ≤ 200 m del fuego, se queda
    assert m[30, 9:31].all()  # al otro lado del embalse (440 m), sale


def test_orilla_indefinida_solo_quita_lo_oscuro():
    b8a, b12, valid = escena()
    b8a[31, 15], b12[31, 15] = 0.14, 0.24  # carbón real junto al agua: B8A + B12 = 0,38
    fire = np.zeros_like(valid)
    m = R.orilla_indefinida(b8a, b12, valid, fire, S, radio_m=40, suma=0.25)
    assert m[9, 9:31].all()  # la orilla oscura (0,206)
    assert not m[31, 15]


def test_trozos_de_orilla():
    label = np.array([0, 0, 0, 1, 1, 2])
    sizes = np.array([3, 2, 1])
    en_franja = np.array([True, True, False, False, False, True])
    on_fire = np.array([False, False, True])
    assert R.trozos_de_orilla(label, sizes, en_franja, on_fire).tolist() == [True, False, False]


def test_sin_agua_no_quita_nada():
    b8a, b12, valid = escena()
    b8a[:], b12[:] = 0.25, 0.15
    assert not R.orilla_sin_fuego(b8a, b12, valid, np.zeros_like(valid), S).any()


def test_orilla_de_agua_junta_las_tres_piezas():
    b8a, b12, valid = escena()
    vis = np.full_like(b8a, 0.08)
    vis[5, 20] = 0.2  # lecho seco claro (B04) a 80 m del agua: fuera del radio de 60 m
    vis[8, 20], b8a[8, 20], b12[8, 20] = 0.2, 0.2, 0.25  # lecho claro a 40 m del agua: sale
    fire = np.zeros_like(valid)
    o = R.orilla_de_agua(vis, b8a, b12, valid, fire, S)
    assert o.quitar[9, 9:31].all()  # la orilla oscura
    assert o.quitar[8, 20] and not o.quitar[5, 20]
    assert not o.quitar[45:51, 45:51].any()  # el carbón lejos
    assert o.no_cerrar[10:30, 10:30].all()  # el cierre no rellena el agua
    assert o.franja_trozo[9, 9:31].all() and not o.franja_trozo[10:30, 10:30].any()


def test_orilla_de_agua_respeta_el_fuego():
    b8a, b12, valid = escena()
    vis = np.full_like(b8a, 0.08)
    fire = np.zeros_like(valid)
    fire[10:30, 10:30] = False
    fire[9, 20] = True  # fuego en la orilla
    o = R.orilla_de_agua(vis, b8a, b12, valid, fire, S, fuego_m=200)
    assert not o.quitar[9, 15:26].any() and not o.no_cerrar[9, 15:26].any()
    assert o.quitar[30, 9:31].all()


def test_orilla_de_agua_a_60_m_por_pixel():
    """A 60 m/px, los radios de 40 y 60 m son 1 px: la orilla de 1 px sigue saliendo."""
    b8a, b12, valid = escena()
    vis = np.full_like(b8a, 0.08)
    o = R.orilla_de_agua(vis, b8a, b12, valid, np.zeros_like(valid), 60.0)
    assert o.quitar[9, 10:30].all() and not o.quitar[8, 9:31].any()  # el disco de 1 px no llega a la diagonal


def test_orilla_de_agua_sin_agua_no_hace_nada():
    b8a, b12, valid = escena()
    b8a[:], b12[:] = 0.25, 0.15
    o = R.orilla_de_agua(np.full_like(b8a, 0.08), b8a, b12, valid, np.zeros_like(valid), S)
    assert not (o.quitar.any() or o.franja_trozo.any() or o.no_cerrar.any())


def test_agua_y_franjas_dispersas_iguales_que_las_de_la_imagen_entera():
    rng = np.random.default_rng(0)
    b8a = rng.uniform(0.02, 0.3, (80, 90)).astype(np.float32)
    b12 = rng.uniform(0.02, 0.3, (80, 90)).astype(np.float32)
    b8a[20:40, 0:30], b12[20:40, 0:30] = 0.04, 0.04  # un embalse contra el borde de la imagen
    valid = np.ones_like(b8a, bool)
    agua = R.agua_propia(b8a, b12, valid, S)
    assert (R._agua_dispersa(b8a, b12, valid, S) == agua).all()
    for radio, m in R._franjas(agua, {20.0, 40.0, 60.0}, S).items():
        assert (m == R.franja(agua, radio, S)).all()
