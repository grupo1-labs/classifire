# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10", "shapely>=2", "pyproj", "matplotlib"]
# ///
"""Experimentos R06. Ejecutar desde la raíz: uv run .../estudio.py.

--rapido inspecciona dos PNG.
"""

import sys
import argparse
import json
import time
import resource
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import Affine
from pyproj import Transformer, Proj, Geod
from scipy import ndimage as ndi
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from metodo import analizar_rgb, analizar_campos, clasificar, fuego_activo, diferencia, media_circular, hot

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
DATOS = RAIZ / "data/external"
S2 = DATOS / "sentinel2"
ESCENAS = {"24jul": S2 / "sierra-oeste-2026/2026-07-24_S2C", "26jul": S2 / "sierra-oeste-2026/2026-07-26_S2A"}


def serializable(valor):
    if isinstance(valor, dict):
        return {k: serializable(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [serializable(v) for v in valor]
    if isinstance(valor, np.ndarray):
        return valor.tolist()
    if isinstance(valor, np.generic):
        return valor.item()
    return valor


def imagen(carpeta, nombre, forma=None):
    ruta = next((carpeta / (nombre + e) for e in (".png", ".jpg", ".tif") if (carpeta / (nombre + e)).exists()))
    if ruta.suffix == ".tif":
        with rasterio.open(ruta) as s:
            im = Image.fromarray(s.read().transpose(1, 2, 0))
    else:
        im = Image.open(ruta).convert("RGB")
    if forma is not None and im.size != forma:
        im = im.resize(forma, Image.Resampling.BOX)
    return np.asarray(im)


def leer_par(carpeta):
    sw = imagen(carpeta, "swir")
    tc = imagen(carpeta, "true_color", (sw.shape[1], sw.shape[0]))
    return tc, sw


def leer_bandas(carpeta, paso=3):
    with rasterio.open(carpeta / "bandas.tif") as s:
        alto, ancho = int(np.ceil(s.height / paso)), int(np.ceil(s.width / paso))
        d = {
            n: s.read(i, out_shape=(alto, ancho), resampling=Resampling.nearest).astype(np.float32) / 10000
            for i, n in enumerate(s.descriptions, 1)
            if n != "SCL"
        }
        t = s.transform * Affine.scale(s.width / ancho, s.height / alto)
        crs = s.crs
    return d, t, crs


def resumir(r):
    return {
        k: serializable(r[k])
        for k in ("estado", "plumas", "consenso_grados", "resultante", "paso", "render_tc", "render_swir", "relativo")
        if k in r
    } | {"pixeles_mascara": int(r["mascara"].sum()), "forma_trabajo": list(r["mascara"].shape)}


def analizar_bandas(carpeta):
    b, _, _ = leer_bandas(carpeta)
    validos = (b["B02"] > 0) & (b["B12"] > 0)
    c = clasificar(b, validos)
    fuego = fuego_activo(b)
    r = analizar_campos(c["campo"], fuego, c["nube"])
    r.update(campo=c["campo"], fuego=fuego, nube=c["nube"], paso=3)
    return r


def referencias_viento(escenas):
    referencias = json.loads((AQUI / "datos/referencias.json").read_text())
    salida, errores = {}, {k: [] for k in ("10m", "850hPa", "800hPa", "700hPa", "capa", "sondeo")}
    for dia, escena in escenas.items():
        carpeta = ESCENAS[dia]
        with rasterio.open(carpeta / "bandas.tif") as s:
            transformar = Transformer.from_crs(s.crs, "EPSG:4326", always_xy=True)
            proyeccion = Proj(s.crs)
            for p in escena["plumas"]:
                x, y = (np.array(p["foco_xy"]) + 0.5) * escena["paso"]
                nombre = dia + ("_oeste" if x < s.width / 2 else "_este")
                lon, lat = transformar.transform(*(s.transform * (x, y)))
                convergencia = proyeccion.get_factors(lon, lat).meridian_convergence
                verdadero = (p["viento_desde_grados"] + convergencia) % 360
                registro = {
                    "latitud": lat,
                    "longitud": lon,
                    "convergencia_grados": convergencia,
                    "humo_hacia_verdadero": (verdadero + 180) % 360,
                    "viento_desde_verdadero": verdadero,
                    "modelos": {},
                }
                registro["distancia_sondeo_km"] = Geod(ellps="WGS84").inv(lon, lat, -3.5556, 40.4667)[2] / 1000
                hora = 11 + (20 * 60 + (7 if dia == "24jul" else 23)) / 3600
                for modelo, datos in referencias["referencias"][nombre].items():
                    h = datos["hourly"]
                    tiempos = [int(t[11:13]) for t in h["time"]]
                    niveles, vectores = {}, []
                    for nivel in ("10m", "850hPa", "800hPa", "700hPa"):
                        if "wind_speed_" + nivel not in h:
                            continue
                        velocidades = np.array(h["wind_speed_" + nivel], float)
                        direcciones = np.array(h["wind_direction_" + nivel], float)
                        finito = np.isfinite(velocidades) & np.isfinite(direcciones)
                        if not finito.any():
                            continue
                        a = np.deg2rad(direcciones[finito])
                        u, v = velocidades[finito] * np.sin(a), velocidades[finito] * np.cos(a)
                        ui, vi = (
                            np.interp(hora, np.array(tiempos)[finito], u),
                            np.interp(hora, np.array(tiempos)[finito], v),
                        )
                        desde = float(np.degrees(np.arctan2(ui, vi)) % 360)
                        error = diferencia(verdadero, desde)
                        niveles[nivel] = {
                            "velocidad_kmh": float(np.hypot(ui, vi)),
                            "desde_grados": desde,
                            "error_grados": error,
                            "error_09_14_min_max": [
                                min(diferencia(verdadero, d) for d in direcciones[finito]),
                                max(diferencia(verdadero, d) for d in direcciones[finito]),
                            ],
                            "giro_09_14_max_grados": max(diferencia(desde, d) for d in direcciones[finito]),
                        }
                        if "geopotential_height_" + nivel in h:
                            niveles[nivel]["altura_m_snm"] = float(
                                np.interp(hora, tiempos, h["geopotential_height_" + nivel])
                            )
                            niveles[nivel]["altura_sobre_suelo_api_m"] = (
                                niveles[nivel]["altura_m_snm"] - datos["elevation"]
                            )
                        errores[nivel].append(error)
                        if nivel != "10m":
                            vectores.append((ui, vi))
                    if vectores:
                        u, v = np.mean(vectores, axis=0)
                        desde = float(np.degrees(np.arctan2(u, v)) % 360)
                        error = diferencia(verdadero, desde)
                        niveles["capa"] = {
                            "desde_grados": desde,
                            "velocidad_kmh": float(np.hypot(u, v)),
                            "error_grados": error,
                        }
                        errores["capa"].append(error)
                    registro["modelos"][modelo] = niveles
                niveles_sondeo = referencias["radiosondeo"]["sondeos"][dia]["niveles"]
                dos = [next(n for n in niveles_sondeo if n["presion_hpa"] == presion) for presion in (850, 700)]
                a = np.deg2rad([n["direccion_desde_grados"] for n in dos])
                vel = np.array([n["velocidad_ms"] for n in dos])
                u, v = np.mean(vel * np.sin(a)), np.mean(vel * np.cos(a))
                desde = float(np.degrees(np.arctan2(u, v)) % 360)
                registro["sondeo"] = {
                    "desde_capa_grados": desde,
                    "velocidad_capa_kmh": float(np.hypot(u, v) * 3.6),
                    "niveles": dos,
                    "error_capa_grados": diferencia(verdadero, desde),
                    "errores_estimadores": {
                        clave: diferencia((p[clave] + 180 + convergencia) % 360, desde)
                        for clave in ("rumbo_grados", "pca_grados", "tensor_grados")
                    },
                }
                cercano = p["rumbo_cerca_lejos_grados"][0]
                registro["tramo_cercano"] = {
                    "rumbo_imagen_grados": cercano,
                    "humo_hacia_verdadero": (cercano + convergencia) % 360,
                    "viento_desde_verdadero": (cercano + 180 + convergencia) % 360,
                }
                registro["sondeo"]["errores_estimadores"]["tramo_cercano_grados"] = diferencia(
                    registro["tramo_cercano"]["viento_desde_verdadero"], desde
                )
                errores["sondeo"].append(registro["sondeo"]["error_capa_grados"])
                for nivel in ("10m", "850hPa", "800hPa", "700hPa", "capa"):
                    valores = [d[nivel]["desde_grados"] for d in registro["modelos"].values() if nivel in d]
                    media, r = media_circular(valores)
                    registro.setdefault("dispersion_modelos", {})[nivel] = {
                        "media_desde_grados": media,
                        "desviacion_circular_grados": float(np.degrees(np.sqrt(-2 * np.log(max(r, 1e-9))))),
                        "separacion_maxima_grados": max(diferencia(a, b) for a in valores for b in valores),
                    }
                # No todos los niveles de presión están sobre el suelo del foco.
                registro["elevacion_suelo_api_m"] = {
                    m: d.get("elevation") for m, d in referencias["referencias"][nombre].items()
                }
                salida[nombre] = registro
    totales = {
        nivel: {"mae_grados": float(np.mean(v)), "max_grados": max(v), "n": len(v)} for nivel, v in errores.items() if v
    }
    # Comparación pareada: exactamente los mismos modelos con superficie y altura.
    pares = [
        (m["10m"]["error_grados"], m["capa"]["error_grados"])
        for r in salida.values()
        for m in r["modelos"].values()
        if "capa" in m
    ]
    totales["pareado"] = {
        "n": len(pares),
        "mae_10m": float(np.mean([v[0] for v in pares])),
        "mae_capa": float(np.mean([v[1] for v in pares])),
        "capa_mejor": sum(b < a for a, b in pares),
    }
    totales["estimadores_sondeo"] = {
        k: float(np.mean([r["sondeo"]["errores_estimadores"][k] for r in salida.values()]))
        for k in ("rumbo_grados", "pca_grados", "tensor_grados", "tramo_cercano_grados")
    }
    sin_calma = [
        (m["10m"]["error_grados"], m["capa"]["error_grados"])
        for r in salida.values()
        for m in r["modelos"].values()
        if "capa" in m and m["10m"]["velocidad_kmh"] >= 5
    ]
    totales["pareado_sin_calma"] = {
        "n": len(sin_calma),
        "mae_10m": float(np.mean([a for a, b in sin_calma])),
        "mae_capa": float(np.mean([b for a, b in sin_calma])),
    }
    return {"por_pluma": salida, "totales": totales}


def recortar_rachas(respuesta):
    """Rachas y dirección horaria a 10 m; la dirección no es la de cada racha."""
    unidades = respuesta["hourly_units"]
    if unidades["wind_gusts_10m"] != "km/h" or unidades["wind_direction_10m"] != "°":
        raise ValueError("Se requieren rachas en km/h y dirección en grados")
    h = respuesta["hourly"]
    return [
        {"hora_utc": t, "racha_kmh": h["wind_gusts_10m"][i], "desde_grados": h["wind_direction_10m"][i]}
        for i, t in enumerate(h["time"])
        if t[:10] == "2026-07-24" and 11 <= int(t[11:13]) <= 18
    ]


def rachas_tarde(direccion):
    """Recorta R04 en el punto devuelto más próximo a cada foco, sin descargar."""
    salida = {}
    for modelo in ("ecmwf_ifs", "era5", "meteofrance_arome_france_hd"):
        ruta = DATOS / f"propagacion/meteo_{modelo}.json"
        bruto = ruta.read_bytes()
        datos = json.loads(bruto)
        focos = {}
        for sistema in ("oeste", "este"):
            foco = direccion["por_pluma"]["24jul_" + sistema]
            cercano = min(
                datos["puntos"],
                key=lambda p: (
                    (p["latitude"] - foco["latitud"]) ** 2 + ((p["longitude"] - foco["longitud"]) * 0.76) ** 2
                ),
            )
            filas = recortar_rachas(cercano)
            if len(filas) != 8 or any(f["racha_kmh"] is None or f["desde_grados"] is None for f in filas):
                raise ValueError(f"Faltan horas o variables para {modelo}, {sistema}")
            maximo = max(f["racha_kmh"] for f in filas)
            focos[sistema] = {
                "foco_latitud": foco["latitud"],
                "foco_longitud": foco["longitud"],
                "modelo_latitud": cercano["latitude"],
                "modelo_longitud": cercano["longitude"],
                "distancia_foco_km": Geod(ellps="WGS84").inv(
                    foco["longitud"], foco["latitud"], cercano["longitude"], cercano["latitude"]
                )[2]
                / 1000,
                "horas": filas,
                "maximo_kmh": maximo,
                "horas_maximo": [f for f in filas if f["racha_kmh"] == maximo],
                "diferencia_maximo_menos_65_kmh": maximo - 65,
                "horas_al_menos_65": [f for f in filas if f["racha_kmh"] >= 65],
            }
        salida[modelo] = {
            "origen_local": str(ruta.relative_to(RAIZ)),
            "sha256": hashlib.sha256(bruto).hexdigest(),
            "unidades": {"racha": "km/h", "direccion": "grados desde el norte, de donde viene"},
            "focos": focos,
        }
    return salida


def procedencia():
    rutas = list(AQUI.glob("*.py")) + [AQUI.parent / "r1-render/render.py", AQUI.parent / "r5-falsos-positivos/humo.py"]
    geometrias = {}
    for nombre, carpeta in ESCENAS.items():
        with rasterio.open(carpeta / "bandas.tif") as s:
            geometrias[nombre] = {
                "crs": s.crs.to_string(),
                "forma": [s.height, s.width],
                "pixel_m": [abs(s.transform.a), abs(s.transform.e)],
            }
    return {
        "sha256_codigo": {str(p.relative_to(RAIZ)): hashlib.sha256(p.read_bytes()).hexdigest() for p in rutas},
        "fuentes_locales": ["data/external/sentinel2/", "data/external/casos/", "data/external/propagacion/"],
        "geometrias": geometrias,
        "referencias_sha256": hashlib.sha256((AQUI / "datos/referencias.json").read_bytes()).hexdigest(),
    }


def controles_y_formatos(escenas):
    formatos, negativos, transformaciones, sensibilidad = {}, {}, {}, {}
    for dia, carpeta in ESCENAS.items():
        fecha = "24" if dia == "24jul" else "26"
        formatos[dia] = {}
        for caso in sorted((DATOS / f"casos/sierra-oeste-2026-07-{fecha}").iterdir()):
            if not (caso / "caso.json").exists():
                continue
            if caso.name == "bandas":
                r = analizar_bandas(caso)
            else:
                tc, sw = leer_par(caso)
                composicion = "B12-B11-B8A" if caso.name == "swir-b12-b11-b8a" else "B12-B8A-B04"
                r = analizar_rgb(tc, sw, composicion=composicion)
            formatos[dia][caso.name] = resumir(r) | {
                "diferencia_consenso_grados": diferencia(r["consenso_grados"], escenas[dia]["consenso_grados"])
                if r["consenso_grados"] is not None
                else None
            }
            meta = json.loads((caso / "caso.json").read_text())
            ox, oy = meta.get("recorte_px_origen", (0, 0))
            resolucion = meta.get("resolucion_m", 20)
            escala = (resolucion["swir"] if isinstance(resolucion, dict) else resolucion) / 20
            diferencias = {}
            for p in r["plumas"]:
                x = p["foco_xy"][0] * r["paso"] * escala + ox
                sistema = "oeste" if x < 1932 else "este"
                base = next(
                    (
                        q
                        for q in escenas[dia]["plumas"]
                        if ("oeste" if q["foco_xy"][0] * 3 < 1932 else "este") == sistema
                    ),
                    None,
                )
                if base:
                    diferencias[sistema] = {
                        "rumbo_grados": p["rumbo_grados"],
                        "diferencia_grados": diferencia(p["rumbo_grados"], base["rumbo_grados"]),
                        "rumbo_cercano_grados": p["rumbo_cerca_lejos_grados"][0],
                        "diferencia_cercano_grados": diferencia(
                            p["rumbo_cerca_lejos_grados"][0], base["rumbo_cerca_lejos_grados"][0]
                        ),
                    }
            formatos[dia][caso.name]["por_sistema"] = diferencias
            if caso.name != "bandas":
                relativo = analizar_rgb(tc, sw, composicion=composicion, forzar_relativo=True)
                formatos[dia][caso.name]["relativo_forzado"] = {
                    "estado": relativo["estado"],
                    "consenso_grados": relativo["consenso_grados"],
                    "diferencia_grados": diferencia(relativo["consenso_grados"], escenas[dia]["consenso_grados"])
                    if relativo["consenso_grados"] is not None
                    else None,
                }
            print("formato", dia, caso.name, round(r["consenso_grados"] or 0, 2), flush=True)
        tc, sw = leer_par(carpeta)
        base = analizar_rgb(tc, sw)
        sensibilidad[dia] = []
        for umbral in (0.04, 0.05, 0.06):
            for radio in (12, 24, 36):
                r = analizar_campos(base["campo"], base["fuego"], base["nube"], umbral=umbral, radio=radio)
                sensibilidad[dia].append({"umbral": umbral, "radio": radio, **resumir(r)})
        relativo = analizar_rgb(tc, sw, forzar_relativo=True)
        formatos[dia]["relativo_forzado"] = resumir(relativo)
        transformaciones[dia] = {}
        for nombre, funcion, esperado in [
            ("rotacion90", np.rot90, (base["consenso_grados"] - 90) % 360),
            ("reflejo", np.fliplr, (-base["consenso_grados"]) % 360),
        ]:
            r = analizar_rgb(funcion(tc), funcion(sw))
            transformaciones[dia][nombre] = {
                "esperado": esperado,
                "observado": r["consenso_grados"],
                "error_grados": diferencia(esperado, r["consenso_grados"]),
            }
    for nombre in (
        "sierra-oeste-2026/2026-07-16_S2A",
        "sierra-oeste-2026/2026-07-29_S2B",
        "sierra-oeste-2026/2026-08-08_S2B",
        "tres-cantos-2025/2025-08-13_S2B",
    ):
        tc, sw = leer_par(S2 / nombre)
        negativos[nombre] = resumir(analizar_rgb(tc, sw))
    return {
        "formatos": formatos,
        "negativos": negativos,
        "equivariancia": transformaciones,
        "sensibilidad": sensibilidad,
    }


def medir_tiempos():
    resultados = {}
    for dia, carpeta in ESCENAS.items():
        t = time.perf_counter()
        tc, sw = leer_par(carpeta)
        lectura = time.perf_counter() - t
        tiempos = []
        for _ in range(7):
            t = time.perf_counter()
            r = analizar_rgb(tc, sw)
            tiempos.append(time.perf_counter() - t)
        resultados[dia] = {
            "repeticiones": len(tiempos),
            "analisis_segundos": tiempos,
            "mediana_s": float(np.median(tiempos)),
            "p90_s": float(np.percentile(tiempos, 90)),
            "lectura_s": lectura,
            "mediana_con_lectura_s": lectura + float(np.median(tiempos)),
            "forma_entrada": list(tc.shape),
            "forma_mascara_salida": list(r["mascara_nativa"].shape),
        }
    return resultados


def figura_perfiles(direccion):
    fig, axes = plt.subplots(1, 4, figsize=(12, 4), constrained_layout=True)
    for ax, (nombre, r) in zip(axes, direccion["por_pluma"].items()):
        centro = r["viento_desde_verdadero"]
        adaptar = lambda d: centro + (np.asarray(d) - centro + 180) % 360 - 180
        for modelo in ("ecmwf_ifs025", "gfs_seamless", "icon_seamless"):
            puntos = [v for k, v in r["modelos"][modelo].items() if k in ("850hPa", "800hPa", "700hPa")]
            ax.plot(
                adaptar([p["desde_grados"] for p in puntos]),
                [p["altura_m_snm"] / 1000 for p in puntos],
                ".-",
                label=modelo,
            )
        puntos = r["sondeo"]["niveles"]
        ax.plot(
            adaptar([p["direccion_desde_grados"] for p in puntos]),
            [p["altura_m_snm"] / 1000 for p in puntos],
            "k^-",
            label="Sondeo Barajas",
        )
        ax.axvline(centro, color="tab:red", label="Desde la pluma")
        ax.set_title(nombre.replace("_", " · "))
        ax.set_xlabel("Viento desde (°; continuo)")
        ax.set_ylabel("Altitud sobre el mar (km)")
        ax.grid(alpha=0.2)
    axes[0].legend(fontsize=6)
    fig.savefig(AQUI / "figuras/perfiles.jpg", dpi=110, pil_kwargs={"quality": 80})
    plt.close(fig)


def sinteticas_y_cuentas():
    from sinteticas import sintetica
    from metodo import estimar_pluma, velocidad_corregida, altura_estacionaria

    errores = []
    for angulo in (0, 21, 45, 91, 135, 180, 247, 315):
        d, f = sintetica(angulo)
        p = estimar_pluma(d, d > 0.04, f)
        errores.append(
            {"verdad": angulo, "estimado": p["rumbo_grados"], "error": diferencia(angulo, p["rumbo_grados"])}
        )
    d, f = sintetica(32, largo_frente=180)
    p = estimar_pluma(d, d > 0.04, f)
    return {
        "sinteticas": errores,
        "max_error_sintetico": max(e["error"] for e in errores),
        "frente_largo": {"verdad": 32, **p},
        "paralaje_manual": {
            "altura_m": 2000,
            "dx_px": 88.7,
            "dy_px": 156.8,
            "pixel_m": 20,
            "segundos": 600,
            **velocidad_corregida((88.7, 156.8), 2000, 20, 600),
        },
        "paralaje_bandas_hipotetico": {
            "orbita_m": 786000,
            "velocidad_satelite_ms": 7440,
            "altura_pluma_m": 1600,
            "retardos_supuestos_s": [0.5, 1.0],
            "desplazamiento_px_a_20m": [7440 * t * 1600 / 786000 / 20 for t in (0.5, 1.0)],
            "nota": "No se verificó el retardo B02–B04 de estos gránulos; estos dos retardos son supuestos.",
        },
        "byram_ejemplo": {
            "g_ms2": 9.81,
            "intensidad_lineal_Wm": 1e7,
            "densidad_kgm3": 1.2,
            "cp_JkgK": 1005,
            "temperatura_K": 300,
            "avance_ms": 0,
            "Nc_por_viento_ms": {str(u): 2 * 9.81 * 1e7 / (1.2 * 1005 * 300 * u**3) for u in (5, 10, 20)},
        },
    }


def resumir_estudio(salida):
    controles = salida["controles"]
    resumen = {}
    for dia in ESCENAS:
        filas = [r for k, r in controles["formatos"][dia].items() if k != "relativo_forzado"]
        angulos = [r["consenso_grados"] for r in filas if r["consenso_grados"] is not None]
        referencias = [r for n, r in salida["direccion"]["por_pluma"].items() if n.startswith(dia)]
        pesos = [p["peso"] for p in salida["escenas"][dia]["plumas"]]
        verdadero, _ = media_circular([r["humo_hacia_verdadero"] for r in referencias], pesos)
        resumen[dia] = {
            "consenso_verdadero_grados": verdadero,
            "viento_desde_verdadero_grados": (verdadero + 180) % 360,
            "formatos_probados": len(filas),
            "formatos_con_pluma": len(angulos),
            "rango_consenso_grados": [min(angulos), max(angulos)],
            "max_diferencia_formato_grados": max(r["diferencia_consenso_grados"] for r in filas),
            "max_equivariancia_grados": max(r["error_grados"] for r in controles["equivariancia"][dia].values()),
            "rango_sensibilidad_grados": [
                min(r["consenso_grados"] for r in controles["sensibilidad"][dia]),
                max(r["consenso_grados"] for r in controles["sensibilidad"][dia]),
            ],
        }
        resumen[dia]["variacion_estimadores_por_sistema"] = {}
        for sistema in ("oeste", "este"):
            registros = [f["por_sistema"][sistema] for f in filas if sistema in f["por_sistema"]]
            recorte = controles["formatos"][dia]["recorte-reescalado"]["por_sistema"][sistema]
            resumen[dia]["variacion_estimadores_por_sistema"][sistema] = {
                "n_formatos": len(registros),
                "max_diferencia_completo_grados": max(p["diferencia_grados"] for p in registros),
                "max_diferencia_cercano_grados": max(p["diferencia_cercano_grados"] for p in registros),
                "recorte_diferencia_completo_grados": recorte["diferencia_grados"],
                "recorte_diferencia_cercano_grados": recorte["diferencia_cercano_grados"],
            }
    resumen["negativos_sin_pluma"] = sum(r["estado"] == "sin pluma" for r in controles["negativos"].values())
    resumen["n_negativos"] = len(controles["negativos"])
    resumen["datos_bytes"] = sum(p.stat().st_size for p in (AQUI / "datos").glob("*") if p.is_file())
    resumen["figuras_bytes"] = {p.name: p.stat().st_size for p in (AQUI / "figuras").glob("*.jpg")}
    return resumen


def verdad_espectral(b, p, factor=1):
    """Referencia débil: humo por cambio temporal; nube casi circular con la regla PNG.

    B11 y la previa añaden información, pero no independizan los umbrales de nube.
    Solo se evalúan núcleos seleccionados; el resto queda sin etiqueta. No usa SCL.
    """
    valido = (b["B02"] > 0) & (p["B02"] > 0)
    delta = b["B02"] - p["B02"]
    visible = np.minimum.reduce([b[n] for n in ("B02", "B03", "B04")])
    agua = (
        valido
        & (delta > 0.12 * factor)
        & (visible > 0.35 * factor)
        & (b["B11"] > 0.45 * factor)
        & (b["B12"] > 0.25 * factor)
    )
    hielo = (
        valido
        & (delta > 0.2 * factor)
        & (visible > 0.45 * factor)
        & (b["B11"] < 0.6 * b["B8A"] / factor)
        & (b["B12"] < 0.6 * b["B8A"] / factor)
        & ~agua
    )
    humo = (
        valido
        & (delta > 0.06 * factor)
        & (delta - (b["B04"] - p["B04"]) > 0.02 * factor)
        & (abs(b["B11"] - p["B11"]) < 0.06 / factor)
        & (abs(b["B12"] - p["B12"]) < 0.06 / factor)
        & (visible < 0.4 / factor)
        & ~agua
        & ~hielo
    )
    suelo = valido & (abs(delta) < 0.015 / factor) & (abs(b["B11"] - p["B11"]) < 0.04 / factor) & ~agua & ~hielo & ~humo
    etiqueta = np.full(valido.shape, -1, np.int8)
    for i, mascara in enumerate((suelo, humo, agua, hielo)):
        etiqueta[ndi.binary_erosion(mascara, iterations=1)] = i
    return etiqueta


def riesgo_borde_nube(candidatos, nubes, pixel_m, radio_m=1000):
    """Candidatos próximos a la nube, antes de conectar al foco: riesgo, no verdad."""
    total = int(candidatos.sum())
    distancia = ndi.distance_transform_edt(~nubes, sampling=pixel_m) if nubes.any() else None
    cerca = int((candidatos & (distancia <= radio_m)).sum()) if distancia is not None else 0
    return {
        "pixel_m": pixel_m,
        "radio_m": radio_m,
        "candidatos_totales": total,
        "candidatos_cerca": cerca,
        "candidatos_lejos": total - cerca,
        "fraccion_cerca": cerca / total if total else 0,
    }


def evaluar_nubes():
    previa, _, _ = leer_bandas(S2 / "sierra-oeste-2026/2026-07-16_S2A")
    resultados, ejemplos = {}, []
    for dia, sat in ((23, "S2A"), (24, "S2C"), (26, "S2A")):
        carpeta = S2 / f"sierra-oeste-2026/2026-07-{dia}_{sat}"
        b, _, _ = leer_bandas(carpeta)
        p = previa
        if dia == 24:
            # R07: la previa se lleva al 24 jul; < 1 px nativo de corrección.
            p = {k: ndi.shift(v, (0.69 / 3, -0.12 / 3), order=1, mode="nearest") for k, v in previa.items()}
        tc, sw = leer_par(carpeta)
        r = analizar_rgb(tc, sw)
        # leer_bandas usa la malla exacta de 855 filas: diferencia de muestreo < 1 píxel.
        pred = np.where(r["nube"], 2, np.where(r["candidato"], 1, 0)).astype(np.int8)
        matriz, muestras = None, {}
        for factor in (0.8, 1, 1.2):
            ref = verdad_espectral(b, p, factor)
            m = [[int(((ref == i) & (pred == j)).sum()) for j in range(3)] for i in range(4)]
            muestras[str(factor)] = {
                "matriz": m,
                "etiquetados": int((ref >= 0).sum()),
                "sin_etiqueta": int((ref < 0).sum()),
            }
            if factor == 1:
                matriz = m
                for i, clase in enumerate(("suelo", "humo", "agua", "hielo")):
                    ys, xs = np.nonzero(ref == i)
                    if len(xs) and (dia == 23 or (dia in (24, 26) and i == 1)):
                        # Núcleo más amplio, elección determinista de un recorte por clase.
                        dist = ndi.distance_transform_edt(ref == i)
                        y, x = np.unravel_index(np.argmax(dist), dist.shape)
                        re = (
                            slice(max(0, y - 60), min(ref.shape[0], y + 60)),
                            slice(max(0, x - 60), min(ref.shape[1], x + 60)),
                        )
                        ejemplos.append(
                            (
                                f"{dia} jul · {clase} · ({x * 3},{y * 3})",
                                r["tc"][re],
                                sw[1::3, 1::3][re],
                                pred[re],
                                ref[re],
                            )
                        )
        resultados[str(dia)] = {
            "filas": ["suelo", "humo", "agua", "hielo"],
            "columnas": ["suelo", "humo", "nube"],
            "matriz": matriz,
            "sensibilidad_referencia": muestras,
            "estado_F1": r["estado"],
            "pixeles_nube_png": int(r["nube"].sum()),
            "pixeles_humo_conectado": int(r["mascara"].sum()),
            "humo_retenido": sum(matriz[1][1:2]) / max(sum(matriz[1]), 1),
            "nube_como_humo": (matriz[2][1] + matriz[3][1]) / max(sum(matriz[2]) + sum(matriz[3]), 1),
        }
        resultados[str(dia)]["riesgo_borde_nube"] = riesgo_borde_nube(r["candidato"], r["nube"], pixel_m=20 * r["paso"])
        x = r["bandas"]["B04"][::4, ::4][r["validos"][::4, ::4]]
        tramos = np.digitize(x, np.quantile(x, np.linspace(0.02, 0.98, 25)))
        cuentas = np.bincount(tramos, minlength=26)
        resultados[str(dia)]["tramos_vacios_recta_r05"] = int((cuentas[1:25] == 0).sum())
        ref = verdad_espectral(b, p)
        pred_f1 = np.where(r["nube"], 2, np.where(r["mascara"], 1, 0))
        matriz_f1 = [[int(((ref == i) & (pred_f1 == j)).sum()) for j in range(3)] for i in range(4)]
        resultados[str(dia)]["matriz_F1"] = matriz_f1
        resultados[str(dia)]["humo_retenido_F1"] = matriz_f1[1][1] / max(sum(matriz_f1[1]), 1)
    fig, axes = plt.subplots(len(ejemplos), 4, figsize=(10, 2 * len(ejemplos)), constrained_layout=True)
    from matplotlib.colors import ListedColormap

    colores = ListedColormap(["lightgray", "saddlebrown", "cornflowerblue", "white", "cyan"])
    for fila, (titulo, tc, sw, pred, ref) in zip(axes, ejemplos):
        fila[0].imshow(tc)
        fila[1].imshow(sw)
        fila[2].imshow(pred, vmin=0, vmax=2, cmap="viridis")
        fila[3].imshow(ref, vmin=-1, vmax=3, cmap=colores)
        fila[0].set_title(titulo, fontsize=9)
        fila[1].set_title("SWIR", fontsize=9)
        fila[2].set_title("PNG: humo verde, nube amarilla", fontsize=8)
        fila[3].set_title("Referencia provisional", fontsize=8)
        for ax in fila:
            ax.set_axis_off()
    fig.savefig(AQUI / "figuras/nubes.jpg", dpi=95, pil_kwargs={"quality": 72})
    plt.close(fig)
    return resultados


def movimiento():
    from rasterio.windows import Window
    from dinamica import medir_par

    campos = []
    for fecha, sat in (("2026-07-26", "S2B"), ("2026-07-26", "S2A"), ("2026-07-16", "S2A")):
        carpeta = S2 / f"sierra-oeste-2026/{fecha}_{sat}"
        reducida, _, _ = leer_bandas(carpeta)
        from metodo import recta_despejada

        a, m = recta_despejada(reducida, reducida["B02"] > 0)
        with rasterio.open(carpeta / "bandas.tif") as s:
            b = {
                n: s.read(s.descriptions.index(n) + 1, window=Window(2350, 1000, 1100, 1500)).astype(np.float32) / 10000
                for n in ("B02", "B04", "B12")
            }
        b["HOT"] = b["B02"] - (a + m * b["B04"])
        campos.append(b)
    r, validacion = medir_par(*campos)
    fig, axes = plt.subplots(1, 3, figsize=(10, 5), constrained_layout=True)
    for ax, b, nombre in zip(axes[:2], campos[:2], ("S2B 11:10 UTC", "S2A 11:20 UTC")):
        ax.imshow(b["HOT"], vmin=0, vmax=0.15, cmap="gray")
        ax.set_title(nombre)
        ax.set_axis_off()
    colores = {"cerca": "tab:blue", "medio": "tab:orange", "lejos": "tab:green"}
    for nombre, v in r.items():
        for tipo, marca in [("envolvente_amplitud", "s"), ("textura_HOT", "o"), ("textura_B02", "x")]:
            if not v["campos"][tipo]:
                continue
            p = v["campos"][tipo][0]
            axes[2].scatter(
                p["dx_px"] * 20, p["dy_px"] * 20, c=colores[nombre], marker=marca, label=nombre + " " + tipo
            )
    h = np.array([0, 500, 1000, 2000, 3000])
    axes[2].plot(0.287 * h, 0.068 * h, "k--", label="Solo paralaje, 0–3 km")
    candidato = validacion["candidato"]
    if candidato is not None:
        axes[2].scatter(
            candidato["dx_px"] * 20,
            candidato["dy_px"] * 20,
            color="red",
            marker="*",
            s=100,
            label="Candidato secundario (rechazado)",
        )
    axes[2].set_xlabel("Desplazamiento E (m)")
    axes[2].set_ylabel("Desplazamiento S (m)")
    axes[2].legend(fontsize=6)
    axes[2].set_title("Pico mayor de cada ventana")
    fig.savefig(AQUI / "figuras/movimiento.jpg", dpi=110, pil_kwargs={"quality": 78})
    plt.close(fig)
    return {
        "ventana_origen_xy": [2350, 1000],
        "pixel_m": 20,
        "segundos": 614.123,
        "coeficiente_paralaje_este_sur": [0.287, 0.068],
        "ventanas": r,
        "validacion_bocanada": validacion,
    }


def sombras():
    from humo import zona_sombra, distancia_hacia

    p, _, _ = leer_bandas(S2 / "sierra-oeste-2026/2026-07-16_S2A")
    salida = {}
    for dia, carpeta in ESCENAS.items():
        b, _, _ = leer_bandas(carpeta)
        valido = (b["B02"] > 0) & (p["B02"] > 0)
        humo = hot(b, valido) > 0.05
        azul = b["B02"] / np.maximum(p["B02"], 0.005)
        rojo = b["B04"] / np.maximum(p["B04"], 0.005)
        oscura = valido & (azul < 0.6) & (rojo > 1.3 * azul) & (b["B8A"] < p["B8A"] * 0.95) & (b["B12"] < p["B12"])
        azimut, elevacion = (140.75, 65.33) if dia == "24jul" else (141.4, 64.99)
        oscura &= zona_sombra(humo, azimut, elevacion, 60)
        # Contraste del complejo este; descarta sombras ajenas en el oeste.
        oscura[:, :750] = False
        d = distancia_hacia(humo, oscura, azimut, 60, max_m=4000)
        d = d[np.isfinite(d)]
        salida[dia] = {
            "n": len(d),
            "distancia_p10_mediana_p90_m": np.percentile(d, [10, 50, 90]).tolist() if len(d) else [],
            "cota_altura_p10_mediana_p90_m": (np.percentile(d, [10, 50, 90]) * np.tan(np.deg2rad(elevacion))).tolist()
            if len(d)
            else [],
            "sol_azimut_elevacion": [azimut, elevacion],
        }
    return salida


def figura_direccion(nombre, r):
    fig, ejes = plt.subplots(1, 2, figsize=(12, 5), constrained_layout=True)
    for ax in ejes:
        ax.imshow(r["tc"])
        ax.set_axis_off()
    ejes[0].set_title(nombre + ": humo y frente asociado")
    ejes[1].set_title("Centro (amarillo), PCA (rosa), estrías (cian)")
    ejes[0].contour(r["mascara"], levels=[0.5], colors=["cyan"], linewidths=0.5)
    ejes[0].contour(r["fuego"], levels=[0.5], colors=["red"], linewidths=0.4)
    for i, p in enumerate(r["plumas"]):
        x, y = p["foco_xy"]
        ejes[1].text(x, y, str(i + 1), color="white", fontsize=10)
        for clave, color in [("rumbo_grados", "yellow"), ("pca_grados", "magenta"), ("tensor_grados", "cyan")]:
            a = np.deg2rad(p[clave])
            ejes[1].arrow(
                x,
                y,
                110 * np.sin(a),
                -110 * np.cos(a),
                color=color,
                width=1.2,
                head_width=10,
                length_includes_head=True,
            )
    ruta = AQUI / "figuras" / (nombre + ".jpg")
    fig.savefig(ruta, dpi=105, pil_kwargs={"quality": 78})
    plt.close(fig)


def principales():
    salida = {}
    for nombre, carpeta in ESCENAS.items():
        tc, sw = leer_par(carpeta)
        comienzo = time.perf_counter()
        r = analizar_rgb(tc, sw)
        duracion = time.perf_counter() - comienzo
        salida[nombre] = resumir(r) | {"segundos": duracion}
        figura_direccion(nombre, r)
        print(
            nombre,
            len(r["plumas"]),
            "plumas; consenso",
            round(r["consenso_grados"], 2),
            "grados;",
            round(duracion, 3),
            "s",
            flush=True,
        )
    return salida


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rapido", action="store_true")
    args = parser.parse_args()
    comienzo = time.perf_counter()
    salida = {"escenas": principales()}
    if not args.rapido:
        salida["procedencia"] = procedencia()
        salida["parametros"] = {
            "lado_maximo_trabajo": 1300,
            "hot_umbral": 0.05,
            "hot_relativo_umbral_DN255": 0.125,
            "recta_despejada_percentil": 20,
            "recta_tramos": 24,
            "apertura_iteraciones": 1,
            "cierre_iteraciones": 3,
            "objeto_minimo_px_trabajo": 1000,
            "radio_asociacion_px_trabajo": 24,
            "fuego_minimo_px": 3,
            "peso_relativo_minimo_pluma": 0.05,
            "incertidumbre_minima_grados": 30,
            "nube_agua_png": "min(B02,B03,B04) > .23; B12 > .26; B8A > .30",
            "nube_hielo_png": "min(B02,B03,B04) > .32; B8A > .34; B12 < .7*B8A; fuera de agua",
            "referencia_suelo": "abs(deltaB02) < .015; abs(deltaB11) < .04",
            "referencia_humo": (
                "deltaB02 > .06; deltaB02-deltaB04 > .02; abs(deltaB11),abs(deltaB12) < .06; "
                "min(visible) < .4; fuera de agua/hielo"
            ),
            "referencia_agua": "deltaB02 > .12; min(visible) > .35; B11 > .45; B12 > .25",
            "referencia_hielo": "deltaB02 > .2; min(visible) > .45; B11,B12 < .6*B8A; fuera de agua",
            "nota": "Parámetros exploratorios ajustados sobre estas escenas; no calibración independiente.",
        }
        salida["direccion"] = referencias_viento(salida["escenas"])
        salida["rachas_24jul"] = rachas_tarde(salida["direccion"])
        figura_perfiles(salida["direccion"])
        salida["controles"] = controles_y_formatos(salida["escenas"])
        salida["nubes"] = evaluar_nubes()
        salida["movimiento"] = movimiento()
        salida["sombras"] = sombras()
        salida["tiempos"] = medir_tiempos()
        salida["cuentas"] = sinteticas_y_cuentas()
        salida["resumen"] = resumir_estudio(salida)
        salida["ejecucion"] = {
            "segundos": time.perf_counter() - comienzo,
            "memoria_maxima_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            / (1024**2 if sys.platform == "darwin" else 1024),
        }
    (AQUI / "resultados.json").write_text(
        json.dumps(serializable(salida), ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    )
    if not args.rapido:
        print("Resumen", json.dumps(salida["direccion"]["totales"]), flush=True)
        print("Ejecución", salida["ejecucion"], flush=True)


if __name__ == "__main__":
    main()
