# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Las tres marcas de «¿Por qué fiarse?» (pitch/src/scene/ThreeFires.tsx): los tres pares oficiales sobre la
Península, con el mismo código y los mismos umbrales. Sin red: lee los precalculados de la app.

    uv run pitch/scripts/tres_incendios.py

Lee frontend/public/results/<slug>/analysis.json y su true_color.jpg, y escribe en pitch/public/fires/:
    fires.json        por par: dónde está (el centro del perímetro del incendio, en lon/lat, de su
                      georreferencia), la fecha y el área quemada con su horquilla, en ha;
    <slug>.jpg        la miniatura: la True Color alrededor del perímetro, con el área quemada (sus niveles
                      alto y medio) y el fuego activo encima, con los colores de la app
                      (frontend/src/viewer/styles.ts).
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[2]
RESULTADOS = REPO / "frontend/public/results"
SALIDA = REPO / "pitch/public/fires"

# Los tres pares oficiales (data/reto/par-oficial.json), de norte a sur.
PARES = ["la-mierla-2026-07-21", "avila-madrid-2026-07-26", "niebla-2026-08-08"]

# La miniatura: 3:2, como la pinta la marca (unos 200 px a 1920 de ancho) con margen para la pantalla escalada.
ANCHO, ALTO = 360, 240
# Lo que se deja alrededor del perímetro, en fracción de su lado mayor.
MARGEN = 0.12

# Los colores de la app (frontend/src/viewer/styles.ts) y la opacidad con que abre (FILL_OPACITY).
QUEMADO = (200, 30, 110)
FUEGO = (255, 170, 0)
RELLENO = 0.6


def capa(analisis: dict, tipo: str) -> dict:
    return next(c for c in analisis["layers"] if c["kind"] == tipo)


def anillos(geometria: dict):
    """Los anillos exteriores e interiores de un MultiPolygon, en píxeles de la imagen original."""
    for poligono in geometria["coordinates"]:
        yield from poligono


def caja(geometria: dict) -> tuple[float, float, float, float]:
    xs, ys = [], []
    for anillo in anillos(geometria):
        xs += [p[0] for p in anillo]
        ys += [p[1] for p in anillo]
    return min(xs), min(ys), max(xs), max(ys)


def a_lonlat(analisis: dict, x: float, y: float) -> tuple[float, float]:
    """Un píxel de la imagen original a lon/lat, con las esquinas de su georreferencia (NO, NE, SE, SO)."""
    no, ne, se, so = analisis["georeference"]["corners_lonlat"]
    u = x / analisis["grid"]["width"]
    v = y / analisis["grid"]["height"]
    arriba = [no[i] + (ne[i] - no[i]) * u for i in range(2)]
    abajo = [so[i] + (se[i] - so[i]) * u for i in range(2)]
    return tuple(round(arriba[i] + (abajo[i] - arriba[i]) * v, 5) for i in range(2))


def recorte(analisis: dict, perimetro: dict) -> tuple[float, float, float, float]:
    """La caja de 3:2 alrededor del perímetro, con margen, dentro de la imagen (en píxeles de la original)."""
    x0, y0, x1, y1 = caja(perimetro)
    lado = max(x1 - x0, (y1 - y0) * ANCHO / ALTO) * (1 + 2 * MARGEN)
    ancho, alto = lado, lado * ALTO / ANCHO
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = analisis["grid"]["width"], analisis["grid"]["height"]
    ancho, alto = min(ancho, w), min(alto, h)
    izquierda = min(max(cx - ancho / 2, 0), w - ancho)
    arriba = min(max(cy - alto / 2, 0), h - alto)
    return izquierda, arriba, izquierda + ancho, arriba + alto


def miniatura(analisis: dict, carpeta: Path, perimetro: dict) -> Image.Image:
    imagen = Image.open(carpeta / analisis["images"]["true_color"]["path"]).convert("RGB")
    escala = imagen.width / analisis["grid"]["width"]
    izquierda, arriba, derecha, abajo = recorte(analisis, perimetro)
    x0, y0 = izquierda * escala, arriba * escala
    factor = ANCHO / ((derecha - izquierda) * escala)
    fondo = imagen.crop((round(x0), round(y0), round(derecha * escala), round(abajo * escala))).resize(
        (ANCHO, ALTO), Image.Resampling.LANCZOS
    )

    def a_miniatura(anillo):
        return [((x * escala - x0) * factor, (y * escala - y0) * factor) for x, y in anillo]

    def pinta(geometrias, color, opacidad):
        mascara = Image.new("L", fondo.size, 0)
        dibujo = ImageDraw.Draw(mascara)
        for geometria in geometrias:
            for poligono in geometria["coordinates"]:
                exterior, *huecos = poligono
                dibujo.polygon(a_miniatura(exterior), fill=255)
                for hueco in huecos:
                    dibujo.polygon(a_miniatura(hueco), fill=0)
        fondo.paste(Image.new("RGB", fondo.size, color), mask=mascara.point(lambda v: round(v * opacidad)))

    quemada = [f["geometry"] for f in capa(analisis, "burned_area")["contours"]["pixel"]["features"]
               if f["properties"]["level"] in ("high", "nominal")]
    fuego = [f["geometry"] for f in capa(analisis, "active_fire")["contours"]["pixel"]["features"]]
    pinta(quemada, QUEMADO, RELLENO)
    # el perímetro del incendio, una línea fina del color de lo quemado, como en la app
    linea = ImageDraw.Draw(fondo)
    for anillo in anillos(perimetro):
        linea.line(a_miniatura(anillo) + a_miniatura(anillo[:1]), fill=QUEMADO, width=2)
    pinta(fuego, FUEGO, 1.0)
    return fondo


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    marcas = []
    for slug in PARES:
        carpeta = RESULTADOS / slug
        analisis = json.loads((carpeta / "analysis.json").read_text())
        quemada = capa(analisis, "burned_area")
        perimetro = quemada["fire_perimeter"]["pixel"]
        x0, y0, x1, y1 = caja(perimetro)
        lon, lat = a_lonlat(analisis, (x0 + x1) / 2, (y0 + y1) / 2)
        area = quemada["measures"]["area"]
        miniatura(analisis, carpeta, perimetro).save(SALIDA / f"{slug}.jpg", quality=88)
        marcas.append({
            "slug": slug,
            "lon": lon,
            "lat": lat,
            "date": analisis["acquisition_date"]["value"],
            "burned_ha": round(area["value"], 1),
            "burned_range_ha": [round(v, 1) for v in area["range"]],
            "image": f"/fires/{slug}.jpg",
        })
        print(f"{slug}: {lon}, {lat}; {area['value']:.0f} ha")
    (SALIDA / "fires.json").write_text(json.dumps({"fires": marcas}, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
