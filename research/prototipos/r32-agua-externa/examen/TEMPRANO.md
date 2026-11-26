# Examen temprano en las imágenes oficiales (R32)

> **Examen final** de las candidatas congeladas de R32 y R33 (15 oct, tarde): [FINAL.md](FINAL.md).

15 oct, 12:50. Mide lo ya congelado, **F1** (la app) y **F1 + `orilla_estricta`** (R31), en los tres pares de `data/reto/`, sin ajustar nada con ellos. Las cifras salen de `<par>/medidas.json` y `<par>/cadena@*.json`. Cómo se midió y cómo repetirlo: `README.md`.

## En corto

1. **El agua es un falso positivo pequeño en las tres imágenes oficiales.** F1 marca sobre el agua que hay ese día 33–36 ha en Ávila-Madrid, 8–11 ha en La Mierla y 0 en Niebla (sin escala y con escala). Lo marcado junto al agua y lejos de EMS es el falso positivo de R32: a ≤ 60 m del agua conocida y a más de 100 m de EMS. Son 32–38 ha en Ávila-Madrid, 9–12 ha en La Mierla y 1–2 ha en Niebla. Eso es menos del 0,15 % de lo marcado. Lo demás que F1 marca junto al agua (175–258 ha en total en Ávila-Madrid) está a ≤ 100 m de EMS. Es quemado real que llega a la orilla del Burguillo y de los otros embalses, salvo lo que cae sobre el agua del día.
2. **`orilla_estricta` pasa la puerta del 1 % en los 6 casos** (3 pares × sin escala y con la escala del registro). Pierde como mucho el **0,037 %** del quemado que F1 acierta. Quita poco: de 0,2 a 47 ha en total y de 0,1 a 12 ha de falso positivo junto al agua. Tras ella quedan unas 26 ha en Ávila-Madrid y de 3 a 5 ha en La Mierla.
3. **El coste no cabe a 9930 × 6141.** En el portátil, la cadena del área quemada de Ávila-Madrid tarda 1,6–2,5 s; con `orilla_estricta`, **21–24 s**. Solo la regla tarda unos 14 s. Con Ávila-Madrid, `orilla_estricta` rompe el presupuesto de 10 s por sí sola.
4. **El registro funciona en los tres pares** con la L2A del mismo día. Ávila-Madrid sale a **12,35 m/px**, con un residuo de 9,1 m. La Mierla, a **24,3 m/px** (9,3 m). Niebla, a **12,79 m/px** (6,85 m). La escala que se supone sin registro, 60 m/px, queda entre 2,5 y 4,9 veces mal.
5. **Aviso para R32 y R33: la SCL del día no sirve como máscara de agua en una escena quemada.** Sen2Cor llama agua (SCL = 6) a parte de la cicatriz recién quemada. En Ávila-Madrid son 552 ha de SCL 6 fuera de GSW y WorldCover, 458 de ellas dentro de EMS; en La Mierla, 73 ha (67 dentro de EMS). Una candidata que quite lo marcado sobre la SCL 6 del día borraría quemado real.

## Por par

«Agua conocida» = WorldCover 80 ∪ GSW > 0. «Agua del día» = agua conocida con SCL = 6 en la L2A del mismo día. «Vaso» = agua conocida sin SCL 6 ese día. «Falso positivo junto al agua» = marcado a ≤ 60 m del agua conocida y a más de 100 m de EMS. Cifras en ha; «sin» = sin escala (la app supone 60 m/px); «reg» = con la escala del registro.

| Par | Escala | Cadena | Marcado | Acierta EMS | Sobre agua del día | En el vaso | ≤ 60 m del agua conocida (% de lo marcado) | Falso positivo junto al agua | Pérdida frente a F1 |
|---|---|---|---|---|---|---|---|---|---|
| Ávila-Madrid | sin | F1 | 30.350 | 79,3 % | 33,1 | 36,5 | 175,0 (0,58 %) | 31,5 | |
| | sin | F1 + OE | 30.340 | 79,3 % | 26,4 | 34,0 | 165,4 (0,55 %) | 26,1 | 0,003 % |
| | reg | F1 | 32.879 | 83,0 % | 35,6 | 79,0 | 258,0 (0,78 %) | 38,3 | |
| | reg | F1 + OE | 32.839 | 83,0 % | 24,6 | 57,1 | 217,1 (0,66 %) | 26,2 | 0,006 % |
| La Mierla | sin | F1 | 18.735 | 67,2 % | 8,1 | 20,2 | 86,2 (0,46 %) | 8,8 | |
| | sin | F1 + OE | 18.714 | 67,2 % | 4,3 | 11,2 | 64,9 (0,35 %) | 5,2 | 0,019 % |
| | reg | F1 | 20.019 | 70,5 % | 11,0 | 30,0 | 109,3 (0,55 %) | 11,7 | |
| | reg | F1 + OE | 19.973 | 70,5 % | 3,3 | 10,3 | 63,3 (0,32 %) | 3,4 | 0,037 % |
| Niebla | sin | F1 | 2618 | 62,2 % | 0,0 | 1,7 | 13,1 (0,50 %) | 1,4 | |
| | sin | F1 + OE | 2618 | 62,2 % | 0,0 | 1,6 | 12,9 (0,49 %) | 1,3 | 0 % |
| | reg | F1 | 2899 | 67,8 % | 0,0 | 3,3 | 16,6 (0,57 %) | 2,1 | |
| | reg | F1 + OE | 2899 | 67,8 % | 0,0 | 3,2 | 16,4 (0,57 %) | 1,9 | 0 % |

- **Lo que quita `orilla_estricta`**, sin escala / con escala: Ávila-Madrid, 10,7 / 40,9 ha (5,4 / 12,2 de sobra); La Mierla, 21,4 / 46,6 ha (3,6 / 8,3 de sobra); Niebla, 0,2 / 0,2 ha. No añade nada en ningún caso.
- **Con la unión que pedía el encargo** (SCL 6 ∪ WorldCover 80 ∪ GSW > 0), Ávila-Madrid sale con 1541 ha a ≤ 60 m del agua (5,1 %) y 452 ha «en el agua». Casi todo es la cicatriz que la SCL llama agua (punto 5). El falso positivo junto al agua apenas cambia: 36,5 ha sin escala y 43,9 ha con escala. Las dos definiciones están en `medidas.json` (`union` y `conocida`).
- **La sobra total** (marcado a más de 100 m de EMS, por cualquier causa) es mucho mayor que la del agua: 1203 / 1342 ha en Ávila-Madrid, 113 / 120 ha en La Mierla y 40 / 46 ha en Niebla. En Ávila-Madrid el agua explica menos del 3 % de la sobra.

### Por masa de agua (F1 a ≤ 60 m, en ha: sin escala → con OE | con escala → con OE)

OSM no contestó (Overpass daba 502 y 504; overpass-api.de, «Network is unreachable» desde el minipc). El municipio es de Nominatim; el nombre del embalse, deducido de la posición, **sin comprobar**.

| Par | Masa (lat, lon; municipio) | Agua (ha) | Sin escala | Con escala |
|---|---|---|---|---|
| Ávila-Madrid | El Burguillo (40,420, −4,588; El Barraco) | 780 | 109,0 → 105,6 | 179,7 → 154,1 |
| Ávila-Madrid | San Juan (40,394, −4,360; San Martín de Valdeiglesias) | 568 | 18,7 → 17,7 | 22,7 → 20,4 |
| Ávila-Madrid | Picadas (40,352, −4,281; Navas del Rey) | 81 | 14,1 → 13,8 | 15,9 → 14,1 |
| Ávila-Madrid | embalse del Adaja (40,692, −4,696; Ávila) | 361 | 0 → 0 | 11,2 → 2,2 |
| Ávila-Madrid | embalse (40,619, −4,222; Peguerinos) | 98 | 8,4 → 5,8 | 0 → 0 |
| Ávila-Madrid | Valmayor (40,557, −4,073; Valdemorillo) | 661 | 6,5 → 4,6 | 0 → 0 |
| Ávila-Madrid | Alberche bajo el Burguillo (40,425, −4,515; El Tiemblo) | 30 | 5,1 → 4,7 | 6,4 → 5,1 |
| La Mierla | Alcorlo (41,031, −3,028; La Toba) | 449 | 75,2 → 55,2 | 94,2 → 49,6 |
| La Mierla | embalse (40,964, −3,204; Tamajón) | 198 | 5,2 → 4,8 | 5,9 → 5,1 |
| Niebla | balsas y arroyos dentro del incendio (Niebla) | < 1,5 cada una | ≤ 2,8 | ≤ 5,5 |

- **La escala cambia qué masas salen.** Sin escala, el radio del incendio principal (5 km) mide unos 24 km de verdad en Ávila-Madrid (5 km × 60 / 12,35). **[Corrección de las 14:10: es al revés. El radio en píxeles es 5000 / 60 = 83 px, que a 12,35 m/px son ~1 km reales (~2 km en La Mierla); ver `burned_area.py:184`. Lo que crece es lo que ancla: los trozos de ≥ 30 ha con carbón pasan a ser de ≥ ~1,3 ha reales (`burned_area.py:178`), y cerca de esas anclas pequeñas sobreviven trozos que con escala se quitan. La observación de abajo vale; su explicación no está medida.]** Por eso salen trozos junto a Valmayor y Peguerinos, a 9–13 km de EMS y a 11 km del fuego activo más cercano. Con la escala del registro desaparecen. Aparecen, en cambio, 11 ha junto al embalse del Adaja, a 27 km de EMS: el detector de fuego activo marca algo a 3 km. No se ha comprobado si es un fuego real.
- Recortes: `<par>/recorte-masa<id>.png`. Rojo = lo que F1 marca y `orilla_estricta` deja; amarillo = lo que quita; borde cian = agua conocida; borde magenta = SCL 6 fuera del agua conocida; borde blanco = EMS. El borde cian cae sobre la orilla de la imagen en los tres pares: el registro cuadra a ojo.

### Fallos que se ven (a resolución nativa, sin escala: `<par>/zoom*.png` y `zoom.json`)

Cada ventana es de 256 × 256 px, la de más falso positivo de agua del par: lo marcado sobre el agua del día, o junto al agua y a más de 100 m de EMS.

- **Ávila-Madrid, brazo norte del Burguillo** (`madrid-avila/zoom1.png`): F1 marca la franja de orilla y el lecho al descubierto (el vaso) a lo largo del brazo, pegados al área quemada. En la ventana hay 13,1 ha de falso positivo. `orilla_estricta` quita 0,34 ha: sin escala supone 60 m/px, y sus franjas de 60 y 40 m se quedan en 1 px.
- **Ávila-Madrid, embalse de Peguerinos** (`madrid-avila/zoom2.png`): F1 marca manchas sobre la lámina de agua, 8,4 ha, a 11 km del fuego activo. Pasan el filtro del incendio principal sin escala y no con ella. **[Corrección de las 14:10: no es porque el filtro mida 24 km, que sin escala mide ~1 km real, sino, según parece, por las anclas de ~1,3 ha reales (ver la corrección de arriba); sin medir.]** `orilla_estricta` quita 2,6 ha.
- **La Mierla, Alcorlo** (`la-mierla-guadalajara/zoom1.png`): el área quemada llega a la orilla, con 13,9 ha de falso positivo en la ventana. `orilla_estricta` quita 20,8 ha en esa ventana.
- **Niebla**: la peor ventana tiene 0,85 ha.

## Tiempos en el portátil (Ávila-Madrid, 9930 × 6141, 2 repeticiones)

| Escala | Cargar el par | Detectores (fuego, quemado, humo) | Cadena F1 | Cadena F1 + orilla_estricta | `orilla_estricta` sola |
|---|---|---|---|---|---|
| sin escala (60 m/px) | 2,9 s | 1,0 + 1,8 + 0,35 s | 1,9 / 1,6 s | **22,4 / 21,3 s** | 13,6 / 13,9 s |
| registro (12,35 m/px) | 2,7 s | 1,0 + 2,3 + 0,5 s | 2,3 / 2,5 s | **23,0 / 23,9 s** | 14,5 / 14,8 s |

La cadena sin ganchos da exactamente la máscara de la app (`igual_app`), con 1.991.039 px sin escala, como la medida del triaje. El minipc da los mismos píxeles que el portátil.

## Registro y referencias

| Par | L2A del registro | Inliers | Residuo | m/px | Huella | Referencia del quemado |
|---|---|---|---|---|---|---|
| Ávila-Madrid | S2A del 26 jul (`sentinel2/sierra-oeste-2026`) | 1895 | 9,1 m | 12,35 | 4,937–3,488 O, 40,130–40,812 N | EMSR900 AOI02_DEL_M2 + AOI03_DEL_M2 (S2B del 26 jul): 29.788 ha |
| La Mierla | S2C del 21 jul | 4827 | 9,3 m | 24,29 | 3,421–2,696 O, 40,925–41,263 N | EMSR898 AOI01_DEL_M1 (S2 del 21 jul): 26.735 ha |
| Niebla | S2B del 8 ago | 4711 | 6,85 m | 12,79 | 6,841–6,479 O, 37,400–37,577 N | EMSR913 AOI01_DEL_M0 (Legion, 8 ago, 06:43 UTC): 3296 ha |

- En Ávila-Madrid, la referencia solo cubre el oeste de la imagen. Contra las L2A del 26 jul con caja holgada (S2A y S2B), el registro se mueve como mucho **2,9 m** en las esquinas: la extrapolación al este vale.
- En Niebla, la S2A del 8 ago solo cubre el borde oeste y no registra (5 inliers). EMS no tiene producto de Sentinel-2 del 8 ago. DEL_M0 es 4,5 h anterior al paso de Sentinel-2, a las 11:20. Por eso lo que está a ≤ 100 m de DEL_M1 (9 ago) tampoco cuenta como sobra.
- La sobra no cuenta lo que está a ≤ 100 m de otro producto de la misma activación: cualquier fecha de EMSR900, Selas (AOI02_DEL_M0) en La Mierla y DEL_M1 en Niebla.

## Lo que no se hizo

- No se comprobaron los nombres de los embalses: OSM no contestó.
- No se probó la máscara desplazada 20 y 40 m (criterio de R32 para candidatas georreferenciadas). Aquí no hay candidata, solo F1 y `orilla_estricta`, que no usan el mapa.
- No se miraron las costuras del mosaico de Ávila-Madrid.
