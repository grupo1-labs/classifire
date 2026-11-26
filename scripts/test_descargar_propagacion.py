"""Pruebas de scripts/descargar_propagacion.py: las cuentas (los doctests del script) y la orden entera, sin red,
contra servicios falsos: un WFS del Mapa Forestal que pagina de 2 en 2, un Open-Meteo que da valores conocidos por
punto y hora, y los COG del GLO-30 y de WorldCover, sintéticos y en local.

La zona de prueba es una escena de 1.220 × 1.020 m (61 × 51 píxeles de 20 m) en la UTM 30N: su malla de 100 m tiene
13 × 11 celdas, y la última fila y la última columna llegan 80 m más allá de la escena, para cubrirla entera.
Por columnas de celdas, el MFE trae artificial arriba y el modelo 7 debajo (0–3), cultivo (4–5), el modelo 2 (6–7),
«sin dato» (8) y nada (9–11); WorldCover, arbolado hasta la columna 5, pastizal desde la 6 y agua en la última fila.
Así sale cada regla de `combustible_mfe` de R04 en una celda conocida. El relieve es un plano que sube hacia el este.

La orden corre sobre una copia del script en un directorio temporal: sus escenas y su zona quedan allí, y no en
data/external/. Se lanza con uv y las dependencias del bloque PEP 723 del script, como la lanza el equipo; si pytest
corre sin ellas (`make test-scripts`), las pruebas de la orden se relanzan con ellas.

    uv run --no-project --with pytest pytest -q scripts/test_descargar_propagacion.py
"""

import doctest
import gzip
import json
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

SCRIPT = Path(__file__).with_name("descargar_propagacion.py")
sys.path.insert(0, str(SCRIPT.parent))
import descargar_propagacion  # noqa: E402

try:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import transform as warp
except ModuleNotFoundError:  # pytest sin las dependencias del script: TestOrden se relanza con ellas
    np = None

X0, Y0 = 380_000.0, 4_480_000.0  # la esquina superior izquierda de la escena, en la UTM 30N
ANCHO, ALTO = 61, 51  # en píxeles de 20 m: no son múltiplos de 5
ZONA = "zona-de-prueba"
FECHA = "2026-07-24"


def test_las_pruebas_de_la_orden_corren_con_las_dependencias_del_script():
    if np is not None:
        pytest.skip("ya corren en este entorno")
    dependencias = json.loads(re.search(r"^# dependencies = (\[.*\])$", SCRIPT.read_text(), re.M)[1])
    con = [arg for dependencia in dependencias for arg in ("--with", dependencia)]
    orden = ["uv", "run", "--no-project", "-q", "--with", "pytest", *con, "pytest", "-q", f"{__file__}::TestOrden"]
    salida = subprocess.run(orden, capture_output=True, text=True, timeout=900)
    assert salida.returncode == 0, salida.stdout + salida.stderr
    assert "skipped" not in salida.stdout, f"al script le falta alguna dependencia: {dependencias}"


def rectangulo(col0, col1, fila0, fila1):
    """El polígono GeoJSON de las celdas de 100 m de esas columnas y filas (la última, excluida), en metros."""
    x0, x1, y0, y1 = X0 + 100 * col0, X0 + 100 * col1, Y0 - 100 * fila0, Y0 - 100 * fila1
    return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}


# El MFE de prueba: (columnas, filas, id_modcomb, id_clamfe). Las filas llegan hasta el agua de WorldCover.
POLIGONOS = [
    ((0, 4), (0, 2), 0, 300),  # artificial: sin combustible
    ((0, 4), (2, 10), 7, 100),  # matorral bajo coníferas
    ((4, 6), (0, 10), 0, 140),  # cultivo sin modelo: 1, rastrojo
    ((6, 8), (0, 10), 2, 100),  # pasto con arbolado
    ((8, 9), (0, 10), 999, 100),  # sin dato: el modelo más frecuente del MFE en su clase de WorldCover
]  # y de la columna 9 a la 11, ningún polígono: lo mismo


class Servicios:
    """El WFS del MFE y Open-Meteo, falsos. Apuntan cada petición; con `mfe_cae`, el WFS da 503."""

    def __init__(self):
        self.mfe, self.meteo, self.mfe_cae, self.mfe_corta = [], [], False, False
        servicios = self

        class Peticion(BaseHTTPRequestHandler):
            def do_GET(self):
                url = urlparse(self.path)
                q = {clave: valor[0] for clave, valor in parse_qs(url.query).items()}
                if url.path.endswith("/wfs"):
                    servicios.mfe.append(q)
                    if servicios.mfe_cae:
                        return self.responder(503, b"no healthy upstream")
                    return self.responder(200, servicios.pagina_mfe(q))
                servicios.meteo.append((url.path, q))
                return self.responder(200, servicios.puntos_meteo(q))

            def responder(self, codigo, cuerpo):
                self.send_response(codigo)
                self.end_headers()
                self.wfile.write(cuerpo)

            def log_message(self, *args):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Peticion)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.servidor.server_port}"

    def pagina_mfe(self, q):
        """De 2 en 2 aunque se pidan más, como un servidor con un máximo por página."""
        inicio = int(q.get("startIndex", 0))
        todos = [
            {"type": "Feature", "geometry": rectangulo(*cols, *filas),
             "properties": {"id_modcomb": modelo, "id_clamfe": clase}}
            for cols, filas, modelo, clase in POLIGONOS
        ]
        pagina = [] if self.mfe_corta and inicio else todos[inicio:inicio + min(int(q["count"]), 2)]
        return json.dumps({"type": "FeatureCollection", "numberMatched": len(todos),
                           "numberReturned": len(pagina), "features": pagina}).encode()

    @staticmethod
    def puntos_meteo(q):
        """Cada punto pedido, con los valores de `valor`: así se ve qué punto y qué hora acaba en cada sitio."""
        lats = [float(v) for v in q["latitude"].split(",")]
        lons = [float(v) for v in q["longitude"].split(",")]
        inicio, fin = (np.datetime64(f"{q[c]}T00:00") for c in ("start_date", "end_date"))
        horas = np.arange(inicio, fin + np.timedelta64(1, "D"), np.timedelta64(1, "h"))  # en minutos, como la API
        puntos = [
            {"latitude": la, "longitude": lo, "utc_offset_seconds": 0,
             "hourly_units": {"wind_speed_10m": "km/h"},
             "hourly": {"time": [str(h) for h in horas],
                        **{v: [valor(v, la, lo, h) for h in horas] for v in VARIABLES}}}
            for la, lo in zip(lats, lons, strict=True)
        ]
        return json.dumps(puntos if len(puntos) > 1 else puntos[0]).encode()


VARIABLES = ("wind_speed_10m", "wind_direction_10m", "temperature_2m", "relative_humidity_2m")


def valor(variable, lat, lon, hora):
    """El valor falso de una variable en un punto y una hora: distinto en cada uno."""
    h = int((hora - np.datetime64("2026-07-01T00:00")) / np.timedelta64(1, "h"))
    return {"wind_speed_10m": round(lat * 10 + h / 100, 2), "wind_direction_10m": round(-lon * 10, 1),
            "temperature_2m": 30.0, "relative_humidity_2m": 20.0}[variable]


def cog(ruta, oeste, norte, paso, n, valores):
    """Un GeoTIFF en EPSG:4326 de n × n píxeles de `paso` grados desde (oeste, norte), con `valores(lon, lat)` en el
    centro de cada píxel."""
    centros = (np.arange(n) + 0.5) * paso
    lon, lat = np.meshgrid(oeste + centros, norte - centros)
    datos = valores(lon, lat)
    perfil = {"driver": "GTiff", "width": n, "height": n, "count": 1, "dtype": datos.dtype.name,
              "crs": "EPSG:4326", "transform": from_origin(oeste, norte, paso, paso), "tiled": True}
    with rasterio.open(ruta, "w", **perfil) as destino:
        destino.write(datos, 1)


def utm(lon, lat):
    x, y = warp("EPSG:4326", "EPSG:32630", lon.ravel(), lat.ravel())
    return np.reshape(x, lon.shape), np.reshape(y, lat.shape)


def clases_worldcover(lon, lat):
    """Arbolado (10) al oeste de x = 380.600 m, pastizal (30) al este y agua (80) en la última fila de celdas."""
    x, y = utm(lon, lat)
    return np.where(y < Y0 - 900, 80, np.where(x < X0 + 600, 10, 30)).astype("uint8")


def dosel(lon, lat):
    """La altura del dosel de ETH: 10 m en la mitad norte de la zona y 2 m en la sur."""
    _, y = utm(lon, lat)
    return np.where(y > Y0 - 500, 10, 2).astype("uint8")


def altura(lon, lat):
    """El relieve: un plano de 600 m que sube 2.000 m por grado hacia el este (~2,4 cm por metro)."""
    return (600 + 2000 * (lon + 4.43)).astype("float32")


@pytest.fixture(scope="session")
def capas(tmp_path_factory):
    """Las hojas falsas del GLO-30 y de WorldCover que tocan la zona, en local: solo un recuadro a su alrededor."""
    carpeta = tmp_path_factory.mktemp("capas")
    cog(carpeta / "Copernicus_DSM_COG_10_N40_00_W005_00_DEM.tif", -4.43, 40.48, 0.0002, 250, altura)
    cog(carpeta / "ESA_WorldCover_10m_2021_v200_N39W006_Map.tif", -4.43, 40.48, 0.0001, 500, clases_worldcover)
    cog(carpeta / "ETH_GlobalCanopyHeight_10m_2020_N39W006_Map.tif", -4.43, 40.48, 0.0001, 500, dosel)
    return carpeta


@pytest.fixture
def servicios():
    falsos = Servicios()
    yield falsos
    falsos.servidor.shutdown()


@pytest.fixture
def lanzar(tmp_path, servicios, capas):
    """La orden sobre la copia, que pide a los servicios falsos, lee las capas locales y no espera entre
    reintentos, con una escena de la zona de prueba."""
    copia = tmp_path / "scripts" / "descargar_propagacion.py"
    copia.parent.mkdir()
    texto = SCRIPT.read_text()
    for viejo, nuevo in (
        ('MFE = "https://geoserver.iepnb.es/geoserver/wfs"', f'MFE = "{servicios.url}/geoserver/wfs"'),
        ('METEO = "https://archive-api.open-meteo.com/v1/archive"', f'METEO = "{servicios.url}/v1/archive"'),
        ('METEO_FUTURO = "https://historical-forecast-api.open-meteo.com/v1/forecast"',
         f'METEO_FUTURO = "{servicios.url}/v1/forecast"'),
        ('MDT = "https://copernicus-dem-30m.s3.amazonaws.com/{nombre}/{nombre}.tif"', f'MDT = "{capas}/{{nombre}}.tif"'),
        ('"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"', f'"{capas}/"'),
        ('"https://libdrive.ethz.ch/index.php/s/cO8or7iOe5dT2Rt/download?path=%2F3deg_cogs&files="', f'"{capas}/"'),
        ("ESPERAS = (2, 4, 8, 16)", "ESPERAS = (0, 0, 0, 0)"),
        ("PAUSA_METEO = 12", "PAUSA_METEO = 0"),
    ):
        assert viejo in texto, viejo
        texto = texto.replace(viejo, nuevo)
    copia.write_text(texto)
    escena = tmp_path / "data" / "external" / "sentinel2" / ZONA / f"{FECHA}_S2C"
    escena.mkdir(parents=True)
    (escena / "metadatos.json").write_text(json.dumps({"bbox_wgs84": [-4.42, 40.45, -4.39, 40.47]}))
    perfil = {"driver": "GTiff", "width": ANCHO, "height": ALTO, "count": 1, "dtype": "uint16",
              "crs": "EPSG:32630", "transform": from_origin(X0, Y0, 20, 20)}
    with rasterio.open(escena / "bandas.tif", "w", **perfil) as destino:
        destino.write(np.ones((ALTO, ANCHO), "uint16"), 1)

    def orden(*args):
        return subprocess.run(["uv", "run", "-q", str(copia), *args], capture_output=True, text=True, timeout=300)

    return orden


def zona(tmp_path, nombre=ZONA):
    return tmp_path / "data" / "external" / "propagacion" / nombre


def leer(ruta):
    with rasterio.open(ruta) as fuente:
        return fuente.read(1), fuente


@pytest.mark.skipif(np is None, reason="sin las dependencias del script: se relanzan con ellas")
class TestOrden:
    def test_cuentas(self):
        resultado = doctest.testmod(descargar_propagacion)  # algunas usan numpy
        assert resultado.attempted > 0 and resultado.failed == 0

    def test_deja_la_zona_de_la_escena_en_su_malla_de_100_m_con_las_reglas_de_r04(self, lanzar, tmp_path):
        salida = lanzar()
        assert salida.returncode == 0, salida.stderr
        carpeta = zona(tmp_path)
        combustible, fuente = leer(carpeta / "combustible.tif")
        assert (str(fuente.crs), fuente.shape, fuente.res) == ("EPSG:32630", (11, 13), (100.0, 100.0))
        assert (fuente.transform.c, fuente.transform.f) == (X0, Y0)  # la misma esquina que la escena
        esperado = np.zeros((11, 13), int)
        esperado[2:9, 0:4] = 7  # el modelo del MFE; arriba, artificial: 0
        esperado[0:9, 4:6] = 1  # cultivo: rastrojo
        esperado[0:9, 6:13] = 2  # el modelo 2 y, donde el MFE no lo da, el más frecuente del pastizal: el 2
        assert combustible.tolist() == esperado.tolist()  # y el agua de WorldCover, sin combustible
        # El relieve, en el centro de cada celda: un plano lo conservan la bilineal y la media
        relieve, fuente = leer(carpeta / "relieve.tif")
        filas, columnas = np.mgrid[0:11, 0:13]
        x, y = rasterio.transform.xy(fuente.transform, filas.ravel(), columnas.ravel())
        lon, lat = warp("EPSG:32630", "EPSG:4326", x, y)
        assert relieve.ravel() == pytest.approx(altura(np.array(lon), np.array(lat)), abs=0.5)
        metadatos = json.loads((carpeta / "zona.json").read_text())
        oeste, sur, este, norte = metadatos["bbox"]
        assert -4.42 < oeste < este < -4.39 and 40.45 < sur < norte < 40.47
        # Cubre la escena entera: la app busca la zona con la caja de la imagen
        (lon0, lon1), (lat0, lat1) = warp("EPSG:32630", "EPSG:4326", [X0, X0 + 20 * ANCHO], [Y0 - 20 * ALTO, Y0])
        assert oeste <= min(lon0, lon1) and este >= max(lon0, lon1) and sur <= lat0 and norte >= lat1
        for fuente in ("MITECO", "WorldCover", "Copernicus DEM", "Open-Meteo"):
            assert fuente in metadatos["attribution"]

    def test_pide_el_mfe_por_paginas_en_la_utm_de_la_zona(self, lanzar, servicios):
        assert lanzar().returncode == 0
        assert [int(q["startIndex"]) for q in servicios.mfe] == [0, 2, 4]  # 5 polígonos, de 2 en 2
        q = servicios.mfe[0]
        assert q["typeNames"] == "foto_fija_mfe:ff_uso" and q["srsName"].endswith("EPSG::25830")
        sur, oeste, norte, este = (float(v) for v in q["bbox"].split(",")[:4])  # en EPSG:4326, lat antes que lon
        assert -4.42 < oeste < este < -4.40 and 40.45 < sur < norte < 40.47

    def test_la_meteorologia_va_de_dos_dias_antes_a_dos_despues_en_una_rejilla_de_0_1_grados(
        self, lanzar, servicios, tmp_path
    ):
        assert lanzar().returncode == 0
        ((ruta, q),) = servicios.meteo  # una petición: menos de 100 puntos
        assert ruta == "/v1/archive"  # fechas pasadas: la API de archivo
        assert (q["start_date"], q["end_date"]) == ("2026-07-22", "2026-07-26")
        assert (q["models"], q["wind_speed_unit"], q["timezone"]) == ("ecmwf_ifs", "kmh", "GMT")
        meteo = json.loads((zona(tmp_path) / "meteo.json").read_text())
        assert meteo["start"] == "2026-07-22T00:00"
        assert meteo["lats"] == [40.4, 40.5] and meteo["lons"] == [-4.5, -4.4]  # la rodean
        assert len(meteo["wind_speed_10m"]) == 4 and len(meteo["wind_speed_10m"][0]) == 5 * 24
        # Los puntos, por latitud y después por longitud; las horas, desde el principio
        punto, hora = 3, 30  # (40,5; -4,4), el 23 jul a las 06:00
        h = np.datetime64("2026-07-23T06:00")
        assert meteo["wind_speed_10m"][punto][hora] == valor("wind_speed_10m", 40.5, -4.4, h)
        assert meteo["wind_direction_10m"][punto][hora] == valor("wind_direction_10m", 40.5, -4.4, h)
        assert "Open-Meteo" in meteo["source"]["attribution"]

    def test_al_relanzar_no_pide_nada_y_otra_fecha_amplia_solo_la_meteorologia(self, lanzar, servicios, tmp_path):
        assert lanzar().returncode == 0
        servicios.mfe.clear()
        servicios.meteo.clear()
        assert lanzar().returncode == 0
        assert servicios.mfe == [] and servicios.meteo == []
        salida = lanzar("--zona", ZONA, "--fecha", "2026-07-29")
        assert salida.returncode == 0, salida.stderr
        assert servicios.mfe == []
        ((_, q),) = servicios.meteo
        assert (q["start_date"], q["end_date"]) == ("2026-07-22", "2026-07-31")  # lo que había y lo nuevo
        meteo = json.loads((zona(tmp_path) / "meteo.json").read_text())
        assert meteo["start"] == "2026-07-22T00:00" and len(meteo["wind_speed_10m"][0]) == 10 * 24

    def test_con_bbox_hace_una_malla_utm_de_100_m_con_10_km_de_margen(self, lanzar, tmp_path):
        salida = lanzar("--bbox", "-4.41", "40.455", "-4.40", "40.46", "--zona", "otra", "--fecha", FECHA)
        assert salida.returncode == 0, salida.stderr
        combustible, fuente = leer(zona(tmp_path, "otra") / "combustible.tif")
        assert str(fuente.crs) == "EPSG:32630" and fuente.res == (100.0, 100.0)
        assert fuente.transform.c % 100 == 0 and fuente.transform.f % 100 == 0
        # La caja con 10 km por cada lado: ~ 20,9 × 20,6 km
        assert 205 <= fuente.width <= 215 and 202 <= fuente.height <= 212
        oeste, sur, este, norte = json.loads((zona(tmp_path, "otra") / "zona.json").read_text())["bbox"]
        assert oeste < -4.41 - 0.11 and este > -4.40 + 0.11 and sur < 40.455 - 0.089 and norte > 40.46 + 0.089

    def test_si_el_mfe_no_responde_no_deja_zona_y_dice_que_se_relance(self, lanzar, servicios, tmp_path):
        servicios.mfe_cae = True
        salida = lanzar()
        assert salida.returncode == 1
        assert "Mapa Forestal" in salida.stderr and "vuelve a lanzar" in salida.stderr
        assert "--combustible worldcover" in salida.stderr  # el plan B, que hay que pedir
        assert "Traceback" not in salida.stderr
        assert len(servicios.mfe) == 5  # el intento y los cuatro reintentos
        assert not (zona(tmp_path) / "zona.json").exists()  # sin zona.json, la app no la usa
        assert not list(zona(tmp_path).glob("*.tmp"))  # ni temporales a medias

    def test_la_cache_del_mfe_guarda_los_poligonos_y_se_reutiliza(self, lanzar, servicios, tmp_path):
        assert lanzar().returncode == 0
        with gzip.open(zona(tmp_path) / "mfe.jsonl.gz", "rt") as cache:
            assert len(cache.readlines()) == len(POLIGONOS)
        (zona(tmp_path) / "combustible.tif").unlink()
        servicios.mfe.clear()
        assert lanzar().returncode == 0
        assert servicios.mfe == []  # rehace el combustible sin red
        assert (zona(tmp_path) / "combustible.tif").exists()

    def test_con_el_plan_b_el_combustible_sale_de_worldcover_y_del_dosel_sin_pedir_el_mfe(
        self, lanzar, servicios, tmp_path
    ):
        salida = lanzar("--combustible", "worldcover")
        assert salida.returncode == 0, salida.stderr
        assert servicios.mfe == []
        combustible, _ = leer(zona(tmp_path) / "combustible.tif")
        # combustible_wc de R04: arbolado de 5 m o más, 7, y si no, 6; pastizal con 3 m o más, 2, y si no, 1
        esperado = np.zeros((11, 13), int)
        esperado[0:5, 0:6], esperado[5:9, 0:6] = 7, 6
        esperado[0:5, 6:13], esperado[5:9, 6:13] = 2, 1
        assert combustible.tolist() == esperado.tolist()  # y el agua, sin combustible
        metadatos = json.loads((zona(tmp_path) / "zona.json").read_text())
        assert metadatos["fuel"] == "worldcover" and "ETH" in metadatos["attribution"]
        assert "MITECO" not in metadatos["attribution"]

    def test_despues_del_plan_b_el_mfe_rehace_solo_el_combustible(self, lanzar, servicios, tmp_path):
        assert lanzar("--combustible", "worldcover").returncode == 0
        servicios.meteo.clear()
        assert lanzar().returncode == 0
        assert [int(q["startIndex"]) for q in servicios.mfe] == [0, 2, 4] and servicios.meteo == []
        combustible, _ = leer(zona(tmp_path) / "combustible.tif")
        assert combustible[3, 0] == 7 and combustible[3, 5] == 1  # el MFE: el modelo 7 y el cultivo
        assert json.loads((zona(tmp_path) / "zona.json").read_text())["fuel"] == "mfe"

    def test_si_el_mfe_corta_la_descarga_no_la_guarda_como_completa(self, lanzar, servicios, tmp_path):
        servicios.mfe_corta = True  # la segunda página llega vacía: faltan 3 de los 5 polígonos
        salida = lanzar()
        assert salida.returncode == 1 and "Traceback" not in salida.stderr
        assert "2 de los 5" in salida.stderr
        assert not (zona(tmp_path) / "mfe.jsonl.gz").exists() and not list(zona(tmp_path).glob("*.tmp"))

    def test_sin_ninguna_hoja_del_dosel_el_plan_b_no_sigue_a_ciegas(self, lanzar, tmp_path):
        copia = tmp_path / "scripts" / "descargar_propagacion.py"
        copia.write_text(copia.read_text().replace("ETH_GlobalCanopyHeight_10m_2020_{hoja}", "no_existe_{hoja}"))
        salida = lanzar("--combustible", "worldcover")
        assert salida.returncode == 1 and "dosel" in salida.stderr and "Traceback" not in salida.stderr
        assert not (zona(tmp_path) / "zona.json").exists()

    def test_si_la_rejilla_meteorologica_guardada_no_es_la_de_la_zona_la_vuelve_a_pedir(
        self, lanzar, servicios, tmp_path
    ):
        assert lanzar().returncode == 0
        ruta = zona(tmp_path) / "meteo.json"
        meteo = json.loads(ruta.read_text())
        ruta.write_text(json.dumps({**meteo, "lats": [la + 0.05 for la in meteo["lats"]]}))
        servicios.meteo.clear()
        assert lanzar().returncode == 0
        assert len(servicios.meteo) == 1
        assert json.loads(ruta.read_text())["lats"] == meteo["lats"]
