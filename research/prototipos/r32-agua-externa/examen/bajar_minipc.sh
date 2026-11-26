#!/bin/bash
# R32, examen: baja en el minipc lo que el examen necesita de internet (EMS y L2A del mismo día de cada par).
# Uso (en el minipc, desde la raíz del repo): bash research/prototipos/r32-agua-externa/examen/bajar_minipc.sh
# Escribe en data/external/r32-agua/examen/<par>/ y sus registros en data/external/r32-agua/examen/logs/.
cd ~/indra-challenge || exit 1
D=data/external/r32-agua/examen
UV=~/.local/bin/uv
mkdir -p $D/logs
[ -f $D/niebla-huelva/ems-emsr913/activacion.json ] || $UV run -q scripts/descargar_ems.py EMSR913 $D/niebla-huelva/ems-emsr913 > $D/logs/ems913.log 2>&1 &
$UV run -q scripts/descargar_ems.py EMSR898 $D/la-mierla-guadalajara/ems-emsr898 > $D/logs/ems898.log 2>&1 &
# Cajas holgadas alrededor de cada par: el registro dice luego su huella exacta.
$UV run -q scripts/descargar_escenas.py $D/niebla-huelva/sentinel2 2026-08-08 --bbox -7.15 37.1 -6.2 37.85 > $D/logs/s2-niebla.log 2>&1 &
$UV run -q scripts/descargar_escenas.py $D/la-mierla-guadalajara/sentinel2 2026-07-21 --bbox -3.6 40.75 -2.45 41.45 > $D/logs/s2-mierla.log 2>&1 &
$UV run -q scripts/descargar_escenas.py $D/madrid-avila/sentinel2 2026-07-26 --bbox -5.0 40.05 -3.3 41.0 > $D/logs/s2-madrid.log 2>&1 &
wait
echo FIN > $D/logs/bajar.fin
