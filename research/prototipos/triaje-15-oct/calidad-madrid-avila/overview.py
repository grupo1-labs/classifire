"""Vistas enteras reducidas (factor 5) y cifras frente a EMS 26 jul (AOI03 M2 + AOI02 M2)."""
import json, time
import numpy as np, cv2
from PIL import Image
from common import *

t0 = time.time()
F = 5
w, h = W // F, H // F  # 1986 x 1228


def red(img):
    return cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)


def red_mask(mk, mode="area"):
    if mode == "any":
        return mk[: h * F, : w * F].reshape(h, F, w, F).any(axis=(1, 3))
    return cv2.resize(mk.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) >= 0.5


def outline(mk, th=1):
    k = np.ones((3, 3), np.uint8)
    er = cv2.erode(mk.astype(np.uint8), k, iterations=th)
    return mk & ~er.astype(bool)


def paint(img, mk, color, alpha=1.0):
    img[mk] = (img[mk] * (1 - alpha) + np.array(color) * alpha).astype(np.uint8)


swir = load(SWIR)
tc = load(TC)
sw_r, tc_r = red(swir), red(tc)
Image.fromarray(sw_r).save(f"{OUT}/ov_swir_raw.png")
Image.fromarray(tc_r).save(f"{OUT}/ov_tc_raw.png")
print("raw", f"{time.time()-t0:.1f}s", flush=True)

E = ems()
stats = {}
for v in ["none", "all"]:
    d = masks(v)
    rm = {k: red_mask(d[k]) for k in ["ba", "ba_high", "smoke"]}
    af_r = red_mask(d["af"], "any")
    afh_r = red_mask(d["af_high"], "any")
    for base, name in [(sw_r, "swir"), (tc_r, "tc")]:
        im = base.copy()
        paint(im, outline(rm["smoke"], 2), (255, 255, 255))
        paint(im, outline(rm["ba"]), (255, 255, 0))
        paint(im, outline(rm["ba_high"]), (0, 255, 255), 0.6)
        afd = cv2.dilate(af_r.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        paint(im, afd, (0, 90, 255))
        paint(im, afh_r, (255, 0, 255))
        Image.fromarray(im).save(f"{OUT}/ov_{name}_{v}.png")
    # cifras frente a EMS dentro de su AOI
    aoi, eb = E["ems_aoi"], E["ems_ba"]
    for lvl in ["ba", "ba_high"]:
        ba = d[lvl]
        tp = int((ba & eb).sum()); fp = int((ba & ~eb & aoi).sum()); fn = int((eb & ~ba).sum())
        out_aoi = int((ba & ~aoi).sum())
        stats[f"{v}_{lvl}"] = dict(px=int(ba.sum()), tp=tp, fp_in_aoi=fp, fn=fn, outside_aoi=out_aoi,
                                   iou=tp / (tp + fp + fn), precision=tp / (tp + fp), recall=tp / (tp + fn))
    stats[f"{v}_smoke_px"] = int(d["smoke"].sum())
    stats[f"{v}_ems_ba_under_smoke_px"] = int((eb & d["smoke"]).sum())
    stats[f"{v}_fn_under_smoke_px"] = int((eb & ~d["ba"] & d["smoke"]).sum())
    stats[f"{v}_ba_under_smoke_px"] = int((d["ba"] & d["smoke"]).sum())
    print(v, f"{time.time()-t0:.1f}s", flush=True)
    if v == "none":
        ba_none = d["ba"]
    else:
        ba_all = d["ba"]; dall = d

stats["ems_ba_px"] = int(E["ems_ba"].sum()); stats["ems_aoi_px"] = int(E["ems_aoi"].sum())
stats["only_all_px"] = int((ba_all & ~ba_none).sum()); stats["only_none_px"] = int((ba_none & ~ba_all).sum())
stats["both_px"] = int((ba_all & ba_none).sum())
json.dump(stats, open(f"{OUT}/stats_ems.json", "w"), indent=1)
print(json.dumps(stats, indent=1))

# diferencia none vs all sobre la SWIR en gris
g = cv2.cvtColor(cv2.cvtColor(sw_r, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
g = (g * 0.6).astype(np.uint8)
bn, ba_ = red_mask(ba_none, "any"), red_mask(ba_all, "any")
im = g.copy()
paint(im, bn & ba_, (200, 200, 60), 0.7)
paint(im, ba_ & ~bn, (0, 255, 0), 0.9)
paint(im, bn & ~ba_, (255, 0, 255), 0.9)
Image.fromarray(im).save(f"{OUT}/ov_diff_none_vs_all.png")

# EMS frente a all (y none) sobre la SWIR en gris
for v, bam in [("all", ba_all), ("none", ba_none)]:
    im = g.copy()
    aoi_r = red_mask(E["ems_aoi"]); eb_r = red_mask(E["ems_ba"]); b_r = red_mask(bam)
    paint(im, b_r & eb_r, (0, 200, 0), 0.75)
    paint(im, b_r & ~eb_r & aoi_r, (255, 40, 40), 0.85)
    paint(im, eb_r & ~b_r, (40, 120, 255), 0.85)
    paint(im, b_r & ~aoi_r, (255, 160, 0), 0.85)
    paint(im, outline(aoi_r, 1), (255, 255, 255))
    pl = json.load(open(f"{MD}/ems_aoi03_m2_pl.json"))
    for x, y in pl["points_px"]:
        cv2.circle(im, (int(x / F), int(y / F)), 4, (255, 255, 0), 1)
    for l in pl["lines_px"]:
        pts = np.array([[p[0] / F, p[1] / F] for p in l], np.int32)
        cv2.polylines(im, [pts], False, (255, 255, 0), 1)
    paint(im, red_mask(dall["af"], "any"), (255, 0, 255))
    Image.fromarray(im).save(f"{OUT}/ov_ems_vs_{v}.png")
print("done", f"{time.time()-t0:.1f}s")
