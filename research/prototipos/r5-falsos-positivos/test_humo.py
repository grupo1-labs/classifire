"""R15: las primitivas que consume R06 también deben admitir recortes y bordes."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import humo


@pytest.mark.parametrize("df,dc", [(8, 0), (-8, 0), (0, 8), (0, -8)])
def test_desplazamiento_fuera_de_imagen_es_vacio(df, dc):
    # R15-R05-H5: una altura de pluma puede proyectar la sombra fuera de un recorte pequeño.
    assert not humo.desplazar(np.ones((5, 5), bool), df, dc).any()


def test_sombra_conserva_la_ultima_fila_del_recorte():
    # R15-R05-H5: recortar a múltiplos del paso borraba las nubes del borde inferior.
    nube = np.zeros((5, 8), bool)
    nube[4, 4] = True
    sombra = humo.zona_sombra(nube, 90, 45, 20, alturas_m=(80, 80), paso_m=80)
    assert sombra[4, 0]


@pytest.mark.parametrize("valor", [.2, 0.])
def test_recta_despejada_admite_reflectancia_constante(valor):
    # R15-R05-H6: cuantiles repetidos dejaban tramos vacíos y polyfit fallaba.
    bandas = {"B04": np.full((8, 8), valor), "B02": np.full((8, 8), .1)}
    a, m = humo.recta_despejada(bandas, np.ones((8, 8), bool))
    assert a + m * valor == pytest.approx(.1)


def test_recta_despejada_ignora_no_finitos():
    # R15-R05-H6: un NaN válido no debe contaminar todos los cuantiles de la recta.
    x = np.linspace(.1, .8, 1600).reshape(40, 40)
    y = .02 + .5 * x
    x[0, 0] = np.nan
    a, m = humo.recta_despejada({"B04": x, "B02": y}, np.ones_like(x, bool), paso=1)
    assert np.isfinite([a, m]).all()


def test_recta_sin_datos_no_inventa_una_referencia():
    # R15-R05-H6: sin muestra no se puede afirmar que existe una recta despejada.
    x = np.zeros((8, 8))
    a, m = humo.recta_despejada({"B04": x, "B02": x}, x.astype(bool))
    assert not np.isfinite(a + m)
