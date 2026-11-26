#!/usr/bin/env bash
# Vigía del arnés (minipc): vuelve a medir las referencias (identidad y orilla_estricta) cuando las cosas de otros
# agentes están listas, sin que nadie tenga que mirar.
#   1. Espera a que fuentes_globales.py lleve 3 min sin correr (baja WorldCover y GSW a fuentes/<sitio>/, que cambian
#      «cerca_agua») y a que no quede ningún «arnes.py medir» de referencias en marcha.
#   2. Mide sierra, nubladas, r16, madrid, r22 y las baterías JSON ya congeladas («oficial», «lagos»), 2 procesos.
#   3. Si «lagos» aún no estaba congelada, la espera y la mide.
#   Tras cada paso rehace resultados/referencias.md. Registro: data/external/r32-agua/cache/logs/vigia.log
# Uso, desde la raíz del repo en el minipc:
#   nohup bash research/prototipos/r32-agua-externa/arnes/vigia.sh > data/external/r32-agua/cache/logs/vigia.log 2>&1 &
# Para pararlo: ps -eo pid,args | grep "[v]igia.sh" y kill de su PID.
set -u
export PATH=$HOME/.local/bin:$PATH
cd "$(dirname "$0")/../../../../backend"
A=../research/prototipos/r32-agua-externa/arnes
L=../data/external/r32-agua/cache/logs
declare -A JSON=([lagos]=../research/prototipos/r32-agua-externa/bateria/bateria.json
                 [oficial]=../research/prototipos/r32-agua-externa/formato-oficial/casos.json)

congelada() {
  [ -f "${JSON[$1]}" ] && python3 -c "import json,sys; sys.exit(0 if json.load(open('${JSON[$1]}')).get('congelada') else 1)" 2>/dev/null
}

medir() {  # $1 = batería
  echo "$(date +%T) mido $1"
  uv run python $A/arnes.py medir "$1" $A/referencias.py $A/resultados/referencia-"$1".jsonl --procesos 2 \
    > $L/referencia-"$1".log 2>&1
  echo "$(date +%T) $1: $(tail -n 1 $L/referencia-"$1".log) · errores: $(grep -c ERROR $L/referencia-"$1".log)"
}

resumir() {
  {
    echo "# Referencias del arnés: identidad y orilla_estricta"
    echo
    echo "Medidas en el minipc con \`arnes.py\`; resumen de \`arnes.py resumen\` por batería (rehecho por \`vigia.sh\`,"
    echo "$(date '+%d %b %H:%M')). «orilla» depende de las fuentes de agua que había al medir (columna por fuente;"
    echo "ver USO.md). Sierra es de diseño (beneficio, no puerta); r22, las sequías y los controles, solo beneficio."
    for b in sierra nubladas r16 madrid r22 oficial lagos; do
      f=$A/resultados/referencia-$b.jsonl
      [ -s "$f" ] || continue
      echo; echo "## $b ($(wc -l < "$f") filas)"; echo
      uv run python $A/arnes.py resumen "$f"
    done
  } > $A/resultados/referencias.md.tmp && mv $A/resultados/referencias.md.tmp $A/resultados/referencias.md
  echo "$(date +%T) referencias.md rehecho"
}

echo "$(date +%T) espero a fuentes_globales y a las medidas en marcha"
quietos=0
while [ $quietos -lt 6 ]; do  # 6 × 30 s = 3 min
  if pgrep -f "[f]uentes_globales.py" > /dev/null || pgrep -f "[a]rnes.py medir .*referencias.py" > /dev/null; then
    quietos=0
  else
    quietos=$((quietos + 1))
  fi
  sleep 30
done
hechas=""
for b in sierra nubladas r16 madrid r22 oficial lagos; do
  if [ -z "${JSON[$b]+x}" ] || congelada "$b"; then medir "$b"; hechas="$hechas $b"; fi
done
resumir
until [[ "$hechas" == *lagos* ]]; do
  sleep 30
  if congelada lagos; then medir lagos; hechas="$hechas lagos"; resumir; fi
done
echo "$(date +%T) vigía terminado"
