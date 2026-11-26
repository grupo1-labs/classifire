"""R33, prueba de humo en Sierra Oeste (diseño): qué parte de la orilla que marca F1 cae dentro del agua de cada modelo.

Casos: el control del 16 jul y el 8 ago, en png-lineal y cb-por-defecto-jpg (los del arnés de R32, con su caché:
F1, F1 + orilla_estricta, la referencia, la sobra y «cerca del agua»). Cada imagen se infiere una vez y se mide con
la caché a 20 m y sin escala (F1 cambia con la escala; la imagen no).

Métricas, con el agua del modelo dilatada 0, 20, 40 y 60 m (píxel real de 20 m):
- escena: la orilla de F1 (lo marcado a > 100 m de la referencia y a ≤ 60 m del agua de SCL, WorldCover o GSW) y,
  aparte, la de F1 + orilla_estricta; qué parte cae dentro; y qué parte del quemado de referencia que F1 acierta
  cae dentro (el riesgo; la puerta de verdad la mide el arnés);
- el Burguillo como en `r32-agua-externa/fuentes-calculadas/diagnostico.py`: lo marcado a ≤ 200 m del polígono
  del MITECO, lo que cae dentro y la referencia que cae dentro.

Uso, en el MINIPC desde backend/ con el venv de R33 (un proceso por modelo; mira `free -g` antes):
    V=../data/external/r33-vision/venv/bin/python
    nohup $V ../research/prototipos/r33-vision-agua/modelos/humo.py correr ml4floods-rgbi --lados 3864 1932 1288 --hilos 4 > log 2>&1 &
    $V ../research/prototipos/r33-vision-agua/modelos/humo.py tiempo ml4floods-rgbi --lados 4965 3310 --hilos 8
    $V ../research/prototipos/r33-vision-agua/modelos/humo.py bandas ml4floods-rgbi ml4floods-bgriswirs --lado 1288
    $V ../research/prototipos/r33-vision-agua/modelos/humo.py ventanas   # coste de inferir solo junto a F1 y agua oscura
    $V ../research/prototipos/r33-vision-agua/modelos/humo.py tabla      # resultados/humo.md desde los JSONL
    $V ../research/prototipos/r33-vision-agua/modelos/humo.py figura     # resultados/burguillo-8ago.png
Salidas: resultados/humo-<modelo>.jsonl, tiempos-<modelo>.jsonl y bandas.jsonl (aquí); máscaras en
data/external/r33-vision/mascaras. `bandas`: el agua del par frente a la del bandas.tif (B08 y B11 reales o
sustituidos) y frente a la SCL = 6 (IoU), a 20 m.
"""
import argparse
import json
import resource
import sys
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
P = AQUI.parents[1]  # research/prototipos
sys.path[:0] = [str(AQUI), str(P / "r32-agua-externa/arnes"), str(P / "r32-agua-externa/fuentes-calculadas")]
import inferir as I  # noqa: E402

RES = AQUI / "resultados"
MASCARAS = I.REPO / "data/external/r33-vision/mascaras"
CASOS = ("16jul/png-lineal", "16jul/cb-por-defecto-jpg", "8ago/png-lineal", "8ago/cb-por-defecto-jpg")
MARGENES = (0, 20, 40, 60)
JUNTO_M = 200.0


def _specs():
    import arnes
    return [s for s in arnes.casos_de("sierra") if s["id"] in CASOS]


def _burguillo(caso):
    import fuentes_calculadas as fc
    g = next(g for g, p in fc.embalses_miteco(caso.caja_lonlat) if p["NOMBRE"] == "BURGUILLO, EL")
    return fc._poligonos_a_rejilla([g], caso.crs, caso.T, caso.forma)


def _ha(m, px_ha):
    return round(float(m.sum() * px_ha), 1)


def _pct(a, b):
    return round(100 * a / b, 1) if b > 0 else None


def metricas(zona, caso, verdad, bases, junto):
    """Lo que cae dentro de la zona dilatada 0–60 m: orilla de F1 y de F1+estricta, referencia y el Burguillo."""
    import arnes
    dist = arnes.distancia_m(zona, caso.T)
    px = caso.px_ha
    sobra, real, cerca = verdad["sobra"], verdad["real"], verdad["cerca_agua"]
    f1, f1e = bases["f1"], bases["f1e"]
    r = dict(zona_ha=_ha(zona, px), orilla_f1_ha=_ha(f1 & sobra & cerca, px), orilla_f1e_ha=_ha(f1e & sobra & cerca, px),
             real_f1_ha=_ha(f1 & real, px) if real is not None else None,
             burguillo_f1_ha=_ha(f1 & junto, px), burguillo_real_ha=_ha(real & junto, px) if real is not None else None)
    for m in MARGENES:
        z = dist <= m
        d = dict(orilla_f1=_ha(f1 & sobra & cerca & z, px), orilla_f1e=_ha(f1e & sobra & cerca & z, px),
                 sobra_f1=_ha(f1 & sobra & z, px), burguillo_f1=_ha(f1 & junto & z, px),
                 burguillo_sobra=_ha(f1 & junto & sobra & z, px))
        d["orilla_f1_pct"] = _pct(d["orilla_f1"], r["orilla_f1_ha"])
        d["orilla_f1e_pct"] = _pct(d["orilla_f1e"], r["orilla_f1e_ha"])
        d["burguillo_f1_pct"] = _pct(d["burguillo_f1"], r["burguillo_f1_ha"])
        if real is not None:
            d["real_f1"] = _ha(f1 & real & z, px)
            d["real_f1_pct"] = _pct(d["real_f1"], r["real_f1_ha"])
            d["burguillo_real"] = _ha(real & junto & z, px)
            d["burguillo_real_pct"] = _pct(d["burguillo_real"], r["burguillo_real_ha"])
        r[f"m{m}"] = d
    return r


def correr(modelo, lados, hilos):
    import arnes
    RES.mkdir(exist_ok=True)
    salida = RES / f"humo-{modelo}.jsonl"
    specs = _specs()
    for carpeta in dict.fromkeys(s["carpeta"] for s in specs):
        bandas, valid, rgb8 = I.bandas_de_caso(carpeta)
        for lado in lados:
            r = I._correr(modelo, bandas, valid, rgb8, lado, True, hilos)
            cid = next(s["id"] for s in specs if s["carpeta"] == carpeta)
            f = MASCARAS / "sierra" / f"{cid.replace('/', '__')}__{modelo}__{lado}.npz"
            f.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(f, prob=r["prob"].astype(np.float16), **({} if r["vaso"] is None else {"vaso": r["vaso"]}))
            for s in (s for s in specs if s["carpeta"] == carpeta):
                caso, verdad, bases = arnes.preparar(s)
                junto = arnes.distancia_m(_burguillo(caso), caso.T) <= JUNTO_M
                zonas = {"agua": r["agua"]} | ({} if r["vaso"] is None else {"vaso": r["vaso"]})
                for nombre, z in zonas.items():
                    fila = dict(modelo=modelo, caso=s["id"], escala=s["escala"], lado_max=lado, factor=r["factor"],
                                mapeo=r["mapeo"], salida=nombre, segundos=r["segundos"], hilos=hilos,
                                render_supuesto=caso.render_supuesto, ram_max_gb=round(
                                    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 2),
                                **metricas(z, caso, verdad, bases, junto))
                    if "sam2" in r["extra"]:
                        fila["sam2"] = r["extra"]["sam2"]
                    with salida.open("a") as fh:
                        fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
                    m60 = fila["m60"]
                    print(s["id"], s["escala"], lado, nombre, r["segundos"], "s; orilla F1 dentro a 60 m:",
                          m60["orilla_f1_pct"], "%; real dentro:", m60.get("real_f1_pct"), "%", flush=True)


def tiempo(modelo, lados, hilos, caso_id="8ago/cb-por-defecto-jpg", forma=(6141, 9930)):
    """Segundos y RAM del modelo a 9930×6141 (el caso reescalado por vecino, como `arnes.py tiempo`)."""
    import cv2
    s = next(s for s in _specs() if s["id"] == caso_id)
    bandas, valid, rgb8 = I.bandas_de_caso(s["carpeta"])
    gr = lambda x: cv2.resize(x, (forma[1], forma[0]), interpolation=cv2.INTER_NEAREST)  # noqa: E731
    bandas = {k: gr(v) for k, v in bandas.items()}
    valid, rgb8 = gr(valid.astype(np.uint8)) > 0, gr(rgb8)
    RES.mkdir(exist_ok=True)
    for lado in lados:
        t = time.perf_counter()
        r = I._correr(modelo, bandas, valid, rgb8, lado, True, hilos)
        fila = dict(modelo=modelo, forma=list(forma), lado_max=lado, factor=r["factor"], hilos=hilos,
                    segundos_modelo=r["segundos"], segundos_total=round(time.perf_counter() - t, 2),
                    ram_max_gb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 2))
        print(fila, flush=True)
        with (RES / f"tiempos-{modelo}.jsonl").open("a") as fh:
            fh.write(json.dumps(fila) + "\n")


def bandas(modelos, lado, hilos):
    """El efecto del render y de las sustituciones: el agua del par frente a la del bandas.tif (con B08 y B11 reales y
    con las mismas sustituciones), y cada una frente al agua de la SCL (=6) de la escena, que la app no tiene."""
    import arnes
    import rasterio
    RES.mkdir(exist_ok=True)
    iou = lambda a, b: round(float((a & b).sum() / max((a | b).sum(), 1)), 3)  # noqa: E731
    for s in _specs():
        if s["escala"] != 20.0:
            continue
        tif = arnes._bandas_tif(s)
        with rasterio.open(tif) as src:
            scl = src.read(src.descriptions.index("SCL") + 1) == 6
        for modelo in modelos:
            par = I.inferir(modelo, s["carpeta"], lado, hilos)["agua"]
            sus = I.inferir_bandas(modelo, tif, lado, hilos, sustituir=True)["agua"]
            reales = I.inferir_bandas(modelo, tif, lado, hilos, sustituir=False)["agua"]
            fila = dict(modelo=modelo, caso=s["id"], lado_max=lado, iou_par_reales=iou(par, reales),
                        iou_sustituidas_reales=iou(sus, reales), iou_scl=dict(par=iou(par, scl), sustituidas=iou(sus, scl),
                                                                              reales=iou(reales, scl)),
                        px=dict(par=int(par.sum()), sustituidas=int(sus.sum()), reales=int(reales.sum()), scl=int(scl.sum())))
            print(fila, flush=True)
            with (RES / "bandas.jsonl").open("a") as fh:
                fh.write(json.dumps(fila, ensure_ascii=False) + "\n")


def ventanas(tesela=256, cerca_px=3, s_tesela=0.58):
    """Cuánto costaría inferir a resolución completa solo en las teselas donde F1 marca algo junto a agua oscura.

    Agua oscura (barata, del par): NDWI(B03, B8A) > 0 y B12 < 0,05. Teselas de `tesela` px con algún píxel de F1 a
    ≤ cerca_px px de ella. s_tesela: segundos por tesela con borde en el portátil (onnxruntime, 8 hilos: 56 s por
    3864×2564 → 0,37 s por 256², ×1,56 por el borde de 32 px). Da qué parte de la orilla de F1 cae en esas teselas.
    """
    import arnes
    RES.mkdir(exist_ok=True)
    for s in _specs():
        caso, verdad, bases = arnes.preparar(s)
        b, valid, _ = I.bandas_de_caso(s["carpeta"])
        oscura = ((b["B03"] - b["B8A"]) / np.maximum(b["B03"] + b["B8A"], 1e-6) > 0) & (b["B12"] < 0.05) & valid
        marca = bases["f1"] & (ndi.distance_transform_edt(~oscura) <= cerca_px)
        h, w = marca.shape
        ny, nx = -(-h // tesela), -(-w // tesela)
        pad = np.zeros((ny * tesela, nx * tesela), bool)
        pad[:h, :w] = marca
        sel = pad.reshape(ny, tesela, nx, tesela).any(axis=(1, 3))
        cubre = np.kron(sel, np.ones((tesela, tesela), bool))[:h, :w]
        orilla = bases["f1"] & verdad["sobra"] & verdad["cerca_agua"]
        fila = dict(caso=s["id"], escala=s["escala"], teselas=int(sel.sum()), de=int(sel.size),
                    area_pct=round(100 * sel.sum() / sel.size, 1), s_estimados=round(float(sel.sum() * s_tesela), 1),
                    orilla_f1_en_teselas_pct=_pct(float((orilla & cubre).sum()), float(orilla.sum())))
        print(fila, flush=True)
        with (RES / "ventanas.jsonl").open("a") as fh:
            fh.write(json.dumps(fila) + "\n")


def tabla():
    filas = [json.loads(x) for f in sorted(RES.glob("humo-*.jsonl")) for x in f.read_text().splitlines() if x.strip()]
    out = ["| Modelo | Salida | Caso | Escala | Lado (factor) | s | Agua (ha) | Orilla F1 (ha) | dentro 0/20/40/60 m (%) "
           "| Orilla F1+estricta dentro 60 m (%) | Real que F1 acierta dentro 0/20/40/60 m (%) "
           "| Burguillo: F1 dentro 0/60 m (%) | Burguillo: referencia dentro 0/60 m (%) |",
           "|---|---|---|---|---|---:|---:|---:|---|---:|---|---|---|"]
    for r in sorted(filas, key=lambda r: (r["modelo"], r["salida"], r["caso"], str(r["escala"]), -r["lado_max"])):
        g = lambda k: "/".join(str(r[f"m{m}"].get(k)) for m in MARGENES)  # noqa: E731
        out.append(f"| {r['modelo']} | {r['salida']} | {r['caso']} | {r['escala'] or 'sin'} | {r['lado_max']} ({r['factor']}) "
                   f"| {r['segundos']} | {r['zona_ha']} | {r['orilla_f1_ha']} | {g('orilla_f1_pct')} "
                   f"| {r['m60']['orilla_f1e_pct']} | {g('real_f1_pct')} "
                   f"| {r['m0']['burguillo_f1_pct']}/{r['m60']['burguillo_f1_pct']} "
                   f"| {r['m0'].get('burguillo_real_pct')}/{r['m60'].get('burguillo_real_pct')} |")
    t = [json.loads(x) for f in sorted(RES.glob("tiempos-*.jsonl")) for x in f.read_text().splitlines() if x.strip()]
    out += ["", "| Modelo | Forma | Lado (factor) | Hilos | s modelo | s total | RAM máx. (GB) |", "|---|---|---|---:|---:|---:|---:|"]
    out += [f"| {r['modelo']} | {r['forma'][1]}×{r['forma'][0]} | {r['lado_max']} ({r['factor']}) | {r['hilos']} "
            f"| {r['segundos_modelo']} | {r['segundos_total']} | {r['ram_max_gb']} |" for r in t]
    (RES / "humo.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


def figura(caso_id="8ago/png-lineal", lado=1288):
    """Un panel por modelo en torno al Burguillo: magenta F1, amarillo el borde de la referencia, cian el agua."""
    import arnes
    from PIL import Image, ImageDraw
    s = next(s for s in _specs() if s["id"] == caso_id and s["escala"] == 20.0)
    caso, verdad, bases = arnes.preparar(s)
    poli = _burguillo(caso)
    filas, cols = np.nonzero(poli)
    m = int(1000 / caso.px_m)
    f0, f1_, c0, c1 = max(filas.min() - m, 0), filas.max() + m, max(cols.min() - m, 0), cols.max() + m
    with Image.open(next(caso.carpeta.glob("true_color.*"))) as im:
        fondo = np.asarray(im.convert("L"))[f0:f1_, c0:c1].astype(float)
    borde = lambda x: x & ~ndi.binary_erosion(x)  # noqa: E731
    paneles = []
    for f in sorted((MASCARAS / "sierra").glob(f"{caso_id.replace('/', '__')}__*__{lado}.npz")):
        z = np.load(f)
        for nombre, zona in (("agua", z["prob"] > 0.5),) + ((("vaso", z["vaso"]),) if "vaso" in z else ()):
            rgb = np.repeat((fondo * 0.6)[..., None], 3, 2).astype(np.uint8)
            rgb[bases["f1"][f0:f1_, c0:c1]] = (230, 0, 200)
            if verdad["real"] is not None:
                rgb[borde(verdad["real"][f0:f1_, c0:c1])] = (255, 230, 0)
            rgb[borde(zona[f0:f1_, c0:c1])] = (0, 230, 255)
            im = Image.fromarray(rgb)
            ImageDraw.Draw(im).text((6, 6), f"{caso_id} · {f.stem.split('__')[2]} · {nombre} · lado {lado}",
                                    fill=(255, 255, 255))
            paneles.append(im)
    w, h = paneles[0].size
    cols_ = 3
    hoja = Image.new("RGB", (cols_ * w, -(-len(paneles) // cols_) * h))
    for i, im in enumerate(paneles):
        hoja.paste(im, ((i % cols_) * w, (i // cols_) * h))
    hoja.thumbnail((1500, 1500))
    dest = RES / f"burguillo-{caso_id.split('/')[0]}-{lado}.png"
    hoja.save(dest, optimize=True)
    print(dest, dest.stat().st_size // 1024, "KB")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    for n in ("correr", "tiempo"):
        p = sub.add_parser(n)
        p.add_argument("modelo", choices=list(I.MAPEO))
        p.add_argument("--lados", type=int, nargs="+", default=[3864, 1932, 1288])
        p.add_argument("--hilos", type=int, default=4)
    sub.add_parser("tabla")
    sub.add_parser("ventanas")
    p = sub.add_parser("bandas")
    p.add_argument("modelos", nargs="+", choices=list(I.MAPEO))
    p.add_argument("--lado", type=int, default=1288)
    p.add_argument("--hilos", type=int, default=4)
    p = sub.add_parser("figura")
    p.add_argument("--caso", default="8ago/png-lineal")
    p.add_argument("--lado", type=int, default=1288)
    a = ap.parse_args()
    if a.orden == "correr":
        correr(a.modelo, a.lados, a.hilos)
    elif a.orden == "tiempo":
        tiempo(a.modelo, a.lados, a.hilos)
    elif a.orden == "tabla":
        tabla()
    elif a.orden == "bandas":
        bandas(a.modelos, a.lado, a.hilos)
    elif a.orden == "ventanas":
        ventanas()
    else:
        figura(a.caso, a.lado)


if __name__ == "__main__":
    main()
