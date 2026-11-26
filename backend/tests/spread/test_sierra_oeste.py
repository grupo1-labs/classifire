"""La propagación potencial con los datos reales de la Sierra Oeste, lenta: del 24 al 25 jul frente a
Copernicus EMS, como el protocolo de la app de R04 (§3.2–3.3), y su tiempo.

- La zona es la que baja `scripts/descargar_propagacion.py`; EMS y la escena, los de data/external/.
- La referencia es la de R04 (`datos.perimetros`): el área quemada de EMS de AOI03 del 24 jul (S2C, 11:20 UTC)
  y del 25 (SPOT, 10:28 UTC), acumulada y con las islas de menos de 100 ha rellenas, a 20 m y por mayoría a
  100 m. Se mide en el área nueva y en la zona válida: el AOI del 25, las huellas de las dos imágenes y sin lo
  que EMS no analizó (`calibrar.metricas` y `calibrar.zona_valida`).
- Las semillas: las de R04, la regla de fuego del benchmark (R01) sobre la escena; y las de la app, el fuego
  activo y el área quemada de su análisis de las bandas, que es lo que usará el extra.

R04, con la k transferida de la rejilla fina (0,8017): Jaccard 0,30843, el área ×1,64925 y la exhaustividad
del 62,45 % (`auditoria_revision.json`, `sensibilidad_k.transferidos`).
"""

import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import numpy as np
import numpy.typing as npt
import pytest
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from scipy import ndimage as ndi  # pyright: ignore[reportMissingTypeStubs]

from tests.acceptance.cases import EMS, EXTERNAL, bands, run_cli
from wildfire.core.measures.ground import Ground, lonlat_box
from wildfire.extras.base import layer_levels
from wildfire.spread import ZONES_DIR, K, Spread, Zone, find_zone, load_zone, potential_spread, simulate

pytestmark = pytest.mark.slow

ZONE = ZONES_DIR / "sierra-oeste-2026"
SCENE = EXTERNAL / "sentinel2/sierra-oeste-2026/2026-07-24_S2C/bandas.tif"
BEFORE, AFTER = "AOI03_DEL_M0", "AOI03_DEL_M1"
T0 = datetime(2026, 7, 24, 11, 20, tzinfo=UTC)  # la S2C con la que EMS delineó el 24
T1 = datetime(2026, 7, 25, 10, 28, tzinfo=UTC)  # el SPOT del 25
HOLES_HA = 100
GROUP = 5  # píxeles de 20 m por lado de una celda de 100 m
BoolArray = npt.NDArray[np.bool_]


@dataclass(frozen=True)
class Reference:
    """EMS a 100 m en la malla de la zona: el perímetro corregido antes y después, y la zona válida."""

    before: BoolArray
    after: BoolArray
    valid: BoolArray


@dataclass(frozen=True)
class Metrics:
    jaccard: float
    area_ratio: float
    recall: float
    observed_ha: float
    simulated_ha: float


@pytest.fixture(scope="module")
def zone() -> Zone:
    if not (ZONE / "zona.json").exists():
        pytest.skip(f"falta la zona: uv run scripts/descargar_propagacion.py --zona {ZONE.name}")
    return load_zone(ZONE)


@pytest.fixture(scope="module")
def scene() -> tuple[Ground, dict[str, np.ndarray]]:
    """La cuadrícula de 20 m de la escena del 24 jul y sus B12 y B8A, como las leía R04 (float32 / 10 000)."""
    if not SCENE.exists():
        pytest.skip(f"falta la escena {SCENE}")
    with rasterio.open(SCENE) as src:
        reflectance = {
            name: src.read(i).astype(np.float32) / 10000
            for i, name in enumerate(src.descriptions, 1)
            if name in ("B12", "B8A")
        }
        a, b, c, d, e, f = (float(v) for v in tuple(src.transform)[:6])
        ground = Ground(str(src.crs), (a, b, c, d, e, f), str(src.crs), (20.0, 20.0), 400.0)
    return ground, reflectance


@pytest.fixture(scope="module")
def ems20(scene: tuple[Ground, dict[str, np.ndarray]]) -> dict[str, BoolArray]:
    """Las capas de EMS de las dos fechas a 20 m, los polígonos por el centro del píxel (R04, `datos.ems`)."""
    ground, reflectance = scene
    shape = reflectance["B12"].shape
    to_grid = Transformer.from_crs("OGC:CRS84", ground.crs, always_xy=True)
    layers: dict[str, BoolArray] = {}
    for product in (BEFORE, AFTER):
        for key, name in (
            ("burned", "observedEventA"),
            ("aoi", "areaOfInterestA"),
            ("footprint", "imageFootprintA"),
            ("not_analysed", "notAnalysedA"),
        ):
            path = next((EMS / product).glob(f"*_{name}_v1.json"), None)  # M0 es PRODUCT y M1, MONIT01
            if path is None:
                if key == "not_analysed":
                    continue
                pytest.skip(f"falta {name} de EMS {product}: uv run scripts/descargar_ems.py EMSR900 {EMS}")
            geometries = [
                shapely.transform(
                    shapely.geometry.shape(feature["geometry"]),
                    lambda xy: np.column_stack(to_grid.transform(xy[:, 0], xy[:, 1])),
                )
                for feature in _features(path)
                if feature["geometry"]
            ]
            if geometries:
                raster = rasterize(geometries, shape, transform=rasterio.Affine(*ground.transform))
                layers[f"{product}/{key}"] = cast(np.ndarray, raster).astype(bool)
    return layers


def _features(path: Path) -> list[dict[str, Any]]:
    import json

    return json.loads(path.read_text(encoding="utf-8"))["features"]


def corrected_perimeters(ems: dict[str, BoolArray]) -> tuple[BoolArray, BoolArray]:
    """R04 (`datos.perimetros`), sin completar con S2A (solo el 26 jul lo necesita): lo quemado no se
    «desquema», y las islas interiores de menos de 100 ha se rellenan."""
    out: list[BoolArray] = []
    accumulated = np.zeros_like(ems[f"{BEFORE}/burned"])
    for product in (BEFORE, AFTER):
        perimeter = ems[f"{product}/burned"] | accumulated
        inside = cast(BoolArray, ndi.binary_fill_holes(perimeter)) & ~perimeter  # pyright: ignore[reportUnknownMemberType]
        holes, n = cast(tuple[np.ndarray, int], ndi.label(inside))  # pyright: ignore[reportUnknownMemberType]
        sizes = np.asarray(ndi.sum(np.ones(perimeter.shape), holes, np.arange(1, n + 1))) * 0.04  # pyright: ignore[reportUnknownMemberType]
        perimeter = perimeter | np.isin(holes, 1 + np.flatnonzero(sizes < HOLES_HA))
        out.append(perimeter)
        accumulated = perimeter
    return out[0], out[1]


def majority(mask: BoolArray) -> BoolArray:
    """De 20 m a las celdas de 100 m de la zona: la mitad o más (R04, `reducir(..., "mayoria")`). La zona
    cubre la escena entera: la última fila y columna de celdas cuentan lo que sale de la escena como «no»."""
    ny, nx = (-(-s // GROUP) * GROUP for s in mask.shape)
    padded = np.zeros((ny, nx), bool)
    padded[: mask.shape[0], : mask.shape[1]] = mask
    return padded.reshape(ny // GROUP, GROUP, nx // GROUP, GROUP).mean(axis=(1, 3)) >= 0.5


@pytest.fixture(scope="module")
def reference(ems20: dict[str, BoolArray]) -> Reference:
    before, after = corrected_perimeters(ems20)
    valid = majority(ems20[f"{AFTER}/aoi"])
    for product in (BEFORE, AFTER):
        valid &= majority(ems20[f"{product}/footprint"])
        if f"{product}/not_analysed" in ems20:
            valid &= ~majority(ems20[f"{product}/not_analysed"])
    return Reference(majority(before), majority(after), valid)


def fire_r01(reflectance: dict[str, np.ndarray]) -> BoolArray:
    """El fuego activo con el que sembraba R04: la regla del benchmark (R01, `regla_fuego_con_saturados` sin
    saturados), semillas que crecen 2 pasos por los candidatos y sin trozos de 1 px."""
    r12, r8a = (reflectance[b].astype(np.float64) for b in ("B12", "B8A"))
    valid = np.isfinite(r12) & np.isfinite(r8a) & (r12 >= 0) & (r8a >= 0)
    ratio = np.full(valid.shape, np.inf)
    np.divide(r12, r8a, out=ratio, where=valid & (r8a > 0))
    seeds = (r12 >= 0.35) & (ratio >= 4) & valid
    candidates = (r12 >= 0.25) & (ratio >= 2) & valid
    grown = cast(BoolArray, ndi.binary_dilation(seeds, iterations=2, mask=candidates))  # pyright: ignore[reportUnknownMemberType]
    fire = grown | seeds
    labels, n = cast(tuple[np.ndarray, int], ndi.label(fire, structure=np.ones((3, 3))))  # pyright: ignore[reportUnknownMemberType]
    sizes = np.asarray(ndi.sum(fire, labels, range(1, n + 1)))  # pyright: ignore[reportUnknownMemberType]
    return np.isin(labels, 1 + np.flatnonzero(sizes >= 2))


def metrics(spread: Spread, reference: Reference, minutes: float) -> Metrics:
    """El área nueva simulada hasta `minutes` frente a la observada, en la zona válida
    (`calibrar.metricas`)."""
    observed = reference.after & ~reference.before & reference.valid
    simulated = (spread.arrival_min <= minutes) & ~reference.before & reference.valid
    tp, fp, fn = (observed & simulated).sum(), (~observed & simulated).sum(), (observed & ~simulated).sum()
    return Metrics(
        jaccard=float(tp / max(tp + fp + fn, 1)),
        area_ratio=float(simulated.sum() / max(observed.sum(), 1)),
        recall=float(tp / max(tp + fn, 1)),
        observed_ha=float(observed.sum()),
        simulated_ha=float(simulated.sum()),
    )


INTERVAL_H = (T1 - T0) / timedelta(hours=1)


def test_del_24_al_25_jul_con_las_semillas_de_r04_da_lo_mismo_que_r04(zone, scene, ems20, reference):
    if zone.fuel_source != "mfe":
        pytest.skip("la cifra de R04 es con el combustible del MFE, y esta zona es del plan B (WorldCover)")
    ground, reflectance = scene
    before20, _ = corrected_perimeters(ems20)
    spread = simulate(zone, ground, fire_r01(reflectance), T0, burned=before20, hours=INTERVAL_H, k=K)
    m = metrics(spread, reference, INTERVAL_H * 60)
    print(f"\nR04, k = {K}: {m}")
    assert m.jaccard == pytest.approx(0.30843, abs=0.01)
    assert m.area_ratio == pytest.approx(1.64925, rel=0.05)
    assert m.recall == pytest.approx(0.6245, abs=0.02)


def test_del_24_al_25_jul_con_el_analisis_de_la_app(zone, scene, reference, tmp_path_factory):
    """Las semillas y lo quemado del análisis de las bandas del 24 jul: lo que usa la propagación."""
    ground, reflectance = scene
    analysis = run_cli(bands("sierra-oeste-2026-07-24"), tmp_path_factory.mktemp("analisis"), scale_m=None)
    shape = reflectance["B12"].shape
    fire = layer_levels(analysis, "active_fire", shape) > 0
    burned = layer_levels(analysis, "burned_area", shape) > 0
    spread = simulate(zone, ground, fire, T0, burned=burned, hours=INTERVAL_H, k=K)
    m = metrics(spread, reference, INTERVAL_H * 60)
    print(f"\nla app, k = {K}: {m}")
    assert 0.2 < m.jaccard < 0.4


def test_las_24_h_a_100_m_con_su_sensibilidad_caben_en_el_presupuesto_del_extra(zone, scene, ems20):
    ground, reflectance = scene
    before20, _ = corrected_perimeters(ems20)
    fire = fire_r01(reflectance)
    start = time.perf_counter()
    single = simulate(zone, ground, fire, T0, burned=before20)
    one = time.perf_counter() - start
    start = time.perf_counter()
    spread = potential_spread(zone, ground, fire, T0, burned=before20)
    three = time.perf_counter() - start
    start = time.perf_counter()
    isochrones = spread.central.isochrones()
    lines = time.perf_counter() - start
    areas = [round(s.new_area_ha(24)) for s in (spread.low, spread.central, spread.high)]
    print(
        f"\n24 h a 100 m: {one:.1f} s una k; {three:.1f} s las tres; isocronas {lines:.2f} s; "
        f"área nueva a 24 h (k baja, central, alta): {areas} ha"
    )
    assert np.array_equal(single.arrival_min, spread.central.arrival_min)
    assert areas[0] <= areas[1] <= areas[2]
    assert len(isochrones) == 24 and isochrones[-1].rings
    assert one < 10


def test_la_zona_se_encuentra_con_la_caja_de_la_imagen(zone, scene):
    # Lo que hará el extra: buscar la zona que cubre la imagen. La malla de la zona cubre la escena entera.
    ground, reflectance = scene
    height, width = reflectance["B12"].shape
    corners = np.array([[0.0, 0.0], [width, 0.0], [width, height], [0.0, height]])
    found = find_zone(ZONES_DIR, lonlat_box(ground.lonlat(corners)), T0)
    assert found is not None and found.name == zone.name
