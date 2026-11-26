# /// script
# requires-python = ">=3.12"
# dependencies = ["shapely>=2"]
# ///
"""Herramientas del asistente: funciones que devuelven cifras del análisis ya formateadas.

Cada función devuelve texto en castellano con las cifras ya formateadas (para que el modelo las
copie y no calcule). Si falta un dato, devuelve «No disponible: <motivo>». Sin escala, las medidas
van en píxeles (px, px²) y nunca en hectáreas.

- `HERRAMIENTAS`: el esquema `tools` del protocolo OpenAI (un objeto por herramienta).
- `ejecutar(nombre, argumentos, analisis) -> str`: el despachador.

Coordenadas: x = columna, y = fila, origen arriba a la izquierda (el mismo sistema de
`contours.pixel`). Ángulos: 0° = arriba de la imagen (o norte si hay georreferencia), sentido horario.

Uso (desde la raíz del repo):

    uv run research/prototipos/r10-ia-generativa/herramientas.py <analysis.json> <nombre> [argumentos_json]
"""

import json
import math
import sys
from pathlib import Path

from ficha import (
    NIVELES_NOMBRE,
    NOMBRES_CAPA,
    _avisos_operativos,
    fmt_area,
    fmt_lonlat,
    fmt_medida,
    fmt_num,
    fmt_perimetro,
)
from shapely.geometry import shape
from shapely.ops import nearest_points

AQUI = Path(__file__).resolve().parent
CAPAS = ("active_fire", "burned_area", "smoke")


def _capa(analisis: dict, nombre: str) -> dict:
    for capa in analisis["layers"]:
        if capa["kind"] == nombre:
            return capa
    raise KeyError(nombre)


def _geometrias(capa: dict) -> list:
    if not capa.get("contours"):
        return []
    return [shape(f["geometry"]) for f in capa["contours"]["pixel"]["features"]]


def _resumen(argumentos: dict, analisis: dict) -> str:
    lineas = []
    q = analisis["input_quality"]
    lineas.append(f"Análisis {analisis['id']}. Tamaño: {q['size']['value'] or 'desconocido'}. "
                  f"Formato: {q['format']['value'] or 'desconocido'}. "
                  f"Render: {q['render']['value'] or 'desconocido'}. "
                  f"Escala: {q['scale']['value'] or 'sin escala conocida'}. "
                  f"Georreferencia: {q['georeference']['value'] or 'falta'}.")
    for capa in analisis["layers"]:
        nombre = NOMBRES_CAPA.get(capa["kind"], capa["kind"])
        if capa["status"] == "ok":
            lineas.append(f"Capa {capa['kind']} ({nombre}): calculada.")
        else:
            lineas.append(f"Capa {capa['kind']} ({nombre}): no calculada — «{capa['reason']}».")
    if analisis["warnings"]:
        lineas.append("Avisos generales: " + "; ".join(f"«{w}»" for w in analisis["warnings"]) + ".")
    lineas.append("Avisos operativos: " + "; ".join(f"«{a}»" for a in _avisos_operativos(analisis)) + ".")
    if analisis["extras"]:
        lineas.append("Extras: " + "; ".join(f"{e['name']}: {e['status']}" for e in analisis["extras"]) + ".")
    return "\n".join(lineas)


def _medidas(argumentos: dict, analisis: dict) -> str:
    nombre = argumentos.get("capa")
    if nombre not in CAPAS:
        return f"No disponible: capa «{nombre}» desconocida (usa active_fire, burned_area o smoke)."
    capa = _capa(analisis, nombre)
    if capa["status"] != "ok":
        return f"No disponible: {NOMBRES_CAPA[nombre]} no está calculado — «{capa['reason']}»."
    m = capa.get("measures")
    if not m:
        return f"No disponible: la capa {nombre} no tiene medidas."
    lineas = [f"Capa {nombre} ({NOMBRES_CAPA[nombre]}, detector {capa['detector']}, método «{capa['method']}»):"]
    lineas.append(f"Área: {fmt_area(m['area'])}.")
    lineas.append(f"Perímetro: {fmt_perimetro(m)}.")
    niveles = "; ".join(f"{NIVELES_NOMBRE[nombre].get(nv['level'], nv['level'])} {fmt_medida(nv['area'])}"
                        for nv in m["by_level"])
    lineas.append(f"Por nivel: {niveles}.")
    lineas.append(f"Trozos: {fmt_num(m['component_count'])}.")
    if capa["warnings"]:
        lineas.append("Avisos: " + "; ".join(f"«{w}»" for w in capa["warnings"]) + ".")
    return "\n".join(lineas)


def _trozos(argumentos: dict, analisis: dict) -> str:
    nombre = argumentos.get("capa")
    if nombre not in CAPAS:
        return f"No disponible: capa «{nombre}» desconocida (usa active_fire, burned_area o smoke)."
    capa = _capa(analisis, nombre)
    if capa["status"] != "ok":
        return f"No disponible: {NOMBRES_CAPA[nombre]} no está calculado — «{capa['reason']}»."
    m = capa.get("measures")
    if not m or not m["components"]:
        return f"No disponible: la capa {nombre} no tiene trozos."
    n = max(1, min(10, int(argumentos.get("n", 5))))
    lineas = [f"Trozos mayores de {nombre} (de mayor a menor, hasta {n}):"]
    for i, c in enumerate(m["components"][:n], 1):
        texto = (f"{i}) {fmt_medida(c['area'])}, centro ({fmt_num(c['centroid_px'][0])}, "
                 f"{fmt_num(c['centroid_px'][1])}), caja ({', '.join(fmt_num(v) for v in c['bbox_px'])})")
        if c.get("centroid_lonlat"):
            texto += f", centro {fmt_lonlat(c['centroid_lonlat'])}"
        lineas.append(texto)
    return "\n".join(lineas)


def _que_hay_en(argumentos: dict, analisis: dict) -> str:
    try:
        x, y = int(argumentos["x"]), int(argumentos["y"])
    except (KeyError, TypeError, ValueError):
        return "No disponible: hacen falta las coordenadas x (columna) e y (fila) del píxel."
    from shapely.geometry import Point
    punto = Point(x, y)
    hallado, pendiente = [], []
    for capa in analisis["layers"]:
        if capa["status"] != "ok":
            pendiente.append(NOMBRES_CAPA.get(capa["kind"], capa["kind"]))
            continue
        for feature in capa["contours"]["pixel"]["features"]:
            if shape(feature["geometry"]).contains(punto):
                nivel = feature["properties"]["level"]
                razones = feature["properties"].get("reasons") or []
                texto = f"{NOMBRES_CAPA[capa['kind']]} nivel {NIVELES_NOMBRE[capa['kind']].get(nivel, nivel)}"
                if razones:
                    texto += f" (razones: {', '.join(razones)})"
                hallado.append(texto)
                break
    if not hallado:
        texto = f"En el píxel ({x}, {y}) no hay ninguna detección."
        if pendiente:
            texto += " Ojo: " + " y ".join(pendiente) + " no están calculados."
        return texto
    return f"En el píxel ({x}, {y}) hay: " + "; ".join(hallado) + "."


def _distancia_a(argumentos: dict, analisis: dict) -> str:
    nombre = argumentos.get("capa")
    if nombre not in CAPAS:
        return f"No disponible: capa «{nombre}» desconocida (usa active_fire, burned_area o smoke)."
    try:
        x, y = int(argumentos["x"]), int(argumentos["y"])
    except (KeyError, TypeError, ValueError):
        return "No disponible: hacen falta las coordenadas x (columna) e y (fila) del píxel."
    capa = _capa(analisis, nombre)
    if capa["status"] != "ok":
        return f"No disponible: {NOMBRES_CAPA[nombre]} no está calculado — «{capa['reason']}»."
    from shapely.geometry import Point

    punto = Point(x, y)
    # Si el píxel está dentro de la capa, se dice con su nivel: la distancia al borde sería
    # cero y daría a entender que el píxel está fuera.
    for feature in capa["contours"]["pixel"]["features"]:
        if shape(feature["geometry"]).contains(punto):
            nivel = feature["properties"]["level"]
            nombre_nivel = NIVELES_NOMBRE[nombre].get(nivel, nivel)
            return f"El píxel ({x}, {y}) está dentro de {nombre}, nivel {nombre_nivel}."
    geometrias = _geometrias(capa)
    if not geometrias:
        return f"No disponible: la capa {nombre} no tiene contornos."
    mejor, mejor_punto = None, None
    for g in geometrias:
        for pol in getattr(g, "geoms", [g]):
            # Por anillos y no por union().boundary: los contornos reales pueden ser inválidos para
            # la unión topológica, pero la distancia a cada anillo es robusta y barata.
            for anillo in [pol.exterior, *pol.interiors]:
                d = anillo.distance(punto)
                if mejor is None or d < mejor:
                    mejor = d
                    mejor_punto = nearest_points(punto, anillo)[1]
    dx, dy = mejor_punto.x - punto.x, mejor_punto.y - punto.y
    rumbo = math.degrees(math.atan2(dx, -dy)) % 360
    texto = (f"Distancia del píxel ({x}, {y}) al borde más cercano de {nombre}: "
             f"{fmt_num(mejor, 1)} px")
    if analisis["scale_m"] is not None:
        texto += f" ({fmt_num(mejor * analisis['scale_m'])} m)"
    texto += f". Rumbo hacia ese borde: {fmt_num(rumbo)}° (0° = arriba, sentido horario)."
    return texto


def _direccion_humo(argumentos: dict, analisis: dict) -> str:
    d = analisis.get("smoke_direction")
    if d is None:
        return "No disponible: sin pluma clara (no hay dirección de humo calculada)."
    referencia = "arriba de la imagen" if d["reference"] == "image" else "norte verdadero"
    lineas = [f"El humo va hacia {fmt_num(d['toward_deg'])}° "
              f"(incertidumbre ±{fmt_num(d['uncertainty_deg'])}°, que no es un intervalo de confianza). "
              f"0° = {referencia}."]
    for i, p in enumerate(d["plumes"], 1):
        lineas.append(f"Pluma {i}: hacia {fmt_num(p['toward_deg'])}° ±{fmt_num(p['uncertainty_deg'])}°, "
                      f"frente activo en ({fmt_num(p['source_px'][0])}, {fmt_num(p['source_px'][1])}), "
                      f"humo en ({fmt_num(p['smoke_px'][0])}, {fmt_num(p['smoke_px'][1])}).")
    return "\n".join(lineas)


def _esquema(nombre: str, descripcion: str, propiedades: dict, requeridos: list) -> dict:
    return {"type": "function", "function": {"name": nombre, "description": descripcion,
            "parameters": {"type": "object", "properties": propiedades, "required": requeridos}}}


_CAPA = {"type": "string", "enum": list(CAPAS),
         "description": "La capa: active_fire (fuego activo), burned_area (área quemada) o smoke (humo)."}
_XY = {"x": {"type": "integer", "description": "Columna del píxel (0 = izquierda)."},
       "y": {"type": "integer", "description": "Fila del píxel (0 = arriba)."}}

HERRAMIENTAS = [
    _esquema("resumen",
             "Ficha de la entrada (tamaño, formato, render, escala, georreferencia), el estado de "
             "cada capa, los avisos generales y operativos y los extras. Sin argumentos.", {}, []),
    _esquema("medidas", "Medidas de una capa: área, perímetro, área por nivel, número de trozos, "
             "método y avisos. Las cifras vienen ya formateadas con su horquilla o cota.",
             {"capa": _CAPA}, ["capa"]),
    _esquema("trozos_mayores", "Los trozos más grandes de una capa (hasta 10), con su área, centro y caja.",
             {"capa": _CAPA, "n": {"type": "integer", "description": "Cuántos trozos, entre 1 y 10."}},
             ["capa"]),
    _esquema("que_hay_en", "Qué capas y niveles cubren un píxel dado (punto en polígono sobre los contornos).",
             _XY, ["x", "y"]),
    _esquema("distancia_a", "Distancia de un píxel al borde más cercano de una capa (en px y, si hay "
             "escala, en m) y el rumbo hacia ese borde (0° = arriba, sentido horario).",
             {**_XY, "capa": _CAPA}, ["x", "y", "capa"]),
    _esquema("direccion_humo", "Hacia dónde va el humo, con su incertidumbre, la referencia del 0° y cada pluma.",
             {}, []),
]

FUNCIONES = {
    "resumen": _resumen,
    "medidas": _medidas,
    "trozos_mayores": _trozos,
    "que_hay_en": _que_hay_en,
    "distancia_a": _distancia_a,
    "direccion_humo": _direccion_humo,
}


def ejecutar(nombre: str, argumentos: dict, analisis: dict) -> str:
    """Ejecuta una herramienta y devuelve su texto, con las cifras formateadas. Nunca lanza excepciones."""
    argumentos = argumentos or {}
    if nombre not in FUNCIONES:
        return f"No disponible: herramienta «{nombre}» desconocida (hay {', '.join(sorted(FUNCIONES))})."
    try:
        return FUNCIONES[nombre](argumentos, analisis)
    except Exception as exc:  # el asistente nunca debe ver una traza
        return f"No disponible: no he podido responder a {nombre} ({type(exc).__name__})."


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    analisis = json.loads(Path(sys.argv[1]).read_text())
    argumentos = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    print(ejecutar(sys.argv[2], argumentos, analisis))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
