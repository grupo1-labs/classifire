#!/bin/sh
# Genera los casos de formato (scripts/generar_casos.py) de cada escena de R16, dos a la vez.
# Uso, desde la raíz del repo: sh research/prototipos/r16-generalizacion/generar_todos.sh
OUT=data/external/r16-generalizacion
# Sierra Oeste (en muestra): sus escenas de siempre, con los casos en la carpeta de R16
S=data/external/sentinel2/sierra-oeste-2026
mkdir -p $OUT/escenas-so && for e in 2026-07-16_S2A 2026-07-24_S2C 2026-07-26_S2B; do
  [ -e $OUT/escenas-so/sierra-oeste/$e ] || { mkdir -p $OUT/escenas-so/sierra-oeste && ln -s "$(pwd)/$S/$e" $OUT/escenas-so/sierra-oeste/$e; }
done
{ ls -d $OUT/escenas/*/* | grep -v huelva-2026/2026-06-09_S2A; ls -d $OUT/escenas-so/*/*; } | xargs -P 2 -I{} sh -c '
  d={}; id=$(basename $(dirname $d)); f=$(basename $d)
  [ -f '$OUT'/casos/$id/$f/png-lineal/caso.json ] || uv run -q scripts/generar_casos.py $d '$OUT'/casos/$id/$f > /dev/null 2>&1
  echo "$id/$f"'
