"""Pruebas de R31: `cd backend && uv run pytest ../research/prototipos/r31-nubes-estrictas/`."""
import numpy as np
import pytest
import reglas_estrictas as S
import reglas_v2 as v2


def _bandas(h, w, fondo=0.12):
    b = {k: np.full((h, w), fondo) for k in ("B02", "B03", "B04")}
    b["B8A"] = np.full((h, w), 0.25)
    b["B12"] = np.full((h, w), 0.2)
    return b


@pytest.mark.parametrize("seed", range(6))
def test_sin_nubes_da_lo_mismo_que_orilla_v2(seed):
    rng = np.random.default_rng(seed)
    h, w = 180, 200
    b = _bandas(h, w)
    yy, xx = np.ogrid[:h, :w]
    for _ in range(4):
        d = np.hypot(yy - rng.integers(20, h - 20), xx - rng.integers(20, w - 20))
        r = rng.integers(4, 12)
        b["B8A"][d < r], b["B12"][d < r] = 0.04, 0.03
        b["B12"][(d >= r) & (d < r + 2)] = 0.18
        b["B8A"][(d >= r) & (d < r + 2)] = 0.09
    valid = np.ones((h, w), bool)
    fire = np.zeros((h, w), bool)
    a = v2.orilla_v2(b["B04"], b["B8A"], b["B12"], valid, fire, 20.0)
    c = S.orilla_estricta(b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], valid, fire, 20.0)
    for x, y in zip(a, c):
        assert (x == y).all()


def _con_mancha(color_b02, color_b04, lado):
    b = _bandas(80, 80)
    sl = (slice(10, 10 + lado), slice(10, 10 + lado))
    b["B02"][sl], b["B03"][sl], b["B04"][sl] = color_b02, (color_b02 + color_b04) / 2, color_b04
    b["B8A"][sl], b["B12"][sl] = 0.4, 0.35
    return b


def test_una_nube_blanca_grande_es_nube():
    b = _con_mancha(0.45, 0.42, 20)  # 20×20 px a 20 m = 16 ha, algo azulada
    assert S.nubes_estrictas(*(b[k] for k in ("B02", "B03", "B04", "B8A", "B12")), np.ones((80, 80), bool), 20.0).any()


def test_un_suelo_rojizo_claro_no_es_nube():
    b = _con_mancha(0.31, 0.36, 20)  # el píxel claro junto al Burguillo (R30)
    assert not S.nubes_estrictas(*(b[k] for k in ("B02", "B03", "B04", "B8A", "B12")), np.ones((80, 80), bool), 20.0).any()


def test_un_brillo_blanco_pequeno_no_es_nube():
    b = _con_mancha(0.45, 0.42, 10)  # 10×10 px = 4 ha
    assert not S.nubes_estrictas(*(b[k] for k in ("B02", "B03", "B04", "B8A", "B12")), np.ones((80, 80), bool), 20.0).any()
