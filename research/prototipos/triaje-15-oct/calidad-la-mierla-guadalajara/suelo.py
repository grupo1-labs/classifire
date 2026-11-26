# Suelo desnudo claro marcado como quemado: píxeles claros en la True Color dentro del área quemada.
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
O = Path("/tmp/triaje-15-oct/calidad-la-mierla-guadalajara")
D = Path("data/reto/la-mierla-guadalajara")
P = "2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_"
M = np.load(O / "masks.npz")
tc = np.asarray(Image.open(D / f"{P}True_color.jpg").convert("RGB")).astype(int)
burned, smoke = M["burned"], M["smoke"]
lum = tc.mean(-1)
print("TC luminancia en lo quemado p50/p90/p99:", np.percentile(lum[burned & ~smoke], [50, 90, 99]).round(1).tolist(),
      "| fuera (no humo) p50:", np.percentile(lum[~burned & ~smoke], 50).round(1))
bright = burned & ~smoke & (lum > 150) & (tc[..., 0] > tc[..., 2] + 15)  # claro y beige
lab, n = ndi.label(bright, np.ones((3, 3), bool)); sz = np.bincount(lab.ravel()); sz[0] = 0
com = ndi.center_of_mass(bright, lab, range(1, n + 1))
big = np.argsort(sz)[::-1][:6]
print("quemado claro y beige en la TC:", int(bright.sum()), "px; mayores trozos (px, x, y):",
      [(int(sz[i]), int(com[i - 1][1]), int(com[i - 1][0])) for i in big if sz[i] > 0])
print("niveles en esos px:", np.bincount(M["burned_level"][bright], minlength=4)[2:].tolist(), "(posible, probable)")
