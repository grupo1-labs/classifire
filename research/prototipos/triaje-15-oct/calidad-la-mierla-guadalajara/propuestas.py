# Dos vistas para las propuestas: el perímetro de hoy (todos los anillos) frente a la envolvente, y lo que
# añadiría la histéresis NBR < -0,05 en la zona sudoeste.
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
O = Path("/tmp/triaje-15-oct/calidad-la-mierla-guadalajara")
D = Path("data/reto/la-mierla-guadalajara")
P = "2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_"
M = np.load(O / "masks.npz"); V = np.load(O / "envolvente.npz"); add = np.load(O / "hist_-0.05.npy")
sw = np.asarray(Image.open(D / f"{P}SWIR.jpg").convert("RGB"))
def edge(m): return m & ~ndi.binary_erosion(m, np.ones((3, 3), bool), border_value=0)
# 1) perímetro: recorte del incendio a escala 1
x0, y0, x1, y1 = 560, 150, 1800, 1530
out = sw.copy()
out[edge(M["burned"])] = (0, 60, 255)
env_e = ndi.binary_dilation(edge(V["env"]), iterations=1)
out[env_e] = (255, 255, 0)
im = Image.fromarray(out[y0:y1, x0:x1])
s = 1500 / max(im.size)
im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS).save(O / "60_perimetro_hoy_vs_envolvente_swir.png")
# 2) histéresis en el sudoeste, escala 2
x0, y0, x1, y1 = 700, 850, 1350, 1250
out = sw.astype(float).copy()
out[M["burned"]] = out[M["burned"]] * 0.6 + np.array([0, 255, 255]) * 0.4
out[add] = out[add] * 0.3 + np.array([255, 0, 255]) * 0.7
crop = Image.fromarray(out[y0:y1, x0:x1].astype(np.uint8))
crop.resize((crop.width * 2, crop.height * 2), Image.NEAREST).save(O / "61_histeresis_nbr005_sudoeste_swir.png")
print("ok")
