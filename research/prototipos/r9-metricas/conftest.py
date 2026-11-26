"""Fixture que carga la implementación del entregable para cada prueba."""

import pytest

from reference import load_reference


@pytest.fixture
def ref():
    return load_reference()
