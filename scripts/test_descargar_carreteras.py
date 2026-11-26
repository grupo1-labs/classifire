"""Pruebas de scripts/descargar_carreteras.py: la caja con margen (los doctests del script) y la orden entera, sin
red, contra dos instancias falsas de Overpass que sirven una respuesta grabada.

La orden corre sobre una copia del script en un directorio temporal: sus escenas y sus GeoJSON quedan allí, y no en
data/external/. La copia pide a las instancias falsas y no espera entre rondas de reintentos.

    uv run --no-project --with pytest pytest -q scripts/test_descargar_carreteras.py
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

SCRIPT = Path(__file__).with_name("descargar_carreteras.py")
sys.path.insert(0, str(SCRIPT.parent))
import descargar_carreteras  # noqa: E402

# Grabado el 15 oct de 2026 de https://overpass.private.coffee/api/interpreter (`out geom tags`), en la Sierra Oeste:
# cuatro vías tal cual las da Overpass. Una con `ref` (A-5), una con `ref` y `name` (M-501), una solo con `name` y un
# enlace sin ninguno de los dos.
GRABADO = {
    "version": 0.6,
    "generator": "Overpass API 0.7.62.11 87bfad18",
    "osm3s": {
        "timestamp_osm_base": "2026-06-01T08:52:28Z",
        "copyright": "The data included in this document is from www.openstreetmap.org. The data is made available "
        "under ODbL.",
    },
    "elements": [
        {"type": "way", "id": 51221234, "bounds": {"minlat": 40.206817, "minlon": -4.101665, "maxlat": 40.2070461,
         "maxlon": -4.1015569}, "geometry": [{"lat": 40.206817, "lon": -4.101665}, {"lat": 40.2070461,
         "lon": -4.1015569}], "tags": {"bridge": "yes", "hazmat": "designated", "highway": "motorway",
         "int_ref": "E 90", "lanes": "2", "layer": "1", "lit": "no", "maxspeed": "120", "name": "Autovía del Suroeste",
         "oneway": "yes", "operator": "Administración central", "ref": "A-5", "source": "survey",
         "surface": "asphalt"}},
        {"type": "way", "id": 29973604, "bounds": {"minlat": 40.366001, "minlon": -4.3121946, "maxlat": 40.366297,
         "maxlon": -4.311647}, "geometry": [{"lat": 40.366001, "lon": -4.3121946}, {"lat": 40.366297,
         "lon": -4.311647}], "tags": {"highway": "primary", "lanes": "1", "maxspeed": "70", "motorroad": "no",
         "name": "Carretera de los Pantanos", "ref": "M-501", "wikidata": "Q3272385", "wikipedia": "es:M-501"}},
        {"type": "way", "id": 24640482, "bounds": {"minlat": 40.5981539, "minlon": -4.3384344, "maxlat": 40.5984867,
         "maxlon": -4.3378879}, "geometry": [{"lat": 40.5981539, "lon": -4.3384344}, {"lat": 40.5982434,
         "lon": -4.3382931}, {"lat": 40.5984867, "lon": -4.3378879}], "tags": {"highway": "tertiary", "lanes": "2",
         "name": "Paseo de las Damas", "oneway": "yes", "turn:lanes": "merge_to_right|through"}},
        {"type": "way", "id": 46759583, "bounds": {"minlat": 40.594163, "minlon": -4.4956629, "maxlat": 40.5942036,
         "maxlon": -4.4954688}, "geometry": [{"lat": 40.5942036, "lon": -4.4956629}, {"lat": 40.594163,
         "lon": -4.4954688}], "tags": {"highway": "primary_link", "lanes": "1", "oneway": "yes",
         "surface": "asphalt"}},
    ],
}
# Lo que da Overpass cuando la consulta se le pasa de tiempo: un 200 con el error dentro y sin vías
ERROR_DE_OVERPASS = {
    "version": 0.6,
    "generator": "Overpass API 0.7.62.11 87bfad18",
    "osm3s": GRABADO["osm3s"],
    "elements": [],
    "remark": 'runtime error: Query timed out in "query" at line 1 after 181 seconds.',
}


def test_caja_con_margen():
    resultado = doctest.testmod(descargar_carreteras)
    assert resultado.attempted > 0 and resultado.failed == 0


class Overpass:
    """Dos instancias falsas de Overpass, `/a` y `/b`, en un mismo servidor. Cada una da la respuesta grabada o,
    mientras le queden, los fallos de su lista en `fallos`: un código HTTP, o "remark" para un 200 con el error de
    Overpass dentro. Apunta cada petición: la instancia, la caja (oeste, sur, este, norte), la consulta y el
    User-Agent."""

    def __init__(self):
        self.peticiones, self.fallos = [], {"a": [], "b": []}
        api = self

        class Peticion(BaseHTTPRequestHandler):
            def do_POST(self):
                instancia = self.path.split("/")[1]
                cuerpo = self.rfile.read(int(self.headers["Content-Length"])).decode()
                consulta = parse_qs(cuerpo)["data"][0]
                sur, oeste, norte, este = (float(v) for v in re.search(r"\(([^()]*)\);\s*out", consulta)[1].split(","))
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
    copia = tmp_path / "scripts" / "descargar_carreteras.py"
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
    return json.loads((tmp_path / "data" / "external" / "carreteras" / f"{zona}.geojson").read_text())


def test_baja_las_carreteras_de_cada_zona_con_la_cita_de_openstreetmap(overpass, lanzar, tmp_path):
    salida = lanzar()
    assert salida.returncode == 0, salida.stderr

    sierra = geojson(tmp_path, "sierra-oeste-2026")
    assert sierra["type"] == "FeatureCollection"
    assert sierra["name"] == "sierra-oeste-2026"
    # La caja de las escenas con 2 km de margen: 0,018° de latitud y 0,0237° de longitud a 40,6° N
    assert sierra["bbox"] == pytest.approx([-4.9737, 40.132, -4.0263, 40.618], abs=1e-4)
    primera = overpass.peticiones[0]
    assert primera["instancia"] == "a"
    assert primera["caja"] == pytest.approx(sierra["bbox"], abs=1e-6)
    assert {p["agente"] for p in overpass.peticiones} == {descargar_carreteras.AGENTE}
    # Las clases de carretera que entran, y ninguna otra
    clases = re.search(r'"highway"~"\^\(([^)]*)\)\$"', primera["consulta"])[1].split("|")
    assert clases == ["motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary",
                      "secondary_link", "tertiary", "tertiary_link", "unclassified"]

    assert sierra["source"] == {
        "name": "OpenStreetMap: carreteras (Overpass API)",
        "url": "https://www.openstreetmap.org/copyright",
        "license": "ODbL 1.0",
        "attribution": "© colaboradores de OpenStreetMap",
        "highway": clases,
        "osm_base": "2026-06-01T08:52:28Z",
        "api": f"{overpass.url}/a/api/interpreter",
        "retrieved": sierra["source"]["retrieved"],
    }
    assert len(sierra["source"]["retrieved"]) == 10  # la fecha de la descarga, AAAA-MM-DD

    # Una línea por vía, en lon/lat, con su id de OSM, su clase, su `ref` y su `name` (nulos si OSM no los da)
    assert [f["id"] for f in sierra["features"]] == [51221234, 29973604, 24640482, 46759583]
    assert sierra["features"][1] == {
        "type": "Feature",
        "id": 29973604,
        "geometry": {"type": "LineString", "coordinates": [[-4.3121946, 40.366001], [-4.311647, 40.366297]]},
        "properties": {"highway": "primary", "ref": "M-501", "name": "Carretera de los Pantanos"},
    }
    assert [f["properties"] for f in sierra["features"][2:]] == [
        {"highway": "tertiary", "ref": None, "name": "Paseo de las Damas"},
        {"highway": "primary_link", "ref": None, "name": None},
    ]
    assert geojson(tmp_path, "tres-cantos-2025")["bbox"] == pytest.approx([-3.8437, 40.522, -3.4963, 40.738], abs=1e-4)
    # La fecha de los datos de OSM, a la vista: un espejo de Overpass puede servirlos de hace meses
    assert "sierra-oeste-2026: 4 vías, datos de OSM del 2026-06-01" in salida.stdout


def test_tras_un_fallo_lo_pide_a_la_otra_instancia_y_luego_vuelve_a_empezar(overpass, lanzar, tmp_path):
    # La primera ronda falla en las dos (502); en la segunda, la primera da un 200 con el error de Overpass dentro,
    # que tampoco vale, y la otra responde
    overpass.fallos = {"a": [502, "remark"], "b": [502]}
    salida = lanzar("--bbox", "-6.8413", "37.3996", "-6.479", "37.5774", "--zona", "niebla-huelva")
    assert salida.returncode == 0, salida.stderr
    assert [p["instancia"] for p in overpass.peticiones] == ["a", "b", "a", "b"]
    niebla = geojson(tmp_path, "niebla-huelva")
    assert len(niebla["features"]) == 4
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
    assert len(overpass.peticiones) == 2 * descargar_carreteras.RONDAS
    assert not list((tmp_path / "data" / "external").glob("carreteras/*"))


def test_una_consulta_que_overpass_rechaza_no_se_reintenta(overpass, lanzar, tmp_path):
    overpass.fallos = {"a": [400], "b": []}
    salida = lanzar("--bbox", "-6.8413", "37.3996", "-6.479", "37.5774", "--zona", "niebla-huelva")
    assert salida.returncode == 1
    assert "Overpass rechaza la consulta" in salida.stderr
    assert "400" in salida.stderr
    assert "Traceback" not in salida.stderr
    assert len(overpass.peticiones) == 1  # un 400 no se arregla pidiéndolo otra vez ni a otra instancia
    assert not list((tmp_path / "data" / "external").glob("carreteras/*"))
