"""Lo que tarda cada pieza de la búsqueda, la mejor de 3 medidas, y el peor caso de cada estrategia.

El PC de casa es compartido (otras sesiones lanzan pruebas a la vez): la mejor de 3 quita lo que no es
nuestro, y se apunta la carga del sistema en cada medida. Escribe `tiempos.json` en este directorio.

Uso: cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/tiempos.py
"""

import json
import os
import time
from math import inf

import numpy as np
from PIL import Image
from wildfire.registration import register
from wildfire.registration.library import _load
from wildfire.registration.method import coarse, prepare_query

from buscar_zona import BibliotecaPerezosa, criba, ordenar_por_fecha, preparar_criba
from comun import BATERIA, PROTOTIPO, RAIZ
from medir import cargar_consulta, zonas_biblioteca

RETO = RAIZ / "data" / "reto"


def mejor(funcion, n: int = 3):
    tiempo, resultado = inf, None
    for _ in range(n):
        inicio = time.perf_counter()
        resultado = funcion()
        tiempo = min(tiempo, time.perf_counter() - inicio)
    return round(tiempo, 3), resultado


def oficial(carpeta: str):
    leer = lambda f: np.asarray(Image.open(f).convert("RGB"))  # noqa: E731
    c = RETO / carpeta
    return leer(next(c.glob("*True_color.jpg"))), leer(next(c.glob("*SWIR.jpg")))


def main() -> None:
    zonas = zonas_biblioteca()
    salida: dict = {"zonas": len(zonas), "carga_sistema_inicio": os.getloadavg()}
    cargas = []
    escenas = {}
    for z in zonas:
        t, escenas[z.nombre] = mejor(lambda z=z: _load(z.nombre, z.archivo), 2)
        cargas.append(t)
    salida["carga_npz_s"] = {"media": round(float(np.mean(cargas)), 3), "max": round(max(cargas), 3),
                             "total": round(sum(cargas), 2)}  # fmt: skip
    t, rasgos = mejor(lambda: preparar_criba([z.nombre for z in zonas], [escenas[z.nombre].swir.gray for z in zonas]), 1)
    salida["preparar_criba_s"] = t
    consultas = {
        "sin-incendio-12m": cargar_consulta(BATERIA / "sin-incendio-tierra-de-campos-12m")[:2],
        "sin-incendio-24m": cargar_consulta(BATERIA / "sin-incendio-la-mancha-24m")[:2],
        "oficial-avila-madrid-9930px": oficial("madrid-avila"),
        "oficial-niebla": oficial("niebla-huelva"),
    }
    fechas = {"sin-incendio-12m": "2026-07-26", "sin-incendio-24m": "2026-08-10",
              "oficial-avila-madrid-9930px": "2026-07-26", "oficial-niebla": "2026-08-08"}  # fmt: skip
    from datetime import date

    for nombre, (tc, swir) in consultas.items():
        fila: dict = {"carga_sistema": os.getloadavg()[0]}
        fila["preparar_consulta_swir_s"], q_swir = mejor(lambda: prepare_query(swir))
        fila["preparar_consulta_tc_s"], _ = mejor(lambda: prepare_query(tc))
        por_intento = []
        for z in zonas[:10]:
            t, _ = mejor(lambda z=z: coarse(q_swir, escenas[z.nombre].swir.features))
            por_intento.append(t)
        fila["intento_grueso_s"] = {"media": round(float(np.mean(por_intento)), 3), "max": round(max(por_intento), 3)}
        fila["criba_s"], cribadas = mejor(lambda: criba(swir, rasgos))
        por_fecha = ordenar_por_fecha(zonas, date.fromisoformat(fechas[nombre]))
        for k in (3, 5, 8):
            lista = [escenas[z.nombre] for z in por_fecha[:k]]
            fila[f"registro_fecha_{k}_s"], r = mejor(lambda lista=lista: register(tc, swir, lista))
            fila[f"registro_fecha_{k}_resultado"] = type(r).__name__
        # El camino entero de un rechazo con carga perezosa: cargar las K zonas al pedirlas y registrar
        for k in (5, 8):
            def perezoso(k=k):
                biblioteca = BibliotecaPerezosa(por_fecha[:k])
                return register(tc, swir, biblioteca)

            fila[f"perezosa_fecha_{k}_s"], r = mejor(perezoso)
        lista = [escenas[n] for n, _ in cribadas[:3]]
        fila["registro_criba_3_s"], r = mejor(lambda: register(tc, swir, lista))
        fila["registro_criba_3_resultado"] = type(r).__name__
        salida[nombre] = fila
        print(nombre, json.dumps(fila), flush=True)
    salida["carga_sistema_fin"] = os.getloadavg()
    (PROTOTIPO / "tiempos.json").write_text(json.dumps(salida, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
