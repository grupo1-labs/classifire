"""Pinta los contornos del análisis sobre la SWIR, la True Color y la Wildfires (vista entera y recortes)."""
import sys; sys.path.insert(0, "/tmp/triaje-15-oct/scripts/calidad-niebla-huelva")
from common import *
from skimage.draw import polygon as skpoly

tc, sw, wf = load_imgs()
a = load_analysis()
H, W = a["grid"]["height"], a["grid"]["width"]


def fmask(feat):
    """Máscara exacta: píxeles cuyo centro cae dentro (bordes en coordenadas de esquina)."""
    m = np.zeros((H, W), bool)
    for poly in feat["geometry"]["coordinates"]:
        ext = np.array(poly[0], float)
        e = np.zeros((H, W), bool)
        rr, cc = skpoly(ext[:, 1] - 0.5, ext[:, 0] - 0.5, (H, W)); e[rr, cc] = True
        for hole in poly[1:]:
            ho = np.array(hole, float)
            rr, cc = skpoly(ho[:, 1] - 0.5, ho[:, 0] - 0.5, (H, W)); e[rr, cc] = False
        m |= e
    return m


masks = {}
for L in a["layers"]:
    for f in L["contours"]["pixel"]["features"]:
        key = (L["kind"], f["properties"]["level"], "+".join(f["properties"].get("reasons", [])))
        masks[key] = masks.get(key, np.zeros((H, W), bool)) | fmask(f)
for k, m in masks.items():
    print(k, int(m.sum()))
np.savez_compressed(OUT + "masks.npz", **{"|".join(k): v for k, v in masks.items()})

ba_high = masks[("burned_area", "high", "")]
ba_nom = masks[("burned_area", "nominal", "")]
ba_gap = masks[("burned_area", "nominal", "gap_filled")]
af_high = masks[("active_fire", "high", "")]
af_clip = masks[("active_fire", "low", "clipped")]
af_grow = masks[("active_fire", "low", "growth_only+jpeg")]
smoke = masks[("smoke", "nominal", "")]
ba = ba_high | ba_nom | ba_gap
af = af_high | af_clip | af_grow
print("burned union", int(ba.sum()), "fire union", int(af.sum()))

# Colores (RGB)
C_BA_HIGH = (255, 0, 255)     # magenta: área quemada probable (high)
C_BA_NOM = (0, 255, 255)      # cian: área quemada posible (nominal)
C_BA_GAP = (255, 255, 255)    # blanco: hueco rellenado por el cierre
C_AF_HIGH = (255, 255, 0)     # amarillo: fuego activo alto (semilla)
C_AF_CLIP = (255, 128, 0)     # naranja: fuego activo bajo (255 recortado)
C_AF_GROW = (0, 255, 0)       # verde lima: fuego activo bajo (solo crecimiento, JPEG)
C_SMOKE = (40, 40, 255)       # azul: humo


def blend(img, m, color, alpha):
    out = img.astype(np.float32)
    out[m] = out[m] * (1 - alpha) + np.array(color, np.float32) * alpha
    return out.astype(np.uint8)


def draw(base, fill=True, thick=1, which=("ba", "af", "smoke")):
    img = base.copy()
    if "ba" in which:
        if fill:
            img = blend(img, ba_nom, C_BA_NOM, 0.30)
            img = blend(img, ba_high, C_BA_HIGH, 0.40)
            img = blend(img, ba_gap, C_BA_GAP, 0.45)
        outline(img, ba_nom, C_BA_NOM, thick)
        outline(img, ba_high, C_BA_HIGH, thick)
    if "af" in which:
        if fill:
            img = blend(img, af_grow, C_AF_GROW, 0.5)
            img = blend(img, af_clip, C_AF_CLIP, 0.6)
            img = blend(img, af_high, C_AF_HIGH, 0.6)
        outline(img, af_grow, C_AF_GROW, thick)
        outline(img, af_clip, C_AF_CLIP, thick)
        outline(img, af_high, C_AF_HIGH, thick)
    if "smoke" in which:
        outline(img, smoke, C_SMOKE, max(2, thick + 1))
    return img


def outer_perimeter(m):
    """Perímetro exterior del área quemada: contorno externo de cada trozo, sin huecos."""
    cs, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return cs


# Vistas enteras
save(draw(sw, fill=True, thick=2), "overview_swir_todo.png", 2000)
save(draw(tc, fill=True, thick=2), "overview_tc_todo.png", 2000)
save(draw(wf, fill=False, thick=2, which=("ba", "af")), "overview_wildfires_contornos.png", 2000)
# Solo perímetro exterior (lo que pide el básico) sobre la SWIR
img = sw.copy()
cv2.drawContours(img, outer_perimeter(ba), -1, (255, 255, 0), 2)
save(img, "overview_swir_perimetro_exterior.png", 2000)


def crop4(name, x0, y0, x1, y1, scale=1):
    """4 paneles: SWIR | SWIR+capas | TC+capas | Wildfires, a resolución completa (o ampliada)."""
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    pan = []
    for base, ov in [(sw, False), (sw, True), (tc, True), (wf, False)]:
        im = draw(base, fill=False, thick=1) if ov else base.copy()
        c = im[y0:y1, x0:x1]
        if scale != 1:
            c = cv2.resize(c, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
        c = cv2.copyMakeBorder(c, 0, 0, 0, 4, cv2.BORDER_CONSTANT, value=(0, 0, 0))
        pan.append(c)
    top = np.hstack(pan[:2]); bot = np.hstack(pan[2:])
    grid = np.vstack([top, np.zeros((4, top.shape[1], 3), np.uint8), bot])
    p = save(grid, name)
    print(p, grid.shape, (x0, y0, x1, y1))

crops = {
    "crop_incendio_principal.png": (800, 370, 1600, 1140, 1),
    "crop_frente_norte.png": (1150, 360, 1400, 560, 3),
    "crop_frente_este.png": (1400, 480, 1600, 840, 2),
    "crop_frente_oeste_parcelas.png": (960, 520, 1200, 720, 3),
    "crop_frente_sur.png": (1060, 960, 1400, 1130, 3),
    "crop_centro_humo_sobre_cicatriz.png": (1080, 700, 1380, 1000, 2),
    "crop_humo_NE.png": (1100, 0, 2200, 880, 1),
    "crop_sureste_foco_agricola.png": (2300, 1240, 2500, 1420, 4),
    "crop_mina_sur.png": (1290, 1040, 1440, 1160, 4),
    "crop_embalse.png": (1820, 1080, 2080, 1260, 2),
    "crop_urbano_norte.png": (500, 0, 700, 160, 3),
    "crop_urbano_suroeste.png": (220, 1240, 420, 1400, 3),
    "crop_industria_oeste.png": (60, 590, 200, 720, 4),
}
for n, (x0, y0, x1, y1, s) in crops.items():
    crop4(n, x0, y0, x1, y1, s)
