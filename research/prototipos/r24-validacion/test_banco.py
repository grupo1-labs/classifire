"""Pruebas del banco de R24: la copia de la cadena da lo mismo que F1 y los adaptadores respetan lo que prometen
(las reglas que quitan no añaden; R23 no quita; lo quitado deja el nivel a 0).

    cd backend && uv run pytest ../research/prototipos/r24-validacion/test_banco.py -q
"""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banco

from wildfire.inputs import InputFile, load

CASO_PNG = banco.REPO / "data/external/r22-trampas/casos/buendia/png-lineal"


def _caso(carpeta, escala):
    if not carpeta.exists():
        pytest.skip(f"falta {carpeta} (data/external)")
    archivos = [next(carpeta.glob("true_color.*")), next(carpeta.glob("swir.*"))]
    scene = load([InputFile(p.name, p.read_bytes()) for p in archivos], escala)
    return banco.analizar(scene)[0]


@pytest.fixture(scope="module", params=[(CASO_PNG, 20.0), (CASO_PNG, None)])
def caso(request):
    return _caso(*request.param)


def test_la_cadena_copiada_es_la_de_f1(caso):
    assert banco.comprobar_cadena(caso)


def test_las_que_quitan_no_anaden_y_r23_no_quita(caso):
    b = caso.base.mask
    for nombre, e in banco.variantes(caso).items():
        if "R23" in nombre.split("+"):
            if nombre == "R23":
                assert not (b & ~e.mask).any()
        else:
            assert not (e.mask & ~b).any(), nombre
        assert not (e.level[~e.mask]).any(), nombre  # sin marca, sin nivel


def test_quitar_pone_el_nivel_a_cero():
    m = np.array([[True, True, False]])
    e = banco._quitar(banco.Estado(m, np.array([[3, 2, 0]], np.uint8)), np.array([[False, True, True]]))
    assert e.mask.tolist() == [[True, False, False]]
    assert e.level.tolist() == [[3, 0, 0]]
