# /// script
# requires-python = ">=3.11"
# dependencies = ["shapely>=2.0", "pyproj>=3.6", "numpy"]
# ///
"""Exporta las delineaciones de Copernicus EMS descargadas con descargar_ems.py a archivos estáticos
de la web: la capa de EMS del mapa.

Uso (desde la raíz del repo; ~1 min con EMSR900 sola, ~10 min con las tres y el equipo cargado):
    uv run scripts/exportar_ems_web.py                  # las de los tres pares oficiales → frontend/public/ems/
    uv run scripts/exportar_ems_web.py <carpeta de una activación>… [--salida <carpeta>]
    uv run --no-project --with pytest pytest -q scripts/test_exportar_ems_web.py  # sus pruebas

Escribe en la salida:
    index.json       un producto por entrada: su zona, la fecha de su imagen, su huella y su archivo
    <producto>.json  un GeoJSON en lon/lat (CRS84) con una feature por clase: el área quemada y,
                     si los hay, los frentes y las llamas activas
Al terminar borra los archivos que listaba el index.json anterior y ya no lista el nuevo, y nada más. Sin
argumentos exporta las activaciones de los tres pares oficiales (ACTIVACIONES), de data/external/. Si falta una
activación, o un producto que EMS publicó (tras una descarga cortada), no toca la salida, porque exportar sin él
borraría su capa, y da el comando que lo baja.

Las geometrías se simplifican en la UTM de cada zona, polígono a polígono (los de EMS no comparten
bordes, así que unirlos antes no ahorra nada y cuesta minutos; después, sí, para quitar solapes): el
borde se aparta como mucho TOLERANCIA_M, y no van los trozos ni los huecos de menos de AREA_MINIMA_M2.
Al final se ajustan a la rejilla de DECIMALES en lon/lat: así el GeoJSON es válido. Con EMSR900 queda
en menos de 5 MB, y con las tres activaciones, en 10,9 MB (2,8 MB con gzip).
"""

import argparse
import json
import math
import re
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import mapping

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "data" / "external"
# Las de los tres pares oficiales: Ávila-Madrid, La Mierla y Niebla. Cada una, en data/external/ems-<código>
ACTIVACIONES = ("EMSR900", "EMSR898", "EMSR913")
SALIDA = RAIZ / "frontend" / "public" / "ems"
TOLERANCIA_M = 30  # píxel y medio de la SWIR: con 20 m, EMSR900 pesaba 7 MB; con 30, menos de 5
AREA_MINIMA_M2 = 5625  # la unidad mínima cartografiable que declaran los metadatos de EMS (0,56 ha)
DECIMALES = 5  # ~1 m en lon/lat, muy por debajo de la tolerancia
HECTAREAS_MINIMAS = f"{AREA_MINIMA_M2 / 1e4:.2f}".replace(".", ",")
NOTA = (
    f"Simplificada para la web: el borde se aparta como mucho {TOLERANCIA_M} m, y no van los trozos ni"
    f" los huecos de menos de {HECTAREAS_MINIMAS} ha (la unidad mínima que declara EMS)."
)


def nombre_producto(aoi, producto):
    """La carpeta de un producto, como la llama descargar_ems.py."""
    return f"AOI{aoi['number']:02d}_{producto['type']}_M{producto.get('monitoringNumber') or 0}"


def leer_capa(carpeta, capa):
    """Las geometrías (CRS84) de una capa del producto, p. ej. 'observedEventA', de su última versión: EMS vuelve
    a publicar algunos productos, y llegan con _v2 (EMSR898 AOI01_DEL_M3 y EMSR913 AOI01_DEL_M4). Ninguna si no
    la trae."""
    versiones = {
        int(encontrado[1]): archivo
        for archivo in carpeta.glob(f"*_{capa}_v*.json")
        if (encontrado := re.fullmatch(rf".*_{capa}_v(\d+)\.json", archivo.name))
    }
    if not versiones:
        return np.array([], dtype=object)
    features = json.loads(versiones[max(versiones)].read_text())["features"]
    return shapely.from_geojson([json.dumps(f["geometry"]) for f in features if f["geometry"]])


def utm(lon, lat):
    """De CRS84 a la UTM del punto y vuelta, como funciones de coordenadas para shapely.transform."""
    epsg = (32600 if lat >= 0 else 32700) + math.floor((lon + 180) / 6) + 1

    def de(origen, destino):
        transformador = Transformer.from_crs(origen, destino, always_xy=True)
        return lambda xy: np.column_stack(transformador.transform(xy[:, 0], xy[:, 1]))

    return de("OGC:CRS84", f"EPSG:{epsg}"), de(f"EPSG:{epsg}", "OGC:CRS84")


def partes(geometrias, tipo):
    """Las geometrías simples de un tipo de shapely (p. ej. Polygon), sacadas de las múltiples y de las
    colecciones que deja make_valid."""
    sueltas = shapely.get_parts(shapely.get_parts(geometrias))
    return sueltas[shapely.get_type_id(sueltas) == tipo]


def area_quemada(metros):
    """Los polígonos simplificados, sin los trozos ni los huecos de menos de AREA_MINIMA_M2, y unidos: al
    simplificarlos uno a uno, dos vecinos pueden quedar solapados."""
    poligonos = partes(shapely.simplify(metros, TOLERANCIA_M), shapely.GeometryType.POLYGON)
    poligonos = poligonos[shapely.area(poligonos) >= AREA_MINIMA_M2]
    sin_huecos_pequenos = [
        shapely.Polygon(p.exterior, [h for h in p.interiors if shapely.Polygon(h).area >= AREA_MINIMA_M2])
        for p in poligonos
    ]
    unidos = shapely.union_all(sin_huecos_pequenos)
    return shapely.MultiPolygon(list(partes(unidos, shapely.GeometryType.POLYGON)))


def frentes(metros):
    return shapely.MultiLineString(
        list(partes(shapely.simplify(metros, TOLERANCIA_M), shapely.GeometryType.LINESTRING))
    )


def llamas(metros):
    return shapely.MultiPoint(list(partes(metros, shapely.GeometryType.POINT)))


# Las capas de EMS que se exportan, con su nombre en la web, que es el del glosario (las llamas activas de EMS
# son su fuego activo: GLOSSARY.md, "Fuego activo" y "Verdad de referencia"), y cómo se simplifica cada una.
CLASES = {
    "observedEventA": ("burned_area", area_quemada),
    "observedEventL": ("active_front", frentes),
    "observedEventP": ("active_fire", llamas),
}


def en_rejilla(geometria):
    """La geometría en lon/lat ajustada a la rejilla de DECIMALES: válida (une lo que se solape) y del mismo
    tipo múltiple, aunque quede una sola parte."""
    ajustada = shapely.set_precision(geometria, 10**-DECIMALES)
    return type(geometria)(list(partes(ajustada, shapely.get_type_id(geometria.geoms[0]))))


def redondear(coordenadas):
    if isinstance(coordenadas[0], (int, float)):
        return [round(c, DECIMALES) for c in coordenadas]
    return [redondear(c) for c in coordenadas]


def exportar_producto(carpeta, ida, vuelta):
    """Las features del GeoJSON de un producto, en lon/lat: una por clase que traiga."""
    features = []
    for capa, (clase, simplificar) in CLASES.items():
        geometria = simplificar(shapely.transform(shapely.make_valid(leer_capa(carpeta, capa)), ida))
        if geometria.is_empty:
            continue
        lonlat = en_rejilla(shapely.transform(geometria, vuelta))
        if lonlat.is_empty:
            continue
        geojson = mapping(lonlat)
        features.append(
            {
                "type": "Feature",
                "properties": {"kind": clase},
                "geometry": {"type": geojson["type"], "coordinates": redondear(geojson["coordinates"])},
            }
        )
    return features


def comando_de_descarga(carpeta):
    """El comando que baja una activación a su carpeta, que se llama por su código: ems-emsr900 es EMSR900."""
    codigo = carpeta.name.removeprefix("ems-").upper()
    ruta = carpeta.relative_to(RAIZ) if carpeta.is_relative_to(RAIZ) else carpeta
    return f"uv run scripts/descargar_ems.py {codigo} {ruta}"


def falta_por_bajar(carpeta_ems):
    """Si a una activación le falta algo en disco: su activacion.json o un producto que EMS publicó (con
    downloadPath). descargar_ems.py escribe activacion.json antes que los productos, así que una descarga cortada
    deja productos sin carpeta, y relanzarla baja solo lo que falta."""
    indice = carpeta_ems / "activacion.json"
    if not indice.exists():
        return True
    activacion = json.loads(indice.read_text())
    return any(
        producto.get("downloadPath") and not (carpeta_ems / nombre_producto(aoi, producto)).is_dir()
        for aoi in activacion["aois"]
        for producto in aoi["products"]
    )


def exportar(activaciones, salida):
    faltan = [carpeta for carpeta in activaciones if falta_por_bajar(carpeta)]
    if faltan:
        raise SystemExit(
            f"No toco {salida}: falta bajar activaciones o productos, y exportar sin ellos borraría sus capas de la"
            " web. Bájalos desde la raíz del repo y vuelve a lanzarlo:\n"
            + "\n".join(comando_de_descarga(carpeta) for carpeta in faltan)
        )
    salida.mkdir(parents=True, exist_ok=True)
    anterior = salida / "index.json"
    viejos = {p["path"] for p in json.loads(anterior.read_text())["products"]} if anterior.exists() else set()
    indice = []
    for carpeta_ems in activaciones:
        activacion = json.loads((carpeta_ems / "activacion.json").read_text())
        codigo = activacion["code"]
        for aoi in activacion["aois"]:
            for producto in aoi["products"]:
                nombre = nombre_producto(aoi, producto)
                carpeta = carpeta_ems / nombre
                if not carpeta.is_dir():  # EMS no lo publicó: los demás, falta_por_bajar ya los ha exigido
                    print(f"{codigo} {nombre}: sin URL de descarga en EMS, se omite")
                    continue
                zona = shapely.union_all(leer_capa(carpeta, "areaOfInterestA"))
                features = exportar_producto(carpeta, *utm(zona.centroid.x, zona.centroid.y))
                if not features:
                    print(f"{codigo} {nombre}: sin delineación, se omite")
                    continue
                archivo = f"{codigo}_{nombre}.json"
                texto = json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":"))
                (salida / archivo).write_text(texto)
                fecha = producto["images"][0]["acquisitionTime"][:10]
                indice.append(
                    {
                        "id": f"{codigo}_{nombre}",
                        "aoi": aoi["name"],
                        "date": fecha,
                        "bbox": [round(c, DECIMALES) for c in zona.bounds],
                        "path": archivo,
                    }
                )
                clases = ", ".join(f["properties"]["kind"] for f in features)
                print(f"{codigo} {nombre} ({aoi['name']}, {fecha}): {len(texto) / 1e6:.2f} MB; {clases}")
    indice.sort(key=lambda p: (p["date"], p["id"]))
    texto = json.dumps({"note": NOTA, "products": indice}, ensure_ascii=False, indent=1)
    anterior.write_text(texto + "\n")
    for viejo in viejos - {p["path"] for p in indice}:
        (salida / viejo).unlink(missing_ok=True)
    total = sum((salida / p["path"]).stat().st_size for p in indice) + anterior.stat().st_size
    print(f"{len(indice)} productos en {salida}: {total / 1e6:.2f} MB en total")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(
        "activaciones",
        nargs="*",
        type=Path,
        default=[DATOS / f"ems-{codigo.lower()}" for codigo in ACTIVACIONES],
        help="carpetas que escribe descargar_ems.py; por defecto, las de ACTIVACIONES",
    )
    p.add_argument("--salida", type=Path, default=SALIDA, help="por defecto, frontend/public/ems")
    args = p.parse_args()
    exportar(args.activaciones, args.salida)


if __name__ == "__main__":
    main()
