# Validación cruzada de las reglas de la noche (R24)

R24. Investigación de la noche del 14 al 15 oct 2026, sin nadie delante. [Prototipo y resultados](../prototipos/r24-validacion/).

## En corto

- **Ninguna regla aguanta, tal cual, todas las escenas nuevas.** Se pasaron las 7 reglas candidatas de R16–R23 sin reajustarlas por 589 casos: los 8 incendios de R16 con su control, las 15 trampas de R22 en julio y agosto, Sierra Oeste y Tres Cantos, y las 3 exportaciones reales del 24 jul. El criterio es el de R05: fuera de muestra, no perder más del 1 % del quemado de la referencia que la cadena de hoy ya detecta.
- **Dos aguantan en todo salvo en un paisaje:** R22 (`trozo_sin_carbon_semilla_cerca`) y R19 (`trozos_viejos`). Fallan solo en Tenerife, sobre suelo volcánico, donde el quemado fresco tiene un B12 de 0,40 y parece cicatriz vieja y suelo sin carbón. Fuera de Tenerife, en los otros 7 incendios, pierden como mucho el 0,48 % (R22) y el 0,22 % (R19).
- **Juntas son lo que más limpia.** R19 + R22 quitan:
  - el 81 % del área quemada marcada en las trampas sin incendio (125.557 de 155.329 ha);
  - el 82 % de lo marcado en los controles de R16;
  - el 89 % del FP de Sierra Oeste fuera de muestra;
  - el 81 % del FP de Tres Cantos.

  En el control del 16 jul con PNG, el área quemada baja de 491 a 255 ha: Las Navas desaparece (de 164 ha quedan 5) y El Barraco se queda. En 5 de los 8 incendios de R16 el IoU sube, por ejemplo en Huelva de 0,64 a 0,81 con PNG a 20 m.
- **Pero juntas rozan el límite en un caso.** En el 2 ago, con `cb-por-defecto-jpg` sin escala, pierden el **1,05 %**: R19 pierde el 0,53 % y R22 el 0,53 %, y lo que pierden casi no se solapa. Es quemado moderado de 9 días, el margen que ya avisó R19. En los otros 35 casos de Sierra Oeste fuera de muestra no pasan del 0,81 %.
- **Las otras no aguantan.**
  - R17 (`orilla_de_agua`) pierde el 1,44 % en Aragón, donde no hay fuego activo: la ceniza negra del cereal (B8A 0,05) cumple su definición de agua.
  - R20 (`trozo_debil`) pierde hasta el 16,8 % en Trancoso, que tiene quemado leve en pasto (dNBR 0,18–0,20).
  - R18 (`quitar_sueltos`) pierde hasta el 61 % en Trancoso, por su parte «a más de 1 km de un probable».
  - Su otra mitad, «< 1 ha y todo posible», que es también la regla de R16, pierde el 1,67 % en Trancoso y el 2,48 % en Tenerife. Medido sobre toda la referencia, en vez de sobre lo detectado, se quedaría en el 0,56 %.
- **R23 (`recuperar_borde`) nunca pierde nada, porque solo añade.** En Sierra Oeste, el 83 % de lo que añade es quemado de EMS y el 1 % es FP. En los incendios de R16 el IoU sube 0,006 de media; en el peor caso baja 0,005. A cambio, los controles sin fuego crecen un 4–5 % de media, y hasta un 20 % en la trampa peor.
- **Recomendación para F1, por este orden**:
  1. R22, después del cierre.
  2. R19, delante de R22. Queda pendiente la pregunta 1: aceptar el 1,05 % del 2 ago en JPEG.
  3. R23, solo si el equipo responde que sí a la pregunta 1 de R23 (el error de área).

  R17, R18 y R20 no entran. La parte «< 1 ha» de R18 solo entraría atenuada, nunca borrada (la pregunta de R18).
- **Coste.** R19 + R22 tardan 0,4 s en la escena entera a 20 m (0,03 s a 60 m) en el minipc compartido. Con R23 y la parte «< 1 ha», 1,0 s.

## 1. Cómo se ha medido

- **Las reglas, sin cambios.** Son copias de los prototipos de la noche (`r16_reglas.py` … `r23_reglas.py`). Cada una lleva un adaptador a la misma firma en [`banco.py`](../prototipos/r24-validacion/banco.py), con los umbrales que dejó su sesión:

| Regla | Sesión | Qué hace | Dónde va |
|---|---|---|---|
| `orilla_de_agua` | R17 | Quita la orilla del agua propia (B8A < 0,08 y B12 < 0,07) lejos del fuego | Dentro de la cadena, con sus tres ganchos (por píxel, por trozo y en el cierre) |
| `quitar_sueltos` | R18 | Quita los trozos todo «posibles» sin fuego que miden < 1 ha o están a > 1 km de un «probable» | Después del cierre |
| `trozos_viejos` | R19 | Quita los trozos con mediana de B8A > 0,18 y de B12 > 0,27 | Después del cierre |
| `trozo_debil` | R20 | Quita los trozos sin fuego con NBR p10 > −0,16 | Después del cierre |
| `trozo_sin_carbon_semilla_cerca` | R22 | Quita los trozos con BAI p90 < 100; de los que tocan una semilla de fuego, deja lo que está a ≤ 500 m | Después del cierre |
| `recuperar_borde` | R23 | Añade el píxel mixto del borde de los trozos de ≥ 30 ha | Después del cierre |
| `trozos_pequenos_posibles` | R16 | Quita los trozos de < 1 ha sin «probable» | Después del cierre |

  Además se miden las dos mitades de R18 por separado: R18p («< 1 ha») y R18l («a más de 1 km»). R18p da lo mismo que la regla de R16 en los 589 casos.
- **La cadena.** Es la de F1 de hoy: `wildfire.inputs.load` y los detectores del registro, como `wildfire analyze`. La copia con los ganchos de R17 da exactamente el detector de F1 cuando no se le pone ningún gancho. Se comprobó en los 3 primeros casos de cada batería y en `test_banco.py`.
- **Las baterías** ([`medir.py`](../prototipos/r24-validacion/medir.py)):

| Batería | Casos | Referencia | FP |
|---|---|---|---|
| `r16-evento`: 8 incendios de R16, el día de EMS (fuera de muestra) | 80 | Quemado de EMS en su dominio (R09, como R16) | En el dominio, a > 40 m del quemado de EMS; fuera, a > 100 m de todo quemado de EMS |
| `r16-control`: su control sin fuego | 80 | — | Todo lo marcado. Aparte, las cicatrices de EFFIS de años anteriores |
| `trampas`: 15 sitios de R22 × julio y agosto | 330 | — | Todo lo marcado |
| `sierra-en`: 16, 24 y 26 jul | 36 | Quemado de EMSR900 de cualquier fecha; el 16 jul, El Barraco (verdad de R22) | A > 100 m de todo EMS y fuera de los incendios ajenos |
| `sierra-fuera`: 29 jul, 2 y 8 ago | 36 | Igual | Igual |
| `tres-cantos`: 13 y 15 ago 2025 | 24 | Perímetro de EFFIS del 12 ago | A > 100 m de todo EFFIS |
| `exportaciones-24jul`: las 3 reales de Copernicus Browser | 3 | Como Sierra Oeste | Igual |

  Los formatos son `png-lineal`, `cb-por-defecto`, su JPEG, a 60 m y a 60 m en JPEG, sin escala y con la real. En Sierra Oeste, Tres Cantos y las trampas también van las bandas en bruto.
- **Las métricas.**
  - Ha de FP quitadas.
  - Ha de referencia perdidas, en % de la referencia que la cadena de hoy ya detecta. Es el criterio de R05 (§4, «(b)»).
  - Como dato aparte, el mismo % sobre toda la referencia: es más laxo donde se detecta poco, como Trancoso (39 %) o Tenerife (5 %).
  - El número de trozos, el ΔIoU en el dominio de EMS (R16) y, en las reglas que añaden, lo añadido.
- **Una sola pasada y sin reajustes.** Cada caso se carga y se detecta una vez. Después se aplica cada regla sola, la secuencia acumulada y la completa sin cada regla. Ningún umbral se tocó. Las variantes nuevas (las mitades de R18, el orden de R18 y las combinaciones) solo cambian qué reglas van juntas y en qué orden.

## 2. Cada regla sola

Peor % perdido de lo detectado y, entre paréntesis, los casos que pasan del 1 %. «FP» es el % del FP de la batería que quita la regla. Cifras de [`tablas.md`](../prototipos/r24-validacion/tablas.md).

| Regla | R16 día de EMS (80) | Sierra fuera (36) | Tres Cantos (24) | Sierra en muestra (36) | FP en trampas | FP en controles R16 | FP en Sierra fuera | ¿Cumple? |
|---|---|---|---|---|---|---|---|---|
| R22 | 29,0 % (10, todos Tenerife) | 0,53 % | 0,06 % | 0,32 % | 71 % | 81 % | 87 % | Sí, salvo Tenerife |
| R19 | 58,1 % (10, todos Tenerife) | 0,53 % | 0,03 % | 0,53 % | 67 % | 58 % | 85 % | Sí, salvo Tenerife |
| R23 (añade) | 0 % | 0 % | 0 % | 0 % | +5 % de área | +4 % de área | — | Sí (no quita) |
| R18p / R16 (< 1 ha) | 2,48 % (6: Tenerife y Trancoso) | 0,45 % | 0,04 % | 0,32 % | 5 % | 6 % | 10 % | No |
| R17 | 1,44 % (5, todos Aragón) | 0,12 % | 0,03 % | 0,19 % | 1 % | 1 % | 3 % | No |
| R20 | 16,8 % (18) | 0,58 % | 0,09 % | 0,55 % | 31 % | 51 % | 48 % | No |
| R18 entera | 61,3 % (20) | 0,45 % | 0,04 % | 0,47 % | 22 % | 51 % | 42 % | No |
| R18l (> 1 km) | 61,2 % (17) | 0,20 % | 0,00 % | 0,39 % | 19 % | 48 % | 39 % | No |

En Sierra Oeste y Tres Cantos cumplen todas, como dijeron sus sesiones. Los fallos salen solo en los incendios de R16, que ninguna sesión usó para ajustar.

**Peor % por incendio de R16** (de lo detectado, en todos sus formatos y escalas):

| Regla | Aragón | Castellón | Evros | Ferreruela | Huelva | Tenerife | Trancoso | Varnavas |
|---|---|---|---|---|---|---|---|---|
| R22 | 0,48 | 0,05 | 0,13 | 0,02 | 0,39 | **29,01** | 0,24 | 0,00 |
| R19 | 0,10 | 0,00 | 0,22 | 0,01 | 0,10 | **58,13** | 0,06 | 0,00 |
| R19 + R22 | 0,48 | 0,05 | 0,35 | 0,02 | 0,39 | **59,31** | 0,30 | 0,00 |
| R18p | 0,14 | 0,38 | 0,17 | 0,02 | 0,07 | **2,48** | **1,67** | 0,01 |
| R17 | **1,44** | 0,00 | 0,00 | 0,00 | 0,04 | 0,00 | 0,00 | 0,03 |
| R20 | 0,16 | 0,47 | 0,49 | 0,05 | 0,19 | **2,80** | **16,82** | 0,01 |
| R18l | 0,00 | 0,10 | 0,06 | 0,00 | 0,00 | **2,83** | **61,23** | 0,00 |

### 2.1 Por qué fallan: lo perdido es quemado de verdad

El diagnóstico ([`diagnostico.py`](../prototipos/r24-validacion/diagnostico.py), [`diagnostico.json`](../prototipos/r24-validacion/diagnostico.json)) mira lo perdido con el dNBR frente al control, las capas de R16, en `png-lineal` a 20 m:

| Caso | Perdido | dNBR mediano | dNBR ≥ 0,27 | B8A / B12 | Lo que es |
|---|---|---|---|---|---|
| Tenerife, R19 | 96 ha | 0,69 | 80 % | 0,22 / 0,40 | Quemado fresco de pinar sobre suelo volcánico. El SWIR del sustrato sube B12 por encima de 0,27, y el NIR por encima de 0,18 |
| Tenerife, R22 | 43 ha | 0,87 | 92 % | 0,20 / 0,40 | El mismo. Con NIR 0,20, el BAI no llega a 100 |
| Trancoso, R20 | 242 ha | 0,20 | 32 % | 0,13 / 0,16 | Quemado leve de pasto: su NBR p10 queda por encima de −0,16 |
| Trancoso, R18l | 19 ha (en el peor caso, 60 m en JPEG, el 61 % de lo detectado) | 0,18 | 15 % | 0,13 / 0,17 | Lo mismo: trozos de quemado leve, todo «posible», lejos del «probable» |
| Aragón, R17 | 147 ha | 0,56 | 91 % | 0,05 / 0,08 | Ceniza negra de cereal y matorral, que cumple la definición de agua propia. No hay fuego activo, así que la guarda de 500 m no actúa |

Las cinco fallan por física, no por ruido de la referencia:

- **R19 y R22** suponen que el carbón fresco es oscuro en el NIR y en el SWIR. Sobre suelo volcánico claro no lo es.
- **R18l y R20** suponen que el quemado real tiene un núcleo «probable». El quemado leve de pasto no lo tiene.
- **R17** supone que lo muy oscuro en B8A y B12 es agua. La ceniza negra también lo es.

Tenerife ya es un fallo de la cadena de hoy: tiene IoU 0,04 y detecta 269 de 5.880 ha. Por eso el % sobre lo detectado se dispara con poco: 96 ha son el 36 % de lo detectado, pero el 1,6 % de EMS.

## 3. Cómo se combinan

**Solapes.** R19 y R22 quitan casi lo mismo en las trampas y en los controles: juntas, 81 % frente a 67 % y 71 %. Lo que pierden del quemado real, en cambio, casi no se solapa:

| Caso del 2 ago | R19 sola | R22 sola | R19 + R22 | + R18p |
|---|---|---|---|---|
| `cb-por-defecto-jpg`, sin escala | 0,53 % | 0,53 % | **1,05 %** | **1,08 %** |
| `cb-por-defecto-jpg`, 20 m | 0,50 % | 0,32 % | 0,82 % | **1,04 %** |
| `cb-por-defecto-60m-jpg` | 0,42 % | 0,44 % | 0,80 % | 0,86 % |

Cada una pierde trozos distintos del mismo quemado de 9 días: R19, los de NIR alto; R22, los de BAI bajo. Por eso las pérdidas se suman.

**Qué aporta R19 si ya está R22.** Sobre todo Las Navas con PNG, el problema que R05 dejó abierto (§7):

| 16 jul (control) | Marcado | Incendios ajenos | Tras R22 | Ajenos quitados por R22 | Tras R19 + R22 | Ajenos quitados por las dos |
|---|---|---|---|---|---|---|
| `png-lineal`, sin escala | 491 ha | 164 ha | 367 ha | 47 ha | **255 ha** | 159 ha |
| `cb-por-defecto-jpg`, sin escala | 1.489 ha | 560 ha | 338 ha | 443 ha | **220 ha** | 556 ha |
| bandas en bruto, 20 m | 483 ha | 177 ha | 394 ha | 46 ha | **268 ha** | 172 ha |

Lo que queda (≈ 250 ha) es El Barraco, que ardía ese día (≈ 166 ha), más ≈ 85 ha de error. Las dos pierden el 0,26–0,32 % de El Barraco.

**R19 + R22 por batería** (peor % de lo detectado, sin escala / con escala):

| Batería | `png-lineal` | `cb-por-defecto` | su JPEG | 60 m | 60 m JPEG | bandas |
|---|---|---|---|---|---|---|
| Sierra fuera | 0,45 / 0,22 | 0,47 / 0,18 | **1,05** / 0,81 | 0,48 | 0,80 | 0,41 / 0,18 |
| Tres Cantos | 0,05 / 0,01 | 0,06 / 0,02 | 0,02 / 0,00 | 0,00 | 0,00 | 0,03 / 0,01 |
| R16 sin Tenerife | 0,31 / 0,09 | 0,32 / 0,09 | 0,36 / 0,22 | 0,19 | 0,41 | — |
| Sierra en muestra | 0,29 / 0,26 | 0,33 / 0,28 | 0,55 / 0,46 | 0,32 | 0,24 | 0,33 / 0,28 |
| Exportaciones reales | analítica PNG 0,41 · básica PNG 0,31 · básica JPEG 0,22 | | | | | |

**El orden.**

- **R19 y R22 se pueden cambiar de orden.** Las dos deciden por trozo entero sobre la misma máscara. Solo R22 deja a veces un trozo partido, junto a una semilla de fuego. Se midió R19 primero.
- **R18 da casi lo mismo al principio que al final.** El 2 ago con JPEG, por ejemplo: 1,38 % frente a 1,39 %.
- **R23 va la última, porque añade.** Si va detrás de las que quitan, no recupera el borde de lo que ellas ya quitaron. Con R19 + R22 delante, en las trampas añade 1.241 ha, frente a 7.882 sola.
- **R17 tiene que ir dentro de la cadena,** antes de los trozos y en el cierre. Por eso es la única que no se puede añadir al final.

**Todas juntas** (R17 + R19 + R22 + R20 + R18): quitan el 86 % del FP de las trampas y el 93 % del de Sierra fuera. Pero pierden el 63 % de lo detectado en Trancoso y pasan del 1 % en 6 de los 36 casos de Sierra fuera de muestra (hasta el 1,44 %). No sirven como paquete.

**Lo que aporta cada una, quitándola del paquete** («todas-sin-RNN» en `tablas.md`). En Sierra fuera, la peor pérdida baja de 1,44 % a:

- 0,93 % sin R19;
- 1,16 % sin R20;
- 1,18 % sin R22;
- 1,41 % sin R18.

En las trampas, R19 es la que más aporta dentro del paquete: sin ella se quita el 77 % en vez del 86 %. Lo que hunde Trancoso es R18l, y R20 después.

## 4. R23, la que añade

| Batería | Añade | Del quemado de la referencia | FP | ΔIoU (R16) |
|---|---|---|---|---|
| Sierra en muestra | 14.680 ha | 12.154 ha (83 %) | 160 ha | — |
| Sierra fuera | 36.761 ha | 29.876 ha (81 %) | 284 ha | — |
| Tres Cantos | 871 ha | 604 ha (69 %) | 63 ha | — |
| R16, día de EMS | 9.987 ha | 5.961 ha (60 %) | 2.514 ha | +0,0055 de media; peor, −0,0046 |
| Controles de R16 | +817 ha (+4,4 %) | — | todo | peor caso +15,6 % |
| 16 jul | +5,4 % | — | — | peor caso +7,3 % |
| Trampas | +7.882 ha (+5,1 %) | — | todo | peor caso +19,8 % |

La condición que puso R23 era ganar IoU y que el control no creciera más del 10 %:

- **IoU:** se cumple de media y casi siempre.
- **Control:** se cumple de media, pero no en el peor caso de los controles pequeños.

El coste que ya señaló R23 sigue ahí: con PNG, el error de área sube 2–3 puntos en muestra. Por eso es una pregunta de qué.

## 5. Recomendación para F1

1. **R22, `trozo_sin_carbon_semilla_cerca`, como paso 6 de `BurnedArea.detect`, después del cierre.**
   - Es lo que más limpia en las escenas sin incendio y en los controles.
   - Cumple en todas las baterías salvo Tenerife.
   - Tarda 0,23 s a 20 m.
2. **R19, `trozos_viejos`, delante de R22.**
   - Quita Las Navas con PNG, que R22 sola deja.
   - Sola cumple en todo salvo Tenerife. Con R22 pasa del 1 % en un caso: el 2 ago, JPEG sin escala, con un 1,05 %.
   - Tarda 0,16 s.
   - Queda abierto.
3. **R23, `recuperar_borde`, al final, con nivel «posible».**
   - Solo si el equipo contesta que sí a la pregunta 1 de R23, sobre el error de área.
   - No pierde nada y recupera mucho borde.
4. **No entran:**
   - **R17.** Confunde ceniza con agua cuando no hay fuego activo.
   - **R20.** Pierde el quemado leve.
   - **R18 tal cual.** Su parte lejana pierde el quemado leve.
   - **La parte «< 1 ha» de R18 (R16).** Solo entra si se atenúa en vez de borrarla, que es la pregunta de R18: así no pierde área y sí limpia lo que se ve. Con R19 + R22 delante, los trozos bajan de 79.053 a 5.835 en las trampas y de 53.043 a 17.486 en Sierra fuera.

**El límite que hay que escribir:** sobre suelo volcánico claro (Canarias), R19 y R22 borran quemado fresco. F1 ya falla ahí (IoU 0,04). Si la imagen del reto es de un paisaje así, conviene desactivarlas.

## 6. Lo que queda sin validar

- **Sin escena con humo fuera de muestra:** no se pudo medir ninguna regla bajo el humo. Lo mismo dijeron R23 y R17.
- **R21** (`cicatrices_anteriores`, escenarios 2–4) no entra en esta validación. No se pedía, y necesita bajar los perímetros de EFFIS y GWIS de cada caja. En las baterías de R16, lo que podría quitar sería como mucho lo marcado sobre cicatrices de EFFIS de años anteriores: 3.074 ha en los días de EMS y 1.096 ha en los controles. R19 + R22 ya quitan 1.037 y 1.070 de esas ha.
- **Las variantes de R18** se midieron como borrado. Atenuar no se puede medir en ha: no cambia el área.
- **Un día por incendio en R16** y una sola Tenerife. «Suelo volcánico» es una hipótesis física con un solo caso.
- **Los tiempos** son del minipc compartido, con la carga de otras sesiones, no del portátil de la final.
- **R27** hace lo mismo con los incendios de Madrid de R25. Sus cifras no están aquí.

## 7. Cómo reproducirlo

Desde la raíz del repo, con `data/external/` de la noche (casos de R16, R22, `r22-trampas/casos-so` y `cb-exportaciones`):

```bash
research/prototipos/r24-validacion/correr.sh          # sierra + trampas y r16 en 2 procesos (~25 min)
cd backend
uv run python ../research/prototipos/r24-validacion/medir.py exportaciones
uv run python ../research/prototipos/r24-validacion/medir.py sierra --casos bandas
cd ../research/prototipos/r24-validacion
python3 tablas.py --incendios --json resumen.json --formatos R19+R22+R18p R19+R22 R19 R22 R18p > tablas.md
python3 tablas.py --sin tenerife-2023 --incendios --formatos R19+R22+R18p R19+R22 R19 R22 R18p > tablas-sin-tenerife.md
cd ../../../backend
uv run python ../research/prototipos/r24-validacion/diagnostico.py tenerife-2023:png-lineal:20.0:R19 …
uv run python ../research/prototipos/r24-validacion/tiempo.py
uv run pytest ../research/prototipos/r24-validacion/test_banco.py -q
```

Las filas, una por caso con todas las variantes, quedan en `data/external/r24-validacion/{sierra,r16,trampas,exportaciones}.jsonl`, fuera de git.
