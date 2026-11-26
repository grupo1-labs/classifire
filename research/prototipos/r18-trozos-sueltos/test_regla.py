"""Pruebas de la regla de R18 (`regla.py`), sin datos.

    cd backend && uv run --with pytest pytest ../research/prototipos/r18-trozos-sueltos/test_regla.py
"""

import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parent))
from regla import POSIBLE, PROBABLE, quitar_sueltos, sueltos, trozos


def escena():
    """Un trozo grande con «probable», uno pequeño todo «posible» lejos, otro igual junto al fuego y uno
    pequeño con un píxel «probable». A 20 m, 1 ha son 25 px."""
    mask = np.zeros((60, 60), bool)
    level = np.zeros(mask.shape, np.uint8)
    fire = np.zeros(mask.shape, bool)
    mask[2:20, 2:20] = True  # 324 px
    level[2:20, 2:20] = POSIBLE
    level[5:10, 5:10] = PROBABLE
    mask[40:43, 40:43] = True  # 9 px, todo posible, suelto
    level[40:43, 40:43] = POSIBLE
    mask[40:43, 5:8] = True  # 9 px, todo posible, con fuego al lado
    level[40:43, 5:8] = POSIBLE
    fire[43, 6] = True
    mask[25:28, 50:53] = True  # 9 px, con un probable
    level[25:28, 50:53] = POSIBLE
    level[26, 51] = PROBABLE
    return mask, level, fire


def test_tabla_por_trozo():
    mask, level, fire = escena()
    t = trozos(mask, level, fire)
    assert t.n == 4
    assert sorted(t.px.tolist()) == [9, 9, 9, 324]
    assert t.toca_fuego.sum() == 1
    assert (t.todo_posible).sum() == 2
    assert t.dist_mayor_px[np.argmax(t.px)] == 0
    assert (t.dist_probable_px[t.probables > 0] == 0).all()


def test_quita_solo_el_suelto_todo_posible_sin_fuego():
    mask, level, fire = escena()
    r = quitar_sueltos(mask, level, fire, 20.0, min_ha=1.0)
    assert r.quitado.sum() == 9 and r.quitado[41, 41]
    assert not r.mask[41, 41] and r.mask[41, 6] and r.mask[26, 51]
    assert r.level[41, 41] == 0
    assert (r.trozos_antes, r.trozos_despues) == (4, 3)


def test_umbral_en_hectareas_con_la_escala():
    mask, level, fire = escena()
    # 9 px a 20 m son 0,36 ha: con 0,25 ha no sale; a 60 m son 3,24 ha: con 1 ha tampoco
    assert quitar_sueltos(mask, level, fire, 20.0, min_ha=0.25).quitado.sum() == 0
    assert quitar_sueltos(mask, level, fire, 60.0, min_ha=1.0).quitado.sum() == 0


def lejano(mask, level, filas=slice(45, 60), cols=slice(45, 60)):
    """Añade un trozo grande (225 px, 9 ha a 20 m) todo «posible»."""
    mask, level = mask.copy(), level.copy()
    mask[filas, cols] = True
    level[filas, cols] = POSIBLE
    return mask, level


def test_lejos_de_todo_probable_sale_aunque_sea_grande():
    mask, level, fire = escena()
    mask, level = lejano(mask, level)  # a 18 px (360 m) del trozo con un «probable» de (26, 51)
    r = quitar_sueltos(mask, level, fire, 20.0, min_ha=1.0, lejos_m=300)
    assert r.quitado[50, 50]
    r = quitar_sueltos(mask, level, fire, 20.0, min_ha=1.0, lejos_m=400)
    assert not r.quitado[50, 50] and r.quitado[41, 41]
    r = quitar_sueltos(mask, level, fire, 20.0, min_ha=1.0, lejos_m=np.inf)
    assert not r.quitado[50, 50]


def test_sin_ningun_probable_la_parte_de_lejos_no_actua():
    mask, level, fire = escena()
    mask, level = lejano(mask, level)
    level[level == PROBABLE] = POSIBLE
    r = quitar_sueltos(mask, level, fire, 20.0, min_ha=1.0, lejos_m=10)
    assert not r.quitado[50, 50] and not r.quitado[10, 10]  # los grandes se quedan
    assert r.quitado[41, 41] and r.quitado[26, 51]  # los pequeños sin fuego salen


def test_la_version_rapida_coincide_con_la_tabla():
    rng = np.random.default_rng(18)
    for _ in range(20):
        mask = ndi.binary_opening(rng.random((80, 90)) < 0.45)
        level = np.where(mask, np.where(rng.random(mask.shape) < 0.03, PROBABLE, POSIBLE), 0).astype(np.uint8)
        fire = mask & (rng.random(mask.shape) < 0.002)
        for escala, min_ha, lejos in ((20.0, 1.0, 300.0), (60.0, 1.0, 1000.0), (20.0, 0.1, 100.0)):
            esperado = sueltos(trozos(mask, level, fire), escala, min_ha, lejos)
            t = trozos(mask, level, fire)
            quitado = np.isin(t.etiquetas, np.flatnonzero(esperado) + 1)
            r = quitar_sueltos(mask, level, fire, escala, min_ha=min_ha, lejos_m=lejos)
            assert (r.quitado == quitado).all()


def test_atenuar_no_borra_y_no_toca_las_entradas():
    mask, level, fire = escena()
    m0, l0 = mask.copy(), level.copy()
    r = quitar_sueltos(mask, level, fire, 20.0, atenuar=True)
    assert (r.mask == mask).all() and (r.level == level).all()
    assert r.quitado.sum() == 9 and r.trozos_despues == 3
    assert (mask == m0).all() and (level == l0).all()


def test_vacio():
    z = np.zeros((5, 5), bool)
    r = quitar_sueltos(z, np.zeros((5, 5), np.uint8), z, 20.0)
    assert r.trozos_antes == 0 and not r.quitado.any()
