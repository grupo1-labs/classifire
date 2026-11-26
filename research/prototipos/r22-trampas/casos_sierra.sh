#!/usr/bin/env bash
# Los casos de las fechas de Sierra Oeste y Tres Cantos (los de data/external/casos/ no traen el de 60 m),
# en data/external/r22-trampas/casos-so/<escena>/. Desde la raíz del repo.
set -euo pipefail
for e in sierra-oeste-2026/2026-07-16_S2A sierra-oeste-2026/2026-07-24_S2C sierra-oeste-2026/2026-07-26_S2A sierra-oeste-2026/2026-07-29_S2B sierra-oeste-2026/2026-08-02_S2A sierra-oeste-2026/2026-08-08_S2B \
         tres-cantos-2025/2025-08-13_S2B tres-cantos-2025/2025-08-15_S2C; do
  d=data/external/r22-trampas/casos-so/$(echo "$e" | tr / _)
  [ -d "$d/cb-por-defecto-60m" ] || uv run -q scripts/generar_casos.py "data/external/sentinel2/$e" "$d" < /dev/null
done
