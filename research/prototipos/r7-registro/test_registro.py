"""Pruebas del registro con una textura sintética y una afín conocida. Desde la raíz del repo:
    uv run --with pytest --with-requirements research/prototipos/r7-registro/registro.py \
        pytest research/prototipos/r7-registro
Comprueban sobre todo las convenciones de coordenadas (el medio píxel) de cada método.
"""

import cv2
import numpy as np
import pytest

import registro as R

T = np.array([[1, 0, -0.5], [0, 1, -0.5], [0, 0, 1]])


def textura(alto=1000, ancho=1400, semilla=0):
    rng = np.random.default_rng(semilla)
    img = sum(cv2.GaussianBlur(rng.normal(size=(alto, ancho)).astype(np.float32), (0, 0), s) * s
              for s in (1.5, 4, 10, 25))
    return cv2.normalize(img, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)


def deformar(r, A, tam):
    """Consulta q con q(p) = r(A p), p en coordenadas continuas."""
    return cv2.warpPerspective(r, T @ A @ np.linalg.inv(T), tam, flags=cv2.WARP_INVERSE_MAP | cv2.INTER_CUBIC)


# Consulta 700×500 px que cubre un trozo de la referencia, 1,3 veces más grande y girada 1°
GIRO = np.radians(1.0)
A = np.array([[np.cos(GIRO), -np.sin(GIRO), 0], [np.sin(GIRO), np.cos(GIRO), 0], [0, 0, 1]]) @ \
    np.diag([1.3, 1.3, 1]) + np.array([[0, 0, 250.3], [0, 0, 180.7], [0, 0, 0]])
TAM = (700, 500)


def error_max(H, A, tam):
    u, v = np.meshgrid(np.linspace(20, tam[0] - 20, 9), np.linspace(20, tam[1] - 20, 9))
    p = np.c_[u.ravel(), v.ravel()]
    return np.abs(R.aplicar(H, p) - R.aplicar(A, p)).max()


@pytest.fixture(scope="module")
def par():
    r = textura()
    return deformar(r, A, TAM), r


@pytest.mark.parametrize("nombre", ["orb", "sift", "disk+lightglue", "loftr"])
def test_recupera_la_afin(par, nombre):
    q, r = par
    reg = R.registrar(R.METODOS[nombre](), q, r)
    assert reg.aceptado
    assert error_max(reg.H, A, TAM) < 0.5


def test_afinado_corrige_un_inicial_desviado(par):
    q, r = par
    desviado = R.Registro(A @ np.diag([1.01, 0.99, 1]) + np.array([[0, 0, 4], [0, 0, -3], [0, 0, 0]]), 100, 100, 0)
    assert error_max(desviado.H, A, TAM) > 5
    reg = R.registrar_fino(R.sift(), q, r, desviado)
    assert error_max(reg.H, A, TAM) < 0.5


def test_rechaza_otra_escena():
    reg = R.registrar(R.sift(), textura(600, 800, semilla=1), textura())
    assert not reg.aceptado


def test_plausible_rechaza_espejo_y_giro():
    assert R.plausible(np.eye(3))
    assert not R.plausible(np.diag([-1.0, 1, 1]))
    c, s = np.cos(np.radians(40)), np.sin(np.radians(40))
    assert not R.plausible(np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]))


@pytest.mark.parametrize("crs", ["EPSG:3857", "EPSG:4326", "EPSG:32630"])
def test_georreferenciar_elige_el_crs_de_la_exportacion(crs):
    """Una imagen de 2000×1200 px exportada en `crs` sobre la Sierra Oeste: sus píxeles son afines en ese CRS."""
    from rasterio.transform import from_origin
    from rasterio.warp import transform, transform_bounds

    izq, abajo, der, arriba = transform_bounds("EPSG:4326", crs, -4.80, 40.22, -4.20, 40.52)
    t = from_origin(izq, arriba, (der - izq) / 2000, (arriba - abajo) / 1200)
    ref_t = from_origin(333900, 4496200, 20, 20)
    u, v = np.meshgrid(np.linspace(0, 2000, 30), np.linspace(0, 1200, 20))
    pq = np.c_[u.ravel(), v.ravel()]
    e, n = transform(crs, "EPSG:32630", *(t * pq.T))
    pr = np.c_[~ref_t * (np.asarray(e), np.asarray(n))]
    reg = R.Registro(np.eye(3), len(pq), len(pq), 0, pq=pq, pr=pr)
    elegido, A, residuo = R.georreferenciar(reg, ref_t, "EPSG:32630")
    assert elegido == crs
    assert residuo < 0.5
    assert np.allclose(A * (1000, 600), t * (1000, 600), rtol=1e-9, atol=0.5 if crs != "EPSG:4326" else 5e-6)
