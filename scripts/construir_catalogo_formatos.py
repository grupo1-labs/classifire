# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10", "rasterio>=1.4", "numpy"]
# ///
"""Construye docs/diagramas/anexo-formatos.html: catálogo de los 8 formatos en que
pueden llegar las imágenes del reto, con miniaturas reales embebidas en el HTML.

Uso (desde la raíz del repo, tras generar los casos con generar_casos.py):
    uv run scripts/construir_catalogo_formatos.py data/external/casos/sierra-oeste-2026-07-24 \
        docs/diagramas/anexo-formatos.html
"""
import base64
import io
import sys
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image, ImageDraw
from rasterio.warp import transform as transformar

Image.MAX_IMAGE_PIXELS = None
PLANTILLA = r"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Ocho formas de recibir las mismas dos imágenes</title>
  <link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    :root {
      --color-paper:  #f1f1ed;
      --color-ink:    #002532;
      --color-muted:  #646459;
      --color-soft:   #4e6367;
      --font-sans:    'Geist', system-ui, sans-serif;
      --font-serif:   'Instrument Serif', serif;
      --font-mono:    'Geist Mono', ui-monospace, monospace;
    }
    body { font-family: var(--font-sans); background: var(--color-paper); color: var(--color-ink); min-height: 100vh; padding: 3rem 2rem; }
    .frame { max-width: 1320px; margin: 0 auto; }
    .eyebrow { font-family: var(--font-mono); font-size: 0.66rem; font-weight: 500; letter-spacing: 0.18em; text-transform: uppercase; color: var(--color-muted); margin-bottom: 0.5rem; }
    h1 { font-family: var(--font-serif); font-size: clamp(1.5rem, 2.4vw + 0.75rem, 2rem); font-weight: 400; letter-spacing: -0.02em; line-height: 1.15; margin-bottom: 0.5rem; }
    .subtitle { font-size: 1rem; line-height: 1.55; color: var(--color-muted); max-width: 70ch; margin-bottom: 1.5rem; }
    .diagram-container { width: 100%; overflow-x: auto; }
    svg { width: 100%; min-width: 1280px; display: block; }
    .footer { margin-top: 1.5rem; padding-top: 1.25rem; border-top: 1px solid rgba(0,37,50,0.10); font-family: var(--font-mono); font-size: 0.72rem; letter-spacing: 0.06em; color: var(--color-soft); display: flex; justify-content: space-between; flex-wrap: wrap; gap: 0.5rem; }
    @media print {
      .diagram-container { overflow-x: visible; }
      svg { min-width: 0; }
    }
  </style>
</head>
<body>
  <div class="frame">
    <p class="eyebrow">Anexo · Variantes de formato (A1–A8)</p>
    <h1>Ocho formas de recibir las mismas dos imágenes</h1>
    <p class="subtitle">La misma escena del 24 de julio, tal como podría llegarnos el día del reto. Cada caso cambia los colores, la escala o lo que significa un píxel: antes de aplicar ningún umbral hay que saber en cuál estamos.</p>

    <div class="diagram-container">
      <svg viewBox="0 0 1280 704" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="anexo-formatos-title anexo-formatos-desc">
        <title id="anexo-formatos-title">Ocho formas de recibir las mismas dos imágenes</title>
        <desc id="anexo-formatos-desc">Catálogo de los ocho formatos en que pueden llegar las imágenes del reto, con miniaturas reales del incendio de la Sierra Oeste, cómo reconocer cada uno y qué implica para el análisis.</desc>
        <rect width="100%" height="100%" fill="#f1f1ed"/>
        <!--SVG-->
      </svg>
    </div>

    <div class="footer">
      <span>reto indra · catálogo de entradas (casos A1–A8)</span>
      <span>generado con scripts/generar_casos.py · detalle en docs/preparacion.md</span>
    </div>
  </div>
</body>
</html>
"""
casos, salida = Path(sys.argv[1]), Path(sys.argv[2])
CAJA = (2440, 1100, 3140, 1500)  # x0, y0, x1, y1 en píxeles de la escena (20 m)
TAM = (560, 320)                  # 2x de 280x160
PAPEL2 = (227, 226, 218)


def recorte(ruta, caja=CAJA):
    return Image.open(ruta).convert("RGB").crop(caja).resize(TAM, Image.LANCZOS)


def cortina(izq, der):
    """Mitad izquierda de una imagen y mitad derecha de otra, con una línea divisoria."""
    im = izq.copy()
    im.paste(der.crop((TAM[0] // 2, 0, *TAM)), (TAM[0] // 2, 0))
    ImageDraw.Draw(im).line([(TAM[0] // 2, 0), (TAM[0] // 2, TAM[1])], fill=(241, 241, 237), width=3)
    return im


def b64(im):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=78, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


pl = casos / "png-lineal"
tc, sw = recorte(pl / "true_color.png"), recorte(pl / "swir.png")
img = {}
img["A1"] = cortina(tc, sw)

# A2: escena completa con el mismo aspecto que la miniatura
completa = Image.open(pl / "true_color.png").convert("RGB")
w, h = completa.size
alto = round(w * TAM[1] / TAM[0])
y0 = (h - alto) // 2
img["A2"] = completa.crop((0, y0, w, y0 + alto)).resize(TAM, Image.LANCZOS)
escala_a2 = TAM[0] / w  # px de miniatura (2x) por px de escena

# A3: True Color grande y SWIR pequeño sobre fondo neutro
a3 = Image.new("RGB", TAM, PAPEL2)
a3.paste(tc.resize((320, 182), Image.LANCZOS), (24, 24))
a3.paste(sw.resize((160, 91), Image.LANCZOS), (376, 205))
img["A3"] = a3

img["A4"] = cortina(tc, recorte(casos / "true-color-hoc/true_color.png"))
img["A5"] = cortina(sw, recorte(casos / "swir-b12-b11-b8a/swir.png"))
img["A6"] = sw
img["A8"] = sw

# A7: tres bandas en gris apiladas
with rasterio.open(casos / "bandas/bandas.tif") as src:
    nombres = list(src.descriptions)
    ventana = rasterio.windows.Window(CAJA[0], CAJA[1], CAJA[2] - CAJA[0], CAJA[3] - CAJA[1])
    grises = {}
    for banda in ("B8A", "B11", "B12"):
        dn = src.read(nombres.index(banda) + 1, window=ventana).astype("float32") / 10000
        grises[banda] = Image.fromarray((np.clip(dn * 2.5, 0, 1) * 255).astype("uint8")).convert("RGB")
a7 = Image.new("RGB", TAM, PAPEL2)
for i, banda in enumerate(("B8A", "B11", "B12")):
    a7.paste(grises[banda].resize((360, 206), Image.LANCZOS), (24 + i * 76, 20 + i * 44))
img["A7"] = a7

# Coordenadas reales de las esquinas del recorte (para A6)
with rasterio.open(casos / "geotiff-8bit/swir.tif") as src:
    xs, ys = zip(*[src.transform * (x, y) for x, y in ((CAJA[0], CAJA[1]), (CAJA[2], CAJA[3]))])
    lon, lat = transformar(src.crs, "EPSG:4326", list(xs), list(ys))
coord_no = f"{lat[0]:.2f}° N · {abs(lon[0]):.2f}° O".replace(".", ",")
coord_se = f"{lat[1]:.2f}° N · {abs(lon[1]):.2f}° O".replace(".", ",")

# A8: barra de 2 km. El recorte mide 700 px x 20 m = 14 km sobre 264 px de miniatura
km_px = 264 / 14

datos = {k: b64(v) for k, v in img.items()}
ventana_a2 = {"x": 0.30, "y": 0.22, "w": 0.30, "h": 0.40}  # ventana ilustrativa, en fracción

PAPER, INK, MUTED, SOFT, ACCENT = "#f1f1ed", "#002532", "#646459", "#4e6367", "#006b74"
SANS, MONO = "'Geist', sans-serif", "'Geist Mono', monospace"

tarjetas = [
    ("A1", "EL MÁS PROBABLE", "Dos PNG con render lineal", "8 bits · 3 canales · sin CRS",
     ["Color o reflectancia ≈ valor/255/2,5.", "Es la base sobre la que construimos."], True),
    ("A2", "ESCALA", "Recorte a cualquier zoom", "tamaño de pantalla · sin barra",
     ["Sin escala no hay hectáreas: casar con", "nuestras escenas o preguntarla."], False),
    ("A3", "ALINEACIÓN", "Tamaños distintos", "dimensiones TC ≠ SWIR",
     ["Corregistrar usando B04, que", "aparece en las dos imágenes."], False),
    ("A4", "RENDER", "Render no lineal", "aspecto lavado · histograma comprimido",
     ["Estimar la curva (HOC: ∛(0,6·ρ)) antes", "de aproximar reflectancia."], False),
    ("A5", "COMPOSICIÓN", "Otra composición «SWIR»", "vegetación azul → B12-B11-B8A",
     ["Identificar las bandas antes de", "aplicar umbrales de color."], False),
    ("A6", "GEORREFERENCIA", "GeoTIFF georreferenciado", "CRS + geotransformación",
     ["Hectáreas, perímetros y mapas", "directos, sin suposiciones."], False),
    ("A7", "REFLECTANCIA", "Bandas en bruto", "uint16/float · más de 3 bandas",
     ["Índices reales: NBR, regla de fuego", "activo, NHI si es L1C."], False),
    ("A8", "ANOTACIONES", "Con elementos encima", "leyenda · logo · fecha · escala",
     ["Enmascararlos y aprovechar la", "escala y la fecha que traen."], False),
]


def chip(x, y, texto, ancla="start"):
    """Etiqueta oscura sobre la miniatura (mono 8, ancho 0,62 em por carácter + margen)."""
    ancho = round(len(texto) * 8 * 0.62 + 12)
    rx = x if ancla == "start" else x - ancho
    return (f'<rect x="{rx}" y="{y}" width="{ancho}" height="14" rx="2" fill="rgba(0,37,50,0.78)"/>'
            f'<text x="{rx + ancho / 2}" y="{y + 10}" fill="{PAPER}" font-size="8" font-family="{MONO}" '
            f'text-anchor="middle" letter-spacing="0.06em">{texto}</text>')


svg = []
for i, (cod, cat, nombre, reconoce, implica, focal) in enumerate(tarjetas):
    cx = 44 + (i % 4) * 304
    cy = 40 + (i // 4) * 304
    ix, iy, iw, ih = cx + 8, cy + 8, 264, 152
    trazo = ACCENT if focal else "rgba(0,37,50,0.16)"
    relleno = "rgba(0,176,189,0.10)" if focal else "#ffffff"
    svg.append(f'<rect x="{cx}" y="{cy}" width="280" height="280" rx="6" fill="{relleno}" '
               f'stroke="{trazo}" stroke-width="{1.2 if focal else 1}"/>')
    svg.append(f'<clipPath id="c{cod}"><rect x="{ix}" y="{iy}" width="{iw}" height="{ih}" rx="3"/></clipPath>')
    svg.append(f'<image href="{datos[cod]}" x="{ix}" y="{iy}" width="{iw}" height="{ih}" '
               f'preserveAspectRatio="xMidYMid slice" clip-path="url(#c{cod})"/>')
    # Anotaciones propias de cada caso
    if cod == "A1":
        svg += [chip(ix + 6, iy + ih - 20, "TRUE COLOR"), chip(ix + iw - 6, iy + ih - 20, "SWIR", "end")]
    elif cod == "A2":
        vx, vy = ix + iw * ventana_a2["x"], iy + ih * ventana_a2["y"]
        svg.append(f'<rect x="{vx:.0f}" y="{vy:.0f}" width="{iw * ventana_a2["w"]:.0f}" height="{ih * ventana_a2["h"]:.0f}" '
                   f'fill="none" stroke="{PAPER}" stroke-width="1.4" stroke-dasharray="4,3"/>')
        svg.append(chip(ix + 6, iy + ih - 20, "VENTANA EXPORTADA: ¿CUÁL?"))
    elif cod == "A3":
        svg += [chip(ix + 12, iy + 106, "TC · 10 m"), chip(ix + iw - 8, iy + ih - 20, "SWIR · 20 m", "end")]
    elif cod == "A4":
        svg += [chip(ix + 6, iy + ih - 20, "LINEAL"), chip(ix + iw - 6, iy + ih - 20, "HIGHLIGHT OPT.", "end")]
    elif cod == "A5":
        svg += [chip(ix + 6, iy + ih - 20, "B12·B8A·B4"), chip(ix + iw - 6, iy + ih - 20, "B12·B11·B8A", "end")]
    elif cod == "A6":
        for f in (1 / 3, 2 / 3):
            svg.append(f'<line x1="{ix + iw * f:.0f}" y1="{iy}" x2="{ix + iw * f:.0f}" y2="{iy + ih}" '
                       f'stroke="{PAPER}" stroke-width="0.8" stroke-dasharray="3,3" opacity="0.7"/>')
            svg.append(f'<line x1="{ix}" y1="{iy + ih * f:.0f}" x2="{ix + iw}" y2="{iy + ih * f:.0f}" '
                       f'stroke="{PAPER}" stroke-width="0.8" stroke-dasharray="3,3" opacity="0.7"/>')
        svg += [chip(ix + 6, iy + 6, coord_no), chip(ix + iw - 6, iy + ih - 20, coord_se, "end")]
    elif cod == "A7":
        for j, banda in enumerate(("B8A", "B11", "B12")):
            svg.append(chip(ix + 12 + j * 38, iy + 10 + j * 22, banda))
    elif cod == "A8":
        bx, by = ix + 10, iy + ih - 16
        svg.append(f'<rect x="{bx - 4}" y="{by - 18}" width="{km_px * 2 + 32:.0f}" height="26" rx="2" fill="rgba(241,241,237,0.86)"/>')
        svg.append(f'<line x1="{bx}" y1="{by}" x2="{bx + km_px * 2:.0f}" y2="{by}" stroke="{INK}" stroke-width="2"/>')
        svg.append(f'<text x="{bx}" y="{by - 6}" fill="{INK}" font-size="8" font-family="{MONO}">0</text>')
        svg.append(f'<text x="{bx + km_px * 2:.0f}" y="{by - 6}" fill="{INK}" font-size="8" font-family="{MONO}" text-anchor="middle">2 km</text>')
        svg.append(chip(ix + iw - 6, iy + 6, "2026-07-24 · 11:19 UTC", "end"))
        svg.append(chip(ix + iw - 6, iy + ih - 20, "© COPERNICUS SENTINEL", "end"))
    # Texto de la tarjeta
    color_tag = ACCENT if focal else MUTED
    peso_tag = 600 if focal else 500
    svg.append(f'<text x="{cx + 12}" y="{cy + 182}" fill="{color_tag}" font-size="8" font-weight="{peso_tag}" '
               f'font-family="{MONO}" letter-spacing="0.18em">{cod} · {cat}</text>')
    svg.append(f'<text x="{cx + 12}" y="{cy + 204}" fill="{INK}" font-size="14" font-weight="600" font-family="{SANS}">{nombre}</text>')
    svg.append(f'<text x="{cx + 12}" y="{cy + 224}" fill="{SOFT}" font-size="9" font-family="{MONO}">{reconoce}</text>')
    for k, linea in enumerate(implica):
        svg.append(f'<text x="{cx + 12}" y="{cy + 248 + k * 16}" fill="{MUTED}" font-size="11" font-family="{SANS}">{linea}</text>')

leyenda = f"""
        <line x1="44" y1="652" x2="1236" y2="652" stroke="rgba(0,37,50,0.10)" stroke-width="0.8"/>
        <rect x="44" y="668" width="16" height="16" rx="3" fill="rgba(0,176,189,0.10)" stroke="{ACCENT}" stroke-width="1"/>
        <text x="68" y="680" fill="{MUTED}" font-size="8.5" font-family="{SANS}">Caso más probable</text>
        <rect x="188" y="668" width="16" height="16" rx="3" fill="#ffffff" stroke="rgba(0,37,50,0.16)" stroke-width="1"/>
        <text x="212" y="680" fill="{MUTED}" font-size="8.5" font-family="{SANS}">Caso alternativo</text>
        <text x="320" y="680" fill="{MUTED}" font-size="8.5" font-family="{SANS}" font-style="italic">Miniaturas reales del incendio de la Sierra Oeste, 24 jul 2026: recorte de 14 × 8 km (A2, escena completa). Casos completos en data/external/casos/.</text>"""

html = (PLANTILLA
        .replace("<!--SVG-->", "\n        ".join(svg) + leyenda))
salida.write_text(html, encoding="utf-8")
print(f"{salida}: {salida.stat().st_size / 1024:.0f} KB · NO {coord_no} · SE {coord_se}")

