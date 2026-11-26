#!/bin/bash
# R33 reglas: mide las dos candidatas «oscura» (añadidas a las 14:08) en las baterías, una tras otra, en un proceso.
# Uso (MINIPC): nohup bash ~/indra-challenge/research/prototipos/r33-vision-agua/reglas/oscura.sh > ~/indra-challenge/data/external/r33-vision/logs/reglas-oscura.log 2>&1 &
cd ~/indra-challenge/backend || exit 1
V=../data/external/r33-vision/venv/bin/python
R=../research/prototipos/r33-vision-agua/reglas
for b in nubladas r16 sierra oficial madrid; do
  echo "== $b $(date +%H:%M:%S)"
  $V ../research/prototipos/r32-agua-externa/arnes/arnes.py medir $b $R/candidatas.py $R/resultados/$b-oscura.jsonl \
     --procesos 1 --solo sam2-agua-oscura --solo sam2-agua-oscura-quitar60 2>&1 | grep -v "^\[transformers\]\|Loading weights"
done
echo "== fin $(date +%H:%M:%S)"
