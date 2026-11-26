"""R29: el control del 16 jul. Lo que cada variante quita de El Barraco, que ardía ese día: las manchas quemadas de la
app que tocan su fuego activo (dilatado 3 px). Uso, desde backend/: `uv run python ../research/prototipos/r29-revision-reglas/control_barraco.py`."""
import sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from scipy import ndimage as ndi
import evaluar as E
for entrada in ("png-lineal", "jpg", "60m"):
    carpeta = E.comun.carpeta("16jul", entrada)
    for escala in ((60.0 if entrada == "60m" else 20.0), None):
        scene, dets = E.escena_de(carpeta, escala)
        var = E.variantes(scene, dets)
        f1, fire = var["f1"], dets["active_fire"].mask
        lab, _ = ndi.label(f1, np.ones((3, 3)))
        ids = np.unique(lab[ndi.binary_dilation(fire, iterations=3) & f1])
        barraco = np.isin(lab, ids[ids > 0])  # las manchas quemadas que tocan el fuego de El Barraco
        pxha = (60.0 if entrada == "60m" else 20.0) ** 2 / 1e4
        txt = " ".join(f"{k} {((barraco & ~m).sum() / barraco.sum() * 100):.2f}%" for k, m in var.items() if k != "f1")
        print(f"16jul {entrada:10} {str(escala or 'sin'):4}: El Barraco {barraco.sum()*pxha:.0f} ha; quitan de él: {txt}")
