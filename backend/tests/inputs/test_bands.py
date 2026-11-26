"""Seam de lectura: las bandas en bruto (escenario 3), en un GeoTIFF multibanda o un archivo por banda.

Los GeoTIFF se escriben en la propia prueba, como `bandas.tif`: uint16, reflectancia ×10 000, 0 = sin dato.
El oráculo de las imágenes generadas son los renders directos de `synthetic.py`.
"""

import datetime
import io
import warnings
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from tests.inputs.synthetic import cb_optimized, hcv, to_dn
from tests.inputs.test_geotiff_pair import UTM, UTM_20M
from wildfire.core.models import AcquisitionDate, AcquisitionTime
from wildfire.core.scene import Georeference
from wildfire.inputs import InputFile, UnsupportedInput, load
from wildfire.inputs.render import render_cb_optimized, render_hcv
from wildfire.inputs.window import parse_window

UTM_10M = (10.0, 0.0, 333900.0, 0.0, -10.0, 4496200.0)
ALL = ("B02", "B03", "B04", "B08", "B8A", "B11", "B12", "SCL")
REAL_BANDS = (
    Path(__file__).resolve().parents[3] / "data/external/casos/sierra-oeste-2026-07-24/bandas/bandas.tif"
)


def bands_tif(
    dn: np.ndarray,
    names: tuple[str, ...] | None,
    transform=UTM_20M,
    crs: str | None = UTM,
    tags: dict[str, str] | None = None,
    driver: str = "GTiff",
) -> bytes:
    """(bandas, alto, ancho) → un GeoTIFF (o un JP2) con la descripción de cada banda, como `bandas.tif`."""
    from rasterio.errors import NotGeoreferencedWarning
    from rasterio.io import MemoryFile
    from rasterio.transform import Affine

    warnings.simplefilter("ignore", NotGeoreferencedWarning)
    count, h, w = dn.shape
    profile = {"driver": driver, "width": w, "height": h, "count": count, "dtype": dn.dtype.name}
    if driver == "GTiff":
        profile["nodata"] = 0
    if driver == "JP2OpenJPEG":  # sin pérdidas y con la caja de JP2, que lleva la georreferencia
        profile |= {"QUALITY": 100, "REVERSIBLE": "YES", "CODEC": "JP2"}
    with MemoryFile(ext=".jp2" if driver == "JP2OpenJPEG" else ".tif") as memory:
        with memory.open(**profile, crs=crs, transform=Affine(*transform)) as dst:
            dst.write(dn)
            if names is not None:
                dst.descriptions = names
            if tags:
                dst.update_tags(**tags)
        return memory.read()


def dn_of(refl: np.ndarray) -> np.ndarray:
    return np.round(refl * 10000).astype(np.uint16)


def stack(h: int = 40, w: int = 60) -> np.ndarray:
    """Los DN de las 8 bandas de `ALL` (la SCL, en clase 4: vegetación), con reflectancias de 0,01 a 0,6."""
    rng = np.random.default_rng(0)
    dn = dn_of(rng.uniform(0.01, 0.6, (len(ALL), h, w)))
    dn[ALL.index("SCL")] = 4
    return dn


def band(dn: np.ndarray, name: str) -> np.ndarray:
    return dn[ALL.index(name)]


def test_un_geotiff_multibanda_da_una_escena_medida_con_la_georreferencia_del_archivo():
    dn = stack()
    scene = load([InputFile("bandas.tif", bands_tif(dn, ALL))])
    assert scene.radiometry == "measured"
    assert scene.render is None
    assert scene.georeference == Georeference(UTM, UTM_20M, "file")
    assert (scene.width, scene.height) == (60, 40)
    assert set(scene.bands) == {"B02", "B03", "B04", "B08", "B8A", "B11", "B12"}
    np.testing.assert_allclose(scene.bands["B11"], band(dn, "B11") / 10000, rtol=1e-6)
    assert scene.clipped == {}
    assert scene.valid.all()
    assert not any(mask.any() for mask in scene.saturated.values())


def test_el_0_de_cualquier_banda_no_es_valido():
    dn = stack()
    dn[ALL.index("B11"), 3, 4] = 0
    dn[ALL.index("SCL"), 5, 6] = 0  # la SCL también: su clase 0 es "sin dato"
    scene = load([InputFile("bandas.tif", bands_tif(dn, ALL))])
    assert np.argwhere(~scene.valid).tolist() == [[3, 4], [5, 6]]


def test_la_saturacion_sale_de_la_clase_1_de_la_scl_para_todas_las_bandas():
    dn = stack()
    dn[ALL.index("SCL"), 7, 8] = 1
    dn[ALL.index("B12"), 1, 1] = 65535  # con SCL, el máximo del tipo no cuenta
    scene = load([InputFile("bandas.tif", bands_tif(dn, ALL))])
    for name, mask in scene.saturated.items():
        assert np.argwhere(mask).tolist() == [[7, 8]], name


def test_sin_scl_la_saturacion_es_el_maximo_del_tipo_de_dato_en_su_banda():
    dn = stack()[:-1]
    dn[ALL.index("B12"), 1, 1] = 65535
    scene = load([InputFile("bandas.tif", bands_tif(dn, ALL[:-1]))])
    assert np.argwhere(scene.saturated["B12"]).tolist() == [[1, 1]]
    assert not scene.saturated["B11"].any()


def test_los_renders_directos_dan_los_8_bits_de_copernicus_browser():
    refl = np.random.default_rng(2).uniform(-0.01, 1.2, (3, 300, 300)).astype(np.float32)
    tc = to_dn(cb_optimized(refl.astype(np.float64).transpose(1, 2, 0))).transpose(2, 0, 1)
    sw = to_dn(hcv(refl.astype(np.float64))).astype(int)
    assert np.abs(render_cb_optimized(refl).astype(int) - tc).max() <= 1
    assert np.abs(render_hcv(refl).astype(int) - sw).max() <= 1


def decoded(data: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB")).astype(int)


def test_las_imagenes_son_la_true_color_l2a_optimizada_y_la_swir_hcv_generadas_de_las_bandas():
    # Bloques lisos de 8 × 8 px: el JPEG de calidad 95 los deja casi exactos.
    dn = np.repeat(np.repeat(stack(5, 8), 8, axis=1), 8, axis=2)
    dn[ALL.index("B02"), :8, :8] = 0  # sin dato: negro, como en Copernicus Browser
    scene = load([InputFile("bandas.tif", bands_tif(dn, ALL))])
    refl = {name: band(dn, name).astype(np.float64) / 10000 for name in ALL}
    tc = to_dn(cb_optimized(np.stack([refl[n] for n in ("B04", "B03", "B02")], axis=-1)))
    sw = to_dn(hcv(np.stack([refl[n] for n in ("B12", "B8A", "B04")], axis=-1)))
    tc[:8, :8] = sw[:8, :8] = 0
    for image, expected in ((scene.true_color, tc), (scene.swir, sw)):
        assert (image.width, image.height, image.format) == (64, 40, "tiff")
        assert np.abs(decoded(image.data) - expected).mean() < 1


def test_el_offset_se_suma_a_los_dn():
    dn = stack()
    scene = load([InputFile("bandas.tif", bands_tif(dn, ALL))], reflectance_offset=-1000)
    np.testing.assert_allclose(scene.bands["B04"], (band(dn, "B04") - 1000.0) / 10000, rtol=1e-5, atol=1e-7)


def test_la_fecha_es_la_de_adquisicion_de_los_metadatos_y_no_la_de_creacion():
    dn = stack()
    created = bands_tif(dn, ALL, tags={"TIFFTAG_DATETIME": "2026:10:01 12:00:00"})
    assert load([InputFile("bandas.tif", created)]).acquisition_date is None
    acquired = bands_tif(dn, ALL, tags={"ACQUISITION_DATE": "2026-07-24T11:06:29Z"})
    found = load([InputFile("bandas.tif", acquired)]).acquisition_date
    assert found is not None
    assert (found.value, found.source) == (datetime.date(2026, 7, 24), "file")


@pytest.mark.parametrize(
    ("tag", "text"),
    [
        ("SENSING_TIME", "2026-07-24T11:20:08.921Z"),  # la del gránulo de Sentinel-2 (MTD_TL.xml)
        ("ACQUISITION_DATETIME", "2026-07-24T13:20:08+02:00"),  # con otra zona: se pasa a UTC
        ("datetime", "2026-07-24T11:20:08"),  # sin zona: los metadatos de Sentinel-2 van en UTC
    ],
)
def test_la_hora_de_adquisicion_sale_de_los_metadatos_en_utc(tag: str, text: str):
    found = load([InputFile("bandas.tif", bands_tif(stack(), ALL, tags={tag: text}))]).acquisition_date
    assert found == AcquisitionDate(
        value=datetime.date(2026, 7, 24),
        source="file",
        time=AcquisitionTime(utc=datetime.time(11, 20, 8), source="file"),
    )


@pytest.mark.parametrize(
    ("tag", "text"),
    [
        ("ACQUISITION_DATE", "2026-07-24"),
        ("ACQUISITION_DATETIME", "2026-07-24T00:00:00Z"),  # la medianoche en punto: quien solo sabe la fecha
    ],
)
def test_con_solo_la_fecha_en_los_metadatos_la_hora_no_se_sabe_al_cargar(tag: str, text: str):
    found = load([InputFile("bandas.tif", bands_tif(stack(), ALL, tags={tag: text}))])
    assert found.acquisition_date == AcquisitionDate(value=datetime.date(2026, 7, 24), source="file")


def per_band(dn: np.ndarray, at_10m: tuple[str, ...] = (), driver: str = "GTiff", name="{band}.tif"):
    """Un archivo por banda, sin descripción. Las de `at_10m`, a 10 m: cada píxel de 20 m en 2×2 iguales."""
    files = []
    for i, b in enumerate(ALL):
        data = dn[i : i + 1]
        transform = UTM_20M
        if b in at_10m:
            data, transform = np.repeat(np.repeat(data, 2, axis=1), 2, axis=2), UTM_10M
        files.append(InputFile(name.format(band=b), bands_tif(data, None, transform, driver=driver)))
    return files


def assert_same_bands(scene, multiband) -> None:
    assert scene.bands.keys() == multiband.bands.keys()
    for name, values in multiband.bands.items():
        np.testing.assert_array_equal(scene.bands[name], values, err_msg=name)
    np.testing.assert_array_equal(scene.valid, multiband.valid)
    assert scene.georeference == multiband.georeference


def test_un_archivo_por_banda_se_reconoce_por_el_nombre_y_las_de_10_m_se_promedian_en_2x2():
    dn = stack()
    multiband = load([InputFile("bandas.tif", bands_tif(dn, ALL))])
    files = per_band(dn, at_10m=("B02", "B03", "B04", "B08"), name="T30TVK_20260724T105629_{band}_xxm.tif")
    scene = load(files)
    assert_same_bands(scene, multiband)
    # La True Color, a 10 m nativos; la SWIR y el análisis, a 20 m.
    assert (scene.true_color.width, scene.true_color.height) == (120, 80)
    assert (scene.swir.width, scene.swir.height) == (60, 40)


def test_las_de_10_m_se_promedian_de_verdad():
    dn = stack(2, 2)
    b04 = np.array([[[100, 200, 300, 300], [300, 400, 300, 300], [0, 0, 0, 0], [0, 0, 0, 1]]], np.uint16)
    files = [f for f in per_band(dn) if "B04" not in f.name]
    files.append(InputFile("B04.tif", bands_tif(b04, None, UTM_10M)))
    scene = load(files)
    np.testing.assert_allclose(scene.bands["B04"][0], [0.025, 0.03])
    # Un bloque con algún 0 no es válido.
    assert scene.valid.tolist() == [[True, True], [False, False]]


def test_jp2_y_los_nombres_de_earth_search():
    dn = stack(8, 8)
    multiband = load([InputFile("bandas.tif", bands_tif(dn, ALL))])
    jp2 = per_band(dn, driver="JP2OpenJPEG", name="T30TVK_20260724T105629_{band}_20m.jp2")
    scene = load(jp2)
    assert_same_bands(scene, multiband)
    assert scene.true_color.format == "jp2"
    aliases = {"B02": "blue", "B03": "green", "B04": "red", "B08": "nir", "B8A": "nir08", "B11": "swir16"}
    aliases |= {"B12": "swir22", "SCL": "scl"}
    earth_search = [InputFile(f"{aliases[f.name[:-4]]}.tif", f.data) for f in per_band(dn)]
    assert_same_bands(load(earth_search), multiband)


@pytest.mark.parametrize(
    ("mutate", "problem"),
    [
        (lambda fs: [f for f in fs if not f.name.startswith("B8A")], "Faltan las bandas B8A"),
        (lambda fs: [*fs, InputFile("otra_B04.tif", fs[2].data)], "La banda B04 llega dos veces"),
        (
            lambda fs: [
                *fs[:-1],
                InputFile(
                    "SCL.tif",
                    bands_tif(stack()[-1:], None, (20.0, 0, 333900.0, 0, -20.0, 4496200.0), "EPSG:32629"),
                ),
            ],
            "SCL.tif va en otro CRS",
        ),
        (
            lambda fs: [
                *fs[:-1],
                InputFile("SCL.tif", bands_tif(stack()[-1:], None, (60.0, 0, 333900.0, 0, -60.0, 4496200.0))),
            ],
            "solo se admiten 10 y 20 m",
        ),
        (
            lambda fs: [
                *fs[:-1],
                InputFile("SCL.tif", bands_tif(stack()[-1:], None, (20.0, 0, 334900.0, 0, -20.0, 4496200.0))),
            ],
            "SCL.tif no cubre la misma zona que la B12",
        ),
        (
            lambda fs: [*fs[:-1], InputFile("SCL.tif", bands_tif(stack()[-1:], None, crs=None))],
            "SCL.tif no trae CRS",
        ),
    ],
    ids=["falta-una", "repetida", "otro-crs", "a-60-m", "otra-zona", "sin-crs"],
)
def test_lo_que_no_cuadra_entre_las_bandas_se_dice(mutate, problem: str):
    with pytest.raises(UnsupportedInput, match=problem):
        load(mutate(per_band(stack())))


# La escala que se declara, de 1 a 1000 m/px como en el par: fuera de ahí no se admite, aunque la
# georreferencia del archivo dé la suya.
@pytest.mark.parametrize("scale_m", [0.5, 5000.0])
def test_una_escala_fuera_de_1_a_1000_m_no_se_admite_aunque_haya_georreferencia(scale_m: float):
    with pytest.raises(
        UnsupportedInput, match=r"^Los metros por píxel deben ser un número entre 1 y 1000\.$"
    ):
        load([InputFile("bandas.tif", bands_tif(stack(), ALL))], scale_m=scale_m)


@pytest.mark.parametrize("scale_m", [1.0, 1000.0])
def test_los_extremos_de_la_escala_se_admiten_con_bandas(scale_m: float):
    assert load([InputFile("bandas.tif", bands_tif(stack(), ALL))], scale_m=scale_m).scale_m == scale_m


# --- Con bandas.tif real del 24 jul (solo en local: data/external/) ---------------------------------------


def real_bands() -> InputFile:
    if not REAL_BANDS.exists():
        pytest.fail(f"Falta {REAL_BANDS}: regenera data/external/ con los comandos de docs/preparacion.md §4")
    return InputFile(REAL_BANDS.name, REAL_BANDS.read_bytes())


@pytest.mark.slow
def test_bandas_tif_real_da_una_escena_medida_a_20_m_con_su_utm():
    scene = load([real_bands()])
    assert (scene.radiometry, scene.width, scene.height) == ("measured", 3864, 2564)
    assert scene.georeference == Georeference(UTM, UTM_20M, "file")
    assert set(scene.bands) == {"B02", "B03", "B04", "B08", "B8A", "B11", "B12"}
    assert 0.9 < scene.valid.mean() <= 1
    b12 = scene.bands["B12"][scene.valid]
    assert 0.1 < float(np.median(b12)) < 0.4  # reflectancia de verano en la sierra, sin offset


@pytest.mark.slow
def test_las_bandas_del_24_jul_dan_la_hora_de_sus_metadatos():
    """La hora media de sus cuatro teselas (de 11:19:50 a 11:20:08 UTC), que deja
    `scripts/descargar_escenas.py` en sus metadatos. Basta una caja: la hora es la del archivo."""
    found = load([real_bands()], window=parse_window("px:0,0,64,64")).acquisition_date
    assert found is not None and found.time is not None, (
        "bandas.tif no trae la hora: es de antes del 14 oct. Vuelve a bajar la escena con "
        "scripts/descargar_escenas.py y a generar sus casos (docs/preparacion.md §4)"
    )
    assert (found.value, found.source, found.time.source) == (datetime.date(2026, 7, 24), "file", "file")
    assert datetime.time(11, 19, 50) <= found.time.utc <= datetime.time(11, 20, 8)


@pytest.mark.slow
def test_un_archivo_por_banda_derivado_de_bandas_tif_da_la_misma_escena(tmp_path):
    from rasterio.io import MemoryFile

    with MemoryFile(real_bands().data) as memory, memory.open() as src:
        dn = src.read(window=((1000, 1400), (1500, 2100)))  # una caja de 400 × 600 px, para ir rápido
        x0, y0 = src.transform * (1500, 1000)
    window_20m = (20.0, 0.0, x0, 0.0, -20.0, y0)
    multiband = load([InputFile("bandas.tif", bands_tif(dn, ALL, window_20m))])
    files = []
    for i, name in enumerate(ALL):
        data, transform = dn[i : i + 1], window_20m
        if name in ("B02", "B03", "B04", "B08"):  # a 10 m, como en el .SAFE: cuatro píxeles iguales
            data, transform = (
                np.repeat(np.repeat(data, 2, axis=1), 2, axis=2),
                (10.0, 0.0, x0, 0.0, -10.0, y0),
            )
        files.append(InputFile(f"T30TVK_20260724T105629_{name}.tif", bands_tif(data, None, transform)))
    assert_same_bands(load(files), multiband)


@pytest.mark.slow
def test_el_resultado_basico_de_bandas_tif_tarda_menos_de_10_s(tmp_path):
    from wildfire.pipeline import run_basic

    analysis, _ = run_basic([real_bands()], None, tmp_path)
    assert analysis.timings.total < 10, analysis.timings
    assert {layer.kind: layer.status for layer in analysis.layers} == {
        "active_fire": "ok",
        "burned_area": "ok",
        "smoke": "ok",
    }


def test_una_scl_a_10_m_marca_la_saturacion_en_la_rejilla_de_20_m():
    dn = stack()
    dn[ALL.index("SCL"), 7, 8] = 1
    scene = load(per_band(dn, at_10m=("B02", "B03", "B04", "B08", "SCL")))
    assert np.argwhere(scene.saturated["B12"]).tolist() == [[7, 8]]


def test_un_jp2_que_no_se_puede_leer_no_se_admite():
    broken = InputFile("T30TVK_B12_20m.jp2", b"\x00\x00\x00\x0cjP  \r\n\x87\n" + b"roto" * 10)
    files = [f for f in per_band(stack()) if not f.name.startswith("B12")]
    with pytest.raises(UnsupportedInput, match=r"T30TVK_B12_20m\.jp2 no se puede leer"):
        load([*files, broken])
