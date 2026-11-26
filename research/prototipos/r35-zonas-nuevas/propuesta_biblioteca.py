"""Escribe la propuesta del camino A para `library.toml` y los comandos que bajan y preparan sus escenas.

Salidas en este directorio:
- `biblioteca-propuesta.toml`: una entrada por zona, con los campos de hoy (`name`, `zone`, `date`,
  `scene`) y tres nuevos que necesita la ampliación de la biblioteca: `fire_dates` (las fechas de sus incendios, para
  ordenar por la de la imagen), `bbox` y `resolution` (para que el aviso de `MissingScene` dé un comando que
  baje esa misma escena).
- `bajar-biblioteca.sh`: los comandos, uno por zona, con `descargar_escenas.py` sin cambios, y la
  preparación al final.

Las zonas que ya están en `library.toml` se marcan y no llevan comando.

Uso: python3 research/prototipos/r35-zonas-nuevas/propuesta_biblioteca.py
"""

import json
import re
import unicodedata
from pathlib import Path

PROTOTIPO = Path(__file__).resolve().parent
DATOS = PROTOTIPO.parents[2] / "data" / "external" / "r35"
YA_ESTAN = {  # zona de R35 → la entrada que ya la cubre
    "z24": "La Mierla 6 jul",
    "z41": "Niebla 5 ago",
    "z31": "Sierra Oeste 16 jul (main)",
    "z33": "Sierra Oeste 16 jul (main)",
}


def carpeta(lugar: str) -> str:
    """«Peñas de Riglos, Las (Huesca, ES)» → «las-penas-de-riglos-2026»."""
    nombre = lugar.split(" (")[0]
    partes = [p.strip() for p in nombre.split(",")]
    if len(partes) == 2 and partes[1] in {"La", "El", "Las", "Los"}:
        nombre = f"{partes[1]} {partes[0]}"
    else:
        nombre = partes[0]
    sin_tildes = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-") + "-2026"


def main() -> None:
    zonas = {z["zona"]: z for z in json.loads((DATOS / "candidatas.json").read_text(encoding="utf-8"))}
    toml = [
        "# Camino A de R35: una escena de antes del fuego, a 60 m, por cada zona de incendios de 2026 de España y",
        "# Portugal (EFFIS ≥ 500 ha y Copernicus EMS). Generado por research/prototipos/r35-zonas-nuevas/propuesta_biblioteca.py.",
        "# `fire_dates`, `bbox` y `resolution` son campos nuevos (ver research/teledeteccion/situar-zonas-nuevas.md §7).",
        "",
    ]
    comandos = ["#!/usr/bin/env bash", "# Baja y prepara la biblioteca del camino A de R35 (~1 h de descarga y 0,5 GB preparados).",
                "set -e", "cd \"$(git rev-parse --show-toplevel)\""]  # fmt: skip
    usadas: set[str] = set()
    for ref in json.loads((DATOS / "referencias.json").read_text(encoding="utf-8")):
        z = zonas[ref["zona"]]
        r = ref["referencia"]
        primero = z["incendios"][0]
        nombre_carpeta = carpeta(primero["lugar"])
        while nombre_carpeta in usadas:
            nombre_carpeta = nombre_carpeta.replace("-2026", "-b-2026")
        usadas.add(nombre_carpeta)
        sat = r["satelite"].replace("sentinel-", "S").upper()
        lugar = primero["lugar"].split(" (")[0]
        dia = r["fecha"]
        nombre = f"{lugar} {int(dia[8:])} {['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'][int(dia[5:7]) - 1]}"
        fechas = ", ".join(f'"{f["fecha"]}"' for f in z["incendios"])
        o, s, e, n = z["caja"]
        incendios = "; ".join(f"{f['lugar']} {f['fecha'][5:]}{' ' + f['ems'] if f['ems'] else ''}" for f in z["incendios"])
        if ref["zona"] in YA_ESTAN:
            toml.append(f"# {ref['zona']}: {incendios}. Ya la cubre {YA_ESTAN[ref['zona']]}.")
            toml.append("")
            continue
        toml += [
            f"# {ref['zona']}: {incendios}",
            "[[scene]]",
            f'name = "{nombre}"',
            f'zone = "{nombre_carpeta.removesuffix("-2026")}"',
            f'date = "{dia}"',
            f'scene = "{nombre_carpeta}/{dia}_{sat}"  # antes del fuego; nubes {r["nubes"]} %, cobertura {r["cobertura"]:.0%}',
            f"fire_dates = [{fechas}]",
            f"bbox = [{o}, {s}, {e}, {n}]",
            "resolution = 60",
            "",
        ]
        comandos.append(f"uv run scripts/descargar_escenas.py data/external/sentinel2/{nombre_carpeta} {dia} "
                        f"--bbox {o} {s} {e} {n} --resolucion 60  # {ref['zona']}, {r['satelite']}")  # fmt: skip
    comandos.append("cd backend && uv run wildfire library prepare")
    (PROTOTIPO / "biblioteca-propuesta.toml").write_text("\n".join(toml), encoding="utf-8")
    (PROTOTIPO / "bajar-biblioteca.sh").write_text("\n".join(comandos) + "\n", encoding="utf-8")
    print(sum(1 for t in toml if t == "[[scene]]"), "entradas nuevas;", len(comandos) - 5, "comandos")


if __name__ == "__main__":
    main()
