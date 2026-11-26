"""Seam del registro con datos reales: los tres pares oficiales, las exportaciones de Copernicus Browser,
Tres Cantos y el peor caso.

Se lanzan con `make check-full`. Si faltan los datos, fallan con el comando que los regenera.
"""

import json
import time
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pytest
from PIL import Image

from tests.registration.synthetic import error_m
from wildfire.core.measures.ground import LONLAT, Box, lonlat_box, reproject, utm_crs
from wildfire.registration import (
    LibraryNotPrepared,
    MissingScene,
    ReferenceScene,
    Registration,
    Rejection,
    load_library,
    prepare_library,
    register,
)

pytestmark = pytest.mark.slow

REPO = Path(__file__).resolve().parents[3]
RETO = REPO / "data/reto"
EXPORTS = REPO / "data/cb-exportaciones/2026-07-24"
TRES_CANTOS = REPO / "data/external/casos/tres-cantos-2025-08-13/cb-por-defecto-60m-jpg"

REGENERATE = "\n    ".join(
    [
        "faltan datos en data/external/. Regenéralos desde la raíz del repo (docs/preparacion.md §4):",
        "uv run scripts/descargar_escenas.py data/external/sentinel2/sierra-oeste-2026 2026-07-16 2026-08-08",
        "uv run scripts/descargar_escenas.py data/external/sentinel2/tres-cantos-2025 2025-08-10 2025-08-13 "
        "--zona tres-cantos",
        "uv run scripts/descargar_escenas.py data/external/sentinel2/la-mierla-2026 2026-07-06 "
        "--zona la-mierla --resolucion 60",
        "uv run scripts/descargar_escenas.py data/external/sentinel2/niebla-2026 2026-08-05 "
        "--zona niebla --resolucion 60",
        "uv run scripts/generar_casos.py data/external/sentinel2/tres-cantos-2025/2025-08-13_S2B "
        "data/external/casos/tres-cantos-2025-08-13",
    ]
)


class Expected(NamedTuple):
    """Lo que se espera del registro de un par oficial: lo que dio la sonda del triaje del 15 oct, con el
    código de main y cada escena preparada aparte (`research/prototipos/triaje-15-oct/generalizacion/`). La
    escena de referencia que lo sitúa, sus inliers, su residuo, la escala y la caja de la imagen en lon/lat
    (oeste, sur, este, norte)."""

    reference_scene: str
    inliers: int
    residual_m: float
    scale_m: float
    box: tuple[float, float, float, float]


OFFICIAL_PAIRS = {
    "madrid-avila": Expected("Sierra Oeste 16 jul", 1456, 10.9, 12.35, (-4.9370, 40.1301, -3.4881, 40.8117)),
    "la-mierla-guadalajara": Expected(
        "La Mierla 6 jul", 1623, 19.4, 24.3, (-3.4205, 40.9252, -2.6961, 41.2628)
    ),
    "niebla-huelva": Expected("Niebla 5 ago", 1160, 17.8, 12.8, (-6.8413, 37.3996, -6.4790, 37.5774)),
}
# Unos 300 m: el borde sur de Ávila-Madrid, registrada contra La Mierla (118 inliers), caía a 800 m del bueno.
BOX_TOLERANCE_DEG = 0.003


def read_rgb(path: Path) -> np.ndarray:
    if not path.exists():
        pytest.fail(f"{path}: {REGENERATE}", pytrace=False)
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))  # los PNG de Copernicus Browser llegan en RGBA


def pair(folder: Path) -> tuple[np.ndarray, np.ndarray]:
    ext = "jpg" if (folder / "swir.jpg").exists() else "png"
    return read_rgb(folder / f"true_color.{ext}"), read_rgb(folder / f"swir.{ext}")


def official_pair(folder: Path) -> tuple[np.ndarray, np.ndarray]:
    """La True Color y la SWIR de un par oficial, como las bajó la organización de Copernicus Browser."""
    return read_rgb(next(folder.glob("*_True_color.jpg"))), read_rgb(next(folder.glob("*_SWIR.jpg")))


def lonlat(result: Registration, xy: np.ndarray) -> np.ndarray:
    """De píxeles continuos de la SWIR a lon/lat, con la georreferencia del registro."""
    a, b, c, d, e, f = result.transform
    return reproject(
        result.crs, LONLAT, np.c_[a * xy[:, 0] + b * xy[:, 1] + c, d * xy[:, 0] + e * xy[:, 1] + f]
    )


def box(result: Registration, swir: np.ndarray) -> Box:
    """La caja en lon/lat de las cuatro esquinas de la imagen."""
    h, w = swir.shape[:2]
    return lonlat_box(lonlat(result, np.array([[0.0, 0.0], [w, 0.0], [w, h], [0.0, h]])))


def scale_m(result: Registration, swir: np.ndarray) -> float:
    """Los metros por píxel en el centro de la imagen, en su UTM: la media del ancho y el alto del píxel."""
    cx, cy = swir.shape[1] / 2, swir.shape[0] / 2
    center_and_steps = lonlat(result, np.array([[cx, cy], [cx + 1, cy], [cx, cy + 1]]))
    lon, lat = center_and_steps[0].tolist()
    meters = reproject(LONLAT, utm_crs(lon, lat), center_and_steps)
    return float(np.linalg.norm(meters[1:] - meters[0], axis=1).mean())


def errors(result: Registration, crs: str, transform: list[float], swir: np.ndarray) -> np.ndarray:
    """Distancia en metros a la caja verdadera, en una rejilla de 15 × 15 puntos sobre la imagen."""
    a, b, c, d, e, f = transform
    return error_m(result, (crs, (a, b, c, d, e, f)), swir.shape[1], swir.shape[0], samples=15)


def assert_stops_at(result: Registration, library: tuple[ReferenceScene, ...], name: str) -> None:
    """La SWIR se probó contra las escenas en el orden de la lista hasta `name`, la primera aceptada."""
    names = [scene.name for scene in library]
    tried = names[: names.index(name) + 1]
    assert [(t.reference_scene, t.image, t.accepted) for t in result.attempts] == [
        (n, "swir", n == name) for n in tried
    ]


@pytest.fixture(scope="module")
def prepared(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """La biblioteca configurada, preparada desde cero en una carpeta temporal."""
    out = tmp_path_factory.mktemp("reference_library")
    try:
        prepare_library(out_dir=out)
    except MissingScene as error:
        pytest.fail(f"{error}\n{REGENERATE}", pytrace=False)
    return out


@pytest.fixture(scope="module")
def library(prepared: Path) -> tuple[ReferenceScene, ...]:
    result = load_library(out_dir=prepared)
    assert not isinstance(result, LibraryNotPrepared), result.reason
    return result


@pytest.mark.parametrize("folder", list(OFFICIAL_PAIRS))
def test_situa_cada_par_oficial_en_su_escena_como_la_sonda_del_triaje(library, folder):
    expected = OFFICIAL_PAIRS[folder]
    true_color, swir = official_pair(RETO / folder)
    result = register(true_color, swir, library)
    assert not isinstance(result, Rejection), result.reason
    assert_stops_at(result, library, expected.reference_scene)
    assert box(result, swir) == pytest.approx(expected.box, abs=BOX_TOLERANCE_DEG)
    assert scale_m(result, swir) == pytest.approx(expected.scale_m, rel=0.02)
    assert result.inliers >= expected.inliers / 2
    assert result.residual_m <= 1.5 * expected.residual_m


@pytest.mark.parametrize("download", ["analitica-png", "basica-png", "basica-jpg"])
def test_situa_las_exportaciones_reales_del_24_jul_frente_a_su_caja(library, download):
    folder = EXPORTS / download
    case = json.loads((folder / "caso.json").read_text(encoding="utf-8"))
    true_color, swir = pair(folder)
    result = register(true_color, swir, library)
    assert isinstance(result, Registration)
    assert_stops_at(result, library, "Sierra Oeste 16 jul")
    error = errors(result, case["crs_nativo"], case["transform_nativo"], swir)
    assert error.mean() <= 30, error.mean()
    assert error.max() <= 60, error.max()


def tres_cantos_truth() -> tuple[str, list[float]]:
    case = json.loads((TRES_CANTOS / "caso.json").read_text(encoding="utf-8"))
    return case["crs"], case["transform"]


def test_situa_tres_cantos_13_ago_contra_tres_cantos_10_ago(library):
    # El render por defecto de Copernicus Browser a 60 m y en JPG: la variante más parecida a lo que darán
    true_color, swir = pair(TRES_CANTOS)
    result = register(true_color, swir, library)
    assert isinstance(result, Registration)
    assert_stops_at(result, library, "Tres Cantos 10 ago")  # las de la Sierra Oeste van antes y se rechazan
    assert errors(result, *tres_cantos_truth(), swir).mean() <= 30


def test_rechaza_tres_cantos_con_una_biblioteca_solo_de_la_sierra_oeste(library):
    true_color, swir = pair(TRES_CANTOS)
    result = register(true_color, swir, [s for s in library if s.name.startswith("Sierra Oeste")])
    assert isinstance(result, Rejection)
    assert result.reason.startswith("no reconozco la zona (mejor candidata: Sierra Oeste")


def test_el_peor_caso_con_toda_la_biblioteca_rechazada_tarda_5_s_como_mucho(library):
    # Una zona que no está en la biblioteca: la básica del 24 jul en espejo. La carga de la biblioteca va
    # aparte, en su fixture: en la aplicación cuenta en los 15 s del extra. Vale la mejor de 3 medidas,
    # porque con el portátil cargado una sola daba rojo.
    true_color, swir = (image[:, ::-1].copy() for image in pair(EXPORTS / "basica-jpg"))
    seconds: list[float] = []
    for _ in range(3):
        start = time.perf_counter()
        result = register(true_color, swir, library)
        seconds.append(time.perf_counter() - start)
        assert isinstance(result, Rejection)
        assert len(result.attempts) == 2 * len(library)  # la SWIR y la True Color contra cada escena
    assert min(seconds) <= 5, seconds
