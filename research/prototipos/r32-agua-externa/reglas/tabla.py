"""R32, reglas: las tablas de resultados/ (los jsonl de medir.py) en resultados/tablas.md.

Uso, desde backend/: uv run python ../research/prototipos/r32-agua-externa/reglas/tabla.py
Da la tabla de `arnes.py resumen` y, aparte: el formato oficial (oficial-10m) sin escala, y los 40 m de desplazamiento
(el máximo de la cadena y de la cota directa de medir.py en N40, S40, E40 y O40).
"""
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "arnes"))
import arnes  # noqa: E402

rutas = sorted(r for r in (AQUI / "resultados").glob("*.jsonl") if not r.name.startswith("validacion"))
filas = [json.loads(x) for r in rutas for x in r.read_text().splitlines() if x.strip()]
filas = [f for f in filas if "error" not in f]
out = [f"Filas: {len(filas)} de {', '.join(r.name for r in rutas)}.\n", arnes.resumen([str(r) for r in rutas]), ""]


def peor40(f):
    d = f.get("desplazado")
    if not d:
        return None
    v = [x for e, x in {**d.get("cota_directa_pct", {}), **d["perdida_pct"]}.items() if e.endswith("40")]
    return max(v) if v else None


grupos = {}
for f in filas:
    grupos.setdefault((f["candidata"], f["modo"]), []).append(f)
out += ["## Formato oficial sin escala (oficial-10m @sin) y 40 m de desplazamiento", "",
        "| candidata | modo | oficial-10m sin escala: casos > 1 % / con incendio | peor % | orilla quitada ha "
        "| 40 m: casos > 1 % / medidos (todas las baterías) | peor 40 m % (caso) |", "|---|---|---|---|---|---|---|"]
for (c, m), fs in sorted(grupos.items()):
    of = [f for f in fs if f["formato"] == "oficial-10m" and f["escala"] == "sin" and f.get("perdida_pct") is not None]
    p40 = [(peor40(f), f) for f in fs if peor40(f) is not None]
    peor = max(p40, key=lambda x: x[0], default=None)
    out.append(f"| {c} | {m} | {sum(f['perdida_pct'] > 1 for f in of)} / {len(of)} | "
               f"{max((f['perdida_pct'] for f in of), default=float('nan')):.2f} | "
               f"{sum(f['orilla_quitada_ha'] for f in of):.1f} | {sum(v > 1 for v, _ in p40)} / {len(p40)} | "
               + (f"{peor[0]:.2f} ({peor[1]['caso']} @{peor[1]['escala']})" if peor else "—") + " |")
sierra = [f for f in filas if f["bateria"] == "sierra"]
fechas = sorted({f["caso"].split("/")[0] for f in sierra})
out += ["", "## Sierra Oeste por fecha: orilla quitada, ha (suma de formatos y escalas; sola / sumada)", "",
        "| candidata | " + " | ".join(fechas) + " | casos |", "|---|" + "---|" * (len(fechas) + 1)]
for c in sorted({f["candidata"] for f in sierra}):
    celdas = []
    for d in fechas:
        v = {m: sum(f["orilla_quitada_ha"] for f in sierra if f["candidata"] == c and f["modo"] == m
                    and f["caso"].startswith(d + "/")) for m in ("sola", "sumada")}
        celdas.append(f"{v['sola']:.1f} / {v['sumada']:.1f}")
    n = len({(f["caso"], f["escala"]) for f in sierra if f["candidata"] == c})
    out.append(f"| {c} | " + " | ".join(celdas) + f" | {n} |")
(AQUI / "resultados/tablas.md").write_text("\n".join(out) + "\n")
print("\n".join(out))
