"""Pruebas de R30: `cd backend && uv run pytest ../research/prototipos/r30-guarda-nubes/`."""
import numpy as np
import pytest
import reglas_local as L
import reglas_v2 as v2


def _escena(seed, h=200, w=220):
    rng = np.random.default_rng(seed)
    b = {k: rng.uniform(0.08, 0.2, (h, w)) for k in ("B02", "B03", "B04")}
    b["B8A"] = rng.uniform(0.15, 0.35, (h, w)); b["B12"] = rng.uniform(0.12, 0.35, (h, w))
    yy, xx = np.ogrid[:h, :w]
    for _ in range(5):
        y, x, r = rng.integers(20, h - 20), rng.integers(20, w - 20), rng.integers(4, 14)
        d = np.hypot(yy - y, xx - x)
        b["B8A"][d < r] = rng.uniform(0.02, 0.06); b["B12"][d < r] = rng.uniform(0.02, 0.06)
    fire = np.zeros((h, w), bool); fire[rng.integers(0, h, 4), rng.integers(0, w, 4)] = True
    return b, np.ones((h, w), bool), fire


@pytest.mark.parametrize("seed", range(8))
def test_sin_nubes_da_lo_mismo_que_orilla_v2(seed):
    b, valid, fire = _escena(seed)
    assert not v2.nubes(b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], valid).any()
    a = v2.orilla_v2(b["B04"], b["B8A"], b["B12"], valid, fire, 20.0)
    c = L.orilla_local(b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], valid, fire, 20.0)
    for x, y in zip(a, c):
        assert (x == y).all()


def test_la_sombra_junto_a_una_nube_no_es_agua_y_el_embalse_lejano_si():
    h, w = 60, 400  # a 20 m: 8 km de ancho
    b = {k: np.full((h, w), 0.12) for k in ("B02", "B03", "B04")}
    b["B8A"] = np.full((h, w), 0.25); b["B12"] = np.full((h, w), 0.2)
    for k in b:
        b[k][20:40, 10:30] = 0.5  # una nube blanca
    b["B8A"][20:40, 35:55] = 0.04; b["B12"][20:40, 35:55] = 0.03    # su sombra, a 100–500 m
    b["B8A"][20:40, 350:390] = 0.04; b["B12"][20:40, 350:390] = 0.03  # un embalse a 6,4 km
    agua = L.agua_lejos_de_nubes(b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], np.ones((h, w), bool), 20.0)
    assert not agua[20:40, 35:55].any() and agua[20:40, 350:390].all()
