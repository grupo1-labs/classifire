#!/usr/bin/env bash
# La presentación dentro de la web pública, en classifire.eu/pitch, por si la final no puede ir en nuestro
# portátil. Lo llama el buildCommand de frontend/vercel.json después de compilar la web.
#
# La presentación pide sus archivos desde la raíz (/textures/, /models/, /deck/…): van a la raíz de la web, que no
# tiene ninguno con esos nombres, y su index.html va a /pitch/. Lo que en local hace pitch/vite.config.ts lo hacen
# las reglas de frontend/vercel.json: /app/ es la web, y /__app-health, este archivo con {"up": true}.
#
# Si la presentación no compila, la web se publica igual, sin /pitch, con un aviso en el registro de la Action.
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"
web="$repo/frontend/dist"
pitch="$repo/pitch"

[[ -f "$web/index.html" ]] || { echo "No está la web compilada en $web: primero npm run build:static." >&2; exit 1; }

if ! { npm --prefix "$pitch" ci --no-audit --no-fund && npm --prefix "$pitch" run build; }; then
  echo "::warning::La presentación no compila: la web se publica sin /pitch."
  exit 0
fi

# Antes de copiar nada, que ningún archivo de la presentación pise uno de la web
for entry in "$pitch/dist"/*; do
  name="$(basename "$entry")"
  [[ "$name" == index.html ]] && continue
  if [[ -e "$web/$name" ]]; then
    echo "La presentación y la web tienen las dos «$name» en la raíz: no copio nada." >&2
    exit 1
  fi
done

for entry in "$pitch/dist"/*; do
  name="$(basename "$entry")"
  [[ "$name" == index.html ]] || cp -r "$entry" "$web/"
done
mkdir -p "$web/pitch"
cp "$pitch/dist/index.html" "$web/pitch/index.html"
printf '{"up": true}' > "$web/__app-health"
echo "La presentación, en /pitch/ ($(du -sh "$pitch/dist" | cut -f1))."
