# Revisión a fondo de las orillas (R17) y los trozos sueltos (R18) (R29)

R29. Revisión de la madrugada del 15 oct 2026, con Claude, en una sesión interactiva. [Prototipo, pruebas y resultados](../prototipos/r29-revision-reglas/).

## En corto

- **Las dos reglas de la noche, tal como salieron, no aguantan datos nuevos.**
  - R17 (`orilla_de_agua`) toma la ceniza negra por agua. En Aragón pierde el 1,44 % del quemado de EMS. En Sierra Oeste, el 26 jul, quita 170 ha que no son sobrante, por lo mismo con el carbón muy oscuro.
  - R18 (`quitar_sueltos`) borra quemado real en un incendio flojo: en Trancoso, hasta el 13 % (con las métricas de esta revisión; R24 da el 61 % en otro formato).
- **`orilla_v2` aguanta todo lo medido salvo las nubes.** Es R17 con dos cambios: el agua no puede tener NBR de quemado (NBR > −0,2) y las franjas salen de una transformada de distancia.
  - **Madrid**, 8 incendios que nadie había visto, con el criterio fijado antes de mirarlos: 0 de 72 casos pasan del 1 %. El peor pierde el 0,29 %.
  - Los 8 incendios de R16: 0 de 48. El 23 jul, con EMS de la misma imagen: 0,00 %. Con otra ganancia del render: como mucho el 0,37 %. En el control no toca El Barraco.
  - **Pero con nubes falla**: en la escena nublada de Madrid (Vegas de Matute, 13 ago) pierde del 4,4 al 11 %, porque la sombra de una nube es oscura como el agua y no tiene NBR de quemado. El criterio dejaba fuera esa escena, como R25, pero el fallo es real (§9).
  - Y limpia poco fuera de Sierra Oeste: en Madrid quita 172 de 13 054 ha de sobrante. Su valor está en escenas con embalses, como el control del 16 jul (el Burguillo).
  - Su coste ya no crece con el agua: con media escena de mar, menos de 3 s, frente a 9,9 s y 4,9 GB de R17.
- **`sueltos_pequenos` (R18 sin su parte de lejos) pasa en Madrid y falla con quemado flojo.** En Madrid, 0 de 72 (peor, 0,61 %). En R16, 4 de 48: Trancoso y Tenerife, siempre con escala dada de 20 m, hasta el 2,48 %. Con escala dada, borra fragmentos reales de un quemado leve. Sin escala (60 m supuestos, 1 ha = 3 px) no falla en ningún caso medido.
- **Coincide con R24, medido por separado y con otro código:** R17 pierde el 1,44 % en Aragón y la parte «< 1 ha» de R18, el 1,67 % en Trancoso, las mismas cifras.
- **Lo más fuerte de la noche no son R17 ni R18, sino R22 y R19**, las que recomienda R24. En Madrid, que R24 no había visto, quitan el 73 % y el 67 % del sobrante de los incendios sin pasar del 0,35 % de pérdida (§6). R23 recupera quemado, pero añade sobrante: unas 3 ha buenas por cada mala, y en los controles solo empeora.
- **Para F1**: ninguna de las dos revisadas entra tal cual. `orilla_v2` necesita una guarda de nubes que aún no está validada; `sueltos_pequenos`, mejor como atenuación que como borrado, o solo sin escala. Ver §7.

## 1. Cómo se revisó

- **El código**, línea a línea: `r17-orillas/reglas.py`, sus ganchos en `comun.cadena` y `r18-trozos-sueltos/regla.py`. Sus pruebas pasan (19 y 8).
- **Métricas propias**, no las de las sesiones que hicieron las reglas: `evaluar.py` (Sierra Oeste, R16 y las trampas) y, en Madrid, el medidor de R25 (`comparar`), que mide la pérdida igual: lo perdido de lo que la app ya acertaba.
- **Siete variantes** por caso: la app de hoy (`f1`), R17 y R18 tal cual, `orilla_v2`, `sueltos_pequenos` y sus sumas.
- **La cadena con ganchos de R17 es fiel**: sin ganchos da exactamente el detector de F1 en Sierra Oeste (comprobado caso a caso) y en los 176 casos de Madrid (`identidad`, 0 cambios).
- **El criterio se fijó antes de ver Madrid** (15 oct, 03:15): en cada caso con incendio, perder como mucho el 1 %; se cuentan los casos que fallan, no la media. Las escenas que R25 deja aparte (nubes, el día del inicio) quedan fuera, como en R25.

**Qué cuenta como fuera de muestra.** Sierra Oeste es donde se diseñaron R17 y R18. R16 sirvió para encontrar sus fallos, y de ahí salieron las variantes: para ellas ya no es fuera de muestra. Madrid y las trampas no se miraron hasta tener las variantes congeladas.

## 2. Lo que dice el código

- **R17.** El agua propia es `B8A < 0,08` y `B12 < 0,07` en masas de ≥ 1 ha. Junto a ella, lejos del fuego activo (500 m), quita lo oscuro (`B8A + B12 < 0,25`) y lo claro (`B04 > 0,15`) a ≤ 60 m, quita los trozos sin fuego que viven sobre todo a ≤ 40 m del agua, y no deja que el cierre rellene la orilla. Hace lo que dice. Tres riesgos:
  - nada impide que algo muy oscuro que no es agua, como la ceniza, pase por agua (§4);
  - las franjas se hacen desplazando cada píxel de agua por un disco: el coste crece con el agua (9,9 s y 4,9 GB con media escena de mar);
  - R17 no se midió sin escala, el camino más probable del jueves (aquí sí: §3).
- **R18.** Correcta: un trozo sale si es todo «posible», no toca el fuego y es pequeño (< 1 ha) o está lejos (> 1 km) de todo trozo con «probable». Su versión rápida da lo mismo que la tabla completa (lo prueba). Sin escala usa la supuesta de 60 m, así que 1 ha son 3 px y 1 km, 17 px.

## 3–6. Las cifras

Las tablas salen de `python3 research/prototipos/r29-revision-reglas/tablas.py`.

### 3. Sierra Oeste (ya vista; sin el control del 16 jul)

| Variante | Casos > 1 % | Peor caso | Sobrante quitado | Añadido |
|---|---|---|---|---|
| R17 original | 0 de 30 | 0,13 % (24jul, png-lineal, 20 m) | 164 de 5 762 ha | 34,7 ha |
| orilla_v2 | 0 de 30 | 0,12 % (24jul, png-lineal, 20 m) | 95 de 5 762 ha | 18,4 ha |
| R18 original | 0 de 30 | 0,47 % (24jul, png-lineal, sin escala) | 2 113 de 5 762 ha | 0,0 ha |
| sueltos_pequenos | 0 de 30 | 0,45 % (8ago, jpg, 20 m) | 355 de 5 762 ha | 0,0 ha |
| R17 + R18 | 0 de 30 | 0,55 % (24jul, png-lineal, 20 m) | 2 301 de 5 762 ha | 16,1 ha |
| orilla_v2 + sueltos_pequenos | 0 de 30 | 0,49 % (8ago, jpg, 20 m) | 453 de 5 762 ha | 15,7 ha |

El control del 16 jul va aparte: `control_barraco.py` (resultados/control-barraco.txt).

### 4. Los 8 incendios de R16

| Variante | Casos > 1 % | Peor caso | Sobrante quitado | Añadido |
|---|---|---|---|---|
| R17 original | 4 de 48 | 1,44 % (aragon-2026, png-lineal, 20 m) | 307 de 10 775 ha | 1,4 ha |
| orilla_v2 | 0 de 48 | 0,33 % (aragon-2026, png-lineal, 20 m) | 21 de 10 775 ha | 0,2 ha |
| R18 original | 12 de 48 | 13,28 % (trancoso-2025, cb-por-defecto-jpg, sin escala) | 2 776 de 10 775 ha | 0,0 ha |
| sueltos_pequenos | 4 de 48 | 2,48 % (tenerife-2023, cb-por-defecto-jpg, 20 m) | 612 de 10 775 ha | 0,0 ha |
| R17 + R18 | 16 de 48 | 13,28 % (trancoso-2025, cb-por-defecto-jpg, sin escala) | 3 054 de 10 775 ha | 1,2 ha |
| orilla_v2 + sueltos_pequenos | 4 de 48 | 2,48 % (tenerife-2023, cb-por-defecto-jpg, 20 m) | 633 de 10 775 ha | 0,1 ha |

### 5. Las 15 trampas de R22, sin incendio (todo lo marcado sobra)

| Variante | Quita | Añade |
|---|---|---|
| R17 original | 894 de 83 479 ha (1,1 %) | 0,2 ha |
| orilla_v2 | 340 de 83 479 ha (0,4 %) | 0,2 ha |
| R18 original | 19 018 de 83 479 ha (22,8 %) | 0,0 ha |
| sueltos_pequenos | 3 726 de 83 479 ha (4,5 %) | 0,0 ha |
| R17 + R18 | 19 820 de 83 479 ha (23,7 %) | 0,0 ha |
| orilla_v2 + sueltos_pequenos | 4 015 de 83 479 ha (4,8 %) | 0,0 ha |

### 6. Madrid (R25): los datos que nadie había visto

| Variante | Casos > 1 % | Peor caso | Sobrante a > 40 m quitado (incendios) | Sobrante añadido (todas las filas) |
|---|---|---|---|---|
| R17 original | 0 de 72 | 0,90 % (brieva-2026/2026-07-23/cb-por-defecto-jpg@20m) | 474 de 13 054 ha | 0,0 ha |
| orilla_v2 | 0 de 72 | 0,29 % (toledo-2019/2019-07-01/png-lineal@20m) | 172 de 13 054 ha | 0,0 ha |
| R18 original | 0 de 72 | 0,61 % (puentes-viejas-2026/2026-07-21/cb-por-defecto-jpg@20m) | 4 768 de 13 054 ha | 0,0 ha |
| sueltos_pequenos | 0 de 72 | 0,61 % (puentes-viejas-2026/2026-07-21/cb-por-defecto-jpg@20m) | 1 095 de 13 054 ha | 0,0 ha |
| orilla_v2 + sueltos_pequenos | 0 de 72 | 0,61 % (puentes-viejas-2026/2026-07-21/cb-por-defecto-jpg@20m) | 1 265 de 13 054 ha | 0,0 ha |
| R22 trozo_sin_carbon_semilla_cerca | 0 de 72 | 0,35 % (la-mierla-2026/2026-07-21/png-lineal@sin-escala) | 9 564 de 13 054 ha | 0,0 ha |
| R19 trozos_viejos | 0 de 72 | 0,23 % (la-mierla-2026/2026-07-21/png-lineal@sin-escala) | 8 685 de 13 054 ha | 0,0 ha |
| R23 recuperar_borde (añade) | 0 de 72 | 0,00 % (valmojado-2025/2025-07-21/png-lineal@sin-escala) | 0 de 13 054 ha | 3756,2 ha |
| R22 → R19 → R23 | 0 de 72 | 0,35 % (la-mierla-2026/2026-07-21/png-lineal@sin-escala) | 9 707 de 13 054 ha | 1676,8 ha |
| orilla_v2 y después R22 → R19 → R23 | 0 de 72 | 0,37 % (la-mierla-2026/2026-07-21/png-lineal@sin-escala) | 9 878 de 13 054 ha | 1655,2 ha |
| orilla_v2 con la guarda de nubes (después) | 0 de 72 | 0,02 % (brieva-2026/2026-07-24/cb-por-defecto-jpg@sin-escala) | 2 de 13 054 ha | 0,0 ha |

En Madrid, lo que cada una quita en los controles (sin incendio): R17 original 157 ha; orilla_v2 7 ha; R18 original 11 249 ha; sueltos_pequenos 1 038 ha; orilla_v2 + sueltos_pequenos 1 043 ha; R22 trozo_sin_carbon_semilla_cerca 25 024 ha; R19 trozos_viejos 23 267 ha; R23 recuperar_borde (añade) 0 ha; R22 → R19 → R23 25 489 ha; orilla_v2 y después R22 → R19 → R23 25 492 ha; orilla_v2 con la guarda de nubes (después) 1 ha

Identidad (la cadena de R17 sin ganchos) en Madrid: 0 filas con cambios de 176.

**Notas a las tablas.**

- **El control del 16 jul** (`resultados/control-barraco.txt`): ninguna variante quita nada de El Barraco (0,00 % en los 6 casos). Lo que quitan allí es la orilla del Burguillo y manchas sueltas.
- **«Añadido» en Sierra Oeste** (18 ha de `orilla_v2` en 30 casos, 35 ha de R17): al quitar la orilla cambia la referencia del carbón o el ancla de la cercanía, y entra algún trozo que antes salía. Es poco y no se ha separado en real y sobrante.
- **`sueltos_pequenos` por escala:** sus 4 fallos de R16 son todos con escala dada de 20 m. Sin escala, el peor caso es el 0,91 % en R16 y el 0,31 % en Madrid.
- **Las reglas que recomienda R24, en Madrid** (que R24 no tenía), con su banco tal cual:
  - **R22** (`trozo_sin_carbon_semilla_cerca`) y **R19** (`trozos_viejos`) aguantan: 0 de 72, peor 0,35 % y 0,23 %. Quitan el 73 % y el 67 % del sobrante de los incendios, y el 97 % y el 90 % del de los controles. Es lo más fuerte de la noche.
  - **R23** (`recuperar_borde`) no pierde nada, porque solo añade. Pero en Madrid gana 5 477 ha de quemado de referencia a cambio de 1 704 ha de sobrante en los incendios y 1 191 ha en los controles.
  - **R22 → R19 → R23**, con o sin `orilla_v2` delante: 0 de 72, peor 0,35–0,37 %.

## 7. Qué recomiendo para F1

Esto es lo que dicen las cifras:

- **`orilla_v2`, todavía no.** Aguanta en todo salvo con nubes, donde pierde hasta el 11 %. Su beneficio es pequeño: quita el contorno del Burguillo en el control y en torno al 1 % del sobrante en Madrid. Una guarda de escena (si F1 ve nubes, no se aplica) salta en la mitad de los casos, incluido el control del 16 jul, que tiene nubecillas: anularía también el beneficio. La salida es una guarda local (solo el agua lejos de las nubes), sin hacer ni validar (§9).
- **`sueltos_pequenos`, mejor como atenuación.** Como borrado, con escala dada, falla en incendios flojos. Tres salidas:
  1. atenuar en vez de borrar: el área no cambia y el jurado ve menos manchas; pide un nivel nuevo en el contrato (pregunta de R18);
  2. borrar solo sin escala, donde no ha fallado en ningún caso;
  3. no meterla.
- **R17 y R18 tal cual, no.**
- **R22 y R19, sí, con una decisión a la vista**: son las que más limpian y aguantan en Madrid (§6; R27 llega a lo mismo: Toledo pasa de IoU 0,46 a 0,82). Pero R26 encontró que R22 pierde el 2,27 % el 23 jul: quita quemado leve de un incendio joven sin fuego activo. Su pregunta 4 es justo esa: limpiar las escenas sin incendio o no perder quemado leve. Esta revisión ha leído su código (correcto) pero no lo ha medido el 23 jul.
- **R23, con cuidado**: recupera quemado real, pero en Madrid añade 1 ha de sobrante por cada 3 de quemado, y los controles crecen. Si entra, que sea lo último y con su efecto en los controles a la vista.

## 8. Límites

- Madrid se midió con el medidor de R25 y su referencia: EFFIS, un 13 % más grueso que EMS, o EMS de la misma imagen.
- No hay ninguna escena fuera de muestra con humo.
- `sueltos_pequenos` se diseñó viendo Trancoso: su paso por R16 no es fuera de muestra.
- Los tiempos son del minipc y de este portátil, cargados con otras sesiones.
- El control del 16 jul se juzga con El Barraco (las manchas que tocan su fuego), no con EMS, que es de después.

## 9. Después de fijar las variantes

R26 (la revisión de la noche) encontró dos huecos que las variantes no habían visto: el 23 jul, la única fecha con EMS de la misma imagen que nadie usó, y los renders con otra ganancia. R27 añadió la escena nublada de Madrid. Se midieron después de fijar las variantes, sin cambiarlas (`otros_casos.py`, `resultados/otros-casos.jsonl`):

| Casos | `orilla_v2` | `sueltos_pequenos` |
|---|---|---|
| 23 jul, 4 formatos × con y sin escala (EMS AOI01 y AOI02 M0) | 0,00 % en los 8 | 0,12–0,95 % |
| 24 jul, PNG con ganancia 2,0 y 3,0 | 0,00–0,37 % | 0,06–0,15 % |
| 16 jul (control), ganancia 2,0 y 3,0: lo quitado de El Barraco | 0,00 % | 0,00 % |
| Madrid con nubes (Vegas de Matute, 13 ago; R25 la deja aparte) | **4,4–11,0 %** | 0,59–1,03 % |

**La guarda de nubes.** `hay_nubes` usa las firmas de nube del detector de humo de F1 (de agua y de hielo) y no aplica `orilla_v2` si pasan del 0,1 % de la imagen. Solo puede quitarle acción. Pero salta en 9 de los 18 casos de Sierra Oeste (el control del 16 jul tiene nubecillas en una esquina), en 32 de los 48 de R16 y en 76 de los 90 de las trampas: la firma de nube también salta con suelos claros (`resultados/nubes-por-caso.jsonl`). Como guarda de escena anula casi todo el beneficio: en Madrid, `orilla_v2` con la guarda quita 2 ha de sobrante, frente a 172 sin ella (§6). Una guarda local, que solo ignore el agua cercana a una nube, queda por hacer y por validar con escenas nubladas que no se hayan visto.
