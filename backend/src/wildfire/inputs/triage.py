"""Triaje (`wildfire triage`): qué nos han dado y qué escenario es probable, en menos de 2 s.

Lo que la puerta (`dispatch`) sabe cargar se lee como en el análisis y recorre la primera mitad del paso a la
escena (`png_pair.prepare_pair`: la cuadrícula, los válidos, la barra, lo dibujado encima, los avisos de la
carga, la georreferencia y el render). Con esa escena se escribe la ficha de la entrada (`input_quality`): así
el triaje y el análisis leen la misma escena. No invierte las bandas ni analiza nada: solo lee lo necesario
para decidir.
"""

from dataclasses import dataclass

import numpy as np

from wildfire.core.analysis import RENDER_NAMES, input_quality
from wildfire.core.models import InputQuality
from wildfire.core.scene import RenderName
from wildfire.inputs.dispatch import FileFacts, reader, tiff_facts
from wildfire.inputs.errors import UnsupportedInput
from wildfire.inputs.png_pair import (
    Composite,
    InputFile,
    PreparedPair,
    b04_matches,
    decode,
    format_decimals,
    percent,
    prepare_pair,
    read_png_pair,
)
from wildfire.inputs.render import PEAK_LINEAR, PEAK_LINEAR_JPEG_SWIR, RESIDUAL_MAX, RenderDetection

SCENARIO_IMAGES = "Sin georreferencia: escenario 1 o 2"
# El par GeoTIFF que carga la puerta, de 8 bits o float32, sigue siendo de imágenes pintadas: trae el mapa,
# no la reflectancia.
SCENARIO_MAP = "Con georreferencia: escenario 1 o 2, con mapa"
SCENARIO_BANDS = "Escenario 3: bandas en bruto"

# Pista de escala (R01 §8.7, `research/teledeteccion/render-a-reflectancia.md`): la descarga analítica de
# Copernicus Browser recorta el lado largo a 2500 px y lo divide entre 4 (LOW), 2 (MEDIUM, la de por
# defecto) o 1 (HIGH). La escala depende además del encuadre, así que solo dice qué preguntar.
ANALYTIC_LONG_SIDES = {625: "LOW", 1250: "MEDIUM", 2500: "HIGH"}


def _raw_bands(f: FileFacts) -> bool:
    """Unas bandas en bruto, no una imagen pintada: más de 3, o de más de 8 bits. Solo decide lo que la puerta
    no lee como par; el par GeoTIFF que lee, también en float32, es de imágenes pintadas."""
    return f.bands > 3 or f.bits > 8


def _decoded_facts(image: Composite) -> FileFacts:
    original, transparent = image.original, image.no_data
    return FileFacts(
        original.name,
        original.format.upper(),
        original.width,
        original.height,
        bands=3,
        bits=8,
        alpha=transparent is not None,
        transparent=None if transparent is None else float(transparent.mean()),
        georeferenced=False,
    )


@dataclass(frozen=True)
class TriageReport:
    """El informe del triaje. La CLI solo lo formatea (`format_report`).

    - `true_color` y `swir`: lo que dice cada archivo.
    - `scenario`: el escenario probable, con la frase que se imprime (`SCENARIO_IMAGES`, `SCENARIO_MAP` o
      `SCENARIO_BANDS`).

    Solo si la puerta lo sabe cargar (un par PNG o JPG, o un par GeoTIFF):
    - `input_quality`: la ficha de la entrada, la misma que la del análisis sin escala.
    - `renders`: el render de cada imagen con sus residuos y sus picos.
    - `b04_matches`: si el B04 de la True Color y el de la SWIR cuadran con algún render
      (`png_pair.b04_matches`, lo mismo que decide el aviso de la carga). None si no hay píxeles que comparar.
    - `analytic_resolution`: "LOW", "MEDIUM" o "HIGH" si el lado largo de la cuadrícula apunta a la
      descarga analítica de Copernicus Browser; si no, None. El texto solo da la pista si falta la escala.
    - `warnings`: con la frase entera, los avisos de la carga, que son los de la escena: p. ej., lo que se
      excluye de la descarga básica y, detrás, el B04 que no cuadra. Sin lo de arriba, el error de la
      puerta: con dos archivos que no lee como par (unas bandas, o una mezcla que no reconoce), o con un par
      GeoTIFF que reconoce y su carga no admite (otra zona, sin datos, más que el tope…).
    """

    true_color: FileFacts
    swir: FileFacts
    scenario: str
    input_quality: InputQuality | None = None
    renders: RenderDetection | None = None
    b04_matches: bool | None = None
    analytic_resolution: str | None = None
    warnings: tuple[str, ...] = ()


def triage(true_color: InputFile, swir: InputFile) -> TriageReport:
    """Lo que nos han dado y el escenario probable. Lo que la puerta sabe cargar enseña su ficha; lo que no se
    puede leer da `UnsupportedInput`, con el mismo mensaje que la carga del PNG."""
    files = {"true_color": true_color, "swir": swir}
    tiffs = {role: tiff_facts(file) for role, file in files.items()}
    # Un GeoTIFF con CRS, o unas bandas.
    if any(f is not None and (f.georeferenced or _raw_bands(f)) for f in tiffs.values()):
        tc_facts, sw_facts = (
            tiffs[role] or _decoded_facts(decode(file, role)) for role, file in files.items()
        )
        try:
            read = reader([true_color, swir])
        except UnsupportedInput as e:  # unas bandas, o una mezcla que la puerta no reconoce: dice por qué
            raw = _raw_bands(tc_facts) or _raw_bands(sw_facts)
            return TriageReport(
                tc_facts, sw_facts, SCENARIO_BANDS if raw else SCENARIO_MAP, warnings=(str(e),)
            )
        try:  # el par GeoTIFF que la puerta reconoce, con su misma carga
            pair = prepare_pair(*read(true_color, swir))
        except UnsupportedInput as e:  # su carga no lo admite (otra zona, sin CRS, sin datos…): dice por qué
            return TriageReport(tc_facts, sw_facts, SCENARIO_MAP, warnings=(str(e),))
        return _report(tc_facts, sw_facts, SCENARIO_MAP, pair)
    tc, sr = read_png_pair(true_color, swir)
    return _report(_decoded_facts(tc), _decoded_facts(sr), SCENARIO_IMAGES, prepare_pair(tc, sr))


def _report(true_color: FileFacts, swir: FileFacts, scenario: str, pair: PreparedPair) -> TriageReport:
    """El informe de un par cargado, con la escena sin bandas de la carga: la ficha y los avisos (el del B04
    que no cuadra, también) salen de ella, como en el análisis."""
    scene, renders = pair.scene, pair.renders
    return TriageReport(
        true_color,
        swir,
        scenario,
        input_quality(scene),
        renders,
        b04_matches(renders),
        ANALYTIC_LONG_SIDES.get(max(scene.width, scene.height)),
        scene.warnings,
    )


# --- El texto del informe ------------------------------------------------------------------------

# La ficha se escribe como la pinta el panel de la web (frontend/src/panel/InputQuality.tsx).
QUALITY_LABELS = {
    "size": "Tamaño",
    "format": "Formato",
    "render": "Render",
    "scale": "Escala",
    "georeference": "Georreferencia",
}
QUALITY_ICONS = {"known": ("✔", "conocido"), "approximate": ("≈", "aproximado"), "missing": ("✖", "falta")}
# El residuo "linear" de `detect_render` vale para las dos: bajo la rodilla, lineal y hcv son iguales.
RESIDUAL_NAMES: dict[RenderName, str] = {
    "linear": f"{RENDER_NAMES['linear']} o {RENDER_NAMES['hcv']}",
    "hoc": RENDER_NAMES["hoc"],
    "cb_optimized": RENDER_NAMES["cb_optimized"],
}


def _file_line(role: str, f: FileFacts) -> str:
    tiff = f.format == "TIFF"
    content = f"{f.bands} banda{'s' * (f.bands != 1)} de {f.bits} bits" if tiff else "RGB de 8 bits"
    if not f.alpha:
        alpha = "sin canal alfa"
    elif f.transparent is None:
        alpha = "con canal alfa"
    elif f.transparent == 0:
        alpha = "con canal alfa opaco"
    else:
        alpha = f"con canal alfa: {percent(f.transparent)} transparente, que no es válido"
    geo = (" · con georreferencia" if f.georeferenced else " · sin georreferencia") if tiff else ""
    return f"  {role}: {f.name} · {f.format} {f.width}×{f.height} px · {content} · {alpha}{geo}"


def _evidence(renders: RenderDetection) -> list[str]:
    residuals = sorted(renders.residuals.items(), key=lambda item: item[1])
    tc = " · ".join(
        f"{RESIDUAL_NAMES[name]} {format_decimals(r, 4) if np.isfinite(r) else 'sin muestra'}"
        for name, r in residuals
    )
    peaks = " · ".join(
        f"{role} {'sin muestra' if p is None else format_decimals(p, 3)}"
        for role, p in (("True Color", renders.peaks["true_color"]), ("SWIR", renders.peaks["swir"]))
    )
    # Como en `detect_render`: el pico decide el render de la SWIR, y el de la True Color solo cuando gana
    # el residuo de la familia lineal.
    return [
        f"  Residuo del B04 de la True Color: {tc} (vale el menor, si baja de "
        f"{format_decimals(RESIDUAL_MAX, 2)})",
        f"  Pico de 255: {peaks} (lineal por encima de {format_decimals(PEAK_LINEAR, 1)}; el de la SWIR, por "
        f"encima de {format_decimals(PEAK_LINEAR_JPEG_SWIR, 2)} si llegó en JPEG; por debajo, "
        f"{RENDER_NAMES['hcv']}; en la True Color solo cuenta si gana el residuo de "
        f"{RESIDUAL_NAMES['linear']})",
    ]


def format_report(report: TriageReport) -> str:
    """El informe en castellano, tal como lo imprime `wildfire triage`."""
    lines = [
        f"Triaje de {report.true_color.name} y {report.swir.name}",
        _file_line("True Color", report.true_color),
        _file_line("SWIR", report.swir),
    ]
    quality, renders = report.input_quality, report.renders
    if quality is not None and renders is not None:  # un par cargado: llegan juntas
        lines.append("Ficha de la entrada, la misma que la del análisis sin escala:")
        for key, item in quality:
            icon, missing = QUALITY_ICONS[item.status]
            lines.append(f"  {icon} {QUALITY_LABELS[key]}: {item.value or missing}")
            if item.note:
                lines.append(f"      {item.note}")
        lines += ["Pruebas del render:", *_evidence(renders)]
        b04 = {
            True: "cuadra entre las dos imágenes. Solo dice que el tercer canal de la SWIR es el B04: "
            "B12-B8A-B04 y B12-B8-B4 no se distinguen.",
            False: "no cuadra entre las dos imágenes (ver el aviso).",
            None: "no se puede comprobar: no hay píxeles que comparar.",
        }
        lines.append(f"B04: {b04[report.b04_matches]}")
        if quality.scale.status == "missing":  # con georreferencia, la escala ya está en la ficha
            side = f"lado largo de {max(report.swir.width, report.swir.height)} px"
            if report.analytic_resolution is None:
                hint = f"ninguna ({side}; 625, 1250 o 2500 px apuntarían a la descarga analítica)"
            else:
                hint = (
                    f"el {side} apunta a la descarga analítica de Copernicus Browser "
                    f"({report.analytic_resolution}). La escala depende del encuadre: pregúntala"
                )
            lines.append(f"Pista de escala: {hint}.")
    lines.append(f"{report.scenario}.")
    lines += [f"⚠ {warning}" for warning in report.warnings]
    return "\n".join(lines)
