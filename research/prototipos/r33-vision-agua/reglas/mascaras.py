"""R33 reglas: lo que quita cada candidata congelada de R33 en «lagos», en disco, y dónde pierde quemado real.

Uso (MINIPC, desde backend/, con el venv de R33, que tiene torch y scikit-learn):
    V=../data/external/r33-vision/venv/bin/python; R=../research/prototipos/r33-vision-agua/reglas
    OMP_NUM_THREADS=4 $V $R/mascaras.py guardar [--procesos 2] [--bateria lagos]
        → data/external/r33-vision/mascaras/lagos/<caso>@<escala>.npz (bits; se salta lo que ya está)
    $V $R/mascaras.py diagnostico <caso> <escala> [<candidata> ...]   # dónde cae el quemado real perdido
    $V $R/mascaras.py vaso > $R/resultados/lagos-vaso.md              # la orilla de F1: junto al agua de hoy o solo vaso
    $V $R/mascaras.py prueba

Cada .npz guarda, en la rejilla del caso y con np.packbits: `f1` (lo que marca la app), `real` (la referencia, si la
hay), `estricta` (lo que quita orilla_estricta, aunque con render supuesto la app no la aplique), `quita__<candidata>`
(lo que quita cada candidata en modo «sola»), `sam2_agua` y `sam2_oscura` (la zona de SAM 2) y `clasif_097` y
`clasif_099` (lo que el clasificador llama orilla o vaso, de la v1); y en `info`, la forma y el render.
No cambia nada congelado: usa candidatas.py (SAM 2) y ../clasificador/candidatas*.py tal cual.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
P = AQUI.parents[1]
sys.path.insert(0, str(P / "r32-agua-externa/arnes"))
import arnes  # noqa: E402

MODULOS = [AQUI / "candidatas.py", AQUI.parent / "clasificador/candidatas.py",
           AQUI.parent / "clasificador/candidatas_v2.py"]
CONGELADAS = ["sam2-agua-oscura", "sam2-agua-oscura-quitar60", "sam2-agua", "clasif_vaso", "clasif_vaso_estricto",
              "clasif_trozo", "clasif_trozo_estricto"]
SALIDA = P.parents[1] / "data/external/r33-vision/mascaras/lagos"


def ruta(spec):
    return SALIDA / f"{spec['id'].replace('/', '__')}@{'sin' if spec['escala'] is None else int(spec['escala'])}.npz"


def candidatas():
    todas = {}
    for m in MODULOS:
        todas.update(arnes.cargar_candidatas(m))
    return {k: todas[k] for k in CONGELADAS}


def quitado(caso, f1, ganchos):
    return f1 & ~arnes.comun.cadena(caso.scene, caso.fuego, **ganchos)


def guardar(spec):
    f = ruta(spec)
    if f.exists():
        return f"{spec['id']} @{spec['escala']}: ya estaba"
    caso, verdad, bases = arnes.preparar(spec)
    f1 = bases["f1"]
    z = dict(f1=f1, estricta=quitado(caso, f1, arnes.S.ganchos_orilla_estricta()))
    if verdad["real"] is not None:
        z["real"] = verdad["real"]
    cands = candidatas()
    sam = cands["sam2-agua-oscura"].__globals__  # el módulo de candidatas.py tal como lo cargó el arnés
    z["sam2_agua"] = sam["sam2"](caso)[0]
    z["sam2_oscura"] = sam["_oscura"](caso)
    for nombre, fabrica in cands.items():
        salida = fabrica(caso)
        g, _ = arnes._a_ganchos(salida, caso)
        if nombre in ("clasif_vaso", "clasif_vaso_estricto"):  # su quitar_pixel ES la máscara del modelo
            visto = {}
            qp = g["quitar_pixel"]
            g = dict(g, quitar_pixel=lambda b, q, qp=qp, visto=visto: visto.setdefault("m", qp(b, q)))
            z[f"quita__{nombre}"] = quitado(caso, f1, g)
            z["clasif_097" if nombre == "clasif_vaso" else "clasif_099"] = visto["m"]
        else:
            z[f"quita__{nombre}"] = quitado(caso, f1, g)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, info=json.dumps(dict(forma=list(f1.shape), render_supuesto=caso.render_supuesto,
                                                   px_ha=caso.px_ha, escala_filtros_m=caso.scene.filter_scale_m)),
                        **{k: np.packbits(v) for k, v in z.items()})
    tmp.replace(f)
    return f"{spec['id']} @{spec['escala']}: guardado"


def cargar(f):
    z = np.load(f)
    info = json.loads(str(z["info"]))
    n = info["forma"][0] * info["forma"][1]
    return {k: np.unpackbits(z[k])[:n].reshape(info["forma"]).astype(bool) for k in z.files if k != "info"}, info


def diagnostico(caso_id, escala, nombres=None):
    """Por candidata: el quemado real perdido, su distancia al agua de SAM 2 y si está en el trozo de la orilla."""
    escala_txt = "sin" if escala in ("sin", "None") else str(int(float(escala)))
    m, info = cargar(SALIDA / f"{caso_id.replace('/', '__')}@{escala_txt}.npz")
    if "real" not in m:
        return "sin referencia"
    lineas = [f"{caso_id} @{escala_txt}: render supuesto {info['render_supuesto']}, F1 {m['f1'].sum() * info['px_ha']:.1f} ha, "
              f"real acertado {(m['f1'] & m['real']).sum() * info['px_ha']:.1f} ha"]
    d_agua = ndi.distance_transform_edt(~m["sam2_agua"]) if m["sam2_agua"].any() else None
    for k in [k for k in m if k.startswith("quita__")] + ["estricta"]:
        nombre = k.split("__", 1)[-1]
        if nombres and nombre not in nombres:
            continue
        perdido = m[k] & m["real"]
        base = (m["f1"] & m["real"]).sum()
        txt = f"- {nombre}: pierde {perdido.sum() * info['px_ha']:.2f} ha ({perdido.sum() / max(base, 1) * 100:.2f} %)"
        if perdido.any():
            etiquetas, n = ndi.label(perdido)
            tam = np.bincount(etiquetas.ravel())[1:]
            txt += f"; en {n} trozos (el mayor {tam.max() * info['px_ha']:.2f} ha)"
            if d_agua is not None:
                d = d_agua[perdido]
                txt += (f"; dentro del agua de SAM 2 {np.mean(d == 0) * 100:.0f} %, a ≤ 3 px {np.mean(d <= 3) * 100:.0f} %, "
                        f"mediana {np.median(d):.0f} px")
            if "clasif_099" in m and nombre.startswith("clasif"):
                mm = m["clasif_099" if "estricto" in nombre else "clasif_097"]
                txt += f"; llamado orilla por el clasificador {np.mean(mm[perdido]) * 100:.0f} %"
        lineas.append(txt)
    return "\n".join(lineas)


def vaso(bateria="lagos"):
    """Markdown por sitio: la orilla que marca F1 (a > 100 m de la referencia y a ≤ 60 m de agua de alguna fuente),
    partida en «junto al agua de hoy» (a ≤ 60 m de la SCL 6 de la escena) y «solo vaso» (a ≤ 60 m de GSW o WorldCover,
    no de la SCL), y lo que quita de cada parte cada candidata (modo «sola»; orilla_estricta como en la app)."""
    filas = defaultdict(lambda: defaultdict(float))
    nombres = ["estricta"] + [f"quita__{c}" for c in CONGELADAS]
    for spec in arnes.casos_de(bateria):
        f = ruta(spec)
        if not f.exists():
            continue
        m, info = cargar(f)
        z = np.load(arnes.ruta_cache(spec))
        sobra = z["sobra"]
        cerca = {k.split("__", 1)[1]: z[k] for k in z.files if k.startswith("cerca__")}
        scl = cerca.get("scl", np.zeros_like(sobra))
        alguna = np.logical_or.reduce(list(cerca.values()))
        partes = {"hoy": sobra & scl, "vaso": sobra & alguna & ~scl}
        fila = filas[(spec["tipo"], spec["sitio"])]
        for p, mp in partes.items():
            fila[f"f1_{p}"] += (m["f1"] & mp).sum() * info["px_ha"]
            for n in nombres:
                q = m[n] if not (n == "estricta" and info["render_supuesto"]) else np.zeros_like(mp)
                fila[f"{n}_{p}"] += (q & mp).sum() * info["px_ha"]
    cab = ["estricta"] + CONGELADAS
    out = ["| sitio | tipo | F1: junto al agua de hoy ha | F1: solo vaso ha | "
           + " | ".join(f"{c}: hoy / vaso" for c in cab) + " |", "|---|---|---|---|" + "---|" * len(cab)]
    total = defaultdict(float)
    for (tipo, sitio), fila in sorted(filas.items()):
        for k, v in fila.items():
            total[(tipo, k)] += v
        out.append(f"| {sitio} | {tipo} | {fila['f1_hoy']:.0f} | {fila['f1_vaso']:.0f} | " + " | ".join(
            f"{fila[f'{n}_hoy']:.0f} / {fila[f'{n}_vaso']:.0f}" for n in nombres) + " |")
    for tipo in ("incendio", "sequia"):
        t = {k: v for (tp, k), v in total.items() if tp == tipo}
        if t:
            out.append(f"| **total** | {tipo} | {t['f1_hoy']:.0f} | {t['f1_vaso']:.0f} | " + " | ".join(
                f"{t[f'{n}_hoy']:.0f} ({t[f'{n}_hoy'] / max(t['f1_hoy'], 1e-9) * 100:.0f} %) / "
                f"{t[f'{n}_vaso']:.0f} ({t[f'{n}_vaso'] / max(t['f1_vaso'], 1e-9) * 100:.0f} %)" for n in nombres) + " |")
    return "\n".join(out).replace("estricta:", "orilla_estricta (app):", 1)


def prueba():
    a = np.zeros((5, 7), bool)
    a[1:3, 2:6] = True
    f = SALIDA.parent / "prueba-lagos.npz"
    np.savez_compressed(f, info=json.dumps(dict(forma=[5, 7], render_supuesto=False, px_ha=1.0)), f1=np.packbits(a))
    m, info = cargar(f)
    assert (m["f1"] == a).all() and info["forma"] == [5, 7]
    f.unlink()
    print("prueba: bien")


def main():
    orden = sys.argv[1] if len(sys.argv) > 1 else "prueba"
    if orden == "guardar":
        import multiprocessing as mp
        procesos = int(sys.argv[sys.argv.index("--procesos") + 1]) if "--procesos" in sys.argv else 2
        bateria = sys.argv[sys.argv.index("--bateria") + 1] if "--bateria" in sys.argv else "lagos"
        specs = arnes.casos_de(bateria)
        candidatas()  # que los módulos se carguen antes del fork
        with mp.get_context("fork").Pool(procesos) as pool:
            for i, txt in enumerate(pool.imap_unordered(guardar, specs), 1):
                print(f"[{i}/{len(specs)}] {txt}", flush=True)
    elif orden == "vaso":
        print(vaso(sys.argv[2] if len(sys.argv) > 2 else "lagos"))
    elif orden == "diagnostico":
        print(diagnostico(sys.argv[2], sys.argv[3], sys.argv[4:] or None))
    else:
        prueba()


if __name__ == "__main__":
    main()
