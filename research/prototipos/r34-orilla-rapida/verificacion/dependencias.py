"""R34, verificación: ¿qué carga `reglas_rapidas`? Solo deberían ser numpy, scipy y scikit-image (nada de OpenCV).

Uso, desde backend/:
    uv run python -I ../research/prototipos/r34-orilla-rapida/verificacion/dependencias.py

Dos pruebas: (1) importa `reglas_rapidas` en un intérprete limpio y lista los paquetes de fuera de la biblioteca
estándar que quedan en `sys.modules`; (2) lee con `ast` los `import` de `reglas_rapidas.py` y de los módulos de
research/prototipos que importa, y llama a `orilla_estricta_rapida` con `sys.modules` vigilado para ver qué carga al
ejecutarse.
"""
import ast
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
R34 = AQUI.parent
P = R34.parent
antes = set(sys.modules)
sys.path[:0] = [str(R34)]
import numpy as np  # noqa: E402

import reglas_rapidas as R  # noqa: E402

PROPIOS = {"reglas_rapidas", "reglas", "reglas_estrictas", "reglas_local", "reglas_v2", "regla"}


def terceros(mods):
    raiz = {m.split(".")[0] for m in mods}
    return sorted(r for r in raiz if r not in sys.stdlib_module_names and r not in PROPIOS and not r.startswith("_"))


print("paquetes cargados al importar reglas_rapidas:", terceros(set(sys.modules) - antes))
for nombre in sorted(PROPIOS):
    mod = sys.modules.get(nombre)
    if mod is None:
        continue
    arbol = ast.parse(Path(mod.__file__).read_text())
    imps = set()
    for n in ast.walk(arbol):
        if isinstance(n, ast.Import):
            imps |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            imps.add(n.module.split(".")[0])
    print(f"{nombre} ({Path(mod.__file__).relative_to(P)}): importa {sorted(imps)}")
antes = set(sys.modules)
b = {k: np.full((50, 60), v, np.float32) for k, v in (("B02", .1), ("B03", .1), ("B04", .1), ("B8A", .3), ("B12", .2))}
b["B8A"][10:30, 10:30] = b["B12"][10:30, 10:30] = 0.03
R.orilla_estricta_rapida(*(b[k] for k in ("B02", "B03", "B04", "B8A", "B12")), np.ones((50, 60), bool),
                         np.zeros((50, 60), bool), 20.0)
print("paquetes nuevos al ejecutar orilla_estricta_rapida:", terceros(set(sys.modules) - antes))
print("cv2 cargado:", "cv2" in sys.modules, "| skimage cargado:", "skimage" in sys.modules)
