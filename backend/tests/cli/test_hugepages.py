"""El análisis, sin las páginas enormes de numpy.

Con la memoria fragmentada, pedirlas paraba el análisis en la compactación del núcleo: el resultado básico de
Ávila-Madrid pasaba de unos 8 s a 26–47 s. `wildfire` las apaga antes de que se importe numpy, salvo que la
variable ya venga puesta. Cada caso va en un proceso nuevo: en este, numpy ya está importado.
"""

import os
import subprocess
import sys

import pytest

CODE = "import wildfire, numpy._core.multiarray as m; print(m._get_madvise_hugepage())"


def madvise_hugepage(value: str | None) -> str:
    env = {k: v for k, v in os.environ.items() if k != "NUMPY_MADVISE_HUGEPAGE"}
    if value is not None:
        env["NUMPY_MADVISE_HUGEPAGE"] = value
    result = subprocess.run([sys.executable, "-c", CODE], capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


@pytest.mark.skipif(sys.platform != "linux", reason="numpy solo pide páginas enormes en Linux")
def test_sin_la_variable_wildfire_apaga_las_paginas_enormes_de_numpy() -> None:
    assert madvise_hugepage(None) == "False"


def test_si_la_variable_viene_puesta_manda_ella() -> None:
    assert madvise_hugepage("1") == "True"
    assert madvise_hugepage("0") == "False"
