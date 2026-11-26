"""R29: las variantes con la firma de las reglas enchufables de R25 (`funcion(scene, detections)` → máscara del área
quemada), para medirlas en Madrid con `r25-madrid/bateria.py --regla <este archivo>:<funcion>`.

Lo de R17 se carga con otros nombres: su `comun` y su `medir` chocan con los de R25. `identidad` es la cadena de R17
sin ganchos: tiene que dar cero cambios, o la copia de la cadena no es fiel en esas escenas."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
P = AQUI.parent


def _cargar(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


_cadena = _cargar("r17_comun", P / "r17-orillas" / "comun.py").cadena
sys.path[:0] = [str(AQUI), str(P / "r17-orillas"), str(P / "r18-trozos-sueltos")]
import reglas as r17  # noqa: E402
import reglas_v2 as v2  # noqa: E402


def _nivel(m, ba):
    return np.where(m, np.where(ba.level > 0, ba.level, 2), 0).astype(ba.level.dtype)


def _ganchos_r17():
    """Los de `medir.ganchos_orilla_de_agua` de R17, sin importar su `medir`."""
    memo = {}

    def o(b):
        if "o" not in memo:
            memo["o"] = r17.orilla_de_agua(b["B04"], b["B8A"], b["B12"], b["domain"], b["fire"], b["scale_m"])
        return memo["o"]

    return dict(quitar_pixel=lambda b, q: o(b).quitar,
                quitar_trozo=lambda c, b: r17.trozos_de_orilla(c.label, c.sizes, o(b).franja_trozo.ravel()[c.pixels],
                                                               c.on_fire),
                no_cerrar=lambda b: o(b).no_cerrar)


def identidad(scene, dets):
    return _cadena(scene, dets["active_fire"].mask)


def r17_original(scene, dets):
    return _cadena(scene, dets["active_fire"].mask, **_ganchos_r17())


def orilla_v2(scene, dets):
    return _cadena(scene, dets["active_fire"].mask, **v2.ganchos_orilla_v2())


def r18_original(scene, dets):
    ba = dets["burned_area"]
    return v2.r18.quitar_sueltos(ba.mask, ba.level, dets["active_fire"].mask, scene.filter_scale_m).mask


def sueltos_pequenos(scene, dets):
    ba = dets["burned_area"]
    return v2.sueltos_pequenos(ba.mask, ba.level, dets["active_fire"].mask, scene.filter_scale_m).mask


def v2_y_pequenos(scene, dets):
    ba, m = dets["burned_area"], orilla_v2(scene, dets)
    return v2.sueltos_pequenos(m, _nivel(m, ba), dets["active_fire"].mask, scene.filter_scale_m).mask


# ------------------------------------------------------------------ las reglas que recomienda R24 (R22 → R19 → R23)
# Con el banco de R24 tal cual (sus copias de las reglas), para medirlas también en Madrid, que R24 no tenía.
_banco = _cargar("banco_r24", P / "r24-validacion" / "banco.py")


def _secuencia(scene, dets, nombres, base=None):
    c, _ = _banco.analizar(scene, dets)
    e = c.base if base is None else base
    for n in nombres:
        e = _banco.REGLAS[n](c, e)
    return e.mask


def r22_carbon(scene, dets):
    return _secuencia(scene, dets, ["R22"])


def r19_viejos(scene, dets):
    return _secuencia(scene, dets, ["R19"])


def r23_borde(scene, dets):
    return _secuencia(scene, dets, ["R23"])


def r24_recomendada(scene, dets):
    return _secuencia(scene, dets, ["R22", "R19", "R23"])


def v2_y_r24(scene, dets):
    """`orilla_v2` en la cadena y, sobre su salida, R22 → R19 → R23."""
    ba, m = dets["burned_area"], orilla_v2(scene, dets)
    return _secuencia(scene, dets, ["R22", "R19", "R23"], _banco.Estado(m, _nivel(m, ba)))


def orilla_v2_nubes(scene, dets):
    """`orilla_v2` con la guarda de nubes: si la escena tiene nubes, la cadena se queda como está."""
    if v2.hay_nubes(scene.bands, scene.valid):
        return dets["burned_area"].mask
    return orilla_v2(scene, dets)
