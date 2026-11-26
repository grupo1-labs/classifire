"""Seam de la biblioteca de referencia: la lista configurada, prepararla en disco y cargarla.

Las dos que necesitan la escena preparada (prepararla es caro) van a `slow`. En la suite rápida,
preparar, cargar y registrar lo prueba la API (`tests/api/test_registration_extra.py`), aunque sin medir
el error del registro.
"""

import ast
import re
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine

from tests.registration.synthetic import (
    REFERENCE_TRANSFORM,
    UTM,
    error_m,
    rgb,
    similarity,
    texture,
    truth,
    warp,
)
from wildfire.registration import (
    LibraryEntry,
    LibraryNotPrepared,
    MissingScene,
    Registration,
    library_entries,
    load_library,
    prepare_library,
    register,
)

DOWNLOAD_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "descargar_escenas.py"
SIERRA = LibraryEntry("Sierra sintética", "sierra-oeste", "2026-07-16", "sierra-oeste-2026/2026-07-16_S2A")
CANTOS = LibraryEntry("Tres Cantos sintética", "tres-cantos", "2025-08-10", "tres-cantos-2025/2025-08-10_S2A")


def write_scene(folder: Path, gray: np.ndarray) -> None:
    """Una escena como las de descargar_escenas.py: los renders True Color y SWIR en GeoTIFF de 8 bits."""
    folder.mkdir(parents=True)
    for name in ("true_color", "swir"):
        size = {"width": gray.shape[1], "height": gray.shape[0]}
        georef = {"crs": UTM, "transform": Affine(*REFERENCE_TRANSFORM)}
        with rasterio.open(
            folder / f"{name}.tif", "w", "GTiff", **size, count=3, dtype="uint8", **georef
        ) as dst:
            dst.write(rgb(gray).transpose(2, 0, 1))


@pytest.fixture(scope="module")
def prepared(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("biblioteca")
    write_scene(root / "sentinel2" / SIERRA.scene, texture())
    prepare_library([SIERRA], root / "sentinel2", root / "preparada")
    return root / "preparada"


def test_la_lista_configurada_se_lee_y_cada_entrada_apunta_a_su_escena():
    # Sin fijar las escenas: se puede añadir una zona sin tocar esta prueba. Las escenas y su
    # orden los comprueban las pruebas con datos reales.
    entries = library_entries()
    assert entries
    assert len({e.name for e in entries}) == len(entries)  # el nombre es el de la ficha
    for e in entries:
        zone_folder, scene_folder = e.scene.split("/")
        assert zone_folder.startswith(e.zone), e
        assert re.fullmatch(rf"{e.date}_S2[A-D]", scene_folder), e  # como las deja descargar_escenas.py


def test_la_zona_de_cada_entrada_esta_en_las_de_descargar_escenas():
    # El comando que baja una escena que falta (`MissingScene`) la pide con `--zona`: una zona que el script
    # no tiene en ZONAS sale con un error de argparse, en otro portátil. El script no se puede importar aquí
    # (sus dependencias van en su bloque PEP 723), así que se lee su diccionario.
    module = ast.parse(DOWNLOAD_SCRIPT.read_text(encoding="utf-8"))
    zones = next(
        ast.literal_eval(node.value)
        for node in module.body
        if isinstance(node, ast.Assign) and [ast.unparse(t) for t in node.targets] == ["ZONAS"]
    )
    assert {e.zone for e in library_entries()} <= set(zones)


def test_sin_preparar_dice_que_falta_y_el_comando_que_la_prepara(tmp_path):
    result = load_library([SIERRA], tmp_path / "preparada")
    assert isinstance(result, LibraryNotPrepared)
    assert result.reason == "la biblioteca de referencia no está preparada (falta Sierra sintética)"
    assert result.command == "wildfire library prepare"


@pytest.mark.slow
def test_lo_preparado_se_carga_y_registra(prepared):
    library = load_library([SIERRA], prepared)
    assert not isinstance(library, LibraryNotPrepared)
    a = similarity(3.0, 1.0, 120.3, 90.7)
    query = rgb(warp(texture(), a, 400, 280))
    result = register(query, query, library)
    assert isinstance(result, Registration)
    assert result.reference_scene == "Sierra sintética"
    assert error_m(result, truth(a), 400, 280).max() < 5


@pytest.mark.slow
def test_si_falta_preparar_una_escena_dice_cual(prepared):
    result = load_library([SIERRA, CANTOS], prepared)
    assert isinstance(result, LibraryNotPrepared)
    assert result.reason == "la biblioteca de referencia no está preparada (falta Tres Cantos sintética)"


def test_preparar_sin_la_escena_falla_con_el_comando_que_la_baja(tmp_path):
    with pytest.raises(MissingScene) as error:
        prepare_library([CANTOS], tmp_path / "sentinel2", tmp_path / "preparada")
    command = "uv run scripts/descargar_escenas.py data/external/sentinel2/tres-cantos-2025 2025-08-10"
    assert f"{command} --zona tres-cantos --resolucion 20" in str(error.value)


def test_el_comando_baja_la_escena_a_la_resolucion_a_la_que_se_preparo(tmp_path):
    mierla = LibraryEntry(
        "La Mierla sintética", "la-mierla", "2026-07-06", "la-mierla-2026/2026-07-06_S2B", resolution_m=60
    )
    with pytest.raises(MissingScene) as error:
        prepare_library([mierla], tmp_path / "sentinel2", tmp_path / "preparada")
    command = "uv run scripts/descargar_escenas.py data/external/sentinel2/la-mierla-2026 2026-07-06"
    assert f"{command} --zona la-mierla --resolucion 60" in str(error.value)
