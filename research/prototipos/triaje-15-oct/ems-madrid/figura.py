"""Figuras: nuestro contorno del área quemada y el de EMS (26 jul) sobre la True Color oficial reducida, y un
zoom de la ventana del AOI con aciertos, lo que sobra y lo que falta.

Uso (desde backend/): PYTHONPATH=. uv run --with matplotlib python figura.py ANALYSIS_JSON TRUE_COLOR OUT_DIR LABEL
Necesita OUT_DIR/LABEL-ventana.npz y OUT_DIR/LABEL-metricas.json de metricas.py.
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from PIL import Image  # noqa: E402
from rasterio.features import rasterize  # noqa: E402
from rasterio.transform import Affine  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402
from shapely.geometry import shape  # noqa: E402

from tests.acceptance import r09_ref  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
analysis_path, tc_path, out_dir, label = sys.argv[1:5]
out = Path(out_dir)
A = json.loads(Path(analysis_path).read_text())
M = json.loads((out / f"{label}-metricas.json").read_text())
W, H = A["grid"]["width"], A["grid"]["height"]
T = Affine(*A["georeference"]["transform"])
inv = ~T
layers = {L["kind"]: L for L in A["layers"]}
products = M["products"]

# Colores Okabe-Ito (seguros con daltonismo).
OURS, EMSC, TP, FP, FN, FIRE = "#E69F00", "#56B4E9", "#009E73", "#D55E00", "#0072B2", "#CC79A7"


def to_px(geoms):
    """lon/lat (CRS84) → píxel de la imagen por la georreferencia del análisis."""
    return [shapely.transform(g, lambda xy: np.column_stack((inv.a * xy[:, 0] + inv.b * xy[:, 1] + inv.c,
                                                             inv.d * xy[:, 0] + inv.e * xy[:, 1] + inv.f)))
            for g in geoms]


ems_burn = to_px([g for p in products for g in r09_ref.ems_layer(p, "observedEventA")[0]])
ems_aoi = to_px([g for p in products for g in r09_ref.ems_layer(p, "areaOfInterestA")[0]])
ems_lines = to_px([g for p in products for g in r09_ref.ems_layer(p, "observedEventL")[0]])
ems_pts = to_px([g for p in products for g in r09_ref.ems_layer(p, "observedEventP")[0]])
ours = [shape(f["geometry"]) for f in layers["burned_area"]["contours"]["pixel"]["features"]]
fire = [shape(f["geometry"]) for f in layers["active_fire"]["contours"]["pixel"]["features"]]


def edge(mask, width=1):
    e = mask & ~ndi.binary_erosion(mask, iterations=width)
    return e


def mask_at(geoms, shape_, scale, x0=0, y0=0):
    """Rasteriza geometrías en píxeles de la imagen a una rejilla reducida (scale px de imagen por celda)."""
    if not geoms:
        return np.zeros(shape_, bool)
    tr = Affine.translation(x0, y0) * Affine.scale(scale)
    return rasterize(geoms, out_shape=shape_, transform=tr, dtype="uint8", all_touched=False).astype(bool)


img = Image.open(tc_path).convert("RGB")
fmt = lambda x, d=2: f"{x:.{d}f}".replace(".", ",")  # noqa: E731
miles = lambda x: f"{x:,.0f}".replace(",", ".")  # noqa: E731
b = M["burned_todo"]

# 1) Vista general: toda la imagen reducida ×5.
s = 5
small = np.asarray(img.resize((W // s, H // s), Image.Resampling.BOX)).astype(np.float32) / 255
sh = small.shape[:2]
m_ours = mask_at(ours, sh, s)
m_ems = mask_at(ems_burn, sh, s)
m_aoi = mask_at(ems_aoi, sh, s)
m_fire = ndi.binary_dilation(mask_at(fire, sh, s, ), iterations=1)
rgb = small * 0.85
for m, c in ((edge(m_aoi), "#FFFFFF"), (edge(m_ems, 2), EMSC), (edge(m_ours, 1), OURS), (m_fire, FIRE)):
    rgb[m] = matplotlib.colors.to_rgb(c)
fig, ax = plt.subplots(figsize=(sh[1] / 100, sh[0] / 100 + 0.9), dpi=100)
ax.imshow(rgb)
ax.set_axis_off()
ax.set_title(
    f"Ávila-Madrid 26 jul (imagen oficial, situada por registro) frente a EMS EMSR900 del 26 jul ({' + '.join(products)})\n"
    f"En el AOI: IoU {fmt(b['iou'])} · recall {fmt(b['recall'])} · precisión {fmt(b['precision'])} · "
    f"nuestra {miles(b['a_pred_ha'])} ha · EMS {miles(b['a_ref_ha'])} ha", fontsize=11)
ax.legend(handles=[Line2D([], [], color=OURS, lw=2, label="Nuestra área quemada (contorno)"),
                   Line2D([], [], color=EMSC, lw=2, label="Área quemada de EMS, 26 jul"),
                   Line2D([], [], color="white", lw=2, label="AOI de EMS (26 jul)"),
                   Patch(color=FIRE, label="Nuestro fuego activo")],
          loc="lower right", fontsize=9, framealpha=0.85)
fig.tight_layout()
fig.savefig(out / f"{label}-general.png", dpi=100)
plt.close(fig)

# 2) Zoom de la ventana del AOI con aciertos (TP), lo que sobra (FP) y lo que falta (FN), en el dominio de EMS.
z = np.load(out / f"{label}-ventana.npz")
c0, r0, c1, r1 = (int(v) for v in z["window_px"])
dom, ems, pred, firew = z["domain"], z["ems"], z["pred"], z["fire"]
f = max(1, int(np.ceil((c1 - c0) / 2000)))
hh, ww = (r1 - r0) // f, (c1 - c0) // f
crop = np.asarray(img.crop((c0, r0, c0 + ww * f, r0 + hh * f)).resize((ww, hh), Image.Resampling.BOX)).astype(np.float32) / 255


def down(m):
    m = m[: hh * f, : ww * f]
    return m.reshape(hh, f, ww, f).mean(axis=(1, 3)) >= 0.5


d, e, p = down(dom), down(ems), down(pred)
rgb = crop * 0.75
alpha = 0.55
for m, c in (((p & e & d), TP), ((p & ~e & d), FP), ((~p & e & d), FN)):
    rgb[m] = rgb[m] * (1 - alpha) + np.array(matplotlib.colors.to_rgb(c)) * alpha
outside = p & ~d  # lo nuestro fuera del dominio de EMS (fuera del AOI o sin analizar)
rgb[edge(outside)] = matplotlib.colors.to_rgb(OURS)
rgb[edge(d)] = (1, 1, 1)
fw = ndi.binary_dilation(down(firew) | (firew[: hh * f, : ww * f].reshape(hh, f, ww, f).any(axis=(1, 3))), iterations=1)
rgb[fw] = matplotlib.colors.to_rgb(FIRE)
fig, ax = plt.subplots(figsize=(ww / 100, hh / 100 + 1.0), dpi=100)
ax.imshow(rgb)
for g in ems_lines:
    for part in getattr(g, "geoms", [g]):
        x, y = np.asarray(part.coords).T
        ax.plot((x - c0) / f, (y - r0) / f, color="white", lw=1.6)
        ax.plot((x - c0) / f, (y - r0) / f, color="black", lw=0.6, ls="--")
if ems_pts:
    ax.scatter([(g.x - c0) / f for g in ems_pts], [(g.y - r0) / f for g in ems_pts], marker="x", s=40, c="white",
               linewidths=1.6, zorder=5)
ax.set_axis_off()
fr = M["fire_todo"]["front"]
hs = M["fire_todo"]["hotspots"]
comp40 = fr.get("completeness", {}).get("40", fr.get("completeness", {}).get(40, float("nan")))
rec40 = hs.get("40", {}).get("recall", float("nan"))
ax.set_title(
    f"Ventana del AOI de EMS (x {c0}–{c1}, y {r0}–{r1} px de la imagen, ×{f}). Dentro del dominio de EMS: "
    f"IoU {fmt(b['iou'])}, recall {fmt(b['recall'])}, precisión {fmt(b['precision'])}\n"
    f"Fuego activo: frente de EMS cubierto a 40 m {fmt(comp40)} · llamas de EMS con fuego nuestro a 40 m {fmt(rec40)} "
    f"({hs.get('n_ref', 0)} puntos)", fontsize=10)
ax.legend(handles=[Patch(color=TP, label="Las dos (acierto)"), Patch(color=FP, label="Solo nuestra (sobra)"),
                   Patch(color=FN, label="Solo EMS (falta)"),
                   Line2D([], [], color=OURS, lw=2, label="Nuestra, fuera del dominio de EMS"),
                   Line2D([], [], color="white", lw=2, label="Dominio de EMS (AOI analizado)"),
                   Patch(color=FIRE, label="Nuestro fuego activo"),
                   Line2D([], [], color="white", lw=2, ls="--", label="Frentes de EMS"),
                   Line2D([], [], color="white", marker="x", lw=0, label="Llamas activas de EMS")],
          loc="lower left", fontsize=8, framealpha=0.85)
fig.tight_layout()
fig.savefig(out / f"{label}-zoom-aoi.png", dpi=100)
plt.close(fig)
print("figuras:", out / f"{label}-general.png", out / f"{label}-zoom-aoi.png")
