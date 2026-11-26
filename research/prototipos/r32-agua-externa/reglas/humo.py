"""R32, reglas: compara la peor pérdida desplazada exacta (arnes.medir_caso, los 8 desplazamientos con la cadena) con
la de medir.py --desplazar-peor 2 (cota directa en los 8 y la cadena en los 2 peores), caso a caso.

Uso, desde backend/:
  uv run python -u ../research/prototipos/r32-agua-externa/reglas/humo.py <bateria> <id del caso> [más ids...] \
      [--solo gsw_quitar ...] [--salida x.jsonl]
"""
import argparse
import json
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parent / "arnes")]
import arnes  # noqa: E402
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("reglas_medir", AQUI / "medir.py")  # hay otros medir.py en sys.path
medir = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(medir)

a = argparse.ArgumentParser()
a.add_argument("bateria")
a.add_argument("ids", nargs="+")
a.add_argument("--solo", action="append", default=["gsw_quitar", "s2_quitar", "vaso_quitar"])
a.add_argument("--salida")
x = a.parse_args()
solo = x.solo[3:] or x.solo  # --solo sustituye a las tres por defecto
cands = {k: v for k, v in arnes.cargar_candidatas(str(AQUI / "candidatas.py")).items() if k in solo}
medir.K_PEOR = 2
salida = open(x.salida, "a") if x.salida else None
for s in [s for s in arnes.casos_de(x.bateria) if s["id"] in x.ids]:
    t = time.time()
    exacto = arnes.medir_caso(s, cands)
    t1 = time.time()
    rapido = medir.medir_caso(s, cands)
    t2 = time.time()
    print(f"{s['id']} @{s['escala'] or 'sin'}: exacto {t1 - t:.1f} s, rápido {t2 - t1:.1f} s", flush=True)
    for e, r in zip(exacto, rapido):
        if "desplazado" not in e:
            continue
        de, dr = e["desplazado"], r["desplazado"]
        fila = dict(caso=s["id"], escala=s["escala"] or "sin", candidata=e["candidata"], modo=e["modo"],
                    exacto=de["peor_perdida_pct"], exacto_peor=de["peor"], rapido=dr["peor_perdida_pct"],
                    rapido_peor=dr["peor"], cota=dr.get("cota_directa_pct"), exacto_todos=de["perdida_pct"])
        print(f"  {fila['candidata']} {fila['modo']}: exacto {fila['exacto']} ({fila['exacto_peor']}) · "
              f"rápido {fila['rapido']} ({fila['rapido_peor']})", flush=True)
        if salida:
            salida.write(json.dumps(fila) + "\n")
