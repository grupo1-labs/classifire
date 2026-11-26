# ¿El fuego activo queda dentro del perímetro (área quemada)? Trozos de fuego a > 5 px de lo quemado.
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
O = Path("/tmp/triaje-15-oct/calidad-la-mierla-guadalajara")
M = np.load(O / "masks.npz"); V = np.load(O / "envolvente.npz")
fire, burned, smoke, env = M["fire"], M["burned"], M["smoke"], V["env"]
E8 = np.ones((3, 3), bool)
near = ndi.binary_dilation(burned, E8, iterations=5)
lab, n = ndi.label(fire, E8)
out = [i for i in range(1, n + 1) if not (near & (lab == i)).any()]
com = ndi.center_of_mass(fire, lab, out) if out else []
sz = ndi.sum(fire, lab, out) if out else []
print(f"trozos de fuego: {n}; a > 5 px del área quemada: {len(out)} ({int(sum(sz))} px de {fire.sum()})")
print("  (px, x, y, en humo):", [(int(s), int(c[1]), int(c[0]), bool(smoke[int(c[0]), int(c[1])])) for s, c in zip(sz, com)])
print("fuego en humo:", int((fire & smoke).sum()), "px")
