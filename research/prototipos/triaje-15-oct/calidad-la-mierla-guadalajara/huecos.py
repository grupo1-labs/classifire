# Huecos del área quemada: qué son (DN de la SWIR, reflectancia, NBR) frente a lo marcado.
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
O = Path("/tmp/triaje-15-oct/calidad-la-mierla-guadalajara")
D = Path("data/reto/la-mierla-guadalajara")
P = "2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_"
M = np.load(O / "masks.npz")
sw = np.asarray(Image.open(D / f"{P}SWIR.jpg").convert("RGB")).astype(int)
tc = np.asarray(Image.open(D / f"{P}True_color.jpg").convert("RGB")).astype(int)
burned, smoke, nbr, b8a, b12, b04 = M["burned"], M["smoke"], M["nbr"], M["b8a"], M["b12"], M["b04"]
E8 = np.ones((3, 3), bool)
lab, n = ndi.label(burned, E8)
sizes = np.bincount(lab.ravel()); sizes[0] = 0
main = lab == sizes.argmax()
filled = ndi.binary_fill_holes(main)
holes = filled & ~burned
# envolvente "práctica": cierre grande para unir los trozos del incendio y rellenar huecos
big = ndi.binary_closing(burned, structure=np.ones((3,3),bool), iterations=8)
big = ndi.binary_fill_holes(big)
lab2, n2 = ndi.label(big, E8); s2 = np.bincount(lab2.ravel()); s2[0] = 0
env = lab2 == s2.argmax()
env_holes = env & ~burned
print(f"main comp px {main.sum()}, filled {filled.sum()}, holes in main {holes.sum()} ({holes.sum()/filled.sum():.1%})")
print(f"envolvente (cierre 8 px + relleno) {env.sum()} px; sin marcar dentro {env_holes.sum()} ({env_holes.sum()/env.sum():.1%}); marcado fuera de la envolvente {(burned & ~env).sum()}")
def stats(name, m):
    m = m & ~smoke
    if not m.any(): print(name, "vacío"); return
    q = lambda a: np.percentile(a[m], [10, 50, 90]).round(3).tolist()
    print(f"{name:28s} n={m.sum():7d}  SWIR R/G/B med={[int(np.median(sw[...,i][m])) for i in range(3)]}  B12={q(b12)} B8A={q(b8a)} NBR={q(nbr)}  B8A+B12 p10={np.percentile((b8a+b12)[m],10):.3f}")
stats("marcado probable", M["burned_level"] == 3)
stats("marcado posible", (M["burned_level"] == 2) & ~M["burned_gap"])
stats("huecos dentro envolvente", env_holes)
# clasifica los huecos por color de la SWIR: granate (R>G) frente a verde (G>=R)
R, G, B = sw[...,0], sw[...,1], sw[...,2]
maroon = R > G + 8
stats("huecos granates (R>G+8)", env_holes & maroon)
stats("huecos verdes (G>=R+8)", env_holes & (G >= R + 8))
print("huecos granates px:", (env_holes & maroon & ~smoke).sum(), " verdes:", (env_holes & (G >= R + 8) & ~smoke).sum())
# Bajo el humo
stats_sm = lambda name, m: print(f"{name:28s} n={m.sum():7d} SWIR med={[int(np.median(sw[...,i][m])) for i in range(3)]} B12={np.percentile(b12[m],[10,50,90]).round(3).tolist()} B8A={np.percentile(b8a[m],[10,50,90]).round(3).tolist()} NBR={np.percentile(nbr[m],[10,50,90]).round(3).tolist()}")
stats_sm("humo, todo", smoke)
stats_sm("humo y NBR<0", smoke & (nbr < 0))
stats_sm("humo y marcado quemado", smoke & burned)
# la guarda de agua/sombra dentro de la envolvente
print("guarda agua/sombra px:", M["undefined"].sum(), " dentro de la envolvente:", (M["undefined"] & env).sum())
np.savez_compressed(O / "envolvente.npz", env=env, env_holes=env_holes, main=main)
