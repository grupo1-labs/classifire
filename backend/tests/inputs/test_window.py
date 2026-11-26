"""Seam de lectura: la ventana (`window`) lee solo una caja de un GeoTIFF o de las bandas."""

import numpy as np
import pytest

from tests.inputs.synthetic import encode, pair_dn, reflectance
from tests.inputs.test_bands import ALL, UTM_10M, bands_tif, per_band, stack
from tests.inputs.test_geotiff_pair import UTM, geotiff, huge_geotiff, pair
from wildfire.core.scene import Georeference
from wildfire.inputs import InputFile, UnsupportedInput, load
from wildfire.inputs.window import Window, parse_window


def test_el_texto_de_la_ventana_va_y_vuelve():
    assert parse_window("px:10,20,30,40") == Window("px", (10, 20, 30, 40))
    assert parse_window("px:30,40,10,20") == Window("px", (10, 20, 30, 40))  # esquinas en cualquier orden
    assert str(parse_window("lonlat:-4.3,40.5,-4.1,40.3")) == "lonlat:-4.3,40.3,-4.1,40.5"
    assert str(parse_window("px: 1, 2, 3, 4")) == "px:1,2,3,4"


@pytest.mark.parametrize("text", ["1,2,3,4", "px:1,2,3", "px:1.5,2,3,4", "px:1,2,1,4", "utm:1,2,3,4"])
def test_una_ventana_mal_escrita_no_se_admite(text: str):
    with pytest.raises(UnsupportedInput, match="Ventana no válida"):
        parse_window(text)


def test_en_pixeles_las_bandas_leen_solo_la_caja_de_la_rejilla_de_20_m():
    dn = stack()
    full = load([InputFile("bandas.tif", bands_tif(dn, ALL))])
    files = per_band(dn, at_10m=("B02", "B03", "B04", "B08"))
    scene = load(files, window=parse_window("px:10,5,30,25"))
    assert (scene.width, scene.height) == (20, 20)
    np.testing.assert_array_equal(scene.bands["B04"], full.bands["B04"][5:25, 10:30])
    np.testing.assert_array_equal(scene.bands["B12"], full.bands["B12"][5:25, 10:30])
    # La afín es la de la caja: su esquina, 10 columnas y 5 filas más allá.
    assert scene.georeference == Georeference(UTM, (20.0, 0.0, 334100.0, 0.0, -20.0, 4496100.0), "file")
    assert (scene.true_color.width, scene.true_color.height) == (40, 40)  # a 10 m


def test_en_lon_lat_se_amplia_al_pixel_entero_y_se_recorta_a_la_imagen():
    from rasterio.warp import transform_bounds

    dn = stack()
    # Del píxel (col 10,5; fila 5,5) a más allá del borde derecho, en grados.
    box = transform_bounds(
        UTM, "EPSG:4326", 333900 + 10.5 * 20, 4496200 - 30 * 20, 333900 + 80 * 20, 4496200 - 5.5 * 20
    )
    scene = load([InputFile("bandas.tif", bands_tif(dn, ALL))], window=Window("lonlat", box))
    assert scene.georeference is not None
    a, _, c, _, _, f = scene.georeference.transform
    # Ida y vuelta, transform_bounds envuelve la caja: puede coger algún píxel más, nunca menos.
    assert 333900 + 7 * 20 <= c <= 333900 + 10 * 20
    assert 4496200 - 5 * 20 <= f <= 4496200 - 2 * 20
    assert c + scene.width * a == 333900 + 60 * 20  # recortada al borde derecho


def test_una_ventana_fuera_de_la_imagen_no_se_admite():
    with pytest.raises(UnsupportedInput, match="no toca la imagen"):
        load([InputFile("bandas.tif", bands_tif(stack(), ALL))], window=parse_window("px:100,100,200,200"))


def test_el_par_geotiff_tambien_lee_solo_la_caja():
    tc, sw = pair_dn(reflectance(40, 60))
    full = load(list(pair(geotiff(tc), geotiff(sw), "tif")))
    scene = load(list(pair(geotiff(tc), geotiff(sw), "tif")), window=parse_window("px:10,5,30,25"))
    assert (scene.width, scene.height) == (20, 20)
    np.testing.assert_array_equal(scene.bands["B12"], full.bands["B12"][5:25, 10:30])
    assert scene.georeference == Georeference(UTM, (20.0, 0.0, 334100.0, 0.0, -20.0, 4496100.0), "file")


def test_un_par_geotiff_que_pasa_del_tope_de_pixeles_se_lee_con_una_ventana():
    tc, sw = pair_dn(reflectance(16, 16))
    huge = list(pair(huge_geotiff(tc), huge_geotiff(sw), "tif"))  # 8001 × 8000 px cada una
    with pytest.raises(UnsupportedInput, match="mide 8001 × 8000 px: pasa del tope"):
        load(huge)
    scene = load(huge, window=parse_window("px:0,0,16,16"))  # solo se lee la caja
    assert (scene.width, scene.height) == (16, 16) and scene.valid.all()


def test_la_true_color_de_otro_tamano_lee_la_misma_zona():
    tc, sw = pair_dn(reflectance(40, 60))
    tc_10m = np.repeat(np.repeat(tc, 2, axis=0), 2, axis=1)
    scene = load(
        list(pair(geotiff(tc_10m, transform=UTM_10M), geotiff(sw), "tif")),
        window=parse_window("px:10,5,30,25"),
    )
    assert (scene.true_color.width, scene.true_color.height) == (40, 40)


def test_la_ventana_y_el_offset_no_se_aplican_donde_no_tocan():
    tc, sw = pair_dn(reflectance(4, 4))
    png = [InputFile("tc.png", encode(tc)), InputFile("sw.png", encode(sw))]
    with pytest.raises(UnsupportedInput, match="La ventana solo se lee en GeoTIFF o en bandas"):
        load(png, window=parse_window("px:0,0,2,2"))
    with pytest.raises(UnsupportedInput, match="El offset de reflectancia solo se aplica a las bandas"):
        load(list(pair(geotiff(tc), geotiff(sw), "tif")), reflectance_offset=-1000)
