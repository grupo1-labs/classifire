"""Experimento de R16: `trozos_lejos_de_probable` con distintas distancias (250, 500, 1000 y 2000 m), en los tres
incendios donde la histéresis pura pierde más quemado (Trancoso y Castellón) o más quita (Huelva). Imprime, por
fila, lo quitado (ha) y el quemado de EMS perdido (%).

Uso, desde backend/: uv run python ../research/prototipos/r16-generalizacion/experimento_distancia.py trancoso-2025 castellon-2026 huelva-2026
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import medir  # noqa: E402
import reglas  # noqa: E402
from incendios import INCENDIOS  # noqa: E402

DISTANCIAS_M = (250, 500, 1000, 2000)


def regla(lejos_m):
    def quitar(scene, d):
        b = d["burned_area"]
        return {"burned_area": reglas.trozos_lejos_de_probable(b.mask, b.level, scene.filter_scale_m, lejos_m)}
    return quitar


def main(ids):
    variantes = [(f"{m} m", regla(m)) for m in DISTANCIAS_M]
    for f in (x for x in INCENDIOS if x["id"] in ids):
        for caso, escala in (("png-lineal", None), ("png-lineal", 20.0)):
            control = {}
            for dia in ("control", "evento"):
                fila, burned = medir.medir(f, dia, caso, escala, variantes, False, control)
                control[(f["id"], caso, escala)] = burned
                print(f["id"], caso, escala, dia,
                      {k: (v["quitado_ha"], v.get("ems_perdido_pct")) for k, v in fila["reglas"].items()}, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
