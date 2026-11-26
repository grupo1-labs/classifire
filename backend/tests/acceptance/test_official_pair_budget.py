"""El resultado básico del par oficial de Ávila-Madrid en menos de 10 s (ADR 0007, nota del 15 oct).

Es el par principal del reto a tamaño real (9930×6141, 61 Mpx), tal como llega: por la CLI, sin escala y sin
datos externos. El presupuesto vale para el portátil del ponente; la prueba mide en la máquina que la pasa.
"""

import functools
from pathlib import Path

import pytest

from tests.acceptance import report
from wildfire.cli import main as cli
from wildfire.core.models import Analysis, Timings

pytestmark = pytest.mark.slow

PAIR = Path(__file__).resolve().parents[3] / "data/reto/madrid-avila"
BUDGET_S = 10.0  # ADR 0007: resultado básico, de los archivos en disco a la carpeta escrita
RUNS = 3  # cuenta la más rápida: las otras dicen cuánto ruido mete la máquina

TABLE = report.declare(
    "Tiempo del resultado básico", ("Caso", "Escala", "Mínimo", "Las pasadas", "Etapas del mínimo")
)


def official_pair() -> tuple[Path, Path]:
    """La True Color y la SWIR, con sus nombres originales. El par no trae `caso.json`."""
    found = [sorted(PAIR.glob(f"*_{name}.jpg")) for name in ("True_color", "SWIR")]
    if [len(files) for files in found] != [1, 1]:
        pytest.fail(f"{PAIR}: falta el par oficial. Va en git: git restore data/reto/", pytrace=False)
    return found[0][0], found[1][0]


def analyze(true_color: Path, swir: Path, out: Path) -> Timings:
    assert cli(["analyze", str(true_color), str(swir), "--external", "none", "-o", str(out)]) == 0
    return Analysis.model_validate_json((out / "analysis.json").read_text(encoding="utf-8")).timings


def test_avila_madrid_tal_como_llega_sale_en_menos_de_10_s(tmp_path: Path):
    true_color, swir = official_pair()
    runs = [analyze(true_color, swir, tmp_path / str(i)) for i in range(RUNS)]
    t = min(runs, key=lambda r: r.total)
    seconds = functools.partial(report.number, decimals=2)
    report.add(
        TABLE,
        "madrid-avila",
        {
            "Caso": "data/reto/madrid-avila (par oficial)",
            "Escala": "sin escala",
            "Mínimo": f"{seconds(t.total)} s",
            "Las pasadas": " · ".join(f"{seconds(r.total)} s" for r in runs),
            "Etapas del mínimo": f"lectura {seconds(t.read)}, escena {seconds(t.scene)}, detectores "
            f"{seconds(t.detectors)}, medidas {seconds(t.measures)}, escritura {seconds(t.write)}",
        },
    )
    assert t.total < BUDGET_S, f"el resultado básico tarda {t.total:.1f} s (presupuesto: {BUDGET_S:.0f} s)"
