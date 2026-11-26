# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Descarga los núcleos de población de una zona (nombre, punto, habitantes con su año y la fuente) a
data/external/nucleos/<zona>.geojson: los datos de «qué hay cerca» sin conexión.

Fuente: IGN, «IGR Poblaciones», colección `nuc` de su API Features (https://api-features.ign.es/collections/nuc),
pública y sin cuenta, CC BY 4.0. Son las poblaciones que el INE identifica como núcleo, con su punto representativo
y sus habitantes; el año de los habitantes es el del Nomenclátor del INE que cita el metadato del conjunto
(https://www.idee.es/csw-inspire-idee/srv/spa/catalog.search#/metadata/spaign_IGR_Poblaciones), que el script lee.

Uso (desde la raíz del repo):
    uv run scripts/descargar_nucleos.py                                     # las zonas de data/external/sentinel2/
    uv run scripts/descargar_nucleos.py --bbox -4.95 40.15 -4.05 40.6 --zona otra  # otra caja: oeste sur este norte
    uv run --no-project --with pytest pytest -q scripts/test_descargar_nucleos.py  # sus pruebas

Por defecto, cada zona es una carpeta de data/external/sentinel2/ y su caja, la que cubre los `bbox_wgs84` de sus
escenas. A la caja se le suman 10 km por cada lado: un núcleo a menos de 10 km del frente activo puede quedar fuera
de la imagen. Una zona cuyo GeoJSON ya cubre la caja no se vuelve a pedir. Necesita red una vez; después, nada.
"""

import argparse
import json
import math
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DATOS = Path(__file__).resolve().parents[1] / "data" / "external"
ESCENAS = DATOS / "sentinel2"
SALIDA = DATOS / "nucleos"
FUENTE = "https://api-features.ign.es/collections/nuc"  # la que se cita en el GeoJSON
COLECCION = FUENTE  # a la que se piden los núcleos: las pruebas la cambian por un servicio falso
METADATO = (
    "https://www.idee.es/csw-inspire-idee/srv/spa/csw?SERVICE=CSW&VERSION=2.0.2&REQUEST=GetRecordById"
    "&outputSchema=http://www.isotc211.org/2005/gmd&ElementSetName=full&ID=spaign_IGR_Poblaciones"
)
AGENTE = "indra-challenge/1.0 (equipo del III Malackathon, ETSII UMA)"
POR_PAGINA = 1000  # núcleos por petición, si el servidor no da menos: la Sierra Oeste con su margen tiene ~430
MARGEN_KM = 10
KM_POR_GRADO = 111.32  # de latitud, y de longitud en el ecuador


def caja_con_margen(caja, km=MARGEN_KM):
    """La caja (oeste, sur, este, norte) con `km` más por cada lado. En longitud, el grado se mide en el paralelo más
    alejado del ecuador, donde es más corto: así el margen nunca baja de `km`.

    >>> [round(v, 4) for v in caja_con_margen((-4.95, 40.15, -4.05, 40.6))]  # la Sierra Oeste
    [-5.0683, 40.0602, -3.9317, 40.6898]
    >>> [round(v, 4) for v in caja_con_margen((0, -1, 1, 1), 111.32)]  # en el ecuador, un grado son 111,32 km
    [-1.0002, -2.0, 2.0002, 2.0]
    """
    oeste, sur, este, norte = caja
    dlat = km / KM_POR_GRADO
    dlon = km / (KM_POR_GRADO * math.cos(math.radians(max(abs(sur), abs(norte)))))
    return oeste - dlon, sur - dlat, este + dlon, norte + dlat


def zonas_de_las_escenas():
    """Cada carpeta de data/external/sentinel2/ con la caja que cubre las de sus escenas."""
    cajas = {}
    for meta in ESCENAS.glob("*/*/metadatos.json"):
        caja = json.loads(meta.read_text())["bbox_wgs84"]
        cajas.setdefault(meta.parent.parent.name, []).append(caja)
    if not cajas:
        raise SystemExit(f"No hay escenas en {ESCENAS}: bájalas antes (docs/preparacion.md §4) o usa --bbox y --zona.")
    return {zona: tuple(f(v) for f, v in zip((min, min, max, max), zip(*lista))) for zona, lista in cajas.items()}


def pedir(url):
    with urlopen(Request(url, headers={"User-Agent": AGENTE}), timeout=120) as respuesta:
        return respuesta.read()


def anio_de_la_poblacion():
    """El año del Nomenclátor del INE del que salen los habitantes, según el metadato del IGN."""
    encontrado = re.search(r"Nomenclátor INE de (\d{4})", pedir(METADATO).decode())
    if not encontrado:
        raise RuntimeError("el metadato del IGN ya no dice de qué Nomenclátor del INE salen los habitantes")
    return int(encontrado[1])


def nucleos(caja):
    """Los núcleos de la caja, tal cual los da el API Features, sin su polígono. Pide por páginas hasta tener los
    `numberMatched`: el enlace `next` de pygeoapi está incluso en la última, y el servidor puede dar páginas más
    cortas que `limit`."""
    todos = []
    while True:
        consulta = {"f": "json", "skipGeometry": "true", "bbox": ",".join(f"{v:.6f}" for v in caja),
                    "limit": POR_PAGINA, "offset": len(todos)}
        respuesta = json.loads(pedir(f"{COLECCION}/items?{urlencode(consulta)}"))
        todos += respuesta["features"]
        if len(todos) >= respuesta["numberMatched"]:
            return todos
        if not respuesta["features"]:
            raise RuntimeError(f"el IGN da {len(todos)} de los {respuesta['numberMatched']} núcleos de la caja")


def geojson(zona, caja, crudos, anio):
    """El GeoJSON de la zona: un punto por núcleo, con la cita de la fuente arriba y, en corto, en cada núcleo."""
    corta = f"IGN · INE {anio}"
    features = [
        {
            "type": "Feature",
            "id": p["codine"],
            "geometry": {"type": "Point", "coordinates": [p["longitud"], p["latitud"]]},
            "properties": {"name": p["nombre"], "kind": p["tipo"], "population": p["habitantes"],
                           "population_year": anio, "ine_code": p["codine"], "source": corta},
        }
        for p in (crudo["properties"] for crudo in crudos)  # p: las propiedades de un núcleo del IGN
    ]
    return {
        "type": "FeatureCollection",
        "name": zona,
        "bbox": [round(v, 6) for v in caja],
        "source": {
            "name": "IGN, IGR Poblaciones: núcleos de población (API Features, colección nuc)",
            "url": FUENTE,
            "license": "CC BY 4.0",
            "attribution": "© Instituto Geográfico Nacional (IGR Poblaciones, CC BY 4.0); habitantes del INE",
            "population": f"Nomenclátor del INE de {anio}",
            "retrieved": date.today().isoformat(),
        },
        "features": features,
    }


def cubre(ruta, caja):
    """Si el GeoJSON ya bajado cubre la caja pedida. Uno que no se puede leer no cubre nada: se vuelve a bajar."""
    try:
        oeste, sur, este, norte = json.loads(ruta.read_text())["bbox"]
    except (OSError, ValueError, KeyError):
        return False
    return oeste <= caja[0] + 1e-6 and sur <= caja[1] + 1e-6 and este >= caja[2] - 1e-6 and norte >= caja[3] - 1e-6


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bbox", nargs=4, type=float, metavar=("OESTE", "SUR", "ESTE", "NORTE"),
                   help="caja en grados WGS84, la de la imagen: el script le suma el margen")
    p.add_argument("--zona", help="nombre de la zona con --bbox: el del archivo de salida")
    args = p.parse_args()
    if bool(args.bbox) != bool(args.zona):
        p.error("--bbox y --zona van juntos")
    if args.bbox:
        zonas = {args.zona: tuple(args.bbox)}
    else:
        zonas = zonas_de_las_escenas()

    anio = None
    for zona, caja in sorted(zonas.items()):
        caja, ruta, inicio = caja_con_margen(caja), SALIDA / f"{zona}.geojson", time.monotonic()
        if cubre(ruta, caja):
            print(f"{zona}: ya descargado ({ruta})")
            continue
        try:
            anio = anio or anio_de_la_poblacion()
            datos = geojson(zona, caja, nucleos(caja), anio)
        except Exception as error:  # red, HTTP o una respuesta que no se entiende
            sys.exit(f"El IGN no responde o ha cambiado su respuesta ({error}). Vuelve a intentarlo más tarde.")
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_suffix(".tmp")
        temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=1))
        temporal.replace(ruta)  # de golpe: un corte no deja un GeoJSON a medias
        print(f"{zona}: {len(datos['features'])} núcleos, {ruta.stat().st_size / 1e3:.0f} kB en {ruta} "
              f"({time.monotonic() - inicio:.1f} s)")


if __name__ == "__main__":
    main()
