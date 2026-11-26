"""R33, clasificador: de dónde sale el quemado real que quita una candidata (para la v2; mira R16, que deja de ser
fuera de muestra para lo que se diseñe con esto).

Uso, en el minipc, desde backend/ (venv de R33):
  ../data/external/r33-vision/venv/bin/python ../research/prototipos/r33-vision-agua/clasificador/diagnostico.py r16 aragon-2026:evento [umbral]
Da, del quemado real quitado: la distancia al agua propia (px, cuantiles), la parte conectada al agua por lo quitado y
la probabilidad del modelo.
"""
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parents[1] / "r32-agua-externa/arnes")]
import arnes  # noqa: E402
import candidatas as C  # noqa: E402
from rasgos import agua_propia  # noqa: E402


def main():
    bateria, patron = sys.argv[1], sys.argv[2]
    umbral = float(sys.argv[3]) if len(sys.argv) > 3 else C.parametros()["umbral"]
    for spec in arnes.casos_de(bateria):
        if patron not in spec["id"] or spec["escala"] is not None:
            continue
        caso, verdad, bases = arnes.preparar(spec)
        visto = {}

        def mirar(b, q):
            visto["b"], visto["q"] = b, q.copy()
            return np.zeros_like(q)
        arnes.comun.cadena(caso.scene, caso.fuego, quitar_pixel=mirar)
        b, q = visto["b"], visto["q"]
        m = C.mascara_vaso(b, q, umbral)
        real = verdad["real"]
        perdido = m & real & bases["f1"]
        agua = agua_propia(b)
        d = ndi.distance_transform_edt(~agua) if agua.any() else np.full(q.shape, 1e9)
        lab, _ = ndi.label(m | agua, np.ones((3, 3), bool))
        con_agua = np.isin(lab, np.unique(lab[agua]))
        print(spec["id"], f"quitado {m.sum()} px, real perdido {perdido.sum()} px de {(real & bases['f1']).sum()};",
              "d_agua px (p10/50/90):", np.percentile(d[perdido], [10, 50, 90]).round(1).tolist() if perdido.any() else None,
              f"conectado al agua: {con_agua[perdido].mean() * 100 if perdido.any() else 0:.1f} % del perdido,",
              f"{con_agua[m & ~real].mean() * 100 if (m & ~real).any() else 0:.1f} % del resto quitado;",
              f"agua propia {agua.sum()} px", flush=True)


if __name__ == "__main__":
    main()
