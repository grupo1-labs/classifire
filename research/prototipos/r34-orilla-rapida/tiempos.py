"""R34: tiempos de `orilla_estricta` y de `orilla_estricta_rapida` en el portátil, con sus tres ganchos en la cadena.

Uso, desde backend/ (en el portátil, que es la máquina de la demo):
    uv run python ../research/prototipos/r34-orilla-rapida/tiempos.py [--reps 3] [--solo madrid-avila@sin ...]

Casos: Sierra Oeste del 24 jul (png-lineal, 3864 × 2564) y Ávila-Madrid (el par oficial, 9930 × 6141), cada uno sin
escala y con la suya (20 m; 12,346 m del registro de R32). Por caso y repetición: la cadena de F1 sin ganchos, la cadena
con los tres ganchos de cada versión (con el tiempo de cada gancho; el de píxel calcula la orilla) y cada orilla sola.
Guarda las medianas, todas las repeticiones y la carga (`os.getloadavg`, 1 min) antes y después de cada medida en
resultados/tiempos.json.
"""
import argparse
import json
import os
import socket
import statistics
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI)]
import igualdad as I  # noqa: E402  carga las escenas y pone en el path R17, R29, R31 y R32
import reglas_rapidas as R  # noqa: E402

S, X, comun = I.S, I.X, I.comun


def casos(solo=None):
    lista = [(f"sierra-24jul-png-lineal@{e or 'sin'}",
              lambda e=e: I.E.escena_de(comun.carpeta("24jul", "png-lineal"), e)) for e in (20.0, None)]
    lista += [(f"madrid-avila@{e}", lambda e=e: X.escena("madrid-avila", None if e == "sin" else
                                                        X.registro("madrid-avila")["px_m"])[:2]) for e in ("sin", "reg")]
    for nombre, cargar in lista:
        if not solo or nombre in solo:
            yield nombre, *cargar()


def medir(f):
    c0 = os.getloadavg()[0]
    t0 = time.perf_counter()
    f()
    return dict(s=round(time.perf_counter() - t0, 3), carga=[round(c0, 2), round(os.getloadavg()[0], 2)])


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--reps", type=int, default=3)
    a.add_argument("--solo", nargs="*", help="solo estos casos; los demás de tiempos.json se quedan como están")
    a = a.parse_args()
    reps = a.reps
    previo = AQUI / "resultados" / "tiempos.json"
    out = json.loads(previo.read_text()) if a.solo and previo.exists() else dict(maquina=socket.gethostname(),
                                                                                    reps=reps, casos={})
    for nombre, scene, dets in casos(a.solo):
        fire = X.mascara(dets.get("active_fire"), scene.valid.shape)
        _, _, b = comun.cadena(scene, fire, devolver_etapas=True)
        args = (b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], b["domain"], b["fire"], b["scale_m"])
        filas = {k: [] for k in ("cadena_f1", "cadena_estricta", "cadena_rapida", "orilla_estricta", "orilla_rapida")}
        ganchos_s = {"estricta": [], "rapida": []}
        for _ in range(reps):
            filas["cadena_f1"].append(medir(lambda: comun.cadena(scene, fire)))
            for v, g in (("estricta", S.ganchos_orilla_estricta), ("rapida", R.ganchos_orilla_estricta_rapida)):
                t = {}
                filas[f"cadena_{v}"].append(medir(lambda: comun.cadena(scene, fire, **I._cronometrados(g(), t))))
                ganchos_s[v].append({k: round(x, 4) for k, x in t.items()})
            filas["orilla_estricta"].append(medir(lambda: S.orilla_estricta(*args)))
            filas["orilla_rapida"].append(medir(lambda: R.orilla_estricta_rapida(*args)))
        med = {k: statistics.median(x["s"] for x in v) for k, v in filas.items()}
        for v in ("estricta", "rapida"):
            med[f"tres_ganchos_{v}"] = statistics.median(sum(t.values()) for t in ganchos_s[v])
            med[f"anade_a_la_cadena_{v}"] = round(med[f"cadena_{v}"] - med["cadena_f1"], 3)
        out["casos"][nombre] = dict(forma=list(scene.valid.shape), filter_scale_m=scene.filter_scale_m,
                                    mediana_s=med, ganchos_s=ganchos_s, repeticiones=filas)
        print(nombre, json.dumps(med), flush=True)
        (AQUI / "resultados" / "tiempos.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
