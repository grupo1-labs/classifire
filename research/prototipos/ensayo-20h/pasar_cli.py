"""Pasa los pares del ensayo de las 20:00 por la CLI, como en directo, y resume cada resultado.

Uso, desde backend/:
    uv run python ../research/prototipos/ensayo-20h/pasar_cli.py <salida> <caso> [<caso> …] [--escala-real] [--sin-externos]

Cada caso es una carpeta de la batería de R35 (data/external/r35/bateria/<caso>/): los dos JPEG con el nombre de
Copernicus Browser y su verdad.json. Sin --escala-real, la CLI va como el formulario de la web por defecto: sin
escala, con todos los datos externos y la fecha del nombre del archivo. Con --escala-real, se le da la escala de
verdad.json, como si los mentores dieran la resolución.

Deja <salida>/<caso>[-escala]/ con lo que escribe la CLI y una línea por caso en <salida>/resumen.jsonl.
"""

import json
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
BATERIA = RAIZ / "data/external/r35/bateria"


def resumir(carpeta: Path, segundos: float, caso: str, verdad: dict) -> dict:
    a = json.loads((carpeta / "analysis.json").read_text())
    capas = {}
    for capa in a["layers"]:
        m = capa.get("measures") or {}
        capas[capa["kind"]] = {
            "estado": capa["status"],
            "area": (m.get("area") or {}).get("value"),
            "unidad": (m.get("area") or {}).get("unit"),
            "trozos": m.get("component_count"),
            "avisos": capa.get("warnings"),
        }
    calidad = a["input_quality"]
    return {
        "caso": caso,
        "escala_real_m": round(verdad["escala_m"], 2),
        "escala_dada_m": a.get("scale_m"),
        "escala_supuesta_m": a.get("assumed_scale_m"),
        "segundos_cli": round(segundos, 2),
        "segundos_basico": round(a["timings"]["total"], 2),
        "render": calidad["render"]["value"],
        "escala": f"{calidad['scale']['status']}: {calidad['scale']['value'] or calidad['scale']['note']}",
        "situada": a.get("georeference") is not None,
        "extras": {
            e["name"]: [e["status"], e.get("reason"), round(e.get("seconds") or 0, 2)] for e in a["extras"]
        },
        "avisos": a["warnings"],
        "capas": capas,
    }


def main() -> None:
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    escala_real = "--escala-real" in sys.argv
    externos = "none" if "--sin-externos" in sys.argv else "all"
    salida = Path(args[0]).resolve()
    salida.mkdir(parents=True, exist_ok=True)
    for caso in args[1:]:
        carpeta_caso = BATERIA / caso
        verdad = json.loads((carpeta_caso / "verdad.json").read_text())
        tc = next(carpeta_caso.glob("*True_color.jpg"))
        sw = next(carpeta_caso.glob("*SWIR.jpg"))
        fecha = tc.name[:10]
        nombre = caso + ("-escala" if escala_real else "") + ("-sin-externos" if externos == "none" else "")
        out = salida / nombre
        orden = [
            "uv",
            "run",
            "wildfire",
            "analyze",
            str(tc),
            str(sw),
            "--external",
            externos,
            "--date",
            fecha,
        ]
        if escala_real:
            orden += ["--scale-m", f"{verdad['escala_m']:.2f}"]
        orden += ["-o", str(out)]
        t0 = time.perf_counter()
        r = subprocess.run(orden, capture_output=True, text=True)
        segundos = time.perf_counter() - t0
        (salida / f"{nombre}.log").write_text(r.stdout + r.stderr)
        if r.returncode != 0:
            print(f"{nombre}: falla ({r.returncode})\n{r.stderr[-2000:]}")
            continue
        fila = resumir(out, segundos, nombre, verdad)
        with open(salida / "resumen.jsonl", "a") as f:
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
        print(json.dumps(fila, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
