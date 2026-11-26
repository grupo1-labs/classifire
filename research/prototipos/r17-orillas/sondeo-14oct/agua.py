"""Sondeo de solo lectura: por qué el área quemada marca las orillas del agua el 16 jul."""
import sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, "/tmp/fp-sondeo"); sys.path.insert(0, "backend")
import numpy as np
from scipy import ndimage as ndi
from PIL import Image
import sondeo as s
from tests.acceptance import r09_ref
from wildfire.inputs import InputFile, load

for date in ("sierra-oeste-2026-07-16", "sierra-oeste-2026-07-24"):
    folder = s.REPO / "data/external/casos" / date / "png-lineal"
    scene = load([InputFile(p.name, p.read_bytes()) for p in (folder / "true_color.png", folder / "swir.png")], 20.0)
    det = s.detect(scene)["burned_area"]
    b = {k: scene.bands[k] for k in ("B02", "B03", "B04", "B8A", "B12")}
    T, crs, shape = r09_ref.case_grid(folder)
    wc = s.worldcover(T, crs, shape)
    ndwi = (b["B03"] - b["B8A"]) / np.maximum(b["B03"] + b["B8A"], 1e-6)
    water_img = (ndwi > 0) & scene.valid           # agua que se ve en la propia imagen
    water_wc = wc == 80                              # agua según WorldCover 2021 (embalse lleno)
    near_img = ndi.distance_transform_edt(~water_img) <= 3   # a ≤60 m del agua de la imagen
    burned = det.mask
    shore = burned & (near_img | water_wc)
    print(f"== {date}: quemado {burned.sum()*.04:.0f} ha; junto al agua (≤60 m del agua de la imagen o dentro del agua de WorldCover): {shore.sum()*.04:.0f} ha")
    print(f"   de eso, dentro del agua de WorldCover pero ya en seco en la imagen: {(burned & water_wc & ~water_img).sum()*.04:.0f} ha")
    nbr = (b["B8A"] - b["B12"]) / np.maximum(b["B8A"] + b["B12"], 1e-6)
    vis = (b["B02"] + b["B03"] + b["B04"]) / 3
    if date.endswith("16"):
        yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
        barraco = burned & (np.hypot(xx - 1468, yy - 875) < 40) & ~shore
    else:
        barraco = burned & r09_ref.ems_ground_truth(folder, ["AOI03_DEL_M0"], scene.valid)["burned"] & ~shore
    land_near = ~burned & near_img & ~water_img & scene.valid
    groups = {"orilla marcada": shore, "quemado real": barraco, "agua abierta": water_img & ~near_img.__invert__() & water_img, "orilla sin marcar": land_near}
    print(f"   {'grupo':18} {'ha':>6} {'B03':>5} {'B04':>5} {'B8A':>5} {'B12':>5} {'NBR':>6} {'visible':>7}")
    for name, m in groups.items():
        if m.sum() == 0: continue
        med = lambda a: float(np.median(a[m]))
        print(f"   {name:18} {m.sum()*.04:6.0f} {med(b['B03']):5.3f} {med(b['B04']):5.3f} {med(b['B8A']):5.3f} {med(b['B12']):5.3f} {med(nbr):6.3f} {med(vis):7.3f}")
    if date.endswith("16"):
        # recorte del sitio con más orilla marcada, para verlo
        dens = ndi.uniform_filter(shore.astype(np.float32), 151)
        cy, cx = np.unravel_index(np.argmax(dens), dens.shape)
        y0, x0 = max(cy - 150, 0), max(cx - 225, 0)
        sl = (slice(y0, y0 + 300), slice(x0, x0 + 450))
        for name in ("true_color", "swir"):
            img = np.array(Image.open(folder / f"{name}.png").convert("RGB"))[sl].copy()
            edge = burned[sl] & ~ndi.binary_erosion(burned[sl])
            img[edge] = (255, 0, 255)
            Image.fromarray(img).resize((900, 600), Image.NEAREST).save(f"/tmp/fp-sondeo/orilla-16jul-{name}.png")
        lat, lon = s.Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform(*(T * (cx, cy)))[::-1]
        print(f"   recorte en px ({cx},{cy}) = {lat:.4f} N {lon:.4f}: /tmp/fp-sondeo/orilla-16jul-*.png")
