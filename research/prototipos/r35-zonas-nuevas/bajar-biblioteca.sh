#!/usr/bin/env bash
# Baja y prepara la biblioteca del camino A de R35 (~1 h de descarga y 0,5 GB preparados).
set -e
cd "$(git rev-parse --show-toplevel)"
uv run scripts/descargar_escenas.py data/external/sentinel2/selaya-2026 2025-12-28 --bbox -4.286 42.92 -3.105 43.491 --resolucion 60  # z01, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/losar-de-la-vera-2026 2026-03-16 --bbox -6.139 39.9 -5.081 40.439 --resolucion 60  # z02, sentinel-2c
uv run scripts/descargar_escenas.py data/external/sentinel2/ponteareas-2026 2026-04-03 --bbox -9.102 41.974 -8.01 42.513 --resolucion 60  # z03, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/allande-2026 2026-04-03 --bbox -7.23 43.077 -6.119 43.616 --resolucion 60  # z04, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/almonte-2026 2026-05-20 --bbox -6.906 36.597 -5.895 37.136 --resolucion 60  # z05, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/valencia-de-las-torres-2026 2026-05-20 --bbox -6.502 38.164 -5.365 38.772 --resolucion 60  # z06, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/montemolin-2026 2026-05-20 --bbox -6.727 37.935 -5.698 38.474 --resolucion 60  # z07, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/villanueva-de-los-castillejos-2026 2026-05-27 --bbox -7.725 37.184 -6.534 38.059 --resolucion 60  # z08, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/safara-e-santo-aleixo-da-restauracao-2026 2026-05-15 --bbox -7.69 37.771 -6.664 38.31 --resolucion 60  # z09, sentinel-2c
uv run scripts/descargar_escenas.py data/external/sentinel2/obejo-2026 2026-06-09 --bbox -5.281 37.788 -4.255 38.327 --resolucion 60  # z10, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/ameixial-2026 2026-06-19 --bbox -8.467 37.096 -7.45 37.635 --resolucion 60  # z11, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/alcampell-2026 2026-06-23 --bbox -0.202 41.675 0.884 42.214 --resolucion 60  # z12, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/congosto-2026 2026-06-19 --bbox -7.306 42.293 -5.884 42.972 --resolucion 60  # z13, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/oseja-de-sajambre-2026 2026-06-24 --bbox -5.631 42.871 -4.523 43.41 --resolucion 60  # z14, sentinel-2c
uv run scripts/descargar_escenas.py data/external/sentinel2/lecinena-2026 2026-06-23 --bbox -1.076 41.584 0.01 42.123 --resolucion 60  # z15, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/adeganha-e-cardanha-2026 2026-06-29 --bbox -7.746 40.913 -6.468 41.528 --resolucion 60  # z16, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/cambra-e-carvalhal-de-vermilhas-2026 2026-06-29 --bbox -8.807 40.352 -7.742 40.891 --resolucion 60  # z17, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/cruilles-2026 2026-06-20 --bbox 2.484 41.623 3.57 42.162 --resolucion 60  # z18, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/jerez-de-los-caballeros-2026 2026-07-04 --bbox -7.186 38.02 -6.156 38.559 --resolucion 60  # z19, sentinel-2c
uv run scripts/descargar_escenas.py data/external/sentinel2/la-guardia-2026 2026-07-03 --bbox -4.297 39.545 -3.245 40.083 --resolucion 60  # z20, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/los-gallardos-2026 2026-07-03 --bbox -2.505 36.909 -1.491 37.448 --resolucion 60  # z21, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/luesia-2026 2026-07-11 --bbox -1.63 42.054 -0.536 42.593 --resolucion 60  # z22, sentinel-2c
uv run scripts/descargar_escenas.py data/external/sentinel2/hinojosas-de-calatrava-2026 2026-07-13 --bbox -4.686 38.33 -3.652 38.869 --resolucion 60  # z23, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/puentes-viejas-2026 2026-07-03 --bbox -4.153 40.701 -3.082 41.24 --resolucion 60  # z25, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/pelayos-del-arroyo-2026 2026-07-16 --bbox -4.526 40.794 -3.454 41.333 --resolucion 60  # z26, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/ejulve-2026 2026-07-03 --bbox -1.043 40.478 0.024 41.017 --resolucion 60  # z27, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/corduente-2026 2026-07-13 --bbox -2.557 40.691 -1.487 41.23 --resolucion 60  # z28, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/vila-verde-2026 2026-07-02 --bbox -8.075 41.083 -6.998 41.622 --resolucion 60  # z29, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/valdesamario-2026 2026-07-09 --bbox -6.572 42.469 -5.472 43.008 --resolucion 60  # z30, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/retuerta-del-bullaque-2026 2026-07-16 --bbox -4.582 39.296 -3.533 39.835 --resolucion 60  # z32, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/nules-2026 2026-07-23 --bbox -0.783 39.622 0.271 40.161 --resolucion 60  # z34, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/cerdeira-2026 2026-07-17 --bbox -7.569 40.31 -6.504 40.848 --resolucion 60  # z35, sentinel-2c
uv run scripts/descargar_escenas.py data/external/sentinel2/vilarandelo-2026 2026-07-02 --bbox -7.767 41.393 -6.68 41.988 --resolucion 60  # z36, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/fermoselle-2026 2026-07-27 --bbox -6.839 41.083 -5.762 41.622 --resolucion 60  # z37, sentinel-2c
uv run scripts/descargar_escenas.py data/external/sentinel2/vegas-del-condado-2026 2026-07-06 --bbox -5.954 42.41 -4.854 42.949 --resolucion 60  # z38, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/redondelo-2026 2026-07-27 --bbox -8.132 41.468 -7.011 42.049 --resolucion 60  # z39, sentinel-2c
uv run scripts/descargar_escenas.py data/external/sentinel2/casas-de-millan-2026 2026-07-29 --bbox -6.846 39.56 -5.793 40.099 --resolucion 60  # z40, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/tirig-2026 2026-07-30 --bbox -0.494 40.175 0.569 40.714 --resolucion 60  # z42, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/figueiro-da-granja-2026 2026-08-06 --bbox -8.025 40.38 -6.959 40.919 --resolucion 60  # z43, sentinel-2c
uv run scripts/descargar_escenas.py data/external/sentinel2/vegas-de-matute-2026 2026-08-05 --bbox -4.811 40.499 -3.743 41.038 --resolucion 60  # z44, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/las-penas-de-riglos-2026 2026-08-02 --bbox -1.265 42.203 -0.169 42.742 --resolucion 60  # z45, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/moimenta-e-montouto-2026 2026-08-11 --bbox -7.503 41.654 -6.417 42.193 --resolucion 60  # z46, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/pinofranqueado-2026 2026-08-13 --bbox -6.86 40.116 -5.799 40.655 --resolucion 60  # z47, sentinel-2c
uv run scripts/descargar_escenas.py data/external/sentinel2/cabreiros-e-albergaria-da-serra-2026 2026-08-06 --bbox -8.723 40.612 -7.654 41.151 --resolucion 60  # z48, sentinel-2c
uv run scripts/descargar_escenas.py data/external/sentinel2/segorbe-2026 2026-08-19 --bbox -1.037 39.51 0.015 40.049 --resolucion 60  # z49, sentinel-2a
uv run scripts/descargar_escenas.py data/external/sentinel2/sobreira-formosa-e-alvito-da-beira-2026 2026-09-10 --bbox -8.3 39.553 -7.247 40.092 --resolucion 60  # z50, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/portel-2026 2026-09-10 --bbox -8.209 38.07 -7.178 38.609 --resolucion 60  # z51, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/tuejar-2026 2026-09-11 --bbox -1.604 39.49 -0.552 40.029 --resolucion 60  # z52, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/lavegadas-2026 2026-09-10 --bbox -8.709 39.94 -7.651 40.479 --resolucion 60  # z53, sentinel-2b
uv run scripts/descargar_escenas.py data/external/sentinel2/igualeja-2026 2026-08-18 --bbox -5.608 36.377 -4.6 36.916 --resolucion 60  # z54, sentinel-2b
cd backend && uv run wildfire library prepare
