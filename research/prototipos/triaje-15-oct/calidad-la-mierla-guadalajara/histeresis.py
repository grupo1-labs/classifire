# Qué añade crecer el área quemada actual (histéresis) por los píxeles conectados con NBR < umbral suave.
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
O = Path("/tmp/triaje-15-oct/calidad-la-mierla-guadalajara")
M = np.load(O / "masks.npz"); V = np.load(O / "envolvente.npz")
burned, smoke, nbr, b8a, b12, env = M["burned"], M["smoke"], M["nbr"], M["b8a"], M["b12"], V["env"]
E8 = np.ones((3, 3), bool)
for th in (-0.05, -0.02, 0.0):
    cand = ((nbr < th) & ((b8a + b12) >= 0.1)) | burned
    lab, n = ndi.label(cand, E8)
    keep = np.zeros(n + 1, bool); keep[np.unique(lab[burned])] = True; keep[0] = False
    grown = keep[lab]
    add = grown & ~burned
    print(f"histéresis NBR<{th}: añade {add.sum()} px ({add.sum()/burned.sum():.0%}); dentro envolvente {(add & env).sum()}, en humo {(add & smoke).sum()}, fuera {(add & ~env & ~smoke).sum()}")
    np.save(O / f"hist_{th}.npy", add)
