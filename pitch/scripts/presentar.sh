#!/bin/sh
# La final en un comando, que es `make pitch-final`:
# - la app, si no responde ya en http://127.0.0.1:8000: compila la web y arranca `wildfire serve`, como `make demo`;
# - la presentación: la compila, la sirve compilada en http://localhost:5174 y la abre en un Chrome aparte con la
#   gráfica dedicada (scripts/chrome-final.sh), a pantalla completa como con F11 en cuanto se abre
#   (scripts/pantalla-completa.mjs, por el puerto de DevTools de ese Chrome, que solo escucha en local): en GNOME, ni
#   --start-fullscreen ni la F de la presentación agrandan la ventana.
# Al cerrar ese Chrome se paran la presentación y la app que haya arrancado este script; una app que ya estuviera
# arrancada (con `make demo` o `make serve`) sigue.
#
# Va en un perfil propio: si ya hay un Chrome abierto, otro con el mismo perfil solo abriría una pestaña en él, sin
# la gráfica dedicada.
set -e
cd "$(dirname "$0")/.."
APP=http://127.0.0.1:8000
app=
full=
if ! curl -sf -o /dev/null "$APP/"; then
  (cd ../frontend && npm run build)
  (cd ../backend && exec uv run wildfire serve) &
  app=$!
fi
npm run build
node_modules/.bin/vite preview --strictPort &
server=$!
trap 'kill $server $app $full 2>/dev/null' EXIT INT TERM
until curl -sf -o /dev/null http://localhost:5174; do sleep 0.2; done
# la presentación mira cada 3 s si la app está arrancada, pero así ya la encuentra al cargar
[ -z "$app" ] || until curl -sf -o /dev/null "$APP/"; do sleep 0.5; done
node scripts/pantalla-completa.mjs 9339 http://localhost:5174 &
full=$!
scripts/chrome-final.sh --user-data-dir="$HOME/.cache/indra-pitch-chrome" --no-first-run --no-default-browser-check \
  --remote-debugging-port=9339 http://localhost:5174
