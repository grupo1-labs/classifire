#!/usr/bin/env bash
# Las miniaturas del catálogo (research/prototipos/r22-trampas/miniaturas/), centradas en el trozo mayor de cada
# sitio (png-lineal a 20 m) o en un punto elegido. Desde backend/.
set -euo pipefail
M=../research/prototipos/r22-trampas/miniaturas.py
O=../research/prototipos/r22-trampas/miniaturas
J=../data/external/r22-trampas/bateria.json
centro() {  # sitio caso escala capa [n] -> "fila col" del trozo n (0 = el mayor)
  python3 -c "import json,sys; F=json.load(open('$J')); f=[f for f in F if f['sitio']=='$1' and f['caso']=='$2' and str(f['escala'])=='$3'][0]; t=f['$4']['mayores'][${5:-0}]; print(t['fila'], t['col'])"
}
for s in huelva-refineria escombreras tarragona sines solar-usagre solar-sanlucar solar-guadix almeria-invernaderos \
         riotinto torrevieja madrid buendia cadiz pirineo nubes-iberico; do
  read -r f c < <(centro "$s" png-lineal 20.0 quemado)
  uv run -q python $M "$s" png-lineal 20 "$f" "$c" 160 "$O/$s.png"
done
# El fuego: la antorcha de Escombreras (cb-por-defecto) y el falso fuego del JPEG en la mina de Alquife (Guadix)
read -r f c < <(centro escombreras cb-por-defecto 20.0 fuego); uv run -q python $M escombreras cb-por-defecto 20 "$f" "$c" 60 "$O/fuego-escombreras-antorcha.png"
read -r f c < <(centro solar-guadix cb-por-defecto-jpg 20.0 fuego); uv run -q python $M solar-guadix cb-por-defecto-jpg 20 "$f" "$c" 100 "$O/fuego-guadix-mina-jpeg.png"
# Las termosolares de torre de Sanlúcar (PS10/PS20, 37,442 N 6,254 O), que no marca
uv run -q python $M solar-sanlucar png-lineal 20 320 311 120 "$O/solar-sanlucar-torres.png"
# Las escenas enteras, antes y después de la regla recomendada (JPEG para que pesen poco)
for s in madrid solar-sanlucar riotinto; do
  uv run -q python $M $s png-lineal 20 -1 -1 0 $O/entera-$s.jpg
  uv run -q python $M $s png-lineal 20 -1 -1 0 $O/entera-$s-regla.jpg --regla reglas:trozo_sin_carbon_semilla_cerca
done
uv run -q python $M solar-guadix png-lineal 20 -1 -1 0 $O/entera-solar-guadix.jpg
uv run -q python $M nubes-iberico cb-por-defecto-jpg - -1 -1 0 $O/entera-nubes-iberico-jpg.jpg
uv run -q python $M pirineo png-lineal 20 -1 -1 0 $O/entera-pirineo.jpg
# Julio: el punto caliente de Madrid (29 jul) y el falso fuego de la mina de Alquife en PNG (26 jul)
uv run -q python $M ../casos-julio/madrid png-lineal 20 378 265 80 $O/fuego-madrid-julio.png
uv run -q python $M ../casos-julio/solar-guadix cb-por-defecto 20 492 195 80 $O/fuego-guadix-julio-png.png
