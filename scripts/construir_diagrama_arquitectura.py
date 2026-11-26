# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Construye docs/diagramas/6-arquitectura.html: la arquitectura real, el camino de un par de punta a punta,
con miniaturas del par oficial de Ávila-Madrid y de lo que enseña el visor (sus capas sobre la imagen).

Uso (desde la raíz del repo):
    cd backend && uv run wildfire analyze --external all --date 2026-07-26 -o <carpeta> \\
        ../data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg \\
        ../data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg
    cd .. && uv run scripts/construir_diagrama_arquitectura.py data/reto/madrid-avila <carpeta> \\
        docs/diagramas/6-arquitectura.html
    python3 scripts/exportar_diagramas.py docs/diagramas/6-arquitectura.html

De la carpeta del análisis solo se usan los contornos en píxeles de su `analysis.json`, para la miniatura del
visor. Las cajas, los tiempos y los textos son constantes de la plantilla de abajo: se editan aquí y se
vuelve a construir. Los tiempos son los medidos el 26 nov en un portátil (Ryzen 5 5600H), la segunda de dos pasadas
con `--external all` (los `timings` y los segundos de cada extra en ese `analysis.json`).
"""

import base64
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


Image.MAX_IMAGE_PIXELS = None
FULL_SIZE = (9930, 6141)            # el par oficial de Ávila-Madrid
INPUT_THUMB = (256, 160)            # 128×80 en el SVG, a 2×
VIEWER_THUMB = (480, 264)           # 240×132 en el SVG, a 2×
VIEWER_BOX = (760, 2560, 5560, 5200)  # el incendio principal, en píxeles de la imagen
# Los colores de las capas en la web (frontend/src/viewer/styles.ts: KIND_COLOR y FILL_ALPHA).
BURNED = (200, 30, 110)
FIRE = (255, 170, 0)
FILL_ALPHA = 150


def open_scaled(path: Path, factor: int) -> Image.Image:
    """La imagen a ~1/factor de su tamaño: el JPEG se reduce al decodificarlo, sin leerlo entero."""
    im = Image.open(path)
    im.draft("RGB", (im.width // factor, im.height // factor))
    return im.convert("RGB")


def data_uri(im: Image.Image) -> str:
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=84, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def input_thumb(path: Path) -> str:
    """La imagen entera, recortada al centro a 16:10."""
    im = open_scaled(path, 8)
    w, h = im.size
    keep = round(h * INPUT_THUMB[0] / INPUT_THUMB[1])
    left = (w - keep) // 2
    return data_uri(im.crop((left, 0, left + keep, h)).resize(INPUT_THUMB, Image.LANCZOS))


def layer_mask(
    analysis: dict, kind: str, box: tuple[int, int, int, int], size: tuple[int, int]
) -> Image.Image:
    """La capa en la miniatura: cada anillo exterior relleno y sus huecos vacíos."""
    sx, sy = size[0] / (box[2] - box[0]), size[1] / (box[3] - box[1])
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    layer = next(layer for layer in analysis["layers"] if layer["kind"] == kind)
    for feature in layer["contours"]["pixel"]["features"]:
        for polygon in feature["geometry"]["coordinates"]:
            for i, ring in enumerate(polygon):
                points = [((x - box[0]) * sx, (y - box[1]) * sy) for x, y in ring]
                if len(points) >= 3:
                    draw.polygon(points, fill=0 if i else 255)
    return mask


def with_layers(base: Image.Image, burned: Image.Image, fire: Image.Image) -> Image.Image:
    out = base.convert("RGBA")
    for color, mask, alpha in ((BURNED, burned, FILL_ALPHA), (FIRE, fire, 255)):
        paint = Image.new("RGBA", out.size, (*color, 0))
        paint.putalpha(mask.point(lambda v, a=alpha: a if v else 0))
        out = Image.alpha_composite(out, paint)
    return out.convert("RGB")


def viewer_thumb(true_color: Path, swir: Path, analysis: dict) -> str:
    """Como el visor: la True Color a la izquierda de la cortina y la SWIR a la derecha, con el área quemada
    y el fuego activo encima. El fuego se engorda 1 px para que se vea a este tamaño."""
    burned = layer_mask(analysis, "burned_area", VIEWER_BOX, VIEWER_THUMB)
    fire = layer_mask(analysis, "active_fire", VIEWER_BOX, VIEWER_THUMB).filter(ImageFilter.MaxFilter(3))
    halves = []
    for path in (true_color, swir):
        im = open_scaled(path, 4)
        k = im.width / FULL_SIZE[0]
        crop = im.crop(tuple(round(v * k) for v in VIEWER_BOX)).resize(VIEWER_THUMB, Image.LANCZOS)
        halves.append(with_layers(crop, burned, fire))
    out = halves[0].copy()
    middle = VIEWER_THUMB[0] // 2
    out.paste(halves[1].crop((middle, 0, *VIEWER_THUMB)), (middle, 0))
    return data_uri(out)


def main() -> None:
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    pair, analysis_dir, output = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    true_color = next(pair.glob("*True_color.jpg"))
    swir = next(pair.glob("*SWIR.jpg"))
    analysis = json.loads((analysis_dir / "analysis.json").read_text(encoding="utf-8"))
    html = (
        TEMPLATE.replace("{{TRUE_COLOR}}", input_thumb(true_color))
        .replace("{{SWIR}}", input_thumb(swir))
        .replace("{{VIEWER}}", viewer_thumb(true_color, swir, analysis))
    )
    output.write_text(html, encoding="utf-8")
    print(f"{output}: {output.stat().st_size / 1024:.0f} KB")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>La arquitectura de ClassiFire: en 6 s sobre la imagen, a los 15 s en el mapa</title>
  <link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: 'Geist', system-ui, sans-serif; background: #f1f1ed; color: #002532; min-height: 100vh; padding: 2rem; }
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
  <div class="frame">
    <!-- Generado con scripts/construir_diagrama_arquitectura.py: se edita allí. El título va dentro del SVG
         para que el PNG lo lleve. -->
    <div class="diagram-container">
      <svg viewBox="0 0 1280 720" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="arquitectura-title arquitectura-desc">
        <title id="arquitectura-title">En 6 s, el incendio sobre la imagen; a los 15 s, en el mapa</title>
        <desc id="arquitectura-desc">La arquitectura real con el par oficial de Ávila-Madrid: los dos JPEG pasan por la escena común, los detectores y las medidas hasta el resultado básico, en 6,4 s; después, los extras (situar en el mapa, que vuelve a analizar con la georreferencia, imágenes del mapa, núcleos cercanos, área nueva e imagen sin humo; las carreteras afectadas, precalculadas en la web) reescriben el mismo análisis tipado, que la web enseña en el visor, en el mapa 2D y 3D y en el panel, en el portátil sin conexión o en la URL pública estática.</desc>
        <defs>
          <marker id="arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="#646459"/></marker>
          <marker id="arrow-accent" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="#006b74"/></marker>
          <marker id="arrow-link" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="#004254"/></marker>
          <clipPath id="arq-clip-tc"><rect x="40" y="184" width="128" height="80" rx="4"/></clipPath>
          <clipPath id="arq-clip-swir"><rect x="40" y="272" width="128" height="80" rx="4"/></clipPath>
          <clipPath id="arq-clip-viewer"><rect x="1000" y="184" width="240" height="132" rx="4"/></clipPath>
        </defs>

        <rect width="1280" height="720" fill="#f1f1ed"/>

        <!-- Cabecera: la conclusión -->
        <text x="40" y="52" fill="#646459" font-size="8" font-weight="500" font-family="'Geist Mono', monospace" letter-spacing="0.18em">6 · LA ARQUITECTURA DE CLASSIFIRE</text>
        <text x="40" y="100" fill="#002532" font-size="40" font-family="'Instrument Serif', serif" letter-spacing="-0.01em">En 6 s, el incendio sobre la imagen; a los 15 s, en el mapa</text>
        <text x="40" y="132" fill="#646459" font-size="16" font-family="'Geist', sans-serif">Lo urgente sale primero; lo demás llega después, sin bloquearlo</text>

        <!-- Zona del resultado básico (se pinta primero) -->
        <rect x="208" y="160" width="568" height="208" rx="8" fill="rgba(0,176,189,0.06)" stroke="#006b74" stroke-width="1.2"/>
        <text x="224" y="182" fill="#006b74" font-size="8" font-weight="600" font-family="'Geist Mono', monospace" letter-spacing="0.18em">RESULTADO BÁSICO</text>
        <rect x="334" y="173" width="52" height="12" rx="2" fill="none" stroke="rgba(0,37,50,0.40)" stroke-width="0.8"/>
        <text x="360" y="182" fill="#4e6367" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">ADR 0007</text>
        <text x="400" y="182" fill="#4e6367" font-size="11" font-family="'Geist Mono', monospace">Python · numpy · SciPy · scikit-image</text>
        <text x="760" y="198" fill="#006b74" font-size="40" font-family="'Instrument Serif', serif" text-anchor="end">6,4 s</text>

        <!-- Flechas (antes que los nodos) -->
        <path d="M168,224 H172 Q180,224 180,232 V304 Q180,312 172,312 H168" fill="none" stroke="#646459" stroke-width="1.2"/>
        <line x1="180" y1="268" x2="224" y2="268" stroke="#646459" stroke-width="1.2" marker-end="url(#arrow)"/>
        <line x1="368" y1="268" x2="392" y2="268" stroke="#646459" stroke-width="1.2" marker-end="url(#arrow)"/>
        <line x1="536" y1="268" x2="560" y2="268" stroke="#646459" stroke-width="1.2" marker-end="url(#arrow)"/>
        <line x1="760" y1="268" x2="816" y2="268" stroke="#646459" stroke-width="1.2" marker-end="url(#arrow)"/>
        <line x1="960" y1="268" x2="1000" y2="268" stroke="#646459" stroke-width="1.2" marker-end="url(#arrow)"/>
        <!-- En segundo plano: después del básico, la georreferencia vuelve a la escena y cada extra reescribe el análisis -->
        <line x1="712" y1="368" x2="712" y2="424" stroke="#646459" stroke-width="1.2" stroke-dasharray="5,4" marker-end="url(#arrow)"/>
        <line x1="256" y1="424" x2="256" y2="324" stroke="#646459" stroke-width="1.2" stroke-dasharray="5,4" marker-end="url(#arrow)"/>
        <path d="M776,512 H880 Q888,512 888,504 V324" fill="none" stroke="#646459" stroke-width="1.2" stroke-dasharray="5,4" marker-end="url(#arrow)"/>

        <!-- Etiquetas de las flechas, con su máscara -->
        <rect x="720" y="388" width="64" height="16" rx="2" fill="#f1f1ed"/>
        <text x="724" y="400" fill="#4e6367" font-size="12" font-family="'Geist Mono', monospace" letter-spacing="0.06em">DESPUÉS</text>
        <rect x="264" y="376" width="120" height="16" rx="2" fill="#f1f1ed"/>
        <text x="268" y="388" fill="#4e6367" font-size="12" font-family="'Geist Mono', monospace" letter-spacing="0.06em">GEORREFERENCIA</text>
        <rect x="268" y="398" width="52" height="12" rx="2" fill="#f1f1ed" stroke="rgba(0,37,50,0.40)" stroke-width="0.8"/>
        <text x="294" y="407" fill="#4e6367" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">ADR 0009</text>
        <rect x="788" y="490" width="80" height="16" rx="2" fill="#f1f1ed"/>
        <text x="828" y="502" fill="#4e6367" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.06em">REESCRIBE</text>

        <!-- El par oficial -->
        <text x="40" y="176" fill="#646459" font-size="8" font-weight="500" font-family="'Geist Mono', monospace" letter-spacing="0.18em">PAR OFICIAL</text>
        <image href="{{TRUE_COLOR}}" x="40" y="184" width="128" height="80" clip-path="url(#arq-clip-tc)"/>
        <image href="{{SWIR}}" x="40" y="272" width="128" height="80" clip-path="url(#arq-clip-swir)"/>
        <rect x="44" y="188" width="60" height="12" rx="2" fill="rgba(0,37,50,0.72)"/>
        <text x="74" y="197" fill="#f1f1ed" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">TRUE COLOR</text>
        <rect x="44" y="276" width="32" height="12" rx="2" fill="rgba(0,37,50,0.72)"/>
        <text x="60" y="285" fill="#f1f1ed" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">SWIR</text>
        <text x="40" y="376" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">2 JPEG, 9930×6141</text>
        <text x="40" y="392" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">sin coordenadas</text>
        <text x="40" y="408" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">ni escala</text>

        <!-- Escena común -->
        <rect x="224" y="212" width="144" height="112" rx="6" fill="#ffffff" stroke="#002532" stroke-width="1"/>
        <rect x="232" y="220" width="52" height="12" rx="2" fill="none" stroke="rgba(0,37,50,0.40)" stroke-width="0.8"/>
        <text x="258" y="229" fill="#4e6367" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">ADR 0002</text>
        <text x="296" y="256" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif" text-anchor="middle">Escena común</text>
        <text x="296" y="276" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">detecta el render</text>
        <text x="296" y="292" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">y lo invierte</text>
        <text x="296" y="308" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">→ 5 bandas</text>

        <!-- Detectores -->
        <rect x="392" y="212" width="144" height="112" rx="6" fill="#ffffff" stroke="#002532" stroke-width="1"/>
        <text x="464" y="256" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif" text-anchor="middle">Detectores</text>
        <text x="464" y="276" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">fuego activo</text>
        <text x="464" y="292" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">área quemada</text>
        <text x="464" y="308" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">humo</text>

        <!-- Medidas, con el perímetro del incendio -->
        <rect x="560" y="212" width="200" height="112" rx="6" fill="#ffffff" stroke="#002532" stroke-width="1"/>
        <text x="660" y="256" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif" text-anchor="middle">Medidas</text>
        <text x="660" y="276" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">hectáreas con horquilla</text>
        <rect x="572" y="290" width="176" height="28" rx="4" fill="rgba(0,37,50,0.02)" stroke="rgba(0,37,50,0.35)" stroke-width="1"/>
        <text x="660" y="309" fill="#002532" font-size="12" font-weight="600" font-family="'Geist', sans-serif" text-anchor="middle">Perímetro del incendio</text>

        <!-- Lo que tarda cada etapa (portátil) -->
        <text x="296" y="348" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">1,0 s</text>
        <text x="464" y="348" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">2,9 s</text>
        <text x="660" y="348" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">1,8 s</text>

        <!-- El análisis: el contrato (focal) -->
        <rect x="816" y="212" width="144" height="112" rx="6" fill="#f1f1ed"/>
        <rect x="816" y="212" width="144" height="112" rx="6" fill="rgba(0,176,189,0.10)" stroke="#006b74" stroke-width="1.2"/>
        <rect x="824" y="220" width="52" height="12" rx="2" fill="none" stroke="rgba(0,107,116,0.50)" stroke-width="0.8"/>
        <text x="850" y="229" fill="#006b74" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">ADR 0006</text>
        <text x="888" y="256" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif" text-anchor="middle">El análisis</text>
        <text x="888" y="276" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">analysis.json</text>
        <text x="888" y="292" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">contrato tipado</text>
        <text x="888" y="308" fill="#646459" font-size="12" font-family="'Geist Mono', monospace" text-anchor="middle">Pydantic → TS</text>

        <!-- La web, con el visor de verdad: capas sobre la imagen y la cortina -->
        <text x="1000" y="176" fill="#646459" font-size="8" font-weight="500" font-family="'Geist Mono', monospace" letter-spacing="0.18em">LA WEB</text>
        <image href="{{VIEWER}}" x="1000" y="184" width="240" height="132" clip-path="url(#arq-clip-viewer)"/>
        <line x1="1120" y1="184" x2="1120" y2="316" stroke="#ffffff" stroke-width="2"/>
        <rect x="1116" y="238" width="8" height="24" rx="3" fill="#ffffff"/>
        <rect x="1004" y="188" width="60" height="12" rx="2" fill="rgba(0,37,50,0.72)"/>
        <text x="1034" y="197" fill="#f1f1ed" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">TRUE COLOR</text>
        <rect x="1204" y="188" width="32" height="12" rx="2" fill="rgba(0,37,50,0.72)"/>
        <text x="1220" y="197" fill="#f1f1ed" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">SWIR</text>
        <!-- Cuándo sale cada cosa en la web: las dos cifras del título -->
        <text x="1000" y="352" fill="#002532" font-size="28" font-family="'Instrument Serif', serif">6,4 s</text>
        <text x="1076" y="348" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">visor y panel</text>
        <text x="1000" y="388" fill="#002532" font-size="28" font-family="'Instrument Serif', serif">≈ 15 s</text>
        <text x="1076" y="384" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">mapa 2D y 3D</text>
        <text x="1000" y="412" fill="#4e6367" font-size="11" font-family="'Geist Mono', monospace">React · MapLibre · deck.gl</text>

        <!-- Extras: después del básico, uno tras otro -->
        <rect x="208" y="424" width="568" height="168" rx="6" fill="#ffffff" stroke="#002532" stroke-width="1"/>
        <text x="224" y="448" fill="#002532" font-size="8" font-weight="600" font-family="'Geist Mono', monospace" letter-spacing="0.18em">EXTRAS · EN SEGUNDO PLANO</text>
        <rect x="392" y="439" width="52" height="12" rx="2" fill="none" stroke="rgba(0,37,50,0.40)" stroke-width="0.8"/>
        <text x="418" y="448" fill="#4e6367" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">ADR 0008</text>
        <!-- Con el par oficial, todos necesitan datos externos: la georreferencia sale del registro -->
        <text x="456" y="448" fill="#002532" font-size="8" font-weight="600" font-family="'Geist Mono', monospace" letter-spacing="0.18em">· CON DATOS EXTERNOS</text>
        <rect x="592" y="439" width="52" height="12" rx="2" fill="none" stroke="rgba(0,37,50,0.40)" stroke-width="0.8"/>
        <text x="618" y="448" fill="#4e6367" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">ADR 0011</text>

        <circle cx="233" cy="475" r="9" fill="#002532"/>
        <text x="233" y="479" fill="#f1f1ed" font-size="10" font-weight="600" font-family="'Geist', sans-serif" text-anchor="middle">1</text>
        <text x="250" y="480" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif">Situar en el mapa</text>
        <text x="250" y="496" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">8,7 s · vuelve a analizar</text>

        <circle cx="233" cy="516" r="9" fill="#002532"/>
        <text x="233" y="520" fill="#f1f1ed" font-size="10" font-weight="600" font-family="'Geist', sans-serif" text-anchor="middle">2</text>
        <text x="250" y="521" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif">Imágenes del mapa</text>
        <text x="250" y="537" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">6,6 s</text>

        <circle cx="233" cy="557" r="9" fill="#002532"/>
        <text x="233" y="561" fill="#f1f1ed" font-size="10" font-weight="600" font-family="'Geist', sans-serif" text-anchor="middle">3</text>
        <text x="250" y="562" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif">Núcleos cercanos</text>
        <text x="250" y="578" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">0,4 s · a ≤ 10 km</text>

        <circle cx="513" cy="475" r="9" fill="#002532"/>
        <text x="513" y="479" fill="#f1f1ed" font-size="10" font-weight="600" font-family="'Geist', sans-serif" text-anchor="middle">4</text>
        <text x="530" y="480" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif">Carreteras afectadas</text>
        <text x="530" y="496" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">precalculadas en la web</text>

        <circle cx="513" cy="516" r="9" fill="#002532"/>
        <text x="513" y="520" fill="#f1f1ed" font-size="10" font-weight="600" font-family="'Geist', sans-serif" text-anchor="middle">5</text>
        <text x="530" y="521" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif">Área nueva</text>
        <text x="530" y="537" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">si hay escena anterior</text>

        <circle cx="513" cy="557" r="9" fill="#002532"/>
        <text x="513" y="561" fill="#f1f1ed" font-size="10" font-weight="600" font-family="'Geist', sans-serif" text-anchor="middle">6</text>
        <text x="530" y="562" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif">Imagen sin humo</text>
        <text x="530" y="578" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">9,4 s · reconstruida</text>

        <!-- Dónde corre -->
        <text x="1000" y="448" fill="#002532" font-size="8" font-weight="600" font-family="'Geist Mono', monospace" letter-spacing="0.18em">DÓNDE CORRE</text>
        <rect x="1078" y="439" width="52" height="12" rx="2" fill="none" stroke="rgba(0,37,50,0.40)" stroke-width="0.8"/>
        <text x="1104" y="448" fill="#4e6367" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">ADR 0005</text>
        <rect x="1000" y="460" width="240" height="60" rx="6" fill="rgba(0,37,50,0.03)" stroke="rgba(0,37,50,0.30)" stroke-width="1"/>
        <text x="1016" y="484" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif">Portátil, sin conexión</text>
        <text x="1016" y="504" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">FastAPI, web y datos del kit</text>
        <rect x="1000" y="532" width="240" height="60" rx="6" fill="rgba(0,37,50,0.03)" stroke="rgba(0,37,50,0.30)" stroke-width="1"/>
        <text x="1016" y="556" fill="#002532" font-size="16" font-weight="600" font-family="'Geist', sans-serif">URL pública estática</text>
        <text x="1016" y="576" fill="#646459" font-size="12" font-family="'Geist Mono', monospace">precalculados con la CLI</text>

        <!-- Leyenda y fuente -->
        <line x1="40" y1="608" x2="1240" y2="608" stroke="rgba(0,37,50,0.10)" stroke-width="0.8"/>
        <rect x="40" y="623" width="24" height="14" rx="3" fill="rgba(0,176,189,0.06)" stroke="#006b74" stroke-width="1"/>
        <text x="72" y="634" fill="#646459" font-size="11" font-family="'Geist', sans-serif">Resultado básico: tiene que estar en menos de 10 s</text>
        <line x1="352" y1="630" x2="388" y2="630" stroke="#646459" stroke-width="1.2" stroke-dasharray="5,4" marker-end="url(#arrow)"/>
        <text x="396" y="634" fill="#646459" font-size="11" font-family="'Geist', sans-serif">En segundo plano, sin bloquear</text>
        <rect x="592" y="624" width="32" height="12" rx="2" fill="none" stroke="rgba(0,37,50,0.40)" stroke-width="0.8"/>
        <text x="608" y="633" fill="#4e6367" font-size="7" font-family="'Geist Mono', monospace" text-anchor="middle" letter-spacing="0.08em">ADR</text>
        <text x="632" y="634" fill="#646459" font-size="11" font-family="'Geist', sans-serif">Decisión escrita, en docs/adr/</text>
        <text x="40" y="658" fill="#646459" font-size="10" font-family="'Geist', sans-serif" font-style="italic">Par oficial de Ávila-Madrid, 26 jul. Tiempos en un portátil (Ryzen 5 5600H, 26 nov): los 6,4 s incluyen leer los JPEG (0,6 s), y los ≈ 15 s son 6,4 + 8,7 s de situar en el mapa.</text>
        <text x="40" y="674" fill="#646459" font-size="10" font-family="'Geist', sans-serif" font-style="italic">El kit sin conexión lleva la biblioteca de referencia, la ortofoto PNOA, el relieve y los núcleos del IGN.</text>
      </svg>
    </div>
  </div>
</body>
</html>
"""

if __name__ == "__main__":
    main()
