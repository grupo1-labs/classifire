"""Baja las escenas de referencia del camino A (una por zona, a 60 m) y apunta lo que cuesta cada una.

Usa `descargar_escenas.py` sin cambios en los píxeles (a través de `descargar_rapido.py --satelite`, que
solo evita bajar la segunda pasada del día). Las zonas van en el orden que se pasa; las que ya están, se
saltan. Escribe `data/external/r35/descargas.csv`: zona, segundos, MB de la carpeta y si terminó bien.

Uso (desde la raíz del repo): python3 research/prototipos/r35-zonas-nuevas/bajar_biblioteca.py [zona…] [--a-la-vez 3]
"""

import csv
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
DATOS = RAIZ / "data" / "external" / "r35"
SCRIPT = Path(__file__).with_name("descargar_rapido.py")


def carpeta(ref: dict) -> Path:
    r = ref["referencia"]
    return DATOS / "sentinel2" / ref["zona"] / f"{r['fecha']}_{r['satelite'].replace('sentinel-', 'S').upper()}"


def bajar(ref: dict) -> list:
    destino = carpeta(ref)
    if (destino / "swir.tif").exists():
        return [ref["zona"], 0, round(sum(f.stat().st_size for f in destino.iterdir()) / 1e6, 1), "ya estaba"]
    r = ref["referencia"]
    o, s, e, n = ref["caja"]
    inicio = time.perf_counter()
    proceso = subprocess.run(
        ["uv", "run", "--quiet", str(SCRIPT), str(destino.parent), r["fecha"], "--bbox", str(o), str(s), str(e),
         str(n), "--resolucion", "60", "--satelite", r["satelite"]],
        cwd=RAIZ, capture_output=True, text=True,
    )  # fmt: skip
    segundos = round(time.perf_counter() - inicio, 1)
    ok = proceso.returncode == 0 and (destino / "swir.tif").exists()
    mb = round(sum(f.stat().st_size for f in destino.iterdir()) / 1e6, 1) if destino.exists() else 0
    if not ok:
        (DATOS / f"error-{ref['zona']}.log").write_text(proceso.stdout + proceso.stderr)
    fila = [ref["zona"], segundos, mb, "ok" if ok else "error"]
    print(*fila, flush=True)
    return fila


def main() -> None:
    args = sys.argv[1:]
    a_la_vez = 3
    if "--a-la-vez" in args:
        i = args.index("--a-la-vez")
        a_la_vez = int(args[i + 1])
        del args[i : i + 2]
    referencias = {r["zona"]: r for r in json.loads((DATOS / "referencias.json").read_text())}
    orden = args + [z for z in referencias if z not in args]
    with ThreadPoolExecutor(a_la_vez) as pool:
        filas = list(pool.map(bajar, [referencias[z] for z in orden]))
    registro = DATOS / "descargas.csv"
    nuevo = not registro.exists()
    with registro.open("a", newline="") as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(["zona", "segundos", "mb", "estado"])
        w.writerows(filas)


if __name__ == "__main__":
    main()
