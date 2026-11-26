"""Pruebas del remuestreo, los métodos y las medidas de R08.

    uv run --with numpy --with scipy --with scikit-image --with rasterio --with pillow --with shapely --with pyproj \
        --with matplotlib --with pytest pytest research/prototipos/r8-superresolucion
"""

import sys
from pathlib import Path

import numpy as np
import pytest

import pansharpening as ps

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "r1-render"))
from diagnostico import regla_fuego_con_saturados  # noqa: E402

RNG = np.random.default_rng(0)


def test_bajar_deshace_vecino():
    x = RNG.random((6, 8)).astype(np.float32)
    assert np.allclose(ps.bajar(ps.vecino(x)), x)


def test_bilineal_respeta_los_centros_de_pixel():
    """El centro de 10 m k está en (k + 0,5)/2 − 0,5 de la malla de 20 m: una rampa sale exacta por dentro."""
    x = np.tile(np.arange(10, dtype=np.float32), (4, 1))
    sube = ps.bilineal(x)
    k = np.arange(2, 18)
    assert np.allclose(sube[3, k], k / 2 - 0.25)
    assert np.allclose(ps.bilineal(np.full((5, 5), 0.3, np.float32)), 0.3)


def test_con_pancromatica_plana_no_se_inventa_detalle():
    x = {b: RNG.random((8, 8)).astype(np.float32) + 0.1 for b in ps.SWIR}
    plana, limpio = np.full((16, 16), 0.2, np.float32), np.ones((8, 8), bool)
    for f in (ps.m_brovey, ps.m_hpf):
        for b, v in f(x, plana, limpio).items():
            assert np.allclose(v, ps.bilineal(x[b]), atol=1e-6)


def test_brovey_recupera_una_banda_proporcional_a_la_pancromatica():
    pan = RNG.random((16, 16)).astype(np.float32) + 0.1
    x = {"B12": 0.5 * ps.bajar(pan)}
    assert np.allclose(ps.m_brovey(x, pan, np.ones((8, 8), bool))["B12"], 0.5 * pan, atol=1e-6)


def test_la_ganancia_con_signo_acierta_y_la_clasica_invierte_el_detalle():
    """Si X baja donde P sube (B12 frente a B08 en el borde quemado), la ganancia σ(X)/σ(P) mete el detalle al revés."""
    pan = RNG.random((16, 16)).astype(np.float32)
    x, limpio = {"B12": 1 - ps.bajar(pan)}, np.ones((8, 8), bool)
    assert np.allclose(ps.m_hpfreg(x, pan, limpio)["B12"], 1 - pan, atol=1e-5)
    error_clasica = np.abs(ps.m_hpf(x, pan, limpio)["B12"] - (1 - pan)).mean()
    error_bilineal = np.abs(ps.bilineal(x["B12"]) - (1 - pan)).mean()
    assert error_clasica > 1.5 * error_bilineal


def test_regla_a_escala_1_es_la_de_r01():
    r12 = ps.ndi.gaussian_filter(RNG.random((120, 140)), 2).astype(np.float32)
    r12 = 0.6 * (r12 - r12.min()) / (r12.max() - r12.min())
    r8a = (0.05 + 0.25 * RNG.random((120, 140))).astype(np.float32)
    sat = r12 > 0.58
    assert ps.regla_fuego(r12, r8a, sat).sum() > 0
    assert np.array_equal(ps.regla_fuego(r12, r8a, sat), regla_fuego_con_saturados(r12, r8a, sat))


def test_el_perimetro_suave_casi_no_depende_de_la_malla():
    """Un disco de 300 m de radio mide casi lo mismo a 10 y a 20 m, y cerca de 2πr."""
    def disco(px):
        n = int(800 / px)
        y, x = (np.mgrid[:n, :n] + 0.5) * px - 400
        return np.hypot(x, y) <= 300
    p10, p20 = ps.perimetro_suave(disco(10), 10), ps.perimetro_suave(disco(20), 20)
    assert p10 == pytest.approx(p20, rel=0.03)
    assert p10 == pytest.approx(2 * np.pi * 300, rel=0.03)


@pytest.mark.parametrize("paso, largo", [((0, 1), 1.0), ((1, 1), np.sqrt(2))])
def test_longitud_del_esqueleto_de_una_linea(paso, largo):
    m = np.zeros((30, 30), bool)
    for i in range(12):
        m[5 + i * paso[0], 5 + i * paso[1]] = True
    assert ps.longitud_esqueleto(m, 10.0) == pytest.approx(11 * largo * 10.0)
