#!/usr/bin/env bash
# Baja las escenas elegidas por elegir.py (eleccion.json, copiada aquí para repetir las mismas) a data/external/r22-trampas/escenas/<sitio>/<fecha>_<sat>/
# y genera sus casos en data/external/r22-trampas/casos/<sitio>/<caso>/. Desde la raíz del repo.
# Con un argumento (p. ej. julio), lee eleccion-<arg>.json y escribe en escenas-<arg>/ y casos-<arg>/.
set -euo pipefail
D=data/external/r22-trampas
X=${1:+-$1}
python3 - research/prototipos/r22-trampas/eleccion$X.json <<'PY' | while read -r sitio fecha o s e n; do
import json, sys
for k, v in json.load(open(sys.argv[1])).items():
    print(k, v["fecha"], *v["bbox"])
PY
  if ! ls "$D/escenas$X/$sitio"/*/bandas.tif >/dev/null 2>&1; then
    uv run -q scripts/descargar_escenas.py "$D/escenas$X/$sitio" "$fecha" --bbox "$o" "$s" "$e" "$n" < /dev/null
  fi
  escena=$(ls -d "$D/escenas$X/$sitio"/*/ | head -1)
  [ -d "$D/casos$X/$sitio/png-lineal" ] || uv run -q scripts/generar_casos.py "$escena" "$D/casos$X/$sitio" < /dev/null
done
