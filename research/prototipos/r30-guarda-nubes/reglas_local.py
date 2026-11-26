"""R30: `orilla_v2` (R29) con la guarda local de nubes: el agua propia a ≤ 3 km de una nube no cuenta como agua.

La sombra de una nube es oscura como el agua y no tiene NBR de quemado, así que `orilla_v2` la toma por agua y borra
su «orilla» (Vegas de Matute, 13 ago: del 4,4 al 11 %). La sombra cae a la altura de la nube × tan(cenit solar): en
verano, sobre Madrid, de 0,4 a 3 km. Las nubes son las firmas de nube del detector de humo de F1 (`reglas_v2.nubes`).
Fijado el 15 oct a las 05:15, antes de ver las escenas nubladas de validación (R30).
"""
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

_P = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_P / "r29-revision-reglas"), str(_P / "r17-orillas")]
import reglas as r17  # noqa: E402
import reglas_v2 as v2  # noqa: E402

NUBE_RADIO_M = 3000.0


def agua_lejos_de_nubes(b02, b03, b04, b8a, b12, valid, scale_m, radio_m=NUBE_RADIO_M):
    """El agua de `orilla_v2` sin los píxeles a ≤ radio_m de una nube."""
    agua = v2.agua_v2(b8a, b12, valid, scale_m)
    nube = v2.nubes(b02, b03, b04, b8a, b12, valid)
    if not nube.any() or not agua.any():
        return agua
    return agua & ~(ndi.distance_transform_edt(~nube) * scale_m <= radio_m)


def orilla_local(b02, b03, b04, b8a, b12, valid, fire, scale_m, radio_pixel_m=60.0, radio_trozo_m=40.0,
                 radio_cierre_m=40.0, suma=0.25, claro=0.15, fuego_m=500.0, radio_nube_m=NUBE_RADIO_M):
    """`reglas_v2.orilla_v2` con el agua de `agua_lejos_de_nubes`; el resto, igual."""
    agua = agua_lejos_de_nubes(b02, b03, b04, b8a, b12, valid, scale_m, radio_nube_m)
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


def ganchos_orilla_local(**kw):
    """`orilla_local` en los tres sitios de `comun.cadena` de R17, como `reglas_v2.ganchos_orilla_v2`."""
    memo = {}

    def orilla(b):
        if "o" not in memo:
            memo["o"] = orilla_local(b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], b["domain"], b["fire"],
                                     b["scale_m"], **kw)
        return memo["o"]

    return dict(
        quitar_pixel=lambda b, q: orilla(b).quitar,
        quitar_trozo=lambda comps, b: r17.trozos_de_orilla(comps.label, comps.sizes,
                                                           orilla(b).franja_trozo.ravel()[comps.pixels], comps.on_fire),
        no_cerrar=lambda b: orilla(b).no_cerrar,
    )
