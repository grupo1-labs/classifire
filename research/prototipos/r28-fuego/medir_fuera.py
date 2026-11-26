"""R28: Sierra Oeste fuera de muestra (29 jul, 2 y 8 ago) y Tres Cantos (13 ago 2025), con la cadena de F1.

Como R22 (`medir_sierra.py`): la referencia es el quemado de EMSR900 de cualquier producto y fecha. Por caso
(`png-lineal`, `jpg`), escala y variante (`base`, `lin20h`, ver `medir_cadena.py`):
- fuego: px, px a más de 100 m de EMS (`far_from_ems`) y px «inventados» (trozos sin ningún píxel que emita,
  ρ12 ≥ 1,4·ρ11, en la reflectancia medida de la escena);
- área quemada: ha, ha dentro del quemado de EMS y ha a más de 100 m de EMS.
La pérdida de quemado de EMS de la variante es la diferencia de ha dentro de EMS frente a `base`, en % del
quemado de EMS que marca `base`. En Tres Cantos no hay EMS: solo se miran el fuego y las ha.

Los casos son los de R23 (`data/external/r23-casos/`), que solo se leen.

Uso, desde backend/:  uv run python ../research/prototipos/r28-fuego/medir_fuera.py
"""

import json
import sys
from pathlib import Path

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import medir_fuego as m  # noqa: E402
from medir_cadena import cadena  # noqa: E402
from tests.acceptance.cases import EMS, EMSR900  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

CASOS_R23 = m.REPO / "data/external/r23-casos"
ESCENAS = ("sierra-oeste-2026-07-29", "sierra-oeste-2026-08-02", "sierra-oeste-2026-08-08", "tres-cantos-2025-08-13")


def quemado_ems(T, crs, shape):
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    geoms = []
    for product in EMSR900:
        for path in sorted((EMS / product).glob("*_observedEventA_v1.json")):
            for f in json.loads(path.read_text())["features"]:
                if f.get("geometry"):
                    g = shapely.geometry.shape(f["geometry"])
                    geoms.append(shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))))
    return rasterize(geoms, shape, transform=T, dtype="uint8").astype(bool)


def main():
    filas = []
    for nombre in ESCENAS:
        for caso in ("png-lineal", "jpg"):
            carpeta = CASOS_R23 / nombre / caso
            T, crs, shape = m.r09_ref.case_grid(carpeta)
            px_ha = abs(T.determinant) / 1e4
            so = nombre.startswith("sierra")
            ref = quemado_ems(T, crs, shape) if so else np.zeros(shape, bool)
            lejos = m.ems_so.far_from_ems(T, str(crs), shape) if so else np.ones(shape, bool)
            with rasterio.open(m.REPO / json.loads((carpeta / "caso.json").read_text())["escena"] / "bandas.tif") as s:
                b11, b12 = s.read(6).astype(np.float32), s.read(7).astype(np.float32)
            emite = (b12 >= 1.4 * b11) & (b12 > 0)
            for escala in (None, 20.0):
                scene = load([InputFile(p.name, p.read_bytes()) for p in m.archivos(carpeta)], escala)
                if not (scene.swir_render and scene.swir_render.name == "linear"):
                    continue
                for variante in ("base", "lin20h"):
                    fire, burned = cadena(scene, variante)
                    lab, n = ndi.label(fire, m.OCHO)
                    em = np.bincount(lab[emite & fire], minlength=n + 1) > 0
                    fila = dict(escena=nombre, caso=caso, escala=escala, variante=variante,
                                fuego_px=int(fire.sum()), fuego_lejos_px=int((fire & lejos).sum()),
                                fuego_inventado_px=int((fire & ~em[lab]).sum()),
                                quemado_ha=round(int(burned.sum()) * px_ha, 2),
                                quemado_en_ems_ha=round(int((burned & ref).sum()) * px_ha, 2),
                                quemado_lejos_ha=round(int((burned & lejos).sum()) * px_ha, 2))
                    filas.append(fila)
                b, v = filas[-2], filas[-1]
                perdida = 100 * (b["quemado_en_ems_ha"] - v["quemado_en_ems_ha"]) / max(b["quemado_en_ems_ha"], 1e-9)
                v["ems_perdido_pct"] = round(perdida, 3)
                print(f"{nombre:24} {caso:10} {str(escala):5} fuego {b['fuego_px']}→{v['fuego_px']} (lejos "
                      f"{b['fuego_lejos_px']}→{v['fuego_lejos_px']}, inventado {b['fuego_inventado_px']}→"
                      f"{v['fuego_inventado_px']}) quemado {b['quemado_ha']}→{v['quemado_ha']} ha, en EMS "
                      f"{b['quemado_en_ems_ha']}→{v['quemado_en_ems_ha']} ({perdida:.2f} % perdido), lejos "
                      f"{b['quemado_lejos_ha']}→{v['quemado_lejos_ha']}", flush=True)
    (m.REPO / "data/external/r28-fuego/medir_fuera.json").write_text(json.dumps(filas, indent=1))


if __name__ == "__main__":
    main()
