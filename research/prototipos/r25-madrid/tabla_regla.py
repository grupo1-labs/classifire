"""Las tablas de una regla de incendios-de-madrid.md §4.8: Madrid (su muestra de ajuste) y Sierra Oeste y Tres Cantos
(en muestra y fuera de muestra, como R05), sin las escenas apartadas; y, si están sus resultados, la sensibilidad del
umbral de brillo a ±20 % con `png-lineal` (`<funcion>_menos_20` y `<funcion>_mas_20`).

Uso: python3 research/prototipos/r25-madrid/tabla_regla.py [funcion]   (por defecto, trozos_claros)
Lee resultados-<funcion>.json y resultados-<funcion>-sierra.json de bateria.py --regla.
"""

import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
FUERA = "Fuera de muestra (29 jul, 2 y 8 ago, Tres Cantos)"


def n(x, d=1):
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def pct(a, b):
    return n(100 * a / b if b else 0, 0)


def main():
    funcion = sys.argv[1] if len(sys.argv) > 1 else "trozos_claros"
    filas = []
    for sufijo, nombre in (("", "Madrid (ajuste)"), ("-sierra", None)):
        for f in json.loads((AQUI / f"resultados-{funcion}{sufijo}.json").read_text())["filas"]:
            if not f.get("aparte"):
                f["bat"] = nombre or ("Sierra Oeste en muestra" if f["muestra"] == "en muestra" else FUERA)
                filas.append(f)
    print("| Batería | Formato | Escala | Sobra >40 m: antes → quitado (escenas con incendio) | Controles: antes → quitado"
          " | Fuera del dominio de EMS quitado | Quemado de la referencia perdido | Peor fila |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for bat in ("Madrid (ajuste)", "Sierra Oeste en muestra", FUERA):
        for fmt in ("png-lineal", "cb-por-defecto", "cb-por-defecto-jpg", "cb-por-defecto-60m"):
            for esc in (60.0,) if fmt.endswith("60m") else (20.0, None):
                g = [f for f in filas if f["bat"] == bat and f["formato"] == fmt and f["escala_m"] == esc]
                inc, con = [f for f in g if f["papel"] == "incendio"], [f for f in g if f["papel"] == "control"]
                a1, q1 = sum(f["sobra_lejos_ha"] for f in inc), sum(f["regla"]["sobra_lejos_quitada_ha"] for f in inc)
                a2, q2 = sum(f["sobra_lejos_ha"] for f in con), sum(f["regla"]["sobra_lejos_quitada_ha"] for f in con)
                fuera = sum(f["regla"]["fuera_del_dominio_quitada_ha"] for f in g)
                perdido, acierto = (sum(f["regla"]["referencia_perdida_ha"] for f in inc),
                                    sum(f["acierto_ha"] for f in inc))
                peor = max((f["regla"]["referencia_perdida_pct"] or 0) for f in inc)
                control = f"{n(a2, 0)} → {n(q2, 0)} ({pct(q2, a2)} %)" if con else "—"
                print(f"| {bat} | {fmt} | {'sin escala' if esc is None else f'{esc:g} m'} | "
                      f"{n(a1, 0)} → {n(q1, 0)} ({pct(q1, a1)} %) | {control} | {n(fuera, 0)} | "
                      f"{n(perdido)} ha de {n(acierto, 0)} ({n(100 * perdido / acierto, 2)} %) | {n(peor, 2)} % |")

    sensibilidad(funcion)


def sensibilidad(funcion):
    variantes = (("_menos_20", "−20 %"), ("", "el de la regla"), ("_mas_20", "+20 %"))
    if not all((AQUI / f"resultados-{funcion}{v}-sierra.json").exists() for v, _ in variantes):
        return
    print("\n| Umbral de brillo | Madrid: quitado / perdido (peor fila) | Sierra Oeste en muestra | " + FUERA + " |")
    print("| --- | --- | --- | --- |")
    for v, nombre in variantes:
        celdas = []
        for sufijo, elige in (("", lambda f: f.get("aparte") != "nubes"),
                              ("-sierra", lambda f: f["muestra"] == "en muestra"),
                              ("-sierra", lambda f: f["muestra"] == "fuera de muestra")):
            g = [f for f in json.loads((AQUI / f"resultados-{funcion}{v}{sufijo}.json").read_text())["filas"]
                 if f["formato"] == "png-lineal" and elige(f)]
            quitado = sum(f["regla"]["sobra_quitada_ha"] + f["regla"]["fuera_del_dominio_quitada_ha"] for f in g)
            perdido = sum(f["regla"]["referencia_perdida_ha"] for f in g)
            peor = max((f["regla"]["referencia_perdida_pct"] or 0) for f in g)
            celdas.append(f"{n(quitado, 0)} / {n(perdido, 0)} ha ({n(peor, 2)} %)")
        print(f"| {nombre} | " + " | ".join(celdas) + " |")


if __name__ == "__main__":
    main()
