# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Construye docs/diagramas/8-de-la-imagen-al-comunicado.html: de la imagen de Sentinel-2 a las cifras del
comunicado de los servicios de emergencia, con el tiempo de cada paso y, a escala, frente a Copernicus EMS.

Las miniaturas y las cifras salen de un análisis de Ávila-Madrid situado en el mapa (con datos externos). Si el
análisis trae el perímetro del incendio, el comunicado lo nombra; si no, sale «en curso». Las carreteras
afectadas salen del análisis o, si no las trae, de las que precalcula la web para él (frontend/public/capas/). Los tiempos son constantes de abajo, con su fuente.

Uso (desde la raíz del repo):
    cd backend && uv run wildfire analyze \\
        ../data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg \\
        ../data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg \\
        --date 2026-07-26 --external all -o <carpeta>
    uv run scripts/construir_diagrama_comunicado.py <carpeta> docs/diagramas/8-de-la-imagen-al-comunicado.html
    python3 scripts/exportar_diagramas.py docs/diagramas/8-de-la-imagen-al-comunicado.html
"""

import base64
import html
import io
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from construir_diagrama_leyenda import ficha

Image.MAX_IMAGE_PIXELS = None

# El incendio en la imagen de 9930 × 6141 px, en la proporción de las miniaturas (5376 × 3200 px, ~66 × 40 km).
CAJA = (560, 2320, 5936, 5520)
MINI = (336, 200)  # tamaño de cada miniatura en el SVG; se incrusta a 2×, como el PNG

# Los tiempos de Ávila-Madrid, medidos el 15 oct en el PC de desarrollo (s). Los extras van uno tras otro, en el orden
# del registro (ADR 0008): situar en el mapa vuelve a analizar con la georreferencia y da las hectáreas; los
# núcleos cercanos van detrás de las imágenes del mapa.
BASICO = 9.3
SITUAR = 13.5
IMAGENES_MAPA = 7.2
NUCLEOS = 0.6
EN_EL_MAPA = BASICO + SITUAR
CIFRAS = EN_EL_MAPA + IMAGENES_MAPA + NUCLEOS
# Copernicus EMS Rapid Mapping: plazos de servicio desde que recibe la imagen, en horas
# (research/teledeteccion/metodologia-operativa.md, §1.1).
EMS_PRIMERA, EMS_DELINEACION = 2, 7

INK, MUTED, SOFT, ACCENT, PAPER = "#002532", "#646459", "#4e6367", "#006b74", "#f1f1ed"
RULE, RULE_SOLID = "rgba(0,37,50,0.12)", "#aaaa9f"
SANS, MONO, SERIF = "'Geist', sans-serif", "'Geist Mono', monospace", "'Instrument Serif', serif"
# Los colores de las capas en la web (frontend/src/viewer/styles.ts), para que la miniatura se lea como la demo.
QUEMADO, FUEGO = (200, 30, 110), (255, 170, 0)
RUMBOS = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"]  # como compass() de frontend/src/map/nearby.ts
ETIQUETA = 37  # caracteres de la etiqueta de una fila del comunicado que caben en la tarjeta (mono 12)
CAPAS = Path(__file__).resolve().parents[1] / "frontend" / "public" / "capas"


def numero(valor, decimales=0):
    """En castellano, con separador de miles siempre: 32.877, 0,9."""
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "\0").replace(".", ",").replace("\0", ".")


def segundos(valor):
    return f"{round(valor)} s"


def jpeg(imagen):
    buf = io.BytesIO()
    imagen.save(buf, "JPEG", quality=84, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def recorte(ruta):
    return Image.open(ruta).convert("RGB").crop(CAJA).resize((MINI[0] * 2, MINI[1] * 2), Image.LANCZOS)


def mascara(capa):
    """Los contornos de la capa rellenos, a 4× de la miniatura (se reducen después para que el borde sea suave).
    Del polígono más grande al más pequeño: una isla dentro de un hueco se pinta después de su hueco."""
    x0, y0, x1, y1 = CAJA
    ancho, alto = MINI[0] * 4, MINI[1] * 4
    s = ancho / (x1 - x0)
    poligonos = []
    for feature in capa["contours"]["pixel"]["features"]:
        geometria = feature["geometry"]
        coords = geometria["coordinates"]
        poligonos += coords if geometria["type"] == "MultiPolygon" else [coords]

    def area(anillo):
        lados = zip(anillo, anillo[1:] + anillo[:1], strict=True)
        return abs(sum(xa * yb - xb * ya for (xa, ya), (xb, yb) in lados)) / 2

    def fuera(anillo):
        xs, ys = [x for x, _ in anillo], [y for _, y in anillo]
        return max(xs) < x0 or min(xs) > x1 or max(ys) < y0 or min(ys) > y1

    imagen = Image.new("L", (ancho, alto), 0)
    pincel = ImageDraw.Draw(imagen)
    for poligono in sorted((p for p in poligonos if not fuera(p[0])), key=lambda p: -area(p[0])):
        for i, anillo in enumerate(poligono):
            puntos = [((x - x0) * s, (y - y0) * s) for x, y in anillo]
            if len(puntos) > 2:
                pincel.polygon(puntos, fill=0 if i else 255)
    return imagen


def miniatura_resultado(base, quemado, fuego):
    """El resultado básico sobre la True Color: el área quemada con su borde y el fuego activo, engrosado para que
    se vea a este tamaño."""
    fuera, dentro = quemado.filter(ImageFilter.MaxFilter(5)), quemado.filter(ImageFilter.MinFilter(5))
    borde = ImageChops.subtract(fuera, dentro)
    fuego = fuego.filter(ImageFilter.MaxFilter(9))
    tam = base.size
    quemado, borde, fuego = (m.resize(tam, Image.BOX) for m in (quemado, borde, fuego))
    imagen = Image.composite(Image.new("RGB", tam, QUEMADO), base, quemado.point(lambda v: v * 45 // 100))
    imagen = Image.composite(Image.new("RGB", tam, QUEMADO), imagen, borde)
    return Image.composite(Image.new("RGB", tam, FUEGO), imagen, fuego)


def capa(analisis, tipo):
    return next(c for c in analisis["layers"] if c["kind"] == tipo)


def medida_km(medida):
    """La primera medida en m o km dentro del perímetro del incendio, venga como venga. Sin ella,
    None."""
    if isinstance(medida, dict):
        if medida.get("unit") in ("m", "km") and isinstance(medida.get("value"), (int, float)):
            km = medida["value"] / (1000 if medida["unit"] == "m" else 1)
            cota = {"lower": "≥ ", "upper": "≤ "}.get(medida.get("bound") or "", "")
            return f"{cota}{numero(km, 0 if km >= 100 else 1)} km"
        for valor in medida.values():
            if (texto := medida_km(valor)) is not None:
                return texto
    return None


def carreteras_precalculadas(analysis_id):
    """Las carreteras afectadas de frontend/public/capas/<slug>/carreteras.json hechas con este análisis, o None."""
    for archivo in sorted(CAPAS.glob("*/carreteras.json")):
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        if datos.get("analysis_id") == analysis_id:
            return datos.get("roads", [])
    return None


def cifras(analisis):
    """Las filas del comunicado, debajo de las hectáreas: (valor, texto, en curso), en su orden. Lo que el
    análisis no trae sale «en curso». El fuego activo no va: no es una cifra
    del comunicado que pidió el mentor, y con JPEG su extensión es poco fiable (lo avisa la ficha
    de la entrada). Se ve en la miniatura."""
    quemado = capa(analisis, "burned_area")
    perimetro = medida_km(quemado.get("fire_perimeter"))
    print(f"Perímetro del incendio: {perimetro or 'no está en el análisis → en curso'}")
    filas = [(perimetro or "—", "perímetro del incendio", perimetro is None)]

    nucleos = (analisis.get("nearby") or {}).get("settlements") or []
    for nucleo in sorted(nucleos, key=lambda n: n["distance"]["value"])[:2]:  # los dos más cercanos
        rumbo = RUMBOS[math.floor(nucleo["bearing_deg"] / 45 + 0.5) % 8]
        filas.append((f"{numero(nucleo['distance']['value'] / 1000, 1)} km",
                      f"{nucleo['name']}, al {rumbo} del frente", False))

    # Las carreteras afectadas: las del análisis (`affected_roads`) o, si no las trae, las que la web precalcula
    # para este mismo análisis (ADR 0008).
    carreteras = analisis.get("affected_roads")
    if isinstance(carreteras, dict):
        carreteras = next((v for v in carreteras.values() if isinstance(v, list)), None)
    if carreteras is None:
        carreteras = carreteras_precalculadas(analisis.get("id"))
    if carreteras is None:
        print("Carreteras afectadas: no están en el análisis → en curso")
        filas.append(("—", "carreteras afectadas", True))
        return filas
    nombres = [c.get("ref") or c.get("name") or "?" for c in carreteras]
    print(f"Carreteras afectadas: {', '.join(nombres) or 'ninguna'}")
    etiqueta = "carreteras afectadas"
    for i, nombre in enumerate(nombres):  # las que quepan enteras
        siguiente = f"{etiqueta}{' · ' if i == 0 else ', '}{nombre}"
        if len(siguiente) >= ETIQUETA:
            etiqueta += "…"
            break
        etiqueta = siguiente
    filas.append((numero(len(nombres)), etiqueta, False))
    return filas


def cabe(etiqueta):
    """La etiqueta de una fila, cortada si no cabe en la tarjeta."""
    return etiqueta if len(etiqueta) <= ETIQUETA else etiqueta[: ETIQUETA - 1] + "…"


def texto(x, y, contenido, tam, color=INK, familia=SANS, peso=None, ancla=None, espaciado=None, cursiva=False):
    atributos = [f'x="{x}"', f'y="{y}"', f'fill="{color}"', f'font-size="{tam}"', f'font-family="{familia}"']
    if peso:
        atributos.append(f'font-weight="{peso}"')
    if ancla:
        atributos.append(f'text-anchor="{ancla}"')
    if espaciado:
        atributos.append(f'letter-spacing="{espaciado}"')
    if cursiva:
        atributos.append('font-style="italic"')
    return f'<text {" ".join(atributos)}>{contenido}</text>'


def esc(cadena):
    return html.escape(cadena, quote=False)


def cabecera():
    return [
        texto(40, 52, "8 · DE LA IMAGEN AL COMUNICADO · ÁVILA-MADRID, 26 JUL", 8, MUTED, MONO, 500,
              espaciado="0.18em"),
        texto(40, 100, "Las cifras del comunicado, en segundos y no en horas", 40, INK, SERIF,
              espaciado="-0.01em"),
        texto(40, 132, "Los servicios de emergencia piden hectáreas y perímetro para sus comunicados", 16, MUTED),
    ]


def miniatura(ident, imagen, x, y):
    w, h = MINI
    return [
        f'<clipPath id="comunicado-{ident}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4"/></clipPath>',
        f'<image href="{jpeg(imagen)}" x="{x}" y="{y}" width="{w}" height="{h}" '
        f'clip-path="url(#comunicado-{ident})"/>',
    ]


def pie(x, nombre, lineas):
    """El nombre del paso y sus líneas; la cifra de cada línea, si la hay, en negrita."""
    partes = [texto(x, 408, nombre, 16, INK, SANS, 600)]
    for i, (cifra, resto) in enumerate(lineas):
        negrita = f'<tspan fill="{INK}" font-weight="600">{esc(cifra)}</tspan>' if cifra else ""
        partes.append(texto(x, 428 + 18 * i, negrita + esc(resto), 12, MUTED, MONO))
    return partes


def pasos(base, swir, resultado):
    """La imagen (la SWIR asoma detrás de la True Color) → ClassiFire, sobre la misma True Color."""
    partes = miniatura("swir", swir, 56, 164)
    partes.append(f'<rect x="37" y="177" width="{MINI[0] + 6}" height="{MINI[1] + 6}" rx="6" fill="{PAPER}"/>')
    partes += miniatura("tc", base, 40, 180)
    partes += miniatura("resultado", resultado, 432, 180)
    for x1, x2 in ((400, 424), (776, 800)):  # a media altura de las miniaturas
        partes.append(f'<line x1="{x1}" y1="280" x2="{x2}" y2="280" stroke="{MUTED}" stroke-width="1.2" '
                      f'marker-end="url(#arrow)"/>')
    partes += pie(40, "La imagen", [("", "Sentinel-2 · 26 jul · 13:20 h"),
                                    ("", "True Color y SWIR, de Copernicus Browser")])
    partes += pie(432, "ClassiFire", [(segundos(BASICO), " · sobre la imagen"),
                                      (segundos(EN_EL_MAPA), " · en el mapa, en hectáreas")])
    return partes


def comunicado(analisis):
    """La tarjeta: las hectáreas en grande, con su horquilla, y debajo las demás cifras."""
    x, y, w, h = 808, 164, 432, 292
    area = capa(analisis, "burned_area")["measures"]["area"]
    lo, hi = area["range"]
    partes = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#ffffff" stroke="{INK}" stroke-width="1"/>',
        texto(x + 24, y + 32, "El comunicado", 16, INK, SANS, 600),
        texto(x + w - 24, y + 32, f'a los <tspan fill="{INK}" font-weight="600">{segundos(CIFRAS)}</tspan>', 12,
              MUTED, MONO, ancla="end"),
        texto(x + 24, y + 84, f"{numero(area['value'])} ha", 40, ACCENT, SERIF),
        texto(x + 24, y + 106, f"quemadas · entre {numero(lo)} y {numero(hi)}", 12, MUTED, MONO),
        f'<line x1="{x + 24}" y1="{y + 120}" x2="{x + w - 24}" y2="{y + 120}" stroke="{RULE}" stroke-width="1"/>',
    ]
    for i, (valor, etiqueta, en_curso) in enumerate(cifras(analisis)):
        fy = y + 148 + 30 * i
        partes.append(texto(x + 24, fy, esc(valor), 16, MUTED if en_curso else INK, SANS, 600))
        partes.append(texto(x + 132, fy, esc(cabe(etiqueta)), 12, MUTED, MONO))
        if en_curso:
            partes.append(ficha(x + w - 24, fy - 4, "en_curso", ancla="end")[0])  # la ficha común
    partes.append(texto(x + 24, y + h - 14, "Informa; no recomienda medios (Ley de IA).", 14, MUTED, SERIF,
                        cursiva=True))
    return partes


def escala():
    """Desde que llega la imagen, a escala: ClassiFire frente a Copernicus EMS. 140 px por hora: 7 h llegan a
    x = 1220, y nuestros segundos, a un píxel del cero."""
    x0, px_h, y1, y2 = 240, 140, 544, 612
    partes = [
        texto(40, 500, "DESDE QUE LLEGA LA IMAGEN · A ESCALA", 8, MUTED, MONO, 500, espaciado="0.18em"),
        f'<line x1="{x0}" y1="{y1 - 24}" x2="{x0}" y2="{y2 + 12}" stroke="{RULE_SOLID}" stroke-width="1" '
        f'stroke-dasharray="3,3"/>',
        texto(x0, 640, "llega la imagen", 12, SOFT, MONO, ancla="middle"),
        # ClassiFire
        texto(40, y1 - 2, "ClassiFire", 16, INK, SANS, 600),
        texto(40, y1 + 16, "automático", 12, MUTED, MONO),
        f'<circle cx="{x0 + CIFRAS / 3600 * px_h:.1f}" cy="{y1}" r="6" fill="{ACCENT}"/>',
        texto(262, y1 + 14, segundos(CIFRAS), 40, ACCENT, SERIF),
        texto(332, y1 + 10, "a esta escala, un píxel", 14, INK, SERIF, cursiva=True),
        # Copernicus EMS
        texto(40, y2 - 2, "Copernicus EMS", 16, INK, SANS, 600),
        texto(40, y2 + 16, "con un operador", 12, MUTED, MONO),
        f'<line x1="{x0}" y1="{y2}" x2="{x0 + EMS_DELINEACION * px_h}" y2="{y2}" stroke="{MUTED}" '
        f'stroke-width="2"/>',
    ]
    for hora in range(1, EMS_DELINEACION):
        x = x0 + hora * px_h
        partes.append(f'<line x1="{x}" y1="{y2 - 5}" x2="{x}" y2="{y2 + 5}" stroke="{MUTED}" stroke-width="1"/>')
    hitos = ((EMS_PRIMERA, "primera estimación", "middle"), (EMS_DELINEACION, "delineación", "end"))
    for horas, nombre, ancla in hitos:
        x = x0 + horas * px_h
        partes.append(f'<circle cx="{x}" cy="{y2}" r="6" fill="{INK}"/>')
        partes.append(texto(x, y2 - 16, f"{horas} h", 40, INK, SERIF, ancla="middle"))
        partes.append(texto(x + (16 if ancla == "end" else 0), 640, nombre, 12, MUTED, MONO, ancla=ancla))
    return partes


def leyenda():
    partes = ['<line x1="40" y1="660" x2="1240" y2="660" stroke="rgba(0,37,50,0.10)" stroke-width="0.8"/>']
    for x, color, nombre in ((40, QUEMADO, "Área quemada"), (152, FUEGO, "Fuego activo")):
        partes.append(f'<rect x="{x}" y="674" width="12" height="12" rx="2" fill="rgb{color}"/>')
        partes.append(texto(x + 18, 684, nombre, 10, MUTED, SANS))
    for y, nota in (
        (684, "Ávila-Madrid, par oficial (9930 × 6141 px): Sentinel-2, 26 jul 2026, 11:20 UTC. Situado en el mapa "
              "por registro; tiempos medidos el 15 oct en un PC del equipo."),
        (700, "Copernicus EMS (Rapid Mapping): sus plazos de servicio, desde que recibe la imagen. Es también la "
              "verdad de referencia con la que nos comparamos (diagrama 9)."),
    ):
        partes.append(texto(272, y, nota, 10, MUTED, SANS, cursiva=True))
    return partes


def construir(carpeta):
    analisis = json.loads((carpeta / "analysis.json").read_text(encoding="utf-8"))
    base = recorte(carpeta / analisis["images"]["true_color"]["path"])
    swir = recorte(carpeta / analisis["images"]["swir"]["path"])
    quemado, fuego = capa(analisis, "burned_area"), capa(analisis, "active_fire")
    resultado = miniatura_resultado(base, mascara(quemado), mascara(fuego))

    svg = cabecera() + pasos(base, swir, resultado) + comunicado(analisis) + escala() + leyenda()
    desc = (f"Ávila-Madrid, 26 jul: de la imagen de Sentinel-2 al análisis de ClassiFire (el resultado básico en "
            f"{segundos(BASICO)} y en el mapa, en hectáreas, a los {segundos(EN_EL_MAPA)}) y a las cifras del "
            f"comunicado a los {segundos(CIFRAS)} ({numero(quemado['measures']['area']['value'])} ha quemadas), "
            f"frente a las {EMS_PRIMERA} h de la primera estimación y las {EMS_DELINEACION} h de la delineación "
            f"de Copernicus EMS.")
    return PLANTILLA.replace("<!--DESC-->", esc(desc)).replace("<!--SVG-->", "\n        ".join(svg))


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    carpeta, salida = Path(sys.argv[1]), Path(sys.argv[2])
    salida.write_text(construir(carpeta), encoding="utf-8")
    print(f"{salida}: {salida.stat().st_size / 1024:.0f} KB")


PLANTILLA = r"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>De la imagen al comunicado</title>
  <link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: 'Geist', system-ui, sans-serif; background: #f1f1ed; color: #002532; min-height: 100vh; padding: 3rem 2rem; }
    .frame { max-width: 1320px; margin: 0 auto; }
    .diagram-container { width: 100%; overflow-x: auto; }
    svg { width: 100%; min-width: 1280px; display: block; }
    @media print {
      .diagram-container { overflow-x: visible; }
      svg { min-width: 0; }
    }
  </style>
</head>
<body>
  <!-- Generado por scripts/construir_diagrama_comunicado.py: los cambios se hacen allí. -->
  <div class="frame">
    <div class="diagram-container">
      <svg viewBox="0 0 1280 720" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="comunicado-title comunicado-desc">
        <title id="comunicado-title">Las cifras del comunicado, en segundos y no en horas</title>
        <desc id="comunicado-desc"><!--DESC--></desc>
        <defs>
          <marker id="arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="#646459"/></marker>
        </defs>
        <rect width="100%" height="100%" fill="#f1f1ed"/>
        <!--SVG-->
      </svg>
    </div>
  </div>
</body>
</html>
"""

if __name__ == "__main__":
    main()
