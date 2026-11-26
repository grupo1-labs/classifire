"""Pruebas de scripts/descargar_fondo.py: las cuentas de teselas (los doctests del script), las imágenes (la
reducción de cuatro teselas a una y la transparencia del borde) y la orden entera contra un WMTS falso en local.

La orden corre sobre una copia del script en un directorio temporal: sus escenas, su caché, su PMTiles y sus
teselas para la web quedan allí, y no en data/external/ ni en frontend/public/. La copia pide las teselas al WMTS
falso y no espera entre reintentos. Se lanza con uv y las dependencias del bloque PEP 723 del script, como la lanza
el equipo.

Las pruebas de las imágenes (TestImagenes) leen las teselas con Pillow, que viene con el script y no con pytest:
`make test-scripts` lanza pytest sin él, y entonces se relanzan con las dependencias del script.

    uv run --no-project --with pytest pytest -q scripts/test_descargar_fondo.py
"""

import doctest
import io
import json
import math
import re
import subprocess
import sys
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

SCRIPT = Path(__file__).with_name("descargar_fondo.py")
sys.path.insert(0, str(SCRIPT.parent))
import descargar_fondo  # noqa: E402

try:
    from PIL import Image
except ModuleNotFoundError:  # pytest sin las dependencias del script: TestImagenes se relanza con ellas
    Image = None


def test_cuentas_de_teselas():
    resultado = doctest.testmod(descargar_fondo)
    assert resultado.attempted > 0 and resultado.failed == 0


@pytest.mark.skipif(Image is None, reason="sin Pillow: se relanzan con las dependencias del script")
class TestImagenes:
    def test_cuatro_teselas_se_reducen_a_una_sin_oscurecer_el_borde_y_lo_que_falta_queda_transparente(self):
        verde = Image.new("RGBA", (256, 256), (40, 160, 60, 255))
        # Naranja hasta la columna 129, y transparente (negro por debajo) a su derecha: el borde cae a mitad de
        # un bloque de 2 × 2 píxeles, que la reducción mezcla.
        naranja = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        naranja.paste((200, 120, 40, 255), (0, 0, 129, 256))
        tesela = descargar_fondo.reducir({(0, 0): verde, (1, 0): naranja, (0, 1): verde})  # falta la (1, 1)

        assert (tesela.size, tesela.mode) == ((256, 256), "RGBA")
        assert tesela.getpixel((64, 64)) == tesela.getpixel((64, 192)) == (40, 160, 60, 255)
        assert tesela.getpixel((160, 64)) == (200, 120, 40, 255)
        assert tesela.getpixel((192, 192))[3] == 0  # lo que falta, transparente: no negro
        # En el borde de la naranja, lo medio transparente sigue siendo naranja: sin premultiplicar, la mezcla
        # con el negro de debajo de lo transparente lo oscurecería (un halo oscuro sobre el relieve).
        borde = [tesela.getpixel((x, 64)) for x in range(184, 202)]
        medio = [p for p in borde if 32 <= p[3] < 255]
        assert medio and all(abs(c - n) <= 10 for p in medio for c, n in zip(p[:3], (200, 120, 40), strict=True))

    def test_la_ortofoto_se_disuelve_en_los_ultimos_10_km_en_s_y_con_las_esquinas_redondeadas(self):
        caja = (-4.6, 40.1, -4.0, 40.5)  # unos 51 × 44 km
        km_lon, km_lat = 111.32 * math.cos(math.radians(40.3)), 111.32  # km por grado, en el centro

        def dentro(km):  # la opacidad a `km` del borde este, hacia dentro, a media altura
            return descargar_fondo.alfa(caja[2] - km / km_lon, 40.3, [caja])

        assert dentro(-1) == 0 and dentro(0) == pytest.approx(0, abs=1e-6)  # en el borde y fuera, transparente
        assert dentro(5) == pytest.approx(0.5, abs=0.01)
        assert dentro(1) < 0.05 and dentro(9) > 0.95  # en S, arranca y acaba despacio: en línea recta, 0,1 y 0,9
        assert dentro(10) == pytest.approx(1) and dentro(20) == 1
        # A 3 km de los dos bordes de la esquina: en ángulo recto, como a 3 km de un borde (~0,2); con la esquina
        # redondeada (10 km de radio), casi en el borde.
        esquina = descargar_fondo.alfa(caja[2] - 3 / km_lon, caja[3] - 3 / km_lat, [caja])
        assert esquina < 0.01 and dentro(3) > 0.15
        # Con dos zonas, en cada punto, la más opaca: aquí, la otra
        assert descargar_fondo.alfa(-3.7, 40.3, [caja, (-4.0, 40.1, -3.4, 40.5)]) == 1

    def test_en_el_pmtiles_el_borde_se_disuelve_y_fuera_es_transparente_a_cualquier_zoom(self, lanzar, tmp_path):
        from pmtiles.reader import MmapSource, Reader

        assert lanzar().returncode == 0
        km_lon = 111.32 * math.cos(math.radians(40.4))
        with (tmp_path / "data" / "external" / "fondo" / "pnoa.pmtiles").open("rb") as f:
            lector = Reader(MmapSource(f))

            def pixel(km_al_este, km_al_norte, z):  # el píxel a tantos km de la escena (un punto), en el zoom z
                n = 2**z * 256
                px = (-4.3 + km_al_este / km_lon + 180) / 360 * n
                lat = math.radians(40.4 + km_al_norte / 111.32)
                py = (1 - math.asinh(math.tan(lat)) / math.pi) / 2 * n
                datos = lector.get(z, int(px // 256), int(py // 256))
                return Image.open(io.BytesIO(datos)).convert("RGBA").getpixel((int(px % 256), int(py % 256)))

            def con_su_color(p):  # el de la tesela del WMTS falso, con lo poco que lo mueven el JPEG y el WebP
                return all(abs(c - n) <= 4 for c, n in zip(p[:3], (69, 73, 60), strict=True))

            for z in (14, 12, 10):
                centro = pixel(0, 0, z)
                assert centro[3] == 255 and con_su_color(centro), z
                # A mitad del fundido, que va de 3 a 13 km: medio transparente y sin oscurecerse, en cada dirección
                for este, norte in ((8, 0), (-8, 0), (0, 8), (0, -8)):
                    mitad = pixel(este, norte, z)
                    assert 115 < mitad[3] < 141 and con_su_color(mitad), (z, este, norte, mitad)
                assert pixel(14, 0, z)[3] == 0, z  # pasada la orla, en una tesela de la zona: transparente, no negro

    def test_las_hojas_del_mosaico_se_igualan_sin_tocar_el_paisaje(self):
        """Dos hojas, la de la derecha un 30 % más clara, con la misma textura; la referencia, de una sola pasada,
        sin el salto. Tras la corrección, el salto entre hojas baja del 3 % y la textura de dentro sigue igual."""
        import numpy as np

        textura = 1 + 0.2 * np.sin(np.arange(80) / 3)[None, :, None] * np.cos(np.arange(80) / 5)[:, None, None]
        pnoa = np.repeat(100.0 * textura, 3, axis=2)
        pnoa[:, 40:] *= 1.3
        referencia = np.repeat(110.0 * textura, 3, axis=2)
        todo = np.ones((80, 80), bool)
        salida = np.exp(np.log(pnoa + 8) + descargar_fondo.igualar_hojas(pnoa, todo, referencia, todo)) - 8
        # El salto, en franjas de 6 px a 3 px del borde (el filtro va a media resolución: lo difumina un píxel), lejos
        # de los bordes de arriba y abajo.
        izquierda, derecha = salida[20:60, 31:37, 0].mean(), salida[20:60, 43:49, 0].mean()
        antes = pnoa[20:60, 43:49, 0].mean() / pnoa[20:60, 31:37, 0].mean()
        assert abs(derecha / izquierda - 1) < 0.03 < abs(antes - 1)
        # La textura de dentro de cada hoja: la misma variación relativa.
        assert np.std(salida[20:60, 5:30, 0]) / np.mean(salida[20:60, 5:30, 0]) == pytest.approx(
            np.std(pnoa[20:60, 5:30, 0]) / np.mean(pnoa[20:60, 5:30, 0]), rel=0.15
        )

    def test_la_correccion_de_la_web_va_en_la_malla_de_z14_y_en_8_bits(self, monkeypatch):
        """El campo de una zona de la web, el que corrige en el navegador las teselas del IGN desde z14: el de
        la primera corrección que llega a cada tesela de z14, en su malla, y en 8 bits (128 + c / ESCALA_CORRECCION);
        128 donde no llega ninguna."""
        import numpy as np

        S = 256 // descargar_fondo.DIVISOR_TONO
        campo = np.zeros((2 * S, 2 * S, 3), np.float32)
        campo[:, :S] = 0.1  # la columna de teselas x = 100, un 10,5 % más clara
        campo[:, S:, 0] = -0.05  # la x = 101, algo menos roja
        monkeypatch.setattr(descargar_fondo, "CORRECCIONES", [descargar_fondo.Correccion(100, 200, campo)])
        todas = [(14, x, y) for x in (99, 100, 101) for y in (200, 201)]
        x0, y0, codigo = descargar_fondo.campo_web(todas)
        assert (x0, y0) == (99, 200) and codigo.shape == (2 * S, 3 * S, 3) and codigo.dtype == np.uint8
        assert (codigo[:, :S] == 128).all()  # a la x = 99 no llega ninguna corrección
        assert (codigo[:, S : 2 * S] == 128 + 20).all()  # 0,1 / 0,005
        assert (codigo[:, 2 * S :, 0] == 128 - 10).all() and (codigo[:, 2 * S :, 1:] == 128).all()
        assert descargar_fondo.campo_web([(14, 5, 5)]) is None
        # En WebP con pérdida, casi igual: lejos de los saltos del campo, a 3 niveles (1,5 %) o menos, como el p99 de
        # los campos de verdad.
        leido = np.asarray(Image.open(io.BytesIO(descargar_fondo.webp_campo(codigo))).convert("RGB"), np.int16)
        assert leido.shape == codigo.shape
        error = np.abs(leido - codigo)
        assert error[4:-4, 4 : S - 4].max() <= 3 and error[4:-4, S + 4 : 2 * S - 4].max() <= 3

    def test_una_nube_de_la_referencia_no_se_calca_en_la_ortofoto(self):
        """Donde la referencia no vale (una nube, por su SCL), la corrección sale de alrededor: no la copia."""
        import numpy as np

        pnoa = np.full((80, 80, 3), 100.0)
        referencia = pnoa.copy()
        referencia[30:50, 30:50] = 250.0  # la nube, blanca
        valida = np.ones((80, 80), bool)
        valida[28:52, 28:52] = False
        C = descargar_fondo.igualar_hojas(pnoa, np.ones((80, 80), bool), referencia, valida)
        assert np.abs(C[30:50, 30:50]).max() < 0.02


def test_las_pruebas_de_imagenes_corren_con_las_dependencias_del_script():
    if Image is not None:
        pytest.skip("ya corren en este entorno")
    dependencias = json.loads(re.search(r"^# dependencies = (\[.*\])$", SCRIPT.read_text(), re.M)[1])
    con = [arg for dependencia in dependencias for arg in ("--with", dependencia)]
    orden = ["uv", "run", "--no-project", "-q", "--with", "pytest", *con, "pytest", "-q", f"{__file__}::TestImagenes"]
    salida = subprocess.run(orden, capture_output=True, text=True, timeout=600)
    assert salida.returncode == 0, salida.stdout + salida.stderr
    assert "skipped" not in salida.stdout, f"el script no trae Pillow: {dependencias}"


class WMTS:
    """El WMTS falso: da el mismo JPEG por tesela, o un 502 si `falla(z, x, y)`. Apunta cada tesela pedida y el
    User-Agent con que la piden."""

    def __init__(self, jpeg):
        self.pedidas, self.agentes = [], set()
        self.falla = lambda z, x, y: False
        wmts = self

        class Peticion(BaseHTTPRequestHandler):
            def do_GET(self):
                q = parse_qs(urlparse(self.path).query)
                tesela = tuple(int(q[clave][0]) for clave in ("TILEMATRIX", "TILECOL", "TILEROW"))
                wmts.pedidas.append(tesela)
                wmts.agentes.add(self.headers["User-Agent"])
                falla = wmts.falla(*tesela)
                self.send_response(502 if falla else 200)
                self.end_headers()
                self.wfile.write(b"<error/>" if falla else jpeg)

            def log_message(self, *args):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Peticion)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.servidor.server_port}/wmts"


@pytest.fixture(scope="session")
def jpeg():
    """Una tesela JPEG de 256 × 256 del color medio de la ortofoto, que el script abre. La hace Pillow en su propio
    entorno: pytest puede no tenerlo."""
    codigo = (
        "import io, sys; from PIL import Image; b = io.BytesIO(); "
        "Image.new('RGB', (256, 256), (69, 73, 60)).save(b, 'JPEG'); sys.stdout.buffer.write(b.getvalue())"
    )
    orden = ["uv", "run", "--no-project", "-q", "--with", "pillow", "python", "-c", codigo]
    return subprocess.run(orden, capture_output=True, check=True, timeout=120).stdout


@pytest.fixture
def wmts(jpeg):
    servicio = WMTS(jpeg)
    yield servicio
    servicio.servidor.shutdown()


@pytest.fixture
def lanzar(tmp_path, wmts):
    """La orden sobre la copia, con una escena de la Sierra Oeste de una caja mínima, un punto: con su orla de 13 km,
    15 × 15 = 225 teselas a z14."""
    copia = tmp_path / "scripts" / "descargar_fondo.py"
    copia.parent.mkdir()
    texto = SCRIPT.read_text()
    for viejo, nuevo in (("https://www.ign.es/wmts/pnoa-ma", wmts.url), ("ESPERAS = (2, 4, 8, 16)", "ESPERAS = (0,) * 4")):
        assert viejo in texto
        texto = texto.replace(viejo, nuevo)
    copia.write_text(texto)
    escena = tmp_path / "data" / "external" / "sentinel2" / "sierra-oeste-2026" / "escena"
    escena.mkdir(parents=True)
    (escena / "metadatos.json").write_text(json.dumps({"bbox_wgs84": [-4.3, 40.4, -4.3, 40.4]}))

    def orden(*args, web_max=None, cambios=()):
        if web_max is not None or cambios:  # sin ellos, la copia como está: una prueba puede haberla cambiado
            nuevo = texto
            for viejo, por in cambios:  # (texto, por cuál) en la copia del script
                assert viejo in nuevo
                nuevo = nuevo.replace(viejo, por)
            if web_max is not None:  # lo que caben en el repo las teselas de la web
                nuevo = re.sub(r"^WEB_MAX = .*$", f"WEB_MAX = {web_max}", nuevo, flags=re.M)
            copia.write_text(nuevo)
        # uv lee el bloque PEP 723 de la copia. --with-requirements con un .py no lo entiende un uv antiguo (0.5).
        uv = ["uv", "run", "-q", str(copia)]
        return subprocess.run([*uv, *args], capture_output=True, text=True, timeout=120)

    return orden


def test_del_ign_solo_pide_z14_y_los_zooms_de_debajo_los_construye_reduciendola(wmts, lanzar):
    salida = lanzar()
    assert salida.returncode == 0, salida.stderr
    # Por debajo de z14, el IGN sirve otra imagen (Sentinel-2) de otros colores
    assert len(wmts.pedidas) == 225 and {z for z, _, _ in wmts.pedidas} == {14}
    comprobacion = lanzar("--comprobar")
    assert comprobacion.returncode == 0, comprobacion.stdout
    assert "de z0 a z14" in comprobacion.stdout


def test_una_tesela_que_falla_no_para_las_demas_y_al_relanzar_solo_se_pide_esa(wmts, lanzar, tmp_path):
    centro = (14, *descargar_fondo.tesela(-4.3, 40.4, 14))
    wmts.falla = lambda *t: t == centro
    primera = lanzar()
    assert primera.returncode == 1
    assert "sin 1 de 225 teselas" in primera.stderr
    veces = Counter(wmts.pedidas)
    assert veces.pop(centro) == 5  # el intento y los cuatro reintentos
    assert len(veces) == 224 and set(veces.values()) == {1}
    assert wmts.agentes == {descargar_fondo.AGENTE}
    web = tmp_path / "frontend" / "public" / "fondo"
    assert not web.exists()  # incompleto, no se deja para la web

    wmts.falla, wmts.pedidas[:] = (lambda z, x, y: False), []
    segunda = lanzar()
    assert segunda.returncode == 0, segunda.stderr
    assert wmts.pedidas == [centro]
    assert web.exists()

    comprobacion = lanzar("--comprobar")
    assert comprobacion.returncode == 0, comprobacion.stdout
    assert f"atribución: {descargar_fondo.ATRIBUCION}" in comprobacion.stdout


def test_a_la_web_va_solo_la_zona_de_la_galeria_de_z9_a_z13_en_webp_en_su_carpeta_con_el_indice(lanzar, tmp_path):
    web = tmp_path / "frontend" / "public" / "fondo"
    (web / "9" / "0").mkdir(parents=True)
    (web / "9" / "0" / "0.webp").write_bytes("de una zona que ya no está".encode())

    def en_la_web():
        return {p.relative_to(web): p.read_bytes() for p in web.rglob("*") if p.is_file()}

    assert lanzar().returncode == 0
    archivos = en_la_web()
    teselas = [ruta for ruta in archivos if ruta.suffix == ".webp"]
    assert Path("9/0/0.webp") not in archivos  # la carpeta se rehace entera
    assert {ruta.parts[0] for ruta in teselas} == {"sierra-oeste-2026"}
    assert {int(ruta.parts[1]) for ruta in teselas} == {9, 10, 11, 12, 13}
    assert all(archivos[ruta][8:12] == b"WEBP" for ruta in teselas)
    assert len(archivos) == len(teselas) + 1
    indice = json.loads(archivos[Path("zonas.json")])
    assert indice["attribution"] == descargar_fondo.ATRIBUCION
    [zona] = indice["zonas"]
    assert zona["zona"] == "sierra-oeste-2026"
    assert zona["tiles"] == ["/fondo/sierra-oeste-2026/{z}/{x}/{y}.webp"]
    assert (zona["minzoom"], zona["maxzoom"]) == (9, 13)
    # La escena, un punto, con su orla de 13 km: ±0,153° de longitud y ±0,117° de latitud
    assert zona["bounds"] == pytest.approx([-4.453, 40.283, -4.147, 40.517], abs=1e-3)

    # Otra zona, a 21 km al este: su orla se solapa con la de la galería. Va al PMTiles y no asoma en la web,
    # que se queda igual byte a byte (si asomara, el borde de la web cortaría en seco donde acaban sus teselas).
    otra = tmp_path / "data" / "external" / "sentinel2" / "tres-cantos-2025" / "escena"
    otra.mkdir(parents=True)
    (otra / "metadatos.json").write_text(json.dumps({"bbox_wgs84": [-4.05, 40.4, -4.05, 40.4]}))
    assert lanzar().returncode == 0
    assert en_la_web() == archivos
    comprobacion = lanzar("--comprobar")
    assert comprobacion.returncode == 0 and "tres-cantos-2025 z14" in comprobacion.stdout, comprobacion.stdout


def test_cada_zona_de_la_web_va_con_su_caja_y_sin_las_teselas_de_la_caja_que_las_une(lanzar, tmp_path):
    """Con Niebla y la Sierra Oeste, a 400 km: si fueran en una sola caja, la web pediría las teselas de toda la
    caja que las une. Niebla, aquí con la caja de su escena (un punto), para que sean pocas teselas."""
    copia = tmp_path / "scripts" / "descargar_fondo.py"
    texto = copia.read_text()
    viejo = '"niebla-2026": (-6.8413, 37.3996, -6.479, 37.5774),'
    assert viejo in texto
    copia.write_text(texto.replace(viejo, '"niebla-2026": None,'))
    escena = tmp_path / "data" / "external" / "sentinel2" / "niebla-2026" / "escena"
    escena.mkdir(parents=True)
    (escena / "metadatos.json").write_text(json.dumps({"bbox_wgs84": [-6.6, 37.5, -6.6, 37.5]}))

    assert lanzar().returncode == 0
    web = tmp_path / "frontend" / "public" / "fondo"
    cajas = {z["zona"]: z["bounds"] for z in json.loads((web / "zonas.json").read_text())["zonas"]}
    esperada = descargar_fondo.orla([-6.6, 37.5, -6.6, 37.5], descargar_fondo.ORLA_KM)
    assert set(cajas) == {"sierra-oeste-2026", "niebla-2026"}
    assert cajas["niebla-2026"] == pytest.approx(list(esperada), abs=1e-4)
    # Cada carpeta, solo las teselas de su caja: a z13, unas 7 × 7 (26 km de lado), y no las ~5.600 de la que las une.
    for zona in cajas:
        assert 1 <= len(list((web / zona / "13").rglob("*.webp"))) <= 100


def test_con_la_correccion_de_tono_la_web_lleva_su_campo_y_el_indice_dice_como_leerlo(lanzar, tmp_path):
    """Sin una escena Sentinel-2 de referencia en la prueba, una corrección de mentira, +0,1 en toda la zona. Su campo va
    a la web como WebP, en la malla de las teselas de z14 de la zona, y zonas.json dice dónde está y cómo se lee: la web
    corrige con él las teselas del IGN desde z14. Sin corrección, ni la imagen ni la clave (el resto de
    pruebas)."""
    falsa = (
        "import numpy as np; xs, ys = [t[1] for t in todas], [t[2] for t in todas]; "
        "CORRECCIONES[:] = [Correccion(min(xs), min(ys), np.full(((max(ys) - min(ys) + 1) * 32, "
        "(max(xs) - min(xs) + 1) * 32, 3), 0.1, np.float32))]"
    )
    salida = lanzar(cambios=[("CORRECCIONES[:] = correcciones(zonas)", falsa)])
    assert salida.returncode == 0, salida.stderr
    web = tmp_path / "frontend" / "public" / "fondo"
    [zona] = json.loads((web / "zonas.json").read_text())["zonas"]
    correccion = zona["correccion"]
    assert correccion["imagen"] == "/fondo/sierra-oeste-2026/correccion.webp"
    assert (correccion["z"], correccion["px"], correccion["escala"]) == (14, 32, descargar_fondo.ESCALA_CORRECCION)
    # Arriba a la izquierda, la tesela de z14 de la esquina noroeste de la caja; 15 × 15 teselas, de 32 px.
    oeste, _, _, norte = zona["bounds"]
    assert (correccion["x0"], correccion["y0"]) == descargar_fondo.tesela(oeste, norte, 14)
    webp = (web / "sierra-oeste-2026" / "correccion.webp").read_bytes()
    assert webp[:4] == b"RIFF" and webp[8:16] == b"WEBPVP8 "
    # El ancho y el alto del fotograma VP8, de 14 bits, detrás de su código de inicio.
    assert webp[23:26] == b"\x9d\x01\x2a"
    ancho, alto = (int.from_bytes(webp[i : i + 2], "little") & 0x3FFF for i in (26, 28))
    assert ancho == alto == 15 * 32


def test_con_zonas_solo_esas_y_una_que_no_hay_para_con_su_nombre(lanzar):
    salida = lanzar("--zonas", "no-existe-2026")
    assert salida.returncode == 1
    assert "no-existe-2026" in salida.stderr


def test_si_las_teselas_de_la_web_no_caben_en_el_repo_no_las_toca_y_falla(lanzar, tmp_path):
    salida = lanzar(web_max=1000)
    assert salida.returncode == 1
    assert "no la toco" in salida.stderr and "más de los" in salida.stderr
    assert not (tmp_path / "frontend" / "public" / "fondo").exists()
    assert (tmp_path / "data" / "external" / "fondo" / "pnoa.pmtiles").exists()  # el PMTiles, sí


def test_con_el_servicio_caido_para_pronto_y_no_escribe_el_pmtiles(wmts, lanzar, tmp_path):
    wmts.falla = lambda z, x, y: True
    salida = lanzar()
    assert salida.returncode == 1
    assert "Paro para no forzar al IGN" in salida.stdout
    assert "No hay ninguna tesela" in salida.stderr
    # Las SEGUIDAS (8) fallidas y las que ya estaban en curso, con holgura, pero no las 225
    assert len(set(wmts.pedidas)) <= 2 * descargar_fondo.SEGUIDAS
    assert not (tmp_path / "data" / "external" / "fondo" / "pnoa.pmtiles").exists()


def test_comprobar_sin_pmtiles_dice_como_crearlo(lanzar):
    salida = lanzar("--comprobar")
    assert salida.returncode == 1
    assert "uv run scripts/descargar_fondo.py" in salida.stderr
    assert "Traceback" not in salida.stderr
