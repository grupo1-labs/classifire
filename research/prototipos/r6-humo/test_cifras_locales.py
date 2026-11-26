"""Contrastes de R15 contra imágenes, registros IGRA y resultados reproducibles."""

from functools import cache
from pathlib import Path
import json

import numpy as np
from PIL import Image
import pytest

from auditar_revision import auditar, sondeo_original
from metodo import analizar_rgb, diferencia, hot
from estudio import leer_bandas, leer_par, analizar_bandas, verdad_espectral, recortar_rachas, sinteticas_y_cuentas

AQUI = Path(__file__).resolve().parent
DATOS = AQUI.parents[2] / "data/external"


def exigir(*rutas):
    if any(not ruta.exists() for ruta in rutas):
        pytest.skip("Faltan los datos externos necesarios para esta comprobación")


@cache
def resultados():
    return json.loads((AQUI / "resultados.json").read_text())


@cache
def escena(dia):
    satelite = "S2C" if dia == 24 else "S2A"
    carpeta = DATOS / f"sentinel2/sierra-oeste-2026/2026-07-{dia}_{satelite}"
    exigir(carpeta / "true_color.png", carpeta / "swir.png")
    tc, swir = [np.asarray(Image.open(carpeta / nombre).convert("RGB"))
                for nombre in ("true_color.png", "swir.png")]
    return analizar_rgb(tc, swir)


@pytest.mark.parametrize("dia", [24, 26])
def test_la_mascara_real_excluye_las_nubes(dia):
    # R15-R06-H2: la exclusión debe mantenerse también después del cierre real.
    salida = escena(dia)
    assert not (salida["mascara"] & salida["nube"]).any()


def test_rumbos_y_errores_recalculados_independientemente():
    # R15-R06: momentos, norte geodésico, grados meteorológicos y MAE desde los datos.
    for dia, satelite in ((24, "S2C"), (26, "S2A")):
        carpeta = DATOS / f"sentinel2/sierra-oeste-2026/2026-07-{dia}_{satelite}"
        exigir(*(carpeta / n for n in ("true_color.png", "swir.png", "bandas.tif")))
    nuevo = auditar()
    guardado = resultados()
    for dia, angulo in nuevo["escenas"].items():
        assert diferencia(angulo, guardado["resumen"][dia]["consenso_verdadero_grados"]) < 1e-5
    for nombre, pluma in nuevo["plumas"].items():
        referencia = guardado["direccion"]["por_pluma"][nombre]
        assert diferencia(pluma["hacia_verdadero"], referencia["humo_hacia_verdadero"]) < 1e-5
        assert pluma["error_sondeo"] == pytest.approx(referencia["sondeo"]["error_capa_grados"], abs=1e-5)
        assert pluma["distancia_sondeo_km"] == pytest.approx(referencia["distancia_sondeo_km"], abs=1e-6)
    totales = guardado["direccion"]["totales"]
    assert nuevo["totales"]["mae_sondeo"] == pytest.approx(totales["sondeo"]["mae_grados"], abs=1e-5)
    assert nuevo["totales"]["max_sondeo"] == pytest.approx(totales["sondeo"]["max_grados"], abs=1e-5)
    for nombre, clave in (("10m", "mae_10m"), ("capa", "mae_capa")):
        assert nuevo["totales"][f"mae_{nombre}_pareado"] == pytest.approx(totales["pareado"][clave], abs=1e-5)
    assert nuevo["totales"]["n_pares"] == totales["pareado"]["n"] == 12
    assert nuevo["totales"]["capa_mejor"] == totales["pareado"]["capa_mejor"]


def test_columnas_y_horas_del_sondeo_original():
    # R15-R06: 11:15 es el lanzamiento; cada nivel tiene su propia hora y WSPD va en décimas de m/s.
    referencias = json.loads((AQUI / "datos/referencias.json").read_text())
    for dia, sondeo in referencias["radiosondeo"]["sondeos"].items():
        assert sondeo["cabecera_igra"][27:31] == "1115"
        for nivel in sondeo["niveles"]:
            linea = nivel["registro_igra"]
            assert int(linea[9:15]) / 100 == nivel["presion_hpa"]
            assert int(linea[40:45]) == nivel["direccion_desde_grados"]
            assert int(linea[46:51]) / 10 == nivel["velocidad_ms"]
        calculo = sondeo_original(sondeo)
        esperado = {"24jul": ("11:17:14", "11:22:30"), "26jul": ("11:18:22", "11:24:26")}[dia]
        assert tuple(calculo["horas_extremos"].values()) == esperado


@pytest.mark.parametrize("dia", [23, 24, 26])
def test_matriz_de_humo_con_las_bandas_locales(dia):
    # R15-R06-H2: las cifras de retención se contrastan con las bandas y la máscara corregida.
    from scipy import ndimage as ndi

    previa = DATOS / "sentinel2/sierra-oeste-2026/2026-07-16_S2A"
    actual = DATOS / f"sentinel2/sierra-oeste-2026/2026-07-{dia}_{'S2C' if dia == 24 else 'S2A'}"
    exigir(previa / "bandas.tif", actual / "bandas.tif")
    b, _, _ = leer_bandas(actual)
    p, _, _ = leer_bandas(previa)
    if dia == 24:
        p = {k: ndi.shift(v, (0.69 / 3, -0.12 / 3), order=1, mode="nearest") for k, v in p.items()}
    referencia = verdad_espectral(b, p)
    salida = escena(dia)
    prediccion = np.where(salida["nube"], 2, np.where(salida["mascara"], 1, 0))
    matriz = [[int(((referencia == i) & (prediccion == j)).sum()) for j in range(3)] for i in range(4)]
    guardado = resultados()["nubes"][str(dia)]
    assert matriz == guardado["matriz_F1"]
    assert matriz[1][1] / sum(matriz[1]) == pytest.approx(guardado["humo_retenido_F1"])
    assert salida["estado"] == guardado["estado_F1"]
    assert int(salida["nube"].sum()) == guardado["pixeles_nube_png"]
    distancia = ndi.distance_transform_edt(~salida["nube"], sampling=20 * salida["paso"])
    cerca = int((salida["candidato"] & (distancia <= 1000)).sum())
    assert cerca == guardado["riesgo_borde_nube"]["candidatos_cerca"]
    assert int(salida["candidato"].sum()) == guardado["riesgo_borde_nube"]["candidatos_totales"]


@pytest.mark.parametrize("dia", [24, 26])
@pytest.mark.parametrize("caso", [
    "bandas", "cb-por-defecto", "cb-por-defecto-jpg", "geotiff-8bit", "jpg", "png-lineal",
    "recorte-reescalado", "swir-b12-b11-b8a", "swir-b12-b8-b4", "tamanos-distintos",
    "true-color-cb-optimizado", "true-color-hoc",
])
def test_las_doce_variantes_reproducen_los_rumbos(dia, caso):
    # R15-R06-H2/H3: la exclusión de nube y los bloques parciales cambian algunas cifras de formato.
    carpeta = DATOS / f"casos/sierra-oeste-2026-07-{dia}" / caso
    exigir(carpeta / "caso.json")
    if caso == "bandas":
        exigir(carpeta / "bandas.tif")
        salida = analizar_bandas(carpeta)
    else:
        for nombre in ("true_color", "swir"):
            if not any((carpeta / (nombre + extension)).exists() for extension in (".png", ".jpg", ".tif")):
                pytest.skip("Faltan las imágenes de esta variante")
        tc, swir = leer_par(carpeta)
        composicion = "B12-B11-B8A" if caso == "swir-b12-b11-b8a" else "B12-B8A-B04"
        salida = analizar_rgb(tc, swir, composicion=composicion)
    guardado = resultados()["controles"]["formatos"][f"{dia}jul"][caso]
    assert salida["estado"] == guardado["estado"] == "pluma"
    assert diferencia(salida["consenso_grados"], guardado["consenso_grados"]) < 1e-7
    if caso != "bandas":
        assert salida["mascara_nativa"].shape == tc.shape[:2]


def test_cifras_del_resumen_del_entregable():
    # R15-R06-H2: el resumen debe seguir las cifras regeneradas, incluidas las que cambian un decimal.
    texto = (AQUI.parents[1] / "teledeteccion/humo-y-viento.md").read_text()
    resumen = texto.split("## 1. En corto\n", 1)[1].split("## 2.", 1)[0]
    datos = resultados()
    decimal = lambda valor: f"{valor:.1f}".replace(".", ",")
    for dia, fecha in (("24jul", 24), ("26jul", 26)):
        cifras = datos["resumen"][dia]
        assert cifras["formatos_probados"] == cifras["formatos_con_pluma"] == 12
        assert f"**{decimal(cifras['consenso_verdadero_grados'])}° el {fecha}**" in resumen
        assert f"**{decimal(cifras['viento_desde_verdadero_grados'])}°**" in resumen
    totales = datos["direccion"]["totales"]
    for clave in ("rumbo_grados", "pca_grados", "tensor_grados", "tramo_cercano_grados"):
        assert f"**{decimal(totales['estimadores_sondeo'][clave])}°" in resumen
    assert f"**{decimal(totales['pareado']['mae_10m'])}° de error a 10 m**" in resumen
    assert f"**{decimal(totales['pareado']['mae_capa'])}° para la media vectorial" in resumen
    assert totales["sondeo"]["n"] == 4
    assert round(totales["sondeo"]["mae_grados"]) == 19
    assert round(totales["sondeo"]["max_grados"]) == 24
    assert datos["resumen"]["negativos_sin_pluma"] == datos["resumen"]["n_negativos"] == 4
    assert datos["resumen"]["26jul"]["max_equivariancia_grados"] < 0.1
    diferencia_formato = datos["resumen"]["26jul"]["max_diferencia_formato_grados"]
    assert f"**{decimal(diferencia_formato)}° el 26**" in resumen
    recorte = datos["resumen"]["26jul"]["variacion_estimadores_por_sistema"]["oeste"]
    assert f"**{decimal(recorte['recorte_diferencia_completo_grados'])}°**" in resumen
    validacion = datos["movimiento"]["validacion_bocanada"]
    assert not validacion["aceptado"] and validacion["primero_coincidente"] == 1
    assert (validacion["candidato"]["dx_px"], validacion["candidato"]["dy_px"]) == (66, 124)
    assert round(validacion["pearson"]["candidato"]["correlacion"], 3) == -0.051


@pytest.mark.parametrize("modelo", ["ecmwf_ifs", "era5", "meteofrance_arome_france_hd"])
def test_rachas_son_kmh_y_horas_utc(modelo):
    # R15-R06: la tabla usa rachas, no velocidad media, y 11–18 UTC equivale a 13–20 CEST.
    ruta = DATOS / f"propagacion/meteo_{modelo}.json"
    exigir(ruta)
    datos = json.loads(ruta.read_text())
    for foco in resultados()["rachas_24jul"][modelo]["focos"].values():
        punto = next(p for p in datos["puntos"] if p["latitude"] == foco["modelo_latitud"]
                     and p["longitude"] == foco["modelo_longitud"])
        assert punto["utc_offset_seconds"] == 0
        filas = recortar_rachas(punto)
        assert filas == foco["horas"]
        assert max(f["racha_kmh"] for f in filas) == foco["maximo_kmh"]
        assert [int(f["hora_utc"][11:13]) + 2 for f in filas] == list(range(13, 21))


def test_cuentas_de_paralaje_y_byram_en_si():
    # R15-R06: 0,295 es el módulo del paralaje; Nc requiere W/m y J/(kg·K).
    cuentas = sinteticas_y_cuentas()
    for velocidad, valor in cuentas["byram_ejemplo"]["Nc_por_viento_ms"].items():
        assert valor == pytest.approx(2 * 9.81 * 10_000_000 / (1.2 * 1005 * 300 * float(velocidad) ** 3))
    assert np.hypot(0.287, 0.068) == pytest.approx(0.295, abs=0.0002)
    for retardo, desplazamiento in zip((0.5, 1), cuentas["paralaje_bandas_hipotetico"]["desplazamiento_px_a_20m"]):
        assert desplazamiento == pytest.approx(7440 * retardo * 1600 / 786000 / 20)


def test_residuo_vertical_y_hot_ortogonal_conservan_el_centro():
    # R15-R06-H9: normalizar pesos conserva el rumbo; conservar el umbral no conserva la máscara.
    from metodo import estimar_pluma, recta_despejada
    from sinteticas import sintetica

    densidad, fuego = sintetica(37)
    filas, columnas = np.indices(densidad.shape)
    rojo = 0.02 + columnas / 2000
    bandas = {"B04": rojo, "B02": 0.03 + 0.5 * rojo + densidad * 0.15}
    validos = np.ones(rojo.shape, bool)
    _, pendiente = recta_despejada(bandas, validos)
    residuo = hot(bandas, validos)
    ortogonal = residuo / np.hypot(1, pendiente)
    mascara = residuo > 0.05
    primero = estimar_pluma(residuo, mascara, fuego)
    segundo = estimar_pluma(ortogonal, mascara, fuego)
    assert diferencia(primero["rumbo_grados"], segundo["rumbo_grados"]) < 1e-10
    assert np.any(mascara != (ortogonal > 0.05))
