"""Cronómetro por etapas del análisis (ADR 0007)."""

import time
from collections.abc import Generator
from contextlib import contextmanager


class Stopwatch:
    """Acumula los segundos de cada etapa con nombre."""

    def __init__(self) -> None:
        self.seconds: dict[str, float] = {}
        self._start = time.perf_counter()

    @contextmanager
    def stage(self, name: str) -> Generator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            self.seconds[name] = self.seconds.get(name, 0.0) + time.perf_counter() - start

    def elapsed(self) -> float:
        """Segundos desde que se creó el cronómetro."""
        return time.perf_counter() - self._start
