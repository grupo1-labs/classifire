# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10", "numpy"]
# ///
"""Construye docs/diagramas/7-como-detectamos.html: del JPEG a cada capa, con su física en una línea, su
umbral y la investigación que lo fija. Cada paso lleva el mismo recorte real del par oficial de Ávila-Madrid,
y el perímetro del incendio, el incendio entero con ese recorte recuadrado.

Las capas no se dibujan a mano: las calcula el código de la aplicación (la escena y los detectores de
`backend/src/wildfire`) sobre el par entero, con la escala del análisis. Para eso el script se vuelve a lanzar
en el entorno del backend (`--capas`), y aquí solo compone las miniaturas y el HTML.

Uso (desde la raíz del repo):
    cd backend && uv run wildfire analyze --external all --date 2026-07-26 -o <carpeta> \\
        ../data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg \\
        ../data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg
    uv run scripts/construir_diagrama_deteccion.py <carpeta> docs/diagramas/7-como-detectamos.html
    python3 scripts/exportar_diagramas.py docs/diagramas/7-como-detectamos.html

- El análisis tiene que traer escala, la del registro (situar en el mapa, con `--external`): sin ella, los
  filtros en metros (5 km, 150 m) no son los que cuenta el diagrama. Si sus áreas no son las que calcula el
  código de ahora, el script para y pide volver a analizar.
- El perímetro del incendio sale del análisis si lo trae. Si no, se calcula aquí con la
  misma regla (`_perimetro_provisional`) y la tarjeta lleva «en curso».
- Tarda menos de 1 min: la escena y los detectores del par entero.
"""

import base64
import io
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from construir_diagrama_leyenda import ficha as ficha_estado

Image.MAX_IMAGE_PIXELS = None
RAIZ = Path(__file__).resolve().parents[1]

# El recorte de cada paso, en píxeles del par (9930 × 6141): 17 × 10,6 km a 12,35 m/px, con el embalse, tres
# frentes activos y la pluma de humo del este. El perímetro del incendio se ve entero (VISTA, 62 × 38,5 km),
# con el recorte recuadrado.
CAJA = (3400, 3250, 4780, 4110)
VISTA = (600, 1980, 5600, 5100)
# El perímetro provisional, para un análisis que no lo trae (la regla de `core/measures/fire_perimeter.py`).
CIERRE_M, HUECO_HA, AGUA_HA, PARTE_HA = 150, 50, 1, 50
AGUA_SUMA = 0.1  # B8A + B12 < 0,1: lo que el área quemada no marca (agua y sombras, `UNDEFINED_SUM`)

INK, MUTED, SOFT, PAPER = "#002532", "#646459", "#4e6367", "#f1f1ed"
ACCENT, ACCENT_TINT = "#006b74", "rgba(0,176,189,0.10)"
RULE, CHIP = "rgba(0,37,50,0.12)", "rgba(0,37,50,0.40)"
SANS, MONO, SERIF = "'Geist', sans-serif", "'Geist Mono', monospace", "'Instrument Serif', serif"
# Los colores de las capas en la web (frontend/src/viewer/styles.ts, KIND_COLOR) y su opacidad de relleno.
FUEGO, QUEMADO, HUMO = (255, 170, 0), (200, 30, 110), (170, 170, 170)
RELLENO = 150 / 255
ALTO = 3  # LEVEL_CODES["high"]: el fuego de la semilla y el quemado probable

# Las miniaturas, en unidades del SVG (el PNG sale a 2×): las dos imágenes, las cinco bandas y las capas. Las
# capas guardan la proporción de la caja y de la vista (1380 × 860 y 5000 × 3120 → 276 × 172).
ENTRADA, BANDA, CAPA = (144, 88), (104, 64), (276, 172)
# Dónde van, en y: la fila de arriba se centra en Y_ARRIBA y las tarjetas empiezan en Y_CAPAS. Debajo del
# título va el subtítulo, como en los diagramas 6, 8 y 9.
Y_ARRIBA, Y_CAPAS = 220, 322
ESCALA_CAPA, ESCALA_VISTA = CAPA[0] / (CAJA[2] - CAJA[0]), CAPA[0] / (VISTA[2] - VISTA[0])
# Cada banda: qué luz es, lo que se ve en ella y el tope de su gris (reflectancia).
BANDAS = [
    ("B02", "azul", "el humo brilla", 0.3),
    ("B03", "verde", "el humo, menos", 0.3),
    ("B04", "rojo", "también en la SWIR", 0.3),
    ("B8A", "NIR", "lo quemado se apaga", 0.5),
    ("B12", "SWIR", "el fuego brilla", 0.5),
]


# --- En el entorno del backend: la escena, los detectores y el perímetro ---------------------------------


def filas_y_columnas(caja: tuple[int, int, int, int]) -> tuple[slice, slice]:
    x0, y0, x1, y1 = caja
    return slice(y0, y1), slice(x0, x1)


def capas(carpeta: Path, salida: Path) -> None:
    """Lo que solo sabe el código: en el recorte, las bandas invertidas, el nivel de cada capa y las plumas de
    humo; en la vista, el área quemada y, si el análisis no lo trae, el perímetro del incendio provisional."""
    from wildfire.core.analysis import run_detectors
    from wildfire.core.detectors import Detection
    from wildfire.core.timing import Stopwatch
    from wildfire.inputs import InputFile, load

    analisis = json.loads((carpeta / "analysis.json").read_text(encoding="utf-8"))
    peticion = json.loads((carpeta / "request.json").read_text(encoding="utf-8"))
    archivos = [
        InputFile(analisis["source"][f"{rol}_name"], (carpeta / analisis["images"][rol]["path"]).read_bytes())
        for rol in ("true_color", "swir")
    ]
    escena = load(archivos, scale_m=analisis["scale_m"])
    # Los detectores como en el análisis, con el fuego activo lejos del incendio principal ya fuera.
    resultados = run_detectors(escena, stopwatch=Stopwatch(), main_fire_only=peticion["main_fire_only"])
    detecciones = {d.kind: r for d, r in resultados if isinstance(r, Detection)}

    recorte, vista = filas_y_columnas(CAJA), filas_y_columnas(VISTA)
    datos = {f"banda_{b}": escena.bands[b][recorte].astype(np.float16) for b, *_ in BANDAS}
    datos |= {f"nivel_{tipo}": d.level[recorte] for tipo, d in detecciones.items()}
    datos["quemado_vista"] = detecciones["burned_area"].mask[vista]
    direccion = detecciones["smoke"].smoke_direction
    plumas = direccion.plumes if direccion else []
    hecho = {
        "renders": [escena.true_color_render.name, escena.swir_render.name],
        "px": {tipo: int(d.mask.sum()) for tipo, d in detecciones.items()},
        "plumas": [{"desde": p.source_px, "rumbo": p.toward_deg} for p in plumas],
    }
    if _perimetro_del_analisis(analisis) is None:
        partes = _perimetro_provisional(escena, detecciones["burned_area"].mask)
        hecho["perimetro"] = _lineas(partes[vista])
    np.savez(salida, **datos, hecho=np.array(json.dumps(hecho)))


def _perimetro_provisional(escena, quemado: np.ndarray) -> np.ndarray:
    """Las partes que rodea el perímetro del incendio con la regla del perímetro: un cierre de 150 m
    que no rellena el agua ni sale de la imagen, los huecos de < 50 ha sin agua rellenos y solo las partes de
    ≥ 50 ha. Con el cuadrado de `dilate` y `erode` del núcleo."""
    from scipy import ndimage as ndi

    from wildfire.core.detectors.active_fire import EIGHT, dilate, erode

    escala = escena.filter_scale_m
    ha = escala**2 / 1e4  # hectáreas por píxel
    agua = escena.valid & (escena.bands["B8A"] + escena.bands["B12"] < AGUA_SUMA)
    radio = round(CIERRE_M / escala)
    cerrado = quemado | (erode(dilate(quemado, radio), radio) & escena.has_image & ~agua)
    huecos, n = ndi.label(ndi.binary_fill_holes(cerrado) & ~cerrado)
    rellenar = (np.bincount(huecos.ravel(), minlength=n + 1) * ha < HUECO_HA) & (
        np.bincount(huecos[agua], minlength=n + 1) * ha < AGUA_HA
    )
    rellenar[0] = False
    trozos, m = ndi.label(cerrado | rellenar[huecos], EIGHT)
    grandes = np.bincount(trozos.ravel(), minlength=m + 1) * ha >= PARTE_HA
    grandes[0] = False
    return grandes[trozos]


def _lineas(mascara: np.ndarray) -> list[list[list[float]]]:
    """El borde de la máscara de la vista por *marching squares*, como los contornos del análisis: (x, y)
    con el píxel en [c, c + 1], simplificado a 4 px (un cuarto de punto en el SVG). Lo que toca el borde de
    la vista queda abierto."""
    import shapely
    from skimage import measure

    lineas = []
    for contorno in measure.find_contours(mascara.astype(np.float32), 0.5, fully_connected="high"):
        if len(contorno) >= 4:
            linea = shapely.simplify(shapely.linestrings(contorno[:, ::-1] + 0.5), 4)
            lineas.append(np.round(shapely.get_coordinates(linea), 1).tolist())
    return lineas


def _perimetro_del_analisis(analisis: dict) -> dict | None:
    """El perímetro del incendio del análisis, en la capa del área quemada o arriba."""
    for capa in analisis["layers"]:
        if capa["kind"] == "burned_area" and capa.get("fire_perimeter"):
            return capa["fire_perimeter"]
    return analisis.get("fire_perimeter")


def _lineas_del_analisis(perimetro: dict) -> list[list[list[float]]]:
    """Los anillos del perímetro del análisis que pasan por la vista, relativos a su esquina."""
    x0, y0, x1, y1 = VISTA
    pixel = perimetro["pixel"]
    geometrias = [f["geometry"] for f in pixel["features"]] if "features" in pixel else [pixel]
    lineas = []
    for geometria in geometrias:
        for poligono in geometria["coordinates"]:
            for anillo in poligono:
                a = np.asarray(anillo, np.float64) - (x0, y0)
                dentro_x = a[:, 0].max() >= 0 and a[:, 0].min() <= x1 - x0
                if dentro_x and a[:, 1].max() >= 0 and a[:, 1].min() <= y1 - y0:
                    lineas.append(np.round(a, 1).tolist())
    return lineas


def calcular_capas(carpeta: Path) -> dict:
    """`capas` en el entorno del backend, con su `uv run`: el VIRTUAL_ENV de este script no es el suyo."""
    entorno = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    with tempfile.TemporaryDirectory() as tmp:
        salida = Path(tmp) / "capas.npz"
        orden = ["uv", "run", "--project", str(RAIZ / "backend"), "python", __file__, "--capas", str(carpeta),
                 str(salida)]
        subprocess.run(orden, cwd=RAIZ, env=entorno, check=True)
        with np.load(salida) as z:
            return {k: z[k] for k in z.files}


# --- Las miniaturas -------------------------------------------------------------------------------------


def a_px(tamano: tuple[int, int]) -> tuple[int, int]:
    """El tamaño en píxeles de una miniatura: el doble que en el SVG, como el PNG."""
    return tamano[0] * 2, tamano[1] * 2


def reducir(valores: np.ndarray, tamano: tuple[int, int]) -> np.ndarray:
    """La media de cada celda (BOX), canal a canal y en float32; `tamano` en píxeles de salida."""
    planos = valores[..., None] if valores.ndim == 2 else valores
    reducidos = [np.asarray(Image.fromarray(planos[..., c].astype(np.float32)).resize(tamano, Image.BOX))
                 for c in range(planos.shape[-1])]
    return np.stack(reducidos, -1) if valores.ndim == 3 else reducidos[0]


def jpeg(rgb: np.ndarray) -> str:
    buf = io.BytesIO()
    Image.fromarray(np.clip(rgb, 0, 255).round().astype(np.uint8)).save(
        buf, "JPEG", quality=88, subsampling=0, optimize=True)  # sin submuestreo: el fuego son puntos finos
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def mezclar(base: np.ndarray, color: tuple[int, int, int], alfa: np.ndarray) -> np.ndarray:
    a = np.clip(alfa, 0, 1)[..., None]
    return base * (1 - a) + np.float32(color) * a


def engordar(mascara: np.ndarray, px: int) -> np.ndarray:
    """Dilata `px` píxeles en cruz: lo fino del fuego se perdería al reducir a 1/5."""
    salida = mascara.copy()
    for _ in range(px):
        paso = salida.copy()
        paso[1:] |= salida[:-1]
        paso[:-1] |= salida[1:]
        paso[:, 1:] |= salida[:, :-1]
        paso[:, :-1] |= salida[:, 1:]
        salida = paso
    return salida


def fondo(swir: np.ndarray, tamano: tuple[int, int]) -> np.ndarray:
    """El suelo bajo las capas: el gris de la SWIR, que ve a través del humo, apagado hacia el petróleo de
    Indra para que el color de cada capa salte."""
    gris = reducir(swir.astype(np.float32) @ np.float32([0.299, 0.587, 0.114]), tamano)[..., None] / 255
    tinta, papel = np.float32([0, 37, 50]), np.float32([241, 241, 237])
    return tinta + (papel - tinta) * (0.16 + 0.62 * gris)


def miniaturas(tc: np.ndarray, swir: np.ndarray, swir_vista: np.ndarray, c: dict) -> dict[str, str]:
    """Las once miniaturas en JPEG y base64. Las capas van sobre `fondo`, con los colores de la web y la trama
    de lo menos seguro."""
    m = {"tc": jpeg(reducir(tc.astype(np.float32), a_px(ENTRADA))),
         "swir": jpeg(reducir(swir.astype(np.float32), a_px(ENTRADA)))}
    for nombre, _, _, tope in BANDAS:  # con un gamma suave, para que el suelo no quede negro
        reflectancia = c[f"banda_{nombre}"].astype(np.float32)
        gris = reducir(np.clip(reflectancia / tope, 0, 1) ** 0.8 * 255, a_px(BANDA))
        m[nombre] = jpeg(np.repeat(gris[..., None], 3, -1))

    tam = a_px(CAPA)
    base = fondo(swir, tam)
    filas, columnas = np.mgrid[0:tam[1], 0:tam[0]]
    trama = ((filas + columnas) % 8 < 3).astype(np.float32)  # rayas a 45°, como la web

    def cubre(mascara: np.ndarray) -> np.ndarray:
        return reducir(mascara.astype(np.float32), tam)

    m["fuego"] = jpeg(mezclar(base, FUEGO, cubre(engordar(c["nivel_active_fire"] > 0, 2)) * 2.2))
    humo = cubre(c["nivel_smoke"] > 0)
    m["humo"] = jpeg(mezclar(mezclar(base, HUMO, humo * 0.25), (241, 241, 237), humo * trama * 0.9))
    quemado = c["nivel_burned_area"]
    probable, posible = cubre(quemado == ALTO), cubre((quemado > 0) & (quemado < ALTO))
    m["quemado"] = jpeg(mezclar(mezclar(base, QUEMADO, probable * RELLENO), QUEMADO, posible * trama * 0.9))
    # El perímetro, sobre el incendio entero: el área quemada apagada y la línea encima, en el SVG.
    m["perimetro"] = jpeg(mezclar(fondo(swir_vista, tam), QUEMADO, cubre(c["quemado_vista"]) * 0.3))
    return m


# --- El SVG ---------------------------------------------------------------------------------------------


def texto(x, y, contenido, tamano, color=INK, familia=SANS, peso=None, extra=""):
    peso = f' font-weight="{peso}"' if peso else ""
    return (f'<text x="{x}" y="{y}" fill="{color}" font-size="{tamano}" font-family="{familia}"{peso}{extra}>'
            f"{contenido}</text>")


def ceja(x, y, contenido):
    return texto(x, y, contenido, 8, MUTED, MONO, 500, ' letter-spacing="0.18em"')


def ficha(x_derecha, y_centro, contenido, discontinua=False):
    """La etiqueta pequeña de una referencia (R01…) o de un estado, alineada a la derecha."""
    if discontinua:  # un estado: la ficha «EN CURSO» común (construir_diagrama_leyenda.py)
        return ficha_estado(x_derecha, y_centro, "en_curso", ancla="end")[0]
    ancho = 10 + len(contenido) * 6
    x = x_derecha - ancho
    return (f'<rect x="{x}" y="{y_centro - 7}" width="{ancho}" height="14" rx="2" fill="none" '
            f'stroke="{CHIP}" stroke-width="0.8"/>'
            + texto(x + ancho / 2, y_centro + 3, contenido, 9, SOFT, MONO, None,
                    ' text-anchor="middle" letter-spacing="0.06em"'))


def imagen(ident, x, y, tamano, href, radio=4):
    w, h = tamano
    caja = f'x="{x}" y="{y}" width="{w}" height="{h}"'
    return (f'<clipPath id="det-{ident}"><rect {caja} rx="{radio}"/></clipPath>'
            f'<image href="{href}" {caja} preserveAspectRatio="xMidYMid slice" '
            f'clip-path="url(#det-{ident})"/>'
            f'<rect {caja} rx="{radio}" fill="none" stroke="{RULE}"/>')


def placa(x, y, contenido):
    """El nombre de una imagen, encima de ella en una placa oscura."""
    ancho = 12 + len(contenido) * 6.4
    return (f'<rect x="{x}" y="{y}" width="{ancho:.0f}" height="16" rx="2" fill="{INK}" fill-opacity="0.78"/>'
            + texto(x + 6, y + 11, contenido, 8, PAPER, MONO, 500, ' letter-spacing="0.12em"'))


def fisica(x, y, contenido):
    """El porqué de un paso, en una línea: la voz editorial del diagrama."""
    return texto(x, y, contenido, 17, SOFT, SERIF, None, ' font-style="italic"')


def fraccion(x, y_centro, nombre, arriba, abajo):
    """Una fórmula pequeña en forma de fracción (la del NBR), centrada en `y_centro`."""
    ancho = 6 * max(len(arriba), len(abajo))
    xf = x + 6 * len(nombre) + 8
    return [texto(x, y_centro + 3.5, nombre, 10, SOFT, MONO),
            texto(xf + ancho / 2, y_centro - 4, arriba, 10, SOFT, MONO, None, ' text-anchor="middle"'),
            f'<line x1="{xf}" y1="{y_centro}" x2="{xf + ancho}" y2="{y_centro}" stroke="{SOFT}" '
            f'stroke-width="0.8"/>',
            texto(xf + ancho / 2, y_centro + 11, abajo, 10, SOFT, MONO, None, ' text-anchor="middle"')]


def flecha(d, color=MUTED, marca="det-flecha"):
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.2" marker-end="url(#{marca})"/>'


def tarjeta(x, y, ident, href, color, nombre, porque, regla, ref, filas, formula=None, estado=None,
            linea=False):
    """Una capa: la miniatura, el nombre con la referencia de su regla, la física en una línea, la regla en
    grande (con su fórmula al lado, si la lleva) y el detalle, con la referencia solo si es otra."""
    w, h = CAPA
    partes = [imagen(ident, x, y, CAPA, href)]
    yt = y + h + 28
    llave = ('fill="none" stroke-width="2.4"' if linea else f'fill="rgb{color}" stroke-width="0.8"')
    trazo = f"rgb{color}" if linea else INK
    opacidad = "" if linea else ' stroke-opacity="0.35"'
    partes.append(f'<rect x="{x + 1}" y="{yt - 11}" width="12" height="12" rx="2" {llave} '
                  f'stroke="{trazo}"{opacidad}/>')
    partes.append(texto(x + 20, yt, nombre, 16, INK, SANS, 600))
    if estado or ref:  # el perímetro, ya en el análisis, no lleva ninguna
        partes.append(ficha(x + w, yt - 5, estado or ref, discontinua=bool(estado)))
    partes.append(fisica(x, yt + 23, porque))
    partes.append(texto(x, yt + 52, regla, 20, INK, MONO, 500))
    if formula:
        partes += fraccion(x + 168, yt + 45, *formula)
    for i, (etiqueta, valor, ref_fila) in enumerate(filas):
        yf = yt + 78 + 18 * i
        cifra = f'<tspan fill="{INK}" font-family="{MONO}">{valor}</tspan>'
        partes.append(texto(x, yf, f"{etiqueta} {cifra}", 11, SOFT))
        if ref_fila and ref_fila != ref:
            partes.append(ficha(x + w, yf - 4, ref_fila))
    return partes


def dibujar_lineas(ident, x, y, lineas):
    """El perímetro del incendio sobre su miniatura, la vista entera: la línea del color del área quemada, con
    un halo claro, y el recuadro del recorte de los otros pasos."""
    trazos = []
    for linea in lineas:
        puntos = " L".join(f"{px:g},{py:g}" for px, py in linea)
        trazos.append(f"M{puntos}{'Z' if linea[0] == linea[-1] else ''}")
    d = " ".join(trazos)
    capas_svg = [f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{grosor}" '
                 f'stroke-linejoin="round" vector-effect="non-scaling-stroke"/>'
                 for color, grosor in ((PAPER, 3.2), (f"rgb{QUEMADO}", 1.6))]
    x0, y0, x1, y1 = CAJA
    rx, ry = x + (x0 - VISTA[0]) * ESCALA_VISTA, y + (y0 - VISTA[1]) * ESCALA_VISTA
    rw, rh = (x1 - x0) * ESCALA_VISTA, (y1 - y0) * ESCALA_VISTA
    recuadro = [f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" fill="none" '
                f'stroke="{color}" stroke-width="{grosor}"{trazo}/>'
                for color, grosor, trazo in ((INK, 2.4, ""), (PAPER, 1.2, ' stroke-dasharray="3,2"'))]
    return (f'<g clip-path="url(#det-{ident})"><g transform="translate({x} {y}) scale({ESCALA_VISTA})">'
            + "".join(capas_svg) + "</g>" + "".join(recuadro) + "</g>")


def flechas_humo(x, y, plumas):
    """La dirección de cada pluma que sale del recorte: del frente hacia donde va el humo (R06)."""
    x0, y0, x1, y1 = CAJA
    partes = []
    for pluma in plumas:
        px, py = pluma["desde"]
        if not (x0 <= px < x1 and y0 <= py < y1):
            continue
        ax, ay = x + (px - x0) * ESCALA_CAPA, y + (py - y0) * ESCALA_CAPA
        rumbo = math.radians(pluma["rumbo"])
        dx, dy = math.sin(rumbo), -math.cos(rumbo)  # 0 = arriba, en el sentido de las agujas
        bx, by = ax + 52 * dx, ay + 52 * dy
        punta = [(bx + 9 * dx, by + 9 * dy), (bx - 5 * dy, by + 5 * dx), (bx + 5 * dy, by - 5 * dx)]
        puntos = " ".join(f"{a:.1f},{b:.1f}" for a, b in punta)
        partes.append(f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{bx:.1f}" y2="{by:.1f}" stroke="{INK}" '
                      f'stroke-width="4.4" stroke-linecap="round"/>')
        partes.append(f'<polygon points="{puntos}" fill="{PAPER}" stroke="{INK}" stroke-width="1.2" '
                      f'stroke-linejoin="round"/>')
        partes.append(f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{bx:.1f}" y2="{by:.1f}" stroke="{PAPER}" '
                      f'stroke-width="2" stroke-linecap="round"/>')
        partes.append(f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="3.5" fill="rgb{FUEGO}" stroke="{INK}" '
                      f'stroke-width="1"/>')
    return partes


def construir_svg(m: dict[str, str], hecho: dict, lineas: list, en_curso: bool) -> str:
    s = [f'<rect width="100%" height="100%" fill="{PAPER}"/>']
    s.append(ceja(40, 52, "7 · CÓMO DETECTAMOS · ÁVILA-MADRID, 26 JUL · EL MISMO RECORTE DE 17 × 11 KM"))
    s.append(texto(40, 100, "Del JPEG a la física: cada umbral tiene su porqué", 40, INK, SERIF, None,
                   ' letter-spacing="-0.01em"'))
    s.append(texto(40, 132, "Invertimos el render de los dos JPEG y cada capa sale de una regla física", 16,
                   MUTED))

    # Arriba: lo que nos dan → invertir el render → las cinco bandas, todo centrado en Y_ARRIBA. La caja no
    # lleva ceja: su título ya lo dice.
    yc = Y_ARRIBA
    s.append(ceja(40, yc - 60, "LO QUE NOS DAN · DOS JPEG DE 8 BITS"))
    ye = yc - ENTRADA[1] // 2
    s.append(imagen("tc", 40, ye, ENTRADA, m["tc"]))
    s.append(placa(46, ye + 6, "TRUE COLOR"))
    s.append(imagen("swir", 196, ye, ENTRADA, m["swir"]))
    s.append(placa(202, ye + 6, "SWIR"))
    s.append(texto(40, yc + 64, "sin coordenadas ni escala", 11, SOFT))

    s.append(flecha(f"M340,{yc} L372,{yc}"))
    s.append(f'<rect x="380" y="{yc - 56}" width="256" height="112" rx="6" fill="{ACCENT_TINT}" '
             f'stroke="{ACCENT}" stroke-width="1.2"/>')
    s.append(texto(396, yc - 30, "Invertir el render", 16, INK, SANS, 600))
    s.append(ficha(624, yc - 35, "R01"))
    s.append(fisica(396, yc - 9, "Del color a la reflectancia"))
    s.append(texto(396, yc + 14, "L2A optimizado → B02 B03 B04", 11, INK, MONO))
    s.append(texto(396, yc + 30, "HighlightCompress → B8A B12", 11, INK, MONO))
    # El triaje detecta los dos (la ficha de la entrada dice «✔ detectado»): la True Color, porque su rojo
    # cuadra con el B04 de la SWIR; la SWIR, por el pico de 255 (inputs/render.py, `detect_render`).
    s.append(texto(396, yc + 46, "el triaje detecta los dos renders", 10, SOFT))
    s.append(flecha(f"M636,{yc} L668,{yc}", ACCENT, "det-flecha-acento"))

    s.append(ceja(676, yc - 60, "CINCO BANDAS APROXIMADAS"))
    for i, (nombre, luz, se_ve, _) in enumerate(BANDAS):
        x = 676 + i * (BANDA[0] + 8)
        s.append(imagen(nombre, x, yc - BANDA[1] // 2, BANDA, m[nombre], 3))
        s.append(texto(x, yc + 48, f'{nombre} <tspan fill="{SOFT}">· {luz}</tspan>', 11, INK, MONO))
        s.append(texto(x, yc + 62, se_ve, 10, SOFT))

    # Las bandas van a los tres detectores; el área quemada, al perímetro del incendio.
    yl, yf = yc + 76, Y_CAPAS - 18  # la llave bajo las bandas y la línea que reparte
    s.append(f'<path d="M676,{yl - 4} L676,{yl} L1228,{yl} L1228,{yl - 4}" fill="none" stroke="{MUTED}" '
             f'stroke-width="1"/>')
    s.append(flecha(f"M952,{yl} Q952,{yf} 944,{yf} L186,{yf} Q178,{yf} 178,{yf + 8} L178,{Y_CAPAS - 4}"))
    s.append(flecha(f"M486,{yf} L486,{Y_CAPAS - 4}"))
    s.append(flecha(f"M794,{yf} L794,{Y_CAPAS - 4}"))
    s.append(flecha(f"M932,{Y_CAPAS + CAPA[1] // 2} L956,{Y_CAPAS + CAPA[1] // 2}"))

    y = Y_CAPAS
    s += tarjeta(40, y, "fuego", m["fuego"], FUEGO, "Fuego activo", "El fuego emite luz propia en el SWIR",
                 "B12 ≥ 0,35 y ≥ 4·B8A", "R01",
                 # Un 255 es semilla solo con B8A ≤ 0,30, pero puede entrar al crecer (ρ12 = 0,8 ≥ 2·B8A):
                 # por eso «semilla si» y no «fuego solo si».
                 [("la semilla crece 2 px con", "B12 ≥ 0,25 y ≥ 2·B8A", "R01"),
                  ("B12 en 255: semilla si", "B8A ≤ 0,30", "R05"),
                  ("niveles", "alto · medio · bajo", "R11")])
    # El frente, a ≤ 24 celdas de trabajo del humo: celdas de 5 px a 12,35 m/px (unos 60 m), 1,48 km.
    s += tarjeta(348, y, "humo", m["humo"], HUMO, "Humo", "El humo dispersa la luz azul",
                 "residuo azul > 0,05", "R06",
                 [("residuo:", "B02 − recta despejada de B04", "R06"),
                  ("junto a un frente activo:", "≤ 1,5 km", "R06"),
                  ("dirección:", "del frente al humo", "R06")])
    s.append(f'<g clip-path="url(#det-humo)">{"".join(flechas_humo(348, y, hecho["plumas"]))}</g>')
    s += tarjeta(656, y, "quemado", m["quemado"], QUEMADO, "Área quemada",
                 "Lo quemado pierde NIR, gana SWIR", "NBR &lt; −0,1", "R09",
                 [("sin agua ni sombras:", "B8A + B12 ≥ 0,1", "R05"),
                  ("incendio principal:", "≤ 5 km, con carbón", "R05"),
                  ("probable:", "NBR &lt; −0,25", "R11")],
                 formula=("NBR =", "B8A − B12", "B8A + B12"))
    s += tarjeta(964, y, "perimetro", m["perimetro"], QUEMADO, "Perímetro del incendio",
                 "La línea para el comunicado", "cierre de 150 m", None,
                 [("huecos rellenos:", "&lt; 50 ha, salvo agua", None),
                  ("solo las partes de", "≥ 50 ha", None),
                  ("las hectáreas:", "del área quemada", None)],
                 estado="EN CURSO" if en_curso else None, linea=True)
    s.append(dibujar_lineas("perimetro", 964, y, lineas))
    # El incendio entero: lo que el perímetro provisional rodea fuera de la vista son trozos de la ciudad de
    # Madrid, a más de 25 km del incendio, que quita la cercanía al incendio principal.
    s.append(placa(970, y + 6, "EL INCENDIO ENTERO"))

    yp = y + CAPA[1] + 28 + 114 + 20  # bajo la última fila de las tarjetas
    s.append(f'<line x1="40" y1="{yp}" x2="1240" y2="{yp}" stroke="{RULE}" stroke-width="0.8"/>')
    s.append(texto(40, yp + 20, "Nuestras investigaciones, en research/teledeteccion/: R01 del render a la "
                                "reflectancia · R05 falsos positivos · R06 humo y viento · R09 métricas "
                                "frente a Copernicus EMS · R11 incertidumbre", 11, SOFT))
    pie = ("Par oficial de Ávila-Madrid (26 jul 2026, 9930 × 6141 px), situado en el mapa por registro a "
           "12,35 m/px. Capas de ClassiFire con el código de este repositorio")
    pie += ("; el perímetro del incendio, provisional: el análisis no lo trae." if en_curso
            else ".")
    s.append(texto(40, yp + 38, pie, 11, MUTED, SANS, None, ' font-style="italic"'))
    return "\n        ".join(s)


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "--capas":
        capas(Path(sys.argv[2]), Path(sys.argv[3]))
        return
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    carpeta, salida = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    analisis = json.loads((carpeta / "analysis.json").read_text(encoding="utf-8"))
    if not analisis.get("scale_m"):
        sys.exit("El análisis no trae escala: sitúalo en el mapa (wildfire analyze --external all).")
    c = calcular_capas(carpeta)
    hecho = json.loads(str(c.pop("hecho")))
    # Lo calculado aquí tiene que ser el análisis: si no, el código ha cambiado desde que se hizo.
    for capa in analisis["layers"]:
        area = hecho["px"][capa["kind"]] * analisis["scale_m"] ** 2 / 1e4
        medida = capa["measures"]["area"]["value"]
        if abs(area - medida) > 0.005 * medida:
            sys.exit(f"{capa['kind']}: {area:.0f} ha con el código de ahora y {medida:.0f} ha en el "
                     "análisis. Vuelve a analizar el par.")
    tc = np.asarray(Image.open(carpeta / analisis["images"]["true_color"]["path"]).convert("RGB").crop(CAJA))
    entera = Image.open(carpeta / analisis["images"]["swir"]["path"]).convert("RGB")
    swir, swir_vista = np.asarray(entera.crop(CAJA)), np.asarray(entera.crop(VISTA))
    perimetro = _perimetro_del_analisis(analisis)
    lineas = hecho["perimetro"] if perimetro is None else _lineas_del_analisis(perimetro)
    svg = construir_svg(miniaturas(tc, swir, swir_vista, c), hecho, lineas, en_curso=perimetro is None)
    salida.write_text(PLANTILLA.replace("<!--SVG-->", svg), encoding="utf-8")
    origen = "en curso" if perimetro is None else "del análisis"
    print(f"{salida}: {salida.stat().st_size / 1024:.0f} KB · renders {', '.join(hecho['renders'])} · "
          f"perímetro del incendio {origen}")


PLANTILLA = r"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Cómo detectamos: del JPEG a la física</title>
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
  <!-- Generado por scripts/construir_diagrama_deteccion.py: los cambios se hacen allí. -->
  <div class="frame">
    <div class="diagram-container">
      <svg viewBox="0 0 1280 720" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="como-detectamos-title como-detectamos-desc">
        <title id="como-detectamos-title">Del JPEG a la física: cada umbral tiene su porqué</title>
        <desc id="como-detectamos-desc">Cómo sale cada capa del par oficial de Ávila-Madrid: se invierte el render de las dos imágenes JPEG para recuperar cinco bandas de reflectancia (azul, verde, rojo, infrarrojo cercano e infrarrojo de onda corta), y de ellas salen el fuego activo, el humo y el área quemada, cada uno con su física, su umbral y la investigación que lo fija; del área quemada sale el perímetro del incendio, que se ve sobre el incendio entero.</desc>
        <defs>
          <marker id="det-flecha" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="#646459"/></marker>
          <marker id="det-flecha-acento" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="#006b74"/></marker>
        </defs>
        <!--SVG-->
      </svg>
    </div>
  </div>
</body>
</html>
"""

if __name__ == "__main__":
    main()
