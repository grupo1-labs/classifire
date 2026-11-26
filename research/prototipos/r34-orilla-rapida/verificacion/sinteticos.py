"""R34, verificación adversaria: escenas dibujadas que intentan romper `orilla_estricta_rapida`.

Uso, desde backend/:
    uv run python ../research/prototipos/r34-orilla-rapida/verificacion/sinteticos.py [--grupos g1 g2 ...]

Compara píxel a píxel las tres máscaras (quitar, franja_trozo, no_cerrar) de `reglas_estrictas.orilla_estricta` (R31)
y de `reglas_rapidas.orilla_estricta_rapida` (R34). Si las tres son iguales, la cadena de R17 también lo es: la cadena
solo ve la orilla por esas tres máscaras.

Grupos (por defecto, todos menos mar61 y nube61):
- borde: agua, nube y fuego tocando los cantos y las esquinas;
- nube_umbral / fuego_umbral: la nube estricta a 3 km ± 1,5 px y el fuego a 500 m ± 2 px, en posiciones al azar
  respecto a la rejilla de `_cerca` y a sus bloques de 16 px (incluye las distancias exactas, p. ej. 150 px a 20 m);
- agua_cercana: masas de agua a 1–4 px unas de otras, en diagonal y canales de 1 px;
- masa_umbral: agua de 1 ha y nube de 10 ha justo por debajo, en y por encima del mínimo;
- escalas_raras: una escena a 25 escalas, de 1 m a 6 km por píxel (radios que redondean a 0 y en ,5);
- valores_umbral: píxeles exactamente en cada umbral (B8A 0,08, B12 0,07, NBR −0,2, visible 0,23, B02 = 0,95·B04,
  B8A + B12 = 0,25, B04 = 0,15) y bandas en float64;
- aleatorias: 12 escenas al azar de 700 × 900 a 4 escalas;
- nube_anillo: agua dentro del hueco de una nube anular;
- nube_gigante: una nube que tapa media escena de 2000 × 2500, con sombras oscuras como agua;
- diminutas: imágenes de 1 × N, N × 1, 3 × 3 y menores que un bloque de 16 px;
- mar: 3864 × 2564 con media escena de mar, islas, nubes y fuego en la costa;
- mar61 y nube61: el mar y la nube gigante a 9930 × 6141 (unos 6 GB de RAM; aparte, con --grupos).

Escribe resultados/sinteticos.jsonl: una línea por escena, con los píxeles distintos de cada máscara, los segundos de
cada versión y, en los umbrales, si el píxel probado cae donde dice la definición exacta (`esperado_ok`).
"""
import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent)]
import reglas_rapidas as R  # noqa: E402,I001  pone R17, R29, R30 y R31 en el path
import reglas_estrictas as S  # noqa: E402
import reglas_local as L  # noqa: E402

NUBE_M, FUEGO_M = L.NUBE_RADIO_M, 500.0
SALIDA = AQUI / "resultados" / "sinteticos.jsonl"


def tierra(h, w, rng):
    """Suelo que nunca es agua (B8A ≥ 0,1) ni nube (B02 ≤ 0,16), con orillas oscuras (B8A + B12 < 0,25) y claras
    (B04 > 0,15) repartidas."""
    u = lambda lo, hi: rng.uniform(lo, hi, (h, w)).astype(np.float32)  # noqa: E731
    return {"B02": u(0.05, 0.16), "B03": u(0.05, 0.18), "B04": u(0.06, 0.2), "B8A": u(0.1, 0.35), "B12": u(0.06, 0.3)}


def agua(b, sel):
    b["B8A"][sel], b["B12"][sel] = 0.04, 0.03


def nube(b, sel):
    b["B02"][sel], b["B03"][sel], b["B04"][sel], b["B8A"][sel], b["B12"][sel] = 0.45, 0.435, 0.42, 0.4, 0.35


def comparar(b, escala, fire=None, valid=None):
    forma = b["B8A"].shape
    valid = np.ones(forma, bool) if valid is None else valid
    fire = np.zeros(forma, bool) if fire is None else fire
    args = (b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], valid, fire, escala)
    t0 = time.perf_counter()
    a = S.orilla_estricta(*args)
    t1 = time.perf_counter()
    r = R.orilla_estricta_rapida(*args)
    t2 = time.perf_counter()
    dif = {}
    for k, x, y in zip(a._fields, a, r):
        ok = x.shape == y.shape and x.dtype == y.dtype == bool
        dif[k] = int((x != y).sum()) if ok else -1
    return dict(distintos=dif, px={k: int(x.sum()) for k, x in zip(a._fields, a)},
                s_estricta=round(t1 - t0, 4), s_rapida=round(t2 - t1, 4)), a


def _anillo(radio, ancho=1.5):
    """Desplazamientos enteros (dy, dx) a radio ± ancho px, más los que caen justo en el radio."""
    n = int(radio + ancho) + 1
    out = []
    for dy in range(0, n + 1):
        for dx in range(0, n + 1):
            if abs(math.hypot(dy, dx) - radio) <= ancho:
                out.append((dy, dx))
    return out


def _elegir(offs, radio, n, rng):
    exactos = [o for o in offs if o[0] ** 2 + o[1] ** 2 == round(radio) ** 2 and float(radio).is_integer()]
    resto = [o for o in offs if o not in exactos]
    idx = rng.choice(len(resto), size=min(n, len(resto)), replace=False)
    return exactos + [resto[i] for i in idx]


def _volteo(arrs, rng):
    ejes = [ax for ax in (0, 1) if rng.random() < 0.5]
    return [np.ascontiguousarray(np.flip(a, ejes)) if ejes else a for a in arrs]


# ------------------------------------------------------------------ grupos

def g_borde(rng):
    for escala in (10.0, 12.346, 20.0, 24.29, 60.0, 100.0):
        for variante in range(3):
            h, w = 300, 420
            b = tierra(h, w, rng)
            agua(b, (slice(0, 12), slice(30, 200)))  # canto de arriba
            agua(b, (slice(h - 25, h), slice(w - 30, w)))  # esquina de abajo a la derecha
            agua(b, (slice(100, 180), slice(0, 3)))  # canto izquierdo, 3 px
            agua(b, (slice(0, 1), slice(250, w)))  # una fila en el canto
            agua(b, (slice(h - 1, h), slice(0, 120)))  # una fila en el canto de abajo
            if variante >= 1:
                nube(b, (slice(130, 230), slice(w - 40, w)))  # nube estricta en el canto derecho
            fire = np.zeros((h, w), bool)
            if variante == 2:
                fire[h - 1, 0] = fire[0, w - 1] = fire[150, 0] = True
                fire[0, 120] = True
            valid = np.ones((h, w), bool)
            valid[:, w - 2:] = variante != 1  # un canto no válido en la variante 1
            res, _ = comparar(b, escala, fire, valid)
            yield dict(grupo="borde", escala=escala, variante=variante, forma=[h, w], **res)


def _lado(escala, ha):
    return math.ceil(math.sqrt(ha * 1e4 / escala**2)) + 1


def g_nube_umbral(rng, n=50):
    for escala in (10.0, 12.346, 20.0, 24.29, 60.0):
        radio = NUBE_M / escala
        a, c = _lado(escala, 1.0), _lado(escala, 10.0)
        for dy, dx in _elegir(_anillo(radio), radio, n, rng):
            pad = rng.integers(c, c + 300, 4)  # posiciones al azar frente a la rejilla y a los bloques de 16 px
            h, w = pad[0] + a + dy + c + pad[1], pad[2] + a + dx + c + pad[3]
            b = tierra(h, w, rng)
            wy, wx = pad[0] + a - 1, pad[2] + a - 1  # la esquina de abajo a la derecha del agua
            agua(b, (slice(wy - a + 1, wy + 1), slice(wx - a + 1, wx + 1)))
            if dy == 0 or dx == 0:  # en línea: la nube a lo largo de la fila o de la columna
                cy, cx = (wy - (c - 1) // 2, wx + dx) if dy == 0 else (wy + dy, wx - (c - 1) // 2)
            else:
                cy, cx = wy + dy, wx + dx
            nube(b, (slice(cy, cy + c), slice(cx, cx + c)))
            esquina = np.zeros((h, w), bool)
            esquina[wy, wx] = True
            arrs = _volteo(list(b.values()) + [esquina], rng)  # el mismo volteo para las bandas y la esquina
            b, esquina = dict(zip(("B02", "B03", "B04", "B8A", "B12"), arrs[:5])), arrs[5]
            res, _ = comparar(b, escala)
            valid = np.ones((h, w), bool)
            sigue = S.agua_lejos_de_nubes_estrictas(b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], valid, escala)
            exacto = math.sqrt(dy * dy + dx * dx) * escala > NUBE_M
            yield dict(grupo="nube_umbral", escala=escala, d_px=[dy, dx], d_m=round(math.hypot(dy, dx) * escala, 4),
                       forma=[h, w], esperado_ok=bool(sigue[esquina][0] == exacto), **res)


def g_fuego_umbral(rng, n=40):
    for escala in (10.0, 12.346, 20.0, 24.29, 60.0):
        r = round(60.0 / escala)
        a = _lado(escala, 1.0) + 4
        for objetivo in sorted({FUEGO_M / escala, FUEGO_M / escala + r}):
            for dy, dx in _elegir(_anillo(objetivo, 2.0), objetivo, n, rng):
                pad = rng.integers(3, 200, 4)
                h, w = pad[0] + a + dy + pad[1] + 2, pad[2] + a + dx + pad[3] + 2
                b = tierra(h, w, rng)
                wy, wx = pad[0] + a - 1, pad[2] + a - 1
                agua(b, (slice(wy - a + 1, wy + 1), slice(wx - a + 1, wx + 1)))
                fire = np.zeros((h, w), bool)
                fire[wy + dy, wx + dx] = True
                if rng.random() < 0.5:
                    fire[wy + dy, min(wx + dx + 1, w - 1)] = True
                arrs = _volteo(list(b.values()) + [fire], rng)
                b, fire = dict(zip(("B02", "B03", "B04", "B8A", "B12"), arrs[:5])), arrs[5]
                res, o = comparar(b, escala, fire)
                d = ndi.distance_transform_edt(~fire) * escala
                ag = S.agua_lejos_de_nubes_estrictas(b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"],
                                                     np.ones((h, w), bool), escala)
                zona = ndi.distance_transform_edt(~ag) <= r  # el agua y su franja más ancha
                cerca_umbral = int((np.abs(d - FUEGO_M) <= escala)[zona].sum())
                yield dict(grupo="fuego_umbral", escala=escala, d_px=[dy, dx], forma=[h, w],
                           px_a_1px_del_umbral=cerca_umbral, **res)


def g_agua_cercana(rng):
    for escala in (12.346, 20.0, 60.0):
        for hueco in (1, 2, 3, 4, 6):
            h, w = 400, 500
            b = tierra(h, w, rng)
            lado = _lado(escala, 1.0) + 2
            paso = lado + hueco
            for y in range(5, h - lado, paso):
                for x in range(5, w - lado, paso):
                    agua(b, (slice(y, y + lado), slice(x, x + lado)))
            for k in range(0, 60, 2):  # cuadros que se tocan en diagonal y un canal de 1 px
                agua(b, (slice(300 + k, 302 + k), slice(20 + k, 22 + k)))
            agua(b, (slice(200, 201), slice(0, w)))
            fire = np.zeros((h, w), bool)
            fire[rng.integers(0, h, 6), rng.integers(0, w, 6)] = True
            if hueco % 2:
                nube(b, (slice(h - 40, h), slice(w - 60, w)))
            res, _ = comparar(b, escala, fire)
            yield dict(grupo="agua_cercana", escala=escala, hueco=hueco, forma=[h, w], **res)


def g_masa_umbral(rng):
    """Una masa de agua de n px sola (sale agua si n ≥ 1 ha) y una nube de n px junto a un lago (lo borra si n ≥ 10 ha),
    con n justo por debajo, en y por encima del mínimo. `esperado_ok`: el resultado es el que dice el mínimo."""
    def masa(n, y0, x0, ancho):
        sel = np.zeros((300, 600), bool)
        idx = np.arange(n)
        sel[y0 + idx // ancho, x0 + idx % ancho] = True
        return sel

    for escala in (10.0, 12.346, 20.0, 50.0, 60.0):
        min_agua, min_nube = 1e4 / escala**2, 10 * 1e4 / escala**2
        for n in sorted({math.floor(min_agua) - 1, math.floor(min_agua), math.ceil(min_agua), math.ceil(min_agua) + 1}):
            if n < 1:
                continue
            b = tierra(300, 600, rng)
            agua(b, masa(n, 100, 200, max(1, int(math.sqrt(n)))))
            res, o = comparar(b, escala)
            yield dict(grupo="masa_umbral", que="agua", escala=escala, n=n, minimo=round(min_agua, 3), forma=[300, 600],
                       esperado_ok=bool(o.no_cerrar.any() == (n >= min_agua)), **res)
        for n in sorted({math.floor(min_nube) - 1, math.floor(min_nube), math.ceil(min_nube), math.ceil(min_nube) + 1}):
            b = tierra(300, 600, rng)
            ancho = max(1, int(math.sqrt(n)))
            nube(b, masa(n, 20, 20, ancho))
            x = 20 + ancho + 5  # un lago de 12 × 12 px a 5 px de la nube: entero a < 3 km a cualquiera de estas escalas
            agua(b, (slice(20, 32), slice(x, x + 12)))
            res, o = comparar(b, escala)
            yield dict(grupo="masa_umbral", que="nube", escala=escala, n=n, minimo=round(min_nube, 3), forma=[300, 600],
                       esperado_ok=bool(o.no_cerrar.any() == (n < min_nube)), **res)


def escena_azar(rng, h, w, umbral=False):
    """Agua de bordes ruidosos con valores a los dos lados de cada umbral, nubes estrictas y rojizas, sombras, fuego
    en grupos y sueltos, y huecos no válidos."""
    def campo(sigma):
        c = ndi.gaussian_filter(rng.standard_normal((h, w)), sigma)
        return (c - c.mean()) / c.std()

    u = lambda lo, hi: rng.uniform(lo, hi, (h, w)).astype(np.float32)  # noqa: E731
    b = tierra(h, w, rng)
    sel = campo(rng.uniform(3, 12)) > rng.uniform(0.6, 1.5)
    b["B8A"][sel], b["B12"][sel] = u(0.0, 0.1)[sel], u(0.0, 0.09)[sel]
    orilla = ndi.binary_dilation(sel, iterations=4) & ~sel
    b["B8A"][orilla], b["B12"][orilla] = u(0.05, 0.2)[orilla], u(0.02, 0.2)[orilla]
    nub = campo(rng.uniform(6, 20)) > rng.uniform(0.8, 2.0)
    b["B02"][nub] = u(0.18, 0.6)[nub]
    b["B03"][nub] = b["B02"][nub] * u(0.9, 1.08)[nub]
    b["B04"][nub] = b["B02"][nub] * u(0.93, 1.1)[nub]
    b["B8A"][nub], b["B12"][nub] = u(0.25, 0.55)[nub], u(0.18, 0.42)[nub]
    sombra = np.roll(nub, (rng.integers(5, 60), rng.integers(5, 60)), (0, 1)) & ~nub
    b["B8A"][sombra], b["B12"][sombra] = u(0.03, 0.09)[sombra], u(0.02, 0.08)[sombra]
    if umbral:  # píxeles exactamente en cada umbral
        for k, v in (("B8A", 0.08), ("B12", 0.07), ("B04", 0.15)):
            m = rng.random((h, w)) < 0.02
            b[k][m] = np.float32(v)
        m = rng.random((h, w)) < 0.02
        b["B02"][m] = b["B03"][m] = b["B04"][m] = np.float32(0.23)
        m = rng.random((h, w)) < 0.02
        b["B02"][m] = (np.float32(0.95) * b["B04"][m]).astype(np.float32)
        m = rng.random((h, w)) < 0.02  # B8A + B12 = 0,25 y NBR −0,2 exactos (en float32)
        b["B8A"][m], b["B12"][m] = np.float32(0.1), np.float32(0.15)
        m = rng.random((h, w)) < 0.02
        b["B8A"][m], b["B12"][m] = np.float32(0.02), np.float32(0.03)
    fire = (rng.random((h, w)) < 0.0003) | (campo(2) > 3.3)
    valid = np.ones((h, w), bool)
    for _ in range(3):
        y, x = rng.integers(0, h - 40), rng.integers(0, w - 40)
        valid[y:y + rng.integers(5, 40), x:x + rng.integers(5, 40)] = False
    return b, valid, fire


def lagos(rng, h=600, w=800, con_nube=True):
    """Lagos de varios tamaños (de 64 px a 50 000 px), un río de 2 px, fuego junto a dos lagos y, si `con_nube`, una
    nube estricta de 80 × 80 px en una esquina: a cualquier escala queda agua lejos de la nube."""
    b = tierra(h, w, rng)
    yy, xx = np.ogrid[:h, :w]
    agua(b, ((yy - 300) / 110) ** 2 + ((xx - 330) / 140) ** 2 <= 1)  # unos 48 000 px
    for y, x in ((60, 650), (480, 680), (520, 120)):
        agua(b, (slice(y, y + 40), slice(x, x + 40)))
    for y, x in ((40, 40), (40, 70), (200, 600), (560, 400)):
        agua(b, (slice(y, y + 8), slice(x, x + 8)))
    agua(b, (slice(150, 152), slice(500, 800)))
    if con_nube:
        nube(b, (slice(0, 80), slice(w - 80, w)))
    fire = np.zeros((h, w), bool)
    fire[300, 480:483] = fire[475, 700] = fire[100, 100] = True
    return b, fire


def g_escalas_raras(rng):
    b, valid, fire = escena_azar(rng, 400, 500)
    lb, lf = lagos(rng)
    lb2, lf2 = lagos(rng, con_nube=False)
    for escala in (1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 12.346, 16.0, 20.0, 24.0, 24.29, 30.0, 33.3, 40.0, 48.0, 60.0, 80.0,
                   100.0, 120.0, 150.0, 250.0, 400.0, 1000.0, 3000.0, 6000.0):
        radios = [round(m / escala) for m in (60.0, 40.0)]
        res, _ = comparar(b, escala, fire, valid)
        yield dict(grupo="escalas_raras", escena="azar", escala=escala, radios_px=radios, forma=[400, 500], **res)
        res, _ = comparar(lb, escala, lf)
        yield dict(grupo="escalas_raras", escena="lagos", escala=escala, radios_px=radios, forma=[600, 800], **res)
        res, _ = comparar(lb2, escala, lf2)
        yield dict(grupo="escalas_raras", escena="lagos-sin-nube", escala=escala, radios_px=radios, forma=[600, 800],
                   **res)


def g_valores_umbral(rng):
    for seed in range(4):
        b, valid, fire = escena_azar(np.random.default_rng(1000 + seed), 500, 600, umbral=True)
        for escala in (12.346, 20.0, 60.0):
            res, _ = comparar(b, escala, fire, valid)
            yield dict(grupo="valores_umbral", seed=seed, escala=escala, dtype="float32", forma=[500, 600], **res)
        b64 = {k: v.astype(np.float64) for k, v in b.items()}
        res, _ = comparar(b64, 20.0, fire, valid)
        yield dict(grupo="valores_umbral", seed=seed, escala=20.0, dtype="float64", forma=[500, 600], **res)


def g_aleatorias(rng):
    for seed in range(12):
        b, valid, fire = escena_azar(np.random.default_rng(seed), 700, 900)
        for escala in (12.346, 20.0, 24.29, 60.0):
            res, _ = comparar(b, escala, fire, valid)
            yield dict(grupo="aleatorias", seed=seed, escala=escala, forma=[700, 900], **res)
            res, _ = comparar(b, escala, np.zeros_like(fire), valid)
            yield dict(grupo="aleatorias", seed=seed, escala=escala, sin_fuego=True, forma=[700, 900], **res)


def g_nube_anillo(rng):
    for escala in (20.0, 60.0):
        radio = NUBE_M / escala
        for hueco in (radio - 1, radio, radio + 0.5, radio + 2):
            h = w = int(2 * (hueco + 60)) + 40
            b = tierra(h, w, rng)
            yy, xx = np.ogrid[:h, :w]
            cy, cx = h // 2 + rng.integers(-3, 4), w // 2 + rng.integers(-3, 4)
            d = np.hypot(yy - cy, xx - cx)
            nube(b, (d > hueco) & (d <= hueco + 30))
            agua(b, d <= _lado(escala, 1.0) + 1)  # agua en el centro del hueco
            fire = np.zeros((h, w), bool)
            fire[cy + int(FUEGO_M / escala), cx] = True
            res, _ = comparar(b, escala, fire)
            yield dict(grupo="nube_anillo", escala=escala, hueco_px=hueco, forma=[h, w], **res)


def nubes_grandes(rng, h, w):
    """Media escena de nube de bordes irregulares, su sombra (oscura como el agua) desplazada, un embalse y fuego."""
    b = tierra(h, w, rng)
    c = ndi.gaussian_filter(rng.standard_normal((h // 4 + 1, w // 4 + 1)), 12)
    c = ndi.zoom((c - c.mean()) / c.std(), 4, order=1)[:h, :w]
    nub = c > 0.0
    nube(b, nub)
    sombra = np.roll(nub, (40, 70), (0, 1)) & ~nub
    agua(b, sombra)
    agua(b, (slice(100, 160), slice(w - 200, w - 50)))
    fire = np.zeros((h, w), bool)
    fire[rng.integers(0, h, 40), rng.integers(0, w, 40)] = True
    return b, fire, int(nub.sum()), int(sombra.sum())


def g_nube_gigante(rng):
    for escala in (20.0, 60.0):
        b, fire, px_nube, px_sombra = nubes_grandes(rng, 2000, 2500)
        res, _ = comparar(b, escala, fire)
        yield dict(grupo="nube_gigante", escala=escala, forma=[2000, 2500], px_nube=px_nube, px_sombra=px_sombra, **res)


def g_diminutas(rng):
    """Imágenes de 1 × N, N × 1, 3 × 3 y menores que un bloque de 16 px, todo agua, con nube y con fuego."""
    for h, w in ((1, 400), (400, 1), (3, 3), (5, 40), (17, 17), (15, 33), (31, 16)):
        for escala in (20.0, 60.0, 400.0):
            b = tierra(h, w, rng)
            agua(b, (slice(0, h), slice(0, max(1, w // 2))))
            if w >= 4:
                nube(b, (slice(0, h), slice(w - w // 4, w)))
            fire = np.zeros((h, w), bool)
            fire.flat[rng.integers(0, h * w)] = True
            res, _ = comparar(b, escala, fire)
            yield dict(grupo="diminutas", escala=escala, forma=[h, w], **res)
            b = tierra(h, w, rng)
            agua(b, (slice(None), slice(None)))
            res, _ = comparar(b, escala, fire)
            yield dict(grupo="diminutas", escala=escala, forma=[h, w], todo_agua=True, **res)


def mar(rng, h, w):
    """Media escena de mar con costa irregular, islas, lagunas, playas claras, nubes cerca de la costa y fuego."""
    b = tierra(h, w, rng)
    yy, xx = np.mgrid[0:h:8, 0:w:8]
    ruido = ndi.gaussian_filter(rng.standard_normal(yy.shape), 6) * 40
    costa = (xx + 0.3 * yy + ruido) > 0.55 * w
    costa = np.repeat(np.repeat(costa, 8, 0), 8, 1)[:h, :w]
    agua(b, costa)
    playa = ndi.binary_dilation(costa, iterations=3) & ~costa
    b["B04"][playa] = 0.3  # arena clara: B04 > 0,15
    nub = np.zeros((h, w), bool)
    for _ in range(6):
        y, x = rng.integers(0, h - 300), rng.integers(int(0.3 * w), int(0.8 * w))
        nub[y:y + rng.integers(60, 300), x:x + rng.integers(60, 300)] = True
    nube(b, nub)
    fire = np.zeros((h, w), bool)
    for _ in range(30):
        y, x = rng.integers(0, h - 20), rng.integers(int(0.4 * w), int(0.6 * w))
        fire[y:y + 3, x:x + 3] = True
    return b, fire


def g_mar(rng):
    b, fire = mar(rng, 2564, 3864)
    for escala in (12.346, 20.0, 60.0):
        res, _ = comparar(b, escala, fire)
        yield dict(grupo="mar", escala=escala, forma=[2564, 3864], **res)


def g_mar61(rng):
    b, fire = mar(rng, 6141, 9930)
    for escala in (12.346, 60.0):
        res, _ = comparar(b, escala, fire)
        yield dict(grupo="mar61", escala=escala, forma=[6141, 9930], **res)


def g_nube61(rng):
    b, fire, px_nube, px_sombra = nubes_grandes(rng, 6141, 9930)
    for escala in (12.346, 60.0):
        res, _ = comparar(b, escala, fire)
        yield dict(grupo="nube61", escala=escala, forma=[6141, 9930], px_nube=px_nube, px_sombra=px_sombra, **res)


GRUPOS = {k[2:]: v for k, v in globals().items() if k.startswith("g_")}


def _py(o):
    """Los números de numpy, como números de Python, para el JSON."""
    return o.item() if hasattr(o, "item") else str(o)


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--grupos", nargs="*", default=[g for g in GRUPOS if g not in ("mar61", "nube61")])
    a.add_argument("--salida", default=str(SALIDA))
    a = a.parse_args()
    rng = np.random.default_rng(34)
    n = malos = 0
    with open(a.salida, "a") as fh:
        for g in a.grupos:
            for fila in GRUPOS[g](rng):
                fila["carga"] = round(os.getloadavg()[0], 2)
                fh.write(json.dumps(fila, ensure_ascii=False, default=_py) + "\n")
                fh.flush()
                n += 1
                mal = any(v != 0 for v in fila["distintos"].values()) or fila.get("esperado_ok") is False
                malos += mal
                if mal or fila["grupo"] in ("mar", "mar61", "nube_gigante", "escalas_raras"):
                    print(json.dumps(fila, ensure_ascii=False, default=_py), flush=True)
            print(f"{g}: hecho ({n} escenas, {malos} con diferencias)", flush=True)
    print("TOTAL", n, "escenas;", malos, "con diferencias o fuera de lo esperado")


if __name__ == "__main__":
    main()
