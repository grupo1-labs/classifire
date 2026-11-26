"""R33, clasificador: las candidatas para el arnés de R32 (`candidatas()`, sin georreferencia).

`clasif_vaso`: entre lo que marca la cadena antes de los trozos (`q`), quita los píxeles que el modelo de
entrenar.py llama «orilla o vaso» (probabilidad ≥ umbral), a más de 500 m del fuego activo (en la escala de los
filtros de la app, como orilla_estricta), y no deja que el cierre los devuelva. Solo usa las bandas de las dos
imágenes: vale con render supuesto y sin coordenadas. El modelo y el umbral salen de resultados/parametros.json
(se comprueba el sha256 del modelo al cargarlo).

Uso, en el minipc, desde backend/ (venv de R33, con scikit-learn):
  ../data/external/r33-vision/venv/bin/python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir r16 \
      ../research/prototipos/r33-vision-agua/clasificador/candidatas.py ../research/prototipos/r33-vision-agua/clasificador/resultados/arnes-r16.jsonl --procesos 3
"""
import hashlib
import json
import pickle
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
sys.path.insert(0, str(AQUI))
from rasgos import agua_propia, rasgos  # noqa: E402

FUEGO_M = 500.0
_CACHE = {}


def parametros():
    return json.loads((AQUI / "resultados/parametros.json").read_text())


def modelo():
    if "m" not in _CACHE:
        par = parametros()
        datos = (REPO / par["modelo"]).read_bytes()
        assert hashlib.sha256(datos).hexdigest() == par["sha256"], "el modelo no es el congelado"
        _CACHE["m"] = pickle.loads(datos)
    return _CACHE["m"]


def mascara_vaso(b, q, umbral, d_max_px=None):
    """Los píxeles de `q` que el modelo llama orilla o vaso, a más de 500 m del fuego activo."""
    agua = agua_propia(b)
    donde = q & b["valid"]
    if d_max_px is not None:
        donde &= (ndi.distance_transform_edt(~agua) <= d_max_px) if agua.any() else np.zeros_like(donde)
    m = np.zeros(q.shape, bool)
    if donde.any():
        m[donde] = modelo().predict_proba(rasgos(b, q, donde, agua))[:, 1] >= umbral
    if b["fire"].any() and m.any():
        m &= ndi.distance_transform_edt(~b["fire"]) * b["scale_m"] > FUEGO_M
    return m


def _fabrica(clave):
    def clasif(caso):
        par = parametros()
        umbral, d_max = par[clave], par.get("d_max_px")
        memo = {}

        def quitar(b, q):
            if "m" not in memo:
                memo["m"] = mascara_vaso(b, q, umbral, d_max)
            return memo["m"]

        return dict(quitar_pixel=quitar, no_cerrar=lambda b: memo.get("m", np.zeros(b["valid"].shape, bool)))
    clasif.georreferenciada = False
    return clasif


def candidatas():
    return {"clasif_vaso": _fabrica("umbral"), "clasif_vaso_estricto": _fabrica("umbral_estricto")}
