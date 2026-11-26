"""CLI `wildfire triage`: imprime el informe del triaje y sale con 0, o con 2 si la entrada no se admite."""

from pathlib import Path

from tests.inputs import synthetic as syn
from wildfire import cli


def write_pair(folder: Path, tc: bytes, sw: bytes) -> list[str]:
    (folder / "tc.png").write_bytes(tc)
    (folder / "sw.png").write_bytes(sw)
    return [str(folder / "tc.png"), str(folder / "sw.png")]


def test_triage_imprime_el_informe_y_sale_con_0(tmp_path, capsys):
    tc, sw = syn.pair_dn(syn.reflectance())
    assert cli.main(["triage", *write_pair(tmp_path, syn.encode(tc), syn.encode(sw))]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert (
        "  ✔ Render: True Color: L2A optimizado (✔ detectado) · SWIR: HighlightCompress (✔ detectado)"
        in lines
    )


def test_una_entrada_que_la_carga_no_admite_sale_con_2(tmp_path, capsys):
    sw = syn.encode(syn.pair_dn(syn.reflectance())[1])
    assert cli.main(["triage", *write_pair(tmp_path, b"esto no es una imagen", sw)]) == 2
    assert "Entrada no admitida: La True Color (tc.png) no se puede leer" in capsys.readouterr().err


def test_un_archivo_que_no_existe_da_una_linea_y_sale_con_2(tmp_path, capsys):
    """api-8: sin traza de Python, una línea en castellano con el archivo."""
    missing = tmp_path / "no-existe.png"
    assert cli.main(["triage", str(missing), str(missing)]) == 2
    assert capsys.readouterr().err.strip() == f"No existe el archivo {missing}."
