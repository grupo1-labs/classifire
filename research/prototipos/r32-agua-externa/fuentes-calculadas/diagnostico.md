# Diagnóstico del vaso en el Burguillo (y San Juan)

Sierra Oeste es de diseño: estas cifras sirven para elegir, no como prueba. Se midieron con `diagnostico.py` en el minipc, a las 12:42 del 15 oct.

## En corto

- **El 16 jul, sin el gran incendio, toda la orilla falsa del Burguillo está dentro del vaso.** F1 marca 94,6 ha a ≤ 200 m del embalse, y de ellas caen dentro sin margen 94,5 ha (99,9 %) con el MITECO, el IGN o el vaso del MDT. Con el agua máxima de Sentinel-2 caen 92,6 ha (97,9 %), y 94,4 ha con 20 m de margen. De esas 94,6 ha, 22,1 ha son sobra: están a más de 100 m de todo EMS.
- **El 8 ago el fuego llega a las dos orillas, y la referencia de EMS entra en el vaso.**
  - En el Burguillo, F1 marca 814,3 ha junto al embalse y EMS da 635,0 ha. Sin margen, el vaso contiene del 33 al 34 % de lo marcado y del 5,9 al 7,3 % de la referencia. El agua máxima de Sentinel-2 contiene el 24,5 % de lo marcado y el 2,0 % de la referencia.
  - Con 20 m de margen, la referencia que cae dentro pasa a ser del 14 al 17 %, y del 5,4 % con Sentinel-2.
- **En toda la escena del 8 ago**, la referencia que cae dentro de cada zona sin margen es esta: 65,3 ha con el MITECO, 67,9 con el IGN, 106,5 con el MDT y 20,5 con Sentinel-2. Con 20 m de margen sube a 170–207 ha, y a 78,5 con Sentinel-2.
- **Lectura.** El vaso explica la orilla falsa del control. Cuando el incendio llega al agua, quitarlo todo cuesta referencia, y cada metro de margen la multiplica. La fuente más ceñida es el agua máxima de Sentinel-2, que es la que menos referencia toca; el vaso del MDT es la más ancha. Parte de la referencia de EMS que cae en el vaso puede ser el borde grueso de su polígono, y no lecho quemado, pero el criterio la cuenta igual.
- **Por el arnés, solo `png-lineal` a 20 m y solo como diseño.** La pérdida se da sobre las 41.853 ha de referencia que F1 acierta el 8 ago, y sobre las 166 ha de El Barraco el 16 jul.

| Candidata | 16 jul: quita (ha) | 16 jul: orilla y vaso quitados (ha) | 8 ago: quita (ha) | 8 ago: orilla y vaso quitados (ha) | 8 ago: referencia perdida |
|---|---:|---:|---:|---:|---:|
| `miteco_embalse` (zona como agua de `orilla_estricta`) | 43,2 | 11,2 | 194,5 | 12,0 | 64,3 ha (0,15 %) |
| `ign_agua` | 43,7 | 11,7 | 225,1 | 12,8 | 78,8 ha (0,19 %) |
| `mdt_vaso` | 43,2 | 11,2 | 202,5 | 11,8 | 71,3 ha (0,17 %) |
| `s2_agua_max` | 44,3 | 11,9 | 206,1 | 15,2 | 54,7 ha (0,13 %) |
| `miteco_embalse_quitar` (quita todo lo de dentro, lejos del fuego activo) | 94,5 | 22,1 | 336,8 | 25,4 | 72,5 ha (0,17 %) |
| `ign_agua_quitar` | 96,3 | 23,8 | 352,4 | 26,3 | 77,9 ha (0,19 %) |
| `mdt_vaso_quitar` | 94,5 | 22,1 | 368,0 | 24,8 | 102,2 ha (0,24 %) |
| `s2_agua_max_quitar` | 95,8 | 23,7 | 277,2 | 24,6 | 39,8 ha (0,10 %) |

El 16 jul, ninguna candidata pierde nada de El Barraco. «Orilla y vaso quitados» es lo que deja de salir a más de 100 m de la referencia y a ≤ 60 m del agua: el beneficio del criterio. El 8 ago es pequeño porque las orillas del Burguillo quedan a menos de 100 m de EMS.

## Cómo se mide

- **Casos**: `16jul/png-lineal` y `8ago/png-lineal`, a 20 m. F1 es la cadena de la app, con la caché del arnés.
- **Junto al embalse**: a ≤ 200 m del polígono del MITECO del embalse.
- **Dentro**: dentro de la zona de la fuente más el margen. La distancia se mide en la rejilla del caso.
- **Referencia**: la del arnés. El 8 ago, el quemado de EMSR900; el 16 jul, los trozos de F1 que tocan el fuego activo (El Barraco).
- **Sobra**: a más de 100 m de todo EMS.
- **«Referencia de toda la escena dentro»** depende solo de la fuente y del margen. Por eso se repite en el Burguillo y en San Juan.
- **Figuras**: `diagnostico-burguillo-16jul.png` y `diagnostico-burguillo-8ago.png`. En magenta, lo que marca F1; en amarillo, el borde de la referencia; en cian, el borde de cada fuente.

## La tabla entera

<!-- tabla:inicio -->
| Caso | Embalse | Fuente | Margen | Zona junto (ha) | F1 junto (ha) | F1 dentro (ha, %) | de ello sobra (ha) | Referencia junto (ha) | Referencia dentro (ha, %) | Referencia de toda la escena dentro (ha) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 16jul/png-lineal | BURGUILLO, EL | miteco_embalse | 0 m | 914.7 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | miteco_embalse | 20 m | 1012.0 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | miteco_embalse | 40 m | 1103.2 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | miteco_embalse | 60 m | 1205.7 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | ign_agua | 0 m | 917.3 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | ign_agua | 20 m | 1017.3 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | ign_agua | 40 m | 1110.0 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | ign_agua | 60 m | 1213.3 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | mdt_vaso | 0 m | 914.8 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | mdt_vaso | 20 m | 1004.0 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | mdt_vaso | 40 m | 1090.0 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | mdt_vaso | 60 m | 1186.8 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | s2_agua_max | 0 m | 777.6 | 94.6 | 92.6 (97.9 %) | 21.7 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | s2_agua_max | 20 m | 865.0 | 94.6 | 94.4 (99.8 %) | 22.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | s2_agua_max | 40 m | 948.4 | 94.6 | 94.4 (99.8 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | BURGUILLO, EL | s2_agua_max | 60 m | 1043.1 | 94.6 | 94.5 (99.9 %) | 22.1 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | miteco_embalse | 0 m | 656.0 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | miteco_embalse | 20 m | 739.4 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | miteco_embalse | 40 m | 820.2 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | miteco_embalse | 60 m | 911.9 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | ign_agua | 0 m | 639.4 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | ign_agua | 20 m | 720.8 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | ign_agua | 40 m | 800.5 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | ign_agua | 60 m | 891.9 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | mdt_vaso | 0 m | 658.5 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | mdt_vaso | 20 m | 737.4 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | mdt_vaso | 40 m | 814.8 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | mdt_vaso | 60 m | 903.3 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | s2_agua_max | 0 m | 596.1 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | s2_agua_max | 20 m | 677.5 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | s2_agua_max | 40 m | 755.2 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 16jul/png-lineal | SAN JUAN | s2_agua_max | 60 m | 844.4 | 0.0 | 0.0 (0.0 %) | 0.0 | 0.0 | 0.0 (0.0 %) | 0.0 |
| 8ago/png-lineal | BURGUILLO, EL | miteco_embalse | 0 m | 914.7 | 814.3 | 273.8 (33.6 %) | 24.8 | 635.0 | 43.2 (6.8 %) | 65.3 |
| 8ago/png-lineal | BURGUILLO, EL | miteco_embalse | 20 m | 1012.0 | 814.3 | 326.0 (40.0 %) | 25.0 | 635.0 | 102.8 (16.2 %) | 169.9 |
| 8ago/png-lineal | BURGUILLO, EL | miteco_embalse | 40 m | 1103.2 | 814.3 | 376.1 (46.2 %) | 25.0 | 635.0 | 161.2 (25.4 %) | 282.9 |
| 8ago/png-lineal | BURGUILLO, EL | miteco_embalse | 60 m | 1205.7 | 814.3 | 433.4 (53.2 %) | 25.1 | 635.0 | 226.8 (35.7 %) | 415.2 |
| 8ago/png-lineal | BURGUILLO, EL | ign_agua | 0 m | 917.3 | 814.3 | 276.7 (34.0 %) | 24.8 | 635.0 | 46.3 (7.3 %) | 67.9 |
| 8ago/png-lineal | BURGUILLO, EL | ign_agua | 20 m | 1017.3 | 814.3 | 329.2 (40.4 %) | 25.0 | 635.0 | 106.5 (16.8 %) | 186.3 |
| 8ago/png-lineal | BURGUILLO, EL | ign_agua | 40 m | 1110.0 | 814.3 | 379.3 (46.6 %) | 25.0 | 635.0 | 165.2 (26.0 %) | 323.1 |
| 8ago/png-lineal | BURGUILLO, EL | ign_agua | 60 m | 1213.3 | 814.3 | 436.9 (53.7 %) | 25.1 | 635.0 | 231.2 (36.4 %) | 500.6 |
| 8ago/png-lineal | BURGUILLO, EL | mdt_vaso | 0 m | 914.8 | 814.3 | 266.6 (32.7 %) | 24.9 | 635.0 | 37.6 (5.9 %) | 106.5 |
| 8ago/png-lineal | BURGUILLO, EL | mdt_vaso | 20 m | 1004.0 | 814.3 | 314.8 (38.7 %) | 25.0 | 635.0 | 91.2 (14.4 %) | 207.3 |
| 8ago/png-lineal | BURGUILLO, EL | mdt_vaso | 40 m | 1090.0 | 814.3 | 362.1 (44.5 %) | 25.1 | 635.0 | 145.8 (23.0 %) | 317.8 |
| 8ago/png-lineal | BURGUILLO, EL | mdt_vaso | 60 m | 1186.8 | 814.3 | 416.5 (51.1 %) | 25.1 | 635.0 | 208.1 (32.8 %) | 449.8 |
| 8ago/png-lineal | BURGUILLO, EL | s2_agua_max | 0 m | 777.6 | 814.3 | 199.2 (24.5 %) | 21.9 | 635.0 | 12.4 (2.0 %) | 20.5 |
| 8ago/png-lineal | BURGUILLO, EL | s2_agua_max | 20 m | 865.0 | 814.3 | 250.1 (30.7 %) | 23.8 | 635.0 | 34.4 (5.4 %) | 78.5 |
| 8ago/png-lineal | BURGUILLO, EL | s2_agua_max | 40 m | 948.4 | 814.3 | 296.5 (36.4 %) | 24.3 | 635.0 | 76.8 (12.1 %) | 177.6 |
| 8ago/png-lineal | BURGUILLO, EL | s2_agua_max | 60 m | 1043.1 | 814.3 | 349.0 (42.9 %) | 24.5 | 635.0 | 134.8 (21.2 %) | 314.5 |
| 8ago/png-lineal | SAN JUAN | miteco_embalse | 0 m | 656.0 | 329.8 | 27.9 (8.5 %) | 0.0 | 513.9 | 17.0 (3.3 %) | 65.3 |
| 8ago/png-lineal | SAN JUAN | miteco_embalse | 20 m | 739.4 | 329.8 | 44.5 (13.5 %) | 0.0 | 513.9 | 53.6 (10.4 %) | 169.9 |
| 8ago/png-lineal | SAN JUAN | miteco_embalse | 40 m | 820.2 | 329.8 | 65.6 (19.9 %) | 0.0 | 513.9 | 98.1 (19.1 %) | 282.9 |
| 8ago/png-lineal | SAN JUAN | miteco_embalse | 60 m | 911.9 | 329.8 | 93.8 (28.4 %) | 0.0 | 513.9 | 151.8 (29.5 %) | 415.2 |
| 8ago/png-lineal | SAN JUAN | ign_agua | 0 m | 639.4 | 329.8 | 25.6 (7.8 %) | 0.0 | 513.9 | 12.4 (2.4 %) | 67.9 |
| 8ago/png-lineal | SAN JUAN | ign_agua | 20 m | 720.8 | 329.8 | 41.0 (12.4 %) | 0.0 | 513.9 | 46.3 (9.0 %) | 186.3 |
| 8ago/png-lineal | SAN JUAN | ign_agua | 40 m | 800.5 | 329.8 | 60.6 (18.4 %) | 0.0 | 513.9 | 88.4 (17.2 %) | 323.1 |
| 8ago/png-lineal | SAN JUAN | ign_agua | 60 m | 891.9 | 329.8 | 87.6 (26.6 %) | 0.0 | 513.9 | 141.7 (27.6 %) | 500.6 |
| 8ago/png-lineal | SAN JUAN | mdt_vaso | 0 m | 658.5 | 329.8 | 34.4 (10.4 %) | 0.0 | 513.9 | 26.5 (5.2 %) | 106.5 |
| 8ago/png-lineal | SAN JUAN | mdt_vaso | 20 m | 737.4 | 329.8 | 51.2 (15.5 %) | 0.0 | 513.9 | 61.5 (12.0 %) | 207.3 |
| 8ago/png-lineal | SAN JUAN | mdt_vaso | 40 m | 814.8 | 329.8 | 71.8 (21.8 %) | 0.0 | 513.9 | 103.6 (20.2 %) | 317.8 |
| 8ago/png-lineal | SAN JUAN | mdt_vaso | 60 m | 903.3 | 329.8 | 99.4 (30.1 %) | 0.0 | 513.9 | 156.2 (30.4 %) | 449.8 |
| 8ago/png-lineal | SAN JUAN | s2_agua_max | 0 m | 596.1 | 329.8 | 16.9 (5.1 %) | 0.0 | 513.9 | 5.8 (1.1 %) | 20.5 |
| 8ago/png-lineal | SAN JUAN | s2_agua_max | 20 m | 677.5 | 329.8 | 29.1 (8.8 %) | 0.0 | 513.9 | 27.0 (5.3 %) | 78.5 |
| 8ago/png-lineal | SAN JUAN | s2_agua_max | 40 m | 755.2 | 329.8 | 45.8 (13.9 %) | 0.0 | 513.9 | 63.2 (12.3 %) | 177.6 |
| 8ago/png-lineal | SAN JUAN | s2_agua_max | 60 m | 844.4 | 329.8 | 70.3 (21.3 %) | 0.0 | 513.9 | 113.3 (22.0 %) | 314.5 |
<!-- tabla:fin -->
