"""Pruebas de scripts/descargar_ciudades.py: la caja con margen y la unión de los tramos (los doctests del script) y
la orden entera, sin red, contra dos instancias falsas de Overpass que sirven una respuesta grabada.

La orden corre sobre una copia del script en un directorio temporal: sus escenas y sus GeoJSON quedan allí, y no en
data/external/. La copia pide a las instancias falsas y no espera entre rondas de reintentos.

    uv run --no-project --with pytest pytest -q scripts/test_descargar_ciudades.py
"""

import doctest
import json
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import pytest

SCRIPT = Path(__file__).with_name("descargar_ciudades.py")
sys.path.insert(0, str(SCRIPT.parent))
import descargar_ciudades  # noqa: E402

# Grabado el 15 oct de 2026 de https://overpass-api.de/api/interpreter, en la huella de Ávila-Madrid (las vías con
# `out tags geom` y las relaciones con `out body geom`): dos vías cerradas, una relación con su exterior en dos tramos
# y un hueco, y otra con su exterior en dos tramos que van en sentidos contrarios. Tal cual las da Overpass, con sus
# etiquetas de más.
GRABADO = {
    "version": 0.6,
    "generator": "Overpass API 0.7.62.11 87bfad18",
    "osm3s": {
        "timestamp_osm_base": "2026-10-15T17:56:20Z",
        "copyright": "The data included in this document is from www.openstreetmap.org. The data is made available "
        "under ODbL.",
    },
    "elements": [
        {"type": "way", "id": 1311227838, "bounds": {"minlat": 40.425043, "minlon": -3.5244476, "maxlat": 40.4252665,
         "maxlon": -3.5237595}, "geometry": [{"lat": 40.4251352, "lon": -3.5244476}, {"lat": 40.4252665,
         "lon": -3.5238418}, {"lat": 40.425043, "lon": -3.5237595}, {"lat": 40.4251352, "lon": -3.5244476}],
         "tags": {"landuse": "residential", "name": "Pabellón de Calle de París"}},
        {"type": "way", "id": 23348969, "bounds": {"minlat": 40.4650916, "minlon": -3.5933593, "maxlat": 40.4657747,
         "maxlon": -3.5924641}, "geometry": [{"lat": 40.4655235, "lon": -3.5933593}, {"lat": 40.4657747,
         "lon": -3.5927981}, {"lat": 40.4653428, "lon": -3.5924641}, {"lat": 40.4650916, "lon": -3.5930253},
         {"lat": 40.4655235, "lon": -3.5933593}], "tags": {"building": "commercial", "landuse": "retail",
         "name": "Centro Comercial Bahía Center", "short_name": "C.C. Bahía Center"}},
        {"type": "relation", "id": 13659479, "bounds": {"minlat": 40.4684801, "minlon": -3.8786046,
         "maxlat": 40.4689639, "maxlon": -3.8777301}, "members": [
            {"type": "way", "ref": 1020187900, "role": "outer", "geometry": [{"lat": 40.4688372, "lon": -3.8780146},
             {"lat": 40.468919, "lon": -3.8782677}, {"lat": 40.4689639, "lon": -3.8784066},
             {"lat": 40.4686239, "lon": -3.8786046}]},
            {"type": "way", "ref": 1460191004, "role": "outer", "geometry": [{"lat": 40.4686239, "lon": -3.8786046},
             {"lat": 40.4685988, "lon": -3.8785386}, {"lat": 40.4685944, "lon": -3.8785266},
             {"lat": 40.4684918, "lon": -3.8782498}, {"lat": 40.4684801, "lon": -3.8782181},
             {"lat": 40.46871, "lon": -3.8777301}, {"lat": 40.4687983, "lon": -3.8777611},
             {"lat": 40.4688421, "lon": -3.8779378}, {"lat": 40.4688372, "lon": -3.8780146}]},
            {"type": "way", "ref": 687006552, "role": "inner", "geometry": [{"lat": 40.468899, "lon": -3.878261},
             {"lat": 40.4687609, "lon": -3.8783432}, {"lat": 40.4687244, "lon": -3.8782372},
             {"lat": 40.4686854, "lon": -3.8781237}, {"lat": 40.4688234, "lon": -3.8780416},
             {"lat": 40.468899, "lon": -3.878261}]}],
         "tags": {"landuse": "industrial", "mapillary": "983033343660661", "type": "multipolygon"}},
        {"type": "relation", "id": 1519754, "bounds": {"minlat": 40.372005, "minlon": -3.7261143, "maxlat": 40.3732993,
         "maxlon": -3.7250258}, "members": [
            {"type": "way", "ref": 28761928, "role": "outer", "geometry": [{"lat": 40.372005, "lon": -3.7261143},
             {"lat": 40.3732339, "lon": -3.7260815}, {"lat": 40.3732993, "lon": -3.7250988},
             {"lat": 40.3730362, "lon": -3.7250699}]},
            {"type": "way", "ref": 106594246, "role": "outer", "geometry": [{"lat": 40.372005, "lon": -3.7261143},
             {"lat": 40.3725931, "lon": -3.7250258}, {"lat": 40.3730362, "lon": -3.7250699}]}],
         "tags": {"amenity": "fuel", "brand": "Moeve", "landuse": "retail", "name": "Moeve", "type": "multipolygon"}},
        # Sintéticos, lo que a veces trae OSM: una vía sin cerrar (un error de mapeo: no es un área), una relación cuyo
        # exterior no cierra y una con un miembro que es otra relación (Overpass no da su geometría) y un exterior sin
        # papel, que en OSM cuenta como exterior.
        {"type": "way", "id": 1, "geometry": [{"lat": 40.5, "lon": -4.2}, {"lat": 40.501, "lon": -4.2},
         {"lat": 40.501, "lon": -4.199}], "tags": {"landuse": "residential"}},
        {"type": "relation", "id": 2, "members": [{"type": "way", "ref": 3, "role": "outer", "geometry": [
            {"lat": 40.5, "lon": -4.1}, {"lat": 40.501, "lon": -4.1}, {"lat": 40.501, "lon": -4.099}]}],
         "tags": {"landuse": "industrial", "type": "multipolygon"}},
        {"type": "relation", "id": 4, "members": [
            {"type": "way", "ref": 5, "role": "", "geometry": [{"lat": 40.6, "lon": -4.3}, {"lat": 40.601, "lon": -4.3},
             {"lat": 40.601, "lon": -4.299}, {"lat": 40.6, "lon": -4.299}, {"lat": 40.6, "lon": -4.3}]},
            {"type": "relation", "ref": 6, "role": "inner"}],
         "tags": {"landuse": "commercial", "type": "multipolygon"}},
    ],
}
# Lo que da Overpass cuando la consulta se le pasa de tiempo: un 200 con el error dentro y sin elementos
ERROR_DE_OVERPASS = {
    "version": 0.6,
    "generator": "Overpass API 0.7.62.11 87bfad18",
    "osm3s": GRABADO["osm3s"],
    "elements": [],
    "remark": 'runtime error: Query timed out in "query" at line 1 after 181 seconds.',
}


def test_doctests():
    resultado = doctest.testmod(descargar_ciudades)
    assert resultado.attempted > 0 and resultado.failed == 0


class Overpass:
    """Dos instancias falsas de Overpass, `/a` y `/b`, en un mismo servidor. Cada una da la respuesta grabada o,
    mientras le queden, los fallos de su lista en `fallos`: un código HTTP, o "remark" para un 200 con el error de
    Overpass dentro. Apunta cada petición: la instancia, la caja (oeste, sur, este, norte) de su primera sentencia, la
    consulta y el User-Agent."""

    def __init__(self):
        self.peticiones, self.fallos = [], {"a": [], "b": []}
        api = self

        class Peticion(BaseHTTPRequestHandler):
            def do_POST(self):
                instancia = self.path.split("/")[1]
                cuerpo = self.rfile.read(int(self.headers["Content-Length"])).decode()
                consulta = parse_qs(cuerpo)["data"][0]
                sur, oeste, norte, este = (float(v) for v in re.search(r"\(([-\d.]+,[-\d.]+,[-\d.]+,[-\d.]+)\)",
                                                                       consulta)[1].split(","))
                api.peticiones.append({"instancia": instancia, "caja": (oeste, sur, este, norte), "consulta": consulta,
                                       "agente": self.headers["User-Agent"]})
                if api.fallos[instancia]:
                    fallo = api.fallos[instancia].pop(0)
                    if fallo == "remark":
                        return self.responder(200, json.dumps(ERROR_DE_OVERPASS).encode())
                    return self.responder(fallo, b"<html><body>Gateway Timeout</body></html>")
                self.responder(200, json.dumps(GRABADO).encode())

            def responder(self, codigo, cuerpo):
                self.send_response(codigo)
                self.end_headers()
                self.wfile.write(cuerpo)

            def log_message(self, *args):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Peticion)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.servidor.server_port}"


@pytest.fixture
def overpass():
    servicio = Overpass()
    yield servicio
    servicio.servidor.shutdown()


SIERRA = [-4.95, 40.15, -4.05, 40.6]


@pytest.fixture
def lanzar(tmp_path, overpass):
    """La orden sobre la copia, con dos escenas de la Sierra Oeste (la misma caja) y una de Tres Cantos."""
    copia = tmp_path / "scripts" / "descargar_ciudades.py"
    copia.parent.mkdir()
    texto = SCRIPT.read_text()
    for viejo, nuevo in (
        ("INSTANCIAS = PUBLICAS", f'INSTANCIAS = ("{overpass.url}/a/api/interpreter", "{overpass.url}/b/api/interpreter")'),
        ("ESPERA_S = 10", "ESPERA_S = 0"),
    ):
        assert viejo in texto
        texto = texto.replace(viejo, nuevo)
    copia.write_text(texto)
    for zona, escena, caja in (
        ("sierra-oeste-2026", "2026-07-24_S2C", SIERRA),
        ("sierra-oeste-2026", "2026-07-16_S2A", SIERRA),
        ("tres-cantos-2025", "2025-08-13_S2B", [-3.82, 40.54, -3.52, 40.72]),
    ):
        carpeta = tmp_path / "data" / "external" / "sentinel2" / zona / escena
        carpeta.mkdir(parents=True)
        (carpeta / "metadatos.json").write_text(json.dumps({"bbox_wgs84": caja}))

    def orden(*args):
        return subprocess.run(["uv", "run", "-q", str(copia), *args], capture_output=True, text=True, timeout=120)

    return orden


def geojson(tmp_path, zona):
    return json.loads((tmp_path / "data" / "external" / "ciudades" / f"{zona}.geojson").read_text())


def mismo_anillo(anillo, esperado):
    """Si dos anillos cerrados son el mismo, empiecen donde empiecen y vayan en el sentido que vayan."""
    a, b = [tuple(p) for p in anillo[:-1]], [tuple(p) for p in esperado[:-1]]
    if anillo[0] != anillo[-1] or len(a) != len(b) or b[0] not in a:
        return False
    for vuelta in (a, a[::-1]):
        i = vuelta.index(b[0])
        if vuelta[i:] + vuelta[:i] == b:
            return True
    return False


def puntos(*lat_lon):
    """[lon, lat] de cada (lat, lon), como en GeoJSON."""
    return [[lon, lat] for lat, lon in lat_lon]


def test_baja_los_contornos_de_la_ciudad_de_cada_zona_con_la_cita_de_openstreetmap(overpass, lanzar, tmp_path):
    salida = lanzar()
    assert salida.returncode == 0, salida.stderr

    sierra = geojson(tmp_path, "sierra-oeste-2026")
    assert sierra["type"] == "FeatureCollection"
    assert sierra["name"] == "sierra-oeste-2026"
    # La caja de las escenas con 2 km de margen: 0,018° de latitud y 0,0237° de longitud a 40,6° N
    assert sierra["bbox"] == pytest.approx([-4.9737, 40.132, -4.0263, 40.618], abs=1e-4)
    # La caja va arriba, antes de los polígonos: el extra lee solo la cabecera de cada zona
    texto = (tmp_path / "data" / "external" / "ciudades" / "sierra-oeste-2026.geojson").read_text()
    assert texto.index('"bbox"') < 200
    primera = overpass.peticiones[0]
    assert primera["instancia"] == "a"
    assert primera["caja"] == pytest.approx(sierra["bbox"], abs=1e-6)
    assert {p["agente"] for p in overpass.peticiones} == {descargar_ciudades.AGENTE}
    # Las vías y las relaciones multipolígono de esas clases de `landuse`, y ninguna otra
    consulta = primera["consulta"]
    assert re.findall(r'"landuse"~"\^\(([^)]*)\)\$"', consulta) == ["residential|industrial|commercial|retail"] * 2
    assert re.search(r"\bway\[", consulta) and re.search(r'\brelation\["type"="multipolygon"\]', consulta)

    assert sierra["source"] == {
        "name": "OpenStreetMap: zonas residenciales, industriales y comerciales (Overpass API)",
        "url": "https://www.openstreetmap.org/copyright",
        "license": "ODbL 1.0",
        "attribution": "© colaboradores de OpenStreetMap",
        "landuse": ["residential", "industrial", "commercial", "retail"],
        "osm_base": "2026-10-15T17:56:20Z",
        "api": f"{overpass.url}/a/api/interpreter",
        "retrieved": sierra["source"]["retrieved"],
    }
    assert len(sierra["source"]["retrieved"]) == 10  # la fecha de la descarga, AAAA-MM-DD

    # Un polígono por vía cerrada y uno o más por relación, con su id de OSM, su `landuse` y su `name`. Lo que no
    # cierra, fuera.
    features = {f["id"]: f for f in sierra["features"]}
    assert list(features) == ["way/1311227838", "way/23348969", "relation/13659479", "relation/1519754",
                              "relation/4"]
    assert features["way/1311227838"] == {
        "type": "Feature",
        "id": "way/1311227838",
        "geometry": {"type": "Polygon", "coordinates": [puntos(
            (40.4251352, -3.5244476), (40.4252665, -3.5238418), (40.425043, -3.5237595), (40.4251352, -3.5244476))]},
        "properties": {"landuse": "residential", "name": "Pabellón de Calle de París"},
    }
    assert features["way/23348969"]["properties"] == {"landuse": "retail", "name": "Centro Comercial Bahía Center"}

    # Una relación: sus tramos, unidos por los extremos en un anillo, y su hueco dentro.
    industrial = features["relation/13659479"]
    assert industrial["properties"] == {"landuse": "industrial", "name": None}
    assert industrial["geometry"]["type"] == "MultiPolygon"
    [[exterior, hueco]] = industrial["geometry"]["coordinates"]
    assert mismo_anillo(exterior, puntos(
        (40.4688372, -3.8780146), (40.468919, -3.8782677), (40.4689639, -3.8784066), (40.4686239, -3.8786046),
        (40.4685988, -3.8785386), (40.4685944, -3.8785266), (40.4684918, -3.8782498), (40.4684801, -3.8782181),
        (40.46871, -3.8777301), (40.4687983, -3.8777611), (40.4688421, -3.8779378), (40.4688372, -3.8780146)))
    assert mismo_anillo(hueco, puntos(
        (40.468899, -3.878261), (40.4687609, -3.8783432), (40.4687244, -3.8782372), (40.4686854, -3.8781237),
        (40.4688234, -3.8780416), (40.468899, -3.878261)))
    # Dos tramos que van en sentidos contrarios también cierran.
    [[gasolinera]] = features["relation/1519754"]["geometry"]["coordinates"]
    assert mismo_anillo(gasolinera, puntos(
        (40.372005, -3.7261143), (40.3732339, -3.7260815), (40.3732993, -3.7250988), (40.3730362, -3.7250699),
        (40.3725931, -3.7250258), (40.372005, -3.7261143)))
    # Un exterior sin papel cuenta como exterior, y el miembro que es otra relación no se mira.
    assert features["relation/4"]["geometry"]["coordinates"] == [[puntos(
        (40.6, -4.3), (40.601, -4.3), (40.601, -4.299), (40.6, -4.299), (40.6, -4.3))]]

    assert geojson(tmp_path, "tres-cantos-2025")["bbox"] == pytest.approx([-3.8437, 40.522, -3.4963, 40.738], abs=1e-4)
    # Lo que entra, lo que no cierra y la fecha de los datos de OSM, a la vista: un espejo de Overpass puede servirlos
    # de hace meses
    assert "sierra-oeste-2026: 5 polígonos (2 sin cerrar, fuera), datos de OSM del 2026-10-15" in salida.stdout


def test_tras_un_fallo_lo_pide_a_la_otra_instancia_y_luego_vuelve_a_empezar(overpass, lanzar, tmp_path):
    # La primera ronda falla en las dos (502); en la segunda, la primera da un 200 con el error de Overpass dentro,
    # que tampoco vale, y la otra responde
    overpass.fallos = {"a": [502, "remark"], "b": [502]}
    salida = lanzar("--bbox", "-6.8413", "37.3996", "-6.479", "37.5774", "--zona", "niebla-huelva")
    assert salida.returncode == 0, salida.stderr
    assert [p["instancia"] for p in overpass.peticiones] == ["a", "b", "a", "b"]
    niebla = geojson(tmp_path, "niebla-huelva")
    assert len(niebla["features"]) == 5
    assert niebla["source"]["api"] == f"{overpass.url}/b/api/interpreter"


def test_una_zona_ya_descargada_no_se_vuelve_a_pedir(overpass, lanzar, tmp_path):
    assert lanzar().returncode == 0
    overpass.peticiones.clear()

    otra = lanzar()
    assert otra.returncode == 0, otra.stderr
    assert overpass.peticiones == []
    assert "sierra-oeste-2026: ya descargado" in otra.stdout

    nueva = lanzar("--bbox", "-1.0", "38.0", "-0.9", "38.1", "--zona", "otro-incendio")
    assert nueva.returncode == 0, nueva.stderr
    assert len(overpass.peticiones) == 1  # solo la caja nueva
    assert geojson(tmp_path, "otro-incendio")["bbox"] == pytest.approx([-1.0228, 37.982, -0.8772, 38.118], abs=1e-4)
    assert "sierra-oeste-2026" not in nueva.stdout


def test_bbox_sin_zona_dice_como_se_usa(lanzar):
    salida = lanzar("--bbox", "-1.0", "38.0", "-0.9", "38.1")
    assert salida.returncode == 2
    assert "--zona" in salida.stderr


def test_con_overpass_caido_sale_con_un_mensaje_y_no_deja_ningun_geojson(overpass, lanzar, tmp_path):
    overpass.fallos = {"a": [502] * 10, "b": [504] * 10}
    salida = lanzar()
    assert salida.returncode == 1
    assert "Overpass no responde" in salida.stderr
    assert "504" in salida.stderr  # el último error, para saber qué pasó
    assert "Traceback" not in salida.stderr
    assert len(overpass.peticiones) == 2 * descargar_ciudades.RONDAS
    assert not list((tmp_path / "data" / "external").glob("ciudades/*"))


def test_una_consulta_que_overpass_rechaza_no_se_reintenta(overpass, lanzar, tmp_path):
    overpass.fallos = {"a": [400], "b": []}
    salida = lanzar("--bbox", "-6.8413", "37.3996", "-6.479", "37.5774", "--zona", "niebla-huelva")
    assert salida.returncode == 1
    assert "Overpass rechaza la consulta" in salida.stderr
    assert "400" in salida.stderr
    assert "Traceback" not in salida.stderr
    assert len(overpass.peticiones) == 1  # un 400 no se arregla pidiéndolo otra vez ni a otra instancia
    assert not list((tmp_path / "data" / "external").glob("ciudades/*"))
