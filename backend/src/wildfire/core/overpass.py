"""La hora de paso de Sentinel-2 por una zona: la de la imagen cuando se sabe la fecha y no la hora.

- La órbita es heliosíncrona: cruza el ecuador hacia el sur a las 10:30 de hora solar media local. Más al
  norte pasa antes de llegar al ecuador, pero al este de ese cruce, porque la órbita es retrógrada: la hora
  solar del punto es la del cruce más ese desplazamiento (la Tierra gira lo mismo que el tiempo que se
  adelanta). En Madrid sale hacia las 11:00 de hora solar, que en UTC son 15 min más por su longitud (3,7° O).
- Cada día pasa una órbita distinta: en Madrid, unas a las 11:10 y otras a las 11:20 UTC (las escenas de
  `data/external/sentinel2/`). Por eso la hora se redondea al cuarto de hora y siempre se marca como
  aproximada.
- Es cálculo puro: no lee nada.
"""

import math
from datetime import time

from wildfire.core.models import AcquisitionDate, AcquisitionTime, Position

# La órbita de Sentinel-2: la hora solar media local del nodo descendente y la inclinación.
DESCENDING_NODE_H = 10.5
INCLINATION_DEG = 98.62
ROUNDING_MIN = 15
# Sin georreferencia no se sabe la zona: se toma Madrid, la del incendio de la hipótesis.
MADRID: Position = (-3.70, 40.42)


def overpass_utc(lon: float, lat: float) -> time:
    """La hora UTC a la que pasa Sentinel-2 por (lon, lat), redondeada al cuarto de hora."""
    i = math.radians(INCLINATION_DEG)
    # Lo que recorre la órbita desde el punto hasta el ecuador (el argumento de latitud) y lo que se desplaza
    # hacia el este mientras tanto.
    u = math.asin(max(-1.0, min(1.0, math.sin(math.radians(lat)) / math.sin(i))))
    shift_deg = math.degrees(math.atan(abs(math.cos(i)) * math.tan(u)))
    utc_min = (DESCENDING_NODE_H + (shift_deg - lon) / 15) * 60
    rounded = round(utc_min / ROUNDING_MIN) * ROUNDING_MIN % (24 * 60)
    return time(rounded // 60, rounded % 60)


def with_overpass_time(
    acquisition: AcquisitionDate | None, center: Position | None
) -> AcquisitionDate | None:
    """La fecha con su hora: la que ya trae (de los metadatos o declarada) o, si no, la de paso por el centro
    de la imagen (lon, lat), aproximada; sin georreferencia, la de Madrid. Sin fecha, ninguna: no se
    inventa."""
    if acquisition is None or acquisition.time is not None:
        return acquisition
    lon, lat = center or MADRID
    return acquisition.model_copy(
        update={"time": AcquisitionTime(utc=overpass_utc(lon, lat), source="approximate")}
    )
