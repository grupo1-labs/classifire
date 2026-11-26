"""R34, verificación: ¿tienen dientes las pruebas? Cada mutante cambia una línea de `reglas_rapidas.py` y corre los
grupos rápidos de `sinteticos.py` contra `orilla_estricta`; un mutante que no da ninguna diferencia no está cubierto.

Uso, desde backend/:
    uv run python ../research/prototipos/r34-orilla-rapida/verificacion/mutantes.py [--mutantes M1 M2 ...]
    uv run python ../research/prototipos/r34-orilla-rapida/verificacion/mutantes.py --pytest --mutantes M8-radio-menos-1e-6

No toca `reglas_rapidas.py`: compila una copia cambiada en memoria (con el mismo `__file__`, para que encuentre R17,
R29, R30 y R31) y la pone en `sys.modules` antes de importar `sinteticos`. Escribe resultados/mutantes.jsonl.
"""
import argparse
import importlib
import json
import sys
import types
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ORIGEN = AQUI.parent / "reglas_rapidas.py"
sys.path[:0] = [str(AQUI), str(AQUI.parent)]

MUTANTES = {
    "M0-control": ("NUBE_VISIBLE_MIN = 0.23", "NUBE_VISIBLE_MIN = 0.23"),  # sin cambio: no debe dar diferencias
    "M1-rejilla-corta": ("alcance = math.ceil(radio_m / scale_m) + 1", "alcance = math.ceil(radio_m / scale_m) - 1"),
    "M2-bloque-sin-holgura": ("estado[ids[(dc + rb + 1) * scale_m <= radio_m]] = 1",
                              "estado[ids[(dc + rb - 3) * scale_m <= radio_m]] = 1"),
    "M3-masas-a-4": ("lab = ndi.label(caja, _OCHO)[0][y - y0, x - x0]", "lab = ndi.label(caja)[0][y - y0, x - x0]"),
    "M4-borde-a-2": ("dentro = m[p - 1] & m[p + 1] & m[p - ancho] & m[p + ancho]", "dentro = m[p - 1] & m[p + 1]"),
    "M5-radio-estricto": ("cerca[sel] = np.sqrt(d2.astype(float)) * scale_m <= radio_m",
                          "cerca[sel] = np.sqrt(d2.astype(float)) * scale_m < radio_m"),
    "M6-prefiltro-nube": ("NUBE_VISIBLE_MIN = 0.23", "NUBE_VISIBLE_MIN = 0.25"),
    "M7-franja-estricta": ("if d2 <= r * r:", "if d2 < r * r:"),
    "M8-radio-menos-1e-6": ("    if origen.size == 0 or puntos.size == 0:\n        return np.zeros(puntos.size, bool)",
                            "    radio_m = radio_m - 1e-6\n    if origen.size == 0 or puntos.size == 0:\n"
                            "        return np.zeros(puntos.size, bool)"),
    "M9-bloque-ninguno-sin-holgura": ("estado[ids[(dc - rb - 1) * scale_m > radio_m]] = 2",
                                      "estado[ids[(dc - rb + 3) * scale_m > radio_m]] = 2"),
}
GRUPOS = ("borde", "nube_umbral", "fuego_umbral", "agua_cercana", "masa_umbral", "escalas_raras", "valores_umbral",
          "aleatorias", "nube_anillo", "diminutas")


def cargar_mutante(viejo, nuevo):
    src = ORIGEN.read_text()
    assert src.count(viejo) == 1, viejo
    mod = types.ModuleType("reglas_rapidas")
    mod.__file__ = str(ORIGEN)
    exec(compile(src.replace(viejo, nuevo), str(ORIGEN), "exec"), mod.__dict__)
    sys.modules["reglas_rapidas"] = mod
    return mod


def con_pytest(nombre):
    """Las 83 pruebas de R34 (test_reglas_rapidas.py) contra un mutante: ¿cuántas fallan?"""
    import pytest
    cargar_mutante(*MUTANTES[nombre])

    class Cuenta:
        fallos = pasan = 0

        def pytest_runtest_logreport(self, report):
            if report.when == "call":
                Cuenta.fallos += report.failed
                Cuenta.pasan += report.passed

    pytest.main(["-q", "-p", "no:cacheprovider", str(AQUI.parent / "test_reglas_rapidas.py")], plugins=[Cuenta()])
    fila = dict(mutante=nombre, pytest_fallan=Cuenta.fallos, pytest_pasan=Cuenta.pasan)
    with (AQUI / "resultados" / "mutantes-pytest.jsonl").open("a") as fh:
        fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
    print(json.dumps(fila, ensure_ascii=False), flush=True)


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--mutantes", nargs="*", default=list(MUTANTES))
    a.add_argument("--pytest", action="store_true", help="un solo mutante contra las pruebas de R34, no contra sinteticos")
    a = a.parse_args()
    if a.pytest:
        return con_pytest(a.mutantes[0])
    import numpy as np
    salida = AQUI / "resultados" / "mutantes.jsonl"
    for nombre in a.mutantes:
        cargar_mutante(*MUTANTES[nombre])
        sys.modules.pop("sinteticos", None)
        T = importlib.import_module("sinteticos")
        rng = np.random.default_rng(34)
        por_grupo = {}
        errores = {}
        for g in GRUPOS:
            n = malos = 0
            try:
                for fila in T.GRUPOS[g](rng):
                    n += 1
                    malos += any(v != 0 for v in fila["distintos"].values()) or fila.get("esperado_ok") is False
            except Exception as e:  # un mutante que revienta también queda detectado
                errores[g] = f"{type(e).__name__}: {e}"
                malos += 1
            por_grupo[g] = [malos, n]
        fila = dict(mutante=nombre, detectado=any(m for m, _ in por_grupo.values()), escenas_con_diferencias=por_grupo,
                    errores=errores)
        with salida.open("a") as fh:
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
        print(json.dumps(fila, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
