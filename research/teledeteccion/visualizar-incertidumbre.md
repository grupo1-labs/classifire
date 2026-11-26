# R11 · Mostrar la incertidumbre en entornos críticos

Fecha: 12 oct 2026. Destino: F1 (visor) y F2 (mapa). Prototipo: [`r11-incertidumbre/`](../prototipos/r11-incertidumbre/).
Investigación R11.

Las claves entre acentos graves se refieren a [`resultados.json`](../prototipos/r11-incertidumbre/resultados.json). **[comprobado]** significa ejecutado sobre los datos locales. **[literatura]** remite a una fuente leída. **[hipótesis]** es una propuesta pendiente de validar con usuarios o con más escenas.

## 1. En corto

- **[hipótesis]** **Tres patrones bastan**: niveles discretos en cada detección (§5.1), un borde difuso con la cifra en horquilla (§5.2) y "lo que no vemos" pintado como capa propia (§5.3). Los tres usan la misma gramática visual: **el color dice qué es y la trama o el trazo dicen cuánto nos fiamos**. Lo demás va en un panel a demanda.
- **[comprobado]** **El error del área quemada está en el borde.** Una banda de ±1 px (20 m) alrededor del perímetro que dibujamos contiene el **49–64 %** de los errores frente a EMS y solo el **21–28 %** del área detectada. A ±2 px (40 m) son el **69–82 %** de los errores en el **35–47 %** del área. Con JPEG el error está más repartido: el **32–45 %** a ±1 px. Clave: `A_banda_de_borde`.
- **[comprobado]** **La puntuación hay que validarla antes de pintarla.** Un NBR más negativo **no** es más fiable: el tramo [−0,4, −0,25) tiene una pureza de **0,98–0,99**, el tramo [−1, −0,4) solo de **0,91–0,95** y el tramo [−0,25, −0,1) de **0,72–0,89**. Por eso salen dos niveles de área quemada y no una rampa continua. Clave: `B_pureza_nbr`.
- **[comprobado]** **En fuego activo, el recorte a 255 es el nivel bajo, no el alto.** En VIIRS, "saturado" significa confianza alta. En nuestros 8 bits, en las escenas de control, el **79 % (PNG) y el 84 % (JPEG)** de los píxeles que son fuego solo por B12 = 255 caen fuera de EMS. La semilla física cae fuera un **0–2 %** y el crecimiento un **29 % y un 65 %**. Clave: `C_fuego_niveles.control_totales`.
- **[comprobado]** **El JPEG no estropea la semilla, estropea lo que la rodea.** Con JPEG, ninguna semilla física cae fuera de EMS (0 de 332 px en los controles), pero el crecimiento sí, el 65 %. La regla no es "todo un nivel menos", sino que **con JPEG el crecimiento pasa a bajo**.
- **[comprobado]** **La horquilla del área solo tiene sentido sobre una máscara limpia.** El 24 jul con PNG, ±1 px da 15.876 ha (9.744–24.835, −39 % / +56 %) con la máscara ingenua, y 19.147 ha (15.804–23.016, −17 % / +20 %) tras un cierre de 40 m y quitar los grupos de menos de 0,56 ha. Una horquilla muy ancha avisa de que la máscara está fragmentada. Clave: `E_ejemplo_24jul_png`.
- **[literatura]** Los servicios operativos ya hacen esto: FIRMS da **tres clases** (low, nominal y high) y avisa de que no existe un umbral óptimo; GOES mezcla nivel y causa en sus categorías ("saturated", "cloud contaminated"); EMS dibuja polígonos **"Not Analysed"** y escribe en el mapa *"Due to dense smoke, the burnt area delineation is not complete"*.
- **[literatura]** Para dibujarlo, MacEachren et al. (2012) encuentran que **la difuminación y la posición son las variables más intuitivas**. El valor y la disposición (tramas) también funcionan. **La saturación del color, la opción típica, sale de las peores.**
- **[comprobado]** Cuesta poco: la banda de borde con morfología tarda **0,11 s** y los niveles de fuego **0,07 s** en una escena de 3864 × 2564 px. La versión con transformada de distancia tardaría 0,72 s. Medido en un Ryzen 7 5700X, no en el portátil de la demo. Clave: `D_coste`.

## 2. Qué incertidumbre tenemos

Es el inventario de lo que ya han medido las otras investigaciones. Cada fila se resuelve con uno de los patrones de §5.

| Fuente | Qué afecta | Tamaño medido | De dónde | Patrón |
|---|---|---|---|---|
| Puntuación del detector | Cada píxel de fuego y de quemado | Ordena, pero no es una probabilidad (`GLOSSARY.md`) | F0 | §5.1 |
| Recorte (B12 = 255) | Fuego activo: si arde y cuánto | Es la principal fuente de fuego falso con 8 bits (§3.3). La FRP se queda en una cota: el 78–87 % de la estimada está en píxeles saturados | R01, R03, R05 | §5.1 y cifra con "≥" |
| Entrada en JPEG | Todo, y sobre todo la extensión del fuego | Frente al PNG, IoU de fuego **0,38** y de quemado **0,57**; NBR ±0,07. La semilla física aguanta (§3.3) | R01, R12 | §5.3 (ficha) y el crecimiento a bajo |
| Borde del área quemada | Perímetro y hectáreas | Entre el 46 y el 49 % de los FP de quemado son de borde (R05); aquí, entre el 49 y el 64 % del error está a ±1 px | R05, §3.1 | §5.2 |
| Humo encima | Lo que hay debajo no se ve en True Color | No se borra: es la zona potencialmente oculta | R05, R06 | §5.3 |
| Dirección del humo | Rumbo | ±30° como mínimo y ±90° como máximo, sin calibrar; error observado de 19° | R06 | §5.3 (sector) |
| Georreferencia | Posición en el mapa | Residuo de 17–18 m (≈1 px); el CRS puede quedar sin determinar | R07 | §5.3 (ficha) |
| Intensidad | FRP y temperatura | Sumas parciales y "mínima condicional": no son un intervalo | R03 | Cifra con "≥" |
| Propagación | Hacia dónde irá | Probabilidad o isocronas p10/p90; sensibilidad a k | R04 | Fuera del alcance de R11 (F3) |

Son tres tipos de incertidumbre distintos y conviene no mezclarlos en un mismo símbolo:

1. **De atributo**: ¿es fuego o no? Se resuelve con el nivel.
2. **De posición**: ¿dónde está el borde? Se resuelve con el borde difuso.
3. **De ausencia de observación**: no lo vemos. No es lo mismo que "no hay fuego", y se resuelve con una capa propia.

## 3. Medido aquí

Se reutilizan los detectores ingenuos de R05 (quemado: NBR < −0,1; fuego: regla de R01 con B12 = 255 como semilla) y la verdad de EMS de R09, en las dos fechas con verdad de la misma adquisición (24 jul S2C y 26 jul S2B) y con tres entradas: bandas, PNG y JPEG 90. Los controles son las seis escenas sin el gran incendio de R05. **No se usan las cadenas de filtros de R05**: se mide dónde está el error antes de limpiar, que es lo que verá la interfaz si un filtro no actúa.

### 3.1 Banda de borde del área quemada

**[comprobado]** Es la fracción de los errores (FP + FN dentro del dominio de EMS) a ≤ n px del perímetro detectado, y la fracción del área detectada que ocupa esa banda. Clave: `A_banda_de_borde`.

| Fecha / entrada | Errores ≤1 px | Área ≤1 px | Errores ≤2 px | Área ≤2 px | Errores ≤3 px |
|---|---|---|---|---|---|
| 24 jul · bandas | 0,49 | 0,21 | 0,69 | 0,35 | 0,80 |
| 24 jul · PNG | 0,49 | 0,21 | 0,69 | 0,35 | 0,80 |
| 24 jul · JPEG 90 | 0,32 | 0,13 | 0,51 | 0,23 | 0,65 |
| 26 jul · bandas | 0,63 | 0,28 | 0,82 | 0,47 | 0,91 |
| 26 jul · PNG | 0,64 | 0,28 | 0,82 | 0,47 | 0,92 |
| 26 jul · JPEG 90 | 0,45 | 0,18 | 0,66 | 0,32 | 0,80 |

- La banda de ±1 px reúne la mitad del error en una quinta parte del área: es la que merece un trazo propio. La de ±2 px ya cubre casi la mitad del área detectada, porque la máscara está fragmentada. Pintarla entera saturaría el visor.
- El FN pesa más que el FP (42.000 frente a 26.000 px el 24 jul): el detector ingenuo se queda corto más de lo que se pasa. La horquilla de §5.2 no es simétrica en la realidad, aunque la dibujemos así.
- Con JPEG, el error sale del borde y se reparte. Es una razón más para que el JPEG baje un nivel en todo (§5.3).

### 3.2 ¿Ordena la puntuación del área quemada?

**[comprobado]** Pureza es la fracción de los píxeles detectados en el dominio que EMS da como quemados, por tramo de NBR. Clave: `B_pureza_nbr`.

| Fecha / entrada | NBR [−1, −0,4) | [−0,4, −0,25) | [−0,25, −0,1) |
|---|---|---|---|
| 24 jul · PNG | 0,953 (31 k px) | 0,981 (78 k) | 0,722 (84 k) |
| 24 jul · JPEG 90 | 0,965 (28 k) | 0,981 (75 k) | 0,749 (89 k) |
| 26 jul · PNG | 0,916 (81 k) | 0,992 (127 k) | 0,888 (189 k) |
| 26 jul · JPEG 90 | 0,936 (65 k) | 0,977 (124 k) | 0,883 (202 k) |

- La puntuación no es monótona. **[hipótesis]** El tramo más negativo recoge agua y superficies oscuras, que en R05 eran entre el 10 y el 21 % de los FP de quemado.
- Lo que sí separa es el corte en −0,25: **probable** (NBR < −0,25, pureza 0,92–0,99) frente a **posible** (−0,25 a −0,1, pureza 0,72–0,89). El nivel posible es el **44–52 %** de lo detectado. Es mucho, y por eso se pinta con una trama ligera y no con un aviso.
- Moraleja para F0: una puntuación 0–1 que sale de un índice no puede pintarse como opacidad sin comprobar antes que ordena. Los niveles se definen por tramos medidos.

### 3.3 Niveles de fuego activo

**[comprobado]** La máscara de fuego de R01 se parte en tres niveles disjuntos:

- **semilla**: B12 ≥ 0,35 y B12/B8A ≥ 4;
- **solo recorte**: B12 = 255 sin semilla física;
- **crecimiento**: el resto, candidatos añadidos alrededor de una semilla.

"Fuera de EMS" es lo que está a más de 100 m de cualquier quemado o zona no analizada de EMSR900. Es una cota inferior de lo falso: lo que cae en la zona gris no se puntúa. Clave: `C_fuego_niveles`.

| Escenas de control (6) | Semilla fuera / total | Solo recorte fuera / total | Crecimiento fuera / total |
|---|---|---|---|
| Bandas | 9 / 492 (1,8 %) | — | 19 / 234 (8,1 %) |
| PNG | 7 / 446 (1,6 %) | 317 / 402 (**79 %**) | 91 / 311 (29 %) |
| JPEG 90 | 0 / 332 (0 %) | 1.390 / 1.650 (**84 %**) | 701 / 1.071 (65 %) |

| Fechas del incendio | Semilla fuera | Solo recorte fuera | Crecimiento fuera |
|---|---|---|---|
| 24 jul · PNG | 0 / 11.105 | 104 / 4.169 (2,5 %) | 48 / 5.971 (0,8 %) |
| 24 jul · JPEG 90 | 0 / 7.729 | 258 / 2.164 (12 %) | 105 / 7.212 (1,5 %) |
| 26 jul · PNG | 0 / 2.334 | 16 / 1.095 (1,5 %) | 3 / 1.840 (0,2 %) |
| 26 jul · JPEG 90 | 0 / 1.378 | 265 / 920 (29 %) | 246 / 2.286 (11 %) |

- **Alto = semilla física, medio = crecimiento, bajo = solo recorte.** El orden se cumple en todas las entradas y fechas.
- **Con JPEG, la semilla aguanta y el crecimiento no**: 0 de 332 px de semilla fuera de EMS, frente a 701 de 1.071 de crecimiento. Por eso, con JPEG, el crecimiento pasa a bajo y la semilla se queda en alto.
- El recorte no es inútil: el 26 jul, 1.079 de sus 1.095 px PNG están en el dominio de EMS y son fuego real. Por eso se queda como nivel bajo y no se borra.
- **Comprobación cruzada**: el fuego PNG fuera de EMS en los controles suma 7 + 317 + 91 = **415 px**, la misma cifra de partida de R05. La cadena E1 de R05 (semilla con B8A ≤ 0,30 y destello) lo deja en 22 px. Los niveles siguen haciendo falta para lo que quede y para explicar por qué un píxel es dudoso.

### 3.4 Coste

**[comprobado]** Mediana de 5 repeticiones sobre el PNG del 24 jul (3864 × 2564 px). Clave: `D_coste`.

| Paso | Tiempo |
|---|---|
| Banda de ±1 px con dilatación y erosión (3 × 3) | 0,11 s |
| Niveles de fuego | 0,07 s |
| Distancia exacta al perímetro (transformada de distancia, dentro y fuera) | 0,72 s |

La base debe usar la morfología. La banda morfológica de 1 px equivale a una distancia ≤ 1,5 px en diagonal; la fracción de error de §3.1 se midió con la distancia exacta ≤ 1, así que la morfológica recoge algo más.

## 4. Qué dicen las fuentes

**Servicios operativos**

- **[literatura]** **FIRMS (MODIS y VIIRS).**
  - MODIS da una confianza de 0 a 100 % que se agrupa en low, nominal y high. VIIRS da directamente las tres clases.
  - En VIIRS, *"High confidence fire pixels are associated with day or nighttime saturated pixels"*; low va con el destello solar y las anomalías débiles.
  - Recomiendan quitar los low para reducir falsas alarmas, o quedarse con todo para no perder fuegos, y avisan de que *"there is no way to establish an optimal cutoff a priori"*.
  - Lección: tres clases con nombre, y el usuario decide el corte.
- **[literatura]** **GOES ABI FDC.**
  - La máscara tiene seis categorías: processed, saturated, cloud contaminated y probabilidad alta, media y baja, más sus versiones con filtro temporal.
  - Para la menor tasa de falsas alarmas recomiendan processed y saturated.
  - Lección: la categoría puede llevar **la causa** de la duda (nube), no solo su grado. Eso es lo que hace `reasons` en §6.
- **[comprobado en los datos locales]** **Copernicus EMS (EMSR900).**
  - Las delineaciones traen una capa `notAnalysedA` con polígonos `obj_type = "Not Analysed"`: 966 en AOI03 MONIT01.
  - El mapa en PDF de esa entrega dice *"Due to dense smoke, the burnt area delineation is not complete"*.
  - Cada objeto lleva `det_method`: "Semi-automatic extraction" para el quemado y "Photo-interpretation" para las llamas.
  - La gradación de daños usa una clase con cautela, "Possibly damaged" (3 de 21 edificios), junto a "Damaged" y "Destroyed".
  - Lección: el servicio de referencia del reto declara lo que no analizó, cómo obtuvo cada cosa y una clase para lo dudoso. No da números de confianza.

**Visualización**

- **[literatura]** **MacEachren et al. (2012).** Experimento sobre lo intuitivas que resultan las variables visuales para la incertidumbre: *"Fuzziness and location work particularly well; value and arrangement are also rated highly and both size and transparency are potentially usable. […] saturation […] was ranked quite low."* Los símbolos icónicos se entienden mejor agregados, pero se leen más despacio que los abstractos.
- **[literatura]** **Correll, Moritz y Heer (2018), VSUP.** Codificar valor e incertidumbre en dos variables independientes es difícil de leer. Las paletas que reducen la resolución del valor cuando la incertidumbre es alta llevan a decisiones más cautas. Aquí se aplica de forma discreta: en el nivel bajo no se distingue intensidad.
- **[literatura]** **Padilla et al. (2017), cono de huracanes.** Los usuarios leen el cono que se ensancha como una tormenta que crece. Lección para la dirección del humo: el sector de incertidumbre no puede parecer la pluma.
- **[literatura · solo el resumen]** **Preston, Gomov y Ma (2019)**, el punto de partida. Usan representaciones *intrínsecas* (cambian el símbolo) y *extrínsecas* (añaden un elemento), y *coincidentes* (en la misma vista) y *adyacentes* (en otra vista), según la etapa del análisis. La tipología viene de Gershon (1998) y de Howard y MacEachren (1996), recogidos por Kinkeldey et al. (2014). No se pudo leer el texto completo.

## 5. Patrones de interfaz

Los tres comparten la misma regla: **el color es la clase** (fuego en rojo o naranja, quemado en granate, humo en gris azulado, como en el SWIR) y **la trama o el trazo es el nivel**. Nunca se usan la opacidad ni la saturación del color para la confianza. Todo es intrínseco y coincidente en la vista principal; el porqué, adyacente, en un panel.

### 5.1 Niveles con nombre en cada detección (F1 y F2)

**Para qué.** Que quien mira sepa en un segundo qué detecciones aguantan una decisión ("mando un medio aéreo") y cuáles hay que mirar dos veces.

**Cómo se pinta.**

```text
Fuego activo                  Área quemada
 ███  alto    relleno sólido   ▓▓▓  probable  relleno sólido
 ▒▒▒  medio   trama diagonal   ░░░  posible   trama ligera
 ┄┄┄  bajo    solo contorno
              punteado
```

- Tres niveles en fuego y dos en quemado, con los nombres de FIRMS en el código (`high`, `nominal`, `low`) y en castellano en la interfaz (alto, medio, bajo).
- Leyenda con recuento por nivel. Con el detector ingenuo, el 24 jul con PNG y en toda la imagen: "Fuego activo: 444 ha alto · 239 medio · 167 bajo" (`E_ejemplo_24jul_png.fuego_ha`).
- Un interruptor "ocultar nivel bajo", apagado por defecto. Es lo que recomienda FIRMS para reducir falsas alarmas, pero se deja que lo decida quien mira.
- Al pasar por encima o tocar, un panel con el porqué: "Bajo: B12 recortado a 255, sin firma física de fuego".
- MapLibre: `fill-pattern` para la trama y `line-dasharray` para el punteado. deck.gl: `FillStyleExtension` y `PathStyleExtension`. En el visor sin coordenadas son las mismas capas sobre la imagen.

**Reglas (medidas en §3.2 y §3.3).**

- Fuego: alto = semilla física; medio = crecimiento; bajo = solo recorte. Con JPEG, el crecimiento pasa a bajo y la semilla se queda en alto. Esto matiza la recomendación de R12 de mostrar todo el fuego del JPEG como de baja confianza: lo que falla es la extensión, no las semillas.
- Quemado: probable si NBR < −0,25; posible entre −0,25 y −0,1. Con índices reales (escenario 3) el corte se revisa.

**Coste.** 0,07 s (§3.4).

### 5.2 Borde difuso y cifras en horquilla (F1 y F2)

**Para qué.** Que el perímetro no parezca una línea exacta, y que las hectáreas no se lean como una medida de catastro.

**Cómo se pinta.**

- El perímetro, como línea continua fina. A cada lado, una banda de 1 px difuminada en el mismo granate: un desenfoque o un degradado de 20 m. Es la variable "fuzziness" de MacEachren, la más intuitiva de su estudio.
- Se dibuja cuando el zoom deja ver el píxel. En la vista general basta con la línea.
- **Las cifras llevan siempre su horquilla**: "Área quemada: 19.147 ha (15.804–23.016)", que es el 24 jul con PNG tras la limpieza mínima. El mínimo es el área erosionada 1 px y el máximo la dilatada 1 px. Es una sensibilidad al borde, no un intervalo de confianza, y el panel lo dice así.
- La horquilla se calcula **después** de limpiar la máscara (cierre y unidad mínima, R05). Sobre la máscara ingenua sale −39 % / +56 %, porque mide el ruido y no el borde del incendio. **[hipótesis]** Si pasa de ±30 %, el panel avisa de que la delimitación está fragmentada.
- Sin escala (escenario 1), la misma horquilla va en píxeles.
- Las cifras que solo tienen cota van con "≥": "FRP ≥ 1,3 GW (píxeles recortados)" (R03).

**Por qué ±1 px.** Reúne entre el 49 y el 64 % del error en el 21–28 % del área (§3.1). Con ±2 px la banda cubriría casi la mitad de lo detectado y dejaría de informar.

**Coste.** 0,11 s para la banda; las dos áreas de la horquilla salen de la misma dilatación y erosión.

### 5.3 Lo que no vemos, explícito (F1 y F2)

**Para qué.** Que "no detectado" nunca se confunda con "no hay". Es el error más caro en un entorno crítico.

**Cómo se pinta.**

1. **Zona potencialmente oculta.**
   - Trama gris en diagonal sobre lo que el humo tapa en True Color, con el SWIR debajo.
   - Si cubre más del 5 % del área analizada, el panel muestra una frase como la de EMS: "El humo tapa parte de la imagen: el área quemada puede estar incompleta".
   - Las detecciones de debajo no se borran (R05). El umbral del 5 % es una propuesta.
2. **Dirección del humo.**
   - Una flecha con un **sector** de ±incertidumbre, de radio fijo y separado de la pluma, con la etiqueta "±30°".
   - El sector no crece con la distancia ni se pinta encima de la pluma, para que no se lea como su tamaño (Padilla et al.).
   - Si la dirección es nula: "Sin pluma clara" (R06).
3. **Ficha de la entrada**, fija en la cabecera.
   - Contenido: formato (PNG o JPEG), render reconocido, escala conocida, georreferencia y su residuo (R07).
   - Cada elemento con un icono de tres estados: ✔ conocido, ≈ aproximado, ✖ falta.
   - Con JPEG, aviso fijo: "JPEG: la extensión del fuego activo es poco fiable".
   - En F2, el residuo de 17–18 m es menor que un píxel: no hace falta difuminar la posición, basta con la ficha.

**Coste.** La zona oculta y la dirección ya las calcula R06. La ficha sale del triaje.

## 6. Qué pide al contrato (para F0)

**[hipótesis]** Es una propuesta: el formato de la API se decide al construir el contrato.

- **Por capa de detección**:
  - `score`: 0–1, como hasta ahora;
  - `level`: `high`, `nominal` o `low`, calculado en el backend con los tramos de §5.1, no en la web;
  - `reasons`: lista cerrada (`clipped`, `jpeg`, `edge`, `under_smoke`, `growth_only`).
- **Por medida**: `value` más `range: [min, max]` o `bound: "lower"`. Nunca un número suelto.
- **Por análisis**: `input_quality`, con formato, render, escala y georreferencia, para la ficha.
- `hidden_by_smoke` ya es una capa.

## 7. Lo que no hay que hacer

- Pintar la puntuación como opacidad o saturación continua. No ordena bien (§3.2) y la saturación es de las variables menos intuitivas.
- Llamar probabilidad a la puntuación o a un nivel. Ninguno está calibrado.
- Borrar lo que está bajo el humo o el nivel bajo sin decírselo a quien mira.
- Dar una cifra sin horquilla ni cota.
- Usar un cono que se ensancha para la dirección del humo.
- Más de tres niveles. FIRMS usa tres, y EMS una sola clase de cautela ("Possibly damaged").

## 8. Límites

- **Dos fechas de un solo incendio.** EMS es la referencia, no la verdad de campo, y su delineación del 24 jul está incompleta por el humo. Los tramos (−0,25 y semilla, crecimiento y recorte) se midieron con estas escenas; no son umbrales generales.
- **Detectores ingenuos**, sin las cadenas de R05. Con los filtros, las proporciones de §3.3 cambian, aunque el orden de los niveles es de esperar que se mantenga. No se ha medido.
- **La banda de borde de §3.1 se midió sobre la máscara ingenua.** Sobre la limpia, el área de la banda será menor; falta repetirlo cuando F1 tenga su cadena.
- **Sin pruebas con usuarios.** Los resultados de MacEachren son con símbolos genéricos y sin interacción. Los patrones son hipótesis de diseño; la prueba barata es enseñar el visor a un mentor y preguntarle qué decidiría.
- **Preston et al. (2019)**: solo se leyó el resumen; el artículo no es de acceso abierto.
- **Tiempos** medidos en un Ryzen 7 5700X de sobremesa; falta medirlos en el portátil de la demo.
- La banda morfológica de 1 px no coincide exactamente con la distancia ≤ 1 px con la que se midió el error (§3.4).

## 9. Referencias

1. **[literatura]** NASA Earthdata, [FIRMS FAQ](https://www.earthdata.nasa.gov/data/tools/firms/faq): confianza de MODIS y de VIIRS.
2. **[literatura]** NOAA, [GOES-16 FDCF en el catálogo de Earth Engine](https://developers.google.com/earth-engine/datasets/catalog/NOAA_GOES_16_FDCF): tabla de la máscara y recomendación para tener pocas falsas alarmas.
3. **[comprobado]** Copernicus EMS, EMSR900: `data/external/ems-emsr900/*/…_notAnalysedA_v1.json`, `…_builtUpP_v1.json` y el mapa `AOI03_DEL_M1/Maps/EMSR900_AOI03_DEL_MONIT01_90000_map_v2.pdf`.
4. **[literatura]** MacEachren, A. M. et al. (2012). [Visual Semiotics & Uncertainty Visualization: An Empirical Study](https://geography.wisc.edu/cartography/projects/publications/MacEachrenEtAl_2012_TVCG.pdf). IEEE TVCG 18(12). Leídas las conclusiones.
5. **[literatura · solo el resumen]** Correll, M., Moritz, D. y Heer, J. (2018). [Value-Suppressing Uncertainty Palettes](https://tableau.com/research/publications/value-suppressing-uncertainty-palettes). CHI 2018.
6. **[literatura · revisión secundaria]** Padilla, L. et al. (2017), sobre la interpretación del cono de huracanes; [revisión de la NOAA](https://www.aoml.noaa.gov/general/lib/lib1/nhclib/Bibliographies/Cone%20of%20Uncertainty%20Literature%20Review_4_10_19%20%281%29%20%281%29.pdf).
7. **[literatura · solo el resumen]** Preston, A., Gomov, M. y Ma, K.-L. (2019). Uncertainty-Aware Visualization for Analyzing Heterogeneous Wildfire Detections. IEEE CG&A 39(5):72–82. doi:10.1109/MCG.2019.2918158 (PMID 31135352).
8. **[literatura · revisión secundaria]** Kinkeldey, C., MacEachren, A. M. y Schiewe, J. (2014). [How to Assess Visual Communication of Uncertainty?](https://repos.hcu-hamburg.de/bitstream/hcu/758/1/How%20to%20Assess%20Visual%20Communication%20of%20Uncertainty%20A%20Systematic%20Review%20of%20Geospatial%20Uncertainty%20Visualisation%20User%20Studies.pdf) The Cartographic Journal. Origen de la tipología intrínseca/extrínseca y coincidente/adyacente.
9. **[comprobado]** Código reutilizado sin modificarlo: [R05, `comun.py`](../prototipos/r5-falsos-positivos/comun.py), [R01, regla de fuego](../prototipos/r1-render/diagnostico.py) y la verdad de EMS de [R09](metodologia-operativa.md).

## 10. Cómo reproducirlo

**[comprobado]** Desde la raíz del repositorio, con `data/external/` regenerado (`docs/preparacion.md` §4):

```bash
uv run research/prototipos/r11-incertidumbre/medir.py               # ~4 min; reescribe resultados.json
uv run research/prototipos/r11-incertidumbre/medir.py --rapido      # repite solo §3.4 y las cifras de ejemplo
```
