"""Fuego de la imagen Wildfires (rojo/naranja/amarillo saturado) frente al fuego activo detectado."""
import sys; sys.path.insert(0, "/tmp/triaje-15-oct/scripts/calidad-niebla-huelva")
from common import *
from scipy import ndimage as ndi
tc, sw, wf = load_imgs()
z = np.load(OUT + "masks.npz"); k = {n: z[n] for n in z.files}
af = k["active_fire|high|"] | k["active_fire|low|clipped"] | k["active_fire|low|growth_only+jpeg"]
R, G, B = (wf[..., i].astype(int) for i in range(3))
fire_wf = (R >= 200) & (B <= 110) & (R - B >= 120)
fire_wf = ndi.binary_opening(fire_wf, np.ones((2, 2)))
lab, n = ndi.label(fire_wf, np.ones((3, 3)))
near_af = ndi.binary_dilation(af, iterations=3)
print("píxeles de fuego en Wildfires:", int(fire_wf.sum()), "en", n, "trozos; con fuego activo a ≤3 px:",
      f"{(fire_wf & near_af).sum()/fire_wf.sum():.0%}")
miss = []
for i in range(1, n + 1):
    m = lab == i
    if not (m & near_af).any():
        ys, xs = np.nonzero(m); miss.append((int(m.sum()), int(xs.mean()), int(ys.mean())))
print("trozos de Wildfires sin fuego activo cerca:", len(miss), sorted(miss, reverse=True)[:15])
near_wf = ndi.binary_dilation(fire_wf, iterations=6)
labf, nf = ndi.label(af, np.ones((3, 3)))
fp = []
for i in range(1, nf + 1):
    m = labf == i
    if not (m & near_wf).any():
        ys, xs = np.nonzero(m); fp.append((int(m.sum()), int(xs.mean()), int(ys.mean())))
print("trozos de fuego activo sin fuego en Wildfires a ≤6 px:", len(fp), sorted(fp, reverse=True))
print("área: fuego activo", int(af.sum()), "px2; fuego Wildfires", int(fire_wf.sum()), "px2")
img = wf.copy()
outline(img, af, (0, 255, 255), 1)
x0, y0, x1, y1 = 1000, 360, 1560, 1130
print(save(cv2.resize(img[y0:y1, x0:x1], None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST), "wildfires_vs_fuego_activo.png", 2000))
