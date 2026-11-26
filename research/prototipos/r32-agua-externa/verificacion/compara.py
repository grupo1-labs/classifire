"""R32, verificación: compara mis cifras (resultados/caso__*.json, de verificar.py) con las filas del arnés
(reglas/resultados/*.jsonl) caso a caso, y escribe resultados/compara.md.

Uso (cualquier máquina, solo lee JSON):  python3 research/prototipos/r32-agua-externa/verificacion/compara.py
"""
import glob
import json
from pathlib import Path

AQUI = Path(__file__).resolve().parent
R32 = AQUI.parent
CLAVES = ("perdida_pct", "real_perdido_ha", "quitada_ha", "anadida_ha", "sobra_quitada_ha", "orilla_quitada_ha")


def filas_arnes():
    out = {}
    for f in sorted(glob.glob(str(R32 / "reglas/resultados/*.jsonl"))):
        if "referencia" in f or "donde" in f or "validacion" in f:
            continue
        for linea in open(f):
            try:
                r = json.loads(linea)
            except ValueError:
                continue
            if r.get("candidata") not in ("gsw_quitar", "osm_quitar"):
                continue
            esc = "sin" if r["escala"] in (None, "sin") else f"{float(r['escala']):g}"
            out[(r["bateria"], r["caso"], esc, r["candidata"][:3], r["modo"])] = r
    return out


def main():
    arn = filas_arnes()
    lineas = ["| caso | escala | regla | modo | " + " | ".join(CLAVES) + " | peor desplazada (arnés, N/S/E/O) | "
              "peor desplazada mía: cardinales / todas las direcciones (dirección) |",
              "|" + "---|" * (len(CLAVES) + 6)]
    for f in sorted(AQUI.glob("resultados/caso__*.json")):
        d = json.loads(f.read_text())
        for regla, fila in d["reglas"].items():
            for modo in ("sola", "sumada"):
                mia = fila[modo]
                a = arn.get((d["bateria"], d["caso"], d["escala"], regla, modo))
                celdas = []
                for k in CLAVES:
                    v = mia.get(k)
                    w = None if a is None else a.get(k)
                    celdas.append(f"{v} / {w}" if v is not None or w is not None else "—")
                pd = (a or {}).get("desplazado") or {}
                arn_d = f"{pd.get('peor_perdida_pct')} ({pd.get('peor')})" if pd else "—"
                des = (fila.get("desplazado") or {}).get("peor", {})
                mias = []
                for r in (20, 40):
                    c, t = des.get(f"{modo}@{r}_cardinales"), des.get(f"{modo}@{r}")
                    if t:
                        mias.append(f"{r} m: {c and c['perdida_pct']} / {t['perdida_pct']} ({t['ang']:g}°)")
                lineas.append(f"| {d['caso']} | {d['escala']} | {regla} | {modo} | " + " | ".join(celdas)
                              + f" | {arn_d} | {'; '.join(mias) or '—'} |")
    texto = ("# Mis cifras frente a las del arnés (mía / arnés)\n\n"
             "Ángulos: 0° = rejilla desplazada al norte, 90° = al este (el «E40» del arnés).\n\n" + "\n".join(lineas) + "\n")
    (AQUI / "resultados/compara.md").write_text(texto)
    print(texto)


if __name__ == "__main__":
    main()
