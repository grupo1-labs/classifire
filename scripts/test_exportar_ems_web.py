"""Pruebas de scripts/exportar_ems_web.py: la orden entera sobre una activación sintética, con una zona y
sus capas escritas como las deja descargar_ems.py. Se lanza con uv y las dependencias del bloque PEP 723
del script, como la lanza el equipo.

    uv run --no-project --with pytest pytest -q scripts/test_exportar_ems_web.py
"""

import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("exportar_ems_web.py")
# Los metros, en grados alrededor de un punto de la Sierra Oeste. Basta para tamaños lejos de los umbrales.
LON0, LAT0 = -4.5, 40.3
M_LAT = 1 / 111_320
M_LON = M_LAT / math.cos(math.radians(LAT0))


def punto(x, y):
    """El punto a (x, y) metros del origen, en lon/lat."""
    return [LON0 + x * M_LON, LAT0 + y * M_LAT]


def cuadrado(x, y, lado):
    """El anillo de un cuadrado de `lado` metros con la esquina suroeste en (x, y)."""
    return [punto(x, y), punto(x + lado, y), punto(x + lado, y + lado), punto(x, y + lado), punto(x, y)]


def capa(tipo, geometrias):
    """Una capa de un producto: una feature por geometría, con sus coordenadas."""
    features = [{"type": "Feature", "geometry": {"type": tipo, "coordinates": g}} for g in geometrias]
    return {"type": "FeatureCollection", "features": features}


def escribir_activacion(ems, codigo, version=1):
    """Una activación en la carpeta `ems`, como la deja descargar_ems.py: una zona y dos productos, el del 24 jul,
    descargado, y el del 26 jul, que EMS no publicó (sin downloadPath). `version`, la de las capas del primero."""
    carpeta = ems / "AOI01_DEL_M0"
    carpeta.mkdir(parents=True)
    productos = [
        {"type": "DEL", "monitoringNumber": None, "images": [{"acquisitionTime": "2026-07-24T11:06:00"}]},
        {"type": "DEL", "monitoringNumber": 1, "images": [{"acquisitionTime": "2026-07-26T10:56:00"}]},
    ]
    activacion = {"code": codigo, "aois": [{"number": 1, "name": "La Prueba", "products": productos}]}
    (ems / "activacion.json").write_text(json.dumps(activacion))
    capas = {
        "areaOfInterestA": capa("Polygon", [[cuadrado(-500, -500, 3000)]]),
        "observedEventA": capa(
            "Polygon",
            [
                # 1 km de lado, con un hueco de 50 m (0,25 ha), que se rellena, y otro de 200 m (4 ha), que no
                [cuadrado(0, 0, 1000), cuadrado(100, 100, 50), cuadrado(500, 500, 200)],
                # y una mancha suelta de 40 m (0,16 ha), que no va
                [cuadrado(1500, 1500, 40)],
            ],
        ),
        # un frente con un vértice a 10 m de la recta, que se va al simplificar
        "observedEventL": capa("LineString", [[punto(0, 0), punto(800, 10), punto(1600, 0)]]),
        "observedEventP": capa("Point", [punto(300, 300)]),
    }
    for nombre, contenido in capas.items():
        (carpeta / f"{codigo}_AOI01_DEL_PRODUCT_{nombre}_v{version}.json").write_text(json.dumps(contenido))
    return ems


@pytest.fixture
def activacion(tmp_path):
    return escribir_activacion(tmp_path / "ems-emsr999", "EMSR999")


@pytest.fixture
def repo(tmp_path):
    """Una copia del script en el scripts/ de un repo de mentira: sin argumentos, lee su data/external/ y escribe
    en su frontend/public/ems/, no en los del repo de verdad."""
    raiz = tmp_path / "repo"
    (raiz / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, raiz / "scripts")
    return raiz


def exportar(*args, script=SCRIPT, check=True):
    orden = ["uv", "run", "-q", str(script), *map(str, args)]
    return subprocess.run(orden, capture_output=True, text=True, timeout=300, check=check)


def numeros(coordenadas):
    if isinstance(coordenadas, (int, float)):
        return [coordenadas]
    return [n for c in coordenadas for n in numeros(c)]


def test_el_indice_lista_lo_descargado_con_su_fecha_su_zona_y_su_huella(activacion, tmp_path):
    salida = tmp_path / "web"
    resultado = exportar(activacion, "--salida", salida)
    assert "AOI01_DEL_M1: sin URL de descarga en EMS, se omite" in resultado.stdout
    indice = json.loads((salida / "index.json").read_text())
    assert "30 m" in indice["note"] and "0,56 ha" in indice["note"]
    [producto] = indice["products"]
    assert producto["id"] == "EMSR999_AOI01_DEL_M0"
    assert producto["aoi"] == "La Prueba"
    assert producto["date"] == "2026-07-24"
    assert producto["path"] == "EMSR999_AOI01_DEL_M0.json"
    assert producto["bbox"] == pytest.approx([*punto(-500, -500), *punto(2500, 2500)], abs=1e-5)


def test_el_geojson_lleva_cada_clase_simplificada_y_sin_lo_que_no_se_ve(activacion, tmp_path):
    salida = tmp_path / "web"
    exportar(activacion, "--salida", salida)
    features = json.loads((salida / "EMSR999_AOI01_DEL_M0.json").read_text())["features"]
    geometrias = {f["properties"]["kind"]: f["geometry"] for f in features}
    assert list(geometrias) == ["burned_area", "active_front", "active_fire"]

    quemado = geometrias["burned_area"]
    assert quemado["type"] == "MultiPolygon"
    [poligono] = quemado["coordinates"]  # sin la mancha de 0,16 ha
    _, *huecos = poligono
    assert len(huecos) == 1  # el de 4 ha; el de 0,25 ha, relleno
    assert min(lat for _, lat in huecos[0]) == pytest.approx(punto(0, 500)[1], abs=2e-5)

    frente = geometrias["active_front"]
    assert frente["type"] == "MultiLineString"
    extremos = [pytest.approx(punto(0, 0), abs=1e-5), pytest.approx(punto(1600, 0), abs=1e-5)]
    assert frente["coordinates"] == [extremos]

    assert geometrias["active_fire"]["type"] == "MultiPoint"
    assert geometrias["active_fire"]["coordinates"] == [pytest.approx(punto(300, 300), abs=1e-5)]

    # Con 5 decimales, unos 1 m en lon/lat
    assert all(round(n, 5) == n for g in geometrias.values() for n in numeros(g["coordinates"]))


def test_un_producto_que_ems_volvio_a_publicar_se_exporta_con_su_ultima_version(tmp_path):
    # EMSR898 AOI01_DEL_M3 y EMSR913 AOI01_DEL_M4 llegan solo en v2. Si la carpeta trajera las dos, vale la última.
    ems = escribir_activacion(tmp_path / "ems-emsr999", "EMSR999", version=2)
    vieja = capa("Polygon", [[cuadrado(5000, 5000, 1000)]])
    (ems / "AOI01_DEL_M0" / "EMSR999_AOI01_DEL_PRODUCT_observedEventA_v1.json").write_text(json.dumps(vieja))
    salida = tmp_path / "web"
    exportar(ems, "--salida", salida)
    features = json.loads((salida / "EMSR999_AOI01_DEL_M0.json").read_text())["features"]
    assert [f["properties"]["kind"] for f in features] == ["burned_area", "active_front", "active_fire"]
    [poligono] = features[0]["geometry"]["coordinates"]
    assert min(lon for lon, _ in poligono[0]) == pytest.approx(punto(0, 0)[0], abs=2e-5)  # el de la v2


def test_al_exportar_otra_vez_solo_borra_lo_que_listaba_el_indice_anterior(activacion, tmp_path):
    salida = tmp_path / "web"
    salida.mkdir()
    (salida / "index.json").write_text(json.dumps({"products": [{"path": "EMSR999_AOI09_DEL_M0.json"}]}))
    (salida / "EMSR999_AOI09_DEL_M0.json").write_text("{}")
    (salida / "package.json").write_text("{}")
    exportar(activacion, "--salida", salida)
    quedan = sorted(p.name for p in salida.iterdir())
    assert quedan == ["EMSR999_AOI01_DEL_M0.json", "index.json", "package.json"]


def test_sin_argumentos_exporta_las_activaciones_de_los_tres_pares_oficiales(repo):
    for codigo in ("EMSR900", "EMSR898", "EMSR913"):  # Ávila-Madrid, La Mierla y Niebla
        escribir_activacion(repo / "data" / "external" / f"ems-{codigo.lower()}", codigo)
    exportar(script=repo / "scripts" / SCRIPT.name)
    indice = json.loads((repo / "frontend" / "public" / "ems" / "index.json").read_text())
    ids = [p["id"] for p in indice["products"]]
    assert ids == ["EMSR898_AOI01_DEL_M0", "EMSR900_AOI01_DEL_M0", "EMSR913_AOI01_DEL_M0"]


def test_si_una_descarga_quedo_a_medias_no_toca_la_web_y_da_el_comando_que_la_acaba(tmp_path):
    # descargar_ems.py escribe activacion.json antes que los productos: si se corta, falta un producto que EMS sí
    # publicó (con downloadPath), y exportar sin él borraría su capa de la web.
    ems = escribir_activacion(tmp_path / "ems-emsr999", "EMSR999")
    activacion = json.loads((ems / "activacion.json").read_text())
    activacion["aois"][0]["products"][1]["downloadPath"] = "https://example.org/EMSR999_AOI01_DEL_MONIT01.zip"
    (ems / "activacion.json").write_text(json.dumps(activacion))
    web = tmp_path / "web"
    web.mkdir()
    indice = json.dumps({"products": [{"path": "EMSR999_AOI01_DEL_M1.json"}]})
    (web / "index.json").write_text(indice)
    (web / "EMSR999_AOI01_DEL_M1.json").write_text("{}")
    resultado = exportar(ems, "--salida", web, check=False)
    assert resultado.returncode != 0
    assert f"uv run scripts/descargar_ems.py EMSR999 {ems}" in resultado.stderr
    assert sorted(p.name for p in web.iterdir()) == ["EMSR999_AOI01_DEL_M1.json", "index.json"]
    assert (web / "index.json").read_text() == indice


def test_si_falta_una_activacion_no_toca_la_web_y_da_el_comando_que_la_baja(repo):
    escribir_activacion(repo / "data" / "external" / "ems-emsr900", "EMSR900")
    web = repo / "frontend" / "public" / "ems"
    web.mkdir(parents=True)
    indice = json.dumps({"products": [{"path": "EMSR898_AOI01_DEL_M0.json"}]})
    (web / "index.json").write_text(indice)
    (web / "EMSR898_AOI01_DEL_M0.json").write_text("{}")
    resultado = exportar(script=repo / "scripts" / SCRIPT.name, check=False)
    assert resultado.returncode != 0
    assert "uv run scripts/descargar_ems.py EMSR898 data/external/ems-emsr898" in resultado.stderr
    assert "uv run scripts/descargar_ems.py EMSR913 data/external/ems-emsr913" in resultado.stderr
    assert sorted(p.name for p in web.iterdir()) == ["EMSR898_AOI01_DEL_M0.json", "index.json"]
    assert (web / "index.json").read_text() == indice
