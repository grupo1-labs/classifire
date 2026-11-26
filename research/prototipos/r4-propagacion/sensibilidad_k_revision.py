# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pyproj"]
# ///
"""Sensibilidad acotada de k: solo 24→25 y 26→27, fuego S2, modelo completo y WAF 0,4.

Desde la raíz: uv run research/prototipos/r4-propagacion/sensibilidad_k_revision.py
Añade sensibilidad_k a auditoria_revision.json, sin alterar los resultados del protocolo publicado.
Mantiene la pérdida original; no corta la muestra cuando el área simulada supera tres veces la observada.
"""

import json
import time
from pathlib import Path

import numpy as np

import calibrar as C

AQUI = Path(__file__).resolve().parent
PROTOCOLO = dict(variante="completo (MFE)", modo="fuego", waf=0.4, n_vecinos=16)


def rejilla_fina():
    """Pasos de ×1,1 desde 0,34, cerrando exactamente en 1,44."""
    valores = [0.34]
    while valores[-1] * 1.1 < 1.44:
        valores.append(valores[-1] * 1.1)
    return valores + [1.44]


def main():
    inicio = time.perf_counter()
    datos = C.Datos(n_vecinos=PROTOCOLO["n_vecinos"])
    valores = rejilla_fina()
    filas, optimos, transferidos = {}, {}, {}
    for intervalo in (i for i in C.INTERVALOS if i["fuego"]):
        datos.cache.clear()
        nombre = intervalo["nombre"]
        filas[nombre] = []
        for k in valores:
            llegada, fin = C.simular(datos, intervalo, k, PROTOCOLO["variante"],
                                     PROTOCOLO["modo"], PROTOCOLO["waf"])
            metricas = C.metricas(datos, intervalo, llegada, fin)
            if not np.isfinite(metricas["dist_media_m"]):
                raise ValueError(f"Distancia no finita en {nombre}, k={k}")
            fila = dict(k=k, perdida=C.perdida(metricas), **metricas)
            filas[nombre].append(fila)
            print(f"{nombre} k={k:.6f} pérdida={fila['perdida']:.6f} J={fila['jaccard']:.6f} "
                  f"área×{fila['razon_area']:.6f} exhaustividad={fila['recall']:.6f}", flush=True)
        optimos[nombre] = min(filas[nombre], key=lambda f: f["perdida"])
    datos.cache.clear()
    for nombre in filas:
        otro = next(n for n in filas if n != nombre)
        k = optimos[otro]["k"]
        transferidos[nombre] = dict(next(f for f in filas[nombre] if f["k"] == k), entrenado_con=otro)
    sigma = float(np.std(np.log([f["k"] for f in optimos.values()]), ddof=1))
    salida = dict(protocolo=PROTOCOLO, rejilla=valores, filas=filas, optimos=optimos,
                  transferidos=transferidos, sigma_lnk=sigma,
                  alcance="Óptimos dentro de esta muestra; no es una validación independiente ni una "
                          "estimación de la incertidumbre de k dentro de cada día. La pérdida no cambia.")
    ruta = AQUI / "auditoria_revision.json"
    revision = json.loads(ruta.read_text()) if ruta.exists() else {}
    revision["sensibilidad_k"] = salida
    ruta.write_text(json.dumps(revision, indent=1, ensure_ascii=False) + "\n")
    for nombre, fila in optimos.items():
        print(f"Óptimo propio {nombre}: k={fila['k']:.6f}, pérdida={fila['perdida']:.6f}", flush=True)
    print(f"σ(log k)={sigma:.6f}; {sum(map(len, filas.values()))} simulaciones; "
          f"{time.perf_counter() - inicio:.1f} s", flush=True)


if __name__ == "__main__":
    main()
