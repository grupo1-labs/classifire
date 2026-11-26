"""Pruebas del banco de R27 (adaptado del de R24): la copia de la cadena da lo mismo que F1, las reglas que quitan
no añaden, R23 no quita, lo quitado deja el nivel a 0 y el adaptador de R25 da lo mismo que su `trozos_claros`.

    cd backend && uv run --with pytest pytest ../research/prototipos/r27-reglas-madrid/test_banco.py -q
"""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banco

from wildfire.inputs import InputFile, load

CASO = banco.REPO / "data/external/r25-madrid/valmojado-2025/casos/2025-07-21/png-lineal"


@pytest.fixture(scope="module", params=[20.0, None])
def caso(request):
    if not CASO.exists():
        pytest.skip(f"falta {CASO} (data/external)")
    scene = load(
        [InputFile(p.name, p.read_bytes()) for p in (CASO / "true_color.png", CASO / "swir.png")],
        request.param,
    )
    dets = banco.detectar(scene)
    return banco.analizar(scene, dets), dets


def test_la_cadena_copiada_es_la_de_f1(caso):
    assert banco.comprobar_cadena(caso[0])


def test_las_que_quitan_no_anaden_y_r23_no_quita(caso):
    c = caso[0]
    b = c.base.mask
    for nombre, e in banco.variantes(c).items():
        if nombre == "R23":
            assert not (b & ~e.mask).any()
        elif "R23" not in nombre.split("+"):
            assert not (e.mask & ~b).any(), nombre
        assert not e.level[~e.mask].any(), nombre  # sin marca, sin nivel


def test_r25_es_la_de_su_sesion(caso):
    c, dets = caso
    assert (banco.regla_r25(c, c.base).mask == banco.r25.trozos_claros(c.scene, dets)).all()


def test_quitar_pone_el_nivel_a_cero():
    m = np.array([[True, True, False]])
    e = banco._quitar(banco.Estado(m, np.array([[3, 2, 0]], np.uint8)), np.array([[False, True, True]]))
    assert e.mask.tolist() == [[True, False, False]]
    assert e.level.tolist() == [[3, 0, 0]]
