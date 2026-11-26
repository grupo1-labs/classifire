#!/usr/bin/env bash
# Las tres baterías de R24 en dos procesos (la máquina es compartida). Desde la raíz del repo.
set -u
L=data/external/r24-validacion
mkdir -p "$L"
cd backend
(uv run python ../research/prototipos/r24-validacion/medir.py sierra > "../$L/sierra.log" 2>&1
 uv run python ../research/prototipos/r24-validacion/medir.py trampas > "../$L/trampas.log" 2>&1) &
uv run python ../research/prototipos/r24-validacion/medir.py r16 > "../$L/r16.log" 2>&1 &
wait
