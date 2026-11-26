"""Perfil del resultado básico: cProfile + RSS pico por etapa (muestreo de /proc/self/statm cada 5 ms).

Uso: uv run python perfil.py <tc> <swir> <out> [--no-profile]
"""

import cProfile
import os
import pstats
import resource
import sys
import threading
import time
from contextlib import contextmanager

from wildfire.core import timing

PAGE = os.sysconf("SC_PAGE_SIZE")
current_stage = ["(arranque)"]
peaks: dict[str, int] = {}
samples: list[tuple[float, int, str]] = []
stop = threading.Event()


def rss() -> int:
    with open("/proc/self/statm") as f:
        return int(f.read().split()[1]) * PAGE


def sampler() -> None:
    t0 = time.perf_counter()
    while not stop.is_set():
        r = rss()
        s = current_stage[0]
        peaks[s] = max(peaks.get(s, 0), r)
        samples.append((time.perf_counter() - t0, r, s))
        time.sleep(0.005)


orig_stage = timing.Stopwatch.stage


@contextmanager
def stage(self, name):  # noqa: ANN001
    prev = current_stage[0]
    current_stage[0] = name
    try:
        with orig_stage(self, name):
            yield
    finally:
        current_stage[0] = prev


timing.Stopwatch.stage = stage  # type: ignore[method-assign]

from wildfire import cli  # noqa: E402

tc, sw, out = sys.argv[1:4]
profile = "--no-profile" not in sys.argv
th = threading.Thread(target=sampler, daemon=True)
th.start()
argv = ["analyze", tc, sw, "--date", "2026-07-26", "-o", out]
t0 = time.perf_counter()
if profile:
    pr = cProfile.Profile()
    pr.enable()
    cli.main(argv)
    pr.disable()
else:
    cli.main(argv)
wall = time.perf_counter() - t0
stop.set()
th.join()
print(f"wall en main(): {wall:.2f} s")
print(f"ru_maxrss: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MiB")
for s, p in peaks.items():
    print(f"  RSS pico en {s}: {p / 2**20:.0f} MiB")
if profile:
    name = os.path.join(os.path.dirname(out.rstrip("/")), "analyze.prof")
    pr.dump_stats(name)
    print("perfil en", name)
import csv  # noqa: E402

with open(os.path.join(os.path.dirname(out.rstrip("/")), "rss.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["t_s", "rss_mib", "stage"])
    for t, r, s in samples:
        w.writerow([f"{t:.3f}", f"{r / 2**20:.1f}", s])
