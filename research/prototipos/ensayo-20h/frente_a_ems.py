"""Compara un análisis del ensayo de las 20:00 con Copernicus EMS y dibuja dónde falla.

Uso, desde backend/:
    uv run python ../research/prototipos/ensayo-20h/frente_a_ems.py <analysis.json> <verdad.json> <true_color.jpg> \
        <salida.jpg> <areaOfInterestA.json> <observedEventA.json> [<observedEventA.json> …]

- La verdad del encuadre (verdad.json de la batería de R35) da la afín en EPSG:3857 y la escala en el terreno.
- EMS se rasteriza en la rejilla de la imagen. Las cifras van en hectáreas con la escala real, aunque el análisis
  se hiciera sin escala, y solo dentro de la zona que analizó EMS (su areaOfInterestA): fuera, EMS no dice nada.
- «Lejos» es a más de 1 km del polígono de EMS: eso es lo que un mentor ve como falso positivo. Lo de ≤ 1 km fuera
  puede ser fuego que EMS aún no había cartografiado o el borde.
- La imagen de salida: la True Color con EMS en cian, su zona analizada en blanco, el área quemada en magenta, lo
  lejano en amarillo y el fuego activo en naranja.

Imprime una línea JSON con las cifras.
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy import ndimage
from shapely import transform as _transform
from shapely.geometry import shape

LEJOS_M = 1000


def capa(analisis: dict, tipo: str) -> dict | None:
    return next((c for c in analisis["layers"] if c["kind"] == tipo), None)


def mascara(capa_: dict | None, alto: int, ancho: int) -> np.ndarray:
    if not capa_ or not capa_.get("contours"):
        return np.zeros((alto, ancho), bool)
    formas = [(f["geometry"], 1) for f in capa_["contours"]["pixel"]["features"]]
    if not formas:
        return np.zeros((alto, ancho), bool)
    return rasterize(formas, out_shape=(alto, ancho), transform=Affine.identity(), dtype="uint8").astype(bool)


def main() -> None:
    ruta_analisis, ruta_verdad, ruta_tc, ruta_salida, ruta_aoi, *rutas_ems = sys.argv[1:]
    analisis = json.loads(Path(ruta_analisis).read_text())
    verdad = json.loads(Path(ruta_verdad).read_text())
    ancho, alto = analisis["grid"]["width"], analisis["grid"]["height"]
    ha_px = verdad["escala_m"] ** 2 / 10_000
    a3857 = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)

    def rasterizar(rutas: list[str]) -> np.ndarray:
        geoms = [
            _transform(shape(f["geometry"]), lambda c: np.column_stack(a3857.transform(c[:, 0], c[:, 1])))
            for ruta in rutas
            for f in json.loads(Path(ruta).read_text())["features"]
        ]
        return rasterize(
            [(g, 1) for g in geoms],
            out_shape=(alto, ancho),
            transform=Affine(*verdad["transform"]),
            dtype="uint8",
        ).astype(bool)

    aoi = rasterizar([ruta_aoi])
    ems = rasterizar(rutas_ems) & aoi

    quemado_todo = mascara(capa(analisis, "burned_area"), alto, ancho)
    quemado = quemado_todo & aoi
    fuego = mascara(capa(analisis, "active_fire"), alto, ancho)

    dist_m = (
        ndimage.distance_transform_edt(~ems) * verdad["escala_m"]
        if ems.any()
        else np.full((alto, ancho), 1e9)
    )
    lejos = quemado & (dist_m > LEJOS_M)
    cerca_fuera = quemado & ~ems & (dist_m <= LEJOS_M)

    # Los trozos lejanos, del mayor al menor, para describirlos a ojo.
    etiquetas, n = ndimage.label(lejos)
    trozos = []
    if n:
        tamanos = ndimage.sum(lejos, etiquetas, range(1, n + 1))
        centros = ndimage.center_of_mass(lejos, etiquetas, range(1, n + 1))
        for i in np.argsort(tamanos)[::-1][:6]:
            trozos.append(
                {
                    "ha": round(float(tamanos[i]) * ha_px, 1),
                    "px": [round(centros[i][1]), round(centros[i][0])],
                }
            )

    def ha(m: np.ndarray) -> float:
        return round(float(m.sum()) * ha_px, 1)

    cifras = {
        "analisis": analisis["id"],
        "aoi_parte_del_encuadre": round(float(aoi.mean()), 3),
        "quemado_fuera_de_aoi_ha": ha(quemado_todo & ~aoi),
        "ems_ha_en_encuadre": ha(ems),
        "quemado_ha": ha(quemado),
        "acierto_ha": ha(quemado & ems),
        "precision": round(float((quemado & ems).sum() / max(quemado.sum(), 1)), 3),
        "cobertura": round(float((quemado & ems).sum() / max(ems.sum(), 1)), 3),
        "fuera_cerca_ha": ha(cerca_fuera),
        "lejos_ha": ha(lejos),
        "lejos_trozos": int(n),
        "lejos_mayores": trozos,
        "fuego_activo_ha": ha(fuego),
        "fuego_activo_en_ems_o_a_500m": round(
            float((fuego & (dist_m <= 500)).sum() / max(fuego.sum(), 1)), 3
        ),
    }
    print(json.dumps(cifras, ensure_ascii=False))

    # La imagen, a la mitad de tamaño.
    base = Image.open(ruta_tc).convert("RGB")
    capa_color = np.zeros((alto, ancho, 4), np.uint8)
    capa_color[quemado_todo] = (220, 0, 140, 150)
    capa_color[lejos] = (255, 230, 0, 230)
    capa_color[fuego] = (255, 140, 0, 230)
    borde_ems = ems & ~ndimage.binary_erosion(ems, iterations=2)
    capa_color[borde_ems] = (0, 230, 255, 255)
    capa_color[aoi & ~ndimage.binary_erosion(aoi, iterations=3)] = (255, 255, 255, 255)
    imagen = Image.alpha_composite(base.convert("RGBA"), Image.fromarray(capa_color, "RGBA")).convert("RGB")
    dibujo = ImageDraw.Draw(imagen)
    for t in trozos:
        x, y = t["px"]
        dibujo.ellipse([x - 40, y - 40, x + 40, y + 40], outline=(255, 230, 0), width=4)
    imagen.thumbnail((1250, 1250))
    imagen.save(ruta_salida, quality=85)


if __name__ == "__main__":
    main()
