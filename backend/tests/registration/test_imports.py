"""El camino del escenario 1 no paga la carga del registro: solo este paquete importa OpenCV y rasterio."""

import subprocess
import sys


def test_la_api_y_la_cli_no_cargan_el_registro_ni_opencv_ni_rasterio():
    code = (
        "import sys, wildfire.cli, wildfire.api.app; "
        "print(sorted(m for m in ('cv2', 'rasterio', 'wildfire.registration') if m in sys.modules))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "[]"
