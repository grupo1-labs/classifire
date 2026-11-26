"""Pruebas de R25 sin datos: la regla de ejemplo y las cuentas de la batería con máscaras sintéticas.

Desde backend/: uv run pytest ../research/prototipos/r25-madrid/test_r25.py
"""

import sys
from pathlib import Path

import numpy as np
from rasterio.transform import Affine

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bateria import BORDE_M, comparar, distancia_m  # noqa: E402
from regla_ejemplo import quitar_posibles  # noqa: E402
from wildfire.core.detectors import LEVEL_CODES  # noqa: E402

T20 = Affine(20, 0, 0, 0, -20, 0)


def test_quita_solo_trozos_posibles_pequenos_sin_fuego():
    burned = np.zeros((20, 20), bool)
    burned[1:3, 1:3] = True  # 4 px = 0,16 ha, posible: se va
    burned[10:12, 10:12] = True  # 0,16 ha con un píxel probable: se queda
    burned[15:17, 1:3] = True  # 0,16 ha, posible, con fuego encima: se queda
    level = np.where(burned, LEVEL_CODES["nominal"], 0).astype(np.uint8)
    level[10, 10] = LEVEL_CODES["high"]
    fire = np.zeros_like(burned)
    fire[15, 1] = True
    out = quitar_posibles(burned, level, fire, 20.0)
    assert not out[1:3, 1:3].any()
    assert out[10:12, 10:12].all() and out[15:17, 1:3].all()
    # A 60 m/px el mismo trozo mide 1,44 ha: ya no es pequeño
    assert quitar_posibles(burned, level, fire, 60.0)[1:3, 1:3].all()


def test_comparar_cuenta_lo_quitado_y_lo_perdido():
    ref = np.zeros((30, 30), bool)
    ref[0:10, 0:10] = True  # 100 px de referencia
    base = ref.copy()
    base[20:25, 20:25] = True  # 25 px que sobran, lejos del borde
    nueva = base.copy()
    nueva[20:25, 20:25] = False  # la regla quita lo que sobra
    nueva[0, 0] = False  # y pierde 1 px de lo acertado: el 1 %
    v = {"ref": ref, "dominio": np.ones_like(ref), "px_ha": 0.04, "borde": distancia_m(ref, T20) <= BORDE_M}
    c = comparar(base, nueva, v)
    assert c["sobra_quitada_ha"] == c["sobra_lejos_quitada_ha"] == 1.0
    assert c["referencia_perdida_ha"] == 0.04 and c["referencia_perdida_pct"] == 1.0
    assert c["sobra_anadida_ha"] == 0 and c["referencia_ganada_ha"] == 0


def test_distancia_en_metros():
    m = np.zeros((5, 5), bool)
    m[2, 2] = True
    d = distancia_m(m, T20)
    assert d[2, 2] == 0 and d[2, 4] == 40 and (d <= BORDE_M).sum() == 13


def test_trozos_claros_quita_solo_claros_sin_fuego_ni_quemado_fuerte():
    from regla_trozos_claros import quitar_claros

    forma = (20, 20)
    burned = np.zeros(forma, bool)
    oscuro, claro, claro_fuego, claro_humo, claro_nbr = (np.s_[1:4, 1:4], np.s_[1:4, 10:13], np.s_[10:13, 1:4],
                                                          np.s_[10:13, 10:13], np.s_[16:19, 16:19])
    for t in (oscuro, claro, claro_fuego, claro_humo, claro_nbr):
        burned[t] = True
    vis = np.full(forma, 0.06, np.float32)  # el quemado: oscuro
    for t in (claro, claro_fuego, claro_humo, claro_nbr):
        vis[t] = 0.16  # el pueblo y el rastrojo: claros
    b8a, b12 = np.full(forma, 0.24, np.float32), np.full(forma, 0.30, np.float32)  # NBR −0,11
    b8a[claro_nbr], b12[claro_nbr] = 0.10, 0.25  # NBR −0,43: quemado fuerte aunque claro
    fire = np.zeros(forma, bool)
    fire[11, 2] = True
    smoke = np.zeros(forma, bool)
    smoke[claro_humo] = True  # todo bajo humo: no se juzga
    out = quitar_claros(burned, fire, smoke, vis, vis, vis, b8a, b12)
    assert out[oscuro].all() and out[claro_fuego].all() and out[claro_humo].all() and out[claro_nbr].all()
    assert not out[claro].any()


def test_medianas_como_ndi_median():
    from scipy import ndimage as ndi

    from regla_trozos_claros import medianas

    rng = np.random.default_rng(0)
    etiquetas = rng.integers(1, 6, 1000)
    etiquetas[etiquetas == 4] = 5  # la etiqueta 4 se queda sin píxeles
    valores = rng.random(1000)
    out = medianas(valores, etiquetas, 5)
    esperado = ndi.median(valores, etiquetas, np.arange(1, 6))
    assert np.isnan(out[3]) and np.allclose(np.delete(out, 3), np.delete(esperado, 3))
