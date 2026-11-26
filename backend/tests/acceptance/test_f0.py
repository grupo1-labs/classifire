"""Aceptación del detector de referencia (lentas): frente a Copernicus EMS y en el control antes del
incendio.

Miden el detector de referencia (`NbrBurnedArea`), que ya no está en el registro: lo analizan dentro de
la prueba, para que `f0.json` siga siendo la línea base del "mejor que el detector de referencia" del
escenario 1. `f0.json` está congelada: estas pruebas comparan con ella y nunca la reescriben. El tiempo del
resultado básico mide el camino del escenario 1 y va en `test_f1.py`.

Se lanzan con `make check-full`. Si faltan los datos, fallan con el comando que los regenera.
"""

import functools
from dataclasses import dataclass

import numpy as np
import pytest

from tests.acceptance import r09_ref
from tests.acceptance.cases import (
    CONTROL,
    F0_BASELINES,
    FIRE,
    SCALE_M,
    Case,
    contour_mismatch,
    layer_mask,
    layer_of,
    require_ems,
)
from wildfire.core.analysis import analyze
from wildfire.core.detectors import Detection, DetectionContext, NbrBurnedArea
from wildfire.core.models import Analysis, ImageRef, Images
from wildfire.core.scene import Scene
from wildfire.core.timing import Stopwatch
from wildfire.inputs import InputFile, load_png_pair

pytestmark = pytest.mark.slow

EMS_PRODUCT = "AOI03_DEL_M0"  # delineación del 24 jul sobre Sentinel-2


class F0Reference(NbrBurnedArea):
    """El detector de referencia con la firma de los del registro: no usa el contexto."""

    def detect(self, scene: Scene, context: DetectionContext | None = None) -> Detection:
        return super().detect(scene)


@dataclass(frozen=True)
class Reference:
    """Un caso analizado solo con el detector de referencia: lo válido de su escena, el análisis y la
    detección, que se pide aparte para comparar con los contornos."""

    valid: np.ndarray
    analysis: Analysis
    detection: Detection


@functools.cache
def reference(case: Case) -> Reference:
    """El caso con la escala que daría un mentor, una vez por sesión: el área frente a EMS y los contornos
    comparten el del 24 jul."""
    case.require()
    true_color, swir = (InputFile(path.name, path.read_bytes()) for path in case.files)
    scene = load_png_pair(true_color, swir, SCALE_M)
    images = Images(
        true_color=ImageRef(
            path="true_color.png", width=scene.true_color.width, height=scene.true_color.height
        ),
        swir=ImageRef(path="swir.png", width=scene.swir.width, height=scene.swir.height),
    )
    analysis = analyze(
        scene, analysis_id="f0-reference", images=images, stopwatch=Stopwatch(), detectors=(F0Reference(),)
    )
    return Reference(scene.valid, analysis, NbrBurnedArea().detect(scene))


def test_area_quemada_del_24_jul_frente_a_ems():
    require_ems(EMS_PRODUCT)
    # La aplicación nunca ve caso.json: solo la prueba coloca la imagen sobre EMS con él.
    ref = reference(FIRE)
    truth = r09_ref.ems_ground_truth(FIRE.folder, [EMS_PRODUCT], ref.valid)
    m = r09_ref.burned_area_metrics(layer_mask(ref.analysis, "burned_area"), truth)
    print(f"\n24 jul: IoU {m['iou']:.4f}, error de área {m['area_err_pct']:+.2f} %, "
          f"{m['a_pred_ha']:.0f} ha frente a {m['a_ref_ha']:.0f} ha de EMS")  # fmt: skip
    F0_BASELINES.check(FIRE.key, {"iou": m["iou"], "area_err_pct": m["area_err_pct"]})


def test_control_del_16_jul_antes_del_incendio():
    layer = layer_of(reference(CONTROL).analysis, "burned_area")
    assert layer.measures is not None and layer.measures.area.unit == "ha"
    area = layer.measures.area.value
    print(f"\n16 jul (control): {area:.0f} ha marcadas como quemadas")
    F0_BASELINES.check(CONTROL.key, {"area_ha": area})


def test_los_contornos_reproducen_la_mascara_del_detector():
    """Zona a zona y exactos: si no, las cifras frente a EMS medirían otra cosa que lo que dibuja la web."""
    ref = reference(FIRE)
    assert contour_mismatch(layer_of(ref.analysis, "burned_area"), ref.detection) == 0
