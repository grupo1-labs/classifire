"""R29: en qué casos salta la guarda de nubes de `orilla_v2` (Sierra Oeste, R16 y las trampas de R22). Donde salta,
`orilla_v2_nubes` deja la cadena como está; donde no, da lo mismo que `orilla_v2`. Uso, desde backend/:
`uv run python ../research/prototipos/r29-revision-reglas/nubes_por_caso.py <salida.jsonl>`."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluar as E  # noqa: E402
import reglas_v2 as v2  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402


def carpetas():
    for fecha in ("16jul", "24jul", "26jul", "29jul", "2ago", "8ago"):
        for entrada in ("png-lineal", "jpg", "60m"):
            yield "sierra", f"{fecha} {entrada}", E.comun.carpeta(fecha, entrada)
    import incendios as inc
    for f in inc.INCENDIOS:
        if not f["id"].startswith("sierra"):
            for dia in ("evento", "control"):
                for caso in E.CASOS:
                    yield "r16", f"{f['id']}:{dia} {caso}", inc.casos(f, dia) / caso
    base = E.REPO / "data/external/r22-trampas"
    for conjunto in ("casos", "casos-julio"):
        for sitio in sorted(p.name for p in (base / conjunto).iterdir() if p.is_dir()):
            for caso in E.CASOS:
                yield "r22", f"{sitio}:{conjunto} {caso}", base / conjunto / sitio / caso


with Path(sys.argv[1]).open("w") as fh:
    for bateria, nombre, carpeta in carpetas():
        if not (carpeta / "caso.json").exists():
            continue
        ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
        scene = load([InputFile(q.name, q.read_bytes()) for q in (carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}")], None)
        m = v2.nubes(*(scene.bands[k] for k in ("B02", "B03", "B04", "B8A", "B12")), scene.valid)
        fila = dict(bateria=bateria, caso=nombre, nubes_pct=round(float(m.sum() / max(scene.valid.sum(), 1) * 100), 4),
                    salta=v2.hay_nubes(scene.bands, scene.valid))
        fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
