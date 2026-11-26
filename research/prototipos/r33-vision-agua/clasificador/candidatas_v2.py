"""R33, clasificador v2: el mismo modelo y los mismos umbrales que la v1 (candidatas.py), pero decide por TROZO.

Por qué (diagnostico.py sobre R16, después de congelar la v1): la v1 quitaba quemado real de la orilla misma
(Aragón y Huelva 2026: lo perdido está a 2–14 px del agua propia y, en un 45–84 %, conectado a ella). Píxel a píxel,
el margen mojado y la ladera quemada que llega al agua se parecen. Lo que los separa es el trozo: la orilla falsa
es un trozo estrecho casi entero en el vaso; el quemado de la orilla es parte de un trozo grande que sigue monte
arriba. Así que la v2 no quita píxeles sueltos: quita los trozos SIN fuego activo con al menos la mitad de sus
píxeles llamados «orilla o vaso» (como la regla de los trozos de orilla_estricta, con el modelo en vez de la franja),
y el cierre no los devuelve. R16 deja de ser fuera de muestra para la v2.

Uso, en el minipc, desde backend/ (venv de R33):
  ../data/external/r33-vision/venv/bin/python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir r16 \
      ../research/prototipos/r33-vision-agua/clasificador/candidatas_v2.py ../research/prototipos/r33-vision-agua/clasificador/resultados/v2-r16.jsonl --procesos 3
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import candidatas as v1  # noqa: E402

FRACCION = 0.5  # la de r17.trozos_de_orilla


def _fabrica(clave):
    def clasif(caso):
        par = v1.parametros()
        umbral = par[clave]
        memo = {}

        def mirar(b, q):  # no quita píxeles: solo calcula lo que el modelo llama orilla o vaso
            if "m" not in memo:
                memo["m"] = v1.mascara_vaso(b, q, umbral)
            return np.zeros_like(q)

        def trozos(comps, b):
            m = memo.get("m")
            if m is None or not m.any():
                fuera = np.zeros(comps.sizes.size, bool)
            else:
                dentro = np.bincount(comps.label[m.ravel()[comps.pixels]], minlength=comps.sizes.size)
                fuera = ~comps.on_fire & (dentro >= FRACCION * comps.sizes)
            quitado = np.zeros(b["valid"].shape, bool)
            quitado.flat[comps.pixels[fuera[comps.label]]] = True
            memo["quitado"] = quitado
            return fuera

        return dict(quitar_pixel=mirar, quitar_trozo=trozos,
                    no_cerrar=lambda b: memo.get("quitado", np.zeros(b["valid"].shape, bool)))
    clasif.georreferenciada = False
    return clasif


def candidatas():
    return {"clasif_trozo": _fabrica("umbral"), "clasif_trozo_estricto": _fabrica("umbral_estricto")}
