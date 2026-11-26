"""R32 + R33, examen final: las candidatas CONGELADAS en los tres pares oficiales (data/reto), sin escala (como llega
el par: la app supone 60 m/px) y con la escala del registro del examen temprano; solas sobre F1 y sumadas a
orilla_estricta (OE). Solo mide: no ajusta nada.

Candidatas (las congeladas, sin tocar su código):
- R32 (reglas/CONGELADAS.md, 13:29): gsw_quitar, osm_quitar. Georreferenciadas: la zona se rasteriza con la
  georreferencia DEL REGISTRO; las fuentes, las de avance-r32 (huella entera del registro).
- R33 reglas (reglas/CONGELADAS.md, 14:12): sam2-agua-oscura, sam2-agua-oscura-quitar60, sam2-agua (control).
- R33 clasificador (clasificador/CONGELADO.md, 14:13 y 14:24): clasif_vaso, clasif_vaso_estricto (v1), clasif_trozo,
  clasif_trozo_estricto (v2).

Uso, desde backend/:
  MINIPC (venv de R33: torch, transformers y scikit-learn; wildfire desde backend/src):
    V=../data/external/r33-vision/venv/bin/python; F=../research/prototipos/r32-agua-externa/examen/final.py
    $V $F huellas                                  # sha256 de lo congelado → final-huellas-<máquina>.json
    $V $F medir <par> <sin|reg> [--solo X ...]     # → final-<par>-<esc>.jsonl, <par>/final-masas@<esc>.json y
                                                   #   data/external/r32-agua/examen/final/<par>/final@<esc>.npz
    $V $F recortes <par>                           # <par>/final-recorte-*.png, desde las máscaras guardadas
  PORTÁTIL (un proceso pesado a la vez: el candado de data/external/apoyo/locks/pesado.lock):
    flock -x ../data/external/apoyo/locks/pesado.lock uv run --with scikit-learn==1.9.1 python $F tiempo [--solo X ...]
    uv run python $F tabla                         # las tablas de FINAL.md

<par> = madrid-avila | la-mierla-guadalajara | niebla-huelva.
- SAM 2 lee el par por los nombres true_color.jpg y swir.jpg (`inferir._par`): `enlaces(par)` hace una carpeta con
  esos dos enlaces a data/reto. Su caché de máscaras va a data/external/r32-agua/examen/final/mascaras-sam2 (se cambia
  `MASCARAS` del módulo en este proceso, no el archivo).
- `tiempo` (portátil, Ávila-Madrid, 9930 × 6141) no infiere SAM 2 (el portátil no tiene torch en el entorno de la
  app): usa la máscara que `medir` guardó en el minipc (final/<par>/sam2.npz) y mide lo que añaden los pasos. La
  inferencia de SAM 2 en el portátil se mide aparte (coste-portatil de R33, o `sam2_portatil.py`).
- Las referencias (EMS, agua conocida = WorldCover 80 ∪ GSW > 0, SCL del día) son la `capas.npz` del examen temprano,
  y las cifras, las mismas de avance-r32 (`frente_a`, `resumen_mascara`).
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI / "avance-r32")]
import avance as A  # noqa: E402  pone en el path examen (E), las reglas de R32 (C), su arnés, R17 y R31

E, C = A.E, A.C
arnes = C.arnes
P = AQUI.parents[1]  # research/prototipos
R33 = P / "r33-vision-agua"
DATOS = E.DATOS / "final"

R32_CANDS = ("gsw_quitar", "osm_quitar")
SAM2_CANDS = ("sam2-agua-oscura", "sam2-agua-oscura-quitar60", "sam2-agua")
CLASIF_CANDS = ("clasif_vaso", "clasif_vaso_estricto", "clasif_trozo", "clasif_trozo_estricto")
FAMILIA = {"gsw_quitar": "R32", "osm_quitar": "R32", "sam2-agua-oscura": "R33 SAM 2 (recomendada)",
           "sam2-agua-oscura-quitar60": "R33 SAM 2", "sam2-agua": "R33 SAM 2 (control)",
           "clasif_vaso": "R33 clasificador v1", "clasif_vaso_estricto": "R33 clasificador v1",
           "clasif_trozo": "R33 clasificador v2", "clasif_trozo_estricto": "R33 clasificador v2 (recomendada)"}

HUELLAS = {  # las de CONGELADAS.md / CONGELADO.md
    "research/prototipos/r32-agua-externa/reglas/candidatas.py": "1c7c5496f7eb81faf36648d4e314f7de7435cbd53892a737c5dc511603de8efd",
    "research/prototipos/r32-agua-externa/fuentes-globales/fuentes_globales.py": "8e7f1723c6347da26bbf0622c1ac9b675d7dd74389ef58c63ca28b9ed0c21795",
    "research/prototipos/r32-agua-externa/fuentes-calculadas/fuentes_calculadas.py": "dc91aa2ac919660c84319f4784e8d1e4eeb42361e74efa71d815f95db643aaf6",
    "research/prototipos/r32-agua-externa/arnes/arnes.py": "2ca10377f10776377d7a90dbe2bfd0f182c31e4fcfb5b8ce41075607fc364e28",
    "research/prototipos/r33-vision-agua/reglas/candidatas.py": "3b7178d9beb3f06f9c38c6fd065d084b853575e3efacbc8a6c3a37b34d6b8c68",
    "research/prototipos/r33-vision-agua/modelos/inferir.py": "63e1cf031534bf3e3aa6d0eb36574b410f0dbe13d096b30ef9e234f5dfc178b9",
    "research/prototipos/r17-orillas/comun.py": "12fd1a144878ed7c75713f169c239322f248974329556945915e85ec72fbf5e5",
    "research/prototipos/r17-orillas/reglas.py": "5100fffc0868f3e4a28f33ad2dd6436c00242ab985339c3dd70d5243588e7678",
    "data/external/r33-vision/pesos/sam2.1-hiera-tiny/model.safetensors": "48c14467e5cf9e51870511feb72c89688e82dd74523142c0538b663e193ac2a7",
    "data/external/r33-vision/pesos/sam2.1-hiera-tiny/config.json": "860aff9751b139d83a4ad7df1e5535416fded533e0ead02625edbefcb9953cce",
    "data/external/r33-vision/pesos/sam2.1-hiera-tiny/preprocessor_config.json": "6ebf229ee259368ce4a8d4f2fe893a72b053023710853e257253939e601f583d",
    "data/external/r33-vision/pesos/sam2.1-hiera-tiny/processor_config.json": "f8a68e865cfad115c1c2763f3d93eca7b1c622da06da2a9273eb437fb2389b6d",
    "data/external/r33-vision/clasificador/modelo.pkl": "761afe40a2d0061839d15f699e307018a21a69cd97ebedfca7c66ad0bbf28bd6",
    "research/prototipos/r33-vision-agua/clasificador/rasgos.py": "3ecbd0f9562d76be2d6e8ff180f31b3f846422e8a24a9f9646b5e0c8fb5de6d9",
    "research/prototipos/r33-vision-agua/clasificador/candidatas.py": "f81f7b1629a91e0dbe5a90c2b4415e1a592752052a6754240831288fa0f4f11d",
    "research/prototipos/r33-vision-agua/clasificador/candidatas_v2.py": "5660157413d3c11e435fe1a84e6bc52419cc9842c7e5f9ac4a632f00174faa97",
    "research/prototipos/r33-vision-agua/clasificador/resultados/parametros.json": "eb6c5a17561a847233171d13809ddbe6e4a119bedc8648895d84512f595ce632",
}
SIN_HUELLA = ("research/prototipos/r31-nubes-estrictas/reglas_estrictas.py",  # orilla_estricta: sin sha en las notas
              "research/prototipos/r32-agua-externa/examen/avance-r32/avance.py", "research/prototipos/r32-agua-externa/examen/examen.py")


def _sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else None


def cmd_huellas():
    out = dict(maquina=E._maquina(), cuando=time.strftime("%Y-%m-%d %H:%M:%S"), congeladas={}, sin_huella={})
    for rel, sha in HUELLAS.items():
        got = _sha(E.REPO / rel)
        out["congeladas"][rel] = dict(ok=got == sha, medido=got) if got else dict(ok=None, medido="no está en esta máquina")
    out["sin_huella"] = {rel: _sha(E.REPO / rel) for rel in SIN_HUELLA}
    (AQUI / f"final-huellas-{out['maquina']}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    malas = [k for k, v in out["congeladas"].items() if v["ok"] is False]
    print(json.dumps(out, indent=1, ensure_ascii=False))
    assert not malas, f"no son las congeladas: {malas}"


def candidatas(solo=None):
    """{nombre: fábrica} de las 9 congeladas y el módulo de R33 reglas (su `sam2` y su caché)."""
    out = {k: C.candidatas()[k] for k in R32_CANDS}
    r33 = arnes._cargar_modulo("r33_reglas_final", R33 / "reglas/candidatas.py")
    r33.MASCARAS = DATOS / "mascaras-sam2"  # la caché de SAM 2, en la carpeta de este examen
    out |= {k: r33.candidatas()[k] for k in SAM2_CANDS}
    try:
        v1 = arnes._cargar_modulo("r33_clasif_v1_final", R33 / "clasificador/candidatas.py")
        previo = sys.modules.get("candidatas")
        sys.modules["candidatas"] = v1  # candidatas_v2 hace `import candidatas as v1`; aquí `candidatas` es la de R32
        try:
            v2 = arnes._cargar_modulo("r33_clasif_v2_final", R33 / "clasificador/candidatas_v2.py")
        finally:
            sys.modules["candidatas"] = previo
        out |= v1.candidatas() | v2.candidatas()
    except ImportError as e:  # sin scikit-learn: el clasificador no se puede medir aquí (se dice en la salida)
        print("sin el clasificador:", e, flush=True)
    return {k: v for k, v in out.items() if not solo or k in solo}, r33


def enlaces(par):
    """Una carpeta con true_color.jpg y swir.jpg enlazados al par oficial: los nombres que espera `inferir._par`."""
    d = DATOS / "enlaces" / par
    d.mkdir(parents=True, exist_ok=True)
    for nombre, origen in zip(("true_color.jpg", "swir.jpg"), E.archivos(par), strict=True):
        q = d / nombre
        if not q.is_symlink() or q.resolve() != origen.resolve():
            q.unlink(missing_ok=True)
            q.symlink_to(origen.resolve())
    return d


def referencias(par):
    """ref (scl6, conocida, real, sobra, cerca), las masas de agua (lab, lab_cerca, n) y px_m, px_ha, como avance-r32."""
    from scipy import ndimage as ndi
    reg = E.registro(par)
    px_m, px_ha = reg["px_m"], reg["px_m_x"] * reg["px_m_y"] / 1e4
    c = A.capas(par)
    ref = dict(scl6=c["scl6"], conocida=c["wc80"] | c["gsw"], real=c["real"])
    ref["sobra"] = ndi.distance_transform_edt(~c["conocido"]) * px_m > E.SOBRA_M
    d, (iy, ix) = ndi.distance_transform_edt(~ref["conocida"], return_indices=True)
    ref["cerca"] = d * px_m <= E.AGUA_M
    lab, n_lab = ndi.label(ref["conocida"], np.ones((3, 3), bool))
    lab_cerca = np.where(ref["cerca"], lab[iy, ix], 0)
    return ref, lab, lab_cerca, n_lab, px_m, px_ha


def escena_y_caso(par, esc):
    from rasterio.transform import Affine
    reg = E.registro(par)
    escala = None if esc == "sin" else reg["px_m"]
    scene, dets, t_carga, t_det = E.escena(par, escala)
    forma = scene.valid.shape
    fuego = E.mascara(dets.get("active_fire"), forma)
    supuesto = bool(scene.true_color_render_assumed or scene.swir_render_assumed)
    caso = arnes.Caso(id=par, bateria="examen-final", sitio=par, fecha=E.PARES[par]["fecha"], formato="oficial",
                      escala=escala, carpeta=enlaces(par), scene=scene, fuego=fuego, render_supuesto=supuesto,
                      T=Affine(*reg["transform"]), crs=reg["crs"], forma=tuple(forma))
    return scene, fuego, caso, dict(carga_s=round(t_carga, 2), detectores_s=t_det)


def _empaquetar(m):
    return np.packbits(np.asarray(m, bool))


def _desempaquetar(z, forma):
    return np.unpackbits(z)[:forma[0] * forma[1]].reshape(forma).astype(bool)


def cmd_medir(par, esc, solo=None):
    t_ini = time.perf_counter()
    ref, lab, lab_cerca, n_lab, px_m, px_ha = referencias(par)
    cands, r33 = candidatas(solo)
    scene, fuego, caso, t_escena = escena_y_caso(par, esc)
    forma = caso.forma
    t = time.perf_counter()
    f1 = E.comun.cadena(scene, fuego)
    t_f1 = time.perf_counter() - t
    # Con render supuesto orilla_estricta no actúa (como el arnés); en los tres pares el triaje detecta el render
    estricta = {} if caso.render_supuesto else E.S.ganchos_orilla_estricta()
    t = time.perf_counter()
    oe = E.comun.cadena(scene, fuego, **estricta)
    t_oe = time.perf_counter() - t
    temprano = np.load(E.datos(par) / f"mascaras@{esc}.npz")
    comun_fila = dict(par=par, escala=esc, filter_scale_m=scene.filter_scale_m, px_m_registro=round(px_m, 3),
                      render_supuesto=caso.render_supuesto, maquina=E._maquina())
    filas = [dict(comun_fila, candidata="(base)", **{
        "igual_temprano": dict(fuego=bool(np.array_equal(fuego, temprano["fuego"])), f1=bool(np.array_equal(f1, temprano["f1"])),
                               oe=bool(np.array_equal(oe, temprano["oe"]))),
        "f1": A.resumen_mascara(f1, ref, px_ha), "f1_oe": A.resumen_mascara(oe, ref, px_ha),
        "segundos": dict(escena=t_escena, f1=round(t_f1, 2), f1_oe=round(t_oe, 2))})]
    print(json.dumps(filas[0], ensure_ascii=False), flush=True)
    ms = dict(f1=f1, f1_oe=oe)
    for nombre, fab in cands.items():
        t = time.perf_counter()
        try:
            salida = fab(caso)
            ganchos, _ = arnes._a_ganchos(salida, caso)
        except Exception as e:  # noqa: BLE001  una candidata que falla queda en la salida y no para las demás
            import traceback
            filas.append(dict(comun_fila, candidata=nombre, familia=FAMILIA[nombre], error=f"{type(e).__name__}: {e}",
                              traza=traceback.format_exc()[-1500:]))
            print("ERROR", nombre, e, flush=True)
            continue
        t_fab = time.perf_counter() - t
        extra = {}
        if isinstance(salida, dict) and "zona" in salida:
            extra["zona_ha"] = round(float(np.asarray(salida["zona"], bool).sum() * px_ha), 2)
        if nombre in SAM2_CANDS:
            agua, vaso, info = r33.sam2(caso)
            extra["sam2"] = dict(info, agua_ha=round(float(agua.sum() * px_ha), 2),
                                 oscura_ha=round(float(r33._oscura(caso).sum() * px_ha), 2))
            f = DATOS / par / "sam2.npz"  # para `tiempo` en el portátil (sin torch)
            if not f.exists():
                f.parent.mkdir(parents=True, exist_ok=True)
                np.savez_compressed(f, agua=_empaquetar(agua), vaso=_empaquetar(vaso), forma=np.array(forma),
                                    info=json.dumps(info))
        for modo, base, g in (("sola", f1, ganchos), ("sumada", oe, arnes.componer(ganchos, estricta))):
            t = time.perf_counter()
            m = E.comun.cadena(scene, fuego, **g)
            fila = dict(comun_fila, candidata=nombre, familia=FAMILIA[nombre],
                        georreferenciada=bool(getattr(fab, "georreferenciada", False)), modo=modo,
                        base="f1" if modo == "sola" else "f1+orilla_estricta", **A.frente_a(base, m, f1, ref, px_ha), **extra,
                        segundos=dict(fabrica=round(t_fab, 2), cadena=round(time.perf_counter() - t, 2)))
            filas.append(fila)
            ms[f"{nombre}@{modo}"] = m
            print(par, esc, nombre, modo, {k: fila[k] for k in ("perdida_pct", "pasa", "quitada_ha", "orilla_quitada_ha",
                                                                 "anadida_ha")}, fila["segundos"], flush=True)
    sufijo = "" if not solo else "-" + "+".join(sorted(solo))
    with (AQUI / f"final-{par}-{esc}{sufijo}.jsonl").open("w") as fh:
        for fila in filas:
            fh.write(json.dumps(fila, ensure_ascii=False, default=float) + "\n")
    d = DATOS / par
    d.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(d / f"final@{esc}{sufijo}.npz", forma=np.array(forma), fuego=_empaquetar(fuego),
                        **{k.replace("@", "__"): _empaquetar(m) for k, m in ms.items()})
    # por masa de agua conocida: [ha a ≤ 60 m, de ellas a > 100 m de EMS, ha sobre el agua]
    por = {k: [np.bincount(x, minlength=n_lab + 1)[1:] * px_ha for x in
               (lab_cerca[m], lab_cerca[m & ref["sobra"]], lab[m & ref["conocida"]])] for k, m in ms.items()}
    f_av = AQUI / "avance-r32" / par / "medidas.json"  # los nombres y las cajas de las masas, de avance-r32
    av = {x["id"]: x for x in json.loads(f_av.read_text())["masas"]} if f_av.exists() else {}
    toca = np.max([por["f1"][0] - v[0] for k, v in por.items() if k != "f1"], axis=0)
    ids = sorted({int(i) + 1 for i in np.argsort(-por["f1"][0])[:8] if por["f1"][0][i] > 0}
                 | {int(i) + 1 for i in np.nonzero(toca >= 0.5)[0]} | set(av), key=lambda i: -por["f1"][0][i - 1])
    masas = []
    for i in ids:
        a = av.get(i, {})
        masas.append(dict(id=i, nombre=a.get("nombre_osm") or a.get("nombre_temprano"), lat=a.get("lat"), lon=a.get("lon"),
                          caja_px=a.get("caja_px"), agua_ha=a.get("agua_ha"),
                          **{k: [round(float(x[i - 1]), 2) for x in v] for k, v in por.items()}))
    (AQUI / par).mkdir(exist_ok=True)
    (AQUI / par / f"final-masas@{esc}{sufijo}.json").write_text(json.dumps(dict(
        nota="por masa de agua conocida y máscara: [ha a ≤ 60 m del agua, de ellas a > 100 m de EMS, ha sobre el agua]",
        masas=masas), indent=1, ensure_ascii=False))
    print(f"{par} {esc}: {len(filas)} filas en {time.perf_counter() - t_ini:.0f} s", flush=True)


# ------------------------------------------------------------------ recortes

PANELES = (("f1", None, "F1"), ("f1_oe", "f1", "F1 + OE"), ("sam2-agua-oscura@sumada", "f1_oe", "+ sam2-agua-oscura"),
           ("clasif_trozo_estricto@sumada", "f1_oe", "+ clasif_trozo_estricto"), ("gsw_quitar@sumada", "f1_oe", "+ gsw_quitar"))


def cmd_recortes(par, panel=360, max_kb=290):
    """Cinco paneles por sitio (los de avance-r32: el Burguillo):
    F1 | F1 + OE | + sam2-agua-oscura | + clasif_trozo_estricto | + gsw_quitar (las tres, sumadas a OE). Rojo = lo
    marcado que queda; amarillo = lo que quita ese panel frente al anterior de referencia (OE frente a F1; la candidata
    frente a F1 + OE); borde azul = agua conocida; borde blanco = EMS."""
    from PIL import Image, ImageDraw
    from scipy import ndimage as ndi
    Image.MAX_IMAGE_PIXELS = None
    c = A.capas(par)
    agua, real = c["wc80"] | c["gsw"], c["real"]
    av = json.loads((AQUI / "avance-r32" / par / "medidas.json").read_text())
    sitios = A.elegir_recortes(par, av["masas"], av)
    ms = {}
    for esc in ("sin", "reg"):
        z = np.load(DATOS / par / f"final@{esc}.npz")
        forma = tuple(z["forma"])
        ms[esc] = {k.replace("__", "@"): _desempaquetar(z[k], forma) for k in z.files if k not in ("forma", "fuego")}
    with Image.open(E.archivos(par)[0]) as im:
        tc_todo = im.convert("RGB")
    hechos = []
    for s in sitios:
        x0, y0, x1, y1 = s["caja_px"]
        m = ms[s["esc"]]
        H, W = m["f1"].shape
        r = max(min(max(x1 - x0, y1 - y0) // 2 + 40, 700), 60)
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        X0, Y0, X1, Y1 = max(cx - r, 0), max(cy - r, 0), min(cx + r, W), min(cy + r, H)
        win = (slice(Y0, Y1), slice(X0, X1))
        tc = np.asarray(tc_todo.crop((X0, Y0, X1, Y1))).astype(np.float32)
        borde = lambda q: q & ~ndi.binary_erosion(q)  # noqa: E731
        paneles = []
        for clave, frente, titulo in PANELES:
            if clave not in m:
                continue
            img = tc.copy()
            queda = m[clave][win]
            img[queda] = 0.45 * img[queda] + 0.55 * np.array([255, 30, 30])
            img[borde(agua[win])] = (40, 90, 255)
            img[borde(real[win])] = (255, 255, 255)
            if frente:
                img[m[frente][win] & ~queda] = (255, 230, 0)
            pim = Image.fromarray(img.clip(0, 255).astype(np.uint8))
            if max(pim.size) < panel:
                f = panel // max(pim.size)
                pim = pim.resize((pim.width * f, pim.height * f), Image.NEAREST)
            pim.thumbnail((panel, panel))
            ImageDraw.Draw(pim).text((4, 4), titulo, fill=(255, 255, 255))
            paneles.append(pim)
        lienzo = Image.new("RGB", (sum(p.width for p in paneles) + 6 * (len(paneles) - 1), max(p.height for p in paneles)))
        x = 0
        for p in paneles:
            lienzo.paste(p, (x, 0))
            x += p.width + 6
        f = AQUI / par / f"final-recorte-{s['nombre']}@{s['esc']}.png"
        colores = [255, 230, 0, 40, 90, 255, 255, 255, 255, 255, 30, 30]
        while True:
            pal = Image.new("P", (1, 1))
            pal.putpalette(lienzo.quantize(colors=252, dither=Image.Dither.NONE).getpalette()[:252 * 3] + colores)
            lienzo.quantize(palette=pal, dither=Image.Dither.NONE).save(f, optimize=True)
            if f.stat().st_size <= max_kb * 1024 or lienzo.width < 400:
                break
            lienzo = lienzo.resize((int(lienzo.width * 0.8), int(lienzo.height * 0.8)), Image.NEAREST)
        hechos.append(dict(s, png=f.name, kb=f.stat().st_size // 1024, ventana_px=[X0, Y0, X1, Y1]))
        print(hechos[-1], flush=True)
    (AQUI / par / "final-recortes.json").write_text(json.dumps(hechos, indent=1, ensure_ascii=False))


# ------------------------------------------------------------------ tiempo (portátil)

def _uptime():
    return subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip()


def cmd_tiempo(par="madrid-avila", escalas=("sin",), reps=1, solo=None):
    """Lo que añade cada candidata a la cadena de F1 (fábrica + cadena con sus ganchos, menos F1) en el portátil.
    SAM 2: con la máscara guardada por `medir` (la inferencia se mide aparte); la cadena es la de la candidata."""
    out = dict(par=par, maquina=E._maquina(), uptime_antes=_uptime(), escalas={})
    cands, r33 = candidatas(solo)
    z = np.load(DATOS / par / "sam2.npz") if (DATOS / par / "sam2.npz").exists() else None
    if z is not None:
        forma = tuple(z["forma"])
        guardada = (_desempaquetar(z["agua"], forma), _desempaquetar(z["vaso"], forma), json.loads(str(z["info"])))
        r33.sam2 = lambda caso: guardada  # la inferencia ya hecha en el minipc (aquí no hay torch)
    for esc in escalas:
        t = time.perf_counter()
        scene, fuego, caso, t_escena = escena_y_caso(par, esc)
        fila = dict(carga_y_detectores_s=round(time.perf_counter() - t, 2), **t_escena, f1=[], oe=[])
        estricta = E.S.ganchos_orilla_estricta()
        for _ in range(reps):
            t = time.perf_counter()
            E.comun.cadena(scene, fuego)
            fila["f1"].append(round(time.perf_counter() - t, 2))
        t = time.perf_counter()
        E.comun.cadena(scene, fuego, **estricta)
        fila["oe"].append(round(time.perf_counter() - t, 2))
        for nombre, fab in cands.items():
            if nombre in SAM2_CANDS and z is None:
                continue
            ts = []
            for _ in range(reps):
                t = time.perf_counter()
                ganchos, _ = arnes._a_ganchos(fab(caso), caso)
                E.comun.cadena(scene, fuego, **ganchos)
                ts.append(round(time.perf_counter() - t, 2))
            fila[nombre] = dict(s=ts, anade_s=round(float(np.median(ts) - np.median(fila["f1"])), 2))
            print(par, esc, nombre, fila[nombre], flush=True)
        out["escalas"][esc] = fila
    out["uptime_despues"] = _uptime()
    f = AQUI / f"final-tiempos-{out['maquina']}.json"
    viejo = json.loads(f.read_text()) if f.exists() else {}
    for esc, fila in out["escalas"].items():  # acumula: una llamada por grupo de candidatas
        viejo.setdefault("escalas", {}).setdefault(esc, {}).update(fila)
    viejo.update({k: v for k, v in out.items() if k != "escalas"})
    f.write_text(json.dumps(viejo, indent=1, ensure_ascii=False))
    print(json.dumps(out, indent=1, ensure_ascii=False))


def cmd_diagnostico(par):
    """Dónde cae el agua de SAM 2 frente al agua conocida, y dónde cae la orilla de F1 lejos de EMS frente a la zona de
    sam2-agua-oscura: dentro (la regla no la toca: solo limpia la franja de fuera), en su franja de 60 m (en la escala
    de los filtros) o más lejos. Desde lo guardado por `medir`; la escena se vuelve a cargar para B12."""
    from scipy import ndimage as ndi
    ref, lab, _, n_lab, px_m, px_ha = referencias(par)
    z = np.load(DATOS / par / "sam2.npz")
    forma = tuple(z["forma"])
    agua = _desempaquetar(z["agua"], forma)
    out = dict(par=par, sam2=json.loads(str(z["info"])), escalas={})
    ha = lambda m: round(float(m.sum() * px_ha), 2)  # noqa: E731
    en_masa = np.bincount(lab[agua & ref["conocida"]], minlength=n_lab + 1) * px_ha
    out["agua_sam2_por_masa_ha"] = {x["id"]: [x["nombre"], x["agua_ha"], round(float(en_masa[x["id"]]), 2)] for x in
                                    json.loads((AQUI / par / "final-masas@sin.json").read_text())["masas"][:10]}
    out["agua_sam2_ha"], out["agua_conocida_ha"] = ha(agua), ha(ref["conocida"])
    out["agua_sam2_en_conocida_ha"] = ha(agua & ref["conocida"])
    out["agua_sam2_fuera_de_conocida_ha"] = ha(agua & ~ref["conocida"])
    out["agua_sam2_sobre_ems_ha"] = ha(agua & ref["real"])
    for esc in ("sin", "reg"):
        scene, _, _, _ = E.escena(par, None if esc == "sin" else E.registro(par)["px_m"])
        b12 = np.asarray(scene.bands["B12"], np.float32)
        oscura = agua & (b12 < 0.05)
        if esc == "sin":  # las semillas de SAM 2: NDWI(B03, B8A) > 0,2 y B12 < 0,05 (inferir.semillas_agua)
            b03, b8a = (np.asarray(scene.bands[k], np.float32) for k in ("B03", "B8A"))
            ndwi = (b03 - b8a) / np.maximum(b03 + b8a, 1e-6)
            for i, v in out["agua_sam2_por_masa_ha"].items():
                w = (lab == int(i)) & np.asarray(scene.valid, bool)
                if w.any():
                    v += [dict(b12_mediana=round(float(np.median(b12[w])), 3), ndwi_mediana=round(float(np.median(ndwi[w])), 3),
                               semilla_ha=ha(w & (ndwi > 0.2) & (b12 < 0.05)))]
        m = np.load(DATOS / par / f"final@{esc}.npz")
        f1 = _desempaquetar(m["f1"], forma)
        r = round(60.0 / scene.filter_scale_m)
        franja = ~oscura & (ndi.distance_transform_edt(~oscura) <= r) if oscura.any() and r >= 1 else np.zeros(forma, bool)
        orilla = f1 & ref["cerca"] & ref["sobra"]
        out["escalas"][esc] = dict(zona_oscura_ha=ha(oscura), franja_px=r, f1_orilla_lejos_ems_ha=ha(orilla),
                                   dentro_de_la_zona_ha=ha(orilla & oscura), en_la_franja_ha=ha(orilla & franja),
                                   fuera_ha=ha(orilla & ~oscura & ~franja), f1_dentro_de_agua_sam2_ha=ha(f1 & agua),
                                   f1_real_dentro_de_agua_sam2_ha=ha(f1 & agua & ref["real"]))
        print(par, esc, out["escalas"][esc], flush=True)
    (AQUI / par / "final-diagnostico-sam2.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


# ------------------------------------------------------------------ tablas de FINAL.md

PARES_ORDEN = ("madrid-avila", "la-mierla-guadalajara", "niebla-huelva")
ORDEN = R32_CANDS + SAM2_CANDS + CLASIF_CANDS


def _n(x, d=1):
    return "—" if x is None else f"{x:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def filas_finales():
    filas = [json.loads(x) for f in sorted(AQUI.glob("final-*-*.jsonl")) if "+" not in f.name
             for x in f.read_text().splitlines() if x.strip()]
    return {(f["par"], f["escala"], f["candidata"], f.get("modo")): f for f in filas}


def cmd_tabla():
    F = filas_finales()
    errores = [k for k, f in F.items() if "error" in f]
    print("Errores:", errores or "ninguno")
    print("\n### Puerta y beneficio (sumadas a OE, como iría en el producto; «sin» / «reg»)\n")
    print("| Par | Candidata | ¿Sin registro? | Puerta: peor pérdida de las 4 (sola y sumada, sin y reg) | Agua u orilla quitada (ha) "
          "| Orilla lejos de EMS quitada (ha) | Queda sobre el agua: del día + vaso (ha) | Queda orilla lejos de EMS (ha) |")
    print("|---|---|---|---|---|---|---|---|")
    agua = lambda q: q["en_agua_del_dia_ha"] + q["en_vaso_ha"]  # noqa: E731
    for par in PARES_ORDEN:
        b = {e: F.get((par, e, "(base)", None)) for e in ("sin", "reg")}
        if not all(b.values()):
            continue
        for base, nombre in (("f1", "F1 (base)"), ("f1_oe", "F1 + OE (base)")):
            q = {e: b[e][base] for e in b}
            print(f"| {par} | {nombre} | | | | | {_n(agua(q['sin']))} / {_n(agua(q['reg']))} | "
                  f"{_n(q['sin']['orilla_sobra_ha'])} / {_n(q['reg']['orilla_sobra_ha'])} |")
        for c in ORDEN:
            xs = {(e, m): F.get((par, e, c, m)) for e in ("sin", "reg") for m in ("sola", "sumada")}
            if not all(xs.values()):
                print(f"| {par} | {c} | | sin medir | | | | |")
                continue
            peor_k = max(xs, key=lambda k: xs[k]["perdida_pct"])
            ok = all(x["pasa"] for x in xs.values())
            s, r = xs[("sin", "sumada")], xs[("reg", "sumada")]
            print(f"| {par} | {c} | {'no' if s['georreferenciada'] else 'sí'} | "
                  f"{'pasa' if ok else '**NO pasa**'}: {_n(xs[peor_k]['perdida_pct'], 3)} % ({peor_k[1]}, {peor_k[0]}) | "
                  + " | ".join(f"{_n(s[k])} / {_n(r[k])}" for k in ("agua_u_orilla_quitada_ha", "orilla_quitada_ha"))
                  + f" | {_n(agua(s['queda']))} / {_n(agua(r['queda']))} | "
                  f"{_n(s['queda']['orilla_sobra_ha'])} / {_n(r['queda']['orilla_sobra_ha'])} |")
    print("\n### Solas sobre F1 (lo que quita cada una sin OE; «sin» / «reg»)\n")
    print("| Par | Candidata | Pérdida (%) | Quita (ha) | Sobra quitada, a > 100 m de EMS (ha) | Orilla lejos de EMS quitada (ha) "
          "| Quitada lejos del agua (ha) | Añadida (ha) |")
    print("|---|---|---|---|---|---|---|---|")
    for par in PARES_ORDEN:
        for c in ORDEN:
            s, r = F.get((par, "sin", c, "sola")), F.get((par, "reg", c, "sola"))
            if s and r:
                print(f"| {par} | {c} | " + " | ".join(f"{_n(s[k], 3 if k == 'perdida_pct' else 1)} / {_n(r[k], 3 if k == 'perdida_pct' else 1)}"
                                                    for k in ("perdida_pct", "quitada_ha", "sobra_quitada_ha", "orilla_quitada_ha", "quitada_lejos_del_agua_ha",
                                                              "anadida_ha")) + " |")
    print("\n### Por masa de agua: F1 a ≤ 60 m (lejos de EMS), en ha; las candidatas, sumadas a OE\n")
    claves = ("f1", "f1_oe", "gsw_quitar@sumada", "osm_quitar@sumada", "sam2-agua-oscura@sumada", "clasif_trozo_estricto@sumada")
    print("| Par | Masa | Escala | " + " | ".join(claves) + " |")
    print("|---|---|---|" + "---|" * len(claves))
    for par in PARES_ORDEN:
        for esc in ("sin", "reg"):
            f = AQUI / par / f"final-masas@{esc}.json"
            if not f.exists():
                continue
            for x in json.loads(f.read_text())["masas"][:8]:
                if not x["f1"][0]:
                    continue
                nombre = (x["nombre"] or "sin nombre").replace("sin nombre en OSM; municipio: ", "mun. ")
                print(f"| {par} | {x['id']} {nombre} | {esc} | " + " | ".join(
                    f"{_n(x[k][0])} ({_n(x[k][1])})" if k in x else "—" for k in claves) + " |")
    print("\n### Coste en el minipc (s; «fábrica» = la zona o SAM 2; la cadena de la candidata en «sola»)\n")
    for par in PARES_ORDEN:
        for esc in ("sin", "reg"):
            b = F.get((par, esc, "(base)", None))
            if not b:
                continue
            seg = {c: F[(par, esc, c, "sola")]["segundos"] for c in ORDEN if (par, esc, c, "sola") in F}
            print(f"- {par} {esc}: F1 {b['segundos']['f1']} s, F1 + OE {b['segundos']['f1_oe']} s; "
                  + "; ".join(f"{c} {v['fabrica']} + {v['cadena']}" for c, v in seg.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("orden", choices=("huellas", "medir", "recortes", "tiempo", "tabla", "diagnostico"))
    ap.add_argument("args", nargs="*")
    ap.add_argument("--solo", action="append")
    ap.add_argument("--reps", type=int, default=1)
    a = ap.parse_args()
    if a.orden == "huellas":
        cmd_huellas()
    elif a.orden == "medir":
        cmd_medir(a.args[0], a.args[1], a.solo)
    elif a.orden == "recortes":
        cmd_recortes(a.args[0])
    elif a.orden == "tiempo":
        cmd_tiempo(*(a.args[:1] or ["madrid-avila"]), escalas=tuple(a.args[1:]) or ("sin",), reps=a.reps, solo=a.solo)
    elif a.orden == "tabla":
        cmd_tabla()
    elif a.orden == "diagnostico":
        for par in a.args or PARES_ORDEN:
            cmd_diagnostico(par)


if __name__ == "__main__":
    main()
