"""R33 verificación: la tabla de romper.py (resultados/romper-*.jsonl) en Markdown. Solo biblioteca estándar.

Uso: python3 research/prototipos/r33-vision-agua/verificacion/tabla_romper.py > research/prototipos/r33-vision-agua/verificacion/resultados/romper.md
"""
import glob
import json
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def celda(v):
    if not isinstance(v, dict):
        return "—"
    p = v.get("perdida_pct")
    marca = " **FALLA**" if p is not None and p > 1 else ""
    return f"{p} % ({v.get('real_perdido_ha')} ha); orilla {v.get('orilla_quitada_ha')}{marca}"


def main():
    print("| caso | perturbación | render supuesto | R (ha) | sam2-agua-oscura sola | sumada | orilla_estricta | clasif_trozo_estricto |")
    print("|---|---|---|---|---|---|---|---|")
    peor = {}
    for r in sorted(glob.glob(str(AQUI / "resultados/romper-*.jsonl"))):
        for x in open(r):
            f = json.loads(x)
            g = f["reglas"]
            print(f"| {f['caso']} @{f['escala']} | {f['perturbacion']} | {f['render_supuesto']} | {f['R_ha']} | "
                  f"{celda(g.get('sam2-agua-oscura/sola'))} | {celda(g.get('sam2-agua-oscura/sumada'))} | "
                  f"{celda(g.get('orilla_estricta'))} | {celda(g.get('clasif_trozo_estricto/sola'))} |")
            for k, v in g.items():
                if isinstance(v, dict) and v.get("perdida_pct") is not None:
                    if v["perdida_pct"] > peor.get(k, (-1,))[0]:
                        peor[k] = (v["perdida_pct"], f["caso"], f["perturbacion"])
    print()
    for k, v in peor.items():
        print(f"- peor de `{k}`: {v[0]} % ({v[1]}, {v[2]})")


if __name__ == "__main__":
    main()
