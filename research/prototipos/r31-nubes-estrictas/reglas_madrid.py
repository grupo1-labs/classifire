"""R31: `orilla_estricta` con la firma de las reglas enchufables de R25, para Madrid (como los adaptadores de R29 y R30)."""
import importlib.util
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
P = AQUI.parent


def _cargar(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


_cadena = _cargar("r17_comun", P / "r17-orillas" / "comun.py").cadena
sys.path[:0] = [str(AQUI)]
import reglas_estrictas as S  # noqa: E402


def orilla_estricta(scene, dets):
    return _cadena(scene, dets["active_fire"].mask, **S.ganchos_orilla_estricta())
