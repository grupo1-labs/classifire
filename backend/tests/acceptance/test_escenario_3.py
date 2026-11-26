"""Aceptación del escenario 3 (lentas): por la CLI y sin fuentes externas, como en el reto, frente a
Copernicus EMS y con los umbrales de aceptación del escenario 3.

Los casos traen su georreferencia: las bandas en bruto, que pasan por la cadena E3, y el par en GeoTIFF de 8
bits. Ninguno lleva escala: sale de la georreferencia. Todo se mide en la rejilla de la imagen llevada a la
UTM local (`ems.pixel_grid_in_utm`). El área quemada, como en el escenario 2: los contornos en lon/lat frente
a la verdad de R09, en hectáreas (`ems.burned_area_in_utm`).

Los umbrales de R05 y R06 y la cadena E3 se ajustaron con estas mismas escenas: frente a EMS se mide
coherencia, no una validación independiente.

Con WILDFIRE_UPDATE_BASELINES=1, la línea base del escenario 3 (`f2-escenario-3.json`) guarda lo medido en vez
de comparar con lo guardado; los umbrales se comprueban igual. Si faltan los datos, fallan con el
comando que los regenera.
"""

import functools
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from shapely.geometry import shape

from tests.acceptance import r09_ref, report
from tests.acceptance.cases import (
    BUDGET_S,
    EMSR900,
    F0_BASELINES,
    F1_BASELINES,
    F2_SCENARIO_3_BASELINES,
    FIRE,
    SCALE_M,
    UPDATE,
    Case,
    bands,
    generated,
    layer_mask,
    layer_of,
    require_ems,
    run_cli,
)
from tests.acceptance.ems import burned_area_in_utm, far_from_ems, pixel_grid_in_utm
from wildfire.core.models import Analysis
from wildfire.inputs import InputFile, load

pytestmark = pytest.mark.slow

# Los umbrales de aceptación del escenario 3.
IOU_MIN = 0.75
AREA_ERR_MAX = 10.0  # ±, en %
EMS_ACTIVE_FLAMES_RADIUS_M, EMS_ACTIVE_FLAMES_RECALL = 40, 0.8
CONTROL_FAR_FIRE_PX = 25  # el fuego a más de 100 m de EMS, como en el escenario 1
TIMING_RUNS = 3  # el mínimo de 3 pasadas, para que una máquina ocupada no dé un rojo falso

JUL24 = ("AOI03_DEL_M0",)  # la verdad de EMS de la misma adquisición del 24 jul (R05, `comun.EVENTOS`)
FIRE_BANDS = bands("sierra-oeste-2026-07-24")
FIRE_GEOTIFF = generated("sierra-oeste-2026-07-24", "geotiff-8bit", "tif")
CONTROL_BANDS = bands("sierra-oeste-2026-07-16")
# La fila del escenario 1 con el mismo caso en PNG y la escala dada, la misma que traen las bandas.
SCENARIO_1_ROW = f"{FIRE.key}@{SCALE_M:g}m"

EMS_TABLE = report.declare(
    "Escenario 3: frente a Copernicus EMS en la UTM local",
    ("Caso", "Georreferencia", "Píxel (m)", "IoU", "Error de área", "Área quemada (ha)", "Área de EMS (ha)",
     "Área de la ficha (ha)", "Recall de las llamas activas de EMS a 40 m", "Fuego (px)"),
)  # fmt: skip
CONTROL_TABLE = report.declare(
    "Escenario 3: control del 16 jul",
    ("Caso", "Fuego (px)", "Fuego a más de 100 m de EMS (px)", "Área quemada (ha)"),
)


def for_cases(selected: list[Case]) -> pytest.MarkDecorator:
    return pytest.mark.parametrize("case", selected, ids=[case.key for case in selected])


def burned_ha(analysis: Analysis) -> float:
    """El área quemada de la ficha, la de toda la capa. Con la georreferencia, en hectáreas."""
    measures = layer_of(analysis, "burned_area").measures
    assert measures is not None
    area = measures.area
    assert area.unit == "ha", f"la ficha da el área quemada en {area.unit}, no en hectáreas"
    return area.value


@dataclass(frozen=True)
class FireDay:
    """Un caso del 24 jul: el análisis, su área quemada frente a EMS (las métricas de R09 en la UTM local) y
    su fuego frente a las llamas activas de EMS."""

    analysis: Analysis
    ems: dict[str, float]
    fire_px: int
    ems_active_flames: int  # las del dominio
    ems_active_flames_recall: float | None  # None si EMS no tiene llamas activas en el dominio

    def baseline(self) -> dict[str, float]:
        return {"iou": self.ems["iou"], "area_err_pct": self.ems["area_err_pct"]}

    def report(self, case: Case) -> None:
        geo = self.analysis.georeference
        assert geo is not None
        recall, flames = self.ems_active_flames_recall, self.ems_active_flames
        report.add(
            EMS_TABLE,
            case.key,
            {
                "Caso": case.key,
                "Georreferencia": f"{geo.source}: {geo.crs}",
                "Píxel (m)": "—"
                if self.analysis.scale_m is None
                else report.number(self.analysis.scale_m, 1),
                "IoU": report.number(self.ems["iou"], 4),
                "Error de área": report.percent(self.ems["area_err_pct"]),
                "Área quemada (ha)": report.number(self.ems["a_pred_ha"], 0),
                "Área de EMS (ha)": report.number(self.ems["a_ref_ha"], 0),
                "Área de la ficha (ha)": report.number(burned_ha(self.analysis), 0),
                "Recall de las llamas activas de EMS a 40 m": "—"
                if recall is None
                else f"{round(recall * flames)} de {flames} ({report.number(recall, 3)})",
                "Fuego (px)": str(self.fire_px),
            },
        )


@dataclass(frozen=True)
class Control:
    """El control del 16 jul."""

    analysis: Analysis
    fire_px: int
    far_fire_px: int  # el fuego a más de 100 m de EMS

    def baseline(self) -> dict[str, float]:
        return {"area_ha": burned_ha(self.analysis)}

    def report(self, case: Case) -> None:
        report.add(
            CONTROL_TABLE,
            case.key,
            {
                "Caso": case.key,
                "Fuego (px)": str(self.fire_px),
                "Fuego a más de 100 m de EMS (px)": str(self.far_fire_px),
                "Área quemada (ha)": report.number(burned_ha(self.analysis), 0),
            },
        )


@functools.cache
def measured(case: Case) -> FireDay | Control:
    """Mide el caso una sola vez y lo añade al informe."""
    case.require()
    for product in EMSR900 if case == CONTROL_BANDS else JUL24:  # el control mira todo EMSR900
        require_ems(product)
    with tempfile.TemporaryDirectory() as tmp:
        analysis = run_cli(case, Path(tmp), scale_m=None)
    geo = analysis.georeference
    assert geo is not None and geo.source == "file", (
        f"no es la georreferencia conocida, la del archivo: {geo}"
    )
    # La misma carga que la CLI, para saber qué es imagen. El fuego, en la rejilla de la imagen llevada a la
    # UTM local con su georreferencia.
    scene = load([InputFile(path.name, path.read_bytes()) for path in case.files], None)
    fire = layer_mask(analysis, "active_fire")
    grid, utm = pixel_grid_in_utm(geo.crs, geo.transform, fire.shape[1], fire.shape[0])
    if case == CONTROL_BANDS:
        far = far_from_ems(grid, utm, fire.shape)
        result = Control(analysis, count(fire), count(fire & scene.valid & far))
    else:
        # Las métricas de R09: el área quemada con los contornos en lon/lat; el fuego, frente a las llamas.
        contours = layer_of(analysis, "burned_area").contours
        assert contours is not None and contours.lonlat is not None, "el análisis no trae lon/lat"
        burned = [shape(f.geometry.model_dump()) for f in contours.lonlat.features]
        truth = r09_ref.ems_ground_truth_on((grid, utm, fire.shape), list(JUL24), scene.valid)
        flames: Any = r09_ref.hotspot_metrics(fire, truth, radii=(EMS_ACTIVE_FLAMES_RADIUS_M,))
        result = FireDay(
            analysis,
            burned_area_in_utm(burned, scene.valid, geo.crs, geo.transform, JUL24),
            fire_px=count(fire),
            ems_active_flames=flames["n_ref"],
            ems_active_flames_recall=flames[EMS_ACTIVE_FLAMES_RADIUS_M]["recall"]
            if flames["n_ref"]
            else None,
        )
    result.report(case)
    return result


def fire_day(case: Case) -> FireDay:
    result = measured(case)
    assert isinstance(result, FireDay), f"{case.key} es el control"
    return result


def control() -> Control:
    result = measured(CONTROL_BANDS)
    assert isinstance(result, Control)
    return result


def count(mask: np.ndarray) -> int:
    return int(np.count_nonzero(mask))


@for_cases([FIRE_BANDS, FIRE_GEOTIFF])
def test_area_quemada_del_24_jul_frente_a_ems_en_hectareas_y_lonlat(case: Case):
    """Que la ficha dé hectáreas lo comprueba `burned_ha` al medir."""
    m = fire_day(case).ems
    assert m["a_ref_ha"] > 0, "la imagen no toca el área quemada de EMS del 24 jul"
    assert m["iou"] >= IOU_MIN, f"IoU {m['iou']:.4f} < {IOU_MIN}"
    assert abs(m["area_err_pct"]) <= AREA_ERR_MAX, f"error de área {m['area_err_pct']:+.2f} %, más de ±10 %"


def test_las_bandas_del_24_jul_no_quedan_peor_que_el_escenario_1():
    """No peor es pasar las reglas de regresión frente a la fila del escenario 1: la IoU no baja más de
    0,01 y el error de área no empeora más de 1 punto."""
    F1_BASELINES.check(SCENARIO_1_ROW, fire_day(FIRE_BANDS).baseline())


def test_recall_de_las_llamas_activas_de_ems_con_las_bandas_del_24_jul():
    recall = fire_day(FIRE_BANDS).ems_active_flames_recall
    assert recall is not None, "EMS no tiene llamas activas en el dominio"
    assert recall >= EMS_ACTIVE_FLAMES_RECALL, f"recall de las llamas activas de EMS a 40 m: {recall:.3f}"


def test_el_geotiff_de_8_bits_del_24_jul_mejora_la_iou_de_f0():
    """El último de los umbrales del PNG del escenario 1: "mejor que el detector de referencia" es
    la IoU."""
    iou, f0 = fire_day(FIRE_GEOTIFF).ems["iou"], F0_BASELINES.get(FIRE.key, "iou")
    assert iou > f0, f"IoU {iou:.4f}, no mejor que la del NBR de referencia ({f0})"


def test_control_del_16_jul_con_bandas():
    """El fuego total solo se informa: ese día ya arden ~27 ha dentro de la zona de EMS."""
    far_fire_px = control().far_fire_px
    assert far_fire_px <= CONTROL_FAR_FIRE_PX, f"{far_fire_px} px de fuego a más de 100 m de EMS"


def test_resultado_basico_de_las_bandas_del_24_jul_en_menos_de_10_s(tmp_path: Path):
    FIRE_BANDS.require()
    runs = [run_cli(FIRE_BANDS, tmp_path / str(i), scale_m=None) for i in range(TIMING_RUNS)]
    best = min(runs, key=lambda a: a.timings.total)
    t, seconds = best.timings, functools.partial(report.number, decimals=2)
    report.add(
        "Tiempo del resultado básico",
        FIRE_BANDS.key,
        {
            "Caso": FIRE_BANDS.key,
            # Sin escala dada: si la hay, sale de la georreferencia.
            "Escala": "—" if best.scale_m is None else f"{best.scale_m:g} m/px, de la georreferencia",
            "Mínimo": f"{seconds(t.total)} s",
            "Las pasadas": " · ".join(f"{seconds(a.timings.total)} s" for a in runs),
            "Etapas del mínimo": f"lectura {seconds(t.read)}, escena {seconds(t.scene)}, detectores "
            f"{seconds(t.detectors)}, medidas {seconds(t.measures)}, escritura {seconds(t.write)}",
        },
    )
    # Si pasa de 10 s, la prueba no se relaja: se para y se decide qué recortar.
    assert t.total < BUDGET_S, f"el resultado básico tarda {t.total:.1f} s (presupuesto: {BUDGET_S:.0f} s)"


@for_cases([FIRE_BANDS, FIRE_GEOTIFF, CONTROL_BANDS])
def test_linea_base_del_escenario_3(case: Case):
    values = measured(case).baseline()
    if UPDATE:
        F2_SCENARIO_3_BASELINES.save(case.key, values)
    else:
        F2_SCENARIO_3_BASELINES.check(case.key, values)
