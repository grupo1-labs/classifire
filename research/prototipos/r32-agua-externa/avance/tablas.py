"""R32, avance: las tablas por par oficial de `../AVANCE.md`, leídas de sus archivos de origen (no mide nada).

- `../examen/avance-r32/<par>/medidas.json`, `queda.json` y `desplazado.json`: el examen de las reglas congeladas;
- `../verificacion-avance/resultados/oficial-par__<par>@<esc>.json`: la verificación (16 direcciones a 40 m en
  Ávila-Madrid con escala, y el peor a 56 m);
- `app-georref.json`: Ávila-Madrid con la georreferencia que da la app (`app_georref.py`).

Desde la raíz del repo: python3 research/prototipos/r32-agua-externa/avance/tablas.py
"""
import json
from pathlib import Path

R32 = Path(__file__).resolve().parents[1]
EX = R32 / "examen/avance-r32"
VE = R32 / "verificacion-avance/resultados"
PARES = {"madrid-avila": "Ávila-Madrid", "niebla-huelva": "Niebla", "la-mierla-guadalajara": "La Mierla"}
REGLAS = ("gsw_quitar", "osm_quitar")


def n(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def pct(x):
    return n(x, 3 if x < 0.1 else 2) + " %"


def peor(filas):
    k = max(filas, key=lambda k: filas[k]["perdida_pct"])
    return filas[k]["perdida_pct"], k


for par, nombre in PARES.items():
    m = json.loads((EX / par / "medidas.json").read_text())
    q = json.loads((EX / par / "queda.json").read_text())["total"]
    dz = json.loads((EX / par / "desplazado.json").read_text())["filas"]
    print(f"\n### {nombre} (escala del registro: {n(m['px_m'], 2)} m/px)\n")
    print("| Escala | Cadena | Pérdida (puerta ≤ 1 %) | Peor con la zona desplazada 40 m | Quita (ha) | Añade (ha) "
          "| Queda sobre el agua conocida (ha) | Queda orilla lejos de EMS (ha) |")
    print("|---|---|---|---|---|---|---|---|")
    for esc in ("sin", "reg"):
        ve = json.loads((VE / f"oficial-par__{par}@{esc}.json").read_text())["reglas"]
        agua, orilla = q[f"f1@{esc}"]
        print(f"| {esc} | F1 | | | | | {n(agua)} | {n(orilla)} |")
        for r in REGLAS:
            x = m["escalas"][esc][f"{r}@sola"]
            p, k = peor(dz[f"{esc}/{r}@sola"])
            k16, p16 = ve[r]["peor"]  # con escala en Ávila-Madrid, 16 direcciones; si no, N, S, E y O
            assert abs(p16 - p) < 0.002 or (par == "madrid-avila" and esc == "reg"), (par, esc, r, p, p16)
            peor_txt = f"{pct(max(p, p16))} ({k if p >= p16 else n(float(k16.split('@')[0])) + '°'})"
            agua, orilla = q[f"{r}@sola@{esc}"]
            print(f"| {esc} | F1 + {r.split('_')[0]} | {pct(x['perdida_pct'])} | {peor_txt} | {n(x['quitada_ha'])} "
                  f"| {n(x['anadida_ha'])} | {n(agua)} | {n(orilla)} |")
    if par == "madrid-avila":
        a = json.loads((Path(__file__).parent / "app-georref.json").read_text())
        f1 = a["f1"]
        print(f"| reg (app) | F1 | | | | | {n(f1['sobre_agua_conocida_ha'])} | {n(f1['orilla_lejos_ems_ha'])} |")
        for r in REGLAS:
            x = a[r]
            print(f"| reg (app) | F1 + {r.split('_')[0]} | {pct(x['perdida_pct'])} | — | {n(x['quitada_ha'])} "
                  f"| {n(x['anadida_ha'])} | {n(x['queda_sobre_agua_conocida_ha'])} | {n(x['queda_orilla_lejos_ems_ha'])} |")
    # sumada a orilla_estricta: la orilla lejos de EMS que queda
    s = {esc: [q[f"f1_oe@{esc}"][1]] + [q[f"{r}@sumada@{esc}"][1] for r in REGLAS] for esc in ("sin", "reg")}
    print(f"\nCon `orilla_estricta` (OE) delante, la orilla lejos de EMS que queda, sin escala / con escala: "
          f"F1 + OE {n(s['sin'][0])} / {n(s['reg'][0])} ha; + gsw {n(s['sin'][1])} / {n(s['reg'][1])}; "
          f"+ osm {n(s['sin'][2])} / {n(s['reg'][2])}.")
    a56 = {r: max(json.loads((VE / f"oficial-par__{par}@{e}.json").read_text())["reglas"][r]["peor_a_56m"]
                  for e in ("sin", "reg")) for r in REGLAS}
    print(f"A 56 m (40 + 40 en diagonal), el peor: gsw {pct(a56['gsw_quitar'])} y osm {pct(a56['osm_quitar'])}.")
    print(f"Las fuentes comunes cubrían el {n(m['cobertura']['comunes']['gsw_max_extent'][1] * 100)} % de la huella; "
          f"las del avance, el {n(m['cobertura']['avance']['gsw_max_extent'][1] * 100, 0)} %.")
