# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""R05, familia «suelo»: suelo desnudo, cultivos cosechados, pastos agostados y urbano. Es lo que ya no tenía
vegetación verde antes del incendio y en verano da NBR bajo: la mayor fuente de falsos positivos del área quemada.

Uso (desde la raíz del repo; ~17 min en la máquina compartida, con carga 8–9 en 8 núcleos):
    uv run research/prototipos/r5-falsos-positivos/suelo.py
Escribe resultados_suelo.json junto a este archivo: catálogo, ajuste de umbrales, sensibilidad al encuadre y a los
umbrales (±20 %) y filtros medidos a 20 y a 60 m, con la zona gris de comun.evaluar.
"""

import json
import time
from types import SimpleNamespace

import numpy as np
from pyproj import Transformer
from scipy import ndimage as ndi

from comun import (AQUI, ENTRADAS, ENTRADAS_60, EVENTOS, PREVIA, asignar, aux, componentes, contexto, escena,
                   evaluar, fuera_de_ems, medir, nbr, nd, previa, reducir, verdad)


def brillo(b):
    """Reflectancia visible media: el carbón y la ceniza son oscuros; el suelo y el rastrojo, claros."""
    return (b["B02"] + b["B03"] + b["B04"]) / 3


def mirbi(b):
    """Trigg y Flasse 2001: sube al quemar porque B12 crece frente a B11."""
    return 10 * b["B12"] - 9.8 * b["B11"] + 2


def nbr2(b):
    """(B11 − B12) / (B11 + B12): el suelo y la hierba seca dan valores altos, lo quemado bajos."""
    return nd(b["B11"], b["B12"])


# Ajustados en 24jul con bandas: el umbral más agresivo que quita ≤ 1 % de lo quemado bien detectado (TP),
# redondeado hacia el lado que quita menos. __main__ los recalcula en los dos eventos ("ajuste" del JSON).
AJUSTE = {"brillo_visible": 0.143, "nir_alto": 0.184, "ndvi_alto": 0.430, "swir_rojo_bajo": 1.246,
          "mirbi_bajo": 1.664, "nbr2_alto": 0.083, "swir1_alto": 0.383, "rojizo": 0.042}


CARBON_ROJO = 0.10  # ρ rojo del punto de convergencia del carbón del BAI (Martín 1998; Chuvieco et al. 2002)


def ref_brillo(v, valid):
    """Media de la escena, como la media de tesela de Roteta et al. 2019, sin bajar del rojo del carbón: en un
    recorte casi todo quemado la media cae y el filtro se comería lo quemado (sensibilidad_recorte)."""
    return max(float(v[valid].mean()), CARBON_ROJO)


def suelo_claro(b, valid, ref=None):
    """Más claro que la referencia y rojizo: suelo y rastrojo. El humo sobre lo quemado también es claro, pero
    azulado (B02 ≥ B04), así que el brillo solo no basta."""
    v = brillo(b)
    return (v > (ref_brillo(v, valid) if ref is None else ref)) & (nd(b["B04"], b["B02"]) > AJUSTE["rojizo"])


def dnbr(b, bp):
    return nbr(bp) - nbr(b)


def roteta(b, bp, valid, f=None):
    """Lo que incumple alguna de las seis condiciones espectrales de los píxeles quemados confirmados (HCBP) de
    Roteta et al. 2019, sin sus focos MODIS ni su mínimo de 30 ha. Los post-fuego usan la media de la escena.
    f: factor de cada umbral (sensibilidad), p. ej. {"dmirbi": 1.2}."""
    f = dict.fromkeys(("mirbi", "dmirbi", "nbr2", "dnbr2", "nir", "dnir"), 1) | (f or {})
    m, n2, nir = mirbi(b), nbr2(b), b["B8A"]
    quemado = ((m > f["mirbi"] * m[valid].mean()) & (m - mirbi(bp) > f["dmirbi"] * 0.25)
               & (n2 < f["nbr2"] * n2[valid].mean()) & (n2 - nbr2(bp) < f["dnbr2"] * -0.05)
               & (nir < f["nir"] * nir[valid].mean()) & (nir - bp["B8A"] < f["dnir"] * -0.01))
    return ~quemado


def _p(c):
    """Escena del 16 jul en la malla del evento, reducida como c en las entradas a 60 m. En el escenario 2 vendría
    de un STAC."""
    return {b: reducir(v, c.k) for b, v in previa(c.clave).r.items()}


def _f(nombre, necesita, f):
    return dict(nombre=nombre, aplica="quemado", necesita=set(necesita), f=f)


FILTROS = [
    _f("brillo_visible", {"cinco"}, lambda c: brillo(c.b) > AJUSTE["brillo_visible"]),
    _f("suelo_claro", {"cinco"}, lambda c: suelo_claro(c.b, c.valid)),
    _f("nir_alto", {"cinco"}, lambda c: c.b["B8A"] > AJUSTE["nir_alto"]),
    _f("nir_sobre_media", {"cinco"}, lambda c: c.b["B8A"] > c.b["B8A"][c.valid].mean()),
    _f("ndvi_alto", {"cinco"}, lambda c: nd(c.b["B8A"], c.b["B04"]) > AJUSTE["ndvi_alto"]),
    _f("swir_rojo_bajo", {"cinco"}, lambda c: c.b["B12"] < AJUSTE["swir_rojo_bajo"] * c.b["B04"]),
    _f("mirbi_bajo", {"bandas"}, lambda c: mirbi(c.b) < AJUSTE["mirbi_bajo"]),
    _f("nbr2_alto", {"bandas"}, lambda c: nbr2(c.b) > AJUSTE["nbr2_alto"]),
    _f("swir1_alto", {"bandas"}, lambda c: c.b["B11"] > AJUSTE["swir1_alto"]),
    _f("suelo_claro_o_swir1", {"bandas"}, lambda c: suelo_claro(c.b, c.valid) | (c.b["B11"] > AJUSTE["swir1_alto"])),
    _f("dnbr_bajo", {"cinco", "previa"}, lambda c: dnbr(c.b, _p(c)) < 0.1),
    _f("nbr_previa_bajo", {"cinco", "previa"}, lambda c: nbr(_p(c)) < 0.1),
    _f("nir_sin_caida", {"cinco", "previa"}, lambda c: c.b["B8A"] - _p(c)["B8A"] > -0.01),
    _f("dnbr_o_suelo_claro", {"cinco", "previa"}, lambda c: (dnbr(c.b, _p(c)) < 0.1) | suelo_claro(c.b, c.valid)),
    _f("dnbr2_bajo", {"bandas", "previa"}, lambda c: nbr2(_p(c)) - nbr2(c.b) < 0.05),
    _f("dmirbi_bajo", {"bandas", "previa"}, lambda c: mirbi(c.b) - mirbi(_p(c)) < 0.25),
    _f("roteta_sin_focos", {"bandas", "previa"}, lambda c: roteta(c.b, _p(c), c.valid)),
    _f("worldcover_suelo", {"worldcover"}, lambda c: np.isin(reducir(aux(c.zona).worldcover, c.k), (40, 50, 60))),
]


def sin_fuego(flt):
    """El filtro sin quitar lo que marca la regla de fuego. El 24 jul suelo_claro y el B11 alto se comían el frente
    activo fuera del dominio de EMS (B12 ≈ 0,9), quemado real que solo se ve en la zona gris de comun.evaluar."""
    return _f(flt["nombre"] + "_sin_fuego", flt["necesita"], lambda c: flt["f"](c) & ~c.fuego)


FILTROS += [sin_fuego(f) for f in FILTROS if f["nombre"] in ("suelo_claro", "nir_sobre_media", "swir1_alto",
                                                                "suelo_claro_o_swir1", "dnbr_o_suelo_claro",
                                                                "roteta_sin_focos")]


def variantes():
    """Los filtros recomendados (usar u opcional) con cada umbral ×0,8 y ×1,2. En suelo_claro el factor va sobre la
    referencia de brillo ya calculada (media de la escena, con el suelo de 0,10) o sobre el rojizo."""
    a = AJUSTE

    def sc(c, fb=1, fr=1):
        v = brillo(c.b)
        return (v > fb * ref_brillo(v, c.valid)) & (nd(c.b["B04"], c.b["B02"]) > fr * a["rojizo"])

    out = []
    for x in (0.8, 1.2):
        out += [_f(f"suelo_claro·brillo×{x}", {"cinco"}, lambda c, x=x: sc(c, fb=x)),
                _f(f"suelo_claro·rojizo×{x}", {"cinco"}, lambda c, x=x: sc(c, fr=x)),
                _f(f"nir_sobre_media×{x}", {"cinco"}, lambda c, x=x: c.b["B8A"] > x * c.b["B8A"][c.valid].mean()),
                _f(f"suelo_claro_o_swir1·swir1×{x}", {"bandas"},
                   lambda c, x=x: sc(c) | (c.b["B11"] > x * a["swir1_alto"])),
                _f(f"mirbi_bajo×{x}", {"bandas"}, lambda c, x=x: mirbi(c.b) < x * a["mirbi_bajo"]),
                _f(f"nbr2_alto×{x}", {"bandas"}, lambda c, x=x: nbr2(c.b) > x * a["nbr2_alto"]),
                _f(f"swir1_alto×{x}", {"bandas"}, lambda c, x=x: c.b["B11"] > x * a["swir1_alto"]),
                _f(f"dnbr_bajo×{x}", {"cinco", "previa"}, lambda c, x=x: dnbr(c.b, _p(c)) < x * 0.1),
                _f(f"dnbr_o_suelo_claro·dnbr×{x}", {"cinco", "previa"},
                   lambda c, x=x: (dnbr(c.b, _p(c)) < x * 0.1) | sc(c)),
                _f(f"nir_sin_caida×{x}", {"cinco", "previa"}, lambda c, x=x: c.b["B8A"] - _p(c)["B8A"] > x * -0.01),
                _f(f"dnbr2_bajo×{x}", {"bandas", "previa"}, lambda c, x=x: nbr2(_p(c)) - nbr2(c.b) < x * 0.05),
                _f(f"dmirbi_bajo×{x}", {"bandas", "previa"}, lambda c, x=x: mirbi(c.b) - mirbi(_p(c)) < x * 0.25)]
        out += [_f(f"roteta_sin_focos·{k}×{x}", {"bandas", "previa"},
                   lambda c, x=x, k=k: roteta(c.b, _p(c), c.valid, {k: x}))
                for k in ("mirbi", "dmirbi", "nbr2", "dnbr2", "nir", "dnir")]
    return out


# Rasgo de cada umbral de AJUSTE y si el filtro quita lo mayor (True) o lo menor. El rojizo solo cuenta en lo claro.
RASGOS = {"brillo_visible": (brillo, True), "nir_alto": (lambda b: b["B8A"], True),
          "ndvi_alto": (lambda b: nd(b["B8A"], b["B04"]), True),
          "swir_rojo_bajo": (lambda b: np.divide(b["B12"], b["B04"], out=np.full_like(b["B04"], np.inf),
                                                 where=b["B04"] > 0), False),
          "mirbi_bajo": (mirbi, False), "nbr2_alto": (nbr2, True), "swir1_alto": (lambda b: b["B11"], True),
          "rojizo": (lambda b: np.where(brillo(b) > ref_brillo(brillo(b), b["_valid"]), nd(b["B04"], b["B02"]),
                                        -np.inf), True)}


def umbral_1pct(x_tp, mayor, perdida=0.01):
    """El umbral más agresivo que quita como mucho `perdida` de los valores: el k-ésimo más alto (o más bajo)."""
    v, k = np.sort(x_tp), int(perdida * len(x_tp))
    return float(v[len(v) - k - 1] if mayor else v[k])


def identificar(c):
    """Subtipos de la familia en la malla de c. Solo etiqueta: WorldCover 2021, la SCL de la escena (también con PNG)
    y la previa del 16 jul (NBR < 0,1 = sin vegetación verde antes del incendio)."""
    wc, scl = aux(c.zona).worldcover, escena(c.escena).scl
    tierra = np.isin(scl, (4, 5, 7))  # oscuro, agua, nubes y sombras son de otras familias
    seco = nbr(previa(c.clave).r) < 0.1
    return {"urbano": tierra & (wc == 50), "suelo_desnudo": tierra & (wc == 60),
            # agua en 2021 que la SCL ve en tierra: lecho al descubierto. Con B8A < 0,05 sigue siendo agua (el 46 % el
            # 24 jul y el 85 % el 26 jul de lo de fuera de EMS): es de la familia oscuras, no de esta
            "orilla_embalse": tierra & (wc == 80) & (c.b["B8A"] >= 0.05),
            "cultivo_seco_en_previa": tierra & (wc == 40) & seco,
            "cultivo_cosechado_tras_previa": tierra & (wc == 40) & ~seco,
            "pastizal_agostado": tierra & (wc == 30) & seco, "matorral_seco": tierra & (wc == 20) & seco,
            "arbolado_sin_verde": tierra & (wc == 10) & seco}


def catalogo(ev, entrada):
    """Falsos positivos del NBR < −0,1 repartidos entre los subtipos, en ha: dentro del dominio de EMS (primero la
    franja de ≤ 1,5 px del borde de la referencia, que es resolución) y fuera de EMS; y los del fuego, en px."""
    c, t = contexto(ev, entrada), verdad(ev)
    ha, tipos, fuera = t["px_m"] ** 2 / 1e4, identificar(c), fuera_de_ems(c.escena)
    borde = ndi.distance_transform_edt(~t["burned"]) <= 1.5
    en_ha = lambda m, ts: {k: round(v * ha, 1) for k, v in asignar(m, ts).items()}  # noqa: E731
    fp_fuera = c.quemado & fuera
    scl = escena(c.escena).scl[fp_fuera]
    return {"dominio_ha": en_ha(c.quemado & ~t["burned"] & t["domain"], {"borde_ems": borde} | tipos),
            "fuera_ha": en_ha(fp_fuera, tipos), "fuego_fuera_px": asignar(c.fuego & fuera, tipos),
            "scl_fuera_ha": {int(k): round(int(v) * ha, 1) for k, v in zip(*np.unique(scl, return_counts=True))}}


def ejemplos(c, m):
    """Centro (lat, lon) y área del mayor componente de m en cada subtipo."""
    a, out = Transformer.from_crs(c.crs, "EPSG:4326", always_xy=True), {}
    for k, t in identificar(c).items():
        lab, n, tam = componentes(m & t)
        if n:
            i = int(np.argmax(tam))
            fila, col = np.argwhere(lab == i + 1).mean(0)
            lon, lat = a.transform(*(c.T * (col + 0.5, fila + 0.5)))
            out[k] = dict(lat=round(lat, 5), lon=round(lon, 5), ha=round(float(tam[i]) * 0.04, 1))
    return out


def ajuste():
    """Umbrales de AJUSTE recalculados en cada evento con bandas, para ver si transfieren de una fecha a la otra."""
    out = {}
    for ev in EVENTOS:
        c, t = contexto(ev, "bandas"), verdad(ev)
        tp = c.quemado & t["burned"] & t["domain"]
        b = c.b | {"_valid": c.valid}
        out[ev] = {k: round(umbral_1pct(f(b)[tp], mayor), 4) for k, (f, mayor) in RASGOS.items()}
    return out


def sensibilidad_recorte():
    """suelo_claro con la referencia de brillo de otros encuadres: la escena, el recorte del caso recorte-reescalado
    y la caja del dominio de EMS (casi todo quemado, el peor caso), con y sin el suelo de CARBON_ROJO. La métrica es
    siempre sobre la escena entera."""
    out = {}
    for ev in EVENTOS:
        c, t = contexto(ev, "bandas"), verdad(ev)
        v, filas, cols = brillo(c.b), *np.nonzero(t["domain"])
        ventanas = {"escena": np.s_[:, :], "recorte_caso": np.s_[512:2052, 772:3092],
                    "caja_dominio": np.s_[filas.min():filas.max() + 1, cols.min():cols.max() + 1]}
        for k, w in ventanas.items():
            mu = float(v[w][c.valid[w]].mean())
            out.setdefault(ev, {})[k] = {"media_brillo": round(mu, 4)} | {
                n: evaluar(ev, c.quemado & ~suelo_claro(c.b, c.valid, ref))["quemado"]
                for n, ref in (("solo_media", mu), ("con_suelo", max(mu, CARBON_ROJO)))}
    return out


def _autocomprobacion():
    z = lambda *v: np.array(v, np.float32)  # noqa: E731
    # quemado oscuro, suelo claro y rojizo, humo claro y azulado, vegetación oscura
    b = {"B02": z(.04, .10, .18, .03), "B03": z(.05, .14, .16, .06), "B04": z(.06, .18, .15, .04)}
    assert suelo_claro(b, np.ones(4, bool)).tolist() == [False, True, False, False]
    assert np.allclose(brillo(b), [.05, .14, .49 / 3, .13 / 3])
    # en un recorte casi todo oscuro la media baja de 0,10 y manda el carbón: lo de 0,09, aunque rojizo, se queda
    oscuro, tres = {"B02": z(.02, .02, .07), "B03": z(.03, .03, .09), "B04": z(.04, .04, .11)}, np.ones(3, bool)
    assert ref_brillo(brillo(oscuro), tres) == CARBON_ROJO and not suelo_claro(oscuro, tres).any()
    # dNBR: vegetación que arde se queda; suelo que sigue igual se quita
    post, pre = {"B8A": z(.10, .25), "B12": z(.20, .30)}, {"B8A": z(.30, .25), "B12": z(.10, .30)}
    assert (dnbr(post, pre) < 0.1).tolist() == [False, True]
    post |= {"B11": z(.15, .40)}
    pre |= {"B11": z(.20, .40)}
    assert roteta(post, pre, np.ones(2, bool)).tolist() == [False, True]
    assert roteta(post, pre, np.ones(2, bool), {"dnir": 100}).all()  # ΔNIR < −1: nada lo cumple
    assert len({f["nombre"] for f in variantes()}) == len(variantes()) == 36
    llama = SimpleNamespace(fuego=np.array([True, False]))
    assert sin_fuego(_f("x", {"cinco"}, lambda c: np.ones(2, bool)))["f"](llama).tolist() == [False, True]
    assert abs(mirbi({"B12": z(.2), "B11": z(.15)})[0] - 2.53) < 1e-6
    assert abs(nbr2({"B11": z(.3), "B12": z(.1)})[0] - 0.5) < 1e-6
    x = np.arange(1000.0)
    assert umbral_1pct(x, True) == 989 and (x > 989).sum() == 10 and umbral_1pct(x, False) == 10
    assert len({f["nombre"] for f in FILTROS}) == len(FILTROS) and set(RASGOS) == set(AJUSTE)
    assert all(f["aplica"] == "quemado" and f["necesita"] <= {"cinco", "bandas", "previa", "worldcover"}
               for f in FILTROS)


if __name__ == "__main__":
    _autocomprobacion()
    t = [time.perf_counter()]
    for cargar in (lambda: escena(PREVIA), lambda: previa("24jul"), lambda: aux("sierra-oeste-2026")):
        cargar()  # la previa se mueve 0,7 px para el 24 jul (R07); el 26 jul la usa tal cual
        t.append(time.perf_counter())
    aj = ajuste()
    for k, v in AJUSTE.items():
        assert abs(aj["24jul"][k] - v) < 0.001, (k, aj["24jul"][k], v)
    cat = {ev: {e: catalogo(ev, e) for e in ENTRADAS} for ev in EVENTOS}
    c = contexto("24jul", "bandas")
    ej = ejemplos(c, c.quemado & fuera_de_ems(c.escena))
    sens = sensibilidad_recorte()
    res, sens20 = {}, {}
    for ev in EVENTOS:  # un evento cada vez, y las cachés grandes se vacían al cambiar
        res |= medir(FILTROS, claves=(ev,), entradas=ENTRADAS + ENTRADAS_60)
        sens20 |= medir(variantes(), claves=(ev,), entradas=("bandas", "jpg90") + ENTRADAS_60)
        escena.cache_clear()
        contexto.cache_clear()
    out = {"tiempos_carga_s": dict(zip(("leer_previa", "alinear_previa", "worldcover_y_mdt"),
                                       np.diff(t).round(2).tolist())),
           "ajuste": aj, "umbrales": AJUSTE, "catalogo": cat, "ejemplos_24jul_fuera": ej,
           "sensibilidad_recorte_suelo_claro": sens, "filtros": res, "sensibilidad_20pct": sens20}
    (AQUI / "resultados_suelo.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for ev in res:
        for e in res[ev]:
            for k, v in res[ev][e].items():
                q = v["quemado"]
                print(f"{ev} {e:6s} {k:20s} iou {q['iou']:.3f} ce {q['ce']:.3f} oe {q['oe']:.3f} "
                      f"fp_fuera {q['fp_fuera_ha']:7.1f} ha {q['fp_fuera_componentes']:5d} comp "
                      f"{v.get('segundos', 0):.3f} s")
    print("autocomprobación OK")
