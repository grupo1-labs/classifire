"""Recalcula rumbos, sondeo y errores sin usar las funciones angulares de R06.

Comparte la segmentación, pero rehace los momentos de cada máscara, transforma
un vector local con Geod y vuelve a interpretar las columnas originales IGRA.
No escribe resultados. Uso desde la raíz:
uv run --with-requirements research/prototipos/r6-humo/estudio.py python research/prototipos/r6-humo/auditar_revision.py
"""

from datetime import datetime, timedelta
from pathlib import Path
import json
import time

import numpy as np
from PIL import Image
from pyproj import Geod, Transformer
import rasterio
from scipy import ndimage as ndi

from metodo import analizar_rgb

AQUI = Path(__file__).resolve().parent
DATOS = AQUI.parents[2] / "data/external"


def orientacion(este, norte):
    return float(np.degrees(np.arctan2(este, norte)) % 360)


def error_angular(primero, segundo):
    # La longitud de la cuerda evita reutilizar la diferencia modular del detector.
    a, b = np.deg2rad([primero, segundo])
    cuerda = np.hypot(np.sin(a) - np.sin(b), np.cos(a) - np.cos(b))
    return float(np.degrees(2 * np.arcsin(np.clip(cuerda / 2, 0, 1))))


def componentes(desde, velocidad):
    angulo = np.deg2rad(desde)
    # Componentes físicas: apuntan hacia donde se mueve el aire.
    return np.array([-velocidad * np.sin(angulo), -velocidad * np.cos(angulo)])


def sondeo_original(sondeo):
    niveles = []
    lanzamiento = datetime.strptime(sondeo["cabecera_igra"][27:31], "%H%M")
    for nivel in sondeo["niveles"]:
        linea = nivel["registro_igra"]
        presion = int(linea[9:15]) / 100
        if 700 <= presion <= 850:
            tiempo = int(linea[3:8])
            niveles.append({
                "presion": presion,
                "altura": int(linea[16:21]),
                "vector": componentes(int(linea[40:45]), int(linea[46:51]) / 10),
                "hora_utc": (lanzamiento + timedelta(minutes=tiempo // 100, seconds=tiempo % 100)).strftime("%H:%M:%S"),
            })
    extremos = [n for n in niveles if n["presion"] in (700, 850)]
    vector = sum(n["vector"] for n in extremos) / len(extremos)
    orden = sorted(niveles, key=lambda n: n["altura"])
    alturas = np.array([n["altura"] for n in orden])
    vectores = np.array([n["vector"] for n in orden])
    integral = np.sum((vectores[1:] + vectores[:-1]) / 2 * np.diff(alturas)[:, None], axis=0)
    return {
        "desde_extremos": orientacion(*(-vector)),
        "velocidad_extremos_kmh": float(np.linalg.norm(vector) * 3.6),
        "desde_integrado_por_altura": orientacion(*(-integral)),
        "horas_extremos": {str(n["presion"]): n["hora_utc"] for n in extremos},
    }


def auditar():
    referencias = json.loads((AQUI / "datos/referencias.json").read_text())
    salida = {"escenas": {}, "plumas": {}, "sondeos": {}}
    geodesia = Geod(ellps="WGS84")
    errores, superficie, capa = [], [], []
    for dia, satelite in ((24, "S2C"), (26, "S2A")):
        nombre_dia = f"{dia}jul"
        carpeta = DATOS / f"sentinel2/sierra-oeste-2026/2026-07-{dia}_{satelite}"
        tc, swir = [np.asarray(Image.open(carpeta / nombre).convert("RGB"))
                    for nombre in ("true_color.png", "swir.png")]
        resultado = analizar_rgb(tc, swir)
        etiquetas, numero = ndi.label(resultado["mascara"])
        momentos = []
        for etiqueta in range(1, numero + 1):
            mascara = etiquetas == etiqueta
            filas, columnas = np.nonzero(mascara)
            pesos = np.maximum(resultado["campo"][mascara], 1e-6).astype(float)
            frente = resultado["fuego"] & (ndi.distance_transform_edt(~mascara) <= 24)
            filas_frente, columnas_frente = np.nonzero(frente)
            origen = np.array([columnas_frente.mean(), filas_frente.mean()])
            centro = np.array([np.dot(columnas, pesos), np.dot(filas, pesos)]) / pesos.sum()
            momentos.append((float(pesos.sum()), origen, centro))
        maximo = max(peso for peso, _, _ in momentos)
        sondeo = sondeo_original(referencias["radiosondeo"]["sondeos"][nombre_dia])
        salida["sondeos"][nombre_dia] = sondeo
        suma = np.zeros(2)
        with rasterio.open(carpeta / "bandas.tif") as imagen:
            transformar = Transformer.from_crs(imagen.crs, "EPSG:4326", always_xy=True)
            for peso, origen, centro in momentos:
                if peso < 0.05 * maximo:
                    continue
                paso = resultado["paso"]
                pixel = origen * paso + paso // 2 + 0.5
                este, norte = imagen.transform * tuple(pixel)
                delta = centro - origen
                vector = np.array([imagen.transform.a * delta[0], imagen.transform.e * delta[1]])
                vector /= np.linalg.norm(vector)
                lon, lat = transformar.transform(este, norte)
                lon2, lat2 = transformar.transform(este + vector[0], norte + vector[1])
                hacia = float(geodesia.inv(lon, lat, lon2, lat2)[0] % 360)
                desde = (hacia + 180) % 360
                suma += peso * np.array([np.sin(np.deg2rad(hacia)), np.cos(np.deg2rad(hacia))])
                nombre = nombre_dia + ("_oeste" if pixel[0] < imagen.width / 2 else "_este")
                error = error_angular(desde, sondeo["desde_extremos"])
                errores.append(error)
                modelos = {}
                for modelo, datos in referencias["referencias"][nombre].items():
                    if modelo not in ("ecmwf_ifs025", "gfs_seamless", "icon_seamless"):
                        continue
                    horario = datos["hourly"]
                    hora = 11 + (20 * 60 + (7 if dia == 24 else 23)) / 3600
                    horas = np.array([int(t[11:13]) for t in horario["time"]])
                    niveles = {}
                    for nivel in ("10m", "850hPa", "800hPa", "700hPa"):
                        velocidades = np.array(horario["wind_speed_" + nivel], float)
                        direcciones = np.array(horario["wind_direction_" + nivel], float)
                        finitos = np.isfinite(velocidades) & np.isfinite(direcciones)
                        if not finitos.any():
                            continue
                        vectores = componentes(direcciones[finitos], velocidades[finitos])
                        niveles[nivel] = np.array([np.interp(hora, horas[finitos], c) for c in vectores])
                    vector_capa = np.mean([v for n, v in niveles.items() if n != "10m"], axis=0)
                    errores_modelo = [error_angular(desde, orientacion(*(-v)))
                                      for v in (niveles["10m"], vector_capa)]
                    superficie.append(errores_modelo[0])
                    capa.append(errores_modelo[1])
                    modelos[modelo] = errores_modelo
                salida["plumas"][nombre] = {
                    "hacia_verdadero": hacia,
                    "desde_verdadero": desde,
                    "error_sondeo": error,
                    "distancia_sondeo_km": geodesia.inv(lon, lat, -3.5556, 40.4667)[2] / 1000,
                    "errores_modelos_10m_capa": modelos,
                }
        salida["escenas"][nombre_dia] = orientacion(*suma)
    salida["totales"] = {
        "mae_sondeo": float(np.mean(errores)),
        "max_sondeo": max(errores),
        "mae_10m_pareado": float(np.mean(superficie)),
        "mae_capa_pareado": float(np.mean(capa)),
        "n_pares": len(capa),
        "capa_mejor": sum(b < a for a, b in zip(superficie, capa)),
    }
    return salida


if __name__ == "__main__":
    comienzo = time.perf_counter()
    print(json.dumps(auditar(), ensure_ascii=False, indent=2))
    print(f"Auditoría independiente: {time.perf_counter() - comienzo:.2f} s")
