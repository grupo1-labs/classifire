"""R18: imprime, para unas reglas, la tabla por fecha, formato y escala de resultados.json (de evaluar.py).

Uso: python3 research/prototipos/r18-trozos-sueltos/informe.py <regla> [<regla>…] [--formatos a,b]
"""

import json
import sys
from pathlib import Path

R = json.loads((Path(__file__).resolve().parent / "resultados.json").read_text())


def fmt(x, d=1):
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def tabla(regla, formatos=None):
    filas = R["reglas"][regla]["por_caso"]
    print(f"\n### `{regla}`\n")
    print("| Caso | Error quitado ha | de error ha | Real quitado ha | % del real | Ajeno quitado ha | Trozos antes → después | Trozos de error antes → después |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for k, v in filas.items():
        fecha, formato, escala = k.split("_")
        if formatos and formato not in formatos:
            continue
        q, b = v["quita_ha"], v["base_ha"]
        print(f"| {fecha} {formato} {escala} | {fmt(q['error'])} | {fmt(b['error'])} | {fmt(q['real'])} | "
              f"{fmt(v['quita_real_pct'], 2)} | {fmt(q['ajeno'])} | {v['trozos_antes']} → {v['trozos_despues']} | "
              f"{v['trozos_error_antes']} → {v['trozos_error_despues']} |")


def resumen(reglas):
    """Por regla: en muestra y fuera, con escala y sin ella, lo quitado sumando todos los formatos."""
    print("\n| Regla | Fechas | Escala | Error quitado | Real quitado (máx. por caso) | Trozos | Trozos de error |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for r in reglas:
        for clave, x in R["reglas"][r]["resumen"].items():
            g, esc = clave.split("_", 1)
            ta, td = x["trozos"]
            tea, ted = x["trozos_error"]
            print(f"| `{r}` | {'en muestra' if g == 'muestra' else 'fuera'} | {esc.replace('_', ' ')} | "
                  f"{fmt(x['error_quitado_ha'])} ha ({fmt(100 * x['error_quitado_ha'] / x['error_base_ha'])} %) | "
                  f"{fmt(x['real_quitado_ha'])} ha ({fmt(100 * x['real_quitado_ha'] / x['real_base_ha'], 2)} %; "
                  f"{fmt(x['real_quitado_pct_max'], 2)} %) | {ta} → {td} (−{fmt(100 * (ta - td) / ta, 0)} %) | "
                  f"{tea} → {ted} (−{fmt(100 * (tea - ted) / tea, 0)} %) |")


def sensibilidad():
    """Todas las reglas, fuera de muestra: cumple, peor caso, error y trozos quitados con escala."""
    print("\n| Regla | Cumple 1 % | Peor caso fuera | Error quitado fuera, con escala | Real quitado | Trozos quitados |")
    print("| --- | --- | --- | --- | --- | --- |")
    for r, v in R["reglas"].items():
        x = v["resumen"]["fuera_con_escala"]
        ta, td = x["trozos"]
        print(f"| `{r}` | {'sí' if v['cumple_1pct_fuera'] else '**no**'} | {fmt(v['peor_fuera']['quita_real_pct'], 2)} % "
              f"({v['peor_fuera']['caso']}) | {fmt(100 * x['error_quitado_ha'] / x['error_base_ha'])} % | "
              f"{fmt(100 * x['real_quitado_ha'] / x['real_base_ha'], 2)} % | −{fmt(100 * (ta - td) / ta, 0)} % |")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    formatos = None
    if "--formatos" in sys.argv:
        formatos = sys.argv[sys.argv.index("--formatos") + 1].split(",")
        args = [a for a in args if a != ",".join(formatos)]
    if args and args[0] == "resumen":
        resumen(args[1:])
    elif args and args[0] == "sensibilidad":
        sensibilidad()
    else:
        for r in args:
            tabla(r, formatos)
