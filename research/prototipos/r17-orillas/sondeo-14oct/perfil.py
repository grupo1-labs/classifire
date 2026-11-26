"""Perfil de B8A y B12 al cruzar la orilla, en las bandas L2A originales del 16 jul (no en el PNG)."""
import numpy as np, rasterio
from scipy import ndimage as ndi
with rasterio.open("data/external/sentinel2/sierra-oeste-2026/2026-07-16_S2A/bandas.tif") as s:
    names = s.descriptions
    a = s.read().astype(np.float32)
print("bandas:", names)
idx = {n: i for i, n in enumerate(names)}
B = lambda n: a[idx[n]] / 1e4
scl = a[idx["SCL"]]
water = ndi.binary_opening(scl == 6, iterations=1)                      # agua según Sen2Cor
water = ndi.binary_fill_holes(water)
big = ndi.label(water)[0]; sizes = np.bincount(big.ravel()); keep = np.isin(big, np.nonzero(sizes > 500)[0][1:])
d_out = ndi.distance_transform_edt(~keep); d_in = ndi.distance_transform_edt(keep)
signed = np.where(keep, -d_in, d_out)                                   # <0 dentro del agua, >0 en tierra
b8a, b11, b12, b04 = B("B8A"), B("B11"), B("B12"), B("B04")
nbr = (b8a - b12) / np.maximum(b8a + b12, 1e-6)
print(f"{'dist (px de 20 m)':>18} {'B04':>6} {'B8A':>6} {'B11':>6} {'B12':>6} {'B12/B8A':>8} {'NBR':>7} {'NBR<-0,1 y B8A+B12≥0,1':>24}")
for k in range(-4, 5):
    m = (np.round(signed) == k) if k else (np.abs(signed) < 0.5)
    m &= np.abs(signed) < 6
    if k < 0: m = (signed <= k) & (signed > k - 1)
    elif k > 0: m = (signed > k - 1) & (signed <= k)
    if not m.any(): continue
    flag = ((nbr < -0.1) & (b8a + b12 >= 0.1))[m].mean() * 100
    print(f"{k:>18} {np.median(b04[m]):6.3f} {np.median(b8a[m]):6.3f} {np.median(b11[m]):6.3f} {np.median(b12[m]):6.3f} {np.median(b12[m]/np.maximum(b8a[m],1e-4)):8.2f} {np.median(nbr[m]):7.3f} {flag:23.0f}%")
