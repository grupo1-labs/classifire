"""Contrastes independientes y límites numéricos de la revisión R13."""

import ast
import json
import re
from pathlib import Path

import numpy as np
import pytest

import render

RAIZ = Path(__file__).resolve().parents[3]


def dato(ruta_relativa):
    ruta = RAIZ / "data/external" / ruta_relativa
    if not ruta.exists():
        pytest.skip(f"No está el dato local: {ruta}")
    return ruta


def leer_exportacion(nombre):
    import rasterio

    with rasterio.open(dato(f"cb-exportaciones/2026-07-24_{nombre}_analitica_f32.tif")) as origen:
        return origen.read().astype("float64").transpose(1, 2, 0)


def test_constantes_y_canales_coinciden_con_las_fuentes_exportadas():
    # R13: contraste de las directas con los evalscripts y los grafos locales de R12.
    js = dato("cb-exportaciones/2026-07-24_true_color_evalscript.js").read_text()
    for nombre, esperado in (("maxR", render.MAX_R), ("midR", render.MID_R), ("sat", render.SAT),
                           ("gamma", render.GAMMA), ("gOff", render.G_OFF)):
        assert float(re.search(rf"const {nombre} = ([\d.]+);", js)[1]) == esperado
    assert "0.41666666666" in js and "0.0031308" in js
    for nombre, bandas, proceso in (("swir", ["B12", "B8A", "B04"], "highlight_compression"),
                                  ("true_color", ["B04", "B03", "B02"], "true_color")):
        grafo = json.loads(dato(f"cb-exportaciones/2026-07-24_{nombre}_openeo.json").read_text())
        carga = next(nodo["arguments"] for nodo in grafo.values() if nodo["process_id"] == "load_collection")
        assert carga["bands"] == bandas
        assert carga["downsampling"] == "NEAREST" and carga["upsampling"] == "BILINEAR"
        parametros = next(nodo["arguments"] for nodo in grafo.values() if nodo["process_id"] == proceso)
        if nombre == "swir":
            assert (parametros["maxInput"], parametros["clipInput"], parametros["maxOutput"]) == (0.4, 0.8, 1)
        else:
            assert [parametros[clave] for clave in ("maxR", "midR", "sat", "gamma", "gOff")] == [3, .13, 1.2, 1.8, .01]


@pytest.mark.parametrize("tipo", ["float32", "float64"])
def test_renders_coinciden_con_el_generador_independiente(tipo):
    # R13: compara las copias de generar_casos sin ejecutar su CLI ni escribir en scripts/.
    fuente = RAIZ / "scripts/generar_casos.py"
    nombres = {"lineal", "highlight_compress", "highlight_optimized", "cb_optimizado", "a_8bit"}
    arbol = ast.parse(fuente.read_text())
    modulo = ast.Module(body=[nodo for nodo in arbol.body if isinstance(nodo, ast.FunctionDef) and nodo.name in nombres],
                        type_ignores=[])
    espacio_nombres = {"np": np, "GANANCIA": 2.5}
    exec(compile(modulo, str(fuente), "exec"), espacio_nombres)
    valores = np.random.default_rng(13).uniform(-.1, 3.5, (2000, 3)).astype(tipo)
    canales = ("B04", "B03", "B02")
    bandas = {nombre: valores[:, i] for i, nombre in enumerate(canales)}
    for nombre, generador in (("lineal", "lineal"), ("hcv", "highlight_compress"),
                             ("hoc", "highlight_optimized"), ("cb_optimizado", "cb_optimizado")):
        np.testing.assert_array_equal(render.a_8bit(render.RENDERS[nombre][0](valores)),
                                      espacio_nombres["a_8bit"](espacio_nombres[generador](bandas, canales)))


def test_hcv_reproduce_la_banda_independiente_exportada():
    # R13-R01-H8: el máximo ≤3·10⁻⁸ sí se sostiene para B12, incluidos los dos tramos.
    b12, swir = leer_exportacion("b12")[..., 0], leer_exportacion("swir")
    assert (b12 > .8).any() and ((b12 > .368) & (b12 < .8)).any()
    assert np.max(np.abs(render.hcv(b12) - swir[..., 0])) <= 3e-8


@pytest.mark.parametrize("nombre", ["true_color", "swir"])
def test_png_real_apoya_redondear_por_255_y_no_truncar_ni_usar_256(nombre):
    # R13: contraste real del cuantizador; los empates exactos no quedan demostrados por estos datos.
    from PIL import Image

    valores = leer_exportacion(nombre)
    rgba = np.asarray(Image.open(dato(f"cb-exportaciones/2026-07-24_{nombre}_analitica.png")))
    assert rgba.shape == (767, 1250, 4) and (rgba[..., 3] == 255).all()
    png = rgba[..., :3]
    redondeados = render.a_8bit(valores)
    coincidencia = (redondeados == png).mean()
    assert coincidencia > .999
    assert np.abs(redondeados.astype(int) - png).max() <= 1
    for alternativa in (np.floor(valores * 255), np.clip(np.round(valores * 256), 0, 255)):
        assert (alternativa == png).mean() < coincidencia


def test_malla_y_dimensiones_de_las_exportaciones_reales():
    # R13: EPSG:4326 y ~68 m/px se leen del TIFF; el PNG básico solo aporta sus dimensiones.
    import rasterio
    from PIL import Image

    for nombre, cantidad in (("b12", 1), ("true_color", 3), ("swir", 3)):
        with rasterio.open(dato(f"cb-exportaciones/2026-07-24_{nombre}_analitica_f32.tif")) as origen:
            assert origen.crs.to_epsg() == 4326
            assert origen.count == cantidad and origen.dtypes == ("float32",) * cantidad
            assert (origen.width, origen.height) == (1250, 767)
            np.testing.assert_allclose([origen.transform.a, -origen.transform.e], [.000807495, .000615853], atol=5e-10, rtol=0)
            np.testing.assert_allclose([origen.transform.c, origen.transform.f], [-5.004959, 40.610825], atol=1e-6, rtol=0)
            latitud = (origen.bounds.top + origen.bounds.bottom) / 2
            metros = [origen.transform.a * 111320 * np.cos(np.radians(latitud)), -origen.transform.e * 110574]
            assert all(67 < valor < 69 for valor in metros)
    for nombre in ("true_color", "swir"):
        for ext in ("png", "jpg"):
            with Image.open(dato(f"cb-exportaciones/2026-07-24_{nombre}_basica.{ext}")) as origen:
                assert origen.size == (1470, 902)


def test_b12_exportado_coincide_con_bandas_escaladas_sin_restar_otro_offset():
    # R13-R01-H9: compara B12 independiente con bandas.tif /10000 en la misma malla.
    import rasterio
    from rasterio.warp import Resampling, reproject
    from scipy import ndimage

    with rasterio.open(dato("cb-exportaciones/2026-07-24_b12_analitica_f32.tif")) as exportada:
        bruto = exportada.read(1)
        remuestreadas = {}
        with rasterio.open(dato("sentinel2/sierra-oeste-2026/2026-07-24_S2C/bandas.tif")) as origen:
            for nombre in ("B12", "SCL"):
                destino = np.zeros(bruto.shape, dtype="uint16")
                reproject(rasterio.band(origen, origen.descriptions.index(nombre) + 1), destino,
                          dst_transform=exportada.transform, dst_crs=exportada.crs,
                          src_nodata=0, dst_nodata=0, resampling=Resampling.nearest)
                remuestreadas[nombre] = destino
    bandas = remuestreadas["B12"] / 10000
    diferencia = np.median((bruto - bandas)[bandas > 0])
    assert diferencia == pytest.approx(.0004, abs=.0001)
    agua = ndimage.binary_erosion(remuestreadas["SCL"] == 6, iterations=2)
    assert agua.sum() == 1363
    assert np.median(bruto[agua]) == pytest.approx(.0404, abs=.0001)
    assert np.median(bandas[agua]) == pytest.approx(.0402, abs=.0001)


@pytest.mark.parametrize("sufijo", ["analitica.png", "basica.png", "basica.jpg"])
def test_detector_conserva_los_tres_pares_reales(sufijo):
    # R13-R01-H5: abstenerse sin muestra no altera la identificación de los pares de R12.
    from PIL import Image

    imagenes = [np.asarray(Image.open(dato(f"cb-exportaciones/2026-07-24_{nombre}_{sufijo}")).convert("RGB"))
              for nombre in ("true_color", "swir")]
    assert render.detectar_render(*imagenes)[:2] == ("cb_optimizado", "hcv")


def test_jpg_real_conserva_sus_cifras_al_excluir_nbr_indefinidos():
    # R13-R01-H3: el NBR del JPG real se resume solo donde ambas imágenes lo definen.
    from PIL import Image
    from experimento import nbr, regla_fuego, comparar_mascaras

    indices, fuegos = [], []
    for ext in ("png", "jpg"):
        imagen = np.asarray(Image.open(dato(f"cb-exportaciones/2026-07-24_swir_basica.{ext}")).convert("RGB"))
        valores = render.inv_hcv(imagen)[0]
        indices.append(nbr(valores[..., 1], valores[..., 0]))
        fuegos.append(regla_fuego(valores[..., 0], valores[..., 1]))
    validos = np.isfinite(indices[0]) & np.isfinite(indices[1])
    diferencia = np.abs(indices[0] - indices[1])[validos]
    assert diferencia.mean() == pytest.approx(.07, abs=.0005)
    assert np.percentile(diferencia, 99) == pytest.approx(.32, abs=.005)
    assert comparar_mascaras(fuegos[1], fuegos[0], np.ones(validos.shape, bool))["iou"] == pytest.approx(.38, abs=.005)
    assert comparar_mascaras(indices[1] < -.25, indices[0] < -.25, validos)["iou"] == pytest.approx(.57, abs=.005)


def test_raiz_pequena_gamma_y_srgb_en_los_extremos_invertibles():
    # R13: la raíz pequeña y sRGB⁻¹ conservan valores muy oscuros y cercanos al blanco.
    reflectancia = np.r_[0, np.geomspace(1e-12, 2.5, 300)]
    np.testing.assert_allclose(render._inv_adj(render._adj(reflectancia)), reflectancia, atol=1e-9)
    lineal = np.array([0, 1e-12, .0031308 - 1e-8, .0031308 + 1e-8, .5, 1 - 1e-12, 1])
    np.testing.assert_allclose(render._inv_srgb(render._srgb(lineal)), lineal, atol=1e-12)
    np.testing.assert_allclose(render._inv_adj_gamma(render._adj_gamma(lineal)), lineal, atol=1e-12)


def test_rodilla_y_extremos_de_cuantizacion_se_calculan_por_intervalos():
    # R13-R01-H7: DN 235 cruza la rodilla; DN 255 empieza antes del recorte físico.
    extremos = np.array([234.5, 235.5, 254.5])
    invertidos = render.inv_hcv(extremos)[0]
    np.testing.assert_allclose(invertidos, [.367843137254902, .387058823529412, .789411764705882])
    np.testing.assert_allclose(render.hcv(invertidos) * 255, extremos)
    assert render.inv_lineal(np.array([254.5]))[0][0] == pytest.approx(.39921568627451)


def test_fuego_con_nir_positivo_muy_pequeno_no_usa_un_epsilon():
    # R13-R01-H2: el cociente conserva su límite sin deformar reflectancias positivas pequeñas.
    from experimento import regla_fuego

    assert regla_fuego(np.full((2, 2), .35), np.full((2, 2), 1e-12)).all()
