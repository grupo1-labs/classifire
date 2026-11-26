"""R34, verificación adversaria con casos reales: ¿da la cadena lo mismo con `orilla_estricta` que con la rápida?

Uso, desde backend/:
    uv run python ../research/prototipos/r34-orilla-rapida/verificacion/reales.py portatil   # o minipc, o escalas
    uv run python ../research/prototipos/r34-orilla-rapida/verificacion/reales.py portatil --solo <id> ...

Código propio (no usa igualdad.py de R34). Por caso: carga la escena y los detectores como la app (`examen.escena` de
R32 para los pares oficiales, `evaluar.escena_de` de R29 para los demás), corre `comun.cadena` de R17 tres veces (sin
ganchos, con los de `orilla_estricta` y con los de la rápida, cada una con su memo nuevo) y compara con
`np.array_equal` la máscara final y cada etapa. Aparte llama a las dos orillas con los mismos argumentos que los
ganchos y compara sus tres máscaras (quitar, franja_trozo, no_cerrar). Cuenta también lo que la orilla cambia frente
a F1, para saber que la comparación no es trivial. Escribe resultados/reales-<lote>.jsonl.
"""
import argparse
import json
import os
import socket
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
P = AQUI.parents[1]
REPO = P.parents[1]
sys.path[:0] = [str(AQUI.parent), str(P / "r29-revision-reglas"), str(P / "r32-agua-externa/examen")]
import evaluar as E  # noqa: E402  R29: escena_de (pone R17 y backend/src en el path)
import examen as X  # noqa: E402  R32: los pares oficiales y su registro
import numpy as np  # noqa: E402
import reglas_estrictas as S  # noqa: E402
import reglas_rapidas as R  # noqa: E402

comun = E.comun
R25 = REPO / "data/external/r25-madrid"
R30 = REPO / "data/external/r30-guarda-nubes/casos"


def _oficial(par, escala):
    return lambda: X.escena(par, escala)[:2]


def _carpeta(carpeta, escala):
    return lambda: E.escena_de(carpeta, escala)


def casos(lote):
    if lote == "portatil":
        for par in ("madrid-avila", "la-mierla-guadalajara", "niebla-huelva"):
            yield f"{par}@sin", _oficial(par, None)
            yield f"{par}@reg", _oficial(par, X.registro(par)["px_m"])
        for par, escalas in (("la-mierla-guadalajara", (7.0, 10.0, 60.0, 100.0)), ("niebla-huelva", (10.0, 20.0)),
                             ("madrid-avila", (10.0,))):
            for e in escalas:
                yield f"{par}@{e:g}", _oficial(par, e)
        for inc, fecha, formato in (("la-mierla-2026", "2026-07-21", "png-lineal"),
                                    ("vegas-de-matute-2026", "2026-08-13", "cb-por-defecto-jpg"),
                                    ("vegas-de-matute-2026", "2026-08-13", "png-lineal"),
                                    ("puentes-viejas-2026", "2026-07-21", "png-lineal"),
                                    ("brieva-2026", "2026-07-24", "cb-por-defecto-60m")):
            carpeta = R25 / inc / "casos" / fecha / formato
            for e in ((60.0 if "60m" in formato else 20.0), None):
                yield f"r25:{inc}/{fecha}/{formato}@{e or 'sin'}", _carpeta(carpeta, e)
        for fecha, formato, e in (("24jul", "png-lineal", 20.0), ("24jul", "png-lineal", None), ("26jul", "jpg", 20.0),
                                  ("16jul", "60m", 60.0)):
            yield f"sierra:{fecha}/{formato}@{e or 'sin'}", _carpeta(comun.carpeta(fecha, formato), e)
    elif lote == "escalas":  # las escalas más pequeñas que admite la app (de 1 a 1000 m): franjas de hasta 60 px
        for par, e in (("la-mierla-guadalajara", 1.0), ("la-mierla-guadalajara", 2.0), ("la-mierla-guadalajara", 3.0),
                       ("niebla-huelva", 1.0), ("madrid-avila", 2.0), ("la-mierla-guadalajara", 1000.0)):
            yield f"{par}@{e:g}", _oficial(par, e)
    else:
        for escena, formato in (("2026-08-23_S2C", "png-lineal"), ("2026-08-23_S2C", "cb-por-defecto-jpg"),
                                ("2026-08-20_S2C", "cb-por-defecto-jpg"), ("2026-08-23_S2C", "cb-por-defecto-60m")):
            for e in ((60.0 if "60m" in formato else 20.0), None):
                yield f"r30:{escena}/{formato}@{e or 'sin'}", _carpeta(R30 / escena / formato, e)


def _fuego(dets, forma):
    det = dets.get("active_fire")
    m = getattr(det, "mask", None)
    return np.zeros(forma, bool) if m is None else np.asarray(m, bool)


def _iguales(x, y):
    """Píxeles distintos; −1 si cambian la forma o el tipo."""
    if x.shape != y.shape or x.dtype != y.dtype:
        return -1
    return 0 if np.array_equal(x, y) else int((x != y).sum())


def comparar(scene, fire):
    t = {}
    t0 = time.perf_counter()
    f1 = comun.cadena(scene, fire)
    t["cadena_f1"] = time.perf_counter() - t0
    out = {}
    for nombre, ganchos in (("estricta", S.ganchos_orilla_estricta()), ("rapida", R.ganchos_orilla_estricta_rapida())):
        t0 = time.perf_counter()
        out[nombre] = comun.cadena(scene, fire, devolver_etapas=True, **ganchos)
        t[f"cadena_{nombre}"] = time.perf_counter() - t0
    (fa, ea, b), (fr, er, br) = out["estricta"], out["rapida"]
    args = (b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], b["domain"], b["fire"], b["scale_m"])
    t0 = time.perf_counter()
    oa = S.orilla_estricta(*args)
    t["orilla_estricta"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    orr = R.orilla_estricta_rapida(*args)
    t["orilla_rapida"] = time.perf_counter() - t0
    return dict(
        distintos_final=_iguales(fa, fr),
        distintos_etapas={k: _iguales(ea[k], er[k]) for k in ea},
        etapas_iguales_nombres=sorted(ea) == sorted(er),
        distintos_orilla={k: _iguales(x, y) for k, x, y in zip(oa._fields, oa, orr)},
        px_orilla={k: int(x.sum()) for k, x in zip(oa._fields, oa)},
        px_final=int(fa.sum()), px_f1=int(f1.sum()), px_f1_que_la_orilla_quita=int((f1 & ~fa).sum()),
        px_que_la_orilla_anade=int((fa & ~f1).sum()), px_fuego=int(fire.sum()),
        segundos={k: round(v, 3) for k, v in t.items()})


def _py(o):
    """Los números de numpy, como números de Python, para el JSON."""
    return o.item() if hasattr(o, "item") else str(o)


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("lote", choices=("portatil", "minipc", "escalas"))
    a.add_argument("--solo", nargs="*")
    a = a.parse_args()
    salida = AQUI / "resultados" / f"reales-{a.lote}.jsonl"
    salida.parent.mkdir(exist_ok=True)
    with salida.open("a") as fh:
        for ident, cargar in casos(a.lote):
            if a.solo and ident not in a.solo:
                continue
            t0 = time.perf_counter()
            scene, dets = cargar()
            t_carga = round(time.perf_counter() - t0, 2)
            fire = _fuego(dets, scene.valid.shape)
            fila = dict(caso=ident, forma=list(scene.valid.shape), scale_m=scene.scale_m,
                        filter_scale_m=scene.filter_scale_m, maquina=socket.gethostname(), carga=os.getloadavg()[0],
                        s_carga=t_carga, **comparar(scene, fire))
            fh.write(json.dumps(fila, ensure_ascii=False, default=_py) + "\n")
            fh.flush()
            print(json.dumps(fila, ensure_ascii=False, default=_py), flush=True)
            del scene, dets, fire


if __name__ == "__main__":
    main()
