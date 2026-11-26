#!/bin/bash
# Sonda del paso sin carbón: los tres pares oficiales, con el paso y sin él, situados por el registro y sin escala.
OUT="${OUT:-/tmp/paso-sin-carbon}"; mkdir -p "$OUT"
cd "$(git rev-parse --show-toplevel)/backend"
declare -A EMS=([madrid-avila]=ems-emsr900 [niebla-huelva]=ems-emsr913 [la-mierla-guadalajara]=ems-emsr898)
for pair in madrid-avila niebla-huelva la-mierla-guadalajara; do
  P=../data/reto/$pair
  [ -f $OUT/$pair-on/analysis.json ] || timeout 900 uv run wildfire analyze $P/*True_color.jpg $P/*SWIR.jpg --external reference_library -o $OUT/$pair-on > $OUT/$pair-on.log 2>&1
  [ -f $OUT/$pair-off/analysis.json ] || timeout 900 uv run python ../research/prototipos/paso-sin-carbon/sin_paso.py analyze $P/*True_color.jpg $P/*SWIR.jpg --external reference_library -o $OUT/$pair-off > $OUT/$pair-off.log 2>&1
  for mode in registro sin-escala; do
    PYTHONPATH=. timeout 900 uv run python ../research/prototipos/paso-sin-carbon/medir.py $P $OUT/$pair-on/analysis.json ../data/external/${EMS[$pair]} $mode > $OUT/$pair-$mode.json 2> $OUT/$pair-$mode.err
  done
done
echo hecho > $OUT/todo.done
