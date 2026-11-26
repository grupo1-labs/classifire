# /// script
# requires-python = ">=3.11"
# dependencies = ["shapely>=2", "pyproj>=3.6"]
# ///
"""El perímetro de Copernicus EMS del 26 jul para la diapositiva de resultados, en píxeles de la
escena: los mismos que los contornos del análisis (x = columna, y = fila, el píxel en [c, c + 1]),
así que se dibujan juntos sin más cuentas.

    uv run pitch/scripts/ems.py data/external/ems-emsr900 pitch/public/ems-26jul.json

Escribe un JSON con dos MultiPolygon:
    burned   el área quemada de EMS, para que se lea como un perímetro (sin eso, sus 1181 polígonos
             dibujan un encaje): con los huecos y pasillos de menos de 80 m cerrados, sin los
             agujeros de menos de 10 ha ni las manchas de menos de 2 ha, y simplificada a 10 m;
    mapped   la zona que cartografió EMS: su área de interés dentro de la huella de la imagen, menos
             lo que marca como no analizado. Es el dominio con el que la aceptación compara
             (backend/tests/acceptance/r09_ref.py, ems_ground_truth).

Los productos son AOI02_DEL_M2 y AOI03_DEL_M2, la delineación del 26 jul, la del par oficial de
Ávila-Madrid (como R36): se juntan sus áreas quemadas y sus zonas cartografiadas. Imprime
las superficies, para compararlas con la tabla resumen de EMS.
"""

import json
import sys
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer

PRODUCTOS = ("AOI02_DEL_M2", "AOI03_DEL_M2")
# La rejilla de bandas.tif de la escena (UTM 30N): esquina noroeste y píxel de 20 m, 3864 × 2564
IZQ, ARRIBA, PIXEL = 333_900, 4_496_200, 20
ANCHO, ALTO = 3864, 2564
CIERRE_PX = 2  # cierra los huecos y los pasillos de menos de 80 m (4 px)
HUECO_MIN_PX = 250  # y quita los agujeros que quedan de menos de 10 ha
ISLA_MIN_PX = 50  # y las manchas sueltas de menos de 2 ha
SIMPLIFICA_PX = 0.5


def capa(carpeta: Path, nombre: str):
    """Geometrías y atributos de una capa del producto, en píxeles de la escena."""
    archivo = next(carpeta.glob(f"*_{nombre}_v1.json"), None)
    rasgos = json.loads(archivo.read_text())["features"] if archivo else []
    a_utm = Transformer.from_crs("OGC:CRS84", "EPSG:32630", always_xy=True)

    def a_pixel(xy):
        este, norte = a_utm.transform(xy[:, 0], xy[:, 1])
        return np.column_stack([(np.asarray(este) - IZQ) / PIXEL, (ARRIBA - np.asarray(norte)) / PIXEL])

    geometrias = [shapely.transform(shapely.geometry.shape(r["geometry"]), a_pixel) for r in rasgos]
    return geometrias, [r["properties"] for r in rasgos]


def sin_lo_pequeno(geometria):
    poligonos = getattr(geometria, "geoms", [geometria])
    return shapely.MultiPolygon([
        shapely.Polygon(p.exterior, [h for h in p.interiors if shapely.Polygon(h).area >= HUECO_MIN_PX])
        for p in poligonos if p.area >= ISLA_MIN_PX
    ])


def coordenadas(geometria):
    """Las coordenadas de un MultiPolygon de GeoJSON, con 0,1 px (2 m)."""
    poligonos = getattr(geometria, "geoms", [geometria])
    return [[[[round(x, 1), round(y, 1)] for x, y in anillo.coords]
             for anillo in [p.exterior, *p.interiors]]
            for p in poligonos if p.geom_type == "Polygon" and not p.is_empty]


def cartografiado_de(carpeta: Path):
    """Lo que cartografió un producto: su área de interés dentro de la huella de la imagen, menos lo no analizado."""
    huellas, tipos = capa(carpeta, "imageFootprintA")
    imagen = shapely.intersection_all([g for g, t in zip(huellas, tipos) if t["obj_type"] == "Image Footprint"])
    fuera = capa(carpeta, "notAnalysedA")[0] + [g for g, t in zip(huellas, tipos) if t["obj_type"] != "Image Footprint"]
    interes = shapely.union_all(capa(carpeta, "areaOfInterestA")[0])
    return interes.intersection(imagen).difference(shapely.union_all(fuera))


def main():
    carpetas, destino = [Path(sys.argv[1]) / p for p in PRODUCTOS], Path(sys.argv[2])
    escena = shapely.box(0, 0, ANCHO, ALTO)
    ha = PIXEL * PIXEL / 1e4

    quemado = shapely.union_all([g for c in carpetas for g in capa(c, "observedEventA")[0]])
    perimetro = quemado.buffer(CIERRE_PX).buffer(-CIERRE_PX)
    perimetro = sin_lo_pequeno(perimetro).simplify(SIMPLIFICA_PX).intersection(escena)

    cartografiado = shapely.union_all([cartografiado_de(c) for c in carpetas])
    cartografiado = cartografiado.simplify(SIMPLIFICA_PX).intersection(escena)

    datos = {
        "source": "Copernicus EMS, EMSR900 AOI02 y AOI03 (MONIT02): delineación del 26 jul 2026",
        "burned": coordenadas(perimetro),
        "mapped": coordenadas(cartografiado),
    }
    destino.write_text(json.dumps(datos, separators=(",", ":")) + "\n")
    print(f"área quemada de EMS: {quemado.area * ha:.0f} ha; dibujada: {perimetro.area * ha:.0f} ha "
          f"({shapely.get_num_coordinates(perimetro)} vértices)")
    print(f"zona cartografiada: {cartografiado.area * ha:.0f} ha ({shapely.get_num_coordinates(cartografiado)} vértices)")
    print(f"{destino}: {destino.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
