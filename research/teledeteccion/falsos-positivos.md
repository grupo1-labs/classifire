# Falsos positivos físicos (R05)

R05. Investigación del 10 y 11 oct 2026. [Prototipos y resultados](../prototipos/r5-falsos-positivos/).

## En corto

- **Dentro del dominio de EMS**, el catálogo de FP de área quemada se reparte entre bordes (46 a 49 %), suelo y vegetación seca (28 a 35 %) y superficies oscuras (10 a 21 %). Son bandas del 24/26 jul (§2).
- **Fuera de EMS, sin el dominio**, dominan suelo y vegetación seca (65 a 72 %) y cicatrices (18 a 27 %). El agua pesa más el 26 jul (§2).
- El **falso fuego es casi todo de los 8 bits**. En seis controles, PNG pasa de 415 a 22 px con semilla y destello. Las bandas tienen 28 px antes de filtrar; JPEG fabrica más artefactos (§2).
- No se encontró sombra topográfica proyectada ni una antorcha industrial para validar DAFI. El supuesto panel sigue sin confirmar. El humo se muestra como zona oculta; no se borran sus detecciones (§2–§3).
- **Agua, cercanía y carbón reducen FP.** En E1 con PNG del 24 jul, los filtros bajan la CE de 13,6 a 10,9 % y el FP fuera de 2.931,2 a 91,8 ha (§4).
- **El cierre tiene coste propio:** en ese caso baja la OE de 20,3 a 10,9 %, pero sube la CE de 10,9 a 14,5 %. También añade FP en la zona gris (§4–§5).
- **E1 usa las dos imágenes y un render conocido.** Cercanía y cierre necesitan escala. E2 añade previa y WorldCover; E3 requiere bandas en bruto con B11; E4 añade Roteta, que cumple el criterio (§4–§6).
- **JPEG a 60 m depende de la reducción:** el 24 jul, con vecino, el ingenuo ve 5/10 llamas; E1 conserva 4/10 y E2, 5/10. Con media 3×3, el ingenuo y E1 dan 4/10: los filtros no pierden ninguna llama (§4–§5).
- **Cercanía condicionada al incendio principal.** Suelo claro y dNBR quedan fuera por superar el 1 % de pérdida de quemado fuera de muestra. E2 hereda el carbón de E1 en todos sus formatos; el coste heredado se publica, también en E4 (§4).
- **E2 a 20 m exige vigilar el tiempo:** 7,83 s con R07 contra una referencia y 9,67 s contra la biblioteca, frente al objetivo de 10 s. Falta comprobarlo en el portátil del reto (§5).

## 1. Cómo se ha medido

Se siguen [R09, §2–§3](metodologia-operativa.md), los [escenarios del README, §2](../../README.md) y el [ADR 0004](../../docs/adr/0004-escenario-1-como-base.md). Primero se construye el escenario 1. Sin escala, la salida se expresa en píxeles.

| Elemento | Definición y procedencia |
| --- | --- |
| Área quemada ingenua | `burned_area`: NBR = (B8A − B12)/(B8A + B12) < −0,1. [comun.py](../prototipos/r5-falsos-positivos/comun.py). |
| Fuego ingenuo | Semilla B12 ≥ 0,35 y B12/B8A ≥ 4; candidato B12 ≥ 0,25 y cociente ≥ 2; dos crecimientos en 4-vecindad y criba de 2 px en 8-vecindad. En imágenes, B12 = 255 también siembra según [R01, §5](render-a-reflectancia.md). De esta máscara salen `active_front` y `hotspot`. |
| Verdad de la misma adquisición | 24 jul S2C: AOI03_DEL_M0. 26 jul S2B: AOI02_DEL_M2 + AOI03_DEL_M2. Son dos fechas del mismo incendio de Sierra Oeste, aunque los JSON las llaman eventos. |
| Dominio | AOI ∩ huellas analizadas ∩ píxeles válidos, sin zonas no analizadas. Verdad rasterizada a ≤ 5 m y agregada por fracción ≥ 0,5. |
| Fuera de EMS | Píxeles válidos a más de 100 m del quemado y de las zonas no analizadas de cualquier producto EMSR900. Un incendio ajeno puede ser quemado real y FP para este encargo. |
| Zona gris | Válido que no es dominio ni fuera de EMS. `gris_en_quemado_ems_ha` cruza esa zona con cualquier fecha de EMS; no demuestra que ya ardiese el 24 jul. |
| Solape | Dominio y fuera de EMS se solapan: 774,8/17.434,6 ha; contienen 81,9/73,4 ha de FP con bandas. `catalogo_disjunto.solape` de cadena. El catálogo usa dominio, fuera **sin dominio** y gris; las métricas mantienen el solape. No se suman sus columnas. |
| Entradas | `bandas`: reflectancia a 20 m. `png`: renders por defecto e inversas de R01 a 20 m. `jpg90`: JPEG 90 a 20 m. `png60` y `jpg60`: reducción por **vecino más próximo** a 60 m; el último usa JPEG 92. No simulan la media de la analítica real. La comparación con media 3×3 se mide aparte en §5. |
| Métricas | IoU = TP/(TP+FP+FN); CE = FP/(TP+FP); OE = FN/(TP+FN). Error de área = (área detectada − referencia)/referencia. CE y OE van juntas. Llamas a 40 m, siempre con recuento. Diferencias de IoU < 0,03 son ruido según R09. |
| Separación entre ajuste y evaluación | EMS etiqueta y evalúa; nunca entra en un filtro. Si un umbral se ajusta en una fecha, se contrasta en la otra. Se señalan las excepciones elegidas mirando ambas fechas; eso no es validación independiente. |
| Datos temporales | Previa del 16 jul S2A. [R07](georreferenciacion.md) sitúa el 24 jul 0,7 px al sur; `comun.previa` la alinea. La previa de fuera de muestra va sin desplazar: desfase medido ≤ 0,08 px. |

La primera ronda estudió las seis familias, su catálogo y cada filtro por separado. La segunda contrastó las propuestas, midió las exportaciones reales e integró las cadenas. La tercera corrigió el ancla de cercanía y midió robustez y una verdad aproximada de la zona gris. Se conservaron los resultados definitivos del repositorio y se descartaron los informes iniciales de familia.

La **revisión cruzada con otro modelo**, en solo lectura, recalculó la línea base del 24 jul, las dos filas del escenario 1 con PNG, el 8 ago fuera de muestra y el falso fuego con PNG: las cifras coincidieron exactamente con los JSON anteriores. Eso verificó el cálculo, pero dejó cuatro hallazgos:

1. Los pasos de suelo claro incumplían la conservación del quemado fuera de muestra. Salen de las cadenas y quedan como alternativas medidas; el criterio se comprueba por paso, fecha y entrada en las bases E1/E3 y las piezas de E2/E4. La nueva medición detecta además el incumplimiento del dNBR solo (§4).
2. La calibración de zona gris usaba M0 como entrada y como respuesta. Ahora la unión de EMS excluye `AOI03_DEL_M0` al construir las clases, tanto en el dominio como en la zona gris; M0 solo sirve para calibrar.
3. Los extremos de área se multiplicaban por una pureza media entre casos. Ahora cada caso se corrige con su propia pureza antes de calcular el rango (§5).
4. `reducir()` desplazaba la malla con `k` par. `comun.py` ya lo rechaza con un `assert`; esta pasada conserva esa corrección y usa `k=1` o `k=3`.

La revisión R15 sustituye la copia de R09 por su implementación de referencia y cuenta las llamas con distancias sin redondear. La franja de sensibilidad usa R09 también en los recortes. Sin frentes de referencia, la métrica de frente queda indefinida. Las pruebas de bordes cubren además las primitivas de humo que importa R06.

En `recorte-reescalado`, con lectura `r01`, la distancia exacta al cuadrado del píxel cambia el frente a 40 m de 0,987 a 1,000 el 24 jul y de 0,127 a 0,142 el 26 jul. Las medias pasan de 11,4 a 10,6 m y de 2.491,9 a 2.488,9 m. Son los casos de §5, no las escenas PNG principales. Los recuentos de llamas medidos permanecen iguales. Lo reproduce `recalcular_metricas.py` y queda actualizado en los JSON.

Línea base: [linea_base.json](../prototipos/r5-falsos-positivos/linea_base.json). Las áreas son hectáreas de la malla conocida del experimento, no hectáreas que pueda prometer el escenario 1 sin escala.
<!-- tabla:base -->
| Fecha | Entrada | IoU | CE % | OE % | Error área % | FP fuera ha | Gris ha | Llamas | Falso fuego px/comp. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 24jul | bandas | 0,709 | 13,6 | 20,2 | -6,2 | 2.907,6 | 5.287,7 | 9/9 | 0/0 |
| 24jul | png | 0,709 | 13,6 | 20,2 | -6,2 | 2.931,2 | 5.290,0 | 9/9 | 152/21 |
| 24jul | jpg90 | 0,713 | 13,0 | 20,3 | -7,0 | 2.479,3 | 5.097,2 | 9/9 | 363/92 |
| 24jul | png60 | 0,713 | 13,5 | 19,8 | -5,9 | 2.921,4 | 5.287,0 | 10/10 | 15/5 |
| 24jul | jpg60 | 0,718 | 11,6 | 20,7 | -8,8 | 1.292,4 | 4.844,2 | 5/10 | 20/8 |
| 26jul | bandas | 0,761 | 7,3 | 19,0 | -9,6 | 2.728,3 | 5,0 | 18/22 | 1/1 |
| 26jul | png | 0,761 | 7,3 | 19,0 | -9,6 | 2.773,1 | 4,9 | 18/22 | 19/6 |
| 26jul | jpg90 | 0,744 | 7,8 | 20,6 | -10,8 | 2.874,5 | 3,1 | 8/22 | 511/140 |
| 26jul | png60 | 0,758 | 8,2 | 18,8 | -9,4 | 2.786,0 | 5,0 | 10/22 | 0/0 |
| 26jul | jpg60 | 0,732 | 7,8 | 22,0 | -13,4 | 1.611,4 | 3,2 | 1/22 | 60/21 |
<!-- /tabla:base -->

## 2. Catálogo: qué confunde a los detectores

El catálogo es exclusivo: cada píxel recibe la primera etiqueta aplicable de `prioridad_quemado`. Orden: borde → fuego → agua y oscuras → sombras → cicatrices → suelo → vaso restante → humo y etiquetas SCL → sin explicar. Así no se cuenta dos veces una cicatriz bajo humo ni una orilla. No es un mapa validado de usos del suelo. En la zona gris se catalogan **detecciones**, no FP demostrados.

**Dominio.** Fuente: `catalogo.<fecha>.<entrada>.quemado.dominio` de cadena.
<!-- tabla:catalogo-dominio -->
| Tipo (ha / %) | 24jul bandas | 24jul png | 24jul jpg60 | 26jul bandas | 26jul png | 26jul jpg60 |
| --- | --- | --- | --- | --- | --- | --- |
| Borde de EMS | 517,9 / 49,2 | 517,7 / 49,1 | 644,8 / 73,8 | 533,8 / 46,2 | 535,4 / 46,4 | 986,8 / 83,3 |
| Fuego activo | 22,1 / 2,1 | 22,1 / 2,1 | 9,0 / 1,0 | 11,7 / 1,0 | 11,7 / 1,0 | 2,2 / 0,2 |
| Agua | 99,0 / 9,4 | 100,4 / 9,5 | 90,7 / 10,4 | 237,9 / 20,6 | 228,9 / 19,8 | 78,1 / 6,6 |
| Sombra topográfica | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Suelo oscuro (dudoso) | 2,3 / 0,2 | 2,3 / 0,2 | 0,4 / 0,0 | 5,0 / 0,4 | 5,0 / 0,4 | 0,7 / 0,1 |
| Sombra de humo | 7,6 / 0,7 | 7,6 / 0,7 | 4,0 / 0,5 | 9,4 / 0,8 | 9,4 / 0,8 | 0,4 / 0,0 |
| Sombra según SCL | 1,0 / 0,1 | 1,1 / 0,1 | 1,4 / 0,2 | 0,2 / 0,0 | 0,2 / 0,0 | 0,4 / 0,0 |
| Cicatriz en EFFIS | 0,6 / 0,1 | 0,5 / 0,0 | 0,0 / 0,0 | 0,1 / 0,0 | 0,1 / 0,0 | 0,0 / 0,0 |
| Cicatriz que parece suelo | 0,8 / 0,1 | 0,8 / 0,1 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Quemado posterior a la previa (dudoso) | 8,2 / 0,8 | 8,4 / 0,8 | 5,4 / 0,6 | 9,2 / 0,8 | 9,4 / 0,8 | 2,5 / 0,2 |
| Urbano | 33,7 / 3,2 | 33,7 / 3,2 | 2,5 / 0,3 | 101,0 / 8,7 | 101,8 / 8,8 | 42,1 / 3,6 |
| Suelo desnudo | 22,7 / 2,2 | 22,7 / 2,2 | 2,9 / 0,3 | 2,4 / 0,2 | 2,5 / 0,2 | 0,0 / 0,0 |
| Orilla descubierta | 39,8 / 3,8 | 39,9 / 3,8 | 5,0 / 0,6 | 2,7 / 0,2 | 2,8 / 0,2 | 0,4 / 0,0 |
| Cultivo seco en la previa | 18,8 / 1,8 | 18,6 / 1,8 | 10,8 / 1,2 | 42,8 / 3,7 | 44,2 / 3,8 | 21,6 / 1,8 |
| Cultivo cosechado después | 0,3 / 0,0 | 0,3 / 0,0 | 1,1 / 0,1 | 0,9 / 0,1 | 0,8 / 0,1 | 0,0 / 0,0 |
| Pasto agostado | 228,1 / 21,6 | 227,8 / 21,6 | 76,7 / 8,8 | 169,7 / 14,7 | 172,3 / 14,9 | 43,6 / 3,7 |
| Matorral seco | 20,3 / 1,9 | 20,3 / 1,9 | 5,4 / 0,6 | 1,5 / 0,1 | 1,5 / 0,1 | 0,0 / 0,0 |
| Arbolado sin verde (etiqueta mixta) | 8,9 / 0,8 | 8,8 / 0,8 | 3,2 / 0,4 | 3,4 / 0,3 | 3,6 / 0,3 | 1,1 / 0,1 |
| Resto del vaso de embalse | 6,2 / 0,6 | 6,1 / 0,6 | 0,7 / 0,1 | 2,5 / 0,2 | 2,4 / 0,2 | 0,0 / 0,0 |
| Humo denso | 0,3 / 0,0 | 0,3 / 0,0 | 0,0 / 0,0 | 4,9 / 0,4 | 5,0 / 0,4 | 0,7 / 0,1 |
| Nube según SCL | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,1 / 0,0 | 0,1 / 0,0 | 0,0 / 0,0 |
| Cirro según SCL | 1,0 / 0,1 | 1,0 / 0,1 | 1,4 / 0,2 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Humo tenue | 0,7 / 0,1 | 0,8 / 0,1 | 0,0 / 0,0 | 4,0 / 0,3 | 3,9 / 0,3 | 1,4 / 0,1 |
| Sin explicar | 13,2 / 1,2 | 13,2 / 1,2 | 7,9 / 0,9 | 12,3 / 1,1 | 12,2 / 1,1 | 2,2 / 0,2 |
| Total ha | 1.053,6 | 1.054,4 | 873,4 | 1.155,6 | 1.153,4 | 1.184,0 |
<!-- /tabla:catalogo-dominio -->

**Fuera de EMS sin dominio.** El porcentaje usa el total de esta zona. Se incluyen PNG y JPEG grueso porque cambian el reparto.
<!-- tabla:catalogo-fuera -->
| Tipo (ha / %) | 24jul bandas | 24jul png | 24jul jpg60 | 26jul bandas | 26jul png | 26jul jpg60 |
| --- | --- | --- | --- | --- | --- | --- |
| Agua | 20,8 / 0,7 | 20,9 / 0,7 | 10,1 / 0,8 | 436,3 / 16,4 | 433,4 / 16,1 | 246,2 / 15,5 |
| Suelo oscuro (dudoso) | 2,2 / 0,1 | 2,1 / 0,1 | 0,0 / 0,0 | 4,5 / 0,2 | 4,5 / 0,2 | 0,0 / 0,0 |
| Sombra de humo | 14,2 / 0,5 | 14,4 / 0,5 | 9,0 / 0,7 | 0,4 / 0,0 | 0,4 / 0,0 | 0,7 / 0,0 |
| Cicatriz en EFFIS | 609,5 / 21,6 | 609,4 / 21,4 | 414,0 / 33,0 | 446,3 / 16,8 | 446,4 / 16,6 | 364,3 / 22,9 |
| Cicatriz sin EFFIS (dudosa) | 2,8 / 0,1 | 2,8 / 0,1 | 0,4 / 0,0 | 2,1 / 0,1 | 2,1 / 0,1 | 0,7 / 0,0 |
| Cicatriz que parece suelo | 126,6 / 4,5 | 126,5 / 4,4 | 27,4 / 2,2 | 24,2 / 0,9 | 24,2 / 0,9 | 15,5 / 1,0 |
| Quemado posterior a la previa (dudoso) | 11,7 / 0,4 | 11,6 / 0,4 | 15,1 / 1,2 | 3,7 / 0,1 | 3,7 / 0,1 | 29,5 / 1,9 |
| Urbano | 402,7 / 14,3 | 403,7 / 14,2 | 76,3 / 6,1 | 359,6 / 13,5 | 361,5 / 13,4 | 95,0 / 6,0 |
| Suelo desnudo | 74,5 / 2,6 | 74,9 / 2,6 | 14,0 / 1,1 | 9,8 / 0,4 | 9,8 / 0,4 | 9,4 / 0,6 |
| Orilla descubierta | 11,7 / 0,4 | 11,9 / 0,4 | 3,6 / 0,3 | 3,2 / 0,1 | 3,2 / 0,1 | 0,0 / 0,0 |
| Cultivo seco en la previa | 611,0 / 21,6 | 627,4 / 22,0 | 398,5 / 31,8 | 729,1 / 27,5 | 755,6 / 28,0 | 516,2 / 32,4 |
| Cultivo cosechado después | 2,6 / 0,1 | 2,7 / 0,1 | 13,7 / 1,1 | 1,9 / 0,1 | 1,9 / 0,1 | 10,4 / 0,7 |
| Pasto agostado | 815,2 / 28,8 | 821,2 / 28,8 | 199,4 / 15,9 | 545,4 / 20,5 | 561,2 / 20,8 | 240,5 / 15,1 |
| Matorral seco | 39,8 / 1,4 | 40,2 / 1,4 | 18,4 / 1,5 | 7,8 / 0,3 | 7,9 / 0,3 | 6,5 / 0,4 |
| Arbolado sin verde (etiqueta mixta) | 68,4 / 2,4 | 68,2 / 2,4 | 46,8 / 3,7 | 66,7 / 2,5 | 67,4 / 2,5 | 48,6 / 3,1 |
| Resto del vaso de embalse | 1,9 / 0,1 | 2,0 / 0,1 | 1,4 / 0,1 | 2,7 / 0,1 | 2,7 / 0,1 | 0,0 / 0,0 |
| Humo denso | 1,6 / 0,1 | 1,6 / 0,1 | 0,7 / 0,1 | 6,3 / 0,2 | 6,3 / 0,2 | 1,8 / 0,1 |
| Nube según SCL | 1,5 / 0,1 | 1,5 / 0,1 | 0,4 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Cirro según SCL | 1,2 / 0,0 | 1,2 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Humo tenue | 0,3 / 0,0 | 0,3 / 0,0 | 0,4 / 0,0 | 1,1 / 0,0 | 1,1 / 0,0 | 1,4 / 0,1 |
| Sin explicar | 5,6 / 0,2 | 5,5 / 0,2 | 5,0 / 0,4 | 4,0 / 0,1 | 4,0 / 0,1 | 4,3 / 0,3 |
| Total ha | 2.825,6 | 2.849,9 | 1.254,6 | 2.654,9 | 2.697,1 | 1.591,2 |
<!-- /tabla:catalogo-fuera -->

**Zona gris.** La interpretación corregida por la verdad aproximada está en §5. Los ceros incluyen redondeo; las categorías ausentes no tienen píxeles. Cada celda se redondea por separado, así que las sumas pueden diferir del total.
<!-- tabla:catalogo-gris -->
| Tipo (ha / %) | 24jul bandas | 24jul png | 24jul jpg60 | 26jul bandas | 26jul png | 26jul jpg60 |
| --- | --- | --- | --- | --- | --- | --- |
| Borde de EMS | 58,5 / 1,1 | 58,5 / 1,1 | 164,2 / 3,4 | 2,2 / 44,4 | 2,2 / 44,7 | 2,9 / 88,9 |
| Fuego activo | 615,6 / 11,6 | 615,6 / 11,6 | 581,0 / 12,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Agua | 32,9 / 0,6 | 33,1 / 0,6 | 14,4 / 0,3 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Suelo oscuro (dudoso) | 5,8 / 0,1 | 5,9 / 0,1 | 5,0 / 0,1 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Sombra de humo | 465,8 / 8,8 | 465,8 / 8,8 | 407,9 / 8,4 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Sombra según SCL | 34,6 / 0,7 | 34,5 / 0,7 | 36,4 / 0,8 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Incendio ya presente en la previa | 136,5 / 2,6 | 136,4 / 2,6 | 124,6 / 2,6 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Cicatriz en EFFIS | 1,3 / 0,0 | 1,3 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Cicatriz sin EFFIS (dudosa) | 6,4 / 0,1 | 6,4 / 0,1 | 4,7 / 0,1 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Quemado posterior a la previa (dudoso) | 1.417,3 / 26,8 | 1.418,8 / 26,8 | 1.229,0 / 25,4 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Urbano | 148,1 / 2,8 | 147,4 / 2,8 | 91,1 / 1,9 | 0,0 / 0,8 | 0,0 / 0,8 | 0,0 / 0,0 |
| Suelo desnudo | 5,9 / 0,1 | 5,8 / 0,1 | 2,2 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Orilla descubierta | 2,2 / 0,0 | 2,2 / 0,0 | 1,1 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Cultivo seco en la previa | 73,1 / 1,4 | 73,4 / 1,4 | 45,7 / 0,9 | 1,4 / 28,2 | 1,3 / 26,0 | 0,4 / 11,1 |
| Cultivo cosechado después | 2,1 / 0,0 | 2,1 / 0,0 | 3,6 / 0,1 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Pasto agostado | 812,7 / 15,4 | 813,2 / 15,4 | 693,7 / 14,3 | 1,2 / 24,2 | 1,3 / 26,0 | 0,0 / 0,0 |
| Matorral seco | 54,2 / 1,0 | 54,2 / 1,0 | 50,0 / 1,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Arbolado sin verde (etiqueta mixta) | 37,0 / 0,7 | 37,0 / 0,7 | 32,8 / 0,7 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Resto del vaso de embalse | 0,7 / 0,0 | 0,7 / 0,0 | 0,7 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Humo denso | 765,0 / 14,5 | 766,0 / 14,5 | 766,4 / 15,8 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Nube según SCL | 7,0 / 0,1 | 6,9 / 0,1 | 6,1 / 0,1 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Cirro según SCL | 1,3 / 0,0 | 1,3 / 0,0 | 1,1 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Humo tenue | 280,4 / 5,3 | 280,1 / 5,3 | 258,5 / 5,3 | 0,0 / 0,0 | 0,0 / 0,0 | 0,0 / 0,0 |
| Sin explicar | 323,4 / 6,1 | 323,5 / 6,1 | 324,0 / 6,7 | 0,1 / 2,4 | 0,1 / 2,4 | 0,0 / 0,0 |
| Total ha | 5.287,7 | 5.290,0 | 4.844,2 | 5,0 | 4,9 | 3,2 |
<!-- /tabla:catalogo-gris -->

Física y ejemplos (latitud N, longitud O). Proceden de `ejemplos_24jul_fuera`, `sondeos`, `ejemplos` y `ronda2.verificaciones.catalogo_revisado`. Las coordenadas sitúan muestras; no prueban por sí solas la causa.

| Tipo | Por qué puede dar NBR bajo; ejemplo |
| --- | --- |
| Borde de EMS | Píxel mixto y mallas distintas; 40,3541 N, 4,7425 O. No es una causa física nueva. |
| Fuego activo | La emisión eleva B12; 40,391 N, 4,398 O. Puede estar por delante del área quemada que EMS dibuja. |
| Agua | B8A y B12 casi nulos vuelven inestable el cociente; Valmayor, 40,5465 N, 4,0577 O. |
| Suelo oscuro | Cociente pequeño y ruidoso; las muestras revisadas de pasto oscuro no tienen coordenada publicada. La etiqueta también mezcla sobrecorrección y sombra de humo. |
| Sombra de humo | Atenúa más el NIR que B12; 40,43676 N, 4,20298 O. El 26 jul parte de esta etiqueta es agua. |
| Sombra según SCL | Proyección desde lo que Sen2Cor llama nube; 40,38112 N, 4,31555 O. Mezcla sombra, humo y quemado. |
| Incendio ya presente en la previa | Carbón anterior al evento; El Barraco, 40,4439 N, 4,6134 O. Está a **277 m del AOI**, según la verificación de cicatriz. |
| Cicatriz en EFFIS | Falta de vegetación recuperada; Las Navas 2025, 40,5635 N, 4,3404 O; Navaluenga 2025, 40,4313 N, 4,7264 O. |
| Cicatriz sin EFFIS | Arbolado perdido con NBR bajo; 40,19–40,22 N, 4,29–4,32 O. También puede ser una corta. |
| Cicatriz que parece suelo | Cicatriz vieja, clara y seca; huella de Navalacruz 2021, 40,5026 N, 4,8346 O. |
| Quemado posterior a la previa | Caída del NIR y subida del SWIR; ejemplo reciente 40,352 N, 4,717 O. La etiqueta también absorbe sombra; no todo es un incendio ajeno. |
| Urbano | Cubiertas minerales reflejan más SWIR que NIR; 40,20451 N, 4,09082 O. No implica calor industrial. |
| Suelo desnudo | Sin hoja verde que eleve el NIR; 40,43972 N, 4,11942 O. |
| Orilla descubierta / vaso restante | Lecho seco o húmedo, sin vegetación; 40,44934 N, 4,56418 O. Las dos familias se solapaban; aquí se asignan una vez. |
| Cultivo seco en la previa | Rastrojo sin vegetación verde; 40,15681 N, 4,94285 O. La etiqueta no garantiza que la cosecha preceda a la previa. |
| Cultivo cosechado después | La cosecha reduce NIR y simula cambio por fuego; 40,56135 N, 4,88229 O. |
| Pasto agostado | Hoja seca y suelo expuesto; Navalosa, 40,41394 N, 4,92426 O. |
| Matorral seco | Menos verde y más suelo visible; 40,45951 N, 4,712 O. |
| Arbolado sin verde | WorldCover conserva arbolado donde hoy hay cicatriz, corta, olivar o dehesa; 40,5656 N, 4,34297 O. |
| Humo denso / tenue | El velo oculta la señal; no suele crear el NBR bajo. Las Navas bajo humo: 40,54318 N, 4,33997 O y 40,57231 N, 4,34481 O. Predomina la cicatriz de 2025. |
| Nube / cirro según SCL | Etiquetas equivocadas sobre humo y fuego: 40,35585 N, 4,30399 O y 40,35221 N, 4,30675 O. El **63 %** del cirro SCL es fuego, según la verificación de humo. |
| Sin explicar | Resto sin causa fiable; no se inventa una coordenada ni una explicación. |

No se encontró ninguna sombra topográfica: **0 ha**, con el sol a **62–67°** (`resultados_oscuras.json` y verificación). Tampoco nube real, foco industrial de calor ni antorcha. DAFI no tiene aquí un caso que resolver. Los rótulos SCL del catálogo no son confirmaciones físicas.

**Falso fuego fuera de EMS.** [resultados_fuego.json](../prototipos/r5-falsos-positivos/resultados_fuego.json), `catalogo.*.*.fuera_de_ems`; aquí sí se conserva el solape. Se añade el reparto de las seis escenas de control, sumando solo sus claves en `escenas_sin_incendio`. La línea base da además los recuentos a 60 m. Con bandas, el píxel del 26 jul es otro fuego real: 40,3240 N, 4,3917 O.
<!-- tabla:fuego-tipos -->
| Fecha o grupo | Entrada | Semilla 255 ha | Artefacto 8 bits ha | Destello ha | Panel ha | Otro fuego real ha |
| --- | --- | --- | --- | --- | --- | --- |
| 24jul | bandas | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| 24jul | png | 6,08 | 0,00 | 0,00 | 0,00 | 0,00 |
| 24jul | jpg90 | 4,48 | 10,04 | 0,00 | 0,00 | 0,00 |
| 26jul | bandas | 0,00 | 0,00 | 0,00 | 0,00 | 0,04 |
| 26jul | png | 0,72 | 0,00 | 0,00 | 0,00 | 0,04 |
| 26jul | jpg90 | 0,48 | 19,96 | 0,00 | 0,00 | 0,00 |
| Seis controles | bandas | 0,00 | 0,00 | 0,48 | 0,64 | 0,00 |
| Seis controles | png | 14,80 | 0,00 | 1,20 | 0,60 | 0,00 |
| Seis controles | jpg90 | 12,48 | 70,32 | 0,84 | 0,00 | 0,00 |
<!-- /tabla:fuego-tipos -->

La saturación de 8 bits convierte tejados claros en semillas. El JPEG crea además halos y píxeles saturados que no existían en las bandas. Los destellos combinan reflexión especular y desfase entre bandas. La firma del supuesto panel en **40,6652 N, 3,7308 O** encaja con silicio; no se confirmó en cartografía.

**Seis controles y otro incendio aparte.** Recuentos ingenuos de `fuego_sin_incendio` y `fuego_otro_incendio`, en px/componentes. Las fechas de julio y el 8 ago son Sierra Oeste; las de 2025 son Tres Cantos. «Sin incendio» significa sin el gran incendio; El Barraco ya ardía en la previa y no se cuenta como falso fuego.
<!-- tabla:fuego-escenas -->
| Escena | Grupo | bandas | png | jpg90 | png60 | jpg60 |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-07-16_S2A | Control | 0/0 | 156/23 | 430/124 | 12/4 | 34/15 |
| 2026-07-16_S2B | Control | 0/0 | 12/5 | 644/179 | 0/0 | 55/20 |
| 2026-07-21_S2C | Control | 4/2 | 17/2 | 186/54 | 2/1 | 10/4 |
| 2026-08-08_S2B | Control | 0/0 | 85/12 | 401/112 | 6/1 | 20/9 |
| 2025-08-10_S2A | Control | 0/0 | 69/13 | 186/48 | 4/2 | 6/3 |
| 2025-08-10_S2B | Control | 24/4 | 76/6 | 244/71 | 5/2 | 19/7 |
| 2025-08-13_S2B | Otro incendio | 0/0 | 87/14 | 288/81 | 4/2 | 7/3 |
| 2025-08-15_S2C | Otro incendio | 12/3 | 62/6 | 214/58 | 4/2 | 24/9 |
<!-- /tabla:fuego-escenas -->

Total de **solo las seis escenas** de `comun.SIN_INCENDIO`, desde `fuego_sin_incendio_total`. No se usan los totales de ocho escenas de la familia fuego.
<!-- tabla:fuego-tranquilas -->
| Entrada | Ingenuo px/comp. | E1 | E2 | E3 | E4 |
| --- | --- | --- | --- | --- | --- |
| bandas | 28/6 | — | — | 0/0 | 0/0 |
| png | 415/61 | 22/3 | 0/0 | — | — |
| jpg90 | 2.091/588 | 196/35 | 29/10 | — | — |
| png60 | 29/10 | 4/2 | 2/1 | — | — |
| jpg60 | 144/58 | 25/8 | 24/11 | — | — |
<!-- /tabla:fuego-tranquilas -->

Tres Cantos, 15 ago: con bandas quedan **4/1 px/componentes** en E3/E4; son un rescoldo real. El 13 ago, PNG pasa de **87/14 a 5/1** en E1. No se suma al control sin incendio. Dentro del dominio EMS no permite puntuar el falso fuego: tiene líneas y puntos, no un área completa de fuego. `fuego_dominio` cuenta **581/458 px** con bandas lejos de lo dibujado el 24/26 jul; son fuego real sin describir.
La etiqueta `semilla_255` solo explica bien las superficies claras **fuera** de EMS. En el dominio del 26 jul sus dos componentes PNG son fuego real; en la zona gris del 24 jul, **44 de 51 px** caen en quemado EMS. No deben llamarse tejados (`fuego_dominio.error_de_etiqueta`).

## 3. Filtros por tipo

Cada fila mide el filtro **solo**, no su suma con otros. Las cifras se generan con [tablas.py](../prototipos/r5-falsos-positivos/tablas.py) desde `filtros` de cada familia y `medidas` de [oscuras](../prototipos/r5-falsos-positivos/resultados_oscuras.json). FP fuera es lo que queda tras el filtro; ΔIoU, ΔCE y ΔOE son cambios frente al ingenuo de su entrada. CE y OE se expresan en puntos porcentuales. Área quemada y fuego tienen tablas separadas. Los veredictos de familia se conservan salvo las alternativas excluidas por el criterio de §4.

Notación:

- `V = media(B02, B03, B04)`; `nd(a,b) = (a−b)/(a+b)`.
- `SC = V > máx(media(V), 0,10)` y `nd(B04,B02) > 0,042`; `F` es la regla de fuego y `∧ ¬F` la protege.
- `BAI = 1/((0,1−B04)²+(0,06−B8A)²)`; `MIRBI = 10·B12−9,8·B11+2`; `NBR2 = nd(B11,B12)`.
- `dNBR = NBR previo−actual`; `Δ = actual−previo`. «A24» es ajuste con los TP del 24 jul, pérdida máxima objetivo del 1 % y contraste el 26 jul.

### 3.1 Suelo, cultivos y urbano

<!-- tabla:filtros-suelo-quemado -->
| Filtro | Fórmula, umbral y origen | Esc. | Entrada | FP fuera 24 ha | FP fuera 26 ha | ΔIoU 24 | ΔIoU 26 | ΔCE 24 pp | ΔCE 26 pp | ΔOE 24 pp | ΔOE 26 pp | Veredicto y motivo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `suelo_claro_sin_fuego` | SC ∧ ¬F; rojizo A24; media adaptada de Roteta; suelo 0,10 heurístico del BAI | 1–4 | bandas | 595,8 | 1.190,6 | 0,025 | 0,004 | -4,59 | -1,96 | 0,61 | 0,96 | Alternativa (fuera de la cadena por el criterio): quita más del 1 % del quemado de EMS fuera de muestra; véase §4. |
| `suelo_claro` | SC; mismo origen | 1–4 | bandas | 595,8 | 1.190,6 | 0,024 | 0,004 | -4,70 | -1,96 | 0,79 | 0,98 | Descartar; la versión protegida conserva mejor el frente. |
| `suelo_claro_o_swir1_sin_fuego` | (SC o B11 > 0,383) ∧ ¬F; B11 A24 | 3–4 | bandas | 535,8 | 788,2 | 0,026 | 0,008 | -4,68 | -2,65 | 0,62 | 1,07 | Alternativa (fuera de la cadena por el criterio): quita más del 1 % del quemado de EMS fuera de muestra; véase §4. |
| `suelo_claro_o_swir1` | SC o B11 > 0,383; A24 | 3–4 | bandas | 535,8 | 788,2 | 0,020 | 0,005 | -4,98 | -2,73 | 1,47 | 1,40 | Descartar; elimina fuego. |
| `swir1_alto_sin_fuego` | B11 > 0,383 ∧ ¬F; A24 | 3–4 | bandas | 1.674,0 | 939,5 | 0,007 | 0,012 | -1,07 | -1,92 | 0,01 | 0,15 | Opcional; aporta menos que la unión. |
| `swir1_alto` | B11 > 0,383; A24 | 3–4 | bandas | 1.674,0 | 939,5 | 0,002 | 0,009 | -1,29 | -1,99 | 0,80 | 0,48 | Descartar; falta proteger las llamas. |
| `nir_sobre_media_sin_fuego` | B8A > media(B8A) ∧ ¬F; adaptación de Roteta | 1–4 | bandas | 2.190,5 | 1.594,0 | 0,002 | 0,005 | -0,27 | -0,75 | 0,02 | 0,00 | Opcional; casi todo lo que quita ya lo quita SC protegido. |
| `nir_sobre_media` | B8A > media(B8A); Roteta | 1–4 | bandas | 2.190,5 | 1.593,9 | 0,002 | 0,005 | -0,38 | -0,78 | 0,09 | 0,01 | Descartar; preferir la protección. |
| `mirbi_bajo` | MIRBI < 1,664; A24 | 3–4 | bandas | 648,6 | 1.148,2 | 0,033 | -0,003 | -6,09 | -2,46 | 0,79 | 2,16 | Descartar; inestable y pierde quemado bajo humo. |
| `nbr2_alto` | NBR2 > 0,083; A24 | 3–4 | bandas | 1.244,8 | 1.817,0 | 0,029 | 0,000 | -5,32 | -1,43 | 0,79 | 1,06 | Descartar; gran pérdida oculta en la zona gris. |
| `dnbr_o_suelo_claro_sin_fuego` | (dNBR < 0,1 o SC) ∧ ¬F; EFFIS/Key y Benson + A24 | 2, 4 | bandas | 158,0 | 495,3 | 0,039 | 0,008 | -6,64 | -2,69 | 0,62 | 1,09 | Alternativa (fuera de la cadena por el criterio): quita más del 1 % del quemado de EMS fuera de muestra; véase §4. |
| `dnbr_o_suelo_claro` | dNBR < 0,1 o SC; mismo origen | 2, 4 | bandas | 158,0 | 495,3 | 0,038 | 0,008 | -6,76 | -2,69 | 0,81 | 1,11 | Descartar; la versión protegida también queda fuera por el criterio. |
| `dnbr_bajo` | dNBR < 0,1; EFFIS y Llorens, sin ajuste | 2, 4 | bandas | 282,7 | 589,1 | 0,028 | 0,010 | -4,19 | -1,62 | 0,02 | 0,15 | Alternativa (fuera de la cadena por el criterio): el dNBR solo también supera el 1 % en las cuatro entradas de E2; véase §4. |
| `nir_sin_caida` | ΔB8A > −0,01; Roteta | 2, 4 | bandas | 1.182,2 | 936,3 | 0,018 | 0,009 | -3,06 | -1,68 | 0,27 | 0,26 | Opcional; redundante con dNBR. |
| `worldcover_suelo` | Clases 40, 50 y 60; WorldCover 2021 | 2, 4 | bandas | 1.754,7 | 1.582,2 | 0,006 | -0,002 | -1,10 | -1,08 | 0,13 | 1,04 | Opcional sin previa; cultivos y urbano también arden. |
| `nbr_previa_bajo` | NBR previo < 0,1; heurística sin fuente | 2, 4 | bandas | 15,0 | 14,0 | -0,100 | -0,248 | -10,85 | -5,42 | 17,85 | 29,12 | Descartar; el pasto seco también arde. |
| `roteta_sin_focos_sin_fuego` | Incumplir HCBP ∧ ¬F; seis condiciones de Roteta, sin ajustar | 4 | bandas | 59,1 | 47,9 | 0,041 | 0,021 | -6,41 | -3,73 | 0,18 | 0,38 | Usar en E4; coste en zona gris explícito en §5. |
| `roteta_sin_focos` | Incumplir HCBP; Roteta | 4 | bandas | 59,1 | 47,8 | 0,042 | 0,021 | -6,91 | -3,87 | 0,43 | 0,48 | Descartar; preferir protección. |
| `dnbr2_bajo` | NBR2 previo−actual < 0,05; Roteta | 4 | bandas | 87,3 | 477,2 | 0,035 | 0,010 | -5,46 | -1,75 | 0,13 | 0,22 | Opcional; Roteta lo supera. |
| `dmirbi_bajo` | ΔMIRBI < 0,25; Roteta | 4 | bandas | 327,8 | 433,9 | 0,025 | 0,017 | -3,80 | -2,73 | 0,04 | 0,18 | Opcional; ya está en HCBP. |
| `brillo_visible` | V > 0,143; A24 | 1–4 | bandas | 1.706,7 | 1.168,9 | -0,000 | -0,100 | -0,85 | -1,49 | 0,78 | 12,03 | Descartar; no transfiere al 26 jul. |
| `nir_alto` | B8A > 0,184; A24 | 1–4 | bandas | 427,3 | 538,5 | 0,033 | -0,048 | -5,96 | -4,81 | 0,79 | 8,29 | Descartar; pierde quemado el 26 jul. |
| `ndvi_alto` | nd(B8A,B04) > 0,430; A24 | 1–4 | bandas | 2.897,6 | 2.724,2 | -0,004 | -0,050 | -0,31 | 0,10 | 0,80 | 5,63 | Descartar; limpia poco y omite quemado. |
| `swir_rojo_bajo` | B12/B04 < 1,246; A24 | 1–4 | bandas | 2.884,8 | 2.380,3 | -0,000 | 0,001 | -0,91 | -0,77 | 0,79 | 0,48 | Descartar; escasa reducción de FP. |
<!-- /tabla:filtros-suelo-quemado -->

HCBP exige MIRBI > su media, ΔMIRBI > 0,25, NBR2 < su media, ΔNBR2 < −0,05, B8A < su media y ΔB8A < −0,01. Se usan medias de la escena, sin los focos MODIS del artículo. Aplicar esa idea al brillo visible de SC es una adaptación propia, no una fórmula de Roteta.

### 3.2 Cicatrices e incendios ajenos

<!-- tabla:filtros-cicatriz-quemado -->
| Filtro | Fórmula, umbral y origen | Esc. | Entrada | FP fuera 24 ha | FP fuera 26 ha | ΔIoU 24 | ΔIoU 26 | ΔCE 24 pp | ΔCE 26 pp | ΔOE 24 pp | ΔOE 26 pp | Veredicto y motivo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `dnbr<0,1` | dNBR < 0,1; Key y Benson vía EFFIS | 2, 4 | bandas | 282,7 | 589,1 | 0,028 | 0,010 | -4,19 | -1,62 | 0,02 | 0,15 | Alternativa (fuera de la cadena por el criterio): el dNBR solo también supera el 1 % en las cuatro entradas de E2; véase §4. |
| `previa_ya_quemada` | NBR previo < −0,1; detector de R09 | 2, 4 | bandas | 893,8 | 1.646,5 | 0,016 | 0,006 | -2,51 | -1,12 | 0,06 | 0,12 | Descartar; necesita lo mismo que dNBR y deja más FP. |
| `componente_sin_carbon` | Componente sin frente, mitad de píxeles con BAI < 0,3·mediana del frente; ajuste del 24 jul con previa/EFFIS, sin EMS | 1–4 | bandas | 140,3 | 563,0 | 0,010 | 0,006 | -1,51 | -1,06 | 0,07 | 0,11 | Usar; limpiar antes el fuego. Sin frente no actúa. E2/E4 lo heredan de E1/E3 en todas sus entradas. |
| `lejos_del_frente_1km` | Distancia > 1 km; ajustado con EMS el 24 jul | 1–4 | bandas | 20,8 | 49,8 | 0,013 | -0,004 | -1,88 | -0,41 | 0,00 | 0,74 | Opcional, fuera de la cadena: el 26 jul pierde 135 ha TP; requiere escala. |
| `lejos_del_frente_2km` | Distancia > 2 km; mismo barrido | 1–4 | bandas | 90,0 | 157,5 | 0,004 | -0,002 | -0,52 | -0,19 | 0,00 | 0,42 | Descartar; conserva buena parte de El Barraco y las cicatrices. |
| `bai<30` | BAI < 30; ajuste el 26 jul, contraste el 24 | 1–4 | bandas | 1.465,8 | 947,3 | 0,009 | 0,015 | -1,65 | -2,97 | 0,22 | 0,59 | Descartar; limpia suelo, pocas cicatrices. |
| `bai<80` | BAI < 80; ajuste el 24 jul | 1–4 | bandas | 215,9 | 410,9 | 0,039 | -0,132 | -7,89 | -5,60 | 1,48 | 17,35 | Descartar; no transfiere al 26 jul. |
| `dnbr<0,27` | dNBR < 0,27; límite de severidad baja, Key y Benson | 2, 4 | bandas | 27,4 | 414,8 | 0,026 | -0,111 | -10,99 | -4,32 | 4,84 | 14,64 | Descartar; borra quemado de baja severidad. |
| `lejos_1km_y_sin_carbon` | Unión de las dos máscaras; umbrales anteriores | 1–4 | bandas | 147,0 | 603,6 | 0,006 | 0,002 | -0,86 | -0,38 | 0,00 | 0,01 | Descartar; carbón solo lo supera. |
<!-- /tabla:filtros-cicatriz-quemado -->

### 3.3 Agua, relieve y superficies oscuras

<!-- tabla:filtros-oscuras-quemado -->
| Filtro | Fórmula, umbral y origen | Esc. | Entrada | FP fuera 24 ha | FP fuera 26 ha | ΔIoU 24 | ΔIoU 26 | ΔCE 24 pp | ΔCE 26 pp | ΔOE 24 pp | ΔOE 26 pp | Veredicto y motivo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `nbr_indefinido` | B8A+B12 < 0,1; mayor valor redondo sin TP el 24 jul, contraste el 26 | 1–4 | bandas | 2.885,0 | 2.287,0 | 0,007 | 0,010 | -1,07 | -1,44 | 0,00 | 0,01 | Usar; elimina el cociente oscuro inestable. |
| `agua_worldcover_y_nbr_indefinido` | Anterior o WorldCover 80; mapa de 2021 | 2, 4 | bandas | 2.871,0 | 2.280,2 | 0,012 | 0,010 | -1,73 | -1,51 | 0,00 | 0,01 | Usar; añade el vaso seco; requiere georreferencia. |
| `agua_worldcover` | WorldCover 80; sin ajuste | 2, 4 | bandas | 2.873,8 | 2.286,3 | 0,012 | 0,010 | -1,73 | -1,50 | 0,00 | 0,00 | Opcional; no ve cambios posteriores al mapa. |
| `ndwi_03` | nd(B03,B8A) > 0,3; aproximación al 0,337 de Xu en Fuzhou | 1–4 | bandas | 2.892,7 | 2.297,2 | 0,006 | 0,009 | -0,90 | -1,36 | 0,00 | 0,00 | Descartar; no mejora la suma de bandas. |
| `ndwi_mcfeeters` | nd(B03,B8A) > 0; McFeeters | 1–4 | bandas | 2.851,0 | 2.261,8 | -0,091 | -0,066 | 0,58 | -0,94 | 10,99 | 7,98 | Descartar; también borra carbón con humo. |
| `mndwi_xu` | nd(B03,B11) > 0; Xu | 3–4 | bandas | 2.900,5 | 2.308,5 | -0,003 | 0,002 | -0,79 | -1,28 | 1,01 | 0,72 | Descartar; pierde TP sin mejora suficiente. |
| `agua_scl` | SCL = 6; Sen2Cor | 3–4 | bandas | 2.899,2 | 2.314,2 | -0,002 | -0,003 | -0,83 | -1,19 | 1,00 | 1,18 | Descartar; llama agua al carbón. |
| `sombra_scl` | SCL = 2; Sen2Cor | 3–4 | bandas | 2.902,4 | 2.719,8 | -0,325 | -0,027 | 8,50 | 0,14 | 36,72 | 2,92 | Descartar; elimina la cicatriz. |
| `cos_i_bajo` | cos(i) < 0,6; geometría solar, MDT y sol | 2, 4 | bandas | 2.883,0 | 2.726,4 | -0,034 | -0,002 | -0,17 | -0,01 | 4,39 | 0,21 | Descartar; ladera menos iluminada no equivale a sombra. |
| `scs_c` | ρ corregida = ρ·(cos pendiente·cos cenit+C)/(cos i+C); C de regresión propia | 2, 4 | bandas | 2.431,9 | 2.555,9 | 0,004 | -0,009 | -1,23 | -0,41 | 0,57 | 1,30 | Descartar; no hay sombra que corregir; necesita MDT y sol. |
<!-- /tabla:filtros-oscuras-quemado -->

### 3.4 Humo y etiquetas de nube

<!-- tabla:filtros-humo-quemado -->
| Filtro | Fórmula, umbral y origen | Esc. | Entrada | FP fuera 24 ha | FP fuera 26 ha | ΔIoU 24 | ΔIoU 26 | ΔCE 24 pp | ΔCE 26 pp | ΔOE 24 pp | ΔOE 26 pp | Veredicto y motivo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `scl_nubes` | SCL 8, 9, 10; Sen2Cor | 3–4 | bandas | 2.902,8 | 2.724,2 | -0,000 | -0,001 | -0,12 | -0,04 | 0,15 | 0,16 | Descartar; elimina quemado bajo humo. |
| `scl_sombra_nubes` | SCL 3; Sen2Cor | 3–4 | bandas | 2.907,6 | 2.728,3 | 0,000 | -0,002 | -0,04 | -0,02 | 0,02 | 0,24 | Descartar; mezcla sombra, humo y embalse. |
| `humo_hot` | Residuo azul = B02−(a+m·B04) > 0,05; recta p20 en 24 tramos, umbral sobre ruido azul, sin EMS | 1–4 | bandas | 2.270,9 | 2.243,6 | -0,136 | -0,233 | 1,93 | 0,74 | 15,83 | 25,64 | Descartar como filtro; usar como capa de zona oculta. |
| `sombra_humo_color` | B02 < 0,6·(a+m·B04); atenuación física con espesor supuesto | 1–4 | bandas | 2.898,8 | 2.720,3 | -0,004 | -0,010 | 0,05 | 0,01 | 0,52 | 1,08 | Descartar; quita más TP que FP. |
| `sombra_humo_geometria` | Anterior y proyección HOT con altura 0,5–5 km; Val Martin, sol y paso de 80 m | 2, 4 | bandas | 2.902,4 | 2.726,7 | -0,004 | -0,005 | 0,05 | -0,02 | 0,52 | 0,61 | Descartar; no resuelve la confusión espectral. |
| `sombra_humo_previa` | k02 < 0,6; k04 > 1,3·k02; k8A < 0,95; B12 cae; dNBR < 0,27. k = actual/previa; física y EFFIS | 2, 4 | bandas | 2.890,6 | 2.725,6 | 0,001 | -0,001 | -0,16 | -0,02 | 0,05 | 0,09 | Descartar; mejora pequeña y no transfiere. |
<!-- /tabla:filtros-humo-quemado -->

<!-- tabla:filtros-humo-fuego -->
| Filtro | Fórmula, umbral y origen | Esc. | Entrada | FP 24 px | FP 26 px | FP 24 comp. | FP 26 comp. | Llamas 24 | Llamas 26 | Veredicto y motivo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `scl_nubes_fuego` | Quitar SCL 8–10 al fuego; Sen2Cor | 3–4 | bandas | 0 | 1 | 0 | 1 | 8/9 | 18/22 | Descartar; pierde una llama el 24 jul. |
| `scl_sombra_nubes_fuego` | Quitar SCL 3 al fuego; Sen2Cor | 3–4 | bandas | 0 | 1 | 0 | 1 | 9/9 | 18/22 | Descartar; elimina fuego sin limpiar FP. |
| `humo_hot_fuego` | Quitar residuo azul > 0,05 al fuego; misma calibración | 1–4 | bandas | 0 | 1 | 0 | 1 | 9/9 | 12/22 | Descartar; oculta gran parte del fuego. |
<!-- /tabla:filtros-humo-fuego -->

### 3.5 Contexto y forma

<!-- tabla:filtros-contexto-quemado -->
| Filtro | Fórmula, umbral y origen | Esc. | Entrada | FP fuera 24 ha | FP fuera 26 ha | ΔIoU 24 | ΔIoU 26 | ΔCE 24 pp | ΔCE 26 pp | ΔOE 24 pp | ΔOE 26 pp | Veredicto y motivo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `cercania_evento` | Componentes a > 5 km del ancla; radio ajustado el 26 jul, contraste el 24; ancla final de §4 | 1–4 | bandas | 510,2 | 1.022,9 | 0,000 | 0,000 | 0,00 | 0,00 | 0,00 | 0,00 | Usar condicionada al incendio principal; necesita escala. |
| `histeresis_nbr` | Conservar componentes con semilla NBR < −0,3; escenas sin incendio | 1–4 | bandas | 607,4 | 1.006,3 | 0,006 | -0,010 | -2,34 | -1,26 | 1,18 | 2,08 | Opcional; fuera de la cadena por pérdida de señal débil. |
| `histeresis_y_cercania` | Unión de exclusiones anteriores | 1–4 | bandas | 56,9 | 462,4 | 0,006 | -0,010 | -2,34 | -1,26 | 1,18 | 2,08 | Opcional; acumula sus pérdidas. |
| `histeresis_cercania_y_cierre` | Anteriores y cierre 3×3; heurística morfológica | 1–4 | bandas | 66,1 | 496,2 | 0,031 | 0,016 | -0,67 | 2,15 | -3,36 | -3,61 | Opcional como alternativa; la integración separa cierre y prescinde de histéresis. |
| `cierre_3x3` | Dilatación seguida de erosión 3×3; sin ajuste | 1–4 | bandas | 3.409,4 | 3.111,9 | 0,025 | 0,028 | 2,12 | 4,11 | -5,27 | -6,82 | Opcional; a 60 m sobreestima área. Preferir radio físico de §4. |
| `cercania_y_cierre` | Cercanía y cierre 3×3 | 1–4 | bandas | 625,0 | 1.150,8 | 0,025 | 0,028 | 2,12 | 4,11 | -5,27 | -6,82 | Opcional; conserva más FP que la cadena final. |
| `tamano_14px` | Eliminar componentes < 14 px; MMU declarada por EMS | 1–4 | bandas | 2.170,6 | 2.186,0 | 0,001 | -0,006 | -0,88 | -0,76 | 0,62 | 1,27 | Descartar; escala frágil y efecto pequeño. |
| `tamano_0,56ha` | Eliminar componentes < 0,56 ha; misma MMU | 1–4 | bandas | 2.137,0 | 2.163,1 | 0,001 | -0,006 | -0,89 | -0,78 | 0,65 | 1,32 | Descartar; efecto insuficiente. EMS no aplica de hecho esa MMU. |
| `apertura_3x3` | Erosión y dilatación 3×3; heurística | 1–4 | bandas | 1.529,1 | 1.649,0 | -0,021 | -0,072 | -2,86 | -2,00 | 4,77 | 9,26 | Descartar; borra área real. |
| `apertura_y_cierre_3x3` | Apertura seguida de cierre; heurística | 1–4 | bandas | 1.580,6 | 1.698,3 | -0,006 | -0,053 | -2,04 | -0,76 | 2,35 | 6,42 | Descartar en la cadena; el cierre no justifica la pérdida de la apertura. |
| `conexion_fuego` | Sin fuego a ≤ 40 m; tolerancia de R09 | 1–4 | bandas | 0,0 | 5,6 | 0,002 | -0,173 | -3,79 | -1,23 | 2,76 | 19,81 | Descartar; lo quemado puede estar lejos del frente. |
| `forma_delgada` | Componente ≥ 14 px sin núcleo 3×3; heurística | 1–4 | bandas | 2.708,5 | 2.569,3 | 0,001 | -0,003 | -0,33 | -0,10 | 0,16 | 0,46 | Descartar; también hay quemado estrecho. |
<!-- /tabla:filtros-contexto-quemado -->

<!-- tabla:filtros-contexto-fuego -->
| Filtro | Fórmula, umbral y origen | Esc. | Entrada | FP 24 px | FP 26 px | FP 24 comp. | FP 26 comp. | Llamas 24 | Llamas 26 | Veredicto y motivo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `fuego_tamano_4px` | Componente de fuego < 4 px; heurística | 1–4 | bandas | 0 | 1 | 0 | 1 | 9/9 | 18/22 | Descartar; pierde llamas. |
| `fuego_sin_quemado` | Componente unido con < 14 px quemados sin fuego; heurística | 1–4 | bandas | 0 | 0 | 0 | 0 | 9/9 | 13/22 | Descartar; pierde focos reales. |
| `fuego_lejos` | Fuego a > 5 km del mayor quemado; mismo radio de cercanía | 1–4 | bandas | 0 | 1 | 0 | 1 | 8/9 | 10/22 | Descartar; elimina frentes separados. |
| `fuego_sin_minimo_2px` | Retirar la criba de 2 px del benchmark | 1–4 | bandas | 0 | 1 | 0 | 1 | 9/9 | 18/22 | Opcional solo PNG grueso; el 26 jul `png60` recupera 10/22 → 13/22 llamas. |
<!-- /tabla:filtros-contexto-fuego -->

### 3.6 Falso fuego

<!-- tabla:filtros-fuego-fuego -->
| Filtro | Fórmula, umbral y origen | Esc. | Entrada | FP 24 px | FP 26 px | FP 24 comp. | FP 26 comp. | Llamas 24 | Llamas 26 | Veredicto y motivo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `semilla_255_b8a` | B12 = 255 solo con B8A ≤ 0,30; ajuste del PNG del 24 jul con bandas, sin EMS | 1–2 | png | 9 | 1 | 3 | 1 | 9/9 | 18/22 | Usar según formato (§4); frágil, elimina también fuego real. |
| `destello` | Visible ≥ 1 en holgura cuadrada ceil(40/m_por_px); hasta 56,6 m en diagonal a 20 m/px | 1–4 | png | 84 | 12 | 16 | 5 | 9/9 | 18/22 | Usar; complementa la semilla y B12/B11. |
| `b12_b11` | Conservar componente con algún B12 ≥ 1,4·B11; HOTMAP vía de Almeida Pereira | 3–4 | bandas | 0 | 1 | 0 | 1 | 9/9 | 18/22 | Usar; discrimina reflexión sin emisión. |
| `persistencia_swir` | B12 previo ≥ 0,35, dilatado 1 px; benchmark y desfase R07 | 2, 4 | png | 1 | 12 | 1 | 4 | 9/9 | 18/22 | Usar en E2; descartar en cadena E4: con bandas solo quita fuego real. |
| `contexto_quemado` | Sin quemado a ≤ 3 px; heurística de vecindad | 1–4 | png | 152 | 14 | 21 | 5 | 9/9 | 18/22 | Descartar; apenas limpia. |
| `tamano_3px` | Componente < 3 px; heurística | 1–4 | png | 142 | 13 | 16 | 3 | 9/9 | 18/22 | Descartar; pierde llamas con JPEG y a 60 m. |
| `nhi` | Conservar si L12 > L11 o L11 > L8A; Marchese; L proporcional a ρ·E solar | 3–4 | bandas | 0 | 1 | 0 | 1 | 9/9 | 17/22 | Descartar; pierde fuego. Se aplica a L2A aunque el artículo usa radiancia TOA. |
| `persistencia_fuego` | Fuego en previa a ≤ 2 px; adaptación de persistencia, sin ajuste EMS | 2, 4 | png | 152 | 19 | 21 | 6 | 9/9 | 18/22 | Descartar; no elimina píxeles; no valida DAFI. |
| `urbano_worldcover` | WorldCover = 50; sin ajuste | 2, 4 | png | 20 | 10 | 8 | 3 | 9/9 | 18/22 | Opcional si falta previa; elimina fuego en interfaz urbana. |
| `combinado_e1` | Semilla + destello; umbrales anteriores | 1–2 | png | 5 | 1 | 2 | 1 | 9/9 | 18/22 | Usar con la decisión de formato de §4. |
| `combinado_e3` | B12/B11 + destello | 3–4 | bandas | 0 | 1 | 0 | 1 | 9/9 | 18/22 | Usar en E3 y E4. |
| `combinado_e2_e4` | Semilla + destello + persistencia | 2, 4 | png | 0 | 1 | 0 | 1 | 9/9 | 18/22 | Opcional; en E2 quitar semilla con JPEG grueso. |
| `combinado_e4` | B12/B11 + destello + persistencia | 4 | bandas | 0 | 1 | 0 | 1 | 9/9 | 18/22 | Descartar en cadena final; persistencia no aporta FP con bandas. |
<!-- /tabla:filtros-fuego-fuego -->

El «HOT» del prototipo es un residuo vertical de azul, B02−(a+m·B04), inspirado en HOT. El [original](https://www.isprs.org/proceedings/XXXIV/Part4/pdfpapers/252.pdf) mide la distancia ortogonal: ese residuo dividido por √(1+m²). El umbral 0,05 está calibrado para el residuo local; no es un umbral del artículo. Se conservan la fórmula medida y sus resultados.

El destello usa una holgura **cuadrada** de ceil(40/m_por_px) píxeles. Alcanza 56,6 m en diagonal a 20 m/px y 84,9 m a 60 m/px. Los 40 m son el parámetro nominal, no un radio euclídeo máximo.

## 4. Cadena recomendada por escenario

Primero se limpia el fuego; después se filtra el área quemada. Los pasos y su orden son los de `cadenas` en cadena. El cierre se ofrece como segunda salida, con su coste visible.

Según el [ADR 0004](../../docs/adr/0004-escenario-1-como-base.md), E1 es la base para las imágenes (`png`, `jpg90`, `png60`, `jpg60`) y E3 para las bandas en bruto, porque los escenarios con más datos añaden piezas a una base común. E2 hereda E1 y E4 hereda E3: `cercania_evento`, `componente_sin_carbon` y, en E2, `superposicion_rellenar` se juzgan en su base y publican su coste heredado sin volver a excluirlos, mientras que las piezas se juzgan en la cadena donde se añaden o sustituyen un paso.

**Criterio de entrada.** Los pasos de área quemada de las bases y las piezas tienen que cumplir ambas condiciones:

- **(a)** En los eventos del 24 y 26 jul quita FP fuera de EMS o baja la CE del dominio, sin subir la OE más de 1 punto en ninguna entrada.
- **(b)** Fuera de muestra, el 29 jul y el 2 y 8 ago, no quita más del **1 %** del quemado de `comun.quemado_ems` que ve el ingenuo, en ninguna fecha ni entrada de su escenario. Ese 1 % añade como máximo 1 punto de OE: equivale a ese punto solo con recall inicial del 100 %.

Se mide por ablación en la fila de filtros, antes del cierre. Se exige algún beneficio medido y se mantienen los casos neutros donde el paso no actúa; las superposiciones se contrastan también en las exportaciones reales del 24 jul, porque las simulaciones no llevan dibujos. El cierre no se juzga con este criterio: va en la segunda fila. Si un paso de la base o una pieza incumple, se conserva como alternativa; si falla solo en algunas entradas, se limita explícitamente a las que cumplen. El JSON guarda todas las filas en `criterio_por_paso`, con el tipo `base`, `heredado` o `pieza`; la etiqueta `heredado` conserva el resultado de (a)/(b), incluso «NO», sin excluir el paso. Los máximos de distintas columnas pueden proceder de entradas diferentes.

Las piezas de área quemada son `agua_worldcover_y_nbr_indefinido`, que sustituye a `nbr_indefinido`, y `roteta_sin_focos_sin_fuego`; las de fuego son `persistencia_swir` y `semilla_255_b8a_salvo_jpeg_grueso`. En las piezas de fuego, quitar falso fuego también cuenta como beneficio en (a); se mide su efecto sobre el quemado en (a)/(b) y se publica el recuento de llamas perdidas. La persistencia de E4 sigue fuera como alternativa: no quita falso fuego y elimina fuego real (§4, ablación).

<!-- tabla:criterio-por-paso -->
| Esc. | Paso | Tipo | Entradas medidas | Máx. FP quitado 24 ha | Máx. FP quitado 26 ha | Máx. baja CE 24 pp | Máx. baja CE 26 pp | Máx. sube OE pp | Peor caso fuera de muestra | Quemado quitado ha | Quemado ingenuo ha | Pérdida % | a y b |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `superposicion_rellenar` | base | Todas | 15,6 | 0,0 | 0,45 | 0,00 | -0,00 | 2026-07-29_S2B png | 0,00 | 35.779,36 | 0,0000 | OK |
| 1 | `nbr_indefinido` | base | Todas | 3,2 | 437,5 | 1,19 | 1,43 | 0,03 | 2026-07-29_S2B png | 8,68 | 35.779,36 | 0,0243 | OK |
| 1 | `cercania_evento` | base | Todas | 36,3 | 560,9 | 0,00 | 0,00 | -0,00 | 2026-07-29_S2B png | 0,00 | 35.779,36 | 0,0000 | OK |
| 1 | `componente_sin_carbon` | base | Todas | 917,0 | 603,5 | 1,62 | 1,18 | 0,16 | 2026-07-29_S2B png | 281,64 | 35.779,36 | 0,7872 | OK |
| 2 | `superposicion_rellenar` | heredado | Todas | 15,6 | 0,0 | 0,45 | 0,00 | -0,00 | 2026-07-29_S2B png | 0,00 | 35.779,36 | 0,0000 | OK |
| 2 | `agua_worldcover_y_nbr_indefinido` | pieza | Todas | 11,5 | 438,7 | 1,71 | 1,51 | 0,06 | 2026-07-29_S2B png | 136,16 | 35.779,36 | 0,3806 | OK |
| 2 | `cercania_evento` | heredado | Todas | 34,6 | 556,9 | 0,00 | 0,00 | -0,00 | 2026-07-29_S2B png | 0,00 | 35.779,36 | 0,0000 | OK |
| 2 | `componente_sin_carbon` | heredado | Todas | 411,1 | 521,5 | 1,49 | 1,20 | 0,16 | 2026-07-29_S2B png | 403,20 | 35.779,36 | 1,1269 | NO |
| 3 | `nbr_indefinido` | base | Todas | 2,6 | 439,2 | 1,17 | 1,49 | 0,03 | 2026-07-29_S2B bandas | 5,24 | 35.776,92 | 0,0146 | OK |
| 3 | `cercania_evento` | base | Todas | 28,8 | 67,2 | 0,00 | 0,00 | -0,00 | 2026-07-29_S2B bandas | 0,00 | 35.776,92 | 0,0000 | OK |
| 3 | `componente_sin_carbon` | base | Todas | 415,8 | 506,9 | 1,61 | 1,11 | 0,13 | 2026-07-29_S2B bandas | 294,44 | 35.776,92 | 0,8230 | OK |
| 4 | `agua_worldcover_y_nbr_indefinido` | pieza | Todas | 0,1 | 2,1 | 0,06 | 0,02 | 0,01 | 2026-08-02_S2A bandas | 0,76 | 16.858,16 | 0,0045 | OK |
| 4 | `cercania_evento` | heredado | Todas | 11,6 | 23,7 | 0,00 | 0,00 | -0,00 | 2026-07-29_S2B bandas | 0,00 | 35.776,92 | 0,0000 | OK |
| 4 | `roteta_sin_focos_sin_fuego` | pieza | Todas | 84,3 | 44,3 | 3,52 | 1,26 | 0,32 | 2026-08-08_S2B bandas | 294,92 | 35.522,52 | 0,8302 | OK |
| 4 | `componente_sin_carbon` | heredado | Todas | 19,4 | 2,1 | 0,21 | 0,14 | 0,09 | 2026-07-29_S2B bandas | 296,28 | 35.776,92 | 0,8281 | OK |
<!-- /tabla:criterio-por-paso -->

<!-- tabla:criterio-piezas-fuego -->
| Esc. | Paso | Tipo | Máx. falso fuego quitado 24 px | Máx. falso fuego quitado 26 px | Máx. llamas perdidas | Máx. sube OE pp | Peor caso fuera de muestra | Quemado quitado ha | Pérdida % | a y b |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | `semilla_255_b8a_salvo_jpeg_grueso` | pieza | 0 | 28 | 0 | 0,01 | 2026-07-29_S2B jpg90 | 115,76 | 0,3313 | OK |
| 2 | `persistencia_swir` | pieza | 15 | 106 | 0 | 0,06 | 2026-07-29_S2B jpg90 | 190,12 | 0,5441 | OK |
<!-- /tabla:criterio-piezas-fuego -->

**Alternativas de suelo y dNBR.** `1+suelo_claro_sin_fuego`, `2+dnbr_o_suelo_claro_sin_fuego` y `3+suelo_claro_o_swir1_sin_fuego` reproducen las cadenas anteriores y se vuelven a medir en eventos y fuera de muestra. La tabla compara cada alternativa completa con la cadena recomendada, siempre sin cierre. Los cambios de IoU de unas centésimas no compensan superar el límite de conservación. `4_sin_roteta` también queda medida como alternativa en ambos grupos de fechas; Roteta permanece en E4. Como contraste con la revisión, el 8 ago con PNG `suelo_claro_sin_fuego` quita **1.463,36 ha** de quemado de EMS frente a **535,7 ha** de FP; pierde el **4,1195 %** de la referencia que veía el ingenuo.

**Regresión de la primera versión.** El nuevo `assert` sigue fallando con el JSON de las cadenas que llevaban suelo claro: `cadena.py --comprobar-criterio` termina con código **1** y `AssertionError: Criterio incumplido`, con **27 incumplimientos de (b)** en E1, E2 y E3. Por ejemplo, en E1, el 8 ago con PNG, registra **1.463,30/35.522,40 ha = 4,1194 % > 1 %**; esas áreas proceden del JSON antiguo, que las redondeaba a una décima. Separar base y piezas no admite los pasos de suelo claro.

<!-- tabla:alternativas-criterio -->
| Alternativa añadida | Entrada eventos | ΔIoU 24 | ΔIoU 26 | Baja CE 24 pp | Baja CE 26 pp | Peor caso fuera de muestra | Quemado quitado ha | Pérdida % | FP quitado allí ha |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `1+suelo_claro_sin_fuego` | png | 0,020 | 0,002 | 3,94 | 1,60 | 2026-08-08_S2B jpg60 | 1.464,12 | 4,3553 | 7,2 |
| `2+dnbr_o_suelo_claro_sin_fuego` | png | 0,025 | 0,002 | 4,63 | 1,87 | 2026-08-08_S2B jpg60 | 1.692,72 | 5,0353 | 183,9 |
| `3+suelo_claro_o_swir1_sin_fuego` | bandas | 0,021 | 0,003 | 4,03 | 1,98 | 2026-08-08_S2B bandas | 1.465,76 | 4,1263 | 531,2 |
| `2+dnbr_bajo` | png | 0,016 | 0,004 | 2,51 | 0,85 | 2026-08-08_S2B jpg60 | 425,16 | 1,2647 | 123,8 |
<!-- /tabla:alternativas-criterio -->

El dNBR solo se probó como sustituto del paso combinado de E2. **También incumple (b) en todas sus entradas**, en al menos una fecha por entrada, así que queda fuera como `2+dnbr_bajo`, según la misma regla de descarte. La alternativa usa `suelo.dnbr_bajo`: `NBR(previa) − NBR(actual) < 0,1`, sin suelo claro ni protección de fuego. El `dnbr<0,1` de `cicatriz` tiene la misma desigualdad y añade la validez de la previa; `comparacion_dnbr` compara ambas funciones en **25 casos** de eventos y fechas posteriores: **0 píxeles distintos con previa válida**, y un máximo de **0** en toda la escena válida. El cálculo de (b) conserva las áreas sin redondear para no hacer pasar una pérdida superior al 1 %.

**Coste heredado del carbón.** El 29 jul, en E2 con PNG de 20 m, `componente_sin_carbon` quita **403,20 de 35.779,36 ha** de quemado de EMS (**1,1269 %**) frente a **783,8 ha** de FP fuera. En E4 con bandas, quita **296,28 ha** de quemado de EMS (**0,8281 %**) frente a **7,7 ha** de FP fuera ese día. Se publican ambos costes: el paso se acepta en sus bases E1/E3, donde pierde respectivamente **0,7872 %** y **0,8230 %** como máximo, y se hereda en E2/E4 en todas sus entradas.

<!-- tabla:coste-carbon-heredado -->
| Esc. | Fecha | Entrada | Tipo | Quemado EMS quitado ha | Quemado ingenuo ha | Pérdida % | FP quitado ha |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | 2026-07-29_S2B | png | heredado | 403,20 | 35.779,36 | 1,1269 | 783,8 |
| 2 | 2026-08-02_S2A | png | heredado | 0,00 | 16.857,68 | 0,0000 | 0,0 |
| 2 | 2026-08-08_S2B | png | heredado | 0,00 | 35.522,36 | 0,0000 | 0,0 |
| 4 | 2026-07-29_S2B | bandas | heredado | 296,28 | 35.776,92 | 0,8281 | 7,7 |
| 4 | 2026-08-02_S2A | bandas | heredado | 0,00 | 16.858,16 | 0,0000 | 0,0 |
| 4 | 2026-08-08_S2B | bandas | heredado | 0,00 | 35.522,52 | 0,0000 | 0,0 |
<!-- /tabla:coste-carbon-heredado -->

**E2 antes y después.** `2_carbon_solo_jpeg_o_grueso` conserva y vuelve a medir la restricción de la segunda pasada como alternativa. La tabla compara esa variante («antes») con E2 heredando el carbón sin condición («ahora»), en PNG de 20 m; ambas filas usan los mismos datos y separan filtros de cierre. El 24 jul con cierre, E2 pasa de **772,5 a 137,4 ha** de FP fuera, frente a **141,4 ha** de E1. Son decisiones tomadas con estas fechas, no validaciones independientes.

<!-- tabla:e2-carbon-antes-despues -->
| Fecha | Fila PNG | FP antes ha | FP ahora ha | CE antes % | CE ahora % | OE antes % | OE ahora % | IoU antes | IoU ahora |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 24jul | filtros | 495,7 | 88,6 | 11,9 | 10,4 | 20,2 | 20,3 | 0,720 | 0,729 |
| 24jul | filtros + cierre | 772,5 | 137,4 | 16,3 | 14,0 | 10,7 | 10,9 | 0,761 | 0,778 |
| 26jul | filtros | 564,6 | 46,6 | 5,8 | 4,7 | 19,0 | 19,2 | 0,771 | 0,778 |
| 26jul | filtros + cierre | 793,9 | 58,4 | 15,2 | 13,3 | 7,7 | 8,1 | 0,792 | 0,805 |
<!-- /tabla:e2-carbon-antes-despues -->

<!-- tabla:dnbr-criterio -->
| Entrada E2 | Peor fecha | Quemado quitado ha | Quemado ingenuo ha | Pérdida % |
| --- | --- | --- | --- | --- |
| png | 2026-08-08_S2B | 356,20 | 35.522,36 | 1,0027 |
| jpg90 | 2026-08-08_S2B | 377,96 | 34.784,44 | 1,0866 |
| png60 | 2026-07-29_S2B | 361,80 | 35.776,44 | 1,0113 |
| jpg60 | 2026-08-08_S2B | 425,16 | 33.616,80 | 1,2647 |
<!-- /tabla:dnbr-criterio -->

<!-- tabla:cadenas-recomendadas -->
| Esc. | Fuego | Área quemada; cierre en segunda fila |
| --- | --- | --- |
| 1 | `semilla_255_b8a` → `destello` | `superposicion_rellenar` → `nbr_indefinido` → `cercania_evento` → `componente_sin_carbon` → `cierre_40m` |
| 2 | `semilla_255_b8a_salvo_jpeg_grueso` → `destello` → `persistencia_swir` | `superposicion_rellenar` → `agua_worldcover_y_nbr_indefinido` → `cercania_evento` → `componente_sin_carbon` → `cierre_40m` |
| 3 | `b12_b11` → `destello` | `nbr_indefinido` → `cercania_evento` → `componente_sin_carbon` → `cierre_40m` |
| 4 | `b12_b11` → `destello` | `agua_worldcover_y_nbr_indefinido` → `cercania_evento` → `roteta_sin_focos_sin_fuego` → `componente_sin_carbon` → `cierre_40m` |
<!-- /tabla:cadenas-recomendadas -->

Condiciones: E1/E2 con **True Color `cb_optimizado` y SWIR `hcv`**. Superposiciones solo con la barra de la descarga básica: salto > 20 DN en medianas de filas del 10 % superior. Incoherencia entre B04 de ambas imágenes > 0,02 en PNG; en JPEG > 0,06 bajo la rodilla o > 0,5 sobre ella, componentes ≥ 5 px y margen de 1 px. Umbrales ajustados en la exportación del 24 jul, sin validación independiente. Sin barra, no se activa. Fuente: `tabla_umbrales` y `medido_aparte.superposicion_sin_barra`.
Semilla: en PNG y `jpg90`, en ambas cadenas. En JPEG con píxel > 40 m, E1 la conserva; E2 la retira y usa persistencia. La pérdida de E1 de 5/10 a 4/10 llamas el 24 jul corresponde a la simulación con vecino. Con media 3×3, el ingenuo ya da 4/10 y los filtros conservan las cuatro (§5). El corte de 40 m separa los formatos medidos; no está validado entre ellos. E3/E4 exigen **bandas en bruto A7, incluida B11**. Un GeoTIFF de 8 bits A6 sigue la cadena de imágenes compatible con sus datos; el contenedor no recupera bandas.
La cercanía queda **condicionada**: elimina componentes a > 5 km del ancla formada por fuego, mayor componente y trozos ≥ 30 ha cuya mitad tiene BAI ≥ 0,3·mediana del mayor. El radio se ajustó el 26 jul; 30 ha viene de EFFIS/MODIS; 0,3, del filtro de carbón. El ancla se eligió mirando las fechas posteriores: ya no son independientes para este paso. En Tres Cantos elimina hasta **14,8 ha** de otro incendio lejano. Para cartografiar todo lo quemado, desactivarla. Fuente: `cercania`.
El cierre tiene radio **40 m**, redondeado a píxeles: 5×5 a 20 m y 3×3 a 60 m. Se eligió entre 20, 40 y 60 m mirando ambas fechas; falta validación independiente de esa elección.

**Tabla principal de mejora.** `dos_filas.tabla`. La referencia ingenua está en §1. Los filtros solos cambian la IoU 0,005 a 0,042 y la CE -6,69 a -0,88 puntos. El descenso de OE viene del cierre, que sube su CE. En **ninguna de las 20 combinaciones** los filtros juntos suben la OE más de un punto; el criterio se aplica paso a paso, no como garantía para la suma.
<!-- tabla:dos-filas -->
| Esc. | Fecha | Entrada | Fila | IoU | CE % | OE % | Error área % | FP fuera ha | Gris ha | Llamas | Falso fuego px/comp. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 24jul | png | filtros de FP | 0,726 | 10,9 | 20,3 | -9,1 | 91,8 | 4.894,2 | 9/9 | 5/2 |
| 1 | 24jul | png | filtros + cierre | 0,774 | 14,5 | 10,9 | 5,8 | 141,4 | 5.791,6 | 9/9 | 5/2 |
| 1 | 24jul | jpg90 | filtros de FP | 0,726 | 10,9 | 20,3 | -9,2 | 69,7 | 4.855,9 | 9/9 | 0/0 |
| 1 | 24jul | jpg90 | filtros + cierre | 0,748 | 12,9 | 15,9 | -2,0 | 81,1 | 5.238,6 | 9/9 | 0/0 |
| 1 | 24jul | png60 | filtros de FP | 0,731 | 10,8 | 19,9 | -8,8 | 90,4 | 4.901,4 | 10/10 | 0/0 |
| 1 | 24jul | png60 | filtros + cierre | 0,783 | 14,8 | 9,3 | 8,2 | 127,8 | 5.890,3 | 10/10 | 0/0 |
| 1 | 24jul | jpg60 | filtros de FP | 0,726 | 10,3 | 20,9 | -10,4 | 51,1 | 4.663,4 | 4/10 | 0/0 |
| 1 | 24jul | jpg60 | filtros + cierre | 0,736 | 11,9 | 18,2 | -5,7 | 55,8 | 4.907,5 | 4/10 | 0/0 |
| 1 | 26jul | png | filtros de FP | 0,777 | 4,7 | 19,2 | -12,1 | 47,8 | 3,0 | 18/22 | 1/1 |
| 1 | 26jul | png | filtros + cierre | 0,804 | 13,5 | 8,1 | 10,0 | 61,2 | 3,2 | 18/22 | 1/1 |
| 1 | 26jul | jpg90 | filtros de FP | 0,757 | 5,7 | 20,7 | -12,9 | 492,1 | 2,2 | 8/22 | 113/16 |
| 1 | 26jul | jpg90 | filtros + cierre | 0,777 | 9,9 | 15,0 | -2,3 | 522,5 | 2,2 | 8/22 | 113/16 |
| 1 | 26jul | png60 | filtros de FP | 0,773 | 5,9 | 18,8 | -11,6 | 86,0 | 3,2 | 10/22 | 0/0 |
| 1 | 26jul | png60 | filtros + cierre | 0,797 | 15,4 | 6,7 | 13,0 | 107,6 | 3,2 | 10/22 | 0/0 |
| 1 | 26jul | jpg60 | filtros de FP | 0,737 | 6,9 | 22,0 | -14,2 | 442,8 | 2,9 | 1/22 | 22/6 |
| 1 | 26jul | jpg60 | filtros + cierre | 0,744 | 9,8 | 19,0 | -8,1 | 466,6 | 2,9 | 1/22 | 22/6 |
| 2 | 24jul | png | filtros de FP | 0,729 | 10,4 | 20,3 | -9,6 | 88,6 | 4.890,4 | 9/9 | 0/0 |
| 2 | 24jul | png | filtros + cierre | 0,778 | 14,0 | 10,9 | 5,1 | 137,4 | 5.786,1 | 9/9 | 0/0 |
| 2 | 24jul | jpg90 | filtros de FP | 0,729 | 10,4 | 20,3 | -9,7 | 66,9 | 4.851,9 | 9/9 | 0/0 |
| 2 | 24jul | jpg90 | filtros + cierre | 0,752 | 12,3 | 16,0 | -2,6 | 77,0 | 5.233,8 | 9/9 | 0/0 |
| 2 | 24jul | png60 | filtros de FP | 0,734 | 10,2 | 19,9 | -9,3 | 88,2 | 4.896,0 | 10/10 | 0/0 |
| 2 | 24jul | png60 | filtros + cierre | 0,787 | 14,4 | 9,3 | 7,5 | 124,2 | 5.883,5 | 10/10 | 0/0 |
| 2 | 24jul | jpg60 | filtros de FP | 0,729 | 9,8 | 20,9 | -10,8 | 40,7 | 4.660,2 | 5/10 | 0/0 |
| 2 | 24jul | jpg60 | filtros + cierre | 0,739 | 11,5 | 18,2 | -6,2 | 42,8 | 4.903,9 | 5/10 | 0/0 |
| 2 | 26jul | png | filtros de FP | 0,778 | 4,7 | 19,2 | -12,2 | 46,6 | 3,0 | 18/22 | 1/1 |
| 2 | 26jul | png | filtros + cierre | 0,805 | 13,3 | 8,1 | 9,8 | 58,4 | 3,2 | 18/22 | 1/1 |
| 2 | 26jul | jpg90 | filtros de FP | 0,757 | 5,6 | 20,7 | -13,0 | 478,4 | 2,2 | 8/22 | 7/5 |
| 2 | 26jul | jpg90 | filtros + cierre | 0,777 | 9,8 | 15,1 | -2,5 | 508,2 | 2,2 | 8/22 | 7/5 |
| 2 | 26jul | png60 | filtros de FP | 0,773 | 5,8 | 18,8 | -11,7 | 85,3 | 3,2 | 10/22 | 0/0 |
| 2 | 26jul | png60 | filtros + cierre | 0,798 | 15,3 | 6,7 | 12,9 | 106,9 | 3,2 | 10/22 | 0/0 |
| 2 | 26jul | jpg60 | filtros de FP | 0,738 | 6,7 | 22,1 | -14,4 | 332,3 | 2,9 | 1/22 | 5/4 |
| 2 | 26jul | jpg60 | filtros + cierre | 0,745 | 9,6 | 19,1 | -8,4 | 352,1 | 2,9 | 1/22 | 5/4 |
| 3 | 24jul | bandas | filtros de FP | 0,726 | 10,9 | 20,3 | -9,1 | 91,4 | 4.892,0 | 9/9 | 0/0 |
| 3 | 24jul | bandas | filtros + cierre | 0,774 | 14,5 | 10,9 | 5,8 | 140,5 | 5.789,3 | 9/9 | 0/0 |
| 3 | 26jul | bandas | filtros de FP | 0,777 | 4,7 | 19,2 | -12,1 | 47,6 | 3,0 | 18/22 | 1/1 |
| 3 | 26jul | bandas | filtros + cierre | 0,804 | 13,5 | 8,1 | 10,0 | 60,5 | 3,2 | 18/22 | 1/1 |
| 4 | 24jul | bandas | filtros de FP | 0,751 | 6,9 | 20,5 | -13,2 | 6,0 | 4.361,4 | 9/9 | 0/0 |
| 4 | 24jul | bandas | filtros + cierre | 0,800 | 11,0 | 11,2 | 1,3 | 11,7 | 5.253,4 | 9/9 | 0/0 |
| 4 | 26jul | bandas | filtros de FP | 0,783 | 3,4 | 19,5 | -13,7 | 2,0 | 2,7 | 18/22 | 1/1 |
| 4 | 26jul | bandas | filtros + cierre | 0,812 | 12,4 | 8,3 | 8,5 | 2,5 | 2,8 | 18/22 | 1/1 |
<!-- /tabla:dos-filas -->

**Ablación.** Quitar un paso mide su aportación marginal, no la de §3. En E1, sin cierre, quitar agua añade hasta **437,5 ha** de FP fuera; quitar cercanía, **560,9 ha**; quitar carbón, **917,0 ha**. La semilla también cambia el ancla. Las superposiciones no actúan en simulaciones sin barra. La alternativa E4 con persistencia sigue quitando **7 px** de fuego real en la zona gris del 24 jul y **3 px** el 26, sin limpiar falso fuego. Fuentes: `criterio_por_paso`, `alternativas.4+persistencia_swir` y `cadenas.4.por_que`.
**Tiempo.** Sumando lectura, inversa, detector y filtros de `cadenas.*.tiempos` y `carga_s`: E1 PNG ≈ **4,1 s**, E3 ≈ **2,0 s** y E4 ≈ **4,1 s**. La medición de punta a punta de E2 incluye R07 y está en §5. Son tiempos de máquina compartida; no incluyen descargar datos ni toda la aplicación. Conviene probar primero la previa y parar cuando R07 acepta una referencia.

## 5. Validación

**Fuera de muestra.** `fuera_de_muestra`: Sierra Oeste 29 jul, 2 y 8 ago frente a la unión temporal EMS; Tres Cantos 13 y 15 ago frente a EFFIS 2025. No hay IoU de la misma adquisición. Cada rango cubre las entradas enumeradas. «Referencia conservada» es porcentaje del quemado de referencia que detectaba el ingenuo; no es exhaustividad absoluta. Puede superar el 100 % tras el cierre.
<!-- tabla:fuera-muestra -->
| Escena | Esc. | Entradas del rango | FP ingenuo ha | FP filtros ha | Ref. conservada % | FP + cierre ha | Ref. + cierre % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-07-29_S2B | 1 | png, jpg90, png60, jpg60 | 2.026,4 a 4.503,7 | 13,5 a 791,6 | 99,2 a 100,0 | 16,5 a 1.089,0 | 104,3 a 118,4 |
| 2026-07-29_S2B | 2 | png, jpg90, png60, jpg60 | 2.026,4 a 4.503,7 | 4,8 a 776,2 | 98,8 a 100,0 | 5,4 a 1.066,7 | 104,3 a 118,3 |
| 2026-07-29_S2B | 3 | bandas | 4.464,6 | 9,8 | 99,2 | 12,3 | 116,0 |
| 2026-07-29_S2B | 4 | bandas | 4.464,6 | 1,5 | 98,3 | 1,5 | 115,0 |
| 2026-08-02_S2A | 1 | png, jpg90, png60, jpg60 | 950,8 a 1.586,8 | 189,0 a 441,0 | 99,9 a 100,0 | 232,2 a 461,8 | 105,1 a 120,7 |
| 2026-08-02_S2A | 2 | png, jpg90, png60, jpg60 | 950,8 a 1.586,8 | 2,5 a 322,2 | 99,9 a 100,0 | 3,2 a 337,1 | 105,0 a 120,6 |
| 2026-08-02_S2A | 3 | bandas | 1.247,8 | 190,2 | 100,0 | 260,9 | 119,7 |
| 2026-08-02_S2A | 4 | bandas | 1.247,8 | 3,3 | 99,6 | 4,0 | 119,2 |
| 2026-08-08_S2B | 1 | png, jpg90, png60, jpg60 | 1.453,7 a 2.922,0 | 18,4 a 594,7 | 99,8 a 100,0 | 21,6 a 883,8 | 104,1 a 118,4 |
| 2026-08-08_S2B | 2 | png, jpg90, png60, jpg60 | 1.453,7 a 2.922,0 | 13,3 a 579,2 | 99,8 a 100,0 | 14,2 a 857,8 | 104,2 a 118,3 |
| 2026-08-08_S2B | 3 | bandas | 2.872,6 | 577,0 | 100,0 | 863,3 | 117,8 |
| 2026-08-08_S2B | 4 | bandas | 2.872,6 | 7,1 | 99,2 | 8,6 | 116,8 |
| 2025-08-13_S2B | 1 | png, jpg90, png60, jpg60 | 254,2 a 557,3 | 1,4 a 203,9 | 99,3 a 99,4 | 1,4 a 301,9 | 104,8 a 116,3 |
| 2025-08-13_S2B | 3 | bandas | 547,3 | 174,6 | 99,3 | 259,2 | 114,5 |
| 2025-08-15_S2C | 1 | png, jpg90, png60, jpg60 | 391,7 a 663,4 | 1,8 a 79,9 | 99,1 a 100,0 | 1,8 a 97,6 | 105,2 a 117,6 |
| 2025-08-15_S2C | 3 | bandas | 601,1 | 34,6 | 99,1 | 46,2 | 115,5 |
<!-- /tabla:fuera-muestra -->

Las bases E1/E3 y las piezas de E2/E4 cumplen el criterio por paso; los pasos heredados publican su coste sin volver a juzgarse, y el límite del 1 % no se aplica a la pérdida acumulada de la cadena entera. Las tres variantes de suelo y el dNBR solo quedan fuera por su coste en quemado de referencia (§4, `criterio_alternativas`); el cierre no sirve para compensar ese incumplimiento. Las tres fechas de Sierra Oeste ya se usaron para escoger el ancla y para decidir estos descartes: no son una prueba independiente de esas decisiones. La validación independiente del ancla queda en Tres Cantos y su referencia EFFIS gruesa.

**Exportaciones reales.** 24 jul, analítica PNG y básica PNG/JPG. Medida buena: `resultados_cadena.json → exportacion_real`; no los veredictos antiguos de `resultados_exportacion_real.json → filtros_familias`.
<!-- tabla:exportaciones -->
| Exportación | Cadena con cierre | IoU | CE % | OE % | Error área % | FP fuera ha | Gris ha | Llamas | Falso fuego px/comp. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| analitica_png | ingenuo | 0,707 | 13,4 | 20,7 | -7,0 | 2.012,9 | 5.139,2 | 10/10 | 2/1 |
| analitica_png | E1 | 0,767 | 14,7 | 11,6 | 5,2 | 141,6 | 5.640,3 | 10/10 | 0/0 |
| analitica_png | E2 | 0,770 | 14,2 | 11,7 | 4,5 | 141,6 | 5.638,9 | 10/10 | 0/0 |
| basica_png | ingenuo | 0,674 | 16,1 | 22,6 | -6,4 | 4.670,5 | 5.900,3 | 10/11 | 302/55 |
| basica_png | E1 | 0,776 | 15,1 | 10,0 | 7,4 | 106,4 | 5.947,4 | 10/11 | 0/0 |
| basica_png | E2 | 0,779 | 14,7 | 10,1 | 6,9 | 105,8 | 5.937,9 | 10/11 | 0/0 |
| basica_jpg | ingenuo | 0,688 | 13,0 | 23,4 | -10,7 | 2.120,9 | 5.249,5 | 4/11 | 279/74 |
| basica_jpg | E1 | 0,723 | 12,0 | 19,8 | -7,5 | 27,8 | 4.844,4 | 3/11 | 0/0 |
| basica_jpg | E2 | 0,726 | 11,6 | 19,8 | -8,1 | 27,5 | 4.843,7 | 4/11 | 12/4 |
<!-- /tabla:exportaciones -->

**Reducción a 60 m.** [R01, §7](render-a-reflectancia.md) ya distingue el `NEAREST` declarado por el grafo de la reducción de los 20 m nativos. En la B12 float32 de la analítica, [R12](../prototipos/r12-exportaciones/resultados_reduccion.json) mide **r = 0,9905** con medias de bloques 3×3 alineados con la tesela, frente a **0,9417** con vecino. Favorece esa reducción, sin identificar el algoritmo del servidor. El experimento [`auditoria.py --media3`](../prototipos/r5-falsos-positivos/auditoria.py) mide la sensibilidad de E1 y guarda [estos resultados](../prototipos/r5-falsos-positivos/resultados_media3.json). La tabla muestra **vecino → media 3×3**; la simulación oficial sigue usando vecino.

| Fecha | Entrada | IoU sin cierre | IoU con cierre | FP fuera sin cierre ha | FP fuera con cierre ha | Llamas ingenuo | Llamas E1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 24jul | png60 | 0,7306 → 0,7345 | 0,7833 → 0,7740 | 90,4 → 75,2 | 127,8 → 90,0 | 10/10 → 10/10 | 10/10 → 10/10 |
| 24jul | jpg60 | 0,7257 → 0,7232 | 0,7361 → 0,7311 | 51,1 → 78,5 | 55,8 → 85,7 | 5/10 → 4/10 | 4/10 → 4/10 |
| 26jul | png60 | 0,7729 → 0,7857 | 0,7974 → 0,7986 | 86,0 → 37,8 | 107,6 → 44,3 | 10/22 → 10/22 | 10/22 → 10/22 |
| 26jul | jpg60 | 0,7371 → 0,7318 | 0,7444 → 0,7366 | 442,8 → 427,3 | 466,6 → 439,9 | 1/22 → 2/22 | 1/22 → 2/22 |

Las cifras de 60 m dependen de la reducción supuesta. Con la media, los FP fuera de E1 bajan en PNG ambas fechas; en JPEG suben el 24 jul y bajan el 26 jul, con y sin cierre. Los filtros conservan todas las llamas que detecta el ingenuo en estas cuatro entradas con media.

La media de R05 usa los centros `(1 + 3i, 1 + 3j)` nativos: equivale a bloques 3×3 sin solape, alineados con su malla de 60 m. La última fila incompleta repite el borde. **La alineación no es idéntica a la de R12:** sus bloques, anclados a T30TUK, empiezan dos filas nativas (40 m) más al sur en este recorte. Esta tabla no reproduce exactamente la reducción que mejor ajusta la exportación real.

**Zona gris del 24 jul.** resultados_zona_gris.json, `verdad`, `resumen_pasos` y `conclusiones`. La verdad aproximada combina dNBR del 16→24 y 16→23 jul, la previa del 21 donde el 16 está nublado y EMS fechado. Las clases se construyen **sin `AOI03_DEL_M0`**, con la misma regla en dominio y zona gris; M0 solo es la respuesta de calibración. Una clase va a quemado con ≥90 % de M0, a FP con ≤10 % y a dudoso entre ambos, salvo las excepciones sin muestra descritas en el JSON. `senal_lejos_de_ems` contiene **15,23 %** de M0, pasa a **dudoso** y cubre **279,5 ha** de zona gris. El JSON anterior tenía 278,1 ha: al excluir M0 también en esta zona cambian ligeramente las fronteras de las clases. La pureza global del grupo quemado es **97,9 %**, pero varía donde actúa cada filtro.

<!-- tabla:gris-calibracion -->
| Clase (sin M0) | Grupo | Dominio ha | Quemado de M0 % | Zona gris ha |
| --- | --- | --- | --- | --- |
| `sin_previa` | dudoso | 186,6 | 0,71 | 15,0 |
| `previo_en_ems` | fp | 94,5 | 5,42 | 160,6 |
| `previo_fuera_de_ems` | fp | 606,8 | 0,02 | 219,7 |
| `borde_de_lo_quemado` | dudoso | 1.229,5 | 76,12 | 1.417,6 |
| `quemado_ems_23jul` | quemado | — | — | 499,7 |
| `quemado_dnbr` | quemado | 6.642,2 | 97,86 | 3.284,1 |
| `conflicto_25jul` | dudoso | 420,8 | 69,75 | 341,2 |
| `borde_de_ems` | dudoso | 260,8 | 43,56 | 385,2 |
| `senal_lejos_de_ems` | dudoso | 173,6 | 15,23 | 279,5 |
| `nunca_quemado` | fp | 14.113,1 | 0,84 | 28.056,5 |
| `quemado_despues` | fp | 10.883,2 | 0,70 | 20.278,1 |
| `cambio_moderado` | dudoso | 631,0 | 47,44 | 1.685,8 |
| `sin_cambio_bajo_humo` | dudoso | 93,8 | 4,74 | 4.798,3 |
<!-- /tabla:gris-calibracion -->
<!-- tabla:zona-gris -->
| Paso | Uso | Acción | Quemado ha | Pureza por caso % | Quemado corregido ha | FP ha | Dudoso ha | Casos sin pureza |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `cierre_40m` | Cadena | Añade | 78,8 a 310,2 | 96,5 a 98,3 | 76,0 a 303,1 | 55,4 a 246,6 | 109,4 a 467,7 | 0 |
| `cercania_evento` | Cadena | Quita | 0,0 a 0,3 | — | 0,0 | 0,0 a 18,7 | 0,1 a 7,6 | 5 |
| `suelo_claro_sin_fuego` | Alternativa | Quita | 48,6 a 92,5 | 48,8 a 67,6 | 23,7 a 62,5 | 47,5 a 57,7 | 84,8 a 101,3 | 0 |
| `componente_sin_carbon` | Cadena | Quita | 2,4 a 20,2 | 85,7 a 100,0 | 2,1 a 19,0 | 9,4 a 99,7 | 43,8 a 149,2 | 2 |
| `roteta_sin_focos_sin_fuego` | Cadena | Quita | 111,1 | 12,1 | 13,4 | 190,6 | 226,5 | 0 |
| `semilla_255_b8a` | Cadena | Quita | 0,0 a 0,3 | 100,0 | 0,0 a 0,3 | 0,0 a 17,6 | 0,0 a 6,1 | 0 |
| `semilla_255_b8a_salvo_jpeg_grueso` | Cadena | Quita | 0,0 | — | 0,0 | 0,0 | 0,0 | 0 |
| `dnbr_o_suelo_claro_sin_fuego` | Alternativa | Quita | 48,6 a 98,3 | 48,8 a 68,1 | 23,7 a 66,9 | 187,2 a 203,8 | 100,5 a 111,4 | 0 |
| `suelo_claro_o_swir1_sin_fuego` | Alternativa | Quita | 55,8 | 51,1 | 28,5 | 49,1 | 105,2 | 0 |
| `dnbr_bajo` | Alternativa | Quita | 1,1 a 3,2 | 42,9 a 46,2 | 0,9 a 1,5 | 162,4 a 202,3 | 14,4 a 25,2 | 2 |
<!-- /tabla:zona-gris -->

La tabla mide quitar el paso de la fila de filtros; para el cierre, quitarlo de la cadena entera. Las alternativas de suelo/dNBR se miden en su cadena alternativa y se identifican como tales. **Cada fila se multiplica por su propia pureza antes de tomar mínimo y máximo**; no se multiplican los extremos por una media. La corrección transfiere al exterior la pureza local del dominio y no convierte la zona gris en verdad exacta. Los casos sin muestra de pureza se cuentan aparte: sus áreas positivas quedan sin estimar. Roteta quita 111,1 ha clasificadas como quemado, que pasan a **13,4 ha** estimadas. Las **4.554,8 ha** que antes se llamaban quemado probable se reparten en **69,5 % quemado, 3,8 % FP, 26,6 % dudoso**. El 26 jul no se puntúa: ningún paso cambia la zona gris más de **2,2 ha**.

No hay muestra de pureza para estimar el quemado que quita la fila de filtros en **E1 png60 y E2 png60**; se indica sin estimación, nunca como cero. E2 con PNG de 20 m sí tiene muestra tras heredar el carbón: la estimación corregida es **7,1 ha** de quemado quitado por los filtros y **253,6 ha** añadido por el cierre. En la fila de cercanía, el 0,0 corregido solo describe los casos estimables: otros cinco quedan sin estimación y no permiten concluir que la pérdida sea nula.

Las dos aportaciones de cada cadena en PNG o bandas, para el 24 jul:

<!-- tabla:gris-cadenas -->
| Esc. | Entrada | Cambio | Quemado ha | Quemado corregido ha | FP ha | Dudoso ha |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | bandas | Filtros: quitan | 6,7 | 6,1 | 209,6 | 179,5 |
| 3 | bandas | Cierre: añade | 258,2 | 253,8 | 198,5 | 440,6 |
| 4 | bandas | Filtros: quitan | 117,8 | 17,7 | 401,3 | 407,2 |
| 4 | bandas | Cierre: añade | 310,2 | 303,1 | 114,1 | 467,7 |
| 1 | png | Filtros: quitan | 7,7 | 7,1 | 210,1 | 178,0 |
| 1 | png | Cierre: añade | 258,2 | 253,6 | 199,4 | 439,9 |
| 2 | png | Filtros: quitan | 7,7 | 7,1 | 211,7 | 180,2 |
| 2 | png | Cierre: añade | 258,2 | 253,6 | 198,5 | 439,1 |
<!-- /tabla:gris-cadenas -->

**Casos de prueba.** `resultados_robustez.json → casos`: las filas siguientes vuelven a medir E1 con cierre en cada render y lectura. SWIR lineal cambia el significado del 255 y fabrica fuego; retirarlo también pierde llamas. Con True Color lineal, el destello no actúa porque la inversa no supera 0,40. El filtro de superposiciones marcaría 99,4–100 % si hubiera barra con un render incompatible. Recorte y `tamanos-distintos` exigen leer y alinear ambas mallas; no se comparan FP absolutos entre encuadres. `true-color-hoc` necesita su inversa. B12-B11-B8A no se puede leer como B12-B8A-B04; aun corrigiendo canales, el render True Color queda sin identificar. Los casos del 26 jul son **S2A**, con cobertura del 100 %, frente al 43,8 % de S2B: sus llamas no son una réplica de la tabla principal.

<!-- tabla:casos-robustez -->
| Fecha | Caso | Lectura (con cierre) | IoU | CE % | OE % | Error área % | FP fuera ha | Gris ha | Llamas | Falso fuego px/comp. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 24jul | cb-por-defecto | por_defecto | 0,774 | 14,5 | 10,9 | 5,8 | 141,4 | 5.791,6 | 9/9 | 5/2 |
| 24jul | cb-por-defecto-jpg | por_defecto | 0,748 | 12,9 | 15,9 | -2,0 | 81,1 | 5.238,6 | 9/9 | 0/0 |
| 24jul | png-lineal | por_defecto | 0,770 | 15,0 | 10,8 | 6,6 | 580,7 | 5.894,9 | 9/9 | 1912/224 |
| 24jul | png-lineal | r01 | 0,772 | 14,4 | 11,2 | 5,3 | 136,3 | 5.744,1 | 8/9 | 0/0 |
| 24jul | recorte-reescalado | por_defecto | 0,772 | 15,9 | 9,6 | 7,8 | 190,6 | 5.873,2 | 9/9 | 11/4 |
| 24jul | recorte-reescalado | r01 | 0,774 | 15,3 | 10,0 | 6,6 | 131,4 | 5.782,3 | 7/9 | 0/0 |
| 24jul | tamanos-distintos | por_defecto | 0,770 | 15,1 | 10,8 | 6,6 | 576,1 | 5.888,2 | 9/9 | 1912/224 |
| 24jul | tamanos-distintos | r01 | 0,773 | 14,3 | 11,2 | 5,2 | 134,7 | 5.739,0 | 8/9 | 0/0 |
| 24jul | true-color-hoc | por_defecto | 0,770 | 15,0 | 10,8 | 6,6 | 579,0 | 5.896,6 | 9/9 | 1904/221 |
| 24jul | true-color-hoc | r01 | 0,772 | 14,4 | 11,2 | 5,3 | 136,3 | 5.744,3 | 8/9 | 0/0 |
| 24jul | swir-b12-b11-b8a | por_defecto | 0,339 | 2,7 | 65,8 | -64,3 | 0,0 | 1.459,4 | 4/9 | 0/0 |
| 24jul | swir-b12-b11-b8a | r01 | 0,338 | 2,4 | 65,9 | -64,6 | 0,0 | 1.447,4 | 0/9 | 0/0 |
| 24jul | swir-b12-b11-b8a | bandas_del_caso | 0,764 | 15,9 | 10,7 | 7,8 | 1.029,1 | 6.139,6 | 8/9 | 0/0 |
| 26jul | cb-por-defecto | por_defecto | 0,757 | 11,8 | 15,7 | -1,0 | 60,7 | 18.176,4 | 16/22 | 36/6 |
| 26jul | cb-por-defecto-jpg | por_defecto | 0,711 | 8,4 | 23,9 | -14,0 | 385,0 | 16.590,7 | 6/22 | 21/5 |
| 26jul | png-lineal | por_defecto | 0,757 | 12,0 | 15,5 | -0,5 | 776,2 | 18.198,3 | 19/22 | 2323/217 |
| 26jul | png-lineal | r01 | 0,755 | 11,5 | 16,3 | -2,1 | 46,2 | 17.903,5 | 1/22 | 2/1 |
| 26jul | recorte-reescalado | por_defecto | 0,749 | 13,0 | 15,7 | -2,2 | 36,7 | 17.218,6 | 17/22 | 19/6 |
| 26jul | recorte-reescalado | r01 | 0,750 | 12,4 | 16,1 | -3,4 | 28,7 | 17.030,5 | 1/22 | 0/0 |
| 26jul | tamanos-distintos | por_defecto | 0,755 | 12,0 | 15,8 | -0,9 | 768,1 | 18.194,1 | 19/22 | 2323/217 |
| 26jul | tamanos-distintos | r01 | 0,755 | 11,4 | 16,4 | -2,2 | 45,8 | 17.893,3 | 1/22 | 2/1 |
| 26jul | true-color-hoc | por_defecto | 0,756 | 12,1 | 15,6 | -0,6 | 775,0 | 18.197,8 | 19/22 | 2312/213 |
| 26jul | true-color-hoc | r01 | 0,755 | 11,5 | 16,3 | -2,1 | 42,2 | 17.903,5 | 1/22 | 0/0 |
| 26jul | swir-b12-b11-b8a | por_defecto | 0,100 | 5,8 | 89,9 | -88,9 | 6,0 | 5.115,5 | 18/22 | 55/5 |
| 26jul | swir-b12-b11-b8a | r01 | 0,076 | 6,0 | 92,4 | -91,6 | 0,1 | 4.929,0 | 0/22 | 0/0 |
| 26jul | swir-b12-b11-b8a | bandas_del_caso | 0,762 | 12,8 | 14,1 | 2,0 | 1.129,2 | 18.198,2 | 1/22 | 0/0 |
<!-- /tabla:casos-robustez -->
**Sensibilidad.** `sensibilidad.tabla` y `resumen`: cada umbral a ±20 %, uno por vez, sobre ambas fechas y exportaciones reales. Da **4 combinaciones frágiles, 5 con más FP y 41 robustas, de 50**. Los umbrales de suelo ya no forman parte del barrido recomendado; sus medidas de familia se guardan aparte en `alternativas_suelo_familia`. No se estudian interacciones. La tabla da la fila sin cierre, salvo para el cierre; las variaciones de llamas acompañan a sus recuentos nominales de §4–§5.
<!-- tabla:umbrales-fragiles -->
| Esc. | Paso / umbral | Nominal | ×0,8 / ×1,2 | ΔCE pp ×0,8 | ΔOE pp ×0,8 | Δllamas ×0,8 | Δfalso fuego px ×1,2 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `semilla_255_b8a` / b8a | 0,300 | 0,240 / 0,360 | -0,03 a 0,10 | 0,00 a 0,02 | -3 a 0 | 0 a 234 |
| 1 | `cierre_40m` / metros | 40,000 | 32,000 / 48,000 | -2,77 a 0,00 | 0,00 a 9,09 | 0 | 0 |
| 2 | `semilla_255_b8a_salvo_jpeg_grueso` / b8a | 0,300 | 0,240 / 0,360 | -0,03 a 0,12 | -0,01 a 0,02 | -3 a 0 | 0 a 21 |
| 2 | `cierre_40m` / metros | 40,000 | 32,000 / 48,000 | -2,78 a 0,00 | 0,00 a 9,03 | 0 | 0 |
<!-- /tabla:umbrales-fragiles -->

Persistencia SWIR es frágil medida sola: a 0,28 pierde **487 px** de fuego emisor el 24 jul; dentro de la cadena 2 queda como «más FP» al subirla, porque los otros pasos amortiguan la pérdida. Carbón a 0,24 deja pasar cicatriz; no se debe confundir robustez de una cadena con seguridad universal de cada filtro. Fuentes: `tabla_umbrales` y `sensibilidad.resumen`.

**Tiempo de E2, por partes.** `tiempo_escenario_2.total`: lectura, inversa, detectores, filtros y registro de R07. Suma las medianas de tres repeticiones de cada cálculo, con la lectura medida aparte: no es una medición de punta a punta. Sin humo ni salidas ya llega a 9,67 s; con la dirección del humo de R06 (~0,6 s) pasaría de 10 s. «Previa leída» conserva en memoria esa lectura; no elimina el registro ni el alineado. El presupuesto de 10 s se tiene que volver a comprobar en el portátil del reto.

<!-- tabla:tiempo-e2 -->
| Entrada E2 | En frío, una referencia s | En frío, biblioteca s | Previa leída, una referencia s | Previa leída, biblioteca s |
| --- | --- | --- | --- | --- |
| 24 jul png (20 m) | 7,83 | 9,67 | 7,17 | 9,01 |
| básica real (PNG, ~58 m) | 3,14 | 4,53 | 2,48 | 3,87 |
<!-- /tabla:tiempo-e2 -->

## 6. Escenario 1 frente a datos externos

Esta tabla enumera las **cadenas donde se recomienda** cada paso, no todas aquellas donde sería técnicamente posible. Las cinco bandas son B02, B03, B04, B8A y B12. Ningún paso final necesita MDT. El catálogo sí usa datos externos para explicar causas; eso no los introduce en los filtros del escenario 1.
<!-- tabla:escenario-paso -->
| Paso | Necesita | Cadenas recomendadas | Condición |
| --- | --- | --- | --- |
| `semilla_255_b8a` | Cinco bandas de los PNG; render por defecto | 1 | Usar con las condiciones de §4 |
| `semilla_255_b8a_salvo_jpeg_grueso` | Cinco bandas de los PNG; formato y escala | 2 | Usar con las condiciones de §4 |
| `destello` | Cinco bandas de los PNG o bandas en bruto; escala | 1, 2, 3, 4 | Usar con las condiciones de §4 |
| `b12_b11` | Bandas en bruto con B11 | 3, 4 | Usar con las condiciones de §4 |
| `persistencia_swir` | Cinco bandas de los PNG y previa en bruto alineada | 2 | Usar con las condiciones de §4 |
| `superposicion_rellenar` | Dos PNG/JPG por defecto y barra de la descarga básica | 1, 2 | Usar con las condiciones de §4 |
| `nbr_indefinido` | B8A y B12 de los PNG o bandas en bruto | 1, 3 | Usar con las condiciones de §4 |
| `agua_worldcover_y_nbr_indefinido` | B8A y B12; WorldCover y georreferencia | 2, 4 | Usar con las condiciones de §4 |
| `cercania_evento` | Cinco bandas de los PNG o bandas en bruto; escala | 1, 2, 3, 4 | Condicionada al incendio principal |
| `roteta_sin_focos_sin_fuego` | Bandas en bruto con B11 y previa alineada | 4 | Usar con las condiciones de §4 |
| `componente_sin_carbon` | Cinco bandas de los PNG o bandas en bruto; fuego detectado. E2/E4 heredan E1/E3 | 1, 2, 3, 4 | Usar con las condiciones de §4 |
| `cierre_40m` | Máscara de área quemada y escala | 1, 2, 3, 4 | Segunda fila; opcional |
<!-- /tabla:escenario-paso -->

**Escala.** robustez, `escala.lee_escala` y `escala.resumen`: la leen cercanía (5 km y 30 ha), cierre y holgura del destello (40 m), y la condición de semilla de E2. El carbón ya no depende de la escala en ninguna cadena recomendada. La regla ingenua conserva sus parámetros en píxeles. Pedir a los mentores m/px o la caja cubierta. El lado largo solo da escala si se conoce la extensión: con la zona de R12, **85,7 km**, el error real es ≈0,1 %; en el recorte llega a **84,7 %**. R07 necesita datos externos y da error ≤ **0,002 %** en las consultas medidas. Sin escala acreditada, mantener píxeles, declarar cualquier supuesto y no aplicar radios físicos como si fueran conocidos.
Suponer 60 m sobre datos de 20 m encoge el cierre; suponer 20 m sobre datos de 60 m lo amplía a 120 m y la cercanía a 15 km. La tabla da cambios frente a la escala correcta de la misma entrada; las llamas no cambian. Véanse `escala.resumen.menos_correcta` y `escala.resumen.tabla`.

<!-- tabla:escala-robustez -->
| Escala supuesta | Fila | ΔIoU | ΔCE pp | ΔOE pp | ΔFP fuera ha | Δllamas |
| --- | --- | --- | --- | --- | --- | --- |
| 60 m supuestos sobre 20 m (png, jpg90) | Filtros | 0,000 a 0,000 | -0,03 a -0,01 | 0,00 | -20,4 a 9,2 | 0 |
| 60 m supuestos sobre 20 m (png, jpg90) | Con cierre | -0,018 a 0,004 | -4,75 a -1,24 | 2,96 a 4,33 | -30,4 a 1,6 | 0 |
| 20 m supuestos sobre 60 m (png60, jpg60) | Filtros | 0,000 | 0,00 | 0,00 | 4,3 a 520,2 | 0 |
| 20 m supuestos sobre 60 m (png60, jpg60) | Con cierre | -0,037 a 0,014 | 2,07 a 6,52 | -4,25 a -3,36 | 12,6 a 659,2 | 0 |
| píxel del lado largo (ver lado_largo) | Filtros | 0,000 a 0,000 | 0,00 | 0,00 | -11,5 a 0,0 | 0 |
| píxel del lado largo (ver lado_largo) | Con cierre | 0,000 | -0,01 a 0,00 | 0,00 | -11,5 a 0,0 | 0 |
| 20 m supuestos sobre las exportaciones reales | Filtros | 0,000 | 0,00 | 0,00 | 5,7 a 26,1 | 0 |
| 20 m supuestos sobre las exportaciones reales | Con cierre | -0,001 a 0,015 | 1,61 a 3,69 | -4,19 a -3,36 | 6,8 a 73,1 | 0 |
<!-- /tabla:escala-robustez -->

## 7. Lo que queda sin resolver

| Problema | Medida y recomendación |
| --- | --- |
| Pasto agostado | E1 PNG con cierre: **173,9/108,2 ha** en el dominio y **25,9/21,9 ha** fuera sin dominio, el 24/26 jul. `cadenas.1.lo_que_queda.*.png`. Mantenerlo como incertidumbre; no bajar brillo sin revisar omisión. |
| Las Navas con JPEG el 26 jul | E1 deja **394,8 ha** en `jpg90` y **363,6 ha** en `jpg60` con vecino; **390,5/362,5 ha** quedan en componentes anclados por falso fuego. `medido_aparte.las_navas_jpeg`. La persistencia de E2 limpia parte de ese falso fuego; no garantiza eliminar toda la cicatriz. |
| Fuego inventado por JPEG | E1 conserva **113/16** y **22/6 px/componentes** fuera el 26 jul con `jpg90`/`jpg60` (este último con vecino); E2 deja **7/5** y **5/4**. `dos_filas.tabla`. Priorizar PNG en la descarga. |
| Posible panel fotovoltaico | Firma de **16 px** en las bandas del 10 ago S2B. En esa escena, E1 PNG deja **15/1 px/componente** y E2, **0/0** (`fuego_sin_incendio`, Tres Cantos, `png`). La identidad del panel sigue sin confirmar (`ronda2.verificaciones`, familia fuego, `catalogo_revisado`). |
| Cultivo cosechado tras la previa | Catálogo exclusivo con bandas, fuera sin dominio: **2,6/1,9 ha**. `catalogo.*.bandas.quemado.fuera.ha`. El cambio temporal por cosecha se parece al fuego; la etiqueta además infracuenta cosechas en cultivos ya secos. |
| Humo | Los **9 filtros** se descartan. El residuo azul > **0,05** recupera **90–97 %** del humo denso del 24 jul según la verificación; usar `smoke` y `hidden_by_smoke` como capas informativas de zona oculta, sin borrar detecciones. |

**F0:** conservar ambas salidas, registrar el recuento de llamas y los supuestos de escala y reducción; acordar semilla y destello sin prometer pérdida nula. **F1:** comprobar render, orden de bandas, tamaños y barra antes de activar la cadena; rechazar la equivalencia «GeoTIFF = bandas». **Demo:** PNG, residuo azul como zona oculta, cifras de acuerdo con EMS y resultado precalculado. El jueves, confirmar formato, escala, permiso para datos externos y qué significa «caracterizar» para Indra.

## 8. Cómo reproducirlo

La batería de R15 cubre bordes, tipos, unidades, umbrales y ausencia de lecturas de EMS en los filtros. Con datos locales recalcula de forma independiente las dos filas PNG de E1 y las llamas; sin ellos omite esas pruebas. Los experimentos largos van aparte:

```bash
uv run --with pytest --with-requirements research/prototipos/r5-falsos-positivos/comun.py pytest research/prototipos/r5-falsos-positivos
uv run research/prototipos/r5-falsos-positivos/auditoria.py
uv run research/prototipos/r5-falsos-positivos/auditoria.py --media3
uv run research/prototipos/r5-falsos-positivos/recalcular_metricas.py
```

`auditoria.py` no lee los JSON para calcular las cifras. `recalcular_metricas.py` regenera las máscaras afectadas por la geometría de R09, coteja cada fila con las métricas anteriores y actualiza solo esas medidas y sus resúmenes. Conserva los tiempos medidos anteriormente.

Todo se ejecuta desde la raíz del repositorio, **un solo proceso pesado a la vez** y en este orden: `cadena.py` va primero, porque `zona_gris.py` y `robustez.py` importan sus cadenas y comparan sus resultados. `R05_CACHE` es la carpeta de la caché de severidad de EFFIS que usa `cicatriz.py`; si está vacía, la baja la primera vez (~2 min).

```bash
export R05_CACHE=<carpeta de la caché de EFFIS>
uv run research/prototipos/r5-falsos-positivos/cadena.py
uv run research/prototipos/r5-falsos-positivos/zona_gris.py
uv run research/prototipos/r5-falsos-positivos/robustez.py
uv run research/prototipos/r5-falsos-positivos/tablas.py --comprobar research/teledeteccion/falsos-positivos.md
```

Ejecuta cada comando cuando el anterior termine con `autocomprobación OK`. Escriben sus JSON junto al script y solo leen `data/external`. `robustez.py` instala además OpenCV (está en su cabecera) para cronometrar el registro de R07. **Sin red**, `uv run` no puede instalar dependencias: usa el intérprete de un entorno que `uv run` ya haya creado para estos scripts (`ls ~/.cache/uv/environments-v2/`), con `-B` para no escribir bytecode, y deja preparada antes la caché de EFFIS.

Duraciones medidas en esta pasada, en máquina compartida (`segundos_total` y suma de `segundos` de robustez):

<!-- tabla:duraciones -->
| Medición completa, esta pasada | Segundos | Minutos |
| --- | --- | --- |
| cadena.py | 2.859,6 | 47,66 |
| zona_gris.py | 692,7 | 11,54 |
| robustez.py | 1.125,9 | 18,77 |
<!-- /tabla:duraciones -->

Una ejecución anterior de `cadena.py` (48 min) detectó el 1,1269 % de pérdida del carbón en E2 con PNG de 20 m, que llevó al criterio de base y piezas de §4.

Las mediciones anteriores sirven para preparar el resto de la regeneración; no se han vuelto a ejecutar aquí:

| Script | Duración medida anteriormente | Resultado |
| --- | --- | --- |
| `comun.py` | 2–6 min | Autocomprobación y línea base. |
| `auxiliares.py` | ≈45 s | Prepara MDT, WorldCover y sol; necesita datos/red y escribe en `data/external`. |
| `suelo.py`, `cicatriz.py`, `oscuras.py`, `humo.py`, `contexto.py`, `fuego.py` | 15–21 min cada familia, con carga | Catálogo, filtros y sensibilidad. |
| `exportacion_real.py` | ≈3 min | Exportaciones reales R12. |

`tablas.py` no mide ni importa los prototipos: imprime todas las tablas desde los JSON. Con `--comprobar` termina con código 0 si cada bloque coincide literalmente, incluidas las tablas de §3 y §4. `cadena.py --comprobar-criterio` comprueba el criterio contra el JSON guardado, sin medir; admite una ruta a otro JSON para reproducir el fallo anterior. `--explorar` mide solo eventos y alternativas sin escribir. `zona_gris.py --verdad` solo construye y calibra la verdad, y `--resumir` rehace los resúmenes sin medir.

Para repetir la regresión del criterio sin volver a medir las imágenes:

```bash
R05_ANTERIOR=$(mktemp)
git show efce3763e91b40b092192b615969ee6982ff4c71:research/prototipos/r5-falsos-positivos/resultados_cadena.json > "$R05_ANTERIOR"
uv run research/prototipos/r5-falsos-positivos/cadena.py --comprobar-criterio "$R05_ANTERIOR"  # código 1: suelo claro
uv run research/prototipos/r5-falsos-positivos/cadena.py --comprobar-criterio  # código 0: bases y piezas
```

La caché EFFIS es necesaria para reproducir el catálogo completo sin red. Prepararla antes de la demo; su preparación en `auxiliares.py` sigue siendo una propuesta, sin modificar ese módulo aquí.

## 9. Límites

- Un incendio con dos fechas de verdad EMS de la misma adquisición. EMS mide acuerdo, no exactitud independiente. La referencia de otras fechas no demuestra cuándo ardió cada píxel.
- Las entradas oficiales de 60 m simulan vecino. §5 mide la sensibilidad a medias 3×3; su alineación difiere de la de los bloques de R12. Solo se probaron las exportaciones reales del 24 jul, con un encuadre.
- Máquina compartida, no portátil del reto; tiempos medidos de nuevo en esta pasada y sujetos a la carga concurrente.
- Verdad de zona gris aproximada, con M0 excluido de las entradas de las clases; corrección por pureza de cada caso transferida del dominio. Los grupos dudosos permanecen separados. La clase previa puede ser quemado real de otro incendio.
- Los casos del 26 jul proceden de S2A, no de S2B. El ancla se corrigió usando las fechas posteriores de Sierra Oeste. La sensibilidad no prueba interacciones entre umbrales.
- Previa en bandas en bruto; no está medida la previa convertida a PNG/JPEG. No se valida un render desconocido ni todo encuadre. Falta coordenada publicada para el subtipo suelo oscuro; el panel sigue siendo una hipótesis.

## 10. Fuentes

La tabla conserva los estados de lectura de la segunda ronda (`ronda2.verificaciones.fuentes`). R15 dejó estas comprobaciones; los enlaces de los originales están en la tabla:

- **Coinciden índices y clases:** EFFIS y Key/Benson (dNBR); WorldCover, Sen2Cor, SentiWiki y la FAQ de Sentinel Hub (clases y códigos); Xu y McFeeters (NDWI/MNDWI; el umbral 0,337 de Xu es local); Shen (SCS+C).
- **Coinciden fuego y contexto:** Mitra (regla del benchmark), de Almeida Pereira (Murphy/HOTMAP), ESA ADF (irradiancias), Val Martin (alturas de pluma), Bastarrika (dos fases, sin justificar −0,3) y EFFIS (30 ha con MODIS y unas 5 ha con Sentinel-2). Las noticias de El Barraco, Las Navas y Navaluenga respaldan las fechas y el contexto, no las etiquetas de píxel.
- **Discrepancia del HOT:** Guindon y Zhang miden la distancia ortogonal a la recta despejada. El prototipo usa el residuo vertical, sin dividir por √(1 + m²). §3 distingue ambas magnitudes y conserva el umbral local del residuo.
- **Lecturas parciales:** de Roteta solo se recuperó texto indexado del repositorio. NHI se contrastó con una [presentación de sus autores](https://www.asi.it/wp-content/uploads/2025/06/Pergola_CNR-IMAA.pdf), que usa radiancias TOA; la persistencia de DAFI, con su [resumen EGU](https://meetingorganizer.copernicus.org/EGU24/EGU24-20371.html). No sustituyen la lectura de los originales.
- **No abiertos en R15:** originales de Roteta, Llorens, van Dijk, Chuvieco, Trigg, Martín/BAIM, Zhang–Guindon–Cihlar, Eck, Marchese, Faruolo/DAFI y Gui, además de la página EOPF de clasificación. Fallaron por errores de acceso, barreras automáticas o tiempo de espera. Sus cifras pendientes siguen sin comprobarse en esta revisión; en particular, α ≈ 2 de Eck.

Las cifras experimentales proceden de los JSON enlazados, no de los artículos. Contexto interno: [R09](metodologia-operativa.md), [R01](render-a-reflectancia.md), [R07](georreferenciacion.md) y metadatos EMS usados por R09.

| Familia | Fuentes y alcance de lo leído en la verificación |
| --- | --- |
| Suelo | [Roteta et al. 2019](https://doi.org/10.1016/j.rse.2018.12.011), original abierto, seis condiciones HCBP; [Llorens et al. 2021](https://doi.org/10.1016/j.jag.2020.102243), tabla dNBR; [van Dijk et al. 2021](https://doi.org/10.1016/j.jag.2021.102296), índices y separación de cultivos. [Chuvieco et al. 2002](https://doi.org/10.1080/01431160210153129): original de pago/no accesible; fórmula vía van Dijk y metadatos Crossref. [Trigg y Flasse 2001](https://doi.org/10.1080/01431160110053185): no accesible; MIRBI vía ecuación de Roteta. |
| Cicatrices | [EFFIS, severidad](https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/fire-severity), leído; [Key y Benson 2006](https://www.fs.usda.gov/rm/pubs_series/rmrs/gtr/rmrs_gtr164/rmrs_gtr164_13_land_assess.pdf): original no accesible, 403, umbrales vía EFFIS. [Martín/BAIM, CSIC](https://digital.csic.es/bitstream/10261/431437/1/perfomance_burned_area_index.pdf), punto del BAI de Martín 1998 para AVHRR. [EFE/Infobae, El Barraco](https://www.infobae.com/espana/agencias/2026/07/16/el-fuego-de-el-barraco-en-avila-que-arraso-140-hectareas-se-reproduce-tres-dias-despues/), [Telemadrid, Las Navas](https://www.telemadrid.es/noticias/sociedad/Incendio-en-San-Bartolome-de-Pinares-Avila-obliga-a-evacuar-dos-barrios-de-Las-Navas-del-Marques-cerca-de-Madrid-0-2805019486--20250808041730.html) y [Europa Press, Navaluenga](https://www.europapress.es/castilla-y-leon/noticia-incendio-navaluenga-avila-afecta-1500-hectareas-sigue-activo-mantiene-estable-20250719140318.html), este último vía Exa; contexto de fechas, no verdad de píxel. |
| Agua y relieve | [WorldCover PUM v2.0](https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PUM_V2.0.pdf) y [Sen2Cor ATBD v2.10](https://step.esa.int/thirdparties/sen2cor/2.10.0/docs/S2-PDGS-MPC-L2A-ATBD-V2.10.0.pdf), PDFs leídos; [SentiWiki](https://sentiwiki.copernicus.eu/web/s2-processing), cambio de nombre de SCL 2 en PB 05.11. [Xu 2006](https://www.academia.edu/27046877/Modification_of_Normalized_Difference_Water_Index_NDWI_to_Enhance_Open_Water_Features_in_Remotely_Sensed_Imagery_Modification_of_normalised_difference_water_index_NDWI_to_enhance_open_water_features_in_remotely_sensed_imagery) y [McFeeters 1996](http://archive.eclass.uth.gr/eclass/modules/document/file.php/MHXC241/PROJECT/Mc_Feeters_NDWI_01431169608948714.pdf), copias del texto vía Exa. [Shen et al. 2026](https://pmc.ncbi.nlm.nih.gov/articles/PMC13132225/), SCS+C leído; no justifica aplicarlo aquí. |
| Humo | [Guindon y Zhang 2002](https://www.isprs.org/proceedings/XXXIV/Part4/pdfpapers/252.pdf), HOT leído; [Zhang, Guindon y Cihlar 2002](https://doi.org/10.1016/S0034-4257(02)00034-2), no accesible, sin respuesta del editor. [Val Martin et al. 2010](https://acp.copernicus.org/articles/10/1491/2010/), alturas de pluma; [FAQ Sentinel Hub](https://www.sentinel-hub.com/faq/how-get-s2a-scene-classification-sentinel-2/) y [EOPF, clasificación](https://s2.pages.eopf.copernicus.eu/msi/s2msi/main/api/s2msi.projected_geometry_processor.l2a_scene_classification_processor.html), documentación leída. [Eck et al. 1999](https://agupubs.onlinelibrary.wiley.com/doi/10.1029/1999JD900923), solo resumen: no confirma α ≈ 2. |
| Contexto | [Bastarrika et al. 2011](https://modis.gsfc.nasa.gov/sci_team/pubs/abstract_new.php?id=04343), resumen NASA: dos fases; no aporta el −0,3. [EFFIS, evaluación rápida](https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/rapid-damage-assessment) y [avance de incendios 2023](https://data.effis.emergency.copernicus.eu/effis/reports-and-publications/effis-related-publications/advance_report_on_forest_fires_in_europe_middle_east_and_north_africa_2023.pdf), leídos: tamaños cartografiados. R01 §7 ya distingue el NEAREST del grafo de la reducción nativa; véase §5. |
| Fuego | [Mitra et al. 2026](https://arxiv.org/abs/2609.16199), regla del benchmark leída; Murphy et al. 2016/HOTMAP **a través de [de Almeida Pereira et al. 2021](https://arxiv.org/abs/2101.03409)**, no del original. [Marchese et al. 2019](https://www.mdpi.com/2072-4292/11/23/2876), vía Exa; acceso directo 403. [Faruolo et al. 2023, DAFI](https://pmc.ncbi.nlm.nih.gov/articles/PMC10301898/), leído, sin antorchas locales que validar. [Gui et al., publicación 2026](https://arroma.uiowa.edu/docs/publication/paper_pdf/2025/gui_et_al_2025.pdf), PDF leído pese al 2025 de la ruta; umbral visible distinto. [ESA, ADF RABCA](https://s2.pages.eopf.copernicus.eu/msi/s2msi/main/sum/notebooks/auxiliary/visualize_adf_rabca.html), irradiancias solares leídas. |
