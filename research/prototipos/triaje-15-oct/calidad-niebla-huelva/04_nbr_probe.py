"""NBR de la escena (con la carga del backend) por sectores, envolvente visual de la cicatriz y una sonda de
crecimiento por histéresis (no toca el repo: solo mide qué daría)."""
import sys; sys.path.insert(0, "/tmp/triaje-15-oct/scripts/calidad-niebla-huelva")
from common import *
from scipy import ndimage as ndi
from wildfire.inputs.png_pair import InputFile
from wildfire.inputs.dispatch import load

tc, sw, wf = load_imgs()
files = [InputFile(P + "True_color.jpg", open(D + P + "True_color.jpg", "rb").read()),
         InputFile(P + "SWIR.jpg", open(D + P + "SWIR.jpg", "rb").read())]
scene = load(files)
b04, b8a, b12 = (scene.bands[b] for b in ("B04", "B8A", "B12"))
tot = b8a + b12
nbr = np.divide(b8a - b12, tot, out=np.zeros_like(tot), where=tot > 0)
np.save(OUT + "nbr.npy", nbr)
z = np.load(OUT + "masks.npz"); k = {n: z[n] for n in z.files}
ba = k["burned_area|high|"] | k["burned_area|nominal|"] | k["burned_area|nominal|gap_filled"]
af = k["active_fire|high|"] | k["active_fire|low|clipped"] | k["active_fire|low|growth_only+jpeg"]
smoke = k["smoke|nominal|"]

sectors = {
    "nucleo (1100-1250,560-760)": (1100, 560, 1250, 760),
    "lobulo SO (850-1080,800-1050)": (850, 800, 1080, 1050),
    "sector E (1380-1480,500-780)": (1380, 500, 1480, 780),
    "banda humo centro (1160-1320,900-990)": (1160, 900, 1320, 990),
    "tras frente N (1220-1300,445-520)": (1220, 445, 1300, 520),
    "vegetacion sana O (500-700,700-900)": (500, 700, 700, 900),
    "campina SE (1900-2400,1200-1500)": (1900, 1200, 2400, 1500),
}
print("sector | NBR p10 p50 p90 | %NBR<-0.1 | %NBR<0 | %detectado")
for n, (x0, y0, x1, y1) in sectors.items():
    v = nbr[y0:y1, x0:x1]
    print(f"{n:40s} {np.percentile(v,10):+.2f} {np.percentile(v,50):+.2f} {np.percentile(v,90):+.2f} | "
          f"{(v<-0.1).mean():.0%} | {(v<0).mean():.0%} | {ba[y0:y1, x0:x1].mean():.0%}")

# Envolvente visual: NBR suavizado < 0 (B12 > B8A en media), trozo que toca lo detectado, sin huecos.
sm = ndi.gaussian_filter(nbr, 4)
cand = (sm < 0) & (tot >= 0.1)
lab, n = ndi.label(cand)
ids = np.unique(lab[ba & cand]); ids = ids[ids > 0]
sizes = ndi.sum(cand, lab, ids)
main_id = ids[np.argmax(sizes)]
env = ndi.binary_fill_holes(lab == main_id)
env = cv2.morphologyEx(env.astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))).astype(bool)
lab2, _ = ndi.label(env); s2 = np.bincount(lab2.ravel()); s2[0] = 0
env = lab2 == np.argmax(s2)
env = ndi.binary_fill_holes(env)
np.save(OUT + "envolvente_visual.npy", env)
cs, _ = cv2.findContours(env.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
per_env = sum(cv2.arcLength(c, True) for c in cs)
print(f"envolvente visual: {int(env.sum())} px2, perímetro exterior {per_env:.0f} px")
print(f"  detectado dentro: {int((ba & env).sum())} ({(ba & env).sum()/env.sum():.0%} de la envolvente); "
      f"detectado fuera: {int((ba & ~env).sum())} px2")
print(f"  envolvente bajo humo: {int((env & smoke).sum())} px2 ({(env & smoke).sum()/env.sum():.0%}); "
      f"detectado en esa parte: {(ba & env & smoke).sum()/max(1,(env & smoke).sum()):.0%}; "
      f"fuera del humo: {(ba & env & ~smoke).sum()/max(1,(env & ~smoke).sum()):.0%}")
print(f"  NBR<-0.1 dentro de la envolvente: {((nbr<-0.1)&env).sum()/env.sum():.0%}; NBR<0: {((nbr<0)&env).sum()/env.sum():.0%}")

# Sonda: histéresis. Semillas = lo detectado; crece por NBR < t conexo (8), cierre 2 px y rellenar huecos.
for t in (0.0, -0.05):
    grow = (nbr < t) & (tot >= 0.1)
    lab, _ = ndi.label(grow | ba, np.ones((3, 3)))
    keep = np.unique(lab[ba]); keep = keep[keep > 0]
    g = np.isin(lab, keep)
    g = cv2.morphologyEx(g.astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))).astype(bool)
    gf = ndi.binary_fill_holes(g)
    labg, ng = ndi.label(gf, np.ones((3, 3)))
    sz = np.bincount(labg.ravel()); sz[0] = 0
    mainc = labg == np.argmax(sz)
    cs, _ = cv2.findContours(mainc.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    per = sum(cv2.arcLength(c, True) for c in cs)
    print(f"sonda NBR<{t}: total {int(gf.sum())} px2 en {ng} trozos; principal {int(mainc.sum())} px2, perímetro ext {per:.0f} px; "
          f"cubre {(gf & env).sum()/env.sum():.0%} de la envolvente; fuera de ella {int((gf & ~env).sum())} px2; "
          f"en vegetación sana O {gf[700:900,500:700].mean():.1%}")
    if t == 0.0:
        np.save(OUT + "sonda_histeresis_t0.npy", gf)

# Vistas: envolvente (amarillo) + detectado (cian relleno) + omisiones dentro de la envolvente (rojo)
img = sw.copy()
img[ba] = (0, 200, 255)
img[env & ~ba & ~smoke] = (255, 40, 40)
img[env & ~ba & smoke] = (255, 160, 0)
img[af] = (255, 255, 0)
cv2.drawContours(img, cs_env := cv2.findContours(env.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], -1, (255, 255, 255), 2)
x0, y0, x1, y1 = 800, 370, 1600, 1140
pan = [sw[y0:y1, x0:x1], img[y0:y1, x0:x1]]
pan = [cv2.copyMakeBorder(p, 0, 0, 0, 4, cv2.BORDER_CONSTANT, value=(0, 0, 0)) for p in pan]
print(save(np.hstack(pan), "omisiones_envolvente.png"))
# Vista de la sonda
gf = np.load(OUT + "sonda_histeresis_t0.npy")
img2 = sw.copy()
cv2.drawContours(img2, cv2.findContours(gf.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], -1, (255, 255, 0), 2)
img3 = sw.copy()
cv2.drawContours(img3, cv2.findContours(ba.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[0], -1, (0, 255, 255), 1)
pan = [img3[y0:y1, x0:x1], img2[y0:y1, x0:x1]]
pan = [cv2.copyMakeBorder(p, 0, 0, 0, 4, cv2.BORDER_CONSTANT, value=(0, 0, 0)) for p in pan]
print(save(np.hstack(pan), "sonda_perimetro_actual_vs_histeresis.png"))
