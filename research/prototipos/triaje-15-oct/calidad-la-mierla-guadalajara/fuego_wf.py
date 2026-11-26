# Fuego activo frente a la imagen Wildfires: focos que resalta Wildfires (naranja/amarillo saturado) y
# cuántos coge nuestro detector.
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
O = Path("/tmp/triaje-15-oct/calidad-la-mierla-guadalajara")
D = Path("data/reto/la-mierla-guadalajara")
P = "2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_"
M = np.load(O / "masks.npz")
wf = np.asarray(Image.open(D / f"{P}Wildfires.jpg").convert("RGB")).astype(int)
tc = np.asarray(Image.open(D / f"{P}True_color.jpg").convert("RGB")).astype(int)
R, G, B = wf[..., 0], wf[..., 1], wf[..., 2]
# Wildfires pinta el fuego encima de la True Color: rojo/naranja/amarillo muy saturado que la True Color no tiene
dif = np.abs(wf - tc).sum(-1)
wfire = (R >= 180) & (R - B >= 110) & (dif >= 60)
wfire = ndi.binary_opening(wfire, np.ones((1, 1), bool))
E8 = np.ones((3, 3), bool)
lab, n = ndi.label(wfire, E8)
sizes = ndi.sum(wfire, lab, range(1, n + 1))
print("Wildfires: px", wfire.sum(), "focos", n, "focos >=2 px", (sizes >= 2).sum())
fire = M["fire"]
fl, fn = ndi.label(fire, E8)
print("nuestro fuego: px", fire.sum(), "trozos", fn)
near = ndi.binary_dilation(fire, E8, iterations=3)
hit = np.array(ndi.maximum(near, lab, range(1, n + 1)), bool)
big = sizes >= 3
print(f"focos Wildfires (>=3 px) detectados a <=3 px: {hit[big].sum()}/{big.sum()}  px cubiertos {sizes[big & hit].sum():.0f}/{sizes[big].sum():.0f}")
# focos perdidos ordenados por tamaño
com = ndi.center_of_mass(wfire, lab, range(1, n + 1))
miss = [(int(sizes[i]), int(com[i][1]), int(com[i][0])) for i in range(n) if big[i] and not hit[i]]
miss.sort(reverse=True)
print("perdidos (px, x, y):", miss[:25])
# nuestros trozos sin foco en Wildfires
wnear = ndi.binary_dilation(wfire, E8, iterations=3)
fh = np.array(ndi.maximum(wnear, fl, range(1, fn + 1)), bool)
fs = ndi.sum(fire, fl, range(1, fn + 1)); fcom = ndi.center_of_mass(fire, fl, range(1, fn + 1))
lv = M["fire_level"]
print("nuestros trozos con foco Wildfires:", fh.sum(), "/", fn)
for i in range(fn):
    if not fh[i]:
        m = fl == i + 1
        print("  sin foco WF: px", int(fs[i]), "centro", (int(fcom[i][1]), int(fcom[i][0])), "niveles", np.bincount(lv[m], minlength=4)[1:].tolist(), "smoke", bool(M["smoke"][m].any()))
np.save(O / "wf_fire.npy", wfire)
