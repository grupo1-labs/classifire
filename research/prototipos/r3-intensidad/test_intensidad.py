"""Pruebas de la física y la inversión de R03.

    uv run --with numpy --with scipy --with pytest pytest research/prototipos/r3-intensidad
"""

import numpy as np
import pytest

import intensidad as it


def banda_caja(ini_nm, fin_nm):
    return {"srf_nm": [ini_nm, fin_nm, 1.0], "srf": [1.0] * int(fin_nm - ini_nm + 1)}


# Bandas de caja con los rangos de S2A (la SRF real sale de los metadatos del L1C)
MD = {"U": 0.9688, "sol_cenit": 25.0, "bandas": {
    "B8A": {**banda_caja(848, 881), "E0": 955.32},
    "B11": {**banda_caja(1568, 1660), "E0": 245.59},
    "B12": {**banda_caja(2115, 2290), "E0": 85.25},
}}
TAB = it.tabla(MD)


def test_planck_integra_stefan_boltzmann():
    lam = np.linspace(0.2, 400, 400_000)
    total = np.pi * np.trapezoid(it.planck(lam, 1000.0), lam)
    assert total == pytest.approx(it.SIGMA * 1000.0**4, rel=1e-3)


def test_planck_cumple_wien():
    lam = np.linspace(1, 6, 50_001)
    assert lam[np.argmax(it.planck(lam, 1000.0))] == pytest.approx(2.8978, abs=1e-3)


def test_banda_estrecha_es_planck_en_el_centro():
    b = banda_caja(2199, 2201)
    assert it.radiancia_banda(1000.0, b) == pytest.approx(it.planck(2.2, 1000.0), rel=1e-4)


def test_cociente_baja_al_subir_t():
    assert np.all(np.diff(TAB["R"]) < 0)


def test_inversion_ida_y_vuelta():
    rng = np.random.default_rng(0)
    t = rng.uniform(500, 2000, 1000)
    p = 10 ** rng.uniform(-4, -1, 1000)
    tau = (0.95, 0.9)
    dl11 = tau[0] * p * it.radiancia_banda(t, MD["bandas"]["B11"])
    dl12 = tau[1] * p * it.radiancia_banda(t, MD["bandas"]["B12"])
    t2, p2 = it.invertir(dl11, dl12, TAB, tau)
    assert np.allclose(t2, t, atol=0.5)
    assert np.allclose(p2, p, rtol=2e-3)


def test_inversion_da_nan_fuera_de_dominio():
    t, p = it.invertir(np.array([1.0, -1.0, 1.0, 0.0]), np.array([-1.0, 1.0, 1e6, 1.0]), TAB)
    assert np.isnan(t).all() and np.isnan(p).all()


def test_frp_de_un_metro_cuadrado_a_1000_k():
    assert it.frp(1000.0, 1.0, area=1.0) == pytest.approx(56_703.7, rel=1e-5)


@pytest.mark.parametrize("banda", ["B11", "B12"])
def test_frp_de_una_banda_baja_al_subir_t(banda):
    t = np.arange(600.0, 1500.0, 10.0)
    assert np.all(np.diff(it.frp_una_banda(1.0, banda, t, TAB)) < 0)


def test_fondo_recupera_media_y_sd_y_agranda_la_ventana():
    rng = np.random.default_rng(1)
    x = 0.2 + 0.01 * rng.standard_normal((200, 200))
    limpio = np.ones(x.shape, bool)
    limpio[90:111, 90:111] = False  # un incendio de 21×21 px
    x[~limpio] = 5.0
    media, sd, ventana = it.fondo({"B12": x}, limpio)
    assert media["B12"][100, 100] == pytest.approx(0.2, abs=0.003)
    assert sd["B12"][100, 100] == pytest.approx(0.01, rel=0.2)
    assert ventana[100, 100] == 31  # en el centro hace falta la ventana grande
    assert ventana[50, 50] == 7


def test_clasificar():
    dl11 = np.array([10, 0.1, 10, 0.1, 0.1, 50])
    dl12 = np.array([30, 30, 99, 99, 0.1, 99])
    sat11 = np.array([0, 0, 0, 0, 0, 1], bool)
    sat12 = np.array([0, 0, 1, 1, 0, 1], bool)
    cat = it.clasificar(dl11, dl12, np.ones(6), np.ones(6), sat11, sat12)
    assert cat.tolist() == [1, 4, 2, 5, 0, 3]
