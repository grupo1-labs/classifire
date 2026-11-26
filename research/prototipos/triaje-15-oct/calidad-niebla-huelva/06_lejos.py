"""Qué hay lejos del incendio: detecciones finales y NBR < -0,1 crudo (antes de los filtros) por zonas."""
import sys; sys.path.insert(0, "/tmp/triaje-15-oct/scripts/calidad-niebla-huelva")
from common import *
from scipy import ndimage as ndi
tc, sw, wf = load_imgs()
z = np.load(OUT + "masks.npz"); k = {n: z[n] for n in z.files}
ba = k["burned_area|high|"] | k["burned_area|nominal|"] | k["burned_area|nominal|gap_filled"]
af = k["active_fire|high|"] | k["active_fire|low|clipped"] | k["active_fire|low|growth_only+jpeg"]
env = np.load(OUT + "envolvente_visual.npy")
nbr = np.load(OUT + "nbr.npy")
near = ndi.binary_dilation(env, iterations=150)
print("área quemada a >150 px de la cicatriz:", int((ba & ~near).sum()), "px2; fuego activo:", int((af & ~near).sum()), "px2")
lab, n = ndi.label(ba & ~near, np.ones((3, 3)))
for i in range(1, n + 1):
    ys, xs = np.nonzero(lab == i)
    print("  trozo", len(xs), "px en", xs.min(), ys.min(), xs.max(), ys.max())
lab, n = ndi.label(af & ~near, np.ones((3, 3)))
for i in range(1, n + 1):
    ys, xs = np.nonzero(lab == i)
    print("  fuego", len(xs), "px en", xs.min(), ys.min(), xs.max(), ys.max())
raw = nbr < -0.1
print("NBR<-0.1 crudo en toda la imagen:", int(raw.sum()), "px2; fuera (>150 px) de la cicatriz:", int((raw & ~near).sum()))
zones = {"embalse (1850-2060,1100-1260)": (1850, 1100, 2060, 1260), "pueblo N (540-680,20-140)": (540, 20, 680, 140),
         "pueblo SO (250-400,1270-1380)": (250, 1270, 400, 1380), "campiña SE (1600-2500,1150-1546)": (1600, 1150, 2500, 1546),
         "campiña SO (0-900,1150-1546)": (0, 1150, 900, 1546), "mina (1320-1420,1075-1150)": (1320, 1075, 1420, 1150)}
for nm, (x0, y0, x1, y1) in zones.items():
    print(f"  {nm:36s} NBR<-0.1 crudo {raw[y0:y1, x0:x1].sum():6d} px2  final {ba[y0:y1, x0:x1].sum():5d} px2")
img = sw.copy(); img[raw & ~near] = (255, 0, 255); img[ba] = (0, 200, 255)
print(save(img, "nbr_crudo_lejos.png", 2000))
