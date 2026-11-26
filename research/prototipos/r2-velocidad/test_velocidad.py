"""Pruebas sintéticas de R02: el método recupera desplazamientos conocidos sin datos externos.

    uv run --with pytest --with-requirements research/prototipos/r2-velocidad/velocidad.py \\
        pytest research/prototipos/r2-velocidad
"""

import numpy as np
import pytest
from scipy import ndimage as ndi

import velocidad as V


def escena(cy, cx, radio, lado=160, sigma_psf=0.7):
    """Fuego en disco (B12 1,2 dentro, 0,1 fuera) con borde antialias y desenfoque de PSF; vegetación alrededor."""
    k = 8  # submuestreo para la fracción de píxel dentro del círculo
    y, x = (np.mgrid[0:lado * k, 0:lado * k] + 0.5) / k - 0.5
    frac = ((y - cy) ** 2 + (x - cx) ** 2 <= radio ** 2).reshape(lado, k, lado, k).mean(axis=(1, 3))
    b12 = ndi.gaussian_filter(0.1 + 1.1 * frac, sigma_psf)
    b8a = ndi.gaussian_filter(0.25 - 0.2 * frac, sigma_psf)
    return dict(B12=b12.astype(np.float32), B8A=b8a.astype(np.float32), B04=np.full_like(b12, 0.05, np.float32),
                b12_saturado=np.zeros(b12.shape, bool), valido=np.ones(b12.shape, bool))


def test_borde_interpola_el_cruce():
    v = np.clip(2 - V.S, 0, 1)  # 1 hasta s = 1, rampa hasta 0 en s = 2: cruza 0,5 en s = 1,5
    assert V.borde(v, -2.0, 0.5) == pytest.approx(1.5)
    assert V.borde(v, 5.0, 0.5) == pytest.approx(1.5)  # desde fuera busca hacia dentro
    assert np.isnan(V.borde(np.zeros_like(V.S), 0.0, 0.5))


def test_corregistro_signo_y_subpixel():
    rng = np.random.default_rng(0)
    ref = ndi.gaussian_filter(rng.normal(size=(512, 512)), 2).astype(np.float32)
    mov = ndi.shift(ref, (0.3, -0.4), order=3, mode="wrap")  # los elementos de `mov` están 0,3 px al sur y 0,4 px al oeste
    co = V.corregistro(ref, mov, np.zeros(ref.shape, bool))
    assert co["dy"] == pytest.approx(0.3, abs=0.05) and co["dx"] == pytest.approx(-0.4, abs=0.05)


@pytest.mark.parametrize("delta", [0.0, 0.5, 1.5, 3.0])
@pytest.mark.parametrize("T", [0.35, 0.5, 0.75])
def test_avance_radial_conocido(delta, T):
    d1, d2 = escena(80, 80, 25), escena(80, 80, 25 + delta)
    res, aux = V.analizar(d1, d2, dt_s=600, desfase=(0.0, 0.0), umbrales=(T,))
    r = res["umbrales"][str(T)]["vegetacion"]
    assert aux["clase"].tolist().count("vegetacion") > 100
    assert r["mediana_px"] == pytest.approx(delta, abs=0.15)
    assert r["mediana_m_min"] == pytest.approx(delta * 20 / 10, abs=0.3)  # 600 s


def escena_anillo(cy, cx, radio, ancho, lado=160, sigma_psf=0.7):
    """Frente estrecho: anillo de fuego de `ancho` px con lo ya quemado dentro y vegetación fuera."""
    k = 8
    y, x = (np.mgrid[0:lado * k, 0:lado * k] + 0.5) / k - 0.5
    r = np.hypot(y - cy, x - cx)
    sub = lambda m: m.reshape(lado, k, lado, k).mean(axis=(1, 3))  # noqa: E731
    llama, quemado = sub((r <= radio) & (r > radio - ancho)), sub(r <= radio - ancho)
    b12 = ndi.gaussian_filter(0.1 + 1.1 * llama + 0.05 * quemado, sigma_psf)
    b8a = ndi.gaussian_filter(0.25 - 0.2 * llama - 0.17 * quemado, sigma_psf)
    return dict(B12=b12.astype(np.float32), B8A=b8a.astype(np.float32), B04=np.full_like(b12, 0.05, np.float32),
                b12_saturado=np.zeros(b12.shape, bool), valido=np.ones(b12.shape, bool))


def test_frente_estrecho_que_avanza_mas_que_su_anchura():
    """Una cabeza rápida con llama estrecha: a los 10 min la franja de t1 ya está apagada y la de t2 está delante."""
    d1, d2 = escena_anillo(80, 80, 25, 2), escena_anillo(80, 80, 30, 2)
    res, _ = V.analizar(d1, d2, dt_s=600, desfase=(0.0, 0.0), umbrales=(0.5,))
    r = res["umbrales"]["0.5"]["vegetacion"]
    assert r["n"] > 100 and r["mediana_px"] == pytest.approx(5.0, abs=0.2)


def test_traslacion_sale_en_la_orientacion_no_en_el_avance():
    """Un fuego que se desplaza 2 px al este sin crecer: el ajuste lo atribuye a la parte de orientación."""
    d1, d2 = escena(80, 80, 25), escena(80, 82, 25)
    res, aux = V.analizar(d1, d2, dt_s=600, desfase=(0.0, 0.0), umbrales=(0.5,))
    aj = res["umbrales"]["0.5"]["vegetacion"]["ajuste"]
    assert aj["d0"]["valor"] == pytest.approx(0.0, abs=0.15)
    assert aj["este"]["valor"] == pytest.approx(2.0, abs=0.2)
    assert aj["norte"]["valor"] == pytest.approx(0.0, abs=0.15)


def test_el_desfase_de_corregistro_se_descuenta():
    """Si t2 está desplazada 0,5 px al sur por corregistro, pasar ese desfase deja el avance real (1 px)."""
    d1, d2 = escena(80, 80, 25), escena(80.5, 80, 26)
    res, _ = V.analizar(d1, d2, dt_s=600, desfase=(0.5, 0.0), umbrales=(0.5,))
    aj = res["umbrales"]["0.5"]["vegetacion"]["ajuste"]
    assert aj["d0"]["valor"] == pytest.approx(1.0, abs=0.15) and abs(aj["norte"]["valor"]) < 0.15


def test_normales_apuntan_hacia_fuera():
    m = np.zeros((101, 101), bool)
    m[(np.mgrid[0:101, 0:101] - 50).__pow__(2).sum(0) <= 20 ** 2] = True
    nr, nc = V.normales(m)
    assert nc[50, 70] > 0.95 and nr[70, 50] > 0.95 and nc[50, 30] < -0.95 and nr[30, 50] < -0.95
