"""Carga la única implementación de R09, el bloque Python de la §6 del entregable."""

import re
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[3]
DOCUMENT = ROOT / "research/teledeteccion/metodologia-operativa.md"
DATA = ROOT / "data/external"


def source():
    text = DOCUMENT.read_text()
    section = re.search(r"^## 6\..*?(?=^## 7\.)", text, re.M | re.S)
    blocks = re.findall(r"^```python\n(.*?)^```", section.group(), re.M | re.S)
    assert len(blocks) == 1, "La §6 debe contener una sola implementación Python"
    return blocks[0]


def load_reference():
    module = ModuleType("r09_reference")
    module.__file__ = str(DOCUMENT)
    code = source()
    offset = DOCUMENT.read_text().split(code, 1)[0].count("\n")
    exec(compile("\n" * offset + code, str(DOCUMENT), "exec"), module.__dict__)
    module.EMS = DATA / "ems-emsr900"
    return module
