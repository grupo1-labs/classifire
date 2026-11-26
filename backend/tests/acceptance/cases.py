"""Casos de aceptación, cómo correrlos por la CLI y sus líneas base."""

import json
import math
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest
from rasterio.features import rasterize
from shapely.geometry import shape

from wildfire.cli import main as cli
from wildfire.core.detectors import LEVEL_CODES, Detection
from wildfire.core.models import Analysis, Feature, Layer, LayerKind

REPO = Path(__file__).resolve().parents[3]
EXTERNAL = REPO / "data/external"
CASES = EXTERNAL / "casos"
EMS = EXTERNAL / "ems-emsr900"
EXPORTS = REPO / "data/cb-exportaciones/2026-07-24"  # las exportaciones reales, en git
BASELINES = Path(__file__).resolve().parents[1] / "baselines"
UPDATE = os.environ.get("WILDFIRE_UPDATE_BASELINES") == "1"

# Los productos de la activación EMSR900 que baja `scripts/descargar_ems.py`, todos con área quemada.
EMSR900 = (
    "AOI01_DEL_M0", "AOI01_FEP_M0", "AOI01_GRA_M0", "AOI02_DEL_M0", "AOI02_DEL_M1", "AOI02_DEL_M2",
    "AOI02_GRA_M0", "AOI03_DEL_M0", "AOI03_DEL_M1", "AOI03_DEL_M2", "AOI03_DEL_M3", "AOI03_DEL_M4",
    "AOI04_GRA_M0", "AOI04_GRA_M1", "AOI05_GRA_M0", "AOI05_GRA_M1", "AOI06_GRA_M0", "AOI07_GRA_M0",
)  # fmt: skip

REGENERATE = "\n    ".join(
    [
        "faltan datos en data/external/. Regenéralos desde la raíz del repo (docs/preparacion.md §4):",
        "uv run scripts/descargar_escenas.py data/external/sentinel2/sierra-oeste-2026 2026-07-16 2026-07-24 "
        "2026-07-26 2026-08-08",
        "uv run scripts/descargar_escenas.py data/external/sentinel2/tres-cantos-2025 2025-08-10 2025-08-13 "
        "--zona tres-cantos",
        "uv run scripts/descargar_ems.py EMSR900 data/external/ems-emsr900",
        "uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-16_S2A "
        "data/external/casos/sierra-oeste-2026-07-16",
        "uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C "
        "data/external/casos/sierra-oeste-2026-07-24",
        "uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2B "
        "data/external/casos/sierra-oeste-2026-07-26_S2B",
        "uv run scripts/generar_casos.py data/external/sentinel2/tres-cantos-2025/2025-08-13_S2B "
        "data/external/casos/tres-cantos-2025-08-13",
    ]
)
RESTORE = (
    "falta en el repo, donde van las exportaciones reales (data/cb-exportaciones/2026-07-24/LEEME.md). "
    "Restáuralas desde la raíz del repo: git restore data/cb-exportaciones/"
)

SCALE_M = 20.0  # la de los casos generados a 20 m; la prueba la da como la daría un mentor
BUDGET_S = 10.0  # ADR 0007: resultado básico, de los archivos en disco a la carpeta escrita

# Las reglas de regresión, las mismas para todas las líneas base.
IOU_DROP = 0.01
AREA_ERR_WORSE = 1.0  # puntos porcentuales
CONTROL_GROWTH = 0.10
CONTROL_MIN_HA = 25.0  # mínimo absoluto: que una línea base casi cero no haga imposible la prueba


@dataclass(frozen=True)
class Case:
    """Un par de imágenes, o unas bandas en bruto, con su `caso.json`, que solo lee la prueba: la aplicación
    nunca lo ve."""

    key: str
    folder: Path
    ext: str  # el de sus archivos: png, jpg o tif
    names: tuple[str, ...] = ("true_color", "swir")  # los archivos, en el orden de la CLI

    @property
    def files(self) -> tuple[Path, ...]:
        return tuple(self.folder / f"{name}.{self.ext}" for name in self.names)

    def require(self) -> None:
        hint = REGENERATE if self.folder.is_relative_to(EXTERNAL) else RESTORE
        for path in (self.folder / "caso.json", *self.files):
            if not path.exists():
                pytest.fail(f"{path}: {hint}", pytrace=False)


def generated(battery: str, name: str, ext: str = "png") -> Case:
    """Un caso de `scripts/generar_casos.py`, p. ej. `generated("sierra-oeste-2026-07-24", "png-lineal")`."""
    return Case(f"{battery}/{name}", CASES / battery / name, ext)


def bands(battery: str) -> Case:
    """Las bandas en bruto de una batería de `scripts/generar_casos.py`: un GeoTIFF multibanda."""
    return Case(f"{battery}/bandas", CASES / battery / "bandas", "tif", ("bandas",))


def exported(name: str, ext: str) -> Case:
    """Una exportación real de Copernicus Browser del 24 jul: `analitica-png`, `basica-png` o `basica-jpg`."""
    return Case(f"cb-exportaciones/2026-07-24/{name}", EXPORTS / name, ext)


FIRE = generated("sierra-oeste-2026-07-24", "png-lineal")
CONTROL = generated("sierra-oeste-2026-07-16", "png-lineal")


def require_ems(product: str) -> None:
    if not list((EMS / product).glob("*_observedEventA_v1.json")):
        pytest.fail(f"{EMS / product}: {REGENERATE}", pytrace=False)


def run_cli(case: Case, out: Path, scale_m: float | None = SCALE_M, external: str = "none") -> Analysis:
    """Analiza el caso por la CLI, como lo haría quien prepara la demo, y espera a los extras. Sin escala,
    como en el reto si nadie la da; `external`, las fuentes externas permitidas (`--external`)."""
    scale = [] if scale_m is None else ["--scale-m", str(scale_m)]
    args = ["analyze", *map(str, case.files), *scale, "--external", external, "-o", str(out)]
    assert cli(args) == 0
    return Analysis.model_validate_json((out / "analysis.json").read_text(encoding="utf-8"))


def layer_of(analysis: Analysis, kind: LayerKind) -> Layer:
    (layer,) = [x for x in analysis.layers if x.kind == kind]
    assert layer.status == "ok" and layer.contours is not None
    return layer


def drawn(features: list[Feature], shape_: tuple[int, int]) -> np.ndarray:
    """Los píxeles que pintan unos polígonos del contrato (regla del centro del píxel, como la web)."""
    if not features:
        return np.zeros(shape_, bool)
    raster = rasterize([shape(f.geometry.model_dump()) for f in features], out_shape=shape_, dtype="uint8")
    assert raster is not None
    return raster.astype(bool)


def layer_mask(
    analysis: Analysis, kind: LayerKind, keep: Callable[[Feature], bool] = lambda _: True
) -> np.ndarray:
    """La máscara de una capa, rasterizada desde los contornos del análisis: la prueba mide lo que ve la web,
    no un estado interno. `keep` elige las zonas, p. ej. sin lo que añade el cierre."""
    layer = layer_of(analysis, kind)
    assert layer.contours is not None
    features = [f for f in layer.contours.pixel.features if keep(f)]
    return drawn(features, (analysis.grid.height, analysis.grid.width))


def contour_mismatch(layer: Layer, detection: Detection) -> int:
    """Los píxeles que los contornos de la capa no reproducen. Cada zona (un nivel con un conjunto de
    motivos), pintada sola, frente a los píxeles de la detección con ese nivel y justo esos motivos; más los
    detectados que no pinta ninguna zona. 0 quiere decir que la web dibuja la detección exacta."""
    assert layer.contours is not None
    shape_ = detection.mask.shape
    covered = np.zeros(shape_, bool)
    off = 0
    for feature in layer.contours.pixel.features:
        zone = detection.level == LEVEL_CODES[feature.properties.level]
        for reason, where in detection.reason_masks.items():
            zone &= where if reason in feature.properties.reasons else ~where
        pixels = drawn([feature], shape_)
        off += int(np.count_nonzero(pixels != zone))
        covered |= pixels
    return off + int(np.count_nonzero(detection.mask & ~covered))


def _iou_drop(value: float, base: float) -> str | None:
    if value >= base - IOU_DROP:
        return None
    return f"la IoU frente a EMS baja de {base:.4f} a {value:.4f}, más de {IOU_DROP}"


def _area_err_worse(value: float, base: float) -> str | None:
    if abs(value) <= abs(base) + AREA_ERR_WORSE:
        return None
    return f"el error de área frente a EMS pasa de {base:+.2f} % a {value:+.2f} %: empeora más de 1 punto"


def _control_growth(value: float, base: float) -> str | None:
    if value <= max(base * (1 + CONTROL_GROWTH), base + CONTROL_MIN_HA):
        return None
    return f"el área quemada del control crece de {base:.0f} a {value:.0f} ha"


# Por métrica, si lo medido empeora frente a la línea base y cómo se dice.
REGRESSION: dict[str, Callable[[float, float], str | None]] = {
    "iou": _iou_drop,
    "area_err_pct": _area_err_worse,
    "area_ha": _control_growth,
    # Nuestra área quemada en toda la imagen un día del incendio no es una regla, sino la huella de lo que se
    # midió: la presentación la compara con el resultado precalculado para saber que la IoU es la de lo que
    # pinta. Cambia con el detector sin que eso sea peor.
    "burned_ha": lambda _value, _base: None,
}


@dataclass(frozen=True)
class Baselines:
    """Una línea base: por fila, sus métricas. `f0.json` está congelada (la del detector de
    referencia); las demás se rehacen con WILDFIRE_UPDATE_BASELINES=1."""

    path: Path
    frozen: bool = False

    def load(self) -> dict[str, dict[str, float]]:
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def save(self, key: str, values: Mapping[str, float]) -> None:
        if self.frozen:
            raise ValueError(f"{self.path.name} está congelada: no se reescribe")
        missing = sorted(k for k, v in values.items() if v is None or math.isnan(v))
        if missing:
            raise ValueError(f"{key}: no se guarda una línea base sin medir ({', '.join(missing)})")
        data = self.load()
        data[key] = {**data.get(key, {}), **{k: round(v, 4) for k, v in values.items()}}
        self.path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
        )

    def get(self, key: str, metric: str) -> float:
        value = self.load().get(key, {}).get(metric)
        if value is None:
            how = (
                "Está congelada: no se mide de nuevo."
                if self.frozen
                else "Mídela con `WILDFIRE_UPDATE_BASELINES=1 make check-full` y súbela con sus cifras."
            )
            pytest.fail(f"No hay línea base de {metric} para {key} en {self.path.name}. {how}", pytrace=False)
        return float(value)

    def check(self, key: str, values: Mapping[str, float]) -> None:
        """Las reglas de regresión, métrica a métrica: falla con todo lo que empeora."""
        worse = [p for metric, v in values.items() if (p := REGRESSION[metric](v, self.get(key, metric)))]
        assert not worse, f"{key}: " + "; ".join(worse)


F0_BASELINES = Baselines(BASELINES / "f0.json", frozen=True)
F1_BASELINES = Baselines(BASELINES / "f1.json")
F2_BASELINES = Baselines(BASELINES / "f2-escenario-2.json")  # el escenario 2, frente a EMS en la UTM local
F2_SCENARIO_3_BASELINES = Baselines(BASELINES / "f2-escenario-3.json")  # el escenario 3, sin fuentes
