#!/bin/sh
# Descarga las escenas (día de EMS y control) y las delineaciones de EMS de los incendios de R16.
# Uso, desde la raíz del repo: sh research/prototipos/r16-generalizacion/descargar_todo.sh
set -e
P=research/prototipos/r16-generalizacion
OUT=data/external/r16-generalizacion
python3 - <<'PY' > /tmp/r16_lista.txt
import sys; sys.path.insert(0, "research/prototipos/r16-generalizacion")
from incendios import INCENDIOS
for f in INCENDIOS:
    print(f["id"], f["fecha"], f["control"], *f["bbox"])
PY
cat /tmp/r16_lista.txt | xargs -P 2 -L 1 sh -c 'uv run -q '$P'/descargar_escenas_utm.py '$OUT'/escenas/$0 $1 $2 --bbox $3 $4 $5 $6 > '$OUT'/logs/$0.log 2>&1 && echo "$0 ok" || echo "$0 FALLA"'
