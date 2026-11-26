# Los trozos sueltos «posibles» (R18)

R18. Investigación de la noche del 14 al 15 oct 2026, sin nadie delante. [Prototipo y resultados](../prototipos/r18-trozos-sueltos/).

## En corto

- **La regla.** Un trozo de área quemada es **suelto** si cumple dos cosas:
  - es todo «posible», sin un solo píxel «probable», y no tiene fuego activo a 1 px;
  - además, mide menos de **1 ha** o está a más de **1 km** de todo trozo con algún «probable».

  Los trozos sueltos salen del área quemada. Es [`regla.quitar_sueltos`](../prototipos/r18-trozos-sueltos/regla.py), una función pura con pruebas.
- **Cumple el criterio en todas las filas fuera de muestra.** Son 40 filas: 29 jul, 2 y 8 ago y Tres Cantos, en 5 formatos, con escala y sin ella. Quita como mucho el **0,47 %** del quemado de EMS (8 ago, JPEG a 20 m). El límite es el 1 %.
- **Lo que ve el jurado.** Fuera de muestra y con escala, los trozos bajan de 19 385 a 4129 (**−79 %**) y los trozos de error, de 5115 a 420 (**−92 %**). Sin escala bajan un 49 % y un 78 %.
  - En el 24 jul (`png-lineal`, 20 m) quedan 95 trozos de 513.
  - En el control del 16 jul quedan 57 de 288.
- **El área de error.** Fuera de muestra se quita el 54 % del área de error con escala y el 45 % sin ella. En muestra, el 12 % y el 19 %. En muestra pesa menos porque allí el error grande va en trozos con «probable» o pegado a EMS.
- **La histéresis por nivel sola no vale.** «Un "posible" solo se queda si toca un "probable" o el fuego» quita el 72 % del error. Pero pierde hasta el **1,85 %** del quemado fuera de muestra (8 ago, JPEG sin escala): no cumple.
- **Lo que hace cada mitad.**
  - La parte de **1 km** quita error casi puro: pierde el 0,00 % del quemado real con escala. Sin escala pierde como mucho el 0,26 % por caso. Pero apenas reduce el número de trozos (−18 %).
  - La parte de **1 ha** es la que limpia lo que se ve (−76 %). Su coste es salpicadura real dentro de la cicatriz, sin pasar del 0,47 %.
- **Atenuar en vez de borrar** no pierde nada de área. Pero obliga a cambiar el contrato: el área quemada no tiene hoy un nivel bajo. Queda abierto.
- **Coste:** de 0,05 a 0,56 s por escena entera a 20 m, en la máquina compartida. Es la función del prototipo, sin optimizar.

## 1. Cómo se ha medido

- **Cadena.** La de F1 de hoy, con sus detectores en el orden del registro y la carga como el jueves (`wildfire.inputs.load`). Es lo mismo que hace `wildfire analyze`. La regla actúa **después del cierre de 40 m**, sobre la máscara y el nivel finales del área quemada. Un trozo es una componente 8-conexa.
- **Casos.** Los genera `scripts/generar_casos.py` en `data/external/r18-casos/`, a partir de las escenas de `data/external/sentinel2/`. Son las mismas escenas que usan los casos de la aceptación.
  - Formatos: `png-lineal`, `cb-por-defecto`, `cb-por-defecto-jpg`, `jpg` y `cb-por-defecto-60m`.
  - Escala: la dada (20 m o 60 m) y sin escala. Sin escala, los filtros suponen 60 m/px (`ASSUMED_SCALE_M`). Por eso a 60 m las dos filas dan lo mismo, y en las tablas se muestra una.
  - Son 7 fechas × 5 formatos × 2 escalas = 70 filas.
- **Verdad por píxel** (`medir.verdad`). EMS etiqueta y evalúa, y nunca entra en la regla.
  - `real`, en muestra (24 y 26 jul): el quemado de EMS de la misma adquisición, en su dominio (R09).
  - `real`, fuera de muestra (29 jul, 2 y 8 ago): el quemado de cualquier producto y fecha de EMSR900 (`comun.quemado_ems` de R05).
  - `real`, en Tres Cantos 2025, que no tiene EMS: una **verdad aproximada**, dNBR ≥ 0,27 entre el 10 y el 13 ago en las bandas.
  - `borde`: a ≤ 40 m del quemado de EMS dentro del dominio. Es resolución, no error.
  - `ajeno`: dentro del radio de un incendio ajeno conocido (El Barraco 2026, Las Navas y Navaluenga 2025, Navalacruz 2021), como en el sondeo del 14 oct.
  - `error`, en muestra: dentro del dominio a más de 40 m del quemado.
  - `error`, en todas las fechas: fuera del dominio a más de 100 m de todo EMSR900 (`ems.far_from_ems`) y fuera de los ajenos. En Tres Cantos, a más de 100 m de su verdad aproximada.
  - `error`, el 16 jul (control): todo lo que no es ajeno, también lo que arderá días después.
  - `gris`: el resto, como lo cercano a EMS de otra fecha. No cuenta ni como error ni como real.
- **Métricas.**
  - Hectáreas de error quitadas.
  - Hectáreas de real quitadas, como fracción del real que la cadena ve, igual que en R05.
  - Número de trozos antes y después.
  - Número de trozos de error antes y después, contando cada trozo por la clase que tiene más píxeles suyos.
  - El criterio: fuera de muestra, ninguna fila pierde más del 1 % del real.
- **Cómo se evalúa.** `medir.py` guarda una tabla por trozo y fila. `evaluar.py` prueba cada regla sobre esas tablas sin volver a detectar, y escribe `resultados.json`. [`comprobacion.json`](../prototipos/r18-trozos-sueltos/comprobacion.json) confirma que la función final quita exactamente los mismos píxeles en 7 filas reales.

## 2. Cómo son los trozos

Por trozo, el nivel (todo «posible» o con algún «probable»), el tamaño y la clase que más pesa. Es `png-lineal` a 20 m, `descripcion` de `resultados.json`. Cada celda da trozos / ha.

| Fecha | Nivel | Tamaño | Real | Error | Ajeno |
| --- | --- | --- | --- | --- | --- |
| 16 jul (control) | todo posible | < 1 ha | — | 218 / 32,9 | 3 / 0,6 |
| 16 jul (control) | todo posible | ≥ 1 ha | — | 10 / 22,5 | 2 / 7,0 |
| 16 jul (control) | con probable | < 1 ha | — | 39 / 11,2 | — |
| 16 jul (control) | con probable | ≥ 1 ha | — | 13 / 68,1 | 3 / 335,8 |
| 24 jul | todo posible | < 1 ha | 241 / 39,2 | 161 / 16,7 | — |
| 24 jul | todo posible | ≥ 1 ha | 19 / 54,4 | 18 / 155,4 | — |
| 24 jul | con probable | < 1 ha | 25 / 7,0 | 20 / 3,7 | — |
| 24 jul | con probable | ≥ 1 ha | 21 / 13 504,9 | 6 / 498,9 | 1 / 158,2 |
| 8 ago | todo posible | < 1 ha | 1473 / 216,3 | 785 / 109,5 | 51 / 6,0 |
| 8 ago | todo posible | ≥ 1 ha | 78 / 190,2 | 79 / 336,0 | 12 / 192,9 |
| 8 ago | con probable | < 1 ha | 64 / 31,6 | 11 / 4,6 | — |
| 8 ago | con probable | ≥ 1 ha | 148 / 45 020,1 | 7 / 145,0 | — |

Lo que dice la tabla:

- **El error que se ve es pequeño y todo «posible».** Pero lo real también: en el 24 jul y el 8 ago hay **más trozos pequeños reales que de error**. Casi todos son salpicadura dentro de la cicatriz o pegada a su borde.
- **Ningún trozo pequeño todo «posible» tiene fuego.** La condición del fuego solo protege trozos grandes.
- **Lo que separa error de real es la distancia a un «probable».** Un trozo real todo «posible» casi siempre tiene un trozo con «probable» a menos de 1 km: el de la cicatriz. El error suelto (pasto, orillas, cicatrices viejas) suele estar lejos. Lo muestra la parte de 1 km de §3: quita el 49 % del error fuera de muestra y pierde un 0,00 % de real.
- **La distancia al trozo mayor no separa.** «Pequeño y a más de 1 km del trozo mayor» quita casi lo mismo de real que de error: 324 ha frente a 329 en muestra. El incendio tiene más de una zona quemada, y fuera de muestra EMS tiene varias.
- **El error grande** (≥ 5 ha con «probable», p. ej. 498 ha el 24 jul) no es de esta regla. Es pasto, orillas o borde: lo tratan otras R de la noche.

## 3. Las reglas probadas

Cada regla decide por trozo con lo que F1 tiene a mano: nivel, tamaño, fuego y distancias, nunca EMS. Las hectáreas de la regla usan la escala de los filtros (`Scene.filter_scale_m`). Las de las tablas usan el píxel real del caso.

### 3.1 Las cinco que importan

Sumando los 5 formatos. «Real quitado» da el total y, entre paréntesis, el peor caso. Sale de `informe.py resumen …`.

| Regla | Fechas | Escala | Error quitado | Real quitado (máx. por caso) | Trozos | Trozos de error |
| --- | --- | --- | --- | --- | --- | --- |
| `histeresis_nivel` | en muestra | con escala | 924,4 ha (16,0 %) | 870,8 ha (0,80 %; 1,50 %) | 7290 → 1601 (−78 %) | 2297 → 377 (−84 %) |
| `histeresis_nivel` | en muestra | sin escala | 1.327,4 ha (22,2 %) | 1.309,2 ha (1,25 %; 2,45 %) | 11673 → 2359 (−80 %) | 2930 → 369 (−87 %) |
| `histeresis_nivel` | fuera | con escala | 2.940,3 ha (72,4 %) | 3.889,5 ha (0,78 %; 1,29 %) | 19385 → 2866 (−85 %) | 5115 → 242 (−95 %) |
| `histeresis_nivel` | fuera | sin escala | 992,6 ha (60,7 %) | 5.737,0 ha (1,21 %; 1,85 %) | 27932 → 4902 (−82 %) | 1886 → 146 (−92 %) |
| `posible_<1ha` | en muestra | con escala | 268,5 ha (4,6 %) | 282,0 ha (0,26 %; 0,46 %) | 7290 → 2201 (−70 %) | 2297 → 532 (−77 %) |
| `posible_<1ha` | en muestra | sin escala | 98,4 ha (1,6 %) | 113,0 ha (0,11 %; 0,24 %) | 11673 → 6728 (−42 %) | 2930 → 1456 (−50 %) |
| `posible_<1ha` | fuera | con escala | 714,3 ha (17,6 %) | 1.669,0 ha (0,34 %; 0,47 %) | 19385 → 4576 (−76 %) | 5115 → 818 (−84 %) |
| `posible_<1ha` | fuera | sin escala | 131,5 ha (8,0 %) | 679,6 ha (0,14 %; 0,27 %) | 27932 → 15643 (−44 %) | 1886 → 836 (−56 %) |
| `histeresis_>1000m_de_probable` | en muestra | con escala | 536,7 ha (9,3 %) | 3,5 ha (0,00 %; 0,03 %) | 7290 → 6268 (−14 %) | 2297 → 1572 (−32 %) |
| `histeresis_>1000m_de_probable` | en muestra | sin escala | 1.100,8 ha (18,4 %) | 120,8 ha (0,12 %; 0,26 %) | 11673 → 8897 (−24 %) | 2930 → 1169 (−60 %) |
| `histeresis_>1000m_de_probable` | fuera | con escala | 1.974,5 ha (48,6 %) | 13,4 ha (0,00 %; 0,03 %) | 19385 → 15853 (−18 %) | 5115 → 1964 (−62 %) |
| `histeresis_>1000m_de_probable` | fuera | sin escala | 704,0 ha (43,0 %) | 377,0 ha (0,08 %; 0,22 %) | 27932 → 24483 (−12 %) | 1886 → 776 (−59 %) |
| **`union_>1000m_de_probable_o_posible_<1ha`** | en muestra | con escala | 685,0 ha (11,8 %) | 284,1 ha (0,26 %; 0,46 %) | 7290 → 2057 (−72 %) | 2297 → 428 (−81 %) |
| **`union_>1000m_de_probable_o_posible_<1ha`** | en muestra | sin escala | 1.140,7 ha (19,1 %) | 230,2 ha (0,22 %; 0,32 %) | 11673 → 5281 (−55 %) | 2930 → 603 (−79 %) |
| **`union_>1000m_de_probable_o_posible_<1ha`** | fuera | con escala | 2.210,5 ha (54,4 %) | 1.678,5 ha (0,34 %; 0,47 %) | 19385 → 4129 (−79 %) | 5115 → 420 (−92 %) |
| **`union_>1000m_de_probable_o_posible_<1ha`** | fuera | sin escala | 738,1 ha (45,1 %) | 1.018,6 ha (0,22 %; 0,29 %) | 27932 → 14167 (−49 %) | 1886 → 417 (−78 %) |
| `union_>1000m_de_probable_o_posible_<1ha_y_>300m` | en muestra | con escala | 598,5 ha (10,3 %) | 50,7 ha (0,05 %; 0,08 %) | 7290 → 5145 (−29 %) | 2297 → 1072 (−53 %) |
| `union_>1000m_de_probable_o_posible_<1ha_y_>300m` | en muestra | sin escala | 1.124,3 ha (18,8 %) | 167,4 ha (0,16 %; 0,29 %) | 11673 → 7237 (−38 %) | 2930 → 856 (−71 %) |
| `union_>1000m_de_probable_o_posible_<1ha_y_>300m` | fuera | con escala | 2.129,4 ha (52,4 %) | 314,5 ha (0,06 %; 0,16 %) | 19385 → 12809 (−34 %) | 5115 → 950 (−81 %) |
| `union_>1000m_de_probable_o_posible_<1ha_y_>300m` | fuera | sin escala | 729,2 ha (44,6 %) | 670,1 ha (0,14 %; 0,24 %) | 27932 → 19381 (−31 %) | 1886 → 487 (−74 %) |

Todas son «todo posible y sin fuego a 1 px», y cada una añade lo suyo:

- `histeresis_nivel`: nada más. Es la histéresis por nivel que se planteó.
- `posible_<1ha`: además, de menos de 1 ha.
- `histeresis_>1000m_de_probable`: además, a más de 1 km de todo trozo con «probable». Si ningún trozo de la escena tiene «probable», esta parte no actúa, porque no hay ancla.
- **`union_…_o_posible_<1ha`**: además, o lo uno o lo otro. Es la recomendada.
- `…_y_>300m`: la alternativa prudente. Quita lo pequeño solo si está a más de 300 m de un «probable».

### 3.2 Sensibilidad

Son las 76 reglas de `evaluar.REGLAS`, fuera de muestra y con escala. Están todas en `informe.py sensibilidad`; aquí van las vecinas de la recomendada.

| Regla | Cumple 1 % | Peor caso fuera | Error quitado | Real quitado | Trozos quitados |
| --- | --- | --- | --- | --- | --- |
| `posible_<0.5ha` | sí | 0,27 % (8ago_cb-por-defecto-jpg_20m) | 11,9 % | 0,21 % | −69 % |
| `posible_<1ha` | sí | 0,47 % (8ago_jpg_20m) | 17,6 % | 0,34 % | −76 % |
| `todo_<1ha` | sí | 0,50 % (8ago_jpg_20m) | 18,9 % | 0,39 % | −81 % |
| `posible_<2ha` | sí | 0,73 % (8ago_jpg_20m) | 27,1 % | 0,49 % | −81 % |
| `posible_<5ha` | **no** | 1,11 % (8ago_jpg_20m) | 41,2 % | 0,67 % | −84 % |
| `posible_<14px` | sí | 0,79 % (8ago_cb-por-defecto-60m_60m) | 17,6 % | 0,33 % | −73 % |
| `posible_<25px` | sí | 0,97 % (8ago_cb-por-defecto-60m_60m) | 23,9 % | 0,45 % | −78 % |
| `histeresis_>750m_de_probable` | sí | 0,38 % (8ago_jpg_sin-escala) | 51,8 % | 0,01 % | −21 % |
| `histeresis_>1000m_de_probable` | sí | 0,22 % (8ago_jpg_sin-escala) | 48,6 % | 0,00 % | −18 % |
| `histeresis_>1500m_de_probable` | sí | 0,11 % (8ago_jpg_sin-escala) | 41,4 % | 0,00 % | −15 % |
| `union_>750m_de_probable_o_posible_<1ha` | sí | 0,48 % (8ago_jpg_20m) | 56,4 % | 0,34 % | −79 % |
| `union_>1000m_de_probable_o_posible_<0.5ha` | sí | 0,27 % (8ago_cb-por-defecto-jpg_20m) | 52,6 % | 0,21 % | −73 % |
| **`union_>1000m_de_probable_o_posible_<1ha`** | sí | 0,47 % (8ago_jpg_20m) | 54,4 % | 0,34 % | −79 % |
| `union_>1000m_de_probable_o_posible_<2ha` | sí | 0,73 % (8ago_jpg_20m) | 57,2 % | 0,49 % | −82 % |
| `union_>1500m_de_probable_o_posible_<1ha` | sí | 0,47 % (8ago_jpg_20m) | 49,0 % | 0,34 % | −78 % |

- **La meseta es ancha.** Entre 750 m y 1,5 km, el error quitado se mueve 7 puntos y la pérdida de real no cambia.
  - El umbral de tamaño es el que mueve la pérdida: 0,5 ha la deja en 0,27 %, 1 ha en 0,47 % y 2 ha en 0,73 %. Con 5 ha se pasa del 1 %.
  - Se eligen 1 ha y 1 km, en mitad de la meseta y con la mitad del margen del criterio.
- **El tamaño en píxeles no es más robusto.** `posible_<14px` (la MMU de EMS) se acerca al límite a 60 m (0,79 %), porque allí 14 px son 5 ha. El umbral en hectáreas, con la escala de los filtros, se porta igual en todas las resoluciones.
- **Quitar también los pequeños con «probable»** (`todo_<1ha`) quita un 5 % más de trozos y pierde algo más de real. No compensa.

### 3.3 La regla recomendada, caso a caso

`png-lineal` y 60 m (`cb-por-defecto-60m`). Las 70 filas están en `resultados.json`, en `reglas.union_>1000m_de_probable_o_posible_<1ha.por_caso`.

| Caso | Error quitado ha | Error total ha | Real quitado ha | % del real | Ajeno quitado ha | Trozos antes → después | Trozos de error antes → después |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 16jul cb-por-defecto-60m 60m | 15,5 | 86,4 | 0,0 | 0,00 | 0,0 | 48 → 13 | 44 → 9 |
| 16jul png-lineal 20m | 55,3 | 169,7 | 0,0 | 0,00 | 0,6 | 288 → 57 | 280 → 52 |
| 16jul png-lineal sin-escala | 72,6 | 191,9 | 0,0 | 0,00 | 3,2 | 409 → 68 | 387 → 63 |
| 24jul cb-por-defecto-60m 60m | 83,9 | 1.198,4 | 5,0 | 0,07 | 0,0 | 127 → 49 | 45 → 12 |
| 24jul png-lineal 20m | 84,8 | 431,0 | 13,4 | 0,18 | 0,0 | 513 → 95 | 205 → 35 |
| 24jul png-lineal sin-escala | 103,4 | 347,3 | 9,5 | 0,13 | 0,0 | 752 → 243 | 196 → 36 |
| 26jul cb-por-defecto-60m 60m | 10,1 | 1.685,2 | 35,3 | 0,24 | 0,0 | 398 → 191 | 28 → 12 |
| 26jul png-lineal 20m | 20,1 | 195,1 | 41,6 | 0,27 | 0,3 | 1107 → 313 | 194 → 41 |
| 26jul png-lineal sin-escala | 15,9 | 121,4 | 40,8 | 0,28 | 0,1 | 2147 → 1015 | 229 → 56 |
| 29jul cb-por-defecto-60m 60m | 4,0 | 9,7 | 95,8 | 0,24 | 0,0 | 434 → 206 | 6 → 1 |
| 29jul png-lineal 20m | 3,8 | 15,3 | 123,5 | 0,30 | 0,0 | 1449 → 371 | 53 → 13 |
| 29jul png-lineal sin-escala | 2,1 | 19,2 | 74,1 | 0,19 | 0,0 | 2883 → 1384 | 26 → 11 |
| 2ago cb-por-defecto-60m 60m | 100,4 | 124,6 | 34,9 | 0,18 | 0,0 | 267 → 91 | 82 → 9 |
| 2ago png-lineal 20m | 108,2 | 197,8 | 52,9 | 0,26 | 0,0 | 1121 → 140 | 484 → 40 |
| 2ago png-lineal sin-escala | 14,4 | 77,6 | 32,0 | 0,17 | 0,0 | 1677 → 696 | 178 → 37 |
| 8ago cb-por-defecto-60m 60m | 304,9 | 377,6 | 116,3 | 0,30 | 118,1 | 685 → 235 | 155 → 15 |
| 8ago png-lineal 20m | 325,7 | 622,7 | 157,9 | 0,38 | 123,8 | 2708 → 334 | 882 → 42 |
| 8ago png-lineal sin-escala | 41,4 | 132,0 | 110,2 | 0,28 | 2,2 | 4026 → 1694 | 275 → 51 |
| trescantos cb-por-defecto-60m 60m | 123,1 | 145,1 | 0,0 | 0,00 | 0,0 | 81 → 5 | 79 → 3 |
| trescantos png-lineal 20m | 76,4 | 237,5 | 0,7 | 0,05 | 0,0 | 403 → 46 | 385 → 41 |
| trescantos png-lineal sin-escala | 8,2 | 45,1 | 0,5 | 0,03 | 0,0 | 165 → 61 | 132 → 46 |

- **El área total apenas cambia** en las escenas del incendio: del −0,3 % (26 y 29 jul) al −1,5 % (8 ago). En el control del 16 jul baja de 478 a 422 ha (−12 %), y en Tres Cantos, del 0,5 al 6 %.
- **Lo «ajeno» que quita es cicatriz vieja, no El Barraco.** Son las 118–124 ha del 8 ago y los trozos del 16 jul con JPEG sin escala.
  - Están en 40,42–40,45 N y 4,70–4,75 O, que es la cicatriz de Navaluenga 2025, y uno junto a Navalacruz 2021 (`comprobacion.json`).
  - El Barraco (40,444 N, 4,613 O) arde el 16 jul y conserva su área: tiene fuego y «probable».
  - Para este encargo, una cicatriz ajena es falso positivo (R05).
- **A 60 m hay más «error» en muestra** (1198 ha el 24 jul, frente a 431 a 20 m). La franja de 40 m del borde de EMS no llega a un píxel de 60 m, así que no es un error físico nuevo.
- **Sin escala, en una imagen de 20 m**, la regla supone 60 m/px.
  - Así, «1 ha» son 2,8 px reales y «1 km», 333 m reales: quita menos trozos.
  - Aun así, la pérdida no pasa del 0,32 % por caso. Si el mentor da la escala, la regla trabaja como a 20 m.

### 3.4 Miniaturas

En las tres, lo que se queda va en naranja, lo quitado en cian y el fuego en rojo. Son recortes de 900 × 600 px de `png-lineal` a 20 m, en la ventana con más píxeles quitados (`miniaturas.py`).

- 16 jul: el control. En el recorte se quitan los 70 trozos de pasto y matorral, y no queda ninguno.
- 24 jul: de 194 trozos quedan 25.
- 8 ago: de 329 quedan 33. Arriba sale la cicatriz de Navaluenga, y dentro de la cicatriz grande, la salpicadura de islas.

## 4. Recomendación para F1

1. **Añadir la regla como paso 6 de `BurnedArea.detect`**, después del cierre de 40 m: `trozos_sueltos`, con `MIN_HA = 1` y `LEJOS_M = 1000`, en metros de `scene.filter_scale_m`.
   - Se porta `regla._sueltos_rapido`, que con las etiquetas, `bincount` y un árbol k-d no recorre la tabla entera.
   - El árbol k-d va sobre el borde de los trozos con «probable», como `_far_from_main_fire`.
   - Igual que la cercanía, conviene un aviso con lo quitado, p. ej. «412 trozos sueltos (3,1 ha) quitados».
2. **Medirla con los demás filtros de la noche.** Aquí se mide sola sobre la cadena de hoy. Si R17 (orillas) u otra R quita antes parte de esos trozos, el efecto de esta baja, pero no su riesgo.
3. **No usar la histéresis por nivel sola**, ni un tamaño de 5 ha o más: pasan del 1 % fuera de muestra.
4. **Atenuar o borrar** es una decisión de qué. Queda abierto.
   - Atenuar, con nivel «bajo» y contorno punteado, salva el 0,47 % de real que quita la parte de 1 ha.
   - Exige que el área quemada tenga un tercer nivel. El visor ya sabe dibujarlo y ocultarlo (`levelStyle('low')`, interruptor `hideLow`).

## 5. Límites

- **La verdad de fuera de muestra es generosa.** El quemado de EMS de cualquier fecha cuenta como real aunque esa fecha sea posterior. Para el 29 jul y el 2 ago eso infla un poco el real, que es el denominador, y la pérdida relativa sale algo más baja.
- **El 26 jul** usa la escena S2A, como los casos de la aceptación, frente a la verdad de EMS de S2B, del mismo día.
- **El «error» del control del 16 jul** (170 ha a 20 m) es más que las 120–135 ha del sondeo. Aquí cuenta todo lo que queda fuera del radio de los incendios ajenos, también lo que EMS verá quemado después.
- **Tres Cantos usa una verdad aproximada** por dNBR. Su «error» puede incluir quemado leve.
- **«Error» es solo lo que está lejos de EMS** o dentro del dominio a más de 40 m. Lo que cae en la zona gris no cuenta en ningún lado.
- **Escenas sin «probable».** Si nada de la escena es «probable» (un incendio pequeño o débil), la parte de 1 km no actúa y solo salen los trozos de < 1 ha. Ninguna de las 70 filas tiene ese caso: está cubierto solo por la prueba `test_sin_ningun_probable_la_parte_de_lejos_no_actua`.
- **Sin probar** con las escenas nuevas de R16 y R22. Eso le toca a R24, con la función de `regla.py`.
- **Coste:** 0,05–0,56 s por escena entera a 20 m, en una máquina compartida con otras 7 sesiones (`comprobacion.json`). El presupuesto es de 10 s: hay que medirlo en el portátil de la final dentro de la cadena.

## 6. Cómo reproducirlo

Desde `backend/`, con los datos de `data/external/`:

```bash
# Los casos (≈ 1 min por escena; van a data/external/r18-casos/)
for par in sierra-oeste-2026/2026-07-16_S2A:sierra-oeste-2026-07-16 sierra-oeste-2026/2026-07-24_S2C:sierra-oeste-2026-07-24 \
           sierra-oeste-2026/2026-07-26_S2A:sierra-oeste-2026-07-26 sierra-oeste-2026/2026-07-29_S2B:sierra-oeste-2026-07-29 \
           sierra-oeste-2026/2026-08-02_S2A:sierra-oeste-2026-08-02 sierra-oeste-2026/2026-08-08_S2B:sierra-oeste-2026-08-08 \
           tres-cantos-2025/2025-08-13_S2B:tres-cantos-2025-08-13; do
  (cd .. && uv run scripts/generar_casos.py data/external/sentinel2/${par%%:*} data/external/r18-casos/${par##*:})
done
uv run python ../research/prototipos/r18-trozos-sueltos/medir.py      # ≈ 30 min con 2 procesos (--fechas …)
uv run python ../research/prototipos/r18-trozos-sueltos/evaluar.py    # segundos; escribe resultados.json
python3 ../research/prototipos/r18-trozos-sueltos/informe.py resumen "union_>1000m_de_probable_o_posible_<1ha"
uv run python ../research/prototipos/r18-trozos-sueltos/comprobar.py  # la función final en 7 filas reales
uv run --with pytest pytest ../research/prototipos/r18-trozos-sueltos/test_regla.py
```

La primera vez, `medir.py` rasteriza todo EMSR900 en cada malla (≈ 2 min) y lo guarda en `data/external/r18-resultados/cache/`.
