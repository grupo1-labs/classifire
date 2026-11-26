import sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, "/tmp/fp-sondeo"); sys.path.insert(0, "backend")
import numpy as np
from scipy import ndimage as ndi
import sondeo as s
from tests.acceptance import r09_ref
from wildfire.inputs import InputFile, load
folder = s.REPO / "data/external/casos/sierra-oeste-2026-07-16/png-lineal"
scene = load([InputFile(p.name, p.read_bytes()) for p in (folder / "true_color.png", folder / "swir.png")], 20.0)
dets = s.detect(scene); det = dets["burned_area"]
print("motivos:", list(det.reason_masks))
b = scene.bands
T, crs, shape = r09_ref.case_grid(folder)
wc = s.worldcover(T, crs, shape) == 80
ndwi = (b["B03"] - b["B8A"]) / np.maximum(b["B03"] + b["B8A"], 1e-6)
water = (ndwi > 0) & scene.valid
ring = ndi.distance_transform_edt(~water) <= 3
bed = wc & ~water                       # lecho del embalse lleno (WorldCover) que hoy está en seco
nbr = (b["B8A"] - b["B12"]) / np.maximum(b["B8A"] + b["B12"], 1e-6)
flag = (nbr < -0.1) & (b["B8A"] + b["B12"] >= 0.1) & scene.valid
gap = det.reason_masks.get("gap_filled", np.zeros_like(det.mask))
for name, zone in (("lecho en seco (WorldCover agua, hoy tierra)", bed), ("franja de 60 m junto al agua", ring & ~bed)):
    m = det.mask & zone
    print(f"{name}: marcado {m.sum()*.04:.0f} ha de {zone.sum()*.04:.0f} ha de la zona;"
          f" con NBR<-0,1 por sí mismo {(m & flag).sum()*.04:.0f} ha, añadido por el cierre {(m & gap).sum()*.04:.0f} ha;"
          f" de la zona entera, el {flag[zone].mean()*100:.0f} % pasa el NBR")
fire = dets["active_fire"].mask
d_fire = ndi.distance_transform_edt(~fire) * 20 / 1000
m = det.mask & (bed | ring)
print(f"distancia del agua marcada al fuego de El Barraco: mediana {np.median(d_fire[m]):.1f} km, máx {d_fire[m].max():.1f} km")
