"""Prepara la biblioteca del camino A (un .npz por zona) con la API del paquete, sin tocar `library.toml`.

Es lo mismo que haría `wildfire library prepare` con las zonas en `library.toml`: `prepare_library` con
entradas propias, las escenas de `data/external/r35/sentinel2/` y la salida en
`data/external/r35/reference_library/`. Apunta lo que tarda y ocupa cada una en `preparacion.csv`.

Uso: cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/preparar_biblioteca.py
"""

import csv
import json
import time

from wildfire.registration import LibraryEntry, prepare_library

from comun import BIBLIOTECA, DATOS, ESCENAS, carpeta_satelite


def entradas() -> list[LibraryEntry]:
    """Una entrada por zona con su escena ya bajada, en el orden de su primer incendio."""
    zonas = {z["zona"]: z for z in json.loads((DATOS / "candidatas.json").read_text(encoding="utf-8"))}
    salida = []
    for ref in json.loads((DATOS / "referencias.json").read_text(encoding="utf-8")):
        r = ref["referencia"]
        escena = f"{ref['zona']}/{r['fecha']}_{carpeta_satelite(r['satelite'])}"
        if not (ESCENAS / escena / "swir.tif").exists():
            continue
        lugar = zonas[ref["zona"]]["incendios"][0]["lugar"].split(" (")[0]
        salida.append(LibraryEntry(name=f"{ref['zona']} {lugar} {r['fecha']}", zone=ref["zona"],
                                   date=r["fecha"], scene=escena))  # fmt: skip
    return salida


def main() -> None:
    filas = []
    for e in entradas():
        destino = BIBLIOTECA / e.file_name
        if destino.exists():
            continue
        inicio = time.perf_counter()
        prepare_library([e], ESCENAS, BIBLIOTECA)
        filas.append([e.zone, e.name, round(time.perf_counter() - inicio, 2), round(destino.stat().st_size / 1e6, 2)])
        print(*filas[-1], flush=True)
    registro = DATOS / "preparacion.csv"
    nuevo = not registro.exists()
    with registro.open("a", newline="") as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(["zona", "nombre", "segundos", "mb"])
        w.writerows(filas)


if __name__ == "__main__":
    main()
