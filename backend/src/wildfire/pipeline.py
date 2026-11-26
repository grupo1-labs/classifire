"""De los archivos (un par o las bandas) a una carpeta de análisis. Lo comparten la API y la CLI.

La carpeta tiene `analysis.json` (con los contornos dentro), las dos imágenes que enseña el visor, la
petición (`request.json`, para relanzar los extras) y la versión del código que hizo el análisis
(`code_version.txt`). Si el visor no enseña lo que llegó (un TIFF o las bandas), guarda también los
originales. Las rutas del JSON son relativas a la carpeta: se lee igual desde la API que como archivo
estático.

Primero se escribe el resultado básico (ADR 0007); después, el ejecutor de los extras lo reescribe tras
cada uno (ADR 0008).
"""

import dataclasses
import datetime
import hashlib
import json
import logging
import os
import re
import threading
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import get_args

from wildfire.core.analysis import analyze, format_number
from wildfire.core.detectors import DEFAULT_MAIN_FIRE_ONLY
from wildfire.core.models import (
    SCHEMA_VERSION,
    AcquisitionDate,
    AcquisitionTime,
    Analysis,
    ExternalSource,
    Extra,
    ImageRef,
    Images,
)
from wildfire.core.scene import DEFAULT_SWIR_COMPOSITE, SWIR_COMPOSITES, Georeference, Scene
from wildfire.core.timing import Stopwatch
from wildfire.extras import REGISTRY as EXTRAS
from wildfire.extras import ExtraContext, ExtraPiece, NotApplicable, check_extra, check_sources
from wildfire.inputs import InputFile, UnsupportedInput, load
from wildfire.inputs.bands import band_format
from wildfire.inputs.dispatch import PAIR_ROLES, roles
from wildfire.inputs.window import Window

ANALYSIS_FILE = "analysis.json"
CODE_VERSION_FILE = "code_version.txt"
REQUEST_FILE = "request.json"
IMAGE_FILES = {"true_color": "true_color.png", "swir": "swir.png"}  # las del visor
# Lo que llegó, cuando el visor enseña otra cosa (el par GeoTIFF): para volver a cargar la escena.
INPUT_FILES = {"true_color": "true_color.tif", "swir": "swir.tif"}
# Las bandas que llegaron, una por archivo: input_0.tif, input_1.jp2…
BAND_INPUT_PREFIX = "input_"
# En el orden del contrato: así se guardan y así entran en la huella, se pidan como se pidan.
EXTERNAL_SOURCES: tuple[ExternalSource, ...] = get_args(ExternalSource)
# Para las ayudas de la CLI y de la API: «reference_library, ems, basemap y settlements».
EXTERNAL_SOURCES_TEXT = f"{', '.join(EXTERNAL_SOURCES[:-1])} y {EXTERNAL_SOURCES[-1]}"

logger = logging.getLogger(__name__)


def _code_version() -> str:
    """Huella de todo el código del paquete: cambia si cambia la carga, un detector o las medidas.

    Sale igual en todas las máquinas: los .py por ruta relativa, sin mtime ni `__pycache__` y en LF.
    """
    root = Path(__file__).parent
    h = hashlib.sha256()
    for path in sorted(root.rglob("*.py")):
        code = path.read_bytes().replace(b"\r\n", b"\n")  # una copia de Windows con autocrlf
        h.update(path.relative_to(root).as_posix().encode() + b"\0" + code)
    return h.hexdigest()[:16]


# La caché no puede servir un análisis que hizo otro código (p. ej., antes de cambiar un detector). No va en
# la huella del análisis porque la web la calcula igual para encontrar el precalculado (plan B): se guarda
# junto al análisis y `read_analysis` la compara. Se calcula al importar, con el código que se ejecuta.
CODE_VERSION = _code_version()


@dataclass(frozen=True)
class AnalysisOptions:
    """Lo que declara quien pide el análisis, además de la escala. Entra en la huella del análisis.

    - `swir_composite`: la composición de la SWIR; llega a la escena.
    - `main_fire_only`: excluir lo quemado lejos del incendio principal (por defecto, sí); llega a los
      detectores en su contexto.
    - `external_sources`: las fuentes externas permitidas (por defecto, ninguna); las miran los extras.
    - `date`: la fecha de la imagen, declarada como la escala; llega a la escena.
    - `time`: la hora UTC de la imagen, declarada con la fecha; llega a la escena.
    - `window`: leer solo esa caja (GeoTIFF y bandas); llega a la carga.
    - `reflectance_offset`: el offset de L2A que se suma a los DN de las bandas; llega a la carga.
    """

    swir_composite: str = DEFAULT_SWIR_COMPOSITE
    main_fire_only: bool = DEFAULT_MAIN_FIRE_ONLY
    external_sources: frozenset[ExternalSource] = frozenset()
    date: datetime.date | None = None
    time: datetime.time | None = None
    window: Window | None = None
    reflectance_offset: float = 0.0

    def __post_init__(self) -> None:
        if self.swir_composite not in SWIR_COMPOSITES:
            raise UnsupportedInput(
                f"Composición SWIR {self.swir_composite} no admitida todavía: de momento solo "
                f"{', '.join(SWIR_COMPOSITES)}."
            )
        if self.time is not None and self.date is None:
            raise UnsupportedInput(
                "La hora de la imagen va con la fecha: declara también la fecha (AAAA-MM-DD)."
            )


def parse_external_sources(names: Iterable[str]) -> frozenset[ExternalSource]:
    """Las fuentes permitidas a partir de sus nombres, con los atajos `all` y `none`."""
    allowed: set[ExternalSource] = set()
    for name in names:
        if name == "all":
            allowed.update(EXTERNAL_SOURCES)
        elif name in EXTERNAL_SOURCES:
            allowed.add(name)
        elif name != "none":
            known = ", ".join(EXTERNAL_SOURCES)
            raise UnsupportedInput(f"Fuente externa desconocida: {name}. Se admiten {known}, all y none.")
    return frozenset(allowed)


def sorted_sources(sources: Iterable[ExternalSource]) -> list[ExternalSource]:
    """Las fuentes en el orden del contrato."""
    given = set(sources)
    return [s for s in EXTERNAL_SOURCES if s in given]


def parse_date(text: str) -> datetime.date:
    """La fecha declarada, en AAAA-MM-DD (la de un `<input type="date">`)."""
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            return datetime.date.fromisoformat(text)
    except ValueError:  # p. ej., 2026-02-30
        pass
    raise UnsupportedInput(f"Fecha no válida: {text}. Va en formato AAAA-MM-DD (p. ej., 2026-07-24).")


def parse_time(text: str) -> datetime.time:
    """La hora declarada, en UTC y en HH:MM o HH:MM:SS (la de un `<input type="time">`)."""
    try:
        if re.fullmatch(r"[0-9]{2}:[0-9]{2}(:[0-9]{2})?", text):
            return datetime.time.fromisoformat(text)
    except ValueError:  # p. ej., 25:00
        pass
    raise UnsupportedInput(f"Hora no válida: {text}. Va en UTC y en formato HH:MM (p. ej., 11:20).")


def format_scale(scale_m: float | None) -> str:
    """La escala como texto estable para la huella. La web la calcula igual (src/data/)."""
    if scale_m is None:
        return ""
    return str(int(scale_m)) if float(scale_m).is_integer() else repr(float(scale_m))


def analysis_id(
    true_color: bytes, swir: bytes, scale_m: float | None, options: AnalysisOptions | None = None
) -> str:
    """Huella de las dos imágenes, la escala y las opciones: las mismas entradas dan el mismo análisis.

    Cada opción distinta de la de por defecto añade "\\0<nombre>=<valor>", en el orden de `AnalysisOptions`:
    el `str` de Python, salvo las fuentes externas, que van separadas por comas en el orden del contrato
    (p. ej., "external_sources=reference_library,ems"); la fecha sale en AAAA-MM-DD y la hora, en HH:MM:SS.
    Con las de por defecto no se añade nada, así que la huella es la que ya calcula la web
    (src/data/analysisId.ts) para encontrar el resultado precalculado.
    """
    h = hashlib.sha256(b"wildfire-v1\0")
    h.update(hashlib.sha256(true_color).digest())
    h.update(hashlib.sha256(swir).digest())
    h.update(format_scale(scale_m).encode())
    return _with_options(h, options or AnalysisOptions())


def files_id(
    files: Sequence[InputFile], scale_m: float | None, options: AnalysisOptions | None = None
) -> str:
    """La huella de cualquier entrada admitida. Un par da la de `analysis_id`, la que calcula la web. Las
    bandas, otra: cada archivo con su papel (las bandas que trae, p. ej. "B04" o "B02,B03,…,SCL"), en el
    orden en que llegan, y después la escala y las opciones como en el par."""
    found = roles(files)
    if found == PAIR_ROLES:
        return analysis_id(files[0].data, files[1].data, scale_m, options)
    h = hashlib.sha256(b"wildfire-files-v1\0")
    for role, file in zip(found, files, strict=True):
        h.update(role.encode() + b"\0" + hashlib.sha256(file.data).digest())
    h.update(format_scale(scale_m).encode())
    return _with_options(h, options or AnalysisOptions())


def _with_options(h: "hashlib._Hash", options: AnalysisOptions) -> str:
    for option in dataclasses.fields(options):
        value = getattr(options, option.name)
        if value != option.default:
            text = ",".join(sorted_sources(value)) if option.name == "external_sources" else str(value)
            h.update(f"\0{option.name}={text}".encode())
    return h.hexdigest()[:16]


def read_analysis(folder: Path) -> Analysis | None:
    """El análisis guardado en la carpeta, o None si no hay, lo hizo otro código o es de otro contrato."""
    try:
        if (folder / CODE_VERSION_FILE).read_text(encoding="utf-8") != CODE_VERSION:
            return None
        analysis = Analysis.model_validate_json((folder / ANALYSIS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return analysis if analysis.schema_version == SCHEMA_VERSION else None


def _replace_text(path: Path, text: str) -> None:
    """Quien lee ve el archivo de antes o el nuevo, nunca uno a medias. El temporal es de cada hilo: el
    ejecutor y una subida del mismo par pueden escribir a la vez."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def write_analysis(folder: Path, analysis: Analysis) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    # JSON compacto y en UTF-8, como `json.dumps` con `separators=(",", ":")`, pero 4–5 veces más rápido.
    _replace_text(folder / ANALYSIS_FILE, analysis.model_dump_json())
    # Después del JSON: si la escritura se corta antes, la carpeta no pasa por un análisis de este código.
    _replace_text(folder / CODE_VERSION_FILE, CODE_VERSION)


def has_pending_extras(analysis: Analysis) -> bool:
    return any(extra.status == "pending" for extra in analysis.extras)


def may_have_pending_extras(content: bytes) -> bool:
    """Si el texto de un `analysis.json` puede tener extras `pending`, sin validarlo (~0,1 s con 4 MB):
    `write_analysis` lo escribe compacto, así que uno pendiente sale tal cual. Puede decir que sí de más
    (si otro campo llevara ese texto), nunca que no de menos."""
    return b'"status":"pending"' in content


def _load_scene(
    files: Sequence[InputFile],
    scale_m: float | None,
    options: AnalysisOptions,
    stopwatch: Stopwatch,
) -> Scene:
    scene = load(
        files, scale_m, stopwatch, options.swir_composite, options.window, options.reflectance_offset
    )
    found = scene.acquisition_date  # la de los metadatos de adquisición, si la carga la lee
    acquisition_date, warning = _declared_date(found, options)
    if acquisition_date is found and warning is None:
        return scene
    warnings = scene.warnings if warning is None else (*scene.warnings, warning)
    return dataclasses.replace(scene, acquisition_date=acquisition_date, warnings=warnings)


def _declared_date(
    found: AcquisitionDate | None, options: AnalysisOptions
) -> tuple[AcquisitionDate | None, str | None]:
    """La fecha de la imagen con la declarada y, si no cuadran, el aviso. Como con la escala: lo que sale de
    los metadatos gana a lo declarado, con aviso. La hora declarada completa la fecha de los metadatos sin
    hora."""
    date = options.date
    declared = None if options.time is None else AcquisitionTime(utc=options.time, source="declared")
    if date is None:
        return found, None
    if found is None:
        return AcquisitionDate(value=date, source="declared", time=declared), None
    if found.value != date:
        return found, (
            f"La fecha declarada ({date}) no es la de los metadatos ({found.value}): "
            "se usa la de los metadatos."
        )
    if declared is None:
        return found, None
    if found.time is None:
        return found.model_copy(update={"time": declared}), None
    if abs(_seconds(found.time.utc) - _seconds(declared.utc)) < 60:  # la misma, a menos de un minuto
        return found, None
    return found, (
        f"La hora declarada ({declared.utc:%H:%M} UTC) no es la de los metadatos "
        f"({found.time.utc:%H:%M} UTC): se usa la de los metadatos."
    )


def _seconds(t: datetime.time) -> int:
    return t.hour * 3600 + t.minute * 60 + t.second


def _marked_extras(
    scene: Scene, allowed: frozenset[ExternalSource], saved: Sequence[Extra] | None = None
) -> list[Extra]:
    """Los extras con su marca: `pending` los que se ejecutan; los demás, `not_applicable` o como estaban.

    - En el resultado básico (sin `saved`) se mira cada uno: `not_applicable` los que ya no aplican.
    - Sobre los guardados (`saved`), para una subida que encuentra el análisis, solo se vuelve a mirar el que
      puede acabar de otra forma: el que ha fallado se relanza, y el que no aplicaba y usa una fuente externa,
      si su comprobación barata ya no dice que no. Los demás quedan como estaban.

    Detrás de uno pendiente solo se miran los permisos, que no cambian: el pendiente puede cambiar la escena
    (el registro le pone la georreferencia), así que lo demás se mira en su turno.
    """
    extras: list[Extra] = []
    for index, extra in enumerate(EXTRAS):
        entry = None if saved is None else saved[index]
        waiting = any(e.status == "pending" for e in extras)
        pending = Extra(name=extra.name, status="pending", reason=None)
        if entry is not None and not waiting:
            if entry.status == "failed":
                extras.append(pending)
                continue
            if not (entry.status == "not_applicable" and _uses_external_source(extra, allowed)):
                extras.append(entry)
                continue
        try:
            missing = check_sources(extra, allowed) if waiting else check_extra(extra, scene, allowed)
        except Exception:  # lo vuelve a mirar el ejecutor, que lo deja en `failed` con el motivo
            missing = None
        if missing is None:
            extras.append(pending)
        elif entry is not None:
            extras.append(entry)  # sigue sin aplicar: como estaba
        else:
            extras.append(Extra(name=extra.name, status="not_applicable", reason=missing.text))
    return extras


def _write_request(
    folder: Path,
    files: Sequence[InputFile],
    scale_m: float | None,
    options: AnalysisOptions,
    stored: Sequence[str],
) -> None:
    """La petición, para volver a cargar la escena si hay que terminar o relanzar sus extras.
    `_read_request` la lee. `stored`: en qué archivo de la carpeta está lo que llegó de cada archivo."""
    request = {
        "files": [{"name": f.name, "path": path} for f, path in zip(files, stored, strict=True)],
        "scale_m": scale_m,
        "swir_composite": options.swir_composite,
        "main_fire_only": options.main_fire_only,
        "external_sources": sorted_sources(options.external_sources),
        "date": None if options.date is None else options.date.isoformat(),
        "time": None if options.time is None else options.time.isoformat(),
        "window": None if options.window is None else str(options.window),
        "reflectance_offset": options.reflectance_offset,
    }
    _replace_text(folder / REQUEST_FILE, json.dumps(request, ensure_ascii=False))


def _read_request(folder: Path) -> tuple[list[InputFile], float | None, AnalysisOptions]:
    """Los archivos, la escala y las opciones que guardó `_write_request`."""
    from wildfire.inputs.window import parse_window

    request = json.loads((folder / REQUEST_FILE).read_text(encoding="utf-8"))
    options = AnalysisOptions(
        swir_composite=request["swir_composite"],
        main_fire_only=request["main_fire_only"],
        external_sources=parse_external_sources(request["external_sources"]),
        date=None if request["date"] is None else parse_date(request["date"]),
        # .get: la petición de un análisis de antes de la hora no la trae.
        time=None if request.get("time") is None else parse_time(request["time"]),
        window=None if request["window"] is None else parse_window(request["window"]),
        reflectance_offset=request["reflectance_offset"],
    )
    files = [InputFile(f["name"], (folder / f["path"]).read_bytes()) for f in request["files"]]
    return files, request["scale_m"], options


def _stored_names(files: Sequence[InputFile], scene: Scene) -> list[str]:
    """Dónde se guarda cada archivo que llegó: un par que el visor enseña tal cual, en su imagen; lo demás,
    aparte (el par GeoTIFF, en `INPUT_FILES`; las bandas, en input_0.tif, input_1.jp2…)."""
    if len(files) == 2 and roles(files) == PAIR_ROLES:
        images = (scene.true_color, scene.swir)
        return [
            IMAGE_FILES[role] if image.data == file.data else INPUT_FILES[role]
            for role, file, image in zip(PAIR_ROLES, files, images, strict=True)
        ]
    return [
        f"{BAND_INPUT_PREFIX}{i}.{'jp2' if band_format(f) == 'jp2' else 'tif'}" for i, f in enumerate(files)
    ]


def run_basic(
    files: Sequence[InputFile],
    scale_m: float | None,
    folder: Path,
    stopwatch: Stopwatch | None = None,
    options: AnalysisOptions | None = None,
) -> tuple[Analysis, Scene]:
    """El resultado básico: analiza los archivos (un par o las bandas) y escribe la carpeta, con los extras
    en `pending` o `not_applicable`. Devuelve también la escena, para el ejecutor. Mide cada etapa, la
    escritura incluida.

    Quien lee los archivos del disco pasa el cronómetro ya arrancado, para que el total vaya
    desde los archivos en disco hasta la carpeta escrita (ADR 0007).
    """
    stopwatch = stopwatch or Stopwatch()
    options = options or AnalysisOptions()
    fingerprint = files_id(files, scale_m, options)
    scene = _load_scene(files, scale_m, options, stopwatch)
    images = Images(
        true_color=ImageRef(
            path=IMAGE_FILES["true_color"], width=scene.true_color.width, height=scene.true_color.height
        ),
        swir=ImageRef(path=IMAGE_FILES["swir"], width=scene.swir.width, height=scene.swir.height),
    )
    analysis = analyze(
        scene,
        analysis_id=fingerprint,
        images=images,
        stopwatch=stopwatch,
        main_fire_only=options.main_fire_only,
    )
    analysis = analysis.model_copy(
        update={
            "external_sources": sorted_sources(options.external_sources),
            "extras": _marked_extras(scene, options.external_sources),
        }
    )
    with stopwatch.stage("write"):
        folder.mkdir(parents=True, exist_ok=True)
        for role, image in (("true_color", scene.true_color), ("swir", scene.swir)):
            (folder / IMAGE_FILES[role]).write_bytes(image.data)
        stored = _stored_names(files, scene)
        for file, name in zip(files, stored, strict=True):
            if name not in IMAGE_FILES.values():
                (folder / name).write_bytes(file.data)
        _write_request(folder, files, scale_m, options, stored)
        write_analysis(folder, analysis)
    # Se reescribe el JSON (es pequeño) con los tiempos finales, la escritura incluida.
    timings = analysis.timings.model_copy(
        update={"write": stopwatch.seconds["write"], "total": stopwatch.elapsed()}
    )
    analysis = analysis.model_copy(update={"timings": timings})
    write_analysis(folder, analysis)
    return analysis, scene


# Lo que un extra no cambia: lo del ejecutor y lo de la petición. Así, un extra que vuelve a analizar la
# escena (el registro) no se lleva por delante el estado de los extras ni los tiempos del resultado básico.
KEPT_BY_EXECUTOR = ("id", "timings", "extras", "external_sources")


def _over_budget(seconds: float, budget_s: float | None) -> str | None:
    if budget_s is None or seconds <= budget_s:
        return None
    took = format_number(round(seconds, 1))
    return f"ha tardado {took} s, más que su presupuesto ({format_number(budget_s)} s)"


def run_extras(folder: Path, scene: Scene, analysis: Analysis, options: AnalysisOptions) -> Analysis:
    """El ejecutor de los extras (ADR 0008): los pendientes, en el orden del registro, uno tras otro.

    Tras cada uno reescribe el análisis de forma atómica, con su estado, su motivo y sus segundos. Un extra
    que lanza una excepción queda `failed` y se sigue con el siguiente: el resultado básico nunca se pierde.
    Es el único que escribe en la carpeta después del resultado básico, salvo la subida que relanza extras,
    que antes los marca (`marked_for_retry`) con el mismo cerrojo de la API.
    """
    context = ExtraContext(folder=folder, main_fire_only=options.main_fire_only)
    for index, (extra, entry) in enumerate(zip(EXTRAS, analysis.extras, strict=True)):
        if entry.status != "pending":
            continue
        start = time.perf_counter()
        try:
            outcome = check_extra(extra, scene, options.external_sources) or extra.run(
                scene, analysis, context
            )
        except Exception as e:  # cualquier fallo de un extra, para que no tumbe a los demás
            logger.exception("El extra %s ha fallado", extra.name)
            outcome = e
        seconds = time.perf_counter() - start
        if isinstance(outcome, Exception):
            reason = f"{type(outcome).__name__}: {outcome}"
            entry = Extra(name=extra.name, status="failed", reason=reason, seconds=seconds)
        elif isinstance(outcome, NotApplicable):
            entry = Extra(name=extra.name, status="not_applicable", reason=outcome.text, seconds=seconds)
        else:
            scene = outcome.scene or scene
            kept = {key: getattr(analysis, key) for key in KEPT_BY_EXECUTOR}
            analysis = outcome.analysis.model_copy(update=kept)
            reason = _over_budget(seconds, extra.budget_s)
            entry = Extra(name=extra.name, status="done", reason=reason, seconds=seconds)
        extras = list(analysis.extras)
        extras[index] = entry
        analysis = analysis.model_copy(update={"extras": extras})
        write_analysis(folder, analysis)
    return analysis


def run_analysis(
    files: Sequence[InputFile],
    scale_m: float | None,
    folder: Path,
    stopwatch: Stopwatch | None = None,
    options: AnalysisOptions | None = None,
) -> Analysis:
    """El análisis entero: el resultado básico y después los extras, esperando a que terminen todos.

    Lo usan la CLI y el precálculo; la API escribe el básico y deja los extras en segundo plano.
    """
    options = options or AnalysisOptions()
    analysis, scene = run_basic(files, scale_m, folder, stopwatch, options)
    return run_extras(folder, scene, analysis, options)


def resume_analysis(folder: Path) -> Analysis:
    """Termina los extras `pending` del análisis guardado en la carpeta: los que se quedaron sin ejecutor
    (p. ej., se reinició el servidor) o los que una subida marcó para relanzarlos (`marked_for_retry`).

    Sobre lo guardado, sin rehacer el resultado básico: lo que se ve sigue en pie, el mapa incluido, hasta que
    cada extra reescribe el análisis. Cada uno encuentra la escena que le dejaron los anteriores
    (`_saved_scene`).
    """
    saved = read_analysis(folder)
    if saved is None:
        raise FileNotFoundError(f"No hay un análisis de este código en {folder} que terminar")
    scene, options = _saved_scene(folder, saved)
    return run_extras(folder, scene, saved, options)


def _saved_scene(folder: Path, saved: Analysis) -> tuple[Scene, AnalysisOptions]:
    """La escena con la que siguen los extras de lo guardado, y las opciones de su petición.

    Es la de las imágenes y la petición de la carpeta, con la georreferencia del análisis si la carga no la
    trae: la que le puso el registro. El registro es el único extra que cambia la escena, y solo le pone la
    georreferencia, que se guarda en el análisis (ADR 0009). Así no hay que repetir ningún extra para llegar a
    la escena que le dejaron los anteriores.
    """
    files, scale_m, options = _read_request(folder)
    scene = _load_scene(files, scale_m, options, Stopwatch())
    geo = saved.georeference
    if geo is None or scene.georeference is not None:
        return scene, options
    located = Georeference(
        crs=geo.crs,
        transform=geo.transform,
        source=geo.source,
        residual_m=geo.residual_m,
        inliers=geo.inliers,
        reference_scene=geo.reference_scene,
    )
    return dataclasses.replace(scene, georeference=located), options


def marked_for_retry(folder: Path, saved: Analysis) -> Analysis | None:
    """Lo guardado en la carpeta, con `pending` en los extras que pueden acabar de otra forma, si hay alguno;
    si no, None. Es para una subida que encuentra el análisis guardado: relanzarlos (`resume_analysis`) es
    cosa de quien llama.

    Puede acabar de otra forma uno que ha fallado, o uno que no aplicaba y ahora sí: su comprobación barata,
    sobre la escena que le dejan los anteriores (`_saved_scene`), ya no dice que no. P. ej., se ha preparado
    la biblioteca de referencia o se ha bajado la escena anterior de la caja de la imagen. Tras «no reconozco
    la zona» dice que sí mientras la biblioteca esté preparada, porque no sabe si se le ha añadido la zona: se
    relanza en cada subida. Lo de no aplicar solo puede cambiar en los extras que usan una fuente externa; lo
    demás sale de la petición y del código, y si cambian, cambia la huella o `code_version.txt`. Sin ninguno
    de los dos casos, ni se carga la escena.
    """
    allowed = frozenset(saved.external_sources)
    if not any(
        entry.status == "failed"
        or (entry.status == "not_applicable" and _uses_external_source(extra, allowed))
        for extra, entry in zip(EXTRAS, saved.extras, strict=True)
    ):
        return None
    try:
        scene, _ = _saved_scene(folder, saved)
    except Exception:  # se cargó bien con este mismo código: si ahora no, la subida devuelve lo guardado
        logger.exception("No se ha podido volver a cargar la escena de %s", folder.name)
        return None
    extras = _marked_extras(scene, allowed, saved.extras)
    if not any(entry.status == "pending" for entry in extras):
        return None
    return saved.model_copy(update={"extras": extras})


def _uses_external_source(extra: ExtraPiece, allowed: frozenset[ExternalSource]) -> bool:
    """Si el extra lee alguna fuente externa y tiene permiso para todas las que necesita."""
    return bool(extra.requirements.external_sources) and check_sources(extra, allowed) is None
