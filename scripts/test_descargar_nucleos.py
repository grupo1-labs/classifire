"""Pruebas de scripts/descargar_nucleos.py: la caja con margen (los doctests del script) y la orden entera, sin red,
contra un API Features falso que sirve una respuesta grabada del IGN.

La orden corre sobre una copia del script en un directorio temporal: sus escenas y sus GeoJSON quedan allí, y no en
data/external/. La copia pide al servicio falso, que da páginas de 2 núcleos aunque se le pidan 1000, como un
pygeoapi con un máximo por página: así la paginación cuenta.

    uv run --no-project --with pytest pytest -q scripts/test_descargar_nucleos.py
"""

import doctest
import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

SCRIPT = Path(__file__).with_name("descargar_nucleos.py")
sys.path.insert(0, str(SCRIPT.parent))
import descargar_nucleos  # noqa: E402

# Grabado el 14 oct de 2026: https://api-features.ign.es/collections/nuc/items?f=json&skipGeometry=true, en la zona
# de Pelayos de la Presa. Tres núcleos, tal cual los da el IGN.
GRABADO = [
    {"type": "Feature", "properties": {"ine": 1, "nombre": "Pelayos de la Presa", "cpro": 28, "habitantes": 3106,
     "capital": "000100", "aislada": 0, "longitud": -4.334255954, "altitud": 559.764, "tipo": "NUCL",
     "codine": "28109000101", "enidpob": 1300000010, "nucrural": 0, "latitud": 40.35927087,
     "fecha": "2025-11-27T15:16:00.217596"}, "id": 1300000010, "geometry": None},
    {"type": "Feature", "properties": {"ine": 1, "nombre": "San Martín de Valdeiglesias", "cpro": 28,
     "habitantes": 8375, "capital": "000100", "aislada": 0, "longitud": -4.397571425, "altitud": 675.181,
     "tipo": "NUCL", "codine": "28133000401", "enidpob": 1300000030, "nucrural": 0, "latitud": 40.36193144,
     "fecha": "2025-11-27T15:13:38.863266"}, "id": 1300000030, "geometry": None},
    {"type": "Feature", "properties": {"ine": 1, "nombre": "San Juan", "cpro": 28, "habitantes": 84,
     "capital": "000000", "aislada": 0, "longitud": -4.302551701, "altitud": 525.199, "tipo": "NUCL",
     "codine": "28099000301", "enidpob": 1300000097, "nucrural": 0, "latitud": 40.37019285,
     "fecha": "2025-11-27T15:17:45.854452"}, "id": 1300000097, "geometry": None},
]
# Un trozo del metadato del conjunto (CSW de la IDEE), con la frase de la que sale el año de la población
METADATO = (
    "<gmd:MD_Metadata><gco:CharacterString>El origen de la IGR de Poblaciones es: base geométrica procedente de la "
    "cartografía catastral de 2020, codificación INE procedente del Nomenclátor INE de 2024 y aproximaciones postales "
    "del Censo de Vivienda del INE de 2024</gco:CharacterString></gmd:MD_Metadata>"
)


def test_caja_con_margen():
    resultado = doctest.testmod(descargar_nucleos)
    assert resultado.attempted > 0 and resultado.failed == 0


class APIFeatures:
    """El servicio falso: los núcleos grabados por páginas (`limit` y `offset`, hasta 2 por página, y siempre con un
    enlace `next`, como pygeoapi), el metadato, o un 502 si `cae`. Con `hasta`, no da más núcleos que esos. Apunta la caja y el User-Agent de cada petición de núcleos."""

    def __init__(self):
        self.cajas, self.agentes, self.cae, self.hasta = [], set(), False, len(GRABADO)
        api = self

        class Peticion(BaseHTTPRequestHandler):
            def do_GET(self):
                url = urlparse(self.path)
                q = {clave: valor[0] for clave, valor in parse_qs(url.query).items()}
                if api.cae:
                    return self.responder(502, b"<error/>")
                if url.path.endswith("/csw"):
                    return self.responder(200, METADATO.encode())
                api.cajas.append(tuple(float(v) for v in q["bbox"].split(",")))
                api.agentes.add(self.headers["User-Agent"])
                inicio, limite = int(q.get("offset", 0)), min(int(q["limit"]), 2)
                pagina = GRABADO[:api.hasta][inicio:inicio + limite]
                cuerpo = {"type": "FeatureCollection", "features": pagina, "numberMatched": len(GRABADO),
                          "numberReturned": len(pagina),
                          "links": [{"rel": "next", "href": f"{url.path}?offset={inicio + limite}"}]}
                self.responder(200, json.dumps(cuerpo).encode())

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
def api():
    servicio = APIFeatures()
    yield servicio
    servicio.servidor.shutdown()


SIERRA = [-4.95, 40.15, -4.05, 40.6]


@pytest.fixture
def lanzar(tmp_path, api):
    """La orden sobre la copia, con dos escenas de la Sierra Oeste (la misma caja) y una de Tres Cantos."""
    copia = tmp_path / "scripts" / "descargar_nucleos.py"
    copia.parent.mkdir()
    texto = SCRIPT.read_text()
    for viejo, nuevo in (
        ("COLECCION = FUENTE", f'COLECCION = "{api.url}/collections/nuc"'),
        ('"https://www.idee.es/csw-inspire-idee/srv/spa/csw?', f'"{api.url}/csw?'),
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
    return json.loads((tmp_path / "data" / "external" / "nucleos" / f"{zona}.geojson").read_text())


def test_baja_los_nucleos_de_cada_zona_con_su_poblacion_y_la_fuente(api, lanzar, tmp_path):
    salida = lanzar()
    assert salida.returncode == 0, salida.stderr

    sierra = geojson(tmp_path, "sierra-oeste-2026")
    assert sierra["type"] == "FeatureCollection"
    assert sierra["name"] == "sierra-oeste-2026"
    # La caja de las escenas con 10 km de margen: 0,0898° de latitud y 0,1183° de longitud a 40,6° N
    assert sierra["bbox"] == pytest.approx([-5.0683, 40.0602, -3.9317, 40.6898], abs=1e-4)
    assert api.cajas[0] == pytest.approx(sierra["bbox"], abs=1e-6)
    assert api.agentes == {descargar_nucleos.AGENTE}

    assert sierra["source"] == {
        "name": "IGN, IGR Poblaciones: núcleos de población (API Features, colección nuc)",
        "url": "https://api-features.ign.es/collections/nuc",
        "license": "CC BY 4.0",
        "attribution": "© Instituto Geográfico Nacional (IGR Poblaciones, CC BY 4.0); habitantes del INE",
        "population": "Nomenclátor del INE de 2024",
        "retrieved": sierra["source"]["retrieved"],
    }
    assert len(sierra["source"]["retrieved"]) == 10  # la fecha de la descarga, AAAA-MM-DD

    # Las dos páginas de 2 núcleos: los tres, como puntos, con la población, su año y la fuente
    assert [f["properties"]["name"] for f in sierra["features"]] == [
        "Pelayos de la Presa", "San Martín de Valdeiglesias", "San Juan"]
    pelayos = sierra["features"][0]
    assert pelayos == {
        "type": "Feature",
        "id": "28109000101",
        "geometry": {"type": "Point", "coordinates": [-4.334255954, 40.35927087]},
        "properties": {"name": "Pelayos de la Presa", "kind": "NUCL", "population": 3106, "population_year": 2024,
                       "ine_code": "28109000101", "source": "IGN · INE 2024"},
    }
    assert geojson(tmp_path, "tres-cantos-2025")["bbox"] == pytest.approx(
        [-3.9385, 40.4502, -3.4015, 40.8098], abs=1e-4)
    assert "sierra-oeste-2026: 3 núcleos" in salida.stdout


def test_una_zona_nueva_por_bbox_no_repite_lo_que_ya_esta(api, lanzar, tmp_path):
    assert lanzar().returncode == 0
    api.cajas.clear()

    otra = lanzar()
    assert otra.returncode == 0, otra.stderr
    assert api.cajas == []
    assert "sierra-oeste-2026: ya descargado" in otra.stdout

    nueva = lanzar("--bbox", "-1.0", "38.0", "-0.9", "38.1", "--zona", "otro-incendio")
    assert nueva.returncode == 0, nueva.stderr
    assert len(set(api.cajas)) == 1  # solo la caja nueva, en sus dos páginas
    assert geojson(tmp_path, "otro-incendio")["bbox"] == pytest.approx([-1.1142, 37.9102, -0.7858, 38.1898], abs=1e-4)
    assert "sierra-oeste-2026" not in nueva.stdout


def test_bbox_sin_zona_dice_como_se_usa(lanzar):
    salida = lanzar("--bbox", "-1.0", "38.0", "-0.9", "38.1")
    assert salida.returncode == 2
    assert "--zona" in salida.stderr


def test_con_el_servicio_caido_no_deja_ningun_geojson(api, lanzar, tmp_path):
    api.cae = True
    salida = lanzar()
    assert salida.returncode == 1
    assert "El IGN no responde" in salida.stderr
    assert "Traceback" not in salida.stderr
    assert not list((tmp_path / "data" / "external").glob("nucleos/*"))


def test_una_respuesta_incompleta_no_deja_un_geojson_a_medias(api, lanzar, tmp_path):
    api.hasta = 2  # dice que hay 3, pero la segunda página llega vacía
    salida = lanzar()
    assert salida.returncode == 1
    assert "el IGN da 2 de los 3 núcleos de la caja" in salida.stderr
    assert not list((tmp_path / "data" / "external").glob("nucleos/*"))
