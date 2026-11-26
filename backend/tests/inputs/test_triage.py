"""Seam de lectura: el triaje, con su informe como objeto.

Con imágenes sintéticas de valores conocidos, con las exportaciones reales del 24 jul (en git, rápidas) y,
marcadas `slow`, con los casos reales de data/external/.
"""

import io
from pathlib import Path

import numpy as np
import pytest
from PIL import EpsImagePlugin, Image, TiffImagePlugin, TiffTags

from tests.inputs import synthetic as syn
from tests.inputs import test_geotiff_pair
from wildfire.core.analysis import input_quality
from wildfire.core.scene import Render, RenderName
from wildfire.inputs import InputFile, UnsupportedInput, load, load_png_pair
from wildfire.inputs.triage import format_report, triage

REPO = Path(__file__).resolve().parents[3]
CASES = REPO / "data/external/casos/sierra-oeste-2026-07-24"
EXPORTS = REPO / "data/cb-exportaciones/2026-07-24"  # las de Copernicus Browser de verdad (R12)
REGENERATE = "faltan los casos de prueba: regenera data/external/ con los comandos de docs/preparacion.md §4"
MAP = "Con georreferencia: escenario 1 o 2, con mapa"  # una imagen pintada con georreferencia


def files(tc: np.ndarray, sw: np.ndarray, fmt: str = "PNG") -> tuple[InputFile, InputFile]:
    ext = {"PNG": "png", "JPEG": "jpg"}[fmt]
    return InputFile(f"tc.{ext}", syn.encode(tc, fmt)), InputFile(f"sw.{ext}", syn.encode(sw, fmt))


def geotiff(rgb: np.ndarray, big_tiff: bool = False, west_m: float = 333900.0) -> bytes:
    """Un GeoTIFF RGB de 8 bits en UTM 30N, a 20 m, como el caso `geotiff-8bit`. `west_m`: su borde oeste."""
    info = TiffImagePlugin.ImageFileDirectory_v2()
    tags = {
        33550: ((20.0, 20.0, 0.0), TiffTags.DOUBLE),  # ModelPixelScale
        33922: ((0.0, 0.0, 0.0, west_m, 4496160.0, 0.0), TiffTags.DOUBLE),  # ModelTiepoint
        34735: ((1, 1, 0, 1, 3072, 0, 1, 32630), TiffTags.SHORT),  # GeoKeyDirectory: EPSG:32630
    }
    for tag, (value, kind) in tags.items():
        info[tag] = value
        info.tagtype[tag] = kind
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="TIFF", tiffinfo=info, big_tiff=big_tiff)
    return buf.getvalue()


def local_cs(rgb: np.ndarray) -> bytes:
    """Un GeoTIFF RGB de 8 bits con un CRS local, que no se puede pasar a longitud y latitud."""
    return test_geotiff_pair.geotiff(rgb, crs=test_geotiff_pair.LOCAL_CS)


def bands_tiff(h: int, w: int, n: int = 8) -> bytes:
    """Bandas en bruto: un TIFF de `n` bandas uint16 sin coordenadas. Como `bandas.tif`, Pillow no lo abre."""
    pixels = np.zeros((h, w, n), "<u2").tobytes()
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[256], ifd[257], ifd[258], ifd[277], ifd[339] = w, h, (16,) * n, n, (1,) * n
    ifd[259], ifd[262], ifd[284] = 1, 1, 1  # sin compresión, en gris, bandas entrelazadas
    ifd[273], ifd[278], ifd[279] = 8, h, len(pixels)  # una sola tira, justo después de la cabecera
    offset = 8 + len(pixels)
    return b"II*\x00" + offset.to_bytes(4, "little") + pixels + ifd.tobytes(offset)


def test_la_exportacion_por_defecto_se_reconoce_y_el_triaje_dice_lo_mismo_que_la_ficha():
    tc, sw = files(*syn.pair_dn(syn.reflectance()))
    report = triage(tc, sw)
    assert report.renders is not None
    assert (report.renders.true_color, report.renders.swir) == (
        Render("cb_optimized", "detected"),
        Render("hcv", "detected"),
    )
    assert report.input_quality is not None
    assert report.input_quality.render.value == (
        "True Color: L2A optimizado (✔ detectado) · SWIR: HighlightCompress (✔ detectado)"
    )
    assert report.input_quality == input_quality(load_png_pair(tc, sw))
    assert report.b04_matches is True
    assert report.warnings == ()


def alpha_with_zeros(rgb: np.ndarray, rows: slice) -> np.ndarray:
    alpha = np.full(rgb.shape[:2], 255, np.uint8)
    alpha[rows] = 0
    return np.dstack([rgb, alpha])


def variant(name: str) -> tuple[InputFile, InputFile]:
    refl = syn.reflectance()
    if name == "jpg":
        return files(*syn.pair_dn(refl), fmt="JPEG")
    if name == "alfa-y-true-color-al-doble":  # la True Color se reescala con su alfa
        tc, sw = syn.pair_dn(refl)
        # Blanco bajo el alfa de cada imagen: si contara, la SWIR parecería lineal (como en la carga).
        tc[:10], sw[:10], sw[-10:] = 255, 255, 255
        tc = alpha_with_zeros(tc, slice(0, 10)).repeat(2, axis=0).repeat(2, axis=1)
        return files(tc, alpha_with_zeros(sw, slice(-10, None)))
    if name == "relleno-negro-en-la-true-color":
        # Sin dato en la True Color donde la SWIR satura: si contara, la SWIR parecería lineal (pico 0,57).
        tc, sw = syn.pair_dn(refl)
        tc[:20], sw[:20, :, 0] = 0, 255
        return files(tc, sw)
    if name == "familia-lineal-sin-pico":  # la True Color lineal, supuesta; la SWIR, hcv supuesta
        return files(*syn.pair_dn(refl / 2, "linear", "linear"))
    if name == "renders-supuestos":
        return files(np.full((4, 4, 3), 60, np.uint8), np.full((4, 4, 3), 80, np.uint8))
    if name == "descarga-basica-con-rotulos-blancos":  # si los rótulos contaran, la SWIR saldría lineal
        return files(*syn.white_labels_download())
    renders: dict[str, tuple[RenderName, RenderName]] = {
        "lineal": ("linear", "linear"),
        "hoc": ("hoc", "hcv"),
    }
    return files(*syn.pair_dn(refl, *renders[name]))


@pytest.mark.parametrize(
    "name",
    [
        "jpg",
        "alfa-y-true-color-al-doble",
        "relleno-negro-en-la-true-color",
        "lineal",
        "hoc",
        "familia-lineal-sin-pico",
        "renders-supuestos",
        "descarga-basica-con-rotulos-blancos",
    ],
)
def test_el_triaje_y_la_ficha_del_analisis_nunca_dicen_cosas_distintas(name: str):
    tc, sw = variant(name)
    assert triage(tc, sw).input_quality == input_quality(load_png_pair(tc, sw))


def test_el_triaje_dice_lo_dibujado_encima_con_el_aviso_de_la_carga():
    tc, sw = syn.basic_download()  # 100 × 200 px, con una barra de 4 filas
    tc[30:38, 40:48] = sw[30:38, 40:48] = syn.ROAD_SHIELD  # un rótulo: 10 × 10 px con el margen
    pair = files(tc, sw)
    warning = (
        "Descarga básica: se excluyen la barra (4 filas) y los rótulos (0,5 % de la imagen); "
        "el área quemada bajo los rótulos se toma de sus vecinos."
    )
    report = triage(*pair)
    assert report.warnings == load_png_pair(*pair).warnings == (warning,)
    assert format_report(report).splitlines()[-1] == f"⚠ {warning}"


def test_si_el_b04_no_cuadra_avisa_de_que_hay_que_declarar_la_composicion():
    refl = syn.reflectance()
    tc, _ = syn.pair_dn(refl)
    pair = files(tc, syn.swir_b12_b11_b8a(refl))
    report = triage(*pair)
    assert report.b04_matches is False
    # El aviso es el de la escena: el análisis dice lo mismo.
    (warning,) = report.warnings
    assert report.warnings == load_png_pair(*pair).warnings
    assert "¿están cambiadas las imágenes?" in warning
    assert "la SWIR quizá no sea B12-B8A-B04" in warning and "declarar la composición" in warning
    # Dice qué composiciones se pueden declarar: B12-B11-B8A da salida 2.
    assert warning.endswith("(--swir-composite admite: B12-B8A-B04).")
    lines = format_report(report).splitlines()
    assert "B04: no cuadra entre las dos imágenes (ver el aviso)." in lines
    assert lines[-1].startswith("⚠ El B04 no cuadra entre las dos imágenes (residuo ")  # el aviso, al final


def test_con_la_barra_de_la_descarga_basica_el_b04_que_no_cuadra_sigue_avisando():
    # Lo dibujado encima se busca con el B04: si no cuadra, no se busca, y no se esconde lo que no cuadra.
    refl = syn.reflectance()
    tc, sw = syn.with_bar(syn.pair_dn(refl)[0], syn.swir_b12_b11_b8a(refl))
    report = triage(*files(tc, sw))
    assert report.b04_matches is False
    assert report.renders is not None and report.renders.true_color.status == "assumed"
    load_warning, b04_warning = report.warnings
    assert load_warning.startswith("Descarga básica: se excluye la barra (4 filas), pero los rótulos no ")
    assert b04_warning.startswith("El B04 no cuadra entre las dos imágenes")


def test_dice_el_formato_el_tamano_y_el_canal_alfa_de_cada_archivo():
    tc, sw = syn.pair_dn(syn.reflectance())  # 400 × 200 px
    alpha = np.full(tc.shape[:2], 255, np.uint8)
    alpha[:50] = 0  # un cuarto transparente
    tc_file = InputFile("tc.png", syn.encode(np.dstack([tc, alpha])))
    report = triage(tc_file, InputFile("sw.jpg", syn.encode(sw, "JPEG")))
    t, s = report.true_color, report.swir
    assert (t.format, t.width, t.height, t.alpha, t.transparent) == ("PNG", 400, 200, True, 0.25)
    assert (s.format, s.width, s.height, s.alpha, s.transparent) == ("JPEG", 400, 200, False, None)


def test_el_texto_de_un_par_dice_lo_de_cada_archivo_las_pruebas_del_render_y_el_escenario():
    tc, sw = syn.pair_dn(syn.reflectance())  # 400 × 200 px
    tc_alpha = np.full(tc.shape[:2], 255, np.uint8)
    tc_alpha[:50] = 0  # un cuarto transparente
    sw_alpha = np.full(sw.shape[:2], 255, np.uint8)
    sw_alpha[0, 0] = 0  # un solo píxel: no es un 0 %
    report = triage(*files(np.dstack([tc, tc_alpha]), np.dstack([sw, sw_alpha])))
    lines = format_report(report).splitlines()
    # La ficha la escribe `input_quality` (core/analysis.py) y la vigilan las pruebas de coherencia.
    ficha = lines.index("Ficha de la entrada, la misma que la del análisis sin escala:")
    assert lines[:ficha] + lines[lines.index("Pruebas del render:") :] == [
        "Triaje de tc.png y sw.png",
        "  True Color: tc.png · PNG 400×200 px · RGB de 8 bits · "
        "con canal alfa: 25 % transparente, que no es válido",
        "  SWIR: sw.png · PNG 400×200 px · RGB de 8 bits · "
        "con canal alfa: menos del 0,1 % transparente, que no es válido",
        "Pruebas del render:",
        "  Residuo del B04 de la True Color: L2A optimizado 0,0006 · lineal ×2,5 o HighlightCompress 0,0784 "
        "· Highlight Optimized 0,3389 (vale el menor, si baja de 0,02)",
        "  Pico de 255: True Color sin muestra · SWIR 0,000 (lineal por encima de 0,1; el de la SWIR, por "
        "encima de 0,25 si llegó en JPEG; por debajo, HighlightCompress; en la True Color solo cuenta si "
        "gana el residuo de lineal ×2,5 o HighlightCompress)",
        "B04: cuadra entre las dos imágenes. Solo dice que el tercer canal de la SWIR es el B04: "
        "B12-B8A-B04 y B12-B8-B4 no se distinguen.",
        "Pista de escala: ninguna (lado largo de 400 px; 625, 1250 o 2500 px apuntarían a la descarga "
        "analítica).",
        "Sin georreferencia: escenario 1 o 2.",
    ]


@pytest.mark.parametrize(
    ("height", "width", "resolution"),
    [(4, 625, "LOW"), (1250, 4, "MEDIUM"), (3, 2500, "HIGH"), (200, 400, None), (4, 1251, None)],
)
def test_un_lado_largo_de_625_1250_o_2500_px_apunta_a_la_descarga_analitica(height, width, resolution):
    tc, sw = np.full((height, width, 3), 60, np.uint8), np.full((height, width, 3), 80, np.uint8)
    report = triage(*files(tc, sw))
    assert report.analytic_resolution == resolution
    if resolution is not None:
        assert (
            f"Pista de escala: el lado largo de {max(height, width)} px apunta a la descarga analítica de "
            f"Copernicus Browser ({resolution}). La escala depende del encuadre: pregúntala."
        ) in format_report(report).splitlines()


def test_un_par_png_o_jpg_sin_georreferencia_es_el_escenario_1_o_2():
    tc, sw = np.full((4, 4, 3), 60, np.uint8), np.full((4, 4, 3), 80, np.uint8)
    assert triage(*files(tc, sw)).scenario == "Sin georreferencia: escenario 1 o 2"
    assert triage(*files(tc, sw, "JPEG")).scenario == "Sin georreferencia: escenario 1 o 2"


@pytest.mark.parametrize(
    ("tc", "sw", "georeferenced", "bands", "bits", "scenario"),
    [
        (bands_tiff(4, 6), bands_tiff(4, 6), False, 8, 16, "Escenario 3: bandas en bruto"),
        # Basta con uno: la True Color en PNG no hace que el GeoTIFF se cargue como par. Los dos son imágenes
        # pintadas, así que no es el escenario 3.
        (
            syn.encode(np.full((4, 6, 3), 60, np.uint8)),
            geotiff(np.full((4, 6, 3), 80, np.uint8)),
            True,
            3,
            8,
            MAP,
        ),
        (
            geotiff(np.full((4, 6, 3), 60, np.uint8), big_tiff=True),
            bands_tiff(4, 6),
            False,
            8,
            16,
            "Escenario 3: bandas en bruto",
        ),
        # Más de 8 bits, aunque sean 3 bandas y sin CRS: bandas en bruto, no una imagen pintada.
        (bands_tiff(4, 6, 3), bands_tiff(4, 6, 3), False, 3, 16, "Escenario 3: bandas en bruto"),
    ],
    ids=["bandas", "png-y-geotiff", "bigtiff", "3-bandas-de-16-bits"],
)
def test_lo_que_la_puerta_no_lee_como_par_dice_por_que_y_solo_las_bandas_son_el_escenario_3(
    tc: bytes, sw: bytes, georeferenced: bool, bands: int, bits: int, scenario: str
):
    files = InputFile("tc", tc), InputFile("sw.tif", sw)
    with pytest.raises(UnsupportedInput, match=r"^No sé cargar ") as e:
        load(list(files))
    report = triage(*files)
    assert report.scenario == scenario
    assert (report.swir.format, report.swir.width, report.swir.height) == ("TIFF", 6, 4)
    assert (report.swir.georeferenced, report.swir.bands, report.swir.bits) == (georeferenced, bands, bits)
    assert report.renders is None and report.input_quality is None  # no se ha cargado como par
    assert report.warnings == (str(e.value),)  # el error de la puerta, el mismo que el de la carga


def test_un_par_geotiff_de_8_bits_es_el_escenario_1_o_2_con_mapa_y_ensena_su_ficha():
    tc, sw = syn.pair_dn(syn.reflectance())  # la exportación por defecto, en GeoTIFF de 8 bits con CRS
    pair = InputFile("tc.tif", geotiff(tc)), InputFile("sw.tif", geotiff(sw))
    report = triage(*pair)
    # Sigue siendo una imagen pintada: la georreferencia trae el mapa, no la reflectancia (README §2).
    assert report.scenario == "Con georreferencia: escenario 1 o 2, con mapa"
    # La ficha es la del análisis, que pasa por la puerta: la georreferencia y la escala salen del archivo.
    assert report.input_quality is not None
    assert report.input_quality == input_quality(load(list(pair)))
    assert (report.input_quality.georeference.status, report.input_quality.georeference.value) == (
        "known",
        "EPSG:32630, del archivo",
    )
    assert (report.input_quality.scale.status, report.input_quality.scale.value) == ("known", "20 m/px")
    assert report.renders is not None
    assert (report.renders.true_color, report.renders.swir) == (
        Render("cb_optimized", "detected"),
        Render("hcv", "detected"),
    )
    assert report.b04_matches is True and report.warnings == ()
    lines = format_report(report).splitlines()
    ficha = lines.index("Ficha de la entrada, la misma que la del análisis sin escala:")
    # Sin pista de escala: con georreferencia, la escala ya está en la ficha y no hay nada que preguntar.
    assert lines[:ficha] + lines[lines.index("Pruebas del render:") :] == [
        "Triaje de tc.tif y sw.tif",
        "  True Color: tc.tif · TIFF 400×200 px · 3 bandas de 8 bits · sin canal alfa · con georreferencia",
        "  SWIR: sw.tif · TIFF 400×200 px · 3 bandas de 8 bits · sin canal alfa · con georreferencia",
        "Pruebas del render:",
        "  Residuo del B04 de la True Color: L2A optimizado 0,0006 · lineal ×2,5 o HighlightCompress 0,0816 "
        "· Highlight Optimized 0,3252 (vale el menor, si baja de 0,02)",
        "  Pico de 255: True Color sin muestra · SWIR 0,000 (lineal por encima de 0,1; el de la SWIR, por "
        "encima de 0,25 si llegó en JPEG; por debajo, HighlightCompress; en la True Color solo cuenta si "
        "gana el residuo de lineal ×2,5 o HighlightCompress)",
        "B04: cuadra entre las dos imágenes. Solo dice que el tercer canal de la SWIR es el B04: "
        "B12-B8A-B04 y B12-B8-B4 no se distinguen.",
        "Con georreferencia: escenario 1 o 2, con mapa.",
    ]


def test_un_par_geotiff_float32_que_la_puerta_carga_tambien_es_el_escenario_1_o_2_con_mapa():
    # El render sin cuantizar de la descarga analítica: la puerta lo carga, como el de 8 bits, como un par
    # pintado.
    tc, sw = test_geotiff_pair.float_pair(syn.reflectance(), "cb_optimized", "hcv")
    pair = (
        InputFile("tc.tif", test_geotiff_pair.geotiff(tc)),
        InputFile("sw.tif", test_geotiff_pair.geotiff(sw)),
    )
    report = triage(*pair)
    assert (report.true_color.bits, report.swir.bits) == (32, 32)
    assert report.scenario == MAP
    assert report.input_quality == input_quality(load(list(pair)))


TC_4X6, SW_4X6 = syn.pair_dn(syn.reflectance(4, 6))
NAN_4X6 = test_geotiff_pair.geotiff(np.full((4, 6, 3), np.nan, np.float32))


@pytest.mark.parametrize(
    ("tc", "sw", "problem"),
    [
        # La SWIR, un píxel al este.
        (geotiff(TC_4X6), geotiff(SW_4X6, west_m=333920.0), "no cubren la misma zona"),
        # Las dos con el mismo CRS local: cubren la misma zona, pero no se sitúan en el mapa.
        (local_cs(TC_4X6), local_cs(SW_4X6), "no se sitúa en el mapa"),
        # float32 todo NaN: ningún píxel tiene dato.
        (NAN_4X6, NAN_4X6, "^No hay píxeles con datos: .+ sin dato\\.$"),
        # Leerlas enteras pediría 64 Mpx por imagen: se mira en la cabecera, sin leerlas.
        (
            test_geotiff_pair.huge_geotiff(TC_4X6),
            test_geotiff_pair.huge_geotiff(SW_4X6),
            r"^La True Color \(tc\.tif\) mide 8001 × 8000 px: pasa del tope de 64 millones de píxeles por "
            r"imagen; con una ventana \(window\) se lee solo una caja\. Se admiten ",
        ),
    ],
    ids=["otra-zona", "crs-local", "sin-dato", "mas-que-el-tope"],
)
def test_un_par_geotiff_que_su_carga_no_admite_no_tiene_ficha_y_dice_por_que(
    tc: bytes, sw: bytes, problem: str
):
    pair = InputFile("tc.tif", tc), InputFile("sw.tif", sw)
    with pytest.raises(UnsupportedInput, match=problem) as e:
        load(list(pair))
    report = triage(*pair)
    assert report.scenario == MAP  # la puerta lo lee como par pintado, aunque su carga no lo admita
    assert report.renders is None and report.input_quality is None
    # La puerta reconoce el par, pero su lectura no lo admite: el aviso es el error de la carga.
    assert report.warnings == (str(e.value),)
    assert format_report(report).splitlines()[-2:] == [f"{MAP}.", f"⚠ {e.value}"]


def test_el_texto_del_escenario_3_dice_lo_que_trae_cada_archivo_y_por_que_no_es_un_par():
    files = (
        InputFile("tc.tif", geotiff(np.full((4, 6, 3), 60, np.uint8))),
        InputFile("b.tif", bands_tiff(4, 6, 1)),
    )
    no_pair = (
        r"^No sé cargar 1 TIFF de 3 bandas de 8 bits, con georreferencia y 1 TIFF de 1 banda de 16 bits, "
    )
    with pytest.raises(UnsupportedInput, match=no_pair) as e:
        load(list(files))
    assert format_report(triage(*files)).splitlines() == [
        "Triaje de tc.tif y b.tif",
        "  True Color: tc.tif · TIFF 6×4 px · 3 bandas de 8 bits · sin canal alfa · con georreferencia",
        "  SWIR: b.tif · TIFF 6×4 px · 1 banda de 16 bits · sin canal alfa · sin georreferencia",
        "Escenario 3: bandas en bruto.",
        f"⚠ {e.value}",
    ]


@pytest.mark.parametrize("mode", ["RGB", "RGBA"])  # el alfa (ExtraSamples) no cuenta como cuarta banda
def test_un_tiff_sin_georreferencia_y_de_3_bandas_de_8_bits_da_el_mismo_error_que_la_carga(mode: str):
    tc = io.BytesIO()
    Image.fromarray(np.full((4, 6, len(mode)), 60, np.uint8), mode).save(tc, format="TIFF")
    with pytest.raises(UnsupportedInput, match="llegó en TIFF") as e:
        triage(
            InputFile("tc.tif", tc.getvalue()),
            InputFile("sw.png", syn.encode(np.full((4, 6, 3), 80, np.uint8))),
        )
    assert "PNG o JPG" in str(e.value)


def test_un_par_sin_ningun_pixel_con_datos_da_el_mismo_error_que_la_carga():
    black = np.zeros((4, 4, 3), np.uint8)
    with pytest.raises(UnsupportedInput, match=r"^No hay píxeles con datos: ") as e:
        load_png_pair(*files(black, black))
    with pytest.raises(UnsupportedInput) as same:
        triage(*files(black, black))
    assert str(same.value) == str(e.value)


def test_mira_el_formato_antes_de_decodificar_y_un_eps_no_llega_a_ghostscript(monkeypatch):
    def ghostscript(*args: object, **kwargs: object) -> None:
        raise AssertionError("el triaje ha decodificado un EPS con Ghostscript")

    monkeypatch.setattr(EpsImagePlugin, "Ghostscript", ghostscript)
    eps = b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 4 4\nshowpage\n%%EOF\n"
    with pytest.raises(UnsupportedInput, match=r"^La True Color \(tc.eps\) llegó en EPS\. "):
        triage(InputFile("tc.eps", eps), InputFile("sw.png", syn.encode(np.full((4, 4, 3), 80, np.uint8))))


def test_si_ninguno_se_puede_leer_el_error_es_el_de_la_true_color_como_en_la_carga():
    with pytest.raises(UnsupportedInput, match=r"^La True Color \(tc.png\) no se puede leer"):
        triage(InputFile("tc.png", b"no es una imagen"), InputFile("sw.png", b"tampoco"))


def test_sin_pixeles_que_comparar_el_b04_no_se_juzga_pero_se_avisa():
    # El B04 de la SWIR siempre por encima de la rodilla (DN ≥ 235): ningún píxel sirve para comparar.
    tc = np.full((4, 4, 3), 60, np.uint8)
    sw = np.broadcast_to(np.array([80, 80, 240], np.uint8), (4, 4, 3)).copy()
    report = triage(*files(tc, sw))
    assert report.b04_matches is None
    (warning,) = report.warnings  # el de la escena (ver la carga)
    assert warning.startswith("El B04 no se puede comparar entre las dos imágenes (no hay píxeles que ")
    lines = format_report(report).splitlines()
    assert "B04: no se puede comprobar: no hay píxeles que comparar." in lines
    assert (
        "  Residuo del B04 de la True Color: lineal ×2,5 o HighlightCompress sin muestra · "
        "Highlight Optimized sin muestra · L2A optimizado sin muestra (vale el menor, si baja de 0,02)"
    ) in lines


# --- Con los casos reales del 24 jul -------------------------------------------------------------


def real_files(folder: Path, tc: str = "true_color.png", sw: str = "swir.png") -> tuple[InputFile, InputFile]:
    for name in (tc, sw):
        if not (folder / name).exists():
            pytest.fail(f"{folder / name}: {REGENERATE}", pytrace=False)
    return InputFile(tc, (folder / tc).read_bytes()), InputFile(sw, (folder / sw).read_bytes())


@pytest.mark.slow
@pytest.mark.parametrize(
    ("folder", "true_color", "swir", "b04_matches"),
    [
        (CASES / "cb-por-defecto", Render("cb_optimized", "detected"), Render("hcv", "detected"), True),
        (CASES / "true-color-hoc", Render("hoc", "detected"), Render("linear", "detected"), True),
        # El tercer canal de la SWIR es el B8A: ningún render de la True Color cuadra, y se supone el preset.
        (CASES / "swir-b12-b11-b8a", Render("cb_optimized", "assumed"), Render("linear", "detected"), False),
    ],
    ids=lambda x: x.name if isinstance(x, Path) else None,
)
def test_con_los_casos_reales_dice_el_render_y_si_cuadra_el_b04_como_la_ficha(
    folder: Path, true_color: Render, swir: Render, b04_matches: bool
):
    tc, sw = real_files(folder)
    report = triage(tc, sw)
    assert report.renders is not None
    assert (report.renders.true_color, report.renders.swir) == (true_color, swir)
    assert report.b04_matches is b04_matches
    assert report.input_quality == input_quality(load_png_pair(tc, sw))
    assert report.scenario == "Sin georreferencia: escenario 1 o 2"


@pytest.mark.parametrize("folder", ["analitica-png", "basica-png", "basica-jpg"])
def test_con_las_exportaciones_reales_el_triaje_y_la_ficha_dicen_lo_mismo(folder: str):
    ext = folder.rsplit("-", 1)[1]
    tc, sw = real_files(EXPORTS / folder, f"true_color.{ext}", f"swir.{ext}")
    report, scene = triage(tc, sw), load_png_pair(tc, sw)
    assert report.input_quality == input_quality(scene)
    # La básica trae la barra y los rótulos: el triaje lo dice con el aviso de la carga, y la analítica, no.
    assert report.warnings == scene.warnings
    assert bool(scene.warnings) == folder.startswith("basica")


@pytest.mark.slow
@pytest.mark.parametrize(
    ("folder", "tc", "sw", "bands", "bits", "georeference", "scenario"),
    [
        (CASES / "geotiff-8bit", "true_color.tif", "swir.tif", 3, 8, "EPSG:32630, del archivo", MAP),
        # B02…B12 y SCL en uint16: son una lista de bandas, no un par, y el triaje solo carga pares, así que
        # no hay ficha.
        (CASES / "bandas", "bandas.tif", "bandas.tif", 8, 16, None, "Escenario 3: bandas en bruto"),
    ],
    ids=["geotiff-8bit", "bandas"],
)
def test_el_geotiff_real_es_el_escenario_1_o_2_con_mapa_y_las_bandas_el_3(
    folder: Path, tc: str, sw: str, bands: int, bits: int, georeference: str | None, scenario: str
):
    report = triage(*real_files(folder, tc, sw))
    assert report.scenario == scenario
    for f in (report.true_color, report.swir):
        assert (f.format, f.width, f.height, f.georeferenced) == ("TIFF", 3864, 2564, True)
        assert (f.bands, f.bits) == (bands, bits)
    quality = report.input_quality
    assert (None if quality is None else quality.georeference.value) == georeference


def test_la_exportacion_analitica_real_apunta_a_la_descarga_analitica_medium():
    report = triage(*real_files(EXPORTS / "analitica-png"))
    assert report.analytic_resolution == "MEDIUM"  # 1250 × 767 px
    # Los PNG reales traen canal alfa, opaco en toda la escena (R12).
    assert (report.swir.alpha, report.swir.transparent) == (True, 0.0)
    swir_line = "  SWIR: swir.png · PNG 1250×767 px · RGB de 8 bits · con canal alfa opaco"
    assert swir_line in format_report(report).splitlines()
