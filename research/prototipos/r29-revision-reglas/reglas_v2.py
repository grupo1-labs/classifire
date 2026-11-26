"""R29: las variantes corregidas de R17 y R18, como funciones puras (solo arrays de la propia imagen).

- `orilla_v2`: `orilla_de_agua` de R17 con dos cambios. El agua propia no puede tener NBR de quemado
  (NBR > −0,2): la ceniza negra de cereal es tan oscura como el agua, pero su SWIR pasa al NIR (Aragón,
  NBR −0,34), y el agua de Sierra Oeste está en −0,07. Las franjas y la distancia al fuego salen de
  transformadas de distancia, con el mismo redondeo a píxeles: su coste ya no crece con el agua que haya.
- `sueltos_pequenos`: `quitar_sueltos` de R18 sin la parte de lejos, que borra quemado real en un incendio
  flojo (Trancoso).
"""

import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

_P = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_P / "r17-orillas"), str(_P / "r18-trozos-sueltos")]
import regla as r18  # noqa: E402
import reglas as r17  # noqa: E402

NBR_AGUA_MIN = -0.2
_OCHO = np.ones((3, 3), bool)


def agua_v2(b8a, b12, valid, scale_m, nbr_min=NBR_AGUA_MIN):
    """El agua propia de R17 (B8A < 0,08, B12 < 0,07, masas de ≥ 1 ha), sin lo que tiene NBR de quemado."""
    total = b8a + b12
    nbr = np.divide(b8a - b12, total, out=np.zeros_like(total, dtype=float), where=total > 0)
    agua = valid & (b8a < r17.AGUA_B8A) & (b12 < r17.AGUA_B12) & (nbr > nbr_min)
    lab, n = ndi.label(agua, _OCHO)
    if n == 0:
        return agua
    grande = np.bincount(lab.ravel()) >= r17.AGUA_MIN_HA * 1e4 / scale_m**2
    grande[0] = False
    return grande[lab]


def orilla_v2(b04, b8a, b12, valid, fire, scale_m, radio_pixel_m=60.0, radio_trozo_m=40.0, radio_cierre_m=40.0,
              suma=0.25, claro=0.15, fuego_m=500.0, nbr_agua_min=NBR_AGUA_MIN):
    """Lo mismo que `r17.orilla_de_agua` (las tres máscaras de `r17.Orilla`), con el agua de `agua_v2`."""
    agua = agua_v2(b8a, b12, valid, scale_m, nbr_agua_min)
    if not agua.any():
        vacio = np.zeros_like(agua)
        return r17.Orilla(vacio, vacio, vacio.copy())
    d_agua = ndi.distance_transform_edt(~agua)  # en píxeles; 0 en el agua

    def franja(radio_m):
        r = round(radio_m / scale_m)
        return ~agua & (d_agua <= r) if r >= 1 else np.zeros_like(agua)

    lejos = ndi.distance_transform_edt(~fire) * scale_m > fuego_m if fire.any() else np.ones_like(agua)
    pixel = franja(radio_pixel_m) & lejos
    quitar = pixel & ((b8a + b12 < suma) | (b04 > claro))
    return r17.Orilla(quitar=quitar, franja_trozo=franja(radio_trozo_m) & lejos,
                      no_cerrar=(franja(radio_cierre_m) | agua) & lejos)


def ganchos_orilla_v2(**kw):
    """`orilla_v2` enchufada en los tres sitios de `comun.cadena` de R17, como `medir.ganchos_orilla_de_agua`."""
    memo = {}

    def orilla(b):
        if "o" not in memo:
            memo["o"] = orilla_v2(b["B04"], b["B8A"], b["B12"], b["domain"], b["fire"], b["scale_m"], **kw)
        return memo["o"]

    return dict(
        quitar_pixel=lambda b, q: orilla(b).quitar,
        quitar_trozo=lambda comps, b: r17.trozos_de_orilla(comps.label, comps.sizes,
                                                           orilla(b).franja_trozo.ravel()[comps.pixels], comps.on_fire),
        no_cerrar=lambda b: orilla(b).no_cerrar,
    )


def sueltos_pequenos(mask, level, fire, escala_m, min_ha=r18.MIN_HA):
    """`quitar_sueltos` de R18 solo con su parte de tamaño: todo «posible», sin fuego a 1 px y < min_ha."""
    return r18.quitar_sueltos(mask, level, fire, escala_m, min_ha=min_ha, lejos_m=np.inf)


# ------------------------------------------------------------------ la guarda de nubes (después de ver Madrid)
# En la escena nublada de Madrid (Vegas de Matute, 13 ago) `orilla_v2` pierde del 4 al 11 %: la sombra de una nube
# es oscura como el agua y no tiene NBR de quemado. La guarda solo puede quitarle acción: con nubes no se aplica.
NUBE_FRACCION = 0.001  # el 0,1 % de la imagen


def nubes(b02, b03, b04, b8a, b12, valid):
    """Las firmas de nube del detector de humo de F1 (`smoke._plumes`): de agua y de hielo."""
    visible = np.minimum(np.minimum(b04, b03), b02)
    agua = (visible > 0.23) & (b12 > 0.26) & (b8a > 0.3)
    hielo = (visible > 0.32) & (b8a > 0.34) & (b12 < 0.7 * b8a)
    return (agua | hielo) & valid


def hay_nubes(bandas, valid, fraccion=NUBE_FRACCION):
    m = nubes(bandas["B02"], bandas["B03"], bandas["B04"], bandas["B8A"], bandas["B12"], valid)
    return bool(m.sum() > fraccion * max(int(valid.sum()), 1))
