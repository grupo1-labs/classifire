# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10", "shapely>=2", "pyproj", "scikit-image",
#                 "matplotlib"]
# ///
"""R08 paso 4: contrastar con experimentos propios lo que respondió un modelo de IA (consulta del 11 oct 2026, §4 de
research/teledeteccion/superresolucion.md). Sus comandos ya se reprodujeron tal cual; aquí se ponen a prueba sus
conclusiones con datos que él no usó (bandas nativas de 10 m) y con controles:

  reflejo   ¿predicen las bandas de 10 m el reflejo de B8A, B11 y B12 mejor que el fondo de vecinos de R03?
            Se mide en fuegos simulados: la máscara de fuego real desplazada 3 km a terreno sin fuego, que conserva
            la forma y el tamaño de los huecos. Tres predictores: vecinos (R03), espectral por teselas y los dos juntos.
  nir       B8A − B08 agregado: dispersión fuera del fuego (media 2×2, con PSF, con desplazamientos de 10 m) y si
            crece en el fuego como predice Planck con las parejas (T, p) de Dozier.
  b08_10m   exceso de B08 a 10 m nativos en el fuego frente a un fuego simulado: ¿ve B08 la llama?
  brovey    ¿lleva Brovey con B08 la emisión hacia los subpíxeles con más NIR? (protocolo de Wald, 40→20 m)
  cuentas   MTF y PSF, ruido de B8A − B08, error de posición de un borde, parpadeo, fondo caliente.

Uso (desde la raíz del repo, con el L1C de R03, srf.py, descargar_10m.py y planck_b08.py):
    uv run research/prototipos/r8-superresolucion/comprobar_consulta.py   # ~3–5 min
Escribe comprobacion_consulta.json junto a este archivo.
"""

import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import from_bounds
from scipy import ndimage as ndi
from scipy.stats import norm, spearmanr

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "r3-intensidad"))
import analisis as an  # noqa: E402  (añade r1-render al path)
import intensidad as it  # noqa: E402
import pansharpening as ps  # noqa: E402

ESCENA = "2026-07-24_S2C"
SWIR = ("B8A", "B11", "B12")
VNIR = ("B02", "B03", "B04", "B08")
TAU_VNIR = 0.9  # supuesta, como en el paso 1
DESPLAZAMIENTOS = ((0, 150), (0, -150), (150, 0), (-150, 0))  # px de 20 m: la máscara real movida 3 km
TESELA = 256  # px de 20 m (5,12 km) para las regresiones locales, como la consulta
FONDO_10M = dict(tamanos=(13, 21, 31, 41, 61), n_min=32)  # las ventanas de R03 a 10 m (paso 1)


# ---------- utilidades ----------

def resumen(e):
    e = np.asarray(e, np.float64)
    med = np.median(e)
    return {"n": int(e.size), "sesgo": float(e.mean()), "mediana": float(med), "rmse": float(np.sqrt(np.mean(e**2))),
            "sd": float(e.std()), "nmad": float(1.4826 * np.median(np.abs(e - med))),
            "p95_abs": float(np.percentile(np.abs(e), 95)), "p1": float(np.percentile(e, 1)),
            "p99": float(np.percentile(e, 99))}


def desplazar(m, dy, dx):
    out = np.zeros_like(m)
    h, w = m.shape
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = m[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return out


def ajustar(x, y, lam=1e-3):
    """Afín con un poco de ridge sobre x tipificada. x (n, k), y (n, j) -> (a (j,), B (k, j))."""
    mu, sd = x.mean(0), x.std(0) + 1e-6
    a = np.column_stack([np.ones(len(x)), (x - mu) / sd])
    pen = lam * len(x) * np.eye(a.shape[1])
    pen[0, 0] = 0
    coef = np.linalg.solve(a.T @ a + pen, a.T @ y)
    beta = coef[1:] / sd[:, None]
    return coef[0] - mu @ beta, beta


def predecir(xs, ys, entrena, evalua, mx=None, my=None):
    """Por teselas: ajuste afín de ys con xs en una de cada cuatro muestras de entrenamiento de la tesela (o de toda
    la escena si hay menos de 200). Devuelve la predicción espectral en `evalua` y, si se dan las medias de vecinos
    mx y my, la híbrida: my + (xs − mx)·B, el fondo de vecinos corregido con la anomalía espectral del píxel.
    Excluye muestras de entrenamiento no finitas y devuelve NaN si no queda ninguna en la submuestra."""
    entrena = np.asarray(entrena, dtype=bool) & np.isfinite(xs).all(-1) & np.isfinite(ys).all(-1)
    evalua = np.asarray(evalua, dtype=bool)
    sub = entrena.copy()
    sub[1::2, :] = False
    sub[:, 1::2] = False
    esp = np.full(ys.shape, np.nan, np.float32)
    hib = np.full(ys.shape, np.nan, np.float32)
    if not sub.any():
        return esp, hib
    a0, b0 = ajustar(xs[sub].astype(np.float64), ys[sub].astype(np.float64))
    h, w = entrena.shape
    for i in range(0, h, TESELA):
        for j in range(0, w, TESELA):
            v = np.s_[i:i + TESELA, j:j + TESELA]
            ev = evalua[v]
            if not ev.any():
                continue
            tr = sub[v]
            a, b = ajustar(xs[v][tr].astype(np.float64), ys[v][tr].astype(np.float64)) if tr.sum() >= 200 else (a0, b0)
            esp[v][ev] = a + xs[v][ev] @ b
            if mx is not None:
                hib[v][ev] = my[v][ev] + (xs[v][ev] - mx[v][ev]) @ b
    return esp, hib


def g(md, t, banda, tau=TAU_VNIR):
    """Δρ aparente por unidad de fracción ardiendo a T."""
    return tau * it.radiancia_banda(t, md["bandas"][banda]) / it.factor_radiancia(md, banda)


# ---------- datos y selección de R03 ----------

def leer():
    d = an.leer(ESCENA)
    with rasterio.open(an.L2A / ESCENA / "bandas.tif") as s:
        for b in ("B02", "B03", "B08"):  # medias de 2×2 de las de 10 m (descargar_10m.py lo comprueba)
            d["boa"][b] = s.read(list(s.descriptions).index(b) + 1).astype(np.float32) / 1e4
        d["t20"] = s.transform
    d["md10"] = json.loads((AQUI / f"srf_{ESCENA}.json").read_text())
    d["paso1"] = json.loads((AQUI / "planck_b08.json").read_text())
    with rasterio.open(ps.D10 / "b10m.tif") as s:
        d["b08_10m"] = s.read(list(s.descriptions).index("B08") + 1).astype(np.float32) / 1e4
        w = from_bounds(*s.bounds, transform=d["t20"]).round_offsets().round_lengths()
    d["ventana"] = np.s_[w.row_off:w.row_off + w.height, w.col_off:w.col_off + w.width]
    return d


def r03(d):
    """Fuego, limpios, fondo e inversión de Dozier como en analisis.analizar (solo lo necesario aquí)."""
    boa, toa, sat, valido = d["boa"], d["toa"], d["sat"], d["valido"]
    fuego = an.regla_fuego_con_saturados(boa["B12"], boa["B8A"], sat["B12"]) & valido
    saturado = sat["B8A"] | sat["B11"] | sat["B12"]
    limpio = valido & ~ndi.binary_dilation(fuego | saturado, iterations=2) & (d["scl"] != 6)
    media, sd, _ = it.fondo({b: toa[b] for b in SWIR}, limpio)
    m = fuego & np.isfinite(media["B12"])
    f = {b: it.factor_radiancia(d["md"], b) for b in SWIR}
    dl = {b: ((toa[b] - media[b]) * f[b])[m] for b in SWIR}
    sdl = {b: (sd[b] * f[b])[m] for b in SWIR}
    cat = it.clasificar(dl["B11"], dl["B12"], sdl["B11"], sdl["B12"], sat["B11"][m], sat["B12"][m], an.K_SIGMA)
    tr = an.transmitancia(d, limpio)
    tau = (tr["B11"]["tau_subida"], tr["B12"]["tau_subida"])
    c1 = cat == 1
    t, p = it.invertir(dl["B11"][c1], dl["B12"][c1], it.tabla(d["md"]), tau)
    lejos = valido & ~ndi.binary_dilation(fuego | saturado, iterations=10) & np.isin(d["scl"], (4, 5))
    return dict(fuego=fuego, saturado=saturado, limpio=limpio, m=m, c1=c1, t=t, p=p, tr=tr, lejos=lejos)


# ---------- contrastes ----------

def reflejo(d, r):
    """Error de cada predictor del reflejo TOA de B8A, B11 y B12 en fuegos simulados, y la p mínima que deja ver."""
    toa, boa, scl = d["toa"], d["boa"], d["scl"]
    xs = np.stack([boa[b] for b in VNIR], -1)
    ys = np.stack([toa[b] for b in SWIR], -1)
    errores = {k: [] for k in ("vecinos", "espectral", "hibrido")}
    n_px = []
    for dy, dx in DESPLAZAMIENTOS:
        pf = desplazar(r["fuego"], dy, dx) & r["lejos"]
        limpio = r["limpio"] & ~ndi.binary_dilation(pf, iterations=2)
        media, _, _ = it.fondo({**{b: toa[b] for b in SWIR}, **{b: boa[b] for b in VNIR}}, limpio)
        mx = np.stack([media[b] for b in VNIR], -1)
        my = np.stack([media[b] for b in SWIR], -1)
        esp, hib = predecir(xs, ys, limpio & np.isin(scl, (4, 5)), pf, mx, my)
        preds = {"vecinos": my[pf], "espectral": esp[pf], "hibrido": hib[pf]}
        comun = np.all([np.isfinite(v).all(-1) for v in preds.values()], axis=0)
        n_px.append(int(comun.sum()))
        for k, v in preds.items():
            errores[k].append((ys[pf] - v)[comun])
    tab = it.tabla(d["md"])
    tau = {b: r["tr"][b]["tau_subida"] for b in ("B11", "B12")}
    k = {b: it.factor_radiancia(d["md"], b) for b in ("B11", "B12")}
    salida = {"px_por_desplazamiento": n_px}
    for nombre, lista in errores.items():
        e = np.concatenate(lista)
        rmse = np.sqrt(np.mean(e.astype(np.float64) ** 2, axis=0))
        salida[nombre] = {"por_banda": {b: resumen(e[:, i]) for i, b in enumerate(SWIR)},
                          "corr_error_B11_B12": float(np.corrcoef(e[:, 1], e[:, 2])[0, 1]),
                          "p_min_3rmse_pct": {b: {int(t): float(100 * 3 * rmse[SWIR.index(b)] * k[b]
                                                               / (tau[b] * np.interp(t, tab["T"], tab[b])))
                                                  for t in (1000, 1200, 1300)} for b in ("B11", "B12")}}
    return salida


def nir(d, r):
    """B8A − B08 agregado como detector de emisión en el NIR."""
    boa, md10 = d["boa"], d["md10"]
    tierra = d["valido"] & ~ndi.binary_dilation(r["fuego"] | r["saturado"], iterations=3) & np.isin(d["scl"], (4, 5))
    dif = boa["B8A"] - boa["B08"]
    salida = {"media2x2_escena": resumen(dif[tierra])}
    # Con B08 corregida por regresión con las cuatro bandas de 10 m, validada por bloques de 64 px en damero
    fil, col = np.indices(dif.shape)
    damero = ((fil // 64 + col // 64) % 2).astype(bool)
    xs = np.stack([boa[b] for b in VNIR], -1)
    esp, _ = predecir(xs, boa["B8A"][..., None], tierra & ~damero, tierra & damero)
    salida["regresion_bloques"] = resumen((boa["B8A"] - esp[..., 0])[tierra & damero])
    # Con las de 10 m nativas: PSF (desenfoque gaussiano antes de agregar) y desplazamientos de 10 m
    v = d["ventana"]
    b8a, tv, b08 = boa["B8A"][v], tierra[v], d["b08_10m"]
    for sigma_px in (0.0, 0.5, 0.92, 1.3):
        z = (b8a - ps.bajar(ndi.gaussian_filter(b08, sigma_px) if sigma_px else b08))[tv]
        salida[f"ventana_psf_{sigma_px}px"] = {k: resumen(z)[k] for k in ("n", "mediana", "sd", "nmad")}
    salida["ventana_desplazamientos_nmad"] = {
        f"{dy},{dx}": resumen((b8a - ps.bajar(np.roll(b08, (dy, dx), axis=(0, 1))))[tv])["nmad"]
        for dy in (-1, 0, 1) for dx in (-1, 0, 1)}
    # ¿Crece en el fuego? Exceso sobre el fondo de vecinos, frente a lo que predice Planck en los píxeles de Dozier
    media, sd, _ = it.fondo({"D": dif}, r["limpio"])
    exceso, s_loc = (dif - media["D"]), sd["D"]
    ok = np.isfinite(r["t"])
    t, p = r["t"][ok], r["p"][ok]
    dth = p * (g(md10, t, "B8A") - g(md10, t, "B08"))
    obs = exceso[r["m"]][r["c1"]][ok]
    s_doz = s_loc[r["m"]][r["c1"]][ok]
    sigma_d = salida["regresion_bloques"]["nmad"]
    salida["dozier"] = {"n": int(ok.sum()), "spearman_prevista_observada": float(spearmanr(dth, obs)[0]),
                        "prevista_P50_P95": np.percentile(dth, [50, 95]).tolist(),
                        "prevista_mayor_3sigma_regresion": int((dth > 3 * sigma_d).sum()),
                        "observada_mayor_3sigma_local": int((obs > 3 * s_doz).sum())}
    en_fuego = r["m"] & np.isfinite(exceso)
    pf = desplazar(r["fuego"], *DESPLAZAMIENTOS[0]) & r["lejos"]
    media_s, sd_s, _ = it.fondo({"D": dif}, r["limpio"] & ~ndi.binary_dilation(pf, iterations=2))
    ex_s = (dif - media_s["D"])[pf]
    s_s = sd_s["D"][pf]
    bien = np.isfinite(ex_s)
    salida["tasa_mayor_3sigma"] = {"fuego": float(np.mean(exceso[en_fuego] > 3 * s_loc[en_fuego])),
                                   "fuego_simulado": float(np.mean(ex_s[bien] > 3 * s_s[bien])),
                                   "n_fuego": int(en_fuego.sum()), "n_simulado": int(bien.sum())}
    return salida


def b08_10m(d, r):
    """Exceso de B08 a 10 m nativos sobre el fondo de vecinos: en el fuego y en un fuego simulado."""
    v, b08 = d["ventana"], d["b08_10m"]
    limpio10 = ps.vecino(r["limpio"][v]) & (b08 > 0)
    salida = {}
    pf = desplazar(r["fuego"], *DESPLAZAMIENTOS[0]) & r["lejos"]
    for nombre, mascara, hueco in (("fuego", r["fuego"], None),
                                   ("fuego_simulado", pf, ndi.binary_dilation(pf, iterations=2))):
        limpio = limpio10 if hueco is None else limpio10 & ~ps.vecino(hueco[v])
        media, sd, _ = it.fondo({"B08": b08}, limpio, **FONDO_10M)
        sel = ps.vecino(mascara[v]) & np.isfinite(media["B08"])
        z = (b08 - media["B08"])[sel]
        s = sd["B08"][sel]
        salida[nombre] = {"n": int(sel.sum()), "exceso_mediano": float(np.median(z)),
                          "exceso_P5_P95": np.percentile(z, [5, 95]).tolist(),
                          "mayor_3sigma": float(np.mean(z > 3 * s)), "menor_menos_3sigma": float(np.mean(z < -3 * s))}
    return salida


def brovey():
    """Protocolo de Wald en la ventana: ¿el detalle que Brovey con B08 añade a B12 en el fuego va en la dirección
    del real? Si la emisión siguiese al NIR, (real − bilineal) crecería con la razón P/P̃."""
    w = ps.leer()
    b20, sat, v20 = w["b20"], w["sat"], w["valido20"]
    h, wd = sat.shape[0] // 2 * 2, sat.shape[1] // 2 * 2
    ref = b20["B12"][:h, :wd]
    fuego = ps.regla_fuego(ref, b20["B8A"][:h, :wd], sat[:h, :wd]) & v20[:h, :wd]
    p20 = ps.bajar(w["b10"]["B08"])[:h, :wd]
    bil = ps.bilineal(ps.bajar(ref))
    razon = p20 / np.maximum(ps.bilineal(ps.bajar(p20)), ps.EPS)
    real, inyectado = (ref - bil)[fuego], (bil * (razon - 1))[fuego]
    cuartiles = np.percentile(razon[fuego], [25, 50, 75])
    grupo = np.digitize(razon[fuego], cuartiles)
    return {"n_fuego": int(fuego.sum()), "corr_inyectado_real": float(np.corrcoef(inyectado, real)[0, 1]),
            "real_menos_bilineal_por_cuartil_de_razon": [float(np.mean(real[grupo == q])) for q in range(4)],
            "inyectado_por_cuartil_de_razon": [float(np.mean(inyectado[grupo == q])) for q in range(4)]}


def cuentas(d):
    md10 = d["md10"]
    res = {}
    for px in (10, 20):  # PSF gaussiana con MTF 0,25 en Nyquist (el ejemplo del modelo)
        s = np.sqrt(-np.log(0.25) / (2 * np.pi**2 * (1 / (2 * px)) ** 2))
        res[f"psf_{px}m"] = {"sigma_m": float(s), "fwhm_m": float(2 * np.sqrt(2 * np.log(2)) * s)}
    s20 = res["psf_20m"]["sigma_m"]
    res["mtf_banda_20m_a_periodo_20m"] = float(np.exp(-2 * np.pi**2 * s20**2 / 20**2))
    res["sigma_psf_relativa_px10m"] = float(np.sqrt(s20**2 - res["psf_10m"]["sigma_m"] ** 2) / 10)
    k8a, k08 = it.factor_radiancia(md10, "B8A"), it.factor_radiancia(md10, "B08")
    s_dif = float(np.hypot(52.39 / 117 / k8a, 103 / 174 / k08 / 2))  # SNR de requisito de S2C; B08 promediada ×4
    dg = float(g(md10, 1300.0, "B8A") - g(md10, 1300.0, "B08"))
    res["diferencia_nir"] = {"sigma_instrumento": s_dif, "g8a_menos_g08_1300K": dg,
                             "g8a_1300K": float(g(md10, 1300.0, "B8A")),
                             "p20_min_3sigma_1300K": {"sigma_0,005": 3 * 0.005 / dg, "instrumento": 3 * s_dif / dg}}
    # Posición de un borde escalón con PSF gaussiana σh = 10 m, muestras cada 20 m: cota de Cramér-Rao según la fase
    sh, xi = 10.0, np.arange(-10, 11) * 20.0
    fases = np.linspace(0, 20, 40, endpoint=False)
    res["borde_crlb_m"] = {}
    for snr in (3, 10):
        s = np.array([1 / snr / np.sqrt(np.sum((norm.pdf((xi - f) / sh) / sh) ** 2)) for f in fases])
        res["borde_crlb_m"][f"snr_{snr}"] = {"min": float(s.min()), "max": float(s.max()),
                                              "aprox_consulta": float(np.sqrt(2 * np.pi) * sh / snr)}
    tab = it.tabla(d["md"])
    r0 = np.interp(1073.0, tab["T"], tab["R"])
    res["parpadeo_dT_K"] = {f"{f:+.0%}": float(it.t_desde_cociente(r0 * (1 + f), tab) - 1073.0) for f in (0.2, -0.2)}
    res["fondo_caliente_drho"] = {int(t): {b: float(g(md10, t, b)) for b in ("B11", "B12")} for t in (300.0, 500.0, 600.0)}
    res["g08_entre_g_1300K"] = {b: float(g(md10, 1300.0, "B08") / g(md10, 1300.0, b)) for b in ("B11", "B12")}
    return res


def main():
    d = leer()
    r = r03(d)
    salida = {}
    for nombre, f in (("cuentas", lambda: cuentas(d)), ("reflejo", lambda: reflejo(d, r)), ("nir", lambda: nir(d, r)),
                      ("b08_10m", lambda: b08_10m(d, r)), ("brovey", brovey)):
        salida[nombre] = f()
        print(nombre, json.dumps(salida[nombre], indent=1, ensure_ascii=False), flush=True)
    (AQUI / "comprobacion_consulta.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
