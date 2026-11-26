"""R32, reglas: `arnes.py medir` con dos atajos para que quepa en el tiempo del jueves.

Uso, desde backend/:
  uv run python ../research/prototipos/r32-agua-externa/reglas/medir.py <bateria> <salida.jsonl> \
      [--procesos N] [--solo nombre ...] [--sin-desplazar | --desplazar-peor K] [--modulo candidatas.py]

- Sin opciones es exactamente `arnes.py medir` (los 8 desplazamientos con la cadena).
- --sin-desplazar: no repite con la rejilla desplazada (cribado; ninguna fila lleva «desplazado»).
- --desplazar-peor K (solo candidatas «_quitar» de candidatas.py): en los 8 desplazamientos calcula la COTA
  directa de la pérdida, lo marcado por la base que es referencia y cae en la zona desplazada a más de 500 m del
  fuego (quitar_pixel lo quita y no_cerrar no lo devuelve: la cadena pierde al menos eso). La cadena solo corre en
  los K desplazamientos de cota más alta. `peor_perdida_pct` = máx(la cadena en esos K, la cota en los demás).
- Con render supuesto, «sumada» es igual que «sola» (orilla_estricta no actúa): se copia en vez de repetir la cadena.
"""
import argparse
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "arnes"))
import arnes  # noqa: E402

K_PEOR = 0  # 0: los 8 desplazamientos con la cadena, como el arnés


def medir_caso(spec, candidatas, desplazar=True):
    """Como arnes.medir_caso, con los dos atajos del docstring del módulo."""
    caso, verdad, bases = arnes.preparar(spec)
    estricta = {} if caso.render_supuesto else arnes.S.ganchos_orilla_estricta()
    comun_fila = dict(bateria=spec["bateria"], caso=spec["id"], sitio=spec["sitio"], fecha=spec["fecha"],
                      formato=spec["formato"], escala=spec["escala"] or "sin", tipo=spec["tipo"], aparte=spec.get("aparte"),
                      render_supuesto=caso.render_supuesto, fuentes_agua=verdad["fuentes"])
    modos = (("sola", "f1", bases["f1"]), ("sumada", "f1+estricta", bases["f1e"]))
    pasos = {e: (dx, dy) for e, dx, dy in arnes.DESPLAZAMIENTOS}

    def correr(c, fabrica):
        t = time.perf_counter()
        ganchos, zona_ha = arnes._a_ganchos(fabrica(c), c)
        s_fab = time.perf_counter() - t
        out = {}
        for modo, _, _ in modos:
            if modo == "sumada" and not estricta:  # componer(g, {}) == g: la misma cadena
                out[modo] = out["sola"]
                continue
            crono = arnes._Cronometro()
            g = crono.envolver(ganchos)
            m = arnes.comun.cadena(c.scene, c.fuego, **(g if modo == "sola" else arnes.componer(g, estricta)))
            out[modo] = (m, s_fab + crono.s)
        return out, zona_ha

    filas = []
    lejos = None
    for nombre, fabrica in candidatas.items():
        geo = bool(getattr(fabrica, "georreferenciada", False))
        try:
            res, zona_ha = correr(caso, fabrica)
            movidos, cotas = {}, {}
            if geo and desplazar and verdad["real"] is not None and pasos:
                elegir = list(pasos)
                if K_PEOR and getattr(fabrica, "forma", None) == "quitar":
                    C = _modulo(fabrica)
                    if lejos is None:
                        lejos = arnes._lejos_del_fuego(caso.fuego, caso.scene.filter_scale_m, C.LEJOS_FUEGO_M, caso.forma)
                    real_b = bases["f1"] & verdad["real"]
                    n = max(int(real_b.sum()), 1)
                    for e, (dx, dy) in pasos.items():
                        z = C.zona(fabrica.zona_nombre, arnes.desplazado(caso, dx, dy))
                        cotas[e] = round(float((z & lejos & real_b).sum() / n * 100), 3)
                    elegir = sorted(pasos, key=lambda e: (cotas[e], e.endswith("40")), reverse=True)[:K_PEOR]
                for e in elegir:
                    movidos[e] = correr(arnes.desplazado(caso, *pasos[e]), fabrica)[0]
        except Exception as e:  # noqa: BLE001  como el arnés: una candidata que falla no tapa a las demás
            import traceback
            filas.append(dict(comun_fila, candidata=nombre, error=f"{type(e).__name__}: {e}",
                              traza=traceback.format_exc()[-1500:]))
            continue
        for modo, base_nombre, base in modos:
            m, segundos = res[modo]
            fila = dict(comun_fila, candidata=nombre, modo=modo, base=base_nombre, georreferenciada=geo,
                        **arnes.cifras(base, m, verdad, caso.px_ha), segundos=round(segundos, 3))
            if zona_ha is not None:
                fila["zona_ha"] = zona_ha
            if movidos:
                por = {e: arnes.cifras(base, r[modo][0], verdad, caso.px_ha) for e, r in movidos.items()}
                perd = {e: v["perdida_pct"] for e, v in por.items()}
                todas = dict(cotas, **perd) if cotas else perd
                peor = max(todas, key=todas.get)
                fila["desplazado"] = dict(peor=peor, peor_perdida_pct=todas[peor], perdida_pct=perd,
                                          orilla_quitada_ha={e: v["orilla_quitada_ha"] for e, v in por.items()},
                                          **({"cota_directa_pct": cotas, "metodo": f"cota+cadena en {len(perd)}"}
                                             if cotas else {}))
            filas.append(fila)
    return filas


def _modulo(fabrica):
    return sys.modules[fabrica.__module__]


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("bateria")
    a.add_argument("salida")
    a.add_argument("--procesos", type=int, default=2)
    a.add_argument("--solo", action="append")
    a.add_argument("--sin-desplazar", action="store_true")
    a.add_argument("--desplazar-peor", type=int, default=0)
    a.add_argument("--modulo", default=str(AQUI / "candidatas.py"))
    x = a.parse_args()
    if x.sin_desplazar:
        arnes.DESPLAZAMIENTOS = []
    K_PEOR = x.desplazar_peor
    arnes.medir_caso = medir_caso  # los procesos (fork) heredan los cambios
    arnes.medir(x.bateria, x.modulo, x.salida, procesos=x.procesos, solo=x.solo)
