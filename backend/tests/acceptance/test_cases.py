"""Las ayudas de la aceptación, sin data/external/: van en las pruebas rápidas."""

import json
import math
from dataclasses import replace

import numpy as np
import pytest

from tests.acceptance import cases
from tests.helpers import make_scene
from wildfire.core.detectors import LEVEL_CODES, Detection
from wildfire.core.measures import measure
from wildfire.core.models import Layer


def test_una_linea_base_no_se_guarda_sin_medir(tmp_path):
    baselines = cases.Baselines(tmp_path / "f1.json")

    with pytest.raises(ValueError, match="iou"):
        baselines.save("caso", {"iou": None, "area_err_pct": 1.0})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="iou"):
        baselines.save("caso", {"iou": math.nan, "area_err_pct": 1.0})

    assert not baselines.path.exists()


def test_una_linea_base_se_redondea_y_conserva_las_demas_metricas(tmp_path):
    baselines = cases.Baselines(tmp_path / "f1.json")

    baselines.save("caso", {"area_err_pct": 5.123456})
    baselines.save("caso", {"iou": 0.710649})

    assert json.loads(baselines.path.read_text(encoding="utf-8")) == {
        "caso": {"area_err_pct": 5.1235, "iou": 0.7106}
    }
    assert baselines.get("caso", "iou") == 0.7106


def test_sin_linea_base_la_prueba_falla_con_el_comando_que_la_mide(tmp_path):
    with pytest.raises(pytest.fail.Exception, match="WILDFIRE_UPDATE_BASELINES=1"):
        cases.Baselines(tmp_path / "f1.json").get("caso", "iou")


def test_una_linea_base_congelada_no_se_guarda_ni_manda_a_medirla(tmp_path):
    baselines = cases.Baselines(tmp_path / "f0.json", frozen=True)

    with pytest.raises(ValueError, match="congelada"):
        baselines.save("caso", {"iou": 0.7})
    with pytest.raises(pytest.fail.Exception, match="congelada") as failure:
        baselines.get("caso", "iou")

    assert "WILDFIRE_UPDATE_BASELINES" not in str(failure.value)
    assert not baselines.path.exists()


@pytest.mark.parametrize(
    ("measured", "worse"),
    [
        ({"iou": 0.701}, None),
        ({"iou": 0.699}, "IoU"),  # baja más de 0,01
        ({"area_err_pct": -7.0}, None),
        ({"area_err_pct": 7.1}, "error de área"),  # empeora más de 1 punto, en valor absoluto
        ({"area_ha": 110.0}, None),
        ({"area_ha": 126.0}, "control"),  # crece más que 25 ha, el mínimo, y que un 10 %
        ({"area_ha": 1100.0}, None),
        ({"area_ha": 1101.0}, "control"),  # crece más de un 10 %
        ({"burned_ha": 5000.0}, None),  # la huella de lo medido no tiene regla: puede cambiar con el detector
    ],
)
def test_las_reglas_de_regresion_de_f0(tmp_path, measured, worse):
    baselines = cases.Baselines(tmp_path / "f1.json")
    baselines.save("caso", {"iou": 0.71, "area_err_pct": -6.0, "burned_ha": 1000.0})
    baselines.save("pequeño", {"area_ha": 100.0})
    baselines.save("grande", {"area_ha": 1000.0})
    key = "caso" if "area_ha" not in measured else "pequeño" if measured["area_ha"] < 500 else "grande"

    if worse is None:
        baselines.check(key, measured)
    else:
        with pytest.raises(AssertionError, match=worse):
            baselines.check(key, measured)


def detection() -> Detection:
    """Un nivel alto y uno posible partido en dos zonas: sin motivos y con `gap_filled`."""
    level = np.zeros((8, 10), np.uint8)
    level[1:4, 1:5] = LEVEL_CODES["high"]
    level[4:7, 1:9] = LEVEL_CODES["nominal"]
    gap = np.zeros(level.shape, bool)
    gap[5:7, 6:9] = True
    return Detection(mask=level > 0, level=level, method="prueba", reason_masks={"gap_filled": gap})


def measured_layer(d: Detection) -> Layer:
    m = measure(d, make_scene({"B12": np.zeros(d.mask.shape, np.float32)}))
    return Layer(id="burned_area-prueba", kind="burned_area", detector="prueba", method="", status="ok",
                 reason=None, contours=m.contours, measures=m.measures, warnings=[])  # fmt: skip


def test_los_contornos_de_una_deteccion_la_reproducen_zona_a_zona():
    d = detection()
    assert len(measured_layer(d).contours.pixel.features) == 3  # type: ignore[union-attr]
    assert cases.contour_mismatch(measured_layer(d), d) == 0


def test_el_recuento_ve_un_pixel_con_otro_motivo_y_uno_sin_dibujar():
    d = detection()
    layer = measured_layer(d)
    moved = d.reason_masks["gap_filled"].copy()
    moved[6, 8] = False  # el píxel sigue detectado, pero sin el motivo
    assert cases.contour_mismatch(layer, replace(d, reason_masks={"gap_filled": moved})) == 2

    grown_mask, grown_level = d.mask.copy(), d.level.copy()
    grown_mask[0, 0], grown_level[0, 0] = True, LEVEL_CODES["low"]  # detectado y sin zona que lo dibuje
    assert cases.contour_mismatch(layer, replace(d, mask=grown_mask, level=grown_level)) == 1
