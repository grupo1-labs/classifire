# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Descarga los contornos de la ciudad de OpenStreetMap de una zona (sus zonas residenciales, industriales y
comerciales, con su `landuse`, su `name` y su id de OSM) a data/external/ciudades/<zona>.geojson: la capa de contexto
«ciudad» sin conexión.

Fuente: OpenStreetMap, por la Overpass API (https://wiki.openstreetmap.org/wiki/Overpass_API), pública y sin cuenta.
© colaboradores de OpenStreetMap, con licencia ODbL 1.0 (https://www.openstreetmap.org/copyright).

Uso (desde la raíz del repo):
    uv run scripts/descargar_ciudades.py                                     # las zonas de data/external/sentinel2/
    uv run scripts/descargar_ciudades.py --bbox -6.84 37.40 -6.48 37.58 --zona otra  # otra caja: oeste sur este norte
    uv run --no-project --with pytest pytest -q scripts/test_descargar_ciudades.py  # sus pruebas

Por defecto, cada zona es una carpeta de data/external/sentinel2/ y su caja, la que cubre los `bbox_wgs84` de sus
escenas. Con --bbox, la caja es la de la imagen: la que da el extra `urban` cuando le falta su zona. A la caja se le
suman 2 km por cada lado: la imagen de una escena sobresale de su caja hasta ~1,3 km, y la que sitúa el registro se
mueve unos metros de una vez a otra. Una zona cuyo GeoJSON ya cubre la caja no se vuelve a pedir. Necesita red una vez;
después, nada.

Entran `landuse=residential`, `industrial`, `commercial` y `retail`: las vías cerradas (un Polygon cada una) y las
relaciones `multipolygon` (un MultiPolygon). Una relación se arma uniendo sus vías por los extremos: sus exteriores
(`outer`, o sin papel) y sus huecos (`inner`), cada hueco en el exterior más pequeño que lo contiene. Un elemento que
no cierra ningún anillo (un error de mapeo) se deja fuera y se cuenta. De una relación que sí cierra alguno, se dejan
fuera sin contarlos el tramo que no cierra y el hueco que no cae en ningún exterior.
"""

import argparse
import json
import math
import sys
import time
from datetime import date
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DATOS = Path(__file__).resolve().parents[1] / "data" / "external"
ESCENAS = DATOS / "sentinel2"
SALIDA = DATOS / "ciudades"
PUBLICAS = (  # dos instancias públicas de Overpass: si una está saturada, se pide a la otra
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
INSTANCIAS = PUBLICAS  # a las que se piden los contornos: las pruebas las cambian por unas falsas
ESPERA_S = 10  # la espera tras una ronda fallida por todas las instancias; se dobla en cada ronda
RONDAS = 6  # rondas por todas las instancias antes de rendirse: con las esperas, unos 5 min
AGENTE = "indra-challenge/1.0 (equipo del III Malackathon, ETSII UMA)"
CLASES = ("residential", "industrial", "commercial", "retail")
MARGEN_KM = 2
KM_POR_GRADO = 111.32  # de latitud, y de longitud en el ecuador


def caja_con_margen(caja, km=MARGEN_KM):
    """La caja (oeste, sur, este, norte) con `km` más por cada lado. En longitud, el grado se mide en el paralelo más
    alejado del ecuador, donde es más corto: así el margen nunca baja de `km`.

    >>> [round(v, 4) for v in caja_con_margen((-4.95, 40.15, -4.05, 40.6))]  # la Sierra Oeste
    [-4.9737, 40.132, -4.0263, 40.618]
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


def consulta(caja):
    """La consulta de Overpass: las vías y las relaciones multipolígono de esas clases en la caja. Las vías, con sus
    etiquetas y su geometría; las relaciones, además con sus miembros, cada uno con la suya. La caja de Overpass va en
    otro orden: sur, oeste, norte, este."""
    oeste, sur, este, norte = caja
    filtro = f'["landuse"~"^({"|".join(CLASES)})$"]({sur:.6f},{oeste:.6f},{norte:.6f},{este:.6f})'
    return (f"[out:json][timeout:180];\nway{filtro};\nout tags geom;\n"
            f'relation["type"="multipolygon"]{filtro};\nout body geom;')


def pedir(url, texto):
    peticion = Request(url, data=urlencode({"data": texto}).encode(), headers={"User-Agent": AGENTE})
    with urlopen(peticion, timeout=240) as respuesta:
        return json.loads(respuesta.read())


class Rechazada(Exception):
    """Overpass rechaza la consulta (un 4xx que no es 408 ni 429): pedirla otra vez no la arregla."""


def contornos(caja):
    """La respuesta de Overpass con las zonas de la caja y la instancia que la dio. Pide a cada instancia por turno;
    tras una ronda en la que fallan todas, espera ESPERA_S (el doble tras la siguiente) y vuelve a empezar, hasta
    RONDAS veces. Un 200 con un aviso de Overpass dentro (`remark`, p. ej., la consulta se pasó de tiempo) también
    es un fallo: sus elementos pueden estar incompletos. Una consulta rechazada no se reintenta."""
    errores = []
    for ronda in range(RONDAS):
        if ronda:
            time.sleep(ESPERA_S * 2 ** (ronda - 1))
        for api in INSTANCIAS:
            try:
                respuesta = pedir(api, consulta(caja))
                if "remark" in respuesta:
                    raise RuntimeError(respuesta["remark"])
                return respuesta, api
            except HTTPError as error:
                if 400 <= error.code < 500 and error.code not in (408, 429):
                    raise Rechazada(f"{api}: {error}") from error
                errores.append(f"{api}: {error}")
            except Exception as error:  # red, una respuesta que no es JSON o un aviso de Overpass
                errores.append(f"{api}: {error}")
    raise RuntimeError("; ".join(errores[-len(INSTANCIAS):]))


def anillos(tramos):
    """Une los tramos (listas de puntos) por sus extremos en anillos cerrados, en el orden en que llegan; un tramo
    puede ir en cualquier sentido. Lo que no llega a cerrar se deja fuera.

    >>> anillos([[(0, 0), (1, 0), (1, 1)], [(0, 0), (0, 1), (1, 1)]])  # dos tramos en sentidos contrarios
    [[(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]]
    >>> anillos([[(0, 0), (1, 0)], [(5, 5), (6, 5), (6, 6), (5, 5)]])  # uno que no cierra y otro ya cerrado
    [[(5, 5), (6, 5), (6, 6), (5, 5)]]
    """
    pendientes = [list(tramo) for tramo in tramos if len(tramo) >= 2]
    cerrados = []
    while pendientes:
        anillo = pendientes.pop(0)
        while anillo[0] != anillo[-1]:
            for i, tramo in enumerate(pendientes):
                if tramo[0] == anillo[-1]:
                    anillo += tramo[1:]
                elif tramo[-1] == anillo[-1]:
                    anillo += tramo[-2::-1]
                else:
                    continue
                del pendientes[i]
                break
            else:
                break  # ningún tramo sigue a este: no cierra
        if anillo[0] == anillo[-1] and len(anillo) >= 4:
            cerrados.append(anillo)
    return cerrados


def dentro(punto, anillo):
    """Si el punto cae dentro del anillo cerrado, por la regla par-impar.

    >>> cuadrado = [(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)]
    >>> dentro((1, 1), cuadrado), dentro((3, 1), cuadrado)
    (True, False)
    """
    x, y = punto
    cruces = False
    for (x1, y1), (x2, y2) in zip(anillo, anillo[1:]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            cruces = not cruces
    return cruces


def area(anillo):
    """El área del anillo en grados², sin signo (Gauss): para comparar anillos vecinos."""
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(anillo, anillo[1:]))) / 2


def poligonos(elemento):
    """Los polígonos de un elemento de Overpass (cada uno, su exterior y sus huecos): el de una vía cerrada o los que
    arman los miembros de una relación. [] si no cierra."""
    if elemento["type"] == "way":
        anillo = [(p["lon"], p["lat"]) for p in elemento["geometry"]]
        return [[anillo]] if len(anillo) >= 4 and anillo[0] == anillo[-1] else []
    tramos = {"outer": [], "inner": []}
    for miembro in elemento.get("members", []):
        if miembro["type"] == "way" and miembro.get("geometry"):  # otra relación no trae su geometría
            tramos["inner" if miembro.get("role") == "inner" else "outer"].append(
                [(p["lon"], p["lat"]) for p in miembro["geometry"]])
    partes = [[exterior] for exterior in anillos(tramos["outer"])]
    for hueco in anillos(tramos["inner"]):
        suyas = [parte for parte in partes if any(dentro(punto, parte[0]) for punto in hueco)]
        if suyas:
            min(suyas, key=lambda parte: area(parte[0])).append(hueco)
    return partes


def geojson(zona, caja, respuesta, api):
    """El GeoJSON de la zona, con la caja y la cita de la fuente arriba, y cuántos elementos no cierran ningún anillo:
    esos se dejan fuera."""
    features, fuera = [], 0
    for elemento in respuesta["elements"]:
        partes = poligonos(elemento)
        if not partes:
            fuera += 1
            continue
        coordenadas = [[[list(p) for p in anillo] for anillo in parte] for parte in partes]
        features.append({
            "type": "Feature",
            "id": f"{elemento['type']}/{elemento['id']}",
            "geometry": ({"type": "Polygon", "coordinates": coordenadas[0]} if elemento["type"] == "way"
                         else {"type": "MultiPolygon", "coordinates": coordenadas}),
            "properties": {"landuse": elemento["tags"]["landuse"], "name": elemento["tags"].get("name")},
        })
    datos = {
        "type": "FeatureCollection",
        "name": zona,
        "bbox": [round(v, 6) for v in caja],
        "source": {
            "name": "OpenStreetMap: zonas residenciales, industriales y comerciales (Overpass API)",
            "url": "https://www.openstreetmap.org/copyright",
            "license": "ODbL 1.0",
            "attribution": "© colaboradores de OpenStreetMap",
            "landuse": list(CLASES),
            "osm_base": respuesta["osm3s"]["timestamp_osm_base"],
            "api": api,
            "retrieved": date.today().isoformat(),
        },
        "features": features,
    }
    return datos, fuera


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
    zonas = {args.zona: tuple(args.bbox)} if args.bbox else zonas_de_las_escenas()

    for zona, caja in sorted(zonas.items()):
        caja, ruta, inicio = caja_con_margen(caja), SALIDA / f"{zona}.geojson", time.monotonic()
        if cubre(ruta, caja):
            print(f"{zona}: ya descargado ({ruta})")
            continue
        try:
            datos, fuera = geojson(zona, caja, *contornos(caja))
        except Rechazada as error:
            sys.exit(f"Overpass rechaza la consulta ({error}): revisa la caja y las clases del script.")
        except Exception as error:  # todas las instancias fallan, o la respuesta no se entiende
            sys.exit(f"Overpass no responde o ha cambiado su respuesta ({error}). Vuelve a intentarlo más tarde.")
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_suffix(".tmp")
        temporal.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")))
        temporal.replace(ruta)  # de golpe: un corte no deja un GeoJSON a medias
        poligonos_bajados = sum(len(f["geometry"]["coordinates"]) if f["geometry"]["type"] == "MultiPolygon" else 1
                                for f in datos["features"])
        print(f"{zona}: {poligonos_bajados} polígonos ({fuera} sin cerrar, fuera), datos de OSM del "
              f"{datos['source']['osm_base'][:10]}, {ruta.stat().st_size / 1e3:.0f} kB en {ruta} "
              f"({time.monotonic() - inicio:.1f} s)")


if __name__ == "__main__":
    main()
