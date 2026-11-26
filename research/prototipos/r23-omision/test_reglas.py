"""Pruebas de las reglas de R23 con imágenes sintéticas (sin datos).

uv run --project backend python -m pytest research/prototipos/r23-omision/test_reglas.py -q
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from reglas import borde_subpixel, crecer_bajo_humo, histeresis_fuera, px


def escena(n=20):
    """Un cuadrado quemado (NBR −0,4) con un halo de poca severidad (NBR −0,07) de 2 px y, lejos, pasto (−0,07)."""
    nbr = np.full((n, n), 0.3, np.float32)
    nbr[4:16, 4:10] = -0.07  # halo, a la izquierda
    nbr[4:16, 6:14] = -0.4  # núcleo
    nbr[0:3, 17:20] = -0.07  # pasto seco suelto, lejos
    quemado = nbr < -0.1
    suma = np.full((n, n), 0.4, np.float32)
    return quemado, nbr, suma, np.ones((n, n), bool)


def test_px_redondea_y_nunca_baja_de_1():
    assert px(40, 20) == 2 and px(40, 60) == 1 and px(10, 60) == 1


def test_histeresis_crece_solo_junto_a_lo_marcado_y_hasta_max_px():
    q, nbr, suma, dom = escena()
    out = histeresis_fuera(q, nbr, suma, dom, umbral=-0.05, max_px=1)
    assert out[4:16, 5].all() and not out[4:16, 4].any()  # un paso
    out = histeresis_fuera(q, nbr, suma, dom, umbral=-0.05, max_px=2)
    assert out[4:16, 4].all()
    assert not out[0:3, 17:20].any()  # el pasto suelto no se toca
    assert (out >= q).all()  # nunca quita


def test_histeresis_sin_limite_y_con_suma_baja():
    q, nbr, suma, dom = escena()
    suma[4:16, 4] = 0.05  # agua u sombra: el NBR no vale
    out = histeresis_fuera(q, nbr, suma, dom, umbral=-0.05, max_px=0)
    assert out[4:16, 5].all() and not out[4:16, 4].any()


def test_humo_solo_bajo_el_humo_y_conectado_al_fuego():
    q, nbr, suma, dom = escena()
    q[:] = False
    fuego = np.zeros_like(q)
    fuego[10, 10] = True
    humo = np.zeros_like(q)
    humo[:, 8:] = True
    out = crecer_bajo_humo(q, nbr, suma, dom, humo, fuego, umbral=0.0)
    assert out[4:16, 8:14].all() and not out[:, :8].any()
    assert not out[0:3, 17:20].any()  # bajo el humo pero sin conexión
    assert not crecer_bajo_humo(q, nbr, suma, dom, humo, np.zeros_like(q)).any()


def test_borde_subpixel_marca_el_mixto_que_pasa_de_la_mitad():
    n = 30
    nbr = np.full((n, n), 0.3, np.float32)
    nbr[:, :15] = -0.4
    nbr[:, 15] = -0.1  # mixto: (0,3+0,1)/(0,3+0,4) = 0,57 ≥ 0,5
    nbr[:, 16] = 0.1  # (0,3−0,1)/0,7 = 0,29 < 0,5
    q = nbr < -0.2
    suma, dom = np.full((n, n), 0.4, np.float32), np.ones((n, n), bool)
    out = borde_subpixel(q, nbr, suma, dom, radio_px=3)
    assert out[:, 15].all() and not out[:, 16].any() and (out >= q).all()


def test_borde_subpixel_quita_el_de_dentro_que_no_llega():
    n = 30
    nbr = np.full((n, n), 0.3, np.float32)
    nbr[:, :14] = -0.4
    nbr[:, 14] = 0.05  # dentro de la máscara pero con fracción 0,36
    q = np.zeros((n, n), bool)
    q[:, :15] = True
    suma, dom = np.full((n, n), 0.4, np.float32), np.ones((n, n), bool)
    assert borde_subpixel(q, nbr, suma, dom, quitar=False)[:, 14].all()
    assert not borde_subpixel(q, nbr, suma, dom, quitar=True)[:, 14].any()


def test_rellenar_huecos_solo_los_pequenos_y_cerrados():
    from reglas import rellenar_huecos
    q = np.zeros((20, 20), bool)
    q[2:10, 2:10] = True
    q[4, 4] = False  # hueco de 1 px
    q[5:8, 6:9] = False  # hueco de 9 px
    q[12:20, 12:18] = True
    q[14:20, 14:16] = False  # abierto por abajo: no es hueco
    dom = np.ones_like(q)
    out = rellenar_huecos(q, dom, max_px=1)
    assert out[4, 4] and not out[5:8, 6:9].any()
    assert rellenar_huecos(q, dom, max_px=9)[5:8, 6:9].all()
    assert not rellenar_huecos(q, dom, max_px=100)[14:20, 14:16].any()
    dom[4, 4] = False
    assert not rellenar_huecos(q, dom, max_px=1)[4, 4]


def test_en_trozos_grandes_no_hace_crecer_los_pequenos():
    from reglas import en_trozos_grandes
    q, nbr, suma, dom = escena()
    q[18, 18] = True  # trozo de 1 px junto al pasto suelto
    nbr[17:20, 15:20] = -0.07
    out = en_trozos_grandes(q, 10, histeresis_fuera, nbr, suma, dom, -0.05, 2)
    assert out[4:16, 4].all()  # el grande crece
    assert out[18, 18] and not out[17, 17]  # el pequeño se queda como estaba
    assert (en_trozos_grandes(q, 10_000, histeresis_fuera, nbr, suma, dom) == q).all()


def test_contraste_local_ve_el_bosque_poco_quemado_y_no_el_pasto():
    from reglas import contraste_local
    n = 90
    nbr = np.full((n, n), 0.5, np.float32)  # bosque
    nbr[:, 70:] = 0.05  # pasto seco, con su fondo bajo
    nbr[20:40, 5:20] = -0.4  # quemado
    nbr[20:40, 20:30] = 0.25  # bosque poco quemado junto al quemado: cae 0,25 frente al fondo
    nbr[20:40, 30:40] = 0.5
    q = nbr < -0.1
    suma, dom = np.full((n, n), 0.4, np.float32), np.ones((n, n), bool)
    out = contraste_local(q, nbr, suma, dom, radio_px=20, delta=0.15, anillo_px=12)
    assert out[20:40, 20:30].all()
    assert not out[:, 70:].any() and not out[20:40, 31:40].any()


def test_recuperar_borde_solo_en_trozos_grandes_y_con_la_escala():
    from reglas import recuperar_borde
    n = 120
    nbr = np.full((n, n), 0.3, np.float32)
    nbr[10:110, 10:60] = -0.4  # 5000 px: 200 ha a 20 m/px
    nbr[10:110, 60] = -0.1  # mixto del trozo grande
    nbr[5:7, 100:102] = -0.4  # trozo pequeño
    nbr[5:7, 102] = -0.1  # su mixto
    q = nbr < -0.2
    suma, dom = np.full((n, n), 0.4, np.float32), np.ones((n, n), bool)
    out = recuperar_borde(q, nbr, suma, dom, 20.0)
    assert out[10:110, 60].all() and not out[5:7, 102].any()
    assert (out >= q).all() and not out[10:110, 61].any()
    # A 60 m/px el trozo de 5000 px son 1800 ha: también crece; el radio de 100 m pasa a 2 px
    assert recuperar_borde(q, nbr, suma, dom, 60.0)[10:110, 60].all()
    # Sin trozos grandes no cambia nada
    assert (recuperar_borde(q & (np.arange(n)[None, :] > 90), nbr, suma, dom, 20.0)
            == (q & (np.arange(n)[None, :] > 90))).all()


def test_recuperar_borde_con_caja_da_lo_mismo_que_sin_ella():
    from reglas import (
        BORDE_FRACCION,
        BORDE_RADIO_M,
        BORDE_TROZO_MIN_HA,
        borde_subpixel,
        en_trozos_grandes,
        recuperar_borde,
    )
    rng = np.random.default_rng(0)
    n = 300
    nbr = (0.3 + 0.1 * rng.standard_normal((n, n))).astype(np.float32)
    nbr[100:220, 40:200] -= 0.6 + 0.2 * rng.random((120, 160)).astype(np.float32)  # un incendio de borde ruidoso
    nbr[5:9, 280:284] = -0.5  # un trozo pequeño en la esquina
    q = nbr < -0.1
    suma, dom = np.full((n, n), 0.4, np.float32), np.ones((n, n), bool)
    entera = en_trozos_grandes(q, round(BORDE_TROZO_MIN_HA * 1e4 / 400), borde_subpixel, nbr, suma, dom,
                               px(BORDE_RADIO_M, 20), 1, False, BORDE_FRACCION)
    assert (entera == recuperar_borde(q, nbr, suma, dom, 20.0)).all()
    assert (entera & ~q).any()
