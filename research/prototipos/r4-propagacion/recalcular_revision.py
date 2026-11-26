# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pyproj", "matplotlib"]
# ///
"""Recalcula los experimentos afectados por R15-R04-H3/H9/H10/H14/H17 sin escribir en data/external/.

Desde la raíz: uv run research/prototipos/r4-propagacion/recalcular_revision.py
También admite una etapa: calibracion, sensibilidad, riesgo o figuras.
Conserva las mediciones originales de rendimiento: esta máquina no es comparable.
Las capas corregidas quedan en capas_revision/, dentro del prototipo.
"""

import gc
import json
import sys
import time
from pathlib import Path

import numpy as np

import calibrar as C
import sensibilidad as S

AQUI = Path(__file__).resolve().parent
CAPAS = AQUI / "capas_revision"


def leer(nombre):
    return json.loads((AQUI / nombre).read_text())


def guardar(nombre, contenido):
    (AQUI / nombre).write_text(json.dumps(contenido, indent=1, ensure_ascii=False) + "\n")


def recalcular_filas(datos, filas, variante=None, factor=None):
    grupos, salida = {}, []
    for fila in filas:
        clave = (fila["intervalo"], fila.get("modo"), fila.get("variante"), fila.get("waf"), fila.get("delta"))
        grupos.setdefault(clave, []).append(fila)
    for numero, originales in enumerate(grupos.values(), 1):
        inicial = originales[0]
        intervalo = next(i for i in C.INTERVALOS if i["nombre"] == inicial["intervalo"])
        nombre = variante or inicial["variante"]
        modo = inicial.get("modo", C.modo_por_defecto(intervalo))
        waf = inicial.get("waf", C.WAF)
        datos.cache.clear()
        for k in C.K_REJILLA:
            fila = dict(next((f for f in originales if f["k"] == k), inicial), k=float(k))
            if not any(f["k"] == k for f in originales):
                fila.pop("segundos", None)  # no hay medición original comparable para este k
            llegada, fin = C.simular(datos, intervalo, fila["k"], nombre, modo, waf,
                                    factor=1.0 if factor is None else factor(fila))
            fila.update(C.metricas(datos, intervalo, llegada, fin))
            salida.append(fila)
            if fila["razon_area"] > 3:
                break
        print(f"{intervalo['nombre']} {nombre}: grupo {numero}/{len(grupos)}, {len(salida)} simulaciones", flush=True)
    datos.cache.clear()
    return salida


def calibracion():
    res = leer("resultados.json")
    nuevas = []
    for vecinos in (16, 32):
        datos = C.Datos(n_vecinos=vecinos)
        nuevas += recalcular_filas(datos, [f for f in res["barrido"] if f["n_vecinos"] == vecinos])
        if vecinos == 16:
            res["pronostico"] = C.pronostico(datos, nuevas, lambda: None)
        del datos
        gc.collect()
    res["barrido"] = nuevas
    grupos = {}
    for fila in res["barrido"]:
        clave = tuple(fila[c] for c in ("intervalo", "modo", "variante", "waf", "n_vecinos"))
        grupos.setdefault(clave, []).append(fila)
    res["forma"] = [forma for filas in grupos.values() if (forma := C.forma(filas)) is not None]
    res["revision_r15"] = ("H3/H9/H10/H14: pasos UTC, humedad leñosa, fecha S2A y memoria por tramos corregidos; "
                          "tiempos de rendimiento originales conservados, no describen el algoritmo corregido.")
    guardar("resultados.json", res)


def sensibilidad():
    res = leer("sensibilidad.json")
    for nombre, bloque in res["viento"].items():
        datos = C.Datos(meteo=nombre)
        bloque["barrido"] = recalcular_filas(datos, bloque["barrido"], "completo (MFE)")
        bloque["forma"] = [C.forma([f for f in bloque["barrido"] if f["intervalo"] == i["nombre"]])
                           for i in C.INTERVALOS]
        bloque["pronostico"] = S.dejando_uno_fuera(bloque["barrido"], lambda f: f["k"], S.completar(datos))
        del datos
        gc.collect()
    datos = C.Datos()
    pasto = (datos.cod >= 1) & (datos.cod <= 3)

    def factor(fila):
        return np.where(pasto, np.exp(fila["delta"] / 2), np.exp(-fila["delta"] / 2))

    bloque = res["contraste"]
    bloque["barrido"] = recalcular_filas(datos, bloque["barrido"], "completo (MFE)", factor)

    def completar(intervalo, par):
        return C.metricas(datos, intervalo, *C.simular(datos, intervalo, par[0], factor=factor(dict(delta=par[1]))))

    bloque["dos_parametros"] = S.dejando_uno_fuera(bloque["barrido"], lambda f: (f["k"], f["delta"]), completar)
    bloque["un_parametro"] = S.dejando_uno_fuera([f for f in bloque["barrido"] if f["delta"] == 0],
                                               lambda f: f["k"], S.completar(datos))
    bloque["app"] = []
    for intervalo in (i for i in C.INTERVALOS if i["fuego"]):
        otro = next(i for i in C.INTERVALOS if i["fuego"] and i["nombre"] != intervalo["nombre"])
        mejor = min([f for f in bloque["barrido"] if f["intervalo"] == otro["nombre"]], key=C.perdida)
        fila = next((f for f in bloque["barrido"] if f["intervalo"] == intervalo["nombre"]
                     and f["k"] == mejor["k"] and f["delta"] == mejor["delta"]), None)
        if fila is None:
            fila = dict(intervalo=intervalo["nombre"], k=mejor["k"], delta=mejor["delta"],
                        **completar(intervalo, (mejor["k"], mejor["delta"])))
        bloque["app"].append(dict(fila, entrenado_con=otro["nombre"]))
    datos.cache.clear()
    import rasterio
    with rasterio.open(C.D / "combustible_mosaico_investigador.tif") as fuente:
        datos.combustibles["mosaico"] = C.reducir(fuente.read(1).astype(int), como="moda")
    datos.cod = datos.combustibles["mosaico"]
    C.VARIANTES["completo (mosaico oficial)"] = dict(combustible="mosaico", pendiente=True, viento=True)
    bloque = res["mosaico"]
    bloque["barrido"] = recalcular_filas(datos, bloque["barrido"], "completo (mosaico oficial)")
    bloque["forma"] = [C.forma([f for f in bloque["barrido"] if f["intervalo"] == i["nombre"]])
                       for i in C.INTERVALOS]
    bloque["pronostico"] = S.dejando_uno_fuera(bloque["barrido"], lambda f: f["k"],
                                              S.completar(datos, "completo (mosaico oficial)"))
    guardar("sensibilidad.json", res)
    del C.VARIANTES["completo (mosaico oficial)"]


def riesgo():
    import riesgo as R
    R.main(CAPAS)


def figuras():
    import figuras as F
    F.main(CAPAS)


if __name__ == "__main__":
    etapas = dict(calibracion=calibracion, sensibilidad=sensibilidad, riesgo=riesgo, figuras=figuras)
    for nombre in sys.argv[1:] or etapas:
        inicio = time.perf_counter()
        etapas[nombre]()
        gc.collect()
        print(f"{nombre}: {time.perf_counter() - inicio:.1f} s", flush=True)
