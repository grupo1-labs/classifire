"""Pruebas de la regla por trozo de R20 y de sus rasgos, con escenas sintéticas (sin datos).

uv run --with numpy --with scipy --with pytest pytest research/prototipos/r20-pasto-seco/test_regla.py
"""

import numpy as np
import pytest
from rasgos import _quantile, label, rasgos
from regla import REGLA, REGLAS, UMBRAL_DEBIL, quitar_trozos, trozo_debil

H, W = 40, 60
HIGH, NOMINAL = 3, 2


def escena(nbr_por_pixel):
    """Bandas con el NBR pedido en cada píxel (B8A + B12 = 0,5) y un visible gris."""
    b8a = 0.25 * (1 + nbr_por_pixel)
    b12 = 0.25 * (1 - nbr_por_pixel)
    gris = np.full((H, W), 0.08, np.float32)
    return {"B02": gris, "B03": gris, "B04": gris, "B8A": b8a.astype(np.float32), "B12": b12.astype(np.float32)}


@pytest.fixture
def caso():
    """Tres trozos separados: uno débil (NBR −0,12), uno con núcleo quemado (NBR −0,4 en la mitad) y otro
    débil con fuego activo encima."""
    nbr = np.full((H, W), 0.3, np.float32)  # vegetación sana alrededor
    mask = np.zeros((H, W), bool)
    mask[2:8, 2:8] = True
    nbr[2:8, 2:8] = -0.12  # débil
    mask[12:22, 2:12] = True
    nbr[12:22, 2:12] = -0.12
    nbr[12:17, 2:12] = -0.4  # núcleo: la mitad muy por debajo de −0,16
    mask[30:36, 40:46] = True
    nbr[30:36, 40:46] = -0.12  # débil, pero con fuego
    fire = np.zeros((H, W), bool)
    fire[32, 42] = True
    level = np.where(mask, NOMINAL, 0).astype(np.uint8)
    level[mask & (nbr < -0.25)] = HIGH
    return mask, level, fire, escena(nbr), np.ones((H, W), bool)


def test_quita_el_trozo_debil_y_conserva_el_quemado_y_el_que_arde(caso):
    mask, level, fire, bands, valid = caso
    limpio, quitado = trozo_debil(mask, fire, bands)
    assert quitado[2:8, 2:8].all() and not limpio[2:8, 2:8].any()
    assert limpio[12:22, 2:12].all()  # su 10 % más quemado baja de −0,16
    assert limpio[30:36, 40:46].all()  # un trozo con fuego activo encima nunca se quita
    assert (limpio | quitado).sum() == mask.sum() and not (limpio & quitado).any()


def test_la_funcion_rapida_y_la_general_deciden_lo_mismo(caso):
    mask, level, fire, bands, valid = caso
    rapido = trozo_debil(mask, fire, bands)[1]
    for escala in (20.0, 60.0):  # la regla no depende de la escala
        general = quitar_trozos(mask, level, fire, bands, valid, escala, REGLA)[1]
        assert np.array_equal(rapido, general)


def test_no_modifica_las_entradas(caso):
    mask, level, fire, bands, valid = caso
    copia = mask.copy(), fire.copy(), {k: v.copy() for k, v in bands.items()}
    trozo_debil(mask, fire, bands)
    quitar_trozos(mask, level, fire, bands, valid, 20.0)
    assert np.array_equal(mask, copia[0]) and np.array_equal(fire, copia[1])
    assert all(np.array_equal(bands[k], copia[2][k]) for k in bands)


def test_mascara_vacia():
    bands = escena(np.zeros((H, W), np.float32))
    vacia = np.zeros((H, W), bool)
    for limpio, quitado in (trozo_debil(vacia, vacia, bands),
                            quitar_trozos(vacia, vacia.astype(np.uint8), vacia, bands, ~vacia, 20.0)):
        assert not limpio.any() and not quitado.any()


def test_el_umbral_es_estricto():
    """Un trozo cuyo percentil 10 es justo el umbral se conserva: la regla pide NBR > −0,16."""
    nbr = np.full((H, W), 0.3, np.float32)
    mask = np.zeros((H, W), bool)
    mask[5:15, 5:15] = True
    nbr[5:15, 5:15] = np.float32(UMBRAL_DEBIL)
    fire = np.zeros((H, W), bool)
    bands = escena(nbr)
    p10 = _quantile(np.divide(bands["B8A"] - bands["B12"], bands["B8A"] + bands["B12"]), *label(mask), 0.1)[0]
    limpio, _ = trozo_debil(mask, fire, bands, umbral=float(p10))
    assert limpio[5:15, 5:15].all()


def test_rasgos_basicos(caso):
    mask, level, fire, bands, valid = caso
    lab, n, f = rasgos(mask, level, fire, bands, valid, 20.0)
    assert n == 3
    debil, nucleo, ardiendo = (lab[3, 3] - 1, lab[13, 3] - 1, lab[31, 41] - 1)
    assert f["n_px"][debil] == 36 and f["area_ha"][debil] == pytest.approx(36 * 0.04)
    assert f["nbr_p10"][debil] == pytest.approx(-0.12, abs=1e-5)
    assert f["nbr_p10"][nucleo] == pytest.approx(-0.4, abs=1e-5)
    assert f["frac_high"][nucleo] == pytest.approx(0.5) and f["frac_high"][debil] == 0
    assert f["touches_fire"][ardiendo] == 1 and f["touches_fire"][debil] == 0
    assert f["d_nbr"][debil] == pytest.approx(0.42, abs=1e-5)  # anillo 0,3 frente a −0,12
    assert f["perim_px"][debil] == 24 and f["compact"][debil] == pytest.approx(4 * np.pi * 36 / 24**2)
    assert f["dist_fire_m"][ardiendo] == 0


def test_un_pixel_aislado_tiene_compacidad_pi_cuartos():
    mask = np.zeros((H, W), bool)
    mask[10, 10] = True
    bands = escena(np.where(mask, -0.2, 0.3).astype(np.float32))
    _, n, f = rasgos(mask, mask.astype(np.uint8) * NOMINAL, np.zeros_like(mask), bands, np.ones_like(mask), 20.0)
    assert n == 1 and f["compact"][0] == pytest.approx(np.pi / 4)
    assert f["dist_fire_m"][0] == 1e6  # sin fuego activo en la escena


def test_cuantil_por_trozo_coincide_con_numpy():
    rng = np.random.default_rng(0)
    lab = rng.integers(0, 5, size=(30, 30)).astype(np.int32)
    vals = rng.normal(size=(30, 30))
    got = _quantile(vals, lab, 4, 0.1)
    for i in range(1, 5):
        v = np.sort(vals[lab == i])
        assert got[i - 1] == v[int(np.floor(0.1 * (len(v) - 1)))]


def test_las_reglas_candidatas_se_pueden_aplicar(caso):
    mask, level, fire, bands, valid = caso
    for regla in REGLAS.values():
        limpio, quitado = quitar_trozos(mask, level, fire, bands, valid, 20.0, regla)
        assert not (limpio & quitado).any() and not quitado[30:36, 40:46].any()


def test_un_nbr_de_8_bits_justo_en_el_umbral_se_decide_igual_en_las_dos_funciones():
    """Con imágenes de 8 bits el NBR cae justo en −0,16, p. ej. B8A = 21/255 y B12 = 29/255: (21 − 29)/50.
    Calculado en float32 queda en −0,1599999964, y comparado en float64 pasa el umbral: el trozo se quita,
    como en la tabla con la que se midió la regla. Lo que importa es que las dos funciones decidan igual."""
    gris = np.full((H, W), 0.08, np.float32)
    b8a = np.full((H, W), 60 / 255, np.float32)
    b12 = np.full((H, W), 20 / 255, np.float32)
    mask = np.zeros((H, W), bool)
    mask[5:15, 5:15] = True
    b8a[mask], b12[mask] = np.float32(21 / 255), np.float32(29 / 255)
    bands = {"B02": gris, "B03": gris, "B04": gris, "B8A": b8a, "B12": b12}
    fire = np.zeros((H, W), bool)
    level = mask.astype(np.uint8) * NOMINAL
    rapido = trozo_debil(mask, fire, bands)[1]
    general = quitar_trozos(mask, level, fire, bands, np.ones_like(mask), 20.0)[1]
    assert rapido[mask].all() and np.array_equal(rapido, general)
