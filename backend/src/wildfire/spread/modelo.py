"""Modelo de propagación de R04 (riesgo de expansión).

- Velocidad en superficie de Rothermel (1972) con las revisiones de Albini (1976), como BehavePlus y
  pyretechnics, para los 13 modelos de combustible de Anderson (1982) y los 40 de Scott y Burgan (2005).
- Forma elíptica: relación longitud/anchura de Anderson (1983) y velocidad en cada dirección medida desde el
  foco.
- Propagación por mínimo tiempo de recorrido (Finney 2002) con Dijkstra en una vecindad de 16 celdas, por
  pasos: en cada paso cambian el viento y la humedad del combustible muerto.

Unidades: metros y minutos; viento a 10 m en km/h; humedades en fracción; direcciones en grados desde el norte
en sentido horario.

Portado tal cual de `research/prototipos/r4-propagacion/modelo.py` (R04, con las correcciones de R15), con sus
nombres en castellano: lo que cambia es el formato. Las pruebas están en `tests/spread/test_modelo.py` y
`test_revision.py`. Lo usa `wildfire.spread.simulation`.
"""

import math
from fractions import Fraction
from itertools import pairwise

import numpy as np
from scipy import ndimage as ndi
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

# Modelos de combustible: (profundidad ft, humedad de extinción %, poder calorífico kBtu/lb, carga 1 h, 10 h,
# 100 h, herbácea viva, leñosa viva [lb/ft²], σ 1 h, 10 h, 100 h, herbácea viva, leñosa viva [1/ft]).
# Valores de Anderson (1982) y Scott y Burgan (2005), transcritos de pyretechnics 2026.8.10 (fuel_models.py).
# R15-R04-H9: carga viva de 4, 5, 7 y 10 en leñoso (Andrews 2018, tabla 8a), no herbáceo.
TABLA = {
    1: (1.0, 12, 8, 0.0340, 0.0000, 0.0000, 0.0000, 0.0000, 3500, 0, 0, 0, 0),
    2: (1.0, 15, 8, 0.0920, 0.0460, 0.0230, 0.0230, 0.0000, 3000, 109, 30, 1500, 0),
    3: (2.5, 25, 8, 0.1380, 0.0000, 0.0000, 0.0000, 0.0000, 1500, 0, 0, 0, 0),
    4: (6.0, 20, 8, 0.2300, 0.1840, 0.0920, 0.0000, 0.2300, 2000, 109, 30, 0, 1500),
    5: (2.0, 20, 8, 0.0460, 0.0230, 0.0000, 0.0000, 0.0920, 2000, 109, 0, 0, 1500),
    6: (2.5, 25, 8, 0.0690, 0.1150, 0.0920, 0.0000, 0.0000, 1750, 109, 30, 0, 0),
    7: (2.5, 40, 8, 0.0520, 0.0860, 0.0690, 0.0000, 0.0170, 1750, 109, 30, 0, 1550),
    8: (0.2, 30, 8, 0.0690, 0.0460, 0.1150, 0.0000, 0.0000, 2000, 109, 30, 0, 0),
    9: (0.2, 25, 8, 0.1340, 0.0190, 0.0070, 0.0000, 0.0000, 2500, 109, 30, 0, 0),
    10: (1.0, 25, 8, 0.1380, 0.0920, 0.2300, 0.0000, 0.0920, 2000, 109, 30, 0, 1500),
    11: (1.0, 15, 8, 0.0690, 0.2070, 0.2530, 0.0000, 0.0000, 1500, 109, 30, 0, 0),
    12: (2.3, 20, 8, 0.1840, 0.6440, 0.7590, 0.0000, 0.0000, 1500, 109, 30, 0, 0),
    13: (3.0, 25, 8, 0.3220, 1.0580, 1.2880, 0.0000, 0.0000, 1500, 109, 30, 0, 0),
    101: (0.4, 15, 8, 0.0046, 0.0000, 0.0000, 0.0138, 0.0000, 2200, 109, 30, 2000, 0),
    102: (1.0, 15, 8, 0.0046, 0.0000, 0.0000, 0.0459, 0.0000, 2000, 109, 30, 1800, 0),
    103: (2.0, 30, 8, 0.0046, 0.0184, 0.0000, 0.0689, 0.0000, 1500, 109, 30, 1300, 0),
    104: (2.0, 15, 8, 0.0115, 0.0000, 0.0000, 0.0872, 0.0000, 2000, 109, 30, 1800, 0),
    105: (1.5, 40, 8, 0.0184, 0.0000, 0.0000, 0.1148, 0.0000, 1800, 109, 30, 1600, 0),
    106: (1.5, 40, 9, 0.0046, 0.0000, 0.0000, 0.1561, 0.0000, 2200, 109, 30, 2000, 0),
    107: (3.0, 15, 8, 0.0459, 0.0000, 0.0000, 0.2479, 0.0000, 2000, 109, 30, 1800, 0),
    108: (4.0, 30, 8, 0.0230, 0.0459, 0.0000, 0.3352, 0.0000, 1500, 109, 30, 1300, 0),
    109: (5.0, 40, 8, 0.0459, 0.0459, 0.0000, 0.4132, 0.0000, 1800, 109, 30, 1600, 0),
    121: (0.9, 15, 8, 0.0092, 0.0000, 0.0000, 0.0230, 0.0298, 2000, 109, 30, 1800, 1800),
    122: (1.5, 15, 8, 0.0230, 0.0230, 0.0000, 0.0275, 0.0459, 2000, 109, 30, 1800, 1800),
    123: (1.8, 40, 8, 0.0138, 0.0115, 0.0000, 0.0666, 0.0574, 1800, 109, 30, 1600, 1600),
    124: (2.1, 40, 8, 0.0872, 0.0138, 0.0046, 0.1561, 0.3260, 1800, 109, 30, 1600, 1600),
    141: (1.0, 15, 8, 0.0115, 0.0115, 0.0000, 0.0069, 0.0597, 2000, 109, 30, 1800, 1600),
    142: (1.0, 15, 8, 0.0620, 0.1102, 0.0344, 0.0000, 0.1768, 2000, 109, 30, 0, 1600),
    143: (2.4, 40, 8, 0.0207, 0.1377, 0.0000, 0.0000, 0.2847, 1600, 109, 30, 0, 1400),
    144: (3.0, 30, 8, 0.0390, 0.0528, 0.0092, 0.0000, 0.1171, 2000, 109, 30, 1800, 1600),
    145: (6.0, 15, 8, 0.1653, 0.0964, 0.0000, 0.0000, 0.1331, 750, 109, 30, 0, 1600),
    146: (2.0, 30, 8, 0.1331, 0.0666, 0.0000, 0.0000, 0.0643, 750, 109, 30, 0, 1600),
    147: (6.0, 15, 8, 0.1607, 0.2433, 0.1010, 0.0000, 0.1561, 750, 109, 30, 0, 1600),
    148: (3.0, 40, 8, 0.0941, 0.1561, 0.0390, 0.0000, 0.1997, 750, 109, 30, 0, 1600),
    149: (4.4, 40, 8, 0.2066, 0.1125, 0.0000, 0.0712, 0.3214, 750, 109, 30, 1800, 1500),
    161: (0.6, 20, 8, 0.0092, 0.0413, 0.0689, 0.0092, 0.0413, 2000, 109, 30, 1800, 1600),
    162: (1.0, 30, 8, 0.0436, 0.0826, 0.0574, 0.0000, 0.0092, 2000, 109, 30, 0, 1600),
    163: (1.3, 30, 8, 0.0505, 0.0069, 0.0115, 0.0298, 0.0505, 1800, 109, 30, 1600, 1400),
    164: (0.5, 12, 8, 0.2066, 0.0000, 0.0000, 0.0000, 0.0918, 2300, 109, 30, 0, 2000),
    165: (1.0, 25, 8, 0.1837, 0.1837, 0.1377, 0.0000, 0.1377, 1500, 109, 30, 0, 750),
    181: (0.2, 30, 8, 0.0459, 0.1010, 0.1653, 0.0000, 0.0000, 2000, 109, 30, 0, 0),
    182: (0.2, 25, 8, 0.0643, 0.1056, 0.1010, 0.0000, 0.0000, 2000, 109, 30, 0, 0),
    183: (0.3, 20, 8, 0.0230, 0.1010, 0.1286, 0.0000, 0.0000, 2000, 109, 30, 0, 0),
    184: (0.4, 25, 8, 0.0230, 0.0689, 0.1928, 0.0000, 0.0000, 2000, 109, 30, 0, 0),
    185: (0.6, 25, 8, 0.0528, 0.1148, 0.2020, 0.0000, 0.0000, 2000, 109, 30, 0, 1600),
    186: (0.3, 25, 8, 0.1102, 0.0551, 0.0551, 0.0000, 0.0000, 2000, 109, 30, 0, 0),
    187: (0.4, 25, 8, 0.0138, 0.0643, 0.3719, 0.0000, 0.0000, 2000, 109, 30, 0, 0),
    188: (0.3, 35, 8, 0.2663, 0.0643, 0.0505, 0.0000, 0.0000, 1800, 109, 30, 0, 0),
    189: (0.6, 35, 8, 0.3053, 0.1515, 0.1905, 0.0000, 0.0000, 1800, 109, 30, 0, 1600),
    201: (1.0, 25, 8, 0.0689, 0.1377, 0.5051, 0.0000, 0.0000, 2000, 109, 30, 0, 0),
    202: (1.0, 25, 8, 0.2066, 0.1951, 0.1837, 0.0000, 0.0000, 2000, 109, 30, 0, 0),
    203: (1.2, 25, 8, 0.2525, 0.1263, 0.1377, 0.0000, 0.0000, 2000, 109, 30, 0, 0),
    204: (2.7, 25, 8, 0.2410, 0.1607, 0.2410, 0.0000, 0.0000, 2000, 109, 30, 0, 0),
}
NO_COMBUSTIBLE = 0  # código de celda sin combustible (agua, urbano, roca, ya quemado)
FT, LB_FT2 = 0.3048, 4.8824  # m por ft; kg/m² por lb/ft²
BTU_FT_S_A_KW_M = 3.46165


def rothermel(modelos, m1, m10, m100, mherb, mlen):
    """Comportamiento sin viento ni pendiente de cada modelo (en el orden de `modelos`), con las humedades del
    combustible muerto de 1, 10 y 100 h y del vivo herbáceo y leñoso, en fracción. Devuelve arrays por modelo:
    r0 (m/min), ir (intensidad de reacción, Btu/ft²/min), tres (tiempo de residencia, min) y los coeficientes
    de viento y pendiente (b, c, f, phis, umax en ft/min) que usa `frente`."""
    t = np.array([TABLA[m] for m in modelos], float).reshape(-1, 13)
    delta, mx_dead, h = t[:, 0], t[:, 1] / 100, t[:, 2] * 1000
    dinamico = (np.asarray(modelos) > 100) & (t[:, 6] > 0)
    # clases: muerto 1 h, 10 h, 100 h, herbáceo muerto (curado), herbáceo vivo, leñoso vivo
    verde = np.clip(mherb / 0.9 - 1 / 3, 0, 1)  # Scott y Burgan: el pasto vivo se cura con la sequía
    w = np.stack(
        [
            t[:, 3],
            t[:, 4],
            t[:, 5],
            np.where(dinamico, t[:, 6] * (1 - verde), 0),
            np.where(dinamico, t[:, 6] * verde, t[:, 6]),
            t[:, 7],
        ],
        1,
    )
    s = np.stack([t[:, 8], t[:, 9], t[:, 10], np.where(dinamico, t[:, 11], 0), t[:, 11], t[:, 12]], 1)
    mf = np.broadcast_to(np.array([m1, m10, m100, m1, mherb, mlen], float), w.shape)
    muerto = np.array([True, True, True, True, False, False])
    hay = s > 0
    a_ij = s * w / 32.0
    a_cat = np.stack([a_ij[:, muerto].sum(1), a_ij[:, ~muerto].sum(1)], 1)
    f_ij = np.where(
        muerto,
        a_ij / np.where(a_cat[:, :1] > 0, a_cat[:, :1], 1),
        a_ij / np.where(a_cat[:, 1:] > 0, a_cat[:, 1:], 1),
    )
    a_t = a_cat.sum(1)
    f_i = a_cat / np.where(a_t > 0, a_t, 1)[:, None]
    # Albini (1976): la carga neta pondera por clases de tamaño de σ, no por clase
    tam = np.select([s >= 1200, s >= 192, s >= 96, s >= 48, s >= 16], [1, 2, 3, 4, 5], 6)
    g_ij = np.zeros_like(f_ij)
    for i in range(6):
        mismo = (tam == tam[:, i : i + 1]) & (muerto == muerto[i])
        g_ij[:, i] = (f_ij * mismo).sum(1)
    por_cat = lambda x: np.stack([(x * f_ij)[:, muerto].sum(1), (x * f_ij)[:, ~muerto].sum(1)], 1)  # noqa: E731
    sigma = (f_i * por_cat(s)).sum(1)
    beta = (w / 32.0).sum(1) / delta
    beta_op = 3.348 * sigma**-0.8189
    # humedad de extinción del vivo (Rothermel 1972, ec. 88, con Albini 1976)
    s_ok = np.where(hay, s, 1)
    e_m, e_v = np.where(hay, np.exp(-138 / s_ok), 0), np.where(hay, np.exp(-500 / s_ok), 0)
    carga_m, carga_v = (w * e_m)[:, muerto].sum(1), (w * e_v)[:, ~muerto].sum(1)
    mf_fino = (w * e_m * mf)[:, muerto].sum(1) / np.where(carga_m > 0, carga_m, 1)
    ambos = (carga_m > 0) & (carga_v > 0)
    mx_vivo = np.where(
        ambos,
        np.maximum(mx_dead, 2.9 * carga_m / np.where(ambos, carga_v, 1) * (1 - mf_fino / mx_dead) - 0.226),
        mx_dead,
    )
    mx = np.stack([mx_dead, mx_dead, mx_dead, np.where(dinamico, mx_dead, 0), mx_vivo, mx_vivo], 1)
    rm = np.minimum(1, por_cat(mf) / np.where(por_cat(mx) > 0, por_cat(mx), 1))
    eta_m = np.where(por_cat(mx) > 0, 1 - 2.59 * rm + 5.11 * rm**2 - 3.52 * rm**3, 0)
    eta_s = np.where(por_cat(np.full_like(s, 0.01)) > 0, 0.174 * 0.01**-0.19, 1)
    wn = np.stack(
        [(g_ij * w * (1 - 0.0555))[:, muerto].sum(1), (g_ij * w * (1 - 0.0555))[:, ~muerto].sum(1)], 1
    )
    a = 133 * sigma**-0.7913
    gmax = sigma**1.5 / (495 + 0.0594 * sigma**1.5)
    gamma = gmax * (beta / beta_op) ** a * np.exp(a * (1 - beta / beta_op))
    ir = gamma * (wn * h[:, None] * eta_m * eta_s).sum(1)
    xi = np.exp((0.792 + 0.681 * np.sqrt(sigma)) * (beta + 0.1)) / (192 + 0.2595 * sigma)
    rho_b = w.sum(1) / delta
    qig = 250 + 1116 * mf
    sumidero = rho_b * (f_i * por_cat(e_m * qig)).sum(1)
    r0 = np.where(sumidero > 0, ir * xi / np.where(sumidero > 0, sumidero, 1), 0)
    e = 0.715 * np.exp(-3.59e-4 * sigma)
    return dict(
        r0=r0 * FT,
        ir=ir,
        tres=384 / sigma,
        b=0.02526 * sigma**0.54,
        c=7.47 * np.exp(-0.133 * sigma**0.55),
        f=(beta / beta_op) ** e,
        phis=5.275 * beta**-0.3,
        umax=0.9 * ir,
    )


def tabla_rothermel(codigos, humedad):
    """`rothermel` indexable por el código de combustible de cada celda: arrays de tamaño max(código)+1, con
    el código 0 (sin combustible) en r0 = 0."""
    modelos = sorted(set(int(c) for c in codigos) - {NO_COMBUSTIBLE})
    p = rothermel(modelos, *humedad)
    out = {k: np.zeros(max(modelos, default=0) + 1) for k in p}
    for k, v in p.items():
        out[k][modelos] = v
    out["c"][0] = out["b"][0] = out["f"][0] = 1.0  # evita divisiones por cero; r0 = 0 ya anula la celda
    return out


def frente(tabla, codigo, u10, dir_desde, pendiente, subida, waf, k=1.0, limite_viento=True):
    """Elipse de propagación de cada celda. Viento y pendiente se combinan en el plano de la ladera, como
    pyretechnics (el viento horizontal se lleva al plano tangente); la geometría es la que derivó el modelo de
    IA consultado.
    `u10` en km/h y `dir_desde` (de dónde sopla) en grados; `pendiente` como tangente; `subida`, acimut cuesta
    arriba en grados; `waf`, factor de ajuste del viento a 6,1 m a media llama; `k`, factor de ajuste de la
    velocidad. Devuelve (r, ecc, bx, by, gx, gy):
      r: velocidad de cabeza sobre el terreno (m/min); ecc: excentricidad de la elipse (Anderson 1983);
      (bx, by) = e·Mᵀd: la dirección de máxima propagación d (plano de la ladera) llevada al plano horizontal;
      (gx, gy): gradiente del terreno (este, norte). M lleva desplazamientos horizontales al plano de la
      ladera.
    La lentitud en una dirección horizontal unitaria h es (√(1+(g·h)²) − b·h) / (r·(1−e)), en min por m
    horizontal: una métrica de Randers, positiva porque bᵀ(I+ggᵀ)⁻¹b = e² < 1."""
    p = {n: v[codigo] for n, v in tabla.items()}
    s = np.broadcast_to(np.asarray(pendiente, float), np.shape(codigo))
    sube = np.radians(subida)
    ux, uy = np.sin(sube), np.cos(sube)  # cuesta arriba
    vx, vy = -uy, ux  # transversal, 90° a la izquierda
    q = np.sqrt(1 + s**2)
    u = u10 * (1000 / 60) / 1.15 * waf  # m/min a media llama (de 10 m a 6,1 m: /1,15)
    hacia = np.radians(dir_desde + 180.0)
    wx, wy = u * np.sin(hacia), u * np.cos(hacia)
    wu, wv = q * (wx * ux + wy * uy), wx * vx + wy * vy  # viento en el plano de la ladera
    ws = np.hypot(wu, wv)
    phiw = p["c"] * (ws / FT) ** p["b"] / p["f"]
    phis = p["phis"] * s**2
    con_viento = ws > 0
    au = np.divide(phiw * wu, ws, out=np.zeros_like(ws), where=con_viento) + phis
    av = np.divide(phiw * wv, ws, out=np.zeros_like(ws), where=con_viento)
    phie = np.hypot(au, av)
    hay = phie > 0
    du = np.divide(au, phie, out=np.ones_like(phie), where=hay)
    dv = np.divide(av, phie, out=np.zeros_like(phie), where=hay)
    ueff = (phie * p["f"] / p["c"]) ** (1 / p["b"])
    if limite_viento:  # Rothermel (1972): el viento efectivo no pasa de 0,9·IR
        tope = ueff > p["umax"]
        ueff = np.where(tope, p["umax"], ueff)
        phie = np.where(tope, p["c"] * p["umax"] ** p["b"] / p["f"], phie)
    r = p["r0"] * (1 + phie) * k
    mph = ueff / 88.0
    lb = np.minimum(8.0, 0.936 * np.exp(0.1147 * mph) + 0.461 * np.exp(-0.0692 * mph) - 0.397)
    e = np.sqrt(np.maximum(lb**2 - 1, 0)) / lb
    return r, e, e * (q * du * ux + dv * vx), e * (q * du * uy + dv * vy), s * ux, s * uy


def intensidad(tabla, codigo, r):
    """Intensidad lineal de Byram (kW/m) y longitud de llama (m, Byram 1959) para una velocidad r (m/min)."""
    ib = tabla["ir"][codigo] * tabla["tres"][codigo] * (r / FT) / 60 * BTU_FT_S_A_KW_M
    return ib, 0.0775 * ib**0.46


def humedad_muerta(temp_c, hr, m0=(0.06, 0.08, 0.10), dt_h=1.0):
    """Humedad del combustible muerto de 1, 10 y 100 h hora a hora: humedad de equilibrio de Simard (1968, la
    de NFDRS) y retardo exponencial con constantes de 1, 10 y 100 h. Arrays horarios de temperatura (°C) y HR
    (%)."""
    tf = np.asarray(temp_c, float) * 9 / 5 + 32
    h = np.asarray(hr, float)
    emc = (
        np.select(
            [h < 10, h < 50],
            [0.03229 + 0.281073 * h - 0.000578 * h * tf, 2.22749 + 0.160107 * h - 0.01478 * tf],
            21.0606 + 0.005565 * h**2 - 0.00035 * h * tf - 0.483199 * h,
        )
        / 100
    )
    out = np.empty((len(h), 3))
    m = np.array(m0, float)
    for i, eq in enumerate(emc):
        m = eq + (m - eq) * np.exp(-dt_h / np.array([1.0, 10.0, 100.0]))
        out[i] = m
    return out


# ---------- propagación por mínimo tiempo de recorrido ----------


def vecinos(n=16):
    """Desplazamientos (fila, columna) primitivos de una vecindad de 8, 16 o 32 celdas (alcance 1, 2 o 3)."""
    alcance = {8: 1, 16: 2, 32: 3}[n]
    return np.array(
        [
            (dy, dx)
            for dy in range(-alcance, alcance + 1)
            for dx in range(-alcance, alcance + 1)
            if (dy, dx) != (0, 0) and math.gcd(dy, dx) == 1 and (n != 8 or max(abs(dy), abs(dx)) == 1)
        ]
    )


def cruce(dy, dx):
    """Celdas que cruza el segmento entre los centros de (0, 0) y (dy, dx), con la fracción del recorrido en
    cada una, y las parejas de celdas a los lados de cada esquina por la que pasa justo (una diagonal entre
    dos barreras no debe colarse). Cálculo exacto con fracciones."""
    cortes = {Fraction(0), Fraction(1)}
    tx = {Fraction(2 * j + 1, 2 * dx) for j in range(min(0, dx), max(0, dx))} if dx else set()
    ty = {Fraction(2 * i + 1, 2 * dy) for i in range(min(0, dy), max(0, dy))} if dy else set()
    celda = lambda t: (math.floor(t * dy + Fraction(1, 2)), math.floor(t * dx + Fraction(1, 2)))  # noqa: E731
    ts = sorted(cortes | tx | ty)
    tramos = [(*celda((a + b) / 2), float(b - a)) for a, b in pairwise(ts)]
    lados = []
    for t in sorted(tx & ty):
        (a0, b0), (a1, b1) = celda(t - Fraction(1, 10**6)), celda(t + Fraction(1, 10**6))
        lados.append(((a1, b0), (a0, b1)))
    return tramos, lados


def _trozo(dy, dx, ny, nx):
    """Rebanadas de origen y destino de las aristas con desplazamiento (dy, dx) que caen dentro de la
    malla."""
    o = (slice(max(0, -dy), ny - max(0, dy)), slice(max(0, -dx), nx - max(0, dx)))
    d = (slice(max(0, dy), ny - max(0, -dy)), slice(max(0, dx), nx - max(0, -dx)))
    return o, d


class Malla:
    """Malla regular (filas hacia el sur) con su relieve y la estructura fija del grafo de `n_vecinos` (8, 16
    o 32): para cada arista, su longitud horizontal y las celdas que cruza."""

    def __init__(self, z, res, n_vecinos=16):
        self.z, self.res, self.n_vecinos = np.asarray(z, float), float(res), n_vecinos
        self.ny, self.nx = self.z.shape
        self.n = self.ny * self.nx
        self._recortes = {}
        gy, gx = np.gradient(self.z, self.res)  # gy hacia el sur (filas)
        self.pendiente = np.hypot(gx, gy)
        self.subida = np.degrees(np.arctan2(gx, -gy)) % 360  # acimut cuesta arriba
        self.vecinos = vecinos(n_vecinos)
        self.k = len(self.vecinos)
        self.alcance = int(np.abs(self.vecinos).max())
        lado = 2 * self.alcance + 1
        self.huella = np.zeros((lado, lado), bool)
        self.huella[tuple((self.vecinos + self.alcance).T)] = True
        self.huella[self.alcance, self.alcance] = True
        largo = self.res * np.hypot(*self.vecinos.T)
        self.h = (
            np.stack([self.vecinos[:, 1], -self.vecinos[:, 0]], 1) * self.res / largo[:, None]
        )  # (este, norte)
        self.largo = largo.astype(np.float32)
        self.cruces = [cruce(int(dy), int(dx)) for dy, dx in self.vecinos]
        idx = np.arange(self.n, dtype=np.int32).reshape(self.ny, self.nx)
        self.col = np.repeat(idx.ravel()[:, None], self.k, 1)  # fuera de la malla: lazo a sí misma
        for v, (dy, dx) in enumerate(self.vecinos):
            o, d = _trozo(dy, dx, self.ny, self.nx)
            self.col.reshape(self.ny, self.nx, -1)[(*o, v)] = idx[d]
        self.col = self.col.ravel()
        # búferes del grafo de cada paso: las aristas de cada celda y, al final, las del nodo raíz
        self.datos_g = np.empty(self.n * (self.k + 1))
        self.cols_g = np.empty(self.n * (self.k + 1), np.int32)
        self.cols_g[: self.col.size] = self.col
        self.indptr_g = np.append(np.arange(0, self.col.size + 1, self.k, dtype=np.int32), 0)

    def recorte(self, f0, f1, c0, c1):
        """Submalla de las filas f0:f1 y columnas c0:c1 (se guarda para reutilizarla en los pasos
        siguientes)."""
        clave = (f0, f1, c0, c1)
        if clave in self._recortes:
            self._recortes[clave] = self._recortes.pop(clave)  # la más reciente al final
        else:
            self._recortes[clave] = Malla(self.z[f0:f1, c0:c1], self.res, self.n_vecinos)
            while len(self._recortes) > 4:  # cada submalla ocupa decenas de MB: solo las últimas ventanas
                self._recortes.pop(next(iter(self._recortes)))
        return self._recortes[clave]

    def pesos(self, elipse, barrera, quemado, devolver_tramos=False):
        """Tiempo (min) de cada arista: su longitud horizontal × la lentitud media en su dirección a lo largo
        de las celdas que cruza (cada una con su elipse, en la fracción del recorrido que le toca). Infinito
        hacia celdas sin combustible, de `barrera` (p. ej. quemadas antes de empezar) o ya `quemado` en esta
        simulación, y también si la arista cruza una barrera o pasa por la esquina entre dos: así una barrera
        de una celda (un río, un cortafuegos) no se salta. Lo quemado en la simulación no es barrera: el fuego
        pasa por encima. `elipse` = (r, ecc, bx, by, gx, gy) de `frente`."""
        r, ecc, bx, by, gx, gy = (np.asarray(x, np.float32) for x in elipse)
        w = np.full((self.ny, self.nx, self.k), np.inf, np.float32)
        con_r = r > 0
        inv = np.where(con_r, 1 / np.where(con_r, r * (1 - ecc), 1), np.inf).astype(np.float32)
        inv_pasa = np.where(barrera, np.float32(np.inf), inv)
        inv_entra = np.where(quemado, np.float32(np.inf), inv_pasa)
        segmentos = []
        for v, (dy, dx) in enumerate(self.vecinos):
            hx, hy = np.float32(self.h[v, 0]), np.float32(self.h[v, 1])
            fac = np.sqrt(1 + (gx * hx + gy * hy) ** 2) - (
                bx * hx + by * hy
            )  # lentitud × r(1−e) en la dirección h
            pasa, entra = fac * inv_pasa, fac * inv_entra
            o, d = _trozo(dy, dx, self.ny, self.nx)
            en = lambda a, oy, ox, o=o: a[o[0].start + oy : o[0].stop + oy, o[1].start + ox : o[1].stop + ox]  # noqa: E731
            tramos, lados = self.cruces[v]
            total = np.zeros(entra[d].shape, np.float32)
            tiempos = []
            for oy, ox, frac in tramos:
                if (oy, ox) == (0, 0):  # una semilla sin combustible (fuego sobre un camino) usa el destino
                    lentitud = np.where(con_r[o], fac[o] * inv[o], entra[d])
                elif (oy, ox) == (dy, dx):
                    lentitud = entra[d]
                else:
                    lentitud = en(pasa, oy, ox)
                total += np.float32(frac) * lentitud
                if devolver_tramos:
                    tiempos.append((frac, self.largo[v] * np.float32(frac) * lentitud))
            for (ay, ax), (cy, cx) in lados:
                total = np.where(np.isfinite(en(pasa, ay, ax)) | np.isfinite(en(pasa, cy, cx)), total, np.inf)
            w[(*o, v)] = self.largo[v] * total
            segmentos.append(tiempos)
        return (w.ravel(), segmentos) if devolver_tramos else w.ravel()

    def resto_aristas(self, progreso, segmentos):
        """Integra solo la parte de cada celda que falta desde la posición física guardada en la arista."""
        restante = np.full(progreso.shape, np.inf, np.float32)
        for v, (dy, dx) in enumerate(self.vecinos):
            origen, _ = _trozo(dy, dx, self.ny, self.nx)
            posicion = progreso[(*origen, v)]
            limite, tiempo = 0.0, np.zeros(posicion.shape, np.float32)
            for fraccion, duracion in segmentos[v]:
                limite += fraccion
                falta = np.clip((limite - posicion) / fraccion, 0, 1)
                tiempo += np.multiply(falta, duracion, out=np.zeros_like(duracion), where=falta > 0)
            restante[(*origen, v)] = tiempo
        return restante

    def avanzar_aristas(self, progreso, segmentos, duracion_paso, habilitadas):
        """Consume el tiempo disponible celda a celda; progreso mide distancia, no fracción del tiempo
        total."""
        for v, (dy, dx) in enumerate(self.vecinos):
            origen, _ = _trozo(dy, dx, self.ny, self.nx)
            posicion = progreso[(*origen, v)]
            tiempo = np.where(habilitadas[(*origen, v)], duracion_paso[origen], 0).astype(np.float32)
            limite = 0.0
            for fraccion, duracion in segmentos[v]:
                limite += fraccion
                falta = np.clip((limite - posicion) / fraccion, 0, 1)
                valida = np.isfinite(duracion) & (duracion > 0)
                duracion_segura = np.where(valida, duracion, 1)
                consumido = np.where(valida, np.minimum(tiempo, falta * duracion_segura), 0)
                posicion += consumido / duracion_segura * fraccion
                tiempo -= consumido
            np.minimum(posicion, 1, out=posicion)


def propagar(malla, llegada, cerrado, t_fin, campos, pasos, bloque=16):
    """Tiempos de llegada (min) desde `llegada` (finita en las semillas; inf en el resto) hasta `t_fin`.
    `pasos` son los instantes (min) en que cambian las condiciones; `campos(t)` da la elipse de `frente` en
    cada celda para el paso que empieza en t. Las celdas ya quemadas quedan fijas y no vuelven a arder.
    Cada paso es un Dijkstra con las condiciones del paso desde un nodo raíz unido a las celdas libres vecinas
    del fuego, con su llegada candidata: lo que falta de cada arista que sale de una celda quemada, al ritmo
    nuevo. Para eso se guarda la fracción ya recorrida de esas aristas (`progreso`): un fuego lento que no
    cruza una celda en un paso sigue donde iba, y el cambio de viento solo afecta al tramo que queda (lo
    comprueba la prueba del corredor, propuesta por el modelo de IA consultado).
    Cada paso solo calcula la ventana que el fuego puede alcanzar en él: el borde más lo que recorre a la
    velocidad máxima de la malla durante el paso, redondeada a bloques de `bloque` celdas para reutilizar las
    submallas."""
    a = np.asarray(llegada, float).copy()
    if not np.isfinite(a).any():
        return a  # sin semillas no existe una hora inicial para consultar el viento
    cerrado = np.asarray(cerrado, bool)
    progreso = np.zeros((malla.ny, malla.nx, malla.k), np.float32)
    cortes = sorted({t for t in pasos if np.nanmin(a) < t < t_fin} | {t_fin})
    t_ini = float(np.nanmin(a))
    for t_sig in cortes:
        quemado = np.isfinite(a)
        elipse = campos(t_ini)
        r = elipse[0]
        libre = (r > 0) & ~cerrado & ~quemado
        borde = quemado & ndi.binary_dilation(libre, malla.huella)
        if not borde.any() or not libre.any():
            t_ini = t_sig
            continue  # las condiciones de una hora posterior pueden permitir el avance
        margen = int(np.ceil(r[libre].max() * (t_sig - t_ini) / malla.res)) + malla.alcance + 1
        f, c = np.flatnonzero(borde.any(1)), np.flatnonzero(borde.any(0))
        f0, c0 = max(0, (f[0] - margen) // bloque * bloque), max(0, (c[0] - margen) // bloque * bloque)
        f1 = min(malla.ny, -(-(f[-1] + 1 + margen) // bloque) * bloque)
        c1 = min(malla.nx, -(-(c[-1] + 1 + margen) // bloque) * bloque)
        v = (slice(f0, f1), slice(c0, c1))
        sub = malla.recorte(f0, f1, c0, c1)
        pesos, segmentos = sub.pesos([x[v] for x in elipse], cerrado[v], quemado[v], devolver_tramos=True)
        w = pesos.reshape(sub.ny, sub.nx, sub.k)
        av, prog = a[v], progreso[v]
        # llegada candidata a cada celda libre: lo que falta de cada arista que sale de una celda quemada
        finita = np.isfinite(w)
        resto = np.where(quemado[v][..., None] & finita, sub.resto_aristas(prog, segmentos), np.inf)
        cand = np.maximum(av, t_ini)[..., None] + resto
        llega = np.full((sub.ny, sub.nx), np.inf)
        for k, (dy, dx) in enumerate(sub.vecinos):
            o, d = _trozo(dy, dx, sub.ny, sub.nx)
            llega[d] = np.minimum(llega[d], cand[(*o, k)])
        destino = np.flatnonzero(np.isfinite(llega).ravel())
        m = sub.col.size
        sub.datos_g[:m] = w.ravel()
        sub.datos_g[m : m + destino.size] = llega.ravel()[destino] - t_ini
        sub.cols_g[m : m + destino.size] = destino
        sub.indptr_g[-1] = m + destino.size
        g = csr_matrix(
            (sub.datos_g[: m + destino.size], sub.cols_g[: m + destino.size], sub.indptr_g),
            shape=(sub.n + 1, sub.n + 1),
        )
        d = (
            dijkstra(g, directed=True, indices=sub.n, limit=t_sig - t_ini)[:-1].reshape(sub.ny, sub.nx)
            + t_ini
        )
        nuevo = ~np.isfinite(av) & (d <= t_sig)
        av[nuevo] = d[nuevo]
        # lo recorrido en este paso por las aristas que salen de lo quemado (desde que ardió su origen)
        recorrido = np.where(np.isfinite(av), np.maximum(t_sig - np.maximum(av, t_ini), 0), 0)
        sub.avanzar_aristas(prog, segmentos, recorrido, finita)
        t_ini = t_sig
    return a
