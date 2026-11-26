"""Seam de lectura: el par de composiciones en GeoTIFF (escenario 3), de 8 bits o float32.

Es el par del escenario 1 más la georreferencia del archivo: el oráculo es la escena del PNG equivalente.
"""

import warnings
from datetime import date, time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from tests.inputs.synthetic import (
    BANDS,
    SWIR,
    TRUE_COLOR,
    composite,
    encode,
    pair_dn,
    reflectance,
    render,
    to_dn,
)
from wildfire import cli
from wildfire.core.models import AcquisitionDate, AcquisitionTime, Analysis, Layer, LayerKind
from wildfire.core.scene import Georeference, Render, RenderName, Scene
from wildfire.inputs import InputFile, UnsupportedInput, load, load_png_pair
from wildfire.inputs.geotiff_pair import load_geotiff_pair
from wildfire.pipeline import read_analysis, resume_analysis, run_analysis

UTM = "EPSG:32630"
UTM_20M = (20.0, 0.0, 333900.0, 0.0, -20.0, 4496200.0)
# Un CRS local, de ingeniería: tiene metros, pero no se puede pasar a longitud y latitud.
LOCAL_CS = 'LOCAL_CS["Arbitrario",UNIT["metre",1],AXIS["Easting",EAST],AXIS["Northing",NORTH]]'


def geotiff(
    rgb: np.ndarray, crs: str | None = UTM, transform=UTM_20M, tags: dict[str, str] | None = None
) -> bytes:
    """(alto, ancho, bandas) → un GeoTIFF, como el de 3 bandas que exporta Copernicus Browser. Con 4 bandas,
    la cuarta es el alfa. Sin CRS ni afín, un TIFF sin georreferencia. `tags`, sus metadatos."""
    from rasterio.errors import NotGeoreferencedWarning
    from rasterio.io import MemoryFile
    from rasterio.transform import Affine

    warnings.simplefilter("ignore", NotGeoreferencedWarning)  # el TIFF sin georreferencia, a propósito
    h, w, count = rgb.shape
    profile = {"driver": "GTiff", "width": w, "height": h, "count": count, "dtype": rgb.dtype.name}
    if count == 4:
        profile |= {"photometric": "RGB", "alpha": "YES"}
    if transform is not None:
        profile |= {"transform": Affine(*transform)}
    with MemoryFile() as memory:
        with memory.open(**profile, crs=crs) as dst:
            dst.write(rgb.transpose(2, 0, 1))
            if tags:
                dst.update_tags(**tags)
        return memory.read()


def huge_geotiff(rgb: np.ndarray, width: int = 8001, height: int = 8000) -> bytes:
    """Un GeoTIFF de `width` × `height` px con `rgb` en la esquina de arriba a la izquierda y nada más
    escrito: unos 200 kB, aunque leerlo entero pide la imagen entera."""
    from rasterio.io import MemoryFile
    from rasterio.transform import Affine

    h, w, count = rgb.shape
    tiles = {"tiled": True, "blockxsize": 256, "blockysize": 256, "SPARSE_OK": True}
    profile = {"driver": "GTiff", "width": width, "height": height, "count": count, "dtype": rgb.dtype.name}
    with MemoryFile() as memory:
        with memory.open(**profile, **tiles, crs=UTM, transform=Affine(*UTM_20M)) as dst:
            dst.write(rgb.transpose(2, 0, 1), window=((0, h), (0, w)))
        return memory.read()


def pair(tc: bytes, sw: bytes, ext: str) -> tuple[InputFile, InputFile]:
    return InputFile(f"true_color.{ext}", tc), InputFile(f"swir.{ext}", sw)


def assert_same_scene(scene: Scene, png: Scene) -> None:
    """Todo lo que sale de los píxeles es igual; cambian el formato y la georreferencia."""
    assert scene.bands.keys() == png.bands.keys()
    for name, band in png.bands.items():
        np.testing.assert_array_equal(scene.bands[name], band, err_msg=name)
        np.testing.assert_array_equal(scene.clipped[name], png.clipped[name], err_msg=name)
        np.testing.assert_array_equal(scene.saturated[name], png.saturated[name], err_msg=name)
    np.testing.assert_array_equal(scene.valid, png.valid)
    assert (scene.true_color.render, scene.swir.render) == (png.true_color.render, png.swir.render)
    assert (scene.radiometry, scene.render, scene.scale_m) == (png.radiometry, png.render, png.scale_m)
    assert (scene.width, scene.height, scene.swir_composite) == (png.width, png.height, png.swir_composite)


def test_un_geotiff_de_8_bits_da_la_escena_del_png_mas_la_georreferencia_del_archivo():
    tc, sw = pair_dn(reflectance())  # True Color L2A optimizado y SWIR hcv, los de Copernicus Browser
    png = load_png_pair(*pair(encode(tc), encode(sw), "png"), scale_m=25)
    scene = load_geotiff_pair(*pair(geotiff(tc), geotiff(sw), "tif"), scale_m=25)
    assert_same_scene(scene, png)
    assert scene.georeference == Georeference(UTM, UTM_20M, "file")
    assert (scene.true_color.format, scene.swir.format) == ("tiff", "tiff")
    assert (scene.true_color.name, scene.swir.name) == ("true_color.tif", "swir.tif")


def float_pair(refl: np.ndarray, tc: RenderName, sw: RenderName) -> tuple[np.ndarray, np.ndarray]:
    """Los valores de cada render sin pasar a 8 bits, como el TIFF float32 de la descarga analítica."""
    return (
        render(tc, composite(refl, TRUE_COLOR)).astype(np.float32),
        render(sw, composite(refl, SWIR)).astype(np.float32),
    )


def test_un_geotiff_float32_da_la_reflectancia_sin_el_escalon_de_8_bits():
    refl = reflectance()
    tc, sw = float_pair(refl, "cb_optimized", "hcv")
    png = load_png_pair(*pair(encode(to_dn(tc)), encode(to_dn(sw)), "png"))
    scene = load_geotiff_pair(*pair(geotiff(tc), geotiff(sw), "tif"))
    assert (scene.true_color.render, scene.swir.render) == (png.true_color.render, png.swir.render)
    np.testing.assert_array_equal(scene.valid, png.valid)
    for name in ("B04", "B03", "B02", "B8A", "B12"):
        exact = ~scene.clipped[name]
        error = np.abs(scene.bands[name] - refl[..., BANDS.index(name)])[exact]
        assert error.max() < 1e-4, name
    # En 8 bits, por encima de la rodilla de hcv un DN vale 0,02 de reflectancia.
    assert np.abs(png.bands["B12"] - refl[..., BANDS.index("B12")]).max() > 5e-3


def test_en_float32_lo_que_pasa_de_1_no_es_recorte():
    refl = reflectance()  # su cuarto claro (0,3–0,6) pasa de 1 con el lineal ×2,5
    tc, sw = float_pair(refl, "linear", "linear")
    assert sw.max() > 1
    scene = load_geotiff_pair(*pair(geotiff(tc), geotiff(sw), "tif"))
    assert (scene.true_color.render, scene.swir.render) == (Render("linear", "detected"),) * 2
    assert not any(mask.any() for mask in scene.clipped.values())
    np.testing.assert_allclose(scene.bands["B12"], refl[..., BANDS.index("B12")], atol=1e-6)


def test_en_float32_el_tope_de_hcv_si_es_recorte():
    refl = reflectance()
    refl[:10, :10, BANDS.index("B12")] = 0.9  # pasa de ρ = 0,8: hcv lo deja en 1
    tc, sw = float_pair(refl, "cb_optimized", "hcv")
    scene = load_geotiff_pair(*pair(geotiff(tc), geotiff(sw), "tif"))
    clipped = np.zeros(scene.valid.shape, bool)
    clipped[:10, :10] = True
    np.testing.assert_array_equal(scene.clipped["B12"], clipped)


def test_el_alfa_del_archivo_marca_lo_que_no_es_valido():
    tc, sw = pair_dn(reflectance())
    alpha = np.full((*tc.shape[:2], 1), 255, np.uint8)
    alpha[:5] = 0  # las cinco primeras filas, transparentes
    scene = load_geotiff_pair(*pair(geotiff(np.concatenate([tc, alpha], axis=2)), geotiff(sw), "tif"))
    assert not scene.valid[:5].any() and scene.valid[5:].all()


@pytest.mark.filterwarnings("error::RuntimeWarning")
def test_en_float32_lo_que_no_es_un_numero_no_es_valido():
    tc, sw = float_pair(reflectance(), "cb_optimized", "hcv")
    sw[:3, :3] = np.nan  # sin nodata declarado
    sw[3, 3] = np.inf
    scene = load_geotiff_pair(*pair(geotiff(tc), geotiff(sw), "tif"))
    assert not scene.valid[:3, :3].any() and not scene.valid[3, 3]
    assert all(np.isfinite(band[scene.valid]).all() for band in scene.bands.values())


def test_una_true_color_de_otro_tamano_sobre_la_misma_zona_va_a_la_rejilla_de_la_swir_como_en_el_png():
    tc, _ = pair_dn(reflectance(200, 400))  # a 10 m
    _, sw = pair_dn(reflectance(100, 200))  # a 20 m, sobre la misma zona
    tc_10m = (10.0, 0.0, 333900.0, 0.0, -10.0, 4496200.0)
    png = load_png_pair(*pair(encode(tc), encode(sw), "png"))
    scene = load_geotiff_pair(*pair(geotiff(tc, transform=tc_10m), geotiff(sw), "tif"))
    assert_same_scene(scene, png)
    assert scene.georeference == Georeference(UTM, UTM_20M, "file")  # la de la SWIR
    assert (scene.true_color.width, scene.true_color.height) == (400, 200)


def test_la_fecha_y_la_hora_de_adquisicion_salen_de_los_metadatos_del_par():
    tc, sw = pair_dn(reflectance())
    acquired = {"SENSING_TIME": "2026-07-24T11:20:08.921Z"}
    scene = load(list(pair(geotiff(tc), geotiff(sw, tags=acquired), "tif")))
    assert scene.acquisition_date == AcquisitionDate(
        value=date(2026, 7, 24), source="file", time=AcquisitionTime(utc=time(11, 20, 8), source="file")
    )
    assert load(list(pair(geotiff(tc), geotiff(sw), "tif"))).acquisition_date is None


def test_si_no_cubren_la_misma_zona_no_se_admite():
    tc, sw = pair_dn(reflectance())
    moved = (20.0, 0.0, 333920.0, 0.0, -20.0, 4496200.0)  # un píxel al este
    with pytest.raises(UnsupportedInput, match="no cubren la misma zona"):
        load_geotiff_pair(*pair(geotiff(tc), geotiff(sw, transform=moved), "tif"))


@pytest.mark.parametrize(
    ("swir", "problem"),
    [
        (geotiff(np.zeros((4, 4, 3), np.uint8), crs=None), "no trae CRS"),
        (geotiff(np.zeros((4, 4, 3), np.uint8), crs=LOCAL_CS), "trae un CRS que no se sitúa en el mapa"),
        (geotiff(np.zeros((4, 4, 3), np.uint8), transform=None), "no trae la afín"),
        (geotiff(np.zeros((4, 4, 3), np.float64)), "es de tipo float64"),
        (geotiff(np.zeros((4, 4, 1), np.float32)), "tiene 1 banda"),
        (b"no es un tiff", "no se puede leer"),
    ],
    ids=["sin CRS", "CRS local", "sin afín", "float64", "una banda", "no es un TIFF"],
)
def test_lo_que_no_es_un_par_geotiff_dice_que_falla(swir: bytes, problem: str):
    tc = geotiff(np.zeros((4, 4, 3), np.uint8))
    with pytest.raises(UnsupportedInput, match=f"La SWIR \\(swir.tif\\) {problem}"):
        load_geotiff_pair(*pair(tc, swir, "tif"))


def test_el_analisis_guarda_imagenes_que_el_visor_sabe_abrir_y_se_puede_rehacer(tmp_path):
    tc, sw = pair_dn(reflectance())
    folder = tmp_path / "analisis"
    analysis = run_analysis(pair(geotiff(tc), geotiff(sw), "tif"), None, folder)
    assert analysis.georeference is not None and analysis.georeference.source == "file"
    assert analysis.input_quality.format.value == "TIFF"
    for ref in (analysis.images.true_color, analysis.images.swir):
        with Image.open(folder / ref.path) as image:  # un navegador no abre un TIFF
            assert image.format in ("PNG", "JPEG") and image.size == (ref.width, ref.height)
    # Tras un reinicio se rehace desde la carpeta: con los TIFF, no con las imágenes del visor.
    again = resume_analysis(folder)
    assert again.model_dump(exclude={"timings", "extras"}) == analysis.model_dump(
        exclude={"timings", "extras"}
    )


# --- Con datos reales del 24 jul (lentas) ----------------------------------------------------------

REPO = Path(__file__).resolve().parents[3]
CASES = REPO / "data/external/casos/sierra-oeste-2026-07-24"
ANALYTIC_PNG = REPO / "data/cb-exportaciones/2026-07-24/analitica-png"
ANALYTIC_F32 = REPO / "data/external/cb-exportaciones"  # los TIFF float32 de R12, solo en local
REGENERATE = "faltan los casos de prueba: regenera data/external/ con los comandos de docs/preparacion.md §4"


def analyze_cli(tc: Path, sw: Path, out: Path, *options: str) -> Analysis:
    """Por la CLI, como lo analizaría quien prepara la demo."""
    for path in (tc, sw):
        assert path.exists(), f"{path}: {REGENERATE}"
    assert cli.main(["analyze", str(tc), str(sw), "-o", str(out), *options]) == 0
    analysis = read_analysis(out)
    assert analysis is not None
    return analysis


def layer(analysis: Analysis, kind: LayerKind) -> Layer:
    return next(layer for layer in analysis.layers if layer.kind == kind)


def assert_same_hectares(analysis: Analysis, reference: Analysis, rel: float) -> None:
    for kind in ("active_fire", "burned_area", "smoke"):
        got, expected = layer(analysis, kind).measures, layer(reference, kind).measures
        assert got is not None and expected is not None
        assert got.area.unit == expected.area.unit == "ha"
        assert got.area.value == pytest.approx(expected.area.value, rel=rel), kind


@pytest.mark.slow
def test_el_geotiff_de_8_bits_del_24_jul_da_las_hectareas_del_png_y_contornos_en_lon_lat(tmp_path):
    tif = analyze_cli(
        CASES / "geotiff-8bit/true_color.tif", CASES / "geotiff-8bit/swir.tif", tmp_path / "tif"
    )
    png = analyze_cli(
        CASES / "png-lineal/true_color.png",
        CASES / "png-lineal/swir.png",
        tmp_path / "png",
        "--scale-m",
        "20",
    )
    assert tif.input_quality.georeference.value == "EPSG:32630, del archivo"
    assert tif.scale_m == pytest.approx(20)
    # Las mismas bandas: el PNG lineal se generó aparte y difiere en 1 DN en el 2–4 % de los valores.
    assert_same_hectares(tif, png, rel=0.01)
    burned = layer(tif, "burned_area").contours
    assert burned is not None and burned.lonlat is not None
    vertices = np.array(
        [
            v
            for f in burned.lonlat.features
            for polygon in f.geometry.coordinates
            for ring in polygon
            for v in ring
        ]
    )
    # Dentro de la escena: sus esquinas van de −4,963 a −4,043 de longitud y de 40,138 a 40,612 de latitud.
    assert vertices[:, 0].min() > -4.97 and vertices[:, 0].max() < -4.04
    assert vertices[:, 1].min() > 40.13 and vertices[:, 1].max() < 40.62


@pytest.mark.slow
def test_el_tiff_float32_de_la_analitica_da_lo_que_su_png_mas_la_georreferencia(tmp_path):
    tc, sw = (
        ANALYTIC_F32 / "2026-07-24_true_color_analitica_f32.tif",
        ANALYTIC_F32 / "2026-07-24_swir_analitica_f32.tif",
    )
    if not (tc.exists() and sw.exists()):
        pytest.skip(
            "faltan los TIFF float32 de R12 (data/external/cb-exportaciones/): no se regeneran con un script"
        )
    tif = analyze_cli(tc, sw, tmp_path / "tif")
    assert tif.input_quality.georeference.value == "EPSG:4326, del archivo"
    assert tif.input_quality.render.value == (
        "True Color: L2A optimizado (✔ detectado) · SWIR: HighlightCompress (✔ detectado)"
    )
    assert tif.scale_m == pytest.approx((68.56 + 68.37) / 2, abs=0.01)  # el píxel en el centro (R12)
    assert tif.georeference is not None
    box = [(-5.004959, 40.610825), (-3.99559, 40.610825), (-3.99559, 40.138466), (-5.004959, 40.138466)]
    assert np.array(tif.georeference.corners_lonlat) == pytest.approx(np.array(box), abs=1e-6)  # caso.json
    png = analyze_cli(
        ANALYTIC_PNG / "true_color.png",
        ANALYTIC_PNG / "swir.png",
        tmp_path / "png",
        "--scale-m",
        str(tif.scale_m),
    )
    # El PNG es el mismo render en 8 bits: el fuego, que vive en los valores más altos, es lo que más cambia.
    assert_same_hectares(tif, png, rel=0.01)
