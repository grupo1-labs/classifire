"""Detector de referencia de área quemada (NBR) con escenas sintéticas diminutas."""

import numpy as np

from tests.helpers import make_scene
from wildfire.core.detectors import LEVEL_CODES, REGISTRY, NotApplicable, check_requirements
from wildfire.core.detectors.nbr import NbrBurnedArea


def nbr_scene(nbr: np.ndarray, valid: np.ndarray | None = None):
    """Escena con B8A = 0,3 y B12 tal que (B8A − B12) / (B8A + B12) = nbr."""
    b8a = np.full(nbr.shape, 0.3)
    b12 = b8a * (1 - nbr) / (1 + nbr)
    return make_scene({"B8A": b8a, "B12": b12}, valid=valid)


def test_el_nbr_bajo_se_marca_con_el_nivel_de_su_tramo():
    nbr = np.array([[-0.5, -0.3, -0.2, -0.05, 0.4]])
    detection = NbrBurnedArea().detect(nbr_scene(nbr))
    assert not isinstance(detection, NotApplicable)
    assert detection.mask.tolist() == [[True, True, True, False, False]]
    high, nominal = LEVEL_CODES["high"], LEVEL_CODES["nominal"]
    assert detection.level.tolist() == [[high, high, nominal, 0, 0]]


def test_solo_se_marcan_los_pixeles_validos():
    nbr = np.array([[-0.5, -0.5]])
    detection = NbrBurnedArea().detect(nbr_scene(nbr, valid=np.array([[True, False]])))
    assert not isinstance(detection, NotApplicable)
    assert detection.mask.tolist() == [[True, False]]


def test_sin_reflectancia_no_divide_por_cero():
    scene = make_scene({"B8A": np.zeros((1, 2)), "B12": np.zeros((1, 2))})
    detection = NbrBurnedArea().detect(scene)
    assert not isinstance(detection, NotApplicable)
    assert not detection.mask.any()


def test_sin_b12_no_aplica():
    scene = make_scene({"B8A": np.zeros((2, 2))})
    result = check_requirements(NbrBurnedArea(), scene)
    assert isinstance(result, NotApplicable) and "B12" in result.reason


def test_dice_que_es_una_linea_base():
    detection = NbrBurnedArea().detect(nbr_scene(np.array([[-0.5]])))
    assert not isinstance(detection, NotApplicable)
    assert "línea base" in detection.method.lower()
    assert any("optimista" in w for w in detection.warnings)


def test_el_detector_de_referencia_queda_fuera_del_registro():
    # El registro tiene sus tres detectores; el de referencia se conserva para la línea base.
    assert not any(isinstance(d, NbrBurnedArea) for d in REGISTRY)
