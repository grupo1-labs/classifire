# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pyproj"]
# ///
"""Recalcula la fila 24→25 y aísla el efecto de completar EMS con S2A, sin escribir en data/.

Uso desde la raíz, después de recalcular_revision.py:
    uv run research/prototipos/r4-propagacion/auditar_revision.py
Deja cifras actuales, conteos y contraste sin S2A en auditoria_revision.json.
"""

import json
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

import calibrar as C
import riesgo as R

AQUI = Path(__file__).resolve().parent


def soporte(datos, intervalo):
    """Reconstrucción explícita del dominio observable, sin usar las funciones de métricas."""
    zona = datos.ems[intervalo["despues"] + "/aoi"].copy()
    for producto in (intervalo["antes"], intervalo["despues"]):
        zona &= datos.ems[producto + "/huella"]
        if producto + "/no_analizado" in datos.ems:
            zona &= ~datos.ems[producto + "/no_analizado"]
    return zona


def conteos(datos, intervalo, llegada, fin):
    zona = soporte(datos, intervalo) & ~datos.perim[intervalo["antes"]]
    observado = datos.perim[intervalo["despues"]] & zona
    predicho = (llegada <= fin) & zona
    aciertos = int(np.count_nonzero(observado & predicho))
    sobran = int(np.count_nonzero(predicho & ~observado))
    faltan = int(np.count_nonzero(observado & ~predicho))
    return dict(aciertos=aciertos, sobran=sobran, faltan=faltan,
                jaccard=aciertos / (aciertos + sobran + faltan),
                razon_area=(aciertos + sobran) / (aciertos + faltan),
                exhaustividad=aciertos / (aciertos + faltan))


def auc_por_pares(puntuaciones, observado):
    positivos = puntuaciones[observado]
    negativos = np.sort(puntuaciones[~observado])
    menores = np.searchsorted(negativos, positivos, "left")
    hasta_empates = np.searchsorted(negativos, positivos, "right")
    return float(np.sum((menores + hasta_empates) / 2) / (positivos.size * negativos.size))


def perimetros_sin_s2a():
    """Mismas uniones e islas <100 ha de datos.py, omitiendo únicamente la ampliación con S2A."""
    salida = {}
    acumulado = None
    with np.load(C.D / "ems.npz") as ems:
        for numero in range(5):
            producto = f"AOI03_DEL_M{numero}"
            quemado = ems[producto + "/quemado"].copy()
            if acumulado is not None:
                quemado |= acumulado
            etiquetas, numero_huecos = ndi.label(ndi.binary_fill_holes(quemado) & ~quemado)
            cuentas = np.bincount(etiquetas.ravel(), minlength=numero_huecos + 1)
            pequenos = cuentas * 0.04 < 100
            pequenos[0] = False
            quemado |= pequenos[etiquetas]
            salida[producto] = C.reducir(quemado, como="mayoria")
            acumulado = quemado
    return salida


def main():
    inicio = time.perf_counter()
    datos = C.Datos()
    res = json.loads((AQUI / "resultados.json").read_text())
    riesgo = json.loads((AQUI / "riesgo.json").read_text())
    intervalo = C.INTERVALOS[0]
    fila = {}
    for variante in ("completo (MFE)", "distancia"):
        k = R.k_transferido(res, intervalo, variante)
        datos.cache.clear()
        llegada, fin = C.simular(datos, intervalo, k, variante)
        fila[variante] = dict(k=k, **conteos(datos, intervalo, llegada, fin))
    fila["cociente_jaccard"] = fila["completo (MFE)"]["jaccard"] / fila["distancia"]["jaccard"]
    distancia = ndi.distance_transform_edt(~datos.perim[intervalo["antes"]]) * C.RES
    zona = soporte(datos, intervalo) & ~datos.perim[intervalo["antes"]] & (distancia <= 10000)
    observado = datos.perim[intervalo["despues"]][zona]
    with np.load(AQUI / "capas_revision/riesgo_24-25.npz") as capas:
        probabilidad = capas["p_siguiente"][zona]
    fila.update(celdas_evaluadas=int(zona.sum()),
                auc_probabilidad=auc_por_pares(probabilidad, observado),
                auc_distancia=auc_por_pares(-distancia[zona], observado),
                brier=float(np.mean((probabilidad - observado) ** 2)),
                brier_base=float(observado.mean() * (1 - observado.mean())))
    salida = dict(fila_24_25=fila, contribucion_s2a=[], sin_completar_s2a={})
    corregidos = datos.perim
    sin_s2a = perimetros_sin_s2a()
    for iv in C.INTERVALOS:
        valida = soporte(datos, iv)
        antes, despues = iv["antes"], iv["despues"]
        obs = corregidos[despues] & ~corregidos[antes] & valida
        sin = sin_s2a[despues] & ~sin_s2a[antes] & valida
        salida["contribucion_s2a"].append(dict(
            intervalo=iv["nombre"], ha_referencia_inicial_anadidas=int((corregidos[antes] & ~sin_s2a[antes]).sum()),
            ha_observadas_con_s2a=int(obs.sum()), ha_observadas_sin_s2a=int(sin.sum()),
            ha_etiquetas_distintas=int(np.count_nonzero(obs != sin))))
    datos.perim = sin_s2a
    entrenamiento = C.INTERVALOS[2]
    for variante in ("completo (MFE)", "distancia"):
        filas = C.barrido(datos, entrenamiento, variante, "fuego")
        mejor = min([f for f in filas if np.isfinite(f["dist_media_m"])], key=C.perdida)
        datos.cache.clear()
        llegada, fin = C.simular(datos, intervalo, mejor["k"], variante)
        salida["sin_completar_s2a"][variante] = dict(k=mejor["k"], **conteos(datos, intervalo, llegada, fin))
        print("sin S2A", variante, salida["sin_completar_s2a"][variante], flush=True)
    datos.perim = corregidos
    datos.cache.clear()
    salida["sigma_lnk"] = R.sigma_lnk(res)
    salida["coincide_riesgo_json"] = bool(np.isclose(fila["auc_probabilidad"], riesgo["casos"][0]["auc"]["probabilidad"]))
    (AQUI / "auditoria_revision.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(salida, ensure_ascii=False, indent=1), flush=True)
    print(f"auditoria: {time.perf_counter() - inicio:.1f} s", flush=True)


if __name__ == "__main__":
    main()
