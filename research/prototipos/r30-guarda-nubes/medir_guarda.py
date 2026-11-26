"""R30: `orilla_v2` y `orilla_v2_local` frente a la app de hoy, con el arnés de R29 (sus métricas y sus baterías).

Uso, desde backend/: `uv run python ../research/prototipos/r30-guarda-nubes/medir_guarda.py <bateria> <salida.jsonl>`
- `nuevas`: las escenas nubladas de después del incendio (`data/external/r30-guarda-nubes/casos/`), que nadie ha
  usado. Real = todo el quemado de EMSR900 (el incendio ya está apagado); sobra = a > 100 m de EMSR900.
- `sierra` y `r16`: lo ya visto, para comprobar que la guarda no rompe lo que funcionaba.
"""
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parent / "r29-revision-reglas")]
import evaluar as E  # noqa: E402  el arnés de R29 (este archivo no se llama evaluar.py para no taparlo)
import numpy as np  # noqa: E402
import reglas_local as L  # noqa: E402
import reglas_v2 as v2  # noqa: E402


def variantes(scene, dets):
    fire = dets["active_fire"].mask
    return {"f1": dets["burned_area"].mask,
            "v2": E.comun.cadena(scene, fire, **v2.ganchos_orilla_v2()),
            "v2l": E.comun.cadena(scene, fire, **L.ganchos_orilla_local())}


E.variantes = variantes  # sierra() y r16() de R29 buscan `variantes` al llamarla


def nuevas():
    base = E.REPO / "data/external/r30-guarda-nubes/casos"
    for escena in sorted(p for p in base.iterdir() if p.is_dir()):
        for caso in E.CASOS:
            carpeta = escena / caso
            if not (carpeta / "caso.json").exists():
                continue
            for escala in ((60.0 if "60m" in caso else 20.0), None):
                scene, dets = E.escena_de(carpeta, escala)
                var = variantes(scene, dets)
                T, crs, shp = E.r09_ref.case_grid(carpeta)
                pxha = abs(T.determinant) / 1e4
                nubes = v2.nubes(*(scene.bands[k] for k in ("B02", "B03", "B04", "B8A", "B12")), scene.valid)
                yield dict(bateria="nuevas", caso=escena.name, formato=caso, escala=escala or "sin",
                           nubes_pct=round(float(nubes.sum() / max(scene.valid.sum(), 1) * 100), 2),
                           variantes=E.medir(var, pxha, real=E._emsr900_real(T, crs, shp) & scene.valid,
                                             sobra=E.far_from_ems(T, str(crs), shp)))


if __name__ == "__main__":
    bateria, salida = sys.argv[1], Path(sys.argv[2])
    with salida.open("w") as fh:
        for fila in {"nuevas": nuevas, "sierra": E.sierra, "r16": E.r16}[bateria]():
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
            fh.flush()
            print(fila["caso"], fila["formato"], fila["escala"],
                  {k: round(v.get("perdida_pct", 0), 2) for k, v in fila["variantes"].items()}, flush=True)
