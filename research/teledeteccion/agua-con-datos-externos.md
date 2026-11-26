# El agua y el vaso de los embalses con datos externos (R32)

R32. 15 oct 2026, de 11:36 a 16:30, con Claude: un workflow con varios agentes en el portátil y el minipc, una verificación con código propio y una revisión de completitud. [Prototipo, pruebas y resultados](../prototipos/r32-agua-externa/). La otra investigación, con modelos de visión: [R33](agua-con-modelos-de-vision.md) (ticket).

**El vaso**: la zona que el embalse cubre lleno y deja al descubierto al bajar. Ahí salen el margen mojado y el lecho seco de [R17](orillas-de-agua.md).
**Orilla falsa**: lo que el área quemada marca a ≤ 60 m del agua o del vaso y a más de 100 m del quemado de referencia. Es el beneficio del criterio.

## En corto

- **En las tres imágenes oficiales, el agua es un falso positivo pequeño, y GSW lo quita casi entero sin perder quemado.** Orilla falsa en ha, sin escala / con la escala del registro del examen:

  | Par | F1 | F1 + `orilla_estricta` | + `gsw_quitar` | Peor pérdida (desplazada 40 m) |
  |---|---|---|---|---|
  | Ávila-Madrid | 31,5 / 38,3 | 26,1 / 26,2 | **3,5 / 6,7** | 0,021 % (0,039 %) |
  | La Mierla | 8,8 / 11,7 | 5,2 / 3,4 | **1,6 / 1,0** | 0,017 % (0,048 %) |
  | Niebla | 1,4 / 2,1 | 1,3 / 1,9 | **0,8 / 1,2** | 0,005 % (0,031 %) |

  Es menos del 0,15 % de lo marcado. La puerta es el 1 %.
- **Hoy solo actuaría en Ávila-Madrid.** La regla necesita la imagen situada en el mapa, y la app solo sitúa lo que está en la biblioteca de referencia. Con el registro de la app, Ávila-Madrid da lo mismo. Niebla y La Mierla, tras ampliar la biblioteca de referencia. Una imagen nueva fuera de la biblioteca sale con F1 tal cual.
- **Entra hoy `gsw_quitar`**. Quita lo que F1 marca dentro del agua máxima de JRC Global Surface Water (1984–2021), salvo a ≤ 500 m del fuego activo. Antes de subirlo faltaban tres cosas:
  1. medir el 1 % con el F1 de main: todo R32 es de antes del cambio del ancla del incendio principal, y el arnés no corre con el nuevo;
  2. una guarda del registro: uno flojo (118 inliers) dejó Ávila-Madrid a ~0,8 km de su sitio, y la regla solo está probada hasta 40 m;
  3. una capa de GSW para toda la Península: recortada a la zona de la Sierra Oeste, solo cubre el 41 % del agua de Ávila-Madrid.
- **No entran** OSM, que falla por 0,003 puntos con la zona desplazada 40 m hacia los 338°, ni Sentinel-2 ni la unión con el MDT, que fallan. Para imágenes sin registro, R33 no tiene nada que quepa hoy.
- **La puerta**: 0 de 292 casos fuera de muestra sobre el 1 %. Peor 0,32 %, y 0,61 % desplazada 40 m. En la batería nueva de embalses, 0,13 % y 0,17 %.
- **El beneficio**: sobre `orilla_estricta`, de 71 a 566 ha más de orilla falsa por batería. Sola, quita el 70 % de la orilla falsa de las sequías (el lecho seco de Cíjara). Con render supuesto, donde `orilla_estricta` no actúa, 91 ha en Madrid y 246 en la nueva.
- **El coste**: +0,71 s con Ávila-Madrid y +0,17 s a 3864 × 2564; de 4 a 45 KB por zona; sin conexión; uso libre con cita.
- **El límite**: un incendio pequeño dentro del vaso se borra. La guarda de 500 m no protegió nada en 7 de 12 escenas.

## 1. Cómo se midió

**El criterio** se fijó a las 11:45, antes de ver datos nuevos. El tiempo se quitó de la puerta a las 13:15.
- La puerta: en cada caso fuera de muestra con incendio, la regla pierde como mucho el 1 % del quemado de referencia que la base ya acierta. Se cuentan los casos que fallan.
- Con datos situados en el mapa, la puerta se cumple también con la zona desplazada 20 y 40 m.
- Cada regla se mide **sola** (sobre F1, que es el caso del render supuesto) y **sumada** (además de `orilla_estricta`, [R31](detector-de-nubes-estricto.md)).

**La cadena.** Es la de F1, copiada paso a paso en `research/prototipos/r17-orillas/comun.py` (`cadena`) con tres ganchos: quitar píxeles, quitar trozos y prohibir el cierre. Sin ganchos da la máscara de la app, y la regla «identidad» da 0 cambios en todas las baterías. Es el F1 de 5960ee2, **de antes de f1-escenario-1/37** (ver §7).

**El arnés** ([`arnes/`](../prototipos/r32-agua-externa/arnes/), con su `USO.md`) carga cada caso como la app, pasa la cadena con y sin la regla y mide:
- la pérdida, sobre el quemado de referencia (EMS o EFFIS) que la base acierta;
- la orilla falsa quitada. «Junto al agua» es SCL 6 ∪ WorldCover 80 ∪ GSW > 0. Como incluye GSW, favorece a `gsw_quitar`; por eso se da también con cada fuente por separado;
- en las reglas situadas en el mapa, la peor pérdida con la zona desplazada 20 y 40 m al N, S, E y O.

**Las baterías**, con los casos con incendio por modo:

| Batería | Qué es | Casos con incendio |
|---|---|---|
| Sierra Oeste | Diseño: el Burguillo (16 jul de control, 24, 26 y 29 jul y 2 y 8 ago). Cuenta para el beneficio, no para la puerta | 36 |
| R16 | 8 incendios de otros sitios | 48 |
| Madrid (R25) | 8 incendios de Madrid y alrededores, en 12 escenas | 96 |
| Nubladas (R31) | Sierra Oeste, 20 y 23 ago, con nubes | 12 |
| Oficial | 20 escenas en el formato de los pares oficiales (abajo), congelada a las 12:43 | 76 |
| **Lagos** (la nueva) | 6 incendios que llegan a un embalse y 4 embalses en sequía | 60 (y 40 de sequía) |
| R22 | Escenas sin incendio: solo beneficio | 0 (180 sin incendio) |

- **El formato oficial** sale de las cabeceras de Niebla y La Mierla: JPEG de calidad 90, 2500 × 1546 px a 10 m, True Color L2A optimizada y SWIR HighlightCompress. Se mide a 10 m y sin escala, con el mismo recorte a 20 m en JPEG para comparar. La app reconoce el render en los 80 casos ([`formato-oficial/`](../prototipos/r32-agua-externa/formato-oficial/)).
- **La batería nueva, «lagos»** ([`bateria/`](../prototipos/r32-agua-externa/bateria/)): el criterio de elección se escribió a las 11:40, los sitios se congelaron a las 12:40 y los casos a las 13:15, sin ejecutar ningún detector. Incendios: Odelouca (Algarve, EFFIS), Sil en A Rúa, Almendra, Tábua, Touvedo y La Peña. Sequías: Bornos, La Viñuela, Cíjara y Sau. Cada uno, en 5 formatos (también el oficial) y 2 escalas.
- **Las reglas se congelaron a las 13:29** ([`reglas/CONGELADAS.md`](../prototipos/r32-agua-externa/reglas/CONGELADAS.md), sha256 de `candidatas.py` 1c7c5496…), antes de medir en «lagos» (13:44–13:48) y en las imágenes oficiales (15:20).

## 2. Las fuentes

Todas sin cuenta, salvo las que se dicen. Detalle en [`fuentes-globales/`](../prototipos/r32-agua-externa/fuentes-globales/) y [`fuentes-calculadas/`](../prototipos/r32-agua-externa/fuentes-calculadas/).

| Fuente | Qué da | Acceso y licencia | Resultado |
|---|---|---|---|
| **JRC Global Surface Water v1.4, `max_extent`** | **El vaso**: todo lo que se mojó alguna vez de 1984 a 2021, en píxeles de unos 21 × 28 m | Teselas COG públicas; uso libre con cita («Source: EC JRC/Google», Pekel et al. 2016) | **`gsw_quitar`: pasa la puerta en todas las baterías. La recomendada** |
| GSW `occurrence` y `recurrence` | La misma huella que `max_extent` (`occurrence` > 0) | Igual | Solo para medir («junto al agua») |
| GSW `seasonality` | La lámina de 2021 | Igual | No se usó |
| OpenStreetMap (Geofabrik, sin humedales) | El vaso lleno de los embalses, y además ríos y balsas | ODbL («© OpenStreetMap contributors»). Overpass estaba saturado | `osm_quitar`: pasa con N, S, E y O, y **falla** con 40 m hacia los 338° |
| ESA WorldCover 2020 y 2021 | La lámina de un año, a 10 m | CC BY 4.0 | Solo para medir. En Cíjara, en sequía, es el 59 % del vaso de GSW |
| HRL Water & Wetness 2018 (CLMS) | Casi el vaso (clases 1 y 2, 2012–2018) | ImageServer público de la EEA; libre con atribución | Diagnóstico; sin la puerta (por tiempo) |
| HydroLAKES, Global Dam Watch y GeoDAR | La lámina de febrero de 2000 (GRanD) | CC BY 4.0 | Diagnóstico: dentro cae el 42–43 % de la sobra junto al Burguillo, frente al 82–92 % de GSW |
| MITECO, Inventario de Presas y Embalses (2021) | Polígonos y la cota de máximo nivel normal (1001 de 3170) | La descarga pide hoy un ALTCHA; se usó una copia de las 11:42 | Diagnóstico; sin la puerta (por tiempo) |
| APA (Portugal) e IGN (WFS INSPIRE) | Albufeiras con su cota; láminas de agua | REST de SNIAmb; CC BY 4.0 | Diagnóstico; sin la puerta (por tiempo) |
| **Vaso del MDT** (Copernicus DEM GLO-30 bajo la cota) | El vaso por la cota | Licencia de la ESA | `mdt_quitar`: pasa en Madrid (0,49 % desplazada); en Sierra Oeste pierde el 0,83 %. Sin el resto de la puerta |
| **Agua máxima con Sentinel-2** (150 días antes) | El nivel lleno del año | Earth Search | `s2_quitar`: **falla** (Toledo a 60 m, 1,27 %; 1,56 % desplazada) |
| Unión GSW ∪ OSM ∪ MDT | | | `vaso_quitar`: **falla** (Huelva a 60 m, 1,12 %; Toledo desplazada 40 m, 1,11 %) |
| Water Bodies de CGLS, GRanD sola, OPERA DSWx | | Piden cuenta (EU Login, SEDAC, Earthdata) | No se pudieron usar |
| BTN25 y SIOSE | | Formulario del CNIG | No se probaron: el WFS del IGN ya da las láminas |

**Las reglas probadas**, cada una con 5 zonas (gsw, osm, mdt, s2 y su unión):
- **«_quitar»** quita, dentro de la cadena, lo que F1 marca dentro de la zona (margen 0 m), salvo a ≤ 500 m del fuego activo, y el cierre de 40 m no rellena la zona. Los metros van en la escala de los filtros de la app: la real o, sin escala, 60 m/px.
- **«_franja»** son los tres pasos de `orilla_estricta` con la zona como agua. Quita la mitad: en Sierra Oeste, gsw sola, 173 ha frente a 332.
- «Atenuar» (pasar a posible en vez de quitar) pierde lo mismo del quemado seguro, así que no salva a las que fallan.

## 3. Resultados por batería

### 3.1 La puerta

Peor de los dos modos. «Desplazada»: la peor de N, S, E y O a 20 y 40 m; entre paréntesis, la de la verificación, que barrió más direcciones.

| Batería | Casos con incendio | `gsw_quitar`: > 1 %, peor, desplazada | `osm_quitar`: > 1 %, peor, desplazada | `orilla_estricta` sola: > 1 %, peor |
|---|---|---|---|---|
| Madrid | 96 | 0; 0,32 %; 0,48 % | 0; 0,54 %; 0,95 % | 0; 0,82 % |
| R16 | 48 | 0; 0,29 %; 0,54 % | 0; 0,31 %; 0,64 % | 0; 0,01 % |
| Nubladas | 12 | 0; 0,07 %; 0,14 % (0,16 %) | 0; 0,15 %; 0,25 % | 0; 0,19 % |
| Oficial | 76 | 0; 0,29 %; 0,61 % (0,61 % en 72 direcciones) | 0; 0,36 %; 0,97 % (**1,003 % a 338,5°**) | 0; 0,25 % |
| Lagos | 60 | 0; 0,13 %; 0,17 % (0,17 %) | 0; 0,31 %; 0,35 % (0,36 %) | 0; 0,37 % (en los 48 donde actúa) |
| **Fuera de muestra** | **292** | **0** | 0 con N, S, E y O; **falla** en Toledo con cualquier dirección | 0 |
| Sierra Oeste (diseño) | 36 | 0; 0,15 % | 0; 0,51 % | 0; 0,12 % |

- Los peores de GSW están en Toledo y Huelva, con el formato de 60 m o el oficial de 10 m; en «lagos», en Odelouca.
- **Por qué falla OSM**: el 1,08 % del perímetro de EFFIS de Toledo cae dentro del agua de OSM (riberas), frente al 0,58 % en GSW. Con la zona desplazada 45 m pasan del 1 % 15 de 26 ángulos. A 56 m (40 + 40 en diagonal, fuera del criterio), GSW llega al 0,72 % y OSM, al 1,16–1,34 %.

### 3.2 El beneficio

Hectáreas de orilla falsa quitada, en los casos con incendio, «sola / sumada a `orilla_estricta`».

| Batería | F1 marca de orilla falsa | `orilla_estricta` quita | `gsw_quitar` | `osm_quitar` |
|---|---|---|---|---|
| Sierra Oeste (diseño) | 408 | 156 | 332 / 195 | 368 / 228 |
| Madrid | 681 | 101 | 434 / 371 | 424 / 380 |
| R16 | 605 | 11 | 334 / 326 | 446 / 436 |
| Nubladas | 91 | 0,1 | 71 / 71 | 79 / 79 |
| Oficial | 601 | 67 | 434 / 371 | 467 / 402 |
| Lagos, incendios | 2.832 | 245 | 735 / 566 | 964 / 746 |
| Lagos, sequías | 15.736 | 700 | 11.004 / 10.310 | 9.079 / 8.388 |
| R22, sin incendio (lo que quita junto al agua) | 7.841 | 289 | 3.996 / 3.792 | 1.433 / 1.360 |

- **Con render supuesto**, `orilla_estricta` no actúa, y la regla sí, si la imagen está situada. Quita 91 ha (gsw) y 105 ha (osm) en Madrid, y 246 y 341 ha en los incendios de «lagos».
- **Sin la circularidad** (la orilla medida sin GSW), en los incendios de «lagos», modo sola: con la SCL, gsw quita 437 ha y osm 597; con WorldCover, 660 y 878. En Sierra Oeste, solo con la SCL: gsw 272,5 ha y osm 280,4.
- **En el Burguillo** (Sierra Oeste, sola / sumada): gsw quita 114,7 / 53,8 ha el 16 jul de control y 105,8 / 47,9 ha el 8 ago. El Barraco, que ardía el 16 jul, no toca la zona: no pierde nada.
- En Sil en A Rúa, F1 marca 1.011 ha de «orilla» que lo es solo por la SCL; con GSW salen 4 ha. Ninguna regla la toca, así que los porcentajes de los incendios de «lagos» son una cota baja. No se ha mirado qué es.

### 3.3 El formato oficial

En la batería «oficial», 19 escenas con incendio por formato y escala, modo sola. Ninguna pasa del 1 %.

| Formato y escala | F1 marca de orilla falsa | `orilla_estricta`: peor, quita | `gsw_quitar`: peor, quita | `osm_quitar`: peor, quita |
|---|---|---|---|---|
| Oficial, 10 m | 266,4 ha | 0,19 %; 26,8 ha | 0,29 %; 196,7 ha | 0,36 %; 216,2 ha |
| Oficial, sin escala (60 m/px supuestos) | 98,8 ha | 0,01 %; 8,2 ha | 0,22 %; 78,3 ha | 0,19 %; 79,3 ha |
| JPEG, 20 m | 162,5 ha | 0,25 %; 22,4 ha | 0,28 %; 110,0 ha | 0,28 %; 120,0 ha |
| JPEG, sin escala | 72,9 ha | 0,09 %; 9,1 ha | 0,23 %; 49,0 ha | 0,23 %; 51,4 ha |

- Sin escala, F1 marca menos orilla falsa. Supuesto: el cierre de 40 m, que según R17 une los píxeles de la orilla, se queda en 1 px. `orilla_estricta` quita aún menos, porque sus franjas de 60 y 40 m también se quedan en 1 px.
- Sin escala, la guarda de 500 m del fuego activo son 83 m reales a 10 m/px. Aun así, la regla pasa.
- En el producto, la regla solo actúa con la imagen situada en el mapa, y entonces la app usa la escala del registro. Las filas «sin escala» dicen qué pasaría con la escala supuesta.

### 3.4 La batería nueva, «lagos»

Medida a las 13:44–13:48 en el minipc, con el arnés exacto: 100 casos, 400 filas, 0 errores ([`reglas/lagos.md`](../prototipos/r32-agua-externa/reglas/lagos.md)).
- **La puerta**: 0 de 60 con las dos reglas, también desplazadas. El peor está siempre en Odelouca (Monchique 2018, con el perímetro grueso de EFFIS): gsw 0,13 % (22,6 ha de 17.510), osm 0,31 % (53,9 ha).
- **Dónde pierde gsw en Odelouca** (sin verificar): el 84 % cae dentro del vaso de GSW y el 66 % a ≤ 1 px de su borde. Parece la banda alta del vaso al descubierto, que el perímetro de EFFIS incluye. Sin una imagen de antes del incendio no se sabe si ardió.
- **El beneficio**: la tabla de §3.2. En Cíjara, gsw quita 10.434 ha del lecho seco y `orilla_estricta`, 683 ha.

## 4. El examen en las imágenes oficiales

Medido al final, de 15:20 en adelante, con lo congelado y sin ajustar nada ([`examen/FINAL.md`](../prototipos/r32-agua-externa/examen/FINAL.md)). La zona se sitúa con el registro del examen, contra la L2A del mismo día. Las referencias son EMSR900 (Ávila-Madrid), EMSR898 (La Mierla) y EMSR913 (Niebla).

Orilla falsa que queda, en ha, «sin escala / con la escala del registro». Las reglas van sumadas a `orilla_estricta`, como irían en el producto.

| Par | F1 | F1 + `orilla_estricta` | + `gsw_quitar` | + `osm_quitar` | Peor pérdida gsw / osm | Desplazada 40 m, gsw / osm |
|---|---|---|---|---|---|---|
| Ávila-Madrid (9930 × 6141; 12,35 m/px) | 31,5 / 38,3 | 26,1 / 26,2 | **3,5 / 6,7** | 2,9 / 5,2 | 0,021 / 0,028 % | 0,039 / 0,109 % |
| La Mierla (2500 × 1546; 24,29 m/px) | 8,8 / 11,7 | 5,2 / 3,4 | **1,6 / 1,0** | 2,6 / 1,4 | 0,017 / 0,019 % | 0,048 / 0,067 % |
| Niebla (2500 × 1546; 12,79 m/px) | 1,4 / 2,1 | 1,3 / 1,9 | **0,8 / 1,2** | 0,6 / 1,1 | 0,005 / 0,014 % | 0,031 / 0,047 % |

- **Sobre el agua** (la del día más el vaso), en Ávila-Madrid, F1 + `orilla_estricta` marca 60,4 / 81,7 ha. Con gsw quedan 8,0 / 13,8 ha, y con osm, 3,0 / 7,0.
- **Por embalse**, con escala: el Burguillo pasa de 15,9 ha de orilla falsa a 0,2 ha con gsw. Junto a él quedan 75 ha a ≤ 60 m del agua, casi todo a ≤ 100 m de EMS: es la ladera quemada que llega al agua, y desde la imagen no se distingue. El embalse del Adaja, junto al Castro de las Cogotas, pasa de 11,2 ha a 0,1 ha; Alcorlo (La Mierla), de 11,6 a 1,0 ha.
- **Lo que se vio a ojo** se confirma: el Burguillo, las Cogotas y los dos embalses del norte quedan limpios. En Niebla, los rectángulos oscuros son balsas que OSM y GSW tienen. La regla quita lo de dentro y deja las parcelas oscuras de al lado, que no son agua.
- **Con el registro de la app** (solo Ávila-Madrid): la app sitúa el par contra «Sierra Oeste 16 jul» con 1456 inliers, un residuo de 10,9 m y 12,346 m/px. Difiere del registro del examen 2,1 m de mediana y 3,9 m como mucho. La regla pierde lo mismo (0,021 % gsw y 0,029 % osm) y deja la misma orilla falsa.
- **Aviso: la SCL del día no sirve como máscara de agua tras un incendio.** En Ávila-Madrid, Sen2Cor llama agua a 552 ha fuera de GSW y WorldCover, y 458 de ellas son quemado de EMS.
- Sin escala, gsw añade 6,1 ha en un trozo lejos de EMS: quitar píxeles cambia los trozos de la cadena y lo que pasa sus filtros. Con escala, que es el caso del producto, añade 0,1 ha.
- Las de R33 en los mismos pares: SAM 2 quita 0 ha en La Mierla y en Niebla, y el clasificador quita poco. Ver [R33](agua-con-modelos-de-vision.md).

## 5. La verificación

Dos sesiones aparte rehicieron las cifras con código propio, sin el arnés ([`verificacion/`](../prototipos/r32-agua-externa/verificacion/) y [`verificacion-avance/`](../prototipos/r32-agua-externa/verificacion-avance/)).

**Confirmó**:
- En 16 escenas (lagos, oficial, una nublada, los tres pares y Sierra Oeste), la pérdida coincide a ±0,0005 puntos y lo quitado, a 0 ha. La máscara de la regla congelada es idéntica a la suya: 0 píxeles distintos.
- Las sumas y los recuentos de los resúmenes salen igual de los JSONL (`sumas.py`).
- **Sin red**, con `unshare -rn` y los proxies cortados: 0 intentos de conexión y la misma máscara.
- **El escenario 1 real**: fuera de la biblioteca, la app rechaza 8 de 8 pares (Niebla, La Mierla y 6 de R25), con 5–6 inliers frente a los 25 que pide. Ahí la regla no actúa y sale F1 tal cual. Cuando la app sí sitúa la imagen, en 8 registros con la rejilla verdadera, su error mediano va de 0,9 a 14,6 m y el máximo es 15,5 m: dentro de los 40 m probados.
- **Las licencias**: GSW es de uso libre de Copernicus con cita, no CC BY 4.0. OSM es ODbL. Las dos permiten la demo citando la fuente.

**Refutó**: que OSM pase la puerta. Desplazada 40 m hacia 338–338,5°, en Toledo en formato oficial a 10 m, pierde el 1,0017–1,0026 % (`verificacion/resultados/barrido__…osm40.json`).

**Matizó**:
- **El coste es menor** de lo que daban otras medidas: tabla de §6.
- **La guarda de 500 m casi nunca protege**: 0 ha en 7 de 12 escenas con referencia. Las reglas pasan porque la orilla es una parte pequeña de incendios grandes. Si el incendio fuera solo su parte junto al agua, perderían un 2,5–6,5 % en Toledo, Huelva y las nubladas.
- Lo que la referencia tiene dentro de la zona es la cota de la pérdida: Toledo, 0,58 % con GSW y 1,08 % con OSM; Odelouca, 0,34 % y 0,53 %; el resto, ≤ 0,25 %.

**Sin comprobar**: el desglose de lo perdido en Odelouca; la tabla de la orilla que queda en el examen (la verificación mide la sobra de otra forma, pero lo quitado coincide: 123,5 frente a 123,7 ha en Ávila-Madrid); los diagnósticos de las fuentes calculadas.

## 6. El coste

En el portátil, mediana de 3, con carga ~2 (`verificacion/resultados/tiempo-portatil.json`):

| Tamaño | Cargar y detectar | Cadena de F1 | `gsw_quitar` añade (leer la capa) | `osm_quitar` añade |
|---|---|---|---|---|
| 9930 × 6141 (Ávila-Madrid, con la escala del registro) | 6,5 s | 2,28 s | **+0,71 s** (0,46 s) | +0,54 s |
| 3864 × 2564 (Sierra Oeste, JPEG de 20 m) | 1,31 s | 0,59 s | **+0,17 s** (0,10 s) | +0,13 s |

- Con más carga, otras medidas dan hasta +1,1 s para GSW a 9930 × 6141.
- **El análisis entero** de Ávila-Madrid por la CLI, con el código de 5960ee2, tarda 12,3–12,8 s sin datos externos (examen final). En otra tanda, con `--external reference_library`, el resultado básico tardó 14,5 s y el extra de situar en el mapa, 16,9 s: ya pasa de su presupuesto de 15 s (ADR 0009).
- **La regla solo actúa en ese extra**, en el segundo análisis. El resultado básico no cambia. El extra subiría a unos 17,6–17,9 s: es una suma de medidas, no una medida de punta a punta, porque la regla aún no está en la app. Un extra no se corta por tiempo; solo avisa (ADR 0008).
- **Lo que ocupa** la capa de GSW: 38 KB para la huella entera de Ávila-Madrid, 16 KB para Sierra Oeste, 4 KB para Tres Cantos, 7 KB para Niebla y 12 KB para La Mierla. OSM ocupa unas 80 veces más (3,0 MB en Ávila-Madrid).

## 7. Lo que no se pudo comprobar

- **El F1 de main.** El cambio del ancla (14932ed y 30c5e65) cambia el ancla del incendio principal cuando la escala es conocida, y la regla solo actúa con escala conocida. Todo R32 se midió con el F1 de antes. Además, ese cambio quitó `_far_from_main_fire`, que `comun.cadena` llama: el arnés, `avance.py` y `r29-revision-reglas/evaluar.py` fallan con `AttributeError` en main. La cadena puesta al día está en el worktree `cadena-37` (3f0aa3c, 15:55), sin subir y sin verificar. Lo más probable es que la puerta se siga cumpliendo, pero no está medido.
- **Un registro flojo.** La app acepta un registro con ≥ 25 inliers y no mira el residuo. Ávila-Madrid registrado contra «La Mierla 6 jul 60 m» (`triaje-15-oct/generalizacion/registros.csv`: 118 inliers, residuo 23,2 m) tiene el borde sur unos 0,8 km más al sur que el registro del examen. La regla solo está probada hasta 40 m (56 m en diagonal). Los registros buenos medidos tienen de 878 a 5013 inliers.
- **La cobertura de la capa.** Del agua de GSW de la huella de Ávila-Madrid, solo el 41 % cae dentro de la escena de referencia de la Sierra Oeste (medido al escribir esto). Quedan fuera, por ejemplo, el embalse de las Cogotas, Santillana y El Pardo. Donde no hay capa, la regla no quita nada: se pierde beneficio, no quemado. Una capa de toda la Península ocuparía unos 2–4 MB (estimado, sin medir).
- **Un incendio dentro del vaso**: hierba del lecho seco, riberas o marismas. Ninguna batería tiene uno, y se borraría entero. Odelouca es lo más parecido, sin imagen de antes. No se sabe cuántos incendios de 2026 tendrían más del 1 % dentro del vaso.
- **Un embalse lleno después de 2021**, que GSW no tiene: allí la regla no quita nada.
- **Niebla y La Mierla con el registro de la app**: esperan a la ampliación de la biblioteca de referencia. Sus cifras de §4 usan el registro del examen.
- **Las costuras del mosaico de Ávila-Madrid** y la imagen «Wildfires» de Niebla y La Mierla: no se miraron.
- **Las fuentes calculadas y las globales de lámina** (MITECO, IGN, APA, HRL, HydroLAKES, GDW, GeoDAR, WorldCover): sin la puerta entera, por tiempo. Sus diagnósticos en el Burguillo son de diseño y no se verificaron.

## 8. Dónde entra en el producto

**En el detector, con la zona que trae el extra de situar en el mapa** ([ADR 0008](../../docs/adr/0008-extras-en-un-registro.md) y [ADR 0009](../../docs/adr/0009-situar-en-el-mapa-vuelve-a-analizar.md)):

```
dos JPEG sin coordenadas
  └─► resultado básico: F1 (+ orilla_estricta)                    ← no cambia
        └─► extra «situar en el mapa»: ¿reconoce la zona?
              ├─ no ─► se queda el resultado básico, sin GSW       (escenario 1)
              └─ sí ─► lee la capa de GSW y la lleva a la rejilla
                       └─► vuelve a analizar, con la zona en la escena:
                           F1 (+ orilla_estricta) + gsw_quitar dentro de la cadena
```

- **Dentro de la cadena, no como un extra que quite al final.** Quitar antes de los trozos y en el cierre da otra máscara que quitar después, y solo la primera está medida.
- **Ávila-Madrid**: hoy la app lo sitúa. La orilla falsa baja de 38,3 a 7,0 ha con el registro de la app, o de 26,2 a 6,7 ha con `orilla_estricta` delante (registro del examen).
- **Niebla y La Mierla**: hoy la app no las sitúa (5–6 inliers), la regla no actúa y sale F1 tal cual, con `orilla_estricta` si entra. Con la ampliación de la biblioteca de referencia se situarán, y la regla actuará si la capa las cubre. Con el registro del examen, la orilla falsa baja de 3,4 a 1,0 ha en La Mierla y de 1,9 a 1,2 ha en Niebla, perdiendo ≤ 0,019 %.
- **Una imagen nueva fuera de la biblioteca**: no se sitúa, así que no hay capa y sale F1 tal cual. Solo actúa `orilla_estricta`, y solo si se reconoce el render. Ningún modelo de R33 cabe hoy: SAM 2 añade 14–20 s y quitó 0 ha en 2 de los 3 pares, y el clasificador añade 20 s y trae scikit-learn. Con R35 (situar zonas nuevas) y una capa peninsular, la regla actuaría en cualquier imagen que la app sitúe.

**Lo que toca a la integración de `orilla_estricta`**:
- **En la batería «oficial» pasa**: 0 de 76 casos sobre el 1 % (peor 0,25 %; en el formato oficial a 10 m, 0,19 %). En los tres pares pierde como mucho el 0,037 %.
- **Sin escala quita poco**: en el formato oficial, 8,2 de 98,8 ha de orilla falsa (8 %); a 10 m, 26,8 de 266,4 ha (10 %). En Ávila-Madrid, 10,7 ha sin escala frente a 40,9 ha con escala. Con 60 m/px supuestos, sus franjas de 60 y 40 m se quedan en 1 px.
- **La verificación de R33 la rompe** con una sombra dibujada (Odelouca en formato oficial a 10 m: 1,138 %, 197 ha) y con un recorte de 300 px (Touvedo: 1,215 %, 0,8 ha). Las nubladas reales pasan (0,19 %). Ver `research/prototipos/r33-vision-agua/verificacion/resultados/romper.md`.
- **Su comprobación del 1 %** (con `evaluar.py` o el arnés de R32) no corre en main hasta que suba la cadena puesta al día (§7).
- **Con render supuesto** no actúa. `gsw_quitar` sí, si la imagen está situada: 91 ha en Madrid y 246 ha en «lagos».
- En el arnés, «sumada» une los ganchos de las dos reglas: lo que quita cualquiera sale antes de los trozos, y el cierre no rellena donde lo prohíbe cualquiera. Para que valgan estas cifras, f1/40 y f1/29 tienen que dar esa misma cadena, en el orden en que se implementen.

## Decidido (dime si lo cambio)

- Donde la verificación refuta o matiza, manda la verificación: OSM no pasa la puerta, y el coste es el de su tabla.
- Las cifras de Niebla y La Mierla del examen usan el registro del examen, que la app no da hoy. Lo digo en cada sitio.
- El 41 % de cobertura lo medí al escribir esto: los píxeles de agua de GSW de la huella de Ávila-Madrid (`examen/avance-r32/fuentes/madrid-avila/gsw_max_extent.tif`) dentro de la caja de la escena de referencia del 16 jul. Los 0,8 km salen de comparar `registros.csv` con `examen/madrid-avila/registro.json`.
- De R33 solo doy lo que cambia la recomendación de R32, y enlazo su entregable.
