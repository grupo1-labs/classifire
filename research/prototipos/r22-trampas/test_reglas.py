"""Pruebas de las reglas de R22 con escenas sintéticas.

Uso (desde backend/): uv run pytest ../research/prototipos/r22-trampas/test_reglas.py -q
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reglas  # noqa: E402

CARBON = dict(B02=0.04, B03=0.05, B04=0.06, B8A=0.10, B12=0.20)  # cicatriz fresca: oscura en rojo y NIR
SUELO = dict(B02=0.10, B03=0.14, B04=0.18, B8A=0.22, B12=0.27)  # suelo claro o tejado: NBR −0,1, sin carbón
PASTO = dict(B02=0.05, B03=0.08, B04=0.10, B8A=0.30, B12=0.20)  # fondo sin marcar


def escena(*trozos, forma=(40, 40)):
    """Bandas de fondo PASTO con cada trozo (sl, firma) pintado encima, y la máscara de lo quemado = los trozos."""
    bandas = {k: np.full(forma, v, np.float32) for k, v in PASTO.items()}
    quemado = np.zeros(forma, bool)
    for sl, firma in trozos:
        for k, v in firma.items():
            bandas[k][sl] = v
        quemado[sl] = True
    return bandas, np.ones(forma, bool), quemado


A = (slice(2, 12), slice(2, 12))
B = (slice(20, 30), slice(20, 30))


def test_quita_el_suelo_y_deja_la_cicatriz():
    bandas, valido, quemado = escena((A, CARBON), (B, SUELO))
    fuego = np.zeros_like(quemado)
    f2, q2 = reglas.trozo_sin_carbon(bandas, valido, 20.0, fuego, quemado)
    assert q2[A].all() and not q2[B].any()
    assert not f2.any()


def test_basta_una_decima_parte_con_carbon():
    bandas, valido, quemado = escena((A, SUELO))
    # el 12 % del trozo con carbón (12 de 100 px) lo salva: el cuantil 0,9 cae en él
    for k, v in CARBON.items():
        bandas[k][2:4, 2:8] = v
    _, q2 = reglas.trozo_sin_carbon(bandas, valido, 20.0, np.zeros_like(quemado), quemado)
    assert q2[A].all()


def test_respeta_el_trozo_con_fuego():
    bandas, valido, quemado = escena((B, SUELO))
    fuego = np.zeros_like(quemado)
    fuego[25, 25] = True
    f2, q2 = reglas.trozo_sin_carbon(bandas, valido, 20.0, fuego, quemado)
    assert q2[B].all() and f2[25, 25]


def test_no_anade_nada_y_no_toca_el_fuego():
    rng = np.random.default_rng(0)
    bandas = {k: rng.uniform(0.01, 0.5, (30, 30)).astype(np.float32) for k in PASTO}
    quemado, fuego = rng.random((30, 30)) < 0.3, rng.random((30, 30)) < 0.02
    for regla in (reglas.trozo_sin_carbon, reglas.trozo_sin_nucleo, reglas.sin_fuego_sin_carbon):
        f2, q2 = regla(bandas, np.ones((30, 30), bool), 20.0, fuego.copy(), quemado.copy())
        assert not (q2 & ~quemado).any()
        assert (f2 == fuego).all()


def test_sin_quemado_no_falla():
    bandas, valido, quemado = escena()
    _, q2 = reglas.trozo_sin_carbon(bandas, valido, 20.0, np.zeros_like(quemado), quemado)
    assert not q2.any()


def test_cuantil_por_trozo():
    lab = np.array([[1, 1, 0, 2], [1, 1, 0, 2]])
    v = np.array([[1.0, 2.0, 9.0, 5.0], [3.0, 4.0, 9.0, 7.0]])
    q = reglas.cuantil_por_trozo(lab, v, 0.9)
    assert q[0] == 0 and q[1] == 4.0 and q[2] == 7.0


def test_sin_fuego_sin_carbon_no_actua_con_fuego():
    bandas, valido, quemado = escena((A, CARBON), (B, SUELO))
    fuego = np.zeros_like(quemado)
    fuego[5, 5] = True
    _, q2 = reglas.sin_fuego_sin_carbon(bandas, valido, 20.0, fuego, quemado)
    assert (q2 == quemado).all()


def test_la_semilla_protege_y_el_crecimiento_no():
    bandas, valido, quemado = escena((A, SUELO), (B, SUELO))
    fuego = np.zeros_like(quemado)
    fuego[5, 5] = True  # en A, con semilla física
    bandas["B12"][5, 5], bandas["B8A"][5, 5] = 0.6, 0.1
    fuego[25, 25] = True  # en B, solo crecimiento: B12 0,27 < 0,35
    _, q2 = reglas.trozo_sin_carbon_semilla(bandas, valido, 20.0, fuego, quemado)
    assert q2[A].all() and not q2[B].any()
    _, q3 = reglas.trozo_sin_carbon_sin_excepcion(bandas, valido, 20.0, fuego, quemado)
    assert not q3.any()


def test_la_semilla_solo_salva_lo_cercano():
    bandas, valido, quemado = escena(((slice(0, 40), slice(0, 40)), SUELO))
    fuego = np.zeros_like(quemado)
    fuego[0, 0] = True
    bandas["B12"][0, 0], bandas["B8A"][0, 0] = 0.6, 0.1
    _, q2 = reglas.trozo_sin_carbon_semilla_cerca(bandas, valido, 20.0, fuego, quemado, radio_m=100.0)
    assert q2[0, 5] and not q2[0, 6] and not q2[39, 39]  # 5 px = 100 m a 20 m/px
