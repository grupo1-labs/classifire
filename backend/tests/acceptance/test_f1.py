"""Aceptación del escenario 1 (lentas): por la CLI, como en el reto, frente a Copernicus EMS y con los
umbrales de aceptación del escenario 1.

Cada fila es un caso analizado con una escala. Todas van sin escala, el camino más probable en el reto; las de
20 m, también con 20 m/px, como la daría un mentor. Los casos son los generados a 20 y a 60 m y las
exportaciones reales de Copernicus Browser del 24 jul, que traen su caja para colocarlas sobre EMS.

Cada fila se mide una sola vez (`measured`): la CLI; la misma carga y los mismos detectores dentro de la
prueba, para comparar con los contornos y saber qué no es imagen; y la verdad de EMS. Las pruebas leen esas
cifras, y el informe del final de la sesión las junta con la escala de cada fila (`report.py`).

Los umbrales de R05 y R06 se ajustaron con estas mismas escenas: frente a EMS se mide coherencia, no una
validación independiente.

La línea del frente activo no llega al análisis: no pasa la validación frente a EMS. Se
mide igual en cada día del incendio, con la misma carga y los mismos detectores, y sale en el informe.

Con WILDFIRE_UPDATE_BASELINES=1, la línea base del escenario 1 (`f1.json`) guarda lo medido en vez de
comparar con lo guardado; los umbrales se comprueban igual. Si faltan los datos, fallan con el comando que
los regenera.
"""

import functools
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from tests.acceptance import r09_ref, report
from tests.acceptance.cases import (
    BUDGET_S,
    CONTROL,
    EMSR900,
    F0_BASELINES,
    F1_BASELINES,
    FIRE,
    SCALE_M,
    UPDATE,
    Case,
    contour_mismatch,
    exported,
    generated,
    layer_mask,
    layer_of,
    require_ems,
    run_cli,
)
from tests.acceptance.ems import angle_gap, far_from_ems, image_bearing
from wildfire.core.analysis import run_detectors
from wildfire.core.detectors import Detection
from wildfire.core.detectors.smoke import NO_PLUME
from wildfire.core.measures.front import active_front
from wildfire.core.models import LayerKind, SmokeDirection
from wildfire.core.scene import ASSUMED_SCALE_M, Scene
from wildfire.core.timing import Stopwatch
from wildfire.inputs import InputFile, load

pytestmark = pytest.mark.slow

# Los umbrales de aceptación del escenario 1.
IOU_PNG, IOU_JPG = 0.75, 0.70
AREA_ERR_MAX = 10.0  # ±, en %
EMS_ACTIVE_FLAMES_RADIUS_M, EMS_ACTIVE_FLAMES_RECALL = 40, 0.8
CONTROL_FAR_FIRE_PX = 25  # el fuego a más de 100 m de EMS
DIRECTION_TOLERANCE_DEG = 30.0
FRONT_TAU_M = 40  # la exhaustividad del frente activo frente a las líneas de EMS (R09)
TIMING_RUNS = 3  # el mínimo de 3 pasadas, para que una máquina ocupada no dé un rojo falso


@dataclass(frozen=True)
class Event:
    """Un día con verdad de EMS de la misma adquisición (R05, `comun.EVENTOS`)."""

    products: tuple[str, ...]
    # Hacia dónde sopla el viento de la capa de 850–700 hPa del sondeo de Barajas, respecto al norte
    # verdadero: `desde_capa_grados` − 180 de R06 (research/prototipos/r6-humo/resultados.json,
    # `direccion.por_pluma`).
    sounding_toward_deg: float


JUL24 = Event(("AOI03_DEL_M0",), 219.45 - 180)
JUL26 = Event(("AOI02_DEL_M2", "AOI03_DEL_M2"), 356.93 - 180)


@dataclass(frozen=True)
class Row:
    """Un caso analizado con una escala (None: sin escala); `event`, su verdad de EMS (None: el control)."""

    case: Case
    scale_m: float | None
    event: Event | None

    @property
    def key(self) -> str:
        """La de la línea base del escenario 1 y la de su fila en el informe."""
        return f"{self.case.key}@{'sin-escala' if self.scale_m is None else f'{self.scale_m:g}m'}"

    @property
    def scale_text(self) -> str:
        if self.scale_m is None:
            return f"sin escala (se suponen {ASSUMED_SCALE_M:g} m/px)"
        return f"{self.scale_m:g} m/px, dada"


# Los casos de `scripts/generar_casos.py` que usa la aceptación: su nombre, su formato y su resolución en m.
GENERATED = (
    ("png-lineal", "png", 20), ("cb-por-defecto", "png", 20), ("cb-por-defecto-60m", "png", 60),
    ("jpg", "jpg", 20), ("cb-por-defecto-jpg", "jpg", 20), ("cb-por-defecto-60m-jpg", "jpg", 60),
)  # fmt: skip


def battery(name: str, event: Event | None, formats: tuple[str, ...]) -> list[Row]:
    """Los casos generados de una batería en esos formatos: sin escala y, los de 20 m, también con 20 m/px."""
    found: list[Row] = []
    for case_name, ext, resolution_m in GENERATED:
        if ext in formats:
            case = generated(name, case_name, ext)
            found.append(Row(case, None, event))
            if resolution_m == SCALE_M:
                found.append(Row(case, SCALE_M, event))
    return found


BASIC_PNG = Row(exported("basica-png", "png"), None, JUL24)
BASIC_JPG = Row(exported("basica-jpg", "jpg"), None, JUL24)
JUL24_PNG = [
    *battery("sierra-oeste-2026-07-24", JUL24, ("png",)),
    Row(exported("analitica-png", "png"), None, JUL24),
    BASIC_PNG,
]
JUL24_JPG = [*battery("sierra-oeste-2026-07-24", JUL24, ("jpg",)), BASIC_JPG]
JUL26_S2B = battery("sierra-oeste-2026-07-26_S2B", JUL26, ("png", "jpg"))  # solo líneas base de regresión
CONTROLS = battery("sierra-oeste-2026-07-16", None, ("png",))
ROWS = [*JUL24_PNG, *JUL24_JPG, *JUL26_S2B, *CONTROLS]
TIMED = [Row(FIRE, SCALE_M, JUL24), Row(generated("sierra-oeste-2026-07-24", "cb-por-defecto"), None, JUL24)]


def for_rows(selected: list[Row]) -> pytest.MarkDecorator:
    return pytest.mark.parametrize("row", selected, ids=[row.key for row in selected])


@dataclass(frozen=True)
class Drawn:
    """Lo que la web dibuja de una fila, y cómo cuadra con la misma carga y los mismos detectores."""

    mismatch: dict[LayerKind, int]  # por capa, los píxeles que sus contornos no reproducen
    # Por capa, lo marcado donde no puede: el fuego y el humo fuera de lo válido; el área quemada, sin imagen
    # debajo (sí sobre lo dibujado encima, que rellena).
    outside: dict[LayerKind, int]
    overlay_px: int  # lo dibujado encima que encuentra la carga: los rótulos de la descarga básica
    fire_px: int
    burned_ha: float  # en toda la imagen, con el píxel del caso
    unclosed_burned_ha: float  # sin lo que añade el cierre (`gap_filled`)
    smoke_direction: SmokeDirection | None
    smoke_warnings: list[str]

    def columns(self, row: Row) -> dict[str, str]:
        """Las columnas que comparten las dos tablas del informe."""
        direction = self.smoke_direction
        mismatch = ", ".join(f"{kind} {px}" for kind, px in self.mismatch.items())
        return {
            "Caso": row.case.key,
            "Escala": row.scale_text,
            "Fuego (px)": str(self.fire_px),
            "Dirección del humo": "sin dirección"
            if direction is None
            else report.degrees(direction.toward_deg),
            "Contornos frente a máscara (px)": mismatch if any(self.mismatch.values()) else "0",
        }


@dataclass(frozen=True)
class FireDay:
    """Una fila de un día del incendio, frente a la verdad de EMS."""

    drawn: Drawn
    iou: float
    area_err_pct: float
    unclosed_iou: float  # sin lo que añade el cierre
    unclosed_area_err_pct: float
    ems_active_flames: int  # las del dominio
    ems_active_flames_recall: float | None  # None si EMS no tiene llamas activas en el dominio
    sounding_deg: float | None  # el sondeo de R06, llevado a la imagen; None sin dirección del humo
    sounding_gap_deg: float | None  # a cuántos grados de él va el humo
    # El frente activo, que no llega al análisis: su longitud y su horquilla con el píxel del caso,
    # su exhaustividad a 40 m frente a las líneas de EMS (None si no las hay en el dominio) y cuántos
    # píxeles ocupan esas líneas.
    front_length_km: float
    front_range_km: tuple[float, float]
    front_completeness: float | None
    ems_front_px: int

    def baseline(self) -> dict[str, float]:
        return {"iou": self.iou, "area_err_pct": self.area_err_pct, "burned_ha": self.drawn.burned_ha}

    def report(self, row: Row) -> None:
        recall, flames = self.ems_active_flames_recall, self.ems_active_flames
        report.add(
            "Frente a Copernicus EMS",
            row.key,
            {
                **self.drawn.columns(row),
                "IoU": report.number(self.iou, 4),
                "Error de área": report.percent(self.area_err_pct),
                "IoU sin cierre": report.number(self.unclosed_iou, 4),
                "Error sin cierre": report.percent(self.unclosed_area_err_pct),
                "Recall de las llamas activas de EMS a 40 m": "—"
                if recall is None
                else f"{round(recall * flames)} de {flames} ({report.number(recall, 3)})",
                "Sondeo en la imagen": "—"
                if self.sounding_deg is None
                else report.degrees(self.sounding_deg),
            },
        )
        km, low, high = (report.number(x, 1) for x in (self.front_length_km, *self.front_range_km))
        completeness = self.front_completeness
        report.add(
            "Frente activo frente a EMS",
            row.key,
            {
                "Caso": row.case.key,
                "Escala": row.scale_text,
                "Longitud del frente (km)": f"{km} ({low}–{high})",
                "Exhaustividad a 40 m": "—" if completeness is None else report.number(completeness, 2),
                "Líneas de EMS (px)": str(self.ems_front_px),
            },
        )


@dataclass(frozen=True)
class Control:
    """Una fila del control del 16 jul."""

    drawn: Drawn
    far_fire_px: int  # el fuego a más de 100 m de EMS

    def baseline(self) -> dict[str, float]:
        return {"area_ha": self.drawn.burned_ha}

    def report(self, row: Row) -> None:
        report.add(
            "Control del 16 jul",
            row.key,
            {
                **self.drawn.columns(row),
                "Fuego a más de 100 m de EMS (px)": str(self.far_fire_px),
                "Área quemada (ha)": report.number(self.drawn.burned_ha, 0),
                "Área quemada sin cierre (ha)": report.number(self.drawn.unclosed_burned_ha, 0),
            },
        )


@functools.cache
def measured(row: Row) -> FireDay | Control:
    """Mide la fila una sola vez y la añade al informe."""
    row.case.require()
    for product in row.event.products if row.event else EMSR900:  # el control mira todo EMSR900
        require_ems(product)
    with tempfile.TemporaryDirectory() as tmp:
        analysis = run_cli(row.case, Path(tmp), row.scale_m)
    # La misma carga y los mismos detectores, dentro de la prueba: lo que los contornos tienen que reproducir
    # y lo que no es imagen.
    scene = load([InputFile(path.name, path.read_bytes()) for path in row.case.files], row.scale_m)
    detections = detect(scene)
    fire, smoke, burned = (layer_mask(analysis, kind) for kind in ("active_fire", "smoke", "burned_area"))
    unclosed = layer_mask(analysis, "burned_area", lambda f: "gap_filled" not in f.properties.reasons)
    transform, crs, _ = r09_ref.case_grid(row.case.folder)
    pixel_ha = abs(transform.determinant) / 1e4
    drawn = Drawn(
        mismatch={layer.kind: contour_mismatch(layer, detections[layer.kind]) for layer in analysis.layers},
        outside={
            "active_fire": count(fire & ~scene.valid),
            "smoke": count(smoke & ~scene.valid),
            "burned_area": count(burned & ~scene.has_image),
        },
        overlay_px=0 if scene.overlay is None else count(scene.overlay),
        fire_px=count(fire),
        burned_ha=count(burned) * pixel_ha,
        unclosed_burned_ha=count(unclosed) * pixel_ha,
        smoke_direction=analysis.smoke_direction,
        smoke_warnings=layer_of(analysis, "smoke").warnings,
    )

    if row.event is None:
        result = Control(drawn, count(fire & scene.valid & far_from_ems(transform, str(crs), fire.shape)))
    else:
        truth = r09_ref.ems_ground_truth(row.case.folder, list(row.event.products), scene.valid)
        closed, without = (r09_ref.burned_area_metrics(mask, truth) for mask in (burned, unclosed))
        flames: Any = r09_ref.hotspot_metrics(fire, truth, radii=(EMS_ACTIVE_FLAMES_RADIUS_M,))
        # El frente con las detecciones de la prueba: no llega al análisis.
        front = active_front(detections["active_fire"].mask, detections["burned_area"].mask, scene.valid)
        front_metrics: Any = r09_ref.active_front_metrics(front.pixels, truth, taus=(FRONT_TAU_M,))
        pixel_km = abs(transform.determinant) ** 0.5 / 1e3
        direction, sounding, gap = analysis.smoke_direction, None, None
        if direction is not None:
            assert direction.reference == "image", (
                "el sondeo se lleva a la imagen: la dirección va respecto a ella"
            )
            source = direction.plumes[0].source_px  # la pluma que más pesa
            sounding = image_bearing(transform, str(crs), source, row.event.sounding_toward_deg)
            gap = angle_gap(direction.toward_deg, sounding)
        result = FireDay(
            drawn,
            iou=closed["iou"],
            area_err_pct=closed["area_err_pct"],
            unclosed_iou=without["iou"],
            unclosed_area_err_pct=without["area_err_pct"],
            ems_active_flames=flames["n_ref"],
            ems_active_flames_recall=flames[EMS_ACTIVE_FLAMES_RADIUS_M]["recall"]
            if flames["n_ref"]
            else None,
            sounding_deg=sounding,
            sounding_gap_deg=gap,
            front_length_km=front.length_px * pixel_km,
            front_range_km=(front.range_px[0] * pixel_km, front.range_px[1] * pixel_km),
            front_completeness=front_metrics["completeness"][FRONT_TAU_M] if front_metrics["n_ref"] else None,
            ems_front_px=front_metrics["n_ref"],
        )
    result.report(row)
    return result


def fire_day(row: Row) -> FireDay:
    result = measured(row)
    assert isinstance(result, FireDay), f"{row.key} es del control"
    return result


def control(row: Row) -> Control:
    result = measured(row)
    assert isinstance(result, Control), f"{row.key} es de un día del incendio"
    return result


def detect(scene: Scene) -> dict[LayerKind, Detection]:
    """Las detecciones de `analyze` (`run_detectors`), con las opciones por defecto, las de la CLI: también
    sin el fuego activo lejos del incendio principal."""
    detections: dict[LayerKind, Detection] = {}
    for detector, result in run_detectors(scene, stopwatch=Stopwatch()):
        assert isinstance(result, Detection), f"{detector.kind} no aplica: {result}"
        detections[detector.kind] = result
    return detections


def count(mask: np.ndarray) -> int:
    return int(np.count_nonzero(mask))


@for_rows(TIMED)
def test_resultado_basico_en_menos_de_10_s(row: Row, tmp_path: Path):
    row.case.require()
    runs = [run_cli(row.case, tmp_path / str(i), row.scale_m).timings for i in range(TIMING_RUNS)]
    t = min(runs, key=lambda r: r.total)
    seconds = functools.partial(report.number, decimals=2)
    report.add(
        "Tiempo del resultado básico",
        row.key,
        {
            "Caso": row.case.key,
            "Escala": row.scale_text,
            "Mínimo": f"{seconds(t.total)} s",
            "Las pasadas": " · ".join(f"{seconds(r.total)} s" for r in runs),
            "Etapas del mínimo": f"lectura {seconds(t.read)}, escena {seconds(t.scene)}, detectores "
            f"{seconds(t.detectors)}, medidas {seconds(t.measures)}, escritura {seconds(t.write)}",
        },
    )
    # Si pasa de 10 s, la prueba no se relaja: se para y se pasa la dirección del humo a extra
    # (nota del ADR 0007).
    assert t.total < BUDGET_S, f"el resultado básico tarda {t.total:.1f} s (presupuesto: {BUDGET_S:.0f} s)"


@for_rows(ROWS)
def test_los_contornos_reproducen_las_mascaras(row: Row):
    """Zona a zona y exactos: si no, las cifras frente a EMS medirían otra cosa que lo que dibuja la web."""
    mismatch = measured(row).drawn.mismatch
    assert not any(mismatch.values()), f"píxeles que los contornos no reproducen, por capa: {mismatch}"


@for_rows([*JUL24_PNG, *JUL24_JPG])
def test_area_quemada_del_24_jul_frente_a_ems(row: Row):
    m = fire_day(row)
    if row.case.ext == "jpg":
        assert m.iou >= IOU_JPG, f"IoU {m.iou:.4f} < {IOU_JPG} con JPG"
        return
    assert m.iou >= IOU_PNG, f"IoU {m.iou:.4f} < {IOU_PNG}"
    assert abs(m.area_err_pct) <= AREA_ERR_MAX, f"error de área {m.area_err_pct:+.2f} %, más de ±10 %"
    # "Mejor que el detector de referencia" es la IoU, la métrica de calidad: su error de área
    # venía de un detector que se quedaba corto, y el área ya tiene su ±10 %.
    f0 = F0_BASELINES.get(FIRE.key, "iou")
    assert m.iou > f0, f"IoU {m.iou:.4f}, no mejor que la del NBR de referencia ({f0})"


@for_rows(JUL24_PNG)
def test_recall_de_las_llamas_activas_de_ems_del_24_jul(row: Row):
    recall = fire_day(row).ems_active_flames_recall
    assert recall is not None, "EMS no tiene llamas activas en el dominio"
    assert recall >= EMS_ACTIVE_FLAMES_RECALL, f"recall de las llamas activas de EMS a 40 m: {recall:.3f}"


@for_rows(JUL24_PNG)
def test_direccion_del_humo_del_24_jul_frente_al_sondeo(row: Row):
    m = fire_day(row)
    assert m.sounding_gap_deg is not None, f"sin dirección del humo: {m.drawn.smoke_warnings}"
    assert m.sounding_gap_deg < DIRECTION_TOLERANCE_DEG, f"el humo va a {m.sounding_gap_deg:.1f}° del sondeo"


@for_rows(CONTROLS)
def test_control_del_16_jul(row: Row):
    """El fuego total solo se informa: ese día ya arden ~27 ha dentro de la zona de EMS."""
    m = control(row)
    assert m.far_fire_px <= CONTROL_FAR_FIRE_PX, f"{m.far_fire_px} px de fuego a más de 100 m de EMS"
    assert m.drawn.smoke_direction is None and NO_PLUME in m.drawn.smoke_warnings, m.drawn.smoke_warnings
    f0 = F0_BASELINES.get(CONTROL.key, "area_ha")
    assert m.drawn.burned_ha <= f0, f"{m.drawn.burned_ha:.0f} ha quemadas, más que las {f0:.0f} del NBR"


@for_rows([BASIC_PNG, BASIC_JPG])
def test_lo_dibujado_encima_de_la_descarga_basica_queda_fuera(row: Row):
    drawn = measured(row).drawn
    assert drawn.overlay_px > 0, "la carga no encuentra los rótulos de la descarga básica"
    assert not any(drawn.outside.values()), (
        f"píxeles marcados donde la capa no puede, por capa: {drawn.outside}"
    )


@for_rows(ROWS)
def test_linea_base_de_f1(row: Row):
    values = measured(row).baseline()
    if UPDATE:
        F1_BASELINES.save(row.key, values)
    else:
        F1_BASELINES.check(row.key, values)
