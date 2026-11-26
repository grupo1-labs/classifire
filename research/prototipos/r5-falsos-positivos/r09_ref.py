# /// script
# dependencies = ["numpy", "rasterio", "shapely", "pyproj", "scipy"]
# ///
"""R09: carga su §6 única conservando el módulo y las firmas que usa R08."""
import importlib.util
from pathlib import Path

_referencia = Path(__file__).resolve().parent.parent / "r9-metricas/reference.py"
_especificacion = importlib.util.spec_from_file_location("_referencia_r09_r05", _referencia)
_cargador = importlib.util.module_from_spec(_especificacion)
_especificacion.loader.exec_module(_cargador)
_codigo = _cargador.source()
_desplazamiento = _cargador.DOCUMENT.read_text().split(_codigo, 1)[0].count("\n")
# Se ejecuta en este espacio: los adaptadores de case_grid y EMS siguen siendo efectivos.
exec(compile("\n" * _desplazamiento + _codigo, str(_cargador.DOCUMENT), "exec"), globals())
EMS = _cargador.DATA / "ems-emsr900"
