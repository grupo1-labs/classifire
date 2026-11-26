"""R32, verificación: lo que añaden las reglas congeladas al análisis, en el portátil, a 9930 × 6141 (Ávila-Madrid,
con la georreferencia y la escala del registro del examen, como tras situar en el mapa) y a ~3864 × 2564 (Sierra
Oeste a 20 m, 29 jul, JPEG).

Por tamaño y regla, 3 repeticiones: cargar y detectar (la app), la cadena de F1 sin regla, leer la zona
(candidatas.zona, con su memo vaciado) y la cadena con los ganchos congelados (incluye la guarda de 500 m).
Uso, desde backend/ (portátil, con el candado de procesos pesados):
  flock -x ../data/external/apoyo/locks/pesado.lock uv run python ../research/prototipos/r32-agua-externa/verificacion/tiempo.py
Escribe resultados/tiempo-portatil.json.
"""
import json
import statistics
import sys
import time
from pathlib import Path
from types import SimpleNamespace

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import verificar as V  # noqa: E402

sys.path.insert(0, str(V.R32 / "reglas"))
import candidatas as C  # noqa: E402
from rasterio.transform import Affine  # noqa: E402


def carga():
    return open("/proc/loadavg").read().split()[0]


def medir(nombre, archivos, escala, T, crs, raiz, reps=3):
    C.fg.DESTINO = raiz
    out = dict(carga_antes=carga())
    t = time.perf_counter()
    scene, fuego, f1_app, _ = V.cargar(archivos, escala)
    out["cargar_y_detectar_s"] = round(time.perf_counter() - t, 2)
    forma = tuple(scene.valid.shape)
    out["forma"] = list(forma)
    ts = []
    for _ in range(reps):
        t = time.perf_counter()
        V.comun.cadena(scene, fuego)
        ts.append(time.perf_counter() - t)
    out["cadena_f1_s"] = [round(x, 2) for x in ts]
    base = statistics.median(ts)
    caso = SimpleNamespace(crs=str(crs), T=T, forma=forma, sitio=None)
    for z in ("gsw", "osm"):
        tz, tc = [], []
        for _ in range(reps):
            C._MEMO.clear()
            t = time.perf_counter()
            zona = C.zona(z, caso)
            tz.append(time.perf_counter() - t)
            g = C.ganchos_quitar_rapido(zona, caso)
            t = time.perf_counter()
            V.comun.cadena(scene, fuego, **g)
            tc.append(time.perf_counter() - t)
        out[z] = dict(leer_zona_s=[round(x, 2) for x in tz], cadena_con_regla_s=[round(x, 2) for x in tc],
                      anade_mediana_s=round(statistics.median(tz) + statistics.median(tc) - base, 2))
    out["carga_despues"] = carga()
    print(nombre, json.dumps(out))
    return out


def main():
    res = {}
    reg = json.loads((V.R32 / "examen/madrid-avila/registro.json").read_text())
    res["madrid-avila_9930x6141"] = medir("madrid-avila", V.archivos_par("madrid-avila"), float(reg["px_m"]),
                                          Affine(*reg["transform"][:6]), reg["crs"],
                                          V.EXT / "r32-agua/examen/avance-r32/fuentes")
    carpeta = V.EXT / "r32-agua/cache/r17-casos/2026-07-29_S2B/cb-por-defecto-jpg"
    T, crs, forma = V.rejilla_de_caso(carpeta, V.EXT / "sentinel2/sierra-oeste-2026/2026-07-29_S2B/bandas.tif")
    res["sierra-29jul-20m"] = medir("sierra", [carpeta / "true_color.jpg", carpeta / "swir.jpg"], 20.0, T, crs,
                                    V.FUENTES)
    (AQUI / "resultados/tiempo-portatil.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
