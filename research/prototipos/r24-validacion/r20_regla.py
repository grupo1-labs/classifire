"""R20: la regla por trozo, como función pura para que R24 la pase por escenas nuevas.

Entra lo que ya sale del análisis (la máscara y el nivel del área quemada, el fuego activo) y la escena (las
bandas de las dos imágenes y los píxeles válidos); sale la máscara sin los trozos que la regla quita.

    from regla import quitar_trozos, REGLA
    limpio, quitados = quitar_trozos(mask, level, fire, bands, valid, scale_m)

Un trozo con fuego activo encima nunca se quita. La regla es una conjunción de condiciones sobre los rasgos
de `rasgos.py`; `REGLA` es la recomendada y `REGLAS` guarda las demás medidas en el entregable.
"""

from dataclasses import dataclass

import numpy as np
from r20_rasgos import _quantile, label, rasgos


@dataclass(frozen=True)
class Condicion:
    rasgo: str
    op: str  # "<", "<=", ">" o ">="
    umbral: float

    def __call__(self, f):
        # En float64: con imágenes de 8 bits el NBR cae a menudo justo en el umbral (p. ej. (21 − 29)/50 =
        # −0,16), y en float32 el umbral se redondea y cambia la decisión de esos trozos.
        x = np.asarray(f[self.rasgo], np.float64)
        return {"<": x < self.umbral, "<=": x <= self.umbral, ">": x > self.umbral, ">=": x >= self.umbral}[self.op]

    def __str__(self):
        return f"{self.rasgo} {self.op} {self.umbral:g}"


@dataclass(frozen=True)
class Regla:
    nombre: str
    condiciones: tuple[Condicion, ...]
    solo_con_fuego: bool = False  # actuar solo si la escena tiene fuego activo sobre lo quemado

    def decide(self, f, hay_fuego=True):
        """Por trozo, si se quita."""
        n = len(f["n_px"]) if f else 0
        if n == 0 or (self.solo_con_fuego and not hay_fuego):
            return np.zeros(n, bool)
        quitar = f["touches_fire"] == 0
        for c in self.condiciones:
            quitar &= c(f)
        return quitar

    def __str__(self):
        extra = " (solo con fuego activo en la escena)" if self.solo_con_fuego else ""
        return " ∧ ".join(map(str, self.condiciones)) + " ∧ sin fuego encima" + extra


C = Condicion
UMBRAL_DEBIL = -0.16  # NBR del percentil 10 del trozo; elegido en muestra (16, 24 y 26 jul), busqueda.py
REGLAS = {
    # La recomendada: trozo débil. Su 10 % más quemado no baja de NBR −0,16: es casi todo «posible» flojo.
    "trozo_debil": Regla("trozo_debil", (C("nbr_p10", ">", UMBRAL_DEBIL),)),
    # Las candidatas medidas en el entregable, que no se recomiendan.
    "debil_y_lejos": Regla("debil_y_lejos", (C("frac_high", "<=", 0), C("nbr_p10", ">", -0.18),
                                             C("dist_main_m", ">", 500))),
    "sin_carbon_frente_al_mayor": Regla("sin_carbon_frente_al_mayor", (C("char_frac", "<=", 0.16),)),
    "posible_lejos": Regla("posible_lejos", (C("frac_high", "<=", 0), C("dist_main_m", ">", 500))),
}
REGLA = REGLAS["trozo_debil"]


def trozo_debil(mask, fire, bands, umbral=UMBRAL_DEBIL):
    """La regla recomendada sin calcular los demás rasgos: por trozo (8-conexo) de `mask`, se quita si su
    percentil 10 de NBR = (B8A − B12)/(B8A + B12) es mayor que `umbral` y no tiene fuego activo encima.
    Devuelve (máscara limpia, máscara de lo quitado). No usa la escala: vale sin ella."""
    lab, n = label(mask)
    if n == 0:
        return mask.copy(), np.zeros_like(mask)
    b8a, b12 = (np.asarray(bands[k], np.float32) for k in ("B8A", "B12"))
    s = b8a + b12
    nbr = np.divide(b8a - b12, s, out=np.zeros_like(s), where=s > 0)
    p10 = _quantile(nbr, lab, n, 0.1)
    on_fire = np.zeros(n + 1, bool)
    on_fire[lab[fire & (lab > 0)]] = True
    quitar = np.concatenate(([False], (p10.astype(np.float64) > umbral) & ~on_fire[1:]))  # float64: Condicion
    quitados = quitar[lab]
    return mask & ~quitados, quitados


def quitar_trozos(mask, level, fire, bands, valid, scale_m, regla=REGLA):
    """(máscara limpia, máscara de lo quitado). No modifica las entradas."""
    lab, n, f = rasgos(mask, level, fire, bands, valid, scale_m)
    if n == 0:
        return mask.copy(), np.zeros_like(mask)
    hay_fuego = bool((fire & mask).any())
    quitar = regla.decide(f, hay_fuego)
    quitados = np.concatenate(([False], quitar))[lab]
    return mask & ~quitados, quitados


__all__ = ["REGLA", "REGLAS", "UMBRAL_DEBIL", "Condicion", "Regla", "label", "quitar_trozos", "trozo_debil"]
