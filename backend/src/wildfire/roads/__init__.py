"""Las carreteras afectadas por el incendio: las de una zona de OpenStreetMap y lo que les hace el
incendio.

- `zone`: las carreteras de una zona, las que baja `scripts/descargar_carreteras.py`, con sus vías juntas por
  su `ref` o su `name`.
- `affected`: de cada carretera, si la corta el perímetro del incendio y dónde, cuánto recorre dentro del área
  quemada y si pasa junto al fuego activo, medido en la UTM local.
"""

from wildfire.roads.affected import NEAR_ACTIVE_FIRE_M, AffectedRoad, RoadState, affected_roads
from wildfire.roads.zone import (
    CLASSES,
    MARGIN_M,
    ROADS_DIR,
    Road,
    RoadZone,
    Way,
    class_rank,
    find_zone,
    load_zone,
    with_margin,
)

__all__ = [
    "CLASSES",
    "MARGIN_M",
    "NEAR_ACTIVE_FIRE_M",
    "ROADS_DIR",
    "AffectedRoad",
    "Road",
    "RoadState",
    "RoadZone",
    "Way",
    "affected_roads",
    "class_rank",
    "find_zone",
    "load_zone",
    "with_margin",
]
