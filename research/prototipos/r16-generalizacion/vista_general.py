"""Una vista general por incendio (png-lineal, sin escala): la SWIR del día de EMS con el borde de EMS (amarillo),
lo que marcamos y EMS no (rojo), lo que EMS marca y nosotros no (azul) y el fuego activo (blanco).

Uso, desde backend/: uv run python ../research/prototipos/r16-generalizacion/vista_general.py [id …]
Escribe research/prototipos/r16-generalizacion/miniaturas/vista_<id>.jpg (600 px de lado mayor).
"""
import sys
import warnings
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
warnings.filterwarnings("ignore")
from incendios import INCENDIOS, casos  # noqa: E402
from medir import detectar, ems_de  # noqa: E402
from tests.acceptance import r09_ref  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402


def main(ids):
    for f in INCENDIOS:
        if ids and f["id"] not in ids:
            continue
        d = casos(f, "evento") / "png-lineal"
        s = load([InputFile(p.name, p.read_bytes()) for p in (d / "true_color.png", d / "swir.png")], None)
        D = detectar(s)
        b, fire = D["burned_area"].mask, D["active_fire"].mask
        ems_de(f)
        t = r09_ref.ems_ground_truth(d, f["productos"], s.valid)
        ref, dom = t["burned"], t["domain"]
        img = np.asarray(Image.open(d / "swir.png").convert("RGB")).copy() // 2 + 40
        img[b & ~ref] = (230, 30, 30)
        img[ref & ~b & dom] = (40, 90, 255)
        img[ref & ~ndi.binary_erosion(ref, iterations=2)] = (255, 230, 0)
        img[ndi.binary_dilation(fire, iterations=1)] = (255, 255, 255)
        im = Image.fromarray(img)
        im.thumbnail((600, 600), Image.Resampling.LANCZOS)
        (AQUI / "miniaturas").mkdir(exist_ok=True)
        im.save(AQUI / "miniaturas" / f"vista_{f['id']}.jpg", quality=80)
        print(f["id"], im.size)


if __name__ == "__main__":
    main(sys.argv[1:])
