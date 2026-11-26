"""Autocomprobación sintética del bloque de R09 (§6), sin data/external/: va en las pruebas rápidas."""

import json
import math
from typing import Any

import numpy as np
import pytest
from PIL import Image
from rasterio.transform import Affine

from tests.acceptance import r09_ref


def truth():
    z = np.zeros((10, 10), bool)
    ref = z.copy()
    ref[2:6, 2:6] = True
    front = z.copy()
    front[2, 2:6] = True
    return z, dict(
        domain=~z, burned=ref, a_ref_ha=16 * 20.0**2 / 1e4, front=front,
        flames_px=np.array([[3.0, 3.0], [9.0, 0.0]]), px_m=20.0,
    )  # fmt: skip


def test_metricas_de_area_quemada_con_una_verdad_conocida():
    z, t = truth()
    pred = z.copy()
    pred[2:6, 3:7] = True
    m = r09_ref.burned_area_metrics(pred, t)
    assert (m["iou"], m["dice"], m["ce"], m["oe"], m["area_err_pct"]) == (
        12 / 20,
        24 / 32,
        4 / 16,
        4 / 16,
        0.0,
    )
    assert math.isnan(r09_ref.burned_area_metrics(z, dict(t, burned=z, a_ref_ha=0.0))["iou"])


def test_metricas_de_frente_y_focos():
    z, t = truth()
    pred = z.copy()
    pred[2:6, 3:7] = True
    f: Any = r09_ref.active_front_metrics(pred, t)
    assert f["completeness"][20] == 1.0 and f["mean_ref2pred_m"] == 2.5
    h: Any = r09_ref.hotspot_metrics(pred, t)
    assert h[20]["recall"] == 0.5 and h[20]["precision_1to1"] == 1.0


@pytest.mark.filterwarnings("ignore::rasterio.errors.NotGeoreferencedWarning")  # solo lee su tamaño
def test_la_malla_de_un_caso_sin_escena_sale_de_su_crs_y_su_transform(tmp_path):
    """Como las exportaciones reales de Copernicus Browser: la malla de la imagen, sin escena ni recorte."""
    crs = "+proj=merc +a=6378137 +b=6378137 +lat_ts=40.3751 +lon_0=0 +units=m +nadgrids=@null +no_defs"
    transform = [58.23, 0.0, -424455.07, 0.0, -58.29, 3774905.44]
    (tmp_path / "caso.json").write_text(json.dumps({"crs": crs, "transform": transform}))
    Image.new("RGB", (4, 3)).save(tmp_path / "swir.jpg")

    assert r09_ref.case_grid(tmp_path) == (Affine(*transform), crs, (3, 4))
