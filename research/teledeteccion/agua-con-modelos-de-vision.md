# El agua y el vaso de los embalses con modelos de visión (R33)

R33. Jueves 15 oct 2026, de 11:36 a 16:30, con un workflow repartido entre el portátil y el minipc. [Prototipo, pruebas y resultados](../prototipos/r33-vision-agua/). La investigación hermana, con datos externos, es [R32](agua-con-datos-externos.md). Las dos comparten el criterio, el arnés y las baterías de [`r32-agua-externa/`](../prototipos/r32-agua-externa/).

## En corto

- **En los tres pares oficiales, los modelos casi no cambian el área quemada.** Sin escala / con la escala del registro, sumados a `orilla_estricta` (OE):
  - **Ávila-Madrid.** La orilla marcada lejos de EMS baja de 26,1 / 26,2 ha a 13,1 / 12,1 ha con SAM 2 (`sam2-agua-oscura`) y a 14,4 / 18,0 ha con nuestro clasificador (`clasif_trozo_estricto`). Con GSW (R32), a 3,5 / 6,7 ha.
  - **La Mierla y Niebla.** SAM 2 quita 0 ha: no ve los embalses que tocan el incendio. El clasificador quita poco: en La Mierla deja 1,6 / 0,7 ha de 5,2 / 3,4.
  - Ninguno pierde más del 0,019 % del quemado que la base acierta.
- **Recomendación: hoy no entra ningún modelo de R33.** Para el agua estaban en cola `gsw_quitar` (R32) y `orilla_estricta` (OE, en la versión rápida de R34). Por qué:
  - **No cabe en el tiempo.** En el portátil, con Ávila-Madrid, SAM 2 añade unos 14 s con el modelo cargado (17,5 s en frío), y el clasificador, 20 s.
  - **Cambia el stack**: torch y transformers (841 MB) o scikit-learn.
  - **Aporta poco**: con la imagen situada en el mapa, GSW quita más en 1 s.
- **Pasan la puerta del criterio, pero son frágiles.** `sam2-agua-oscura` no falla en ninguno de 292 casos fuera de muestra (peor 0,37 %), ni `clasif_trozo_estricto` en ninguno de 244 (peor 0,84 %), tampoco en la batería nueva de embalses. Pero con un recorte pequeño junto al agua y con escala, SAM 2 pierde hasta el 7,8 %.
- **Su único hueco propio es el render supuesto sin registro**, donde OE no actúa: allí quitan 76 y 68 ha de orilla en la batería nueva.
- **Ningún modelo da el vaso.** En sequía, F1 marca 13.495 ha en el lecho al descubierto: SAM 2 quita el 0 % y el clasificador, el 5 %.

## 1. La pregunta y cómo se midió

**La pregunta.** ¿Hay un modelo de visión que delimite el agua y el vaso desde los dos JPEG del escenario 1, sin coordenadas, sin conexión y en CPU, también con render supuesto? El modelo solo tiene lo que trae el par: B02, B03, B04, B8A y B12. No hay B08 ni B11.

**El criterio** es el de R32, fijado a las 11:45, antes de ver ningún dato nuevo (R32):

- **La base.** La cadena de F1 de hoy y, con render conocido, también OE. Cada candidata se mide «sola», sobre F1 (el caso del render supuesto), y «sumada» a OE.
- **La puerta.** En cada caso fuera de muestra con incendio (fecha × formato × escala), la candidata pierde como mucho el 1 % del quemado de referencia que la base ya acierta. Se cuentan los casos que fallan, no la media.
  - Baterías fuera de muestra: R16, Madrid (R25), las nubladas de R31 y una nueva de embalses, «lagos».
  - Sierra Oeste es de diseño: cuenta para el beneficio, no para la puerta.
- **El coste.** Desde las 13:15 el tiempo no es puerta: se mide en el portátil. Siguen siendo puerta funcionar sin conexión y ocupar ≤ 1 GB de pesos o datos.
- **El beneficio.** La orilla quitada: lo marcado a más de 100 m del quemado de referencia y a ≤ 60 m del agua de alguna fuente (SCL 6, WorldCover 80 o GSW > 0).

**Lo añadido hoy endurece la puerta.** La batería «oficial» de R32 copia el formato de los pares oficiales: JPEG a 10 m, True Color L2A optimizada y SWIR HighlightCompress. Son 20 escenas y 76 casos con incendio, con escala y sin ella. Los pares oficiales se midieron al final y aparte, solo con lo congelado.

**Las herramientas.** El arnés de R32 (`r32-agua-externa/arnes/arnes.py`) pasa la cadena de F1 con los ganchos de R17 (`r17-orillas/comun.py`, `cadena`). Sin ganchos da la máscara de la app, y la regla identidad da 0 cambios. Las métricas son código propio.

**Lo congelado, antes de medir lo nuevo:**

| Qué | Hora | Huella |
|---|---|---|
| La batería «lagos» (`r32-agua-externa/bateria/bateria.json`) | 13:15 | sha256 17f34fe2… |
| Las reglas de SAM 2 ([`reglas/CONGELADAS.md`](../prototipos/r33-vision-agua/reglas/CONGELADAS.md)) | 14:12 | `candidatas.py` 3b7178d9…; pesos 48c14467… |
| El clasificador v1 y v2 ([`clasificador/CONGELADO.md`](../prototipos/r33-vision-agua/clasificador/CONGELADO.md)) | 14:13 y 14:24 | `modelo.pkl` 761afe40… |
| La medida en «lagos» | 14:45–14:58 | 0 errores |
| El examen en los pares oficiales | 15:20 | los 17 archivos congelados, iguales |

**Las máquinas.** Los modelos y las baterías corrieron en el minipc (torch CPU, compartido con otros agentes). El coste se midió en el portátil (i7-1165G7, 4 núcleos físicos).

## 2. Los modelos

Se revisaron 13 modelos y se probaron 5 en Sierra Oeste, que es de diseño ([`modelos/candidatos.md`](../prototipos/r33-vision-agua/modelos/candidatos.md), con fuentes).

| Modelo | Bandas que pide → las nuestras | Licencia | Pesos | Probado | Resultado |
|---|---|---|---|---|---|
| ml4floods WF2 `rgbi` | B02–B04, B08 → B08←B8A | CC BY-NC 4.0 (pesos) | 31 MB | sí | Descartado: mete en el agua el 16–17 % de El Barraco quemado (16 jul) |
| ml4floods WF2 `bgriswirs` | + B11, B12 → B11←B12 | CC BY-NC 4.0 | 31 MB | sí | Suspende R16: 7 de 48 casos a 60 m. En Tenerife pierde el 5,98 %: su «agua» mide 19.114 ha, es el mar |
| OmniWaterMask base | RGB + NIR | MIT | 531 MB | sí | Descartado: 233 s a 60 m y solo el 7 % de la orilla |
| OmniWaterMask nano | RGB + NIR | MIT | 74 MB | sí | Descartado: mete en el agua el 65 % de El Barraco |
| **SAM 2.1 hiera-tiny**, sembrado con el agua del par | la True Color y unos puntos | Apache-2.0 | 156 MB | sí | **El único que pasa la puerta**, con el filtro B12 < 0,05 (§3) |
| WatNet | 6 bandas con B11 | sin licencia declarada | 14 MB | no | TensorFlow, pide B11 y no tiene licencia |
| DeepWaterMap v2 | 6 bandas Landsat | sin licencia declarada | — | no | TensorFlow 1.x, pide B11 |
| Prithvi-EO-2.0 Sen1Floods11 | HLS con B11 | Apache-2.0 | 1,28 GB | no | Más de 1 GB y pide B11 |
| Dynamic World | 9 bandas L1C | Apache-2.0 | decenas de MB | no | Le faltan 4 de 9 bandas |
| TerraMind 1.0 | 12 bandas | Apache-2.0 | 212 MB–1,5 GB | no | Le faltan 7 de 12 bandas |
| Satlas | RGB (solo el backbone) | Apache-2.0 | 350–500 MB | no | No trae cabeza de agua |
| Clay v1.5 | cualquiera | Apache-2.0 | 5,16 GB | no | Más de 1 GB y sin cabeza de agua |
| ml4floods WF2 `all` | 13 bandas L1C | CC BY-NC 4.0 | 31 MB | no | Le faltan 8 bandas |
| **Clasificador propio** (HistGradientBoosting) | las 5 bandas del par | BSD-3 (scikit-learn) | 587 KB | sí | La v1, por píxel, suspende; la v2, por trozo, pasa (§3) |

Lo que se aprendió de los modelos:

- **Ningún modelo preentrenado da el vaso.** Todos segmentan el agua del día. El lecho al descubierto no es agua para ellos.
- **Sin SWIR confunden el quemado con el agua.** El quemado reciente es oscuro en el visible y en el NIR, como el agua. Por eso caen `rgbi` y OmniWaterMask nano.
- **No tenemos B11.** Para los modelos que lo piden se pone B12. Es un supuesto, y cambia mucho la máscara de `bgriswirs`: IoU de 0,40 frente al B11 real (sin verificar).
- **El coste no cabía.** `bgriswirs` en ONNX tarda 56 s a 20 m con 3864 × 2564 en el portátil (sin verificar). Su ventaja era la velocidad, y aun así suspende la puerta.

## 3. De modelo a regla

Un modelo da una máscara de agua. Para quitar la orilla falsa hace falta una regla que la use. Se probaron varias y se congelaron las mejores antes de mirar «lagos» y los pares oficiales.

### SAM 2: `sam2-agua-oscura`

SAM 2 segmenta lo que se le señala con puntos. Los puntos salen del propio par:

1. **Las semillas.** El agua oscura de la imagen: NDWI(B03, B8A) > 0,2 y B12 < 0,05, erosionada 1 px. Se calcula en la imagen reducida por un factor entero hasta que el lado mayor mide ≤ 1288 px.
2. **Las masas.** Las 12 masas de semilla más grandes, de al menos 30 px. Para cada una, un recorte del doble de su tamaño y 3 puntos interiores.
3. **El agua.** De las máscaras de SAM 2, la de mayor puntuación.
4. **La zona.** El agua de SAM 2 donde además B12 < 0,05. Es el «filtro oscuro».
5. **Los tres pasos de OE con esa zona**, solo a más de 500 m del fuego activo:
   - antes de los trozos, fuera los píxeles a ≤ 60 m de la zona que son oscuros (B8A + B12 < 0,25) o claros (B04 > 0,15);
   - fuera los trozos sin fuego con la mitad o más a ≤ 40 m;
   - el cierre no rellena la zona ni su franja de 40 m.

Los metros van en la escala de los filtros de la app. Sin escala, la app supone 60 m/px.

**El filtro oscuro hace falta.** Sin él, `sam2-agua` (el control) falla en Sierra Oeste el 26 jul: 5 de 36 casos, con hasta el 2,22 %. Ese día SAM 2 llama agua a unas 10.000 ha de quemado oscuro. El quemado es claro en B12 y el agua no, y el filtro lo separa. Se añadió a las 14:08, después de ver ese día de diseño. El umbral es el de las semillas: no se ajustó.

Se congelaron tres: `sam2-agua-oscura` (la recomendada), `sam2-agua-oscura-quitar60` (quita todo lo marcado a ≤ 60 m de la zona) y `sam2-agua` (el control). Quedaron fuera `sam2-vaso`, que falla el formato oficial (Sierra Oeste 26 jul a 10 m: 2,15 %), y `sam2-agua-quitar60`, que pierde ~10 % el 26 jul.

### El clasificador propio: `clasif_trozo_estricto`

Un HistGradientBoosting de scikit-learn, de 587 KB, que separa entre lo que marca F1 la orilla o el vaso del quemado real.

- **Rasgos.** 27 por píxel: las bandas como las ve la app, índices, el agua propia y la vecindad a 2, 6 y 18 px. Los radios van en píxeles porque sin escala no hay metros.
- **Etiquetas.** Orilla o vaso: lo marcado a ≤ 30 m del vaso de GSW y a más de 100 m del quemado de EMS. Quemado: lo marcado dentro de EMS.
- **Entrenamiento.** 2,39 millones de muestras de 13 sitios que no están en ninguna batería: Sierra Oeste (diseño), 9 embalses sin incendio de 2023 y 2025 y 3 incendios de EMS junto a embalses. A 10 y 20 m, sin escala.
- **La v1, por píxel, suspende.** Quita la ladera quemada que llega al agua: falla en 45 de 292 casos (umbral 0,97) y en 14 de 292 (0,99).
- **La v2, por trozo, pasa.** Quita los trozos sin fuego activo a ≤ 500 m con la mitad o más de sus píxeles llamados orilla o vaso con probabilidad ≥ 0,99. Salió del diagnóstico de la v1 en R16, así que R16 no cuenta como fuera de muestra para ella.

## 4. Resultados por batería

### 4.1 La puerta

Casos con incendio que pierden más del 1 %, sobre los casos de la batería, y la peor pérdida. Modo «sola»; la «sumada» da los mismos fallos.

| Batería | OE (referencia) | `sam2-agua-oscura` | `clasif_trozo_estricto` | `sam2-agua` (control) |
|---|---|---|---|---|
| R16 | 0/48 (0,01 %) | 0/48 (0,02 %) | 0/48 (0,54 %)¹ | 0/48 (0,02 %) |
| Madrid (R25) | 0/96 (0,82 %) | 0/96 (0,12 %) | 0/96 (0,74 %) | 0/96 (0,19 %) |
| Nubladas (R31) | 0/12 (0,19 %) | 0/12 (0,11 %) | 0/12 (0,84 %)² | 0/12 (0,11 %) |
| Oficial (formato oficial) | 0/76 (0,25 %) | 0/76 (0,37 %) | 0/76 (0,27 %)² | 0/76 (0,30 %) |
| «Lagos» (la nueva) | 0/48 (0,37 %)³ | 0/60 (0,12 %) | 0/60 (0,06 %) | 0/60 (0,37 %) |
| **Total fuera de muestra** | — | **0 de 292** | **0 de 244** | 0 de 292 |
| Sierra Oeste (diseño) | 0/36 (0,12 %) | 0/36 (0,07 %) | 0/36 (0,60 %) | **5/36 (2,22 %)** |

1. R16 fue el diseño de la v2: no entra en su total.
2. **Matiz de la verificación.** El clasificador se entrenó con la Sierra Oeste. Las nubladas (Sierra Oeste, 20 y 23 ago), las filas de la Sierra en «oficial» y Valmojado y Zarzalejo de Madrid caen en su zona de entrenamiento: no son fuera de muestra en el espacio. Su peor caso, el 0,84 %, es una nublada.
3. OE con render supuesto no actúa (f1/29): son las 48 filas donde actúa. El peor es Sil-A Rúa sin escala.

Fallan las demás: `clasif_trozo` en 6 de 244, `clasif_vaso_estricto` en 14 de 292, `clasif_vaso` en 45 de 292 y `ml4floods-bgriswirs` en 7 de 48 de R16. El recuento sale de `reglas/lagos.py --global`, que solo lee los JSONL.

### 4.2 El formato oficial

La batería «oficial», 19 casos con incendio por fila, sin fallos en ninguna. Peor pérdida y orilla quitada (sola).

| Formato | Escala | OE | `sam2-agua-oscura` | `clasif_trozo_estricto` |
|---|---|---|---|---|
| oficial-10m (JPEG a 10 m) | 10 m | 0,192 %; 26,8 ha | 0,367 %; 177,7 ha | 0,160 %; 193,8 ha |
| oficial-10m | sin escala | 0,014 %; 8,2 ha | 0,022 %; 36,5 ha | 0,064 %; 62,3 ha |
| cb-por-defecto-jpg | 20 m | 0,254 %; 22,4 ha | 0,22 %; 95,1 ha | 0,269 %; 102,3 ha |
| cb-por-defecto-jpg | sin escala | 0,091 %; 9,1 ha | 0,04 %; 25,8 ha | 0,158 %; 38,0 ha |

Sin escala, todas quitan de 3 a 5 veces menos. La app supone 60 m/px y, en una imagen de 10 m, las franjas de 60 y 40 m se quedan en 1 px.

### 4.3 La batería nueva de embalses («lagos»)

Diez sitios, elegidos y congelados por R32 antes de medir: 6 incendios que llegan a la orilla de un embalse, con EMS o EFFIS (Almendra 2025, La Peña 2026, Odelouca 2018, Sil-A Rúa 2025, Tábua 2024 y Touvedo 2025), y 4 embalses en sequía sin incendio (Bornos, Cíjara, Sau y La Viñuela, 2023). Cada uno en 5 formatos y 2 escalas: 100 filas, 60 con incendio. Informe completo: [`reglas/lagos.md`](../prototipos/r33-vision-agua/reglas/lagos.md).

| | OE, como en la app | `sam2-agua-oscura` | `clasif_trozo_estricto` |
|---|---|---|---|
| Puerta, sola / sumada | 0 de 48 | 0 de 60 (0,12 % / 0,06 %) | 0 de 60 (0,06 % / 0,06 %) |
| Incendios: orilla quitada, sola | 244,8 ha | 246,4 ha | 274,0 ha |
| Lo que añade sumada a OE | — | +136,0 ha | +170,2 ha |
| Con render supuesto (12 filas) | 0 | 75,6 ha | 68,4 ha |
| Quemado real perdido | 521,3 ha (443,1 en Sil-A Rúa) | 93,0 ha | 57,0 ha |
| Sequía: quitado, sola / sumada | 701,2 ha | 997,7 / +456,1 ha | 2.264,7 / +1.551,1 ha |
| Sequía: vaso al descubierto quitado (13.495 ha) | 0 % | 0 % | 5 % |
| Sequía: junto al agua de hoy quitado (2.241 ha) | 30 % | 44 % | 69 % |

- **El vaso al descubierto es lo que más sobra.** Son 11.854 ha en Cíjara y 1.559 en Bornos. SAM 2 ve el agua de hoy, no el lecho seco. Con la imagen situada en el mapa, GSW sí lo ve: quita el 70 % de la orilla de las sequías, casi todo este lecho ([R32](agua-con-datos-externos.md)). Esta partición en «agua de hoy» y «vaso» se definió después de ver los datos y solo describe.
- **OE pierde más quemado que las dos**, aunque sigue bajo el 1 %. En Sil-A Rúa pierde 443 ha.
- **La orilla de Sil-A Rúa no la quita nadie**: 983 ha a ≤ 60 m del agua de la SCL. Supuesto sin mirar: la SCL llama agua a sombras del cañón o a quemado oscuro.
- **El control sin filtro** quita 3.986 ha lejos de toda agua en las sequías: en Cíjara, su «agua» mide de 28.000 a 38.700 ha.

### 4.4 El beneficio en las demás baterías

Orilla quitada (ha), sola. Entre paréntesis, lo que añade sumada a OE.

| Batería | OE | `sam2-agua-oscura` | `clasif_trozo_estricto` |
|---|---|---|---|
| R16 | 11,2 | 240,7 | 269,5 (+264,0) |
| Madrid | 100,8 | 205,6 | 188,3 (+115,6) |
| Madrid, con render supuesto | 0 | 46,1 | 24,8 |
| Nubladas | 0,1 | 29,6 | 19,0 (+18,9) |
| Oficial | 66,5 | 335,0 | 396,4 (+342,8) |
| Sierra Oeste (diseño) | 156,2 | 143,9 (+95,4) | 201,1 (+79,6) |
| R22, sin incendio: quitado (de ello, orilla) | 322 (289) | 447,1 (441,8) | 2.572 (2.095) |

**Circularidad.** La orilla se mide también con GSW, y el clasificador aprendió de GSW. Medida solo con la SCL, el clasificador quita 259,6 ha en R16, 99,3 en Madrid y 288,4 en «oficial»; en los incendios de «lagos», 181,0 ha (SAM 2: 221,5; OE: 168,3).

## 5. El examen en los pares oficiales

Lo midió el agente del examen, solo con lo congelado, a las 15:20 ([`r32-agua-externa/examen/FINAL.md`](../prototipos/r32-agua-externa/examen/FINAL.md)). Sumadas a OE, sin escala / con la escala del registro, en ha:

| Par | Qué queda | F1 + OE | + `gsw_quitar` (R32) | + `sam2-agua-oscura` | + `clasif_trozo_estricto` |
|---|---|---|---|---|---|
| Ávila-Madrid | orilla lejos de EMS | 26,1 / 26,2 | 3,5 / 6,7 | 13,1 / 12,1 | 14,4 / 18,0 |
| Ávila-Madrid | marcado sobre el agua (del día y vaso) | 60,4 / 81,7 | 8,0 / 13,8 | 41,1 / 45,2 | 35,4 / 50,3 |
| La Mierla | orilla lejos de EMS | 5,2 / 3,4 | 1,6 / 1,0 | 5,2 / 3,4 | 1,6 / 0,7 |
| La Mierla | marcado sobre el agua | 15,5 / 13,6 | 4,9 / 5,1 | 15,5 / 13,6 | 11,0 / 9,5 |
| Niebla | orilla lejos de EMS | 1,3 / 1,9 | 0,8 / 1,2 | 1,3 / 1,9 | 1,3 / 1,7 |
| Los tres | peor pérdida (sola y sumada) | — | 0,021 % | 0,012 % | 0,019 % |
| — | ¿actúa sin registro? | sí, con render detectado | no | sí | sí |

- **El agua es un falso positivo pequeño en los pares oficiales**: menos del 0,15 % de lo marcado (examen temprano).
- **En La Mierla y Niebla, GSW usa el registro del examen**, que la app aún no podía dar: esas zonas se añadieron después a la biblioteca de referencia.
- **Lo que se seguiría viendo en Ávila-Madrid** es la orilla del Burguillo pegada al área quemada, casi toda a ≤ 100 m de EMS: la ladera quemada que llega al agua.
- **SAM 2 y el clasificador dejan manchas que GSW limpia**: sobre La Aceña sin escala (5,8 ha con SAM 2, 2,7 con el clasificador), junto al Adaja con escala (2,2 ha con SAM 2) y en Ciudad Ducal (1,5 ha con los dos).

### Por qué SAM 2 quita 0 ha en La Mierla y Niebla

El examen y la verificación daban causas distintas. Las dos son ciertas, y juntas explican el resultado:

- **La Mierla.** La regla de las semillas encuentra 18 trozos en la imagen reducida, y solo 3 llegan a los 30 px que pide una masa. No es el tope de 12 masas. Las 3 masas caen en otras aguas de la escena: SAM 2 segmenta 478 ha, 461 de ellas en agua conocida, pero 0 ha en Alcorlo (449 ha) y en Beleña (197 ha), los embalses que tocan el incendio. En el JPEG oficial, su agua turbia o verde tiene un NDWI mediano de −0,006 y 0,118, por debajo del 0,2 de las semillas. Por eso F1 no marca ningún píxel a ≤ 10 px de la zona. Supuesto: la poca semilla de Beleña (26 ha a resolución completa) no llega a 30 px tras reducir y erosionar.
- **Niebla.** Una sola masa, de 98 ha. Las balsas junto al incendio tienen NDWI < 0 y B12 de 0,08 a 0,33: no hay semilla en ellas.
- **Ávila-Madrid.** SAM 2 ve el Burguillo (627 de 780 ha) y Valmayor (615 de 661 ha), pero no Picadas ni La Aceña, y de San Juan solo 53 de 568 ha.

Para que SAM 2 vea esa agua harían falta otras semillas, por ejemplo B12 < 0,05 sin el NDWI. Eso cambia la regla congelada y obliga a repetir la puerta entera.

## 6. La verificación

Un agente distinto intentó refutar R33 de 15:15 a 16:00, con código propio y sin el arnés ([`verificacion/`](../prototipos/r33-vision-agua/verificacion/README.md)).

- **Las cifras se reproducen.** 8 casos de SAM 2 (32 filas: los peores de cada batería, uno con render supuesto, a 10, 20 y 60 m y sin escala) y los 6 peores del clasificador salen iguales a 3 decimales.
- **Lo demás también cuadra.** La identidad da 0 px. SAM 2, inferido otra vez con 4 hilos en vez de 3, da la máscara congelada bit a bit, y el clasificador da lo mismo con 1 y con 8 hilos. `ml4floods-bgriswirs` suspende R16 con las mismas cifras (5,983 % y 3,15 %).
- **Las reglas aguantan perturbaciones a tamaño completo, pero no recortes pequeños.** Fueron 94 pares perturbados en 9 casos. Pérdida de cada regla:

| Perturbación | `sam2-agua-oscura` | `clasif_trozo_estricto` | OE |
|---|---|---|---|
| Humo, ceniza, ceniza negra, sombras, SWIR × 0,7 o True Color × 1,4, a tamaño completo | peor 0,474 % | peor 0,251 % | **1,138 %** con una sombra sintética (Odelouca oficial-10m a 10 m, 197 ha) |
| Recorte de 600 px centrado en el quemado junto al agua (Aragón oficial-10m a 10 m) | **1,705 %** (29,7 ha) | 0,569 % | 0 % |
| Recorte de 300 px (Aragón) | **7,798 %** (22,4 ha) | **1,589 %** | 0 % |
| Recorte de 300 px (Touvedo, cb-por-defecto a 20 m) | **3,463 %** (2,3 ha) | 0 % | **1,215 %** |
| Los recortes de Aragón, sin escala | 0,136 % y 0,543 % | 0,232 % y 0,435 % | 0 % |

- **Lo perdido en hectáreas casi no cambia con el recorte**; lo que cambia es el quemado del recorte, que es el denominador. Con 1000 px Aragón da 0,853 %, y con 1500 px, 0,451 %. Los recortes se centraron en el peor caso a propósito.
- **Lo que quita SAM 2 no siempre es orilla.** En los incendios de «lagos», el 22 % de lo que quita es quemado de referencia (93,0 de 419,9 ha). En Aragón oficial-10m, el 70 % (34,7 de 49,7 ha), y 0 ha son orilla: es agua que la SCL no ve (NDWI mediano 0,31).
- **Corrección a la verificación.** Dice que el peor caso de SAM 2 a tamaño completo es el 0,384 %. Es el del control de Aragón; el peor perturbado es el 0,474 % (Aragón, sombra sobre el quemado). Los dos pasan.

## 7. El coste en el portátil y cómo se lleva sin conexión

**SAM 2** (la verificación, sin red y con 4 hilos; `verificacion/resultados/coste-portatil.jsonl`):

| | 3864 × 2564 (Sierra 16 jul, 5 masas) | 9930 × 6141 (Ávila-Madrid, 6 masas) |
|---|---|---|
| Cargar torch, transformers y los pesos en un proceso nuevo | 3,3–3,5 s | 3,3–3,5 s |
| SAM 2: 1,6 s por masa de agua, hasta 12 masas | 8,2–8,7 s | 9,5–10,5 s |
| Los pasos de la regla | 0,6 s | 4,4 s |
| Lo que añade al análisis: con el modelo cargado / en frío | ≈ 9 / ≈ 12,5 s | **≈ 14 / ≈ 17,5 s** |
| RAM pico del proceso | 1,8 GB | 6,1 GB |

- Con 8 masas (Sierra 26 jul), SAM 2 tarda 12,8–13,5 s. Con 12, se estima en ~20 s.
- Con 4 hilos va mejor que con 8: el portátil tiene 4 núcleos físicos.
- Para comparar, con Ávila-Madrid el análisis entero de la app tarda 12,3–12,8 s con el código de 5960ee2 (f1/36 lo está bajando). GSW de R32 añade 0,7–1,0 s; OE de R31, 9,2 s, y su versión rápida de R34, 0,6 s.

**El clasificador** añade 20,0 s con Ávila-Madrid en el portátil: una sola pasada, con carga de 2 a 3. A 3864 × 2564 tardó de 7,7 a 9,0 s, con el portátil muy cargado. A 2500 × 1546 no se ha medido.

**Cómo se lleva sin conexión:**

- **SAM 2.**
  - Los pesos: `model.safetensors` (155.908.064 B, sha256 48c14467…) y sus 3 json de configuración, en `data/external/r33-vision/pesos-portatil/sam2.1-hiera-tiny/` del portátil. La copia de `pesos/` está truncada (1,36 MB) y no carga.
  - Los paquetes: 25 que el venv de backend no tiene, 841 MB (torch 2.14.1+cpu ocupa 714 MB, y transformers 5.19.0). Su numpy (2.5.2) no es el de backend (2.5.4).
  - Total, unos 1,0 GB: los pesos caben en la puerta de 1 GB; con los paquetes, justo en el límite.
  - Sin red: con `HF_HUB_OFFLINE=1` y `TRANSFORMERS_OFFLINE=1`. Comprobado en un espacio de red vacío (`unshare -rn`): carga los 309 pesos e infiere.
- **El clasificador.** `modelo.pkl`, de 587 KB, es un pickle de scikit-learn 1.9.1 y solo carga con esa versión. Para quitar la dependencia habría que pasar sus 150 árboles a numpy; no está hecho.
- **Las licencias.** SAM 2.1 y transformers, Apache-2.0; torch y scikit-learn, BSD. Los pesos de ml4floods son CC BY-NC 4.0 (no comercial). Las etiquetas del clasificador salen de GSW, de uso libre citando la fuente.

## 8. Dónde entra en el producto

Hay tres sitios posibles:

1. **En el detector** (`BurnedArea.detect`, como OE), con el agua del modelo en los tres pasos. Rompe el presupuesto del resultado básico ([ADR 0007](../../docs/adr/0007-presupuesto-del-resultado-basico.md)): añade 14 s con Ávila-Madrid. **No.**
2. **Como extra** ([ADR 0008](../../docs/adr/0008-extras-en-un-registro.md)), después del resultado básico. Un extra «agua con modelo» volvería a calcular el área quemada con la zona de SAM 2, como hace situar en el mapa ([ADR 0009](../../docs/adr/0009-situar-en-el-mapa-vuelve-a-analizar.md)).
   - Iría detrás de situar en el mapa. Si el registro sitúa la imagen, el agua sale de GSW (f1/40), que quita más y cuesta 1 s, y el extra dice `not_applicable`. Si no la sitúa, actúa.
   - No bloquea el resultado básico, pero tarda unos 15–20 s y pide torch.
   - Es lo que haría falta para cubrir el render supuesto sin registro. **No hoy**: en los pares oficiales solo actuaría en Ávila-Madrid, que ya está situada.
3. **En ningún sitio hoy.** Es la recomendación.

Qué pasa con cada imagen:

| Imagen | Situar en el mapa | OE (f1/29) | GSW (f1/40) | SAM 2 o el clasificador |
|---|---|---|---|---|
| Ávila-Madrid | sí, contra la Sierra Oeste | actúa | actúa: lo que más quita | quitarían menos que GSW: 8–14 ha de orilla lejos de EMS, frente a 20–23 |
| La Mierla | hoy no | actúa | no, hasta ampliar la biblioteca | SAM 2, 0 ha; el clasificador, 5,8–6,4 ha de agua u orilla |
| Niebla | hoy no | actúa: quita 0,2 ha | no, hasta ampliar la biblioteca | SAM 2, 0 ha; el clasificador, 0–0,2 ha |
| Imagen nueva con render detectado y sin registro | no | actúa | no | actuarían; frágiles con recortes pequeños |
| Imagen nueva con render supuesto y sin registro | no | no actúa | no | **su único hueco propio**: 76 y 68 ha de orilla en «lagos» |

Con una imagen nueva y render supuesto, hoy nada quita la orilla. Es un hueco conocido. Cubrirlo pide pagar el coste de SAM 2 o del clasificador, que hoy no compensa.

## 9. Lo que no se pudo comprobar

- **El F1 nuevo.** Todo se midió con el F1 de antes del cambio del ancla. En `origin/main`, ese cambio quitó `_far_from_main_fire` de `burned_area.py`, y `r17-orillas/comun.py:125` la llama: el arnés, `evaluar.py` y el examen fallan con el F1 nuevo. Las cifras pueden moverse; la recomendación no, porque el coste no cambia.
- **Un incendio dentro del vaso**, en la hierba del lecho seco. Ninguna batería lo tiene. El clasificador llama «vaso» al lecho: podría quitar un trozo quemado allí, si está a más de 500 m del fuego activo.
- **El clasificador.** Sin validación por regiones, y sin medir a 2500 × 1546.
- **SAM 2.**
  - A lado 3864 (20 m) no pasó por la puerta.
  - Con 12 masas en el portátil y tras reiniciar el portátil, sin medir.
  - Otras semillas para el JPEG oficial, sin probar.
- **La partición «agua de hoy / vaso»** de «lagos», sin verificar.
- **Los modelos descartados.** El Barraco en el agua de `rgbi` y OmniWaterMask nano, la IoU de B11←B12 y el coste ONNX de `bgriswirs`: sin repetir.
- **La métrica de orilla usa la SCL**, que llama agua a la cicatriz recién quemada: 552 ha en Ávila-Madrid, según el examen temprano. Quizá también a sombras, como en Sil-A Rúa. Los porcentajes de orilla son una cota baja.
- **Sin mirar**: las costuras del mosaico de Ávila-Madrid y la imagen «Wildfires».
- **Los recortes que rompen las reglas** son el peor caso a propósito. No sabemos con qué frecuencia la evaluación traerá uno así.

## 10. Cómo reproducirlo

Cada carpeta del prototipo tiene su README con los comandos y dónde están los datos:

- [`modelos/`](../prototipos/r33-vision-agua/modelos/README.md): los 13 candidatos, la prueba de humo y la puerta de los modelos.
- [`reglas/`](../prototipos/r33-vision-agua/reglas/README.md): las reglas de SAM 2, lo congelado y «lagos».
- [`clasificador/`](../prototipos/r33-vision-agua/clasificador/README.md): el entrenamiento y las dos versiones.
- [`coste-portatil/`](../prototipos/r33-vision-agua/coste-portatil/README.md) y [`verificacion/`](../prototipos/r33-vision-agua/verificacion/README.md): el coste y la verificación.

Las máscaras, los pesos y el venv con torch están en `data/external/r33-vision/` del **minipc**. En el portátil están `venv-portatil` y `pesos-portatil`, que bastan para medir el coste. La puerta en todas las baterías se rehace en cualquier máquina con `python3 research/prototipos/r33-vision-agua/reglas/lagos.py --global`, que solo lee los JSONL.
