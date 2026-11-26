# Lo que dibuja el visor (contorno de cada nivel por separado, border.ts) frente al contorno de la unión
# y la envolvente con cierre de 8 px, en el recorte del sudoeste a escala 2 y en la escena entera reducida.
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

D = "data/reto/la-mierla-guadalajara/"
O = "/tmp/triaje-15-oct/verificar-la-mierla-guadalajara/"
sw = np.asarray(Image.open(D + "2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_SWIR.jpg").convert("RGB"))
M = np.load(O + "lm.npz")
E = np.ones((3, 3), bool)


def edge(m):
    return m & ~ndi.binary_erosion(m, E, border_value=0)


# el visor: borde de cada nivel; la frontera entre niveles sale en los dos
viewer = edge(M["high"]) | edge(M["nominal"])
union = edge(M["burned"])
env = ndi.binary_dilation(edge(M["env8"]), iterations=1)
out = sw.copy()
out[viewer & ~union] = (255, 0, 255)   # magenta: líneas que solo añade el dibujo por niveles
out[union] = (0, 90, 255)              # azul: anillos de la unión (lo que mide `perimeter`)
out[env] = (255, 255, 0)               # amarillo: envolvente con cierre de 8 px
x0, y0, x1, y1 = 700, 850, 1350, 1250
c = Image.fromarray(out[y0:y1, x0:x1])
c.resize((c.width * 2, c.height * 2), Image.NEAREST).save(O + "v1_sudoeste_visor_vs_union_vs_env_x2.png")
c = Image.fromarray(sw[y0:y1, x0:x1])
c.resize((c.width * 2, c.height * 2), Image.NEAREST).save(O + "v1_sudoeste_limpia_x2.png")
x0, y0, x1, y1 = 560, 150, 1800, 1530
c = Image.fromarray(out[y0:y1, x0:x1])
s = 1600 / max(c.size)
c.resize((round(c.width * s), round(c.height * s)), Image.LANCZOS).save(O + "v2_incendio_visor_vs_union_vs_env.png")
print("px de línea: visor", int(viewer.sum()), "unión", int(union.sum()), "solo-visor", int((viewer & ~union).sum()))
