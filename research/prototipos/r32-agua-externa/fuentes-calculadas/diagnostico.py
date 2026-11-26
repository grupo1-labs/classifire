"""R32, diagnóstico de diseño en el Burguillo (y en San Juan, el embalse de 40,385 N 4,339 O de R17): qué parte de lo que marca F1 junto al embalse cae dentro de cada vaso
(con 0, 20, 40 y 60 m de margen) y qué parte del quemado de referencia.

Sierra Oeste es de diseño (cuenta para el beneficio, no como prueba). Casos: el control del 16 jul y el 8 ago, en
`png-lineal` a 20 m (F1, la app). «Junto al embalse»: a ≤ 200 m del polígono del MITECO del embalse. La referencia
es la del arnés: el 8 ago, el quemado de EMSR900; el 16 jul, los trozos de F1 que tocan el fuego activo (El Barraco).

Uso, desde backend/ (en la máquina con data/external/r32-agua/fuentes/sierra-oeste-2026 preparada):
    uv run python ../research/prototipos/r32-agua-externa/fuentes-calculadas/diagnostico.py
Escribe diagnostico.json, la tabla de diagnostico.md (entre sus marcas) y diagnostico-burguillo-<caso>.png en esta
carpeta. En la figura, sobre la True Color: magenta, lo que marca F1; amarillo, el borde de la referencia; cian, el
borde de la zona de cada fuente (sin margen).
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parent / "arnes")]
import arnes  # noqa: E402
import fuentes_calculadas as fc  # noqa: E402

CASOS = ("16jul/png-lineal", "8ago/png-lineal")
MARGENES = (0, 20, 40, 60)
JUNTO_M = 200.0
EMBALSES = ("BURGUILLO, EL", "SAN JUAN")


def poligono(caso, nombre):
    g = next(g for g, p in fc.embalses_miteco(caso.caja_lonlat) if p["NOMBRE"] == nombre)
    return fc._poligonos_a_rejilla([g], caso.crs, caso.T, caso.forma)


def _filas(cid, embalse, caso, f1, real, sobra, zonas):
    junto = arnes.distancia_m(poligono(caso, embalse), caso.T) <= JUNTO_M
    px = caso.px_ha
    base = dict(caso=cid, embalse=embalse, f1_junto_ha=round(float((f1 & junto).sum() * px), 1),
                f1_junto_sobra_ha=round(float((f1 & junto & sobra).sum() * px), 1),
                real_junto_ha=round(float((real & junto).sum() * px), 1) if real is not None else None)
    filas = []
    for fu, dist in zonas.items():
        for m in MARGENES:
            z = dist <= m
            r = dict(base, fuente=fu, margen_m=m,
                     zona_junto_ha=round(float((z & junto).sum() * px), 1),
                     f1_dentro_ha=round(float((f1 & junto & z).sum() * px), 1),
                     f1_sobra_dentro_ha=round(float((f1 & junto & sobra & z).sum() * px), 1))
            r["f1_dentro_pct"] = round(100 * r["f1_dentro_ha"] / max(base["f1_junto_ha"], 1e-9), 1)
            if real is not None:
                r["real_dentro_ha"] = round(float((real & junto & z).sum() * px), 1)
                r["real_dentro_pct"] = round(100 * r["real_dentro_ha"] / max(base["real_junto_ha"], 1e-9), 1)
                r["real_escena_dentro_ha"] = round(float((real & z).sum() * px), 1)
            filas.append(r)
            print(r, flush=True)
    return filas


def figura(cid, caso, f1, real, zonas, poli):
    """Cuatro paneles (uno por fuente) en torno al Burguillo, con 1 km de margen."""
    from PIL import Image, ImageDraw
    filas, cols = np.nonzero(poli)
    m = int(1000 / caso.px_m)
    f0, f1_, c0, c1 = max(filas.min() - m, 0), filas.max() + m, max(cols.min() - m, 0), cols.max() + m
    with Image.open(next(caso.carpeta.glob("true_color.*"))) as im:
        fondo = np.asarray(im.convert("L"))[f0:f1_, c0:c1].astype(float)
    borde = lambda x: x & ~ndi.binary_erosion(x)  # noqa: E731
    paneles = []
    for fu, dist in zonas.items():
        rgb = np.repeat((fondo * 0.6)[..., None], 3, 2).astype(np.uint8)
        rgb[f1[f0:f1_, c0:c1]] = (230, 0, 200)
        if real is not None:
            rgb[borde(real[f0:f1_, c0:c1])] = (255, 230, 0)
        rgb[borde(dist[f0:f1_, c0:c1] <= 0)] = (0, 230, 255)
        im = Image.fromarray(rgb)
        ImageDraw.Draw(im).text((6, 6), f"{cid} · {fu}", fill=(255, 255, 255))
        paneles.append(im)
    w, h = paneles[0].size
    hoja = Image.new("RGB", (2 * w, 2 * h))
    for i, im in enumerate(paneles):
        hoja.paste(im, ((i % 2) * w, (i // 2) * h))
    hoja.save(AQUI / f"diagnostico-burguillo-{cid.split('/')[0]}.png", optimize=True)


def main():
    specs = {s["id"]: s for s in arnes.casos_de("sierra") if s["escala"] == 20.0}
    filas = []
    for cid in CASOS:
        caso, verdad, bases = arnes.preparar(specs[cid])
        f1, real, sobra = bases["f1"], verdad["real"], verdad["sobra"]
        zonas = {fu: arnes.distancia_m(fc.mascara(f"sierra-oeste-2026/{fu}", caso.crs, caso.T, caso.forma), caso.T)
                 for fu in fc.FUENTES_CALCULADAS}
        for embalse in EMBALSES:
            filas += _filas(cid, embalse, caso, f1, real, sobra, zonas)
        figura(cid, caso, f1, real, zonas, poligono(caso, EMBALSES[0]))
    (AQUI / "diagnostico.json").write_text(json.dumps(filas, ensure_ascii=False, indent=1))
    tabla = ["| Caso | Embalse | Fuente | Margen | Zona junto (ha) | F1 junto (ha) | F1 dentro (ha, %) | de ello sobra (ha) | Referencia junto (ha) "
             "| Referencia dentro (ha, %) | Referencia de toda la escena dentro (ha) |",
             "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in filas:
        tabla.append(f"| {r['caso']} | {r['embalse']} | {r['fuente']} | {r['margen_m']} m | {r['zona_junto_ha']} | "
                     f"{r['f1_junto_ha']} | {r['f1_dentro_ha']} "
                     f"({r['f1_dentro_pct']} %) | {r['f1_sobra_dentro_ha']} | {r['real_junto_ha']} | "
                     f"{r.get('real_dentro_ha')} ({r.get('real_dentro_pct')} %) | {r.get('real_escena_dentro_ha')} |")
    md = AQUI / "diagnostico.md"
    texto = md.read_text() if md.exists() else "<!-- tabla:inicio -->\n<!-- tabla:fin -->\n"
    ini, fin = texto.index("<!-- tabla:inicio -->"), texto.index("<!-- tabla:fin -->")
    md.write_text(texto[:ini] + "<!-- tabla:inicio -->\n" + "\n".join(tabla) + "\n" + texto[fin:])


if __name__ == "__main__":
    main()
