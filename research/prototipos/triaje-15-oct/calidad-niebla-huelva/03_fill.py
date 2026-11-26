"""Vista de cobertura: máscara rellena (sin bordes) para ver huecos; envolvente y perímetros."""
import sys; sys.path.insert(0, "/tmp/triaje-15-oct/scripts/calidad-niebla-huelva")
from common import *
from scipy import ndimage as ndi

tc, sw, wf = load_imgs()
z = np.load(OUT + "masks.npz")
k = {n: z[n] for n in z.files}
ba_high = k["burned_area|high|"]; ba_nom = k["burned_area|nominal|"]; ba_gap = k["burned_area|nominal|gap_filled"]
af = k["active_fire|high|"] | k["active_fire|low|clipped"] | k["active_fire|low|growth_only+jpeg"]
smoke = k["smoke|nominal|"]
ba = ba_high | ba_nom | ba_gap
H, W = ba.shape

def paint(base):
    img = base.copy()
    img[ba_nom] = (0, 200, 255)
    img[ba_gap] = (255, 255, 255)
    img[ba_high] = (255, 0, 255)
    img[af] = (255, 255, 0)
    return img

x0, y0, x1, y1 = 800, 370, 1600, 1140
pan = [sw[y0:y1, x0:x1], paint(sw)[y0:y1, x0:x1], wf[y0:y1, x0:x1], paint(wf)[y0:y1, x0:x1]]
pan = [cv2.copyMakeBorder(p, 0, 4, 0, 4, cv2.BORDER_CONSTANT, value=(0, 0, 0)) for p in pan]
save(np.vstack([np.hstack(pan[:2]), np.hstack(pan[2:])]), "fill_incendio_principal.png")

# Estadísticas: componentes, huecos, envolvente
lab, n = ndi.label(ba, structure=np.ones((3, 3)))
sizes = ndi.sum(ba, lab, range(1, n + 1))
print("componentes (8-conexas)", n, "mayores", sorted(sizes.astype(int))[::-1][:8])
lab4, n4 = ndi.label(ba)
print("componentes (4-conexas)", n4)
filled = ndi.binary_fill_holes(ba)
print("área mask", int(ba.sum()), "con huecos rellenos", int(filled.sum()), "huecos", int(filled.sum() - ba.sum()))
# Envolvente del incendio principal: cierre 7 px + rellenar huecos, trozo mayor
for r in (3, 5, 8, 12):
    se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    env = cv2.morphologyEx(ba.astype(np.uint8), cv2.MORPH_CLOSE, se).astype(bool)
    env = ndi.binary_fill_holes(env)
    l, nn = ndi.label(env)
    s = ndi.sum(env, l, range(1, nn + 1))
    main = l == (np.argmax(s) + 1)
    cs, _ = cv2.findContours(main.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    per = sum(cv2.arcLength(c, True) for c in cs)
    print(f"cierre r={r}: trozo principal {int(main.sum())} px2, perímetro exterior {per:.0f} px, quemado dentro {int((ba & main).sum())} ({(ba & main).sum() / main.sum():.0%})")
    if r == 8:
        np.save(OUT + "envolvente_r8.npy", main)
# Perímetro total de todos los contornos (exteriores + huecos), como hace la medida
cs, _ = cv2.findContours(ba.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
print("perímetro todos los anillos", round(sum(cv2.arcLength(c, True) for c in cs)), "anillos", len(cs))
cs, _ = cv2.findContours(ba.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
print("perímetro solo exteriores", round(sum(cv2.arcLength(c, True) for c in cs)), "anillos ext", len(cs))
