"""Humo relleno sobre la True Color (vista entera) y huecos del humo junto a los frentes."""
import sys; sys.path.insert(0, "/tmp/triaje-15-oct/scripts/calidad-niebla-huelva")
from common import *
from scipy import ndimage as ndi
tc, sw, wf = load_imgs()
z = np.load(OUT + "masks.npz"); k = {n: z[n] for n in z.files}
smoke = k["smoke|nominal|"]
af = k["active_fire|high|"] | k["active_fire|low|clipped"] | k["active_fire|low|growth_only+jpeg"]
img = tc.astype(np.float32)
img[smoke] = img[smoke] * 0.55 + np.array((0, 60, 255)) * 0.45
img = img.astype(np.uint8)
outline(img, smoke, (0, 0, 255), 2)
img[af] = (255, 255, 0)
pan = [tc[0:1200, 700:2300], img[0:1200, 700:2300]]
pan = [cv2.copyMakeBorder(p, 0, 0, 0, 4, cv2.BORDER_CONSTANT, value=(0, 0, 0)) for p in pan]
print(save(np.hstack(pan), "humo_tc_relleno.png", 2000))
# Huecos del humo (rellenar huecos del humo y ver cuánto añade)
filled = ndi.binary_fill_holes(smoke)
print("humo", int(smoke.sum()), "con huecos rellenos", int(filled.sum()), "huecos", int((filled & ~smoke).sum()))
lab, n = ndi.label(filled & ~smoke)
s = ndi.sum(filled & ~smoke, lab, range(1, n + 1))
for i in np.argsort(s)[::-1][:5]:
    ys, xs = np.nonzero(lab == i + 1)
    print("hueco", int(s[i]), "bbox", xs.min(), ys.min(), xs.max(), ys.max())
# Brillo/blancura de la TC: dentro y fuera del humo, junto al fuego (para ver humo no detectado)
gray = tc.mean(axis=2)
near = ndi.binary_dilation(af, iterations=60)
for name, m in [("humo detectado", smoke), ("junto al fuego, fuera del humo", near & ~smoke), ("lejos (resto)", ~near & ~smoke)]:
    print(f"{name:32s} brillo TC p50 {np.median(gray[m]):.0f}  azul-rojo p50 {np.median(tc[...,2][m].astype(int)-tc[...,0][m].astype(int)):+.0f}")
