"""Pruebas de R34: `cd backend && uv run pytest ../research/prototipos/r34-orilla-rapida/`.

`orilla_estricta_rapida` tiene que dar EXACTAMENTE las tres máscaras de `orilla_estricta` (quitar, franja de trozo y
no_cerrar) en escenas dibujadas y en los casos límite: agua en el borde, media escena de agua, nube a 2,9 y 3,1 km del
agua, fuego a 499 y 501 m, sin agua, sin fuego, sin nubes y radios que redondean a 0 px o en un ,5.
"""
import reglas_rapidas as R  # noqa: I001  primero: pone R17, R29, R30 y R31 en el path

import numpy as np
import pytest
import reglas_estrictas as S
import reglas_v2 as v2
from scipy import ndimage as ndi

BANDAS = ("B02", "B03", "B04", "B8A", "B12")
ESCALAS = (10.0, 12.346, 16.0, 20.0, 24.29, 60.0, 150.0)


def _bandas(h, w):
    b = {k: np.full((h, w), 0.12, np.float32) for k in ("B02", "B03", "B04")}
    b["B8A"] = np.full((h, w), 0.25, np.float32)
    b["B12"] = np.full((h, w), 0.2, np.float32)
    return b


def _agua(b, sel):
    b["B8A"][sel], b["B12"][sel] = 0.04, 0.03


def _nube(b, sel):
    b["B02"][sel], b["B03"][sel], b["B04"][sel], b["B8A"][sel], b["B12"][sel] = 0.45, 0.435, 0.42, 0.4, 0.35


def _igual(b, escala, fire=None, valid=None):
    forma = b["B8A"].shape
    valid = np.ones(forma, bool) if valid is None else valid
    fire = np.zeros(forma, bool) if fire is None else fire
    args = (*(b[k] for k in BANDAS), valid, fire, escala)
    a, r = S.orilla_estricta(*args), R.orilla_estricta_rapida(*args)
    for nombre, x, y in zip(a._fields, a, r):
        assert x.shape == y.shape and x.dtype == y.dtype == bool, nombre
        assert np.array_equal(x, y), f"{nombre} a {escala} m: {int((x != y).sum())} píxeles distintos"
    return a


def _escena_aleatoria(seed, h=240, w=280):
    """Campos suaves al azar: masas de agua de bordes irregulares con valores a ambos lados de los umbrales (B8A, B12,
    NBR), nubes rojizas y no rojizas, orillas oscuras y claras, fuego suelto y en grupos, y un trozo no válido."""
    rng = np.random.default_rng(seed)

    def campo(sigma):
        c = ndi.gaussian_filter(rng.standard_normal((h, w)), sigma)
        return (c - c.mean()) / c.std()

    def u(lo, hi):
        return rng.uniform(lo, hi, (h, w)).astype(np.float32)

    b = {"B02": u(0.05, 0.2), "B03": u(0.05, 0.2), "B04": u(0.05, 0.22), "B8A": u(0.1, 0.4), "B12": u(0.08, 0.35)}
    agua = campo(rng.uniform(2, 6)) > rng.uniform(0.8, 1.6)
    b["B8A"][agua], b["B12"][agua] = u(0.0, 0.09)[agua], u(0.0, 0.08)[agua]
    orilla = ndi.binary_dilation(agua, iterations=3) & ~agua
    b["B8A"][orilla], b["B12"][orilla] = u(0.05, 0.2)[orilla], u(0.03, 0.2)[orilla]
    nube = campo(8) > rng.uniform(1.0, 2.5)
    b["B02"][nube] = u(0.2, 0.55)[nube]
    b["B03"][nube] = b["B02"][nube] * u(0.9, 1.05)[nube]
    b["B04"][nube] = b["B02"][nube] * u(0.95, 1.1)[nube]
    b["B8A"][nube], b["B12"][nube] = u(0.28, 0.5)[nube], u(0.2, 0.4)[nube]
    fire = (rng.random((h, w)) < 0.0004) | (campo(2) > 3.2)
    valid = np.ones((h, w), bool)
    y, x = rng.integers(0, h - 30), rng.integers(0, w - 30)
    valid[y:y + 30, x:x + 30] = False
    return b, valid, fire


@pytest.mark.parametrize("escala", ESCALAS)
@pytest.mark.parametrize("seed", range(8))
def test_escenas_aleatorias(seed, escala):
    b, valid, fire = _escena_aleatoria(seed)
    _igual(b, escala, fire, valid)
    _igual(b, escala, np.zeros_like(fire), valid)  # sin fuego


@pytest.mark.parametrize("seed", range(6))
def test_estanques_de_r31(seed):
    """La escena de `test_reglas_estrictas`: estanques redondos con su orilla, sin nubes ni fuego."""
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
    for escala in ESCALAS:
        _igual(b, escala)


@pytest.mark.parametrize("escala", (12.346, 20.0, 60.0))
def test_agua_en_el_borde_y_en_las_esquinas(escala):
    b = _bandas(120, 150)
    _agua(b, (slice(0, 15), slice(40, 90)))  # toca el borde de arriba
    _agua(b, (slice(100, 120), slice(130, 150)))  # una esquina
    _agua(b, (slice(50, 70), slice(0, 6)))  # el borde izquierdo
    b["B04"][:, :] = np.linspace(0.1, 0.2, 150, dtype=np.float32)  # orilla clara y oscura
    fire = np.zeros((120, 150), bool)
    fire[119, 0] = True
    _igual(b, escala, fire)


@pytest.mark.parametrize("escala", (12.346, 20.0, 60.0))
def test_media_escena_de_agua(escala):
    b = _bandas(160, 200)
    yy, xx = np.mgrid[:160, :200]
    _agua(b, xx + 0.3 * yy > 110)  # mar en diagonal
    fire = np.zeros((160, 200), bool)
    fire[80, 60] = fire[10, 150] = True  # uno en tierra y otro en el mar
    a = _igual(b, escala, fire)
    assert a.no_cerrar.sum() > 10000


def test_toda_la_escena_es_agua():
    b = _bandas(60, 70)
    _agua(b, (slice(None), slice(None)))
    a = _igual(b, 20.0)
    assert not a.franja_trozo.any() and a.no_cerrar.all()


@pytest.mark.parametrize("km, sigue", ((2.9, False), (3.1, True)))
def test_nube_a_2_9_y_3_1_km_del_agua(km, sigue):
    """Una nube estricta (20 × 20 px a 20 m = 16 ha) y un canal de 3 px de ancho (2,4 ha) que empieza a `km` de ella:
    a ≤ 3 km no es agua."""
    b = _bandas(60, 260)
    _nube(b, (slice(20, 40), slice(0, 20)))
    x = 19 + round(km * 1000 / 20)  # la columna del agua más cercana a la nube
    _agua(b, (slice(20, 40), slice(x, x + 3)))
    a = _igual(b, 20.0)
    assert a.no_cerrar.any() == sigue


@pytest.mark.parametrize("escala, sigue", ((19.96, False), (20.0, False), (20.04, True)))
def test_fuego_a_499_500_y_501_m(escala, sigue):
    """El fuego a 25 px de un píxel de la orilla: 499, 500 y 501 m. A ≤ 500 m la orilla no se toca."""
    b = _bandas(80, 120)
    _agua(b, (slice(30, 50), slice(20, 40)))
    fire = np.zeros((80, 120), bool)
    fire[40, 41 + 25] = True  # el píxel (40, 41) es orilla, a 1 px del agua
    a = _igual(b, escala, fire)
    assert a.franja_trozo[40, 41] == sigue


@pytest.mark.parametrize("escala", (12.346, 60.0))
def test_fuego_dentro_del_agua_y_de_la_orilla(escala):
    b = _bandas(80, 120)
    _agua(b, (slice(30, 50), slice(20, 40)))
    fire = np.zeros((80, 120), bool)
    fire[30:50, 25:30] = True  # un fuego ancho encima del agua (no pasa, pero la regla no lo impide)
    fire[29, 41] = True
    _igual(b, escala, fire)


def test_sin_agua_sin_fuego_sin_nubes():
    b = _bandas(50, 60)
    a = _igual(b, 20.0)
    assert not any(m.any() for m in a)
    _nube(b, (slice(0, 30), slice(0, 30)))
    _igual(b, 20.0)
    fire = np.zeros((50, 60), bool)
    fire[5, 5] = True
    _igual(b, 20.0, fire)


def test_agua_que_no_llega_a_1_ha_o_con_nbr_de_quemado():
    b = _bandas(60, 60)
    _agua(b, (slice(5, 9), slice(5, 9)))  # 16 px a 20 m = 0,64 ha
    b["B8A"][30:50, 30:50], b["B12"][30:50, 30:50] = 0.03, 0.06  # NBR −0,33: ceniza, no agua
    a = _igual(b, 20.0)
    assert not a.no_cerrar.any()


def test_radio_en_un_medio_redondea_como_python():
    """40 / 16 = 2,5 → `round` da 2; 60 / 16 = 3,75 → 4."""
    b = _bandas(60, 60)
    _agua(b, (slice(20, 30), slice(20, 30)))
    a = _igual(b, 16.0)
    assert a.franja_trozo[25, 31] and not a.franja_trozo[25, 32]  # el agua acaba en la columna 29


def test_las_firmas_de_nube_piden_b02_mayor_que_0_23():
    """`nubes_rapidas` solo mira donde B02 > 0,23: con B02 ≤ 0,23 `reglas_v2.nubes` no marca nada."""
    rng = np.random.default_rng(0)
    f = {k: rng.uniform(0, 1, 200000).astype(np.float32) for k in BANDAS}
    f["B02"] = rng.uniform(0, R.NUBE_VISIBLE_MIN, 200000).astype(np.float32)
    f["B02"][:10] = np.float32(R.NUBE_VISIBLE_MIN)
    assert not v2.nubes(*(f[k] for k in BANDAS), np.ones(200000, bool)).any()


@pytest.mark.parametrize("escala", (12.346, 20.0, 60.0))
def test_lago_grande_que_cruza_los_3_km(escala):
    """Un lago de 300 × 500 px junto a una nube: unos bloques de 16 px caen enteros a ≤ 3 km, otros enteros a más, y los
    del medio se miran píxel a píxel. Con fuego en la orilla, lo mismo con los 500 m."""
    b = _bandas(340, 620)
    _nube(b, (slice(100, 160), slice(0, 40)))
    _agua(b, (slice(20, 320), slice(60, 560)))
    fire = np.zeros((340, 620), bool)
    fire[330, 300] = fire[10, 600] = True
    a = _igual(b, escala, fire)
    assert a.no_cerrar.any()
