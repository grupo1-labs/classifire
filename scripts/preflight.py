# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Chequeo previo: si este portátil tiene todo para la demo sin red, en verde o en rojo, y cada rojo
con el comando que lo arregla. Mide también el tiempo del análisis y los FPS de cada diapositiva
en este portátil.

Uso (desde la raíz del repo):
    make preflight                             # todo: las comprobaciones, el tiempo y los FPS (unos 3 min)
    uv run scripts/preflight.py --sin-medir    # solo las comprobaciones (unos segundos)
    uv run --no-project --with pytest pytest -q scripts/test_preflight.py  # sus pruebas

Lo que aún no existe sale como aviso (!), no en rojo. El informe, en Markdown, se guarda fuera de git (en la
carpeta temporal). Sale con 1 si hay algo en rojo.
"""

import argparse
import hashlib
import json
import os
import platform
import re
import shlex
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OK, RED, WARN = "✓", "✗", "!"
COLORS = {OK: "32", RED: "31", WARN: "33"}
WIDTH = 31  # el ancho de la columna «qué»
# La app que se congela: el análisis y la web. Los resultados precalculados y la presentación siguen
# entrando en main tras la congelación.
APP = ("backend", "frontend", ":(exclude)frontend/public/results")
PULL = "git pull --rebase --autostash origin main"
BUDGET_S = 10  # el resultado básico, en menos de 10 s (ADR 0007)
RUNS = 3
# Sin par oficial, el tiempo se mide con el caso del 24 jul a tamaño real (3864 × 2564) y su escala, los del primero
# de `PREPARED_CASES` en wildfire.cli.
CASE = "data/external/casos/sierra-oeste-2026-07-24/png-lineal"
SCALE_M = 20
STAGES = {"read": "lectura", "scene": "escena", "detectors": "detectores", "measures": "medidas", "write": "escritura"}
MIN_FPS = 30  # como en pitch/scripts/fps.mjs
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".jp2")
# Los pares oficiales, como los lee el precálculo (`official_cases` de wildfire.cli) y en su orden: el primero es el
# principal. De cada uno, su `slug`, sus dos imágenes, sus opciones (las del índice) y dos huellas con esas opciones:
# `id`, la que le dan `wildfire analyze` y `make precompute` (`files_id` de wildfire.pipeline), y `form_id`, la que
# le calcula el plan B de la web para encontrarlo (`analysis_id`). Son la misma salvo con bandas en bruto, porque la
# web siempre calcula la huella de un par.
READ_OFFICIAL_PAIRS = """
import json, sys
from pathlib import Path
from wildfire.cli import index_options, official_cases
from wildfire.inputs import InputFile, UnsupportedInput
from wildfire.pipeline import analysis_id, files_id
pairs = []
try:
    for case in official_cases(Path(sys.argv[1])):
        tc, swir = case.folder / case.true_color, case.folder / case.swir
        a, b = tc.read_bytes(), swir.read_bytes()
        form_id = analysis_id(a, b, case.scale_m, case.options)
        try:
            stored_id = files_id([InputFile(tc.name, a), InputFile(swir.name, b)], case.scale_m, case.options)
        except UnsupportedInput:  # el backend no sabe cargarlos: lo dicen `make precompute` y la fila del tiempo
            stored_id = form_id
        pairs.append({"slug": case.slug, "id": stored_id, "form_id": form_id, "true_color": str(tc),
                      "swir": str(swir), "options": index_options(case)})
except FileNotFoundError as e:
    sys.exit(f"falta {Path(e.filename).name}")
except UnsupportedInput as e:  # la línea de `make precompute` con el par, la clave y lo que se esperaba
    sys.exit(str(e))
print(json.dumps(pairs))
"""
OFFICIAL_FIX = "revisa `data/reto/par-oficial.json` y sus imágenes (`data/reto/LEEME.md`)"


@dataclass
class Row:
    """Una línea de la tabla: el estado (OK, RED o WARN), qué se comprueba, qué ha salido y, en rojo, cómo se
    arregla, con los comandos entre comillas invertidas (el informe es Markdown; la terminal las quita)."""

    status: str
    name: str
    detail: str
    fix: str = ""


def run(cmd, cwd, timeout=120):
    """(código, salida, error) de un comando. Sin el VIRTUAL_ENV de `uv run`, que no es el del backend, y sin
    que git pida contraseñas."""
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"} | {"GIT_TERMINAL_PROMPT": "0"}
    try:
        res = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return 127, "", f"no encuentro {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"{cmd[0]} no ha terminado en {timeout} s"
    return res.returncode, res.stdout, res.stderr


def plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


def commit_rows(root):
    """1. El commit: cuál es, si hay cambios sin subir, si va por detrás de origin/main y, tras la congelación,
    si la app es la de la última etiqueta final-N. Fuera de main solo pide volver a main: los arreglos de lo demás
    (subir a main, poner la etiqueta) meterían en la final lo que no ha pasado la congelación."""
    _, head, _ = run(["git", "log", "-1", "--format=%h «%s»"], root)
    _, status, _ = run(["git", "status", "--porcelain"], root)
    if changed := len(status.splitlines()):
        files = plural(changed, "archivo cambiado", "archivos cambiados")
        yield Row(RED, "Commit", f"{head.strip()}, con {files} sin commit",
                  "`git status`: súbelos (commit y push) o apártalos con `git stash push -u`")
    else:
        yield Row(OK, "Commit", head.strip())
    branch = run(["git", "branch", "--show-current"], root)[1].strip()
    if branch != "main":
        yield Row(RED, "Rama", f"{branch or 'ninguna'}: la final va en main", f"`git switch main && {PULL}`")
        return

    # Sin red, la comparación es con el último origin/main que se bajó.
    offline = run(["git", "fetch", "--quiet", "--tags", "origin"], root, timeout=30)[0] != 0
    code, counts, _ = run(["git", "rev-list", "--left-right", "--count", "HEAD...origin/main"], root)
    if code != 0:
        yield Row(RED, "origin/main", "no hay origin/main", "`git fetch origin`")
    else:
        ahead, behind = map(int, counts.split())
        if behind and ahead:
            detail = f"{plural(behind, 'commit', 'commits')} por detrás y {ahead} sin subir"
        elif behind or ahead:
            detail = f"{plural(behind or ahead, 'commit', 'commits')} {'por detrás' if behind else 'sin subir'}"
        else:
            detail = "al día"
        if offline:
            detail += " (sin red: con el último origin/main que se bajó)"
        fix = f"`{PULL} && git push origin HEAD:main`" if ahead else f"`{PULL}`" if behind else ""
        yield Row(RED if fix else WARN if offline else OK, "origin/main", detail, fix)

    _, tags, _ = run(["git", "tag", "--list", "final-*"], root)
    numbers = sorted(int(n) for t in tags.split() if (n := t.removeprefix("final-")).isdigit())
    if not numbers:
        yield Row(WARN, "Congelación", "aún no hay etiqueta final-N: se pone al congelar la app")
        return
    tag, next_tag = f"final-{numbers[-1]}", f"final-{numbers[-1] + 1}"
    if run(["git", "merge-base", "--is-ancestor", tag, "HEAD"], root)[0] != 0:
        yield Row(RED, "Congelación", f"este commit no tiene {tag}", f"`{PULL}`")
        return
    _, app_changes, _ = run(["git", "diff", "--name-only", tag, "HEAD", "--", *APP], root)
    if n := len(app_changes.splitlines()):
        yield Row(RED, "Congelación",
                  f"la app ha cambiado desde {tag}: {plural(n, 'archivo', 'archivos')} de backend/ o frontend/",
                  "con lo demás en verde: "
                  f"`git tag {next_tag} && git push origin {next_tag}`, y otra vez `make preflight`")
    else:
        yield Row(OK, "Congelación", f"la app es la de {tag}")


def dependency_rows(root):
    """2. Las dependencias del backend (con uv.lock), la web y la presentación (con su package.json)."""
    code, _, _ = run(["uv", "sync", "--check", "--locked", "--offline"], root / "backend")
    yield (Row(OK, "Dependencias del backend", "al día con uv.lock") if code == 0 else
           Row(RED, "Dependencias del backend", "no están al día con uv.lock", "`cd backend && uv sync --locked`"))
    for folder, name in (("frontend", "Dependencias de la web"), ("pitch", "Dependencias de la presentación")):
        code, _, err = run(["npm", "ls", "--depth=0", "--logs-max=0"], root / folder)
        # npm dice qué falla en una línea como «npm error missing: three@^0.186.0, required by pitch@0.0.0».
        problems = [line.removeprefix("npm error ") for line in err.splitlines()
                    if any(word in line for word in ("missing:", "invalid:", "extraneous:"))]
        yield (Row(OK, name, "al día con package.json") if code == 0 else
               Row(RED, name, problems[0] if problems else "no están instaladas", f"`cd {folder} && npm ci`"))


def newest(paths):
    """El archivo más reciente de esas rutas (las carpetas, enteras), o None."""
    files = [f for p in paths if p.exists() for f in ([p] if p.is_file() else p.rglob("*")) if f.is_file()]
    return max(files, key=lambda f: f.stat().st_mtime, default=None)


def build_rows(root):
    """3. La web y la presentación compiladas, y después de su último cambio. La presentación lee además los
    resultados precalculados de la web (alias `@results`), el QR (`@docs`) y la línea base del escenario 1, de donde
    sale el porcentaje de resultados (`@baselines`): si cambian, hay que recompilarla."""
    pitch_extra = ("frontend/public/results", "docs/qr-classifire.svg", "backend/tests/baselines/f1.json")
    for folder, name, extra in (("frontend", "Web compilada", ()), ("pitch", "Presentación compilada", pitch_extra)):
        index, fix = root / folder / "dist" / "index.html", f"`cd {folder} && npm run build`"
        sources = [root / folder / s for s in ("src", "public", "index.html", "package-lock.json", "vite.config.ts")]
        latest = newest(sources + [root / p for p in extra])
        if not index.exists():
            yield Row(RED, name, "no está compilada", fix)
        elif latest and latest.stat().st_mtime > index.stat().st_mtime:
            yield Row(RED, name, f"es anterior a {latest.relative_to(root)}", fix)
        else:
            yield Row(OK, name, f"compilada el {datetime.fromtimestamp(index.stat().st_mtime):%d/%m a las %H:%M}")


def data_rows(root):
    """4. Los datos de la demo, fuera de git: el fondo de mapa sin conexión, el relieve de la vista 3D y la
    biblioteca de referencia. Si falta uno y la app aún no tiene la pieza que lo usa, es un aviso."""
    basemap = root / "data/external/fondo/pnoa.pmtiles"
    web = json.loads((root / "frontend/package.json").read_text(encoding="utf-8"))
    if basemap.exists():
        yield Row(OK, "Fondo de mapa", f"{basemap.relative_to(root)}, {basemap.stat().st_size / 1e6:.0f} MB")
    elif "pmtiles" in web.get("dependencies", {}):  # la web lo lee con el paquete pmtiles
        yield Row(RED, "Fondo de mapa", f"falta {basemap.relative_to(root)} (bajarlo pide red, ~21 min)",
                  "`uv run scripts/descargar_fondo.py`")
    else:
        yield Row(WARN, "Fondo de mapa", "falta, pero la app aún no lo usa")

    relief = root / "data/external/relieve/relieve.pmtiles"
    if relief.exists():
        yield Row(OK, "Relieve", f"{relief.relative_to(root)}, {relief.stat().st_size / 1e6:.0f} MB")
    elif (root / "frontend/src/map/terrain.ts").exists():  # la vista 3D lo lee de la API
        yield Row(RED, "Relieve", f"falta {relief.relative_to(root)}: sin él y sin red no hay vista 3D "
                  "(bajarlo pide red, ~30 s)", "`uv run scripts/descargar_relieve.py`")
    else:
        yield Row(WARN, "Relieve", "falta, pero la app aún no lo usa")

    config = root / "backend/src/wildfire/registration/library.toml"
    if not config.exists():
        yield Row(WARN, "Biblioteca de referencia", "la app aún no tiene biblioteca de referencia")
        return
    scenes = [s["scene"] for s in tomllib.loads(config.read_text(encoding="utf-8"))["scene"]]
    # Cada escena se prepara en un .npz con su ruta aplanada (`LibraryEntry.file_name` del backend).
    prepared = root / "data/external/reference_library"
    missing = [s for s in scenes if not (prepared / f"{s.replace('/', '_')}.npz").exists()]
    # La prepara `wildfire library prepare`.
    cli = (root / "backend/src/wildfire/cli.py").read_text(encoding="utf-8")
    if not missing:
        yield Row(OK, "Biblioteca de referencia", plural(len(scenes), "escena preparada", "escenas preparadas"))
    elif re.search(r"""add_parser\(\s*["']library["']""", cli):
        yield Row(RED, "Biblioteca de referencia",
                  f"{len(missing)} de {plural(len(scenes), 'escena', 'escenas')} sin preparar",
                  "`cd backend && uv run wildfire library prepare`")
    else:
        yield Row(WARN, "Biblioteca de referencia", "sin preparar, pero la app aún no sabe prepararla")


def code_version(root):
    """La versión del código del backend, como `CODE_VERSION` de `wildfire.pipeline` pero sin importar el
    backend: los .py del paquete por ruta relativa y en LF. Una prueba vigila que coincidan."""
    package = root / "backend/src/wildfire"
    h = hashlib.sha256()
    for path in sorted(package.rglob("*.py")):
        h.update(path.relative_to(package).as_posix().encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def precomputed_rows(root):
    """5. Los resultados precalculados: que los haya (sin ninguno no hay plan B) y que estén hechos con este código
    (su `code_version.txt`, lo mismo que mira la caché del backend). Y los pares oficiales de data/reto/."""
    results = root / "frontend/public/results"
    try:
        entries = json.loads((results / "index.json").read_text(encoding="utf-8"))["results"]
    except (OSError, ValueError, KeyError):
        entries = []
    version = code_version(root)
    stale = [e["slug"] for e in entries if _version_of(results / Path(e["path"]).parent) != version]
    if not entries:
        yield Row(RED, "Resultados precalculados", "no hay ninguno", "`make precompute`")
    elif stale:
        yield Row(RED, "Resultados precalculados",
                  f"{', '.join(stale)}: {'no está hecho' if len(stale) == 1 else 'no están hechos'} con este código",
                  "`make precompute`")
    else:
        yield Row(OK, "Resultados precalculados",
                  plural(len(entries), "resultado, hecho con este código", "resultados, hechos con este código"))
    yield official_row(root, entries)


def official_pairs(root):
    """Los pares oficiales de data/reto/ según el backend, en su orden: [{slug, id, form_id, true_color, swir,
    options}]; ninguno sin par-oficial.json. Si el backend no puede leerlos, ValueError con el motivo en una línea."""
    if not (root / "data/reto/par-oficial.json").exists():
        return []
    code, out, err = run(["uv", "run", "--no-sync", "--offline", "python", "-c", READ_OFFICIAL_PAIRS,
                          str(root / "data/reto")], root / "backend")
    if code != 0:
        raise ValueError(last_line(err))
    return json.loads(out)


def official_row(root, entries):
    """El plan B de los pares oficiales: cada uno está en el índice, por su `slug`, con la huella que le da
    `make precompute`, y es la que le calcula el plan B de la web con sus opciones. Solo se comparan las suyas: la de
    los casos de generar_casos.py cambia con la versión de Pillow (api-5)."""
    name = "Pares oficiales"
    try:
        pairs = official_pairs(root)
    except ValueError as e:
        return Row(RED, name, f"no se puede leer: {e}", OFFICIAL_FIX)
    if not pairs:
        if images := [p for p in (root / "data/reto").rglob("*") if p.suffix.lower() in IMAGE_SUFFIXES]:
            return Row(RED, name, f"data/reto/ tiene {plural(len(images), 'imagen', 'imágenes')}, pero no "
                       "par-oficial.json: el plan B no las encontraría",
                       "escribe `data/reto/par-oficial.json` (`data/reto/LEEME.md`) y `make precompute`")
        return Row(WARN, name, "aún no hay pares oficiales en data/reto/ (data/reto/LEEME.md)")
    indexed = {entry.get("slug"): entry for entry in entries}
    for pair in pairs:
        entry, slug = indexed.get(pair["slug"]), pair["slug"]
        if entry is None:
            return Row(RED, name, f"el índice no tiene {slug}: el plan B no lo encontraría", "`make precompute`")
        if entry["id"] != pair["id"]:
            return Row(RED, name, f"{slug}: su huella es {pair['id']} y la del índice, {entry['id']}: "
                       "el plan B no lo encontraría", "`make precompute`")
        if pair["form_id"] != pair["id"]:
            return Row(RED, name, f"{slug}: en el índice con su huella ({pair['id']}), pero el formulario le calcula "
                       f"otra ({pair['form_id']}): el plan B no lo encontraría",
                       "son bandas en bruto, y el formulario solo sabe la huella de un par: en la demo, ábrelo desde la "
                       f"galería (`?resultado={slug}`), y avisa al equipo")
    # La raíz de la URL pública abre el primero del índice (`findOfficial` de la web): tiene que ser el principal.
    in_index = [entry.get("slug") for entry in entries if entry.get("official")]
    if in_index != (listed := [pair["slug"] for pair in pairs]):
        return Row(RED, name, f"el índice los tiene en otro orden ({', '.join(map(str, in_index))}) que "
                   f"par-oficial.json ({', '.join(listed)}): la raíz de la URL pública abre el primero",
                   "`make precompute`")
    found = "el plan B lo encuentra" if len(pairs) == 1 else "el plan B los encuentra"
    return Row(OK, name, f"{plural(len(pairs), 'par oficial', 'pares oficiales')} en el índice con su huella: {found}")


def cache_rows(root):
    """6. La caché de la API: si le llega un par que ya analizó, devuelve lo guardado en backend/results en ~0,3 s
    y con los tiempos de entonces. Solo cuenta lo hecho con este código, que es
    lo que sirve. Aquí solo se avisa."""
    version = code_version(root)
    if n := sum(_version_of(f) == version for f in (root / "backend/results").glob("*")):
        yield Row(WARN, "Caché de la API", f"{n} análisis de este código en backend/results: un par ya subido sale "
                  "de ahí en ~0,3 s y con los tiempos de entonces")
    else:
        yield Row(OK, "Caché de la API", "nada de este código en backend/results: cada par se analiza en directo")


def _version_of(folder):
    """La versión del código que hizo el análisis de esa carpeta, o None si no hay análisis."""
    if not (folder / "analysis.json").exists():
        return None
    try:
        return (folder / "code_version.txt").read_text(encoding="utf-8")
    except OSError:
        return None


def format_seconds(value):
    return f"{value:.2f}".replace(".", ",") + " s"


def last_line(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else "sin mensaje"


def analyze_options(options):
    """Las opciones del par oficial, como las guarda el índice, en las de `wildfire analyze`."""
    flags = ["--swir-composite", options["swir_composite"],
             "--main-fire-only" if options["main_fire_only"] else "--no-main-fire-only",
             "--external", ",".join(options["external_sources"]) or "none"]
    if options["scale_m"] is not None:
        flags += ["--scale-m", str(options["scale_m"])]
    if options["date"] is not None:
        flags += ["--date", options["date"]]
    return flags


def timing_rows(root):
    """7. El tiempo: el par oficial principal de data/reto/ (el primero) con sus opciones o, mientras no lo haya, el
    caso del 24 jul, a tamaño real por la CLI, tres veces, con cada etapa de la más lenta. Rojo si el resultado
    básico pasa de 10 s (ADR 0007), o si lo medido no tiene la huella del par oficial: entonces no se ha medido con
    sus opciones."""
    try:
        pairs = official_pairs(root)
    except ValueError as e:
        yield Row(RED, "Tiempo del análisis", f"no se puede leer el par oficial: {e}", OFFICIAL_FIX)
        return
    pair = pairs[0] if pairs else None
    if pair:
        scale = pair["options"]["scale_m"]
        what = f"{pair['slug']} ({'sin escala' if scale is None else f'{scale:g} m/px'.replace('.', ',')})"
        args = [pair["true_color"], pair["swir"], *analyze_options(pair["options"])]
    elif (root / CASE / "true_color.png").exists():
        what = f"24 jul (png-lineal, {SCALE_M} m/px)"
        args = [str(root / CASE / "true_color.png"), str(root / CASE / "swir.png"), "--scale-m", str(SCALE_M)]
    else:
        yield Row(RED, "Tiempo del análisis", f"falta el caso del 24 jul ({CASE})",
                  "`uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C "
                  "data/external/casos/sierra-oeste-2026-07-24`")
        return
    runs = []
    for _ in range(RUNS):
        with tempfile.TemporaryDirectory() as out:
            code, _, err = run(["uv", "run", "--no-sync", "--offline", "wildfire", "analyze", *args, "-o", out],
                               root / "backend", timeout=300)
            if code != 0:
                again = [os.path.relpath(p, root / "backend") for p in args[:2]] + args[2:]
                yield Row(RED, "Tiempo del análisis", f"el análisis ha fallado: {last_line(err)}",
                          f"`cd backend && uv run wildfire analyze {shlex.join(again)} -o /tmp/analisis`")
                return
            analysis = json.loads((Path(out) / "analysis.json").read_text(encoding="utf-8"))
        if pair and analysis["id"] != pair["id"]:
            yield Row(RED, "Tiempo del análisis", f"no se ha medido el par oficial con sus opciones: la huella de lo "
                      f"medido es {analysis['id']}, no {pair['id']}", "avisa al equipo: `scripts/preflight.py` no "
                      "pasa alguna opción del par oficial a `wildfire analyze`")
            return
        runs.append(analysis["timings"])
    slowest = max(runs, key=lambda t: t["total"])
    stages = " · ".join(f"{label} {format_seconds(slowest[key])}" for key, label in STAGES.items())
    totals = " · ".join(format_seconds(t["total"]) for t in runs)
    detail = f"{what}: {format_seconds(slowest['total'])}, la más lenta de {RUNS} ({totals}): {stages}"
    if slowest["total"] > BUDGET_S:
        yield Row(RED, "Tiempo del análisis", detail,
                  "cierra lo que gaste CPU y repite con `make preflight`; si sigue, avisa al equipo (ADR 0007)")
    else:
        yield Row(OK, "Tiempo del análisis", detail)


def pitch_rows(root):
    """8. La presentación con la gráfica: pitch/scripts/fps.mjs la recorre compilada en Chrome, en una ventana, y
    mide los FPS de cada diapositiva. Rojo si alguna baja de 30 fps, si Chrome pinta por software (y entonces los
    FPS no valen), si la consola da errores o si se pide algo fuera de local."""
    _, out, err = run(["node", "scripts/fps.mjs", "--json"], root / "pitch", timeout=900)
    try:
        summary = json.loads(out.strip().splitlines()[-1])
    except (IndexError, ValueError):
        yield Row(RED, "Presentación", f"no se ha podido recorrer: {last_line(err)}",
                  "`cd pitch && node scripts/fps.mjs`")
        return
    if software := summary["software"]:
        yield Row(RED, "Gráfica", f"{summary['renderer']}, lienzo de {summary['canvas']}: pinta por software",
                  "Chrome no usa la gráfica: mira `chrome://gpu`, o prueba otro con `CHROME=/ruta make preflight`")
    else:
        yield Row(OK, "Gráfica", f"{summary['renderer']}, lienzo de {summary['canvas']}")
    for slide in summary["slides"]:
        detail = f"{slide['fps']:.0f} fps, el peor fotograma {slide['worstMs']:.0f} ms"
        if software:
            yield Row(WARN, f"FPS · {slide['id']}", f"{detail} (por software: no vale)")
        elif slide["fps"] < MIN_FPS:
            yield Row(RED, f"FPS · {slide['id']}", detail,
                      "se decide aparte: bajar la calidad, o la diapositiva en vídeo o en el PDF")
        else:
            yield Row(OK, f"FPS · {slide['id']}", detail)
    errors = [p for p in summary["problems"] if p.startswith("error")]
    yield Row(RED if errors else OK, "Consola y red", "; ".join(errors) or "sin errores ni peticiones fuera de local",
              "`cd pitch && npm run snap -- <diapositiva>` lo reproduce sin ventana" if errors else "")


def show(row):
    """La fila en la terminal, con color si es una terminal."""
    status = f"\033[{COLORS[row.status]}m{row.status}\033[0m" if sys.stdout.isatty() else row.status
    print(f"  {status} {row.name:<{WIDTH}}  {row.detail}", flush=True)
    if row.fix:
        print(f"{' ' * (WIDTH + 6)}→ {row.fix.replace('`', '')}", flush=True)


def report(rows, when):
    """El informe en Markdown."""
    cell = lambda text: text.replace("|", "\\|")  # noqa: E731
    lines = [
        f"**Chequeo previo** del {when:%d/%m/%Y a las %H:%M}, en {platform.node()}:",
        "",
        "| | Qué | Resultado | Cómo se arregla |",
        "|---|---|---|---|",
        *(f"| {r.status} | {cell(r.name)} | {cell(r.detail)} | {cell(r.fix)} |" for r in rows),
    ]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Chequeo previo del portátil de la final.")
    parser.add_argument("--sin-medir", action="store_true", help="solo las comprobaciones, sin el tiempo ni los FPS")
    args = parser.parse_args(argv)
    when = datetime.now()
    print(f"Chequeo previo del kit sin conexión · {when:%d/%m/%Y %H:%M}\n")
    checks = [commit_rows, dependency_rows, build_rows, data_rows, precomputed_rows, cache_rows]
    if not args.sin_medir:
        checks += [timing_rows, pitch_rows]
    rows = []
    for check in checks:
        if check is timing_rows:
            print(f"\n  Midiendo: el análisis {RUNS} veces y la presentación en una ventana de Chrome (unos 3 min). "
                  "Deja la ventana a la vista y no uses el portátil mientras tanto…\n", flush=True)
        for row in check(ROOT):
            show(row)
            rows.append(row)
    reds = sum(r.status == RED for r in rows)
    warnings = sum(r.status == WARN for r in rows)
    path = Path(tempfile.gettempdir()) / f"preflight-{when:%Y%m%d-%H%M%S}.md"
    path.write_text(report(rows, when), encoding="utf-8")
    summary = f"{reds} en rojo" if reds else "Todo en verde"
    print(f"\n{summary} y {warnings} {'aviso' if warnings == 1 else 'avisos'}. Informe en {path}")
    return 1 if reds else 0


if __name__ == "__main__":
    raise SystemExit(main())
