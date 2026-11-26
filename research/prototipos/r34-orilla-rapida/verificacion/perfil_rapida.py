"""R34, verificación: ¿en qué se va el tiempo de `orilla_estricta_rapida` cuando hay mucha agua o mucha nube?

Uso, desde backend/:
    uv run python ../research/prototipos/r34-orilla-rapida/verificacion/perfil_rapida.py <caso> [--original]

<caso> = mar@20 | mar@60 | mar61@12.346 | nube61@60 | ... (los de `cronometro.py`, también avila@sin o sierra24@20).
Corre la rápida una vez en frío y otra con cProfile, e imprime el tiempo acumulado de sus piezas (agua_rapida,
nubes_rapidas, _masas, _borde, _cerca, _franjas) y de las llamadas de numpy y scipy que más pesan. Con --original,
el perfil de `orilla_estricta`: la parte de las tres transformadas de distancia.
"""
import cProfile
import pstats
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI)]
import cronometro as C  # noqa: E402  carga los casos y pone las reglas en el path


def original(args):
    """El perfil de `orilla_estricta`: cuánto se lleva cada transformada de distancia y lo demás."""
    pr = cProfile.Profile()
    pr.enable()
    C.S.orilla_estricta(*args)
    pr.disable()
    st = pstats.Stats(pr)
    total = sum(v[3] for k, v in st.stats.items() if k[2] == "orilla_estricta")
    print("orilla_estricta con cProfile:", round(total, 3), "s")
    for (f, _, nombre), v in sorted(st.stats.items(), key=lambda kv: -kv[1][3]):
        if nombre in ("distance_transform_edt", "agua_v2", "nubes_estrictas", "nubes", "label", "agua_lejos_de_nubes_estrictas"):
            print(f"  {nombre:30s} llamadas {v[1]:3d}  acumulado {v[3]:7.3f} s  ({v[3] / total:.0%})")


def main():
    caso = sys.argv[1]
    args = C.cargar(caso)[2]
    if "--original" in sys.argv:
        return original(args)
    t0 = time.perf_counter()
    C.R.orilla_estricta_rapida(*args)
    print(caso, "rápida en frío:", round(time.perf_counter() - t0, 3), "s")
    pr = cProfile.Profile()
    pr.enable()
    C.R.orilla_estricta_rapida(*args)
    pr.disable()
    st = pstats.Stats(pr)
    total = sum(v[3] for k, v in st.stats.items() if k[2] == "orilla_estricta_rapida")
    print("con cProfile:", round(total, 3), "s")
    piezas = ("agua_rapida", "nubes_rapidas", "_masas", "_borde", "_cerca", "_franjas", "lejos")
    for (f, _, nombre), v in sorted(st.stats.items(), key=lambda kv: -kv[1][3]):
        if nombre in piezas and f.endswith("reglas_rapidas.py"):
            print(f"  {nombre:16s} llamadas {v[1]:3d}  acumulado {v[3]:7.3f} s")
    print("lo que más pesa por dentro (tiempo propio):")
    for (f, _, nombre), v in sorted(st.stats.items(), key=lambda kv: -kv[1][2])[:12]:
        print(f"  {v[2]:7.3f} s  {Path(f).name}:{nombre}")


if __name__ == "__main__":
    main()
