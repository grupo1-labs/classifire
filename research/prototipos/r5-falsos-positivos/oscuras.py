# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""R05, familia «oscuras»: agua, sombras topográficas y suelos oscuros. Ahí B8A y B12 son pequeños y el NBR es un
cociente de números pequeños y ruidosos. Catálogo de sus falsos positivos del área quemada y filtros medidos, también
a 60 m (la descarga por defecto real, R12), con la zona gris de evaluar() y los umbrales movidos un ±20 %.

Uso (desde la raíz del repo; unos minutos):
    uv run research/prototipos/r5-falsos-positivos/oscuras.py     # autocomprobación y resultados_oscuras.json
"""

import json
import math
import sys
from datetime import datetime
from functools import cache
from types import SimpleNamespace

import numpy as np
import rasterio
from pyproj import Transformer
from scipy import ndimage as ndi

from comun import (AQUI, ENTRADAS, ENTRADAS_60, EVENTOS, PREVIA, S2, asignar, aux, contexto, escena, escenarios,
                   evaluar, fuera_de_ems, medir, nd, quemado_nbr, reducir, verdad)

PX = 20.0  # m, la malla de bandas.tif y de los auxiliares
SUMA_MIN = 0.1  # B8A + B12 por debajo: el NBR no significa nada. Ajustado en 24jul (0 px de TP), validado en 26jul
COS_I_BAJO = 0.6  # iluminación directa < 2/3 de la de un llano con el sol a 65° (cos 25° = 0,91)
CLASES_COS_I = (0.6, 0.7, 0.8, 0.9)


def _cos_i(z, azimut, elevacion):
    """Coseno del ángulo entre el sol y la normal del terreno: 1 de cara al sol, ≤ 0 en sombra propia. En float64:
    np.polyfit sobre float32 sale mal condicionada."""
    gy, gx = np.gradient(np.asarray(z, np.float64), PX)  # las filas crecen hacia el sur
    tz, az = math.radians(90 - elevacion), math.radians(azimut)
    return (math.cos(tz) - math.sin(tz) * (gx * math.sin(az) - gy * math.cos(az))) / np.sqrt(1 + gx**2 + gy**2)


def sol(c):
    return aux(c.zona).sol[c.escena.split("/")[1]]


def cos_i(c):
    s = sol(c)
    return _cos_i(aux(c.zona).mdt, s["azimut"], s["elevacion"])


def sombra_proyectada(z, azimut, elevacion):
    """Píxeles a los que otro relieve tapa el sol: se recorre el rayo hacia el sol de píxel en píxel."""
    di, dj = -math.cos(math.radians(azimut)), math.sin(math.radians(azimut))  # hacia el sol, en filas (sur) y columnas
    sube, (h, w) = math.tan(math.radians(elevacion)) * PX, z.shape  # m que sube el rayo por píxel recorrido
    out = np.zeros(z.shape, bool)
    for k in range(1, int((z.max() - z.min()) / sube) + 2):
        i, j = round(k * di), round(k * dj)
        aqui = (slice(max(-i, 0), h + min(-i, 0)), slice(max(-j, 0), w + min(-j, 0)))
        out[aqui] |= z[max(i, 0):h + min(i, 0), max(j, 0):w + min(j, 0)] > z[aqui] + math.hypot(i, j) * sube
    return out


def sol_en(t, lat, lon):
    """Elevación y azimut (°) del sol en t (UTC), con las ecuaciones de NOAA:
    https://gml.noaa.gov/grad/solcalc/solareqns.PDF"""
    g = 2 * math.pi / 365 * (t.timetuple().tm_yday - 1 + (t.hour + t.minute / 60 - 12) / 24)
    eq = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g)
                   - 0.040849 * math.sin(2 * g))
    de = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
          + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    h, la = math.radians((t.hour * 60 + t.minute + t.second / 60 + eq + 4 * lon) / 4 - 180), math.radians(lat)
    el = math.asin(math.sin(la) * math.sin(de) + math.cos(la) * math.cos(de) * math.cos(h))
    az = math.atan2(math.sin(h), math.cos(h) * math.sin(la) - math.tan(de) * math.cos(la))
    return math.degrees(el), (math.degrees(az) + 180) % 360


@cache
def _sombra(zona, nombre):
    s = aux(zona).sol[nombre.split("/")[1]]
    return sombra_proyectada(aux(zona).mdt, s["azimut"], s["elevacion"])


def identificar(c):
    """Subtipos de la familia en la malla de c. Mira las bandas completas, la SCL y WorldCover de su escena aunque la
    entrada sea un PNG, para que el catálogo sea el mismo en todas: solo etiqueta, no filtra."""
    e, wc = escena(c.escena), aux(c.zona).worldcover == 80
    r, swir_nulo = e.r, e.r["B12"] < 0.05  # el agua se bebe el SWIR; el 99 % de lo quemado de EMS pasa de 0,06
    agua = (wc & ((e.scl == 6) | swir_nulo)) | ((nd(r["B03"], r["B8A"]) > 0) & swir_nulo)
    oscuro = r["B8A"] + r["B12"] < SUMA_MIN
    # Sombra solo si la ladera, además de poco iluminada, sale oscura: los FP de las laderas norte son pasto seco
    # brillante (B8A + B12 ≈ 0,5, WorldCover 30), y alguno fuego activo el 26 jul; son de otras familias
    return {"agua": agua, "vaso_de_embalse": wc & ~agua,
            "sombra_topografica": ((cos_i(c) < COS_I_BAJO) | _sombra(c.zona, c.escena)) & oscuro,
            "suelo_oscuro": oscuro}


def catalogo(ev, entrada):
    """FP del área quemada repartidos entre los subtipos (ha): en el dominio de EMS, la parte de ellos a ≤ 1,5 px del
    borde de EMS (resolución, no física) y fuera de EMS. Y los píxeles de fuego activo fuera de EMS en cada uno."""
    c, t = contexto(ev, entrada), verdad(ev)
    tipos, fuera = identificar(c), fuera_de_ems(c.escena)
    fp = c.quemado & t["domain"] & ~t["burned"]
    borde = ndi.distance_transform_edt(~t["burned"]) <= 1.5
    en_ha = lambda m: {k: round(v * t["px_m"] ** 2 / 1e4, 1) for k, v in asignar(m, tipos).items()}  # noqa: E731
    return {"dentro_ha": en_ha(fp), "dentro_en_borde_ha": en_ha(fp & borde), "fuera_ha": en_ha(c.quemado & fuera),
            "fuego_fuera_px": {k: int((c.fuego & fuera & m).sum()) for k, m in tipos.items()}}


def por_iluminacion(ev, entrada):
    """Dominio, referencia, TP, FP, FN y FP fuera de EMS (ha) por clase de cos i con el sol de la escena."""
    c, t = contexto(ev, entrada), verdad(ev)
    k, dom, ref, q = np.digitize(cos_i(c), CLASES_COS_I), t["domain"], t["burned"], c.quemado
    fuera = fuera_de_ems(c.escena)
    capas = {"dominio": dom, "ref": dom & ref, "tp": q & dom & ref, "fp": q & dom & ~ref, "fn": ~q & dom & ref,
             "fuera": fuera, "fp_fuera": q & fuera}
    ha = {n: np.bincount(k[m], minlength=len(CLASES_COS_I) + 1) * t["px_m"] ** 2 / 1e4 for n, m in capas.items()}
    nombres = ["<0.6", "0.6-0.7", "0.7-0.8", "0.8-0.9", ">=0.9"]
    return {nm: {n: round(float(v[i]), 1) for n, v in ha.items()} for i, nm in enumerate(nombres)}


def agua_por_escena(zona="sierra-oeste-2026"):
    """Interior de los embalses de WorldCover (a > 60 m de la orilla) en cada escena: mediana de B8A y B12, px con
    B8A en el suelo de la descarga (ρ ≤ 0,0001: la L2A lo dio negativo) y fracción con NBR < −0,1."""
    interior, out = ndi.binary_erosion(aux(zona).worldcover == 80, iterations=3), {}
    for d in sorted(p for p in (S2 / zona).iterdir() if (p / "bandas.tif").exists()):
        with rasterio.open(d / "bandas.tif") as s:
            b = {n: s.read(i).astype(np.float32) / 1e4 for i, n in enumerate(s.descriptions, 1) if n in ("B8A", "B12")}
        m = interior & (b["B8A"] > 0) & (b["B12"] > 0)
        out[d.name] = {"px": int(m.sum()), "b8a_mediana": round(float(np.median(b["B8A"][m])), 4),
                       "b12_mediana": round(float(np.median(b["B12"][m])), 4),
                       "b8a_en_el_suelo": round(float(np.mean(b["B8A"][m] <= 1e-4)), 3),
                       "nbr_bajo_-0.1": round(float(np.mean(quemado_nbr(b)[m])), 3)}
    return out


def centro(e):
    """(lat, lon) del centro de una escena."""
    x, y = e.T * (e.shape[1] / 2, e.shape[0] / 2)
    lon, lat = Transformer.from_crs(e.crs, "EPSG:4326", always_xy=True).transform(x, y)
    return lat, lon


def sombra_por_fecha(ev="24jul"):
    """Cuándo importaría la sombra en esta escena: % de los píxeles válidos y del quemado de EMS en sombra propia
    (cos i ≤ 0) o proyectada, y con cos i < COS_I_BAJO, el día 15 de cada mes a la hora de paso de la escena y a
    otras horas del día del evento."""
    nombre = EVENTOS[ev][0]
    e, ref, z = escena(nombre), verdad(ev)["burned"], aux(nombre.split("/")[0]).mdt.astype(np.float32)
    (lat, lon), out = centro(e), []
    paso = datetime.fromisoformat(json.loads((S2 / nombre / "metadatos.json").read_text())["productos"][0]["hora_utc"])
    horas = [paso.replace(hour=h, minute=0) for h in (8, 10, 14, 16, 18)]
    for t in [paso.replace(month=m, day=15) for m in range(1, 13)] + horas:
        el, az = sol_en(t, lat, lon)
        ci = _cos_i(z, az, el)
        sombra = (ci <= 0) | sombra_proyectada(z, az, el)
        out.append({"momento_utc": t.isoformat()[:16], "elevacion": round(el, 1), "azimut": round(az, 1),
                    "sombra_pct": round(float(sombra[e.valid].mean() * 100), 3),
                    "sombra_en_quemado_pct": round(float(sombra[ref].mean() * 100), 3),
                    "cos_i_bajo_pct": round(float((ci[e.valid] < COS_I_BAJO).mean() * 100), 2)})
    return out


def relieve_l2a():
    """¿Trae ya la L2A el relieve corregido? Pendiente de la regresión de B8A y B12 frente a cos i, relativa a la
    media, en arbolado con vegetación según la SCL, lejos de EMSR900 y con pendiente > 5°. Una superficie lambertiana
    sin corregir daría ~1/media(cos i) ≈ +1,1; una corregida, ~0."""
    out = {}
    for ev, (nombre, _) in EVENTOS.items():
        c = contexto(ev, "bandas")
        gy, gx = np.gradient(aux(c.zona).mdt.astype(np.float32), PX)
        m = fuera_de_ems(nombre) & (c.scl == 4) & (aux(c.zona).worldcover == 10) & (np.hypot(gx, gy) > 0.0875)  # > 5°
        ci = cos_i(c)[m]
        out[ev] = {"px": int(m.sum())} | {b: {"r": round(float(np.corrcoef(ci, c.b[b][m])[0, 1]), 3), "pendiente_relativa":
                                              round(float(np.polyfit(ci, c.b[b][m], 1)[0] / c.b[b][m].mean()), 2)}
                                          for b in ("B8A", "B12")}
    return out


def scs_c(c):
    """B8A y B12 con la corrección SCS+C, ρ·(cos α·cos θz + C)/(cos i + C) (Soenen et al. 2005; fórmula comprobada
    en PMC13132225), con C = corte/pendiente de la regresión de cada banda frente a cos i en los píxeles no oscuros.
    Si la pendiente no es positiva, la banda ya no crece con la iluminación y se deja como está."""
    gy, gx = np.gradient(aux(c.zona).mdt.astype(np.float32), PX)
    ci, cos_tz = cos_i(c), math.cos(math.radians(90 - sol(c)["elevacion"]))
    m = c.valid & (c.b["B8A"] + c.b["B12"] >= SUMA_MIN)
    r = dict(c.b)
    for b in ("B8A", "B12"):
        pendiente, corte = np.polyfit(ci[m][::7], c.b[b][m][::7], 1)
        if pendiente > 0:
            r[b] = c.b[b] * ((cos_tz / np.sqrt(1 + gx**2 + gy**2) + corte / pendiente) / (ci + corte / pendiente))
    return r


def _agua_wc(c):
    return reducir(aux(c.zona).worldcover == 80, c.k)  # en la malla del contexto, también a 60 m


def _nbr_indefinido(c):
    return c.b["B8A"] + c.b["B12"] < SUMA_MIN


FILTROS = [  # f(c) devuelve lo que QUITA del detector de área quemada
    dict(nombre="ndwi_mcfeeters", aplica="quemado", necesita={"cinco"}, f=lambda c: nd(c.b["B03"], c.b["B8A"]) > 0),
    dict(nombre="ndwi_03", aplica="quemado", necesita={"cinco"}, f=lambda c: nd(c.b["B03"], c.b["B8A"]) > 0.3),
    dict(nombre="nbr_indefinido", aplica="quemado", necesita={"cinco"}, f=_nbr_indefinido),
    dict(nombre="mndwi_xu", aplica="quemado", necesita={"bandas"}, f=lambda c: nd(c.b["B03"], c.b["B11"]) > 0),
    dict(nombre="agua_scl", aplica="quemado", necesita={"bandas"}, f=lambda c: c.scl == 6),
    dict(nombre="sombra_scl", aplica="quemado", necesita={"bandas"}, f=lambda c: c.scl == 2),
    dict(nombre="agua_worldcover", aplica="quemado", necesita={"worldcover"}, f=_agua_wc),
    dict(nombre="agua_worldcover_y_nbr_indefinido", aplica="quemado", necesita={"cinco", "worldcover"},
         f=lambda c: _agua_wc(c) | _nbr_indefinido(c)),
    dict(nombre="cos_i_bajo", aplica="quemado", necesita={"mdt", "sol"}, f=lambda c: cos_i(c) < COS_I_BAJO),
    dict(nombre="scs_c", aplica="quemado", necesita={"cinco", "mdt", "sol"}, f=lambda c: ~quemado_nbr(scs_c(c))),
]

SENSIBILIDAD = [  # los umbrales de los filtros recomendados un ±20 %, y WorldCover con la imagen mal situada (escenario 2)
    *(dict(nombre=f"nbr_indefinido_{u}", aplica="quemado", necesita={"cinco"},
           f=lambda c, u=u: c.b["B8A"] + c.b["B12"] < u) for u in (0.08, 0.12)),
    *(dict(nombre=f"ndwi_{u}", aplica="quemado", necesita={"cinco"}, f=lambda c, u=u: nd(c.b["B03"], c.b["B8A"]) > u)
      for u in (0.24, 0.36)),
    *(dict(nombre=f"agua_worldcover_movido_{round(px * PX * math.sqrt(2))}m", aplica="quemado", necesita={"worldcover"},
           f=lambda c, px=px: reducir(np.roll(aux(c.zona).worldcover == 80, (px, px), (0, 1)), c.k)) for px in (1, 3)),
]


if __name__ == "__main__":
    z = np.zeros((20, 20), np.float32)
    z[15:] = 100  # meseta de 100 m al sur: con el sol del sur a 45° tapa los 4 px al norte de su borde
    assert sombra_proyectada(z, 180, 45)[:, 5].tolist() == [False] * 11 + [True] * 4 + [False] * 5
    assert not sombra_proyectada(z, 0, 45).any()
    rampa = -np.arange(20, dtype=np.float32)[:, None] * PX * math.tan(math.radians(30)) * np.ones((1, 20))
    assert np.allclose(_cos_i(rampa, 180, 60), 1, atol=1e-5)  # ladera sur de 30° con el sol del sur a 60°
    assert np.allclose(_cos_i(-rampa, 180, 60), 0.5, atol=1e-5)  # la ladera norte: cos 60°
    assert np.allclose(_cos_i(np.zeros((4, 4)), 123, 65), math.cos(math.radians(25)), atol=1e-6)
    assert _nbr_indefinido(SimpleNamespace(b={"B8A": np.array([0.01, 0.08]), "B12": np.array([0.03, 0.15])})).tolist() \
        == [True, False]
    suma = SimpleNamespace(b={"B8A": np.array([0.04, 0.05]), "B12": np.array([0.05, 0.06])})  # 0,09 y 0,11
    assert [f["f"](suma).tolist() for f in SENSIBILIDAD[:2]] == [[False, False], [True, True]]  # cada una con su umbral
    el, az = sol_en(datetime(2026, 6, 21, 12, 2), 40.0, 0.0)
    assert abs(el - 73.44) < 0.3 and abs(az - 180) < 3, (el, az)  # mediodía del solsticio a 40° N: 90 − 40 + 23,44
    if not (S2 / PREVIA).exists():
        sys.exit("autocomprobación OK (sin data/external: solo la parte sintética)")

    # La fórmula del sol frente al STAC de cada escena (que da la media de los centros de sus 4 teselas)
    lat, lon = centro(escena(EVENTOS["24jul"][0]))
    for nombre, s in aux("sierra-oeste-2026").sol.items():
        horas = [datetime.fromisoformat(p["hora_utc"])
                 for p in json.loads((S2 / "sierra-oeste-2026" / nombre / "metadatos.json").read_text())["productos"]]
        el, az = sol_en(horas[0] + (horas[-1] - horas[0]) / 2, lat, lon)
        assert abs(el - s["elevacion"]) < 0.5 and abs(az - s["azimut"]) < 2, (nombre, el, az, s)

    out = {"catalogo": {}, "iluminacion": {}}
    for ev in EVENTOS:
        for entrada in ("bandas", "png", "jpg90"):
            out["catalogo"].setdefault(ev, {})[entrada] = catalogo(ev, entrada)
            out["iluminacion"].setdefault(ev, {})[entrada] = por_iluminacion(ev, entrada)
            print(ev, entrada, json.dumps(out["catalogo"][ev][entrada], ensure_ascii=False))
    out["relieve_l2a"] = relieve_l2a()
    print("relieve", json.dumps(out["relieve_l2a"]))
    out["agua_por_escena"] = agua_por_escena()
    out["sombra_por_fecha"] = sombra_por_fecha()
    out["filtros"] = {f["nombre"]: {"aplica": f["aplica"], "necesita": sorted(f["necesita"]),
                                    "escenarios": list(escenarios(f["necesita"]))} for f in FILTROS}
    out["medidas"] = medir(FILTROS)
    # Escenarios 1 y 2 con la descarga por defecto real (R12: ~60 m/px por vecino más próximo; JPEG 92 y 4:2:0). Los
    # filtros miran cada píxel, sin tamaños ni distancias en px, así que a 60 m significan lo mismo que a 20 m
    out["medidas_60m"] = medir([f for f in FILTROS if f["necesita"] <= {"cinco", "worldcover"}], entradas=ENTRADAS_60)
    out["sensibilidad"] = medir(SENSIBILIDAD, entradas=ENTRADAS + ENTRADAS_60)
    # La corrección SCS+C también añade píxeles: el detector entero con las bandas corregidas, no solo lo que quita
    out["scs_c_completo"] = {ev: {en: evaluar(ev, quemado_nbr(scs_c(c := contexto(ev, en))) & c.valid)["quemado"]
                                  for en in ("bandas", "png", "jpg90")} for ev in EVENTOS}
    (AQUI / "resultados_oscuras.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for clave in ("medidas", "medidas_60m", "sensibilidad"):
        for ev, por_entrada in out[clave].items():
            for entrada, res in por_entrada.items():
                for nombre, r in res.items():
                    q = r["quemado"]
                    print(f"{ev} {entrada:6s} {nombre:34s} IoU {q['iou']:.4f} CE {q['ce']:.4f} OE {q['oe']:.4f} sin_borde"
                          f" {q['iou_sin_borde']:.4f} área {q['area_err_pct']:+.2f} % FP fuera {q['fp_fuera_ha']:7.1f} ha "
                          f"({q['fp_fuera_componentes']}) gris {q['gris_ha']:.1f} ha ({q['gris_en_quemado_ems_ha']:.1f} "
                          f"quemado EMS) {r.get('segundos', '')} s, quita {r.get('px_quitados', '')}")
    print("autocomprobación OK")
