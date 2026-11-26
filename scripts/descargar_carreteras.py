# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Descarga las carreteras de OpenStreetMap de una zona (una línea por vía de OSM, con su clase, su `ref`, su `name` y
su id) a data/external/carreteras/<zona>.geojson: los datos de las carreteras afectadas sin conexión.

Fuente: OpenStreetMap, por la Overpass API (https://wiki.openstreetmap.org/wiki/Overpass_API), pública y sin cuenta.
© colaboradores de OpenStreetMap, con licencia ODbL 1.0 (https://www.openstreetmap.org/copyright).

Uso (desde la raíz del repo):
    uv run scripts/descargar_carreteras.py                                     # las zonas de data/external/sentinel2/
    uv run scripts/descargar_carreteras.py --bbox -6.84 37.40 -6.48 37.58 --zona otra  # otra caja: oeste sur este norte
    uv run --no-project --with pytest pytest -q scripts/test_descargar_carreteras.py  # sus pruebas

Por defecto, cada zona es una carpeta de data/external/sentinel2/ y su caja, la que cubre los `bbox_wgs84` de sus
escenas. Con --bbox, la caja es la del incendio. A la caja se le suman 2 km por cada lado: una carretera a 1 km del
fuego activo cuenta como «junto al fuego activo» aunque quede fuera de la caja (`wildfire.roads`). Una zona cuyo
GeoJSON ya cubre la caja no se vuelve a pedir. Necesita red una vez; después, nada.

Entran las carreteras de `motorway` a `tertiary`, con sus enlaces (`_link`), y las `unclassified`: las de tráfico
abierto. Las pistas (`track`) y las calles (`residential`, `service`) no.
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
SALIDA = DATOS / "carreteras"
PUBLICAS = (  # dos instancias públicas de Overpass: si una está saturada, se pide a la otra
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
INSTANCIAS = PUBLICAS  # a las que se piden las carreteras: las pruebas las cambian por unas falsas
ESPERA_S = 10  # la espera tras una ronda fallida por todas las instancias; se dobla en cada ronda
RONDAS = 6  # rondas por todas las instancias antes de rendirse: con las esperas, unos 5 min
AGENTE = "indra-challenge/1.0 (equipo del III Malackathon, ETSII UMA)"
CLASES = ("motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary",
          "secondary_link", "tertiary", "tertiary_link", "unclassified")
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
    """La consulta de Overpass: las vías de esas clases en la caja, con sus etiquetas y su geometría. La caja de
    Overpass va en otro orden: sur, oeste, norte, este."""
    oeste, sur, este, norte = caja
    return (f'[out:json][timeout:180];\nway["highway"~"^({"|".join(CLASES)})$"]'
            f"({sur:.6f},{oeste:.6f},{norte:.6f},{este:.6f});\nout tags geom;")


def pedir(url, texto):
    peticion = Request(url, data=urlencode({"data": texto}).encode(), headers={"User-Agent": AGENTE})
    with urlopen(peticion, timeout=240) as respuesta:
        return json.loads(respuesta.read())


class Rechazada(Exception):
    """Overpass rechaza la consulta (un 4xx que no es 408 ni 429): pedirla otra vez no la arregla."""


def carreteras(caja):
    """La respuesta de Overpass con las vías de la caja y la instancia que la dio. Pide a cada instancia por turno;
    tras una ronda en la que fallan todas, espera ESPERA_S (el doble tras la siguiente) y vuelve a empezar, hasta
    RONDAS veces. Un 200 con un aviso de Overpass dentro (`remark`, p. ej., la consulta se pasó de tiempo) también
    es un fallo: sus vías pueden estar incompletas. Una consulta rechazada no se reintenta."""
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


def geojson(zona, caja, respuesta, api):
    """El GeoJSON de la zona: una línea por vía, con la cita de la fuente arriba."""
    features = [
        {
            "type": "Feature",
            "id": via["id"],
            "geometry": {"type": "LineString", "coordinates": [[p["lon"], p["lat"]] for p in via["geometry"]]},
            "properties": {"highway": via["tags"]["highway"], "ref": via["tags"].get("ref"),
                           "name": via["tags"].get("name")},
        }
        for via in respuesta["elements"]
    ]
    return {
        "type": "FeatureCollection",
        "name": zona,
        "bbox": [round(v, 6) for v in caja],
        "source": {
            "name": "OpenStreetMap: carreteras (Overpass API)",
            "url": "https://www.openstreetmap.org/copyright",
            "license": "ODbL 1.0",
            "attribution": "© colaboradores de OpenStreetMap",
            "highway": list(CLASES),
            "osm_base": respuesta["osm3s"]["timestamp_osm_base"],
            "api": api,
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
                   help="caja en grados WGS84, la del incendio: el script le suma el margen")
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
            datos = geojson(zona, caja, *carreteras(caja))
        except Rechazada as error:
            sys.exit(f"Overpass rechaza la consulta ({error}): revisa la caja y las clases del script.")
        except Exception as error:  # todas las instancias fallan, o la respuesta no se entiende
            sys.exit(f"Overpass no responde o ha cambiado su respuesta ({error}). Vuelve a intentarlo más tarde.")
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_suffix(".tmp")
        temporal.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")))
        temporal.replace(ruta)  # de golpe: un corte no deja un GeoJSON a medias
        print(f"{zona}: {len(datos['features'])} vías, datos de OSM del {datos['source']['osm_base'][:10]}, "
              f"{ruta.stat().st_size / 1e3:.0f} kB en {ruta} ({time.monotonic() - inicio:.1f} s)")


if __name__ == "__main__":
    main()
