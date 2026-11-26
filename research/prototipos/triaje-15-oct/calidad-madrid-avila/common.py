import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
W, H = 9930, 6141
MD = "/tmp/triaje-15-oct/calidad-madrid-avila/masks"
REPO = "."
SWIR = f"{REPO}/data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg"
TC = f"{REPO}/data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg"
OUT = "/tmp/triaje-15-oct/calidad-madrid-avila"


def m(name):
    a = np.load(f"{MD}/{name}.npy")
    return np.unpackbits(a, count=W * H).reshape(H, W).astype(bool)


def masks(v):
    d = {}
    d["ba_high"] = m(f"{v}_burned_area_high")
    d["ba_nom"] = m(f"{v}_burned_area_nominal")
    d["ba_gap"] = m(f"{v}_burned_area_nominal_gap")
    d["ba"] = d["ba_high"] | d["ba_nom"] | d["ba_gap"]
    d["af_high"] = m(f"{v}_active_fire_high")
    d["af_low"] = m(f"{v}_active_fire_low") | m(f"{v}_active_fire_low_clip")
    d["af"] = d["af_high"] | d["af_low"]
    d["smoke"] = m(f"{v}_smoke_nominal")
    return d


def ems():
    d = {}
    d["ems_ba"] = m("ems_AOI03_DEL_M2_observedEventA") | m("ems_AOI02_DEL_M2_observedEventA")
    d["ems_aoi"] = m("ems_AOI03_DEL_M2_areaOfInterestA") | m("ems_AOI02_DEL_M2_areaOfInterestA")
    return d


def load(path):
    return np.asarray(Image.open(path).convert("RGB"))
