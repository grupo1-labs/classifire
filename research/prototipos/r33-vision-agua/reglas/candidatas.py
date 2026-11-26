"""R33 reglas: las candidatas de SAM 2 para el arnés de R32, con la máscara del modelo guardada en disco.

Uso (MINIPC, desde backend/; el venv de R33 trae torch y transformers, y el arnés importa wildfire desde backend/src):
    export PATH=$HOME/.local/bin:$PATH
    V=../data/external/r33-vision/venv/bin/python
    R=../research/prototipos/r33-vision-agua/reglas
    nohup $V ../research/prototipos/r32-agua-externa/arnes/arnes.py medir <bateria> $R/candidatas.py \
        $R/resultados/<bateria>.jsonl --procesos 2 [--solo sam2-agua] > ../data/external/r33-vision/logs/reglas-<bateria>.log 2>&1 &
    $V ../research/prototipos/r32-agua-externa/arnes/arnes.py tiempo $R/candidatas.py --solo sam2-agua --lado 3864x2564
Variables: R33_HILOS (hilos de torch, 3 por defecto) y R33_SIN_CACHE=1 (infiere aunque la máscara esté en disco:
para medir el tiempo).

Una sola inferencia por caso: SAM 2.1 hiera-tiny sembrado con el agua oscura del propio par (`modelos/inferir.py`,
lado ≤ LADO = 1288, las 12 masas mayores). Da el agua (la máscara de mayor puntuación) y el vaso (la mayor de las tres
que cubre la semilla sin pasar de 4 veces el agua). Se guarda en data/external/r33-vision/mascaras/reglas/ por
carpeta, forma y archivos del par (la escala no cambia la entrada del modelo). Las bandas y lo válido salen de
`caso.scene` (como la app); la True Color, del archivo del caso. Nada del bandas.tif ni de la SCL.

Candidatas (todas con georreferenciada = False):
- sam2-agua: zona = el agua del modelo, con los tres pasos de orilla_estricta (`arnes.ganchos_desde_zona`);
- sam2-vaso: lo mismo con el vaso;
- sam2-agua-dil60: el agua dilatada 60 m (en la escala de los filtros de la app, como orilla_estricta);
- sam2-agua-quitar60: quita todo lo marcado en el agua más 60 m y a más de 500 m del fuego activo
  (`arnes.ganchos_quitar_en_zona`);
- sam2-agua+propia: zona = el agua del modelo ∪ el agua propia de orilla_estricta (`agua_lejos_de_nubes_estrictas`);
  con render supuesto, solo la del modelo (orilla_estricta no actúa);
- sam2-agua-oscura: zona = el agua del modelo ∩ B12 < 0,05 (el umbral de las semillas). Añadida a las 14:08 tras ver
  en Sierra Oeste (diseño) que el 26 jul SAM 2 mete en el «agua» ~10.000 ha del quemado oscuro y su franja se come
  el 1,2–2,2 % del quemado: el quemado es claro en B12 y el agua, no;
- sam2-agua-oscura-quitar60: «quitar dentro más 60 m» con esa zona.
"""
import fcntl
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
P = AQUI.parents[1]  # research/prototipos
sys.path[:0] = [str(AQUI.parent / "modelos"), str(P / "r32-agua-externa/arnes"), str(P / "r31-nubes-estrictas"),
                str(P / "r17-orillas")]
import arnes  # noqa: E402
import inferir as I  # noqa: E402
import reglas_estrictas as S  # noqa: E402

LADO = 1288  # ≈ 60 m en los casos de 3864 px a 20 m (modelos/resultados/humo.md); el mismo que pasó la puerta
DIL_M = 60.0
QUITAR_M = 60.0
OSCURA_B12 = 0.05  # el de las semillas (inferir.semillas_agua)
HILOS = int(os.environ.get("R33_HILOS", "3"))
SIN_CACHE = os.environ.get("R33_SIN_CACHE") == "1"
MASCARAS = P.parents[1] / "data/external/r33-vision/mascaras/reglas"
_MEMO = {}  # en el proceso: la última inferencia (las candidatas de un caso la comparten)


def _clave(caso):
    carpeta = Path(caso.carpeta).resolve()
    par = I._par(carpeta)
    firma = [str(carpeta), list(caso.forma), LADO] + [[q.name, q.stat().st_size, q.stat().st_mtime_ns] for q in par]
    return hashlib.sha1(json.dumps(firma).encode()).hexdigest()[:20], par


def _inferir(caso, par):
    """SAM 2 como `inferir.inferir`, con las bandas de `caso.scene` (en `arnes tiempo`, ya ampliadas)."""
    from PIL import Image
    b = {k: np.asarray(v, np.float32) for k, v in caso.scene.bands.items()}
    valid = np.asarray(caso.scene.valid)
    with Image.open(par[0]) as im:
        im = im.convert("RGB")
        if im.size != (valid.shape[1], valid.shape[0]):
            im = im.resize((valid.shape[1], valid.shape[0]), Image.BILINEAR)
        rgb8 = np.asarray(im)
    r = I._correr("sam2", b, valid, rgb8, LADO, True, HILOS)
    return r["agua"], r["vaso"], dict(segundos=r["segundos"], factor=r["factor"], masas=len(r["extra"]["sam2"]))


def sam2(caso):
    """(agua, vaso, info) de SAM 2 para el caso: del disco si ya se hizo (un cerrojo evita inferir dos veces a la vez)."""
    clave, par = _clave(caso)
    if clave in _MEMO and not SIN_CACHE:
        return _MEMO[clave]
    ruta = MASCARAS / f"{clave}.npz"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    forma = tuple(caso.forma)
    with open(ruta.with_suffix(".lock"), "w") as cerrojo:
        fcntl.flock(cerrojo, fcntl.LOCK_EX)
        if ruta.exists() and not SIN_CACHE:
            z = np.load(ruta)
            n = forma[0] * forma[1]
            agua, vaso = (np.unpackbits(z[k])[:n].reshape(forma).astype(bool) for k in ("agua", "vaso"))
            info = json.loads(str(z["info"]))
        else:
            agua, vaso, info = _inferir(caso, par)
            info.update(carpeta=str(caso.carpeta), forma=list(forma), lado=LADO, hilos=HILOS,
                        hecho=time.strftime("%Y-%m-%d %H:%M:%S"))
            tmp = ruta.with_suffix(".tmp.npz")
            np.savez_compressed(tmp, agua=np.packbits(agua), vaso=np.packbits(vaso), info=json.dumps(info))
            os.replace(tmp, ruta)
    assert agua.shape == forma and vaso.shape == forma, (agua.shape, forma)
    _MEMO.clear()
    _MEMO[clave] = (agua, vaso, info)
    return _MEMO[clave]


def _dilatar(m, caso, metros):
    r = round(metros / caso.scene.filter_scale_m)
    return ndi.distance_transform_edt(~m) <= r if (r >= 1 and m.any()) else m


def sam2_agua(caso):
    return {"zona": sam2(caso)[0]}


def sam2_vaso(caso):
    return {"zona": sam2(caso)[1]}


def sam2_agua_dil60(caso):
    return {"zona": _dilatar(sam2(caso)[0], caso, DIL_M)}


def sam2_agua_quitar60(caso):
    return arnes.ganchos_quitar_en_zona(sam2(caso)[0], caso, margen_m=QUITAR_M)


def sam2_agua_propia(caso):
    """El agua del modelo ∪ el agua propia de orilla_estricta, calculada con las bandas que da la cadena."""
    agua = sam2(caso)[0]
    memo = {}

    def g(b):
        if "g" not in memo:
            zona = agua
            if not caso.render_supuesto:
                zona = agua | S.agua_lejos_de_nubes_estrictas(b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"],
                                                              b["domain"], b["scale_m"])
            memo["g"] = arnes.ganchos_desde_zona(zona, caso)
        return memo["g"]

    return dict(quitar_pixel=lambda b, q: g(b)["quitar_pixel"](b, q),
                quitar_trozo=lambda comps, b: g(b)["quitar_trozo"](comps, b),
                no_cerrar=lambda b: g(b)["no_cerrar"](b))


def _oscura(caso):
    return sam2(caso)[0] & (np.asarray(caso.scene.bands["B12"], np.float32) < OSCURA_B12)


def sam2_agua_oscura(caso):
    return {"zona": _oscura(caso)}


def sam2_agua_oscura_quitar60(caso):
    return arnes.ganchos_quitar_en_zona(_oscura(caso), caso, margen_m=QUITAR_M)


def candidatas():
    return {"sam2-agua": sam2_agua, "sam2-vaso": sam2_vaso, "sam2-agua-dil60": sam2_agua_dil60,
            "sam2-agua-quitar60": sam2_agua_quitar60, "sam2-agua+propia": sam2_agua_propia,
            "sam2-agua-oscura": sam2_agua_oscura, "sam2-agua-oscura-quitar60": sam2_agua_oscura_quitar60}
