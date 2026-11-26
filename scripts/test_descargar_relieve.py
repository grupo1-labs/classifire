"""Pruebas de scripts/descargar_relieve.py: las cuentas (los doctests del script) y la orden entera contra un S3 falso
en local, que sirve hojas del Copernicus DEM sintéticas: COG como los del GLO-30 y los del GLO-90, con una montaña de
alturas conocidas (la del GLO-90, 100 m más alta, para ver dónde se usa cada una), y un 404 donde el Copernicus DEM no
tiene hoja (el mar).

La orden corre sobre una copia del script en un directorio temporal: sus escenas, su caché y su PMTiles quedan allí,
y no en data/external/. La copia pide las hojas al S3 falso y no espera entre reintentos. Se lanza con uv y las
dependencias del bloque PEP 723 del script, como la lanza el equipo.

Las pruebas de la orden (TestOrden) hacen los COG y leen el PMTiles con rasterio, numpy, Pillow y pmtiles, que vienen
con el script y no con pytest: `make test-scripts` lanza pytest sin ellos, y entonces se relanzan con las
dependencias del script.

    uv run --no-project --with pytest pytest -q scripts/test_descargar_relieve.py
"""

import doctest
import io
import json
import math
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import pairwise
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("descargar_relieve.py")
sys.path.insert(0, str(SCRIPT.parent))
import descargar_relieve  # noqa: E402

try:
    import numpy as np
    import rasterio
    from PIL import Image
    from pmtiles.reader import MmapSource, Reader
except ModuleNotFoundError:  # pytest sin las dependencias del script: TestOrden se relanza con ellas
    np = None

CIMA = (-4.30, 40.40)  # la cima de la montaña sintética, en (lon, lat): la escena de prueba es este punto
KM_LON, KM_LAT = 111.32 * math.cos(math.radians(CIMA[1])), 111.32  # km por grado, en la latitud de la cima
MAR = "N39_00_W004_00"  # la hoja que el S3 falso no tiene: la esquina sureste de la zona
MAS_90 = 100  # m que el GLO-90 sintético pone de más: así se ve de cuál sale cada altura
PENINSULA = (-0.6, 40.3, -0.5, 40.5)  # la caja de la Península en la copia: una pequeña, 300 km al este de la cima


def montaña(lon, lat):
    """Las alturas sintéticas, en m: una meseta a 600 m con una cima de 1.700 m, una campana de 5 km. Con números o
    con matrices de numpy."""
    km2 = ((lon - CIMA[0]) * KM_LON) ** 2 + ((lat - CIMA[1]) * KM_LAT) ** 2
    return 600 + 1100 * np.exp(-km2 / 50)


def test_cuentas():
    resultado = doctest.testmod(descargar_relieve)
    assert resultado.attempted > 0 and resultado.failed == 0


def test_las_pruebas_de_la_orden_corren_con_las_dependencias_del_script():
    if np is not None:
        pytest.skip("ya corren en este entorno")
    dependencias = json.loads(re.search(r"^# dependencies = (\[.*\])$", SCRIPT.read_text(), re.M)[1])
    con = [arg for dependencia in dependencias for arg in ("--with", dependencia)]
    orden = ["uv", "run", "--no-project", "-q", "--with", "pytest", *con, "pytest", "-q", f"{__file__}::TestOrden"]
    salida = subprocess.run(orden, capture_output=True, text=True, timeout=900)
    assert salida.returncode == 0, salida.stdout + salida.stderr
    assert "skipped" not in salida.stdout, f"al script le falta alguna dependencia: {dependencias}"


class S3:
    """El S3 falso del Copernicus DEM, del GLO-30 y del GLO-90: da el COG de cada hoja que tiene, {"30:hoja": datos} o
    {"90:hoja": datos}, y un 404 a las demás, como el de AWS con el mar; si `falla("30:hoja")`, un 503. Apunta cada
    hoja pedida, como "30:hoja" o "90:hoja"."""

    def __init__(self, cogs):
        self.pedidas = []
        self.falla = lambda hoja: False
        s3 = self

        class Peticion(BaseHTTPRequestHandler):
            def do_GET(self):
                codigo, nombre = re.search(r"COG_(10|30)_(\w+?)_DEM\.tif$", self.path).groups()
                hoja = f"{30 if codigo == '10' else 90}:{nombre}"
                s3.pedidas.append(hoja)
                falla = s3.falla(hoja)
                datos = None if falla else cogs.get(hoja)
                self.send_response(503 if falla else 200 if datos else 404)
                self.send_header("Content-Length", str(len(datos or b"")))
                self.end_headers()
                self.wfile.write(datos or b"")

            def log_message(self, *args):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Peticion)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.servidor.server_port}"


def cog(hoja, carpeta, n=600, mas=0):
    """La hoja `hoja` (p. ej., N40_00_W005_00), sintética: un COG de 1° × 1° con las alturas de `montaña` y `mas`
    metros, en float32 y con los píxeles centrados en las esquinas, como los del Copernicus DEM (AREA_OR_POINT=Point),
    pero con n × n píxeles: el GLO-30, a 6" (600) y no a 1", y el GLO-90, a 30" (120) y no a 3", para que la prueba
    vaya rápida."""
    from rasterio.shutil import copy
    from rasterio.transform import from_origin

    lat0 = int(hoja[1:3]) * (1 if hoja[0] == "N" else -1)
    lon0 = int(hoja[8:11]) * (1 if hoja[7] == "E" else -1)
    paso = 1 / n
    centros = np.arange(n) * paso
    alturas = (montaña(lon0 + centros[np.newaxis, :], lat0 + 1 - centros[:, np.newaxis]) + mas).astype("float32")
    perfil = {"driver": "GTiff", "width": n, "height": n, "count": 1, "dtype": "float32", "crs": "EPSG:4326",
              "transform": from_origin(lon0 - paso / 2, lat0 + 1 + paso / 2, paso, paso)}
    borrador, ruta = carpeta / f"{hoja}-{n}.borrador.tif", carpeta / f"{hoja}-{n}.tif"
    with rasterio.open(borrador, "w", **perfil) as destino:
        destino.write(alturas, 1)
        destino.update_tags(AREA_OR_POINT="Point")
    copy(borrador, ruta, driver="COG", compress="DEFLATE")
    return ruta.read_bytes()


@pytest.fixture(scope="session")
def cogs(tmp_path_factory):
    """Las hojas que toca la zona de prueba, menos la del mar: las cuatro del GLO-30 (el detalle, 50 km alrededor) y
    las quince del GLO-90 (el relieve amplio, 150 km alrededor)."""
    carpeta = tmp_path_factory.mktemp("glo")
    glo30 = ["N39_00_W005_00", "N40_00_W005_00", "N40_00_W004_00"]
    glo90 = [f"N{lat}_00_W{lon:03d}_00" for lat in (39, 40, 41) for lon in range(3, 8)]
    return {
        **{f"30:{hoja}": cog(hoja, carpeta) for hoja in glo30},
        **{f"90:{hoja}": cog(hoja, carpeta, 120, MAS_90) for hoja in glo90 if hoja != MAR},
    }


@pytest.fixture
def s3(cogs):
    servicio = S3(cogs)
    yield servicio
    servicio.servidor.shutdown()


@pytest.fixture
def lanzar(tmp_path, s3):
    """La orden sobre la copia, con una escena de la zona de prueba de una caja mínima, un punto: la cima."""
    copia = tmp_path / "scripts" / "descargar_relieve.py"
    copia.parent.mkdir()
    texto = SCRIPT.read_text()
    for viejo, nuevo in (
        ("https://copernicus-dem-30m.s3.amazonaws.com", s3.url),
        ("https://copernicus-dem-90m.s3.amazonaws.com", s3.url),
        ("ESPERAS = (2, 4, 8, 16)", "ESPERAS = (0,) * 4"),
        (f"PENINSULA = {descargar_relieve.PENINSULA}", f"PENINSULA = {PENINSULA}"),
    ):
        assert viejo in texto
        texto = texto.replace(viejo, nuevo)
    copia.write_text(texto)
    escena = tmp_path / "data" / "external" / "sentinel2" / "zona-de-prueba" / "escena"
    escena.mkdir(parents=True)
    (escena / "metadatos.json").write_text(json.dumps({"bbox_wgs84": [*CIMA, *CIMA]}))

    def orden(*args):
        return subprocess.run(["uv", "run", "-q", str(copia), *args], capture_output=True, text=True, timeout=300)

    return orden


@pytest.fixture
def relieve(tmp_path):
    """Lee el PMTiles de la copia: su cabecera, sus metadatos y la altura de un punto en un zoom, decodificada como
    la decodifica MapLibre (Terrarium: R × 256 + G + B / 256 − 32768)."""

    class Relieve:
        def __init__(self):
            self.archivo = (tmp_path / "data" / "external" / "relieve" / "relieve.pmtiles").open("rb")
            self.lector = Reader(MmapSource(self.archivo))
            self.cabecera, self.metadatos = self.lector.header(), self.lector.metadata()

        def hay(self, lon, lat, z):
            """Si el PMTiles tiene la tesela del zoom z que contiene el punto."""
            return self.lector.get(z, *descargar_relieve.tesela(lon, lat, z)) is not None

        def tesela(self, z, x, y):
            datos = self.lector.get(z, x, y)
            assert datos, f"falta la tesela {z}/{x}/{y}"
            rgb = np.asarray(Image.open(io.BytesIO(datos)).convert("RGB")).astype("float64")
            return rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768

        def punto(self, lon, lat, z):
            """La altura del píxel de la tesela del zoom z que contiene el punto, y el centro de ese píxel."""
            n = 2**z * 256
            px, py = (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
            alturas = self.tesela(z, int(px // 256), int(py // 256))
            centro_lon = (math.floor(px) + 0.5) / n * 360 - 180
            centro_lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (math.floor(py) + 0.5) / n))))
            return alturas[int(py % 256), int(px % 256)], (centro_lon, centro_lat)

    leidos = []

    def leer():
        leidos.append(Relieve())
        return leidos[-1]

    yield leer
    for leido in leidos:
        leido.archivo.close()


@pytest.mark.skipif(np is None, reason="sin las dependencias del script: se relanzan con ellas")
class TestOrden:
    def test_el_pmtiles_da_en_terrarium_las_alturas_del_glo30_de_z0_a_z12(self, lanzar, relieve):
        salida = lanzar()
        assert salida.returncode == 0, salida.stderr
        leido = relieve()
        assert (leido.cabecera["min_zoom"], leido.cabecera["max_zoom"]) == (0, 12)
        assert leido.cabecera["tile_type"].name == "PNG"
        assert leido.metadatos["encoding"] == "terrarium"
        assert "Copernicus" in leido.metadatos["attribution"]
        # En la cima y en su ladera, a 5 km (donde más pendiente tiene: 0,13 m por metro), la altura del centro del
        # píxel: un desfase de 10 m en el mapa ya se saldría del margen.
        for lon, lat in (CIMA, (CIMA[0] + 5 / KM_LON, CIMA[1]), (CIMA[0], CIMA[1] - 5 / KM_LAT)):
            altura, centro = leido.punto(lon, lat, 12)
            assert altura == pytest.approx(montaña(*centro), abs=1), (lon, lat)
        assert leido.punto(*CIMA, 12)[0] == pytest.approx(1700, abs=1)
        # Al cuarto de metro: en la ladera, las alturas tienen los cuatro cuartos, y nada más fino
        x, y = descargar_relieve.tesela(CIMA[0] + 5 / KM_LON, CIMA[1], 12)
        assert set(np.unique(leido.tesela(12, x, y) % 1)) == {0, 0.25, 0.5, 0.75}
        # Más lejos, cada zoom de debajo es la media del de encima: a z10, un píxel de ~120 m
        assert leido.punto(*CIMA, 10)[0] == pytest.approx(1700, abs=3)
        # Donde el Copernicus DEM no tiene hoja (el mar), 0 m. Con tierra, aquí, en el fundido del borde, unos 690 m.
        assert leido.punto(-3.95, 39.995, 12)[0] == 0

    def test_en_el_borde_del_detalle_el_glo30_se_funde_en_s_con_el_amplio_sin_zanja_ni_muro(self, lanzar, relieve):
        assert lanzar().returncode == 0
        leido = relieve()
        este = CIMA[0] + 50 / KM_LON  # el detalle llega 50 km más allá de la escena

        def dentro(km, z=12):  # la altura a `km` del borde este, hacia dentro, a la latitud de la cima
            return leido.punto(este - km / KM_LON, CIMA[1], z)[0]

        assert dentro(25) == pytest.approx(600, abs=1)  # antes del fundido, la meseta del GLO-30
        assert dentro(10) == pytest.approx(600 + MAS_90 / 2, abs=3)  # a mitad del fundido, la mitad de cada uno
        assert dentro(0.1) == pytest.approx(600 + MAS_90, abs=1)  # en el borde, el relieve amplio
        # Sin zanja ni muro: cada 100 m cambia como mucho 1,5 m (la pendiente más fuerte de la S), siempre hacia arriba
        perfil = [dentro(decimas / 10) for decimas in range(260, 0, -1)]  # de 26 km dentro al borde
        assert max(b - a for a, b in pairwise(perfil)) < 1.5
        assert min(b - a for a, b in pairwise(perfil)) > -0.5
        assert dentro(10, 10) == pytest.approx(600 + MAS_90 / 2, abs=5)  # z10 y z11 reducen z12: lo mismo

    def test_el_detalle_va_de_z10_a_z12_cerca_de_la_zona_y_el_amplio_de_z0_a_z9_hasta_150_km(self, lanzar, relieve):
        assert lanzar().returncode == 0
        leido = relieve()
        lejos = (CIMA[0] + 100 / KM_LON, CIMA[1])  # 100 km al este: fuera del detalle, dentro del relieve amplio
        assert not any(leido.hay(*lejos, z) for z in (10, 11, 12))  # la web amplía la de z9 (un 404 de su protocolo)
        assert leido.punto(*lejos, 9)[0] == pytest.approx(600 + MAS_90, abs=1)  # la meseta del GLO-90
        assert leido.punto(*CIMA, 9)[0] == pytest.approx(1700 + MAS_90, abs=60)  # z9 sale del GLO-90, también aquí
        # La caja del PMTiles es la del relieve amplio: la escena y 150 km
        oeste, sur = leido.cabecera["min_lon_e7"] / 1e7, leido.cabecera["min_lat_e7"] / 1e7
        assert ((CIMA[0] - oeste) * KM_LON, (CIMA[1] - sur) * KM_LAT) == pytest.approx((150, 150), abs=0.5)
        assert leido.metadatos["orla_amplia_km"] == 150

    def test_el_relieve_amplio_cubre_ademas_la_peninsula_aunque_no_haya_escenas_alli(self, lanzar, relieve):
        assert lanzar().returncode == 0
        leido = relieve()
        assert leido.hay(-0.55, 40.4, 9)  # en la caja de la Península (en la copia, una pequeña)
        assert not leido.hay(-1.6, 40.4, 9)  # entre ella y los 150 km de la zona, nada
        assert leido.cabecera["max_lon_e7"] / 1e7 == pytest.approx(-0.5)

    def test_el_relieve_amplio_baja_en_s_hasta_0_m_en_sus_ultimos_20_km_sin_muro(self, lanzar, relieve):
        assert lanzar().returncode == 0
        leido = relieve()
        oeste = CIMA[0] - 150 / KM_LON  # el relieve amplio llega 150 km más allá de la escena

        def dentro(km):  # la altura a `km` del borde oeste, hacia dentro, a z9 (~230 m por píxel)
            return leido.punto(oeste + km / KM_LON, CIMA[1], 9)[0]

        assert dentro(30) == pytest.approx(600 + MAS_90, abs=1)
        assert dentro(10) == pytest.approx((600 + MAS_90) / 2, abs=10)
        assert dentro(0.2) < 2 and dentro(-1) == 0  # en el borde, 0 m, y fuera, también
        perfil = [dentro(km / 2) for km in range(50, -3, -1)]  # de 25 km dentro a 1 km fuera, cada 500 m
        assert min(a - b for a, b in pairwise(perfil)) > -0.5  # baja siempre: sin muro
        # En la esquina, redondeada: a 3 km de los dos bordes, 0 m
        assert leido.punto(oeste + 3 / KM_LON, CIMA[1] + (150 - 3) / KM_LAT, 9)[0] < 2

    def test_al_relanzar_no_pide_nada_ni_el_mar_y_rehace_el_pmtiles_sin_red(self, lanzar, s3, cogs):
        assert lanzar().returncode == 0
        # Cada hoja, una vez: también las del mar, y la de la caja de la Península (en la copia, sin datos: el mar)
        assert sorted(s3.pedidas) == sorted([*cogs, f"30:{MAR}", f"90:{MAR}", "90:N40_00_W001_00"])
        s3.pedidas.clear()
        salida = lanzar()
        assert salida.returncode == 0, salida.stderr
        assert s3.pedidas == []

    @pytest.mark.parametrize("hoja", ["30:N40_00_W005_00", "90:N41_00_W007_00"])
    def test_si_una_hoja_no_baja_no_escribe_el_pmtiles_y_al_relanzar_solo_pide_esa(self, lanzar, s3, tmp_path, hoja):
        s3.falla = lambda pedida: pedida == hoja
        salida = lanzar()
        assert salida.returncode == 1
        glo, nombre = hoja.split(":")
        assert f"{nombre} del GLO-{glo}" in salida.stderr and "vuelve a lanzar" in salida.stderr
        assert "Traceback" not in salida.stderr
        assert s3.pedidas.count(hoja) == 5  # el intento y los cuatro reintentos
        # Sin esa hoja, el relieve tendría un pozo a 0 m
        assert not (tmp_path / "data" / "external" / "relieve" / "relieve.pmtiles").exists()

        s3.falla, s3.pedidas[:] = (lambda pedida: False), []
        assert lanzar().returncode == 0
        assert s3.pedidas == [hoja]

    def test_con_bbox_suma_otra_zona_a_las_de_las_escenas(self, lanzar, relieve):
        salida = lanzar("--bbox", "-4.80", "40.90", "-4.70", "41.00")
        assert salida.returncode == 0, salida.stderr
        leido = relieve()
        # La zona nueva, a ~70 km de la cima, en su meseta: sin --bbox quedaría fuera del relieve
        assert leido.punto(-4.75, 40.95, 12)[0] == pytest.approx(600, abs=1)
        assert leido.punto(*CIMA, 12)[0] == pytest.approx(1700, abs=1)  # y la de la escena sigue
        # Cada zona, con la caja del relieve: la de la imagen con 50 km más por cada lado
        zonas = leido.metadatos["zonas"]
        assert zonas.keys() == {"zona-de-prueba", "bbox -4.8 40.9 -4.7 41"}
        assert zonas["bbox -4.8 40.9 -4.7 41"] == pytest.approx([-5.395, 40.451, -4.105, 41.449], abs=1e-3)
        assert (leido.metadatos["orla_km"], leido.metadatos["fundido_km"]) == (50, 20)
        # Y su relieve amplio: 100 km al norte de la zona nueva, fuera del de la otra, la meseta del GLO-90
        assert leido.punto(-4.75, 40.95 + 100 / KM_LAT, 9)[0] == pytest.approx(600 + MAS_90, abs=1)

    def test_comprobar_da_la_altura_del_centro_de_cada_zona_y_sin_pmtiles_dice_como_crearlo(self, lanzar):
        sin = lanzar("--comprobar")
        assert sin.returncode == 1
        assert "uv run scripts/descargar_relieve.py" in sin.stderr and "Traceback" not in sin.stderr
        assert lanzar().returncode == 0
        con = lanzar("--comprobar")
        assert con.returncode == 0, con.stdout + con.stderr
        assert re.search(r"zona-de-prueba z12/\d+/\d+: 1700 m en el centro", con.stdout), con.stdout
        assert re.search(r"zona-de-prueba z9/\d+/\d+: 700 m a 100 km al norte", con.stdout), con.stdout

    def test_un_bbox_al_reves_o_fuera_del_mapa_no_se_acepta(self, lanzar, s3):
        for caja in (("-4.95", "40.60", "-4.05", "40.15"), ("-4.95", "40.15", "-4.05", "95")):  # norte y sur cambiados
            salida = lanzar("--bbox", *caja)
            assert salida.returncode == 2 and "--bbox" in salida.stderr, (caja, salida.stderr)
        assert s3.pedidas == []
