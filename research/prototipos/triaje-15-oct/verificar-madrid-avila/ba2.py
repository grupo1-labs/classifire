"""BA-2: omisión bajo el humo. Reproduce AF, BA y humo del -all, rasteriza EMS (26 jul, M2 de AOI02 y AOI03)
y mira en qué paso se pierden los píxeles de EMS bajo el humo y fuera de él."""
import json
import numpy as np
from pathlib import Path
from rasterio.features import rasterize
from rasterio.transform import Affine

from wildfire.inputs.dispatch import load
from wildfire.inputs.png_pair import InputFile
from wildfire.core.detectors import ActiveFire, BurnedArea, Smoke, DetectionContext
from wildfire.core.detectors import burned_area as ba

REPO = Path(".")
D = REPO / "data/reto/madrid-avila"
EMS = REPO / "data/external/ems-emsr900"
SCALE = 12.346044069818078
HA = SCALE**2 / 1e4
tc = D / "2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg"
sw = D / "2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg"
scene = load([InputFile(tc.name, tc.read_bytes()), InputFile(sw.name, sw.read_bytes())], SCALE)
af = ActiveFire().detect(scene, DetectionContext())
bdet = BurnedArea().detect(scene, DetectionContext(True, {"active_fire": af}))
sm = Smoke().detect(scene, DetectionContext(True, {"active_fire": af, "burned_area": bdet}))
smoke = sm.mask
BA = bdet.mask
H, W = BA.shape
print("BA px", int(BA.sum()), "humo px", int(smoke.sum()), f"humo {smoke.sum()*HA:.0f} ha")

geo = json.load(open("/tmp/triaje-15-oct/analisis/madrid-avila-all/analysis.json"))["georeference"]
tr = Affine(*geo["transform"][:6])
def rast(layer):
    gs = []
    for aoi in ("AOI02", "AOI03"):
        fc = json.load(open(EMS / f"{aoi}_DEL_M2/EMSR900_{aoi}_DEL_MONIT02_{layer}_v1.json"))
        gs += [f["geometry"] for f in fc["features"]]
    return rasterize(((g, 1) for g in gs), out_shape=(H, W), transform=tr, fill=0, dtype="uint8").astype(bool)
ems = rast("observedEventA")
aoi = rast("areaOfInterestA")
print(f"EMS {ems.sum()*HA:.0f} ha ({int(ems.sum())} px), AOI {aoi.sum()*HA:.0f} ha")

b04, b8a, b12 = scene.bands["B04"], scene.bands["B8A"], scene.bands["B12"]
total = b8a + b12
nbr = np.divide(b8a - b12, total, out=np.zeros_like(total), where=total > 0)
pass_nbr = scene.valid & (nbr < ba.THRESHOLD) & (total >= ba.UNDEFINED_SUM)
for name, zone in (("bajo humo", smoke), ("fuera humo", ~smoke)):
    e = ems & zone
    tp = e & BA
    fn = e & ~BA
    print(f"\n{name}: EMS {e.sum()*HA:.0f} ha, exhaustividad {tp.sum()/max(e.sum(),1):.3f}, FN {fn.sum()*HA:.0f} ha")
    print(f"  FN que no pasan NBR<-0,1: {(fn & ~pass_nbr).sum()*HA:.0f} ha; pasan NBR pero los quitan los filtros: {(fn & pass_nbr).sum()*HA:.0f} ha")
    print(f"  FN con NBR<0: {(fn & (nbr < 0)).sum()*HA:.0f} ha; con NBR<0,05: {(fn & (nbr < 0.05)).sum()*HA:.0f} ha")
    for bn, b in (("NBR", nbr), ("B04", b04), ("B8A", b8a), ("B12", b12)):
        print(f"  mediana {bn} en EMS: {np.median(b[e]):.3f}; en FN: {np.median(b[fn]):.3f}; en TP: {np.median(b[tp]):.3f}")
# Dentro de EMS, cerca del borde del humo: compara EMS bajo humo y fuera a <= 2 km del borde del humo (mismo frente)
from scipy import ndimage as ndi
dist_out = ndi.distance_transform_edt(~smoke)  # distancia al humo para lo de fuera
dist_in = ndi.distance_transform_edt(smoke)
band = 2000 / SCALE
for name, zone in (("humo, <=2 km del borde", smoke & (dist_in <= band)), ("fuera, <=2 km del borde", ~smoke & (dist_out <= band))):
    e = ems & zone
    print(f"{name}: EMS {e.sum()*HA:.0f} ha, exhaustividad {(e & BA).sum()/max(e.sum(),1):.3f}, mediana NBR EMS {np.median(nbr[e]):.3f}")

# cabeza oeste: x 650-1250, y 4350-5050, fuera de la AOI
sl = (slice(4350, 5050), slice(650, 1250))
z = ~aoi[sl]
n, s, B, ps = nbr[sl], smoke[sl], BA[sl], pass_nbr[sl]
print(f"\ncabeza oeste: {z.mean():.2f} fuera de AOI; humo {s.mean():.2f}")
print(f"  fuera AOI: BA {(B & z).sum()*HA:.0f} ha; NBR<-0,1 sin BA {(ps & ~B & z).sum()*HA:.0f} ha; NBR<0 sin BA {((n < 0) & ~B & z & scene.valid[sl]).sum()*HA:.0f} ha; NBR<0,05 sin BA {((n < 0.05) & ~B & z).sum()*HA:.0f} ha")
print(f"  B8A<0,15 sin BA fuera AOI {((b8a[sl] < 0.15) & ~B & z).sum()*HA:.0f} ha; B8A<0,12 {((b8a[sl] < 0.12) & ~B & z).sum()*HA:.0f} ha")
np.savez_compressed("/tmp/triaje-15-oct/verificar-madrid-avila/oeste.npz", nbr=n.astype(np.float32), smoke=s, ba=B, aoi=aoi[sl],
                    b8a=b8a[sl].astype(np.float32), b12=b12[sl].astype(np.float32), b04=b04[sl].astype(np.float32))
