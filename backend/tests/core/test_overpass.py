"""La hora de paso de Sentinel-2 por una zona: la de la imagen con la fecha y sin la hora."""

import json
from dataclasses import replace
from datetime import date, datetime, time
from pathlib import Path

import numpy as np
import pytest

from tests.contract.test_contract import IMAGES
from tests.helpers import make_scene
from wildfire.core.analysis import analyze
from wildfire.core.models import AcquisitionDate, AcquisitionTime
from wildfire.core.overpass import overpass_utc
from wildfire.core.scene import Georeference
from wildfire.core.timing import Stopwatch

REPO = Path(__file__).resolve().parents[3]
SCENES = REPO / "data/external/sentinel2"


def test_en_el_ecuador_pasa_a_las_10_30_de_hora_solar_y_cada_15_grados_al_oeste_una_hora_mas_tarde():
    assert overpass_utc(0.0, 0.0) == time(10, 30)
    assert overpass_utc(-15.0, 0.0) == time(11, 30)
    assert overpass_utc(-3.7, 40.42) == time(11, 15)
    assert overpass_utc(-18.7, 40.42) == time(12, 15)


def test_el_analisis_da_la_hora_de_paso_por_la_zona_de_su_georreferencia_y_sin_ella_la_de_madrid():
    """La del registro también: vuelve a analizar la escena con la georreferencia que encuentra."""
    declared = AcquisitionDate(value=date(2026, 8, 10), source="declared")
    scene = replace(make_scene({"B12": np.zeros((3, 4))}), acquisition_date=declared)
    # Una escena en Galicia (UTM 29N, hacia 8,3° O y 42,5° N), donde se pasa un cuarto de hora más tarde.
    galicia = replace(
        scene, georeference=Georeference("EPSG:32629", (20.0, 0, 560000.0, 0, -20.0, 4705000.0), "file")
    )
    for located, expected in ((galicia, time(11, 30)), (scene, time(11, 15))):
        analysis = analyze(located, analysis_id="0" * 16, images=IMAGES, stopwatch=Stopwatch(), detectors=())
        assert analysis.acquisition_date == AcquisitionDate(
            value=date(2026, 8, 10),
            source="declared",
            time=AcquisitionTime(utc=expected, source="approximate"),
        )


def test_sin_fecha_no_hay_hora():
    analysis = analyze(
        make_scene({"B12": np.zeros((3, 4))}),
        analysis_id="0" * 16,
        images=IMAGES,
        stopwatch=Stopwatch(),
        detectors=(),
    )
    assert analysis.acquisition_date is None


@pytest.mark.slow
def test_la_hora_de_paso_cae_a_menos_de_10_min_de_la_de_cada_escena_descargada():
    """Las horas de los productos de Earth Search (`metadatos.json` de `scripts/descargar_escenas.py`) en cada
    zona: en Madrid pasan unas órbitas a las 11:10 y otras a las 11:20 UTC (la de paso da 11:15), y en Niebla,
    3° más al oeste, la del 5 ago pasó a las 11:21 (da 11:30)."""
    folders = sorted(SCENES.glob("*/*/metadatos.json"))
    if not folders:
        pytest.skip("faltan las escenas: regenera data/external/ con los comandos de docs/preparacion.md §4")
    for path in folders:
        meta = json.loads(path.read_text(encoding="utf-8"))
        west, south, east, north = meta["bbox_wgs84"]
        found = overpass_utc((west + east) / 2, (south + north) / 2)
        for product in meta["productos"]:
            measured = datetime.fromisoformat(product["hora_utc"])
            minutes = measured.hour * 60 + measured.minute + measured.second / 60
            assert abs(minutes - (found.hour * 60 + found.minute)) < 10, (
                f"{product['id']}: {measured:%H:%M:%S}"
            )
