# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10", "scikit-image", "shapely>=2", "pyproj"]
# ///
"""R02: ¿se movieron los frentes entre las dos pasadas del 26 jul (S2B 11:10 y S2A 11:20 UTC) y a qué velocidad?

Uso (desde la raíz del repo, con data/external/ regenerado):
    uv run research/prototipos/r2-velocidad/velocidad.py          # experimento completo, ~1 min
    uv run --with pytest --with-requirements research/prototipos/r2-velocidad/velocidad.py \\
        pytest research/prototipos/r2-velocidad                    # pruebas sintéticas

Método, en la malla común de 20 m (las dos escenas comparten rejilla, R07):
  1. Δt por tesela con SENSING_TIME (metadatos.json, que copia el del gránulo).
  2. Corregistro: correlación de fase en ventanas de 128 px lejos del fuego; mediana del desfase.
  3. Fuego activo en cada pasada con la regla del benchmark (R01, research/prototipos/r1-render).
  4. Puntos del frente: borde de la máscara de t1, con la normal exterior de su distancia con signo suavizada.
     Se clasifican por lo que hay 3-5 px fuera: vegetación (borde de ataque), agua (no puede avanzar) o quemado.
  5. Perfiles de B12 a lo largo de la normal en t1 y t2; el borde es el cruce de un umbral T, interpolado.
     Desplazamiento = borde(t2) - borde(t1), en px; velocidad = 20 m · px / Δt.
"""

import json
import math
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import rasterio
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "r1-render"))
from diagnostico import regla_fuego_con_saturados  # noqa: E402

ESCENAS = Path("data/external/sentinel2/sierra-oeste-2026")
EMS = Path("data/external/ems-emsr900")
T1, T2 = "2026-07-26_S2B", "2026-07-26_S2A"
PX_M = 20.0
S = np.arange(-6, 15.001, 0.25)  # posiciones del perfil a lo largo de la normal (px; >0 hacia fuera)
UMBRALES = (0.25, 0.35, 0.5, 0.75, 1.0)  # B12 (reflectancia) que marca el borde
T_PRINCIPAL = 0.5  # el que menos depende de que el fuego brille algo menos en una pasada (ver README)


# ---------- datos ----------

def leer(escena, png=False):
    """Reflectancia de una escena: bandas.tif (B02…B12) o, con png=True, la de la SWIR de 8 bits que exporta por defecto
    Copernicus Browser (HighlightCompressVisualizer(0, 0.4), R01), simulada con el render de R01 e invertida.
    No vale el swir.png de la escena: es lineal ×2,5, satura en ρ = 0,4 y ahí la regla de fuego de R01 marca suelo."""
    with rasterio.open(ESCENAS / escena / "bandas.tif") as s:
        d = {n: s.read(i).astype(np.float32) / 10000 for i, n in enumerate(s.descriptions, 1) if n != "SCL"}
    if png:
        import render
        v8 = render.a_8bit(render.hcv(np.dstack([d["B12"], d["B8A"], d["B04"]])))
        refl, _ = render.inv_hcv(v8)
        return {"B12": refl[..., 0].astype(np.float32), "B8A": refl[..., 1].astype(np.float32),
                "B04": refl[..., 2].astype(np.float32), "b12_saturado": v8[..., 0] == 255, "valido": v8.any(axis=-1)}
    d["b12_saturado"] = np.zeros(d["B12"].shape, bool)
    d["valido"] = d["B12"] > 0
    return d


def tiempos():
    """Δt (s) entre las dos pasadas para cada tesela que comparten. Las horas son SENSING_TIME del gránulo."""
    hora = {}
    for e in (T1, T2):
        for p in json.loads((ESCENAS / e / "metadatos.json").read_text())["productos"]:
            hora[(e, p["tesela"])] = datetime.fromisoformat(p["hora_utc"])
    return {t: (hora[(T2, t)] - hora[(T1, t)]).total_seconds() for (e, t) in hora if e == T1 and (T2, t) in hora}


def fuego(d):
    return regla_fuego_con_saturados(d["B12"], d["B8A"], d["b12_saturado"]) & d["valido"]


def nbr(d):
    return (d["B8A"] - d["B12"]) / np.maximum(d["B8A"] + d["B12"], 1e-6)


def agua(d):
    return (d["B8A"] < 0.05) & (d["B12"] < 0.05) & d["valido"]


# ---------- corregistro ----------

def corregistro(ref, mov, evitar, lado=128, paso=None):
    """Desfase (dy, dx) en px de los elementos de `mov` respecto a `ref`: mediana de la correlación de fase en ventanas
    de `lado` px, cada `paso` px (por defecto lado/2), sin píxeles de `evitar`. Devuelve también la MAD de cada
    componente y el número de ventanas."""
    from skimage.registration import phase_cross_correlation
    hann = np.outer(np.hanning(lado), np.hanning(lado)).astype(np.float32)  # sin ventana, el subpíxel se sesga hacia 0
    paso = paso or lado // 2
    v = []
    for r in range(0, ref.shape[0] - lado + 1, paso):
        for c in range(0, ref.shape[1] - lado + 1, paso):
            w = (slice(r, r + lado), slice(c, c + lado))
            if evitar[w].any() or ref[w].std() < 1e-3:
                continue
            a, b = (ref[w] - ref[w].mean()) * hann, (mov[w] - mov[w].mean()) * hann
            (sy, sx), _, _ = phase_cross_correlation(a, b, upsample_factor=50, normalization=None)
            if abs(sy) < 2 and abs(sx) < 2:
                v.append((-sy, -sx))  # skimage da lo que hay que mover `mov`; el desfase es lo contrario
    if not v:
        raise ValueError("No hay ventanas válidas para medir el corregistro")
    v = np.array(v).reshape(-1, 2)
    med = np.median(v, axis=0)
    return dict(dy=float(med[0]), dx=float(med[1]), mad_y=float(np.median(np.abs(v[:, 0] - med[0]))),
                mad_x=float(np.median(np.abs(v[:, 1] - med[1]))), ventanas=len(v))


# ---------- frente y perfiles ----------

def normales(mascara, sigma=2.0):
    """Normal exterior unitaria (nr, nc) de una máscara: gradiente de su distancia con signo suavizada."""
    mascara = np.asarray(mascara, dtype=bool)
    phi = ndi.distance_transform_edt(~mascara) - ndi.distance_transform_edt(mascara)
    gr, gc = np.gradient(ndi.gaussian_filter(phi, sigma))
    n = np.maximum(np.hypot(gr, gc), 1e-9)
    return gr / n, gc / n


def muestrear(img, P, nr, nc, ds=0.0, desfase=(0.0, 0.0), orden=1):
    """Valores de img en P + (S + ds)·n (+ desfase), por interpolación. P: (n, 2) filas/columnas; ds: escalar o (n,)."""
    s = S[None] + np.asarray(ds, float).reshape(-1, 1)
    rr = P[:, :1] + s * nr[:, None] + desfase[0]
    cc = P[:, 1:] + s * nc[:, None] + desfase[1]
    return ndi.map_coordinates(img, [rr, cc], order=orden, mode="nearest")


def borde(v, s0, T):
    """Posición (px, interpolada) del cruce exterior de T conectado con s0: si v(s0) >= T se avanza hacia fuera hasta
    caer por debajo; si no, se busca hacia dentro el primer valor >= T. nan si no hay cruce en el perfil."""
    i = int(np.clip(np.searchsorted(S, s0), 0, len(S) - 1))
    if v[i] >= T:
        while i + 1 < len(S) and v[i + 1] >= T:
            i += 1
        return np.nan if i + 1 >= len(S) else S[i] + (v[i] - T) / (v[i] - v[i + 1]) * (S[i + 1] - S[i])
    while i - 1 >= 0 and v[i - 1] < T:
        i -= 1
    return np.nan if i - 1 < 0 else S[i - 1] + (v[i - 1] - T) / (v[i - 1] - v[i]) * (S[i] - S[i - 1])


def borde_siguiente(v, s0, T, hasta):
    """Cruce exterior de la primera franja con v >= T que aparece recorriendo el perfil hacia fuera desde s0 (o de la
    que contiene s0). nan si no empieza ninguna antes de `hasta` o si la franja llega al final del perfil."""
    i = int(np.clip(np.searchsorted(S, s0), 0, len(S) - 1))
    while v[i] < T:
        i += 1
        if i >= len(S) or S[i] > hasta:
            return np.nan
    while i + 1 < len(S) and v[i + 1] >= T:
        i += 1
    return np.nan if i + 1 >= len(S) else S[i] + (v[i] - T) / (v[i] - v[i + 1]) * (S[i + 1] - S[i])


def desplazamientos(v1, v2, T, max_s1=3.0, atras=4.0, delante=12.0):
    """Desplazamiento (px) del borde entre los perfiles de t1 y t2 de cada punto.
    t1: la franja más cercana al píxel de borde (s = 0); se descarta si su cruce cae a más de max_s1 px.
    t2: la primera franja que aparece recorriendo hacia fuera desde `atras` px por detrás del borde de t1, aunque la
    de t1 ya se haya apagado: así no se pierde una cabeza rápida con la llama más estrecha que su avance.
    nan si falta alguno de los dos bordes (p. ej., el fuego se apagó o avanzó más de `delante` px)."""
    d = np.full(len(v1), np.nan)
    for k in range(len(v1)):
        s1 = borde(v1[k], 0.0, T)
        if np.isnan(s1) or abs(s1) > max_s1:
            continue
        avance = borde_siguiente(v2[k], s1 - atras, T, s1 + delante) - s1
        if -atras <= avance <= delante:
            d[k] = avance
    return d


def puntos_frente(F1, d1, valido):
    """Puntos del borde de la máscara de fuego de t1 con su normal exterior y lo que hay fuera (a 3-5 px):
    'vegetacion' (borde de ataque), 'agua' (no puede avanzar), 'quemado' (borde de cola o interior) u 'otro'."""
    P = np.argwhere(F1 & ~ndi.binary_erosion(F1, ndi.generate_binary_structure(2, 1)))
    nr, nc = (x[P[:, 0], P[:, 1]] for x in normales(F1))
    fuera = lambda img: muestrear(img.astype(np.float32), P, nr, nc, ds=0.0)[:, (S >= 3) & (S <= 5)]  # noqa: E731
    n_fuera = np.median(fuera(nbr(d1)), axis=1)
    agua_fuera = fuera(agua(d1)).mean(axis=1) >= 0.5
    dentro = fuera(valido).min(axis=1) >= 1  # el perfil exterior cae entero en la zona común
    clase = np.where(agua_fuera, "agua", np.where(n_fuera > 0.05, "vegetacion", np.where(n_fuera < -0.05, "quemado", "otro")))
    return P[dentro], nr[dentro], nc[dentro], clase[dentro]


def tramos(P, forma, radio=2):
    """Etiqueta de tramo de cada punto: componentes de los puntos dilatados `radio` px (para remuestrear por bloques)."""
    m = np.zeros(forma, bool)
    m[P[:, 0], P[:, 1]] = True
    lab, _ = ndi.label(ndi.binary_dilation(m, iterations=radio), np.ones((3, 3), bool))
    return lab[P[:, 0], P[:, 1]]


def ajuste(d, az, grupos, n_boot=300, semilla=0):
    """Ajuste robusto (Huber) d = d0 + e·sin(az) + n·cos(az): d0 es el avance medio y (e, n) la parte que depende de
    la orientación (un desfase rígido, p. ej. paralaje de las llamas). IC 95 % remuestreando tramos enteros."""
    A = np.column_stack([np.ones_like(az), np.sin(az), np.cos(az)])

    def irls(A, y):
        w = np.ones_like(y)
        for _ in range(30):
            coef = np.linalg.lstsq(A * w[:, None], y * w, rcond=None)[0]
            r = y - A @ coef
            esc = 1.4826 * np.median(np.abs(r)) + 1e-9
            w = np.sqrt(np.minimum(1, 1.345 * esc / np.maximum(np.abs(r), 1e-9)))
        return coef, r

    coef, r = irls(A, d)
    rng = np.random.default_rng(semilla)
    ids = np.unique(grupos)
    idx_por_grupo = {g: np.flatnonzero(grupos == g) for g in ids}
    boot = np.array([irls(A[i], d[i])[0] for i in
                     (np.concatenate([idx_por_grupo[g] for g in rng.choice(ids, ids.size)]) for _ in range(n_boot))])
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    return {k: dict(valor=float(coef[j]), ic95=[float(lo[j]), float(hi[j])]) for j, k in enumerate(("d0", "este", "norte"))} | \
        dict(mad_residuo=float(np.median(np.abs(r))), n=int(d.size), tramos=int(ids.size))


def mediana_ic(x, grupos, n_boot=500, semilla=0):
    """Mediana e IC 95 % remuestreando tramos enteros."""
    rng = np.random.default_rng(semilla)
    ids = np.unique(grupos)
    por = {g: x[grupos == g] for g in ids}
    boot = [np.median(np.concatenate([por[g] for g in rng.choice(ids, ids.size)])) for _ in range(n_boot)]
    return float(np.median(x)), [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))]


# ---------- controles ----------

def control_cicatriz(d1, d2, lejos, desfase, T=0.0, paso=4):
    """Bordes de cicatrices ya quemadas y lejos del fuego (no se mueven en 10 min): desplazamiento del cruce de NBR = T.
    Mide lo que aportan corregistro, ángulo de vista y ruido en un borde que no es fuego. Uno de cada `paso` puntos."""
    q1 = ndi.binary_opening(nbr(d1) < -0.1, iterations=1) & d1["valido"]
    lab, n = ndi.label(q1)
    q1 = np.isin(lab, 1 + np.flatnonzero(ndi.sum(q1, lab, range(1, n + 1)) >= 50))
    P = np.argwhere(q1 & ~ndi.binary_erosion(q1, ndi.generate_binary_structure(2, 1)) & lejos)[::paso]
    nr, nc = (x[P[:, 0], P[:, 1]] for x in normales(q1))
    dentro = muestrear(lejos.astype(np.float32), P, nr, nc).min(axis=1) >= 1  # todo el perfil lejos del fuego y válido
    P, nr, nc = P[dentro], nr[dentro], nc[dentro]
    v1 = muestrear(-nbr(d1), P, nr, nc)  # dentro (quemado) alto, como el B12 del fuego
    v2 = muestrear(-nbr(d2), P, nr, nc, desfase=desfase)
    d = desplazamientos(v1, v2, -T)
    ok = ~np.isnan(d)
    return d[ok], P[ok]


# ---------- objetos que aparecen o desaparecen ----------

def objetos_aislados(X, Y, nbr1, perimetro, separacion=3):
    """Grupos de X sin ningún píxel a <= `separacion` px de Y: posición, tamaño, distancia mínima a Y (m), NBR mediano
    en t1 (> 0,05: había vegetación sin quemar) y si caen dentro del `perimetro` de t1 (isla sin quemar) o fuera."""
    X, Y = np.asarray(X, dtype=bool), np.asarray(Y, dtype=bool)
    lab, n = ndi.label(X, np.ones((3, 3), bool))
    dist = ndi.distance_transform_edt(~Y) if Y.any() else np.full(Y.shape, np.inf)
    cerca = dist <= separacion
    out = []
    for k, sl in enumerate(ndi.find_objects(lab), 1):
        m = lab[sl] == k
        if (m & cerca[sl]).any():
            continue
        r, c = np.argwhere(m).mean(axis=0) + (sl[0].start, sl[1].start)
        out.append(dict(fila=int(r), col=int(c), px=int(m.sum()), dist_m=float(dist[sl][m].min() * PX_M),
                        nbr_t1=float(np.median(nbr1[sl][m])), dentro_perimetro=bool(perimetro[sl][m].any())))
    return out


# ---------- evolución diaria de EMS ----------

def crecimiento_ems(productos=("AOI03_DEL_M0", "AOI03_DEL_M1", "AOI03_DEL_M2", "AOI03_DEL_M3", "AOI03_DEL_M4")):
    """Avance entre delineaciones consecutivas de EMS: área nueva y distancia de lo nuevo a lo anterior (máx, p95).
    Las horas son las de la imagen de cada producto (tabla source del producto)."""
    import shapely
    from pyproj import Transformer
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    fwd = Transformer.from_crs("OGC:CRS84", "EPSG:32630", always_xy=True)
    capas = []
    for p in productos:
        f = next((EMS / p).glob("*_observedEventA_v1.json"))
        g = [shapely.geometry.shape(x["geometry"]) for x in json.loads(f.read_text())["features"]]
        capas.append(shapely.transform(shapely.union_all(g), lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1]))))
    x0, y0, x1, y1 = shapely.union_all(capas).bounds
    T = from_origin(math.floor(x0) - 100, math.ceil(y1) + 100, PX_M, PX_M)
    forma = (int((y1 - y0) / PX_M) + 10, int((x1 - x0) / PX_M) + 10)
    masks = [rasterize([g], forma, transform=T, dtype="uint8").astype(bool) for g in capas]
    horas_por_producto = dict(zip((f"AOI03_DEL_M{i}" for i in range(len(HORAS_EMS))), HORAS_EMS))
    horas = [datetime.fromisoformat(horas_por_producto[p]) for p in productos]
    out = []
    for i in range(len(productos) - 1):
        nuevo = masks[i + 1] & ~masks[i]
        dist = ndi.distance_transform_edt(~masks[i])[nuevo] * PX_M
        h = (horas[i + 1] - horas[i]).total_seconds() / 3600
        out.append(dict(de=productos[i], a=productos[i + 1], horas=round(h, 2), ha_nuevas=float(nuevo.sum() * PX_M**2 / 1e4),
                        dist_max_m=float(dist.max()), dist_p95_m=float(np.percentile(dist, 95)),
                        m_min_max=float(dist.max() / (h * 60)), m_min_p95=float(np.percentile(dist, 95) / (h * 60))))
    return out


# Hora UTC de la imagen de cada producto de AOI03 (tabla `source` de EMS). Las de Sentinel-2 son las de la pasada real
# (metadatos de la escena), no el inicio del datatake que da EMS: 24 jul S2C 11:20, 26 jul S2B 11:10.
HORAS_EMS = ("2026-07-24T11:20:09+00:00", "2026-07-25T10:28:00+00:00", "2026-07-26T11:10:11+00:00",
             "2026-07-27T11:32:00+00:00", "2026-07-28T10:54:00+00:00")


# ---------- experimento ----------

def analizar(d1, d2, dt_s, desfase, umbrales=UMBRALES):
    """Desplazamiento del frente de t1 a t2 para cada umbral y clase de borde."""
    valido = d1["valido"] & d2["valido"]  # zona común: la pasada de S2B solo cubre el 44 % este
    F1, F2 = fuego(d1) & valido, fuego(d2) & valido
    P, nr, nc, clase = puntos_frente(F1, d1, valido)
    az = np.arctan2(nc, -nr)  # 0 = norte, π/2 = este (las filas crecen hacia el sur)
    v1 = muestrear(d1["B12"], P, nr, nc)
    v2 = muestrear(d2["B12"], P, nr, nc, desfase=desfase)
    grupos = tramos(P, F1.shape)
    res = dict(px_fuego_t1=int(F1.sum()), px_fuego_t2=int(F2.sum()), px_ambos=int((F1 & F2).sum()),
               puntos={c: int((clase == c).sum()) for c in ("vegetacion", "agua", "quemado", "otro")}, umbrales={})
    a_m_min = PX_M / (dt_s / 60)
    for T in umbrales:
        d = desplazamientos(v1, v2, T)
        r = {}
        for c in ("vegetacion", "agua"):
            ok = (clase == c) & ~np.isnan(d)
            if ok.sum() < 10:
                continue
            x, g = d[ok], grupos[ok]
            med, ic = mediana_ic(x, g)
            r[c] = dict(n=int(ok.sum()), mediana_px=med, ic95_px=ic, p10_px=float(np.percentile(x, 10)),
                        p90_px=float(np.percentile(x, 90)), frac_mayor_1px=float(np.mean(x > 1)),
                        frac_menor_m1px=float(np.mean(x < -1)), mediana_m_min=med * a_m_min,
                        p90_m_min=float(np.percentile(x, 90)) * a_m_min)
            if c == "vegetacion":
                r[c]["ajuste"] = ajuste(x, az[ok], g)
                r[c]["tramos"] = tabla_tramos(x, g, P[ok], az[ok], a_m_min)
        res["umbrales"][str(T)] = r
    return res, dict(P=P, nr=nr, nc=nc, clase=clase, F1=F1, F2=F2, grupos=grupos, v1=v1, v2=v2)


def tabla_tramos(x, g, P, az, a_m_min, minimo=15):
    """Mediana por tramo, con IC 95 % remuestreando celdas de 5×5 px (los puntos vecinos no son independientes)."""
    filas = []
    celda = (P[:, 0] // 5) * 100_000 + P[:, 1] // 5
    for k in np.unique(g):
        s = g == k
        if s.sum() < minimo:
            continue
        med, ic = mediana_ic(x[s], celda[s])
        filas.append(dict(fila=int(P[s, 0].mean()), col=int(P[s, 1].mean()), n=int(s.sum()),
                          az_normal=float(np.degrees(np.arctan2(np.sin(az[s]).mean(), np.cos(az[s]).mean())) % 360),
                          mediana_px=med, ic95_px=ic, max_px=float(x[s].max()), mediana_m_min=med * a_m_min,
                          ic95_m_min=[ic[0] * a_m_min, ic[1] * a_m_min]))
    return sorted(filas, key=lambda f: -f["n"])


def main():
    dts = tiempos()
    print("Δt por tesela (s):", {k: round(v, 2) for k, v in dts.items()})
    dt = dts["MGRS-30TUK"]  # los frentes de la zona común caen en la tesela TUK
    d1, d2 = leer(T1), leer(T2)
    F1, F2 = fuego(d1), fuego(d2)
    valido = d1["valido"] & d2["valido"]
    co = corregistro(d1["B8A"], d2["B8A"], ndi.binary_dilation(F1 | F2, iterations=10) | ~valido)
    print(f"Corregistro (S2A respecto a S2B, B8A): dy {co['dy']:+.3f} dx {co['dx']:+.3f} px "
          f"(MAD {co['mad_y']:.3f}/{co['mad_x']:.3f}, {co['ventanas']} ventanas) = {PX_M * math.hypot(co['dy'], co['dx']):.1f} m")
    desfase = (co["dy"], co["dx"])
    res, aux = analizar(d1, d2, dt, desfase)
    print(f"Fuego: t1 {res['px_fuego_t1']} px, t2 {res['px_fuego_t2']} px, ambos {res['px_ambos']}; puntos de borde {res['puntos']}")
    a_m_min = PX_M / (dt / 60)
    for T, r in res["umbrales"].items():
        for c, x in r.items():
            aj = x.get("ajuste")
            extra = (f" | ajuste d0 {aj['d0']['valor']:+.2f} [{aj['d0']['ic95'][0]:+.2f},{aj['d0']['ic95'][1]:+.2f}] "
                     f"este {aj['este']['valor']:+.2f} [{aj['este']['ic95'][0]:+.2f},{aj['este']['ic95'][1]:+.2f}] "
                     f"norte {aj['norte']['valor']:+.2f} [{aj['norte']['ic95'][0]:+.2f},{aj['norte']['ic95'][1]:+.2f}]") if aj else ""
            print(f"T={T:5} {c:10s} n={x['n']:4d} mediana {x['mediana_px']:+.2f} px [{x['ic95_px'][0]:+.2f},{x['ic95_px'][1]:+.2f}] "
                  f"p10 {x['p10_px']:+.2f} p90 {x['p90_px']:+.2f} >1px {x['frac_mayor_1px']:.0%} <-1px {x['frac_menor_m1px']:.0%}"
                  f" -> {x['mediana_m_min']:+.2f} m/min{extra}")
    print(f"Tramos del borde de ataque (T={T_PRINCIPAL}):")
    for f in res["umbrales"][str(T_PRINCIPAL)]["vegetacion"]["tramos"]:
        print(f"   ({f['fila']},{f['col']}) n={f['n']:3d} mira a {f['az_normal']:3.0f}°: {f['mediana_px']:+.2f} px "
              f"[{f['ic95_px'][0]:+.2f},{f['ic95_px'][1]:+.2f}] máx {f['max_px']:+.2f} -> {f['mediana_m_min']:+.2f} m/min")
    lejos = ~ndi.binary_dilation(F1 | F2, iterations=10) & valido
    cic, _ = control_cicatriz(d1, d2, lejos, desfase)
    res["control_cicatriz"] = dict(n=int(cic.size), mediana_px=float(np.median(cic)), p10_px=float(np.percentile(cic, 10)),
                                   p90_px=float(np.percentile(cic, 90)), mad_px=float(np.median(np.abs(cic - np.median(cic)))))
    print("Control, bordes de cicatriz lejos del fuego (NBR=0):", {k: round(v, 3) for k, v in res["control_cicatriz"].items()})
    n1 = nbr(d1)
    # perímetro de t1: lo quemado o ardiendo, cerrado y con los huecos (islas sin quemar) rellenos
    perimetro = ndi.binary_fill_holes(ndi.binary_closing((n1 < -0.1) | F1, iterations=3)) & valido
    nuevos = objetos_aislados(F2 & valido, F1 & valido, n1, perimetro)
    apagados = objetos_aislados(F1 & valido, F2 & valido, n1, perimetro)
    res["objetos_nuevos_t2"], res["objetos_apagados_t2"] = nuevos, apagados
    print(f"Grupos de fuego que aparecen en t2 sin fuego en t1 a <= 60 m: {len(nuevos)}; que desaparecen: {len(apagados)}")
    for o in nuevos:
        print(f"   nuevo ({o['fila']},{o['col']}) {o['px']} px a {o['dist_m']:.0f} m; NBR en t1 {o['nbr_t1']:+.2f}; "
              f"{'dentro' if o['dentro_perimetro'] else 'fuera'} del perímetro de t1")
    # Las dos pasadas como SWIR de 8 bits por defecto de Copernicus Browser (hcv: B12 recuperable hasta ρ ≈ 0,79)
    p1, p2 = leer(T1, png=True), leer(T2, png=True)
    res_png, _ = analizar(p1, p2, dt, desfase, umbrales=(0.25, 0.35, 0.5))
    res["png"] = res_png
    for T, r in res_png["umbrales"].items():
        x = r["vegetacion"]
        print(f"PNG T={T}: n={x['n']} mediana {x['mediana_px']:+.2f} px [{x['ic95_px'][0]:+.2f},{x['ic95_px'][1]:+.2f}] "
              f"p90 {x['p90_px']:+.2f} -> {x['mediana_m_min']:+.2f} m/min")
    ems = crecimiento_ems()
    res["ems"] = ems
    for e in ems:
        print(f"EMS {e['de'][-2:]}→{e['a'][-2:]} ({e['horas']} h): +{e['ha_nuevas']:.0f} ha, avance máx {e['dist_max_m'] / 1000:.1f} km "
              f"(p95 {e['dist_p95_m'] / 1000:.1f} km) = {e['m_min_max']:.1f} m/min ({e['m_min_p95']:.1f}) de media en el intervalo")
    res.update(dt_s=dts, dt_usado_s=dt, corregistro=co, m_min_por_px=a_m_min)
    (AQUI / "resultados.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res, aux, d1, d2


if __name__ == "__main__":
    main()
