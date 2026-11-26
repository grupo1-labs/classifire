"""R34, verificación: el tiempo y la RAM de `orilla_estricta` y de la rápida en el portátil, con cronómetro propio.

Uso, desde backend/ (en el portátil, sin otras medidas mías en marcha):
    uv run python ../research/prototipos/r34-orilla-rapida/verificacion/cronometro.py <caso> [--reps 3]

<caso> = sierra24@20 | sierra24@sin (3864 × 2564) | avila@sin | avila@reg (9930 × 6141), cargados como la app;
         mar@20 | mar@60 (3864 × 2564) | mar61@12.346 | mar61@60 (9930 × 6141): la escena dibujada de `sinteticos.mar`,
         con media imagen de mar; nube61@<escala>: la de `sinteticos.nubes_grandes` (media imagen de nube y su
         sombra) a 9930 × 6141. Sin escena de la app: solo la orilla sola.
         carpeta:<ruta desde la raíz del repo>@<escala|sin>: cualquier caso con true_color y swir (p. ej. las nubladas
         de R30 en el minipc); oficial:<par>@<escala|sin>: un par de data/reto a la escala que se quiera.

Por caso: una pasada en frío (se apunta aparte) y `reps` repeticiones, intercaladas, de la cadena de F1 sin ganchos,
de la cadena con los tres ganchos de cada versión (cada gancho cronometrado) y de cada orilla sola. Antes y después de
cada medida apunta la carga (`os.getloadavg`, la de `uptime`). La RAM: pico de RSS de cada orilla sola sobre el RSS de
antes (VmHWM, puesto a cero con /proc/self/clear_refs) y pico de lo que numpy reserva (tracemalloc), en pasadas
aparte sin cronometrar. Añade una línea a resultados/cronometro.jsonl.
"""
import argparse
import json
import os
import socket
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

AQUI = Path(__file__).resolve().parent
P = AQUI.parents[1]
sys.path[:0] = [str(AQUI), str(AQUI.parent), str(P / "r29-revision-reglas"), str(P / "r32-agua-externa/examen")]
import evaluar as E  # noqa: E402,I001  R29: antes que reglas_rapidas, que pone delante el evaluar de R18
import examen as X  # noqa: E402  R32: los pares oficiales
import numpy as np  # noqa: E402
import reglas_rapidas as R  # noqa: E402
import reglas_estrictas as S  # noqa: E402


def _estado(clave):
    for linea in Path("/proc/self/status").read_text().splitlines():
        if linea.startswith(clave):
            return int(linea.split()[1]) / 1024**2  # GB
    return float("nan")


def _swap_gb():
    m = {ln.split(":")[0]: int(ln.split()[1]) for ln in Path("/proc/meminfo").read_text().splitlines()}
    return round((m["SwapTotal"] - m["SwapFree"]) / 1024**2, 1), round(m["MemAvailable"] / 1024**2, 1)


def medir(f):
    c0 = os.getloadavg()[0]
    t0 = time.perf_counter()
    f()
    s = time.perf_counter() - t0
    return dict(s=round(s, 3), carga=[round(c0, 2), round(os.getloadavg()[0], 2)])


def ram(f):
    """GB: pico de RSS sobre el de antes y pico de tracemalloc (lo que reserva numpy)."""
    Path("/proc/self/clear_refs").write_text("5")  # VmHWM = VmRSS
    rss0 = _estado("VmRSS")
    f()
    pico_rss = _estado("VmHWM") - rss0
    tracemalloc.start()
    f()
    pico_tm = tracemalloc.get_traced_memory()[1] / 1024**3
    tracemalloc.stop()
    return dict(pico_rss_gb=round(pico_rss, 3), pico_numpy_gb=round(pico_tm, 3))


def _ganchos_cronometrados(ganchos, t):
    def envolver(nombre, f):
        def g(*a):
            t0 = time.perf_counter()
            r = f(*a)
            t[nombre] = t.get(nombre, 0.0) + time.perf_counter() - t0
            return r
        return g
    return {k: envolver(k, f) for k, f in ganchos.items()}


def cargar(caso):
    nombre, esc = caso.split("@")
    if nombre in ("mar", "mar61", "nube61"):
        import sinteticos as T
        h, w = (2564, 3864) if nombre == "mar" else (6141, 9930)
        rng = np.random.default_rng(34)
        b, fire = T.mar(rng, h, w) if nombre.startswith("mar") else T.nubes_grandes(rng, h, w)[:2]
        args = (b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], np.ones((h, w), bool), fire, float(esc))
        return None, None, args
    if nombre == "avila":
        scene, dets = X.escena("madrid-avila", None if esc == "sin" else X.registro("madrid-avila")["px_m"])[:2]
    elif nombre.startswith("oficial:"):  # un par de data/reto a cualquier escala (la app admite de 1 a 1000 m)
        scene, dets = X.escena(nombre.removeprefix("oficial:"), None if esc == "sin" else float(esc))[:2]
    elif nombre.startswith("carpeta:"):  # cualquier caso de data/external con true_color y swir
        scene, dets = E.escena_de(E.REPO / nombre.removeprefix("carpeta:"), None if esc == "sin" else float(esc))
    else:
        scene, dets = E.escena_de(E.comun.carpeta("24jul", "png-lineal"), None if esc == "sin" else float(esc))
    m = getattr(dets.get("active_fire"), "mask", None)
    fire = np.zeros(scene.valid.shape, bool) if m is None else np.asarray(m, bool)
    b = E.comun.cadena(scene, fire, devolver_etapas=True)[2]
    args = (b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], b["domain"], b["fire"], b["scale_m"])
    return scene, fire, args


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("caso")
    a.add_argument("--reps", type=int, default=3)
    a.add_argument("--sin-ram", action="store_true")
    a = a.parse_args()
    t0 = time.perf_counter()
    scene, fire, args = cargar(a.caso)
    fila = dict(caso=a.caso, forma=list(args[0].shape), scale_m=args[7], maquina=socket.gethostname(),
                s_carga=round(time.perf_counter() - t0, 1), swap_y_disponible_gb_al_empezar=_swap_gb(),
                rss_tras_cargar_gb=round(_estado("VmRSS"), 2))
    comun = None if scene is None else E.comun
    pruebas = {"orilla_estricta": lambda: S.orilla_estricta(*args), "orilla_rapida": lambda: R.orilla_estricta_rapida(*args)}
    ganchos_s = {"estricta": [], "rapida": []}
    if comun is not None:
        pruebas["cadena_f1"] = lambda: comun.cadena(scene, fire)
        for v, g in (("estricta", S.ganchos_orilla_estricta), ("rapida", R.ganchos_orilla_estricta_rapida)):
            def correr(v=v, g=g):
                t = {}
                comun.cadena(scene, fire, **_ganchos_cronometrados(g(), t))
                ganchos_s[v].append({k: round(x, 4) for k, x in t.items()})
            pruebas[f"cadena_{v}"] = correr
    fila["en_frio"] = {k: medir(f) for k, f in pruebas.items()}
    for v in ganchos_s:
        ganchos_s[v].clear()
    reps = {k: [] for k in pruebas}
    for _ in range(a.reps):
        for k, f in pruebas.items():
            reps[k].append(medir(f))
    med = {k: statistics.median(x["s"] for x in v) for k, v in reps.items()}
    for v in ganchos_s:
        if ganchos_s[v]:
            med[f"tres_ganchos_{v}"] = round(statistics.median(sum(t.values()) for t in ganchos_s[v]), 4)
            med[f"anade_a_la_cadena_{v}"] = round(med[f"cadena_{v}"] - med["cadena_f1"], 3)
    fila.update(mediana_s=med, repeticiones=reps, ganchos_s=ganchos_s)
    fila["rss_pico_proceso_gb"] = round(_estado("VmHWM"), 2)  # carga y medidas, antes de ponerlo a cero
    if not a.sin_ram:
        fila["ram"] = {k: ram(pruebas[k]) for k in ("orilla_estricta", "orilla_rapida")}
    fila["swap_y_disponible_gb_al_acabar"] = _swap_gb()
    with (AQUI / "resultados" / "cronometro.jsonl").open("a") as fh:
        fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
    print(json.dumps({k: fila[k] for k in fila if k not in ("repeticiones", "ganchos_s")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
