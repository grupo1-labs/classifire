# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pyproj"]
# ///
"""R04: riesgo de expansión desde la situación de una imagen (fuego activo de Sentinel-2) y su validación con EMS.

Uso (desde la raíz del repo, después de calibrar.py, que deja el barrido de k en resultados.json; ~6 min):
    uv run research/prototipos/r4-propagacion/riesgo.py
Escribe riesgo.json (validación) y data/external/propagacion/riesgo_<intervalo>.npz (capas para las figuras).

Es el caso de uso de la app: el fuego activo que detectamos en la imagen siembra la propagación. Por eso k sale del
otro día con fuego de Sentinel-2 (24→25 ↔ 26→27), el que minimiza la pérdida de calibrar.py allí. Tres capas:
  - tiempo de llegada T0 (h) con el viento horario;
  - probabilidad modelada de alcance en H horas, p_H = P[T ≤ H], con el viento y k inciertos: un giro y un factor
    de velocidad del viento comunes a todas las horas y un factor de k, integrados con cuadratura de Gauss-Hermite
    de 3 nodos por variable (27 simulaciones, pesos positivos; propuesta del modelo de IA consultado). Desviaciones típicas: 25° y
    0,30 en log de velocidad (IFS frente a ERA5 en la zona, tardes del 24 al 28 jul con viento > 5 km/h) y la de
    log k entre los dos días con fuego (de resultados.json);
  - longitud de llama de cabeza a la hora de llegada (Byram), para la dificultad de extinción.
Evaluación retrospectiva al horizonte que EMS sí observa (de una delineación a la siguiente, ~23-25 h), en la zona
válida de ambas observaciones, sin quemar al empezar y a menos de 10 km de lo quemado: Brier frente a la frecuencia
final observada, y AUC frente a la distancia al perímetro inicial. El soporte usa información de la observación
posterior y la dispersión de k incluye el intervalo evaluado; no es una validación independiente.
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi
from scipy.stats import rankdata

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import calibrar as C  # noqa: E402
import modelo  # noqa: E402

SIGMA_GIRO = 25.0  # grados
SIGMA_LNV = 0.30
NODOS = np.array([-np.sqrt(3), 0.0, np.sqrt(3)])  # Gauss-Hermite de 3 puntos para una normal estándar
PESOS = np.array([1 / 6, 2 / 3, 1 / 6])
HORIZONTES = (3, 6, 12)  # h, además del de la delineación siguiente
RADIO_EVALUACION_M = 10_000


def filas_fuego(res, nombre, variante):
    return [f for f in res["barrido"] if f["intervalo"] == nombre and f["variante"] == variante and f["modo"] == "fuego"
            and f["n_vecinos"] == 16 and f["waf"] == C.WAF and np.isfinite(f["dist_media_m"])]


def k_transferido(res, iv, variante):
    """k que minimiza la pérdida de calibrar.py en el otro día con fuego de Sentinel-2."""
    otro = next(j for j in C.INTERVALOS if j["fuego"] and j["nombre"] != iv["nombre"])
    return min(filas_fuego(res, otro["nombre"], variante), key=C.perdida)["k"]


def sigma_lnk(res):
    """Dispersión descriptiva de ambos días; incluye el evaluado y no permite validación independiente."""
    ks = [min(filas_fuego(res, iv["nombre"], "completo (MFE)"), key=C.perdida)["k"] for iv in C.INTERVALOS
          if iv["fuego"]]
    return float(np.std(np.log(ks), ddof=1))


def llama_a_la_llegada(datos, iv, k, llegada):
    """Longitud de llama de cabeza (m) con las condiciones de la hora en que llega el fuego a cada celda."""
    t0 = C.horas(iv["t0"])
    out = np.full(llegada.shape, np.nan)
    malla, cod = datos.malla, datos.cod
    hora_llegada = np.floor(t0 + np.where(np.isfinite(llegada), llegada / 60, np.nan))
    for h in np.unique(hora_llegada[np.isfinite(hora_llegada)]):
        celdas = hora_llegada == h
        if not celdas.any():
            continue
        hora = C.hora_del_paso(iv, max(0.0, (h - t0) * 60))
        tabla = modelo.tabla_rothermel(np.unique(cod), datos.humedad(hora))
        u10, desde = datos.viento(hora)
        r, *_ = modelo.frente(tabla, cod, u10, desde, malla.pendiente, malla.subida, C.WAF, k)
        _, llama = modelo.intensidad(tabla, cod, r)
        out[celdas] = llama[celdas]
    return out


def brier(p, y, zona):
    zona = np.asarray(zona, bool)
    return float(np.mean((p[zona] - y[zona]) ** 2))


def auc(puntuacion, y, zona):
    """Probabilidad de que una celda que ardió puntúe más que una que no (Mann-Whitney, empates a medias)."""
    zona = np.asarray(zona, bool)
    s, o = puntuacion[zona], y[zona].astype(bool)
    r = rankdata(s)
    n1, n0 = o.sum(), (~o).sum()
    return float((r[o].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def fiabilidad(p, y, zona, cortes=(0, 0.05, 0.2, 0.4, 0.6, 0.8, 0.95, 1.0001)):
    zona = np.asarray(zona, bool)
    out = []
    for a, b in zip(cortes, cortes[1:]):
        m = zona & (p >= a) & (p < b)
        if m.any():
            out.append(dict(desde=a, hasta=min(b, 1.0), celdas=int(m.sum()), p_media=float(p[m].mean()),
                            frecuencia=float(y[m].mean())))
    return out


def main(carpeta_capas=None):
    carpeta_capas = C.D if carpeta_capas is None else Path(carpeta_capas)
    carpeta_capas.mkdir(parents=True, exist_ok=True)
    res = json.loads((AQUI / "resultados.json").read_text())
    datos = C.Datos()
    s_lnk = sigma_lnk(res)
    salida = {"sigma_giro_deg": SIGMA_GIRO, "sigma_lnv": SIGMA_LNV, "sigma_lnk": s_lnk,
              "radio_evaluacion_m": RADIO_EVALUACION_M, "casos": []}
    for iv in (i for i in C.INTERVALOS if i["fuego"]):
        k = k_transferido(res, iv, "completo (MFE)")
        k_iso = k_transferido(res, iv, "distancia")
        datos.cache.clear()
        t0, fin = C.simular(datos, iv, k)
        miembros = []
        for gi, wg in zip(NODOS, PESOS):
            for vi, wv in zip(NODOS, PESOS):
                for ki, wk in zip(NODOS, PESOS):
                    if gi == vi == ki == 0:
                        a = t0
                    else:
                        a, _ = C.simular(datos, iv, k * float(np.exp(s_lnk * ki)), giro=SIGMA_GIRO * gi,
                                         fvel=float(np.exp(SIGMA_LNV * vi)))
                    miembros.append((wg * wv * wk, a))
                datos.cache.clear()  # los campos de cada viento perturbado solo sirven para sus 3 valores de k
        iso, _ = C.simular(datos, iv, k_iso, "distancia")
        datos.cache.clear()
        # Los pesos son enteros/216: se restauran los empates que rompe la suma en coma flotante.
        prob = lambda h: np.rint(216 * sum(w * (a <= h) for w, a in miembros)) / 216  # noqa: E731
        antes = datos.perim[iv["antes"]]
        dist = ndi.distance_transform_edt(~antes) * C.RES
        zona = C.zona_valida(datos, iv) & ~antes & (dist <= RADIO_EVALUACION_M)
        y = (datos.perim[iv["despues"]] & ~antes).astype(float)
        base = float(y[zona].mean())
        p_h = prob(fin)
        llega = lambda a: np.where(np.isfinite(a), -a, -1e12)  # noqa: E731  (antes = más riesgo)
        puntos = {"climatologia": brier(np.full(y.shape, base), y, zona),
                  "determinista": brier((t0 <= fin).astype(float), y, zona),
                  "probabilista (27 miembros)": brier(p_h, y, zona),
                  "solo distancia": brier((iso <= fin).astype(float), y, zona)}
        caso = dict(intervalo=iv["nombre"], horizonte_h=fin / 60, k=k, k_solo_distancia=k_iso,
                    pronostico=C.metricas(datos, iv, t0, fin),
                    pronostico_solo_distancia=C.metricas(datos, iv, iso, fin),
                    celdas_evaluadas=int(zona.sum()), frecuencia_base=base, brier=puntos,
                    brier_skill={n: 1 - v / puntos["climatologia"] for n, v in puntos.items()},
                    auc={"tiempo de llegada": auc(llega(t0), y, zona), "probabilidad": auc(p_h, y, zona),
                         "tiempo de llegada, solo distancia": auc(llega(iso), y, zona),
                         "distancia al perímetro inicial": auc(-dist, y, zona)},
                    fiabilidad=fiabilidad(p_h, y, zona))
        salida["casos"].append(caso)
        print(json.dumps({c: caso[c] for c in ("intervalo", "k", "frecuencia_base", "brier", "brier_skill", "auc")},
                         ensure_ascii=False, indent=1), flush=True)
        llama = llama_a_la_llegada(datos, iv, k, t0)
        np.savez_compressed(carpeta_capas / f"riesgo_{iv['nombre'].replace('→', '-')}.npz", llegada_h=t0 / 60, llama_m=llama,
                            zona=zona, observado=y.astype(bool), antes=antes,
                            **{f"p_{h}h": prob(h * 60) for h in HORIZONTES}, p_siguiente=p_h)
    (AQUI / "riesgo.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
