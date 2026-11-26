import sys; sys.path.insert(0, "/tmp/triaje-15-oct/scripts/calidad-niebla-huelva")
from common import *
tc, sw, wf = load_imgs()
print(tc.shape, sw.shape, wf.shape)
for n, im in [("raw_tc.png", tc), ("raw_swir.png", sw), ("raw_wildfires.png", wf)]:
    print(save(im, n, 2000))
a = load_analysis()
h, w = a["grid"]["height"], a["grid"]["width"]
for kind in ["burned_area", "active_fire", "smoke"]:
    ms = layer_masks(a, kind)
    for lvl, rs, m in ms:
        print(kind, lvl, rs, int(m.sum()))
    if len(ms) > 1:
        tot = np.zeros((h, w), np.uint8)
        for _, _, m in ms: tot |= m
        print(kind, "union", int(tot.sum()), "sum", sum(int(m.sum()) for _,_,m in ms))
