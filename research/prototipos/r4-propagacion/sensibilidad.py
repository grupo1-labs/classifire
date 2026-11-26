# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pyproj"]
# ///
"""R04: dos comprobaciones contra los perímetros de EMS que deciden cosas del modelo (después de calibrar.py).

Uso (desde la raíz del repo; ~25 min): uv run research/prototipos/r4-propagacion/sensibilidad.py
Escribe sensibilidad.json.

1. Fuente de viento: ECMWF IFS (9 km, la de calibrar.py) frente a AROME-France HD (1,5 km), con el
   modelo completo y la siembra por defecto de cada intervalo: forma (área igualada) y pronóstico dejando uno fuera.
2. ¿Cuántos parámetros? Un segundo parámetro, el contraste de velocidad entre pasto (modelos 1-3) y combustible
   leñoso (4-13), log k_c = log k ± δ/2, solo se justifica si mejora la validación dejando un intervalo fuera
   (propuesta del modelo de IA consultado). Rejilla de k × δ con la misma pérdida que calibrar.py.
"""

import json
import sys
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import calibrar as C  # noqa: E402

DELTAS = (-0.7, 0.0, 0.7)  # log(k_pasto / k_leñoso)


def completar(datos, variante="completo (MFE)"):
    """Métricas de un k que no llegó a simularse en el barrido de un intervalo."""
    def f(iv, k):
        datos.cache.clear()
        return C.metricas(datos, iv, *C.simular(datos, iv, float(k), variante))
    return f


def barrido_viento(meteo):
    datos = C.Datos(meteo=meteo)
    filas = []
    for iv in C.INTERVALOS:
        filas += C.barrido(datos, iv, "completo (MFE)", C.modo_por_defecto(iv))
    for f in filas:
        f["meteo"] = meteo
    return filas, datos


def dejando_uno_fuera(filas, clave, completar=None):
    """Para cada intervalo, el valor de `clave` (k, o (k, δ)) que minimiza la pérdida media en los otros tres, y
    las métricas del intervalo excluido con ese valor: de la rejilla o, si allí no llegó a simularse (pasaba del
    tope de área), con `completar(iv, valor)`."""
    out = []
    for iv in C.INTERVALOS:
        candidatos = {}
        for f in filas:
            candidatos.setdefault(clave(f), {})[f["intervalo"]] = f
        mejor = min(candidatos.items(), key=lambda kv: np.mean(
            [C.perdida(kv[1][j["nombre"]]) if j["nombre"] in kv[1] and np.isfinite(kv[1][j["nombre"]]["dist_media_m"])
             else 2.0 for j in C.INTERVALOS if j is not iv]))
        fila = mejor[1].get(iv["nombre"]) or (completar(iv, mejor[0]) if completar else None)
        out.append(dict(intervalo=iv["nombre"], valor=mejor[0],
                        **({c: fila[c] for c in ("jaccard", "razon_area", "dist_media_m")} if fila else {})))
    return out


def mosaico():
    """3. Combustible: mosaico de mapas oficiales (CAM 2015 en Madrid, CLM 2016 en Toledo, MFE en Ávila y relleno
    con WorldCover; lo montó el investigador de combustible de R04 en data/external/propagacion/) frente al MFE solo.
    Se añade a sensibilidad.json."""
    import rasterio
    ruta = AQUI / "sensibilidad.json"
    res = json.loads(ruta.read_text()) if ruta.exists() else {}
    datos = C.Datos()
    with rasterio.open(C.D / "combustible_mosaico_investigador.tif") as s:
        datos.combustibles["mosaico"] = C.reducir(s.read(1).astype(int), como="moda")
    datos.cod = datos.combustibles["mosaico"]  # celdas sin combustible del propio mosaico
    C.VARIANTES["completo (mosaico oficial)"] = dict(combustible="mosaico", pendiente=True, viento=True)
    filas = []
    for iv in C.INTERVALOS:
        filas += C.barrido(datos, iv, "completo (mosaico oficial)", C.modo_por_defecto(iv))
    res["mosaico"] = dict(forma=[C.forma([f for f in filas if f["intervalo"] == iv["nombre"]]) for iv in C.INTERVALOS],
                          pronostico=dejando_uno_fuera(filas, lambda f: f["k"],
                                                       completar(datos, "completo (mosaico oficial)")),
                          barrido=filas)
    ruta.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print("mosaico", [(p["intervalo"], round(p.get("jaccard", float("nan")), 3)) for p in res["mosaico"]["pronostico"]])


def main():
    if "mosaico" in sys.argv[1:]:
        return mosaico()
    res = dict(viento={}, contraste={})
    guardar = lambda: (AQUI / "sensibilidad.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))  # noqa: E731
    # 1. fuente de viento
    for meteo in ("meteofrance_arome_france_hd",):
        filas, datos_m = barrido_viento(meteo)
        res["viento"][meteo] = dict(forma=[C.forma([f for f in filas if f["intervalo"] == iv["nombre"]])
                                           for iv in C.INTERVALOS],
                                    pronostico=dejando_uno_fuera(filas, lambda f: f["k"], completar(datos_m)),
                                    barrido=filas)
        guardar()
        print(meteo, [(p["intervalo"], round(p.get("jaccard", float("nan")), 3))
                      for p in res["viento"][meteo]["pronostico"]], flush=True)
    # 2. contraste pasto/leñoso (IFS, como calibrar.py)
    datos = C.Datos()
    pasto = (datos.cod >= 1) & (datos.cod <= 3)
    filas = []
    for delta in DELTAS:
        factor = np.where(pasto, np.exp(delta / 2), np.exp(-delta / 2))
        for iv in C.INTERVALOS:
            datos.cache.clear()
            for k in C.K_REJILLA:
                m = C.metricas(datos, iv, *C.simular(datos, iv, float(k), factor=factor))
                filas.append(dict(intervalo=iv["nombre"], k=float(k), delta=delta, **m))
                if m["razon_area"] > 3:
                    break
        guardar()
    con_delta = lambda iv, kd: C.metricas(datos, iv, *C.simular(datos, iv, kd[0], factor=np.where(  # noqa: E731
        pasto, np.exp(kd[1] / 2), np.exp(-kd[1] / 2))))
    res["contraste"] = dict(dos_parametros=dejando_uno_fuera(filas, lambda f: (f["k"], f["delta"]), con_delta),
                            un_parametro=dejando_uno_fuera([f for f in filas if f["delta"] == 0], lambda f: f["k"],
                                                           completar(datos)),
                            barrido=filas)
    guardar()
    for n in ("un_parametro", "dos_parametros"):
        print(n, [(p["intervalo"], p["valor"], round(p.get("jaccard", float("nan")), 3))
                  for p in res["contraste"][n]], flush=True)


if __name__ == "__main__":
    main()
