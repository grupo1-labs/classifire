#!/bin/bash
# R32, reglas: el coste de cada candidata con `arnes.py tiempo` en el portátil, una candidata por proceso (sin memo
# compartida), a 9930×6141 y a 3864×2564 sin escala. Uso, desde backend/: bash ../research/prototipos/r32-agua-externa/reglas/tiempos.sh
R=../research/prototipos/r32-agua-externa
for lado in 9930x6141 3864x2564; do
  for c in ${CANDIDATAS:-gsw_quitar s2_quitar vaso_quitar gsw_franja}; do
    echo "## $c $lado"
    uv run python -u $R/arnes/arnes.py tiempo $R/reglas/candidatas.py --solo $c --lado $lado \
      --bateria madrid --caso la-mierla-2026/2026-07-21/cb-por-defecto-jpg 2>&1 | grep -v "^aviso"
  done
done
