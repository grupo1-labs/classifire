"""R28: las tablas del entregable a partir de `medir_fuego.json` y `medir_brillante.json`.

Uso: python3 tablas.py [carpeta con los JSON] > tablas.md
Escribe además `resultados/resumen.json` (lo pequeño que va al repo).
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CARPETA = Path(sys.argv[1]) if len(sys.argv) > 1 else AQUI.parents[2] / "data/external/r28-fuego"


def cargar():
    filas = []
    for n in ("medir_fuego.json", "medir_brillante.json", "medir_humo_r16.json", "medir_humo_r22.json",
              "medir_escena_r16.json", "medir_escena_r22.json"):
        p = CARPETA / n
        if p.exists():
            filas += json.loads(p.read_text())
    return filas


def md(cab, filas):
    out = ["| " + " | ".join(cab) + " |", "|" + " --- |" * len(cab)]
    out += ["| " + " | ".join(str(x) for x in f) + " |" for f in filas]
    return "\n".join(out)


def main():
    filas = cargar()
    resumen = {}
    # 1. Llamas halladas por incendio, caso y variante (sin escala: el camino del jueves).
    idx = {(f["grupo"], f["sitio"], f["dia"], f["caso"], f["escala"], f["variante"]): f for f in filas}
    sitios = list(dict.fromkeys(f["sitio"] for f in filas if f["grupo"] in ("r16", "so")))
    columnas = [("png-lineal", v) for v in ("base", "lin15", "lin20", "lin25", "lin20h", "lin25h", "lin20e", "lin25e")]
    columnas += [("jpg", v) for v in ("base", "lin20h", "lin20e")]
    columnas += [(c, v) for c in ("cb-por-defecto", "cb-por-defecto-jpg", "cb-por-defecto-60m", "bandas")
                 for v in ("base", "u20", "u20h", "u20e")]
    for escala_txt, esc in (("sin escala", None), ("con la escala real", "real")):
        print(f"\n### Llamas de EMS halladas a 40 m / fuego lejos de EMS en px (control en px), {escala_txt}\n")
        tabla, tot = [], defaultdict(lambda: [0, 0, 0, 0])
        for s in sitios:
            fila = [s]
            for caso, v in columnas:
                e = None if esc is None else (60.0 if "60m" in caso else 20.0)
                if caso == "bandas":  # las bandas solo se miden con su escala
                    e = 20.0
                ev = idx.get(("r16" if not s.startswith("sierra") else "so", s, "evento", caso, e, v))
                ct = idx.get(("r16" if not s.startswith("sierra") else "so", s, "control", caso, e, v))
                if ev is None:
                    fila.append("—")
                    continue
                fila.append(f"{ev.get('halladas') if ev.get('halladas') is not None else '—'}/{ev.get('llamas') or 0}"
                            f" · {ev['lejos_px']} ({ct['lejos_px'] if ct else '—'})")
                if not s.startswith("sierra"):
                    t = tot[(caso, v)]
                    t[0] += ev.get("halladas") or 0
                    t[1] += ev.get("llamas") or 0
                    t[2] += ev["lejos_px"]
                    t[3] += ct["lejos_px"] if ct else 0
            tabla.append(fila)
        tabla.append(["**fuera de Sierra Oeste**"] + [f"**{t[0]}/{t[1]} · {t[2]} ({t[3]})**" if (t := tot.get(k)) else "—"
                                                      for k in columnas])
        resumen[escala_txt] = {f"{c}|{v}": tot[(c, v)] for c, v in columnas if (c, v) in tot}
        print(md(["incendio"] + [f"{c} {v}" for c, v in columnas], tabla))
    # 2. Trampas de R22: fuego total por sitio, caso y variante (sin escala).
    print("\n### Trampas de R22: px de fuego (trozos), sin escala; julio + agosto\n")
    t22 = defaultdict(lambda: [0, 0])
    por_sitio = defaultdict(dict)
    hay = defaultdict(set)  # las (caso, variante) medidas en cada sitio: lo que falta no es 0
    for f in filas:
        if f["grupo"] != "r22" or (f["escala"] is not None and f["caso"] != "bandas"):
            continue
        k = (f["caso"], f["variante"])
        hay[f"{f['sitio']} {f['dia']}"].add(k)
        t22[k][0] += f["fuego_px"]
        t22[k][1] += f["trozos"]
        if f["fuego_px"]:
            por_sitio[f"{f['sitio']} {f['dia']}"][k] = f"{f['fuego_px']} ({f['trozos']})"
    cols = [k for k in columnas if k in t22]
    print(md(["sitio"] + [f"{c} {v}" for c, v in cols],
             [[s] + [d.get(k, "0" if k in hay[s] else "—") for k in cols] for s, d in sorted(por_sitio.items())]
             + [["**total**"] + [f"**{t22[k][0]} ({t22[k][1]})**" for k in cols]]))
    resumen["trampas_r22"] = {f"{c}|{v}": t22[(c, v)] for c, v in cols}
    # 3. El tiempo del detector de fuego.
    segs = [f["seg_fuego"] for f in filas]
    print(f"\nTiempo del detector de fuego: mediana {sorted(segs)[len(segs) // 2]:.3f} s, máximo {max(segs):.3f} s")
    (AQUI / "resultados/resumen.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
