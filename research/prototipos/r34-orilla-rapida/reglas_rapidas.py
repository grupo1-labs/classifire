"""R34: `orilla_estricta` (R31) rápida y exacta: las mismas tres máscaras, sin transformadas de distancia de la imagen
entera.

`orilla_estricta` mide tres distancias en toda la imagen con `ndi.distance_transform_edt`: a la nube estricta, al agua
y al fuego. Con Ávila-Madrid (9930 × 6141) son unos 6 de sus 9 s, y el resto son umbrales y etiquetados de la imagen
entera (perfil.md). Pero cada distancia solo se compara en pocos píxeles:

- la de la nube, en los píxeles de agua (≤ 3 km);
- la del agua, en su franja (≤ 60 m: 5 px a 12,35 m/px, 1 px a 60 m/px);
- la del fuego, en el agua y su franja (≤ 500 m).

Aquí cada una sale del píxel más cercano, buscado con un árbol k-d entre los del borde del origen (el píxel de un
conjunto más cercano a un punto de fuera tiene siempre un vecino a 4 fuera del conjunto: el paso hacia el punto), y se
compara con las mismas cuentas que la transformada: `sqrt(dy² + dx²) * escala <= radio`. La franja se marca
desplazando el borde del agua por el disco de radio `r = round(radio_m / escala)`, porque con r entero
`sqrt(d²) <= r` equivale a `d² <= r²`. El agua y las nubes se etiquetan en la caja de sus píxeles, y sus umbrales se
calculan solo donde pueden cumplirse. Ningún umbral ni radio cambia: son los de R17, R29, R30 y R31, importados.

Uso: `orilla_estricta_rapida(...)`, con la firma y la salida de `reglas_estrictas.orilla_estricta`, y
`ganchos_orilla_estricta_rapida()` para `comun.cadena` de R17. Pruebas, desde backend/:
`uv run pytest ../research/prototipos/r34-orilla-rapida/`.
"""
import math
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import KDTree

_P = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_P / "r31-nubes-estrictas"), str(_P / "r30-guarda-nubes"), str(_P / "r29-revision-reglas"),
                str(_P / "r17-orillas")]
import reglas as r17  # noqa: E402
import reglas_estrictas as S  # noqa: E402
import reglas_local as L  # noqa: E402
import reglas_v2 as v2  # noqa: E402

_OCHO = np.ones((3, 3), bool)
NUBE_VISIBLE_MIN = 0.23  # las dos firmas de `reglas_v2.nubes` piden un visible (el mínimo de B02, B03, B04) > 0,23
_BLOQUE = 16  # px: el lado de los bloques que `_cerca` decide de una vez


def _masas(idx, forma, min_px):
    """De los píxeles `idx` (índices planos en orden), los de masas (8-vecindad) de ≥ min_px píxeles, como la criba de
    `agua_v2` y `nubes_estrictas`. Etiqueta solo la caja de los píxeles, donde caben sus masas enteras."""
    if idx.size == 0:
        return idx
    y, x = np.divmod(idx, forma[1])
    y0, x0 = y.min(), x.min()
    caja = np.zeros((y.max() - y0 + 1, x.max() - x0 + 1), bool)
    caja[y - y0, x - x0] = True
    lab = ndi.label(caja, _OCHO)[0][y - y0, x - x0]
    return idx[np.bincount(lab)[lab] >= min_px]


def agua_rapida(b8a, b12, valid, scale_m):
    """Los índices planos de `reglas_v2.agua_v2`: el NBR solo donde B8A < 0,08."""
    idx = np.flatnonzero(b8a < r17.AGUA_B8A)
    f8, f12 = b8a.ravel()[idx], b12.ravel()[idx]
    total = f8 + f12
    nbr = np.divide(f8 - f12, total, out=np.zeros_like(total, dtype=float), where=total > 0)
    idx = idx[valid.ravel()[idx] & (f12 < r17.AGUA_B12) & (nbr > v2.NBR_AGUA_MIN)]
    return _masas(idx, b8a.shape, r17.AGUA_MIN_HA * 1e4 / scale_m**2)


def nubes_rapidas(b02, b03, b04, b8a, b12, valid, scale_m):
    """Los índices planos de `reglas_estrictas.nubes_estrictas`: las firmas solo donde B02 > 0,23."""
    idx = np.flatnonzero(b02 > NUBE_VISIBLE_MIN)
    sub = [b.ravel()[idx] for b in (b02, b03, b04, b8a, b12)]
    nube = v2.nubes(*sub, valid.ravel()[idx]) & (sub[0] >= S.NO_ROJIZA * sub[2])
    return _masas(idx[nube], b02.shape, S.NUBE_MIN_HA * 1e4 / scale_m**2)


def _borde(idx, forma):
    """Las filas y columnas de los píxeles de `idx` con un vecino a 4 fuera de `idx`, y la máscara de `idx` con un
    marco vacío de 1 px (plana, de ancho w + 2). Los del canto de la imagen cuentan como borde: sobran sin cambiar
    nada."""
    h, w = forma
    y, x = np.divmod(idx, w)
    ancho = w + 2
    p = (y + 1) * ancho + x + 1
    m = np.zeros((h + 2) * ancho, bool)
    m[p] = True
    dentro = m[p - 1] & m[p + 1] & m[p - ancho] & m[p + ancho]
    return y[~dentro], x[~dentro], m


def _cerca(origen, puntos, forma, radio_m, scale_m):
    """Por cada punto de `puntos` (índices planos): si `ndi.distance_transform_edt(~origen) * scale_m <= radio_m`
    allí, con `origen` como índices planos. Un punto de `origen` está a 0; los demás, al píxel del borde de `origen`
    más cercano (árbol k-d), con las mismas cuentas que la transformada. Para no buscar uno a uno:

    - solo cuentan los puntos con borde en su celda o en una vecina de una rejilla de `alcance` px;
    - por bloques de 16 × 16 px, la distancia de cada punto está a ≤ rb (la semidiagonal) de la del centro del
      bloque, así que si el centro está a ≤ radio − rb − 1 px, todo el bloque cumple, y si está a > radio + rb + 1,
      ninguno. Solo se busca uno a uno en los bloques que cruzan el radio (con nubes y sus sombras, unos pocos)."""
    if origen.size == 0 or puntos.size == 0:
        return np.zeros(puntos.size, bool)
    h, w = forma
    by, bx, m = _borde(origen, forma)
    py, px = np.divmod(puntos, w)
    cerca = m[(py + 1) * (w + 2) + px + 1]
    alcance = math.ceil(radio_m / scale_m) + 1  # px: a ≥ alcance, distancia × escala > radio_m seguro
    rejilla = np.zeros((h // alcance + 1, w // alcance + 1), bool)
    rejilla[by // alcance, bx // alcance] = True
    sel = np.flatnonzero(ndi.binary_dilation(rejilla, _OCHO)[py // alcance, px // alcance] & ~cerca)
    if sel.size:
        arbol = KDTree(np.column_stack((by, bx)))
        k, por_fila = _BLOQUE, w // _BLOQUE + 1
        rb = (k - 1) / math.sqrt(2)
        bloque = (py[sel] // k) * por_fila + px[sel] // k
        ids = np.flatnonzero(np.bincount(bloque))
        cy, cx = np.divmod(ids, por_fila)
        dc = arbol.query(np.column_stack((cy * k + (k - 1) / 2, cx * k + (k - 1) / 2)),
                         distance_upper_bound=alcance + rb + 2)[0]  # inf si no hay borde tan cerca
        estado = np.zeros(ids[-1] + 1, np.int8)  # 0: hay que mirar punto a punto
        estado[ids[(dc + rb + 1) * scale_m <= radio_m]] = 1  # todo el bloque cumple
        estado[ids[(dc - rb - 1) * scale_m > radio_m]] = 2  # ninguno
        e = estado[bloque]
        cerca[sel[e == 1]] = True
        sel = sel[e == 0]
    if sel.size:
        j = arbol.query(np.column_stack((py[sel], px[sel])), distance_upper_bound=alcance)[1]
        hay = j < by.size
        sel, j = sel[hay], j[hay]
        d2 = (py[sel] - by[j]) ** 2 + (px[sel] - bx[j]) ** 2
        cerca[sel] = np.sqrt(d2.astype(float)) * scale_m <= radio_m
    return cerca


def _franjas(agua, forma, radios):
    """Por radio r (px, ≥ 1), `~agua & (ndi.distance_transform_edt(~agua) <= r)` con `agua` como índices planos: la
    dilatación del agua por el disco d² ≤ r², marcada desplazando solo el borde del agua."""
    h, w = forma
    by, bx, _ = _borde(agua, forma)
    rmax = max(radios)
    out = {r: np.zeros(h * w, bool) for r in radios}
    for dy in range(-rmax, rmax + 1):
        y = by + dy
        en_y = (y >= 0) & (y < h)
        for dx in range(-rmax, rmax + 1):
            d2 = dy * dy + dx * dx
            if d2 > rmax * rmax:
                continue
            x = bx + dx
            ok = en_y & (x >= 0) & (x < w)
            f = y[ok] * w + x[ok]
            for r, m in out.items():
                if d2 <= r * r:
                    m[f] = True
    for m in out.values():
        m[agua] = False
    return {r: m.reshape(forma) for r, m in out.items()}


def orilla_estricta_rapida(b02, b03, b04, b8a, b12, valid, fire, scale_m, radio_pixel_m=60.0, radio_trozo_m=40.0,
                           radio_cierre_m=40.0, suma=0.25, claro=0.15, fuego_m=500.0):
    """Lo mismo que `reglas_estrictas.orilla_estricta` (las tres máscaras de `r17.Orilla`), píxel a píxel."""
    forma = b8a.shape
    agua = agua_rapida(b8a, b12, valid, scale_m)
    if agua.size:  # `agua_lejos_de_nubes_estrictas`: fuera el agua a ≤ 3 km de una nube estricta
        nube = nubes_rapidas(b02, b03, b04, b8a, b12, valid, scale_m)
        agua = agua[~_cerca(nube, agua, forma, L.NUBE_RADIO_M, scale_m)]
    vacio = np.zeros(forma, bool)
    if agua.size == 0:
        return r17.Orilla(vacio, vacio, vacio.copy())
    radios = {m: round(m / scale_m) for m in (radio_pixel_m, radio_trozo_m, radio_cierre_m)}
    fr = _franjas(agua, forma, {r for r in radios.values() if r >= 1}) if max(radios.values()) >= 1 else {}

    def franja(radio_m):
        return fr.get(radios[radio_m], vacio)

    agua_m = np.zeros(forma, bool)
    agua_m.flat[agua] = True
    zona = agua_m.copy()
    for m in fr.values():
        zona |= m
    zona = np.flatnonzero(zona)
    junto_al_fuego = zona[_cerca(np.flatnonzero(fire), zona, forma, fuego_m, scale_m)]  # lo que no está `lejos`

    def lejos(m):
        m = m.copy()
        m.flat[junto_al_fuego] = False
        return m

    pixel = np.flatnonzero(lejos(franja(radio_pixel_m)))
    oscuro_o_claro = ((b8a.ravel()[pixel] + b12.ravel()[pixel] < suma) | (b04.ravel()[pixel] > claro))
    quitar = np.zeros(forma, bool)
    quitar.flat[pixel[oscuro_o_claro]] = True
    return r17.Orilla(quitar=quitar, franja_trozo=lejos(franja(radio_trozo_m)),
                      no_cerrar=lejos(franja(radio_cierre_m) | agua_m))


def ganchos_orilla_estricta_rapida():
    """`orilla_estricta_rapida` en los tres sitios de `comun.cadena` de R17, como `ganchos_orilla_estricta`."""
    memo = {}

    def orilla(b):
        if "o" not in memo:
            memo["o"] = orilla_estricta_rapida(b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], b["domain"],
                                               b["fire"], b["scale_m"])
        return memo["o"]

    return dict(
        quitar_pixel=lambda b, q: orilla(b).quitar,
        quitar_trozo=lambda comps, b: r17.trozos_de_orilla(comps.label, comps.sizes,
                                                           orilla(b).franja_trozo.ravel()[comps.pixels], comps.on_fire),
        no_cerrar=lambda b: orilla(b).no_cerrar,
    )
