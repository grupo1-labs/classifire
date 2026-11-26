#!/bin/bash
# R32, examen: registrar, cadena sin y con escala, capas y medir de un par, en orden. Uso, desde la raíz del repo:
#   bash research/prototipos/r32-agua-externa/examen/todo.sh <par> [pasos...]   (por defecto: registrar cadena-sin cadena-reg capas medir)
# Registro en data/external/r32-agua/examen/logs/<par>.log
cd "$(dirname "$0")/../../../../backend" || exit 1
UV=$(command -v uv || echo ~/.local/bin/uv)
E=../research/prototipos/r32-agua-externa/examen/examen.py
L=../data/external/r32-agua/examen/logs
mkdir -p $L
par=$1; shift
pasos=${@:-registrar cadena-sin cadena-reg capas medir}
for p in $pasos; do
  echo "== $p $(date +%T)" >> $L/$par.log
  case $p in
    cadena-sin) $UV run python $E cadena $par --escala sin >> $L/$par.log 2>&1 ;;
    cadena-reg) $UV run python $E cadena $par --escala reg >> $L/$par.log 2>&1 ;;
    *) $UV run python $E $p $par >> $L/$par.log 2>&1 ;;
  esac || { echo "FALLO $p" >> $L/$par.log; exit 1; }
done
echo "== FIN $(date +%T)" >> $L/$par.log
