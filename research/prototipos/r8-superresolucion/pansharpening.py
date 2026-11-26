# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "shapely>=2", "pyproj", "scikit-image", "matplotlib"]
# ///
"""R08 paso 3: pansharpening clásico de B8A, B11 y B12 a 10 m sobre los frentes del 24 jul.

Métodos (X = banda de 20 m; P = banda de 10 m que hace de pancromática; ↑ = subir a 10 m; P̃ = P bajada a 20 m
y subida igual que X):
  vecino       X↑ repitiendo cada píxel 2×2: la información de 20 m, sin más
  bilineal     X↑ bilineal: interpola, no añade detalle
  brovey_P     X↑ · P / P̃ (razón)
  hpf_P        X↑ + g·(P − P̃), g = σ(X)/σ(P) a 20 m (filtro paso alto con la ganancia de igualar histogramas)
  hpfreg_B08   igual, con g = cov(X, P)/var(P) a 20 m: la ganancia lleva el signo de la correlación
  mixto_B08    B08 de 10 m en lugar de B8A, y B11 y B12 bilineales (lo habitual para el NBR a 10 m)

Medidas:
  1. Protocolo de Wald: se degrada todo ×2 (10→20 m y 20→40 m), se afina 40→20 m y se compara con el 20 m real.
  2. Escala real (10 m): área y longitud del frente activo, área quemada frente a Copernicus EMS (AOI03_DEL_M0,
     dibujado a 10 m sobre la misma malla), frentes y llamas de EMS, y nitidez (gradiente medio).
  3. Tiempo de cada método, llevado a la escena entera a 10 m.

Uso (desde la raíz del repo, tras descargar_10m.py y el L1C de R03):
    uv run research/prototipos/r8-superresolucion/pansharpening.py     # ~2–4 min
Escribe resultados_pansharpening.json junto a este archivo.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
import shapely
from rasterio.windows import from_bounds
from scipy import ndimage as ndi
from skimage.measure import find_contours, perimeter
from skimage.morphology import skeletonize

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "r5-falsos-positivos"))
import r09_ref  # noqa: E402

D10 = Path("data/external/sentinel2-10m/sierra-oeste-2026/2026-07-24_S2C")
SATURADOS = Path("data/external/sentinel2-l1c/sierra-oeste-2026/2026-07-24_S2C/saturados.tif")
EMS = ["AOI03_DEL_M0"]
SWIR = ("B8A", "B11", "B12")
NBR_QUEMADO = -0.1  # detector de una fecha de R09 (metodologia-operativa.md §5)
ESCENA_10M_PX = 7728 * 5128  # bandas.tif (3864×2564 a 20 m) llevada a 10 m
EPS = 1e-4


# ---------- remuestreo ----------

def bajar(x):
    """Media de 2×2 (de 10 a 20 m, o de 20 a 40 m), como la vista general del COG."""
    h, w = x.shape[0] // 2 * 2, x.shape[1] // 2 * 2
    return x[:h, :w].reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3), dtype=np.float32)


def vecino(x):
    return np.repeat(np.repeat(x, 2, axis=0), 2, axis=1)


def bilineal(x):
    """×2 bilineal con los píxeles como áreas: el centro de 10 m k cae en (k + 0,5)/2 − 0,5 de la malla de 20 m."""
    return ndi.zoom(x, 2, order=1, mode="nearest", grid_mode=True)


# ---------- métodos: (X de 20 m, P de 10 m, píxeles limpios de 20 m) -> X a 10 m ----------

def m_vecino(x, pan, limpio):
    return {b: vecino(v) for b, v in x.items()}


def m_bilineal(x, pan, limpio):
    return {b: bilineal(v) for b, v in x.items()}


def m_brovey(x, pan, limpio):
    razon = pan / np.maximum(bilineal(bajar(pan)), EPS)
    return {b: bilineal(v) * razon for b, v in x.items()}


def m_hpf(x, pan, limpio):
    p20 = bajar(pan)
    alto = pan - bilineal(p20)
    return {b: bilineal(v) + ganancia(v, p20, limpio) * alto for b, v in x.items()}


def m_hpfreg(x, pan, limpio):
    p20 = bajar(pan)
    alto = pan - bilineal(p20)
    return {b: bilineal(v) + ganancia(v, p20, limpio, con_signo=True) * alto for b, v in x.items()}


def ganancia(x, pan, limpio, con_signo=False):
    """Sin muestras finitas o sin variación en la guía, no se inyecta detalle."""
    valido = np.asarray(limpio, dtype=bool) & np.isfinite(x) & np.isfinite(pan)
    if valido.sum() < 2 or pan[valido].std() == 0:
        return 0.0
    if con_signo:
        pc = pan[valido] - pan[valido].mean()
        return np.dot(x[valido] - x[valido].mean(), pc) / np.dot(pc, pc)
    return x[valido].std() / pan[valido].std()


def m_mixto(x, pan, limpio):
    return {"B8A": pan, "B11": bilineal(x["B11"]), "B12": bilineal(x["B12"])}


METODOS = {  # nombre: (función, pancromática)
    "vecino": (m_vecino, "B08"), "bilineal": (m_bilineal, "B08"),
    "brovey_B08": (m_brovey, "B08"), "brovey_B04": (m_brovey, "B04"),
    "hpf_B08": (m_hpf, "B08"), "hpf_B04": (m_hpf, "B04"),
    "hpfreg_B08": (m_hpfreg, "B08"), "mixto_B08": (m_mixto, "B08"),
}


# ---------- detección ----------

def regla_fuego(r12, r8a, sat12, escala=1):
    """regla_fuego_con_saturados de R01, con su crecimiento (2 pasos) y su tamaño mínimo (2 px) medidos en
    píxeles de 20 m: escala = 2 a 10 m conserva esas magnitudes nominales; la morfología discreta puede cambiar."""
    # Misma validación que _cociente_fuego de R01; NIR cero conserva el límite +∞.
    r12, r8a = np.asarray(r12), np.asarray(r8a)
    validos = np.isfinite(r12) & np.isfinite(r8a) & (r12 >= 0) & (r8a >= 0)
    q = np.full(r12.shape, np.inf)
    np.divide(r12, r8a, out=q, where=validos & (r8a > 0))
    q[~validos] = np.nan
    sat12 = np.asarray(sat12, dtype=bool)
    semillas = (((r12 >= 0.35) & (q >= 4)) | sat12) & validos
    candidatos = (((r12 >= 0.25) & (q >= 2)) | sat12) & validos
    fuego = ndi.binary_dilation(semillas, iterations=2 * escala, mask=candidatos) | semillas
    etiquetas, n = ndi.label(fuego, structure=np.ones((3, 3)))
    tamanos = ndi.sum(fuego, etiquetas, range(1, n + 1))
    return np.isin(etiquetas, 1 + np.flatnonzero(tamanos >= 2 * escala**2))


def nbr(x):
    r8a, r12 = np.asarray(x["B8A"]), np.asarray(x["B12"])
    suma = r8a + r12
    valido = np.isfinite(r8a) & np.isfinite(r12) & (r8a >= 0) & (r12 >= 0) & (suma > 0)
    return np.divide(r8a - r12, suma, out=np.full(suma.shape, np.nan), where=valido)


def limpios(fuego, scl, valido):
    """Suelo y vegetación sin fuego a 2 px: para las ganancias y los errores lejos del fuego."""
    return valido & ~ndi.binary_dilation(fuego, iterations=2) & np.isin(scl, (4, 5))


# ---------- medidas ----------

def longitud_esqueleto(mascara, px):
    """Metros de esqueleto: enlaces entre vecinos, 1 px en recto y √2 en diagonal, sin contar la diagonal de
    una esquina que ya cubren dos enlaces rectos."""
    s = skeletonize(mascara)
    rectos = np.count_nonzero(s[:, :-1] & s[:, 1:]) + np.count_nonzero(s[:-1, :] & s[1:, :])
    d1 = s[:-1, :-1] & s[1:, 1:] & ~s[:-1, 1:] & ~s[1:, :-1]
    d2 = s[:-1, 1:] & s[1:, :-1] & ~s[:-1, :-1] & ~s[1:, 1:]
    return px * (rectos + np.sqrt(2) * (np.count_nonzero(d1) + np.count_nonzero(d2)))


def perimetro_suave(mascara, px, tolerancia_m=20.0):
    """Metros de contorno a media altura, simplificado a 20 m: los escalones de la malla casi no cuentan."""
    contornos = find_contours(np.pad(np.asarray(mascara, dtype=bool), 1).astype(np.float32), 0.5)
    return sum(shapely.LineString(c * px).simplify(tolerancia_m).length for c in contornos)


def forma(mascara, px):
    mascara = np.asarray(mascara, dtype=bool)
    _, n = ndi.label(mascara, structure=np.ones((3, 3)))
    return {"area_ha": float(mascara.sum() * px**2 / 1e4), "grupos": int(n),
            "esqueleto_km": float(longitud_esqueleto(mascara, px) / 1e3),
            "perimetro_km": float(perimeter(mascara, neighborhood=4) * px / 1e3),
            "perimetro_suave_km": float(perimetro_suave(mascara, px) / 1e3)}


def comparar_mascaras(pred, ref, px):
    pred, ref = np.asarray(pred, dtype=bool), np.asarray(ref, dtype=bool)
    inter, union = np.count_nonzero(pred & ref), np.count_nonzero(pred | ref)
    fp, fr = forma(pred, px), forma(ref, px)
    def cambio(clave):
        return (fp[clave] / fr[clave] - 1) * 100 if fr[clave] else None
    return {"iou": inter / union if union else None, **{f"{k}_pred": v for k, v in fp.items()},
            "error_area_pct": cambio("area_ha"), "error_esqueleto_pct": cambio("esqueleto_km"),
            "error_perimetro_pct": cambio("perimetro_km"),
            "error_perimetro_suave_pct": cambio("perimetro_suave_km")}


def scc(a, b, m):
    """Correlación del detalle (laplaciano) entre a y b en m: 1 = el detalle añadido es el real."""
    return float(np.corrcoef(ndi.laplace(a)[m], ndi.laplace(b)[m])[0, 1])


def gradiente_medio(x, m, px):
    """Nitidez sin referencia: media de |∇x| en m, en reflectancia por 100 m."""
    gy, gx = np.gradient(x, px / 100)
    gradiente = np.hypot(gx, gy)
    valido = np.asarray(m, dtype=bool) & np.isfinite(gradiente)
    return float(np.mean(gradiente[valido])) if valido.any() else None


# ---------- experimento ----------

def leer():
    with rasterio.open(D10 / "b10m.tif") as s:
        b10 = {n: s.read(i).astype(np.float32) / 1e4 for i, n in enumerate(s.descriptions, 1)}
        t10, crs = s.transform, s.crs
    with rasterio.open(D10 / "b20m.tif") as s:
        b20 = {n: s.read(i) for i, n in enumerate(s.descriptions, 1)}
        t20, limites = s.transform, s.bounds
    with rasterio.open(SATURADOS) as s:
        v = from_bounds(*limites, transform=s.transform).round_offsets().round_lengths()
        sat = s.read(list(s.descriptions).index("B12") + 1, window=v).astype(bool)
    scl = b20.pop("SCL")
    b20 = {n: v.astype(np.float32) / 1e4 for n, v in b20.items()}
    valido10 = np.all([v > 0 for v in b10.values()], axis=0)
    valido20 = (scl > 0) & np.all([v > 0 for v in b20.values()], axis=0) & (bajar(valido10) == 1)
    return dict(b10=b10, b20=b20, sat=sat, scl=scl, valido10=valido10, valido20=valido20, t10=t10, t20=t20, crs=crs)


def wald(d):
    """Escala reducida: afinar 40→20 m con la pancromática a 20 m y comparar con el 20 m real."""
    b20, sat, scl, v20 = d["b20"], d["sat"], d["scl"], d["valido20"]
    h, w = sat.shape[0] // 2 * 2, sat.shape[1] // 2 * 2
    ref = {b: b20[b][:h, :w] for b in SWIR}
    sat, scl, v20 = sat[:h, :w], scl[:h, :w], v20[:h, :w]
    x40 = {b: bajar(ref[b]) for b in SWIR}
    p20 = {b: bajar(d["b10"][b])[:h, :w] for b in ("B04", "B08")}
    sat40 = vecino(bajar(sat.astype(np.float32)) > 0)  # el sensor a 40 m marcaría el bloque entero
    v40 = bajar(v20.astype(np.float32)) == 1
    v = v20 & vecino(v40)
    fuego_ref = regla_fuego(ref["B12"], ref["B8A"], sat) & v
    quemado_ref = (nbr(ref) < NBR_QUEMADO) & v
    limpio20 = limpios(fuego_ref, scl, v)
    limpio40 = limpios(bajar(fuego_ref.astype(np.float32)) > 0, scl[::2, ::2], v40)
    cerca = ndi.binary_dilation(fuego_ref, iterations=2) & v
    res = {}
    for nombre, (f, pan) in METODOS.items():
        x = f(x40, p20[pan], limpio40)
        fuego = regla_fuego(x["B12"], x["B8A"], sat40) & v
        res[nombre] = {
            "rmse_limpio": {b: float(np.sqrt(np.mean((x[b] - ref[b])[limpio20] ** 2))) for b in SWIR},
            "rmse_fuego": {b: float(np.sqrt(np.mean((x[b] - ref[b])[fuego_ref] ** 2))) for b in SWIR},
            "rmse_entorno": {b: float(np.sqrt(np.mean((x[b] - ref[b])[cerca] ** 2))) for b in SWIR},
            "scc_limpio": {b: scc(x[b], ref[b], limpio20) for b in SWIR},
            "scc_fuego": {b: scc(x[b], ref[b], fuego_ref) for b in SWIR},
            "scc_entorno": {b: scc(x[b], ref[b], cerca) for b in SWIR},
            "fuego": comparar_mascaras(fuego, fuego_ref, 20.0),
            "quemado": comparar_mascaras((nbr(x) < NBR_QUEMADO) & v, quemado_ref, 20.0),
        }
    corr = {f"{b}~{p}": float(np.corrcoef(ref[b][limpio20], p20[p][limpio20])[0, 1]) for b in SWIR for p in p20}
    return {"n_fuego_20m": int(fuego_ref.sum()), "n_entorno_20m": int(cerca.sum()),
            "correlacion_swir_pan_20m_limpio": corr, "metodos": res}


def verdad_ems(transform, crs, valido):
    r09_ref.case_grid = lambda *a, **k: (transform, crs, valido.shape)  # la malla es la nuestra, no la de un caso
    return r09_ref.ems_ground_truth(None, EMS, valido)


def contra_ems(fuego, quemado, verdad):
    return {"quemado": r09_ref.burned_area_metrics(quemado, verdad),
            "frente": r09_ref.active_front_metrics(fuego, verdad),
            "llamas": r09_ref.hotspot_metrics(fuego, verdad)}


def escala_real(d):
    """10 m: frente activo y área quemada de cada método, frente a la regla a 20 m y a EMS."""
    b10, b20, sat, v10, v20 = d["b10"], d["b20"], d["sat"], d["valido10"], d["valido20"]
    ems10, ems20 = verdad_ems(d["t10"], d["crs"], v10), verdad_ems(d["t20"], d["crs"], v20)
    fuego20 = regla_fuego(b20["B12"], b20["B8A"], sat) & v20
    quemado20 = (nbr(b20) < NBR_QUEMADO) & v20
    base = {"fuego": forma(fuego20, 20.0), "fuego_repetido_a_10m": forma(vecino(fuego20), 10.0),
            "ems_a_20m": contra_ems(fuego20, quemado20, ems20),
            "ems_a_10m": contra_ems(vecino(fuego20), vecino(quemado20), ems10),
            "dominio_ems_ha": {"20m": float(ems20["domain"].sum() * 0.04), "10m": float(ems10["domain"].sum() * 0.01)},
            "quemado_ems_ha": {"20m": ems20["a_ref_ha"], "10m": ems10["a_ref_ha"]}}
    limpio20 = limpios(fuego20, d["scl"], v20)
    cerca = vecino(ndi.binary_dilation(fuego20, iterations=10)) & v10  # 200 m alrededor del fuego
    sat10 = vecino(sat)
    res, mascaras = {}, {}
    for nombre, (f, pan) in METODOS.items():
        x = f({b: b20[b] for b in SWIR}, b10[pan], limpio20)
        fuego = regla_fuego(x["B12"], x["B8A"], sat10, escala=2) & v10
        mascaras[nombre] = fuego
        res[nombre] = {"fuego": forma(fuego, 10.0),
                       "fuego_frente_a_20m": comparar_mascaras(fuego, vecino(fuego20), 10.0),
                       "ems": contra_ems(fuego, (nbr(x) < NBR_QUEMADO) & v10, ems10),
                       "nitidez_B12": gradiente_medio(x["B12"], cerca, 10.0),
                       "nitidez_nbr": gradiente_medio(nbr(x), cerca, 10.0)}
    return {"base_20m": base, "metodos": res}, mascaras


def cronometrar(d, repeticiones=3):
    """Segundos de cada método (solo el remuestreo) y de la regla de fuego, en la ventana y en la escena entera."""
    b10, b20, sat, v20 = d["b10"], d["b20"], d["sat"], d["valido20"]
    x = {b: b20[b] for b in SWIR}
    limpio20 = limpios(regla_fuego(b20["B12"], b20["B8A"], sat) & v20, d["scl"], v20)
    a_escena = ESCENA_10M_PX / b10["B08"].size

    def medir(paso):
        s = []
        for _ in range(repeticiones):
            t0 = time.perf_counter()
            paso()
            s.append(time.perf_counter() - t0)
        return {"s_ventana": float(np.median(s)), "s_escena_10m": float(np.median(s) * a_escena)}

    t = {nombre: medir(lambda f=f, pan=pan: f(x, b10[pan], limpio20)) for nombre, (f, pan) in METODOS.items()}
    xs, sat10 = m_brovey(x, b10["B08"], limpio20), vecino(sat)
    t["regla_fuego_20m"] = medir(lambda: regla_fuego(b20["B12"], b20["B8A"], sat))
    t["regla_fuego_10m"] = medir(lambda: regla_fuego(xs["B12"], xs["B8A"], sat10, escala=2))
    t["px_ventana_10m"] = int(b10["B08"].size)
    return t


def main():
    d = leer()
    salida = {"ventana_px_10m": list(d["valido10"].shape), "wald": wald(d)}
    print(json.dumps(salida["wald"], indent=1, ensure_ascii=False), flush=True)
    salida["escala_real"], _ = escala_real(d)
    print(json.dumps(salida["escala_real"], indent=1, ensure_ascii=False), flush=True)
    salida["tiempos"] = cronometrar(d)
    print(json.dumps(salida["tiempos"], indent=1), flush=True)
    (AQUI / "resultados_pansharpening.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
