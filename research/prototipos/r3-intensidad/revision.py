# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10", "scikit-image"]
# ///
"""R15-R03: recálculo independiente, cobertura, correlaciones y longitud del frente.

    uv run research/prototipos/r3-intensidad/revision.py

La fila principal reutiliza la lectura y la detección de R01, pero no fondo, invertir
ni frp_por_categoria. Calcula ventanas con imágenes integrales y la física desde el SI.
Los diagnósticos de 2σ y del fondo supuesto sí reutilizan frp_por_categoria.
No descarga datos. Añade únicamente la sección revision_R15 de resultados.json.
"""

import json
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy import ndimage as ndi
from scipy.stats import rankdata, spearmanr
from skimage.morphology import skeletonize

import analisis as an

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
DATOS = RAIZ / "data/external"


def integrar(imagen):
    return np.pad(np.asarray(imagen, dtype=float).cumsum(0).cumsum(1), ((1, 0), (1, 0)))


def sumas_ventana(integral, filas, columnas, ancho):
    """Sumas en las posiciones pedidas, sin añadir muestras fuera de la imagen."""
    radio = ancho // 2
    f0, f1 = np.maximum(0, filas - radio), np.minimum(integral.shape[0]-1, filas + radio + 1)
    c0, c1 = np.maximum(0, columnas - radio), np.minimum(integral.shape[1]-1, columnas + radio + 1)
    return integral[f1, c1] - integral[f0, c1] - integral[f1, c0] + integral[f0, c0]


def fondo_independiente(capas, limpio, posiciones):
    """La misma selección 7–31 px, calculada solo en los píxeles de fuego."""
    filas, columnas = posiciones
    ventana = np.zeros(filas.size, int)
    cuentas = {}
    integral = integrar(limpio)
    for ancho in (7, 11, 15, 21, 31):
        n = sumas_ventana(integral, filas, columnas, ancho)
        elegidos = (ventana == 0) & (n >= max(8, .25 * ancho**2))
        ventana[elegidos] = ancho
        cuentas[ancho] = n
    del integral
    media, dispersion = {}, {}
    for nombre, capa in capas.items():
        x = np.where(limpio, capa, 0.).astype(float)
        integral, integral_cuadrados = integrar(x), integrar(x*x)
        media[nombre] = np.full(filas.size, np.nan)
        dispersion[nombre] = np.full(filas.size, np.nan)
        for ancho in cuentas:
            elegidos = ventana == ancho
            n = cuentas[ancho][elegidos]
            mu = sumas_ventana(integral, filas, columnas, ancho)[elegidos] / n
            cuadrado = sumas_ventana(integral_cuadrados, filas, columnas, ancho)[elegidos] / n
            media[nombre][elegidos] = mu
            dispersion[nombre][elegidos] = np.sqrt(np.maximum(0., cuadrado - mu*mu))
    return media, dispersion, ventana


def intervalo_spearman(x, y, sorteos=10000):
    """IC percentil 95 % por pares de celdas; condicionado a independencia espacial."""
    rng = np.random.default_rng(1503)
    indices = rng.integers(0, len(x), size=(sorteos, len(x)))
    rangos_x, rangos_y = rankdata(x[indices], axis=1), rankdata(y[indices], axis=1)
    rangos_x -= rangos_x.mean(1, keepdims=True)
    rangos_y -= rangos_y.mean(1, keepdims=True)
    denominador = np.sqrt((rangos_x**2).sum(1) * (rangos_y**2).sum(1))
    valores = np.divide((rangos_x * rangos_y).sum(1), denominador,
                        out=np.full(sorteos, np.nan), where=denominador > 0)
    return np.nanpercentile(valores, [2.5, 97.5]).tolist()


def longitud_frente(fuego):
    """Suma de enlaces del esqueleto, 20 m o 20√2 m; sin duplicar esquinas."""
    s = skeletonize(fuego)
    rectos = (s[1:] & s[:-1]).sum() + (s[:, 1:] & s[:, :-1]).sum()
    diagonal = ((s[1:, 1:] & s[:-1, :-1] & ~s[1:, :-1] & ~s[:-1, 1:]).sum()
                + (s[1:, :-1] & s[:-1, 1:] & ~s[1:, 1:] & ~s[:-1, :-1]).sum())
    return float(20 * (rectos + np.sqrt(2) * diagonal))


def recalcular(escena):
    an.L2A = DATOS / "sentinel2/sierra-oeste-2026"
    an.L1C = DATOS / "sentinel2-l1c/sierra-oeste-2026"
    d = an.leer(escena)
    md, boa, toa, sat = d["md"], d["boa"], d["toa"], d["sat"]
    fuego = an.regla_fuego_con_saturados(boa["B12"], boa["B8A"], sat["B12"]) & d["valido"]
    limpio = d["valido"] & ~ndi.binary_dilation(fuego | sat["B8A"] | sat["B11"] | sat["B12"], iterations=2) & (d["scl"] != 6)
    posiciones = np.nonzero(fuego)
    media, dispersion, ventana = fondo_independiente({b: toa[b] for b in ("B11", "B12")}, limpio, posiciones)
    con_fondo = ventana > 0
    factores = {b: md["bandas"][b]["E0"] * md["U"] * np.cos(np.deg2rad(md["sol_cenit"])) / np.pi for b in media}
    tau = {}
    tierra = limpio & np.isin(d["scl"], (4, 5))
    indices = np.flatnonzero(tierra)[::max(1, int(tierra.sum() // 1_000_000))]
    for b in media:
        x, y = boa[b].ravel()[indices].astype(float), toa[b].ravel()[indices].astype(float)
        bien = (x > .02) & (x < .6)
        x, y = x[bien], y[bien]
        pendiente = ((x-x.mean()) * (y-y.mean())).sum() / ((x-x.mean())**2).sum()
        masa_sol = 1 / np.cos(np.deg2rad(md["sol_cenit"]))
        masa_vista = 1 / np.cos(np.deg2rad(md["bandas"][b]["vista_cenit"]))
        tau[b] = pendiente**(masa_vista/(masa_sol+masa_vista))
    temperaturas = np.arange(400., 2500.5, .5)
    h, c, k = 6.62607015e-34, 299792458., 1.380649e-23
    sigma = 2 * np.pi**5 * k**4 / (15 * h**3 * c**2)
    radiancias = {}
    for b in media:
        inicio, fin, paso = md["bandas"][b]["srf_nm"]
        lam = np.arange(inicio, fin+paso/2, paso) * 1e-9
        pesos = np.asarray(md["bandas"][b]["srf"])
        espectro = 2*h*c*c / lam**5 / np.expm1(h*c/(k*lam*temperaturas[:, None])) * 1e-6
        radiancias[b] = (espectro * pesos).sum(1) / pesos.sum()
    cocientes = radiancias["B12"] / radiancias["B11"]
    exceso = {b: (toa[b][posiciones]-media[b]) * factores[b] / tau[b] for b in media}
    ruido = {b: dispersion[b] * factores[b] / tau[b] for b in media}
    s11, s12 = sat["B11"][posiciones], sat["B12"][posiciones]
    ve11, ve12 = exceso["B11"] > 3*ruido["B11"], exceso["B12"] > 3*ruido["B12"]
    categorias = np.select([s11, s12 & ve11, s12, ve11 & ve12, ve12], [3, 2, 5, 1, 4], 0)
    categorias[~con_fondo] = -1
    t = np.full(len(categorias), np.nan)
    p = t.copy()
    candidatos = categorias == 1
    r = exceso["B12"][candidatos] / exceso["B11"][candidatos]
    t[candidatos] = np.interp(r, cocientes[::-1], temperaturas[::-1], left=np.nan, right=np.nan)
    p[candidatos] = exceso["B12"][candidatos] / np.interp(t[candidatos], temperaturas, radiancias["B12"])
    t[p > 1] = np.nan
    grupos, _ = ndi.label(ndi.binary_dilation(fuego, iterations=3), np.ones((3, 3)))
    ids = grupos[posiciones]
    t_ref = np.full(t.shape, np.nanmedian(t))
    for grupo in np.unique(ids):
        valores = t[ids == grupo]
        valores = valores[np.isfinite(valores)]
        if valores.size >= 5:
            # El método original almacena T en float32 antes de agrupar.
            t_ref[ids == grupo] = np.median(valores.astype(np.float32))

    def potencia(banda, emision, temp):
        return 400 * sigma * temp**4 * emision / np.interp(temp, temperaturas, radiancias[banda])

    def minima(banda, emision, limite):
        coef = np.minimum.accumulate(400 * sigma * temperaturas**4 / radiancias[banda])
        return emision * np.interp(limite, temperaturas, coef)

    estimada = np.full(t.shape, np.nan)
    cota = estimada.copy()
    estimada[candidatos] = cota[candidatos] = 400 * sigma * t[candidatos]**4 * p[candidatos]
    for categoria in (2, 3, 4, 5):
        sel = categorias == categoria
        banda = "B11" if categoria in (2, 3) else "B12"
        if categoria == 3:
            limite = np.full(sel.sum(), 2500.)
        else:
            denominador = exceso["B11"][sel] if categoria == 2 else 3 * ruido["B11"][sel]
            limite = np.interp(exceso["B12"][sel]/denominador, cocientes[::-1], temperaturas[::-1])
        cota[sel] = minima(banda, exceso[banda][sel], limite)
        estimada[sel] = potencia(banda, exceso[banda][sel], np.minimum(t_ref[sel], limite))

    # Comprobación de 2σ: el umbral de clasificación y el de la cota deben coincidir.
    dl_dos = {b: exceso[b][con_fondo] * tau[b] for b in media}
    sd_dos = {b: ruido[b][con_fondo] * tau[b] for b in media}
    cat_dos = an.it.clasificar(dl_dos["B11"], dl_dos["B12"], sd_dos["B11"], sd_dos["B12"],
                              s11[con_fondo], s12[con_fondo], 2.)
    tab_aux = {"T": temperaturas, **radiancias, "R": cocientes}
    # 3·(2σ/3) = 2σ: referencia equivalente usando el umbral por defecto de la función.
    _, estimada_dos, minima_dos, _ = an.frp_por_categoria(cat_dos, dl_dos, {b: v*2/3 for b, v in sd_dos.items()},
                                                        tab_aux, (tau["B11"], tau["B12"]), t_ref[con_fondo])

    # Diagnóstico del hueco: fondo mediano del mismo grupo con fondo; nunca se rellena el mapa oficial.
    fondo_supuesto, dispersion_supuesta = {}, {}
    for b in media:
        fondo_supuesto[b] = np.full(t.shape, np.nanmedian(media[b]))
        dispersion_supuesta[b] = np.full(t.shape, np.nanmedian(dispersion[b]))
        for grupo in np.unique(ids):
            disponibles = (ids == grupo) & con_fondo
            if disponibles.any():
                fondo_supuesto[b][ids == grupo] = np.median(media[b][disponibles])
                dispersion_supuesta[b][ids == grupo] = np.median(dispersion[b][disponibles])
    sin_fondo = ~con_fondo
    dl_sup = {b: (toa[b][posiciones][sin_fondo]-fondo_supuesto[b][sin_fondo]) * factores[b] for b in media}
    sd_sup = {b: dispersion_supuesta[b][sin_fondo] * factores[b] for b in media}
    cat_sup = an.it.clasificar(dl_sup["B11"], dl_sup["B12"], sd_sup["B11"], sd_sup["B12"], s11[sin_fondo], s12[sin_fondo])
    tab_sup = {"T": temperaturas, **radiancias, "R": cocientes}
    _, omitida, omitida_minima, _ = an.frp_por_categoria(cat_sup, dl_sup, sd_sup, tab_sup,
                                                        (tau["B11"], tau["B12"]), t_ref[sin_fondo])
    sensibilidad_omitida = {}
    for delta in (-100., 100.):
        _, potencia_sup, _, _ = an.frp_por_categoria(cat_sup, dl_sup, sd_sup, tab_sup,
                                                   (tau["B11"], tau["B12"]), t_ref[sin_fondo] + delta)
        sensibilidad_omitida[str(int(delta))] = float(np.nansum(potencia_sup)*1e-6)
    snr = exceso["B11"] / ruido["B11"]
    cerca = ndi.binary_dilation(sat["B11"] | sat["B12"], iterations=2)[posiciones]
    selecciones = {"snr_3_5": (snr >= 3) & (snr < 5),
                   "snr_10_lejos_2px": (snr >= 10) & ~cerca,
                   "cerca_2px": cerca, "lejos_2px": ~cerca}
    diagnostico_ruido = {}
    for nombre, seleccion in selecciones.items():
        valores = t[seleccion & np.isfinite(t)]
        diagnostico_ruido[nombre] = {"n": len(valores),
                                     "T_p50_p95_K": np.percentile(valores, [50, 95]).tolist() if len(valores) else None}
    salida = {
        "pixeles_fuego": int(fuego.sum()), "con_fondo": int(con_fondo.sum()), "sin_fondo": int(sin_fondo.sum()),
        "sin_fondo_saturados_B12": int((sin_fondo & s12).sum()),
        "categorias_con_fondo": {str(i): int((categorias == i).sum()) for i in range(6)},
        "dozier_validos": int(np.isfinite(t).sum()), "T_p25_p50_p75_K": np.nanpercentile(t, [25, 50, 75]).tolist(),
        "dozier_MW": float(np.nansum(estimada[candidatos])*1e-6),
        "estimada_MW": float(np.nansum(estimada)*1e-6), "minima_MW": float(np.nansum(cota)*1e-6),
        "dos_sigma_estimada_MW": float(np.nansum(estimada_dos)*1e-6),
        "dos_sigma_minima_MW": float(np.nansum(minima_dos)*1e-6),
        "diagnostico_snr_y_distancia": diagnostico_ruido,
        "fondo_supuesto_sin_fondo_rho_p25_p50_p75": {b: np.percentile(fondo_supuesto[b][sin_fondo], [25, 50, 75]).tolist() if sin_fondo.any() else None for b in media},
        "T_supuesta_sin_fondo_K_p25_p50_p75": np.percentile(t_ref[sin_fondo], [25, 50, 75]).tolist() if sin_fondo.any() else None,
        "categorias_sin_fondo_supuesto": {str(i): int((cat_sup == i).sum()) for i in range(6)},
        "FRP_omitida_supuesto_MW": float(np.nansum(omitida)*1e-6),
        "FRP_omitida_saturados_B12_supuesto_MW": float(np.nansum(omitida[s12[sin_fondo]])*1e-6),
        "FRP_omitida_minima_condicional_MW": float(np.nansum(omitida_minima)*1e-6),
        "FRP_omitida_T_ref_mas_delta_K_MW": sensibilidad_omitida,
        "limpios_por_SCL": {str(int(v)): int(n) for v, n in zip(*np.unique(d["scl"][limpio], return_counts=True))},
    }
    longitud = longitud_frente(fuego)
    salida["longitud_esqueleto_m"] = longitud
    salida["radiativa_s2_kW_m"] = salida["estimada_MW"] * 1000 / longitud
    imagen_frp = np.zeros(fuego.shape)
    imagen_frp[posiciones] = np.nan_to_num(estimada)
    # La comparación usa la agregación original; la FRP ha sido calculada de forma independiente.
    capas = {"d": d, "m": fuego, "frp_est": imagen_frp,
             "frp_cota": np.zeros(fuego.shape)}
    externo, celdas = an.contraste_externo(capas, escena, ruta=DATOS / "frp-externa/pixeles.csv")
    salida["externo"] = {}
    for fuente, valores in celdas.items():
        x, y = valores["externa"], valores["estimada"]
        salida["externo"][fuente] = {
            "n_celdas": len(x), "spearman": float(spearmanr(x, y).statistic),
            "IC95_spearman_pares": intervalo_spearman(x, y),
            "IC95_spearman_255_pares": intervalo_spearman(x, valores["n_255"]),
            "radiativa_kW_m": externo[fuente]["frp_externa_MW"] * 1000 / longitud,
            "Byram_supuesto_015_020_kW_m": [externo[fuente]["frp_externa_MW"] * 1000 / longitud / f for f in (.20, .15)],
        }
    return salida


def main():
    inicio = perf_counter()
    filas = {}
    for escena in an.ESCENAS:
        filas[escena] = recalcular(escena)
        print(escena, json.dumps(filas[escena], ensure_ascii=False), flush=True)
    ruta = AQUI / "resultados.json"
    resultados = json.loads(ruta.read_text())
    resultados["revision_R15"] = filas
    ruta.write_text(json.dumps(resultados, indent=1, ensure_ascii=False))
    print(f"Duración: {perf_counter()-inicio:.2f} s")


if __name__ == "__main__":
    main()
