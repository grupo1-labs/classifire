#!/usr/bin/env bash
# Examen final: el coste en el PORTÁTIL (Ávila-Madrid, 9930 × 6141), con el candado de los procesos pesados.
# Uso, desde la raíz del repo:  bash research/prototipos/r32-agua-externa/examen/tiempo_portatil.sh [cli|candidatas|todo]
#  - cli: el análisis entero de la app por la CLI (`wildfire analyze`, sin escala y sin externos), 3 pasadas;
#  - candidatas: lo que añade cada candidata de R33 a la cadena (final.py tiempo; SAM 2 con la máscara del minipc).
# Necesita data/external/r32-agua/examen/final/madrid-avila/sam2.npz (copiado del minipc).
set -u
REPO=$(cd "$(dirname "$0")/../../../.." && pwd)
CANDADO=$REPO/data/external/apoyo/locks/pesado.lock
OUT=$REPO/data/external/r32-agua/examen/final
LOG=$OUT/logs; mkdir -p "$LOG"
QUE=${1:-todo}
cd "$REPO/backend"
if [ "$QUE" = cli ] || [ "$QUE" = todo ]; then
  flock -x -w 3600 "$CANDADO" timeout 300 bash -c "
    echo \"cli \$(date +%T) \$(uptime)\"
    for r in 1 2 3; do uv run wildfire analyze $REPO/data/reto/madrid-avila/*True_color.jpg $REPO/data/reto/madrid-avila/*SWIR.jpg -o $OUT/analisis-portatil/r\$r; done
    echo \"fin \$(date +%T) \$(uptime)\"" >> "$LOG/cli-portatil.log" 2>&1
fi
if [ "$QUE" = candidatas ] || [ "$QUE" = todo ]; then
  flock -x -w 3600 "$CANDADO" timeout 600 uv run --with scikit-learn==1.9.1 python \
    ../research/prototipos/r32-agua-externa/examen/final.py tiempo madrid-avila sin \
    --solo sam2-agua-oscura --solo sam2-agua-oscura-quitar60 --solo sam2-agua --solo clasif_vaso_estricto \
    --solo clasif_trozo_estricto >> "$LOG/tiempo-portatil.log" 2>&1
fi
