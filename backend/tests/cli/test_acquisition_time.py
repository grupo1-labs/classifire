"""CLI `wildfire analyze`: la hora de la imagen. Con la fecha y sin la hora de los metadatos, la de
paso de Sentinel-2 por la zona, marcada como aproximada; con `--time`, la declarada."""

import json

from tests.cli.test_extras_cli import analyze, saved
from tests.inputs.test_bands import ALL, bands_tif, stack
from wildfire import cli


def test_un_par_png_con_la_fecha_da_la_hora_de_paso_por_madrid_como_aproximada(tmp_path):
    # Sin coordenadas no se sabe la zona: la de Madrid, donde pasan unas órbitas a las 11:10 y otras a las
    # 11:20 UTC.
    assert analyze(tmp_path, "--date", "2026-07-24") == 0
    assert saved(tmp_path)["acquisition_date"] == {
        "value": "2026-07-24",
        "source": "declared",
        "time": {"utc": "11:15:00", "source": "approximate"},
    }


def test_la_hora_declarada_va_en_utc_junto_a_la_fecha_y_cambia_la_huella(tmp_path):
    assert analyze(tmp_path, "--date", "2026-07-24") == 0
    approximate = saved(tmp_path)
    assert analyze(tmp_path, "--date", "2026-07-24", "--time", "11:20") == 0
    declared = saved(tmp_path)
    assert declared["acquisition_date"] == {
        "value": "2026-07-24",
        "source": "declared",
        "time": {"utc": "11:20:00", "source": "declared"},
    }
    assert declared["id"] != approximate["id"]


def test_una_hora_sin_fecha_o_mal_escrita_sale_con_2_sin_analizar(tmp_path, capsys):
    assert analyze(tmp_path, "--time", "11:20") == 2
    assert "con la fecha" in capsys.readouterr().err
    assert analyze(tmp_path, "--date", "2026-07-24", "--time", "13h20") == 2
    assert "HH:MM" in capsys.readouterr().err
    assert analyze(tmp_path, "--date", "2026-07-24", "--time", "25:00") == 2
    assert "HH:MM" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def analyze_bands(tmp_path, tags: dict[str, str], *options: str) -> dict:
    """Las bandas sintéticas con esos metadatos, por la CLI: el análisis que deja."""
    (tmp_path / "bandas.tif").write_bytes(bands_tif(stack(), ALL, tags=tags))
    out = tmp_path / "out"
    assert cli.main(["analyze", str(tmp_path / "bandas.tif"), "-o", str(out), *options]) == 0
    return json.loads((out / "analysis.json").read_text(encoding="utf-8"))


def test_la_hora_de_los_metadatos_gana_a_la_declarada_con_aviso(tmp_path):
    # Como quien declara la hora peninsular (13:20) creyendo que es la UTC.
    tags = {"SENSING_TIME": "2026-07-24T11:20:08.921Z"}
    analysis = analyze_bands(tmp_path, tags, "--date", "2026-07-24", "--time", "13:20")
    assert analysis["acquisition_date"] == {
        "value": "2026-07-24",
        "source": "file",
        "time": {"utc": "11:20:08", "source": "file"},
    }
    assert (
        "La hora declarada (13:20 UTC) no es la de los metadatos (11:20 UTC): se usa la de los metadatos."
        in analysis["warnings"]
    )
    same = analyze_bands(tmp_path, tags, "--date", "2026-07-24", "--time", "11:20")
    assert not any("hora declarada" in w for w in same["warnings"])


def test_la_hora_declarada_completa_la_fecha_de_los_metadatos_que_no_la_trae(tmp_path):
    tags = {"ACQUISITION_DATE": "2026-07-24"}
    analysis = analyze_bands(tmp_path, tags, "--date", "2026-07-24", "--time", "11:20")
    assert analysis["acquisition_date"] == {
        "value": "2026-07-24",
        "source": "file",
        "time": {"utc": "11:20:00", "source": "declared"},
    }
