"""Pruebas de scripts/descargar_agua.py: las cuentas (los doctests del script) y la orden entera contra una tesela de
GSW `occurrence` de mentira en local, sin red.

La orden corre sobre una copia del script en un directorio temporal: sus escenas y su agua quedan allí, y no en
data/external/. La copia lee las teselas de una carpeta local en vez de Google Cloud Storage.

Las pruebas de la orden (TestOrden) hacen la tesela y leen lo bajado con numpy y rasterio, que vienen con el script y
no con pytest: `make test-scripts` lanza pytest sin ellos, y entonces se relanzan con las dependencias del script.

    uv run --no-project --with pytest pytest -q scripts/test_descargar_agua.py
"""

import doctest
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("descargar_agua.py")
sys.path.insert(0, str(SCRIPT.parent))
import descargar_agua  # noqa: E402

try:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
except ModuleNotFoundError:  # pytest sin las dependencias del script: TestOrden se relanza con ellas
    np = None

ZONA = (-4.40, 40.30, -4.20, 40.50)  # la caja de las escenas de la zona de prueba
EMBALSE = (-4.32, 40.38, -4.28, 40.42)  # agua el 95 % del tiempo; alrededor, el 50 %
PASO = 0.01  # grados por píxel de la tesela de mentira (las de verdad, 0,00025)


def test_cuentas():
    resultado = doctest.testmod(descargar_agua)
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


def test_bbox_sin_zona_dice_como_se_usa():
    salida = subprocess.run([sys.executable, str(SCRIPT), "--bbox", "-4", "40", "-3", "41"], capture_output=True,
                            text=True)
    assert salida.returncode == 2
    assert "--bbox y --zona van juntos" in salida.stderr


@pytest.fixture
def teselas(tmp_path):
    """La tesela 10W_50N de mentira (de 10° O a 0° y de 40° N a 50° N), a 0,01°: el 95 % en el embalse, el 50 %
    alrededor y 255 (sin dato) en la esquina suroeste."""
    carpeta = tmp_path / "gsw"
    carpeta.mkdir()
    n = round(10 / PASO)
    valores = np.full((n, n), 50, np.uint8)
    oeste, sur, este, norte = EMBALSE
    valores[round((50 - norte) / PASO):round((50 - sur) / PASO), round((oeste + 10) / PASO):round((este + 10) / PASO)] = 95
    valores[-10:, :10] = 255
    perfil = {"driver": "GTiff", "width": n, "height": n, "count": 1, "dtype": "uint8", "nodata": 255,
              "crs": "EPSG:4326", "transform": from_origin(-10, 50, PASO, PASO)}
    with rasterio.open(carpeta / "occurrence_10W_50Nv1_4_2021.tif", "w", **perfil) as destino:
        destino.write(valores, 1)
    return carpeta


@pytest.fixture
def lanzar(tmp_path, teselas):
    """La orden sobre la copia, con una escena de la zona de prueba."""
    copia = tmp_path / "scripts" / "descargar_agua.py"
    copia.parent.mkdir()
    texto = SCRIPT.read_text()
    viejo = f'BASE = "{descargar_agua.BASE}"'
    assert viejo in texto
    copia.write_text(texto.replace(viejo, f'BASE = "{teselas}"'))
    escena = tmp_path / "data" / "external" / "sentinel2" / "zona-de-prueba" / "escena"
    escena.mkdir(parents=True)
    (escena / "metadatos.json").write_text(json.dumps({"bbox_wgs84": list(ZONA)}))

    def orden(*args):
        return subprocess.run([sys.executable, str(copia), *args], capture_output=True, text=True, timeout=300)

    return orden


def leido(ruta):
    with rasterio.open(ruta) as fuente:
        return fuente.read(1), fuente.bounds, fuente.res, fuente.tags(), fuente.index


@pytest.mark.skipif(np is None, reason="sin las dependencias del script: se relanzan con ellas")
class TestOrden:
    def test_baja_la_ventana_de_cada_zona_con_su_margen_y_la_cita(self, lanzar, tmp_path):
        salida = lanzar()
        assert salida.returncode == 0, salida.stderr
        assert "zona-de-prueba:" in salida.stdout
        ruta = tmp_path / "data" / "external" / "agua" / "zona-de-prueba" / "occurrence.tif"
        valores, caja, paso, etiquetas, indice = leido(ruta)
        # La caja de la zona con 2 km por cada lado (0,018° de latitud, 0,024° de longitud a 40,5° N), en la malla
        # de la tesela.
        assert paso == pytest.approx((PASO, PASO))
        assert caja.left <= ZONA[0] - 0.023 and caja.right >= ZONA[2] + 0.023
        assert caja.bottom <= ZONA[1] - 0.017 and caja.top >= ZONA[3] + 0.017
        assert caja.right - caja.left < ZONA[2] - ZONA[0] + 0.07  # una ventana, no la tesela entera
        assert valores[indice(-4.30, 40.40)] == 95 and valores[indice(-4.38, 40.32)] == 50
        assert "EC JRC/Google" in etiquetas["ATTRIBUTION"] and "Pekel" in etiquetas["ATTRIBUTION"]
        assert "occurrence_10W_50Nv1_4_2021.tif" in etiquetas["URL"]

    def test_una_zona_que_ya_cubre_su_caja_no_se_vuelve_a_pedir(self, lanzar, tmp_path):
        assert lanzar().returncode == 0
        ruta = tmp_path / "data" / "external" / "agua" / "zona-de-prueba" / "occurrence.tif"
        antes = ruta.stat().st_mtime_ns
        salida = lanzar()
        assert salida.returncode == 0 and "zona-de-prueba: ya está" in salida.stdout
        assert ruta.stat().st_mtime_ns == antes

    def test_con_bbox_y_zona_baja_esa_caja(self, lanzar, tmp_path):
        salida = lanzar("--bbox", "-4.35", "40.35", "-4.25", "40.45", "--zona", "otra")
        assert salida.returncode == 0, salida.stderr
        valores, caja, *_ = leido(tmp_path / "data" / "external" / "agua" / "otra" / "occurrence.tif")
        assert caja.left <= -4.37 and caja.right >= -4.23 and (valores == 95).any()

    def test_sin_la_tesela_lo_dice_y_no_deja_nada_a_medias(self, lanzar, tmp_path):
        salida = lanzar("--bbox", "5", "40.1", "5.2", "40.3", "--zona", "fuera")  # la tesela 0E_50N no está
        assert salida.returncode == 0
        assert "fuera: no se ha podido bajar" in salida.stderr
        assert not list((tmp_path / "data" / "external").glob("agua/fuera/*"))
