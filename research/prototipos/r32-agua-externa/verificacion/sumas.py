"""R32, verificación: rehace con código propio las SUMAS y RECUENTOS que citan los resúmenes de R32, a partir de
los JSONL (no recalcula ninguna máscara: eso lo hace verificar.py).

- la puerta por batería y regla: filas con incendio, cuántas pasan del 1 % (sin desplazar y desplazadas), la peor;
- «lagos»: la orilla que marca F1 y la que quitan orilla_estricta, gsw y osm, en incendios y en sequías; Cíjara;
- las referencias del arnés (identidad y orilla_estricta) y el render reconocido en «oficial».
Uso: python3 research/prototipos/r32-agua-externa/verificacion/sumas.py   → resultados/sumas.json
"""
import collections
import glob
import json
from pathlib import Path

AQUI = Path(__file__).resolve().parent
R32 = AQUI.parent


def leer(patron):
    out = []
    for f in sorted(glob.glob(str(R32 / patron))):
        for linea in open(f):
            try:
                out.append(json.loads(linea) | {"_f": Path(f).name})
            except ValueError:
                pass
    return out


def clave_caso(r):
    return r["caso"], str(r["escala"])


def puerta(filas):
    """Por (batería, candidata, modo): filas con incendio y referencia (una por caso × escala, la última)."""
    g = collections.defaultdict(dict)
    for r in filas:
        if r.get("perdida_pct") is None or r.get("error"):
            continue
        g[(r["bateria"], r["candidata"], r["modo"])][clave_caso(r)] = r
    out = {}
    for k, casos in sorted(g.items()):
        rs = list(casos.values())
        desp = [((r.get("desplazado") or {}).get("peor_perdida_pct"), r) for r in rs]
        desp = [(p, r) for p, r in desp if p is not None]
        peor = max(rs, key=lambda r: r["perdida_pct"])
        fila = dict(filas=len(rs), sobre_1=sum(r["perdida_pct"] > 1 for r in rs),
                    peor=[peor["perdida_pct"], peor["caso"], peor["escala"]])
        if desp:
            p, r = max(desp, key=lambda x: x[0])
            fila |= dict(desplazadas=len(desp), sobre_1_desplazada=sum(p > 1 for p, _ in desp),
                         peor_desplazada=[p, r["caso"], r["escala"], r["desplazado"].get("peor")])
        out["|".join(k)] = fila
    return out


def main():
    res = {}
    cand = [r for r in leer("reglas/resultados/*.jsonl")
            if r.get("candidata") in ("gsw_quitar", "osm_quitar") and "bateria" in r and "validacion" not in r["_f"]]
    res["puerta_reglas"] = puerta(cand)
    ref = leer("arnes/resultados/referencia-*.jsonl")
    res["puerta_referencias"] = {k: v for k, v in puerta(ref).items() if "orilla_estricta" in k or "identidad" in k}
    res["identidad_cambios"] = sum(r["quitada_ha"] + r["anadida_ha"] for r in ref if r["candidata"] == "identidad")
    ofi = [r for r in ref if r["bateria"] == "oficial" and r["candidata"] == "identidad" and r["modo"] == "sola"]
    res["oficial_render"] = dict(casos_x_escala=len({clave_caso(r) for r in ofi}),
                                 render_supuesto=sum(r["render_supuesto"] for r in ofi))
    # «lagos»: el beneficio, como lo suma lagos.md
    lag = leer("reglas/resultados/lagos-congeladas.jsonl")
    lref = leer("reglas/resultados/lagos-referencia.jsonl")
    ben = {}
    for tipo in ("incendio", "sequia"):
        f1 = {clave_caso(r): r for r in lref if r["tipo"] == tipo and r["candidata"] == "identidad" and r["modo"] == "sola"}
        oe = {clave_caso(r): r for r in lref if r["tipo"] == tipo and r["candidata"] == "orilla_estricta"
              and r["modo"] == "sola"}
        b = dict(casos_x_escala=len(f1), orilla_f1_ha=round(sum(r["orilla_base_ha"] for r in f1.values()), 1),
                 oe_quita_ha=round(sum(r["orilla_quitada_ha"] for r in oe.values()), 1),
                 oe_render_supuesto=sum(r["render_supuesto"] for r in oe.values()))
        for c in ("gsw_quitar", "osm_quitar"):
            for modo in ("sola", "sumada"):
                rs = {clave_caso(r): r for r in lag if r["tipo"] == tipo and r["candidata"] == c and r["modo"] == modo}
                b[f"{c}_{modo}_ha"] = round(sum(r["orilla_quitada_ha"] for r in rs.values()), 1)
                b[f"{c}_{modo}_supuesto_ha"] = round(sum(r["orilla_quitada_ha"] for r in rs.values()
                                                         if r["render_supuesto"]), 1)
        ben[tipo] = b
    cij = {}
    for c in ("gsw_quitar", "osm_quitar"):
        rs = {clave_caso(r): r for r in lag if r["sitio"] == "cijara-2023" and r["candidata"] == c and r["modo"] == "sola"}
        cij[c] = round(sum(r["orilla_quitada_ha"] for r in rs.values()), 1)
    oe = {clave_caso(r): r for r in lref if r["sitio"] == "cijara-2023" and r["candidata"] == "orilla_estricta"
          and r["modo"] == "sola"}
    cij["orilla_estricta"] = round(sum(r["orilla_quitada_ha"] for r in oe.values()), 1)
    ben["cijara_orilla_quitada_ha"] = cij
    res["lagos_beneficio"] = ben
    # beneficio por batería (orilla quitada en los casos con incendio) y lo de render supuesto y sin incendio
    porb = collections.defaultdict(lambda: collections.defaultdict(float))
    vistos = set()
    for r in reversed(cand + [x for x in leer("reglas/resultados/*.jsonl") if x.get("candidata", "").endswith("_franja")
                              and "bateria" in x]):
        k = (r["bateria"], r["candidata"], r["modo"], r["caso"], str(r["escala"]))
        if k in vistos or r.get("error"):
            continue
        vistos.add(k)
        g = porb[f"{r['bateria']}|{r['candidata']}|{r['modo']}"]
        if r["tipo"] == "incendio":
            g["orilla_incendio_ha"] += r["orilla_quitada_ha"]
            g["orilla_incendio_supuesto_ha"] += r["orilla_quitada_ha"] if r["render_supuesto"] else 0
        else:
            g["quitada_sin_incendio_ha"] += r["quitada_ha"]
            g["orilla_sin_incendio_ha"] += r["orilla_quitada_ha"]
    res["beneficio_por_bateria"] = {k: {a: round(b, 1) for a, b in v.items()} for k, v in sorted(porb.items())}
    of = [r for r in cand if r["bateria"] == "oficial" and r["formato"] == "oficial-10m" and str(r["escala"]) in ("sin", "None")
          and r.get("perdida_pct") is not None]
    res["oficial_10m_sin_escala"] = {
        f"{c}|{m}": dict(filas=len(rs), sobre_1=sum(r["perdida_pct"] > 1 for r in rs),
                         peor=max(r["perdida_pct"] for r in rs), orilla_ha=round(sum(r["orilla_quitada_ha"] for r in rs), 1))
        for c in ("gsw_quitar", "osm_quitar") for m in ("sola", "sumada")
        for rs in [[r for r in of if r["candidata"] == c and r["modo"] == m]] if rs}
    res["lagos_filas"] = dict(filas=len(lag), errores=sum(bool(r.get("error")) for r in lag),
                              osm_sobre_025=sorted({r["sitio"] for r in lag if r["candidata"] == "osm_quitar"
                                                    and (r.get("perdida_pct") or 0) > 0.25}),
                              osm_filas_sobre_025=sum(1 for r in lag if r["candidata"] == "osm_quitar"
                                                      and (r.get("perdida_pct") or 0) > 0.25))
    (AQUI / "resultados/sumas.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
