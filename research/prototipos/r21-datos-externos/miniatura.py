"""R21: miniatura del control del 16 jul (png-lineal) con lo marcado coloreado por la etiqueta externa.

Uso: cd backend && uv run python ../research/prototipos/r21-datos-externos/miniatura.py
Escribe miniatura-16jul.png junto a este archivo (recorte de El Barraco a Las Navas del Marqués, a 40 m/px).
"""

import sys
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer

import medir
import reglas
from tests.acceptance import r09_ref
from wildfire.inputs import InputFile, load

COLORES = {reglas.CICATRIZ: (255, 170, 0), reglas.OTRO_INCENDIO: (230, 30, 160), reglas.AGUA: (0, 120, 255),
           reglas.ORILLA: (0, 220, 230), reglas.FOCO_RECIENTE: (255, 255, 0), reglas.FOCO_ANTERIOR: (255, 255, 0),
           reglas.SIN_NOMBRE: (255, 40, 40)}
LEYENDA = [(reglas.OTRO_INCENDIO, "otro incendio de 2026 (EFFIS: El Barraco, 10 jul)"),
           (reglas.CICATRIZ, "cicatriz de 2025 (EFFIS: Las Navas del Marqués)"),
           (reglas.ORILLA, "orilla o vaso (GSW 1-49 %)"), (reglas.AGUA, "agua (GSW >= 50 %)"),
           (reglas.SIN_NOMBRE, "sin nombre externo")]

caso = medir.CASOS / medir.ESCENAS["16jul"][0] / "png-lineal"
escena = load([InputFile(p.name, p.read_bytes()) for p in (caso / "true_color.png", caso / "swir.png")], 20.0)
quemado = medir.detectar(escena)["burned_area"].mask
T, crs, forma = r09_ref.case_grid(caso)
cp = medir.capas("sierra-oeste", datetime(2026, 7, 16, tzinfo=timezone.utc), T, str(crs), forma, np.zeros(forma, bool))
et = medir.etiquetar(cp, forma)

to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
(c0, r0), (c1, r1) = [~T * to.transform(lon, lat) for lon, lat in ((-4.68, 40.60), (-4.28, 40.40))]
r0, r1, c0, c1 = int(r0), int(r1), int(c0), int(c1)
tc = np.asarray(Image.open(caso / "true_color.png").convert("RGB"))[r0:r1, c0:c1].astype(float)
img = np.clip(tc * 1.6, 0, 255)
m, e = quemado[r0:r1, c0:c1], et[r0:r1, c0:c1]
for c, color in COLORES.items():
    img[m & (e == c)] = color
im = Image.fromarray(img.astype(np.uint8)).resize(((c1 - c0) // 2, (r1 - r0) // 2), Image.Resampling.NEAREST)
d = ImageDraw.Draw(im)
d.rectangle([0, 0, 330, 8 + 16 * len(LEYENDA)], fill=(0, 0, 0))
for i, (c, texto) in enumerate(LEYENDA):
    y = 6 + 16 * i
    d.rectangle([6, y, 18, y + 11], fill=COLORES[c])
    d.text((24, y), texto, fill=(255, 255, 255))
im = im.quantize(64)  # paleta: la miniatura pesa unos 300 kB
im.save(AQUI / "miniatura-16jul.png", optimize=True)
print(im.size, (AQUI / "miniatura-16jul.png").stat().st_size)
