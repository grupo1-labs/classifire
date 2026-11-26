"""CLI `wildfire analyze`: las opciones del análisis (las del 01)."""

from pathlib import Path

import pytest

from tests.helpers import png_pair
from wildfire import cli, pipeline
from wildfire.pipeline import read_analysis


def pair_args(tmp_path: Path, out: Path) -> list[str]:
    tc, sw = png_pair()
    (tmp_path / "tc.png").write_bytes(tc)
    (tmp_path / "sw.png").write_bytes(sw)
    return ["analyze", str(tmp_path / "tc.png"), str(tmp_path / "sw.png"), "-o", str(out)]


def test_una_composicion_swir_no_admitida_sale_con_2_sin_analizar(tmp_path, capsys, monkeypatch):
    # Solo la de por defecto, la única admitida: así la prueba sigue valiendo si se admite B12-B11-B8A.
    monkeypatch.setattr(pipeline, "SWIR_COMPOSITES", ("B12-B8A-B04",))
    out = tmp_path / "out"
    assert cli.main([*pair_args(tmp_path, out), "--swir-composite", "B12-B11-B8A"]) == 2
    assert "Composición SWIR B12-B11-B8A no admitida todavía" in capsys.readouterr().err
    assert not out.exists()


def test_un_archivo_que_no_existe_da_una_linea_y_sale_con_2(tmp_path, capsys):
    """api-8: sin traza de Python, una línea en castellano con el archivo."""
    tc, _ = png_pair()
    (tmp_path / "tc.png").write_bytes(tc)
    missing = tmp_path / "no-existe.png"
    assert cli.main(["analyze", str(tmp_path / "tc.png"), str(missing), "-o", str(tmp_path / "out")]) == 2
    err = capsys.readouterr().err
    assert err.strip() == f"No existe el archivo {missing}."


# La escala, de 1 a 1000 m/px: fuera de ahí, o si no es un número, una línea con el mismo
# texto que la API y la web, salida 2 y sin carpeta de salida.
@pytest.mark.parametrize("scale_m", ["0,5", "5000", "0", "veinte"])
def test_una_escala_fuera_de_1_a_1000_m_da_una_linea_y_sale_con_2(tmp_path, capsys, scale_m: str):
    out = tmp_path / "out"
    assert cli.main([*pair_args(tmp_path, out), "--scale-m", scale_m]) == 2
    err = capsys.readouterr().err
    assert err.strip() == "Entrada no admitida: Los metros por píxel deben ser un número entre 1 y 1000."
    assert not out.exists()


@pytest.mark.parametrize(("scale_m", "expected"), [("1", 1.0), ("1000", 1000.0), ("20,5", 20.5)])
def test_los_extremos_de_la_escala_y_la_coma_decimal_se_admiten(tmp_path, capsys, scale_m: str, expected):
    out = tmp_path / "out"
    assert cli.main([*pair_args(tmp_path, out), "--scale-m", scale_m]) == 0, capsys.readouterr().err
    analysis = read_analysis(out)
    assert analysis is not None and analysis.scale_m == expected
