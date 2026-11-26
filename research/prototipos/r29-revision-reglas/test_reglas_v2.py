"""Pruebas de las variantes de R29: `cd backend && uv run pytest ../research/prototipos/r29-revision-reglas/`."""
import time

import numpy as np
import pytest
import reglas_v2 as v2
import reglas as r17


def _escena(seed, h=240, w=260):
    """Una escena con embalses, orillas claras y oscuras, quemado y fuego, para comparar con R17 píxel a píxel."""
    rng = np.random.default_rng(seed)
    b8a = rng.uniform(0.15, 0.35, (h, w)); b12 = rng.uniform(0.12, 0.35, (h, w)); b04 = rng.uniform(0.04, 0.2, (h, w))
    for _ in range(6):
        y, x, r = rng.integers(20, h - 20), rng.integers(20, w - 20), rng.integers(4, 15)
        yy, xx = np.ogrid[:h, :w]
        d = np.hypot(yy - y, xx - x)
        b8a[d < r] = rng.uniform(0.02, 0.06); b12[d < r] = rng.uniform(0.02, 0.06)
        ring = (d >= r) & (d < r + 3)
        b8a[ring] = rng.uniform(0.05, 0.15); b12[ring] = rng.uniform(0.08, 0.2)
    fire = np.zeros((h, w), bool); fire[rng.integers(0, h, 5), rng.integers(0, w, 5)] = True
    return b04, b8a, b12, np.ones((h, w), bool), fire


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("escala", [20.0, 60.0])
def test_sin_la_condicion_del_nbr_da_lo_mismo_que_r17(seed, escala):
    b04, b8a, b12, valid, fire = _escena(seed)
    a = r17.orilla_de_agua(b04, b8a, b12, valid, fire, escala)
    b = v2.orilla_v2(b04, b8a, b12, valid, fire, escala, nbr_agua_min=-np.inf)
    for x, y in zip(a, b):
        assert (x == y).all()


def test_la_ceniza_negra_no_es_agua_y_el_agua_si():
    h = w = 40
    b8a = np.full((h, w), 0.25); b12 = np.full((h, w), 0.25)
    b8a[:, :20], b12[:, :20] = 0.027, 0.055  # ceniza de Aragón: NBR −0,34
    b8a[:, 20:], b12[:, 20:] = 0.053, 0.028  # agua de Aragón: NBR +0,31
    agua = v2.agua_v2(b8a, b12, np.ones((h, w), bool), 20.0)
    assert not agua[:, :20].any() and agua[:, 20:].all()


def test_el_agua_de_sierra_oeste_sigue_siendo_agua():
    b8a = np.full((30, 30), 0.045); b12 = np.full((30, 30), 0.049)  # NBR −0,04: medianas del embalse (sondeo)
    assert v2.agua_v2(b8a, b12, np.ones((30, 30), bool), 20.0).all()


def test_el_coste_no_crece_con_el_agua():
    h, w = 2564, 3864
    b8a = np.full((h, w), 0.25, np.float32); b12 = b8a.copy(); b04 = np.full((h, w), 0.1, np.float32)
    b8a[:, : w // 2] = 0.03; b12[:, : w // 2] = 0.03  # media escena de mar
    t = time.perf_counter()
    v2.orilla_v2(b04, b8a, b12, np.ones((h, w), bool), np.zeros((h, w), bool), 20.0)
    assert time.perf_counter() - t < 3.0  # R17 tarda 9,9 s


def test_sueltos_pequenos_no_mira_la_distancia():
    mask = np.zeros((200, 200), bool); level = np.zeros((200, 200), np.uint8)
    mask[10:12, 10:12] = True; level[10:12, 10:12] = 2         # 4 px a 20 m = 0,16 ha: sale
    mask[100:140, 100:140] = True; level[100:140, 100:140] = 2  # 64 ha todo «posible» y sin ancla cerca: se queda
    res = v2.sueltos_pequenos(mask, level, np.zeros_like(mask), 20.0)
    assert not res.mask[10:12, 10:12].any() and res.mask[100:140, 100:140].all()


def test_hay_nubes_con_una_nube_y_no_sin_ella():
    h = w = 100
    b = {k: np.full((h, w), 0.1) for k in ("B02", "B03", "B04", "B8A", "B12")}
    valid = np.ones((h, w), bool)
    assert not v2.hay_nubes(b, valid)
    for k in b:  # una nube de agua en 20 píxeles (el 0,2 %): blanca en todas las bandas
        b[k][:4, :5] = 0.5
    assert v2.hay_nubes(b, valid)
