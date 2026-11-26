# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pyproj"]
# ///
"""R04: calibración y validación del modelo con las delineaciones diarias de EMS de La Atalaya (AOI03, 24 → 28 jul).

Uso (desde la raíz del repo, después de datos.py; ~10 min):
    uv run research/prototipos/r4-propagacion/calibrar.py
Deja el detalle en resultados.json.

Para cada intervalo entre dos delineaciones se siembra el fuego a la hora de la primera (con el fuego activo de
Sentinel-2 si hay escena ese día, o con todo el perímetro si no), se propaga con el viento y la humedad horarios
(ECMWF IFS) y se compara lo que el modelo quema de nuevo con lo que EMS añade en la segunda. Dos modos:
  - "forma": se ajusta el factor de velocidad k para que el área nueva simulada iguale la observada; mide solo
    dónde crece el fuego, y permite comparar con modelos más simples (solo distancia, solo viento…).
  - "pronóstico": un único k calibrado en un intervalo y aplicado a los demás; mide también cuánto crece.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import modelo  # noqa: E402

D = Path("data/external/propagacion")
K = 5  # celdas de 20 m por lado: malla del modelo de 100 m
RES = 20.0 * K
INICIO_METEO = np.datetime64("2026-07-22T00:00")
HUMEDAD_VIVA = (0.30, 0.75)  # herbácea (curada) y leñosa a finales de julio; ver propagacion-y-riesgo.md
WAF = 0.4  # viento a media llama / viento a 6,1 m
# Hora UTC de la imagen de cada delineación (tabla source de EMS y metadatos de las escenas; ver R02)
# El 26 jul la referencia completada y la siembra reúnen S2B (11:10) y S2A (11:20): se usa el último minuto.
INTERVALOS = [
    dict(nombre="24→25", antes="AOI03_DEL_M0", despues="AOI03_DEL_M1", t0="2026-07-24T11:20", t1="2026-07-25T10:28",
         fuego=("2026-07-24_S2C",)),
    dict(nombre="25→26", antes="AOI03_DEL_M1", despues="AOI03_DEL_M2", t0="2026-07-25T10:28", t1="2026-07-26T11:20",
         fuego=()),
    dict(nombre="26→27", antes="AOI03_DEL_M2", despues="AOI03_DEL_M3", t0="2026-07-26T11:20", t1="2026-07-27T11:32",
         fuego=("2026-07-26_S2B", "2026-07-26_S2A")),
    dict(nombre="27→28", antes="AOI03_DEL_M3", despues="AOI03_DEL_M4", t0="2026-07-27T11:32", t1="2026-07-28T10:54",
         fuego=()),
]


# ---------- datos en la malla de 100 m ----------

def reducir(a, k=K, como="media"):
    ny, nx = (s // k * k for s in a.shape)
    b = a[:ny, :nx].reshape(ny // k, k, nx // k, k)
    if como == "media":
        return b.mean(axis=(1, 3))
    if como == "alguno":
        return b.any(axis=(1, 3))
    if como == "mayoria":
        return b.mean(axis=(1, 3)) >= 0.5
    if como == "moda":
        valores = np.unique(b)
        cuentas = np.stack([(b == v).sum(axis=(1, 3)) for v in valores])
        return valores[cuentas.argmax(0)]
    raise ValueError(como)


def combustible_wc(wc, dosel):
    """Modelo de Anderson (1982) solo con ESA WorldCover y la altura del dosel de ETH (lo que habría sin el MFE; se
    compara con él en la calibración)."""
    cod = np.zeros(wc.shape, int)
    alto = dosel >= 5
    cod[(wc == 10) & alto] = 7  # arbolado con sotobosque de matorral (pinar, encinar)
    cod[(wc == 10) & ~alto] = 6  # arbolado bajo o claro: matorral
    cod[wc == 20] = np.where(dosel[wc == 20] >= 3, 4, 6)  # matorral alto (jaral denso) / matorral
    cod[wc == 30] = np.where(dosel[wc == 30] >= 3, 2, 1)  # pasto con arbolado o matorral (dehesa) / pasto
    cod[np.isin(wc, (40, 90))] = 1  # rastrojo de cereal, humedal seco
    return cod  # 50 urbano, 60 suelo desnudo, 80 agua…: sin combustible


def combustible_mfe(mfe, wc):
    """Modelo de Rothermel/ICONA del Mapa Forestal de España (id_modcomb, los 13 de Anderson). Donde el MFE no lo da:
    cultivos y desarbolado sin modelo → 1 (rastrojo, pasto seco); artificial y agua → sin combustible; sin dato o sin
    polígono → el modelo más frecuente del propio MFE para esa clase de WorldCover en la zona."""
    mc, clase = mfe["id_modcomb"].astype(int), mfe["id_clamfe"]
    cod = np.where((mc >= 1) & (mc <= 13), mc, -1)
    cod[(mc == 0) & np.isin(clase, (140, 200))] = 1
    cod[(mc == 0) & np.isin(clase, (300, 500))] = 0
    validos = cod > 0
    for c in np.unique(wc):
        hay = validos & (wc == c)
        moda = np.bincount(cod[hay]).argmax() if hay.any() else 0
        cod[(cod < 0) & (wc == c)] = moda if c not in (50, 60, 80) else 0
    cod[wc == 80] = 0  # agua en WorldCover 2021 (embalses llenos): no arde aunque el MFE diga otra cosa
    return np.maximum(cod, 0)


class Datos:
    def __init__(self, meteo="ecmwf_ifs", n_vecinos=16):
        with rasterio.open(D / "mdt.tif") as s:
            z, self.transform20, self.crs = s.read(1), s.transform, s.crs
        wc = rasterio.open(D / "worldcover.tif").read(1)
        dosel = rasterio.open(D / "dosel.tif").read(1)
        dosel = np.where(dosel == 255, 0, dosel)
        self.z = reducir(np.where(z == -9999, np.nan, z))
        self.wc = reducir(wc, como="moda")
        self.dosel = reducir(dosel)
        mfe = np.load(D / "mfe.npz")
        self.mfe = {k: reducir(mfe[k], como="moda") for k in mfe.files}
        self.combustibles = {"mfe": reducir(combustible_mfe(mfe, wc), como="moda"),
                             "worldcover": reducir(combustible_wc(wc, dosel), como="moda")}
        self.cod = self.combustibles["mfe"]
        self.malla = modelo.Malla(np.nan_to_num(self.z, nan=np.nanmean(self.z)), RES, n_vecinos)
        ems = np.load(D / "ems.npz")
        self.ems = {k: reducir(ems[k], como="alguno" if k.endswith(("frentes", "llamas")) else "mayoria")
                    for k in ems.files}
        perim = np.load(D / "perimetros.npz")  # acumulados, sin islas pequeñas y el 26 jul completado (datos.py)
        self.perim = {k: reducir(perim[k], como="mayoria") for k in perim.files}
        fuego = np.load(D / "fuego.npz")
        self.fuego = {k: reducir(fuego[k], como="alguno") for k in fuego.files if not k.endswith("valido")}
        self._meteo(meteo)
        self.cache = {}

    def _meteo(self, nombre):
        m = json.loads((D / f"meteo_{nombre}.json").read_text())
        lats, lons = np.array(m["lats"]), np.array(m["lons"])
        h = lambda v: np.array([p["hourly"][v] for p in m["puntos"]], float)  # noqa: E731  (puntos, horas)
        ws, wd = h("wind_speed_10m"), h("wind_direction_10m")
        self.u, self.v = -ws * np.sin(np.radians(wd)), -ws * np.cos(np.radians(wd))  # hacia donde sopla
        self.temp, self.hr = h("temperature_2m"), h("relative_humidity_2m")
        ny, nx = self.z.shape
        t = self.transform20
        xs = t.c + (np.arange(nx) + 0.5) * RES
        ys = t.f - (np.arange(ny) + 0.5) * RES
        lon, lat = Transformer.from_crs(self.crs, "EPSG:4326", always_xy=True).transform(*np.meshgrid(xs, ys))
        paso = float(lats[1] - lats[0])  # 0,1° (IFS, ERA5) o 0,025° (AROME-HD)
        fi, fj = (lat - lats[0]) / paso, (lon - lons[0]) / paso
        i0 = np.clip(np.floor(fi).astype(int), 0, len(lats) - 2)
        j0 = np.clip(np.floor(fj).astype(int), 0, len(lons) - 2)
        di, dj = np.clip(fi - i0, 0, 1), np.clip(fj - j0, 0, 1)
        q = lambda i, j: i * len(lons) + j  # noqa: E731
        self._idx = np.stack([q(i0, j0), q(i0 + 1, j0), q(i0, j0 + 1), q(i0 + 1, j0 + 1)])
        self._w = np.stack([(1 - di) * (1 - dj), di * (1 - dj), (1 - di) * dj, di * dj])
        # shortcut: humedad del combustible muerto uniforme en el espacio (media de la zona); con el relieve de la
        # zona (400-2.200 m) conviene hacerla por celda si la calibración lo pide
        self.humedad_muerta = modelo.humedad_muerta(self.temp.mean(0), self.hr.mean(0))

    def viento(self, hora):
        """Viento a 10 m (km/h) y dirección de la que sopla (°) en cada celda a una hora fraccionaria."""
        h0 = int(np.clip(np.floor(hora), 0, self.u.shape[1] - 2))
        f = float(np.clip(hora - h0, 0, 1))
        u = sum(w * ((1 - f) * self.u[i, h0] + f * self.u[i, h0 + 1]) for w, i in zip(self._w, self._idx))
        v = sum(w * ((1 - f) * self.v[i, h0] + f * self.v[i, h0 + 1]) for w, i in zip(self._w, self._idx))
        return np.hypot(u, v), (np.degrees(np.arctan2(-u, -v)) + 360) % 360

    def humedad(self, hora):
        h = int(np.clip(round(hora), 0, len(self.humedad_muerta) - 1))
        return (*self.humedad_muerta[h], *HUMEDAD_VIVA)


def horas(t):
    return float((np.datetime64(t) - INICIO_METEO) / np.timedelta64(1, "h"))


def hora_del_paso(iv, tiempo):
    """Centro del paso que empieza en `tiempo` minutos: termina en la siguiente hora UTC o al final."""
    inicio = horas(iv["t0"]) + float(tiempo) / 60
    final = min(np.floor(inicio + 1e-9) + 1, horas(iv["t1"]))
    return (inicio + final) / 2


# ---------- simulación de un intervalo ----------

VARIANTES = {  # qué entra en la velocidad: combustible (uniforme = modelo 2 en todo lo que arde), pendiente, viento
    "distancia": dict(combustible="uniforme", pendiente=False, viento=False),
    "viento": dict(combustible="uniforme", pendiente=False, viento=True),
    "viento+pendiente": dict(combustible="uniforme", pendiente=True, viento=True),
    "completo (WorldCover)": dict(combustible="worldcover", pendiente=True, viento=True),
    "completo (MFE)": dict(combustible="mfe", pendiente=True, viento=True),
}


def modo_por_defecto(iv):
    return "fuego" if iv["fuego"] else "perimetro"


def siembra(datos, iv, modo):
    """Semillas (tiempo 0) y celdas cerradas (sin combustible o ya quemadas) al empezar el intervalo."""
    quemado = datos.perim[iv['antes']]
    if modo == "fuego" and iv["fuego"]:
        semillas = np.logical_or.reduce([datos.fuego[e] for e in iv["fuego"]])
    else:  # todo el perímetro arde
        semillas = quemado & ndi.binary_dilation(~quemado, np.ones((3, 3), bool))
    return semillas, (quemado & ~semillas) | (datos.cod == modelo.NO_COMBUSTIBLE)


def simular(datos, iv, k, variante="completo (MFE)", modo=None, waf=WAF, giro=0.0, fvel=1.0, factor=1.0):
    """Tiempos de llegada (min desde la delineación inicial) y duración del intervalo. `giro` (°) y `fvel` perturban
    el viento de todas las horas (conjunto de riesgo.py); `factor` multiplica la velocidad celda a celda (contraste
    entre familias de combustible de sensibilidad.py)."""
    var = VARIANTES[variante]
    semillas, cerrado = siembra(datos, iv, modo or modo_por_defecto(iv))
    t0, t1 = horas(iv["t0"]), horas(iv["t1"])
    cod = datos.combustibles.get(var["combustible"], np.where(datos.cod > 0, 2, 0))
    malla = datos.malla
    pend = malla.pendiente if var["pendiente"] else np.zeros_like(malla.pendiente)

    def campos(t):
        hora = hora_del_paso(iv, t)
        clave = (variante, waf, giro, fvel, round(hora, 4))
        if clave not in datos.cache:  # k solo escala la velocidad: se guarda con k = 1 para todo el barrido
            tabla = modelo.tabla_rothermel(np.unique(cod), datos.humedad(hora))
            u10, desde = datos.viento(hora) if var["viento"] else (np.zeros(cod.shape), np.zeros(cod.shape))
            datos.cache[clave] = modelo.frente(tabla, cod, u10 * fvel, (desde + giro) % 360, pend, malla.subida, waf)
        r, *resto = datos.cache[clave]
        return (r * k * factor, *resto)

    llegada = np.where(semillas, 0.0, np.inf)
    fin = (t1 - t0) * 60
    pasos = (np.ceil(t0) - t0) * 60 + 60 * np.arange(int(t1 - t0) + 2)  # en las horas en punto
    return modelo.propagar(malla, llegada, cerrado, fin, campos, pasos), fin


def zona_valida(datos, iv):
    """Soporte observable: AOI de la delineación posterior, huella de imagen de ambas y sin las zonas no analizadas
    de ninguna (humo o nubes: no se sabe si ardieron). No se exige el AOI de la anterior: el 25 jul EMS añade
    5.733 ha fuera del AOI del 24, y solo el 2,6 % tenía dNBR > 0,27 el 24 (frente al 89 % de lo ya quemado);
    era crecimiento real, no área quemada sin cartografiar."""
    e = datos.ems
    valida = e[f"{iv['despues']}/aoi"].copy()
    for p in (iv["antes"], iv["despues"]):
        valida &= e[f"{p}/huella"]
        if f"{p}/no_analizado" in e:
            valida &= ~e[f"{p}/no_analizado"]
    return valida


def auditoria_ems(ruta=D / "ems.npz"):
    """Coherencia de las delineaciones consecutivas de AOI03 a 20 m: área quemada de cada una, área nueva y área
    que "desaparece" (quemada en la primera y no en la segunda), en toda la malla y en el soporte común."""
    e, per = np.load(ruta), np.load(D / "perimetros.npz")
    ha = 0.04
    out = []
    for iv in INTERVALOS:
        a, b = e[f"{iv['antes']}/quemado"], e[f"{iv['despues']}/quemado"]
        pa, pb = per[iv["antes"]], per[iv["despues"]]
        comun = np.ones(a.shape, bool)
        for p in (iv["antes"], iv["despues"]):
            comun &= e[f"{p}/aoi"] & e[f"{p}/huella"]
            if f"{p}/no_analizado" in e.files:
                comun &= ~e[f"{p}/no_analizado"]
        na = e[f"{iv['despues']}/no_analizado"] if f"{iv['despues']}/no_analizado" in e.files else np.zeros_like(a)
        out.append(dict(intervalo=iv["nombre"], ha_antes=float(a.sum() * ha), ha_despues=float(b.sum() * ha),
                        ha_nueva=float((b & ~a).sum() * ha), ha_desaparece=float((a & ~b).sum() * ha),
                        ha_desaparece_bajo_no_analizado=float((a & ~b & na).sum() * ha),
                        ha_nueva_comun=float((b & ~a & comun).sum() * ha),
                        ha_desaparece_comun=float((a & ~b & comun).sum() * ha), ha_comun=float(comun.sum() * ha),
                        ha_nueva_corregida=float((pb & ~pa).sum() * ha)))
    return out


def _borde(m, valida):
    """Celdas de m que tocan una celda válida que no es m (los bordes de la zona válida no cuentan como frente)."""
    return m & valida & ndi.binary_dilation(~m & valida, np.ones((3, 3), bool))


def metricas(datos, iv, llegada, fin):
    """Área nueva simulada frente a la observada en la zona válida (Jaccard, precisión, exhaustividad, razón de
    áreas) y distancia entre perímetros (m): media simétrica y p95, medida desde las celdas de frente que no estaban
    ya en el perímetro inicial hasta el frente completo del otro (lo que no se mueve no diluye la medida)."""
    valida = zona_valida(datos, iv)
    antes = datos.perim[iv['antes']]
    despues = datos.perim[iv['despues']]
    obs = despues & ~antes & valida
    sim = (llegada <= fin) & ~antes & valida
    tp, fp, fn = (obs & sim).sum(), (~obs & sim).sum(), (obs & ~sim).sum()
    ha = RES**2 / 1e4
    fijo = _borde(antes, valida)
    bo, bs = _borde(antes | despues, valida), _borde(antes | (llegada <= fin), valida)
    d1 = ndi.distance_transform_edt(~bo)[bs & ~fijo] * RES
    d2 = ndi.distance_transform_edt(~bs)[bo & ~fijo] * RES
    d = np.concatenate([d1, d2])
    return dict(ha_obs=float(obs.sum() * ha), ha_sim=float(sim.sum() * ha), jaccard=float(tp / max(tp + fp + fn, 1)),
                precision=float(tp / max(tp + fp, 1)), recall=float(tp / max(tp + fn, 1)),
                razon_area=float(sim.sum() / max(obs.sum(), 1)),
                dist_media_m=float(0.5 * (d1.mean() + d2.mean())) if d1.size and d2.size else float("nan"),
                dist_p95_m=float(np.percentile(d, 95)) if d.size else float("nan"))


def perdida(m, lam=0.25, d_ref=1000.0):
    """Pérdida de calibración fijada antes de evaluar (propuesta del modelo de IA consultado): 1 − Jaccard + λ·min(d/d_ref, 1)."""
    return 1 - m["jaccard"] + lam * min(m["dist_media_m"] / d_ref, 1.0)


K_REJILLA = np.round(np.exp(np.linspace(np.log(0.03), np.log(10.0), 13)), 4)  # factor de velocidad, ×1,62 por paso


def barrido(datos, iv, variante, modo, waf=WAF, tope_area=3.0, guardar=None):
    """Métricas de un intervalo para la rejilla de k, de menor a mayor, hasta que el área simulada pasa de `tope_area`
    veces la observada (más arriba solo empeora y cada simulación es más lenta)."""
    datos.cache.clear()  # campos horarios de esta variante (~10 MB por hora): solo para este barrido
    filas = []
    for k in K_REJILLA:
        t = time.perf_counter()
        m = metricas(datos, iv, *simular(datos, iv, float(k), variante, modo, waf))
        filas.append(dict(intervalo=iv["nombre"], modo=modo, variante=variante, waf=waf,
                          n_vecinos=datos.malla.n_vecinos, k=float(k), segundos=time.perf_counter() - t, **m))
        if guardar:
            guardar()
        if m["razon_area"] > tope_area:
            break
    datos.cache.clear()
    return filas


def forma(filas):
    """Métricas interpoladas (en log k) donde el área simulada iguala a la observada."""
    for a, b in zip(filas, filas[1:]):
        if a["razon_area"] <= 1 <= b["razon_area"]:
            la, lb = np.log(max(a["razon_area"], 1e-6)), np.log(b["razon_area"])
            f = -la / (lb - la) if lb > la else 0.0
            out = {c: a[c] for c in ("intervalo", "modo", "variante", "waf", "n_vecinos")}
            out["k"] = float(np.exp(np.log(a["k"]) + f * (np.log(b["k"]) - np.log(a["k"]))))
            for c in ("jaccard", "precision", "recall", "dist_media_m", "dist_p95_m"):
                out[c] = float(a[c] + f * (b[c] - a[c]))
            return out
    return None


def elegir_k(tabla, entrenar, variante):
    """k de la rejilla que minimiza la pérdida media en los intervalos de entrenamiento (cada uno con su siembra
    por defecto; un k que no llegó a simularse en un intervalo, por pasar del tope de área, cuenta como pérdida 2)."""
    mejor = None
    for k in K_REJILLA:
        ps = []
        for iv in entrenar:
            fila = next((f for f in tabla if f["intervalo"] == iv["nombre"] and f["variante"] == variante
                         and f["modo"] == modo_por_defecto(iv) and f["n_vecinos"] == 16 and f["waf"] == WAF
                         and f["k"] == k), None)
            ps.append(perdida(fila) if fila and np.isfinite(fila["dist_media_m"]) else 2.0)
        if mejor is None or np.mean(ps) < mejor[1]:
            mejor = (float(k), float(np.mean(ps)))
    return mejor


def pronostico(datos, tabla, guardar):
    """Validación con un solo k elegido sin mirar el intervalo evaluado: dejando uno fuera y en orden temporal
    (entrenando solo con intervalos anteriores). Modelo completo frente a la referencia de solo distancia."""
    out = []
    esquemas = [("dejando uno fuera", iv, [j for j in INTERVALOS if j is not iv]) for iv in INTERVALOS]
    esquemas += [("temporal", iv, INTERVALOS[:i]) for i, iv in enumerate(INTERVALOS) if i > 0]
    for esquema, iv, entrenar in esquemas:
        for variante in ("completo (MFE)", "distancia"):
            k, p_entr = elegir_k(tabla, entrenar, variante)
            fila = next((f for f in tabla if f["intervalo"] == iv["nombre"] and f["variante"] == variante
                         and f["modo"] == modo_por_defecto(iv) and f["n_vecinos"] == 16 and f["waf"] == WAF
                         and f["k"] == k), None)
            if fila is None:
                datos.cache.clear()
                fila = metricas(datos, iv, *simular(datos, iv, k, variante))
            out.append(dict(esquema=esquema, intervalo=iv["nombre"], entrenado_con=[j["nombre"] for j in entrenar],
                            variante=variante, k=k, perdida_entrenamiento=p_entr,
                            **{c: fila[c] for c in ("jaccard", "precision", "recall", "razon_area", "dist_media_m",
                                                    "dist_p95_m", "ha_obs", "ha_sim")}))
            guardar()
            print(f"pronóstico {esquema:17s} {iv['nombre']} {variante:15s} k={k:.3f} J={fila['jaccard']:.3f} "
                  f"área×{fila['razon_area']:.2f} d={fila['dist_media_m']:.0f} m", flush=True)
    return out


def main():
    t = time.perf_counter()
    datos = Datos()
    print(f"datos: {time.perf_counter() - t:.1f} s; malla {datos.z.shape} a {RES:.0f} m", flush=True)
    res = dict(malla=dict(filas=int(datos.z.shape[0]), columnas=int(datos.z.shape[1]), res_m=RES), waf=WAF,
               humedad_viva=HUMEDAD_VIVA, k_rejilla=K_REJILLA.tolist(), auditoria_ems=auditoria_ems(), tiempos=[],
               barrido=[], forma=[], pronostico=[])
    guardar = lambda: (AQUI / "resultados.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))  # noqa: E731
    for iv in INTERVALOS:  # una simulación de cada intervalo con k = 0,4, campos horarios incluidos
        datos.cache.clear()
        t = time.perf_counter()
        simular(datos, iv, 0.4)
        res["tiempos"].append(dict(intervalo=iv["nombre"], segundos=time.perf_counter() - t))
    print("tiempos", res["tiempos"], flush=True)
    # todas las variantes donde hay fuego de Sentinel-2; con el perímetro, el modelo completo y la referencia
    trabajos = [(iv, v, "fuego", WAF) for iv in INTERVALOS if iv["fuego"] for v in VARIANTES]
    trabajos += [(iv, v, "perimetro", WAF) for iv in INTERVALOS for v in ("distancia", "completo (MFE)")]
    trabajos += [(INTERVALOS[0], "completo (MFE)", "fuego", w) for w in (0.2, 0.6)]
    for iv, variante, modo, waf in trabajos:
        filas = barrido(datos, iv, variante, modo, waf, guardar=guardar)
        res["barrido"] += filas
        f = forma(filas)
        if f:
            res["forma"].append(f)
            print(f"forma {iv['nombre']} {modo:9s} {variante:22s} waf={waf} k={f['k']:.3f} J={f['jaccard']:.3f} "
                  f"d={f['dist_media_m']:.0f} m", flush=True)
    datos32 = Datos(n_vecinos=32)  # ¿cambia algo el sesgo angular de 16 vecinos frente a 32?
    for iv in INTERVALOS:
        filas = barrido(datos32, iv, "completo (MFE)", modo_por_defecto(iv), guardar=guardar)
        res["barrido"] += filas
        f = forma(filas)
        if f:
            res["forma"].append(f)
            print(f"forma32 {iv['nombre']} k={f['k']:.3f} J={f['jaccard']:.3f} d={f['dist_media_m']:.0f} m", flush=True)
    res["pronostico"] = pronostico(datos, res["barrido"], guardar)
    guardar()


if __name__ == "__main__":
    main()
