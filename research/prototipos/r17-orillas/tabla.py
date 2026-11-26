"""Tablas del entregable desde resultados_muestra.json y resultados_fuera.json: por regla y entrada, lo que
quita de falso positivo (lejos de EMS, y junto al agua en la zona gris) y lo que pierde de quemado real, con el
peor caso fuera de muestra frente al criterio del 1 %."""
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
M = json.loads((AQUI / "resultados_muestra.json").read_text())
F = json.loads((AQUI / "resultados_fuera.json").read_text())
for d, grupo in ((M, "muestra"), (F, "fuera")):
    for extra in sorted(AQUI.glob(f"resultados_{grupo}_*.json")):  # reglas añadidas después, en otro archivo
        for f, ents in json.loads(extra.read_text()).items():
            for e, r in ents.items():
                d.setdefault(f, {}).setdefault(e, {}).update({k: v for k, v in r.items() if k != "base"})
ENTRADAS = ("png-lineal", "cb-por-defecto", "jpg", "60m")


def reglas():
    return sorted({k for d in (M, F) for fecha in d.values() for ent in fecha.values() for k in ent} - {"base"})


def fila(regla, ent):
    def suma(d, k):
        return sum(d[f][ent][regla][k] for f in d if ent in d[f] and regla in d[f][ent])

    def peor(d):
        xs = [(d[f][ent][regla]["real_perdido_pct"], f) for f in d if ent in d[f] and regla in d[f][ent]]
        return max(xs) if xs else (float("nan"), "—")

    pm, fm = peor(M), peor(F)
    return (f"| {regla} | {ent} | {suma(M, 'fp_quitado_ha'):.1f} | {suma(M, 'gris_agua_quitado_ha'):.1f} | "
            f"{suma(M, 'real_perdido_ha'):.1f} | {pm[0]:.2f} | {suma(F, 'fp_quitado_ha'):.1f} | "
            f"{suma(F, 'gris_agua_quitado_ha'):.1f} | {suma(F, 'real_perdido_ha'):.1f} | {fm[0]:.2f} ({fm[1]}) | "
            f"{'sí' if fm[0] <= 1 else 'no'} |")


cab = ("| Regla | Entrada | Muestra: FP lejos de EMS quitado ha | Muestra: orilla gris quitada ha | Muestra: real "
       "perdido ha | Muestra: peor % | Fuera: FP quitado ha | Fuera: orilla gris quitada ha | Fuera: real perdido ha "
       "| Fuera: peor % (fecha) | ≤ 1 % |\n|" + " --- |" * 11)
sel = sys.argv[1:] or reglas()
print(cab)
for r in sel:
    for e in ENTRADAS:
        try:
            print(fila(r, e))
        except KeyError:
            pass
print("\nLínea base (cadena de F1 de hoy):\n\n| Fecha | Entrada | Quemado ha | Real ha | FP lejos de EMS ha | "
      "de ello junto al agua | Gris ha | de ello junto al agua | s |\n|" + " --- |" * 9)
for d in (M, F):
    for f, ents in d.items():
        for e, r in ents.items():
            b = r["base"]
            print(f"| {f} | {e} | {b['quemado_ha']:.0f} | {b['real_ha']:.0f} | {b['fp_ha']:.1f} | {b['fp_agua_ha']:.1f} | "
                  f"{b.get('gris_ha', 0):.0f} | {b.get('gris_agua_ha', 0):.1f} | {b.get('s', 0)} |")


def resumen():
    """Por regla, sumado en las 4 entradas: orilla falsa quitada (FP lejos de EMS + gris junto al agua), real
    perdido y el peor % por fecha y entrada, en muestra y fuera."""
    print("\n| Regla | Muestra: orilla falsa quitada ha | Muestra: real perdido ha | Muestra: peor % | "
          "Fuera: orilla falsa quitada ha | Fuera: otro FP quitado ha | Fuera: real perdido ha | Fuera: peor % (caso) "
          "| Casos medidos |\n|" + " --- |" * 9)
    filas = []
    for r in reglas():
        out, n = [], 0
        for d in (M, F):
            fa = sum(x[r]["fp_agua_quitado_ha"] + x[r]["gris_agua_quitado_ha"] for f in d.values() for x in f.values() if r in x)
            otro = sum(x[r]["fp_quitado_ha"] - x[r]["fp_agua_quitado_ha"] + x[r]["gris_quitado_ha"] - x[r]["gris_agua_quitado_ha"]
                       for f in d.values() for x in f.values() if r in x)
            rp = sum(x[r]["real_perdido_ha"] for f in d.values() for x in f.values() if r in x)
            pe = max(((x[r]["real_perdido_pct"], f"{fe} {e}") for fe, f in d.items() for e, x in f.items() if r in x),
                     default=(float("nan"), "—"))
            n += sum(1 for f in d.values() for x in f.values() if r in x)
            out.append((fa, otro, rp, pe))
        filas.append((out[1][0], r, out, n))
    for _, r, ((ma, _mo, mr, mp), (fa, fo, fr, fp_)), n in sorted(filas, reverse=True):
        print(f"| {r} | {ma:.1f} | {mr:.1f} | {mp[0]:.2f} | {fa:.1f} | {fo:.1f} | {fr:.1f} | {fp_[0]:.2f} ({fp_[1]}) | {n} |")


resumen()
