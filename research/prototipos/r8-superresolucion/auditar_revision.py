# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10", "shapely>=2", "pyproj", "scikit-image", "matplotlib"]
# ///
"""R15: recálculo independiente de Wald, sin usar pansharpening.py.

Lee los datos nativos locales y calcula bilineal y paso alto con B04 en el fuego
y en su entorno. La interpolación se implementa por pesos separables; la regla
de fuego procede de la referencia revisada R01. No escribe datos ni resultados.

    uv run research/prototipos/r8-superresolucion/auditar_revision.py
    uv run research/prototipos/r8-superresolucion/auditar_revision.py --seleccion
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import from_bounds
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
DATOS = RAIZ / "data/external"
ESCENA = "sierra-oeste-2026/2026-07-24_S2C"
sys.path.insert(0, str(AQUI.parent / "r1-render"))
from diagnostico import regla_fuego_con_saturados  # noqa: E402


def media_cuatro(capa):
    """Agregación independiente con cuatro rebanadas, en tamaños pares."""
    return (capa[::2, ::2] + capa[::2, 1::2] + capa[1::2, ::2] + capa[1::2, 1::2]) / 4


def interpolar(capa):
    """Pesos bilineales con centros de píxel y extensión constante en el borde."""
    salida = capa.astype(np.float64)
    for eje in (1, 0):
        n = salida.shape[eje]
        coordenadas = np.clip((np.arange(2 * n) + 0.5) / 2 - 0.5, 0, n - 1)
        inferior = np.floor(coordenadas).astype(int)
        peso = coordenadas - inferior
        if eje == 0:
            peso = peso[:, None]
        salida = ((1 - peso) * np.take(salida, inferior, axis=eje)
                  + peso * np.take(salida, np.minimum(inferior + 1, n - 1), axis=eje))
    return salida


def wald_independiente():
    carpeta = DATOS / "sentinel2-10m" / ESCENA
    with rasterio.open(carpeta / "b20m.tif") as fuente:
        alto, ancho = fuente.height // 2 * 2, fuente.width // 2 * 2
        ventana = rasterio.windows.Window(0, 0, ancho, alto)
        limites = rasterio.windows.bounds(ventana, fuente.transform)
        bandas = {b: fuente.read(fuente.descriptions.index(b) + 1, window=ventana).astype(np.float64) / 1e4
                  for b in ("B8A", "B11", "B12")}
        scl = fuente.read(fuente.descriptions.index("SCL") + 1, window=ventana)
    valido = scl > 0
    for capa in bandas.values():
        valido &= capa > 0
    with rasterio.open(carpeta / "b10m.tif") as fuente:
        ventana10 = rasterio.windows.Window(0, 0, 2 * ancho, 2 * alto)
        for numero, nombre in enumerate(fuente.descriptions, 1):
            capa = fuente.read(numero, window=ventana10)
            valido &= ((capa[::2, ::2] > 0) & (capa[::2, 1::2] > 0)
                       & (capa[1::2, ::2] > 0) & (capa[1::2, 1::2] > 0))
            if nombre == "B04":
                pan = media_cuatro(capa.astype(np.float64) / 1e4)
    with rasterio.open(DATOS / "sentinel2-l1c" / ESCENA / "saturados.tif") as fuente:
        ventana = from_bounds(*limites, fuente.transform).round_offsets().round_lengths()
        saturado = fuente.read(fuente.descriptions.index("B12") + 1, window=ventana).astype(bool)
    valido40 = media_cuatro(valido.astype(float)) == 1
    valido &= np.repeat(np.repeat(valido40, 2, axis=0), 2, axis=1)
    fuego = regla_fuego_con_saturados(bandas["B12"], bandas["B8A"], saturado) & valido
    entorno = ndi.binary_dilation(fuego, iterations=2) & valido
    fuego40 = media_cuatro(fuego.astype(float)) > 0
    limpio40 = valido40 & ~ndi.binary_dilation(fuego40, iterations=2) & np.isin(scl[::2, ::2], (4, 5))
    pan40 = media_cuatro(pan)
    detalle = pan - interpolar(pan40)
    salida = {"n_fuego": int(fuego.sum()), "n_entorno": int(entorno.sum()), "metodos": {}}
    for nombre in ("bilineal", "hpf_B04"):
        medidas = {"rmse_fuego": {}, "rmse_entorno": {}, "scc_fuego": {}}
        for banda, referencia in bandas.items():
            gruesa = media_cuatro(referencia)
            predicha = interpolar(gruesa)
            if nombre == "hpf_B04":
                predicha += gruesa[limpio40].std() / pan40[limpio40].std() * detalle
            error = predicha - referencia
            medidas["rmse_fuego"][banda] = float(np.sqrt(np.mean(error[fuego] ** 2)))
            medidas["rmse_entorno"][banda] = float(np.sqrt(np.mean(error[entorno] ** 2)))
            medidas["scc_fuego"][banda] = float(np.corrcoef(ndi.laplace(predicha)[fuego],
                                                         ndi.laplace(referencia)[fuego])[0, 1])
        salida["metodos"][nombre] = medidas
    return salida


def seleccion_r03():
    """Cobertura y parejas reales, con R03 actual; no mezcla percentiles de T y p."""
    import comprobar_consulta as ca
    datos = ca.leer()
    seleccion = ca.r03(datos)
    bien = np.isfinite(seleccion["t"]) & np.isfinite(seleccion["p"])
    temperatura, fraccion = seleccion["t"][bien], seleccion["p"][bien]
    exceso = fraccion * ca.g(datos["md10"], temperatura, "B08")
    textura = datos["paso1"]["medido_10m"]["B08"]["sigma_fondo"]["P50"]
    instrumento = datos["paso1"]["bandas"]["B08"]["sigma_instr_rho"]
    visibles = 4 * exceso > 3 * textura
    sin_fondo = seleccion["fuego"] & ~seleccion["m"]
    return {"fuego_total": int(seleccion["fuego"].sum()), "con_fondo": int(seleccion["m"].sum()),
            "sin_fondo": int(sin_fondo.sum()), "sin_fondo_saturado_b12": int((sin_fondo & datos["sat"]["B12"]).sum()),
            "parejas_validas": int(bien.sum()), "visibles_concentradas": int(visibles.sum()),
            "visibles_repartidas": int((exceso > 3 * textura).sum()),
            "visibles_instrumento": int((4 * exceso > 3 * instrumento).sum()),
            "temperatura_visibles_min_max_K": [float(temperatura[visibles].min()), float(temperatura[visibles].max())]}


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--seleccion", action="store_true", help="revisar las parejas de R03 y la visibilidad en B08")
    opciones = argumentos.parse_args()
    print(json.dumps(seleccion_r03() if opciones.seleccion else wald_independiente(), indent=2, ensure_ascii=False))
