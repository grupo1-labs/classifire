"""Análisis de una escena: recorre el registro de detectores y mide cada detección."""

from collections.abc import Sequence
from dataclasses import replace
from typing import cast

import numpy as np
import numpy.typing as npt
from scipy import ndimage as ndi  # pyright: ignore[reportMissingTypeStubs]

from wildfire.core import models
from wildfire.core.detectors import (
    CONTEXT_REGISTRY,
    DEFAULT_MAIN_FIRE_ONLY,
    LEVEL_CODES,
    REGISTRY,
    ContextDetection,
    Detection,
    DetectionContext,
    Detector,
    NotApplicable,
    check_requirements,
)
from wildfire.core.detectors.base import FarFire
from wildfire.core.detectors.burned_area import (
    _fire_components,  # pyright: ignore[reportPrivateUsage]
)
from wildfire.core.measures import LONLAT_DECIMALS, PIXEL_DECIMALS, area_measure, area_range, measure
from wildfire.core.measures.fire_perimeter import CLOSING_M, MIN_PART_HA, fire_perimeter
from wildfire.core.measures.ground import Ground, ground_of
from wildfire.core.measures.vectorize import Polygon, mask_to_polygons, stripes, to_coordinates
from wildfire.core.models import (
    SCHEMA_VERSION,
    Analysis,
    ContextKind,
    ContextLayer,
    Extra,
    Grid,
    Images,
    InputQuality,
    Layer,
    LayerKind,
    MultiPolygon,
    QualityItem,
    Source,
    Timings,
)
from wildfire.core.overpass import with_overpass_time
from wildfire.core.scene import ASSUMED_SCALE_M, Georeference, Render, RenderName, RenderStatus, Scene
from wildfire.core.timing import Stopwatch

RENDER_NAMES: dict[RenderName, str] = {
    "linear": "lineal ×2,5",
    "hcv": "HighlightCompress",
    "hoc": "Highlight Optimized",
    "cb_optimized": "L2A optimizado",
}
RENDER_STATUS: dict[RenderStatus, str] = {"detected": "✔ detectado", "assumed": "≈ supuesto"}
# El fuego activo a más de esto de las partes del perímetro del incendio sale de su capa con «Solo el
# incendio principal», también el de nivel alto, que el área quemada guarda porque ancla (`far_fire_pixels`).
# 16 oct: en Ávila-Madrid, un tejado a 40 km del incendio salía como fuego de nivel alto; los focos de
# delante del frente, bajo el humo, estaban a menos de 7 km.
FAR_FIRE_KM = 10.0
# La máscara de lo quemado se reduce así para medir la distancia: en Ávila-Madrid (61 Mpx), 4 px son ~50 m.
_FAR_FIRE_STEP = 4
RENDER_NOTE = "La reflectancia sale de invertir el render de cada imagen: ✔ detectado en ella, ≈ supuesto."
JPEG_NOTE = "JPEG: la extensión del fuego activo es poco fiable."


def format_number(x: float) -> str:
    """Número en castellano: coma decimal y sin ceros sobrantes."""
    return f"{x:g}".replace(".", ",")


_M = format_number(ASSUMED_SCALE_M)
# La ficha, junto a "✖ falta", y el aviso del panel.
ASSUMED_SCALE_NOTE = f"Se suponen {_M} m/px solo para los filtros; las medidas van en píxeles."
NO_SCALE_WARNING = f"Sin escala: se suponen {_M} m/px solo para los filtros; las medidas van en píxeles."


# La escala declarada que se aparta más de esto de la de la georreferencia no cuadra (ADR 0009).
SCALE_TOLERANCE = 0.05
GEOREFERENCE_ORIGIN = {"file": "del archivo", "declared": "declarada"}
# Con las bandas no llega ninguna imagen: las que se ven se generan con los renders por defecto de Copernicus
# Browser ("Bandas en bruto").
BANDS_IMAGES_NOTE = (
    "Las imágenes que se ven están generadas a partir de las bandas: la True Color con el L2A optimizado y "
    "la SWIR (B12-B8A-B04) con hcv, los renders por defecto de Copernicus Browser."
)
REGISTRATION_NOTE = (
    "Situada en el mapa comparándola con una escena nuestra. El residuo es el de los puntos emparejados: "
    "no es el error de la posición."
)


def _render_text(render: Render | None) -> str:
    if render is None:
        return "desconocido"
    return f"{RENDER_NAMES[render.name]} ({RENDER_STATUS[render.status]})"


def input_quality(scene: Scene) -> InputQuality:
    """Ficha de la entrada: qué sabemos de lo que nos dieron."""
    size_note = None
    measured = scene.radiometry == "measured"
    if measured and scene.true_color.width == 2 * scene.width:
        size_note = (
            f"La True Color se enseña a 10 m ({scene.true_color.width}×{scene.true_color.height} px); "
            "el análisis va a 20 m."
        )
    elif (scene.true_color.width, scene.true_color.height) != (scene.width, scene.height):
        size_note = (
            f"La True Color llegó a {scene.true_color.width}×{scene.true_color.height} px "
            "y se reescaló a la cuadrícula de la SWIR."
        )
    formats = sorted({scene.true_color.format.upper(), scene.swir.format.upper()})
    if measured:
        render = QualityItem(status="known", value="bandas originales", note=BANDS_IMAGES_NOTE)
    else:
        renders = {"True Color": scene.true_color_render, "SWIR": scene.swir_render}
        assumed = scene.true_color_render_assumed or scene.swir_render_assumed
        render = QualityItem(
            status="approximate" if assumed else "known",
            value=" · ".join(f"{image}: {_render_text(r)}" for image, r in renders.items()),
            note=RENDER_NOTE,
        )
    geo, ground = scene.georeference, ground_of(scene)
    if geo is not None and ground is not None:  # gana a la declarada (ADR 0009)
        scale = QualityItem(
            status="approximate" if geo.source == "registration" else "known",
            value=f"{format_number(round(ground.scale_m, 2))} m/px",
            note="Sale de la georreferencia: la media de los dos lados del píxel del centro.",
        )
    elif scene.scale_m is None:
        scale = QualityItem(status="missing", value=None, note=ASSUMED_SCALE_NOTE)
    else:
        scale = QualityItem(status="known", value=f"{format_number(scene.scale_m)} m/px", note=None)
    return InputQuality(
        size=QualityItem(status="known", value=f"{scene.width}×{scene.height} px", note=size_note),
        format=QualityItem(status="known", value=" + ".join(formats), note=JPEG_NOTE if scene.jpeg else None),
        render=render,
        scale=scale,
        georeference=_georeference_item(geo),
    )


def _georeference_item(geo: Georeference | None) -> QualityItem:
    """Dónde está la imagen y de dónde sale. Del registro, sin su CRS: el del ajuste no es el de origen."""
    if geo is None:
        return QualityItem(
            status="missing", value=None, note="Sin coordenadas: el resultado no se sitúa en el mapa."
        )
    if geo.source == "registration":
        assert geo.residual_m is not None  # el registro siempre lo trae (Georeference)
        value = (
            f"registro contra {geo.reference_scene}, residuo {format_number(round(geo.residual_m))} m, "
            f"{geo.inliers} inliers"
        )
        return QualityItem(status="approximate", value=value, note=REGISTRATION_NOTE)
    return QualityItem(status="known", value=f"{geo.crs}, {GEOREFERENCE_ORIGIN[geo.source]}", note=None)


def _ground_warnings(geo: Georeference, declared_m: float | None, ground: Ground) -> list[str]:
    """Con georreferencia: la escala declarada que se aparta más de un 5 % de la suya, y el residuo del
    registro que pasa de un píxel."""
    warnings: list[str] = []
    scale = ground.scale_m
    if declared_m is not None and abs(declared_m - scale) > SCALE_TOLERANCE * scale:
        warnings.append(
            f"La escala declarada ({format_number(declared_m)} m/px) no cuadra con la de la georreferencia "
            f"({format_number(round(scale, 2))} m/px): se usa la de la georreferencia."
        )
    if geo.residual_m is not None and geo.residual_m > scale:
        warnings.append(
            f"El registro deja un residuo de {format_number(round(geo.residual_m))} m, más que un píxel "
            f"({format_number(round(scale))} m): la posición en el mapa puede desviarse más."
        )
    return warnings


def _georeference(geo: Georeference, ground: Ground, width: int, height: int) -> models.Georeference:
    """La del contrato: la de la escena y las cuatro esquinas de la imagen en lon/lat."""
    corners = ground.lonlat(np.array([[0.0, 0.0], [width, 0.0], [width, height], [0.0, height]]))
    (c0, c1, c2, c3) = (tuple(c) for c in corners.tolist())
    return models.Georeference(
        source=geo.source,
        crs=geo.crs,
        transform=geo.transform,
        corners_lonlat=(c0, c1, c2, c3),
        residual_m=geo.residual_m,
        inliers=geo.inliers,
        reference_scene=geo.reference_scene,
    )


def context_layer(kind: ContextKind, found: ContextDetection | NotApplicable, scene: Scene) -> ContextLayer:
    """Una capa de contexto del contrato: el contorno de su máscara en píxeles y, con georreferencia, en
    lon/lat, y su área con la horquilla de mover el borde 1 px. Se mide por franjas, como las capas
    (`measure`)."""
    if isinstance(found, NotApplicable):
        return ContextLayer(
            kind=kind,
            method="",
            status="not_applicable",
            reason=found.reason,
            pixel=None,
            lonlat=None,
            area=None,
            warnings=[],
        )
    ground, has_image = ground_of(scene), scene.has_image
    polygons: list[Polygon] = []
    pixels = low = high = 0
    for window in stripes(found.mask):
        part = found.mask[window]
        polygons += mask_to_polygons(part, (int(window[1].start), int(window[0].start)))
        eroded, dilated = area_range(part, has_image[window])
        pixels, low, high = pixels + int(np.count_nonzero(part)), low + eroded, high + dilated
    scale = scene.scale_m
    pixel_area = ground.pixel_area_m2 if ground is not None else None if scale is None else scale**2
    lonlat = None
    if ground is not None:
        lonlat = MultiPolygon(coordinates=to_coordinates(ground.polygons_lonlat(polygons), LONLAT_DECIMALS))
    return ContextLayer(
        kind=kind,
        method=found.method,
        status="ok",
        reason=None,
        pixel=MultiPolygon(coordinates=to_coordinates(polygons, PIXEL_DECIMALS)),
        lonlat=lonlat,
        area=area_measure(pixels, pixel_area, (low, high)),
        warnings=list(found.warnings),
    )


def _center(corners: Sequence[models.Position]) -> models.Position:
    """El centro de la imagen en lon/lat: la media de sus cuatro esquinas."""
    lon, lat = np.mean(np.array(corners), axis=0).tolist()
    return lon, lat


def far_fire_pixels(
    fire: npt.NDArray[np.bool_], burned: npt.NDArray[np.bool_], scale_m: float | None
) -> npt.NDArray[np.intp]:
    """Los píxeles de `_far_fire_pieces`."""
    return _far_fire_pieces(fire, burned, scale_m)[0]


def _far_fire_pieces(
    fire: npt.NDArray[np.bool_], burned: npt.NDArray[np.bool_], scale_m: float | None
) -> tuple[npt.NDArray[np.intp], int]:
    """Los píxeles (por su índice plano) de los trozos de fuego activo (8-vecindad) que están enteros a más de
    FAR_FIRE_KM de las partes del perímetro del incendio, y cuántos son. Esas partes son las del área quemada
    `burned` de 50 ha o más tras el cierre de 150 m, como en `fire_perimeter`: un tejado que sale como
    quemado y ancla trocitos alrededor no es el incendio. Sin escala, o sin una parte así, ninguno: no se
    adivina.

    La distancia se mide en la máscara reducida _FAR_FIRE_STEP veces, que sale de la lista de píxeles de lo
    quemado, y los trozos de fuego, de la suya: recorrer la imagen entera varias veces costaba 0,9 s en
    Ávila-Madrid; así, unas décimas."""
    empty = np.zeros(0, np.intp), 0
    fire_pixels = np.flatnonzero(fire)
    if scale_m is None or not fire_pixels.size:
        return empty
    burned_pixels = np.flatnonzero(burned)
    if not burned_pixels.size:
        return empty
    step = _FAR_FIRE_STEP
    height, width = burned.shape
    small = np.zeros((-(-height // step), -(-width // step)), np.bool_)
    rows, cols = np.divmod(burned_pixels, width)
    small[rows // step, cols // step] = True
    cell_m = step * scale_m
    closing = max(1, round(CLOSING_M / cell_m))
    closed = small | cast(
        npt.NDArray[np.bool_],
        ndi.binary_closing(small, iterations=closing),  # pyright: ignore[reportUnknownMemberType]
    )
    parts, _ = cast(
        tuple[npt.NDArray[np.int32], int],
        ndi.label(closed, structure=np.ones((3, 3), np.bool_)),  # pyright: ignore[reportUnknownMemberType]
    )
    big = np.bincount(parts.ravel()) * cell_m**2 / 1e4 >= MIN_PART_HA
    big[0] = False
    if not big.any():
        return empty
    distance_px = cast(
        npt.NDArray[np.float64],
        ndi.distance_transform_edt(~big[parts]),  # pyright: ignore[reportUnknownMemberType]
    )
    pieces = _fire_components(fire_pixels, fire.shape)  # el trozo de cada píxel de la lista, desde 0
    rows, cols = np.divmod(fire_pixels, width)
    nearest = np.full(int(pieces.max()) + 1, np.inf)
    np.minimum.at(nearest, pieces, distance_px[rows // step, cols // step] * cell_m)
    far = nearest > FAR_FIRE_KM * 1000
    return fire_pixels[far[pieces]], int(far.sum())


def _very_far_fire_warning(components: int, pixels: int) -> str:
    """El fuego activo que sale por estar a más de FAR_FIRE_KM del incendio principal, p. ej. «1 trozo de
    fuego activo (12 px) a más de 10 km del incendio principal». Va en la capa del fuego activo."""
    trozos = "1 trozo" if components == 1 else f"{components} trozos"
    return f"{trozos} de fuego activo ({pixels} px) a más de {FAR_FIRE_KM:g} km del incendio principal"


def run_detectors(
    scene: Scene,
    *,
    stopwatch: Stopwatch,
    main_fire_only: bool = DEFAULT_MAIN_FIRE_ONLY,
    detectors: Sequence[Detector] = REGISTRY,
) -> list[tuple[Detector, Detection | NotApplicable]]:
    """Lo que dice cada detector, en el orden del registro: cada uno recibe lo que han detectado los
    anteriores. El fuego activo lejos del incendio principal, el que dice el área quemada y el que está a más
    de FAR_FIRE_KM de su perímetro, sale de su capa con un aviso (glosario, «Incendio principal»): por eso se
    mide al final. Lo usan `analyze` y las pruebas que comparan los contornos con las máscaras."""
    results: list[tuple[Detector, Detection | NotApplicable]] = []
    detections: dict[LayerKind, Detection] = {}
    for detector in detectors:
        context = DetectionContext(main_fire_only=main_fire_only, detections=dict(detections))
        with stopwatch.stage("detectors"):
            result = check_requirements(detector, scene) or detector.detect(scene, context)
        results.append((detector, result))
        if isinstance(result, Detection):
            detections[detector.kind] = result
            fire = detections.get("active_fire")
            if result.far_fire is not None and fire is not None:
                trimmed = fire.without(result.far_fire)
                results = [(d, trimmed if r is fire else r) for d, r in results]
                detections["active_fire"] = trimmed
    fire, burned = detections.get("active_fire"), detections.get("burned_area")
    if main_fire_only and fire is not None and burned is not None:
        with stopwatch.stage("detectors"):
            far, pieces = _far_fire_pieces(fire.mask, burned.mask, scene.scale_m)
        if far.size:
            trimmed = fire.without(FarFire(far, _very_far_fire_warning(pieces, int(far.size))))
            results = [(d, trimmed if r is fire else r) for d, r in results]
    return results


def analyze(
    scene: Scene,
    *,
    analysis_id: str,
    images: Images,
    stopwatch: Stopwatch,
    main_fire_only: bool = DEFAULT_MAIN_FIRE_ONLY,
    detectors: Sequence[Detector] = REGISTRY,
) -> Analysis:
    """Resultado básico de una escena. `timings.write` y el total los completa quien escribe.

    Las detecciones salen de `run_detectors`. Con georreferencia, venga de donde venga, se analiza con su
    escala.
    """
    geo, ground = scene.georeference, ground_of(scene)
    ground_warnings: list[str] = []
    if geo is not None and ground is not None:
        ground_warnings = _ground_warnings(geo, scene.scale_m, ground)
        scene = replace(scene, scale_m=ground.scale_m)  # gana a la declarada (ADR 0009)
    results = run_detectors(scene, stopwatch=stopwatch, main_fire_only=main_fire_only, detectors=detectors)
    layers: list[Layer] = []
    for detector, result in results:
        layer_id = f"{detector.kind}-{detector.name}"
        if isinstance(result, NotApplicable):
            layers.append(
                Layer(
                    id=layer_id,
                    kind=detector.kind,
                    detector=detector.name,
                    method="",
                    status="not_applicable",
                    reason=result.reason,
                    contours=None,
                    measures=None,
                    warnings=[],
                )
            )
            continue
        with stopwatch.stage("measures"):
            measured = measure(result, scene)
            # La línea del comunicado: solo la del área quemada, de su máscara. Sin nada
            # por encima del nivel bajo no hay incendio, ni línea que lo rodee.
            line = None
            if detector.kind == "burned_area" and int(result.level.max(initial=0)) > LEVEL_CODES["low"]:
                line = fire_perimeter(result.mask, scene)
        layers.append(
            Layer(
                id=layer_id,
                kind=detector.kind,
                detector=detector.name,
                method=result.method,
                status="ok",
                reason=None,
                contours=measured.contours,
                measures=measured.measures,
                warnings=[*result.warnings, *measured.warnings],
                intensity=measured.intensity,
                fire_perimeter=line,
            )
        )
    # Las capas de contexto, aparte: no leen lo que se ha detectado ni cambian nada de lo anterior.
    context_layers: list[ContextLayer] = []
    for context_detector in CONTEXT_REGISTRY:
        with stopwatch.stage("detectors"):
            found = check_requirements(context_detector, scene) or context_detector.detect(scene)
        with stopwatch.stage("measures"):
            context_layers.append(context_layer(context_detector.kind, found, scene))
    # Primero los avisos de la carga: dicen con qué datos se ha calculado todo lo demás.
    warnings = [*scene.warnings, *ground_warnings]
    if scene.scale_m is None:
        warnings.append(NO_SCALE_WARNING)
    # La dirección la trae la detección del humo, si hay pluma.
    smoke = next((r for d, r in results if d.kind == "smoke" and isinstance(r, Detection)), None)
    seconds = stopwatch.seconds
    timings = Timings(
        read=seconds.get("read", 0.0),
        scene=seconds.get("scene", 0.0),
        detectors=seconds.get("detectors", 0.0),
        measures=seconds.get("measures", 0.0),
        write=0.0,
        total=stopwatch.elapsed(),
    )
    extras: list[Extra] = []
    georeference = (
        None if geo is None or ground is None else _georeference(geo, ground, scene.width, scene.height)
    )
    # Con georreferencia, la hora aproximada es la de su zona; también con la del registro, que vuelve a
    # analizar la escena.
    center = None if georeference is None else _center(georeference.corners_lonlat)
    return Analysis(
        schema_version=SCHEMA_VERSION,
        id=analysis_id,
        source=Source(
            true_color_name=scene.true_color.name,
            swir_name=scene.swir.name,
            input_variant=scene.input_variant,
        ),
        grid=Grid(width=scene.width, height=scene.height),
        scale_m=scene.scale_m,
        assumed_scale_m=scene.assumed_scale_m,
        images=images,
        input_quality=input_quality(scene),
        layers=layers,
        timings=timings,
        extras=extras,
        warnings=warnings,
        smoke_direction=smoke.smoke_direction if smoke else None,
        georeference=georeference,
        acquisition_date=with_overpass_time(scene.acquisition_date, center),
        context_layers=context_layers,
    )
