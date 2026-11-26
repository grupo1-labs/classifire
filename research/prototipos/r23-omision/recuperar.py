"""Pasos 2 y 3 de R23: prueba las recuperaciones de `reglas.py` sobre la máscara final de F1 y mide qué ganan y
qué cuestan, en muestra (24 y 26 jul, más el control del 16 jul) y fuera de muestra (29 jul, 2 y 8 ago y Tres
Cantos 13 ago 2025), en los cuatro formatos de `comun.FORMATOS`.

Uso (desde la raíz del repo; un proceso pesado por grupo de fechas):
    uv run --project backend python -W ignore research/prototipos/r23-omision/recuperar.py 24jul 26jul 16jul
    uv run --project backend python -W ignore research/prototipos/r23-omision/recuperar.py 29jul 02ago 08ago trescantos
Escribe recuperar_<fechas>.json junto al script; `resumen.py` los junta. Con `--ronda 2`, las variantes de
`variantes_2` en recuperar2_<fechas>.json.
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import comun
import reglas as R

AQUI = Path(__file__).parent


def variantes():
    """Nombre → función(caso) → máscara nueva. Las distancias van en metros y se pasan a píxeles con la escala."""
    v = {}
    for u in (-0.08, -0.05, -0.02, 0.0):
        for d in (40, 100, 0):
            v[f"histeresis_u{u:+.2f}_d{d or 'inf'}"] = (
                lambda c, u=u, d=d: R.histeresis_fuera(c.quemado, c.nbr, c.suma, c.dominio, u,
                                                       R.px(d, c.escala_m) if d else 0))
    for u in (-0.05, 0.0, 0.05):
        for d in (200, 0):
            v[f"humo_u{u:+.2f}_d{d or 'inf'}"] = (
                lambda c, u=u, d=d: R.crecer_bajo_humo(c.quemado, c.nbr, c.suma, c.dominio, c.humo, c.fuego, u,
                                                       R.px(d, c.escala_m) if d else 0))
    for a in (0.5, 2, 10, 50):
        v[f"huecos_{a:g}ha"] = lambda c, a=a: R.rellenar_huecos(c.quemado, c.dominio, max(1, round(a / c.ha)))
    for quitar in (False, True):
        for radio in (60, 100):
            v[f"subpixel_r{radio}{'_quitar' if quitar else ''}"] = (
                lambda c, q=quitar, r=radio: R.borde_subpixel(c.quemado, c.nbr, c.suma, c.dominio,
                                                              R.px(r, c.escala_m), 1, q))
    return v


def variantes_2():
    """Ronda 2: las mejores de la ronda 1, solo alrededor de los trozos grandes, y la combinación con el humo."""
    v = {}
    sub = lambda q, c: R.borde_subpixel(q, c.nbr, c.suma, c.dominio, R.px(100, c.escala_m), 1)
    humo = lambda q, c: R.crecer_bajo_humo(q, c.nbr, c.suma, c.dominio, c.humo, c.fuego, 0.0,
                                           R.px(200, c.escala_m))
    for a in (1, 10, 30):
        def grandes(c, a=a):
            return max(1, round(a / c.ha))
        v[f"subpixel_r100_min{a}ha"] = lambda c, g=grandes: R.en_trozos_grandes(c.quemado, g(c), sub, c)
        for u in (-0.08, -0.05):
            v[f"histeresis_u{u:+.2f}_d40_min{a}ha"] = (
                lambda c, g=grandes, u=u: R.en_trozos_grandes(
                    c.quemado, g(c), R.histeresis_fuera, c.nbr, c.suma, c.dominio, u, R.px(40, c.escala_m)))
        v[f"subpixel_r100_min{a}ha+humo_u+0.00_d200"] = (
            lambda c, g=grandes: humo(R.en_trozos_grandes(c.quemado, g(c), sub, c), c))
    v["subpixel_r100+humo_u+0.00_d200"] = lambda c: humo(sub(c.quemado, c), c)
    return v


def variantes_3():
    """Ronda 3: contraste frente al fondo sin quemar del entorno (1 km), sin y con el límite de trozos grandes."""
    v = {}
    for delta in (0.1, 0.15, 0.2):
        for d in (100, 0):
            def regla(q, c, delta=delta, d=d):
                return R.contraste_local(q, c.nbr, c.suma, c.dominio, R.px(1000, c.escala_m), delta,
                                         R.px(d, c.escala_m) if d else 0, R.px(200, c.escala_m))
            v[f"contraste_d{delta:.2f}_m{d or 'inf'}"] = lambda c, r=regla: r(c.quemado, c)
            v[f"contraste_d{delta:.2f}_m{d or 'inf'}_min10ha"] = (
                lambda c, r=regla: R.en_trozos_grandes(c.quemado, max(1, round(10 / c.ha)), r, c))
    return v


def variantes_4():
    """Ronda 4: `recuperar_borde` antes del cierre de 40 m de F1, o en su lugar."""
    from wildfire.core.detectors.burned_area import _close

    def antes(c):
        return _close(R.recuperar_borde(c.sin_cierre, c.nbr, c.suma, c.dominio, c.escala_m), c.dominio, c.escala_m)

    return {
        "sin_cierre": lambda c: c.sin_cierre,
        "borde_en_vez_del_cierre": lambda c: R.recuperar_borde(c.sin_cierre, c.nbr, c.suma, c.dominio, c.escala_m),
        "borde_antes_del_cierre": antes,
        "borde_despues_del_cierre": lambda c: R.recuperar_borde(c.quemado, c.nbr, c.suma, c.dominio, c.escala_m),
    }


RONDAS = {"1": variantes, "2": variantes_2, "3": variantes_3, "4": variantes_4}


def main(fechas, ronda="1"):
    variantes = RONDAS[ronda]
    salida = AQUI / f"recuperar{'' if ronda == '1' else ronda}_{'_'.join(fechas)}.json"
    res = json.loads(salida.read_text()) if salida.exists() else {}  # se reanuda donde se quedó
    for fecha in fechas:
        for formato in comun.FORMATOS:
            if formato in res.get(fecha, {}):
                continue
            t0 = time.time()
            c, v = comun.caso(fecha, formato), comun.verdad(fecha, formato)
            fila = res.setdefault(fecha, {}).setdefault(formato, {})
            fila["base"] = comun.metricas(c.quemado, c, v)
            for nombre, f in variantes().items():
                t = time.time()
                m = f(c)
                fila[nombre] = comun.comparar(c.quemado, m, c, v) | {"segundos": round(time.time() - t, 3)}
            print(fecha, formato, f"{time.time() - t0:.0f} s", flush=True)
            salida.write_text(json.dumps(res, indent=1, ensure_ascii=False))
        comun.pide_memoria()


if __name__ == "__main__":
    args = sys.argv[1:]
    ronda = args.pop(args.index("--ronda") + 1) if "--ronda" in args else "1"
    main([a for a in args if a != "--ronda"], ronda)
