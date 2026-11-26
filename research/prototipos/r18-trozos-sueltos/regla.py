"""R18: los trozos sueltos «posibles» del área quemada. Funciones puras, sin archivos ni EMS.

- `trozos`: la tabla por trozo (8-vecindad) de una detección de área quemada: tamaño, cuántos píxeles
  «probables», si toca el fuego activo y a qué distancia quedan el fuego, el trozo mayor y el trozo
  «probable» más cercano.
- `quitar_sueltos`: la regla. Un trozo sale si es todo «posible», no toca el fuego y es pequeño (por debajo
  de `min_ha`) o está lejos (a más de `lejos_m`) de todo trozo con «probable». Devuelve la máscara y el
  nivel nuevos y los píxeles quitados; con `atenuar=True` no quita nada: devuelve los mismos píxeles marcados
  para dibujarlos atenuados.

Los niveles son los de `wildfire.core.detectors.base.LEVEL_CODES`: 2 posible, 3 probable. Las medidas en
metros usan la escala de los filtros (`Scene.filter_scale_m`: la dada o, sin escala, la supuesta).
"""

from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

PROBABLE, POSIBLE = 3, 2
OCHO = np.ones((3, 3), bool)

# La regla recomendada (trozos-sueltos.md §4): todo «posible», sin fuego a 1 px y, además, de menos de 1 ha
# o a más de 1 km de todo trozo con «probable».
MIN_HA = 1.0
LEJOS_M = 1000.0


@dataclass(frozen=True)
class Trozos:
    """Por trozo (índice 0..n-1; `etiquetas` vale índice + 1 y 0 fuera)."""

    etiquetas: np.ndarray  # int32, la imagen de etiquetas
    px: np.ndarray  # píxeles del trozo
    probables: np.ndarray  # píxeles «probables»
    toca_fuego: np.ndarray  # algún píxel a ≤ 1 px (8-vecindad) del fuego activo
    dist_fuego_px: np.ndarray  # distancia mínima al fuego activo (inf sin fuego)
    dist_mayor_px: np.ndarray  # al trozo mayor (0 el propio)
    dist_probable_px: np.ndarray  # al trozo con «probable» más cercano (0 si el propio lo tiene)

    @property
    def n(self) -> int:
        return int(self.px.size)

    @property
    def todo_posible(self) -> np.ndarray:
        return self.probables == 0


def _min_por_trozo(campo: np.ndarray, etiquetas: np.ndarray, n: int) -> np.ndarray:
    if n == 0:
        return np.zeros(0)
    return np.asarray(ndi.minimum(campo, etiquetas, np.arange(1, n + 1)), float)


def _distancia(destino: np.ndarray) -> np.ndarray:
    if not destino.any():
        return np.full(destino.shape, np.inf)
    return ndi.distance_transform_edt(~destino)


def trozos(mask: np.ndarray, level: np.ndarray, fire: np.ndarray) -> Trozos:
    """La tabla por trozo de `mask` (bool), con su `level` (códigos de LEVEL_CODES) y el `fire` (bool)."""
    etiquetas, n = ndi.label(mask, OCHO)
    etiquetas = etiquetas.astype(np.int32)
    px = np.bincount(etiquetas.ravel(), minlength=n + 1)[1:]
    probables = np.bincount(etiquetas[level == PROBABLE], minlength=n + 1)[1:]
    cerca_fuego = ndi.binary_dilation(fire, OCHO)
    toca = np.zeros(n, bool)
    toca[etiquetas[cerca_fuego & mask] - 1] = True
    if n:
        mayor = etiquetas == int(np.argmax(px)) + 1
        con_probable = np.isin(etiquetas, np.flatnonzero(probables > 0) + 1)
    else:
        mayor = con_probable = np.zeros(mask.shape, bool)
    return Trozos(
        etiquetas=etiquetas,
        px=px,
        probables=probables,
        toca_fuego=toca,
        dist_fuego_px=_min_por_trozo(_distancia(fire), etiquetas, n),
        dist_mayor_px=_min_por_trozo(_distancia(mayor), etiquetas, n),
        dist_probable_px=_min_por_trozo(_distancia(con_probable), etiquetas, n),
    )


def sueltos(t: Trozos, escala_m: float, min_ha: float = MIN_HA, lejos_m: float = LEJOS_M) -> np.ndarray:
    """Por trozo, si es suelto (la regla de `quitar_sueltos`), desde la tabla completa: para el análisis."""
    base = t.todo_posible & ~t.toca_fuego
    pequeno = t.px * escala_m**2 / 1e4 < min_ha
    hay_ancla = bool((t.probables > 0).any())
    lejos = (t.dist_probable_px * escala_m > lejos_m) if hay_ancla else np.zeros(t.n, bool)
    return base & (pequeno | lejos)


@dataclass(frozen=True)
class Resultado:
    mask: np.ndarray  # la máscara después de la regla (igual que la de entrada si se atenúa)
    level: np.ndarray  # el nivel después de la regla (0 en lo quitado)
    quitado: np.ndarray  # los píxeles de los trozos sueltos (quitados o atenuados)
    trozos_antes: int
    trozos_despues: int  # los que se ven con su color: sin contar los atenuados


def _sueltos_rapido(mask, level, fire, escala_m, min_ha, lejos_m):
    """Lo mismo que `sueltos(trozos(...))`, sin la tabla entera: etiquetas, cuentas con bincount y un árbol
    k-d con el borde de los trozos con «probable» (como `_far_from_main_fire` de F1)."""
    etiquetas, n = ndi.label(mask, OCHO)
    if n == 0:
        return etiquetas, np.zeros(0, bool)
    px = np.bincount(etiquetas.ravel(), minlength=n + 1)[1:]
    probables = np.bincount(etiquetas[level == PROBABLE], minlength=n + 1)[1:]
    toca = np.zeros(n + 1, bool)
    toca[etiquetas[ndi.binary_dilation(fire, OCHO) & mask]] = True
    candidatos = (probables == 0) & ~toca[1:]
    pequeno = px * escala_m**2 / 1e4 < min_ha
    fuera = candidatos & pequeno
    resto = candidatos & ~pequeno
    if resto.any() and (probables > 0).any() and np.isfinite(lejos_m):
        con_probable = np.isin(etiquetas, np.flatnonzero(probables > 0) + 1)
        borde = np.argwhere(con_probable & ~ndi.binary_erosion(con_probable, OCHO))
        sel = np.isin(etiquetas, np.flatnonzero(resto) + 1)
        filas, cols = np.nonzero(sel)
        d, _ = cKDTree(borde).query(np.column_stack((filas, cols)), distance_upper_bound=lejos_m / escala_m + 1)
        cerca = np.zeros(n + 1, bool)
        cerca[etiquetas[filas, cols][d * escala_m <= lejos_m]] = True
        fuera |= resto & ~cerca[1:]
    return etiquetas, fuera


def quitar_sueltos(
    mask: np.ndarray,
    level: np.ndarray,
    fire: np.ndarray,
    escala_m: float,
    *,
    min_ha: float = MIN_HA,
    lejos_m: float = LEJOS_M,
    atenuar: bool = False,
) -> Resultado:
    """La regla de R18 sobre una detección de área quemada. No modifica sus entradas.

    Un trozo (8-vecindad) es suelto si es todo «posible», no tiene fuego activo a 1 px y además es pequeño
    (< `min_ha`) o está lejos (> `lejos_m`) de todo trozo con algún píxel «probable». Si ningún trozo tiene
    «probable», la parte de lejos no actúa: no hay ancla. `lejos_m=inf` la apaga."""
    etiquetas, fuera = _sueltos_rapido(mask, level, fire, escala_m, min_ha, lejos_m)
    n = int(fuera.size)
    quitado = np.isin(etiquetas, np.flatnonzero(fuera) + 1) if fuera.any() else np.zeros(mask.shape, bool)
    if atenuar:
        return Resultado(mask.copy(), level.copy(), quitado, n, n - int(fuera.sum()))
    nivel = np.where(quitado, 0, level).astype(level.dtype)
    return Resultado(mask & ~quitado, nivel, quitado, n, n - int(fuera.sum()))
