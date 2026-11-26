"""Reglas candidatas de R17 contra las orillas del agua, como funciones puras: solo arrays de numpy de
la propia True Color y SWIR (B02, B03, B04, B8A, B12), sin datos externos. Cada una devuelve una máscara;
`comun.cadena` las enchufa en su sitio de la cadena de F1 (antes de los trozos, por trozo o en el cierre).

Agua propia (`agua_propia`): oscura en el NIR y en el SWIR, con poco SWIR para ser carbón, y en masas de un
tamaño mínimo. No usa el verde: con humo, un índice B03/B8A llama agua a lo que no lo es (sondeo del 14 oct).
"""

from typing import NamedTuple

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import KDTree

AGUA_B8A = 0.08  # el agua de los embalses: B8A ≈ 0,04–0,05 en su interior
AGUA_B12 = 0.07  # B12 ≈ 0,04–0,05 en el agua; el carbón de El Barraco, 0,24
AGUA_MIN_HA = 1.0  # una masa de agua de al menos 1 ha: no una mancha oscura suelta


def agua_propia(b8a, b12, valid, scale_m, min_ha=AGUA_MIN_HA, max_b8a=AGUA_B8A, max_b12=AGUA_B12):
    """Agua de la propia imagen: B8A < 0,08 y B12 < 0,07, en masas de ≥ 1 ha (8-vecindad)."""
    agua = valid & (b8a < max_b8a) & (b12 < max_b12)
    lab, n = ndi.label(agua, np.ones((3, 3), bool))
    if n == 0:
        return agua
    tam = np.bincount(lab.ravel())
    grande = tam >= min_ha * 1e4 / scale_m**2
    grande[0] = False
    return grande[lab]


def _disco(r):
    y, x = np.ogrid[-r : r + 1, -r : r + 1]
    return x * x + y * y <= r * r + 1e-9


def franja(agua, radio_m, scale_m):
    """Los píxeles a ≤ radio_m del agua, fuera de ella (la orilla). Dilatación con un disco de radio_m
    redondeado a píxeles (2 px a 20 m; 1 px a 60 m): mucho más barata que la distancia en toda la imagen."""
    r = round(radio_m / scale_m)
    if r < 1 or not agua.any():
        return np.zeros_like(agua)
    return ~agua & ndi.binary_dilation(agua, _disco(r))


def lejos_del_fuego(fire, distancia_m, scale_m, donde=None):
    """Los píxeles de `donde` (todos si None) a más de distancia_m del fuego activo: la orilla junto a un
    fuego puede haber ardido. Con un árbol k-d de los píxeles de fuego, solo para los de `donde`."""
    donde = np.ones_like(fire) if donde is None else donde
    if not fire.any():
        return donde.copy()
    out = np.zeros_like(fire)
    pts = np.argwhere(donde)
    if len(pts):
        d = KDTree(np.argwhere(fire)).query(pts, distance_upper_bound=distancia_m / scale_m + 1)[0]
        out[pts[:, 0], pts[:, 1]] = d * scale_m > distancia_m
    return out


def orilla_sin_fuego(b8a, b12, valid, fire, scale_m, radio_m=40.0, fuego_m=500.0, **agua_kw):
    """Regla A (por píxel, antes de los trozos): fuera la franja de radio_m junto al agua propia, salvo a
    ≤ fuego_m del fuego activo."""
    agua = agua_propia(b8a, b12, valid, scale_m, **agua_kw)
    zona = franja(agua, radio_m, scale_m)
    return lejos_del_fuego(fire, fuego_m, scale_m, zona)


def orilla_indefinida(b8a, b12, valid, fire, scale_m, radio_m=40.0, suma=0.25, fuego_m=500.0, **agua_kw):
    """Regla D (por píxel): junto al agua, el NBR no vale si B8A + B12 < suma (más alto que el 0,1 general),
    salvo junto al fuego activo. La orilla marcada tiene B8A + B12 ≈ 0,2; el quemado de El Barraco, 0,37."""
    zona = orilla_sin_fuego(b8a, b12, valid, fire, scale_m, radio_m, fuego_m, **agua_kw)
    return zona & (b8a + b12 < suma)


def trozos_de_orilla(label, sizes, en_franja, on_fire, fraccion=0.5):
    """Regla C (por trozo): fuera los trozos sin fuego activo con al menos `fraccion` de sus píxeles en la
    franja del agua. `label`: el trozo de cada píxel quemado; `en_franja`: si ese píxel está en la franja."""
    dentro = np.bincount(label[en_franja], minlength=sizes.size)
    return ~on_fire & (dentro >= fraccion * sizes)


def orilla_oscura_o_clara(
    b8a, b12, vis, valid, fire, scale_m, radio_m=60.0, suma=0.25, claro=0.13, fuego_m=500.0, **agua_kw
):
    """Regla E (por píxel): junto al agua, fuera lo oscuro (B8A + B12 < suma: el margen mojado) y lo claro
    (media del visible > claro: el lecho seco al descubierto), salvo junto al fuego activo. El quemado real
    junto al agua tiene B8A + B12 ≈ 0,33 y visible ≈ 0,07 (separar.json)."""
    zona = orilla_sin_fuego(b8a, b12, valid, fire, scale_m, radio_m, fuego_m, **agua_kw)
    return zona & ((b8a + b12 < suma) | (vis > claro))


# ------------------------------------------------------------------ la regla recomendada (R17, §4)

_OCHO = np.ones((3, 3), bool)


class Orilla(NamedTuple):
    """Las tres máscaras de `orilla_de_agua`, cada una para su sitio de la cadena de F1:

    - `quitar`: los píxeles que salen antes de los trozos (junto a `nbr_indefinido`);
    - `franja_trozo`: la franja con la que se mide qué parte de cada trozo vive junto al agua
      (`trozos_de_orilla`, junto a `componente_sin_carbon`);
    - `no_cerrar`: donde el cierre de 40 m no puede añadir píxeles."""

    quitar: np.ndarray
    franja_trozo: np.ndarray
    no_cerrar: np.ndarray


def _agua_dispersa(b8a, b12, valid, scale_m):
    """`agua_propia`, con la criba por tamaño solo sobre los píxeles de agua, no sobre la imagen entera."""
    agua = valid & (b8a < AGUA_B8A) & (b12 < AGUA_B12)
    lab, n = ndi.label(agua, _OCHO)
    idx = np.flatnonzero(agua)
    if n == 0:
        return agua
    trozo = lab.ravel()[idx]
    out = np.zeros_like(agua)
    out.ravel()[idx[np.bincount(trozo)[trozo] >= AGUA_MIN_HA * 1e4 / scale_m**2]] = True
    return out


def _franjas(agua, radios_m, scale_m):
    """`franja` para varios radios a la vez, desplazando los píxeles de agua por los del disco: el agua es
    poca y la dilatación de la imagen entera cuesta 0,3–0,4 s por radio a 20 m."""
    h, w = agua.shape
    pts = np.argwhere(agua)
    out = {}
    for radio_m in radios_m:
        r = round(radio_m / scale_m)
        m = np.zeros_like(agua)
        if r >= 1 and len(pts):
            disco = np.argwhere(_disco(r)) - r
            ys = (pts[:, :1] + disco[:, 0]).ravel()
            xs = (pts[:, 1:] + disco[:, 1]).ravel()
            dentro = (ys >= 0) & (ys < h) & (xs >= 0) & (xs < w)
            m[ys[dentro], xs[dentro]] = True
            m &= ~agua
        out[radio_m] = m
    return out


def orilla_de_agua(
    b04,
    b8a,
    b12,
    valid,
    fire,
    scale_m,
    radio_pixel_m=60.0,
    radio_trozo_m=40.0,
    radio_cierre_m=40.0,
    suma=0.25,
    claro=0.15,
    fuego_m=500.0,
):
    """La orilla del agua propia es zona dudosa, salvo a ≤ fuego_m del fuego activo. Allí:

    1. un píxel solo cuenta si parece carbón: fuera B8A + B12 < suma (margen mojado) y B04 > claro (lecho
       seco), a ≤ radio_pixel_m del agua (regla E). B04 > 0,15 da lo mismo que la media de B02, B03 y B04
       > 0,13 (§4 del entregable), y es la única visible que rellena `_fill_overlay` en F1;
    2. un trozo sin fuego activo que vive sobre todo a ≤ radio_trozo_m del agua no cuenta (regla C, con
       `trozos_de_orilla`);
    3. el cierre no rellena el agua ni la franja de radio_cierre_m (regla B).

    Todo sale de una sola agua propia; los radios se redondean a píxeles como el cierre de F1. Solo se calcula
    sobre los píxeles del agua y de su franja."""
    agua = _agua_dispersa(b8a, b12, valid, scale_m)
    fr = _franjas(agua, {radio_pixel_m, radio_trozo_m, radio_cierre_m}, scale_m)
    zona = agua.copy()
    for m in fr.values():
        zona |= m
    lejos = lejos_del_fuego(fire, fuego_m, scale_m, zona)
    pixel = fr[radio_pixel_m] & lejos
    idx = np.flatnonzero(pixel)
    oscuro = b8a.ravel()[idx] + b12.ravel()[idx] < suma
    claro_ = b04.ravel()[idx] > claro
    quitar = np.zeros_like(pixel)
    quitar.ravel()[idx[oscuro | claro_]] = True
    return Orilla(
        quitar=quitar, franja_trozo=fr[radio_trozo_m] & lejos, no_cerrar=(fr[radio_cierre_m] | agua) & lejos
    )
