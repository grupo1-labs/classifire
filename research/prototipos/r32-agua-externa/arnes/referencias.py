"""Las candidatas de referencia del arnés: «identidad» (sin ganchos: 0 cambios) y «orilla_estricta» (R31).

Uso, desde backend/:
    uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir <bateria> \
        ../research/prototipos/r32-agua-externa/arnes/referencias.py <salida.jsonl>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arnes  # noqa: E402


def identidad(caso):
    return {}


def orilla_estricta(caso):
    return arnes.S.ganchos_orilla_estricta()


def candidatas():
    return {"identidad": identidad, "orilla_estricta": orilla_estricta}
