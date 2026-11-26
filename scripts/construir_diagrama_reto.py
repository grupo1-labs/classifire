# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Construye docs/diagramas/1-reto.html: la misma zona del incendio en color real y en
SWIR, con marcadores numerados que señalan qué se ve (y qué no) en cada imagen.

Uso (desde la raíz del repo, tras generar los casos con generar_casos.py):
    uv run scripts/construir_diagrama_reto.py data/external/casos/sierra-oeste-2026-07-24/png-lineal \
        docs/diagramas/1-reto.html
"""

import base64
import io
import sys
from pathlib import Path

from PIL import Image

Image.MAX_IMAGE_PIXELS = None
CAJA = (2440, 1100, 3140, 1500)  # 700 x 400 px a 20 m = 14 x 8 km
PANEL = (560, 320)                # tamaño del panel en el SVG
INK, MUTED, SOFT, ACCENT, PAPER = "#002532", "#646459", "#4e6367", "#006b74", "#f1f1ed"
SANS, MONO = "'Geist', sans-serif", "'Geist Mono', monospace"

# (número, nombre, en color real, en SWIR, posición relativa en el recorte, focal)
MARCAS = [
    (1, "Humo", "lo tapa todo", "velo cian translúcido", (0.80, 0.40), False),
    (2, "Frente activo", "invisible bajo el humo", "rojo intenso: arde ahora", (0.38, 0.84), True),
    (3, "Área quemada", "mancha oscura", "granate", (0.13, 0.62), False),
    (4, "Vegetación sana", "verde apagado", "verde brillante", (0.26, 0.12), False),
    (5, "Embalse", "verde azulado", "negro", (0.33, 0.40), False),
]


def miniatura(ruta):
    im = Image.open(ruta).convert("RGB").crop(CAJA).resize((PANEL[0] * 2, PANEL[1] * 2), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def panel(x, y, href, titulo, subtitulo, ident):
    partes = [
        f'<text x="{x}" y="{y - 30}" fill="{INK}" font-size="8" font-weight="500" font-family="{MONO}" letter-spacing="0.18em">{titulo}</text>',
        f'<text x="{x}" y="{y - 12}" fill="{MUTED}" font-size="12" font-family="{SANS}">{subtitulo}</text>',
        f'<clipPath id="{ident}"><rect x="{x}" y="{y}" width="{PANEL[0]}" height="{PANEL[1]}" rx="4"/></clipPath>',
        f'<image href="{href}" x="{x}" y="{y}" width="{PANEL[0]}" height="{PANEL[1]}" clip-path="url(#{ident})"/>',
    ]
    for num, _, _, _, (fx, fy), focal in MARCAS:
        cx, cy = x + fx * PANEL[0], y + fy * PANEL[1]
        relleno = ACCENT if focal else INK
        partes.append(f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="12" fill="{relleno}" stroke="{PAPER}" stroke-width="2"/>')
        partes.append(f'<text x="{cx:.0f}" y="{cy + 4:.0f}" fill="{PAPER}" font-size="11" font-weight="600" '
                      f'font-family="{SANS}" text-anchor="middle">{num}</text>')
    return partes


def main():
    origen, salida = Path(sys.argv[1]), Path(sys.argv[2])
    svg = []
    svg += panel(48, 72, miniatura(origen / "true_color.png"), "COLOR REAL · TRUE COLOR",
                 "Lo que vería el ojo humano", "panel-tc")
    svg += panel(672, 72, miniatura(origen / "swir.png"), "INFRARROJO DE ONDA CORTA · SWIR",
                 "Bandas invisibles al ojo que atraviesan el humo", "panel-swir")

    # Leyenda numerada: cinco columnas bajo los paneles
    svg.append(f'<line x1="48" y1="424" x2="1232" y2="424" stroke="rgba(0,37,50,0.10)" stroke-width="0.8"/>')
    for i, (num, nombre, tc, swir, _, focal) in enumerate(MARCAS):
        x = 48 + i * 240
        color = ACCENT if focal else INK
        svg.append(f'<circle cx="{x + 10}" cy="{452}" r="10" fill="{color}"/>')
        svg.append(f'<text x="{x + 10}" y="{456}" fill="{PAPER}" font-size="10" font-weight="600" font-family="{SANS}" text-anchor="middle">{num}</text>')
        svg.append(f'<text x="{x + 28}" y="{457}" fill="{INK}" font-size="14" font-weight="600" font-family="{SANS}">{nombre}</text>')
        svg.append(f'<text x="{x}" y="{484}" fill="{SOFT}" font-size="8" font-family="{MONO}" letter-spacing="0.12em">COLOR REAL</text>')
        svg.append(f'<text x="{x}" y="{500}" fill="{MUTED}" font-size="11" font-family="{SANS}">{tc}</text>')
        svg.append(f'<text x="{x}" y="{520}" fill="{SOFT}" font-size="8" font-family="{MONO}" letter-spacing="0.12em">SWIR</text>')
        peso = ' font-weight="600"' if focal else ""
        svg.append(f'<text x="{x}" y="{536}" fill="{ACCENT if focal else MUTED}" font-size="11"{peso} font-family="{SANS}">{swir}</text>')
    svg.append(f'<text x="48" y="572" fill="{MUTED}" font-size="8.5" font-family="{SANS}" font-style="italic">'
               f'Sierra Oeste de Madrid · 24 jul 2026, 11:19 UTC · Sentinel-2 · zona de 14 × 8 km. '
               f'El reto: detectar y caracterizar el incendio a partir de estas dos imágenes.</text>')

    html = PLANTILLA.replace("<!--SVG-->", "\n        ".join(svg))
    salida.write_text(html, encoding="utf-8")
    print(f"{salida}: {salida.stat().st_size / 1024:.0f} KB")


PLANTILLA = r"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>El reto en una imagen</title>
  <link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: 'Geist', system-ui, sans-serif; background: #f1f1ed; color: #002532; min-height: 100vh; padding: 3rem 2rem; }
    .frame { max-width: 1320px; margin: 0 auto; }
    .eyebrow { font-family: 'Geist Mono', ui-monospace, monospace; font-size: 0.66rem; font-weight: 500; letter-spacing: 0.18em; text-transform: uppercase; color: #646459; margin-bottom: 0.5rem; }
    h1 { font-family: 'Instrument Serif', serif; font-size: clamp(1.5rem, 2.4vw + 0.75rem, 2rem); font-weight: 400; letter-spacing: -0.02em; line-height: 1.15; margin-bottom: 1.5rem; }
    .diagram-container { width: 100%; overflow-x: auto; }
    svg { width: 100%; min-width: 1280px; display: block; }
    @media print {
      .diagram-container { overflow-x: visible; }
      svg { min-width: 0; }
    }
  </style>
</head>
<body>
  <div class="frame">
    <p class="eyebrow">1 · El reto en una imagen</p>
    <h1>El humo esconde el fuego; el infrarrojo lo revela</h1>
    <div class="diagram-container">
      <svg viewBox="0 0 1280 600" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="reto-title reto-desc">
        <title id="reto-title">El humo esconde el fuego; el infrarrojo lo revela</title>
        <desc id="reto-desc">La misma zona del incendio de la Sierra Oeste en color real y en infrarrojo de onda corta, con cinco elementos señalados: humo, frente activo, área quemada, vegetación sana y embalse, y cómo se ve cada uno en cada imagen.</desc>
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
