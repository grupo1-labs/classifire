Análisis con el código de: avila-madrid-2026-07-26 `676010af`, la-mierla-2026-07-21 `676010af`, niebla-2026-08-08 `676010af`. Generado: 2026-10-15 18:26.

| Par | Verdad EMS | IoU | Dice | Precisión | Recall | Nuestra (ha) | EMS (ha) | Error de área | IoU sin ±2 px de borde |
|---|---|---|---|---|---|---|---|---|---|
| avila-madrid-2026-07-26 | EMSR900 AOI02_DEL_M2+AOI03_DEL_M2 (Sentinel-2 del 26 jul, 10:56: la misma pasada) | 0.71 | 0.83 | 0.90 | 0.77 | 15007 | 17518 | -14.3 % | 0.84 |
| la-mierla-2026-07-21 | EMSR898 AOI01_DEL_M1+AOI02_DEL_M0 (Sentinel-2 del 21 jul, 10:56: la misma pasada) | 0.68 | 0.81 | 0.95 | 0.70 | 19927 | 26716 | -25.4 % | 0.77 |
| niebla-2026-08-08 | EMSR913 AOI01_DEL_M0 (Legion del 8 ago, 06:43: 4,5 h antes) | 0.57 | 0.73 | 0.79 | 0.68 | 2840 | 3295 | -13.8 % | 0.65 |
| niebla-2026-08-08 | EMSR913 AOI01_DEL_M1 (Legion del 9 ago, 12:48: 25,5 h después) | 0.39 | 0.56 | 0.90 | 0.40 | 2898 | 6455 | -55.1 % | 0.45 |

| Par | Verdad EMS | Sin el nivel bajo: IoU / precisión / recall | Solo «probable»: IoU / precisión / recall | Fuego en el dominio (ha) | % dentro de lo quemado de EMS | Frente EMS a ≤ 40 m | Llamas EMS a ≤ 40 m / 100 m |
|---|---|---|---|---|---|---|---|
| avila-madrid-2026-07-26 | AOI02_DEL_M2+AOI03_DEL_M2 | 0.71 / 0.90 / 0.77 | 0.34 / 0.99 / 0.34 | 123 | 75 % | 75 % (1192 celdas) | 27 % / 32 % de 22 |
| la-mierla-2026-07-21 | AOI01_DEL_M1+AOI02_DEL_M0 | 0.68 / 0.95 / 0.70 | 0.23 / 1.00 / 0.24 | 60 | 100 % | 28 % (680 celdas) | 15 % / 19 % de 89 |
| niebla-2026-08-08 | AOI01_DEL_M0 | 0.57 / 0.79 / 0.68 | 0.05 / 0.50 / 0.05 | 119 | 9 % | 21 % (458 celdas) | 11 % / 28 % de 36 |
| niebla-2026-08-08 | AOI01_DEL_M1 | 0.39 / 0.90 / 0.40 | 0.05 / 0.83 / 0.05 | 130 | 74 % | 0 % (727 celdas) | 0 % / 0 % de 216 |

| Par | Focos de la Wildfires (≥ 3 px) que cogemos a ≤ 3 px | Sus píxeles | Píxeles rojos de la Wildfires a ≤ 3 px | Trozos nuestros con un foco de la Wildfires |
|---|---|---|---|---|
| la-mierla-2026-07-21 | 29 de 61 (48 %) | 64 % | 90 % de 194 | 28 de 35 |
| niebla-2026-08-08 | 49 de 103 (48 %) | 53 % | 77 % de 6038 | 39 de 43 |

| Par | Situada | Escala | Área quemada (imagen entera) | Perímetro del incendio | Fuego activo | Resultado básico | Análisis entero (con extras) |
|---|---|---|---|---|---|---|---|
| avila-madrid-2026-07-26 | sí | 12.35 m/px | 31597 ha | 655.9 km | 185.2 ha | 6.9 s | 34.2 s |
| la-mierla-2026-07-21 | sí | 24.29 m/px | 20019 ha | 346.9 km | 71.2 ha | 1.2 s | 8.4 s |
| niebla-2026-08-08 | sí | 12.79 m/px | 2900 ha | 65.1 km | 130.3 ha | 0.8 s | 7.2 s |
