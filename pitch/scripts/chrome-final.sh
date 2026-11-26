#!/bin/sh
# Chrome con la gráfica dedicada, para la presentación en el portátil de la final.
#
#   scripts/chrome-final.sh [argumentos de Chrome…]
#   CHROME=$PWD/scripts/chrome-final.sh node scripts/fps.mjs --pantalla   # lo usan `make pitch-final` y `make preflight`
#
# Con dos gráficas (Vega integrada y RX 5500M en el portátil), Chrome en Wayland usa la que lleva la pantalla, la
# integrada, aunque tenga DRI_PRIME=1: el incendio va a 10 fps. Por XWayland (--ozone-platform=x11) sí hace caso a
# DRI_PRIME y pinta con la dedicada: 50 fps. ANGLE por Vulkan también la coge, pero la presentación no llega a cargar.
# Con una sola gráfica, sin X o fuera de Linux, abre Chrome tal cual.

for bin in "$CHROME_BIN" /usr/bin/google-chrome-stable /usr/bin/google-chrome /usr/bin/chromium /usr/bin/chromium-browser \
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"; do
  [ -n "$bin" ] && [ -x "$bin" ] && break
  bin=
done
if [ -z "$bin" ]; then
  echo "chrome-final.sh: no encuentro Chrome ni Chromium; pon su ruta en CHROME_BIN=…" >&2
  exit 1
fi

# las gráficas son card0, card1…; sus salidas (card1-HDMI-A-1) no cuentan
gpus=$(ls -d /sys/class/drm/card[0-9]* 2>/dev/null | grep -cv -- -)
if [ "${gpus:-0}" -gt 1 ] && [ -n "$DISPLAY" ]; then
  exec env DRI_PRIME=1 "$bin" --ozone-platform=x11 "$@"
fi
exec "$bin" "$@"
