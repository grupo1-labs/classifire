"""Seam de lectura con datos reales del 24 jul.

- Las exportaciones de Copernicus Browser, que están en git: van en la suite rápida, así que las ve la CI. Son
  lo más parecido a la entrada del reto.
- Los casos de data/external/, que solo están en local: marcados `slow`.
"""

import io
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from wildfire.core.analysis import analyze
from wildfire.core.detectors import ActiveFire, Detection, DetectionContext
from wildfire.core.models import ImageRef, Images
from wildfire.core.scene import ImageFormat, Render, RenderName, Scene
from wildfire.core.timing import Stopwatch
from wildfire.inputs import InputFile, load_png_pair

REPO = Path(__file__).resolve().parents[3]
ALL_CASES = REPO / "data/external/casos"  # una carpeta por escena
CASES = ALL_CASES / "sierra-oeste-2026-07-24"
EXPORTS = REPO / "data/cb-exportaciones/2026-07-24"  # las de Copernicus Browser de verdad (R12)
REGENERATE = "faltan los casos de prueba: regenera data/external/ con los comandos de docs/preparacion.md §4"


def slow(*values: object):
    """Un caso de data/external/: solo en local, con las lentas."""
    return pytest.param(*values, marks=pytest.mark.slow)


def load_folder(folder: Path) -> Scene:
    """El par de la carpeta, en PNG o en JPG, como lo subiría alguien."""
    files = {p.stem: p for p in folder.glob("*") if p.stem in ("true_color", "swir")}
    assert set(files) == {"true_color", "swir"}, f"{folder}: {REGENERATE}"
    tc, sw = (InputFile(files[r].name, files[r].read_bytes()) for r in ("true_color", "swir"))
    return load_png_pair(tc, sw)


def bar_rows(folder: Path) -> int:
    """Las filas de la barra de la descarga básica que apunta el caso.json del 03 (R12); 0 en la analítica."""
    return json.loads((folder / "caso.json").read_text(encoding="utf-8"))["barra_superior_filas"]


def recompressed(folder: Path, quality: int) -> tuple[InputFile, InputFile]:
    """El par PNG de la carpeta vuelto a guardar en JPEG con esa calidad, como lo haría quien lo recomprima:
    con Pillow y su submuestreo del color por defecto (4:2:0)."""

    def jpeg(role: str) -> InputFile:
        buf = io.BytesIO()
        Image.open(folder / f"{role}.png").convert("RGB").save(buf, "JPEG", quality=quality)
        return InputFile(f"{role}.jpg", buf.getvalue())

    return jpeg("true_color"), jpeg("swir")


def fire_px(scene: Scene) -> int:
    """Los píxeles de fuego activo de la escena."""
    detection = ActiveFire().detect(scene, DetectionContext())
    assert isinstance(detection, Detection)
    return int(detection.mask.sum())


@pytest.mark.slow
def test_el_caso_png_lineal_real_da_la_escena_esperada():
    scene = load_folder(CASES / "png-lineal")
    assert (scene.width, scene.height) == (3864, 2564)
    assert set(scene.bands) == {"B02", "B03", "B04", "B8A", "B12"}
    assert 0.9 < scene.valid.mean() <= 1.0
    assert scene.clipped["B12"].any()  # las llamas del 24 jul recortan el SWIR
    assert all(float(np.nanmax(b)) <= 0.4 + 1e-6 for b in scene.bands.values())


@pytest.mark.parametrize(
    ("folder", "true_color", "swir", "fmt"),
    [
        slow(CASES / "png-lineal", "linear", "linear", "png"),
        slow(CASES / "cb-por-defecto", "cb_optimized", "hcv", "png"),
        slow(CASES / "cb-por-defecto-jpg", "cb_optimized", "hcv", "jpeg"),
        slow(CASES / "cb-por-defecto-60m", "cb_optimized", "hcv", "png"),
        slow(CASES / "true-color-hoc", "hoc", "linear", "png"),
        # Lineales con el pico más cerca de 0,1: JPEG, y una True Color reescalada antes de detectar.
        slow(CASES / "jpg", "linear", "linear", "jpeg"),
        slow(CASES / "tamanos-distintos", "linear", "linear", "png"),
        slow(CASES / "recorte-reescalado", "linear", "linear", "png"),
        (EXPORTS / "analitica-png", "cb_optimized", "hcv", "png"),
        (EXPORTS / "basica-png", "cb_optimized", "hcv", "png"),
        (EXPORTS / "basica-jpg", "cb_optimized", "hcv", "jpeg"),
    ],
    ids=lambda x: x.name if isinstance(x, Path) else None,
)
def test_el_render_detectado_es_el_de_la_exportacion(
    folder: Path, true_color: RenderName, swir: RenderName, fmt: ImageFormat
):
    scene = load_folder(folder)
    assert scene.true_color.render == Render(true_color, "detected")
    assert scene.swir.render == Render(swir, "detected")
    assert scene.true_color.format == scene.swir.format == fmt


def test_la_basica_recomprimida_a_calidad_75_sale_con_la_swir_por_defecto_y_conserva_el_fuego():
    # Recomprimida, el pico de 255 de su SWIR hcv sube de 0,055 (calidad 92, la de Copernicus Browser) a
    # 0,132. Con el 0,1 de PNG salía lineal: un B12 en 255 valía 0,40 en vez de 0,8, no sembraba (con la SWIR
    # lineal, un 255 no siembra) y el fuego caía de 1301 px a 151. Se compara con la calidad 92 y no con el
    # PNG (2590 px): el JPEG ya quita casi la mitad del fuego con cualquier render (el aviso fijo del JPEG).
    scene = load_png_pair(*recompressed(EXPORTS / "basica-png", 75))
    assert scene.swir.render == Render("hcv", "detected")
    assert fire_px(scene) >= 0.8 * fire_px(load_png_pair(*recompressed(EXPORTS / "basica-png", 92)))


@pytest.mark.slow
def test_una_swir_lineal_recomprimida_a_calidad_75_sigue_saliendo_lineal():
    # Su pico de 255 da 0,40–0,42 con cualquier calidad de 50 a 95: lejos del 0,25 de la SWIR en JPEG.
    scene = load_png_pair(*recompressed(CASES / "png-lineal", 75))
    assert scene.swir.render == Render("linear", "detected")


@pytest.mark.slow
def test_ninguna_swir_en_jpeg_de_los_casos_cambia_de_render():
    # Las únicas a las que mira el umbral de la SWIR en JPEG. La lineal con el pico más bajo es la del 26 jul
    # (0,36), y la hcv con el más alto, la de 60 m del 26 jul con S2B (0,024). El render esperado es el que
    # describe el caso.json. Las exportaciones reales van en la prueba del render de cada exportación.
    folders = sorted(p.parent for p in ALL_CASES.glob("*/*/swir.jpg"))
    assert folders, REGENERATE
    for folder in folders:
        described = json.loads((folder / "caso.json").read_text(encoding="utf-8"))["swir"]
        swir: RenderName = "hcv" if "HighlightCompressVisualizer" in described else "linear"
        assert load_folder(folder).swir.render == Render(swir, "detected"), folder.relative_to(REPO)


@pytest.mark.parametrize("folder", ["basica-png", "basica-jpg"])
def test_la_descarga_basica_real_deja_fuera_la_barra_y_los_rotulos(folder: str):
    scene = load_folder(EXPORTS / folder)
    rows = bar_rows(EXPORTS / folder)
    assert rows == 36
    assert not scene.valid[:rows].any() and scene.valid[rows:].mean() > 0.9
    assert scene.overlay is not None and not scene.overlay[:rows].any()
    assert 0.02 < scene.overlay.mean() < 0.035  # rótulos, escala y créditos: 2,97 % en PNG y 2,70 % en JPG
    (warning,) = scene.warnings
    assert warning.startswith(f"Descarga básica: se excluyen la barra ({rows} filas) y los rótulos (")


def test_la_descarga_analitica_real_no_trae_nada_dibujado_encima():
    folder = EXPORTS / "analitica-png"
    scene = load_folder(folder)
    assert scene.overlay is None and scene.warnings == ()
    # Solo deja fuera el negro de relleno (80 px de la True Color): ni barra ni rótulos.
    tc, sw = (np.asarray(Image.open(folder / f"{n}.png").convert("RGB")) for n in ("true_color", "swir"))
    np.testing.assert_array_equal(scene.valid, ~((tc == 0).all(-1) | (sw == 0).all(-1)))


@pytest.mark.parametrize("folder", ["basica-png", "analitica-png"])
def test_el_analisis_de_una_exportacion_real_da_las_tres_capas_y_nada_en_la_barra(folder: str):
    scene = load_folder(EXPORTS / folder)
    refs = {
        name: ImageRef(path=name, width=scene.width, height=scene.height) for name in ("true_color", "swir")
    }
    analysis = analyze(scene, analysis_id="0" * 16, images=Images(**refs), stopwatch=Stopwatch())
    assert {layer.kind: layer.status for layer in analysis.layers} == {
        "active_fire": "ok",
        "burned_area": "ok",
        "smoke": "ok",
    }
    # El aviso de la carga llega al análisis: la básica trae la barra y los rótulos, y la analítica, no.
    basic = [w for w in analysis.warnings if w.startswith("Descarga básica: se excluyen la barra (36 filas)")]
    assert len(basic) == (folder == "basica-png")
    # Nada en la barra: ningún contorno sube de su borde de abajo (el píxel de la fila r va de r a r + 1).
    rows = bar_rows(EXPORTS / folder)
    for layer in analysis.layers:
        assert layer.contours is not None and layer.contours.pixel.features, layer.kind
        top = min(
            y
            for feature in layer.contours.pixel.features
            for polygon in feature.geometry.coordinates
            for ring in polygon
            for _, y in ring
        )
        assert top >= rows, layer.kind
