# El pasto seco, decidido por trozo (R20)

R20. Investigación de la noche del 14 al 15 oct 2026, sin nadie delante. [Prototipo, pruebas y resultados](../prototipos/r20-pasto-seco/).

## En corto

- **Una decisión por trozo funciona, pero solo llega a una parte del error.** Dentro del dominio de EMS, la mayor parte de lo que sobra va pegado a trozos de quemado real o lo añade el cierre de 40 m. Ninguna decisión por trozo lo puede quitar sin llevarse quemado. En muestra, con `png-lineal`, el techo es de 43 de 322 ha de error el 24 jul y de 92 de 378 ha el 26 jul. Quitar dentro del trozo el «posible» lejos del «probable» tampoco compensa: pierde más quemado que error (§3).
- **La regla recomendada tiene una condición: «trozo débil».** Se quita un trozo si su percentil 10 de NBR es mayor que −0,16 y no tiene fuego activo encima. Dicho de otro modo: ni el 10 % más quemado del trozo baja de −0,16. Es pasto agostado, cultivo o suelo con el NBR justo por debajo de −0,1, sin núcleo quemado (§5).
- **Cumple el criterio en todos los casos.** Fuera de muestra pierde como mucho el **0,57 %** del quemado de referencia (8 ago, `cb-por-defecto-60m-jpg`), y en muestra el 0,41 %. Quita 458 de 3.566 ha de error en muestra y 2.057 de 3.803 ha fuera, sumando los 6 formatos. Con `png-lineal` quita 41 ha el 16 jul, 21 ha el 24 jul, 54 ha el 26 jul, 117 ha el 2 ago, 344 ha el 8 ago y 97 ha en Tres Cantos (§5).
- **En las exportaciones reales del 24 jul** pierde como mucho el 0,10 % y el IoU sube hasta +0,009 (§5).
- **En muestra mejora poco el IoU, y no lo empeora más que en el ruido.** El 24 jul sube de 0,772 a 0,780 y la CE baja de 14,4 a 13,3 %. El 26 jul se queda igual: de 0,803 a 0,803 con `png-lineal` y como mucho −0,003 en JPEG y a 60 m. De paso quita 125 ha de cicatriz ajena el 24 jul (§5).
- **Los modelos de scikit-learn no ganan a la regla.** Con los colores absolutos, al dejar fuera el 26 jul pierden del 11 al 12 % de su quemado. Con solo rasgos relativos, la logística y los árboles superan el 1 % fuera. Solo transfieren limitados a trozos enteros de «posible» y sin fuego, y entonces quitan lo mismo que la regla en muestra (§4).
- **La validación dejando fuera cada escena elige siempre la misma familia.** Con rasgos relativos y una condición, en las 7 particiones sale el percentil 10 de NBR, con umbral −0,14 o −0,16. En la escena que queda fuera pierde como mucho el 0,57 % (§4).
- **Para R24:** la función pura es `trozo_debil` de [regla.py](../prototipos/r20-pasto-seco/regla.py), con sus pruebas en [test_regla.py](../prototipos/r20-pasto-seco/test_regla.py). Tarda como mucho 0,8 s a 20 m y 0,1 s a 60 m, en la máquina compartida (§6).

## 1. La pregunta

R05 descartó los filtros por píxel de brillo, NIR o dNBR para el pasto seco, porque fuera de muestra quitaban más del 1 % del quemado real ([falsos-positivos.md §7](falsos-positivos.md)). El sondeo del 14 oct contó 271 ha de pasto entre las ~400 de error del 24 jul, casi todo «posible» y en trozos pequeños. La pregunta es si una decisión **por trozo**, con rasgos de las dos imágenes, quita ese error sin perder quemado.

Un **trozo** es una componente 8-conexa del área quemada que devuelve el análisis, ya con el cierre de 40 m.

## 2. Cómo se midió

**El análisis**, como el jueves: la carga (`wildfire.inputs.load`) y los detectores del registro con la cercanía activada, sobre los casos de `scripts/generar_casos.py`, con la escala dada (20 o 60 m). Es lo mismo que hace `wildfire analyze`. Los casos se generaron de nuevo en `data/external/r20-casos/`, porque los de `data/external/casos/` no traen los de 60 m ni las fechas de fuera de muestra.

| Escena | Grupo | Referencia del quemado (`q`) | Error (`fp`) |
| --- | --- | --- | --- |
| 16 jul S2A | Control, en muestra | No hay: el gran incendio aún no había empezado | Todo lo que no es ajeno |
| 24 jul S2C | En muestra | EMS de la misma adquisición, `AOI03_DEL_M0` | En el dominio de EMS a más de 40 m de su quemado (1,5 px a 60 m), o fuera del dominio a más de 100 m de todo EMSR900 |
| 26 jul S2B | En muestra | EMS `AOI02_DEL_M2` y `AOI03_DEL_M2` | Igual que el 24 jul |
| 29 jul S2B, 2 ago S2A, 8 ago S2B | Fuera de muestra | Unión de EMSR900 de todas las fechas, regla del centro, como R05 | A más de 100 m de todo EMSR900 |
| Tres Cantos 13 ago 2025 S2B | Fuera de muestra | EFFIS 2025 | A más de 100 m de EFFIS 2025 |

- **Ajeno** es quemado real de otro incendio: las cicatrices de EFFIS 2018–2025 y El Barraco 2026, que no está en EFFIS (1,2 km alrededor de 40,4439 N, 4,6134 O). Se cuenta aparte y no entra ni como error ni como quemado.
- **Formatos.** Son seis: `png-lineal`, `cb-por-defecto`, `jpg`, `cb-por-defecto-jpg`, `cb-por-defecto-60m` y `cb-por-defecto-60m-jpg`. Los dos de 60 m son medias de bloques de 3×3 alineadas como la descarga real. Las tablas por caso enseñan los cuatro del encargo; los seis están en [resultados.json](../prototipos/r20-pasto-seco/resultados.json).
- **Medida**, como R05: ha de error quitadas y ha de quemado de referencia perdidas, en % del quemado de referencia que detectaba el análisis. Una regla se recomienda solo si fuera de muestra pierde como mucho el 1 % en todos los casos.
- **Los rasgos por trozo** ([rasgos.py](../prototipos/r20-pasto-seco/rasgos.py)) salen solo de la escena y del resultado del análisis, sin EMS:
  - el nivel (fracción de «probable»), el tamaño y la forma (compacidad 4πA/P²);
  - el NBR (media, percentiles 10 y 50, desviación) y la textura del brillo visible;
  - el contraste de NBR, brillo, B8A, B12 y NDVI con un anillo exterior de 60 m;
  - la fracción de carbón (BAI frente a los trozos con fuego, o al mayor si no hay fuego) y la fracción oscura;
  - la distancia al fuego activo y al trozo mayor, si toca el fuego y cuánto añadió el cierre.
- **WorldCover 2021** se apunta por trozo (la clase mayoritaria) solo para entender lo que se quita. No es un rasgo.

La tabla tiene **25.471 trozos** de 42 casos: 7 escenas por 6 formatos. Está fuera de git, en `data/external/r20-tabla/`, y se regenera con `tabla.py` (§7).

Cifras de partida con `png-lineal`, en ha:

| Escena | Área quemada | Quemado de referencia detectado | Error | Ajeno | Trozos |
| --- | --- | --- | --- | --- | --- |
| 16 jul | 478 | — | 160 | 318 | 288 |
| 24 jul | 14.439 | 7.434 | 322 | 389 | 513 |
| 26 jul | 19.389 | 16.689 | 378 | 61 | 730 |
| 29 jul | 44.094 | 41.339 | 15 | 116 | 1.449 |
| 2 ago | 22.180 | 20.172 | 176 | 45 | 1.121 |
| 8 ago | 46.252 | 41.853 | 516 | 411 | 2.708 |
| Tres Cantos | 2.175 | 1.897 | 247 | 2 | 403 |

El 16 jul coincide con el sondeo en el total: 478 ha, de las que 318 son ajenas (Las Navas, El Barraco y otras cicatrices de EFFIS) y 160 son error; el sondeo daba 120–135 ha de error. El 24 jul el sondeo contaba unas 400 ha de error y aquí son 322 (§8).

Fuera de muestra, el error solo se puede medir lejos de EMS: dentro, la unión de fechas no dice qué estaba quemado ese día. Por eso el error de fuera es menor y no se compara con el de muestra. Lo que manda fuera es la pérdida.

## 3. Dónde está el error: el techo de una decisión por trozo

[techo.py](../prototipos/r20-pasto-seco/techo.py) reparte el error según el trozo en que cae. El que está en trozos donde es mayoría es lo único que una decisión por trozo puede quitar sin llevarse quemado. Datos en [techo.json](../prototipos/r20-pasto-seco/techo.json).

| Escena y formato | Error ha | En trozos de error | En trozos de quemado | Mezclado | Lo añade el cierre |
| --- | --- | --- | --- | --- | --- |
| 16 jul `png-lineal` | 160 | 134 (84 %) | 0 | 26 | 52 |
| 24 jul `png-lineal` | 322 | 43 (13 %) | 164 | 115 | 108 |
| 26 jul `png-lineal` | 378 | 92 (24 %) | 281 | 5 | 171 |
| 16 jul `cb-por-defecto-60m` | 77 | 52 (67 %) | 0 | 25 | 10 |
| 24 jul `cb-por-defecto-60m` | 185 | 39 (21 %) | 83 | 64 | 44 |
| 26 jul `cb-por-defecto-60m` | 207 | 71 (34 %) | 132 | 4 | 63 |

- **Con el gran incendio en la escena (24 y 26 jul), solo del 13 al 34 % del error está en trozos sueltos.** El resto va dentro o pegado a trozos de quemado real, en la orla de «posible» y en lo que rellena el cierre.
- **Partir los trozos de otra manera no cambia mucho el techo.** Antes del cierre, el error en trozos sueltos del 24 jul baja a 38 ha. Con trozos de solo «posible» sube a 77 ha, pero esos trozos se llevan 4 ha de quemado.
- **Fuera de muestra el error sí va casi todo suelto**: por construcción está lejos de EMS. El 8 ago, 478 de 516 ha están en trozos de error.

**Tampoco sale bien quitar dentro del trozo el «posible» lejos de todo «probable».** [pegado.py](../prototipos/r20-pasto-seco/pegado.py) lo mide después de `trozo_debil`, con `png-lineal` ([pegado.json](../prototipos/r20-pasto-seco/pegado.json)):

| «Posible» a más de… del «probable» | 24 jul: error / quemado ha | 26 jul: error / quemado ha | 8 ago: pérdida % | Tres Cantos: pérdida % |
| --- | --- | --- | --- | --- |
| 40 m | 238 / 1.346 | 274 / 3.609 | 22,5 | 16,7 |
| 100 m | 83 / 353 | 133 / 1.229 | 6,8 | 2,6 |
| 200 m | 29 / 67 | 58 / 337 | 1,8 | 0,1 |
| 400 m | 10 / 4 | 16 / 28 | 0,2 | 0,0 |

Hasta 200 m se pierde más quemado que error; a 400 m el balance es bueno, pero quita solo 10–16 ha en muestra. La orla de «posible» del gran incendio es sobre todo quemado de baja severidad, y el pasto pegado se le parece.

**Lo que esto significa:** el pasto seco pegado al incendio no se arregla ni por trozo ni con la distancia al «probable». Para él quedan dos caminos que esta investigación no midió: revisar el cierre de 40 m, que añade de 108 a 171 ha de error en muestra (y R05 midió que baja mucho la omisión), o una referencia previa (escenario 2), que distingue el pasto que ya estaba seco del que ardió.

## 4. Modelos pequeños, validados dejando fuera cada escena

[modelo.py](../prototipos/r20-pasto-seco/modelo.py) entrena una regresión logística y árboles de profundidad 2 y 3.

- **Etiqueta**: quitar si más de la mitad del trozo es error y conservar si más de la mitad es quemado de referencia; los demás trozos no entrenan.
- **Peso**: el área del trozo, con un tope de 10 ha, para que los trozos enormes no decidan solos.
- **Validación**: cada escena (una fecha o Tres Cantos) queda fuera por turno. El umbral de probabilidad es el menor que, en las demás escenas, no pierde más del 1 % en ningún caso.

Resultado en las escenas que quedaron fuera, sumando los 6 formatos:

| Modelo | Rasgos | Puerta | Error quitado en muestra ha | Peor pérdida en muestra % | Error quitado fuera ha | Peor pérdida fuera % |
| --- | --- | --- | --- | --- | --- | --- |
| Logística | todos | no | 1.023 | **12,14** (26 jul `jpg`) | 3.412 | 0,48 |
| Árbol prof. 2 | todos | no | 760 | **11,35** | 3.415 | 0,82 |
| Logística | relativos | no | 844 | 0,69 | 3.337 | **1,06** (8 ago `jpg`) |
| Árbol prof. 2 | relativos | no | 122 | 0,37 | 2.897 | **3,43** (29 jul 60 m JPEG) |
| Logística | todos | sí | 469 | 0,37 | 2.711 | 0,11 |
| Árbol prof. 2 | todos | sí | 440 | 0,63 | 2.710 | 0,19 |
| Logística | relativos | sí | 344 | 0,20 | 2.606 | 0,31 |
| **Regla `trozo_debil`** (§5) | — | — | **458** | 0,41 | 2.057 | 0,57 |

- **Rasgos relativos** quita los colores absolutos (brillo, B04, B8A, B12, NDVI medios), que dependen del render y de la compresión. **Puerta** limita el modelo a trozos enteros de «posible» y sin fuego encima.
- **Los colores absolutos no transfieren entre fechas.** Al dejar fuera el 26 jul, lo que aprende de los demás días sobre el color de un trozo de error no vale ese día: se lleva hasta 1.860 ha (12 %) de su quemado, sobre todo en JPEG y a 60 m. Es el mismo fallo que R05 vio por píxel.
- **Sin puerta, ningún modelo cumple en todas las escenas que quedan fuera.** Con puerta todos cumplen, y en muestra quitan lo mismo que la regla de una condición (344–469 ha frente a 458). Fuera quitan algo más (2.600–2.700 frente a 2.057 ha), por los trozos brillantes del 2 y 8 ago y de Tres Cantos. La regla es la destilación: casi todo lo que el modelo con puerta quita en muestra cabe en una condición.

**La búsqueda de reglas** ([busqueda.py](../prototipos/r20-pasto-seco/busqueda.py)) prueba todas las conjunciones de hasta 3 condiciones con 14 rasgos y de 3 a 6 umbrales cada uno. Una regla se admite si en muestra no pierde más del 0,5 % en ningún caso: la mitad del límite, para dejar margen. Gana la que más error quita en muestra.

- **Elegidas solo en muestra, las mejores fallan fuera.** Las primeras usan la distancia al trozo mayor (`dist_main_m > 500`) y pierden del 1,9 al 3,1 %; el peor caso es el 8 ago a 60 m en JPEG. Después del incendio (29 jul–8 ago) el quemado real va en muchos trozos lejos del mayor. De las 200 primeras admitidas en muestra, solo 20 cumplen fuera ([busqueda.json](../prototipos/r20-pasto-seco/busqueda.json)).
- **La regla de una condición `nbr_p10 > −0,16` está entre las que cumplen, y es la más sencilla.** Es la única de una condición entre las 200 primeras de muestra, y la que más quita de las de una condición.
- **Validación del procedimiento, dejando fuera cada escena** ([busqueda_logo_relativos_1.json](../prototipos/r20-pasto-seco/busqueda_logo_relativos_1.json)). Con rasgos relativos y una condición, las 7 particiones eligen el percentil 10 de NBR: −0,14 cuando el 8 ago entrena y −0,16 cuando queda fuera. En la escena que queda fuera pierde como mucho el 0,57 %.
- **Con colores absolutos, el procedimiento se sobreajusta** ([busqueda_logo_2.json](../prototipos/r20-pasto-seco/busqueda_logo_2.json)). Con 2 o 3 condiciones, al dejar fuera el 26 jul elige `frac_high ≤ 0,1 ∧ v_mean > 0,09` y pierde el **6,7 %**.

## 5. La regla: trozo débil

```
quitar el trozo  ⇔  percentil 10 de NBR del trozo > −0,16  ∧  ningún píxel de fuego activo en el trozo
```

- **El NBR** es el de la cadena, (B8A − B12)/(B8A + B12), sobre la reflectancia que da la carga. No usa la escala, así que vale también sin ella.
- **Por qué funciona.** El pasto agostado, el rastrojo y el suelo claro dejan el NBR justo por debajo de −0,1 en todo el trozo, sin núcleo. Un quemado real, aun pequeño o de baja severidad, tiene al menos un 10 % de píxeles por debajo de −0,16.
- **Se parece a la histéresis de R05, pero es más suave.** `histeresis_nbr` exigía una semilla por debajo de −0,3 y perdía 1–2 puntos de OE. Esta regla pide menos (−0,16 en el 10 % del trozo), va después de toda la cadena y nunca toca un trozo con fuego.
- **Umbral:** −0,16 es el más bajo de la rejilla (el que más quita) que en muestra no pasa del 0,5 % de pérdida, elegido solo con 16, 24 y 26 jul. Con −0,17 la pérdida en muestra sube al 0,57 %.

**Resumen y sensibilidad** (6 formatos; «peor» es el mayor % de pérdida de un caso):

| Regla | Error quitado en muestra ha | Peor pérdida en muestra % | Error quitado fuera ha | Peor pérdida fuera % | Cumple |
| --- | --- | --- | --- | --- | --- |
| `trozo_debil` (−0,16) | 458 de 3.566 | 0,41 | 2.057 de 3.803 | 0,57 | sí |
| umbral −0,15 | 375 | 0,27 | 1.776 | 0,45 | sí |
| umbral −0,17 | 492 | 0,57 | 2.441 | 0,84 | sí |
| `debil_o_nir_alto`: trozo débil o B8A medio > 0,22 | 474 | 0,48 | 2.983 | 0,61 | sí |
| B8A medio > 0,20 | 274 | 0,21 | 3.144 | 0,41 | sí |
| B8A medio > 0,18 | 400 | **6,23** | 3.319 | **1,92** | no |
| todo «posible» | 661 | **1,15** | 2.764 | **2,17** | no |
| todo «posible» y a > 500 m del trozo mayor | 620 | 0,46 | 2.627 | **1,85** | no |
| todo «posible», p10 > −0,18 y a > 500 m del mayor | 489 | 0,44 | 2.390 | 0,94 | sí, justo |
| carbón < 0,16 frente al trozo mayor | 4 | 0,00 | 2.715 | 0,12 | sí |

- **El umbral es estable.** De −0,15 a −0,17 cumple siempre, y la pérdida crece despacio.
- **El NIR alto es un precipicio.** B8A medio > 0,20 cumple, pero > 0,18 pierde el 6,2 % el 26 jul a 60 m en JPEG. Es un valor absoluto que depende del render. Por eso `debil_o_nir_alto` queda como variante para que R24 la mida, no como recomendación. Además su umbral se eligió mirando también fuera de muestra.
- **«Carbón frente al trozo mayor» solo actúa sin fuego en la escena**: el 2 y 8 ago y Tres Cantos. En muestra casi no quita nada (4 ha) porque la cadena ya quita los trozos sin carbón cuando hay fuego. Es la extensión de `componente_sin_carbon` a escenas sin fuego, terreno de R18 (trozos sueltos): se apunta, no se recomienda aquí.

**Por caso, `trozo_debil`** (los seis formatos en [resultados.json](../prototipos/r20-pasto-seco/resultados.json)):

| Escena | Formato | Error quitado ha | Error total ha | Quemado perdido ha | Pérdida % | Ajeno quitado ha |
| --- | --- | --- | --- | --- | --- | --- |
| 16 jul | png-lineal | 41,4 | 160,2 | 0,0 | 0,00 | 1,2 |
| 16 jul | cb-por-defecto | 40,7 | 158,0 | 0,0 | 0,00 | 1,3 |
| 16 jul | jpg | 3,5 | 84,7 | 0,0 | 0,00 | 0,3 |
| 16 jul | cb-por-defecto-60m | 14,0 | 77,0 | 0,0 | 0,00 | 0,4 |
| 24 jul | png-lineal | 21,1 | 321,8 | 7,0 | 0,09 | 124,6 |
| 24 jul | cb-por-defecto | 22,5 | 326,0 | 7,2 | 0,10 | 126,1 |
| 24 jul | jpg | 11,8 | 261,6 | 6,2 | 0,09 | 50,6 |
| 24 jul | cb-por-defecto-60m | 18,0 | 185,4 | 7,6 | 0,10 | 69,1 |
| 26 jul | png-lineal | 53,6 | 378,2 | 14,6 | 0,09 | 7,9 |
| 26 jul | cb-por-defecto | 31,0 | 346,0 | 12,8 | 0,08 | 3,9 |
| 26 jul | jpg | 19,5 | 139,2 | 37,3 | 0,24 | 1,3 |
| 26 jul | cb-por-defecto-60m | 51,5 | 207,4 | 38,2 | 0,24 | 4,0 |
| 29 jul | png-lineal | 2,3 | 14,6 | 55,0 | 0,13 | 0,0 |
| 29 jul | cb-por-defecto | 2,7 | 15,8 | 54,9 | 0,13 | 0,0 |
| 29 jul | jpg | 168,6 | 302,8 | 134,6 | 0,36 | 67,6 |
| 29 jul | cb-por-defecto-60m | 0,4 | 9,4 | 110,2 | 0,28 | 0,4 |
| 2 ago | png-lineal | 117,4 | 175,9 | 41,7 | 0,21 | 18,0 |
| 2 ago | cb-por-defecto | 158,2 | 257,2 | 42,2 | 0,21 | 17,6 |
| 2 ago | jpg | 49,7 | 67,6 | 64,1 | 0,36 | 3,7 |
| 2 ago | cb-por-defecto-60m | 77,0 | 114,8 | 56,2 | 0,30 | 7,2 |
| 8 ago | png-lineal | 343,7 | 516,4 | 113,5 | 0,27 | 211,0 |
| 8 ago | cb-por-defecto | 363,7 | 592,4 | 113,5 | 0,27 | 210,4 |
| 8 ago | jpg | 144,2 | 215,1 | 148,7 | 0,40 | 77,2 |
| 8 ago | cb-por-defecto-60m | 226,1 | 298,8 | 140,4 | 0,36 | 187,9 |
| Tres Cantos | png-lineal | 96,8 | 246,8 | 0,0 | 0,00 | 0,2 |
| Tres Cantos | cb-por-defecto | 132,5 | 301,7 | 0,0 | 0,00 | 0,2 |
| Tres Cantos | jpg | 37,8 | 116,0 | 0,6 | 0,03 | 0,0 |
| Tres Cantos | cb-por-defecto-60m | 39,2 | 135,7 | 0,0 | 0,00 | 0,0 |

- **En muestra quita la mitad del techo de §3**: 21 de 43 ha el 24 jul y 54 de 92 ha el 26 jul. El 16 jul quita 41 de 134.
- **El 29 jul en JPEG** quita 169 de 303 ha. Ese error aparece con la compresión: con PNG ese día solo hay 15 ha.
- **El ajeno quitado** son cicatrices viejas con señal débil: 125 ha el 24 jul y 211 ha el 8 ago. Es error para el encargo, así que quitarlo es ganancia.

**Efecto en muestra frente a EMS**, de la verificación de punta a punta ([verificar.py](../prototipos/r20-pasto-seco/verificar.py), [verificar.json](../prototipos/r20-pasto-seco/verificar.json)). Aplica `trozo_debil` a la máscara del análisis y mide sobre píxeles, sin la tabla; en los 42 casos da las mismas ha que la tabla (diferencias < 0,01 ha).

| Caso | IoU antes → después | CE % | OE % |
| --- | --- | --- | --- |
| 24 jul `png-lineal` | 0,772 → 0,780 | 14,4 → 13,3 | 11,23 → 11,31 |
| 24 jul `cb-por-defecto-60m` | 0,774 → 0,779 | 13,5 → 12,8 | 11,92 → 12,01 |
| 26 jul `png-lineal` | 0,803 → 0,803 | 13,7 → 13,6 | 8,01 → 8,09 |
| 26 jul `jpg` | 0,775 → 0,774 | 9,2 → 9,1 | 15,91 → 16,11 |
| 26 jul `cb-por-defecto-60m-jpg` | 0,735 → 0,732 | 9,5 → 9,5 | 20,35 → 20,67 |

Las diferencias de IoU menores de 0,03 son ruido según R09. La regla no empeora el acuerdo con EMS. El 24 jul lo mejora más de lo que explica el error quitado (21 ha): también quita cicatriz ajena y zona gris que caen en el dominio de EMS.

**En las tres exportaciones reales del 24 jul**, sin escala, como llegarían el jueves ([exportaciones.py](../prototipos/r20-pasto-seco/exportaciones.py), [exportaciones.json](../prototipos/r20-pasto-seco/exportaciones.json)):

| Exportación | Error quitado ha | Error total ha | Quemado perdido ha | Pérdida % | Ajeno quitado ha | IoU antes → después |
| --- | --- | --- | --- | --- | --- | --- |
| `analitica-png` | 39,4 | 213,6 | 7,0 | 0,10 | 110,3 | 0,768 → 0,777 |
| `basica-png` | 28,9 | 258,7 | 4,1 | 0,06 | 78,1 (104,2) | 0,778 → 0,783 (0,785) |
| `basica-jpg` | 13,6 | 136,5 | 6,1 | 0,09 | 10,2 (10,5) | 0,730 → 0,730 |

Entre paréntesis, con las bandas rellenadas bajo lo dibujado encima (`burned_area._fill_overlay`), las mismas con las que la cadena calcula el NBR. Quitan algo más de cicatriz ajena y nada más de quemado. Al integrarla, conviene pasarle esas bandas.

**Qué cobertura quita** (`png-lineal`, error quitado de error total en ha, por la clase mayoritaria de WorldCover 2021 del trozo; solo para entender):

| Escena | Arbolado | Matorral | Pasto | Cultivo | Urbano | Suelo desnudo | Agua |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 16 jul | 0 de 1 | 3 de 3 | 33 de 60 | 0 de 0 | 0 de 1 | 0 de 0 | 5 de 95 |
| 24 jul | 0 de 239 | 0 de 0 | 16 de 49 | 0 de 0 | 1 de 1 | 0 de 0 | 5 de 33 |
| 26 jul | 3 de 38 | 1 de 1 | 44 de 311 | 1 de 1 | 4 de 11 | 0 de 1 | 1 de 14 |
| 2 ago | 1 de 2 | 0 de 0 | 50 de 74 | 32 de 55 | 34 de 42 | 1 de 1 | 0 de 2 |
| 8 ago | 3 de 3 | 0 de 0 | 119 de 208 | 91 de 122 | 99 de 151 | 9 de 9 | 23 de 23 |
| Tres Cantos | 0 de 0 | 1 de 1 | 15 de 29 | 34 de 34 | 47 de 179 | 1 de 4 | 0 de 0 |

- **Lo que quita es sobre todo pasto, y fuera de muestra también cultivo y urbano.**
- **Las 239 ha de «arbolado» del 24 jul no son arbolado.** Son error dentro del gran trozo quemado, cuya mayoría es bosque; la clase es la del trozo, no la del píxel. Es el error pegado de §3.
- **Las orillas** (agua, 95 ha el 16 jul) casi no las toca: son de R17.

## 6. Para R24 y para la aplicación

- **Función pura**: `trozo_debil(mask, fire, bands, umbral=-0.16)` de [regla.py](../prototipos/r20-pasto-seco/regla.py) devuelve (máscara limpia, máscara quitada).
  - `mask` es la máscara de área quemada del análisis (`Detection.mask`) y `fire`, la del fuego activo.
  - `bands` son las bandas de la escena; solo usa B8A y B12. En la cadena, mejor las rellenadas bajo lo dibujado encima (`_fill_overlay`), como el NBR del área quemada (§5, exportaciones).
  - No usa la escala ni modifica las entradas.
- **La versión general**: `quitar_trozos(..., regla=REGLAS[...])` aplica cualquiera de las candidatas de §5 con los rasgos de `rasgos.py`. Las dos deciden igual con `REGLA` (probado).
- **Pruebas**: [test_regla.py](../prototipos/r20-pasto-seco/test_regla.py), 10 casos sintéticos, sin datos. Cubren:
  - quita el trozo débil, conserva el quemado y el que arde;
  - la función rápida y la general deciden igual, con escala 20 y 60;
  - no modifica las entradas y deja igual una máscara vacía;
  - el umbral es estricto, y un NBR de 8 bits justo en −0,16 se decide igual en las dos funciones;
  - los rasgos y el cuantil por trozo, comparado con numpy.
- **Tiempo**: como mucho 0,8 s a 20 m y 0,1 s a 60 m en una primera pasada, con la máquina compartida con otras 8 sesiones; 0,28 y 0,02 s en la segunda, con menos carga. Es un `lexsort` de los píxeles quemados; si hiciera falta, se puede acotar a los trozos sin fuego.
- **Dónde iría**: después del cierre de 40 m de `burned_area.py`, como paso 6 de la cadena del escenario 1, o como capa aparte de «posible pasto seco» en vez de borrarlo. Es decisión del equipo.
- **Detalle numérico**: el NBR se calcula en float32, como la cadena, y el umbral se compara en float64. Con imágenes de 8 bits el NBR cae a menudo justo en −0,16 (p. ej. (21 − 29)/50); así se reproducen las cifras medidas.

## 7. Cómo reproducirlo

Desde la raíz del repo, con `data/external/` en su sitio. Los casos y la caché de EFFIS van en `data/external/r20-*`.

```bash
# 1. Casos (unos 2 min por escena)
uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-29_S2B data/external/r20-casos/so-0729
#    … igual para 2026-07-16_S2A (so-0716), 2026-07-24_S2C (so-0724), 2026-07-26_S2B (so-0726),
#    2026-08-02_S2A (so-0802), 2026-08-08_S2B (so-0808) y tres-cantos-2025/2025-08-13_S2B (tc-0813)
# 2. EFFIS 2018–2025 de las dos zonas, con la función de R05 (unos 2 min, necesita red)
R05_CACHE=data/external/r20-effis uv run --with numpy --with rasterio --with shapely --with pyproj --with scipy --with pillow \
  python -c "import sys; sys.path.insert(0,'research/prototipos/r5-falsos-positivos'); import cicatriz; [cicatriz.effis(z) for z in ('tres-cantos-2025','sierra-oeste-2026')]"
# 3. Tabla por trozo (lee EMS una vez por proceso, ~3 GB; unos 15–25 min por escena en la máquina compartida)
cd backend && uv run python ../research/prototipos/r20-pasto-seco/tabla.py so-0716 so-0724 so-0726 so-0729 so-0802 so-0808 tc-0813
uv run python ../research/prototipos/r20-pasto-seco/techo.py
uv run python ../research/prototipos/r20-pasto-seco/verificar.py
uv run python ../research/prototipos/r20-pasto-seco/exportaciones.py
uv run python ../research/prototipos/r20-pasto-seco/pegado.py && cd ..
# 4. Modelos, búsqueda, tablas y pruebas (segundos o pocos minutos)
uv run research/prototipos/r20-pasto-seco/modelo.py [--relativos] [--puerta]
uv run --with numpy python research/prototipos/r20-pasto-seco/busqueda.py
uv run --with numpy python research/prototipos/r20-pasto-seco/busqueda.py --logo [--relativos] --max 1
uv run --with numpy python research/prototipos/r20-pasto-seco/informe.py
uv run --with numpy --with scipy --with pytest pytest research/prototipos/r20-pasto-seco/test_regla.py
```

## 8. Límites

- **Una sola zona de incendio con EMS.** Tres Cantos es otra zona, pero pequeña (1.900 ha de referencia): su 1 % son 19 ha. La regla perdió allí como mucho 0,6 ha.
- **Fuera de muestra el error solo se mide lejos de EMS.** La unión de fechas de EMS no dice qué estaba quemado cada día. Por eso la pérdida fuera de muestra es una cota del coste, no la exhaustividad absoluta. Además puede contar como «perdido» quemado que ese día aún no ardía, lo que la sobrestima.
- **Las etiquetas del 16 jul son gruesas.** Todo lo que no es ajeno cuenta como error. Así entra también lo que arderá días después, que ese día de verdad no estaba quemado.
- **Diferencias con el sondeo, sin conciliar del todo.** El 24 jul el error es de 322 ha y no de ~400, y el 16 jul de 160 y no de 120–135. Aquí todas las cicatrices de EFFIS 2018–2025 cuentan como ajeno, y el sondeo usaba círculos alrededor de cuatro cicatrices conocidas; el borde y la zona gris también se cuentan algo distinto. La clase de WorldCover es la mayoritaria del trozo, no la del píxel.
- **El 26 jul usa S2B**, la adquisición de EMS. Los casos del sondeo y de la aceptación usan S2A.
- **Exportaciones reales, solo las del 24 jul**, que es una fecha de muestra. Fuera de muestra todo son casos generados.
- **Una decisión por trozo no llega al pasto pegado al incendio**, que es la mayor parte del error en muestra, y quitar el «posible» lejos del «probable» tampoco compensa (§3). No se midieron ni el cierre ni la previa para ese error.
