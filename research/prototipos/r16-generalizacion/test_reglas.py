"""Pruebas de las reglas de R16. Desde backend/: uv run pytest ../research/prototipos/r16-generalizacion/test_reglas.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from reglas import trozos_pequenos_posibles  # noqa: E402
from wildfire.core.detectors.base import LEVEL_CODES  # noqa: E402

H, N = LEVEL_CODES["high"], LEVEL_CODES["nominal"]


def test_quita_el_trozo_pequeno_posible_y_conserva_el_grande():
    mask = np.zeros((40, 40), bool)
    mask[1:3, 1:3] = True  # 4 px = 0,16 ha a 20 m
    mask[10:20, 10:20] = True  # 100 px = 4 ha
    level = np.where(mask, N, 0)
    q = trozos_pequenos_posibles(mask, level, 20.0)
    assert q[1:3, 1:3].all() and not q[10:20, 10:20].any()


def test_conserva_el_trozo_pequeno_con_un_pixel_probable():
    mask = np.zeros((10, 10), bool)
    mask[1:3, 1:3] = True
    level = np.where(mask, N, 0)
    level[1, 1] = H
    assert not trozos_pequenos_posibles(mask, level, 20.0).any()


def test_la_escala_cambia_el_umbral():
    mask = np.zeros((10, 10), bool)
    mask[1:3, 1:3] = True  # 4 px: 0,16 ha a 20 m, 1,44 ha a 60 m
    level = np.where(mask, N, 0)
    assert trozos_pequenos_posibles(mask, level, 20.0).any()
    assert not trozos_pequenos_posibles(mask, level, 60.0).any()


def test_trozos_en_diagonal_son_uno():
    mask = np.eye(30, dtype=bool)  # 30 px en diagonal = 1,2 ha a 20 m: un solo trozo (8-conexo)
    level = np.where(mask, N, 0)
    assert not trozos_pequenos_posibles(mask, level, 20.0).any()


def test_sin_deteccion():
    assert not trozos_pequenos_posibles(np.zeros((5, 5), bool), np.zeros((5, 5), int), 20.0).any()


from reglas import parcelas_rectas, relleno_rectangulo  # noqa: E402


def test_un_rectangulo_lleno_rellena_uno():
    r, c = np.nonzero(np.ones((10, 30), bool))
    assert abs(relleno_rectangulo(r, c) - 1.0) < 1e-6


def test_un_rectangulo_girado_rellena_casi_uno():
    yy, xx = np.mgrid[0:80, 0:80]
    u, v = (xx - 40) * 0.8 + (yy - 40) * 0.6, -(xx - 40) * 0.6 + (yy - 40) * 0.8  # 37°
    r, c = np.nonzero((abs(u) < 25) & (abs(v) < 8))
    assert relleno_rectangulo(r, c) > 0.9


def test_quita_la_parcela_y_conserva_la_mancha_irregular():
    mask = np.zeros((120, 120), bool)
    mask[5:25, 5:45] = True  # parcela de 800 px = 32 ha
    yy, xx = np.mgrid[0:120, 0:120]
    mancha = (xx - 80) ** 2 / 400 + (yy - 80) ** 2 / 100 < 1
    mask |= mancha  # una elipse: rellena π/4 de su rectángulo
    level = np.where(mask, N, 0)
    q = parcelas_rectas(mask, level, 20.0)
    assert q[5:25, 5:45].all() and not q[mancha].any()


def test_conserva_la_parcela_con_un_pixel_probable_y_la_pequena():
    mask = np.zeros((40, 40), bool)
    mask[1:21, 1:21] = True  # 16 ha
    mask[30:33, 30:33] = True  # 0,36 ha
    level = np.where(mask, N, 0)
    level[5, 5] = H
    assert not parcelas_rectas(mask, level, 20.0).any()


from reglas import trozos_sin_probable  # noqa: E402


def test_sin_probable_quita_el_trozo_grande_posible_y_conserva_el_que_tiene_semilla():
    mask = np.zeros((60, 60), bool)
    mask[0:30, 0:30] = True  # 900 px = 36 ha, todo posible
    mask[40:60, 40:60] = True  # con un solo píxel probable
    level = np.where(mask, N, 0)
    level[50, 50] = H
    q = trozos_sin_probable(mask, level)
    assert q[0:30, 0:30].all() and not q[40:60, 40:60].any()


from reglas import trozos_lejos_de_probable  # noqa: E402


def test_lejos_de_probable_conserva_lo_posible_cercano_y_quita_lo_lejano():
    mask = np.zeros((100, 100), bool)
    mask[0:10, 0:10] = True  # núcleo con probable
    mask[0:10, 15:25] = True  # posible a 5 px = 100 m del núcleo: se queda
    mask[80:100, 80:100] = True  # posible a más de 1 km: se va
    level = np.where(mask, N, 0)
    level[0:10, 0:10] = H
    q = trozos_lejos_de_probable(mask, level, 20.0, lejos_m=500)
    assert not q[0:10, 15:25].any() and q[80:100, 80:100].all() and not q[0:10, 0:10].any()


def test_lejos_de_probable_sin_ningun_probable_quita_todo_lo_posible():
    mask = np.zeros((20, 20), bool)
    mask[2:8, 2:8] = True
    assert trozos_lejos_de_probable(mask, np.where(mask, N, 0), 20.0).all() == False  # noqa: E712
    assert trozos_lejos_de_probable(mask, np.where(mask, N, 0), 20.0)[2:8, 2:8].all()
