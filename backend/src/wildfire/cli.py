"""Línea de comandos: `wildfire analyze`, `triage`, `serve`, `precompute`, `library prepare` y `openapi`."""

import argparse
import json
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from wildfire.core.detectors import DEFAULT_MAIN_FIRE_ONLY
from wildfire.core.models import Analysis
from wildfire.core.scene import DEFAULT_SWIR_COMPOSITE
from wildfire.core.timing import Stopwatch
from wildfire.inputs import InputFile, UnsupportedInput
from wildfire.inputs.png_pair import SCALE_PROBLEM
from wildfire.inputs.triage import format_report, triage
from wildfire.inputs.window import FORMAT_HINT, parse_window
from wildfire.pipeline import (
    BAND_INPUT_PREFIX,
    EXTERNAL_SOURCES_TEXT,
    IMAGE_FILES,
    INPUT_FILES,
    REQUEST_FILE,
    AnalysisOptions,
    parse_date,
    parse_external_sources,
    parse_time,
    read_analysis,
    run_analysis,
    sorted_sources,
    write_analysis,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_WEB_DIR = REPO_ROOT / "frontend" / "dist"
DEFAULT_RESULTS_OUT = REPO_ROOT / "frontend" / "public" / "results"
CASES_DIR = REPO_ROOT / "data" / "external" / "casos"
INDEX_FILE = "index.json"
# Los pares oficiales: sus imágenes y este archivo con sus opciones, en la carpeta del reto (ver su LEEME.md).
RETO_DIR = REPO_ROOT / "data" / "reto"
OFFICIAL_OPTIONS_FILE = "par-oficial.json"
# El `slug` de un par oficial que no lo dice: el del primero, y `par-oficial-2`, `par-oficial-3`… los demás.
OFFICIAL_SLUG = "par-oficial"
SLUG_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


@dataclass(frozen=True)
class PreparedCase:
    """Un caso de la galería: se analiza con la CLI y se guarda en la carpeta pública de la web."""

    slug: str
    title: str
    description: str
    folder: Path
    scale_m: float | None
    options: AnalysisOptions = field(default_factory=AnalysisOptions)
    true_color: str = "true_color.png"
    swir: str = "swir.png"
    # Un par oficial del reto: van los primeros en la galería, y el principal, el primero de todos, rellena el
    # formulario de la web con sus opciones.
    official: bool = False


# Los casos de la galería que no son pares oficiales: van detrás de ellos. El del 24 jul se queda, el último,
# porque la presentación importa sus archivos y lo abre por su `slug`.
PREPARED_CASES = (
    PreparedCase(
        slug="sierra-oeste-2026-07-24",
        title="Sierra Oeste, 24 jul 2026",
        description="Incendio activo con humo. Par PNG lineal; escala de 20 m/px y fecha dadas.",
        folder=CASES_DIR / "sierra-oeste-2026-07-24" / "png-lineal",
        scale_m=20.0,
        # Con la fecha, la cabecera da la hora de paso de Sentinel-2 por Madrid, aproximada.
        options=AnalysisOptions(date=parse_date("2026-07-24")),
    ),
)

# Imágenes de la galería: JPEG de 2048 px como máximo (los PNG originales pesan 20 MB cada uno).
# Los contornos van en la cuadrícula original y el visor estira la imagen a ella.
GALLERY_MAX_SIDE = 2048
GALLERY_JPEG_QUALITY = 85
# Las del mapa, reducidas a 2048 px: con el GeoTIFF del 24 jul, 0,62 + 0,78 MB en vez de 2,7 + 3,1 MB.
GALLERY_WEBP_QUALITY = 80


EXTRA_STATUS = {
    "pending": "pendiente",
    "done": "hecho",
    "not_applicable": "no aplica",
    "failed": "ha fallado",
}


class CannotRead(Exception):
    """Un archivo de entrada que no se puede leer: la CLI lo dice en una línea, sin traza."""


def read_input(path: Path) -> InputFile:
    try:
        return InputFile(path.name, path.read_bytes())
    except FileNotFoundError as e:
        raise CannotRead(f"No existe el archivo {path}.") from e
    except OSError as e:
        raise CannotRead(f"No se puede leer {path}: {e.strerror}.") from e


def cmd_analyze(args: argparse.Namespace) -> int:
    # El cronómetro arranca antes de leer los archivos: el total va desde el disco (ADR 0007).
    stopwatch = Stopwatch()
    try:
        scale_m = None if args.scale_m is None else parse_scale(args.scale_m)
        options = AnalysisOptions(
            swir_composite=args.swir_composite,
            main_fire_only=args.main_fire_only,
            external_sources=parse_external_sources(args.external.split(",")),
            date=None if args.date is None else parse_date(args.date),
            time=None if args.time is None else parse_time(args.time),
            window=None if args.window is None else parse_window(args.window),
            reflectance_offset=args.reflectance_offset,
        )
        with stopwatch.stage("read"):
            files = [read_input(Path(path)) for path in args.files]
        analysis = run_analysis(files, scale_m, Path(args.output), stopwatch, options)
    except UnsupportedInput as e:
        print(f"Entrada no admitida: {e}", file=sys.stderr)
        return 2
    except CannotRead as e:
        print(e, file=sys.stderr)
        return 2
    print(f"Análisis {analysis.id} en {args.output} ({analysis.timings.total:.2f} s)")
    print_extras(analysis)
    return 0


def print_extras(analysis: Analysis) -> None:
    for extra in analysis.extras:
        reason = f": {extra.reason}" if extra.reason else ""
        seconds = "" if extra.seconds is None else f" ({extra.seconds:.2f} s)"
        print(f"  {extra.name}: {EXTRA_STATUS[extra.status]}{reason}{seconds}")


def cmd_triage(args: argparse.Namespace) -> int:
    tc, sw = Path(args.true_color), Path(args.swir)
    try:
        report = triage(read_input(tc), read_input(sw))
    except UnsupportedInput as e:
        print(f"Entrada no admitida: {e}", file=sys.stderr)
        return 2
    except CannotRead as e:
        print(e, file=sys.stderr)
        return 2
    print(format_report(report))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from wildfire.api import create_app

    web_dir = None if args.no_web else Path(args.web_dir)
    app = create_app(results_dir=Path(args.results_dir) if args.results_dir else None, web_dir=web_dir)
    print(f"wildfire en http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


def _limit_side(image: Image.Image) -> Image.Image:
    """La imagen con su lado mayor en `GALLERY_MAX_SIDE` px como mucho; si ya cabe, la misma."""
    if max(image.size) <= GALLERY_MAX_SIDE:
        return image
    k = GALLERY_MAX_SIDE / max(image.size)
    return image.resize((round(image.width * k), round(image.height * k)), Image.Resampling.LANCZOS)


def _gallery_image(source: Path, target: Path) -> tuple[int, int]:
    with Image.open(source) as image:
        rgb = _limit_side(image.convert("RGB"))
        rgb.save(target, "JPEG", quality=GALLERY_JPEG_QUALITY, optimize=True)
        return rgb.size


def _gallery_map_image(path: Path) -> None:
    """Reduce en su sitio una imagen del mapa que pase de `GALLERY_MAX_SIDE` px; la que cabe no se vuelve a
    comprimir. Sigue en WebP con el alfa sin pérdidas, y sus esquinas no cambian: el mapa la estira entre
    ellas."""
    with Image.open(path) as image:
        reduced = _limit_side(image)
    if reduced is not image:
        reduced.save(path, "WEBP", quality=GALLERY_WEBP_QUALITY)


def _is_text(v: object) -> bool:
    return isinstance(v, str)


def _is_number(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def _is_sources(v: object) -> bool:
    return isinstance(v, str) or (isinstance(v, list) and all(isinstance(s, str) for s in v))


# Lo que admite cada par de par-oficial.json: por cada clave, cómo se comprueba su tipo y cómo se dice.
# `None` vale en las que no son obligatorias, como no escribirla. El rango de la escala lo mira la carga, con
# el texto de todas las entradas.
OFFICIAL_FIELDS: dict[str, tuple[Callable[[object], bool], str]] = {
    "slug": (
        lambda v: isinstance(v, str) and SLUG_PATTERN.fullmatch(v) is not None,
        'minúsculas, cifras y guiones, entre comillas, p. ej., "avila-madrid-2026-07-26"',
    ),
    "true_color": (_is_text, "el nombre de su imagen en la carpeta, entre comillas"),
    "swir": (_is_text, "el nombre de su imagen en la carpeta, entre comillas"),
    "title": (_is_text, "un texto entre comillas"),
    "description": (_is_text, "un texto entre comillas"),
    "scale_m": (_is_number, "un número sin comillas, o null"),
    "swir_composite": (_is_text, 'un texto entre comillas, p. ej., "B12-B8A-B04"'),
    "main_fire_only": (lambda v: isinstance(v, bool), "true o false, sin comillas"),
    "external_sources": (_is_sources, 'una lista de textos, p. ej., ["all"] o ["ems"]'),
    "date": (_is_text, 'un texto AAAA-MM-DD, p. ej., "2026-07-24", o null'),
}
OFFICIAL_REQUIRED = ("true_color", "swir")


def official_cases(reto: Path) -> tuple[PreparedCase, ...]:
    """Los pares oficiales, en el orden de la carpeta del reto: el primero es el principal. Sin su archivo de
    opciones, ninguno. El archivo trae una lista con un objeto por par, o el objeto de un solo par.

    Un archivo mal escrito lanza `UnsupportedInput` con el par, la clave y lo que se esperaba
    (data/reto/LEEME.md)."""
    path = reto / OFFICIAL_OPTIONS_FILE
    if not path.exists():
        return ()
    try:
        given = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise UnsupportedInput(f"{path} no es un JSON válido: {e}.") from e
    pairs = [given] if isinstance(given, dict) else given
    if not isinstance(pairs, list) or not pairs or not all(isinstance(pair, dict) for pair in pairs):
        raise UnsupportedInput(
            f"{path} debe ser una lista con un objeto JSON por par, o un solo objeto "
            "(ver data/reto/LEEME.md)."
        )
    return tuple(_official_case(path, n, pair) for n, pair in enumerate(pairs, start=1))


def _official_case(path: Path, n: int, given: dict[str, Any]) -> PreparedCase:
    """El par `n` (desde 1) del archivo de opciones `path`. Lo que no dice va por defecto."""
    where = f"{path}, par {n}"
    if unknown := sorted(set(given) - set(OFFICIAL_FIELDS)):
        raise UnsupportedInput(
            f"{where}: no conozco {', '.join(unknown)}. Se admiten {', '.join(OFFICIAL_FIELDS)}."
        )
    for key, (valid, expected) in OFFICIAL_FIELDS.items():
        value = given.get(key)
        if (value is None and key in OFFICIAL_REQUIRED) or (value is not None and not valid(value)):
            raise UnsupportedInput(f"{where}: {key} debe ser {expected}.")
    external = given.get("external_sources") or []
    date = given.get("date")
    try:  # una fecha, una fuente o una composición que no existen lo dicen con el texto de la CLI
        options = AnalysisOptions(
            swir_composite=given.get("swir_composite") or AnalysisOptions.swir_composite,
            main_fire_only=AnalysisOptions.main_fire_only
            if given.get("main_fire_only") is None
            else given["main_fire_only"],
            external_sources=parse_external_sources([external] if isinstance(external, str) else external),
            date=None if date is None else parse_date(date),
        )
    except UnsupportedInput as e:
        raise UnsupportedInput(f"{where}: {e}") from e
    return PreparedCase(
        slug=given.get("slug") or (OFFICIAL_SLUG if n == 1 else f"{OFFICIAL_SLUG}-{n}"),
        title=given.get("title") or "Par oficial del reto",
        description=given.get("description") or "Las imágenes oficiales, con las opciones de su triaje.",
        folder=path.parent,
        scale_m=given.get("scale_m"),
        options=options,
        true_color=given["true_color"],
        swir=given["swir"],
        official=True,
    )


def index_options(case: PreparedCase) -> dict[str, object]:
    """Las opciones del caso como las lee la web para rellenar el formulario (y calcular la huella)."""
    o = case.options
    return {
        "scale_m": case.scale_m,
        "swir_composite": o.swir_composite,
        "main_fire_only": o.main_fire_only,
        "external_sources": sorted_sources(o.external_sources),
        "date": None if o.date is None else o.date.isoformat(),
    }


def precompute_case(case: PreparedCase, out: Path) -> dict[str, object]:
    """Analiza un caso por el mismo camino que la API y lo deja listo para la web estática."""
    tc, sw = case.folder / case.true_color, case.folder / case.swir
    for path in (tc, sw):
        if not path.exists():
            hint = (
                f"revisa {OFFICIAL_OPTIONS_FILE} (data/reto/LEEME.md)"
                if case.official
                else "regenera data/external/ con docs/preparacion.md §4"
            )
            raise FileNotFoundError(f"Falta {path}: {hint}.")
    folder = out / case.slug
    with tempfile.TemporaryDirectory() as tmp:
        analysis = run_analysis(
            [InputFile(tc.name, tc.read_bytes()), InputFile(sw.name, sw.read_bytes())],
            case.scale_m,
            Path(tmp),
            options=case.options,
        )
        if folder.exists():
            shutil.rmtree(folder)
        # Todo lo que dejaron el análisis y sus extras (p. ej., las imágenes del mapa), menos lo que llegó
        # (los PNG originales pesan 20 MB cada uno y van en JPEG) y la petición, que no hay que rehacer.
        originals = {*IMAGE_FILES.values(), *INPUT_FILES.values(), REQUEST_FILE}
        shutil.copytree(
            tmp,
            folder,
            ignore=lambda _, names: [n for n in names if n in originals or n.startswith(BAND_INPUT_PREFIX)],
        )
        if analysis.map_images:  # todas: las dos de la imagen y las de los extras (la de antes)
            for ref in analysis.map_images.all():
                _gallery_map_image(folder / ref.path)
        images = {}
        for role, name in IMAGE_FILES.items():
            target = Path(name).with_suffix(".jpg").name
            width, height = _gallery_image(Path(tmp) / name, folder / target)
            images[role] = {"path": target, "width": width, "height": height}
    analysis = analysis.model_copy(
        update={"images": analysis.images.model_validate({**analysis.images.model_dump(), **images})}
    )
    write_analysis(folder, analysis)
    return {
        "slug": case.slug,
        "title": case.title,
        "description": case.description,
        "id": analysis.id,
        "path": f"{case.slug}/analysis.json",
        "official": case.official,
        "options": index_options(case),
    }


def folder_size(folder: Path) -> int:
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())


def cmd_precompute(args: argparse.Namespace) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    entries = []
    try:
        officials = official_cases(Path(args.reto) if args.reto else RETO_DIR)
    except UnsupportedInput as e:
        print(f"Pares oficiales: {e}", file=sys.stderr)
        return 2
    cases = (*officials, *PREPARED_CASES)
    # Cada resultado va en la carpeta de su `slug`: con dos iguales, el segundo borraría el primero.
    slugs = [case.slug for case in cases]
    if repeated := sorted({slug for slug in slugs if slugs.count(slug) > 1}):
        print(
            f"Pares oficiales: el slug {', '.join(repeated)} está repetido, y cada resultado necesita el "
            f"suyo (revisa {OFFICIAL_OPTIONS_FILE}).",
            file=sys.stderr,
        )
        return 2
    for case in cases:
        try:
            entry = precompute_case(case, out)
        except (FileNotFoundError, UnsupportedInput) as e:
            print(f"{case.slug}: {e}", file=sys.stderr)
            return 2
        analysis = read_analysis(out / case.slug)
        assert analysis is not None
        print(f"{case.slug}: {analysis.timings.total:.2f} s, {folder_size(out / case.slug) / 1e6:.1f} MB")
        print_extras(analysis)
        entries.append(entry)
    (out / INDEX_FILE).write_text(
        json.dumps({"results": entries}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Índice en {out / INDEX_FILE}; total {folder_size(out) / 1e6:.1f} MB")
    return 0


def cmd_library_prepare(args: argparse.Namespace) -> int:
    """Prepara la biblioteca de referencia (ADR 0009): toda la lista configurada o la escena de `--only`."""
    from wildfire.registration import PREPARED_DIR, SCENES_DIR, MissingScene, library_entries, prepare_library

    entries = library_entries()
    if args.only is not None:
        entries = tuple(e for e in entries if e.name == args.only)
        if not entries:
            names = ", ".join(f'"{e.name}"' for e in library_entries())
            print(f"{args.only} no está en la biblioteca de referencia. Están: {names}.", file=sys.stderr)
            return 2
    scenes_dir = Path(args.scenes_dir) if args.scenes_dir else SCENES_DIR
    out = Path(args.out) if args.out else PREPARED_DIR
    for entry in entries:
        start = time.perf_counter()
        try:
            (path,) = prepare_library([entry], scenes_dir, out)
        except MissingScene as e:
            print(e, file=sys.stderr)
            return 2
        size = path.stat().st_size / 1e6
        print(f"{entry.name}: {path} ({time.perf_counter() - start:.1f} s, {size:.0f} MB)")
    return 0


def cmd_openapi(args: argparse.Namespace) -> int:
    from wildfire.api import create_app

    schema = create_app(results_dir=Path("/nonexistent")).openapi()
    sys.stdout.write(json.dumps(schema, indent=2, ensure_ascii=False) + "\n")
    return 0


def parse_scale(text: str) -> float:
    """`--scale-m`, con coma o punto decimal. El rango lo mira la carga (`check_scale`), con este mismo
    texto."""
    try:
        return float(text.replace(",", "."))
    except ValueError as e:
        raise UnsupportedInput(SCALE_PROBLEM) from e


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="wildfire", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser(
        "analyze", help="analiza un par True Color + SWIR, o las bandas, y escribe la carpeta del análisis"
    )
    a.add_argument(
        "files",
        nargs="+",
        metavar="ARCHIVO",
        help="el par (la True Color y la SWIR, por este orden) o las bandas: un GeoTIFF multibanda o un TIFF "
        "o JP2 por banda",
    )
    a.add_argument("--scale-m", default=None, help="metros por píxel, si se conocen")
    a.add_argument(
        "--swir-composite",
        default=DEFAULT_SWIR_COMPOSITE,
        help=f"composición de la SWIR (por defecto, {DEFAULT_SWIR_COMPOSITE}, la única admitida de momento)",
    )
    a.add_argument(
        "--main-fire-only",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_MAIN_FIRE_ONLY,
        help="solo el incendio principal: lo quemado a más de 5 km se excluye y se cuenta en un aviso "
        f"({'activado' if DEFAULT_MAIN_FIRE_ONLY else 'desactivado'} por defecto; "
        "--no-main-fire-only no excluye nada)",
    )
    a.add_argument(
        "--external",
        default="none",
        metavar="FUENTES",
        help=f"fuentes externas permitidas, separadas por comas: {EXTERNAL_SOURCES_TEXT}, o all "
        "(por defecto, none)",
    )
    a.add_argument("--date", default=None, metavar="AAAA-MM-DD", help="fecha de la imagen, si se conoce")
    a.add_argument(
        "--time",
        default=None,
        metavar="HH:MM",
        help="hora UTC de la imagen, si se conoce; va con --date. Sin ella, la de los metadatos o la de paso "
        "de Sentinel-2 por la zona, aproximada",
    )
    a.add_argument(
        "--window", default=None, metavar="CAJA", help=f"leer solo una caja (GeoTIFF y bandas). {FORMAT_HINT}"
    )
    a.add_argument(
        "--reflectance-offset",
        type=float,
        default=0.0,
        metavar="DN",
        help="offset de L2A que se suma a los DN de las bandas (por defecto, 0; −1000 en un .SAFE de "
        "baseline ≥ 04.00, ver docs/preparacion.md)",
    )
    a.add_argument("-o", "--output", required=True, help="carpeta de salida")
    a.set_defaults(func=cmd_analyze)

    t = sub.add_parser("triage", help="dice qué nos han dado y qué escenario es probable, sin analizar")
    t.add_argument("true_color")
    t.add_argument("swir")
    t.set_defaults(func=cmd_triage)

    s = sub.add_parser("serve", help="API y web compilada en un solo proceso (make demo)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--web-dir", default=str(DEFAULT_WEB_DIR))
    s.add_argument("--no-web", action="store_true", help="solo la API")
    s.add_argument("--results-dir", default=None)
    s.set_defaults(func=cmd_serve)

    pc = sub.add_parser("precompute", help="regenera los resultados precalculados de la web")
    pc.add_argument("--out", default=str(DEFAULT_RESULTS_OUT), help="carpeta pública de resultados")
    pc.add_argument(
        "--reto",
        default=None,
        help="carpeta de los pares oficiales y su par-oficial.json (por defecto, data/reto); sin él, no "
        "entran",
    )
    pc.set_defaults(func=cmd_precompute)

    lib = sub.add_parser("library", help="la biblioteca de referencia del registro (situar en el mapa)")
    lib_sub = lib.add_subparsers(dest="library_command", required=True)
    lp = lib_sub.add_parser("prepare", help="prepara las escenas de referencia para el registro")
    lp.add_argument(
        "--only", default=None, metavar="NOMBRE", help='solo esta escena (p. ej., "Sierra Oeste 16 jul")'
    )
    lp.add_argument(
        "--scenes-dir", default=None, help="escenas descargadas (por defecto, data/external/sentinel2)"
    )
    lp.add_argument(
        "--out", default=None, help="dónde se guarda (por defecto, data/external/reference_library)"
    )
    lp.set_defaults(func=cmd_library_prepare)

    o = sub.add_parser("openapi", help="escribe el esquema OpenAPI por la salida estándar")
    o.set_defaults(func=cmd_openapi)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
