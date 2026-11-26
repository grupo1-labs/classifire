"""R31: el detector de nubes estricto y `orilla_estricta` (fijados el 15 oct a las 07:50, antes de ver los datos nuevos).

Nube estricta: una firma de nube de F1 (`reglas_v2.nubes`) que no es rojiza (B02 ≥ 0,95 · B04) y forma una masa de
≥ 10 ha. La nube dispersa casi igual en todo el visible; el suelo claro, la teja y la cantera, más en el rojo, y por
eso las firmas de F1 los marcaban (R30). `orilla_estricta` es `orilla_v2` con el agua a ≤ 3 km de una nube estricta
fuera del agua.
"""
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

_P = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_P / "r30-guarda-nubes"), str(_P / "r29-revision-reglas"), str(_P / "r17-orillas")]
import reglas as r17  # noqa: E402
import reglas_local as L  # noqa: E402
import reglas_v2 as v2  # noqa: E402

NO_ROJIZA = 0.95
NUBE_MIN_HA = 10.0
_OCHO = np.ones((3, 3), bool)


def nubes_estrictas(b02, b03, b04, b8a, b12, valid, scale_m):
    nube = v2.nubes(b02, b03, b04, b8a, b12, valid) & (b02 >= NO_ROJIZA * b04)
    lab, n = ndi.label(nube, _OCHO)
    if n == 0:
        return nube
    grande = np.bincount(lab.ravel()) >= NUBE_MIN_HA * 1e4 / scale_m**2
    grande[0] = False
    return grande[lab]


def agua_lejos_de_nubes_estrictas(b02, b03, b04, b8a, b12, valid, scale_m, radio_m=L.NUBE_RADIO_M):
    agua = v2.agua_v2(b8a, b12, valid, scale_m)
    nube = nubes_estrictas(b02, b03, b04, b8a, b12, valid, scale_m)
    if not nube.any() or not agua.any():
        return agua
    return agua & ~(ndi.distance_transform_edt(~nube) * scale_m <= radio_m)


def orilla_estricta(b02, b03, b04, b8a, b12, valid, fire, scale_m, radio_pixel_m=60.0, radio_trozo_m=40.0,
                    radio_cierre_m=40.0, suma=0.25, claro=0.15, fuego_m=500.0):
    """`reglas_v2.orilla_v2` con el agua de `agua_lejos_de_nubes_estrictas`; el resto, igual."""
    agua = agua_lejos_de_nubes_estrictas(b02, b03, b04, b8a, b12, valid, scale_m)
    if not agua.any():
        vacio = np.zeros_like(agua)
        return r17.Orilla(vacio, vacio, vacio.copy())
    d_agua = ndi.distance_transform_edt(~agua)

    def franja(radio_m):
        r = round(radio_m / scale_m)
        return ~agua & (d_agua <= r) if r >= 1 else np.zeros_like(agua)

    lejos = ndi.distance_transform_edt(~fire) * scale_m > fuego_m if fire.any() else np.ones_like(agua)
    pixel = franja(radio_pixel_m) & lejos
    quitar = pixel & ((b8a + b12 < suma) | (b04 > claro))
    return r17.Orilla(quitar=quitar, franja_trozo=franja(radio_trozo_m) & lejos,
                      no_cerrar=(franja(radio_cierre_m) | agua) & lejos)


def ganchos_orilla_estricta():
    """`orilla_estricta` en los tres sitios de `comun.cadena` de R17."""
    memo = {}

    def orilla(b):
        if "o" not in memo:
            memo["o"] = orilla_estricta(b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], b["domain"], b["fire"],
                                        b["scale_m"])
        return memo["o"]

    return dict(
        quitar_pixel=lambda b, q: orilla(b).quitar,
        quitar_trozo=lambda comps, b: r17.trozos_de_orilla(comps.label, comps.sizes,
                                                           orilla(b).franja_trozo.ravel()[comps.pixels], comps.on_fire),
        no_cerrar=lambda b: orilla(b).no_cerrar,
    )
