# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "scipy"]
# ///
"""R15-R12-H2: contrasta la B12 float32 exportada con distintas reducciones de la B12 de 20 m.

    uv run research/prototipos/r12-exportaciones/reduccion.py
    uv run research/prototipos/r12-exportaciones/reduccion.py --cog

La segunda opción añade la vista general real de 40 m del COG público de T30TUK,
leída por rangos HTTP. El COG completo ocupa 61,7 MB; no se guarda ni se modifica.
Los intervalos remuestrean bloques espaciales de la descarga, con las mismas
réplicas para comparar métodos. Son incertidumbre espacial de esta escena, no
una identificación del algoritmo del servidor ni del producto que usó Browser.
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import Affine
from rasterio.warp import reproject
from rasterio.windows import from_bounds
from scipy import ndimage

RAIZ = Path(__file__).resolve().parents[3]
DATOS = RAIZ / "data/external"
COG = ("https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/"
       "sentinel-2-c1-l2a/30/T/UK/2026/7/S2C_T30TUK_20260724T111043_L2A/B12.tif")


def remuestrear(valores, transformacion, crs, perfil, metodo=Resampling.nearest):
    destino = np.full((perfil["height"], perfil["width"]), np.nan, np.float32)
    reproject(valores, destino, src_transform=transformacion, src_crs=crs, src_nodata=np.nan,
              dst_transform=perfil["transform"], dst_crs=perfil["crs"], dst_nodata=np.nan, resampling=metodo)
    return destino


def media_bloques(valores, transformacion, factor):
    """Media de bloques sin solape, alineados con la rejilla UTM de la tesela T30TUK."""
    columna = (-round((transformacion.c - 300000) / 20)) % factor
    fila = (-round((4500000 - transformacion.f) / 20)) % factor
    alto = (valores.shape[0] - fila) // factor
    ancho = (valores.shape[1] - columna) // factor
    recorte = valores[fila:fila + alto * factor, columna:columna + ancho * factor]
    reducidos = recorte.reshape(alto, factor, ancho, factor).mean(axis=(1, 3))
    return reducidos, transformacion * Affine.translation(columna, fila) * Affine.scale(factor)


def preparar(con_cog=False):
    ruta = DATOS / "sentinel2/sierra-oeste-2026/2026-07-24_S2C/bandas.tif"
    with rasterio.open(DATOS / "cb-exportaciones/2026-07-24_b12_analitica_f32.tif") as imagen:
        real, perfil = imagen.read(1), imagen.profile
    with rasterio.open(ruta) as imagen:
        original = imagen.read(imagen.descriptions.index("B12") + 1).astype(np.float32) / 10000
        transformacion, crs = imagen.transform, imagen.crs
        vistas_locales = imagen.overviews(imagen.descriptions.index("B12") + 1)
    valido_origen = ndimage.binary_erosion(original > 0, iterations=5)
    original[original <= 0] = np.nan
    predicciones = {"vecino_20m": remuestrear(original, transformacion, crs, perfil)}
    for factor in (2, 3, 4):
        reducida, transformacion_reducida = media_bloques(original, transformacion, factor)
        predicciones[f"bloque_{factor}"] = remuestrear(reducida, transformacion_reducida, crs, perfil)
    # Media móvil centrada: reproduce la hipótesis de R05, sin cuantizar ni invertir el render.
    suave = ndimage.uniform_filter(np.nan_to_num(original), size=3)
    predicciones["media_movil_3"] = remuestrear(suave, transformacion, crs, perfil)
    predicciones["media_area"] = remuestrear(original, transformacion, crs, perfil, Resampling.average)
    predicciones["bilineal"] = remuestrear(original, transformacion, crs, perfil, Resampling.bilinear)
    valida = remuestrear(valido_origen.astype(np.float32), transformacion, crs, perfil) == 1
    informacion = {"vistas_locales": vistas_locales, "malla": [perfil["height"], perfil["width"]],
                   "nota_bloques": "Origen T30TUK; los bloques de 3 no prueban cómo se agregaron las otras teselas."}
    if con_cog:
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
            with rasterio.open(COG) as imagen:
                informacion["vistas_cog"] = imagen.overviews(1)
            # OVERVIEW_LEVEL=0 selecciona explícitamente la primera vista general: 2×, 40 m.
            with rasterio.open(COG, OVERVIEW_LEVEL=0) as imagen:
                limites = rasterio.transform.array_bounds(*original.shape, transformacion)
                ventana = from_bounds(*limites, transform=imagen.transform).round_offsets().round_lengths()
                ventana = ventana.intersection(rasterio.windows.Window(0, 0, imagen.width, imagen.height))
                dn = imagen.read(1, window=ventana)
                valores = np.where(dn > 0, dn.astype(np.float32) / 10000 - .1, np.nan)
                predicciones["vista_cog_40m"] = remuestrear(valores, imagen.window_transform(ventana), imagen.crs, perfil)
                informacion["cog"] = COG
    valida &= np.isfinite(real)
    valida &= np.logical_and.reduce([np.isfinite(imagen) for imagen in predicciones.values()])
    return real, predicciones, valida, informacion


def estadisticos(momentos):
    n, sx, sy, sxx, syy, sxy, absoluto, cuadrado = np.moveaxis(momentos, -1, 0)
    correlacion = (sxy - sx * sy / n) / np.sqrt((sxx - sx * sx / n) * (syy - sy * sy / n))
    return np.stack([correlacion, absoluto / n, np.sqrt(cuadrado / n)], axis=-1)


def comparar(real, predicciones, valida, lado=16, replicas=500):
    """IC 95 % por bloques no solapados; conserva la dependencia dentro de cada bloque."""
    filas, columnas = np.nonzero(valida)
    _, grupos = np.unique((filas // lado) * ((real.shape[1] + lado - 1) // lado) + columnas // lado,
                          return_inverse=True)
    cantidad = int(grupos.max()) + 1
    generador = np.random.default_rng(15)
    indices = generador.integers(0, cantidad, (replicas, cantidad))
    y = real[valida].astype(np.float64)
    tabla, remuestras = {}, {}
    for nombre, imagen in predicciones.items():
        x = imagen[valida].astype(np.float64)
        columnas_momentos = (np.ones_like(x), x, y, x*x, y*y, x*y, np.abs(x-y), (x-y)**2)
        bloques = np.stack([np.bincount(grupos, weights=columna, minlength=cantidad)
                            for columna in columnas_momentos], axis=-1)
        centrales = estadisticos(bloques.sum(axis=0))
        muestras = estadisticos(bloques[indices].sum(axis=1))
        remuestras[nombre] = muestras
        tabla[nombre] = {clave: {"valor": float(valor), "ic95": np.percentile(muestras[:, i], [2.5, 97.5]).tolist()}
                         for i, (clave, valor) in enumerate(zip(("r", "mae", "rmse"), centrales))}
    for nombre, muestras in remuestras.items():
        tabla[nombre]["ganancia_r_frente_vecino_ic95"] = np.percentile(
            muestras[:, 0] - remuestras["vecino_20m"][:, 0], [2.5, 97.5]).tolist()
    return {"pixeles": int(valida.sum()), "bloques": cantidad, "lado_bloque_px": lado,
            "replicas": replicas, "metodos": tabla}


def principal():
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument("--cog", action="store_true")
    argumentos = opciones.parse_args()
    inicio = time.monotonic()
    real, predicciones, valida, informacion = preparar(argumentos.cog)
    resultado = {"informacion": informacion,
                 "incertidumbre": {str(lado): comparar(real, predicciones, valida, lado) for lado in (16, 32)}}
    salida = Path(__file__).with_name("resultados_reduccion_cog.json" if argumentos.cog else "resultados_reduccion.json")
    salida.write_text(json.dumps(resultado, indent=2, ensure_ascii=False) + "\n")
    for lado, comparacion in resultado["incertidumbre"].items():
        print("Bloques", lado, "px; muestra", comparacion["pixeles"], "px")
        for nombre, metricas in comparacion["metodos"].items():
            print(nombre, "r", round(metricas["r"]["valor"], 6), "IC", np.round(metricas["r"]["ic95"], 6),
                  "MAE", round(metricas["mae"]["valor"], 6), "Δr IC", np.round(metricas["ganancia_r_frente_vecino_ic95"], 6))
    print("Tiempo (s)", round(time.monotonic() - inicio, 2))


if __name__ == "__main__":
    principal()
