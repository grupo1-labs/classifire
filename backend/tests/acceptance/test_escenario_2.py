"""Aceptación del escenario 2 (lentas): por la CLI, con `--external all` y la biblioteca preparada,
como en el reto, frente a Copernicus EMS y con los umbrales de aceptación del escenario 2.

Cada caso se analiza sin escala ni coordenadas. El registro (situar en el mapa) le pone la georreferencia, y
el análisis sale otra vez con los contornos en lon/lat y las medidas en hectáreas. De ahí se mide:

- el error del registro: dónde sitúa una rejilla de 15 × 15 puntos de la imagen frente a su caja real, en la
  UTM 30N, como el seam del registro (`tests/registration/test_register_real.py`);
- el área quemada frente a EMS en la UTM local (`ems.burned_area_in_utm`): los contornos en lon/lat, en la
  rejilla de la imagen llevada a esa UTM con la georreferencia del registro, frente a la verdad de R09 en esa
  misma malla, en hectáreas. Como R09, agrega EMS al píxel de la imagen: una
  malla más fina castiga el escalón de los píxeles grandes, que ningún detector puede evitar.

Los umbrales de R05 y R06 se ajustaron con estas mismas escenas: frente a EMS se mide coherencia, no una
validación independiente.

Con WILDFIRE_UPDATE_BASELINES=1, la línea base del escenario 2 (`f2-escenario-2.json`) guarda lo medido en vez
de comparar con lo guardado; los umbrales se comprueban igual. Si faltan los datos o la biblioteca no
está preparada, fallan con el comando que lo arregla.
"""

import dataclasses
import functools
import json
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import shape

from tests.acceptance import report
from tests.acceptance.cases import (
    F2_BASELINES,
    FIRE,
    REGENERATE,
    UPDATE,
    Case,
    exported,
    generated,
    layer_of,
    require_ems,
    run_cli,
)
from tests.acceptance.ems import burned_area_in_utm
from tests.acceptance.r09_ref import case_grid
from tests.registration.synthetic import grid as image_points
from tests.registration.synthetic import to_utm
from wildfire.core.models import Analysis, Extra, Measure
from wildfire.inputs import InputFile, load

pytestmark = pytest.mark.slow

# Los umbrales de aceptación del escenario 2.
ERROR_MEAN_M, ERROR_MAX_M = 30.0, 60.0
IOU_PNG, IOU_JPG = 0.75, 0.70
AREA_ERR_MAX = 10.0  # ±, en %
REGISTER_WORST_S = 5.0  # `register`, con la biblioteca ya cargada
MAP_AFTER_BASIC_S = 15.0  # del resultado básico al mapa: la carga de la biblioteca cuenta aquí
TIMING_RUNS = 3  # el mínimo de 3 pasadas, para que una máquina ocupada no dé un rojo falso

JUL24 = ("AOI03_DEL_M0",)  # la verdad de EMS de la misma adquisición del 24 jul (R05, `comun.EVENTOS`)
SIERRA_OESTE_FIRST = "Sierra Oeste 16 jul"  # la primera de la biblioteca, la que debe aceptar el 24 jul
TRES_CANTOS_REFERENCE = "Tres Cantos 10 ago"

PREPARE = "Prepárala desde backend/: uv run wildfire library prepare"

# Las 3 exportaciones reales del 24 jul y los casos generados. `FIRE` es el 24 jul a tamaño
# real (`png-lineal`), el del tiempo.
CASES = [
    exported("analitica-png", "png"),
    exported("basica-png", "png"),
    exported("basica-jpg", "jpg"),
    FIRE,
    generated("sierra-oeste-2026-07-24", "recorte-reescalado"),
    generated("sierra-oeste-2026-07-24", "jpg", "jpg"),
]
# El render por defecto de Copernicus Browser a 60 m y en JPG: la variante más parecida a lo que darán.
TRES_CANTOS = generated("tres-cantos-2025-08-13", "cb-por-defecto-60m-jpg", "jpg")

PLACED_TABLE = report.declare(
    "Escenario 2: situar en el mapa y frente a Copernicus EMS en la UTM local",
    ("Caso", "Escena de referencia", "Inliers", "Residuo (m)", "Error medio (m)", "Error máximo (m)",
     "Píxel (m)", "IoU", "Error de área", "Área quemada (ha)", "Área de EMS (ha)", "Área de la ficha",
     "Registro (s)", "Imágenes del mapa (s)"),
)  # fmt: skip
ZONES_TABLE = report.declare(
    "Escenario 2: otra zona y negativa", ("Caso", "Biblioteca", "Registro", "Error medio (m)")
)
TIME_TABLE = report.declare("Escenario 2: tiempo", ("Qué", "Caso", "Mínimo", "Las pasadas", "Presupuesto"))


def for_cases(selected: list[Case]) -> pytest.MarkDecorator:
    return pytest.mark.parametrize("case", selected, ids=[case.key for case in selected])


def require_library() -> None:
    """Las escenas de la biblioteca preparadas, o falla con el comando que la prepara."""
    from wildfire.registration import PREPARED_DIR, library_entries

    missing = [e.name for e in library_entries() if not (PREPARED_DIR / e.file_name).exists()]
    if missing:
        where = f"{PREPARED_DIR}: la biblioteca de referencia no está preparada (falta {', '.join(missing)})"
        pytest.fail(f"{where}. {PREPARE}. Si falta alguna escena, {REGENERATE}", pytrace=False)


def run_with_sources(case: Case, out: Path) -> Analysis:
    """El caso por la CLI con todas las fuentes externas y sin escala, como en el reto."""
    case.require()
    require_library()
    return run_cli(case, out, scale_m=None, external="all")


def extra(analysis: Analysis, name: str) -> Extra:
    (found,) = [e for e in analysis.extras if e.name == name]
    return found


def burned_area(analysis: Analysis) -> Measure:
    """El área quemada de la ficha: la de toda la capa."""
    measures = layer_of(analysis, "burned_area").measures
    assert measures is not None
    return measures.area


def registration_error_m(case: Case, analysis: Analysis) -> np.ndarray:
    """Distancia en metros entre donde sitúa el análisis cada punto de una rejilla de 15 × 15 de la imagen y
    donde está según la caja real del caso, en la UTM 30N."""
    geo = analysis.georeference
    assert geo is not None
    transform, crs, (height, width) = case_grid(case.folder)
    assert (width, height) == (analysis.grid.width, analysis.grid.height), "la caja es de otra rejilla"
    points = image_points(width, height, 15)
    a, b, c, d, e, f = tuple(transform)[:6]
    true = to_utm(str(crs), (a, b, c, d, e, f), points)
    return np.linalg.norm(to_utm(geo.crs, geo.transform, points) - true, axis=1)


def seconds(analysis: Analysis, name: str) -> str:
    took = extra(analysis, name).seconds
    return "—" if took is None else report.number(took, 2)


@dataclass(frozen=True)
class NotPlaced:
    """Un caso que el registro no sitúa en el mapa."""

    reason: str


@dataclass(frozen=True)
class Placed:
    """Un caso del 24 jul situado en el mapa: el análisis, el error del registro y el área quemada frente a
    EMS (las métricas de R09 en la UTM local)."""

    analysis: Analysis
    error_m: np.ndarray
    ems: dict[str, float]

    def baseline(self) -> dict[str, float]:
        return {"iou": self.ems["iou"], "area_err_pct": self.ems["area_err_pct"]}

    def report(self, case: Case) -> None:
        geo, area = self.analysis.georeference, burned_area(self.analysis)
        assert geo is not None
        report.add(
            PLACED_TABLE,
            case.key,
            {
                "Caso": case.key,
                "Escena de referencia": str(geo.reference_scene),
                "Inliers": str(geo.inliers),
                "Residuo (m)": "—" if geo.residual_m is None else report.number(geo.residual_m, 1),
                "Error medio (m)": report.number(float(self.error_m.mean()), 1),
                "Error máximo (m)": report.number(float(self.error_m.max()), 1),
                "Píxel (m)": "—"
                if self.analysis.scale_m is None
                else report.number(self.analysis.scale_m, 1),
                "IoU": report.number(self.ems["iou"], 4),
                "Error de área": report.percent(self.ems["area_err_pct"]),
                "Área quemada (ha)": report.number(self.ems["a_pred_ha"], 0),
                "Área de EMS (ha)": report.number(self.ems["a_ref_ha"], 0),
                "Área de la ficha": f"{report.number(area.value, 0)} {area.unit}",
                "Registro (s)": seconds(self.analysis, "registration"),
                "Imágenes del mapa (s)": seconds(self.analysis, "map_images"),
            },
        )


@functools.cache
def measured(case: Case) -> Placed | NotPlaced:
    """Mide el caso una sola vez y lo añade al informe."""
    for product in JUL24:
        require_ems(product)
    with tempfile.TemporaryDirectory() as tmp:
        analysis = run_with_sources(case, Path(tmp))
    registration, geo = extra(analysis, "registration"), analysis.georeference
    if registration.status != "done" or geo is None:
        result = NotPlaced(f"{registration.status}: {registration.reason}")
        report.add(PLACED_TABLE, case.key, {"Caso": case.key, "Escena de referencia": result.reason})
        return result
    # La misma carga que la CLI, para saber qué es imagen; las métricas de R09, con los contornos en lon/lat.
    scene = load([InputFile(path.name, path.read_bytes()) for path in case.files], None)
    contours = layer_of(analysis, "burned_area").contours
    assert contours is not None and contours.lonlat is not None, "el análisis situado no trae lon/lat"
    burned = [shape(f.geometry.model_dump()) for f in contours.lonlat.features]
    result = Placed(
        analysis,
        registration_error_m(case, analysis),
        burned_area_in_utm(burned, scene.valid, geo.crs, geo.transform, JUL24),
    )
    result.report(case)
    return result


def placed(case: Case) -> Placed:
    result = measured(case)
    assert isinstance(result, Placed), f"el registro no sitúa el caso en el mapa ({result.reason})"
    return result


@for_cases(CASES)
def test_situa_el_24_jul_frente_a_su_caja_real(case: Case):
    result = placed(case)
    geo = result.analysis.georeference
    assert geo is not None and geo.reference_scene == SIERRA_OESTE_FIRST, geo
    error = result.error_m
    assert error.mean() <= ERROR_MEAN_M, f"error medio del registro {error.mean():.1f} m"
    assert error.max() <= ERROR_MAX_M, f"error máximo del registro {error.max():.1f} m"


@for_cases(CASES)
def test_area_quemada_del_24_jul_frente_a_ems_en_hectareas_y_lonlat(case: Case):
    result = placed(case)
    unit = burned_area(result.analysis).unit
    assert unit == "ha", f"la ficha da el área quemada en {unit}, no en hectáreas"
    m = result.ems
    assert m["a_ref_ha"] > 0, "la imagen situada no toca el área quemada de EMS del 24 jul"
    if case.ext == "jpg":
        assert m["iou"] >= IOU_JPG, f"IoU {m['iou']:.4f} < {IOU_JPG} con JPG"
        return
    assert m["iou"] >= IOU_PNG, f"IoU {m['iou']:.4f} < {IOU_PNG}"
    assert abs(m["area_err_pct"]) <= AREA_ERR_MAX, f"error de área {m['area_err_pct']:+.2f} %, más de ±10 %"


@for_cases(CASES)
def test_linea_base_del_escenario_2(case: Case):
    values = placed(case).baseline()
    if UPDATE:
        F2_BASELINES.save(case.key, values)
    else:
        F2_BASELINES.check(case.key, values)


def test_situa_tres_cantos_13_ago_contra_tres_cantos_10_ago(tmp_path: Path):
    analysis = run_with_sources(TRES_CANTOS, tmp_path)
    registration, geo = extra(analysis, "registration"), analysis.georeference
    error = None if geo is None else registration_error_m(TRES_CANTOS, analysis)
    report.add(
        ZONES_TABLE,
        "otra zona",
        {
            "Caso": TRES_CANTOS.key,
            "Biblioteca": "la configurada",
            "Registro": f"{registration.status}: {geo.reference_scene if geo else registration.reason}",
            "Error medio (m)": "—" if error is None else report.number(float(error.mean()), 1),
        },
    )
    assert registration.status == "done" and geo is not None and error is not None, registration.reason
    assert geo.reference_scene == TRES_CANTOS_REFERENCE, geo.reference_scene
    assert error.mean() <= ERROR_MEAN_M, f"error medio del registro {error.mean():.1f} m"


def test_tres_cantos_con_una_biblioteca_solo_de_la_sierra_oeste_sigue_como_el_escenario_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from wildfire.registration import library

    # Un `library.toml` solo con las escenas de la Sierra Oeste. Lo preparado es lo de siempre.
    sierra_oeste = [e for e in library.library_entries() if e.zone == "sierra-oeste"]
    assert sierra_oeste, "la biblioteca configurada no tiene escenas de la Sierra Oeste"
    config = tmp_path / "library.toml"
    config.write_text(
        "\n".join(
            "[[scene]]\n" + "".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k, v in fields.items())
            for fields in map(dataclasses.asdict, sierra_oeste)
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(library, "CONFIG", config)
    assert library.library_entries() == tuple(sierra_oeste)

    analysis = run_with_sources(TRES_CANTOS, tmp_path / "con-fuentes")
    registration = extra(analysis, "registration")
    report.add(
        ZONES_TABLE,
        "negativa",
        {
            "Caso": TRES_CANTOS.key,
            "Biblioteca": "solo la Sierra Oeste",
            "Registro": f"{registration.status}: {registration.reason}",
            "Error medio (m)": "—",
        },
    )
    assert registration.status == "not_applicable", registration.status
    assert registration.reason is not None and registration.reason.startswith("no reconozco la zona"), (
        registration.reason
    )
    assert analysis.georeference is None
    assert extra(analysis, "map_images").status == "not_applicable"

    # Sigue como el escenario 1: lo mismo que sin fuentes externas, salvo el id, los tiempos y lo que dice qué
    # se pidió (los extras y las fuentes).
    scenario_1 = run_cli(TRES_CANTOS, tmp_path / "sin-fuentes", scale_m=None)
    different = {"id", "timings", "extras", "external_sources"}
    assert analysis.model_dump(exclude=different) == scenario_1.model_dump(exclude=different)


def test_registro_en_el_peor_caso_con_el_24_jul_a_tamano_real():
    """Una zona que no está en la biblioteca: el 24 jul a tamaño real en espejo, que se rechaza contra todas
    las escenas con la SWIR y con la True Color. La carga de la biblioteca va aparte: cuenta en el mapa."""
    from PIL import Image

    from wildfire.registration import LibraryNotPrepared, Rejection, load_library, register

    FIRE.require()
    require_library()
    library = load_library()
    assert not isinstance(library, LibraryNotPrepared), library.reason
    true_color, swir = (np.asarray(Image.open(path).convert("RGB"))[:, ::-1].copy() for path in FIRE.files)
    runs: list[float] = []
    for _ in range(TIMING_RUNS):
        start = time.perf_counter()
        result = register(true_color, swir, library)
        runs.append(time.perf_counter() - start)
        assert isinstance(result, Rejection)
        assert len(result.attempts) == 2 * len(library)  # la SWIR y la True Color contra cada escena
    size = f"{swir.shape[1]} × {swir.shape[0]} px"
    add_timing("Registro en el peor caso", f"{FIRE.key} en espejo ({size})", runs, REGISTER_WORST_S)
    # Si pasa del presupuesto, la prueba no se relaja: se para y se decide qué recortar.
    assert min(runs) <= REGISTER_WORST_S, f"el registro en el peor caso tarda {min(runs):.1f} s"


def test_mapa_del_24_jul_a_tamano_real_en_15_s_tras_el_resultado_basico(tmp_path: Path):
    """Del resultado básico escrito al mapa: el registro (con la carga de la biblioteca y el análisis otra vez
    con la georreferencia), las imágenes del mapa y las escrituras del análisis entre medias. Es lo que tarda
    la CLI menos el resultado básico, que va de los archivos en disco a la carpeta escrita; cuenta también
    leer el análisis de vuelta."""
    runs: list[float] = []
    for i in range(TIMING_RUNS):
        start = time.perf_counter()
        analysis = run_with_sources(FIRE, tmp_path / str(i))
        took = time.perf_counter() - start
        for name in ("registration", "map_images"):
            assert extra(analysis, name).status == "done", f"{name}: {extra(analysis, name).reason}"
        runs.append(took - analysis.timings.total)
    add_timing("Mapa tras el resultado básico", FIRE.key, runs, MAP_AFTER_BASIC_S)
    # Si pasa del presupuesto, la prueba no se relaja: se para y se decide qué recortar.
    assert min(runs) <= MAP_AFTER_BASIC_S, f"el mapa llega {min(runs):.1f} s después del resultado básico"


def add_timing(what: str, case: str, runs: list[float], budget_s: float) -> None:
    two = functools.partial(report.number, decimals=2)
    report.add(
        TIME_TABLE,
        what,
        {
            "Qué": what,
            "Caso": case,
            "Mínimo": f"{two(min(runs))} s",
            "Las pasadas": " · ".join(f"{two(r)} s" for r in runs),
            "Presupuesto": f"{report.number(budget_s, 0)} s",
        },
    )
