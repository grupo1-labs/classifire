"""Regresiones adversariales de R13; datos y entregable localizados desde este archivo."""

from pathlib import Path
import json

import cv2
import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine, from_origin
from rasterio.warp import transform

import registro as R

RAIZ = Path(__file__).resolve().parents[3]
DATOS = RAIZ / "data/external"
ENTREGABLE = RAIZ / "research/teledeteccion/georreferenciacion.md"
UTM = "EPSG:32630"


def correspondencias(ruido=5, lado=2000, semilla=7):
    u, v = np.meshgrid(np.linspace(0, 1000, 20), np.linspace(0, 600, 15))
    pq = np.c_[u.ravel(), v.ravel()]
    verdad = from_origin(375000, 4475000, lado / 1000, lado / 1000)
    xy = np.column_stack(verdad * (pq[:, 0], pq[:, 1]))
    pr = xy + np.random.default_rng(semilla).normal(0, ruido, xy.shape)
    return pq, pr, verdad


@pytest.mark.parametrize("crs_ref", ["EPSG:3857", "EPSG:4326"])
def test_el_residuo_en_metros_no_depende_del_crs_de_referencia(crs_ref):
    # R13-R07-H1: georreferenciar etiquetaba las unidades de ref_crs como metros.
    pq, xy, _ = correspondencias()
    reg_utm = R.Registro(np.eye(3), len(pq), len(pq), 0, pq=pq, pr=xy)
    esperado = R.georreferenciar(reg_utm, Affine.identity(), UTM, (UTM,))[2]
    pr = np.column_stack(transform(UTM, crs_ref, xy[:, 0], xy[:, 1]))
    reg = R.Registro(np.eye(3), len(pq), len(pq), 0, pq=pq, pr=pr)
    obtenido = R.georreferenciar(reg, Affine.identity(), crs_ref, (UTM,))[2]
    assert obtenido == pytest.approx(esperado, rel=1e-6), (crs_ref, obtenido, esperado)


def test_el_residuo_del_afinado_se_mide_en_pixeles_de_referencia():
    # R13-R07-H2: multiplicar por la escala geométrica mezcla los residuos de ambos ejes.
    u, v = np.meshgrid(np.linspace(10, 90, 9), np.linspace(10, 90, 9))
    pq = np.c_[u.ravel(), v.ravel()]
    pr = pq + np.c_[0.12 * np.sin(pq[:, 0]), np.zeros(len(pq))]

    class Emparejador:
        def extraer(self, imagen):
            return None

        def emparejar(self, rq, rr):
            return pq, pr

    inicial = R.Registro(np.array([[2., 0, 10], [0, 1, 20], [0, 0, 1]]), 81, 81, 0)
    reg = R.registrar_fino(Emparejador(), np.zeros((120, 120), np.uint8),
                           np.zeros((180, 260), np.uint8), inicial)
    assert reg.aceptado
    esperado = R.rms(R.aplicar(reg.H, reg.pq), reg.pr)
    assert reg.residuo_px == pytest.approx(esperado, rel=1e-8)


def test_el_crs_de_origen_puede_quedar_indeterminado():
    # R13-R07-H3: una huella UTM pequeña puede elegir 4326 con residuo y error bajos.
    from revision import crs_ambiguo

    resultado = crs_ambiguo()
    assert resultado["crs_real"] == UTM
    assert resultado["crs_elegido"] == "EPSG:4326"
    assert resultado["error_max_m"] < 1
    assert max(resultado["residuos_m"].values()) - min(resultado["residuos_m"].values()) < .001
    assert "CRS de origen puede quedar indeterminado" in ENTREGABLE.read_text(), resultado


def exigir_datos(*rutas):
    if any(not ruta.exists() for ruta in rutas):
        pytest.skip("Faltan los datos locales de data/external")


@pytest.mark.parametrize("capa", ["true_color", "swir"])
def test_la_analitica_real_comparte_malla_y_no_tiene_20_m_por_pixel(capa):
    # R13-R07-H4: los PNG reales comparten la malla 4326 de sus TIFF, de unos 68 m.
    from revision import malla_analitica

    exigir_datos(DATOS / f"cb-exportaciones/2026-07-24_{capa}_analitica_f32.tif",
                 DATOS / f"cb-exportaciones/2026-07-24_{capa}_analitica.png")
    resultado = malla_analitica(capa)
    assert resultado["crs"] == "EPSG:4326"
    assert resultado["tamano_px"] == [1250, 767]
    assert resultado["diferencia_max_dn"] <= 1
    assert resultado["fraccion_identica"] > .999
    assert all(68 < resolucion < 69 for resolucion in resultado["resolucion_m_centro"])
    documento = ENTREGABLE.read_text()
    assert "resolución MEDIUM (0,00018°" not in documento, resultado
    assert "**Sin exportaciones reales**" not in documento, resultado
    assert "MEDIUM = 20 m" not in (Path(__file__).parent / "experimento.py").read_text()


@pytest.fixture(scope="module")
def exportaciones_reales():
    from revision import referencia, registrar_exportacion

    necesarios = [DATOS / "sentinel2/sierra-oeste-2026/2026-07-16_S2A" / archivo
                for archivo in ("bandas.tif", "true_color.png", "swir.png")]
    necesarios += [DATOS / f"cb-exportaciones/2026-07-24_{capa}_{descarga}.png"
                 for capa in ("true_color", "swir") for descarga in ("analitica", "basica")]
    necesarios += [DATOS / f"cb-exportaciones/2026-07-24_{capa}_analitica_f32.tif"
                 for capa in ("true_color", "swir")]
    exigir_datos(*necesarios)
    resultados = []
    for capa in ("true_color", "swir"):
        ref = referencia("2026-07-16_S2A", capa)
        for descarga in ("analitica", "basica"):
            resultados.append(registrar_exportacion(ref, "2026-07-16_S2A", capa, descarga))
    return resultados


def test_las_exportaciones_reales_superan_el_error_del_resumen_original(exportaciones_reales):
    # R13-R07-H4: el límite de 16 m de las consultas anteriores no cubre la analítica real.
    analiticas = [fila for fila in exportaciones_reales if fila["descarga"] == "analitica"]
    assert len(analiticas) == 2
    assert all(fila["crs"] == "EPSG:4326" for fila in analiticas)
    assert all(16 < fila["error_medio_m"] < 19 for fila in analiticas)
    documento = ENTREGABLE.read_text()
    assert "analítica real: 17–18 m de error medio" in documento, analiticas
    assert "El error que queda es de Sentinel-2, no del método" not in documento


def test_la_basica_real_se_situa_sin_inventar_una_verdad(exportaciones_reales):
    # R13-R07-H4: aceptar la básica y elegir Mercator no prueba una malla sin metadatos.
    basicas = [fila for fila in exportaciones_reales if fila["descarga"] == "basica"]
    assert len(basicas) == 2
    assert all(fila["crs"] == "EPSG:3857" and fila["inliers_fino"] > 1000 for fila in basicas)
    assert all(fila["error_medio_m"] is None and fila["error_max_m"] is None for fila in basicas)


def test_el_tiempo_real_incluye_lectura_gris_registros_y_crs(exportaciones_reales):
    # R13-R07-H4: se registran por separado el tiempo completo y el acumulado del emparejador.
    for fila in exportaciones_reales:
        etapas = fila["segundos_etapas"]
        assert set(etapas) == {"lectura", "gris", "grueso", "afinado", "crs"}
        assert fila["segundos_total"] == pytest.approx(sum(etapas.values()), abs=1e-9)
        assert fila["segundos_total"] > fila["segundos_registro"]


def test_la_tabla_real_coincide_con_los_resultados_guardados():
    # R13-R07-H4: las cifras nuevas del entregable salen del bloque R13 del JSON.
    guardados = json.loads((Path(__file__).parent / "resultados.json").read_text())["revision_r13"]
    documento = ENTREGABLE.read_text()
    for fila in guardados["exportaciones"]:
        if fila["descarga"] != "analitica":
            continue
        etiqueta = "TC" if fila["capa"] == "true_color" else "SWIR"
        fecha = int(fila["referencia"][8:10])
        cifras = f"{fila['error_medio_m']:.1f} / {fila['error_max_m']:.1f} m".replace(".", ",")
        esperado = f"| Analítica {etiqueta} | {fecha} jul | {fila['crs']} | {fila['inliers_fino']} | {cifras} |"
        assert esperado in documento


@pytest.fixture(scope="module")
def referencia_sierra():
    from revision import referencia

    carpeta = DATOS / "sentinel2/sierra-oeste-2026/2026-07-16_S2A"
    exigir_datos(carpeta / "bandas.tif", carpeta / "swir.png")
    return referencia("2026-07-16_S2A", "swir")


def test_rechazar_un_recorte_pequeno_no_demuestra_que_sea_otra_zona(referencia_sierra):
    # R13-R07: control del umbral; se rechaza una consulta verdadera si faltan rasgos.
    metodo, ref, rasgos, *_ = referencia_sierra
    pequeno = R.registrar(metodo, ref[500:564, 1000:1064], ref, rasgos, lado_ref=10000)
    grande = R.registrar(metodo, ref[500:756, 1000:1256], ref, rasgos, lado_ref=10000)
    assert pequeno.inliers < R.MIN_INLIERS and not pequeno.aceptado
    assert grande.aceptado


def test_rechaza_tres_cantos_con_referencia_de_sierra_oeste(referencia_sierra):
    # R13-R07: control con una negativa real, además de la textura aleatoria original.
    from revision import leer_rgb

    ruta = DATOS / "casos/tres-cantos-2025-08-13/jpg/swir.jpg"
    exigir_datos(ruta)
    metodo, ref, rasgos, *_ = referencia_sierra
    reg = R.registrar(metodo, R.gris(leer_rgb(ruta)), ref, rasgos, lado_ref=10000)
    assert not reg.aceptado


@pytest.mark.parametrize("escena", ["sierra-oeste-2026-07-16", "sierra-oeste-2026-07-24",
                                   "sierra-oeste-2026-07-26", "tres-cantos-2025-08-13"])
def test_la_verdad_del_recorte_usa_el_tamano_real_de_cada_eje(escena):
    # R13-R07: control del medio píxel, del orden x/y y del redondeo de la altura del recorte.
    from experimento import casos_reales

    carpeta = DATOS / "casos" / escena / "recorte-reescalado"
    exigir_datos(carpeta / "caso.json", carpeta / "true_color.png", carpeta / "swir.png")
    metadatos = json.loads((carpeta / "caso.json").read_text())
    ruta_origen = RAIZ / metadatos["escena"] / "bandas.tif"
    exigir_datos(ruta_origen)
    with rasterio.open(ruta_origen) as origen:
        afin = origen.transform
        assert origen.crs.to_epsg() == 32630
    caso = next(casos_reales(DATOS, escena, afin))
    alto, ancho = caso["true_color"].shape[:2]
    assert caso["swir"].shape[:2] == (alto, ancho)
    puntos = np.array([[.5, .5], [ancho - .5, alto - .5], [ancho, alto]])
    original = puntos * (np.array(metadatos["recorte_px_tamano"]) / [ancho, alto])
    original += metadatos["recorte_px_origen"]
    esperado = np.column_stack(afin * (original[:, 0], original[:, 1]))
    np.testing.assert_allclose(caso["verdad"](puntos), esperado, rtol=0, atol=1e-8)


@pytest.mark.parametrize("nombre_banda", ["B8A", "B04"])
def test_el_desfase_aparece_sin_sift_y_en_la_banda_nativa_de_20_m(nombre_banda):
    # R13-R07-H4: el desfase de las copias locales no requiere SIFT ni remuestrear B04.
    carpeta = DATOS / "sentinel2/sierra-oeste-2026"
    rutas = [carpeta / fecha / "bandas.tif" for fecha in ("2026-07-16_S2A", "2026-07-24_S2C")]
    exigir_datos(*rutas)
    imagenes = []
    for ruta in rutas:
        with rasterio.open(ruta) as origen:
            imagenes.append(origen.read(origen.descriptions.index(nombre_banda) + 1,
                                      window=rasterio.windows.Window(600, 500, 512, 512)).astype(np.float32))
    desplazamiento, respuesta = cv2.phaseCorrelate(imagenes[1], imagenes[0], cv2.createHanningWindow((512, 512), cv2.CV_32F))
    assert abs(desplazamiento[0]) < .3
    assert -1 < desplazamiento[1] < -.5
    assert respuesta > .7


def test_el_residuo_del_grueso_respeta_el_redondeo_de_cada_eje():
    # R13-R07-H2: al reducir dimensiones impares los dos factores de escala difieren.
    u, v = np.meshgrid(np.linspace(10, 90, 9), np.linspace(10, 45, 9))
    pq = np.c_[u.ravel(), v.ravel()]
    pr = pq + np.c_[0.12 * np.sin(pq[:, 0]), np.zeros(len(pq))]

    class Emparejador:
        def extraer(self, imagen, referencia=False):
            return None

        def emparejar(self, rq, rr):
            return pq, pr

    reg = R.registrar(Emparejador(), np.zeros((301, 701), np.uint8),
                      np.zeros((301, 701), np.uint8), lado=128)
    esperado = R.rms(R.aplicar(reg.H, reg.pq), reg.pr)
    assert reg.residuo_px == pytest.approx(esperado, rel=1e-8)
