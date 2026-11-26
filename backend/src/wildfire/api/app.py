"""API: analizar un par o las bandas, recuperar un análisis y servir sus archivos, el fondo y el relieve.

En modo demo, el mismo proceso sirve también la web compilada y los resultados precalculados.
"""

import hashlib
import os
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from wildfire.core.detectors import DEFAULT_MAIN_FIRE_ONLY
from wildfire.core.models import Analysis
from wildfire.core.scene import DEFAULT_SWIR_COMPOSITE
from wildfire.inputs import InputFile, UnsupportedInput
from wildfire.inputs.png_pair import MAX_SCALE_M, MIN_SCALE_M
from wildfire.inputs.window import FORMAT_HINT, parse_window
from wildfire.pipeline import (
    ANALYSIS_FILE,
    EXTERNAL_SOURCES_TEXT,
    AnalysisOptions,
    files_id,
    has_pending_extras,
    marked_for_retry,
    may_have_pending_extras,
    parse_date,
    parse_external_sources,
    parse_time,
    read_analysis,
    resume_analysis,
    run_basic,
    run_extras,
    write_analysis,
)

DEFAULT_RESULTS_DIR = Path(__file__).resolve().parents[3] / "results"
# El fondo de mapa sin conexión: la ortofoto PNOA en PMTiles de `scripts/descargar_fondo.py`, fuera de git.
DEFAULT_BASEMAP_FILE = Path(__file__).resolve().parents[4] / "data" / "external" / "fondo" / "pnoa.pmtiles"
# El relieve de la vista 3D sin conexión: el Copernicus DEM en PMTiles de `scripts/descargar_relieve.py`.
DEFAULT_TERRAIN_FILE = (
    Path(__file__).resolve().parents[4] / "data" / "external" / "relieve" / "relieve.pmtiles"
)
# Los resultados precalculados (plan B y galería), donde los deja `wildfire precompute`.
DEFAULT_PRECOMPUTED_DIR = Path(__file__).resolve().parents[4] / "frontend" / "public" / "results"
ID_PATTERN = re.compile(r"^[0-9a-f]{16}$")
FILE_PATTERN = re.compile(r"^[a-z0-9_]+\.(png|jpg|jpeg|webp|json)$")


def results_dir_from_env() -> Path:
    return Path(os.environ.get("WILDFIRE_RESULTS_DIR", DEFAULT_RESULTS_DIR))


def basemap_file_from_env() -> Path:
    return Path(os.environ.get("WILDFIRE_BASEMAP", DEFAULT_BASEMAP_FILE))


def terrain_file_from_env() -> Path:
    return Path(os.environ.get("WILDFIRE_TERRAIN", DEFAULT_TERRAIN_FILE))


def pmtiles_response(path: Path, missing: str) -> Response:
    """Un PMTiles sin conexión para la web, que lo lee a trozos (Range): FileResponse los sirve con 206. Sin
    el archivo, 404 con `missing`; se sirve en cuanto aparece."""
    if not path.is_file():
        raise HTTPException(status_code=404, detail=missing)
    return FileResponse(path, media_type="application/octet-stream")


def create_app(
    results_dir: Path | None = None,
    web_dir: Path | None = None,
    basemap_file: Path | None = None,
    precomputed_dir: Path = DEFAULT_PRECOMPUTED_DIR,
    terrain_file: Path | None = None,
) -> FastAPI:
    results = results_dir or results_dir_from_env()
    basemap = basemap_file or basemap_file_from_env()
    terrain = terrain_file or terrain_file_from_env()
    app = FastAPI(
        title="wildfire",
        version="0.1.0",
        description="Detecta y caracteriza un incendio a partir de dos imágenes Sentinel-2.",
    )
    # Los análisis con un ejecutor de extras en marcha en este proceso. Un análisis con extras `pending`
    # que no está aquí se quedó sin ejecutor (p. ej., se reinició el servidor) y se relanza al pedirlo.
    running: set[str] = set()
    lock = threading.Lock()

    def claim(id_: str) -> bool:
        with lock:
            if id_ in running:
                return False
            running.add(id_)
            return True

    def release(id_: str) -> None:
        with lock:
            running.discard(id_)

    def then_release(id_: str, job: Callable[[], object]) -> None:
        try:
            job()
        finally:
            release(id_)

    def resume_in_background(folder: Path, id_: str, tasks: BackgroundTasks) -> None:
        """Termina después de responder los extras pendientes de lo guardado (`resume_analysis`), sin
        rehacer el resultado básico. Quien llama ya lo reclamó."""
        tasks.add_task(then_release, id_, lambda: resume_analysis(folder))

    def resume_if_orphaned(folder: Path, analysis: Analysis | None, tasks: BackgroundTasks) -> None:
        if analysis is not None and has_pending_extras(analysis) and claim(analysis.id):
            resume_in_background(folder, analysis.id, tasks)

    def bring_up_to_date(folder: Path, saved: Analysis, tasks: BackgroundTasks) -> Analysis:
        """Lo guardado, para una subida que lo encuentra: relanza los extras pendientes sin ejecutor o, si no
        hay, los que ahora pueden acabar de otra forma (`marked_for_retry`), por el mismo camino."""
        if has_pending_extras(saved):
            resume_if_orphaned(folder, saved, tasks)
            return saved
        marked = marked_for_retry(folder, saved)
        if marked is None or not claim(saved.id):
            return saved
        try:
            # En disco antes de responder: la web consulta `analysis.json` y sigue mientras vea `pending`.
            write_analysis(folder, marked)
        except BaseException:
            release(saved.id)
            raise
        resume_in_background(folder, saved.id, tasks)
        return marked

    def folder_of(id_: str) -> Path:
        if not ID_PATTERN.match(id_):
            raise HTTPException(status_code=404, detail="No existe ese análisis.")
        return results / id_

    @app.post("/api/analyses", response_model=Analysis, operation_id="create_analysis")
    async def create_analysis(
        tasks: BackgroundTasks,
        external_sources: Annotated[
            list[str],
            Form(
                default_factory=list,
                description=f"Fuentes externas permitidas, una por campo: {EXTERNAL_SOURCES_TEXT}, o los "
                "atajos all y none. Por defecto, ninguna",
            ),
        ],
        true_color: Annotated[
            UploadFile | None, File(description="Imagen True Color (B04-B03-B02), con `swir`")
        ] = None,
        swir: Annotated[
            UploadFile | None, File(description="Imagen SWIR (B12-B8A-B04), con `true_color`")
        ] = None,
        files: Annotated[
            list[UploadFile] | None,
            File(
                description="En vez del par: las bandas en bruto, un GeoTIFF multibanda o un TIFF o JP2 por "
                "banda, uno por campo"
            ),
        ] = None,
        # El rango sale en el OpenAPI, y de ahí lo lee la web; lo mira la carga (`check_scale`), que da su 422
        # de una línea, el mismo texto en todas las entradas.
        scale_m: Annotated[
            float | None,
            Form(
                description="Metros por píxel, si se conocen",
                json_schema_extra={"minimum": MIN_SCALE_M, "maximum": MAX_SCALE_M},
            ),
        ] = None,
        swir_composite: Annotated[
            str, Form(description="Composición de la SWIR; de momento solo se admite B12-B8A-B04")
        ] = DEFAULT_SWIR_COMPOSITE,
        main_fire_only: Annotated[
            bool,
            Form(
                description="Solo el incendio principal: lo quemado a más de 5 km se excluye y se cuenta "
                "en un aviso. Con false no se excluye nada"
            ),
        ] = DEFAULT_MAIN_FIRE_ONLY,
        date: Annotated[str | None, Form(description="Fecha de la imagen (AAAA-MM-DD), si se conoce")] = None,
        time: Annotated[
            str | None,
            Form(
                description="Hora UTC de la imagen (HH:MM), si se conoce; va con la fecha. Sin ella, la de "
                "los metadatos o la de paso de Sentinel-2 por la zona, aproximada"
            ),
        ] = None,
        window: Annotated[
            str | None, Form(description=f"Leer solo una caja (GeoTIFF y bandas). {FORMAT_HINT}")
        ] = None,
        reflectance_offset: Annotated[
            float,
            Form(
                description="Offset de L2A que se suma a los DN de las bandas: −1000 en un .SAFE de "
                "baseline ≥ 04.00"
            ),
        ] = 0.0,
    ) -> Analysis:
        if (true_color is None) != (swir is None) or (true_color is None) == (not files):
            raise HTTPException(
                status_code=422,
                detail="Se envía el par (true_color y swir) o la lista de bandas (files), no las dos.",
            )
        uploads = [true_color, swir] if true_color is not None and swir is not None else files or []
        inputs = [InputFile(u.filename or f"archivo_{i}", await u.read()) for i, u in enumerate(uploads)]
        try:
            options = AnalysisOptions(
                swir_composite=swir_composite,
                main_fire_only=main_fire_only,
                external_sources=parse_external_sources(external_sources),
                date=None if date is None else parse_date(date),
                time=None if time is None else parse_time(time),
                window=None if window is None else parse_window(window),
                reflectance_offset=reflectance_offset,
            )
            folder = results / files_id(inputs, scale_m, options)
            cached = read_analysis(folder)
            if cached is not None:
                # En el pool: puede cargar la escena para volver a mirar un extra.
                return await run_in_threadpool(bring_up_to_date, folder, cached, tasks)
            analysis, scene = await run_in_threadpool(run_basic, inputs, scale_m, folder, options=options)
        except UnsupportedInput as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        # Los extras, en segundo plano: la respuesta es el resultado básico (ADR 0007 y 0008).
        if has_pending_extras(analysis) and claim(analysis.id):
            tasks.add_task(then_release, analysis.id, lambda: run_extras(folder, scene, analysis, options))
        return analysis

    @app.get("/api/analyses/{analysis_id}", response_model=Analysis, operation_id="get_analysis")
    def get_analysis(analysis_id: str, tasks: BackgroundTasks) -> Analysis:
        folder = folder_of(analysis_id)
        analysis = read_analysis(folder)
        if analysis is None:
            raise HTTPException(status_code=404, detail="No existe ese análisis.")
        resume_if_orphaned(folder, analysis, tasks)
        return analysis

    @app.get("/api/analyses/{analysis_id}/{filename}", include_in_schema=False)
    def get_analysis_file(
        analysis_id: str, filename: str, tasks: BackgroundTasks, request: Request
    ) -> Response:
        folder = folder_of(analysis_id)
        path = folder / filename
        if not FILE_PATTERN.match(filename) or not path.is_file():
            raise HTTPException(status_code=404, detail="No existe ese archivo.")
        if filename != ANALYSIS_FILE:
            return FileResponse(path)
        # La web consulta el análisis por aquí mientras el ejecutor lo reemplaza: se lee de una vez, porque
        # FileResponse lo mide antes de abrirlo y entre medias puede cambiar. Solo se valida si le quedan
        # extras pendientes y no hay ejecutor en marcha.
        content = path.read_bytes()
        if analysis_id not in running and may_have_pending_extras(content):
            resume_if_orphaned(folder, read_analysis(folder), tasks)
        # La web lo pide cada segundo mientras llegan los extras, y con Ávila-Madrid en el mapa pesa 22,5 MB.
        # Con su ETag, sin cambios responde 304 sin cuerpo: ni se baja ni se vuelve a leer.
        etag = f'"{hashlib.blake2b(content, digest_size=12).hexdigest()}"'
        headers = {"ETag": etag, "Cache-Control": "no-cache"}
        if etag in (tag.strip() for tag in request.headers.get("if-none-match", "").split(",")):
            return Response(status_code=304, headers=headers)
        return Response(content, media_type="application/json", headers=headers)

    @app.get("/api/basemap.pmtiles", include_in_schema=False)
    def get_basemap() -> Response:
        # Sin el archivo, la web pasa al siguiente fondo de su lista.
        return pmtiles_response(basemap, "No hay fondo de mapa sin conexión.")

    @app.get("/api/terrain.pmtiles", include_in_schema=False)
    def get_terrain() -> Response:
        # Sin el archivo, la web pasa a las teselas de relieve en línea.
        return pmtiles_response(terrain, "No hay relieve sin conexión.")

    @app.get("/api/health", operation_id="health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    if web_dir is not None:
        if not (web_dir / "index.html").exists():
            raise FileNotFoundError(
                f"No hay web compilada en {web_dir}: ejecuta `make demo` o `npm run build`."
            )
        # Antes que la copia de la web compilada: así `make serve`, que no compila, los sirve al día.
        if precomputed_dir.is_dir():
            app.mount("/results", StaticFiles(directory=precomputed_dir), name="results")
        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")

    return app
