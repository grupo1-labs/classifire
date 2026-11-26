# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Ficha y parte de situación, deterministas, a partir de un analysis.json (esquema 1.1.0).

- `ficha(analisis) -> str`: todos los datos del análisis sin contornos, en frases cortas y con las
  cifras ya formateadas (ha y km², m y km, px y px²; siempre horquilla o cota; motivos de
  not_applicable; avisos literales; ficha de la entrada). Es lo que va en el contexto del modo
  «ficha» del asistente y la evidencia de la guardia en ese modo.
- `parte(analisis) -> str`: el parte de situación en Markdown, sin modelo de lenguaje. No lleva
  recomendaciones tácticas ni de medios (Ley de IA, anexo III 5.d): solo informa de los datos y de
  su fiabilidad, y declara lo que dos imágenes no dan (sección «Fuera del alcance de este
  análisis», como hace Copernicus EMS con «Not Analysed»).

Precisión honesta de las cifras (R11): ha sin decimales desde 100, con 1 desde 1 y con 2 si es
menor; km² con 1 decimal (2 si es menor que 1); m sin decimales; km con 1; px y px² sin decimales.
Los extremos de la horquilla llevan la misma precisión que el valor.

Uso (desde la raíz del repo):

    uv run research/prototipos/r10-ia-generativa/ficha.py     # regenera ejemplos/*.md

Regenera los partes de `ejemplos/` a partir de los analysis.json compactos del mismo directorio
(los mismos datos que los reales, sin contornos) y deben salir idénticos.
"""

import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

AQUI = Path(__file__).resolve().parent
EJEMPLOS = AQUI / "ejemplos"

# Umbral de la regla del parte: constante de la regla (R11 §5.2), no un dato del análisis.
UMBRAL_OCULTO_PCT = 5   # % de la imagen que tapa el humo para avisar de que el área puede estar incompleta

# El texto del aviso de delimitación fragmentada, igual al del backend. En la aplicación esta
# constante se importa de `wildfire.core.measures`; el prototipo no importa el backend y compara
# contra el mismo texto (la regla es: el aviso operativo sale de la presencia de este aviso en la
# capa, no de recalcular el umbral).
FRAGMENTED_WARNING = (
    "Delimitación fragmentada: el área cambia más de un 30 % al mover el borde 1 px (horquilla de R11)."
)

NOMBRES_CAPA = {"active_fire": "fuego activo", "burned_area": "área quemada", "smoke": "humo"}
NIVELES_NOMBRE = {
    "active_fire": {"high": "alto", "nominal": "medio", "low": "bajo"},
    "burned_area": {"high": "probable", "nominal": "posible", "low": "bajo"},
    "smoke": {"high": "alto", "nominal": "medio", "low": "bajo"},
}
DECIMALES = {"m": 0, "km": 1, "px": 0, "px2": 0}
UNIDADES_TEXTO = {"px2": "px²"}
PALABRAS_ESTADO = {"known": "conocido", "approximate": "aproximado", "missing": "falta"}


def fmt_num(valor, decimales: int = 0) -> str:
    """Un número en formato español: punto para los miles y coma para el decimal."""
    d = Decimal(str(valor)).quantize(Decimal(1).scaleb(-decimales), ROUND_HALF_UP)
    signo = "-" if d < 0 else ""
    texto = format(abs(d), "f")
    entero, _, frac = texto.partition(".")
    grupos = []
    while len(entero) > 3:
        grupos.append(entero[-3:])
        entero = entero[:-3]
    grupos.append(entero)
    mil = ".".join(reversed(grupos))
    return f"{signo}{mil},{frac}" if decimales else f"{signo}{mil}"


def fmt_lonlat(lonlat) -> str:
    """«40,64126° N, 4,17672° O»: 5 decimales (~1 m), coma decimal y hemisferio. Con punto decimal,
    la guardia leería «-4.176» como miles."""
    lon, lat = lonlat
    return (f"{fmt_num(abs(lat), 5)}° {'N' if lat >= 0 else 'S'}, "
            f"{fmt_num(abs(lon), 5)}° {'E' if lon >= 0 else 'O'}")


def decimales_de(unidad: str, valor: float) -> int:
    """La precisión honesta de una cifra: ha sin decimales desde 100, con 1 desde 1 y con 2 si es
    menor; km² con 1 decimal (2 si es menor que 1); m y px sin decimales; km con 1."""
    if unidad == "ha":
        v = abs(valor)
        return 0 if v >= 100 else 1 if v >= 1 else 2
    if unidad == "km²":
        return 1 if abs(valor) >= 1 else 2
    return DECIMALES.get(unidad, 2)


def fmt_medida(m: dict) -> str:
    """«15.495 ha (horquilla 9.586–23.988 ha)», «≥ 2,6 ha (es un mínimo)», «3.304.521 m»."""
    unidad = UNIDADES_TEXTO.get(m["unit"], m["unit"])
    decimales = decimales_de(m["unit"], m["value"])
    texto = f"{fmt_num(m['value'], decimales)} {unidad}"
    if m.get("range"):
        bajo, alto = m["range"]
        texto += (f" (horquilla {fmt_num(bajo, decimales)}–{fmt_num(alto, decimales)} {unidad})")
    elif m.get("bound") == "lower":
        texto = f"≥ {texto} (es un mínimo)"
    elif m.get("bound") == "upper":
        texto = f"≤ {texto} (es un máximo)"
    return texto


def _fmt_extremo(valor, decimales: int) -> str:
    """Un número suelto (escala supuesta, tiempos): misma precisión, sin ceros finales."""
    texto = fmt_num(valor, decimales)
    return texto.rstrip("0").rstrip(",") if "," in texto else texto


def fmt_area(m: dict) -> str:
    """El área (o perímetro) con su conversión declarada: ha → km², m → km."""
    texto = fmt_medida(m)
    if m["unit"] == "ha":
        texto += f" · {fmt_num(m['value'] / 100, decimales_de('km²', m['value'] / 100))} km²"
    elif m["unit"] == "m":
        texto += f" ({fmt_num(m['value'] / 1000, decimales_de('km', m['value'] / 1000))} km)"
    return texto


def _nombre_nivel(kind: str, nivel: str) -> str:
    return NIVELES_NOMBRE.get(kind, {}).get(nivel, nivel)


def fmt_valor(m: dict) -> str:
    """Solo el valor con su unidad, sin horquilla: «10,6 ha»."""
    return f"{fmt_num(m['value'], decimales_de(m['unit'], m['value']))} {UNIDADES_TEXTO.get(m['unit'], m['unit'])}"


def fmt_perimetro(m: dict) -> str:
    """El perímetro; con más de un trozo, se aclara que es la suma de los bordes de todos."""
    texto = fmt_area(m["perimeter"])
    if m["component_count"] > 1:
        texto += f" (suma de los bordes de {fmt_num(m['component_count'])} trozos)"
    return texto


def _frase_componente(indice: int, c: dict) -> str:
    texto = (f"{indice}) {fmt_medida(c['area'])}, centro ({fmt_num(c['centroid_px'][0])}, "
             f"{fmt_num(c['centroid_px'][1])}), caja ({', '.join(fmt_num(v) for v in c['bbox_px'])})")
    if c.get("centroid_lonlat"):
        texto += f", centro {fmt_lonlat(c['centroid_lonlat'])}"
    return texto


def _frase_entrada(analisis: dict) -> str:
    q = analisis["input_quality"]
    nombres = {"size": "tamaño", "format": "formato", "render": "render",
               "scale": "escala", "georeference": "georreferencia"}
    femenino = {"scale", "georeference"}
    partes = []
    for clave in ("size", "format", "render", "scale", "georeference"):
        item = q[clave]
        estado = PALABRAS_ESTADO[item["status"]]
        if item["status"] in ("known", "approximate") and clave in femenino:
            estado += "a"
        texto = f"{nombres[clave]} {estado}"
        if item.get("value"):
            texto += f" ({item['value']})"
        if item.get("note"):
            texto += f" [nota: {item['note']}]"
        partes.append(texto)
    return "Entrada: " + "; ".join(partes) + "."


def _frase_capa(capa: dict) -> str:
    nombre = NOMBRES_CAPA.get(capa["kind"], capa["kind"])
    if capa["status"] == "not_applicable":
        return f"Capa {capa['kind']} ({nombre}): no aplicable — «{capa['reason']}»."
    m = capa.get("measures")
    frase = f"Capa {capa['kind']} ({nombre}, detector {capa['detector']}, método «{capa['method']}»):"
    if m is None:
        frase += " sin medidas."
    else:
        frase += f" área {fmt_area(m['area'])};"
        frase += f" perímetro {fmt_perimetro(m)};"
        niveles = "; ".join(f"{_nombre_nivel(capa['kind'], nv['level'])} {fmt_medida(nv['area'])}"
                            for nv in m["by_level"])
        frase += f" por nivel: {niveles};"
        n = m["component_count"]
        frase += f" {fmt_num(n)} {'trozo' if n == 1 else 'trozos'}."
        if m["components"]:
            frase += " Trozos mayores, de mayor a menor: " + "; ".join(
                _frase_componente(i, c) for i, c in enumerate(m["components"], 1)) + "."
    if capa["warnings"]:
        frase += " Avisos: " + "; ".join(f"«{w}»" for w in capa["warnings"]) + "."
    return frase


def _frase_humo(analisis: dict) -> str:
    d = analisis.get("smoke_direction")
    if d is None:
        return "Dirección del humo: sin pluma clara."
    referencia = "arriba de la imagen" if d["reference"] == "image" else "norte verdadero"
    texto = (f"Dirección del humo: hacia {fmt_num(d['toward_deg'])}° "
             f"(incertidumbre ±{fmt_num(d['uncertainty_deg'])}°, que no es un intervalo de confianza); "
             f"0° = {referencia}.")
    if d["plumes"]:
        plumas = []
        for i, p in enumerate(d["plumes"], 1):
            plumas.append(f"{i}) hacia {fmt_num(p['toward_deg'])}° ±{fmt_num(p['uncertainty_deg'])}°, "
                          f"frente activo ({fmt_num(p['source_px'][0])}, {fmt_num(p['source_px'][1])}), "
                          f"humo ({fmt_num(p['smoke_px'][0])}, {fmt_num(p['smoke_px'][1])})")
        texto += " Plumas: " + "; ".join(plumas) + "."
    return texto


def ficha(analisis: dict) -> str:
    """Todos los datos del análisis sin contornos, en frases cortas y con las cifras formateadas."""
    lineas = [f"Análisis {analisis['id']}. Esquema {analisis['schema_version']}."]
    fuente = analisis["source"]
    lineas.append(f"Fuente: True Color {fuente['true_color_name']}, SWIR {fuente['swir_name']}, "
                  f"variante {fuente['input_variant'] or 'desconocida'}.")
    grid = analisis["grid"]
    imagenes = analisis["images"]
    lineas.append(f"Imágenes: {imagenes['true_color']['path']} "
                  f"({fmt_num(imagenes['true_color']['width'])}×{fmt_num(imagenes['true_color']['height'])} px), "
                  f"{imagenes['swir']['path']} "
                  f"({fmt_num(imagenes['swir']['width'])}×{fmt_num(imagenes['swir']['height'])} px).")
    lineas.append(f"Cuadrícula: {fmt_num(grid['width'])}×{fmt_num(grid['height'])} px.")
    if analisis["scale_m"] is not None:
        lineas.append(f"Escala: {_fmt_extremo(analisis['scale_m'], 2)} m/px (conocida).")
    else:
        supuesta = analisis.get("assumed_scale_m")
        lineas.append("Sin escala. "
                      + (f"Escala supuesta solo para los filtros: {_fmt_extremo(supuesta, 2)} m/px. " if supuesta else "")
                      + "Las medidas van en píxeles.")
    lineas.append(_frase_entrada(analisis))
    lineas.append("Fecha y hora de la imagen: desconocidas (el contrato no las trae).")
    if analisis["warnings"]:
        lineas.append("Avisos generales: " + "; ".join(f"«{w}»" for w in analisis["warnings"]) + ".")
    else:
        lineas.append("Avisos generales: ninguno.")
    lineas.append("Avisos operativos: " + "; ".join(f"«{a}»" for a in _avisos_operativos(analisis)) + ".")
    if analisis["extras"]:
        lineas.append("Extras: " + "; ".join(
            f"{e['name']}: {e['status']}" + (f" — «{e['reason']}»" if e.get("reason") else "")
            for e in analisis["extras"]) + ".")
    else:
        lineas.append("Extras: ninguno.")
    lineas.append(_frase_humo(analisis))
    for capa in analisis["layers"]:
        lineas.append(_frase_capa(capa))
    t = analisis["timings"]
    lineas.append(f"Tiempos: lectura {fmt_num(t['read'], 2)} s · escena {fmt_num(t['scene'], 2)} s · "
                  f"detectores {fmt_num(t['detectors'], 2)} s · medidas {fmt_num(t['measures'], 2)} s · "
                  f"escritura {fmt_num(t['write'], 2)} s · total {fmt_num(t['total'], 2)} s.")
    return "\n".join(lineas)


def _capa_por_kind(analisis: dict, kind: str) -> dict:
    for capa in analisis["layers"]:
        if capa["kind"] == kind:
            return capa
    raise KeyError(kind)


def _situacion(analisis: dict) -> str:
    """La línea de situación, compuesta por reglas a partir de los estados de las capas."""
    detectado, pendiente = [], []
    for kind in ("active_fire", "burned_area", "smoke"):
        capa = _capa_por_kind(analisis, kind)
        nombre = NOMBRES_CAPA[kind]
        if capa["status"] == "ok" and capa.get("measures"):
            detectado.append(f"{nombre}: {fmt_medida(capa['measures']['area'])}")
        else:
            pendiente.append(nombre)
    imagen = (f"Imagen de {fmt_num(analisis['grid']['width'])}×{fmt_num(analisis['grid']['height'])} px"
              + (f" a {_fmt_extremo(analisis['scale_m'], 2)} m/px" if analisis["scale_m"] is not None else " sin escala")
              + ".")
    trozos = ["Detectado: " + "; ".join(detectado) + "."] if detectado else ["Nada detectado en las capas calculadas."]
    if pendiente:
        trozos.append("Sin calcular: " + ", ".join(pendiente) + ".")
    if analisis.get("smoke_direction"):
        d = analisis["smoke_direction"]
        trozos.append(f"El humo va hacia {fmt_num(d['toward_deg'])}° ±{fmt_num(d['uncertainty_deg'])}°.")
    return " ".join(trozos + [imagen])


def _cifras_clave(analisis: dict) -> str:
    """La sección «Cifras clave» del parte: áreas y perímetros de las capas calculadas."""
    lineas = []
    for kind in ("active_fire", "burned_area", "smoke"):
        capa = _capa_por_kind(analisis, kind)
        if capa["status"] != "ok" or not capa.get("measures"):
            continue
        m = capa["measures"]
        lineas.append(f"- {NOMBRES_CAPA[kind].capitalize()}: {fmt_area(m['area'])}; "
                      f"perímetro {fmt_perimetro(m)}.")
    if not lineas:
        lineas.append("- Ninguna capa calculada con medidas en este análisis.")
    return "\n".join(lineas)


def _seccion_capa(capa: dict) -> str:
    nombre = NOMBRES_CAPA.get(capa["kind"], capa["kind"])
    if capa["status"] == "not_applicable":
        return (f"No calculado: «{capa['reason']}». No verlo no significa que no exista: "
                f"no se puede ni afirmar ni descartar {nombre}.")
    m = capa["measures"]
    lineas = [
        f"Detectado con el detector {capa['detector']} (método «{capa['method']}»).",
        f"- Área: {fmt_area(m['area'])}.",
        f"- Perímetro: {fmt_perimetro(m)}.",
        "- Por nivel: " + "; ".join(f"{_nombre_nivel(capa['kind'], nv['level'])} {fmt_medida(nv['area'])}"
                                     for nv in m["by_level"]) + ".",
        f"- Trozos: {fmt_num(m['component_count'])}"
        + (f"; el mayor, {fmt_medida(m['components'][0]['area'])}." if m["components"] else "."),
    ]
    if capa["warnings"]:
        lineas.append("- Avisos: " + "; ".join(f"«{w}»" for w in capa["warnings"]) + ".")
    return "\n".join(lineas)


def _avisos_operativos(analisis: dict) -> list[str]:
    avisos = []
    quemada = _capa_por_kind(analisis, "burned_area")
    # La fragmentación no se recalcula: el backend ya emite el aviso en la capa y el aviso
    # operativo sale de su presencia.
    if (quemada["status"] == "ok" and quemada.get("warnings")
            and FRAGMENTED_WARNING in quemada["warnings"]):
        avisos.append("La delimitación del área quemada está fragmentada (el área cambia más de un "
                      "30 % al mover el borde 1 px): no usar el área como medida de catastro.")
    humo = _capa_por_kind(analisis, "smoke")
    if humo["status"] == "ok" and humo.get("measures"):
        area = humo["measures"]["area"]
        if area["unit"] == "ha" and analisis["scale_m"]:
            px2 = area["value"] * 10000 / (analisis["scale_m"] ** 2)
        elif area["unit"] == "px2":
            px2 = area["value"]
        else:
            px2 = None
        fraccion = px2 * 100 / (analisis["grid"]["width"] * analisis["grid"]["height"]) if px2 is not None else 0.0
        if fraccion > UMBRAL_OCULTO_PCT:
            avisos.append(f"El humo tapa más del {UMBRAL_OCULTO_PCT} % de la imagen: "
                          "el área quemada puede estar incompleta.")
    if analisis["scale_m"] is None:
        avisos.append("Sin escala: todas las cifras van en píxeles.")
    if analisis["input_quality"]["georeference"]["status"] == "missing":
        avisos.append("Sin coordenadas: el resultado no se sitúa en el mapa.")
    fuego = _capa_por_kind(analisis, "active_fire")
    if fuego["status"] == "not_applicable":
        avisos.append("No hay datos de fuego activo: no descartar fuego activo en la zona.")
    return avisos


def _no_vemos(analisis: dict) -> list[str]:
    lineas = ["- Fecha y hora de la imagen: desconocidas (el contrato no las trae)."]
    for kind in ("active_fire", "burned_area", "smoke"):
        capa = _capa_por_kind(analisis, kind)
        if capa["status"] == "not_applicable":
            lineas.append(f"- {NOMBRES_CAPA[kind].capitalize()}: no calculado («{capa['reason']}»).")
    q = analisis["input_quality"]
    for clave, nombre in (("render", "el render"), ("scale", "la escala"), ("georeference", "la georreferencia")):
        item = q[clave]
        if item["status"] == "missing":
            lineas.append(f"- {nombre.capitalize()}: falta. {item['note'] or ''}".rstrip())
        elif item["status"] == "approximate":
            lineas.append(f"- {nombre.capitalize()}: aproximado" + (f" ({item['value']})" if item.get("value") else "") + ".")
    return lineas


def _fuera_de_alcance() -> str:
    """Lo que pide un parte real y dos imágenes de satélite no dan. Se declara para no dejar
    implícito que no se ha analizado, como hace Copernicus EMS con «Not Analysed»."""
    lineas = [
        "- Medios de extinción y recursos desplegados: no se pueden contar desde dos imágenes.",
        "- Evacuaciones, personas afectadas y víctimas.",
        "- Meteorología en superficie (viento, temperatura, humedad): el satélite solo ve la dirección del humo en altura.",
        "- Causa del incendio.",
        "- Situación operativa e índice de gravedad potencial (INFOMA): los fija la dirección del plan.",
    ]
    lineas.append("")
    lineas.append("Son los campos de los formatos de parte reales (ICS-209, parte de incendio de la "
                  "EGIF, INFOMA, Copernicus EMS y METHANE; ver fuentes.md §2) que dos imágenes no "
                  "permiten rellenar; piden datos de otra procedencia, no un análisis de satélite.")
    return "\n".join(lineas)


def _procedencia(analisis: dict) -> list[str]:
    lineas = [f"- Esquema {analisis['schema_version']} · análisis {analisis['id']}."]
    for capa in analisis["layers"]:
        lineas.append(f"- {NOMBRES_CAPA[capa['kind']].capitalize()}: detector {capa['detector']}"
                      + (f", método «{capa['method']}»" if capa["method"] else "") + ".")
    lineas.append(f"- Tiempo total del análisis: {fmt_num(analisis['timings']['total'], 2)} s.")
    return lineas


def parte(analisis: dict) -> str:
    """El parte de situación en Markdown, derivado solo de los datos y de reglas fijas."""
    lineas = [f"# Parte de situación — análisis {analisis['id']}", "", f"**Situación:** {_situacion(analisis)}", ""]
    lineas.append("## Cifras clave")
    lineas.append(_cifras_clave(analisis))
    lineas += ["", "## Fuego activo", _seccion_capa(_capa_por_kind(analisis, "active_fire")), "",
               "## Área quemada", _seccion_capa(_capa_por_kind(analisis, "burned_area")), ""]
    humo = _capa_por_kind(analisis, "smoke")
    lineas.append("## Humo y dirección")
    if humo["status"] == "ok":
        lineas.append(f"Humo detectado: área {fmt_area(humo['measures']['area'])}.")
        lineas.append(_frase_humo(analisis).replace("Dirección del humo:", "Dirección:", 1))
    else:
        lineas.append(f"No calculado: «{humo['reason']}».")
    lineas += ["", "## Lo que no vemos y calidad de la entrada"] + _no_vemos(analisis) + ["",
               "## Fuera del alcance de este análisis", _fuera_de_alcance(), "",
               "## Avisos operativos"]
    avisos = _avisos_operativos(analisis)
    if avisos:
        lineas += [f"- {a}" for a in avisos]
    else:
        lineas.append("- Sin avisos operativos derivados de los datos.")
    lineas += ["", "## Procedencia"] + _procedencia(analisis)
    return "\n".join(lineas) + "\n"


def _cargar(ruta: Path) -> dict:
    return json.loads(ruta.read_text())


def main() -> int:
    """Regenera los partes de ejemplos/ a partir de los analysis.json compactos del mismo directorio."""
    if not EJEMPLOS.is_dir():
        print(f"No existe {EJEMPLOS.relative_to(AQUI.parents[2])}", file=sys.stderr)
        return 1
    for entrada in sorted(EJEMPLOS.glob("analisis-*.json")):
        analisis = _cargar(entrada)
        salida = EJEMPLOS / f"parte-{entrada.stem.removeprefix('analisis-')}.md"
        salida.write_text(parte(analisis))
        print(f"Escrito {salida.relative_to(AQUI.parents[2])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
