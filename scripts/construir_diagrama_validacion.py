# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10", "numpy>=1.26", "shapely>=2", "rasterio>=1.3", "pyproj>=3.6"]
# ///
"""Construye docs/diagramas/9-validacion.html: lo nuestro frente a Copernicus EMS, de un vistazo.

A la izquierda, Ávila-Madrid situada en el mapa, dentro de la zona que analizó EMS el 26 jul: en qué
coincidimos, qué se nos escapa y qué marcamos de más. A la derecha, las cifras de los tres pares
oficiales, medidas el 15 oct (están en DATOS, con su fuente).

Uso (desde la raíz del repo):
    uv run scripts/construir_diagrama_validacion.py ANALYSIS_JSON docs/diagramas/9-validacion.html \
        [--reto data/reto/madrid-avila] [--ems data/external/ems-emsr900]

- ANALYSIS_JSON: el análisis de Ávila-Madrid situado en el mapa, el que midió la sonda
  research/prototipos/triaje-15-oct/ems-madrid/metricas.py. Se rehace con
  `wildfire analyze <True Color> <SWIR> --external all --date 2026-07-26 --out <carpeta>`.
- EMS: `uv run scripts/descargar_ems.py` (EMSR900, productos AOI02_DEL_M2 y AOI03_DEL_M2).

Después, el PNG: python3 scripts/exportar_diagramas.py docs/diagramas/9-validacion.html
"""

import argparse
import base64
import io
import json
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageEnhance
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from shapely.geometry import shape


Image.MAX_IMAGE_PIXELS = None

INK, MUTED, SOFT, LINK, PAPER = "#002532", "#646459", "#4e6367", "#004254", "#f1f1ed"
RULE = "rgba(0,37,50,0.12)"
# Las tres clases, iguales en la imagen y en las barras.
COINCIDE, ESCAPA, DE_MAS = "#0096a1", "#e39a2b", "#b9468f"
SERIF, SANS, MONO = "'Instrument Serif', serif", "'Geist', sans-serif", "'Geist Mono', monospace"
PRODUCTOS = ("AOI02_DEL_M2", "AOI03_DEL_M2")  # EMSR900, 26 jul: la verdad de metricas.py
PANEL_Y, PANEL_H, PANEL_MAX_W = 184, 368, 360  # el hueco de la imagen en el SVG
# La llamada «bajo el humo»: x e y del punto y la y del texto, relativas al panel (0–1).
HUMO = (0.34, 0.62, 0.95)
ESCALA_IMAGEN = 2  # la imagen va a 2× para el PNG

# ── DATOS: lo medido el 15 oct con el código de main ────────────────────────────────────────────────
# Área quemada: precisión (de lo que marcamos, EMS también) y recall (de lo que marca EMS, nosotros
# también), dentro de la zona que analizó EMS, con cada par situado en el mapa por registro.
# - Ávila-Madrid: research/prototipos/triaje-15-oct/ems-madrid/oficial-metricas.json (EMSR900 AOI02 +
#   AOI03 DEL_M2, 26 jul). IoU 0,71; área −14 %.
# - La Mierla y Niebla: medir_ems.py de la sonda del diagrama (situadas con las escenas de Earth Search a
#   60 m de la sonda de generalización). La Mierla: EMSR898 AOI01_DEL_M1 (21 jul, la misma
#   pasada), IoU 0,68, área −25 %. Niebla: EMSR913; la precisión frente a DEL_M1 (9 ago, 12:48) y el recall
#   frente a DEL_M0 (8 ago, 06:43), porque la imagen (8 ago, 11:20) queda entre los dos.
AREA = [
    ("Ávila-Madrid", "EMSR900 · 26 jul", 0.9015, 0.7703),
    ("La Mierla", "EMSR898 · 21 jul", 0.9458, 0.7053),
    ("Niebla", "EMSR913 · 8 y 9 ago", 0.8984, 0.6782),
]
# Fuego activo: qué parte del fuego de la referencia tiene el nuestro cerca. Mismo orden que AREA.
# - Ávila-Madrid: los frentes activos de EMS a ≤ 40 m (oficial-metricas.json, completeness 40 m).
# - La Mierla y Niebla: los píxeles de fuego que resalta la imagen Wildfires a ≤ 3 px (calidad-niebla-huelva/
#   07_wildfires_ref.py y calidad-la-mierla-guadalajara/fuego_wf.py). La Wildfires no es una entrada.
FUEGO = [
    ("Ávila-Madrid", 0.75, "frentes de EMS", "a ≤ 40 m del nuestro"),
    ("La Mierla", 0.91, "fuego de la Wildfires", "a ≤ 3 píxeles del nuestro"),
    ("Niebla", 0.99, "fuego de la Wildfires", "a ≤ 3 píxeles del nuestro"),
]
# Bajo el humo, en Ávila-Madrid: de lo que marca EMS, lo que encontramos bajo nuestra capa de humo y fuera de
# ella, con el mismo análisis y la misma zona de EMS que las barras (0,61 y 0,86; medido el 15 oct al revisar
# el diagrama, con las máscaras de este script). Otra sonda da 0,61 y 0,89
# (calidad-madrid-avila/stats_ems.json), cuyo recall global es 0,83 y no el 0,77 de las barras.
RECALL_HUMO = (0.61, 0.86)  # bajo el humo, fuera


def pct(v):
    return f"{round(v * 100)} %"


def ems_layer(ems_dir, product, layer):
    f = next((ems_dir / product).glob(f"*_{layer}_v1.json"), None)
    feats = json.loads(f.read_text())["features"] if f else []
    return [shape(x["geometry"]) for x in feats], [x["properties"] for x in feats]


def ems_en_pixeles(analysis, ems_dir):
    """La verdad de EMS en píxeles de la imagen: lo quemado y el dominio (AOI ∩ huella − sin analizar),
    como r09_ref.ems_ground_truth_on."""
    geo = analysis["georeference"]
    to_crs = Transformer.from_crs("OGC:CRS84", geo["crs"], always_xy=True)
    inv = ~Affine(*geo["transform"])

    def a_pixel(gs):
        def mover(xy):
            x, y = to_crs.transform(xy[:, 0], xy[:, 1])
            return np.column_stack(inv * (np.asarray(x), np.asarray(y)))

        return [shapely.transform(g, mover) for g in gs]

    quemado, dominio = [], []
    for p in PRODUCTOS:
        quemado += a_pixel(ems_layer(ems_dir, p, "observedEventA")[0])
        fp, props = ems_layer(ems_dir, p, "imageFootprintA")
        fp = a_pixel(fp)
        huella = shapely.intersection_all([g for g, q in zip(fp, props, strict=True) if q["obj_type"] == "Image Footprint"])
        sin_analizar = a_pixel(ems_layer(ems_dir, p, "notAnalysedA")[0])
        sin_analizar += [g for g, q in zip(fp, props, strict=True) if q["obj_type"] != "Image Footprint"]
        aoi = shapely.union_all(a_pixel(ems_layer(ems_dir, p, "areaOfInterestA")[0]))
        dominio.append(aoi.intersection(huella).difference(shapely.union_all(sin_analizar)))
    return quemado, shapely.union_all(dominio)


def nuestro_en_pixeles(analysis, kind):
    layer = next(L for L in analysis["layers"] if L["kind"] == kind)
    return [shape(f["geometry"]) for f in layer["contours"]["pixel"]["features"]]


def fraccion(geoms, caja, tam):
    """Fracción de cada píxel de salida cubierta por las geometrías (en píxeles de la imagen)."""
    x0, y0, x1, y1 = caja
    full = (y1 - y0, x1 - x0)
    if not geoms:
        return np.zeros(tam[::-1], np.float32)
    m = rasterize(geoms, out_shape=full, transform=Affine.translation(x0, y0), dtype="uint8") * 255
    return np.asarray(Image.fromarray(m).resize(tam, Image.BOX), np.float32) / 255


def imagen_validacion(reto, analysis, ems_dir):
    """La True Color en grises cálidos con las tres clases encima. Devuelve el data URI, el tamaño del
    panel y el contorno del dominio de EMS en coordenadas del panel."""
    quemado_ems, dominio = ems_en_pixeles(analysis, ems_dir)
    nuestro = nuestro_en_pixeles(analysis, "burned_area")
    W, H = analysis["grid"]["width"], analysis["grid"]["height"]
    bx0, by0, bx1, by1 = dominio.bounds
    margen = 0.02 * max(bx1 - bx0, by1 - by0)
    x0, y0 = max(0, int(bx0 - margen)), max(0, int(by0 - margen))
    x1, y1 = min(W, int(bx1 + margen) + 1), min(H, int(by1 + margen) + 1)
    k = min(PANEL_H / (y1 - y0), PANEL_MAX_W / (x1 - x0))
    pw, ph = round((x1 - x0) * k), round((y1 - y0) * k)
    tam = (pw * ESCALA_IMAGEN, ph * ESCALA_IMAGEN)

    tc = Image.open(next(reto.glob("*True_color.jpg"))).crop((x0, y0, x1, y1))
    gris = ImageEnhance.Contrast(tc.convert("L")).enhance(1.15).resize(tam, Image.LANCZOS)
    g = np.asarray(gris, np.float32)[..., None] / 255
    oscuro, claro = np.array([24, 33, 36], np.float32), np.array([236, 233, 224], np.float32)
    rgb = oscuro + (claro - oscuro) * g  # duotono: el color queda para las clases

    f_nuestro = fraccion(nuestro, (x0, y0, x1, y1), tam)
    f_ems = fraccion(quemado_ems, (x0, y0, x1, y1), tam)
    f_dom = fraccion([dominio], (x0, y0, x1, y1), tam)
    ambos = np.minimum(f_nuestro, f_ems) * f_dom
    solo_ems = np.clip(f_ems - f_nuestro, 0, 1) * f_dom
    solo_nuestro = np.clip(f_nuestro - f_ems, 0, 1) * f_dom
    for frac, color, alfa in ((ambos, COINCIDE, 0.82), (solo_ems, ESCAPA, 0.92), (solo_nuestro, DE_MAS, 0.92)):
        c = np.array([int(color[i : i + 2], 16) for i in (1, 3, 5)], np.float32)
        a = (frac * alfa)[..., None]
        rgb = rgb * (1 - a) + c * a
    rgb *= (1 - 0.42 * (1 - f_dom))[..., None]  # fuera de la zona de EMS, más oscuro: no se compara

    buf = io.BytesIO()
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).save(buf, "JPEG", quality=84, optimize=True)
    uri = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

    # El contorno del dominio, en coordenadas del panel (el SVG lo traslada).
    def a_panel(xy):
        return np.column_stack(((xy[:, 0] - x0) * k, (xy[:, 1] - y0) * k))

    d = shapely.transform(dominio, a_panel).simplify(0.6)
    anillos = []
    for poly in getattr(d, "geoms", [d]):
        for ring in [poly.exterior, *poly.interiors]:
            pts = np.asarray(ring.coords)
            if shapely.Polygon(pts).area < 60:  # islas de pocos píxeles del panel
                continue
            anillos.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z")
    return uri, pw, ph, " ".join(anillos)


# ── El SVG ──────────────────────────────────────────────────────────────────────────────────────────
def t(x, y, texto, size, color=INK, family=SANS, weight=None, anchor=None, extra=""):
    w = f' font-weight="{weight}"' if weight else ""
    a = f' text-anchor="{anchor}"' if anchor else ""
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-family="{family}"{w}{a}{extra}>{texto}</text>'


def eyebrow(x, y, texto, color=MUTED):
    return t(x, y, texto, 8, color, MONO, 500, extra=' letter-spacing="0.18em"')


def clave(x, y, color, texto):
    """Una clave de la leyenda: cuadrado de color y texto. Devuelve el SVG y dónde acaba."""
    svg = (f'<rect x="{x}" y="{y - 9}" width="10" height="10" rx="2" fill="{color}" stroke="{INK}" '
           f'stroke-opacity="0.35" stroke-width="0.8"/>' + t(x + 16, y, texto, 11, SOFT, SANS))
    return svg, x + 16 + round(len(texto) * 5.6) + 14


def claves(x, y, pares):
    out = []
    for color, texto in pares:
        svg, x = clave(x, y, color, texto)
        out.append(svg)
    return "".join(out)


def barra(x, y, ancho, alto, valor, resto):
    """Barra apilada al 100 %: lo que coincide y el resto (lo de más o lo que se nos escapa)."""
    a = round(ancho * valor)
    return (f'<rect x="{x}" y="{y}" width="{ancho}" height="{alto}" rx="3" fill="{resto}"/>'
            f'<rect x="{x}" y="{y}" width="{a}" height="{alto}" rx="3" fill="{COINCIDE}"/>'
            f'<rect x="{x + a - 3}" y="{y}" width="3" height="{alto}" fill="{COINCIDE}"/>'
            f'<rect x="{x}" y="{y}" width="{ancho}" height="{alto}" rx="3" fill="none" stroke="{INK}" '
            f'stroke-opacity="0.45" stroke-width="0.8"/>')


def svg_cabecera():
    return [
        eyebrow(40, 52, "9 · VALIDACIÓN · LOS TRES PARES OFICIALES · MEDIDO EL 15 OCT"),
        t(40, 100, "9 de cada 10 hectáreas que marcamos, EMS también las marca", 40, INK, SERIF,
          extra=' letter-spacing="-0.01em"'),
        t(40, 132, "La referencia: Copernicus EMS, los mapas de emergencias de la UE, dibujados por sus analistas",
          16, MUTED, SANS),
    ]


def svg_imagen(uri, pw, ph, dominio_d, humo):
    """La imagen de Ávila-Madrid, su leyenda y la llamada al humo. Devuelve el SVG y dónde acaba."""
    px = 40
    s = [eyebrow(px, PANEL_Y - 12, "ÁVILA-MADRID · 26 JUL · SITUADA EN EL MAPA")]
    s.append(f'<clipPath id="validacion-panel"><rect x="{px}" y="{PANEL_Y}" width="{pw}" height="{ph}" rx="4"/></clipPath>')
    s.append(f'<image href="{uri}" x="{px}" y="{PANEL_Y}" width="{pw}" height="{ph}" '
             f'clip-path="url(#validacion-panel)" preserveAspectRatio="none"/>')
    s.append(f'<path d="{dominio_d}" transform="translate({px} {PANEL_Y})" fill="none" stroke="#ffffff" '
             f'stroke-opacity="0.9" stroke-width="1.2" stroke-dasharray="4,3"/>')
    # La llamada: dónde se nos escapa (bajo el humo). El punto, relativo al panel; el texto, debajo.
    fx, fy, fy_texto = humo
    cx, cy = round(px + fx * pw), round(PANEL_Y + fy * ph)
    ty = round(PANEL_Y + fy_texto * ph)
    s.append(f'<path d="M{cx},{cy} L{cx},{ty - 22}" stroke="#ffffff" stroke-width="1.2"/>')
    s.append(f'<circle cx="{cx}" cy="{cy}" r="3.5" fill="#ffffff" stroke="{INK}" stroke-width="0.8"/>')
    s.append(f'<rect x="{cx - 60}" y="{ty - 22}" width="120" height="30" rx="3" fill="{PAPER}" fill-opacity="0.94"/>')
    s.append(t(cx, ty, "bajo el humo", 20, INK, SERIF, anchor="middle", extra=' font-style="italic"'))
    # Leyenda bajo la imagen: las tres clases y la zona que analizó EMS
    y = PANEL_Y + ph + 20
    x = px
    for color, texto in ((COINCIDE, "coincide"), (ESCAPA, "se nos escapa"), (DE_MAS, "de más")):
        svg, x = clave(x, y, color, texto)
        s.append(svg)
    s.append(f'<rect x="{x}" y="{y - 10}" width="20" height="12" rx="2" fill="#2a3236"/>')
    s.append(f'<line x1="{x + 3}" y1="{y - 4}" x2="{x + 17}" y2="{y - 4}" stroke="#ffffff" stroke-width="1.2" '
             f'stroke-dasharray="3,2"/>')
    s.append(t(x + 26, y, "zona de EMS", 11, SOFT, SANS))
    return s, px + pw


def svg_derecha(x_ini):
    s = []
    xl = x_ini + 40              # columna de los nombres
    xa, xb = xl + 184, xl + 184 + 328  # las dos columnas de barras
    ancho, alto = 224, 18

    # Bloque 1: área quemada. Sus cifras van tan grandes como las del fuego activo: son las del título.
    s.append(eyebrow(xl, 172, "ÁREA QUEMADA · FRENTE A EMS"))
    s.append(t(xa, 204, "De lo que marcamos…", 16, INK, SANS, 600))
    s.append(claves(xa, 226, [(COINCIDE, "coincide"), (DE_MAS, "de más")]))
    s.append(t(xb, 204, "De lo que marca EMS…", 16, INK, SANS, 600))
    s.append(claves(xb, 226, [(COINCIDE, "coincide"), (ESCAPA, "se nos escapa")]))
    s.append(f'<line x1="{xl}" y1="242" x2="1240" y2="242" stroke="{RULE}" stroke-width="0.8"/>')
    for i, (par, ref, precision, recall) in enumerate(AREA):
        y = 280 + i * 54  # el centro de la fila
        s.append(t(xl, y + 3, par, 16, INK, SANS, 600))
        s.append(t(xl, y + 21, ref, 12, MUTED, MONO))
        s.append(barra(xa, y - 9, ancho, alto, precision, DE_MAS))
        s.append(t(xa + ancho + 12, y + 14, pct(precision), 40, INK, SERIF))
        s.append(barra(xb, y - 9, ancho, alto, recall, ESCAPA))
        s.append(t(xb + ancho + 12, y + 14, pct(recall), 40, INK, SERIF))

    # Bloque 2: fuego activo, con los pares en el mismo orden
    yf = 448
    s.append(f'<line x1="{xl}" y1="{yf - 24}" x2="1240" y2="{yf - 24}" stroke="{RULE}" stroke-width="0.8"/>')
    s.append(eyebrow(xl, yf, "FUEGO ACTIVO · LO QUE ARDE AHORA"))
    col = (1240 - xl) // 3
    for i, (par, v, que, donde) in enumerate(FUEGO):
        x = xl + i * col
        s.append(t(x, yf + 54, pct(v), 40, INK, SERIF))
        s.append(t(x + 88, yf + 36, par, 16, INK, SANS, 600))
        s.append(t(x + 88, yf + 54, que, 12, MUTED, MONO))
        s.append(t(x, yf + 78, donde, 12, MUTED, MONO))
        s.append(barra(x, yf + 90, col - 40, 8, v, ESCAPA))
    return s


def svg_pie():
    s = []
    y = 612
    s.append(f'<line x1="40" y1="{y - 20}" x2="1240" y2="{y - 20}" stroke="{RULE}" stroke-width="0.8"/>')
    s.append(eyebrow(40, y, "LO QUE FALLABA EL 15 OCT · Y CÓMO SE TRATA"))
    bajo, fuera = (pct(v) for v in RECALL_HUMO)
    # A la derecha, lo que hace la app: el humo se marca como zona potencialmente oculta, y los trozos lejanos
    # los quita la cercanía al incendio principal (en la galería, ninguno queda en Madrid).
    items = [
        (ESCAPA, "Bajo el humo y en el borde", f"en Ávila-Madrid, encontramos el {bajo} bajo el humo y el {fuera} fuera",
         "zona potencialmente oculta"),
        (DE_MAS, "Tejados de Madrid como quemados", "unas 570 ha de ciudad, lejos del incendio",
         "ya no salen: cercanía"),
    ]
    for i, (color, nombre, cifra, arreglo) in enumerate(items):
        x = 40 + i * 600
        s.append(f'<rect x="{x}" y="{y + 11}" width="12" height="12" rx="2" fill="{color}" stroke="{INK}" '
                 f'stroke-opacity="0.35" stroke-width="0.8"/>')
        s.append(t(x + 20, y + 22, nombre, 16, INK, SANS, 600))
        s.append(t(x + 20, y + 40, cifra, 12, MUTED, MONO))
        s.append(t(x + 560, y + 22, f"→ {arreglo}", 12, LINK, MONO, anchor="end"))
    pie = [
        "Cada par, situado en el mapa por registro y analizado a su escala, frente a EMS dentro de la zona que EMS analizó: "
        "del mismo día en Ávila-Madrid (IoU 0,71) y La Mierla (IoU 0,68). La imagen Wildfires no entra en el análisis: "
        "solo sirve para comprobar.",
        "Niebla, entre dos mapas de EMS: lo que marcamos, frente al del 9 ago; lo de EMS, frente al del 8 ago a las 06:43, "
        "antes de la imagen. Las cifras de La Mierla y Niebla son de una sonda que las situó; ahora también las sitúa la app.",
    ]
    for i, linea in enumerate(pie):
        s.append(t(40, 680 + i * 14, linea, 10, MUTED, SANS, extra=' font-style="italic"'))
    return s


PLANTILLA = r"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>La validación frente a Copernicus EMS</title>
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
  <!-- Generado por scripts/construir_diagrama_validacion.py: los cambios se hacen allí. -->
  <div class="frame">
    <div class="diagram-container">
      <svg viewBox="0 0 1280 720" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="validacion-title validacion-desc">
        <title id="validacion-title">9 de cada 10 hectáreas que marcamos, EMS también las marca</title>
        <desc id="validacion-desc">El área quemada y el fuego activo de los tres pares oficiales frente a una referencia, medidos el 15 oct: de cada 10 hectáreas que marcamos como área quemada, 9 las marca también Copernicus EMS, y de las suyas encontramos 7 u 8; nuestro fuego activo está cerca del 75 % de los frentes de EMS en Ávila-Madrid y del 91 % y el 99 % del fuego de la imagen Wildfires en La Mierla y Niebla; lo que se nos escapa está sobre todo bajo el humo y en el borde, y los tejados de Madrid salen como quemados.</desc>
        <rect width="100%" height="100%" fill="#f1f1ed"/>
        <!--SVG-->
      </svg>
    </div>
  </div>
</body>
</html>
"""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("analysis", type=Path)
    p.add_argument("salida", type=Path)
    p.add_argument("--reto", type=Path, default=Path("data/reto/madrid-avila"))
    p.add_argument("--ems", type=Path, default=Path("data/external/ems-emsr900"))
    args = p.parse_args()
    analysis = json.loads(args.analysis.read_text())
    if not analysis.get("georeference"):
        raise SystemExit("El análisis no está situado en el mapa: hace falta el de `--external all`.")
    uri, pw, ph, dominio_d = imagen_validacion(args.reto, analysis, args.ems)
    izquierda, x_fin = svg_imagen(uri, pw, ph, dominio_d, HUMO)
    svg = svg_cabecera() + izquierda + svg_derecha(x_fin) + svg_pie()
    args.salida.write_text(PLANTILLA.replace("<!--SVG-->", "\n        ".join(svg)), encoding="utf-8")
    print(f"{args.salida}: {args.salida.stat().st_size / 1024:.0f} KB (imagen {pw}×{ph})")


if __name__ == "__main__":
    main()
