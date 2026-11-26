# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "opencv-python-headless>=4.10", "rasterio>=1.4", "pillow>=10"]
# ///
"""Medidas locales de R13: exportaciones reales, CRS ambiguo y desfase entre fechas.

No descarga datos ni pesos. Conserva las filas originales de resultados.json y añade
revision_r13. La lectura de datos no depende del directorio de trabajo.
"""

import json
import resource
import time
from pathlib import Path

import cv2
import numpy as np
import rasterio
from PIL import Image
from rasterio.transform import Affine, from_origin
from rasterio.warp import transform

import registro as R

AQUI = Path(__file__).resolve().parent
DATOS = AQUI.parents[2] / "data/external"
UTM = "EPSG:32630"


def leer_rgb(ruta):
    with Image.open(ruta) as imagen:
        return np.asarray(imagen.convert("RGB"))


def puntos_utm(afin, crs, puntos):
    x, y = afin * (puntos[:, 0], puntos[:, 1])
    return np.column_stack(transform(crs, UTM, x, y) if crs != UTM else (x, y))


def rejilla(ancho, alto):
    x, y = np.meshgrid(np.linspace(.02, .98, 15) * ancho, np.linspace(.02, .98, 15) * alto)
    return np.c_[x.ravel(), y.ravel()]


def malla_analitica(capa):
    """Comprueba la correspondencia píxel a píxel del PNG y del TIFF georreferenciado."""
    carpeta = DATOS / "cb-exportaciones"
    with rasterio.open(carpeta / f"2026-07-24_{capa}_analitica_f32.tif") as origen:
        valores = origen.read().transpose(1, 2, 0)
        afin, crs, tamano = origen.transform, origen.crs.to_string(), origen.shape
    imagen = leer_rgb(carpeta / f"2026-07-24_{capa}_analitica.png")
    codificada = np.round(np.clip(valores, 0, 1) * 255).astype(np.uint8)
    assert imagen.shape == codificada.shape
    diferencia = np.abs(imagen.astype(np.int16) - codificada)
    puntos = np.array([[tamano[1] / 2, tamano[0] / 2],
                       [tamano[1] / 2 + 1, tamano[0] / 2],
                       [tamano[1] / 2, tamano[0] / 2 + 1]])
    posiciones = puntos_utm(afin, crs, puntos)
    return {"capa": capa, "crs": crs, "tamano_px": [tamano[1], tamano[0]],
            "resolucion_grados": [afin.a, -afin.e],
            "resolucion_m_centro": np.linalg.norm(posiciones[1:] - posiciones[0], axis=1).tolist(),
            "diferencia_max_dn": int(diferencia.max()), "fraccion_identica": float(np.mean(diferencia == 0))}


def referencia(fecha, capa):
    inicio = time.perf_counter()
    carpeta = DATOS / "sentinel2/sierra-oeste-2026" / fecha
    with rasterio.open(carpeta / "bandas.tif") as origen:
        afin, crs = origen.transform, origen.crs.to_string()
    imagen = R.gris(leer_rgb(carpeta / f"{capa}.png"))
    metodo = R.sift()
    rasgos = metodo.extraer(imagen, referencia=True)
    return metodo, imagen, rasgos, afin, crs, time.perf_counter() - inicio


def registrar_exportacion(ref, fecha, capa, descarga):
    """Tiempo con referencia preparada: lectura, gris, registro grueso, afinado y CRS."""
    metodo, imagen, rasgos, afin, crs_ref, _ = ref
    cv2.setRNGSeed(0)
    marcas = [time.perf_counter()]
    consulta_rgb = leer_rgb(DATOS / f"cb-exportaciones/2026-07-24_{capa}_{descarga}.png")
    marcas.append(time.perf_counter())
    consulta = R.gris(consulta_rgb)
    marcas.append(time.perf_counter())
    grueso = R.registrar(metodo, consulta, imagen, rasgos, lado_ref=10000)
    marcas.append(time.perf_counter())
    assert grueso.aceptado, (fecha, capa, descarga, grueso.inliers)
    fino = R.registrar_fino(metodo, consulta, imagen, grueso)
    marcas.append(time.perf_counter())
    assert fino.aceptado
    crs, ajustada, residuo = R.georreferenciar(fino, afin, crs_ref)
    marcas.append(time.perf_counter())
    etapas = dict(zip(("lectura", "gris", "grueso", "afinado", "crs"), np.diff(marcas).tolist()))
    candidatos = {candidato: R.georreferenciar(fino, afin, crs_ref, (candidato,))[2]
                  for candidato in R.CRS_CANDIDATOS}
    resultado = {"referencia": fecha, "capa": capa, "descarga": descarga,
              "inliers_grueso": grueso.inliers, "inliers_fino": fino.inliers,
              "crs": crs, "residuo_m": residuo, "residuos_candidatos_m": candidatos,
              "segundos_etapas": etapas, "segundos_total": marcas[-1] - marcas[0],
              "segundos_registro": fino.segundos}
    if descarga == "analitica":
        with rasterio.open(DATOS / f"cb-exportaciones/2026-07-24_{capa}_analitica_f32.tif") as origen:
            puntos = rejilla(origen.width, origen.height)
            delta = puntos_utm(ajustada, crs, puntos) - puntos_utm(origen.transform, origen.crs.to_string(), puntos)
        errores = np.linalg.norm(delta, axis=1)
        resultado.update(error_medio_m=float(errores.mean()), error_max_m=float(errores.max()),
                      sesgo_este_norte_m=delta.mean(axis=0).tolist())
    else:
        # El CRS elegido es evidencia del ajuste; la básica no trae una verdad geográfica independiente.
        resultado.update(error_medio_m=None, error_max_m=None)
    return resultado


def crs_ambiguo():
    """Huella UTM de 2 × 1,2 km con ruido reproducible de 1 m en las correspondencias."""
    x, y = np.meshgrid(np.linspace(0, 1000, 20), np.linspace(0, 600, 15))
    puntos = np.c_[x.ravel(), y.ravel()]
    verdad = from_origin(375000, 4475000, 2, 2)
    posiciones = puntos_utm(verdad, UTM, puntos)
    puntos_referencia = posiciones + np.random.default_rng(2).normal(0, 1, posiciones.shape)
    reg = R.Registro(np.eye(3), len(puntos), len(puntos), 0, pq=puntos, pr=puntos_referencia)
    ajustes = [R.georreferenciar(reg, Affine.identity(), UTM, (c,)) for c in R.CRS_CANDIDATOS]
    elegido, afin, _ = min(ajustes, key=lambda elemento: elemento[2])
    errores = np.linalg.norm(puntos_utm(afin, elegido, puntos) - posiciones, axis=1)
    return {"crs_real": UTM, "crs_elegido": elegido,
            "residuos_m": {c: residuo for c, _, residuo in ajustes},
            "error_max_m": float(errores.max())}


def desfase_local():
    """Desfase del 24 jul frente al 16 jul; contrasta SIFT con correlación de fase en B8A y B04."""
    from desfase import banda

    carpeta = DATOS / "sentinel2/sierra-oeste-2026"
    metodo = R.sift(40000, 40000)
    resultado = []
    for nombre_banda in ("B8A", "B04"):
        ref = banda(carpeta / "2026-07-16_S2A", nombre_banda)
        consulta = banda(carpeta / "2026-07-24_S2C", nombre_banda)
        cv2.setRNGSeed(0)
        reg = R.registrar(metodo, consulta, ref, lado=10000, lado_ref=10000, umbral=1)
        assert reg.aceptado
        centro = np.array([[consulta.shape[1] / 2, consulta.shape[0] / 2]])
        delta = (R.aplicar(reg.H, centro) - centro)[0]
        fase = []
        for x, y in ((600, 500), (2400, 300), (1400, 1900)):
            ventana = cv2.createHanningWindow((512, 512), cv2.CV_32F)
            desplazamiento, confianza = cv2.phaseCorrelate(np.float32(consulta[y:y + 512, x:x + 512]),
                                                  np.float32(ref[y:y + 512, x:x + 512]), ventana)
            fase.append({"recorte_xy": [x, y], "correccion_xy_px": list(desplazamiento), "respuesta": confianza})
        resultado.append({"banda": nombre_banda, "inliers": reg.inliers,
                       "correccion_xy_origen_px": reg.H[:2, 2].tolist(),
                       "desfase_origen_m": float(20 * np.linalg.norm(reg.H[:2, 2])),
                       "correccion_este_norte_centro_m": (delta * [20, -20]).tolist(), "fase": fase})
    return resultado


def principal():
    cv2.setNumThreads(2)
    inicio = time.perf_counter()
    resultado = {"hilos_opencv": 2, "semilla_opencv": 0, "crs_metrico": UTM,
              "mallas_analiticas": [malla_analitica(capa) for capa in ("true_color", "swir")],
              "crs_ambiguo": crs_ambiguo(), "referencias_segundos": {}, "exportaciones": []}
    for fecha in ("2026-07-16_S2A", "2026-07-24_S2C"):
        for capa in ("true_color", "swir"):
            ref = referencia(fecha, capa)
            resultado["referencias_segundos"][f"{fecha}/{capa}"] = ref[-1]
            for descarga in ("analitica", "basica"):
                fila = registrar_exportacion(ref, fecha, capa, descarga)
                resultado["exportaciones"].append(fila)
                print(json.dumps(fila, ensure_ascii=False), flush=True)
            del ref
    resultado["desfase_24_jul"] = desfase_local()
    resultado["segundos_experimento"] = time.perf_counter() - inicio
    resultado["ram_max_mib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    ruta = AQUI / "resultados.json"
    anteriores = json.loads(ruta.read_text())
    anteriores["revision_r13"] = resultado
    ruta.write_text(json.dumps(anteriores, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({clave: valor for clave, valor in resultado.items() if clave != "exportaciones"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    principal()
