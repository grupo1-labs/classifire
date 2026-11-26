"""La propagación potencial (riesgo de expansión, R04): el modelo y su función desde el fuego activo.

- `modelo`: el modelo de R04 tal cual (Rothermel, la elipse de Anderson y el tiempo mínimo de llegada).
- `zone`: los datos de una zona, los que baja `scripts/descargar_propagacion.py`.
- `simulation`: la propagación desde el fuego activo de una imagen, con la k de R04 y su sensibilidad.
"""

from wildfire.spread import modelo
from wildfire.spread.simulation import (
    K_SENSITIVITY,
    Isochrone,
    K,
    PotentialSpread,
    Spread,
    potential_spread,
    simulate,
)
from wildfire.spread.zone import HOURS, ZONES_DIR, Weather, Zone, find_zone, load_zone

__all__ = [
    "HOURS",
    "K_SENSITIVITY",
    "ZONES_DIR",
    "Isochrone",
    "K",
    "PotentialSpread",
    "Spread",
    "Weather",
    "Zone",
    "find_zone",
    "load_zone",
    "modelo",
    "potential_spread",
    "simulate",
]
