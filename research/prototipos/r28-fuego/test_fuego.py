"""Pruebas de las semillas de R28 (`fuego.py`). Desde backend/:
uv run pytest ../research/prototipos/r28-fuego/test_fuego.py
"""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fuego import TOPE_B8A_DEL_255, con_humo, semilla_255, semilla_brillante, tope_b8a_del_255

GAIN = 2.5  # el render lineal: ρ = DN / 255 / 2,5


def lineal(dn):
    """La reflectancia que da la inversa del render lineal, en float32 como en `render.py`."""
    return (np.asarray(dn, np.float32) / np.float32(255)) / np.float32(GAIN)


def test_en_lineal_el_255_siembra_con_el_b8a_de_una_llama():
    # Una llama de Varnavas: B12 recortado y B8A 0,18 (firma.csv). Hoy no siembra en lineal; con R28, sí.
    b8a = np.array([0.18, 0.25])
    out = semilla_255(np.array([True, True]), b8a, np.array([True, True]), "linear")
    assert out.tolist() == [True, False]


def test_en_hcv_el_tope_es_el_de_r05():
    b8a = np.array([0.18, 0.29, 0.31])
    out = semilla_255(np.ones(3, bool), b8a, np.ones(3, bool), "hcv")
    assert out.tolist() == [True, True, False]
    assert tope_b8a_del_255("hcv") == TOPE_B8A_DEL_255["hcv"] == 0.30


@pytest.mark.parametrize("render", ["hoc", "cb_optimized", None])
def test_lo_que_no_es_lineal_va_como_hoy(render):
    assert tope_b8a_del_255(render) == 0.30


def test_sin_recorte_o_sin_dato_no_siembra():
    out = semilla_255(np.array([False, True]), np.array([0.1, 0.1]), np.array([True, False]), "linear")
    assert not out.any()


def test_la_brillante_en_lineal_es_el_255():
    b12 = lineal([255, 254, 255])
    b8a = np.array([0.15, 0.15, 0.21], np.float32)
    out = semilla_brillante(b12, b8a, np.ones(3, bool))
    assert out.tolist() == [True, False, False]


def test_la_brillante_no_siembra_un_suelo_claro():
    # Suelo claro o tejado: B12 0,45 pero B8A 0,35, cociente ~1,3.
    assert not semilla_brillante(np.array([0.45]), np.array([0.35]), np.array([True])).any()


def test_la_brillante_con_bandas_medidas():
    # Llama de B12 0,6 y B8A 0,19 (cociente 3,2: no llega a la semilla física de 4).
    b12, b8a = np.array([0.6, 0.6]), np.array([0.19, 0.19])
    assert semilla_brillante(b12, b8a, np.array([True, False])).tolist() == [True, False]


def _mascara(*celdas, forma=(10, 10)):
    m = np.zeros(forma, bool)
    for r, c in celdas:
        m[r, c] = True
    return m


def test_con_humo_quita_el_trozo_nuevo_sin_humo():
    # Dos trozos nuevos: uno con humo a 2 px, otro sin humo cerca. Ninguno estaba en el fuego de hoy.
    nuevo = _mascara((1, 1), (1, 2), (8, 8), (8, 9))
    humo = _mascara((3, 2))
    out = con_humo(nuevo, np.zeros_like(nuevo), humo, radio_px=2)
    assert out.tolist() == _mascara((1, 1), (1, 2)).tolist()


def test_con_humo_no_toca_el_fuego_de_hoy():
    # El trozo crece por la semilla nueva pero ya tocaba el fuego de hoy: se queda entero, sin humo.
    nuevo = _mascara((5, 5), (5, 6), (5, 7))
    base = _mascara((5, 5), (5, 6))
    out = con_humo(nuevo, base, np.zeros_like(nuevo), radio_px=3)
    assert out.tolist() == nuevo.tolist()


def test_con_humo_sin_fuego():
    vacio = np.zeros((4, 4), bool)
    assert not con_humo(vacio, vacio, vacio, radio_px=1).any()


def test_con_humo_en_la_escena():
    nuevo = _mascara((1, 1), (1, 2), (8, 8), (8, 9))
    base = _mascara((8, 8))
    assert con_humo(nuevo, base, _mascara((5, 0)), radio_px=None).tolist() == nuevo.tolist()
    assert (
        con_humo(nuevo, base, np.zeros_like(nuevo), radio_px=None).tolist()
        == _mascara((8, 8), (8, 9)).tolist()
    )
