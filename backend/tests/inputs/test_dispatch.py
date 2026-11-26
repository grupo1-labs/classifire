"""Seam de lectura: la puerta de entrada reconoce el formato y elige la carga."""

from collections.abc import Callable

import numpy as np
import pytest

from tests.inputs import synthetic as syn
from tests.inputs.synthetic import encode, pair_dn, reflectance
from tests.inputs.test_geotiff_pair import LOCAL_CS, UTM, UTM_20M, geotiff, pair
from wildfire.core.scene import Georeference
from wildfire.inputs import InputFile, UnsupportedInput, load, load_png_pair
from wildfire.inputs.dispatch import SUPPORTED
from wildfire.inputs.geotiff_pair import load_geotiff_pair
from wildfire.inputs.triage import triage


def files(tc: bytes, sw: bytes, ext: str) -> list[InputFile]:
    return [InputFile(f"true_color.{ext}", tc), InputFile(f"swir.{ext}", sw)]


# Sin georreferencia: ni CRS ni afín.
ONE_BAND = geotiff(np.zeros((4, 4, 1), np.float32), crs=None, transform=None)
PLAIN_RGB = geotiff(np.zeros((4, 4, 3), np.uint8), crs=None, transform=None)
GIF = encode(np.zeros((4, 4, 3), np.uint8), "GIF")
BLACK = np.zeros((4, 4, 3), np.uint8)
ONE_PIXEL_EAST = (20.0, 0.0, 333920.0, 0.0, -20.0, 4496200.0)


def test_un_par_png_va_a_la_carga_de_f1():
    tc, sw = pair_dn(reflectance())
    scene = load(files(encode(tc), encode(sw), "png"), scale_m=20)
    assert (scene.true_color.format, scene.georeference, scene.scale_m) == ("png", None, 20)


def test_un_par_jpg_tambien():
    tc, sw = pair_dn(reflectance())
    scene = load(files(encode(tc, "JPEG"), encode(sw, "JPEG"), "jpg"))
    assert scene.true_color.format == "jpeg"


def test_un_par_geotiff_va_a_su_carga_con_la_georreferencia():
    tc, sw = pair_dn(reflectance())
    scene = load(files(geotiff(tc), geotiff(sw), "tif"), scale_m=20)
    assert scene.true_color.format == "tiff"
    assert scene.georeference == Georeference(UTM, UTM_20M, "file")


@pytest.mark.parametrize(
    "fails",
    [
        lambda: load_png_pair(InputFile("tc.tif", PLAIN_RGB), InputFile("sw.png", encode(BLACK))),
        lambda: load_geotiff_pair(*pair(geotiff(BLACK), geotiff(BLACK, crs=None), "tif")),
        lambda: load_geotiff_pair(*pair(geotiff(BLACK), geotiff(BLACK, transform=ONE_PIXEL_EAST), "tif")),
        # Las dos con el mismo CRS local: cubren la misma zona, pero el análisis no las sitúa en el mapa.
        lambda: load(files(geotiff(BLACK, crs=LOCAL_CS), geotiff(BLACK, crs=LOCAL_CS), "tif")),
        lambda: load(files(GIF, GIF, "gif")),
        lambda: triage(InputFile("tc.png", b"no es una imagen"), InputFile("sw.png", encode(BLACK))),
    ],
    ids=[
        "carga-del-png",
        "carga-del-geotiff",
        "geotiff-en-otra-zona",
        "geotiff-con-crs-local",
        "puerta",
        "triaje",
    ],
)
def test_lo_que_no_se_admite_acaba_con_lo_que_admite_la_puerta(fails: Callable[[], object]):
    with pytest.raises(UnsupportedInput) as e:
        fails()
    assert str(e.value).endswith(f". {SUPPORTED}")


OVER_THE_CAP = "pasa del tope de 64 millones de píxeles por imagen"
UNREADABLE = "no se puede leer: no es una imagen válida"


@pytest.mark.parametrize(
    ("swir", "problem"),
    [
        (syn.png_claiming(20000, 20000), OVER_THE_CAP),  # 400 Mpx: Pillow ni la abre (DecompressionBombError)
        # 64,008 Mpx en 100 bytes: Pillow la decodificaría entera; el tope la para en la cabecera.
        (syn.png_claiming(8001, 8000), f"mide 8001 × 8000 px: {OVER_THE_CAP}"),
        (syn.png_with_huge_text(), UNREADABLE),  # ValueError
        (syn.png_with_broken_chunk(), UNREADABLE),  # SyntaxError
        (syn.png_with_empty_gama(), UNREADABLE),  # struct.error: Pillow lanza de todo
        (syn.palette_png_with_long_trns(), UNREADABLE),  # ValueError, al pasar la paleta a RGBA
    ],
    ids=[
        "bomba-de-descompresion",
        "mas-que-el-tope",
        "texto-enorme",
        "trozo-roto",
        "gama-vacio",
        "paleta-con-trns-largo",
    ],
)
@pytest.mark.parametrize(
    "read",
    [lambda tc, sw: load([tc, sw]), triage],
    ids=["carga", "triaje"],
)
def test_lo_que_pillow_no_decodifica_o_no_debe_da_su_motivo_en_una_linea(
    swir: bytes, problem: str, read: Callable[[InputFile, InputFile], object]
):
    with pytest.raises(UnsupportedInput) as e:
        read(InputFile("tc.png", encode(np.full((4, 4, 3), 60, np.uint8))), InputFile("sw.png", swir))
    assert str(e.value) == f"La SWIR (sw.png) {problem}. {SUPPORTED}"


# Fuera de 1–1000 m/px: 1e160 desbordaba el área (px · escala²) y 1e-300, el filtro del destello (40 m en px).
@pytest.mark.parametrize("scale_m", [0.0, -20.0, float("nan"), float("inf"), 1e160, 1e-300, 0.99, 1000.01])
def test_una_escala_fuera_de_1_a_1000_m_no_se_admite_en_ningun_par(scale_m: float):
    tc, sw = pair_dn(reflectance(4, 4))
    for given in (files(encode(tc), encode(sw), "png"), files(geotiff(tc), geotiff(sw), "tif")):
        with pytest.raises(
            UnsupportedInput, match=r"^Los metros por píxel deben ser un número entre 1 y 1000\.$"
        ):
            load(given, scale_m=scale_m)


@pytest.mark.parametrize("scale_m", [1.0, 1000.0])
def test_los_extremos_de_la_escala_se_admiten(scale_m: float):
    tc, sw = pair_dn(reflectance(4, 4))
    assert load(files(encode(tc), encode(sw), "png"), scale_m=scale_m).scale_m == scale_m


@pytest.mark.parametrize(
    ("given", "recognized"),
    [
        # Como bandas en bruto, sin la banda en el nombre ni en la descripción.
        (
            files(ONE_BAND, ONE_BAND, "tif"),
            "2 TIFF de 1 banda de 32 bits, sin georreferencia",
        ),
        (
            [
                InputFile("true_color.png", encode(np.zeros((4, 4, 3), np.uint8))),
                InputFile("swir.tif", geotiff(np.zeros((4, 4, 3), np.uint8))),
            ],
            "1 PNG y 1 TIFF de 3 bandas de 8 bits, con georreferencia",
        ),
        (
            [InputFile("bandas.tif", geotiff(np.zeros((4, 4, 8), np.uint16)))],
            "1 TIFF de 8 bandas de 16 bits, con georreferencia",
        ),
        (
            files(PLAIN_RGB, PLAIN_RGB, "tif"),
            "2 TIFF de 3 bandas de 8 bits, sin georreferencia",
        ),
        (files(GIF, GIF, "gif"), "2 GIF"),
        (files(b"no es una imagen", b"tampoco", "png"), "2 archivos de formato desconocido"),
        (
            files(encode(np.zeros((4, 4, 3), np.uint8)), b"roto", "png"),
            "1 PNG y 1 archivo de formato desconocido",
        ),
        (  # Pillow ni sabe abrirlo: lanza OverflowError con su cabecera
            [
                InputFile("true_color.png", encode(np.zeros((4, 4, 3), np.uint8))),
                InputFile("swir.psd", syn.psd_claiming_too_much()),
            ],
            "1 PNG y 1 archivo de formato desconocido",
        ),
    ],
)
def test_un_formato_desconocido_dice_lo_que_ha_reconocido(given: list[InputFile], recognized: str):
    # Si parecen bandas, dice además por qué no se reconocen.
    with pytest.raises(UnsupportedInput, match=f"^No sé cargar {recognized}(: .+?)?\\. Se admiten "):
        load(given)
