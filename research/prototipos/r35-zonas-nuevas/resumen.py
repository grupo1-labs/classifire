"""Las tablas del entregable a partir de `resultados.csv`, `nula.csv` y `criba_rangos.csv`.

Uso: python3 research/prototipos/r35-zonas-nuevas/resumen.py
"""

import csv
from collections import Counter
from pathlib import Path

PROTOTIPO = Path(__file__).resolve().parent
PUERTA_M, ACIERTO_M, ACIERTO_ESCALA_PCT = 2000, 100, 2.0


def leer(nombre: str) -> list[dict]:
    ruta = PROTOTIPO / nombre
    return list(csv.DictReader(ruta.open(encoding="utf-8"))) if ruta.exists() else []


def estrategias(filas: list[dict]) -> None:
    print("| Estrategia | Zonas equivocadas (puerta) | Acierto (≤ 100 m y ≤ 2 %) | Sin incendio rechazadas | "
          "Intentos medios | Registro máx. (s) | Registro + carga máx. (s) |")
    print("|---|---|---|---|---|---|---|")
    for e in dict.fromkeys(f["estrategia"] for f in filas):
        fs = [f for f in filas if f["estrategia"] == e]
        pos = [f for f in fs if f["tipo"] == "incendio"]
        neg = [f for f in fs if f["tipo"] == "sin_incendio"]
        aceptadas = [f for f in fs if f["aceptada"] == "True"]
        mal = [f for f in aceptadas if f["tipo"] == "sin_incendio" or float(f["error_centro_m"]) > PUERTA_M]
        acierto = [f for f in pos if f["aceptada"] == "True" and float(f["error_centro_m"]) <= ACIERTO_M
                   and abs(float(f["error_escala_pct"])) <= ACIERTO_ESCALA_PCT]  # fmt: skip
        registro = max(float(f["segundos_registro"]) for f in fs)
        total = max(float(f["segundos_registro"]) + float(f["segundos_carga"]) for f in fs)
        intentos = sum(int(f["intentos"]) for f in fs) / len(fs)
        print(f"| `{e}` | {len(mal)} | {len(acierto)}/{len(pos)} | {sum(f['aceptada'] == 'False' for f in neg)}/{len(neg)} "
              f"| {intentos:.1f} | {registro:.1f} | {total:.1f} |")  # fmt: skip
    print()
    for e in dict.fromkeys(f["estrategia"] for f in filas):
        fallos = [f for f in filas if f["estrategia"] == e and f["tipo"] == "incendio" and f["aceptada"] == "False"]
        if fallos:
            print(f"- `{e}` no sitúa: " + ", ".join(f"{f['id']} (nubes {float(f['nubes_scl']):.0%}, "
                                                  f"rango por fecha {f['rango_fecha']}, en la criba {f['rango_criba']})"
                                                  for f in fallos))  # fmt: skip
    errores = [float(f["error_centro_m"]) for f in filas if f["aceptada"] == "True" and f["tipo"] == "incendio"]
    escalas = [abs(float(f["error_escala_pct"])) for f in filas if f["aceptada"] == "True" and f["tipo"] == "incendio"]
    if errores:
        errores.sort()
        print(f"- Error del centro de lo situado: mediana {errores[len(errores) // 2]:.1f} m, máximo {max(errores):.1f} m; "
              f"de la escala, máximo {max(escalas):.3f} %")  # fmt: skip


def nula(filas: list[dict]) -> None:
    malas = [f for f in filas if float(f["solape"]) == 0]
    print(f"\nIntentos contra zonas que no tocan el encuadre (≥ 10 inliers o con solape en nula.csv): {len(malas)}")
    for umbral in (10, 15, 20, 25):
        ns = [f for f in malas if int(f["inliers"]) >= umbral]
        print(f"- ≥ {umbral} inliers: {len(ns)}; plausibles: {sum(f['plausible'] == 'True' for f in ns)}; "
              f"escalas: {sorted(float(f['escala_m']) for f in ns if f['escala_m'])[:8]}")  # fmt: skip
    buenas = [f for f in filas if float(f["solape"]) >= 0.5 and f["tipo"] == "incendio"]
    if buenas:
        print(f"- Zonas que cubren ≥ 50 % del encuadre: {len(buenas)} intentos, inliers mínimo "
              f"{min(int(f['inliers']) for f in buenas)}, mediana {sorted(int(f['inliers']) for f in buenas)[len(buenas) // 2]}")  # fmt: skip


def rangos(filas: list[dict]) -> None:
    if not filas:
        return
    columnas = [c for c in filas[0] if c.startswith("rango_")]
    print("\n| Orden | Puesto de la primera zona buena: 1 | 2–3 | 4–5 | 6–8 | > 8 | ninguna |")
    print("|---|---|---|---|---|---|---|")
    for c in columnas:
        cuenta = Counter()
        for f in filas:
            r = f[c]
            r = int(r) if r not in ("", "None") else None
            cuenta["ninguna" if r is None else "1" if r == 1 else "2–3" if r <= 3 else "4–5" if r <= 5
                   else "6–8" if r <= 8 else "> 8"] += 1  # fmt: skip
        print(f"| `{c}` | " + " | ".join(str(cuenta[k]) for k in ("1", "2–3", "4–5", "6–8", "> 8", "ninguna")) + " |")
    segundos = [c for c in filas[0] if c.startswith("seg_")]
    for c in segundos:
        valores = [float(f[c]) for f in filas]
        print(f"- {c}: mediana {sorted(valores)[len(valores) // 2]:.2f} s, máximo {max(valores):.2f} s")


if __name__ == "__main__":
    estrategias(leer("resultados.csv"))
    nula(leer("nula.csv"))
    rangos(leer("criba_rangos.csv"))
