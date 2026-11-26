"""R33: las candidatas de los modelos de visión para el arnés de R32 (`arnes.py medir`), con su zona = el agua del modelo.

El arnés se corre con el venv de R33 (torch), no con el de backend: importa wildfire desde backend/src igual.
En el MINIPC, desde backend/:
    V=../data/external/r33-vision/venv/bin/python
    nohup $V ../research/prototipos/r32-agua-externa/arnes/arnes.py medir sierra \
        ../research/prototipos/r33-vision-agua/modelos/candidatas.py ../research/prototipos/r33-vision-agua/modelos/resultados/arnes-sierra.jsonl \
        --procesos 2 [--solo ml4floods-rgbi] > log 2>&1 &

Cada candidata infiere desde `caso.carpeta` (el par, como la app; nada del bandas.tif ni de la SCL) con lado ≤ LADO
(la reducción no depende de la escala: el escenario 1 no la sabe) y devuelve {"zona": agua}: el arnés le aplica
`ganchos_desde_zona` (los tres pasos de orilla_estricta con esa zona como agua). «sam2-vaso» usa la máscara mayor de SAM.
«ml4floods-bgriswirs-ventanas» infiere a resolución completa solo en las teselas donde F1 marca algo junto a agua oscura.
La inferencia se guarda por carpeta y modelo en el proceso: la escala de 20 m y «sin escala» la comparten.
"""
import sys
from collections import OrderedDict
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parents[1] / "r17-orillas")]
import inferir as I  # noqa: E402

LADO = 1288  # ≈ 60 m en los casos de 3864 px a 20 m; medido en resultados/humo.md
HILOS = 4
_HECHO = OrderedDict()  # (modelo, carpeta) → resultado; ~100 MB cada uno a 3864×2564, se guardan los 8 últimos


def _zona(modelo, caso, salida="agua"):
    clave = (modelo, str(caso.carpeta))
    if clave not in _HECHO:
        _HECHO[clave] = I.inferir(modelo, caso.carpeta, lado_max=LADO, hilos=HILOS)
        while len(_HECHO) > 8:
            _HECHO.popitem(last=False)
    r = _HECHO[clave]
    z = r[salida] if r.get(salida) is not None else r["agua"]
    assert z.shape == tuple(caso.forma), (z.shape, caso.forma)
    return {"zona": z}


def _ventanas(modelo):
    """ml4floods a 20 m (resolución completa) solo en las teselas de 256 px donde F1 marca algo junto a agua oscura.

    F1 sale de la cadena de R17 sin ganchos (= la máscara de la app); en el producto ya estaría hecha.
    """
    def f(caso):
        import comun
        clave = (modelo + "-ventanas", str(caso.carpeta), caso.escala)
        if clave not in _HECHO:
            bandas = {k: np.asarray(v, np.float32) for k, v in caso.scene.bands.items()}
            f1 = comun.cadena(caso.scene, caso.fuego)
            _HECHO[clave] = I.inferir_ventanas(modelo, bandas, np.asarray(caso.scene.valid), f1, hilos=HILOS)
            while len(_HECHO) > 8:
                _HECHO.popitem(last=False)
        z = _HECHO[clave]["agua"]
        assert z.shape == tuple(caso.forma), (z.shape, caso.forma)
        return {"zona": z}
    f.__name__ = f"{modelo}-ventanas"
    return f


def _fabrica(modelo, salida="agua"):
    def f(caso):
        return _zona(modelo, caso, salida)
    f.__name__ = f"{modelo}-{salida}"
    return f


def candidatas():
    return {"ml4floods-rgbi": _fabrica("ml4floods-rgbi"), "ml4floods-bgriswirs": _fabrica("ml4floods-bgriswirs"),
            "omniwatermask-nano": _fabrica("omniwatermask-nano"), "sam2": _fabrica("sam2"),
            "sam2-vaso": _fabrica("sam2", "vaso"), "ml4floods-bgriswirs-ventanas": _ventanas("ml4floods-bgriswirs")}
