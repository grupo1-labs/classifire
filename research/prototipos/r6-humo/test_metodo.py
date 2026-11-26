"""Pruebas discriminantes de geometría, ausencia y paralaje; sin red."""

import numpy as np
import pytest

from metodo import (
    analizar_campos,
    diferencia,
    estimar_pluma,
    rumbo,
    velocidad_corregida,
    altura_estacionaria,
    clasificar,
)


from sinteticas import sintetica

@pytest.mark.parametrize("angulo", [0, 21, 45, 91, 135, 180, 247, 315])
def test_rumbo_conocido(angulo):
    d, f = sintetica(angulo)
    p = estimar_pluma(d, d > 0.04, f)
    assert diferencia(p["rumbo_grados"], angulo) < 3
    assert diferencia(p["viento_desde_grados"], angulo + 180) < 3


@pytest.mark.parametrize("transformacion,esperado", [("rotar", 307), ("voltear", 323)])
def test_equivariancia(transformacion, esperado):
    d, f = sintetica(37)
    funcion = np.rot90 if transformacion == "rotar" else np.fliplr
    p = estimar_pluma(funcion(d), funcion(d > 0.04), funcion(f))
    assert diferencia(p["rumbo_grados"], esperado) < 3


def test_frente_perpendicular_largo():
    d, f = sintetica(32, largo_frente=180)
    p = estimar_pluma(d, d > 0.04, f)
    assert diferencia(p["rumbo_grados"], 32) < 3
    assert diferencia(p["pca_grados"], 32) > 70  # La PCA ingenua sí cae en la trampa.


def test_sin_humo():
    f = np.zeros((120, 120), bool)
    f[50:55, 50:55] = True
    r = analizar_campos(np.zeros(f.shape), f, np.zeros(f.shape, bool))
    assert r["estado"] == "sin pluma" and r["consenso_grados"] is None


def test_nube_de_agua_no_es_humo():
    forma = (120, 120)
    b = {
        n: np.full(forma, v, np.float32)
        for n, v in [("B02", 0.6), ("B03", 0.58), ("B04", 0.55), ("B8A", 0.65), ("B12", 0.45)]
    }
    c = clasificar(b, np.ones(forma, bool), campo=np.full(forma, 0.2))
    assert c["nube"].all() and not c["humo"].any()


def test_hot_cuantiles_repetidos_y_sin_dato():
    from metodo import hot

    b = {"B04": np.full((80, 80), 0.4), "B02": np.full((80, 80), 0.4)}
    b["B04"][:10] = 0.1
    b["B02"][:10] = 0.05
    assert np.isfinite(hot(b, np.ones((80, 80), bool))).all()
    # R15-R06-H1: sin muestra no hay recta identificable; R05 devuelve NaN.
    assert np.isnan(hot(b, np.zeros((80, 80), bool))).all()


def test_nube_cian_no_es_humo():
    b = {
        n: np.full((80, 80), v, np.float32)
        for n, v in [("B02", 0.6), ("B03", 0.58), ("B04", 0.55), ("B8A", 0.6), ("B12", 0.22)]
    }
    c = clasificar(b, np.ones((80, 80), bool), campo=np.full((80, 80), 0.2))
    assert c["hielo"].all() and not c["humo"].any()


def test_paralaje_y_velocidad_a_mano():
    # 2000 m de altura: 574 m E, 136 m S; viento 2 m/s E y 5 m/s S durante 600 s.
    v = velocidad_corregida((88.7, 156.8), 2000, 20, 600)
    assert v["este_ms"] == pytest.approx(2)
    assert v["sur_ms"] == pytest.approx(5)
    assert v["kmh"] == pytest.approx(np.hypot(2, 5) * 3.6)
    assert altura_estacionaria((28.7, 6.8), 20)["altura_m"] == pytest.approx(2000)


def test_angulos_circulares():
    assert diferencia(359, 1) == 2
    assert rumbo(0, -1) == 0 and rumbo(1, 0) == 90


def test_correlacion_signo_y_desplazamiento():
    from dinamica import correlacion_fase
    from scipy import ndimage as ndi

    azar = np.random.default_rng(42)
    antes = ndi.gaussian_filter(azar.normal(size=(200, 200)), 1)
    despues = ndi.shift(antes, (17, -9), order=0, mode="constant")
    pico = correlacion_fase(antes, despues, maximo=50)[0]
    assert (pico["dx_px"], pico["dy_px"]) == (-9, 17)
