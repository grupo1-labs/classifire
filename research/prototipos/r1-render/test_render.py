"""Pruebas de las inversas. Desde la raíz del repo:
    uv run --with numpy --with pytest --with rasterio --with pillow --with scipy pytest research/prototipos/r1-render
"""

import math

import numpy as np
import pytest

import render


def cb_literal(r, g, b):
    """Transcripción línea a línea del script JS de Copernicus Browser, píxel a píxel."""
    maxR, midR, sat, gamma = 3.0, 0.13, 1.2, 1.8
    gOff = 0.01
    gOffPow = math.pow(gOff, gamma)
    gOffRange = math.pow(1 + gOff, gamma) - gOffPow

    def clip(s):
        return 0 if s < 0 else 1 if s > 1 else s

    def adj(a, tx, ty, maxC):
        ar = clip(a / maxC)
        return ar * (ar * (tx / maxC + ty - 1) - ty) / (ar * (2 * tx / maxC - 1) - tx / maxC)

    def adjGamma(b):
        return (math.pow((b + gOff), gamma) - gOffPow) / gOffRange

    def sAdj(a):
        return adjGamma(adj(a, midR, 1, maxR))

    def satEnh(r, g, b):
        avgS = (r + g + b) / 3.0 * (1 - sat)
        return [clip(avgS + r * sat), clip(avgS + g * sat), clip(avgS + b * sat)]

    def sRGB(c):
        return 12.92 * c if c <= 0.0031308 else 1.055 * math.pow(c, 0.41666666666) - 0.055

    return [sRGB(c) for c in satEnh(sAdj(r), sAdj(g), sAdj(b))]


@pytest.fixture
def refl():
    rng = np.random.default_rng(0)
    # Reflectancias realistas (0–0,6) más extremos: 0, muy oscuros y por encima de maxR
    x = rng.uniform(0, 0.6, size=(2000, 3))
    return np.vstack([x, [[0, 0, 0], [1e-4, 2e-4, 5e-4], [0.13, 0.13, 0.13], [3.5, 3.5, 3.5]]])


def test_cb_optimizado_reproduce_el_script_literal(refl):
    esperado = np.array([cb_literal(*p) for p in refl])
    np.testing.assert_allclose(render.cb_optimizado(refl), esperado, atol=1e-12)


@pytest.mark.parametrize("nombre", render.RENDERS)
def test_inversa_exacta_sin_cuantizar(nombre, refl):
    directa, inversa = render.RENDERS[nombre]
    salida = directa(refl)
    recuperada, saturados = inversa(np.clip(salida, 0, 1) * 255)
    # Fuera de (0, 1) el render recorta y no hay inversa (el lineal satura en ρ = 0,4)
    validos = ~saturados & (salida > 1e-9).all(axis=-1) & (salida < 1 - 1e-9).all(axis=-1)
    assert validos.mean() > 0.25
    np.testing.assert_allclose(recuperada[validos], refl[validos], atol=1e-9)


def test_hcv_reproduce_los_ejemplos_de_la_documentacion():
    # Ejemplos de HighlightCompressVisualizer(0.1, 0.4) en docs.sentinel-hub.com (evalscript/functions)
    entrada = np.array([0, 0.1, 0.25, 0.376, 0.4, 0.7, 1.1])
    esperado = [0, 0, 0.5, 0.92, 0.9259, 1, 1]
    np.testing.assert_allclose(render.hcv(entrada, 0.1, 0.4), esperado, atol=5e-5)


def test_hcv_coincide_con_lineal_hasta_la_rodilla():
    v8 = np.arange(235, dtype="uint8")
    np.testing.assert_allclose(render.inv_hcv(v8)[0], render.inv_lineal(v8)[0])
    assert render.inv_hcv(np.array([235, 254]))[0].round(4).tolist() == [0.3765, 0.7788]


def test_hoc_continuo_en_el_corte():
    assert abs(render.hoc(np.array(0.15)) - np.cbrt(0.6 * 0.15)) < 1e-9


def test_cuantizacion_lineal_acotada_a_medio_escalon(refl):
    recuperada, saturados = render.inv_lineal(render.a_8bit(render.lineal(refl)))
    error = np.abs(recuperada - refl)[~saturados]
    assert error.max() <= 0.5 / 255 / render.GANANCIA + 1e-12


def test_saturados_marcados():
    # R13-R01-H1: el cero también puede ser recorte inferior en el render lineal.
    v8 = np.array([[255, 10, 10], [10, 10, 10], [0, 5, 5]], dtype="uint8")
    assert render.inv_lineal(v8)[1].tolist() == [True, False, True]
    assert render.inv_cb_optimizado(v8)[1].tolist() == [True, False, True]


@pytest.mark.parametrize("render_tc", ["lineal", "hcv", "hoc", "cb_optimizado"])
@pytest.mark.parametrize("render_swir", ["lineal", "hcv"])
def test_detectar_render(render_tc, render_swir):
    rng = np.random.default_rng(1)
    # Escena sintética: mucha superficie oscura y una parte brillante que cruza la rodilla
    refl = np.concatenate([rng.uniform(0.01, 0.3, (60000, 3)), rng.uniform(0.3, 0.6, (20000, 3))])
    tc = render.a_8bit(render.RENDERS[render_tc][0](refl))
    swir = render.a_8bit(render.RENDERS[render_swir][0](refl[:, ::-1]))  # el canal azul es el rojo del TC
    detectado_tc, detectado_swir, _ = render.detectar_render(tc[None], swir[None])
    assert (detectado_tc, detectado_swir) == (render_tc, render_swir)
