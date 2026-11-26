"""CLI `wildfire library prepare`: prepara la biblioteca de referencia entera o una escena."""

from pathlib import Path

import pytest

from tests.registration.synthetic import texture
from tests.registration.test_library import write_scene
from wildfire import cli
from wildfire.registration import library_entries, load_library


@pytest.fixture
def scenes(tmp_path) -> Path:
    """Una escena sintética pequeña por cada entrada de la lista configurada, donde la deja la descarga."""
    for i, entry in enumerate(library_entries()):
        write_scene(tmp_path / "sentinel2" / entry.scene, texture(300, 400, seed=i))
    return tmp_path / "sentinel2"


def prepare(scenes: Path, out: Path, *options: str) -> int:
    return cli.main(["library", "prepare", "--scenes-dir", str(scenes), "--out", str(out), *options])


def test_prepara_la_biblioteca_entera_y_el_registro_la_encuentra(scenes, tmp_path, capsys):
    out = tmp_path / "preparada"
    assert prepare(scenes, out) == 0
    library = load_library(out_dir=out)
    assert isinstance(library, tuple)
    assert [s.name for s in library] == [e.name for e in library_entries()]
    printed = capsys.readouterr().out
    for entry in library_entries():
        assert entry.name in printed


def test_con_only_prepara_solo_esa_escena(scenes, tmp_path):
    out = tmp_path / "preparada"
    first, *rest = library_entries()
    assert prepare(scenes, out, "--only", first.name) == 0
    assert (out / first.file_name).exists()
    assert not any((out / e.file_name).exists() for e in rest)


def test_una_escena_que_no_esta_en_la_lista_sale_con_2_y_dice_cuales_hay(scenes, tmp_path, capsys):
    assert prepare(scenes, tmp_path / "preparada", "--only", "Atlántida") == 2
    err = capsys.readouterr().err
    assert "Atlántida no está en la biblioteca de referencia" in err
    assert all(e.name in err for e in library_entries())


def test_sin_la_escena_descargada_sale_con_2_y_el_comando_que_la_baja(tmp_path, capsys):
    assert prepare(tmp_path / "vacia", tmp_path / "preparada") == 2
    assert "uv run scripts/descargar_escenas.py" in capsys.readouterr().err
