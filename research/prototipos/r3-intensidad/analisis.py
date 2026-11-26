# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10"]
# ///
"""R03: temperatura, fracción ardiendo y potencia radiativa (FRP) en las pasadas del 24 y 26 jul.

Uso (desde la raíz del repo, con data/external/ y el L1C de descargar_l1c.py):
    uv run research/prototipos/r3-intensidad/analisis.py        # ~1–2 min

Método (detalle en research/teledeteccion/intensidad-fuego.md):
  1. Fuego: la regla del benchmark de R01 sobre L2A, con los saturados del sensor como semilla.
  2. Fondo de cada píxel: media y desviación de los vecinos limpios (sin fuego ni saturación
     a 2 px, sin agua), en la ventana más pequeña de 7 a 31 px con suficientes limpios.
  3. Exceso emitido ΔL = L − L_fondo en radiancia del techo de la atmósfera (L1C).
  4. Qué se puede medir en cada píxel (intensidad.CATEGORIAS) y, donde B11 y B12 son válidos,
     inversión de Dozier: T, p y FRP. Donde algo satura o no se ve, cotas con una banda.
  5. Contrastes: L2A frente a L1C, S2B frente a S2A a 10 min, lo que queda en el PNG (escenario 1)
     y la FRP del infrarrojo medio de SLSTR y MTG-FCI (si existe la salida de frp_externa.py).
Escribe resultados.json junto a este archivo.
"""

import csv
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.warp import Resampling, reproject
from rasterio.warp import transform as warp_transform
from scipy import ndimage as ndi
from scipy.stats import spearmanr

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "r1-render"))
import render  # noqa: E402
from diagnostico import jpeg, regla_fuego_con_saturados  # noqa: E402

import intensidad as it  # noqa: E402

L2A = Path("data/external/sentinel2/sierra-oeste-2026")
L1C = Path("data/external/sentinel2-l1c/sierra-oeste-2026")
ESCENAS = ["2026-07-24_S2C", "2026-07-26_S2B", "2026-07-26_S2A"]
BANDAS = ("B8A", "B11", "B12")
K_SIGMA = 3.0
T_MIN_COMBUSTION = 600.0  # K: cota baja de T para el techo de FRP con una banda
T_MAX_SIN_COCIENTE = float(it.T_MALLA[-1])  # K: sin cociente se minimiza sobre toda la malla
N_MC = 200
MW = 1e-6
HCV_LINEAL = 0.368  # ρ hasta la que la SWIR por defecto de Copernicus Browser es lineal (DN 234, R01)


# ---------- datos ----------

def leer(escena):
    with rasterio.open(L2A / escena / "bandas.tif") as s:
        l2a = {n: s.read(i) for i, n in enumerate(s.descriptions, 1) if n in ("B04", *BANDAS, "SCL")}
    scl = l2a.pop("SCL")
    boa = {n: v.astype(np.float32) / 1e4 for n, v in l2a.items()}
    with rasterio.open(L1C / escena / "l1c.tif") as s:
        dn = {n: s.read(i) for i, n in enumerate(s.descriptions, 1)}
    with rasterio.open(L1C / escena / "saturados.tif") as s:
        sat = {n: s.read(i).astype(bool) for i, n in enumerate(s.descriptions, 1)}
    md = json.loads((L1C / escena / "metadatos.json").read_text())
    q = md["cuantificacion"]
    toa = {n: (dn[n] / q + md["bandas"][n]["offset"] / q).astype(np.float32) for n in BANDAS}
    valido = (dn["B12"] > 0) & (l2a["B12"] > 0) & (scl > 0)
    return {"boa": boa, "toa": toa, "sat": sat, "scl": scl, "md": md, "valido": valido}


def a_imagen(valores, m, relleno=np.nan):
    out = np.full(m.shape, relleno, dtype=np.float32)
    out[m] = valores
    return out


# ---------- piezas del método ----------

def transmitancia(d, limpio):
    """Ajuste ρ_TOA = a + b·ρ_BOA en suelo y vegetación limpios: b ≈ T↓·T↑ (lo que Sen2Cor
    deshizo). Para la emisión solo cuenta el camino de subida: T↑ ≈ b^(m_v/(m_s+m_v))."""
    md = d["md"]
    tierra = limpio & np.isin(d["scl"], (4, 5))
    idx = np.flatnonzero(tierra)[:: max(1, int(tierra.sum() // 1_000_000))]
    m_s = 1 / np.cos(np.radians(md["sol_cenit"]))
    salida = {}
    for b in BANDAS:
        x, y = d["boa"][b].ravel()[idx].astype(np.float64), d["toa"][b].ravel()[idx].astype(np.float64)
        bien = (x > 0.02) & (x < 0.6)
        pend, orig = np.polyfit(x[bien], y[bien], 1)
        m_v = 1 / np.cos(np.radians(md["bandas"][b]["vista_cenit"]))
        salida[b] = {"a": float(orig), "b": float(pend), "tau_subida": float(pend ** (m_v / (m_s + m_v)))}
    return salida


def correlacion_fondo(x11, x12, media11, media12, limpio):
    r11, r12 = (x11 - media11)[limpio], (x12 - media12)[limpio]
    bien = np.isfinite(r11) & np.isfinite(r12)
    return float(np.corrcoef(r11[bien], r12[bien])[0, 1])


def montecarlo(dl11, dl12, sd11, sd12, rho, tab, tau, correlado_entre_pixeles, rng):
    """FRP y T con errores de fondo gaussianos (correlación rho entre bandas). Devuelve (N_MC, n)."""
    forma = (N_MC, 1) if correlado_entre_pixeles else (N_MC, dl11.size)
    z1 = rng.standard_normal(forma)
    z2 = rho * z1 + np.sqrt(1 - rho**2) * rng.standard_normal(forma)
    t, p = it.invertir(dl11 - z1 * sd11, dl12 - z2 * sd12, tab, tau)
    return it.frp(t, p), t


def t_referencia(t_dozier, m, fuego, minimo=5):
    """T supuesta para los píxeles sin Dozier: la mediana de las T de Dozier de su grupo de fuego
    (grupos a 3 px), o la de toda la escena si el grupo tiene menos de `minimo`."""
    img = a_imagen(t_dozier, m)
    grupos, n = ndi.label(ndi.binary_dilation(fuego, iterations=3), np.ones((3, 3)))
    idx = np.arange(1, n + 1)
    cuenta = ndi.sum(np.isfinite(img), grupos, idx)
    mediana = ndi.labeled_comprehension(img, grupos, idx, lambda v: np.median(v[np.isfinite(v)]) if np.isfinite(v).any()
                                        else np.nan, float, np.nan)
    escena = float(np.nanmedian(t_dozier))
    por_grupo = np.where(cuenta >= minimo, mediana, escena)
    return np.concatenate([[escena], por_grupo])[grupos[m]], escena


def frp_por_categoria(cat, dl, sdl, tab, tau, t_ref, k=K_SIGMA):
    """FRP de cada píxel: Dozier en la categoría 1; en las demás, con una banda y T acotada.
    t_ref: T supuesta (escalar o un valor por píxel). Devuelve (T, FRP estimada con
    T = min(t_ref, cota de T), cota mínima, techo de la cat. 4)."""
    e11, e12 = dl["B11"] / tau[0], dl["B12"] / tau[1]
    t = np.full(cat.shape, np.nan)
    estim, cota, techo = (np.full(cat.shape, np.nan) for _ in range(3))
    c1 = cat == 1
    t[c1], p1 = it.invertir(dl["B11"][c1], dl["B12"][c1], tab, tau)
    estim[c1] = cota[c1] = techo[c1] = it.frp(t[c1], p1)
    t_ref = np.broadcast_to(np.nanmedian(t[c1]) if t_ref is None else t_ref, cat.shape)
    c2 = cat == 2  # B12 saturado: el cociente es una cota baja, luego T una cota alta
    t_max = it.t_desde_cociente(e12[c2] / e11[c2], tab)
    cota[c2] = it.frp_minima_una_banda(dl["B11"][c2], "B11", t_max, tab, tau[0])
    estim[c2] = it.frp_una_banda(dl["B11"][c2], "B11", np.minimum(t_ref[c2], t_max), tab, tau[0])
    c3 = cat == 3  # B11 saturado: ΔL11 es cota baja
    cota[c3] = it.frp_minima_una_banda(dl["B11"][c3], "B11", T_MAX_SIN_COCIENTE, tab, tau[0])
    estim[c3] = it.frp_una_banda(dl["B11"][c3], "B11", t_ref[c3], tab, tau[0])
    for c in (4, 5):  # B11 en el ruido: ΔL11 < k·σ, luego T por debajo de la del cociente
        cc = cat == c
        t_max = it.t_desde_cociente(e12[cc] / (k * sdl["B11"][cc] / tau[0]), tab)
        cota[cc] = it.frp_minima_una_banda(dl["B12"][cc], "B12", t_max, tab, tau[1])
        estim[cc] = it.frp_una_banda(dl["B12"][cc], "B12", np.minimum(t_ref[cc], t_max), tab, tau[1])
        if c == 4:
            techo[cc] = it.frp_una_banda(dl["B12"][cc], "B12", np.minimum(T_MIN_COMBUSTION, t_max), tab, tau[1])
    return t, estim, cota, techo


# ---------- análisis de una pasada ----------

def analizar(escena, rng):
    d = leer(escena)
    md, boa, toa, sat, valido = d["md"], d["boa"], d["toa"], d["sat"], d["valido"]
    fuego = regla_fuego_con_saturados(boa["B12"], boa["B8A"], sat["B12"]) & valido
    saturado = sat["B8A"] | sat["B11"] | sat["B12"]
    limpio = valido & ~ndi.binary_dilation(fuego | saturado, iterations=2) & (d["scl"] != 6)  # 6: agua

    capas = {f"toa_{b}": toa[b] for b in BANDAS} | {f"boa_{b}": boa[b] for b in BANDAS}
    media, sd, ventana = it.fondo(capas, limpio)
    f = {b: it.factor_radiancia(md, b) for b in BANDAS}
    trans = transmitancia(d, limpio)
    tau = (trans["B11"]["tau_subida"], trans["B12"]["tau_subida"])
    tab = it.tabla(md)
    rho = correlacion_fondo(toa["B11"], toa["B12"], media["toa_B11"], media["toa_B12"], limpio)

    m = fuego & np.isfinite(media["toa_B12"])
    dl = {b: ((toa[b] - media[f"toa_{b}"]) * f[b])[m] for b in BANDAS}
    sdl = {b: (sd[f"toa_{b}"] * f[b])[m] for b in BANDAS}
    cat = it.clasificar(dl["B11"], dl["B12"], sdl["B11"], sdl["B12"], sat["B11"][m], sat["B12"][m], K_SIGMA)
    c1 = cat == 1
    t_doz = np.full(cat.shape, np.nan)
    t_doz[c1] = it.invertir(dl["B11"][c1], dl["B12"][c1], tab, tau)[0]
    t_ref, t_med = t_referencia(t_doz, m, fuego)
    t, estim, cota, techo = frp_por_categoria(cat, dl, sdl, tab, tau, t_ref)
    t1, frp1 = t[c1], estim[c1]
    p1 = frp1 / (it.AREA_PX * it.SIGMA * t1**4)
    ok = np.isfinite(frp1)

    # Incertidumbre por el fondo, en los píxeles de Dozier
    args = (dl["B11"][c1], dl["B12"][c1], sdl["B11"][c1], sdl["B12"][c1], rho, tab, tau)
    mc_ind, t_mc = montecarlo(*args, False, rng)
    mc_cor, _ = montecarlo(*args, True, rng)
    with warnings.catch_warnings():  # píxeles cuyos sorteos caen todos fuera de 400–2500 K
        warnings.simplefilter("ignore", RuntimeWarning)
        t_p16, t_p84 = np.nanpercentile(t_mc, [16, 84], axis=0)
        frp_p16, frp_p84 = np.nanpercentile(mc_ind, [16, 84], axis=0)

    # Sensibilidad: k = 2 en vez de 3, sin corrección de transmitancia, T supuesta de toda la escena o ±100 K
    cat_k2 = it.clasificar(dl["B11"], dl["B12"], sdl["B11"], sdl["B12"], sat["B11"][m], sat["B12"][m], 2.0)
    _, estim_k2, cota_k2, _ = frp_por_categoria(cat_k2, dl, sdl, tab, tau, t_ref, k=2.)
    _, estim_tau1, cota_tau1, _ = frp_por_categoria(cat, dl, sdl, tab, (1.0, 1.0), t_ref)
    _, estim_tesc, _, _ = frp_por_categoria(cat, dl, sdl, tab, tau, t_med)
    _, estim_tmas, _, _ = frp_por_categoria(cat, dl, sdl, tab, tau, t_ref + 100)
    _, estim_tmenos, _, _ = frp_por_categoria(cat, dl, sdl, tab, tau, t_ref - 100)

    # Cierre con B8A: lo que predice (T, p) frente a lo que se mide
    pred8 = trans["B8A"]["tau_subida"] * p1 * np.interp(t1, tab["T"], tab["B8A"])
    obs8, sd8 = dl["B8A"][c1], sdl["B8A"][c1]
    visible8 = ok & (pred8 > K_SIGMA * sd8)

    # L2A (lo que tendría la aplicación en los escenarios 3–4), sin máscaras de saturación del L1C
    dlb = {b: ((boa[b] - media[f"boa_{b}"]) * f[b])[m] for b in BANDAS}
    sdlb = {b: (sd[f"boa_{b}"] * f[b])[m] for b in BANDAS}
    tb, pb = it.invertir(dlb["B11"][c1], dlb["B12"][c1], tab)
    frpb = it.frp(tb, pb)
    okb = ok & np.isfinite(frpb)

    pct = lambda x, q: np.percentile(x, q).tolist()  # noqa: E731
    suma = lambda x: float(np.nansum(x) * MW)  # noqa: E731

    # Dónde puede funcionar Dozier en esta pasada
    l_sat = {b: l_saturacion(md, b) for b in ("B11", "B12")}
    fondo12 = float(np.median((media["toa_B12"] * f["B12"])[m]))
    p_min, p_max, t_cruce = ventana_dozier(tab, float(np.median(sdl["B11"])), l_sat["B12"] - fondo12, tau)
    en_t = lambda x, t_: float(np.interp(t_, tab["T"], x))  # noqa: E731

    def solo_l2a(umbral, dilatar):
        s = {b: boa[b] >= umbral for b in ("B11", "B12")}
        s = {b: (ndi.binary_dilation(v) if dilatar else v)[m] for b, v in s.items()}
        cat_b = it.clasificar(dlb["B11"], dlb["B12"], sdlb["B11"], sdlb["B12"], s["B11"], s["B12"], K_SIGMA)
        cb1 = cat_b == 1
        tz = np.full(cat_b.shape, np.nan)
        tz[cb1] = it.invertir(dlb["B11"][cb1], dlb["B12"][cb1], tab)[0]
        tr, tm = t_referencia(tz, m, fuego)
        _, e, c_, _ = frp_por_categoria(cat_b, dlb, sdlb, tab, (1.0, 1.0), tr)
        s12 = sat["B12"][m]
        return {"umbral_rho": umbral, "dilatado_1px": dilatar, "n_dozier": int(cb1.sum()),
                "T_mediana_dozier_K": tm, "estimada_MW": suma(e), "cota_minima_MW": suma(c_),
                "recall_saturados_B12": float((s["B12"] & s12).sum() / max(s12.sum(), 1)),
                "precision_saturados_B12": float((s["B12"] & s12).sum() / max(s["B12"].sum(), 1))}
    res = {
        "escena": escena, "hora_utc": md["hora_utc"],
        "pixeles_fuego": int(fuego.sum()),
        "pixeles_con_fondo": int(m.sum()),
        "pixeles_sin_fondo": int((fuego & ~m).sum()),
        "saturados_sin_fondo": {b: int((sat[b] & fuego & ~m).sum()) for b in BANDAS},
        "saturados_sensor": {b: int(sat[b][valido].sum()) for b in BANDAS},
        "saturados_sensor_en_fuego": {b: int(sat[b][m].sum()) for b in BANDAS},
        "transmitancia": trans, "correlacion_fondo_b11_b12": rho,
        "ventana_fondo_px": {int(w): int(n) for w, n in zip(*np.unique(ventana[m], return_counts=True))},
        "sd_fondo_mediana_rho": {b: float(np.median(sd[f"toa_{b}"][m])) for b in BANDAS},
        "saturacion": {
            "techo_W_m2_sr_um": l_sat,
            "techo_rho_toa": {b: l_sat[b] / f[b] for b in ("B11", "B12")},
            "rho_toa_marcados_p50_p95_max": {b: pct(toa[b][sat[b] & valido], [50, 95, 100]) for b in ("B11", "B12")},
        },
        "ventana_dozier": {
            "T_minima_K": t_cruce, "fondo_B12_W_m2_sr_um": fondo12,
            "p_min_p_max": {int(t_): [en_t(p_min, t_), en_t(p_max, t_)] for t_ in (700, 800, 900, 1000, 1100, 1200, 1400)},
        },
        "sesgo_mezcla": sesgo_mezcla(tab),
        "categorias": {it.CATEGORIAS[c]: int((cat == c).sum()) for c in it.CATEGORIAS},
        "dozier": {
            "n": int(c1.sum()), "n_validos": int(ok.sum()),
            "T_K_p5_p25_p50_p75_p95": np.percentile(t1[ok], [5, 25, 50, 75, 95]).round(0).tolist(),
            "p_p5_p50_p95": pct(p1[ok], [5, 50, 95]),
            "area_llama_m2_p5_p50_p95": pct(p1[ok] * it.AREA_PX, [5, 50, 95]),
            "FRP_px_MW_p5_p50_p95": pct(frp1[ok] * MW, [5, 50, 95]),
            "incertidumbre_T_K_mediana_semi_p16_p84": float(np.nanmedian((t_p84 - t_p16) / 2)),
            "incertidumbre_FRP_rel_mediana_semi_p16_p84": float(np.nanmedian((frp_p84 - frp_p16) / 2 / frp1)),
        },
        "T_ref_K": {"escena": t_med, "por_pixel_p5_p50_p95": pct(t_ref, [5, 50, 95])},
        "frp_total_MW": {
            "dozier": suma(frp1),
            "dozier_mc_independiente_p16_p50_p84": (np.nanpercentile(np.nansum(mc_ind, 1), [16, 50, 84]) * MW).tolist(),
            "dozier_mc_correlado_p16_p50_p84": (np.nanpercentile(np.nansum(mc_cor, 1), [16, 50, 84]) * MW).tolist(),
            "por_categoria_estimada": {it.CATEGORIAS[c]: suma(estim[cat == c]) for c in it.CATEGORIAS},
            "por_categoria_cota_minima": {it.CATEGORIAS[c]: suma(cota[cat == c]) for c in it.CATEGORIAS},
            "solo_b12_techo_600K": suma(techo[cat == 4]),
            "estimada": suma(estim), "cota_minima": suma(cota),
            "sensibilidad": {"k2_estimada": suma(estim_k2), "k2_cota_minima": suma(cota_k2),
                             "sin_tau_estimada": suma(estim_tau1), "sin_tau_cota_minima": suma(cota_tau1),
                             "T_ref_de_la_escena_estimada": suma(estim_tesc),
                             "T_ref_mas_100K_estimada": suma(estim_tmas),
                             "T_ref_menos_100K_estimada": suma(estim_tmenos)},
        },
        "cierre_b8a": {
            "n_con_b8a_predicha_visible": int(visible8.sum()),
            "cociente_obs_pred_p25_p50_p75": pct(obs8[visible8] / pred8[visible8], [25, 50, 75]) if visible8.any() else None,
            "fraccion_resto_con_b8a_obs_bajo_3sd": float(np.mean(np.abs(obs8[ok & ~visible8]) < K_SIGMA * sd8[ok & ~visible8])),
        },
        "l2a_frente_a_l1c": {
            "mismos_px_dozier": {
                "n": int(okb.sum()),
                "dT_K_p5_p50_p95": np.percentile((tb - t1)[okb], [5, 50, 95]).round(1).tolist(),
                "frp_cociente_p5_p50_p95": pct((frpb / frp1)[okb], [5, 50, 95]),
                "frp_l2a_MW": suma(frpb[okb]), "frp_l1c_MW": suma(frp1[okb]),
            },
            "solo_l2a_con_saturacion_por_umbral": [solo_l2a(u, dil) for u, dil in
                                                   ((0.8, True), (0.8, False), (1.0, False), (1.0, True), (1.2, False))],
        },
    }
    p_todos, frp_l2a = np.full(cat.shape, np.nan), np.full(cat.shape, np.nan)
    p_todos[c1], frp_l2a[c1] = p1, frpb
    capas_px = {"d": d, "m": m, "fuego": fuego, "tab": tab, "tau": tau, "p_min": p_min, "p_max": p_max,
                "cat": a_imagen(cat, m, -1), "T": a_imagen(t, m), "p": a_imagen(p_todos, m),
                "frp_est": a_imagen(estim, m), "frp_cota": a_imagen(cota, m), "frp_l2a": a_imagen(frp_l2a, m)}
    return res, capas_px


# ---------- física: dónde funciona Dozier y cuánto engaña un píxel mixto ----------

def l_saturacion(md, banda):
    """Techo nominal aproximado: máximo de 12 bits / ganancia. No incluye offset L1B.
    El PSD da (DN + offset L1B) / ganancia; el L1C remuestreado no tiene un techo exacto conocido."""
    return 4095 / md["bandas"][banda]["ganancia"]


def ventana_dozier(tab, sd11_l, l12_libre, tau=(1.0, 1.0)):
    """Fracción mínima para que B11 pase de 3σ y máxima antes de que B12 sature, para cada T."""
    p_min = K_SIGMA * sd11_l / (tau[0] * tab["B11"])
    p_max = l12_libre / (tau[1] * tab["B12"])
    hay = p_max > p_min
    return p_min, p_max, float(tab["T"][np.argmax(hay)]) if hay.any() else None


def sesgo_mezcla(tab):
    """Píxel con llama (T_f) y brasa (T_s): qué devuelve la inversión de una sola temperatura."""
    filas = []
    for t_f, t_s in ((1100.0, 650.0), (1200.0, 750.0)):
        for ratio in (0, 1, 3, 10, 30):  # área de brasa / área de llama
            p_f, p_s = 0.002, 0.002 * ratio
            lb = {b: p_f * np.interp(t_f, tab["T"], tab[b]) + p_s * np.interp(t_s, tab["T"], tab[b]) for b in ("B11", "B12")}
            t_e, p_e = it.invertir(np.array([lb["B11"]]), np.array([lb["B12"]]), tab)
            frp_real = it.frp(t_f, p_f) + it.frp(t_s, p_s)
            filas.append({"T_llama": t_f, "T_brasa": t_s, "brasa_entre_llama": ratio,
                          "T_efectiva": float(t_e[0]), "p_efectiva_entre_real": float(p_e[0] / (p_f + p_s)),
                          "frp_estimada_entre_real": float(it.frp(t_e[0], p_e[0]) / frp_real),
                          "frp_brasa_entre_total": float(it.frp(t_s, p_s) / frp_real)})
    return filas


# ---------- contrastes ----------

def comparar_pasadas(cb, ca):
    """S2B (11:10) frente a S2A (11:20) en la zona que ven las dos: FRP total y por grupo."""
    comun = cb["d"]["valido"] & ca["d"]["valido"]
    grupos, n = ndi.label(ndi.binary_dilation((cb["fuego"] | ca["fuego"]) & comun, iterations=3), np.ones((3, 3)))
    salida = {"pixeles_comunes": int(comun.sum())}
    sumas = {}
    for nombre, c in (("S2B", cb), ("S2A", ca)):
        en = comun & c["m"]
        cat = c["cat"][en]
        sumas[nombre] = ndi.sum(np.nan_to_num(c["frp_est"]) * en, grupos, np.arange(1, n + 1)) * MW
        salida[nombre] = {
            "pixeles_fuego": int(en.sum()),
            "saturados_B12": int((c["d"]["sat"]["B12"] & en).sum()),
            "dozier_n": int((cat == 1).sum()),
            "T_dozier_p25_p50_p75": np.nanpercentile(c["T"][en & (c["cat"] == 1)], [25, 50, 75]).round(0).tolist(),
            "frp_estimada_MW": float(np.nansum(c["frp_est"][en]) * MW),
            "frp_cota_minima_MW": float(np.nansum(c["frp_cota"][en]) * MW),
            "frp_dozier_MW": float(np.nansum(c["frp_est"][en & (c["cat"] == 1)]) * MW),
        }
    grandes = (sumas["S2B"] > 5) & (sumas["S2A"] > 5)
    r = sumas["S2A"][grandes] / sumas["S2B"][grandes]
    salida["grupos_mas_de_5MW_en_ambas"] = {
        "n": int(grandes.sum()),
        "cociente_S2A_S2B_p25_p50_p75": np.percentile(r, [25, 50, 75]).tolist() if grandes.any() else None,
        "spearman": float(spearmanr(sumas["S2B"][grandes], sumas["S2A"][grandes])[0]) if grandes.sum() > 2 else None,
    }
    return salida, sumas


def png_por_defecto(c, submuestreo=1, calidad_jpeg=None):
    """La SWIR por defecto de Copernicus Browser (hcv) en 8 bits, opcionalmente a menor resolución
    (vecino más próximo, como la exportación a ~60 m/px) y en JPEG. Devuelve ρ invertida y el 255."""
    boa = c["d"]["boa"]
    sl = (slice(None, None, submuestreo), slice(None, None, submuestreo))
    v8 = render.a_8bit(render.hcv(np.dstack([boa["B12"], boa["B8A"], boa["B04"]])))[sl]
    if calidad_jpeg:
        v8 = jpeg(np.ascontiguousarray(v8), quality=calidad_jpeg)
    refl, _ = render.inv_hcv(v8)
    return refl[..., 0], refl[..., 1], v8[..., 0] == 255, v8.any(-1) & c["d"]["valido"][sl], sl


CLASES_PNG = {1: "baja (ρ12 < 0,368)", 2: "media (0,368–0,79)", 3: "alta (255: ρ12 ≥ 0,79)"}


def escenario_png(c, submuestreo=1, calidad_jpeg=None):
    """Escenario 1: clases de intensidad desde el PNG, contrastadas con la FRP del L1C."""
    r12, r8a, sat255, valido, sl = png_por_defecto(c, submuestreo, calidad_jpeg)
    fuego = regla_fuego_con_saturados(r12, r8a, sat255) & valido
    agua = (r12 < 0.05) & (r8a < 0.05)
    limpio = valido & ~ndi.binary_dilation(fuego | sat255, iterations=2) & ~agua
    media, _, _ = it.fondo({"r12": r12}, limpio)
    exceso = r12 - media["r12"]
    clase = np.zeros(r12.shape, np.int8)
    clase[fuego & (r12 < HCV_LINEAL)] = 1
    clase[fuego & (r12 >= HCV_LINEAL) & ~sat255] = 2
    clase[fuego & sat255] = 3
    ref = c["frp_est"][sl]
    en = fuego & np.isfinite(ref) & np.isfinite(exceso)
    total_ref = float(np.nansum(c["frp_est"]) * MW)
    escala = submuestreo**2  # cada píxel del PNG representa submuestreo² píxeles de 20 m
    clases = {}
    for k, nombre in CLASES_PNG.items():
        s = en & (clase == k)
        clases[nombre] = {
            "pixeles": int((fuego & (clase == k)).sum()),
            "frp_px_MW_p25_p50_p75": np.percentile(ref[s] * MW, [25, 50, 75]).tolist() if s.any() else None,
            "frp_media_px_MW": float(np.mean(ref[s]) * MW) if s.any() else None,
            "fraccion_frp_total": float(np.sum(ref[s]) * MW * escala / total_ref),
            "categorias_l1c": {it.CATEGORIAS[q]: int((c["cat"][sl][s] == q).sum()) for q in it.CATEGORIAS},
        }
    grupos, n = ndi.label(fuego, np.ones((3, 3)))
    idx = np.arange(1, n + 1)
    n_px = ndi.sum(fuego, grupos, idx)
    n_255 = ndi.sum(fuego & sat255, grupos, idx)
    s_exc = ndi.sum(np.where(fuego & np.isfinite(exceso), exceso, 0), grupos, idx)
    frp_g = ndi.sum(np.nan_to_num(ref) * fuego, grupos, idx) * MW
    g = n_px >= 3
    return {
        "submuestreo": submuestreo, "jpeg": calidad_jpeg,
        "pixeles_fuego_png": int(fuego.sum()),
        "frp_total_referencia_MW": total_ref,
        "clases": clases,
        "spearman_exceso_frp_px": float(spearmanr(exceso[en], ref[en])[0]),
        "spearman_b12_frp_px": float(spearmanr(r12[en], ref[en])[0]),
        "spearman_rg_frp_px": float(spearmanr(r12[en] / np.maximum(r8a[en], 1e-3), ref[en])[0]),  # R/G de la SWIR
        "grupos": {"n": int(g.sum()),
                   "spearman_frp_con_n_255": float(spearmanr(n_255[g], frp_g[g])[0]),
                   "spearman_frp_con_n_px": float(spearmanr(n_px[g], frp_g[g])[0]),
                   "spearman_frp_con_suma_exceso": float(spearmanr(s_exc[g], frp_g[g])[0])},
        "_conteos": {k: int((fuego & (clase == k)).sum()) for k in CLASES_PNG},
    }


def exportacion_real(c, carpeta=Path("data/external/cb-exportaciones")):
    """Escenario 1 con la SWIR real que exportó Copernicus Browser el 24 jul (R12): PNG analítico,
    EPSG:4326, ~68 m/px. La FRP del L1C se suma a cada píxel de la exportación."""
    ruta = carpeta / "2026-07-24_swir_analitica_f32.tif"
    if not ruta.exists():
        return None
    with rasterio.open(ruta) as src:
        destino = {"dst_transform": src.transform, "dst_crs": src.crs}
    v8 = np.asarray(Image.open(carpeta / "2026-07-24_swir_analitica.png").convert("RGB"))
    with rasterio.open(L2A / "2026-07-24_S2C" / "bandas.tif") as src:
        origen = {"src_transform": src.transform, "src_crs": src.crs}
    frp = np.zeros(v8.shape[:2])
    reproject(np.nan_to_num(c["frp_est"]).astype(np.float64), frp, **origen, **destino, resampling=Resampling.sum)
    refl, _ = render.inv_hcv(v8)
    sat255 = v8[..., 0] == 255
    fuego = regla_fuego_con_saturados(refl[..., 0], refl[..., 1], sat255) & v8.any(-1)
    zona = ndi.binary_dilation(fuego)  # la FRP de los bordes cae en píxeles vecinos de la exportación
    clase = np.select([fuego & (refl[..., 0] < HCV_LINEAL), fuego & ~sat255, fuego & sat255], [1, 2, 3], 0)
    grupos, n = ndi.label(zona, np.ones((3, 3)))
    idx = np.arange(1, n + 1)
    n_255 = ndi.sum(fuego & sat255, grupos, idx)
    n_px = ndi.sum(fuego, grupos, idx)
    frp_g = ndi.sum(frp, grupos, idx) * MW
    g = n_px >= 2
    return {
        "malla_px": list(v8.shape[:2]), "pixeles_fuego": int(fuego.sum()),
        "frp_en_la_zona_de_fuego": float(frp[zona].sum() / frp.sum()),
        "fraccion_frp_por_clase": {nombre: float(frp[clase == k].sum() / frp[zona].sum()) for k, nombre in CLASES_PNG.items()},
        "grupos": {"n": int(g.sum()),
                   "spearman_frp_con_n_255": float(spearmanr(n_255[g], frp_g[g])[0]),
                   "spearman_frp_con_n_px": float(spearmanr(n_px[g], frp_g[g])[0])},
    }


def contraste_externo(c, escena, celda_m=3000, ruta=Path("data/external/frp-externa/pixeles.csv")):
    """FRP de Sentinel-2 frente a la del infrarrojo medio (SLSTR, MTG-FCI; frp_externa.py), en celdas de
    3 km: la geolocalización y el tamaño de píxel de esos sensores (1–3 km) no permiten comparar más fino."""
    if not ruta.exists():
        return None, None
    with ruta.open() as fh:
        filas = [f for f in csv.DictReader(fh) if f["hora_utc"].startswith(escena[:10])]
    with rasterio.open(L2A / escena / "bandas.tif") as src:
        t, crs = src.transform, src.crs
    lado = int(celda_m / t.a)
    alto, ancho = (n // lado for n in c["m"].shape)

    def a_celdas(img):
        return np.nan_to_num(img[:alto * lado, :ancho * lado]).reshape(alto, lado, ancho, lado).sum((1, 3))

    r12, r8a, sat255, valido, _ = png_por_defecto(c)
    fuego_png = regla_fuego_con_saturados(r12, r8a, sat255) & valido
    s2 = {"estimada": a_celdas(c["frp_est"]) * MW, "minima": a_celdas(c["frp_cota"]) * MW,
          "n_255": a_celdas((fuego_png & sat255).astype(float)), "cubierta": a_celdas(c["d"]["valido"].astype(float)) / lado**2}
    salida, celdas = {}, {}
    for fuente in sorted({f["fuente"] for f in filas}):
        sel = [f for f in filas if f["fuente"] == fuente]
        x, y = warp_transform("EPSG:4326", crs, [float(f["lon"]) for f in sel], [float(f["lat"]) for f in sel])
        fil, col = ((t.f - np.array(y)) // celda_m).astype(int), ((np.array(x) - t.c) // celda_m).astype(int)
        externa = np.zeros((alto, ancho))
        ok = (fil >= 0) & (fil < alto) & (col >= 0) & (col < ancho)
        np.add.at(externa, (fil[ok], col[ok]), np.array([float(f["frp_mw"]) for f in sel])[ok])
        vista = s2["cubierta"] >= 0.9  # celdas que la pasada de Sentinel-2 cubre enteras
        g = vista & ((externa > 0) | (s2["estimada"] > 1))
        ambas = g & (externa > 0) & (s2["estimada"] > 0)
        cociente = s2["estimada"] / np.where(externa > 0, externa, np.nan)
        salida[fuente] = {
            "hora_utc": sorted({f["hora_utc"] for f in sel}), "celdas": int(g.sum()), "celdas_con_ambas": int(ambas.sum()),
            "frp_externa_MW": float(externa[vista].sum()), "frp_externa_fuera_de_la_pasada_MW": float(externa[~vista].sum()),
            "frp_externa_en_celdas_sin_fuego_s2_MW": float(externa[vista & (s2["estimada"] == 0)].sum()),
            "frp_s2_en_celdas_sin_fuego_externo_MW": float(s2["estimada"][vista & (externa == 0)].sum()),
            "frp_s2_estimada_MW": float(s2["estimada"][vista].sum()), "frp_s2_minima_MW": float(s2["minima"][vista].sum()),
            "spearman_externa_con_s2_estimada": float(spearmanr(externa[g], s2["estimada"][g])[0]),
            "spearman_externa_con_n_255_png": float(spearmanr(externa[g], s2["n_255"][g])[0]),
            "cociente_s2_externa_p25_p50_p75": np.nanpercentile(cociente[ambas], [25, 50, 75]).tolist(),
            "cociente_de_sumas_por_frp_externa_de_la_celda": {
                f"{lo}-{hi} MW": float(s2["estimada"][g & (externa > lo) & (externa <= hi)].sum()
                                       / max(externa[g & (externa > lo) & (externa <= hi)].sum(), 1e-9))
                for lo, hi in ((0, 100), (100, 500), (500, np.inf))},
        }
        celdas[fuente] = {"externa": externa[g], "estimada": s2["estimada"][g], "n_255": s2["n_255"][g]}
    return salida, celdas


def frp_desde_png(calibracion, prueba):
    """Calibra una FRP media por píxel de cada clase en una pasada y la aplica a otra."""
    pred = 0.0
    for k, nombre in CLASES_PNG.items():
        media = calibracion["clases"][nombre]["frp_media_px_MW"] or 0.0
        pred += media * prueba["_conteos"][k] * prueba["submuestreo"] ** 2
    return {"calibrada_en": calibracion["escena"], "aplicada_a": prueba["escena"],
            "submuestreo": prueba["submuestreo"], "jpeg": prueba["jpeg"],
            "frp_predicha_MW": pred, "frp_referencia_MW": prueba["frp_total_referencia_MW"],
            "cociente": pred / prueba["frp_total_referencia_MW"]}


def main():
    rng = np.random.default_rng(42)
    resultados = {"pasadas": [], "escenario_1": [], "frp_desde_png": [], "contraste_externo": {}}
    guardadas = {}
    for escena in ESCENAS:
        res, capas = analizar(escena, rng)
        resultados["pasadas"].append(res)
        print(json.dumps(res, indent=1, ensure_ascii=False), flush=True)
        for sub, q in ((1, None), (3, None), (3, 92)):
            png = escenario_png(capas, sub, q) | {"escena": escena}
            resultados["escenario_1"].append(png)
        resultados["contraste_externo"][escena], _ = contraste_externo(capas, escena)
        if escena == "2026-07-24_S2C":
            resultados["exportacion_real_24jul"] = exportacion_real(capas)
        if escena.startswith("2026-07-26"):
            guardadas[escena] = {k: capas[k] for k in ("d", "m", "fuego", "cat", "T", "frp_est", "frp_cota")}
        del capas
    resultados["s2b_frente_a_s2a"], _ = comparar_pasadas(guardadas["2026-07-26_S2B"], guardadas["2026-07-26_S2A"])
    del guardadas
    png = {(p["escena"], p["submuestreo"], p["jpeg"]): p for p in resultados["escenario_1"]}
    for cal, pru in (("2026-07-24_S2C", "2026-07-26_S2A"), ("2026-07-26_S2A", "2026-07-24_S2C")):
        for sub, q in ((1, None), (3, None), (3, 92)):
            resultados["frp_desde_png"].append(frp_desde_png(png[(cal, 1, None)], png[(pru, sub, q)]))
    for p in resultados["escenario_1"]:
        p.pop("_conteos")
    print(json.dumps({k: v for k, v in resultados.items() if k != "pasadas"}, indent=1, ensure_ascii=False))
    (AQUI / "resultados.json").write_text(json.dumps(resultados, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
