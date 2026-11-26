"""R32, reglas: las dos congeladas (gsw_quitar, osm_quitar) en la batería «lagos», caso a caso y frente a
orilla_estricta, y de qué es lo que pierden.

Uso, desde backend/ (minipc: antes `export PATH=$HOME/.local/bin:$PATH`):
  R=../research/prototipos/r32-agua-externa
  uv run python $R/arnes/arnes.py medir lagos $R/reglas/candidatas.py $R/reglas/resultados/lagos-congeladas.jsonl \
      --procesos 4 --solo gsw_quitar --solo osm_quitar     # la medida exacta: los 8 desplazamientos con la cadena
  uv run python $R/reglas/informe_lagos.py tablas          # → resultados/lagos-tablas.md (vale en las dos máquinas)
  uv run python $R/reglas/informe_lagos.py donde           # → resultados/lagos-donde.jsonl (necesita los casos: minipc)

`tablas` lee resultados/lagos-congeladas.jsonl y resultados/lagos-referencia.jsonl (copia de
../arnes/resultados/referencia-lagos.jsonl: identidad y orilla_estricta, medidas por vigia.sh a las 13:24 con la
misma caché de bases y verdades). Con render supuesto orilla_estricta no actúa en la app: ahí su columna
da 0 y, entre corchetes, lo que haría.
`donde`: en la peor fila de cada candidata y modo (sin desplazar y desplazada) y en las que pasan de --umbral, rehace
la cadena y desglosa lo perdido (marcado por la base, de la referencia y quitado): la SCL de la escena, GSW
occurrence en su sitio verdadero, si cae en la zona sin desplazar, la distancia al borde de la zona usada, los trozos
y el NBR frente al del resto del quemado acertado.
"""
import json
import sys
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
RES = AQUI / "resultados"
MEDIDA = RES / "lagos-congeladas.jsonl"
REF = RES / "lagos-referencia.jsonl"
CANDS = ("gsw_quitar", "osm_quitar")
MODOS = ("sola", "sumada")


def _leer(ruta):
    return [json.loads(x) for x in Path(ruta).read_text().splitlines() if x.strip()]


def _n(x, d=2):
    return "—" if x is None else f"{x:.{d}f}".replace(".", ",")


def _estricta_app(e, campo):
    """Lo que hace orilla_estricta en la app: nada con render supuesto."""
    return 0.0 if e["render_supuesto"] else e[campo]


def tablas():
    todas = _leer(MEDIDA)
    filas = [f for f in todas if "error" not in f]
    errores = [f for f in todas if "error" in f]
    referencia = _leer(REF)
    idt = [f for f in referencia if f["candidata"] == "identidad"]
    assert idt and all(f["quitada_ha"] == 0 and f["anadida_ha"] == 0 for f in idt), "la identidad debe dar 0 cambios"
    est = {(f["caso"], str(f["escala"])): f for f in referencia if f["candidata"] == "orilla_estricta" and f["modo"] == "sola"}
    por = {(f["caso"], str(f["escala"]), f["candidata"], f["modo"]): f for f in filas}
    claves = sorted({(f["caso"], str(f["escala"])) for f in filas})
    assert set(claves) == set(est), "la medida y la referencia deben tener los mismos casos"
    out = [f"# R32: las congeladas en «lagos» (tablas)", "",
           f"De `{MEDIDA.name}` ({len(filas)} filas, {len(errores)} con error) y `{REF.name}` (orilla_estricta e "
           f"identidad; la identidad da 0 cambios en sus {len(idt)} filas). Rehecho con `informe_lagos.py tablas`.", "",
           "Pérdida: % del quemado de referencia que la base ya acierta. Desplazada: la peor de N, S, E y O a 20 y 40 m. "
           "Orilla: lo quitado a más de 100 m de la referencia y a ≤ 60 m del agua de cualquier fuente (SCL, WorldCover, "
           "GSW); entre paréntesis, solo con la SCL de la escena (sin la circularidad de GSW). orilla_estricta, como en la "
           "app: con render supuesto no actúa (0; entre corchetes, lo que haría).", ""]

    # 1. la puerta
    out += ["## La puerta (filas con incendio: 6 sitios × 5 formatos × 2 escalas)", "",
            "| regla | modo | filas | > 1 % sin desplazar | > 1 % desplazada | peor % (caso @escala) "
            "| peor desplazada % (caso @escala, desplazamiento) | > 0,5 % (sin desplazar / desplazada) |",
            "|---|---|---|---|---|---|---|---|"]
    inc_est = [e for e in est.values() if e.get("perdida_pct") is not None]
    actua = [e for e in inc_est if not e["render_supuesto"]]
    pe = max(actua, key=lambda e: e["perdida_pct"])
    out.append(f"| orilla_estricta | sola (actúa en {len(actua)}) | {len(inc_est)} | "
               f"{sum(e['perdida_pct'] > 1 for e in actua)} | — | {_n(pe['perdida_pct'])} ({pe['caso']} @{pe['escala']}) | — | "
               f"{sum(e['perdida_pct'] > 0.5 for e in actua)} / — |")
    for c in CANDS:
        for m in MODOS:
            fs = [f for f in filas if f["candidata"] == c and f["modo"] == m and f.get("perdida_pct") is not None]
            p = max(fs, key=lambda f: f["perdida_pct"])
            d = [f for f in fs if "desplazado" in f]
            pd = max(d, key=lambda f: f["desplazado"]["peor_perdida_pct"])
            out.append(f"| {c} | {m} | {len(fs)} | {sum(f['perdida_pct'] > 1 for f in fs)} | "
                       f"{sum(f['desplazado']['peor_perdida_pct'] > 1 for f in d)} de {len(d)} | "
                       f"{_n(p['perdida_pct'])} ({p['caso']} @{p['escala']}) | "
                       f"{_n(pd['desplazado']['peor_perdida_pct'])} ({pd['caso']} @{pd['escala']}, {pd['desplazado']['peor']}) | "
                       f"{sum(f['perdida_pct'] > 0.5 for f in fs)} / {sum(f['desplazado']['peor_perdida_pct'] > 0.5 for f in d)} |")

    # 2. el beneficio
    def suma(fs, k, fuente=None):
        return sum((f["orilla_por_fuente"].get(fuente, 0) if fuente else f[k]) for f in fs)

    out += ["", "## El beneficio (ha)", "",
            "| regla | modo | con incendio: sobra quitada | orilla quitada (solo SCL · solo WorldCover) "
            "| de ella con render supuesto | sequía: quitada | de ella orilla (solo SCL · solo WorldCover) |",
            "|---|---|---|---|---|---|---|"]

    def sin_gsw(fs, app=False):  # la orilla sin la circularidad de GSW: con la SCL sola y con WorldCover sola
        return " · ".join(_n(sum(0 if app and f["render_supuesto"] else f["orilla_por_fuente"].get(t, 0) for f in fs), 1)
                          for t in ("scl", "worldcover"))
    con = [e for e in est.values() if e["tipo"] == "incendio"]
    sin = [e for e in est.values() if e["tipo"] != "incendio"]
    sp = [e for e in con if e["render_supuesto"]]
    out.append(f"| orilla_estricta | sola | {_n(sum(_estricta_app(e, 'sobra_quitada_ha') for e in con), 1)} "
               f"[{_n(suma(con, 'sobra_quitada_ha'), 1)}] | "
               f"{_n(sum(_estricta_app(e, 'orilla_quitada_ha') for e in con), 1)} [{_n(suma(con, 'orilla_quitada_ha'), 1)}] "
               f"({sin_gsw(con, app=True)}) | "
               f"0 [{_n(suma(sp, 'orilla_quitada_ha'), 1)}] | "
               f"{_n(sum(_estricta_app(e, 'quitada_ha') for e in sin), 1)} [{_n(suma(sin, 'quitada_ha'), 1)}] | "
               f"{_n(sum(_estricta_app(e, 'orilla_quitada_ha') for e in sin), 1)} "
               f"({sin_gsw(sin, app=True)}) |")
    for c in CANDS:
        for m in MODOS:
            fs = [f for f in filas if f["candidata"] == c and f["modo"] == m]
            con = [f for f in fs if f["tipo"] == "incendio"]
            sin = [f for f in fs if f["tipo"] != "incendio"]
            out.append(f"| {c} | {m} | {_n(suma(con, 'sobra_quitada_ha'), 1)} | {_n(suma(con, 'orilla_quitada_ha'), 1)} "
                       f"({sin_gsw(con)}) | "
                       f"{_n(suma([f for f in con if f['render_supuesto']], 'orilla_quitada_ha'), 1)} | "
                       f"{_n(suma(sin, 'quitada_ha'), 1)} | {_n(suma(sin, 'orilla_quitada_ha'), 1)} "
                       f"({sin_gsw(sin)}) |")

    # 3. por sitio
    sitios = sorted({f["sitio"] for f in filas}, key=lambda s: (est[next(k for k in claves if k[0].startswith(s + "/"))]["tipo"] != "incendio", s))
    out += ["", "## Por sitio (suma de sus 5 formatos × 2 escalas; orilla quitada en ha y peor pérdida en %, desplazada incluida)", "",
            "| sitio | tipo | orilla de F1 | orilla_estricta | gsw sola | gsw sumada | osm sola | osm sumada |",
            "|---|---|---|---|---|---|---|---|"]
    for s in sitios:
        ks = [k for k in claves if k[0].startswith(s + "/")]
        es = [est[k] for k in ks]
        tipo = es[0]["tipo"]
        celdas = [f"{_n(sum(_estricta_app(e, 'orilla_quitada_ha') for e in es), 1)}"
                  + (f" · {_n(max((e['perdida_pct'] for e in es if not e['render_supuesto']), default=0))} %" if tipo == "incendio" else "")]
        for c in CANDS:
            for m in MODOS:
                fs = [por[(k[0], k[1], c, m)] for k in ks if (k[0], k[1], c, m) in por]
                peor = max((max(f["perdida_pct"], f.get("desplazado", {}).get("peor_perdida_pct", 0)) for f in fs
                            if f.get("perdida_pct") is not None), default=None)
                celdas.append(f"{_n(suma(fs, 'orilla_quitada_ha'), 1)}" + (f" · {_n(peor)} %" if peor is not None else ""))
        out.append(f"| {s} | {tipo} | {_n(sum(e['orilla_base_ha'] for e in es), 1)} | " + " | ".join(celdas) + " |")

    # 4. caso a caso
    def celda(k, c, m):
        f = por.get((k[0], k[1], c, m))
        if f is None:
            return "falta"
        if f.get("perdida_pct") is None:
            return f"{_n(f['quitada_ha'], 1)} ({_n(f['orilla_quitada_ha'], 1)})"
        d = f.get("desplazado")
        return (f"{_n(f['perdida_pct'])} / {_n(d['peor_perdida_pct']) if d else '—'}{' ' + d['peor'] if d else ''} · "
                f"{_n(f['orilla_quitada_ha'], 1)} ({_n(f['orilla_por_fuente'].get('scl', 0), 1)})")

    out += ["", "## Caso a caso, con incendio", "",
            "Celda: pérdida % / peor desplazada % (dirección) · orilla quitada ha (solo SCL). orilla_estricta: pérdida % · "
            "orilla ha (solo SCL), o «no actúa [lo que haría]».", "",
            "| caso @escala | render supuesto | orilla de F1 ha | orilla_estricta | gsw sola | gsw sumada | osm sola | osm sumada |",
            "|---|---|---|---|---|---|---|---|"]
    for k in claves:
        e = est[k]
        if e["tipo"] != "incendio":
            continue
        ce = (f"no actúa [{_n(e['perdida_pct'])} · {_n(e['orilla_quitada_ha'], 1)}]" if e["render_supuesto"] else
              f"{_n(e['perdida_pct'])} · {_n(e['orilla_quitada_ha'], 1)} ({_n(e['orilla_por_fuente'].get('scl', 0), 1)})")
        out.append(f"| {k[0]} @{k[1]} | {'sí' if e['render_supuesto'] else 'no'} | {_n(e['orilla_base_ha'], 1)} | {ce} | "
                   + " | ".join(celda(k, c, m) for c in CANDS for m in MODOS) + " |")
    out += ["", "## Caso a caso, sequía (sin incendio: todo lo quitado sobra)", "",
            "Celda: quitada ha (de ella, orilla).", "",
            "| caso @escala | render supuesto | marcado por F1 ha (orilla) | orilla_estricta | gsw sola | gsw sumada | osm sola | osm sumada |",
            "|---|---|---|---|---|---|---|---|"]
    for k in claves:
        e = est[k]
        if e["tipo"] == "incendio":
            continue
        ce = (f"no actúa [{_n(e['quitada_ha'], 1)} ({_n(e['orilla_quitada_ha'], 1)})]" if e["render_supuesto"] else
              f"{_n(e['quitada_ha'], 1)} ({_n(e['orilla_quitada_ha'], 1)})")
        out.append(f"| {k[0]} @{k[1]} | {'sí' if e['render_supuesto'] else 'no'} | {_n(e['ha_base'], 1)} "
                   f"({_n(e['orilla_base_ha'], 1)}) | {ce} | " + " | ".join(celda(k, c, m) for c in CANDS for m in MODOS) + " |")
    if errores:
        out += ["", f"{len(errores)} filas con error: " + "; ".join(f"{e['caso']} @{e['escala']}: {e['error']}" for e in errores[:10])]
    (RES / "lagos-tablas.md").write_text("\n".join(out) + "\n")
    print("\n".join(out[:40]))


def donde(umbral=1.0):
    sys.path.insert(0, str(AQUI.parent / "arnes"))
    import arnes
    import rasterio
    from rasterio.warp import Resampling, reproject
    from scipy import ndimage as ndi

    filas = [f for f in _leer(MEDIDA) if "error" not in f and f.get("perdida_pct") is not None]
    elegidas = {}
    for c in CANDS:
        for m in MODOS:
            fs = [f for f in filas if f["candidata"] == c and f["modo"] == m]
            p = max(fs, key=lambda f: f["perdida_pct"])
            elegidas.setdefault((p["caso"], str(p["escala"]), c, m, None), "peor")
            pd = max(fs, key=lambda f: f["desplazado"]["peor_perdida_pct"])
            elegidas.setdefault((pd["caso"], str(pd["escala"]), c, m, pd["desplazado"]["peor"]), "peor desplazada")
            for f in fs:
                if f["perdida_pct"] > umbral:
                    elegidas.setdefault((f["caso"], str(f["escala"]), c, m, None), f"> {umbral:g} %")
                if f["desplazado"]["peor_perdida_pct"] > umbral:
                    elegidas.setdefault((f["caso"], str(f["escala"]), c, m, f["desplazado"]["peor"]), f"> {umbral:g} % desplazada")
    specs = {(s["id"], str(s["escala"] or "sin")): s for s in arnes.casos_de("lagos")}
    fabricas = arnes.cargar_candidatas(AQUI / "candidatas.py")
    pasos = {e: (dx, dy) for e, dx, dy in arnes.DESPLAZAMIENTOS}

    def en_rejilla(ruta, banda, caso):
        with rasterio.open(ruta) as s:
            i = banda(s)
            out = np.zeros(caso.forma, s.dtypes[i - 1])
            reproject(s.read(i), out, src_transform=s.transform, src_crs=s.crs, dst_transform=caso.T, dst_crs=caso.crs,
                      resampling=Resampling.nearest)
        return out

    salida = []
    for (cid, esc, c, m, despl), por_que in sorted(elegidas.items(), key=lambda x: (x[0][2], x[0][3], x[0][0], x[0][1])):
        spec = specs[(cid, esc)]
        caso, verdad, bases = arnes.preparar(spec)
        fab = fabricas[c]
        C = sys.modules[fab.__module__]
        usado = arnes.desplazado(caso, *pasos[despl]) if despl else caso
        g, _ = arnes._a_ganchos(fab(usado), usado)
        if m == "sumada" and not caso.render_supuesto:
            g = arnes.componer(g, arnes.S.ganchos_orilla_estricta())
        base = bases["f1"] if m == "sola" else bases["f1e"]
        mascara = arnes.comun.cadena(usado.scene, usado.fuego, **g)
        real = verdad["real"]
        perdido = base & ~mascara & real
        acertado = base & real
        pct = float(perdido.sum() / max(acertado.sum(), 1) * 100)
        fila = next(f for f in filas if f["caso"] == cid and str(f["escala"]) == esc and f["candidata"] == c and f["modo"] == m)
        medido = fila["desplazado"]["perdida_pct"][despl] if despl else fila["perdida_pct"]
        assert abs(pct - medido) < 0.002, f"{cid} @{esc} {c} {m} {despl}: rehecho {pct:.3f} y medido {medido}"
        ha = caso.px_ha
        zona_verdadera = C.zona(fab.zona_nombre, caso)
        zona_usada = C.zona(fab.zona_nombre, usado)
        bandas_tif = arnes._bandas_tif(spec)
        scl = en_rejilla(bandas_tif, lambda s: list(s.descriptions).index("SCL") + 1 if "SCL" in s.descriptions else s.count, caso)
        occ_ruta = arnes.FUENTES / spec["sitio"] / "gsw_occurrence.tif"
        occ = en_rejilla(occ_ruta, lambda s: 1, caso).astype(float) if occ_ruta.exists() else None
        if occ is not None:
            occ[occ > 100] = 0  # 255 = sin dato
        borde_m = ndi.distance_transform_edt(zona_usada) * caso.px_m  # dentro de la zona: metros hasta su borde
        b8a, b12 = caso.scene.bands["B8A"], caso.scene.bands["B12"]
        nbr = np.divide(b8a - b12, b8a + b12, out=np.zeros_like(b8a), where=(b8a + b12) > 0)
        lab, n = ndi.label(perdido, np.ones((3, 3), bool))
        tam = np.bincount(lab.ravel())[1:] if n else np.array([0])
        nombres_scl = {0: "sin dato", 1: "saturado", 2: "oscuro", 3: "sombra de nube", 4: "vegetación", 5: "suelo desnudo",
                       6: "agua", 7: "sin clasificar", 8: "nube media", 9: "nube alta", 10: "cirro", 11: "nieve"}
        r = dict(caso=cid, escala=esc, candidata=c, modo=m, desplazamiento=despl, por_que=por_que,
                 render_supuesto=caso.render_supuesto, perdida_pct=round(pct, 3), perdido_ha=round(float(perdido.sum() * ha), 2),
                 acertado_ha=round(float(acertado.sum() * ha), 1),
                 en_zona_verdadera_pct=round(float((perdido & zona_verdadera).sum() / max(perdido.sum(), 1) * 100), 1),
                 scl_ha={nombres_scl.get(int(k), str(k)): round(float((perdido & (scl == k)).sum() * ha), 2)
                         for k in np.unique(scl[perdido])},
                 borde_ha={"≤ 1 px": round(float((perdido & (borde_m <= caso.px_m * 1.01)).sum() * ha), 2),
                           "2-3 px": round(float((perdido & (borde_m > caso.px_m * 1.01) & (borde_m <= caso.px_m * 3.01)).sum() * ha), 2),
                           "> 3 px": round(float((perdido & (borde_m > caso.px_m * 3.01)).sum() * ha), 2)},
                 trozos=int(n), mayor_trozo_ha=round(float(tam.max() * ha), 2),
                 nbr_perdido=round(float(nbr[perdido].mean()), 3) if perdido.any() else None,
                 nbr_resto_acertado=round(float(nbr[acertado & ~perdido].mean()), 3),
                 px_m=round(caso.px_m, 2), escala_filtros_m=float(caso.scene.filter_scale_m))
        if occ is not None:
            r["gsw_occurrence_ha"] = {etq: round(float((perdido & (occ >= lo) & (occ <= hi)).sum() * ha), 2)
                                      for etq, lo, hi in (("0", 0, 0), ("1-24", 1, 24), ("25-74", 25, 74), ("75-100", 75, 100))}
        salida.append(r)
        print(json.dumps(r, ensure_ascii=False), flush=True)
    (RES / "lagos-donde.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in salida))


if __name__ == "__main__":
    orden = sys.argv[1] if len(sys.argv) > 1 else "tablas"
    if orden == "tablas":
        tablas()
    elif orden == "donde":
        donde(float(sys.argv[sys.argv.index("--umbral") + 1]) if "--umbral" in sys.argv else 1.0)
    else:
        raise SystemExit(__doc__)
