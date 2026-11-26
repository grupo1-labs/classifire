"""La fecha y la hora de adquisición que traen los metadatos de un GeoTIFF o de las bandas.

- Se buscan en las etiquetas de `DATE_TAGS`, nunca en la fecha de creación del archivo (`TIFFTAG_DATETIME`),
  que no dice cuándo se tomó la imagen. Gana la primera que trae la hora; si ninguna, la primera con fecha.
- La hora va en UTC: la de otra zona se pasa a UTC, y la que no dice su zona se toma como UTC, como en los
  metadatos de Sentinel-2. Con solo la fecha, la hora queda por saber; también con la medianoche en punto,
  que es como la escribe quien solo sabe la fecha.
"""

import datetime
import re
from collections.abc import Iterable, Mapping

from wildfire.core.models import AcquisitionDate, AcquisitionTime

DATE_TAGS = ("ACQUISITION_DATE", "ACQUISITION_DATETIME", "SENSING_TIME", "DATATAKE_SENSING_START", "datetime")
# La hora del comienzo de la toma (el datatake), minutos antes de que pase por la escena: solo vale su fecha.
DATE_ONLY_TAGS = frozenset({"DATATAKE_SENSING_START"})
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def acquisition_date(tags: Mapping[str, str]) -> AcquisitionDate | None:
    """La fecha de adquisición de las etiquetas de un archivo, con su hora si la traen; o None."""
    return first_known(_parse(tags.get(key, ""), key in DATE_ONLY_TAGS) for key in DATE_TAGS)


def first_known(dates: Iterable[AcquisitionDate | None]) -> AcquisitionDate | None:
    """La primera que trae la hora o, si ninguna, la primera con fecha; o None."""
    found = [date for date in dates if date is not None]
    return next((d for d in found if d.time is not None), found[0] if found else None)


def _parse(text: str, date_only: bool) -> AcquisitionDate | None:
    text = text.strip()
    if not DATE.match(text):
        return None
    if not date_only and DATE.fullmatch(text) is None:
        try:
            moment = datetime.datetime.fromisoformat(text)
        except ValueError:  # se queda con la fecha
            pass
        else:
            if moment.time() != datetime.time(0):
                if moment.tzinfo is not None:
                    moment = moment.astimezone(datetime.UTC)
                hour = AcquisitionTime(utc=moment.time().replace(microsecond=0), source="file")
                return AcquisitionDate(value=moment.date(), source="file", time=hour)
    try:
        return AcquisitionDate(value=datetime.date.fromisoformat(text[:10]), source="file")
    except ValueError:  # p. ej., 2026-02-30
        return None
