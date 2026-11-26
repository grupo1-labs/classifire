"""R31: `orilla_v2`, la guarda local de R30 y la estricta, con el arnés de R29.

Uso, desde backend/: `uv run python ../research/prototipos/r31-nubes-estrictas/medir_estricta.py <bateria> <salida.jsonl>`
- `nuevas`: las escenas nubladas del 20 y el 23 ago de 2026 (`data/external/r30-guarda-nubes/casos/`), que nadie ha
  usado. Real = todo el quemado de EMSR900; sobra = a > 100 m de EMSR900.
- `control`: el 16 jul (El Barraco intacto y cuánto se quita del Burguillo).
- `r16`: lo ya visto, como en R29.
"""
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parent / "r30-guarda-nubes"), str(AQUI.parent / "r29-revision-reglas")]
import evaluar as E  # noqa: E402  el arnés de R29
import numpy as np  # noqa: E402
import reglas_estrictas as S  # noqa: E402
import reglas_local as L  # noqa: E402
import reglas_v2 as v2  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402


def variantes(scene, dets):
    fire = dets["active_fire"].mask
    return {"f1": dets["burned_area"].mask,
            "v2": E.comun.cadena(scene, fire, **v2.ganchos_orilla_v2()),
            "v2l": E.comun.cadena(scene, fire, **L.ganchos_orilla_local()),
            "v2e": E.comun.cadena(scene, fire, **S.ganchos_orilla_estricta())}


E.variantes = variantes


def _nubes(scene):
    b = [scene.bands[k] for k in ("B02", "B03", "B04", "B8A", "B12")]
    n = max(int(scene.valid.sum()), 1)
    return (round(float(v2.nubes(*b, scene.valid).sum() / n * 100), 2),
            round(float(S.nubes_estrictas(*b, scene.valid, scene.filter_scale_m).sum() / n * 100), 2))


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
                f1_pct, estrictas_pct = _nubes(scene)
                yield dict(bateria="nuevas", caso=escena.name, formato=caso, escala=escala or "sin",
                           nubes_f1_pct=f1_pct, nubes_estrictas_pct=estrictas_pct,
                           variantes=E.medir(var, pxha, real=E._emsr900_real(T, crs, shp) & scene.valid,
                                             sobra=E.far_from_ems(T, str(crs), shp)))


def control():
    for entrada in ("png-lineal", "jpg", "60m"):
        carpeta = E.comun.carpeta("16jul", entrada)
        for escala in ((60.0 if entrada == "60m" else 20.0), None):
            scene, dets = E.escena_de(carpeta, escala)
            var = variantes(scene, dets)
            pxha = (60.0 if entrada == "60m" else 20.0) ** 2 / 1e4
            lab, _ = ndi.label(var["f1"], np.ones((3, 3)))
            ids = np.unique(lab[ndi.binary_dilation(dets["active_fire"].mask, iterations=3) & var["f1"]])
            f1_pct, estrictas_pct = _nubes(scene)
            yield dict(bateria="control", caso="16jul", formato=entrada, escala=escala or "sin",
                       nubes_f1_pct=f1_pct, nubes_estrictas_pct=estrictas_pct,
                       variantes=E.medir(var, pxha, real=np.isin(lab, ids[ids > 0])))


if __name__ == "__main__":
    bateria, salida = sys.argv[1], Path(sys.argv[2])
    with salida.open("w") as fh:
        for fila in {"nuevas": nuevas, "control": control, "r16": E.r16}[bateria]():
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
            fh.flush()
            v = fila["variantes"]
            print(fila["caso"], fila["formato"], fila["escala"], {k: (round(v[k]["ha"], 1), round(v[k].get("perdida_pct", 0), 2)) for k in v}, flush=True)
