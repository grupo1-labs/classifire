# /// script
# requires-python = ">=3.11"
# dependencies = ["rasterio>=1.4", "pillow>=10"]
# ///
"""Genera, a partir de una escena descargada con descargar_escenas.py, las distintas
formas en que nos podrían entregar las dos imágenes del reto el Día 1. Sirve para
probar que lo que construyamos funciona en todos los casos, no solo en el ideal.

Uso (desde la raíz del repo):
    uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C \
        data/external/casos/sierra-oeste-2026-07-24
    uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2B \
        data/external/casos/sierra-oeste-2026-07-26_S2B

Crea una carpeta por caso con true_color.* y swir.*, más caso.json con los parámetros
reales usados (lo que el Día 1 no sabremos):
    png-lineal          PNG sin georreferencia, render lineal x2,5
    jpg                 igual, en JPEG calidad 85 (artefactos de compresión)
    recorte-reescalado  recorte central reescalado a 1920 px de ancho (escala desconocida)
    tamanos-distintos   True Color a 10 m aparentes (x2) y SWIR a 20 m: hay que corregistrar
    true-color-hoc      True Color "Highlight Optimized" de Copernicus Browser (raíz cúbica
                        con tramo lineal por debajo de 0,15; no lineal)
    true-color-cb-optimizado  True Color por defecto de Copernicus Browser ("L2A optimized":
                        contraste, gamma, saturación y sRGB; no lineal)
    cb-por-defecto      las dos capas por defecto de Copernicus Browser: True Color "L2A
                        optimized" y SWIR con compresión de luces por encima de 0,368 (lo más
                        probable si Indra exportó sin tocar nada)
    cb-por-defecto-jpg  igual, en JPEG calidad 90 (el formato por defecto de su descarga)
    cb-por-defecto-60m      igual, a 60 m con medias de bloques de 3×3 de la reflectancia de 20 m,
                            con las esquinas de los bloques en múltiplos de 60 m en UTM (como la descarga real)
    cb-por-defecto-60m-jpg  igual, en JPEG calidad 92 con submuestreo de croma 4:2:0 (la descarga
                            básica real de Copernicus Browser)
    swir-b12-b11-b8a    otra composición llamada SWIR (la de fuego activo)
    swir-b12-b8-b4      otra composición llamada SWIR (NIR ancho)
    geotiff-8bit        render lineal en GeoTIFF georreferenciado (exportación analítica)
    bandas              reflectancia de las bandas en bruto (el mejor caso)
"""

import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.transform import Affine

GANANCIA = 2.5
TRUE_COLOR = ("B04", "B03", "B02")
SWIR = ("B12", "B8A", "B04")


def leer_reflectancia(ruta):
    with rasterio.open(ruta) as src:
        refl = {d: src.read(i).astype("float32") / 10000 for i, d in enumerate(src.descriptions, 1) if d != "SCL"}
    for banda in refl.values():
        banda[banda == 0] = np.nan
    return refl


def lineal(refl, canales):
    return np.stack([refl[b] for b in canales], axis=-1) * GANANCIA


def highlight_optimized(refl, canales):
    # Capa "Highlight Optimized Natural Color" de Copernicus Browser para L2A: raíz cúbica,
    # con un tramo lineal por debajo de 0,15 (la versión de custom-scripts no lo tiene)
    x = np.stack([refl[b] for b in canales], axis=-1)
    return np.where(x > 0.15, np.cbrt(0.6 * x), 2.9876031644 * x)


def highlight_compress(refl, canales, max_valor=0.4):
    # HighlightCompressVisualizer(0, 0.4) de Sentinel Hub, el de la capa SWIR por defecto de
    # Copernicus Browser: lineal hasta 0,92 de salida y luego pendiente 0,08/1,08 hasta 2·max
    v = np.stack([refl[b] for b in canales], axis=-1) / max_valor
    return np.where(v > 0.92, 0.92 + (v - 0.92) * (0.08 / 1.08), v)


def cb_optimizado(refl, canales):
    # Script "Sentinel-2 L2A optimized True Color", el True Color por defecto de
    # Copernicus Browser; código literal en research/teledeteccion/sentinel-2.md
    max_r, mid_r, sat, gamma, g_off = 3.0, 0.13, 1.2, 1.8, 0.01
    g_off_pow = g_off ** gamma
    g_off_range = (1 + g_off) ** gamma - g_off_pow
    ar = np.clip(np.stack([refl[b] for b in canales], axis=-1) / max_r, 0, 1)
    k = mid_r / max_r
    lin = ((ar * (ar * k - 1) / (ar * (2 * k - 1) - k) + g_off) ** gamma - g_off_pow) / g_off_range
    lin = np.clip(lin.mean(axis=-1, keepdims=True) * (1 - sat) + lin * sat, 0, 1)
    return np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** 0.41666666666 - 0.055)


def a_8bit(rgb):
    return (np.nan_to_num(np.clip(rgb, 0, 1)) * 255).round().astype("uint8")


def guardar(carpeta, nombre, rgb, formato="PNG", **opciones):
    carpeta.mkdir(parents=True, exist_ok=True)
    extension = {"PNG": "png", "JPEG": "jpg"}[formato]
    Image.fromarray(rgb).save(carpeta / f"{nombre}.{extension}", formato, **opciones)


def recorte_central(rgb, fraccion):
    alto, ancho = rgb.shape[:2]
    dy, dx = int(alto * (1 - fraccion) / 2), int(ancho * (1 - fraccion) / 2)
    return rgb[dy:alto - dy, dx:ancho - dx], (dx, dy)


def reescalar(rgb, ancho):
    im = Image.fromarray(rgb)
    return np.asarray(im.resize((ancho, round(im.height * ancho / im.width)), Image.LANCZOS))


def media_bloques(refl, transformacion):
    """Reflectancia a 60 m con medias de bloques de 3×3, como la descarga real de Copernicus Browser.

    Los bloques tienen las esquinas en múltiplos de 60 m en UTM (R12, R15); un bloque con algún
    píxel sin dato (NaN) queda sin dato. Devuelve la reflectancia reducida, su malla de 60 m,
    el origen del recorte (columna, fila) y su tamaño (3·ancho, 3·alto) en píxeles de 20 m.
    """
    H, W = next(iter(refl.values())).shape
    columna = (-round(transformacion.c / 20)) % 3
    fila = round(transformacion.f / 20) % 3
    alto, ancho = (H - fila) // 3, (W - columna) // 3
    medias = {b: v[fila:fila + 3 * alto, columna:columna + 3 * ancho].reshape(alto, 3, ancho, 3).mean(axis=(1, 3))
              for b, v in refl.items()}
    malla = transformacion * Affine.translation(columna, fila) * Affine.scale(3)
    return medias, malla, [columna, fila], [3 * ancho, 3 * alto]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("escena", type=Path, help="carpeta de una escena (con bandas.tif)")
    p.add_argument("salida", type=Path, help="carpeta donde crear los casos")
    args = p.parse_args()

    # Los casos declaran 20 m (y 10 m para el True Color ampliado); descargar_escenas.py también admite 10 m.
    with rasterio.open(args.escena / "bandas.tif") as src:
        if round(abs(src.transform.a), 6) != 20:
            p.error(f"{args.escena / 'bandas.tif'} tiene píxeles de {abs(src.transform.a)} m; solo se admiten de 20 m")
        T, crs = src.transform, src.crs
    refl = leer_reflectancia(args.escena / "bandas.tif")
    tc, swir = a_8bit(lineal(refl, TRUE_COLOR)), a_8bit(lineal(refl, SWIR))
    base = {"escena": str(args.escena), "ganancia": GANANCIA, "resolucion_m": 20}

    casos = {}

    def caso(nombre, imagenes, formato="PNG", **extra):
        for img_nombre, rgb in imagenes.items():
            opciones = {"quality": extra.get("calidad_jpeg", 85)} if formato == "JPEG" else {}
            # El submuestreo de croma solo si el caso lo pide; los JPG de siempre se guardan como antes
            if "submuestreo_croma" in extra:
                opciones["subsampling"] = extra["submuestreo_croma"]
            guardar(args.salida / nombre, img_nombre, rgb, formato, **opciones)
        casos[nombre] = {**base, "formato": formato, "true_color": "B04-B03-B02 lineal",
                         "swir": "B12-B8A-B04 lineal", **extra}

    caso("png-lineal", {"true_color": tc, "swir": swir})
    caso("jpg", {"true_color": tc, "swir": swir}, formato="JPEG", calidad_jpeg=85)

    tc_rec, origen = recorte_central(tc, 0.6)
    swir_rec, _ = recorte_central(swir, 0.6)
    ancho = 1920
    caso("recorte-reescalado", {"true_color": reescalar(tc_rec, ancho), "swir": reescalar(swir_rec, ancho)},
         recorte_px_origen=origen, recorte_px_tamano=[tc_rec.shape[1], tc_rec.shape[0]],
         resolucion_m=round(20 * tc_rec.shape[1] / ancho, 3))

    tc_x2 = np.asarray(Image.fromarray(tc).resize((tc.shape[1] * 2, tc.shape[0] * 2), Image.BICUBIC))
    caso("tamanos-distintos", {"true_color": tc_x2, "swir": swir}, resolucion_m={"true_color": 10, "swir": 20})

    caso("true-color-hoc", {"true_color": a_8bit(highlight_optimized(refl, TRUE_COLOR)), "swir": swir},
         true_color="B04-B03-B02 Highlight Optimized de Copernicus Browser: cbrt(0.6 * reflectancia), "
                    "o 2.9876031644 * reflectancia por debajo de 0,15")
    tc_cb = a_8bit(cb_optimizado(refl, TRUE_COLOR))
    caso("true-color-cb-optimizado", {"true_color": tc_cb, "swir": swir},
         true_color="B04-B03-B02 L2A optimized de Copernicus Browser: adj(midR=0.13, maxR=3), "
                    "gamma 1,8, saturación x1,2 y sRGB")
    cb_defecto = {"true_color": tc_cb, "swir": a_8bit(highlight_compress(refl, SWIR))}
    renders_cb = dict(true_color="B04-B03-B02 L2A optimized de Copernicus Browser",
                      swir="B12-B8A-B04 HighlightCompressVisualizer(0, 0.4): lineal x2,5 hasta 0,368 y "
                           "comprimido hasta 0,8")
    caso("cb-por-defecto", cb_defecto, **renders_cb)
    # La descarga por defecto de Copernicus Browser es JPG; 90 es la calidad por defecto de Sentinel Hub
    caso("cb-por-defecto-jpg", cb_defecto, formato="JPEG", calidad_jpeg=90, **renders_cb)
    # Copernicus Browser reduce a 60 m antes de renderizar: media de bloques de 3×3 y render después
    refl_60, malla_60, origen_60, tamano_60 = media_bloques(refl, T)
    renders_60 = {**renders_cb,
                  "resolucion_m": 60,
                  "reduccion": "Medias de bloques de 3×3 px de 20 m, con las esquinas de los bloques en "
                               "múltiplos de 60 m en UTM, como la descarga de Copernicus Browser (R12, R15)",
                  "recorte_px_origen": origen_60, "recorte_px_tamano": tamano_60,
                  "crs": crs.to_string(), "transform": list(malla_60)[:6]}
    cb_60 = {"true_color": a_8bit(cb_optimizado(refl_60, TRUE_COLOR)),
             "swir": a_8bit(highlight_compress(refl_60, SWIR))}
    caso("cb-por-defecto-60m", cb_60, **renders_60)
    # 92 con 4:2:0 es la descarga básica real; el JPG sale de los mismos píxeles que el PNG
    caso("cb-por-defecto-60m-jpg", cb_60, formato="JPEG", calidad_jpeg=92, submuestreo_croma="4:2:0",
         **renders_60)
    caso("swir-b12-b11-b8a", {"true_color": tc, "swir": a_8bit(lineal(refl, ("B12", "B11", "B8A")))},
         swir="B12-B11-B8A lineal")
    caso("swir-b12-b8-b4", {"true_color": tc, "swir": a_8bit(lineal(refl, ("B12", "B08", "B04")))},
         swir="B12-B08-B04 lineal")

    for nombre in ("geotiff-8bit", "bandas"):
        (args.salida / nombre).mkdir(parents=True, exist_ok=True)
    for img in ("true_color", "swir"):
        shutil.copy(args.escena / f"{img}.tif", args.salida / "geotiff-8bit" / f"{img}.tif")
    shutil.copy(args.escena / "bandas.tif", args.salida / "bandas" / "bandas.tif")
    casos["geotiff-8bit"] = {**base, "formato": "GTiff 8 bits georreferenciado"}
    casos["bandas"] = {**base, "formato": "GTiff uint16, reflectancia x10000, 0 = sin dato",
                       "bandas": ["B02", "B03", "B04", "B08", "B8A", "B11", "B12", "SCL"]}

    for nombre, parametros in casos.items():
        (args.salida / nombre / "caso.json").write_text(json.dumps(parametros, indent=2, ensure_ascii=False))
    print(f"{len(casos)} casos en {args.salida}: {', '.join(casos)}")


if __name__ == "__main__":
    main()
