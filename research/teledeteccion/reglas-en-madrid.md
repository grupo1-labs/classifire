# Las reglas de la noche en los incendios de Madrid (R27)

R27. Investigación de la noche del 14 al 15 oct 2026, sin nadie delante, en el portátil. [Prototipo y resultados](../prototipos/r27-reglas-madrid/).

## En corto

- **En Madrid aguantan, tal cual, todas las reglas de la noche menos R17.** Se pasaron por la batería de R25 (8 incendios de Madrid y su borde, 22 escenas, 4 formatos, con y sin escala: 176 casos) las de R17, R18 (entera y sus dos mitades), R19, R20, R22 y R23, y la de R25. Con esos cuatro formatos ninguna pierde más del 1 % del quemado acertado en ninguna fila: las peores son R20 (0,91 %) y R17 (0,90 %). Pero R17 pasa del 1 % con otros JPEG y con nubes. La de R25, `trozos_claros`, falla con su umbral de 0,11 en su propia muestra de ajuste: el 1,09 % en La Mierla con JPEG sin escala (§2).
- **R19 + R22 es lo que más limpia, y con margen.** Con `png-lineal` a 20 m, lo que sobra a más de 40 m del borde en las escenas con incendio baja de 2.844 a 487 ha (−83 %), y lo marcado en los controles, de 4.513 a 164 ha (−96 %). Pierde 56 ha del quemado acertado (0,14 %). La peor fila pierde el 0,35 % con los cuatro formatos de R25, y el 0,72 % con los otros dos JPEG. Toledo pasa de IoU 0,46 a 0,82, y su error de área de +84 % a −1 %; Loeches, de 0,60 a 0,89 (§3).
- **Madrid no cambia el veredicto de R24: lo refuerza.** R19 y R22 cumplen en un paisaje distinto del de su ajuste: pueblos con teja, rastrojo y pasto. R18 y R20 también cumplen aquí, pero porque en estas escenas no hay lo que las rompe en R24: quemado leve sin núcleo «probable». No las rehabilita (§7).
- **R17 falla dos veces en Madrid.** Con los otros JPEG, en Brieva el 23 jul, el carbón muy negro (B8A 0,03) pasa por agua, como la ceniza de Aragón en R24: pierde el 1,08 %. Y tiene un fallo nuevo, las nubes. En la escena con nubes (Vegas de Matute, 13 ago) pierde del 4,7 al 11,2 % del quemado acertado. Toma por agua 1.483 ha de sombra de nube: ninguna es agua en WorldCover, y su NBR mediano es +0,22. La guarda que prueba R29 (agua con NBR > −0,2) no lo para: el 97 % de esa «agua» la cumple. R19 + R22 pierden ahí como mucho el 0,36 % (§2 y §5.1).
- **`trozos_claros` (R25) sobra si entra R22.** Detrás de R19 + R22 quita 3 ha más en las escenas con incendio y 5 en los controles (PNG a 20 m), y triplica lo perdido (de 56 a 172 ha). Su peor fila sube al 1,35 % (§3).
- **Lo que queda tras R19 + R22 va pegado al incendio o en la orilla.** De las 487 ha, 359 (74 %) están en un trozo que toca el quemado de la referencia, donde no llega ninguna regla por trozo, y 132 ha a menos de 100 m del agua. Por clase de WorldCover: cultivo 176 ha, pasto 176 ha y agua 98 ha (§4).
- **El 24 jul en Sierra Oeste, el caso más probable del jueves, R19 + R22 casi no cambian el área.** Del error que contó el sondeo del 14 oct (379 ha: 271 de pasto y 57 de orilla) quitan 1 ha: va pegado al incendio o en la orilla. Donde sí actúan es en el control del 16 jul: de 478 a 268 ha, sin Las Navas (177 → 5 ha) y con El Barraco entero (§4.1).
- **R23 cuesta poco detrás de R19 + R22.** En Madrid sube la mediana del ΔIoU de +0,007 a +0,019 y añade 215 ha fuera de la referencia con PNG a 20 m. En los controles añade 22 ha sumando todos los formatos; sola, 1.709 ha (§3).
- **Sierra Oeste y Tres Cantos, con la misma batería, dan lo mismo que R24** (§5). Fuera de muestra, cada regla sola cumple (la peor, R20, pierde el 0,67 %). R19 + R22 juntas pasan del 1 % en un solo caso, el mismo que vio R24: el 2 ago con JPEG sin escala, con un 1,27 % (R24 midió un 1,05 %). Con JPEG a 20 m y con el JPEG de 60 m se quedan en el 0,99 %; con PNG, en el 0,54 %.
- **No hay nada que ganar moviendo los umbrales** (§6). R19 está en el filo por los dos lados: un 10 % más agresiva pierde el 1,42 % en Sierra Oeste, y un 10 % más laxa ya no quita Las Navas. R22 aguanta un 20 % más laxa (0,36 %), pero no más agresiva (1,14 %). En Madrid, todas cumplen.
- **Recomendación para F1, la misma que R24:** R22 y después R19 (sus borradores A y B), y R23 al final si el equipo acepta su coste en el error de área. No entran `trozos_claros`, R17, R20 ni R18 tal cual. La parte «< 1 ha» de R18 solo entraría atenuada: en Madrid baja los trozos de 958 a 302 con PNG a 20 m (§7).
- **Coste.** En la escena entera de Sierra Oeste a 20 m, en este portátil compartido, la mediana es 0,14 s para R19 y 0,24 s para R22.

## 1. Cómo se ha medido

- **La batería es la de R25, sin cambios.** [`medir.py`](../prototipos/r27-reglas-madrid/medir.py) importa de `r25-madrid/bateria.py` la carga, la referencia, el dominio y `comparar`, y recorre las mismas listas:
  - `incendios.json`: Madrid y su borde. 9 escenas con incendio y 8 controles de antes. Aparte van 2 escenas del día siguiente al inicio (Valmojado 18 jul, Brieva 21 jul), 2 controles del día del inicio (Loeches 31 jul, La Mierla 16 jul) y 1 escena con nubes (Vegas de Matute 13 ago).
  - `incendios_sierra.json`: Sierra Oeste en muestra (16, 24 y 26 jul) y fuera de muestra (29 jul, 2 y 8 ago), y Tres Cantos 2025, como R05.
- **Formatos**: `png-lineal`, `cb-por-defecto`, su JPEG (`cb-por-defecto-jpg`) y `cb-por-defecto-60m`, sin escala y con la del caso. Sin escala, F1 supone 60 m (`ASSUMED_SCALE_M`): en `cb-por-defecto-60m`, «sin escala» y «60 m» dan lo mismo.
- **Referencia**: el perímetro de EFFIS (fracción ≥ 0,5 del píxel) o, si la escena tiene EMS de la misma adquisición, la verdad de EMS de `r09_ref` en su dominio. Con EMS van La Mierla (21 jul) y Brieva (21 y 23 jul); el resto, con EFFIS. EFFIS es más grueso que EMS (R25, §6). En Sierra Oeste, después del 26 jul, la referencia es la unión de todas las delineaciones de EMS.
- **Dominio**: lo válido, sin lo que está a ≤ 100 m de otro incendio de EFFIS anterior (quemado real, pero ajeno), y con EMS, dentro de su dominio.
- **Métricas**, las de R25 (`comparar`):
  - lo que sobra quitado, a más de 40 m del borde de la referencia (lo de dentro de la franja es ambiguo, R09);
  - lo marcado quitado en los controles (allí todo es error);
  - el quemado de la referencia perdido, en % de lo que el análisis de hoy acierta. Es el criterio del 1 % de R05.

  Además, el IoU, el número de trozos, lo quitado sobre incendios ajenos y lo quitado por clase de WorldCover.
- **Criterio.** Ninguna fila puede perder más del 1 %. Como en R25, la escena con nubes no juzga la regla, pero se informa. Las demás apartadas sí cuentan. Para las reglas de la noche, Madrid entera es fuera de muestra: ninguna sesión la usó. Para `trozos_claros`, Madrid es su muestra de ajuste.
- **Las reglas, tal cual.** [`banco.py`](../prototipos/r27-reglas-madrid/banco.py) es el banco de R24 con sus adaptadores. Carga cada regla de su prototipo en el repo, que es igual al parche del minipc (`git apply -R --check` limpio en los cinco) y a la copia de R24 (salvo un import de R20). Se añaden `trozos_claros` de R25 y su variante a 0,13, la que R25 recomienda si F1 la adopta antes de R24.
  - R17 va dentro de la cadena, con sus tres ganchos; las demás, sobre la máscara final, después del cierre.
  - Las combinaciones siguen el orden de R24: R19 → R22, lo demás detrás y R23 al final, porque añade.
  - R16 no se mide aparte: R24 comprobó que da lo mismo que R18p en sus 589 casos.
- **Cómo se verificó.**
  - La copia de la cadena sin ganchos da exactamente el detector de F1 en los 232 casos.
  - La línea base y `trozos_claros` reproducen las cifras de R25 caso a caso: 0 de 1.624 cifras distintas en 232 casos ([`comprobar.py`](../prototipos/r27-reglas-madrid/comprobar.py)).
  - [`test_banco.py`](../prototipos/r27-reglas-madrid/test_banco.py): 7 pasadas.

Las hectáreas de las tablas que suman todos los formatos cuentan cada escena 8 veces. Por eso, para hablar de hectáreas, se usa `png-lineal` a 20 m.

## 2. Cada regla sola en Madrid

«Peor fila» es el mayor % del quemado acertado que pierde, sin la escena con nubes. «Quitado» suma todos los formatos y escalas. Las columnas de `png-lineal` a 20 m parten de 2.844 ha que sobran a más de 40 m en las escenas con incendio, 4.513 ha marcadas en los controles y 5.696 trozos. Fuente: [`tablas.md`](../prototipos/r27-reglas-madrid/tablas.md).

| Regla | Peor fila % (dónde) | Filas > 1 % | Con nubes % | Sobra > 40 m quitada | Controles quitado | PNG 20 m: sobra queda, ha | Controles queda, ha | Perdido, ha | Trozos |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R17 `orilla_de_agua` | 0,90 (Brieva, JPEG 20 m) | 0 | **11,18** | 3 % | 2 % | 2.732 | 4.379 | 23,7 (0,06 %) | 5.642 |
| R18 `quitar_sueltos` | 0,61 (Puentes Viejas, JPEG 20 m) | 0 | 1,03 | 36 % | 47 % | 1.789 | 2.266 | 64,0 (0,16 %) | 655 |
| R18p (< 1 ha) | 0,61 (Puentes Viejas, JPEG 20 m) | 0 | 1,03 | 9 % | 4 % | 2.523 | 4.201 | 61,4 (0,16 %) | 1.022 |
| R18l (> 1 km de un «probable») | 0,28 (La Mierla, JPEG sin escala) | 0 | 0,24 | 32 % | 45 % | 1.929 | 2.381 | 7,2 (0,02 %) | 2.804 |
| R19 `trozos_viejos` | 0,23 (La Mierla, PNG sin escala) | 0 | 0,31 | 69 % | 86 % | 757 | 724 | 39,0 (0,10 %) | 2.169 |
| R20 `trozo_debil` | 0,91 (Puentes Viejas, JPEG sin escala) | 0 | 0,60 | 43 % | 55 % | 1.296 | 1.634 | 104,8 (0,27 %) | 960 |
| R22 `trozo_sin_carbon_semilla_cerca` | 0,35 (La Mierla, PNG sin escala) | 0 | 0,36 | 75 % | 96 % | 522 | 175 | 55,8 (0,14 %) | 963 |
| R23 `recuperar_borde` (añade) | 0 | 0 | 0 | — | — | 2.844 | 4.513 | 0 | 5.670 |
| R25 `trozos_claros` (0,11) | **1,09** (La Mierla, JPEG sin escala) | **1** | 2,01 | 67 % | 75 % | 812 | 1.376 | 128,4 (0,33 %) | 2.505 |
| R25 `trozos_claros` a 0,13 | 0,12 (Brieva, PNG sin escala) | 0 | 0,83 | 62 % | 64 % | 1.006 | 1.832 | 9,7 (0,03 %) | 3.322 |

- **R22** es la que más quita sola: lo que sobra en Madrid (teja, rastrojo, pasto) es claro y tiene un BAI bajo, y casi ninguna escena tiene fuego activo que lo proteja. Hay fuego en La Mierla con CB por defecto y su JPEG (de 438 a 3.604 px según el formato), en Brieva el 21 jul (2–20 px) y en unos JPEG (2–32 px). En La Mierla pierde del 0,11 al 0,24 %.
- **R19** quita casi lo mismo por otra vía: los trozos claros en el NIR y el SWIR. Sola deja más en los controles (724 ha frente a 175).
- **R18 y R18l** quitan mucho en los controles (47 % y 45 %), porque allí no hay ningún «probable» a menos de 1 km. En Madrid cumplen, pero en Trancoso (R24) R18 borra el 61 % del quemado leve.
- **R20** cumple, pero roza el límite (0,91 %) y en Trancoso pierde el 16,8 % (R24).
- **R17** apenas quita fuera de la orilla: de lo que sobra en la clase «agua» de WorldCover quita 644 de 799 ha, y casi nada más.
- **La escena con nubes.** R17 pierde ahí del 4,7 al 11,2 % según el formato. En `png-lineal` a 20 m, su «agua propia» (B8A < 0,08 y B12 < 0,07, en masas de ≥ 1 ha) ocupa 1.483 ha:
  - ninguna cae en agua de WorldCover y 336 ha caen dentro del perímetro de EFFIS: es sombra de nube;
  - su NBR va de −0,09 a +0,35 (percentiles 10 y 90; mediana +0,22). El agua de los embalses de Sierra Oeste tiene −0,07 (R17).

  La regla borra la «orilla» de esas sombras, que es quemado: 63 ha perdidas, con NBR mediano −0,14. La variante `orilla_v2` de R29 exige al agua un NBR > −0,2 para no tomar la ceniza por agua; el 97 % de esta sombra lo cumple, así que no lo arregla. Una cota por arriba sí lo separaría: el agua da −0,07 y la vegetación en sombra, +0,22. Fuente: [`diagnostico.json`](../prototipos/r27-reglas-madrid/diagnostico.json), `nubes`.
- **`trozos_claros`** falla con su umbral de 0,11 en su propia muestra (lo que ya decía R25). A 0,13 cumple con mucho margen (0,12 %) y quita algo menos (62 % frente a 67 %).

**Peor fila por formato y escala** (% del quemado acertado perdido, sin nubes):

| Regla | PNG sin escala | PNG 20 m | CB sin escala | CB 20 m | JPEG sin escala | JPEG 20 m | 60 m |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R17 | 0,30 | 0,42 | 0,30 | 0,42 | 0,56 | 0,90 | 0,89 |
| R18 | 0,27 | 0,57 | 0,27 | 0,57 | 0,30 | 0,61 | 0,31 |
| R18p | 0,25 | 0,57 | 0,25 | 0,57 | 0,10 | 0,61 | 0,31 |
| R18l | 0,18 | 0,04 | 0,19 | 0,01 | 0,28 | 0,01 | 0,03 |
| R19 | 0,23 | 0,19 | 0,17 | 0,13 | 0,09 | 0,09 | 0,08 |
| R20 | 0,60 | 0,51 | 0,56 | 0,46 | 0,91 | 0,42 | 0,36 |
| R22 | 0,35 | 0,28 | 0,18 | 0,14 | 0,24 | 0,11 | 0,15 |
| R25 (0,11) | 0,25 | 0,65 | 0,20 | 0,19 | **1,09** | 0,18 | 0,16 |
| R25 (0,13) | 0,12 | 0,05 | 0,12 | 0,02 | 0,02 | 0,10 | 0,01 |
| R19 + R22 | 0,35 | 0,28 | 0,27 | 0,18 | 0,26 | 0,14 | 0,15 |

PNG es `png-lineal`; CB, `cb-por-defecto`; JPEG, `cb-por-defecto-jpg`; 60 m, `cb-por-defecto-60m`.

## 3. Juntas: R19 + R22 y lo que se le puede añadir

| Combinación | Peor fila % | Filas > 1 % | Con nubes % | Sobra > 40 m quitada | Controles quitado | PNG 20 m: sobra queda, ha | Controles queda, ha | Perdido, ha | Trozos | Error de área, mediana |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hoy (F1) | — | — | — | — | — | 2.844 | 4.513 | — | 5.696 | +5,2 % |
| R19 + R22 | 0,35 | 0 | 0,36 | 76 % | 98 % | 487 | 164 | 55,8 (0,14 %) | 958 | −1,3 % |
| + R23 | 0,35 | 0 | 0,36 | 76 % | 98 % | 487 (+215 añadidas) | 164 | 55,8 (0,14 %) | 955 | −0,8 % |
| + `trozos_claros` | **1,35** | **1** | 2,04 | 76 % | 98 % | 484 | 159 | 172,4 (0,44 %) | 917 | −1,3 % |
| + R18p | 0,61 | 0 | 1,03 | 77 % | 98 % | 462 | 152 | 100,5 (0,26 %) | **302** | −1,4 % |
| R17 + R19 + R22 + R20 + R18 | 0,97 | 0 | 13,99 | 80 % | 100 % | 352 | 12 | 188,9 (0,48 %) | 181 | −1,7 % |

- **R19 + R22.** En Madrid, R19 añade poco a R22: 35 ha más en las escenas con incendio y 11 en los controles, con PNG a 20 m, sin perder nada más. Su valor está en Sierra Oeste: quita la cicatriz de Las Navas, que R22 deja (R24, §3).
- **`trozos_claros` detrás de R19 + R22** no tiene casi nada que quitar y triplica la pérdida: lo que aún quita es quemado claro. Si entra R22, no hace falta.
- **R23 detrás de R19 + R22** añade sobre todo borde real: con PNG a 20 m, 637 ha dentro de la referencia y 215 fuera (sola, 637 y 476). La mediana del ΔIoU pasa de +0,007 a +0,019, y el error de área se acerca a cero. En los controles, con todo ya limpio, solo tiene 22 ha de borde que crecer (todos los formatos); sola, 1.709 ha.
- **La parte «< 1 ha» de R18** baja los trozos a un tercio (958 → 302) y pierde 45 ha más. Medida como borrado; atenuada no perdería área.
- **Todas las que quitan juntas** se quedan en el 0,97 %, al borde, y fallan en R24 (Trancoso, 63 %).

**Por escena con incendio** (`png-lineal` a 20 m): IoU / error de área %.

| Escena | Ref. | Ref. ha | Hoy | R19 + R22 | + R23 | + R18p |
| --- | --- | --- | --- | --- | --- | --- |
| Valmojado, 21 jul 2025 | EFFIS | 3.092 | 0,852 / +10 | 0,949 / −1 | 0,949 / −1 | 0,949 / −1 |
| Valmojado, 18 jul (día siguiente al inicio) | EFFIS | 3.092 | 0,861 / +5 | 0,937 / −4 | 0,939 / −3 | 0,937 / −4 |
| Loeches, 5 ago 2024 | EFFIS | 756 | 0,595 / +58 | 0,888 / +4 | 0,887 / +5 | 0,888 / +4 |
| Zarzalejo, 4 ago 2020 | EFFIS | 968 | 0,870 / −2 | 0,885 / −4 | 0,886 / −3 | 0,885 / −4 |
| Vegas de Matute, 18 ago 2026 | EFFIS | 1.255 | 0,861 / +7 | 0,925 / 0 | 0,925 / +1 | 0,926 / 0 |
| Vegas de Matute, 13 ago (nubes) | EFFIS | 1.255 | 0,440 / −52 | 0,446 / −54 | 0,462 / −51 | 0,443 / −54 |
| Puentes Viejas, 21 jul 2026 | EFFIS | 861 | 0,613 / −17 | 0,627 / −20 | 0,637 / −17 | 0,632 / −22 |
| La Mierla, 21 jul 2026 | EMS | 25.530 | 0,730 / −17 | 0,729 / −18 | 0,744 / −15 | 0,727 / −18 |
| Brieva, 24 jul 2026 | EFFIS | 3.392 | 0,905 / −3 | 0,918 / −5 | 0,923 / −3 | 0,917 / −5 |
| Brieva, 23 jul | EMS | 2.849 | 0,815 / 0 | 0,815 / 0 | 0,817 / +1 | 0,815 / 0 |
| Brieva, 21 jul (día siguiente al inicio) | EMS | 2.863 | 0,897 / +11 | 0,897 / +11 | 0,899 / +12 | 0,897 / +11 |
| Toledo, 1 jul 2019 | EFFIS | 1.283 | 0,460 / +84 | 0,816 / −1 | 0,820 / +1 | 0,817 / −1 |

Lo que más gana es lo que R25 señalaba como el fallo de Madrid: el área junto a pueblos y secano. En Toledo, Loeches y Valmojado el error de área pasa de +10–84 % a −1–+4 %. Donde apenas ganan (La Mierla, Brieva y Puentes Viejas), lo que sobra va pegado al incendio o en la orilla (§4).

**Lo que se queda fuera de la cuenta.** En La Mierla, R19 + R22 quitan además, fuera del dominio de EMS y dentro del perímetro de EFFIS, entre 24 y 31 ha: el 0,13–0,15 % de lo que se acierta frente a EFFIS en esa escena. En Brieva, nada. Fuente: `diagnostico.json`, `fuera_del_dominio`.

## 4. Lo que queda tras R19 + R22

Con `png-lineal` a 20 m, en las escenas con incendio sin la de nubes, quedan 487 ha a más de 40 m del borde de la referencia ([`diagnostico.json`](../prototipos/r27-reglas-madrid/diagnostico.json), `queda`):

| Escena | Queda, ha | En un trozo que toca la referencia, ha | A ≤ 100 m del agua, ha |
| --- | --- | --- | --- |
| La Mierla, 21 jul | 201,5 | 179,0 | 48,5 |
| Toledo, 1 jul | 88,4 | 64,1 | 3,3 |
| Puentes Viejas, 21 jul | 81,2 | 27,5 | 78,5 |
| Loeches, 5 ago | 27,7 | 27,7 | 0 |
| Las otras 7 | 88,3 | 60,9 | 1,0 |
| **Total** | **487,1** | **359,2 (74 %)** | **131,5 (27 %)** |

- **Lo pegado al incendio** (74 %) es el mismo resto que R20 ya encontró en Sierra Oeste: una decisión por trozo no puede quitar parte del trozo del incendio. Por clase de WorldCover: cultivo 176 ha y pasto 176 ha en total.
- **La orilla** (27 %; 98 ha de clase «agua») es lo único oscuro de lo que sobra. R19 y R22 no la tocan: se parece al carbón. La que queda en Puentes Viejas y La Mierla tiene medianas de B8A 0,05–0,08 y B12 0,08–0,10, y un BAI p90 de unos 400, muy por encima del 100 de R22. Solo R17 la quita, y R17 tal cual no entra (§2 y R24). Si R29 deja una `orilla_v2` que aguante la ceniza y las nubes, este sería su sitio.

Sumando todos los formatos, lo que sobra hoy a más de 40 m en Madrid, por clase, y lo que quitan:

| Clase | Sobra hoy, ha | R19 + R22 quitan | R17 quita |
| --- | --- | --- | --- |
| Cultivo | 20.144 | 18.550 (92 %) | 6 |
| Pasto | 18.800 | 17.076 (91 %) | 352 |
| Urbano | 7.818 | 7.753 (99 %) | 7 |
| Agua | 799 | 14 (2 %) | 644 (81 %) |
| Suelo desnudo, arbolado y matorral | 974 | 815 (84 %) | 29 |

### 4.1 El sondeo del 14 oct, con las reglas

El sondeo del 14 oct repartía lo que marca F1 por su explicación. Copiado sin cambios en [`sondeo-14oct/`](../prototipos/r27-reglas-madrid/sondeo-14oct/) y vuelto a pasar con las reglas por [`sondeo_reglas.py`](../prototipos/r27-reglas-madrid/sondeo_reglas.py) (`png-lineal`, 20 m). Hoy reproduce sus cifras exactas:

| Escena, lo marcado | Hoy | R19 + R22 | R17 + R19 + R22 |
| --- | --- | --- | --- |
| **16 jul (control)**, área quemada | 478 ha | 268 ha | 183 ha |
| — Las Navas 2025 (cicatriz) | 177,5 | 5,0 | 5,0 |
| — El Barraco 2026 (ardía ese día) | 165,9 | 165,5 | 165,5 |
| — Lo que arderá después (dentro de EMSR900) | 58,8 | 58,6 | 5,7 |
| — Agua (orilla) | 36,6 | 36,6 | 5,4 |
| — Pasto y el resto | 39,2 | 2,5 | 1,9 |
| **24 jul**, de más en el dominio de EMS a > 40 m del borde | 379 ha | 378 ha | 346 ha |
| — Pasto | 271,2 | 270,7 | 270,4 |
| — Agua (orilla) | 57,0 | 57,1 | 25,8 |
| — Matorral, arbolado y el resto | 50,8 | 50,5 | 50,3 |
| **24 jul**, fuera del dominio de EMS, sin explicar | 23,6 ha (268 trozos en total) | 22,7 ha (220 trozos) | 21,6 ha (227 trozos) |

- **El 16 jul** R19 + R22 hacen lo que se esperaba: Las Navas desaparece y El Barraco se queda. Queda la orilla del embalse del Burguillo. Lo que «arderá después» también es orilla, sobre todo: R17 quita 53 de sus 59 ha, y R17 solo quita junto al agua.
- **El 24 jul, el día del caso más probable del jueves, apenas cambian nada.** El error que midió el sondeo (271 ha de pasto y 57 de orilla) va en el mismo trozo que el incendio o en la orilla, donde ninguna regla por trozo llega. Es lo mismo que en Madrid (§4) y lo que ya dijo R20. Con R17 la orilla baja de 57 a 26 ha.

Fuente: `data/external/r27-madrid/sondeo_reglas.txt` (fuera de git; se regenera con el script).

## 5. Sierra Oeste y Tres Cantos con la misma batería

Es la lista `incendios_sierra.json` de R25: Sierra Oeste en muestra (16, 24 y 26 jul) y fuera de muestra (29 jul, 2 y 8 ago), y Tres Cantos (13 ago 2025, frente a EFFIS), con los mismos formatos y escalas: 56 casos. Sirve de contraste con R24, que midió lo mismo con su propia referencia: la unión de EMSR900 de cualquier fecha en toda la escena, y El Barraco como referencia del 16 jul. Aquí, en las fechas posteriores al 26 jul, la referencia es la unión de las delineaciones de EMS dentro de su dominio, y el 16 jul es un control sin referencia.

Peor fila, en % del quemado acertado (filas que pasan del 1 %):

| Regla | Sierra en muestra (24) | Sierra fuera de muestra (24) | Tres Cantos (8) | R24, Sierra fuera de muestra |
| --- | --- | --- | --- | --- |
| R17 | 0,06 | 0,14 | 0,03 | 0,12 |
| R18 | 0,34 | 0,51 | 0,03 | 0,45 |
| R18p | 0,34 | 0,51 | 0,03 | 0,45 |
| R18l | 0,07 | 0,21 | 0,00 | 0,20 |
| R19 | 0,28 | 0,65 | 0,00 | 0,53 |
| R20 | 0,51 | 0,67 | 0,05 | 0,58 |
| R22 | 0,63 | 0,64 | 0,01 | 0,53 |
| `trozos_claros` (0,11) | 0,21 | 0,04 | 0,00 | — |
| `trozos_claros` a 0,13 | 0,08 | 0,02 | 0,00 | — |
| R19 + R22 | 0,78 | **1,27 (1)** | 0,01 | **1,05 (1)** |
| R19 + R22 + R18p | 0,80 | **1,30 (2)** | 0,04 | **1,08** |
| Todas las que quitan | **1,10 (1)** | **1,72 (3)** | 0,09 | **1,44** |

- **Las cifras no son las de R24 al céntimo**, porque el denominador es otro: lo acertado dentro del dominio de EMS. Fuera de muestra van 0,1 puntos por encima en R19 y R22. En muestra, R22 sube al 0,63 % (26 jul, JPEG sin escala; R24, 0,32 %) y R19 baja al 0,28 % (R24, 0,53 %). Los fallos son los mismos.
- **El caso que pasa del 1 % es siempre el 2 ago con JPEG.** R19 sola pierde ahí el 0,65 % y R22 sola, el 0,64 %; juntas, 1,27 % sin escala y 0,99 % a 20 m. Lo que pierden casi no se solapa: es el quemado moderado de 9 días que ya describió R19. Por formato, la peor fila de R19 + R22 fuera de muestra es: PNG 0,54 / 0,27 % (sin escala / 20 m), CB 0,57 / 0,22 %, JPEG 1,27 / 0,99 % y 60 m 0,55 %.
- **Tres Cantos** apenas pierde nada con ninguna. R19 + R22 quitan el 85 % de lo que sobra a más de 40 m (931 de 1.090 ha, todos los formatos) y suben la mediana del IoU 0,043.
- **R23** detrás de R19 + R22 sube la mediana del ΔIoU de 0 a +0,016 fuera de muestra en Sierra Oeste, y en Tres Cantos de +0,043 a +0,052.
- **Lo que sobra en Sierra Oeste** cae casi todo fuera del dominio de EMS o en incendios ajenos, que esta batería no separa del quemado real fuera del dominio. Por eso aquí no se mide cuánto limpian en Sierra Oeste: lo midió R24 (R19 + R22 quitan el 89 % del FP fuera de muestra). Sobre incendios ajenos, en muestra, R19 + R22 quitan 3.871 ha sumando todos los formatos; R22 sola, 2.645 ha.

### 5.1 Los otros dos JPEG

`generar_casos.py` hace dos JPEG más que R25 no mide: `jpg` (el render lineal a calidad 85) y `cb-por-defecto-60m-jpg` (la descarga a 60 m, calidad 92 con croma 4:2:0). Se pasaron por las dos listas, sin escala y con escala: 88 casos de Madrid y 28 de Sierra Oeste y Tres Cantos, en archivos aparte para no mezclarlos con las tablas anteriores.

| Regla | Madrid con incendio | Sierra en muestra | Sierra fuera de muestra | Tres Cantos |
| --- | --- | --- | --- | --- |
| R17 | **1,08 (3)** | 0,08 | 0,12 | 0,00 |
| R18 y R18p | 0,52 | 0,37 | 0,54 | 0,04 |
| R19 | 0,55 | 0,14 | 0,53 | 0,00 |
| R20 | 0,58 | 0,51 | 0,74 | 0,06 |
| R22 | 0,37 | 0,59 | 0,65 | 0,00 |
| `trozos_claros` (0,11) | 0,79 | 0,38 | 0,07 | 0,00 |
| R19 + R22 | 0,72 | 0,60 | 0,99 | 0,00 |
| R19 + R22 + `trozos_claros` | **1,13 (1)** | 0,66 | 0,99 | 0,00 |
| R19 + R22 + R18p | 0,77 | 0,62 | **1,06 (2)** | 0,04 |
| Todas las que quitan | **1,26 (6)** | 0,94 | **1,55 (6)** | 0,06 |

Peor fila, en % del quemado acertado (filas que pasan del 1 %). Fuente: `tablas.md`, sección «Los otros dos JPEG».

- **R19 + R22 cumplen, pero en el filo:** 0,99 % el 2 ago con `cb-por-defecto-60m-jpg`. Con JPEG, ese día va del 0,47 % (`jpg` a 20 m) al 1,27 % (`cb-por-defecto-jpg` sin escala).
- **R17 falla en Brieva el 23 jul** con `jpg` a 20 m y con el JPEG de 60 m. Su «agua propia» ocupa 131 ha, ninguna en el agua de WorldCover. Lo que pierde es carbón muy negro: B8A 0,03, B12 0,09 y NBR −0,43. Es el fallo de Aragón (R24). Con PNG pierde ahí 11 ha, por debajo del 1 %. La guarda de `orilla_v2` (agua con NBR > −0,2) debería pararlo, al revés que las nubes. Fuente: `diagnostico.json`, `brieva_jpeg`.

## 6. Sensibilidad de R19 y R22

No es un reajuste: mide cuánto margen tienen sus umbrales. R19 se mueve un ±10 % (su sesión avisa de un precipicio cerca) y R22 un ±20 % del BAI mínimo, que es un ±10 % de distancia al punto del carbón. Quitan más R19 × 0,9 y R22 × 1,2.

Peor fila en % del quemado acertado (filas que pasan del 1 %) / lo quitado, en ha (sobra a > 40 m y controles, todos los formatos). Fuente: `tablas.md`, sección «Sensibilidad».

| Variante | Madrid con incendio | Madrid controles | Sierra en muestra | Sierra fuera de muestra | Tres Cantos |
| --- | --- | --- | --- | --- | --- |
| R19 × 0,9 (más agresiva) | 0,76 / 11.228 | — / 32.715 | **1,33 (3)** / 924 | **1,42 (3)** / 1.338 | 0,01 / 917 |
| R19 × 1,1 | 0,21 / 9.014 | — / 25.124 | 0,13 / 382 | 0,09 / 895 | 0,00 / 476 |
| R22 × 0,8 | 0,29 / 10.608 | — / 32.290 | 0,36 / 875 | 0,28 / 1.239 | 0,00 / 789 |
| R22 × 1,2 (más agresiva) | 0,47 / 11.177 | — / 32.977 | **1,03 (1)** / 939 | **1,14 (1)** / 1.281 | 0,01 / 920 |
| R19 + R22, tal cual | 0,35 / 11.055 | — / 33.152 | 0,78 / 952 | **1,27 (1)** / 1.333 | 0,01 / 931 |
| R19 × 0,9 + R22 × 1,2 | 0,95 / 11.425 | — / 33.292 | **1,92 (8)** / 1.082 | **2,19 (4)** / 1.377 | 0,01 / 945 |
| R19 × 1,1 + R22 × 0,8 | 0,29 / 10.630 | — / 32.637 | 0,39 / 902 | 0,28 / 1.259 | 0,00 / 805 |

- **Madrid aguanta cualquiera de las siete.** Lo que se juega el margen es Sierra Oeste, y siempre en el 2 ago.
- **R19 no tiene margen por ningún lado.** Un 10 % más agresiva pierde el 1,42 % fuera de muestra. Un 10 % más laxa ya no quita nada de Las Navas con PNG: en el control del 16 jul, de 258 ha ajenas a 20 m quita 0, frente a 170 tal cual. Las Navas (B8A ≈ 0,19 y B12 ≈ 0,29, según R19) cae entre los umbrales tal cual (0,18 y 0,27) y un 10 % más altos (0,198 y 0,297). Es la física que avisó R19: una cicatriz de un año y un quemado moderado de nueve días tienen el mismo espectro.
- **R22 tiene margen hacia lo laxo, no hacia lo agresivo.** Con el BAI mínimo a 80 pierde como mucho el 0,36 % y quita un 1–3 % menos en Madrid; a 120 ya pasa del 1 %.
- **R19 × 1,1 + R22 × 0,8 cumple en todo** (0,39 %), y quita siempre un subconjunto de lo que quitan tal cual: comprobado en las 232 filas. Pero pierde lo que justifica R19: con PNG, en el 16 jul, queda Las Navas entera (de lo ajeno quita 4–6 ha, frente a 174–177). No es una salida para la pregunta 1 de R24.

## 7. Frente a R24, y qué entra en F1

| Regla | R24 (R16, trampas de R22, Sierra Oeste, Tres Cantos) | R27 (Madrid) | ¿Entra? |
| --- | --- | --- | --- |
| R22 | Cumple salvo en Tenerife (suelo volcánico) | Cumple: 0,35 % (0,37 % con los otros JPEG). Quita el 75 % de lo que sobra y el 96 % de los controles | **Sí**, la primera (borrador A de R24) |
| R19 | Cumple salvo en Tenerife | Cumple: 0,23 % (0,55 % con los otros JPEG) | **Sí**, junto a R22 (borrador B). Con R22, 0,35 % (0,72 %) |
| R23 | No quita; los controles crecen un 4–5 % | No quita; detrás de R19 + R22, +0,012 de IoU mediano y casi nada en los controles | **Si el equipo acepta** el coste en el error de área (pregunta 1 de R23) |
| `trozos_claros` (R25) | — (R25 la midió en Sierra Oeste y Tres Cantos: cumple) | Falla a 0,11 en su muestra; a 0,13 cumple. Detrás de R19 + R22 no añade nada | **No**, si entra R22 |
| R17 | Falla en Aragón (ceniza) | Falla en Brieva con JPEG (carbón muy negro = agua): 1,08 %. Con nubes (sombra = agua): hasta el 11,2 % | **No** tal cual; esperar a R29 |
| R20 | Falla en Trancoso (quemado leve) | Cumple, al borde: 0,91 % | No |
| R18 entera / R18l | Fallan en Trancoso | Cumplen | No |
| R18p (< 1 ha) | Falla en Trancoso y Tenerife como borrado | Cumple; con R19 + R22, 0,61 % y los trozos a un tercio | Solo atenuada (pregunta de R18) |

- **La pregunta 1 de R24** (¿se acepta que R19 + R22 pasen del 1 % en un caso, el 2 ago con JPEG sin escala?) tiene aquí dos datos más:
  - en Madrid, R19 + R22 no pasan del 0,35 % en ninguna fila (0,72 % con los otros dos JPEG);
  - en Sierra Oeste, con esta batería, el mismo caso da el 1,27 % (sin escala) y el 0,99 % (a 20 m). Solo con JPEG; con PNG no pasan del 0,54 %.

  Recomiendo, como R24, que entren las dos. Si el equipo no acepta ese caso, la alternativa barata es dejar R19 fuera cuando la entrada es JPEG. Sin JPEG, R19 + R22 no pasan del 0,57 % en ninguna fila de Madrid, Sierra Oeste ni Tres Cantos (PNG, que es lo que R05 pide priorizar, 0,54 %), y con JPEG, R22 sola se queda en el 0,65 %.
- **Si el incendio del jueves es Sierra Oeste**, R19 es la que quita Las Navas. **Si es otro de la región**, R22 sola hace casi todo el trabajo.

## 8. Límites

- **La referencia de Madrid es EFFIS en 9 de las 12 escenas con incendio.** Es más gruesa que EMS y no recoge los incendios pequeños: parte de lo que «sobra» es quemado real, y el % perdido se calcula sobre lo que se acierta frente a un perímetro, no frente a un mapa fino.
- **Casi no hay fuego activo en Madrid.** Solo ardían La Mierla (21 jul), que se ve con CB por defecto pero no en render lineal, y, apenas, Brieva (21 jul). La excepción de R22 junto a una semilla de fuego y el filtro del carbón de F1 casi no se probaron aquí.
- **Una sola escena con nubes y ninguna con humo** fuera de Sierra Oeste.
- **Las reglas se midieron como borrado.** La atenuación de R18 no cambia el área y no se puede medir en hectáreas.
- **Sin bandas en bruto** en Madrid: los casos existen (`bandas/`), pero el encargo pedía los formatos del escenario 1. R24 sí las midió en Sierra Oeste.
- **Los tiempos** son de este portátil, compartido con otras sesiones, no del portátil de la final.
- **R29** está revisando R17 y R18 con variantes (`orilla_v2`, `sueltos_pequenos`) que aquí no se midieron. `sueltos_pequenos` es R18p: sus cifras de Madrid están en §2 y §3.

## 9. Cómo reproducirlo

Desde `backend/`, con `data/external/r25-madrid/` de R25 y `research/prototipos/r25-madrid/` (si aún no está en el repo, `banco.py` lo busca en `~/noche/r25/wt/`):

```bash
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista madrid                  # 176 casos, ~5 min
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista sierra                  # 56 casos, ~45 min
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista madrid --sensibilidad
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista sierra --sensibilidad
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista madrid --formatos jpg cb-por-defecto-60m-jpg --sufijo jpeg
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista sierra --formatos jpg cb-por-defecto-60m-jpg --sufijo jpeg
uv run python ../research/prototipos/r27-reglas-madrid/sondeo_reglas.py               # el sondeo del 14 oct, con las reglas
uv run python ../research/prototipos/r27-reglas-madrid/diagnostico.py
uv run --with pytest pytest ../research/prototipos/r27-reglas-madrid/test_banco.py -q
cd ..
python3 research/prototipos/r27-reglas-madrid/comprobar.py
python3 research/prototipos/r27-reglas-madrid/tablas.py --json > research/prototipos/r27-reglas-madrid/tablas.md
```

Las filas, una por caso con todas las variantes, quedan en `data/external/r27-madrid/{madrid,sierra}{,-sensibilidad,-jpeg}.jsonl`, fuera de git.
