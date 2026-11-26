"""Medida de R17, como R05: por caso (fecha × entrada) y regla, ha de falso positivo quitadas y ha de quemado
real perdidas, frente a la cadena de F1 de hoy. También lo que quita junto al agua (WorldCover ≤ 60 m), para
saber si quita orillas u otra cosa.

Uso: cd backend && uv run python ../research/prototipos/r17-orillas/medir.py [fechas…] [--entradas a,b]
Escribe resultados.json (se fusiona con lo que ya hubiera)."""
import argparse
import json
import time

import comun
import reglas as R
from scipy import ndimage as ndi


def _px(f):
    """Adapta una regla por píxel de reglas.py a `quitar_pixel(bandas, quemado)` de comun.cadena."""
    return lambda b, q: f(b["B8A"], b["B12"], b["domain"], b["fire"], b["scale_m"])


def _trozo(radio_m, fraccion, fuego_m=500.0):
    def f(comps, b):
        agua = R.agua_propia(b["B8A"], b["B12"], b["domain"], b["scale_m"])
        zona = R.lejos_del_fuego(b["fire"], fuego_m, b["scale_m"], R.franja(agua, radio_m, b["scale_m"]))
        return R.trozos_de_orilla(comps.label, comps.sizes, zona.ravel()[comps.pixels], comps.on_fire, fraccion)
    return f


def _cierre(radio_m, fuego_m=500.0):
    def f(b):
        agua = R.agua_propia(b["B8A"], b["B12"], b["domain"], b["scale_m"])
        return R.lejos_del_fuego(b["fire"], fuego_m, b["scale_m"], R.franja(agua, radio_m, b["scale_m"]) | agua)
    return f


def _px_vis(f):
    return lambda b, q: f(b["B8A"], b["B12"], (b["B02"] + b["B03"] + b["B04"]) / 3, b["domain"], b["fire"], b["scale_m"])


def ganchos_orilla_de_agua(media_visible=False, **kw):
    """La regla recomendada (`reglas.orilla_de_agua`) enchufada en los tres sitios de comun.cadena. El «claro»
    mira B04; con `media_visible`, la media de B02, B03 y B04 (como E60+C40+B, que es lo que se midió primero)."""
    memo = {}

    def orilla(b):
        if "o" not in memo:
            vis = (b["B02"] + b["B03"] + b["B04"]) / 3 if media_visible else b["B04"]
            memo["o"] = R.orilla_de_agua(vis, b["B8A"], b["B12"], b["domain"], b["fire"], b["scale_m"], **kw)
        return memo["o"]

    return dict(
        quitar_pixel=lambda b, q: orilla(b).quitar,
        quitar_trozo=lambda comps, b: R.trozos_de_orilla(comps.label, comps.sizes,
                                                         orilla(b).franja_trozo.ravel()[comps.pixels], comps.on_fire),
        no_cerrar=lambda b: orilla(b).no_cerrar,
    )


REGLAS = {
    # fábricas: el memo de ganchos_orilla_de_agua no puede pasar de un caso a otro
    "orilla_de_agua": lambda: ganchos_orilla_de_agua(),  # B04 > 0,15: la recomendada
    "orilla_B04_013": lambda: ganchos_orilla_de_agua(claro=0.13),
    "orilla_media_013": lambda: ganchos_orilla_de_agua(media_visible=True, claro=0.13),  # = E60+C40+B
    "U40": dict(quitar_pixel=_px_vis(lambda *a: R.orilla_oscura_o_clara(*a, radio_m=40)), quitar_trozo=_trozo(40, 0.5),
                no_cerrar=_cierre(40)),
    "U60": dict(quitar_pixel=_px_vis(lambda *a: R.orilla_oscura_o_clara(*a, radio_m=60)), quitar_trozo=_trozo(60, 0.5),
                no_cerrar=_cierre(60)),
    "C40+B": dict(quitar_trozo=_trozo(40, 0.5), no_cerrar=_cierre(40)),
    "E60+C40": dict(quitar_pixel=_px_vis(lambda *a: R.orilla_oscura_o_clara(*a, radio_m=60)), quitar_trozo=_trozo(40, 0.5)),
    "E60+C40+B": dict(quitar_pixel=_px_vis(lambda *a: R.orilla_oscura_o_clara(*a, radio_m=60)), quitar_trozo=_trozo(40, 0.5),
                      no_cerrar=_cierre(40)),
    "E_oscura_o_clara60": dict(quitar_pixel=_px_vis(lambda *a: R.orilla_oscura_o_clara(*a, radio_m=60))),
    "E60+B": dict(quitar_pixel=_px_vis(lambda *a: R.orilla_oscura_o_clara(*a, radio_m=60)), no_cerrar=_cierre(40)),
    "A_franja20": dict(quitar_pixel=_px(lambda *a: R.orilla_sin_fuego(*a, radio_m=20))),
    "A_franja40": dict(quitar_pixel=_px(lambda *a: R.orilla_sin_fuego(*a, radio_m=40))),
    "A_franja60": dict(quitar_pixel=_px(lambda *a: R.orilla_sin_fuego(*a, radio_m=60))),
    "B_cierre_sin_orilla40": dict(no_cerrar=_cierre(40)),
    "C_trozo_orilla40_50": dict(quitar_trozo=_trozo(40, 0.5)),
    "C_trozo_orilla60_50": dict(quitar_trozo=_trozo(60, 0.5)),
    "D_indef025_40": dict(quitar_pixel=_px(lambda *a: R.orilla_indefinida(*a, radio_m=40, suma=0.25))),
    "D_indef025_60": dict(quitar_pixel=_px(lambda *a: R.orilla_indefinida(*a, radio_m=60, suma=0.25))),
    "A40+B": dict(quitar_pixel=_px(lambda *a: R.orilla_sin_fuego(*a, radio_m=40)), no_cerrar=_cierre(40)),
    "D40+B": dict(quitar_pixel=_px(lambda *a: R.orilla_indefinida(*a, radio_m=40, suma=0.25)), no_cerrar=_cierre(40)),
}


def medir(fecha, entrada, reglas=REGLAS):
    t = time.time()
    c = comun.cargar(fecha, entrada)
    real, fp, wc = comun.verdad_cache(c)
    agua_ref = ndi.distance_transform_edt(~wc) * c.scale_m <= 60
    t0 = time.time()
    base = comun.cadena(c.scene, c.fire)
    t_base = time.time() - t0
    assert (base == c.app_burned).all()
    ha = lambda m: round(float(m.sum() * c.px_ha), 2)  # noqa: E731
    out = {"base": {"quemado_ha": ha(base), "real_ha": ha(base & real), "fp_ha": ha(base & fp),
                    "fp_agua_ha": ha(base & fp & agua_ref), "fuego_ha": ha(c.fire), "gris_ha": ha(base & ~real & ~fp),
                    "gris_agua_ha": ha(base & ~real & ~fp & agua_ref), "s": round(t_base, 2)}}
    for nombre, ganchos in reglas.items():
        t0 = time.time()
        q = comun.cadena(c.scene, c.fire, **(ganchos() if callable(ganchos) else ganchos))
        quita, anade = base & ~q, q & ~base
        out[nombre] = {"fp_quitado_ha": ha(quita & fp), "fp_agua_quitado_ha": ha(quita & fp & agua_ref),
                       "real_perdido_ha": ha(quita & real), "real_perdido_en_agua_wc_ha": ha(quita & real & wc),
                       "gris_quitado_ha": ha(quita & ~real & ~fp), "gris_agua_quitado_ha": ha(quita & ~real & ~fp & agua_ref), "real_perdido_pct": round(100 * float((quita & real).sum())
                                                                                      / max(int((base & real).sum()), 1), 3),
                       "quitado_ha": ha(quita), "anadido_ha": ha(anade), "s": round(time.time() - t0, 2),
                       "s_anadidos": round(time.time() - t0 - t_base, 2)}
    print(f"{fecha:8} {entrada:15} base {out['base']} ({time.time() - t:.0f} s)", flush=True)
    for n, r in out.items():
        if n != "base":
            print(f"   {n:24} fp −{r['fp_quitado_ha']:7.1f} (agua {r['fp_agua_quitado_ha']:6.1f})  real −{r['real_perdido_ha']:6.1f} "
                  f"({r['real_perdido_pct']:.2f} %)  gris −{r['gris_quitado_ha']:6.1f} (agua {r['gris_agua_quitado_ha']:6.1f})  +{r['s_anadidos']} s", flush=True)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("fechas", nargs="*", default=list(comun.ESCENAS))
    ap.add_argument("--entradas", default=",".join(comun.ENTRADAS))
    ap.add_argument("--reglas", default=None)
    ap.add_argument("--salida", default="resultados.json")
    a = ap.parse_args()
    sel = {k: v for k, v in REGLAS.items() if a.reglas is None or k in a.reglas.split(",")}
    f = comun.AQUI / a.salida
    res = json.loads(f.read_text()) if f.exists() else {}
    for fecha in a.fechas:
        for entrada in a.entradas.split(","):
            r = medir(fecha, entrada, sel)
            res.setdefault(fecha, {}).setdefault(entrada, {}).update(r)
            f.write_text(json.dumps(res, ensure_ascii=False, indent=1))
