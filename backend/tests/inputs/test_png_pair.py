"""Seam de lectura: archivos → escena, con imágenes sintéticas de valores conocidos."""

import io
import re

import numpy as np
import pytest
from PIL import Image

from tests.helpers import png_bytes
from tests.inputs import synthetic as syn
from wildfire.core.scene import Render, RenderName
from wildfire.inputs import InputFile, UnsupportedInput, load_png_pair


def load(tc: np.ndarray, sw: np.ndarray, scale_m: float | None = None):
    """PNG RGB o RGBA, según los canales del array."""
    return load_png_pair(InputFile("tc.png", syn.encode(tc)), InputFile("sw.png", syn.encode(sw)), scale_m)


def load_jpeg(tc: np.ndarray, sw: np.ndarray):
    return load_png_pair(*jpeg_pair(tc, sw))


def jpeg_pair(tc: np.ndarray, sw: np.ndarray) -> tuple[InputFile, InputFile]:
    return InputFile("tc.jpg", syn.encode(tc, "JPEG")), InputFile("sw.jpg", syn.encode(sw, "JPEG"))


def rgb(h: int, w: int, value: tuple[int, int, int]) -> np.ndarray:
    return np.broadcast_to(np.array(value, np.uint8), (h, w, 3)).copy()


def with_alpha(image: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    return np.concatenate([image, alpha[..., None]], axis=-1)


def test_la_exportacion_por_defecto_de_copernicus_browser_se_reconoce():
    scene = load(*syn.pair_dn(syn.reflectance()))
    assert scene.true_color.render == Render("cb_optimized", "detected")
    assert scene.swir.render == Render("hcv", "detected")


@pytest.mark.parametrize("tc_render", ["linear", "hcv", "hoc", "cb_optimized"])
@pytest.mark.parametrize("swir_render", ["linear", "hcv"])
def test_cada_render_se_reconoce_y_su_inversa_devuelve_los_mismos_dn(tc_render, swir_render):
    tc, sw = syn.pair_dn(syn.reflectance(), tc_render, swir_render)
    scene = load(tc, sw)
    assert scene.true_color.render == Render(tc_render, "detected")
    assert scene.swir.render == Render(swir_render, "detected")
    # Volver a aplicar el render a la reflectancia de la escena da los mismos DN: la inversa es exacta.
    rgb = np.stack([scene.bands[b] for b in syn.TRUE_COLOR], axis=-1).astype(np.float64)
    again = syn.render(tc_render, rgb)
    np.testing.assert_array_equal(syn.to_dn(again), tc)
    # Y sin redondear, fuera del recorte, a menos de 0,03 DN. Una inversa de cb_optimized más basta que la
    # de R01 (p. ej., una tabla de 4096 pasos) se queda a casi 0,5 DN: pasaría la comparación de los DN.
    unclipped = ~np.any([scene.clipped[b] for b in syn.TRUE_COLOR], axis=0)
    np.testing.assert_allclose(again[unclipped], tc[unclipped] / 255, rtol=0, atol=1e-4)
    for i, band in enumerate(("B12", "B8A")):
        again = syn.to_dn(syn.render(swir_render, scene.bands[band].astype(np.float64)))
        np.testing.assert_array_equal(again, sw[..., i])


def test_el_png_lineal_de_f0_da_la_misma_reflectancia_que_en_f0():
    tc, sw = syn.pair_dn(syn.reflectance(), "linear", "linear")
    scene = load(tc, sw)
    f0 = (np.arange(256) / 255 / 2.5).astype(np.float32)  # la tabla de la carga lineal
    for i, band in enumerate(syn.TRUE_COLOR):
        np.testing.assert_array_equal(scene.bands[band], f0[tc[..., i]])
    for i, band in enumerate(("B12", "B8A")):
        np.testing.assert_array_equal(scene.bands[band], f0[sw[..., i]])


def test_si_no_se_distingue_el_render_se_supone_el_de_copernicus_browser():
    # 16 píxeles y un B04 que no cuadra entre las dos imágenes: ni residuos ni muestra para el pico.
    scene = load(rgb(4, 4, (60, 60, 60)), rgb(4, 4, (80, 80, 120)))
    assert scene.true_color.render == Render("cb_optimized", "assumed")
    assert scene.swir.render == Render("hcv", "assumed")


@pytest.mark.parametrize(("at_255", "swir_render"), [(190, "hcv"), (210, "linear")])
def test_la_swir_es_lineal_si_el_pico_de_255_pasa_de_0_1(at_255, swir_render):
    tc, sw = syn.pair_dn(syn.reflectance() / 2)  # sin píxeles claros: el pico lo ponen los de abajo
    sw[:5, :, 0] = 240  # 2000 píxeles de B12 entre 236 y 254…
    sw[5, :at_255, 0] = 255  # …y `at_255` en 255: el pico es at_255 / 2000
    assert load(tc, sw).swir.render == Render(swir_render, "detected")


def gray_blocks(at_255: int) -> np.ndarray:
    """Una composición gris con 32 bloques de 8 × 8 px en 240 y `at_255` bloques en 255 sobre un fondo de 100:
    el pico de 255 es at_255 / 32. El JPEG la deja intacta, porque en gris y sin bordes dentro de un bloque
    solo cuenta el coeficiente DC."""
    image = np.full((32, 512), 100, np.uint8)
    image[8:16, :256] = 240
    image[16:24, : 8 * at_255] = 255
    return np.repeat(image[..., None], 3, axis=-1)


@pytest.mark.parametrize(
    ("fmt", "at_255", "swir_render"),
    [("PNG", 6, "linear"), ("JPEG", 6, "hcv"), ("JPEG", 9, "linear")],
)
def test_con_la_swir_en_jpeg_el_pico_de_255_tiene_que_pasar_de_0_25(
    fmt: str, at_255: int, swir_render: RenderName
):
    # Picos de 0,19 y 0,28. Con JPEG, una SWIR hcv recomprimida no pasa de 0,15, y una lineal da 0,36–0,42.
    # La True Color es la misma imagen y sigue con el 0,1 de PNG: sale lineal con los dos picos.
    image = gray_blocks(at_255)
    scene = (load_jpeg if fmt == "JPEG" else load)(image, image)
    assert scene.swir.format == fmt.lower()
    assert scene.swir.render == Render(swir_render, "detected")
    assert scene.true_color.render == Render("linear", "detected")


def test_sin_pixeles_claros_la_familia_lineal_de_la_true_color_se_supone_lineal():
    # Todo por debajo de ρ = 0,3: los residuos dan la familia lineal/hcv, pero el pico no puede elegir.
    scene = load(*syn.pair_dn(syn.reflectance() / 2, "linear", "linear"))
    assert scene.true_color.render == Render("linear", "assumed")
    assert scene.swir.render == Render("hcv", "assumed")


def test_la_escena_es_aproximada_sin_georreferencia_y_con_el_render_de_cada_imagen():
    scene = load(*syn.pair_dn(syn.reflectance()))
    assert scene.radiometry == "approximate" and scene.georeference is None
    assert scene.render is None  # no hay render común: cada imagen trae el suyo
    assert scene.true_color_render == Render("cb_optimized", "detected")
    assert scene.swir_render == Render("hcv", "detected")


def test_b04_sale_de_la_true_color():
    tc, sw = syn.pair_dn(syn.reflectance())
    sw[..., 2] = 7  # un tercer canal de la SWIR que no es el B04 de la True Color
    scene = load(tc, sw)
    rgb = np.stack([scene.bands[b] for b in syn.TRUE_COLOR], axis=-1).astype(np.float64)
    np.testing.assert_array_equal(syn.to_dn(syn.cb_optimized(rgb)), tc)


def test_el_255_es_recorte_y_con_hcv_un_b12_en_255_es_al_menos_0_79():
    refl = syn.reflectance()
    refl[:5, :5, syn.BANDS.index("B12")] = 1.2  # llamas
    tc, sw = syn.pair_dn(refl)
    scene = load(tc, sw)
    assert scene.swir.render == Render("hcv", "detected")
    assert scene.clipped["B12"][:5, :5].all() and scene.clipped["B12"].sum() == 25
    assert not scene.clipped["B8A"].any()
    np.testing.assert_allclose(scene.bands["B12"][:5, :5], 0.8)  # el tope del render: solo una cota
    assert all(not m.any() for m in scene.saturated.values())  # un PNG no sabe de saturación


@pytest.mark.parametrize("tc_render", ["linear", "hcv", "hoc"])
def test_fuera_de_cb_optimizado_un_255_solo_marca_su_banda(tc_render):
    tc, sw = syn.pair_dn(syn.reflectance(), tc_render, "linear")
    tc[0, 0] = (255, 120, 0)  # un 0 en otro canal no es recorte
    scene = load(tc, sw)
    assert scene.true_color.render == Render(tc_render, "detected")
    for i, band in enumerate(syn.TRUE_COLOR):
        np.testing.assert_array_equal(scene.clipped[band], tc[..., i] == 255)


def test_en_cb_optimizado_un_canal_en_0_o_en_255_hace_poco_fiable_todo_el_pixel():
    tc, sw = syn.pair_dn(syn.reflectance())
    tc[0, 0], tc[0, 1] = (40, 30, 0), (255, 200, 180)
    scene = load(tc, sw)
    assert scene.true_color.render == Render("cb_optimized", "detected")
    for band in syn.TRUE_COLOR:
        assert scene.clipped[band][0, 0] and scene.clipped[band][0, 1]


def test_el_negro_de_relleno_no_es_valido():
    tc, sw = rgb(3, 4, (60, 60, 60)), rgb(3, 4, (80, 80, 80))
    tc[0, 0] = 0
    sw[2, 3] = 0
    sw[1, 1] = (0, 0, 5)  # un canal a cero no es relleno
    scene = load(tc, sw)
    assert not scene.valid[0, 0] and not scene.valid[2, 3]
    assert scene.valid.sum() == 10


NO_DATA = (
    "No hay píxeles con datos: en cada píxel, la True Color o la SWIR es negro de relleno, transparente o "
    "sin dato."
)


@pytest.mark.parametrize(
    ("tc", "sw"),
    [
        (rgb(4, 4, (0, 0, 0)), rgb(4, 4, (0, 0, 0))),
        (with_alpha(rgb(4, 4, (60, 60, 60)), np.zeros((4, 4), np.uint8)), rgb(4, 4, (80, 80, 80))),
        # Cada imagen tiene datos, pero donde una los tiene la otra es negra.
        (
            np.concatenate([rgb(2, 4, (60, 60, 60)), rgb(2, 4, (0, 0, 0))]),
            np.concatenate([rgb(2, 4, (0, 0, 0)), rgb(2, 4, (80, 80, 80))]),
        ),
    ],
    ids=["todo-negro", "la-true-color-transparente", "sin-solape"],
)
def test_un_par_sin_ningun_pixel_con_datos_no_se_admite(tc: np.ndarray, sw: np.ndarray):
    with pytest.raises(UnsupportedInput) as e:
        load(tc, sw)
    assert str(e.value) == NO_DATA


@pytest.mark.parametrize("k", [1, 2], ids=["mismo-tamano", "true-color-al-doble"])
def test_el_alfa_con_ceros_es_la_mascara_de_validos(k):
    tc, sw = syn.pair_dn(syn.reflectance())
    tc_alpha, sw_alpha = np.full(tc.shape[:2], 255, np.uint8), np.full(sw.shape[:2], 255, np.uint8)
    tc_alpha[:10, :20] = 0
    sw_alpha[-10:, -20:] = 0
    tc = with_alpha(tc, tc_alpha).repeat(k, axis=0).repeat(k, axis=1)  # con k = 2, se reescala
    scene = load(tc, with_alpha(sw, sw_alpha))
    assert not scene.valid[:10, :20].any() and not scene.valid[-10:, -20:].any()
    assert scene.valid.sum() == scene.valid.size - 400


def test_lo_transparente_no_cuenta_para_reconocer_el_render():
    tc, sw = syn.pair_dn(syn.reflectance())
    alpha = np.full(tc.shape[:2], 255, np.uint8)
    alpha[:10] = 0
    tc[:10], sw[:10] = 255, 255  # blanco bajo el alfa: si contara, la SWIR parecería lineal
    scene = load(with_alpha(tc, alpha), with_alpha(sw, alpha))
    assert scene.true_color.render == Render("cb_optimized", "detected")
    assert scene.swir.render == Render("hcv", "detected")


def test_con_alfa_opaco_la_escena_es_la_misma_que_sin_alfa():
    tc, sw = syn.pair_dn(syn.reflectance())
    opaque = np.full(tc.shape[:2], 255, np.uint8)
    a, b = load(with_alpha(tc, opaque), with_alpha(sw, opaque)), load(tc, sw)
    assert (a.true_color.render, a.swir.render) == (b.true_color.render, b.swir.render)
    np.testing.assert_array_equal(a.valid, b.valid)
    for band in b.bands:
        np.testing.assert_array_equal(a.bands[band], b.bands[band])


def test_un_jpg_se_admite_y_la_escena_queda_marcada_como_jpeg():
    scene = load_jpeg(*syn.pair_dn(syn.reflectance()))
    assert (scene.true_color.format, scene.swir.format) == ("jpeg", "jpeg")
    assert scene.jpeg


# --- La descarga básica: la barra y lo dibujado encima (R05) -----------------------------------------

ROAD_SHIELD = syn.ROAD_SHIELD


def test_la_barra_de_la_descarga_basica_no_es_valida_ni_es_lo_dibujado_encima():
    # La barra a media luz, como la real: en ella el B04 no cuadra, igual que en lo dibujado encima.
    scene = load(*syn.with_bar(*syn.pair_dn(syn.reflectance())))
    assert not scene.valid[:4].any()
    assert scene.overlay is not None and not scene.overlay[:4].any()  # debajo de la barra no hay imagen


@pytest.mark.parametrize(("bar_value", "bar_rows"), [(79, 4), (81, 0)], ids=["salto-de-21", "salto-de-19"])
def test_la_barra_es_un_salto_de_mas_de_20_niveles_en_la_mediana_de_las_filas(bar_value: int, bar_rows: int):
    image = rgb(100, 200, (100, 100, 100))  # la misma en las dos: el B04 cuadra con la True Color lineal
    image[:4] = bar_value
    scene = load(image, image)
    assert not scene.valid[:bar_rows].any() and scene.valid[bar_rows:].all()


def test_una_imagen_de_una_sola_fila_no_tiene_barra():
    image = rgb(1, 200, (100, 100, 100))  # sin dos filas no hay salto que medir
    assert load(image, image).warnings == ()


def test_el_relleno_de_un_borde_de_pasada_no_es_la_barra():
    # El relleno cruza la mitad de las filas en el 10 % de arriba: si contara, la mediana saltaría de 0 a 100.
    image = rgb(100, 200, (100, 100, 100))
    image[:5, :120] = 0
    image[5:10, :80] = 0
    scene = load(image, image)
    assert scene.warnings == ()
    np.testing.assert_array_equal(scene.valid, image.any(axis=-1))


@pytest.mark.parametrize("variant", ["swir-b12-b11-b8a", "true-color-con-otro-gamma"])
def test_si_el_b04_no_cuadra_lo_bastante_solo_se_excluye_la_barra_y_se_avisa(variant: str):
    refl = syn.reflectance()
    tc, sw = syn.pair_dn(refl)
    if variant == "swir-b12-b11-b8a":  # el B04 no cuadra (residuo 0,085): no se busca lo dibujado
        sw = syn.swir_b12_b11_b8a(refl)
    else:  # cuadra en la mediana (0,017), pero el 95 % de la imagen pasaría por dibujado encima
        tc = syn.to_dn((tc / 255) ** 1.1)
    tc, sw = syn.with_bar(tc, sw)
    tc[30:38, 40:48] = sw[30:38, 40:48] = ROAD_SHIELD
    scene = load(tc, sw)
    assert scene.overlay is None
    assert not scene.valid[:4].any() and scene.valid[4:].all()
    assert scene.warnings[0] == (
        "Descarga básica: se excluye la barra (4 filas), pero los rótulos no se pueden separar de la imagen "
        "(el B04 de las dos imágenes no cuadra lo bastante) y pueden dar detecciones falsas."
    )
    # Detrás, el del par que no cuadra; con el otro gamma, el B04 cuadra en la mediana y no lo hay.
    others = [w.split(" (")[0] for w in scene.warnings[1:]]
    assert others == (["El B04 no cuadra entre las dos imágenes"] if variant == "swir-b12-b11-b8a" else [])


def test_en_jpeg_con_el_b04_que_no_cuadra_tampoco_se_busca_lo_dibujado():
    # 0,0235 de más en toda la imagen: en JPEG no pasa por dibujado (0,06), pero el B04 no cuadra (0,02).
    tc, sw = syn.basic_download(64, 96)
    sw[4:, :, 2] = 65
    tc[16:19, 64:74] = sw[16:19, 64:74] = 255  # un rótulo blanco: sin un B04 que cuadre, no se separa
    scene = load_jpeg(tc, sw)
    assert scene.overlay is None
    assert scene.warnings[0].startswith("Descarga básica: se excluye la barra (4 filas), pero los rótulos")


def test_un_rotulo_es_lo_dibujado_encima_con_1_px_de_margen_y_deja_de_ser_valido():
    tc, sw = syn.basic_download()
    tc[30:38, 40:48] = sw[30:38, 40:48] = ROAD_SHIELD  # pintado igual en las dos: el B04 no cuadra
    scene = load(tc, sw)
    expected = np.zeros((100, 200), bool)
    expected[29:39, 39:49] = True
    assert scene.overlay is not None
    np.testing.assert_array_equal(scene.overlay, expected)
    assert scene.valid.sum() == 100 * 200 - 4 * 200 - 10 * 10  # sin la barra ni el rótulo
    np.testing.assert_array_equal(scene.has_image, scene.valid | expected)


@pytest.mark.parametrize("fmt", ["PNG", "JPEG"])
def test_con_jpeg_lo_dibujado_pide_mas_incoherencia_y_trozos_de_5_px(fmt: str):
    tc, sw = syn.basic_download(64, 96)  # bloques enteros de 8 × 8 del JPEG
    tc[32:34, 16:18] = sw[32:34, 16:18] = 255  # una mota blanca de 4 px
    sw[8:16, 8:16, 2] = 62  # el B04 de la SWIR, 0,019 por encima del de la True Color: no llega a 0,02
    sw[40:48, 40:48, 2] = 64  # el B04 de la SWIR, 0,022 por encima del de la True Color
    tc[48:56, 64:80] = 220  # el B04 de la True Color a 0,46: sobre la rodilla, y 0,38 más que el de la SWIR
    tc[16:19, 64:74] = sw[16:19, 64:74] = 255  # un rótulo blanco
    ext = {"PNG": "png", "JPEG": "jpg"}[fmt]
    tc_file, sw_file = (InputFile(f"{n}.{ext}", syn.encode(a, fmt)) for n, a in (("tc", tc), ("sw", sw)))
    scene = load_png_pair(tc_file, sw_file)
    expected = np.zeros((64, 96), bool)
    expected[15:20, 63:75] = True  # el rótulo, con su margen de 1 px
    if fmt == "PNG":  # en PNG basta con 0,02 y con un píxel suelto: la mota y los dos B04 desplazados también
        expected[31:35, 15:19] = expected[39:49, 39:49] = expected[47:57, 63:81] = True
    assert scene.overlay is not None
    np.testing.assert_array_equal(scene.overlay, expected)


def test_lo_dibujado_encima_no_cuenta_para_reconocer_el_render():
    scene = load(*syn.white_labels_download())
    assert scene.overlay is not None and scene.overlay[syn.WHITE_LABELS].all()
    assert scene.true_color.render == Render("cb_optimized", "detected")
    assert scene.swir.render == Render("hcv", "detected")


def test_sin_la_barra_no_se_busca_lo_dibujado_encima():
    tc, sw = syn.basic_download(bar_rows=0)
    tc[30:38, 40:48] = sw[30:38, 40:48] = ROAD_SHIELD  # sin barra, no es una descarga básica
    scene = load(tc, sw)
    assert scene.overlay is None and scene.warnings == ()
    assert scene.valid.all()


@pytest.mark.parametrize(
    ("bar_rows", "label", "warning"),
    [
        (4, None, "Descarga básica: se excluye la barra (4 filas)."),
        (1, None, "Descarga básica: se excluye la barra (1 fila)."),
        # 10 × 10 px con el margen, de 100 × 200: el 0,5 %
        (
            4,
            np.s_[30:38, 40:48],
            "Descarga básica: se excluyen la barra (4 filas) y los rótulos (0,5 % de la imagen); "
            "el área quemada bajo los rótulos se toma de sus vecinos.",
        ),
        # 3 × 3 px con el margen: el 0,045 %, que no es un 0 %
        (
            4,
            np.s_[30, 40],
            "Descarga básica: se excluyen la barra (4 filas) y los rótulos (menos del 0,1 % de la imagen); "
            "el área quemada bajo los rótulos se toma de sus vecinos.",
        ),
    ],
    ids=["barra", "barra-de-1-fila", "barra-y-rotulo", "rotulo-diminuto"],
)
def test_un_aviso_de_la_carga_dice_que_se_excluye_y_cuanto(bar_rows: int, label, warning: str):
    tc, sw = syn.basic_download(bar_rows=bar_rows)
    if label is not None:
        tc[label] = sw[label] = ROAD_SHIELD
    assert load(tc, sw).warnings == (warning,)


# --- El par que no cuadra: el B04 de las dos imágenes -----------------------------------------------

COMPOSITION_HINT = (
    "¿están cambiadas las imágenes? Si no, la SWIR quizá no sea B12-B8A-B04: hay que declarar la composición "
    "antes de analizar (--swir-composite admite: B12-B8A-B04)."
)


@pytest.mark.parametrize("variant", ["al-reves", "swir-b12-b11-b8a"])
def test_si_el_b04_no_cuadra_la_escena_pregunta_si_estan_cambiadas_las_imagenes(variant: str):
    refl = syn.reflectance()
    tc, sw = syn.pair_dn(refl)
    if variant == "al-reves":  # la SWIR subida como True Color y al revés
        tc, sw = sw, tc
    else:  # el tercer canal de la SWIR es el B8A
        sw = syn.swir_b12_b11_b8a(refl)
    (warning,) = load(tc, sw).warnings
    prefix = r"El B04 no cuadra entre las dos imágenes \(residuo 0,\d{4}; cuadra por debajo de 0,02\): "
    assert re.fullmatch(prefix + re.escape(COMPOSITION_HINT), warning)


def test_un_par_que_cuadra_no_avisa():
    assert load(*syn.pair_dn(syn.reflectance())).warnings == ()


def test_sin_pixeles_que_comparar_el_b04_tambien_avisa():
    # El B04 de la SWIR siempre por encima de la rodilla (DN ≥ 235): ningún píxel sirve para comparar.
    sw = rgb(4, 4, (80, 80, 240))
    assert load(rgb(4, 4, (60, 60, 60)), sw).warnings == (
        "El B04 no se puede comparar entre las dos imágenes (no hay píxeles que comparar): "
        + COMPOSITION_HINT,
    )


def test_la_escala_es_opcional():
    tc, sw = rgb(2, 2, (60, 60, 60)), rgb(2, 2, (80, 80, 80))
    assert load(tc, sw).scale_m is None
    assert load(tc, sw, scale_m=20).scale_m == 20


def test_una_true_color_de_otro_tamano_se_reescala_a_la_cuadricula_de_la_swir():
    tc = rgb(8, 12, (60, 60, 60))
    tc[:, :6] = (255, 255, 255)  # mitad izquierda recortada
    scene = load(tc, rgb(4, 6, (80, 80, 80)))
    assert scene.bands["B04"].shape == (4, 6)
    assert scene.clipped["B04"][:, :2].all() and not scene.clipped["B04"][:, 4:].any()
    assert (scene.true_color.width, scene.true_color.height) == (12, 8)


def tiff_bytes(a: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, format="TIFF")
    return buf.getvalue()


@pytest.mark.parametrize(
    ("tc", "message"),
    [
        (tiff_bytes(rgb(4, 4, (60, 60, 60))), "TIFF"),
        (png_bytes(np.full((4, 4), 60, np.uint8), mode="L"), "RGB"),
        (b"esto no es una imagen", "no se puede leer"),
    ],
    ids=["tiff", "gris", "no-imagen"],
)
def test_las_entradas_no_admitidas_dan_un_error_claro(tc: bytes, message: str):
    with pytest.raises(UnsupportedInput, match=f"(?i){message}") as e:
        load_png_pair(InputFile("tc", tc), InputFile("sw.png", png_bytes(rgb(4, 4, (80, 80, 80)))))
    assert "PNG o JPG" in str(e.value)  # dice qué se admite


def test_si_ninguna_se_puede_leer_el_error_es_el_de_la_true_color():
    # Las dos se decodifican a la vez: el error que sale es el de la True Color, el primero del par.
    with pytest.raises(UnsupportedInput, match=r"^La True Color \(tc.png\) no se puede leer"):
        load_png_pair(InputFile("tc.png", b"no es una imagen"), InputFile("sw.png", b"tampoco"))


def test_un_png_de_16_bits_no_se_admite():
    buf = io.BytesIO()
    Image.fromarray(np.full((4, 4), 3000, np.uint16)).save(buf, format="PNG")
    with pytest.raises(UnsupportedInput, match="8 bits"):
        load_png_pair(
            InputFile("tc.png", buf.getvalue()), InputFile("sw.png", png_bytes(rgb(4, 4, (80, 80, 80))))
        )


def test_la_ficha_de_la_entrada_con_renders_supuestos_y_sin_escala(tmp_path):
    from wildfire.pipeline import run_analysis

    tc, sw = png_bytes(rgb(2, 2, (60, 60, 60))), png_bytes(rgb(2, 2, (80, 80, 80)))
    q = run_analysis([InputFile("tc.png", tc), InputFile("sw.png", sw)], None, tmp_path).input_quality
    assert (q.format.status, q.format.value) == ("known", "PNG")
    assert q.render.status == "approximate"
    assert q.render.value == "True Color: L2A optimizado (≈ supuesto) · SWIR: HighlightCompress (≈ supuesto)"
    assert q.scale.status == "missing" and q.georeference.status == "missing"
    q = run_analysis([InputFile("tc.png", tc), InputFile("sw.png", sw)], 20, tmp_path / "b").input_quality
    assert (q.scale.status, q.scale.value) == ("known", "20 m/px")


def test_la_ficha_dice_el_render_reconocido_de_cada_imagen_y_avisa_del_jpeg(tmp_path):
    from wildfire.pipeline import run_analysis

    tc, sw = syn.pair_dn(syn.reflectance(100, 200))
    png = InputFile("tc.png", syn.encode(tc)), InputFile("sw.png", syn.encode(sw))
    q = run_analysis(png, None, tmp_path / "png").input_quality
    assert (q.format.value, q.format.note) == ("PNG", None)
    assert (q.render.status, q.render.value) == (
        "known",
        "True Color: L2A optimizado (✔ detectado) · SWIR: HighlightCompress (✔ detectado)",
    )
    q = run_analysis(jpeg_pair(tc, sw), None, tmp_path / "jpg").input_quality
    assert (q.format.value, q.format.note) == ("JPEG", "JPEG: la extensión del fuego activo es poco fiable.")
