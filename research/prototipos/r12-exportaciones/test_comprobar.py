"""Revisión R15 de las exportaciones reales y las comprobaciones de R12."""

import contextlib
import io
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest
import rasterio
from PIL import Image, JpegImagePlugin
from scipy import ndimage

import comprobar as C

RAIZ = Path(__file__).resolve().parents[3]
CB = RAIZ / "data/external/cb-exportaciones"
ESCENAS = RAIZ / "data/external/sentinel2/sierra-oeste-2026"


def dato(nombre):
    ruta = CB / f"2026-07-24_{nombre}"
    if not ruta.exists():
        pytest.skip(f"Falta la exportación local: {ruta.name}")
    return ruta


@pytest.fixture(scope="module")
def analiticas():
    for nombre in ("b12", "swir", "true_color"):
        dato(f"{nombre}_analitica_f32.tif")
    return {nombre: C.leer_tif(CB, f"{nombre}_analitica_f32.tif") for nombre in ("b12", "swir", "true_color")}


@pytest.fixture(scope="module")
def salida_completa():
    for nombre in ("swir", "true_color"):
        dato(f"{nombre}_analitica_f32.tif")
        for sufijo in ("analitica.png", "basica.png", "basica.jpg"):
            dato(f"{nombre}_{sufijo}")
    dato("b12_analitica_f32.tif")
    if not ESCENAS.exists() or len(list(ESCENAS.glob("*/bandas.tif"))) != 10:
        pytest.skip("Faltan las diez escenas de comparación")
    captura = io.StringIO()
    with pytest.MonkeyPatch.context() as cambios, contextlib.redirect_stdout(captura):
        cambios.setattr(sys, "argv", [str(Path(C.__file__)), str(CB), str(ESCENAS)])
        C.main()
    return captura.getvalue()


def test_cli_no_promedia_nbr_indefinidos(salida_completa):
    # R15-R12-H1: el NBR del JPEG contiene NaN; deben excluirse en ambos estadísticos.
    assert "NBR MAE nan" not in salida_completa
    assert "NBR MAE 0.070, p99 0.32" in salida_completa


def test_error_nbr_real_solo_en_la_interseccion_finita():
    # R15-R12-H1: reproduce MAE 0,070 y p99 0,318 usando ambos índices válidos.
    indices = []
    for extension in ("png", "jpg"):
        dato(f"swir_basica.{extension}")
        indices.append(C.fuego_y_nbr(C.leer_rgb(CB, f"swir_basica.{extension}"))[1])
    valido = np.isfinite(indices[0]) & np.isfinite(indices[1])
    assert (~valido).any()
    diferencias = np.abs(indices[0][valido] - indices[1][valido])
    assert diferencias.mean() == pytest.approx(0.070, abs=0.0005)
    assert np.percentile(diferencias, 99) == pytest.approx(0.318, abs=0.0005)


def test_iou_acepta_mascaras_con_valores_1_y_255():
    # R15-R12-H3: sumar operaciones de bits entre 1 y 255 produce IoU 1/255 para máscaras iguales.
    mascara = np.array([[0, 1], [1, 0]], np.uint8)
    assert C.iou(mascara, mascara * 255) == 1.0
    assert C.iou(mascara.astype(bool), mascara * 255) == 1.0


def test_iou_vacio_y_disjunto():
    # R15-R12-H3: se conserva la abstención en vacío y el cero para máscaras disjuntas.
    mascara = np.eye(2, dtype=bool)
    assert C.iou(mascara, ~mascara) == 0
    assert np.isnan(C.iou(np.zeros_like(mascara), np.zeros_like(mascara)))


def test_mallas_tipos_bbox_y_resolucion(analiticas):
    # R15-R12-C1: cubre todos los assert de malla y las cifras de tamaño y resolución del Outcome.
    referencia = analiticas["b12"][1]
    for nombre, (valores, perfil) in analiticas.items():
        assert perfil["dtype"] == "float32" and perfil["crs"].to_epsg() == 4326
        assert perfil["transform"] == referencia["transform"]
        assert valores.shape == ((1 if nombre == "b12" else 3), 767, 1250)
    oeste, sur, este, norte = rasterio.transform.array_bounds(767, 1250, referencia["transform"])
    np.testing.assert_allclose([oeste, sur, este, norte], [-5.005, 40.138, -3.996, 40.611], atol=.0005, rtol=0)
    assert oeste <= C.BBOX[0] and sur <= C.BBOX[1] and este >= C.BBOX[2] and norte >= C.BBOX[3]
    metros = [referencia["transform"].a * 111320 * np.cos(np.radians((sur + norte) / 2)),
              -referencia["transform"].e * 110574]
    assert all(67 < escala < 69 for escala in metros)
    assert all(57 < escala < 59 for escala in np.array(metros) * 1250 / 1470)


def test_renders_float_y_cota_real_de_b04(analiticas):
    # R15-R12-C1: el p99 de B04 es 3,3426e-8; 3e-8 es un redondeo, no una cota superior.
    b12 = analiticas["b12"][0][0]
    swir, color = [analiticas[n][0].transpose(1, 2, 0) for n in ("swir", "true_color")]
    assert ((b12 > .368) & (b12 < .8)).any() and (b12 >= .8).any()
    assert np.max(np.abs(C.render.hcv(b12) - swir[..., 0])) <= 3e-8
    valido = (swir[..., 2] < C.render.HCV_RODILLA) & (color > 0).all(-1) & (color < 1).all(-1)
    error = np.abs(C.render.inv_cb_optimizado(color * 255)[0][..., 0] - swir[..., 2] * .4)[valido]
    assert 3e-8 < np.percentile(error, 99) <= 3.4e-8


@pytest.mark.parametrize("nombre,porcentaje", [("swir", 99.969), ("true_color", 99.999)])
def test_cuantizacion_y_alfa_analiticos(analiticas, nombre, porcentaje):
    # R15-R12-C2: redondeo, diferencia máxima de 1 DN y alfa opaco en las dos analíticas.
    with Image.open(dato(f"{nombre}_analitica.png")) as imagen:
        assert imagen.mode == "RGBA" and imagen.size == (1250, 767)
        valores = np.asarray(imagen)
    assert (valores[..., 3] == 255).all()
    cuantizados = np.round(analiticas[nombre][0].transpose(1, 2, 0) * 255)
    assert 100 * np.mean(cuantizados == valores[..., :3]) == pytest.approx(porcentaje, abs=.0005)
    assert np.abs(cuantizados - valores[..., :3]).max() == 1


def test_saturacion_y_efecto_solo_de_cuantizar(analiticas):
    # R15-R12-C3: conteos 1065/1064 y fuego IoU 0,99 frente al float32.
    dato("swir_analitica.png")
    png = C.leer_rgb(CB, "swir_analitica.png")
    bruto = analiticas["b12"][0][0]
    assert (png[..., 0] == 255).sum() == 1065
    assert (bruto >= .79).sum() == 1064
    fuego_png, _ = C.fuego_y_nbr(png)
    fuego_float, _ = C.fuego_y_nbr(analiticas["swir"][0].transpose(1, 2, 0) * 255)
    assert C.iou(fuego_png, fuego_float) == pytest.approx(.99, abs=.005)


def test_fecha_es_la_mejor_de_las_diez_y_offset_correcto(salida_completa, analiticas):
    # R15-R12-C4: todos los assert de fecha y offset; las otras correlaciones redondean a ≤0,80.
    correlaciones = {nombre: float(valor) for nombre, valor in re.findall(r"(2026-[\d-]+_S2\w): r = ([\d.]+)", salida_completa)}
    assert len(correlaciones) == 10
    assert max(correlaciones, key=correlaciones.get) == C.ESCENA
    assert correlaciones[C.ESCENA] == pytest.approx(.94, abs=.005)
    assert max(v for k, v in correlaciones.items() if k != C.ESCENA) <= .805
    ruta = ESCENAS / C.ESCENA / "bandas.tif"
    if not ruta.exists():
        pytest.skip("Faltan las bandas del 24 de julio")
    b12, perfil = analiticas["b12"]
    nuestra, scl = C.a_malla(ruta, perfil)
    diferencia = np.median((b12[0] - nuestra)[nuestra > 0])
    assert diferencia == pytest.approx(.0004, abs=.0001) and abs(diferencia) < .01
    agua = ndimage.binary_erosion(scl == 6, iterations=2)
    assert agua.sum() == 1363
    assert np.median(b12[0][agua]) == pytest.approx(.0404, abs=.0001)
    assert np.median(nuestra[agua]) == pytest.approx(.0402, abs=.0001)
    assert np.percentile(b12[0], .1) == pytest.approx(.0365, abs=.0001)


@pytest.mark.parametrize("nombre,mae", [("swir", 9.0), ("true_color", 4.2)])
def test_jpeg_calidad_submuestreo_barra_y_alfa(nombre, mae):
    # R15-R12-C5: calidad 92, 4:2:0, MAE, 1470×902, alfa y barra de 36 filas.
    with Image.open(dato(f"{nombre}_basica.jpg")) as imagen:
        escala = 100 * sum(imagen.quantization[0]) / C.IJG.sum()
        assert round((200 - escala) / 2) == 92
        assert JpegImagePlugin.get_sampling(imagen) == 2
        assert imagen.size == (1470, 902)
        jpeg = np.asarray(imagen.convert("RGB"))
    with Image.open(dato(f"{nombre}_basica.png")) as imagen:
        assert imagen.mode == "RGBA" and imagen.size == (1470, 902)
        assert (np.asarray(imagen)[..., 3] == 255).all()
        png = np.asarray(imagen.convert("RGB"))
        filas = np.median(np.asarray(imagen.convert("L"))[:60].astype(float), axis=1)
    assert np.argmax(np.diff(filas)) + 1 == 36
    assert 100 * 36 / 902 == pytest.approx(4.0, abs=.05)
    assert np.abs(jpeg.astype(float) - png).mean() == pytest.approx(mae, abs=.05)
    if nombre == "swir":
        fj, nj = C.fuego_y_nbr(jpeg)
        fp, npng = C.fuego_y_nbr(png)
        assert C.iou(fj, fp) == pytest.approx(.38, abs=.005)
        assert C.iou(nj < C.NBR_QUEMADO, npng < C.NBR_QUEMADO) == pytest.approx(.57, abs=.005)


@pytest.mark.parametrize("calidad", [85, 90, 92, 95])
def test_estimador_ijg_recupera_calidades_conocidas(calidad):
    # R15-R12-C5: contrasta el estimador de R12 con JPEG codificados por Pillow.
    memoria = io.BytesIO()
    Image.new("RGB", (16, 16), (200, 10, 150)).save(memoria, format="JPEG", quality=calidad)
    memoria.seek(0)
    with Image.open(memoria) as imagen:
        escala = 100 * sum(imagen.quantization[0]) / C.IJG.sum()
    estimada = (200 - escala) / 2 if escala <= 100 else 5000 / escala
    assert round(estimada) == calidad


@pytest.mark.parametrize("sufijo", ["analitica.png", "basica.png", "basica.jpg"])
def test_detector_acierta_los_tres_pares_y_su_margen(sufijo):
    # R15-R12-C6: assert del detector y margen del JPEG medidos sobre los pares exportados.
    for nombre in ("true_color", "swir"):
        dato(f"{nombre}_{sufijo}")
    color, swir, diagnostico = C.render.detectar_render(C.leer_rgb(CB, f"true_color_{sufijo}"),
                                                       C.leer_rgb(CB, f"swir_{sufijo}"))
    assert (color, swir) == ("cb_optimizado", "hcv")
    if sufijo == "basica.jpg":
        assert diagnostico["residuos"]["cb_optimizado"] == pytest.approx(.012, abs=.0005)
        assert diagnostico["picos_255"]["swir"] == pytest.approx(.067, abs=.0005)


def test_inventario_y_grafo_de_las_exportaciones():
    # R15-R12-H4: el inventario descrito en el planteamiento suma 13 archivos, no 15.
    dato("swir_openeo.json")
    inventario = {ruta.name for ruta in CB.iterdir() if ruta.is_file()}
    esperados = {f"2026-07-24_{capa}_{sufijo}" for capa in ("swir", "true_color")
                 for sufijo in ("basica.jpg", "basica.png", "analitica.png", "analitica_f32.tif", "evalscript.js", "openeo.json")}
    esperados.add("2026-07-24_b12_analitica_f32.tif")
    assert inventario == esperados and len(inventario) == 13
    for capa in ("swir", "true_color"):
        grafo = json.loads(dato(f"{capa}_openeo.json").read_text())
        carga = next(n["arguments"] for n in grafo.values() if n["process_id"] == "load_collection")
        assert carga["downsampling"] == "NEAREST" and carga["upsampling"] == "BILINEAR"
