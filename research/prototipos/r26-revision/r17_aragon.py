"""R26 sobre R17: en Aragón (R16, EMSR896) el «agua propia» de `orilla_de_agua` (B8A < 0,08 y B12 < 0,07, ≥ 1 ha)
cae dentro del quemado de EMS: sombra de nube y ceniza muy negra que pasan por agua. Sin fuego activo en la escena,
su franja sale.

Guarda las cifras y una miniatura True Color + SWIR del trozo de «agua» mayor dentro de EMS: el agua propia en azul
claro, lo que quita R17 en amarillo y el quemado de EMS en magenta.

Uso: cd backend && uv run python ../research/prototipos/r26-revision/r17_aragon.py
"""

import json

import comun
import numpy as np
import r16_guarda as G
import r17_reglas as R
import rasterio
from diagnostico_23jul import MINIS
from PIL import Image
from scipy import ndimage as ndi

from tests.acceptance import r09_ref
from wildfire.core.detectors import burned_area as ba
from wildfire.inputs import InputFile, load

f = next(x for x in G.I.INCENDIOS if x["id"] == "aragon-2026")
carpeta = G.I.casos(f, "evento") / "png-lineal"
imgs = [next(carpeta.glob(f"{n}.*")) for n in ("true_color", "swir")]
scene = load([InputFile(p.name, p.read_bytes()) for p in imgs], 20.0)
dets = {}
for d in comun.REGISTRY:
    dets[d.kind] = comun.check_requirements(d, scene) or d.detect(scene, comun.DetectionContext(detections=dict(dets)))
base_ems = G.I.DATOS / "ems" / f["ems"]
r09_ref.ems_layer = lambda p, layer: G._capa(base_ems, p, layer)
t = r09_ref.ems_ground_truth(carpeta, f["productos"], scene.valid)
ref = t["burned"] & t["domain"]
base, fire = dets["burned_area"].mask, dets["active_fire"].mask
dom, (b04, b8a, b12) = ba._fill_overlay(scene)
agua = R._agua_dispersa(b8a, b12, dom, 20.0)
quita = base & ~comun.cadena(scene, fire, **comun.ganchos_r17())
ha = 0.04
res = {
    "agua_propia_ha": round(float(agua.sum()) * ha, 1),
    "agua_dentro_de_ems_ha": round(float((agua & ref).sum()) * ha, 1),
    "b8a_mediana_agua_en_ems": round(float(np.median(b8a[agua & ref])), 3),
    "b12_mediana_agua_en_ems": round(float(np.median(b12[agua & ref])), 3),
    "quitado_ha": round(float(quita.sum()) * ha, 1),
    "quitado_en_ems_ha": round(float((quita & ref).sum()) * ha, 1),
    "fuego_px": int(fire.sum()),
}
# La SCL de Sen2Cor en ese «agua» dentro de EMS: 2 zona oscura, 3 sombra de nube, 6 agua, 7 sin clasificar, 8 nube
with rasterio.open(G.I.escena(f, "evento") / "bandas.tif") as s:
    scl = s.read(list(s.descriptions).index("SCL") + 1)
if scl.shape == agua.shape:
    v, n = np.unique(scl[agua & ref], return_counts=True)
    res["scl_del_agua_en_ems_px"] = {int(a): int(b) for a, b in zip(v, n, strict=True)}
print(json.dumps(res, ensure_ascii=False))
(comun.SALIDA / "r17_aragon.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))

lab, _ = ndi.label(agua & ref, np.ones((3, 3), bool))
k = np.bincount(lab.ravel())[1:].argmax() + 1
filas, cols = np.nonzero(lab == k)
m = 60
r0, r1 = max(filas.min() - m, 0), min(filas.max() + m, agua.shape[0])
c0, c1 = max(cols.min() - m, 0), min(cols.max() + m, agua.shape[1])
partes = []
for p in imgs:
    im = np.asarray(Image.open(p).convert("RGB"))[r0:r1, c0:c1].copy()
    for mask, color in ((ref, (255, 0, 255)), (agua, (0, 200, 255)), (quita, (255, 255, 0))):
        sub = mask[r0:r1, c0:c1]
        im[sub & ~ndi.binary_erosion(sub)] = color
    partes.append(Image.fromarray(im))
w, h = partes[0].size
lienzo = Image.new("RGB", (2 * w + 4, h), "white")
lienzo.paste(partes[0], (0, 0))
lienzo.paste(partes[1], (w + 4, 0))
lienzo.save(MINIS / "aragon-r17-agua-en-ems.png")
