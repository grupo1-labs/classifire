"""Tres diagnósticos de R27 en Madrid, con `png-lineal` (salvo donde se dice), que escriben `diagnostico.json`:

1. `nubes`: por qué R17 pierde quemado en Vegas de Matute el 13 ago (la escena con nubes): qué toma por agua.
   `brieva_jpeg`: lo mismo en Brieva el 23 jul, donde R17 pasa del 1 % con JPEG.
2. `fuera_del_dominio`: lo que R19 + R22 quitan fuera del dominio de EMS (La Mierla y Brieva) y cae dentro del
   perímetro de EFFIS, que la batería no cuenta como pérdida.
3. `queda`: lo que sobra a > 40 m tras R19 + R22, a 20 m: cuánto va en un trozo pegado al quemado de la referencia
   (ninguna regla por trozo lo alcanza), cuánto a ≤ 100 m del agua y de qué clase de WorldCover.

Uso (desde backend/): uv run python ../research/prototipos/r27-reglas-madrid/diagnostico.py
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banco

sys.path.insert(0, str(banco.R25_DIR))
import bateria as b25
from comun import CLASES_WC, DATOS, incendios

from wildfire.inputs import InputFile, load

EIGHT = np.ones((3, 3), bool)


def preparar(iid, fecha, fmt="png-lineal", ext="png", escala=20.0):
    inc = next(i for i in incendios() if i["id"] == iid)
    esc = next(e for e in inc["escenas"] if e["fecha"] == fecha)
    car = DATOS / iid / "casos" / fecha / fmt
    scene = load(
        [InputFile(f.name, f.read_bytes()) for f in (car / f"true_color.{ext}", car / f"swir.{ext}")], escala
    )
    c = banco.analizar(scene, banco.detectar(scene))
    return c, b25.vista(inc, esc, car, scene.valid)


def nubes():
    c, v = preparar("vegas-de-matute-2026", "2026-08-13")
    b = c.scene.bands
    agua = banco.r17.agua_propia(b["B8A"], b["B12"], c.scene.valid, c.scale_m)
    perdido = c.base.mask & v["ref"] & v["dominio"] & ~banco.r17_estado(c).mask
    return {
        "agua_propia_ha": b25.ha(agua.sum(), v["px_ha"]),
        "agua_propia_en_agua_de_worldcover_ha": b25.ha((agua & (v["wc"] == 80)).sum(), v["px_ha"]),
        "agua_propia_dentro_de_effis_ha": b25.ha((agua & v["ref"]).sum(), v["px_ha"]),
        "nbr_agua_propia_p10_p50_p90": [round(float(x), 3) for x in np.percentile(c.nbr[agua], [10, 50, 90])],
        "agua_propia_con_nbr_mayor_que_menos_0_2_pct": round(100 * float((c.nbr[agua] > -0.2).mean()), 1),
        "perdido_ha": b25.ha(perdido.sum(), v["px_ha"]),
        "nbr_perdido_p50": round(float(np.median(c.nbr[perdido])), 3),
    }


def brieva_jpeg():
    """R17 en Brieva el 23 jul: con JPEG pierde > 1 %. ¿Qué toma por agua y qué pierde?"""
    out = {}
    for fmt, ext in (("jpg", "jpg"), ("cb-por-defecto-jpg", "jpg"), ("png-lineal", "png")):
        c, v = preparar("brieva-2026", "2026-07-23", fmt, ext, 20.0)
        b = c.scene.bands
        agua = banco.r17.agua_propia(b["B8A"], b["B12"], c.scene.valid, c.scale_m)
        perdido = c.base.mask & v["ref"] & v["dominio"] & ~banco.r17_estado(c).mask
        out[f"{fmt}@20m"] = {
            "agua_propia_ha": b25.ha(agua.sum(), v["px_ha"]),
            "agua_propia_en_agua_de_worldcover_ha": b25.ha((agua & (v["wc"] == 80)).sum(), v["px_ha"]),
            "agua_propia_dentro_de_la_ref_ha": b25.ha((agua & v["ref"]).sum(), v["px_ha"]),
            "perdido_ha": b25.ha(perdido.sum(), v["px_ha"]),
            "perdido_b8a_b12_nbr_p50": [
                round(float(np.median(x[perdido])), 3) for x in (b["B8A"], b["B12"], c.nbr)
            ],
        }
    return out


def fuera_del_dominio():
    out = {}
    for iid, fecha in (("la-mierla-2026", "2026-07-21"), ("brieva-2026", "2026-07-23")):
        for fmt, ext, escala in (
            ("png-lineal", "png", 20.0),
            ("png-lineal", "png", None),
            ("cb-por-defecto-jpg", "jpg", None),
        ):
            c, v = preparar(iid, fecha, fmt, ext, escala)
            e = banco.secuencia(c, ["R19", "R22"])
            valido = c.scene.valid & ~v["ajena"]
            quitado = c.base.mask & ~e.mask & ~v["dominio"] & valido
            effis = v["frac_effis"] >= 0.5
            acierto = (c.base.mask & effis & valido).sum()
            out[f"{iid}/{fecha}/{fmt}@{escala or 'sin-escala'}"] = {
                "quitado_fuera_del_dominio_ha": b25.ha(quitado.sum(), v["px_ha"]),
                "de_ello_dentro_de_effis_ha": b25.ha((quitado & effis).sum(), v["px_ha"]),
                "pct_del_acierto_frente_a_effis": round(
                    100 * float((quitado & effis).sum() / max(acierto, 1)), 3
                ),
            }
    return out


def queda():
    clases, por_escena = defaultdict(float), {}
    for inc in incendios():
        for esc in inc["escenas"]:
            if esc["papel"] != "incendio" or esc.get("aparte") == "nubes":
                continue
            c, v = preparar(inc["id"], esc["fecha"])
            e = banco.secuencia(c, ["R19", "R22"])
            resto = e.mask & v["dominio"] & ~v["ref"] & ~v["borde"]
            lab, n = ndi.label(e.mask, EIGHT)
            con_ref = np.zeros(n + 1, bool)
            con_ref[np.unique(lab[e.mask & v["ref"]])] = True
            con_ref[0] = False
            for k, m in zip(*np.unique(v["wc"][resto], return_counts=True), strict=True):
                clases[CLASES_WC[int(k)]] += float(m) * v["px_ha"]
            por_escena[f"{inc['id']}/{esc['fecha']}"] = {
                "queda_ha": b25.ha(resto.sum(), v["px_ha"]),
                "pegado_al_quemado_ha": b25.ha((resto & con_ref[lab]).sum(), v["px_ha"]),
                "a_100m_del_agua_ha": b25.ha((resto & v["agua_cerca"]).sum(), v["px_ha"]),
            }
            orilla = resto & v["agua_cerca"]
            if orilla.sum() > 1000:  # la orilla que queda: ¿por qué no la quitan R19 (B8A, B12) ni R22 (BAI)?
                b = c.scene.bands
                bai = 1 / ((0.1 - b["B04"][orilla]) ** 2 + (0.06 - b["B8A"][orilla]) ** 2)
                por_escena[f"{inc['id']}/{esc['fecha']}"]["orilla_b8a_b12_p50_bai_p90"] = [
                    round(float(np.median(b["B8A"][orilla])), 3),
                    round(float(np.median(b["B12"][orilla])), 3),
                    round(float(np.percentile(bai, 90))),
                ]
    tot = {
        k: round(sum(x[k] for x in por_escena.values()), 1)
        for k in ("queda_ha", "pegado_al_quemado_ha", "a_100m_del_agua_ha")
    }
    return {
        "total": tot,
        "por_worldcover_ha": {k: round(x, 1) for k, x in sorted(clases.items(), key=lambda t: -t[1])},
        "por_escena": por_escena,
    }


def main():
    out = {
        "nubes": nubes(),
        "brieva_jpeg": brieva_jpeg(),
        "fuera_del_dominio": fuera_del_dominio(),
        "queda": queda(),
    }
    (banco.AQUI / "diagnostico.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps({k: out[k] for k in ("nubes",)}, indent=1, ensure_ascii=False))
    print(
        json.dumps(out["queda"]["total"], ensure_ascii=False),
        json.dumps(out["queda"]["por_worldcover_ha"], ensure_ascii=False),
    )


if __name__ == "__main__":
    main()
