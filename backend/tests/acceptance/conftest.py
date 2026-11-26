"""El informe de la aceptación, al final de la sesión (ver `report.py`)."""

import pytest

from tests.acceptance import report


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    lines = report.lines()
    if lines:
        terminalreporter.section("Informe de la aceptación")
        for line in lines:
            terminalreporter.write_line(line)
