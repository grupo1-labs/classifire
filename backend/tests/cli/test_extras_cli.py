"""CLI `wildfire analyze`: espera a los extras y respeta `--external` y `--date`."""

import json
from dataclasses import dataclass, field

from tests.helpers import png_pair
from wildfire import cli, pipeline
from wildfire.core.models import Analysis
from wildfire.core.scene import Scene
from wildfire.extras import Applied, ExtraContext, NotApplicable, Requirements


@dataclass(frozen=True)
class Stamp:
    """Extra de prueba: deja un aviso con su nombre."""

    name: str
    requirements: Requirements = field(default_factory=Requirements)
    budget_s: float | None = None

    def check(self, scene: Scene) -> NotApplicable | None:
        return None

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied:
        return Applied(analysis.model_copy(update={"warnings": [*analysis.warnings, f"{self.name} hecho"]}))


@dataclass(frozen=True)
class Boom(Stamp):
    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied:
        raise ValueError("se rompe a propósito")


def analyze(tmp_path, *options: str) -> int:
    tc, sw = png_pair()
    (tmp_path / "tc.png").write_bytes(tc)
    (tmp_path / "sw.png").write_bytes(sw)
    return cli.main(
        ["analyze", str(tmp_path / "tc.png"), str(tmp_path / "sw.png"), "-o", str(tmp_path / "out"), *options]
    )


def saved(tmp_path) -> dict:
    return json.loads((tmp_path / "out" / "analysis.json").read_text(encoding="utf-8"))


def test_la_cli_espera_a_los_extras_y_un_extra_roto_no_para_a_los_siguientes(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(pipeline, "EXTRAS", (Stamp("primero"), Boom("roto"), Stamp("ultimo")))
    assert analyze(tmp_path) == 0
    analysis = saved(tmp_path)
    assert [(e["name"], e["status"]) for e in analysis["extras"]] == [
        ("primero", "done"),
        ("roto", "failed"),
        ("ultimo", "done"),
    ]
    assert analysis["warnings"][-2:] == ["primero hecho", "ultimo hecho"]
    out = capsys.readouterr().out
    assert "roto: ha fallado: ValueError: se rompe a propósito" in out
    assert "ultimo: hecho" in out


def test_external_y_date_llegan_al_analisis(tmp_path):
    assert analyze(tmp_path, "--external", "all", "--date", "2026-07-24") == 0
    analysis = saved(tmp_path)
    assert analysis["external_sources"] == [
        "reference_library",
        "ems",
        "basemap",
        "settlements",
        "previous_scene",
    ]
    assert analysis["acquisition_date"] == {
        "value": "2026-07-24",
        "source": "declared",
        "time": {"utc": "11:15:00", "source": "approximate"},
    }
    assert [(e["name"], e["reason"]) for e in analysis["extras"]] == [
        ("registration", "la imagen es demasiado pequeña para situarla en el mapa (8 × 6 px)"),
        ("map_images", "necesita georreferencia"),
        ("nearby", "necesita georreferencia"),
        ("new_burned_area", "necesita georreferencia"),
        ("smoke_free", "necesita georreferencia"),
        ("urban", "necesita la imagen situada en el mapa"),
    ]


def test_las_fuentes_se_eligen_una_a_una_y_cambian_la_huella(tmp_path):
    assert analyze(tmp_path, "--external", "ems,basemap") == 0
    some = saved(tmp_path)
    assert some["external_sources"] == ["ems", "basemap"]
    assert analyze(tmp_path) == 0
    assert saved(tmp_path)["id"] != some["id"]


def test_una_fuente_desconocida_o_una_fecha_mal_escrita_salen_con_2_sin_analizar(tmp_path, capsys):
    assert analyze(tmp_path, "--external", "ems,google") == 2
    assert "Fuente externa desconocida: google" in capsys.readouterr().err
    assert analyze(tmp_path, "--date", "24/07/2026") == 2
    assert "AAAA-MM-DD" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
