"""R34: ¿la cadena del área quemada con `orilla_estricta_rapida` da lo mismo que con `orilla_estricta`, píxel a píxel?

Uso, desde backend/:
    uv run python ../research/prototipos/r34-orilla-rapida/igualdad.py <bateria> [--max N]

<bateria> = oficiales | sierra | madrid | r16 | nubladas; con `sierra --fechas 29jul 2ago 8ago`, solo esas fechas
(salida igualdad-sierra-29jul-2ago-8ago.jsonl). Por caso (formato y escala, sin escala y con la del caso):
carga la escena y los detectores como la app, corre `comun.cadena` de R17 con los tres ganchos de cada versión y cuenta
los píxeles distintos de la máscara final, de cada etapa de la cadena y de las tres máscaras de la orilla (que salen
del memo de los ganchos, sin recalcular). Escribe resultados/igualdad-<bateria>.jsonl, una línea por caso, con los
segundos de cada cadena y de cada orilla (el gancho de píxel, que la calcula) y la carga de la máquina.

- oficiales: los tres pares de data/reto, sin escala y con la del registro de R32 (`examen.escena`);
- sierra: las 6 fechas de Sierra Oeste de R29 (png-lineal, jpg y 60m);
- madrid: los incendios de R25 (data/external/r25-madrid, solo en el portátil), con sus 4 formatos;
- r16 y nubladas: los 8 incendios de R16 y las escenas nubladas de R30 (solo en el minipc).
"""
import argparse
import inspect
import json
import os
import socket
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
P = AQUI.parent
sys.path[:0] = [str(AQUI), str(P / "r29-revision-reglas"), str(P / "r32-agua-externa/examen")]
import evaluar as E  # noqa: E402  R29: escena_de y las carpetas (pone R17, R18 y R16 en el path)
import examen as X  # noqa: E402  R32: los pares oficiales
import numpy as np  # noqa: E402
import reglas_estrictas as S  # noqa: E402
import reglas_rapidas as R  # noqa: E402

comun = E.comun
FORMATOS_MADRID = (("png-lineal", 20), ("cb-por-defecto", 20), ("cb-por-defecto-jpg", 20), ("cb-por-defecto-60m", 60))


def _escalas(caso):
    return (60.0 if "60m" in caso else 20.0), None


def oficiales():
    for par in ("madrid-avila", "la-mierla-guadalajara", "niebla-huelva"):
        for esc in ("sin", "reg"):
            escala = None if esc == "sin" else X.registro(par)["px_m"]
            scene, dets, _, _ = X.escena(par, escala)
            yield dict(caso=par, formato="jpg-oficial", escala=esc if escala is None else escala), scene, dets


def sierra(fechas=("16jul", "24jul", "26jul", "29jul", "2ago", "8ago")):
    for fecha in fechas:
        for entrada in ("png-lineal", "jpg", "60m"):
            carpeta = comun.carpeta(fecha, entrada)
            if not (carpeta / "caso.json").exists():  # el 29 jul, el 2 y el 8 ago solo están en el minipc
                print("falta", carpeta, flush=True)
                continue
            for escala in _escalas(entrada):
                scene, dets = E.escena_de(carpeta, escala)
                yield dict(caso=fecha, formato=entrada, escala=escala or "sin"), scene, dets


def madrid():
    datos = E.REPO / "data/external/r25-madrid"
    for inc in json.loads((P / "r25-madrid/incendios.json").read_text())["incendios"]:
        if inc.get("reserva"):
            continue
        for esc in inc["escenas"]:
            for formato, res in FORMATOS_MADRID:
                carpeta = datos / inc["id"] / "casos" / esc["fecha"] / formato
                if not (carpeta / "caso.json").exists():
                    continue
                for escala in (None, float(res)):
                    scene, dets = E.escena_de(carpeta, escala)
                    yield dict(caso=f"{inc['id']}/{esc['fecha']}", formato=formato, escala=escala or "sin"), scene, dets


def r16():
    import incendios as inc
    for f in inc.INCENDIOS:
        if f["id"].startswith("sierra"):
            continue
        for dia in ("evento", "control"):
            for caso in E.CASOS:
                carpeta = inc.casos(f, dia) / caso
                if not carpeta.exists():
                    continue
                for escala in _escalas(caso):
                    scene, dets = E.escena_de(carpeta, escala)
                    yield dict(caso=f"{f['id']}:{dia}", formato=caso, escala=escala or "sin"), scene, dets


def nubladas():
    base = E.REPO / "data/external/r30-guarda-nubes/casos"
    for escena in sorted(p for p in base.iterdir() if p.is_dir()):
        for caso in E.CASOS:
            carpeta = escena / caso
            if not (carpeta / "caso.json").exists():
                continue
            for escala in _escalas(caso):
                scene, dets = E.escena_de(carpeta, escala)
                yield dict(caso=escena.name, formato=caso, escala=escala or "sin"), scene, dets


def _cronometrados(ganchos, t):
    def envolver(nombre, f):
        def g(*a):
            t0 = time.perf_counter()
            r = f(*a)
            t[nombre] = t.get(nombre, 0) + time.perf_counter() - t0
            return r
        return g
    return {k: envolver(k, f) for k, f in ganchos.items()}


def _orilla(ganchos, bandas):
    """La Orilla que ya calcularon los ganchos (la del memo de su cierre), sin volver a calcularla."""
    return inspect.getclosurevars(ganchos["no_cerrar"]).nonlocals["orilla"](bandas)


def comparar(scene, fire):
    salida = {}
    for nombre, ganchos in (("estricta", S.ganchos_orilla_estricta()), ("rapida", R.ganchos_orilla_estricta_rapida())):
        t = {}
        t0 = time.perf_counter()
        final, etapas, bandas = comun.cadena(scene, fire, devolver_etapas=True, **_cronometrados(ganchos, t))
        salida[nombre] = dict(final=final, etapas=etapas, orilla=_orilla(ganchos, bandas),
                              cadena_s=round(time.perf_counter() - t0, 3), orilla_s=round(t["quitar_pixel"], 3))
    a, b = salida["estricta"], salida["rapida"]
    return dict(
        distintos=int((a["final"] != b["final"]).sum()),
        distintos_etapas={k: int((a["etapas"][k] != b["etapas"][k]).sum()) for k in a["etapas"]},
        distintos_orilla={k: int((x != y).sum()) for k, x, y in zip(a["orilla"]._fields, a["orilla"], b["orilla"])},
        px_final=int(a["final"].sum()), px_quitar=int(a["orilla"].quitar.sum()),
        px_no_cerrar=int(a["orilla"].no_cerrar.sum()),
        segundos={k: {"cadena": salida[k]["cadena_s"], "orilla": salida[k]["orilla_s"]} for k in salida})


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("bateria", choices=("oficiales", "sierra", "madrid", "r16", "nubladas"))
    a.add_argument("--max", type=int, default=0, help="como mucho N casos (0 = todos)")
    a.add_argument("--fechas", nargs="*", help="solo sierra: estas fechas (y van al nombre de la salida)")
    a = a.parse_args()
    (AQUI / "resultados").mkdir(exist_ok=True)
    sufijo = "-" + "-".join(a.fechas) if a.fechas else ""
    salida = AQUI / "resultados" / f"igualdad-{a.bateria}{sufijo}.jsonl"
    casos = sierra(a.fechas) if a.fechas else globals()[a.bateria]()
    n = 0
    with salida.open("w") as fh:
        for fila, scene, dets in casos:
            fire = X.mascara(dets.get("active_fire"), scene.valid.shape)
            fila = dict(bateria=a.bateria, **fila, forma=list(scene.valid.shape), filter_scale_m=scene.filter_scale_m,
                        maquina=socket.gethostname(), carga=round(os.getloadavg()[0], 2), **comparar(scene, fire))
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
            fh.flush()
            print(fila["caso"], fila["formato"], fila["escala"], "distintos:", fila["distintos"],
                  fila["distintos_orilla"], fila["segundos"], flush=True)
            n += 1
            if a.max and n >= a.max:
                break


if __name__ == "__main__":
    main()
