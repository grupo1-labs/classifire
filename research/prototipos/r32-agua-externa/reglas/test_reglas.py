"""R32, reglas: ganchos_quitar_rapido da la misma máscara que arnes.ganchos_quitar_en_zona.

Uso, desde backend/: uv run pytest -q ../research/prototipos/r32-agua-externa/reglas/test_reglas.py
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import candidatas as C  # noqa: E402


@pytest.mark.parametrize("esc", [10.0, 20.0, 60.0])
@pytest.mark.parametrize("margen", [0.0, 60.0])
@pytest.mark.parametrize("con_fuego", [True, False])
def test_igual_que_el_arnes(esc, margen, con_fuego):
    rng = np.random.default_rng(int(esc + margen) + con_fuego)
    forma = (300, 420)
    zona = np.zeros(forma, bool)
    zona[50:140, 60:200] = True
    zona[200:260, 300:400] = rng.random((60, 100)) > 0.3
    fuego = np.zeros(forma, bool)
    if con_fuego:
        fuego[120:125, 190:196] = True
        fuego[280:290, 10:20] = True
    caso = SimpleNamespace(forma=forma)
    b = {"scale_m": esc, "fire": fuego}
    q = np.zeros(forma, bool)
    a = C.arnes.ganchos_quitar_en_zona(zona, caso, margen_m=margen, lejos_fuego_m=500.0)
    r = C.ganchos_quitar_rapido(zona, caso, margen_m=margen, lejos_fuego_m=500.0)
    assert np.array_equal(a["quitar_pixel"](b, q), r["quitar_pixel"](b, q))
    assert np.array_equal(a["no_cerrar"](b), r["no_cerrar"](b))
