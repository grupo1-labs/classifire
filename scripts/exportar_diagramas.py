# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Exporta a PNG (escala 2×) el <svg> de diagramas HTML de docs/diagramas/, con Chromium
o Chrome en modo headless. Solo exporta el diagrama, sin cabecera ni tarjetas.

Uso (desde la raíz del repo):
    python3 scripts/exportar_diagramas.py docs/diagramas/3-triaje.html [más.html …]

Deja cada PNG junto a su HTML. Las fuentes (Geist) se cargan de Google Fonts, así que
hace falta conexión la primera vez.
"""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

FUENTES = ('<link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1'
           '&family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">')
NAVEGADORES = ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable"]
ESCALA = 2


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    navegador = next((b for b in NAVEGADORES if shutil.which(b)), None)
    if not navegador:
        sys.exit(f"No encuentro Chromium ni Chrome ({', '.join(NAVEGADORES)}). Instala uno y vuelve a intentarlo.")
    for ruta in map(Path, sys.argv[1:]):
        svg = re.search(r"<svg\b.*?</svg>", ruta.read_text(encoding="utf-8"), re.S).group(0)
        _, _, ancho, alto = (int(float(v)) for v in re.search(r'viewBox="([^"]+)"', svg).group(1).split())
        pagina = (f"<!DOCTYPE html><html><head><meta charset='UTF-8'>{FUENTES}<style>html,body{{margin:0;"
                  f"background:transparent}}svg{{display:block;width:{ancho}px;height:{alto}px}}</style></head>"
                  f"<body>{svg}</body></html>")
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tmp:
            tmp.write(pagina)
        salida = ruta.with_suffix(".png").resolve()
        subprocess.run([navegador, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
                        f"--force-device-scale-factor={ESCALA}", "--default-background-color=00000000",
                        f"--window-size={ancho},{alto}", "--virtual-time-budget=8000",
                        f"--screenshot={salida}", Path(tmp.name).as_uri()],
                       check=True, capture_output=True, timeout=120)
        Path(tmp.name).unlink()
        print(f"{ruta.with_suffix('.png')} ({ancho * ESCALA}×{alto * ESCALA})")


if __name__ == "__main__":
    main()
