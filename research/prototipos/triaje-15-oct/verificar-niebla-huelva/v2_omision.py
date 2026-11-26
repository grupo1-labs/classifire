"""NH-2: ¿lo omitido dentro de la envolvente es quemado? Recortes a resolución completa y colores frente a controles."""
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

D = "data/reto/niebla-huelva/"
P = "2026-08-08-00_00_2026-08-08-23_59_Sentinel-2_L2A_"
OUT = "/tmp/triaje-15-oct/verificar-niebla-huelva/"
tc = np.array(Image.open(D + P + "True_color.jpg").convert("RGB"))
sw = np.array(Image.open(D + P + "SWIR.jpg").convert("RGB"))
wf = np.array(Image.open(D + P + "Wildfires.jpg").convert("RGB"))
z = np.load(OUT + "masks.npz")
high, nom, gap, smoke, fire = (z[k] for k in ("high", "nom", "gap", "smoke", "fire"))
ba = high | nom | gap
nbr = np.load(OUT + "nbr.npy")
env = np.load("/tmp/triaje-15-oct/calidad-niebla-huelva/envolvente_visual.npy")
H, W = ba.shape
om = env & ~ba
om_band = om & (nbr >= -0.1) & (nbr < 0)
om_pos = om & (nbr >= 0)
far = ~ndi.binary_dilation(env, iterations=150)

# Controles de color (fuera del humo y del fuego)
clean = ~smoke & ~ndi.binary_dilation(fire, iterations=3)
groups = {
    "quemado detectado probable (NBR<-0.25)": ba & (nbr < -0.25) & clean,
    "quemado detectado posible (-0.25..-0.1)": ba & (nbr >= -0.25) & (nbr < -0.1) & clean,
    "OMITIDO dentro env, NBR -0.1..-0.05": om & (nbr >= -0.1) & (nbr < -0.05) & clean,
    "OMITIDO dentro env, NBR -0.05..0": om & (nbr >= -0.05) & (nbr < 0) & clean,
    "OMITIDO dentro env, NBR >= 0": om_pos & clean,
    "lejos, NBR -0.1..0 (suelo seco sin fuego)": far & (nbr >= -0.1) & (nbr < 0),
    "lejos, NBR > +0.1 (vegetación)": far & (nbr > 0.1),
    "anillo 5-25 px fuera de env, NBR>0": ndi.binary_dilation(env, iterations=25) & ~ndi.binary_dilation(env, iterations=5) & (nbr > 0) & clean,
    "anillo 5-25 px fuera de env, NBR -0.1..0": ndi.binary_dilation(env, iterations=25) & ~ndi.binary_dilation(env, iterations=5) & (nbr >= -0.1) & (nbr < 0) & clean,
}
print(f"{'grupo':45s} {'n':>7s} | TC RGB mediana   | SWIR RGB mediana | WF RGB mediana")
for n, m in groups.items():
    f = lambda im: "%3d %3d %3d" % tuple(np.median(im[m], axis=0))
    print(f"{n:45s} {int(m.sum()):7d} | {f(tc)}      | {f(sw)}      | {f(wf)}")


def panel(x0, y0, x1, y1, s, name):
    def up(im):
        return cv2.resize(im[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST)
    ov = sw.copy().astype(np.float32)
    ov[om_band] = ov[om_band] * 0.45 + np.array((255, 0, 0)) * 0.55
    ov[om_pos] = ov[om_pos] * 0.45 + np.array((0, 90, 255)) * 0.55
    ov = ov.astype(np.uint8)
    o = up(ov)
    cs, _ = cv2.findContours(ba[y0:y1, x0:x1].astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(o, [((c + 0.5) * s - 0.5).astype(np.int32) for c in cs], -1, (0, 255, 255), 1)
    ce, _ = cv2.findContours(env[y0:y1, x0:x1].astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(o, [((c + 0.5) * s - 0.5).astype(np.int32) for c in ce], -1, (255, 255, 255), 2)
    pans = [up(sw), up(tc), up(wf), o]
    pans = [cv2.copyMakeBorder(p, 0, 4, 0, 4, cv2.BORDER_CONSTANT, value=(0, 0, 0)) for p in pans]
    g = np.vstack([np.hstack(pans[:2]), np.hstack(pans[2:])])
    Image.fromarray(g).save(OUT + name)
    print(name, g.shape)


panel(850, 800, 1080, 1050, 3, "nh2_lobulo_SO_x3.png")  # SWIR | TC / WF | omisión
panel(1340, 480, 1520, 800, 2, "nh2_sector_E_x2.png")
# Control: campiña con NBR -0.1..0 sin fuego, mismo formato
panel(1900, 1250, 2130, 1500, 3, "nh2_control_campina_x3.png")
