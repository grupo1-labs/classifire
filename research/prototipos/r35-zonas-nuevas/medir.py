"""Mide los caminos de búsqueda con la batería congelada (`bateria.json`) y la biblioteca del camino A.

Estrategias (todas con `wildfire.registration.register` sin cambios y su regla de aceptación):
- `main`: la biblioteca entera, cargada de antemano, en el orden de la lista (el de hoy con más zonas).
- `fecha-K`: las zonas por fecha (`ordenar_por_fecha`), solo las K primeras, cargadas al pedirlas.
- `criba-k`: la criba ligera contra todas las zonas y el registro completo en las k mejores.

Por consulta: si se acepta, contra qué zona, el error del centro y de la escala frente a la verdad, los
inliers, los intentos y los segundos (registro con las escenas ya en memoria, más la carga de las que la
estrategia habría cargado, medida una vez por escena). Escribe `resultados.csv` en este directorio.

Uso: cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/medir.py [estrategia…] [--solo id…]
"""

import csv
import json
import os
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image
from pyproj import Transformer
from wildfire.registration import Registration, register
from wildfire.registration.library import _load
from wildfire.registration.method import utm_crs

from buscar_zona import Zona, criba, ordenar_por_fecha, preparar_criba
from comun import BATERIA, BIBLIOTECA, DATOS, PROTOTIPO, carpeta_satelite

PUERTA_M = 2000
ACIERTO_M = 100
ACIERTO_ESCALA = 0.02


def zonas_biblioteca() -> list[Zona]:
    candidatas = {z["zona"]: z for z in json.loads((DATOS / "candidatas.json").read_text(encoding="utf-8"))}
    zonas = []
    for ref in json.loads((DATOS / "referencias.json").read_text(encoding="utf-8")):
        r = ref["referencia"]
        archivo = BIBLIOTECA / f"{ref['zona']}_{r['fecha']}_{carpeta_satelite(r['satelite'])}.npz"
        if archivo.exists():
            fechas = tuple(date.fromisoformat(f["fecha"]) for f in candidatas[ref["zona"]]["incendios"])
            zonas.append(Zona(ref["zona"], fechas, archivo))
    return zonas


def cargar_consulta(carpeta: Path) -> tuple[np.ndarray, np.ndarray, dict, date]:
    tc = next(carpeta.glob("*_True_color.jpg"))
    swir = next(carpeta.glob("*_SWIR.jpg"))
    verdad = json.loads((carpeta / "verdad.json").read_text(encoding="utf-8"))
    leer = lambda f: np.asarray(Image.open(f).convert("RGB"))  # noqa: E731
    return leer(tc), leer(swir), verdad, date.fromisoformat(tc.name[:10])


def lonlat(crs: str, transform, puntos: np.ndarray) -> np.ndarray:
    a, b, c, d, e, f = transform
    x = a * puntos[:, 0] + b * puntos[:, 1] + c
    y = d * puntos[:, 0] + e * puntos[:, 1] + f
    lon, lat = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform(x, y)
    return np.c_[lon, lat]


def errores(reg: Registration, verdad: dict) -> tuple[float, float]:
    """Error del centro (m) y de la escala (fracción) del registro frente a la verdad, en la UTM local."""
    w, h = verdad["lado_px"]
    pts = np.array([[w / 2, h / 2], [w / 2 + 1, h / 2], [w / 2, h / 2 + 1]])
    medido = lonlat(reg.crs, reg.transform, pts)
    real = lonlat(verdad["crs"], verdad["transform"], pts)
    utm = Transformer.from_crs("EPSG:4326", utm_crs(*real[0]), always_xy=True)
    m = np.c_[utm.transform(medido[:, 0], medido[:, 1])]
    r = np.c_[utm.transform(real[:, 0], real[:, 1])]
    escala = lambda p: (np.linalg.norm(p[1] - p[0]) + np.linalg.norm(p[2] - p[0])) / 2  # noqa: E731
    return float(np.linalg.norm(m[0] - r[0])), float(escala(m) / escala(r) - 1)


def main() -> None:
    args = sys.argv[1:]
    solo = []
    if "--solo" in args:
        i = args.index("--solo")
        solo, args = args[i + 1 :], args[:i]
    estrategias = args or ["main", "fecha-8", "criba-3"]
    zonas = zonas_biblioteca()
    print(f"{len(zonas)} zonas en la biblioteca", flush=True)
    escenas, carga = {}, {}
    for z in zonas:  # todas en memoria una vez; la carga de cada una se mide aquí
        inicio = time.perf_counter()
        escenas[z.nombre] = _load(z.nombre, z.archivo)
        carga[z.nombre] = time.perf_counter() - inicio
    inicio = time.perf_counter()
    rasgos = preparar_criba([z.nombre for z in zonas], [escenas[z.nombre].swir.gray for z in zonas])
    print(f"carga media {np.mean(list(carga.values())):.2f} s/zona; criba preparada en "
          f"{time.perf_counter() - inicio:.1f} s", flush=True)  # fmt: skip
    manifiesto = json.loads((PROTOTIPO / "bateria.json").read_text(encoding="utf-8"))
    filas = []
    for c in manifiesto["consultas"]:
        if solo and c["id"] not in solo:
            continue
        carpeta = BATERIA / c["id"]
        if not (carpeta / "verdad.json").exists():
            print(c["id"], "sin generar", flush=True)
            continue
        tc, swir, verdad, fecha = cargar_consulta(carpeta)
        por_fecha = ordenar_por_fecha(zonas, fecha)
        rango_fecha = next((i + 1 for i, z in enumerate(por_fecha) if z.nombre == c.get("zona")), None)
        inicio = time.perf_counter()
        cribadas = criba(swir, rasgos)
        segundos_criba = time.perf_counter() - inicio
        rango_criba = next((i + 1 for i, (n, _) in enumerate(cribadas) if n == c.get("zona")), None)
        for estrategia in estrategias:
            if estrategia == "main":
                lista, cargadas_de_antemano = [z.nombre for z in zonas], True
            elif estrategia.startswith("fecha-"):
                k = int(estrategia.split("-")[1])
                lista, cargadas_de_antemano = [z.nombre for z in por_fecha[:k]], False
            elif estrategia.startswith("criba-"):
                k = int(estrategia.split("-")[1])
                lista, cargadas_de_antemano = [n for n, _ in cribadas[:k]], False
            elif estrategia.startswith("mixta-"):  # las 3 mejores de la criba y, detrás, por fecha hasta K
                k = int(estrategia.split("-")[1])
                primeras = [n for n, _ in cribadas[:3]]
                lista = (primeras + [z.nombre for z in por_fecha if z.nombre not in primeras])[:k]
                cargadas_de_antemano = False
            else:
                raise SystemExit(f"estrategia desconocida: {estrategia}")
            resultado = register(tc, swir, [escenas[n] for n in lista])
            probadas = {a.reference_scene for a in resultado.attempts}
            segundos_carga = sum(carga[n] for n in (lista if cargadas_de_antemano else probadas))
            if estrategia.startswith(("criba-", "mixta-")):
                segundos_carga += segundos_criba
            fila = {
                "estrategia": estrategia, "id": c["id"], "tipo": c["tipo"], "escala": c["escala"],
                "nubes_scl": verdad["nubes_scl"], "zona_real": c.get("zona", ""),
                "aceptada": isinstance(resultado, Registration),
                "zona_aceptada": getattr(resultado, "reference_scene", ""), "imagen": getattr(resultado, "image", ""),
                "inliers": getattr(resultado, "inliers", getattr(resultado, "best_inliers", 0)),
                "residuo_m": round(getattr(resultado, "residual_m", float("nan")), 1),
                "error_centro_m": "", "error_escala_pct": "", "intentos": len(resultado.attempts),
                "segundos_registro": round(resultado.seconds, 2), "segundos_carga": round(segundos_carga, 2),
                "rango_fecha": rango_fecha, "rango_criba": rango_criba,
                "max_inliers_otras": max((a.inliers for a in resultado.attempts
                                          if a.reference_scene != c.get("zona")), default=0),
            }  # fmt: skip
            if isinstance(resultado, Registration):
                centro, escala = errores(resultado, verdad)
                fila["error_centro_m"], fila["error_escala_pct"] = round(centro, 1), round(100 * escala, 3)
            filas.append(fila)
            print(" ".join(f"{k}={v}" for k, v in fila.items() if k not in ("tipo",)), flush=True)
    salida = PROTOTIPO / (os.environ.get("R35_SALIDA") or "resultados.csv")
    with salida.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    resumen(filas)


def resumen(filas: list[dict]) -> None:
    for estrategia in dict.fromkeys(f["estrategia"] for f in filas):
        fs = [f for f in filas if f["estrategia"] == estrategia]
        positivas = [f for f in fs if f["tipo"] == "incendio"]
        negativas = [f for f in fs if f["tipo"] == "sin_incendio"]
        mal = [f for f in fs if f["aceptada"] and f["error_centro_m"] != "" and f["error_centro_m"] > PUERTA_M]
        mal += [f for f in negativas if f["aceptada"] and f not in mal]
        acierto = [f for f in positivas if f["aceptada"] and f["error_centro_m"] <= ACIERTO_M
                   and abs(f["error_escala_pct"]) <= 100 * ACIERTO_ESCALA]  # fmt: skip
        peor = max((f["segundos_registro"] + f["segundos_carga"] for f in fs), default=0)
        print(f"{estrategia:10s} puerta: {len(mal)} mal situadas | acierto {len(acierto)}/{len(positivas)} | "
              f"negativas rechazadas {sum(not f['aceptada'] for f in negativas)}/{len(negativas)} | "
              f"peor caso {peor:.1f} s (registro + carga)")  # fmt: skip


if __name__ == "__main__":
    main()
