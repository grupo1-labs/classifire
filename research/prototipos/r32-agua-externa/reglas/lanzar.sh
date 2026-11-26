#!/bin/bash
# R32, reglas: lanza las medidas del jueves en el minipc (desde cualquier sitio). Registros en data/external/r32-agua/reglas/logs/.
# Uso: bash research/prototipos/r32-agua-externa/reglas/lanzar.sh g1|g2|g3|g4|g5|g6
export PATH=$HOME/.local/bin:$PATH
cd ~/indra-challenge/backend || exit 1
R=../research/prototipos/r32-agua-externa/reglas
L=../data/external/r32-agua/reglas/logs
mkdir -p $L $R/resultados
case "$1" in
  g1)  # la puerta con desplazamientos (cota + cadena en los 2 peores) de las tres «quitar» con más papeletas
    for b in oficial nubladas r16 madrid r22; do
      uv run python -u $R/medir.py $b $R/resultados/$b-quitar.jsonl --procesos 3 --desplazar-peor 2 \
        --solo gsw_quitar --solo s2_quitar --solo vaso_quitar > $L/$b-quitar.log 2>&1
    done ;;
  g2)  # el beneficio en sierra (diseño) de las diez, y la puerta sin desplazar de las otras siete en lo oficial
    uv run python -u $R/medir.py sierra $R/resultados/sierra-todas.jsonl --procesos 1 --sin-desplazar > $L/sierra-todas.log 2>&1
    uv run python -u $R/medir.py oficial $R/resultados/oficial-resto.jsonl --procesos 1 --desplazar-peor 2 \
      --solo osm_quitar --solo mdt_quitar --solo gsw_franja --solo s2_franja --solo vaso_franja > $L/oficial-resto.log 2>&1 ;;
  g3)  # como g1 sin madrid (va en el portátil): espera a que acabe la medida de «oficial» y sigue con las demás
    while pgrep -f "reglas/medir.py oficial" > /dev/null; do sleep 20; done
    uv run python -u $R/medir.py nubladas $R/resultados/nubladas-quitar.jsonl --procesos 1 --desplazar-peor 2 \
      --solo gsw_quitar --solo s2_quitar --solo vaso_quitar > $L/nubladas-quitar.log 2>&1 &
    uv run python -u $R/medir.py r16 $R/resultados/r16-quitar.jsonl --procesos 2 --desplazar-peor 2 \
      --solo gsw_quitar --solo s2_quitar --solo vaso_quitar > $L/r16-quitar.log 2>&1
    wait
    uv run python -u $R/medir.py r22 $R/resultados/r22-quitar.jsonl --procesos 3 \
      --solo gsw_quitar --solo s2_quitar --solo vaso_quitar > $L/r22-quitar.log 2>&1 ;;
  g4)  # osm_quitar en la puerta (nubladas y oficial al quedar libre el hueco de nubladas; r16 al acabar r16) y r22
    ( while pgrep -f "medir.py nubladas" > /dev/null; do sleep 10; done
      uv run python -u $R/medir.py nubladas $R/resultados/nubladas-osm.jsonl --procesos 1 --desplazar-peor 2 \
        --solo osm_quitar > $L/nubladas-osm.log 2>&1
      uv run python -u $R/medir.py oficial $R/resultados/oficial-osm.jsonl --procesos 1 --desplazar-peor 2 \
        --solo osm_quitar > $L/oficial-osm.log 2>&1 ) &
    while pgrep -f "medir.py r16" > /dev/null; do sleep 10; done
    uv run python -u $R/medir.py r16 $R/resultados/r16-osm.jsonl --procesos 2 --desplazar-peor 2 \
      --solo osm_quitar > $L/r16-osm.log 2>&1
    uv run python -u $R/medir.py r22 $R/resultados/r22-quitar.jsonl --procesos 2 \
      --solo gsw_quitar --solo osm_quitar --solo s2_quitar --solo vaso_quitar > $L/r22-quitar.log 2>&1
    wait ;;
  g5)  # al acabar sierra: la pérdida desplazada exacta (8 desplazamientos) de gsw_quitar en sus casos más cercanos al 1 %
    while pgrep -f "medir.py sierra" > /dev/null; do sleep 10; done
    uv run python -u $R/humo.py oficial toledo-2019/2019-07-01/oficial-10m huelva-2026/2026-06-09/cb-por-defecto-jpg \
      --solo gsw_quitar --solo osm_quitar --salida $R/resultados/validacion-cota-minipc.jsonl > $L/humo-oficial.log 2>&1
    uv run python -u $R/humo.py r16 huelva-2026:evento/png-lineal --solo gsw_quitar --solo osm_quitar \
      --salida $R/resultados/validacion-cota-minipc.jsonl > $L/humo-r16.log 2>&1 ;;
  g6)  # osm_quitar en oficial con 2 procesos y, al acabar nubladas, la pérdida desplazada exacta (como g5)
    uv run python -u $R/medir.py oficial $R/resultados/oficial-osm.jsonl --procesos 2 --desplazar-peor 2 \
      --solo osm_quitar > $L/oficial-osm.log 2>&1 &
    while pgrep -f "medir.py nubladas" > /dev/null; do sleep 10; done
    uv run python -u $R/humo.py oficial toledo-2019/2019-07-01/oficial-10m huelva-2026/2026-06-09/cb-por-defecto-jpg \
      --solo gsw_quitar --solo osm_quitar --salida $R/resultados/validacion-cota-minipc.jsonl > $L/humo-oficial.log 2>&1
    uv run python -u $R/humo.py r16 huelva-2026:evento/png-lineal --solo gsw_quitar --solo osm_quitar \
      --salida $R/resultados/validacion-cota-minipc.jsonl > $L/humo-r16.log 2>&1
    wait ;;
esac
