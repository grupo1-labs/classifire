"""El prototipo de lo que cambiaría en `registration/` para situar zonas que no conocemos (camino A).

Tres piezas, cada una medible por separado en `medir.py`:

1. `ordenar_por_fecha`: las zonas de la biblioteca, de la más probable a la menos, según la fecha de la
   imagen (la del nombre del archivo de Copernicus Browser o la del formulario).
2. `BibliotecaPerezosa`: una secuencia de escenas de referencia que carga cada `.npz` la primera vez que el
   registro la pide, y apunta cuánto tarda. Así se cargan solo las candidatas que se prueban.
3. `criba`: una pasada ligera contra todas las zonas (pocos rasgos SIFT por zona, ya preparados) que las
   ordena por inliers; el registro completo, el de siempre, solo se hace en las mejores.

El registro en sí no cambia: `wildfire.registration.register` con su regla de aceptación (≥ 25 inliers y una
afín plausible), que es la puerta contra las zonas equivocadas.
"""

import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np
import numpy.typing as npt

# Sin margen: con 3 días (la fecha de EFFIS es la de detección), los incendios que empezaron hasta 3 días después
# de la imagen subían a los primeros puestos; en julio son muchos, y La Mierla quedaba la 11.ª (§3 del entregable).
MARGEN_DIAS = 0


@dataclass(frozen=True)
class Zona:
    """Una zona de la biblioteca: su nombre (el de la escena de referencia), sus incendios y su `.npz`."""

    nombre: str
    fechas_incendio: tuple[date, ...]
    archivo: Path


def ordenar_por_fecha(zonas: Sequence[Zona], fecha: date | None, margen: int = MARGEN_DIAS) -> list[Zona]:
    """Primero las zonas con un incendio que empezó el día de la imagen o antes (o hasta `margen` días
    después), del más reciente al más antiguo; después, las demás, de la más cercana en el tiempo a la más
    lejana. Sin fecha, el orden de la lista. El orden es estable: en un empate manda el de la lista.
    """
    if fecha is None:
        return list(zonas)

    def clave(z: Zona) -> tuple[int, int]:
        antes = [(fecha - f).days for f in z.fechas_incendio if (f - fecha).days <= margen]
        if antes:
            return (0, max(min(antes), 0))
        return (1, min((f - fecha).days for f in z.fechas_incendio))

    return sorted(zonas, key=clave)


@dataclass
class BibliotecaPerezosa(Sequence):
    """Las escenas de referencia de unas zonas, en su orden, cargadas al pedirlas por primera vez."""

    zonas: Sequence[Zona]
    segundos_carga: dict[str, float] = field(default_factory=dict)
    _cargadas: dict[int, object] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.zonas)

    def __getitem__(self, i):  # type: ignore[override]
        if isinstance(i, slice):
            return [self[j] for j in range(*i.indices(len(self)))]
        if i not in self._cargadas:
            from wildfire.registration.library import _load

            inicio = time.perf_counter()
            self._cargadas[i] = _load(self.zonas[i].nombre, self.zonas[i].archivo)
            self.segundos_carga[self.zonas[i].nombre] = time.perf_counter() - inicio
        return self._cargadas[i]

    def __iter__(self) -> Iterator:
        return (self[i] for i in range(len(self)))


# --- La criba --------------------------------------------------------------------------------------------

CRIBA_RASGOS_REFERENCIA = 3000
CRIBA_RASGOS_CONSULTA = 1500


@dataclass(frozen=True)
class RasgosCriba:
    """Los pocos rasgos SIFT de cada zona para la criba, todos en memoria (unos MB en total)."""

    nombres: tuple[str, ...]
    puntos: tuple[npt.NDArray[np.float32], ...]
    descriptores: tuple[npt.NDArray[np.float32], ...]


def preparar_criba(nombres: Sequence[str], grises: Sequence[npt.NDArray[np.uint8]]) -> RasgosCriba:
    """Los rasgos de la criba de cada zona, sacados del gris SWIR ya preparado (una vez, al preparar)."""
    from wildfire.registration.method import extract

    rasgos = [extract(g, CRIBA_RASGOS_REFERENCIA) for g in grises]
    return RasgosCriba(tuple(nombres), tuple(r.points for r in rasgos), tuple(r.descriptors for r in rasgos))


def criba(swir: npt.NDArray[np.uint8], rasgos: RasgosCriba) -> list[tuple[str, int]]:
    """Cada zona con los inliers de una pasada gruesa ligera, de más a menos."""
    from wildfire.registration.method import Features, Query, extract, gray, reduce

    pequena, factores = reduce(gray(swir), 1600)
    consulta = Query(pequena, factores, extract(pequena, CRIBA_RASGOS_CONSULTA))
    from wildfire.registration.method import coarse

    salida = []
    for nombre, puntos, descriptores in zip(rasgos.nombres, rasgos.puntos, rasgos.descriptores):
        salida.append((nombre, coarse(consulta, Features(puntos, descriptores)).inliers))
    return sorted(salida, key=lambda par: -par[1])
