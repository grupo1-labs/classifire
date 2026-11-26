# Metodología operativa (Copernicus EMS / EFFIS) y métricas de validación

Investigación R09 (10 oct 2026). Responde a dos preguntas: cómo delinean el área quemada y los frentes los servicios operativos, y con qué métricas nos comparamos con ellos de forma justa. Es la entrada de F0 (pruebas y métricas).

**Cómo se ha verificado.**

- Cada afirmación de fuentes la ha contrastado un segundo agente con la fuente primaria.
- Las cifras locales se han reproducido con dos implementaciones independientes: una lee el GeoJSON y otra el GPKG.
- Las métricas de la sección 3 se han ejecutado sobre los casos reales con el código de la sección 6.
- Lo que no se pudo comprobar está en la sección 7.

## Resumen

- **EMS** delinea el área quemada de forma **semiautomática**: clasificación supervisada revisada por un operador. Según su tabla de fuentes, tenía una imagen previa (16 jul) y otra posterior (24 jul). Los frentes y las llamas activas se dibujan **a mano** (fotointerpretación). No publica umbrales ni una exactitud numérica para Rapid Mapping.
- **EFFIS** también es semiautomático: umbrales de bandas, crecimiento de regiones desde los focos MODIS/VIIRS y corrección visual.
  - Trabaja con MODIS a 250 m y Sentinel-2 a 20 m.
  - Cartografía incendios de unas 30 ha con MODIS y de unas 5 ha con Sentinel-2.
  - No publica exactitud y no tiene producto de frentes.
- **Nuestra verdad de referencia es EMS.** Su delineación de la AOI03 (La Atalaya) sale de **la misma adquisición Sentinel-2 del 24 jul** que la escena candidata. Por eso medimos **acuerdo con EMS**, no exactitud absoluta.
- **Métricas para F0**:
  - área quemada: IoU, Dice, comisión, omisión y error de área en %;
  - frentes: exhaustividad a 40 m y distancia media de EMS a nosotros, en metros;
  - focos: recall punto a punto a 40 m;
  - tiempo: mediana en caliente y llamada en frío por debajo de 10 s.
- **Techo y ruido.**
  - Frente al vector de EMS, un detector perfecto a 20 m saca IoU ≈ 0,97. En la métrica de F0, que compara con la verdad ya agregada a 20 m, saca IoU 1 y +1,5 % de área.
  - 10 m de desfase bajan la IoU a 0,93, y 20 m a 0,89.
  - EMS discrepa consigo mismo en un 3–13 % del área.
  - Diferencias de IoU por debajo de 0,03 no son significativas.
- **Línea base medida el 24 jul.**
  - Una fecha (NBR < −0,1): IoU 0,71.
  - Con imagen previa (dNBR > 0,27): IoU 0,84.
  - Los 9 puntos de llamas de EMS dentro del dominio están a ≤ 10 m de nuestro fuego activo.
- **Escenario 1.** La verdad de EMS se proyecta a los píxeles de cada caso de prueba con su `caso.json`. Comprobado: el mejor desplazamiento entero es (0,0) en todas las variantes probadas, y la malla coincide con la de EMS con un error menor de 0,25 px.
- **Hallazgo para la demo.** La mitad de los píxeles de fuego activo del 24 jul cae en la zona que EMS no analizó. Probablemente es humo: es la **zona oculta** que el SWIR atraviesa.

## 1. Cómo trabajan los servicios operativos

### 1.1 Copernicus EMS Rapid Mapping

| Aspecto | Qué hace EMS |
|---|---|
| Productos | **FEP**: primera estimación, rápida y aproximada. **DEL**: delineación. **GRA**: grado de daño, que incluye la delineación. Las actualizaciones se llaman *monitoring*. Plazos de servicio 24/7, contados desde que reciben la imagen: FEP 2 h, DEL 7 h y GRA 10 h para los vectores |
| Capas de un incendio | `observedEventA` "Burnt area", con el área en ha; `observedEventL` "Fire Fronts"; `observedEventP` "Active Flames". El manual solo define el área quemada (ha) y las llamas activas (número): **"Fire Fronts" no tiene definición oficial** |
| Área quemada | "Semi-automatic extraction", que el manual define como clasificación supervisada, mejor con imágenes multitemporales. En EMSR900 usaron una Sentinel-2 previa (16 jul) y otra posterior (24 jul), ambas a 10 m. **No publican el índice ni los umbrales** |
| Umbrales | Ninguno público para la extensión. La guía IWG-SEM, de SERTIT, da los umbrales de dNBR del USFS (0,1 / 0,27 / 0,44 / 0,66), pero son de **severidad**, no de extensión |
| Frentes y llamas | "Photo-interpretation": se dibujan a mano |
| Unidad mínima cartografiable | Los metadatos dicen "MMU is 5625 m" (sin unidad; probablemente m², 0,56 ha), escala 1:40.000 y RMSE 20 m. **No se aplica**: el 90 % de los polígonos de la AOI03 es más pequeño (suman el 1,1 % del área) y hay polígonos de un solo píxel de 10 m. Parecen valores de plantilla: la AOI03 M2, también de Sentinel-2, declara 1:15.000 |
| Control de calidad | Dos revisiones, la del proveedor y la de JRC, sin umbrales numéricos públicos. El servicio de validación independiente (protocolo de Broglia et al. 2010) usa matriz de confusión y RMSE al 95 %, y sus resultados no son públicos. Su métrica OAu = ncc/(ncc+ncn+nnc) **es exactamente la IoU** |
| Exactitud exigida | El 85 % de exactitud temática que aparece en la web es del servicio Risk & Recovery, no de Rapid Mapping. Se mide con 300 puntos estratificados, con un estrato de 100 m alrededor de lo quemado, sobre la misma imagen de producción |
| Estatus | El manual avisa de que su información de daños es *"a proxy … and not as ground truth data"* |

### 1.2 Lo que dicen los datos de EMSR900

Qué producto EMS corresponde a cada escena local:

| Producto EMS | Imagen de EMS | Escena local | Uso en F0 |
|---|---|---|---|
| `AOI03_DEL_M0` (La Atalaya) | S2, 24 jul 11:06; previa del 16 jul | `2026-07-24_S2C` (casos `sierra-oeste-2026-07-24`) | **Referencia principal** |
| `AOI02_DEL_M2` + `AOI03_DEL_M2` | S2, 26 jul 10:56; previas del 6 jun y del 16 jul | **`2026-07-26_S2B`**: el borde de pasada de su zona sin datos coincide con S2B, no con S2A | Segunda fecha |
| `AOI01_DEL_M0`, `AOI02_DEL_M0` | S2, 23 jul 10:57 | `2026-07-23_S2A` | Sin probar |
| `AOI03_DEL_M1`, `M3`, `M4` | SPOT 25 jul, WorldView-2 27 jul, SPOT 28 jul | — | Solo para medir la coherencia de EMS |
| `AOI03_DEL_M5` | S2, 29 jul | `2026-07-29_S2B` | **No existe**: EMS no lo produjo, *"because of no change of situation detected"* (`activacion.json`) |

> **Ojo con el 26 jul.** Los casos de prueba `casos/sierra-oeste-2026-07-26/*` salen de `2026-07-26_S2A` (ver su `caso.json`), no de la S2B que usó EMS. Con ellos, NBR < −0,1 da IoU 0,70 en vez de 0,76, un error de área del −19 % y 16 de 22 llamas en vez de 18. Para comparar con EMS hay que usar `2026-07-26_S2B` o regenerar esos casos desde S2B (`scripts/generar_casos.py`, de R01).

- **AOI03_DEL_M0.**
  - 8.256 ha en 1.181 polígonos, con 2.120 huecos que suman 637,7 ha de islas sin quemar, y 1.132 km de perímetro. Lo produjo GMV.
  - Los bordes son escalones de 10 m sin suavizar, sobre la malla nativa de Sentinel-2. Es la misma malla que nuestras escenas (origen 333900/4496200): el 98 % de los vértices está a menos de 0,5 m de ella.
- **Frentes y llamas del 24 jul.**
  - Frentes: 4 líneas que suman 1,74 km, con vértices cada ~47 m. Están dentro de lo quemado, a una mediana de 17 m de su borde.
  - Llamas: 11 puntos, todos a ≤ 30 m del borde quemado y separados al menos 60 m.
  - El 26 jul hay 12 líneas (11,2 km) y 22 puntos.
- **Zona no analizada.** `notAnalysedA` mide 6.838 ha, el 16 % del AOI.
  - El XML la atribuye a nubes, pero la escena tiene menos del 0,3 % de nubes, así que probablemente es humo (inferencia; los mapas de M1 y M3 avisan de *dense smoke*).
  - El 50 % de nuestros píxeles de fuego activo del 24 jul cae ahí.
- **Huellas.** En `AOI03_DEL_M2`, 12.305 de las 27.224 ha quemadas están en huellas "Not Analysed - No data": se arrastraron de productos anteriores. El atributo no las distingue (las 3.221 geometrías llevan `dmg_src_id` = 4), así que se excluyen por geometría, restando esas huellas además de `notAnalysedA`.
- **Coherencia interna.** Como el área quemada solo crece, los productos posteriores deberían contener toda la del 24 jul.
  - Contienen entre el 87 % y el 97 %.
  - La diferencia está sobre todo en los bordes; entre el 0,4 y el 1,4 % queda a más de 100 m.
  - Los *monitoring* se editan unos encima de otros (M1 copia 3.679 ha de M0), así que no son independientes.
- **Estilo.** Cada proveedor tiene el suyo. `AOI02_DEL_M2` (e-GEOS) está suavizado: solo el 61 % de sus bordes son horizontales o verticales, y su polígono mínimo mide 0,10 ha.

### 1.3 EFFIS

| Aspecto | Qué hace EFFIS (Rapid Damage Assessment) |
|---|---|
| Sensores | MODIS a 250 m desde 2003. Sentinel-2 a 20 m desde 2018, para los incendios pequeños y para refinar perímetros |
| Método | Un procedimiento no supervisado combina umbrales de bandas con CORINE, los focos MODIS/VIIRS y noticias. Luego crece regiones desde los focos y los operadores verifican y corrigen a ojo. **Umbrales no publicados** |
| Tamaño mínimo | ~30 ha con MODIS (40–50 ha en documentos antiguos) y ~5 ha con Sentinel-2 (Advance Report 2023). Las estadísticas comparables con años anteriores solo cuentan incendios de más de 30 ha |
| Imagen previa | Para el perímetro no está documentado (umbrales y crecimiento desde los focos). Sí para la severidad: dNBR de Sentinel-2 a 20 m (B8A y B12), 30 días después del incendio, con clases 100 / 270 / 440 / 660 (dNBR×1000) |
| Limitaciones | No cartografía islas sin quemar menores que la resolución. Puede fundir en un perímetro incendios ocurridos entre dos actualizaciones |
| Focos activos | Subconjunto filtrado de NASA FIRMS: MODIS a 1 km y VIIRS a 375 m, 6 veces al día y con 2–3 h de retraso. Cada punto es el **centro del píxel**, no la posición del fuego. El error de posición suele ser menor de 100 m |
| Exactitud | No publica ninguna cifra: *"the validation … is a continuous process that is still on-going"* |

### 1.4 El paper S0303243420308862

Llorens et al. 2021, *IJAEOG* 95:102243 ([doi 10.1016/j.jag.2020.102243](https://doi.org/10.1016/j.jag.2020.102243)), sobre los incendios de octubre de 2017 en Galicia y Portugal.

- **Método.**
  - Sentinel-2 L2A con las bandas remuestreadas de 20 a 10 m.
  - Máscaras de nubes (SCL) y de agua (NDWI).
  - Quemado: dNBR ≥ 0,1.
  - Elimina los incendios de menos de 500 ha.
- **Resultado.** Frente a perímetros de GPS, EMS e ICNF: coincidencia del 91 %, omisión del 9 % y comisión del 14 %. Equivale a IoU 0,79, Dice 0,88 y un sesgo de área del +5 % (calculado por nosotros a partir de su tabla 6).
- **La columna "EFFIS"** es el ráster dNBR de MODIS a 250 m, binarizado a 0,1; no son los perímetros del RDA. Da IoU 0,70, Dice 0,83, comisión del 24 % y sesgo del +18 %.
- Ojo: la prosa del paper intercambia omisión y comisión respecto a sus fórmulas. Las fórmulas son las que reproducen sus cifras.

### 1.5 Comparación

| | EMS | EFFIS | Nosotros (escenario 1) |
|---|---|---|---|
| Entrada | S2 a 10 m, previa y posterior (o VHR) | MODIS 250 m + S2 20 m | Dos PNG de 8 bits, una fecha, 20 m |
| Área quemada | Clasificación supervisada + operador | Umbrales + crecimiento de regiones + operador | Umbrales sobre reflectancia aproximada |
| Frentes | Fotointerpretación | No hay | Máscara de fuego activo |
| Tamaño mínimo | En la práctica, 1 píxel de 10 m | ~5 ha (S2), ~30 ha (MODIS) | Ninguno |
| Revisión manual | Sí | Sí | No |
| Latencia | Horas: DEL en 7 h desde la recepción; la AOI03 M0 se publicó el mismo día de la captura | 2–3 h los focos; perímetros 2 veces al día | Segundos, con la imagen ya disponible |
| Exactitud publicada | No | No | La que medimos frente a EMS |

## 2. Qué es una comparación justa

1. **Acuerdo, no exactitud.** CEOS-LPV pide una referencia independiente y más fina que el producto, y EMS no lo es: sale de la misma imagen y declara un RMSE de 20 m. En la demo, la frase es "coincidimos con Copernicus EMS en un X %".
2. **Misma adquisición.**
   - 24 jul ↔ `AOI03_DEL_M0`.
   - 26 jul ↔ `AOI02_DEL_M2` + `AOI03_DEL_M2`, sobre S2B.
   - Nunca el 24 jul contra los *monitoring* posteriores: el área quemada pasa de 8.256 a 27.224 ha.
3. **Dominio de evaluación**: AOI ∩ huellas "Image Footprint" − `notAnalysedA` − huellas "Not Analysed - No data" ∩ píxeles válidos de nuestra imagen.
   - Lo que detectemos fuera no cuenta ni a favor ni en contra.
   - Hay que decir qué parte de nuestra detección cae dentro. El 24 jul, solo el 24 % del fuego activo.
4. **Rasterizar bien la verdad.**
   - Se rasteriza a ≤ 5 m y se agrega por fracción: un píxel es quemado si la fracción es ≥ 0,5.
   - No vale la regla del centro a 20 m. Cada centro de 20 m cae en una esquina de la malla de 10 m de EMS, así que en el 8,6 % de los píxeles de referencia decide el redondeo, como una moneda al aire.
   - El área de referencia es la suma de esas fracciones dentro del dominio: 8.247,8 ha el 24 jul, un 0,1 % menos que el vector.
5. **Techo y ruido.**
   - Frente al vector, medido a 5 m, un detector perfecto a 20 m saca IoU 0,97. En la métrica de F0, que compara con la verdad ya agregada, saca 1; solo se nota el +1,5 % de área.
   - 10 m de desfase bajan la IoU a 0,93, y 20 m a 0,89 (medido desplazando solo en x).
   - EMS discrepa consigo mismo en un 3–13 % del área.
   - Diferencias de IoU por debajo de 0,03 no significan nada.
6. **Misma información.** EMS tenía imagen previa, 10 m y un operador. Damos dos cifras: una fecha (escenario 1) y, si hay imagen previa, con dNBR.
7. **Tamaño mínimo.** No se filtra en las métricas de área: filtrar a 0,56 ha cambia la IoU en menos de 0,01. Si se cuentan polígonos o islas, se aplica el mismo mínimo a los dos lados.
8. **Pocas llamas y frentes.** El 24 jul hay 4 líneas y 9 puntos dentro del dominio. Siempre van los recuentos ("9/9") además del porcentaje: un fallo mueve el recall 11 puntos.
9. **EMS no dibuja todos los frentes.** Solo es justa la dirección EMS → nosotros (exhaustividad). La precisión es indicativa.

## 3. Métricas para F0

TP, FP y FN son píxeles dentro del dominio. Las áreas van en ha.

### 3.1 Área quemada (`burned_area`)

| Métrica | Fórmula | Nota |
|---|---|---|
| IoU | TP / (TP + FP + FN) | Es la OAu de la validación de EMS |
| Dice | 2TP / (2TP + FP + FN) = 2·IoU / (1 + IoU) | Es la F1. Convención de CEOS y Fire_cci, para comparar con la literatura |
| Comisión (CE) | FP / (TP + FP) | Sobre nuestra detección |
| Omisión (OE) | FN / (TP + FN) | Sobre la referencia |
| Error de área | (A_nuestra − A_EMS) / A_EMS × 100 | Es el sesgo relativo (relB). Nunca va solo: puede ser 0 con un solape malo |

- No se mezclan CE y OE con los Cu y Ou de EMS, que se calculan sobre la unión.
- No se usa la exactitud global: la inflan los píxeles no quemados.
- **Casos límite** (convenio de Fire_cci):
  - sin área quemada en ningún lado: IoU y Dice NaN;
  - referencia vacía: error de área NaN;
  - detección vacía: IoU 0, OE 1 y CE NaN.
- **Sensibilidad**, no principal: las mismas métricas ignorando una franja de 1 px a cada lado del borde de la referencia.
  - Si toda la malla está vacía o quemada, no hay borde interior que excluir: las falsas alarmas y las omisiones siguen contando.
- **Propuesta de lectura** frente a EMS de la misma fecha:

  | Nivel | Dice | IoU | Error de área, en valor absoluto |
  |---|---|---|---|
  | Bueno | ≥ 0,90 | ≥ 0,818 | ≤ 10 % |
  | Aceptable | ≥ 0,80 | ≥ 0,667 | ≤ 20 % |
  | Insuficiente | < 0,80 | < 0,667 | > 20 % |

  La base de esta propuesta:
  - Llorens: IoU 0,79, con imagen previa y solo incendios grandes;
  - EFFIS con MODIS: IoU 0,70;
  - métodos Sentinel-2 frente a EMS: Dice 0,84–0,97 (*Remote Sens.* 13:2214, 2021);
  - AUTOBAM frente a CEMS: CE 1–3 % (un caso de 25 %) y OE 6–25 %;
  - el techo de 0,97 frente al vector.

### 3.2 Frentes (`active_front`)

- **Qué se compara**: la máscara de fuego activo con las líneas de EMS rasterizadas, contando todos los píxeles que tocan.
  - EMS dibuja el frente dentro de la banda de fuego, cerca de su borde, no en su eje: el 86 % de sus líneas cae en píxeles de fuego.
  - Medido entre centros de píxel, el esqueleto de la máscara queda a unos 30 m de media de EMS; la máscara, a 2 m.
- **Cómo se mide**: distancia euclídea desde el centro de cada píxel de una línea hasta el rectángulo detectado más cercano. La distancia es 0 si la línea cae en un píxel detectado. Se buscan las esquinas y los centros de los lados del borde con `scipy.spatial.cKDTree`. Descontar medio píxel a la distancia entre centros no sirve en diagonal: a 20 m daría 18,28 m donde hay 14,14 m. Se usa el tamaño real de cada eje; entre centros, con píxeles de 24 m, la exhaustividad a 20 m solo contaría aciertos exactos.
- **Principales**:
  - distancia media de EMS a nuestra detección, en m (la "distancia media entre líneas"), con su percentil 95;
  - **exhaustividad** a τ = 20 y 40 m: la fracción de la línea de EMS que queda a ≤ τ de nuestra detección.

  La cifra titular es la exhaustividad a 40 m: son 2 px y cubren el RMSE de 20 m de EMS al 95 % (≈ 35 m con NSSDA si el RMSE es radial; ≈ 49 m si es por eje, algo que EMS no aclara).
- **Indicativas**: distancia media de nuestra detección a EMS, ASD, HD95 y corrección (*correctness*). Salen enormes (4,4 km de media el 24 jul) porque EMS solo dibuja 1,7 km de frente para 5.852 píxeles de fuego.
- Si EMS dibuja frente y no detectamos nada, la exhaustividad es 0 y la distancia, infinita.
- **Propuesta**:
  - bueno: exhaustividad a 40 m ≥ 0,9 y media ≤ 20 m;
  - aceptable: ≥ 0,7 y ≤ 40 m.

  Es una propuesta nuestra: no hay un estándar publicado para frentes desde satélite. El método de buffer viene de la extracción de carreteras (Wiedemann y Heipke, 1997).

### 3.3 Focos (`hotspot`)

- **Un foco detectado** es un componente conexo, en 8-vecindad, de la máscara de fuego activo. Es una definición operativa más amplia que la de `GLOSSARY.md` (un punto aislado): aquí también cuentan los trozos de frente.
- **Principal: recall punto a punto.** Es la fracción de puntos "Active Flames" de EMS que tienen algún píxel de fuego a ≤ r, midiendo hasta el borde del píxel, no hasta su centro.
  - r titular: 40 m (2 px; cubre el RMSE de EMS al 95 %, ≈ 35 m; la distancia ya se mide hasta el borde del píxel).
  - Curva a 20, 40, 60 y 100 m.
- **El recall no se calcula con emparejamiento 1:1.** El 24 jul los 9 puntos caen en 6 componentes: con 1:1 saldría 0,67, aunque todos están a ≤ 10 m de nuestro fuego.
- **Indicativa: la precisión con emparejamiento 1:1** (algoritmo húngaro, `scipy.optimize.linear_sum_assignment`, sin parejas a más de r).
  - EMS marca 9–22 puntos y nosotros detectamos 62–73 focos, así que la precisión refleja sobre todo lo escasos que son los puntos de EMS. El 95 % de nuestros píxeles de fuego está a ≤ 100 m del área quemada de EMS; aun así, el 7,8 % está a más de 100 m dentro de lo quemado y pueden ser falsos positivos sobre la cicatriz.
  - Si se permiten datos externos (escenario 2), la precisión se mide contra FIRMS/VIIRS con r ≈ 190–265 m.
- Siempre con recuentos: "9/9 a ≤ 40 m". Si EMS marca llamas y no detectamos nada, el recall es 0.
- **Propuesta**: bueno, recall a 40 m ≥ 0,8; aceptable, ≥ 0,6.

### 3.4 Tiempo de cálculo

- **Qué se mide**: el reloj de pared (`time.perf_counter`) de `analyse(true_color, swir)` de punta a punta, es decir, leer los PNG, detectar y generar las salidas. La verdad de EMS y las métricas no cuentan: son de evaluación.
- **En frío**: la primera llamada en un proceso nuevo, con los imports, medida aparte.
- **En caliente**: una llamada de calentamiento que se descarta y N = 10 llamadas. Se dan la mediana y el máximo.
- **Aprueba** si la mediana en caliente y la llamada en frío bajan de 10 s. Se anotan CPU, RAM y tamaño de las imágenes.
- **Orientación**, medida en un portátil de 8 núcleos con carga:
  - leer cada PNG, ~0,2 s;
  - NBR, 30 ms; fuego activo, 70 ms; esqueleto, 280 ms.
  - Una U-Net en CPU va a ~2,2 s por megapíxel (Knopp et al. 2020). Una imagen de 3864×2564 (9,9 MP) tardaría ~22 s, así que no cabe sin reducirla.

### 3.5 Tolerancias

| Concepto | Metros | Píxeles a 20 m |
|---|---|---|
| Píxel | 20 | 1 (0,04 ha) |
| RMSE declarado por EMS | 20 (al 95 %: ≈ 35 si es radial, ≈ 49 si es por eje) | 1 (≈ 1,7–2,4) |
| Frentes, τ | 20 y **40** | 1 y 2 |
| Focos, r | **40** (curva de 20 a 100) | 2 |
| Unidad mínima declarada por EMS | 0,56 ha | ~14 |
| Tamaño mínimo de EFFIS con MODIS | 30 ha | 750 |

Las tolerancias se fijan en metros y se pasan a píxeles con el tamaño de píxel del caso. Si no se conoce la escala, se dan en píxeles y se avisa de que no son comparables en metros.

## 4. Escenario 1: la verdad de EMS en los píxeles de un PNG

- **Con los casos de prueba**, una sola fórmula sirve para todas las variantes:

  malla del caso = T_escena · traslación(`recorte_px_origen`) · escala(`recorte_px_tamano` / tamaño real de la imagen)

  - Sin recorte, es la identidad.
  - Hay que usar el tamaño real de la imagen (1920×1274 en `recorte-reescalado`) y no `resolucion_m` (24,167): el redondeo cambia la escala un 0,04 %.
- **Comprobado.** Con un detector simple, el desplazamiento entero que maximiza la IoU es (0,0) en todas estas variantes:
  - `bandas`, `png-lineal` y `jpg`;
  - `tamanos-distintos`, tanto el SWIR a 20 m como el True Color a 10 m;
  - `recorte-reescalado`.

  El pico subpíxel del detector llega a 0,36 px en `jpg`, pero es ruido del detector. La alineación real es mejor que 0,25 px: el 98 % de los vértices de EMS está a menos de 0,5 m de nuestra malla, y al desplazar la verdad sobre `bandas` el máximo queda a 0,25 px, con una IoU casi igual (0,8443 frente a 0,8436).

  No se han comprobado una a una:
  - `cb-por-defecto*`, `true-color-*` y `swir-b12-*`, que tienen la misma malla que `png-lineal`;
  - `geotiff-8bit`.
- **El jueves no habrá `caso.json`.** Para comparar con EMS hay que situar la imagen en el mapa, que es la tarea R07.
- **Comprobado con las exportaciones de R12.** Los tres GeoTIFF analíticos del 24 jul están en EPSG:4326, con 1250×767 px de 0,000807495°×0,000615853°. Son grados, no metros. Para usar las métricas hay que reproyectar la imagen y su máscara válida a una malla métrica local, por ejemplo UTM 30N (EPSG:32630). El bloque de la §6 rechaza grados, pies y Web Mercator (EPSG:3857) sin corregir. Admite las pequeñas cizallas de un ajuste afín si |cos θ| ≤ 10⁻³ entre sus ejes: el error relativo de las distancias calculadas por eje queda por debajo del 0,051 %. Las cizallas mayores requieren reproyección. Los PNG/JPG básicos carecen de georreferencia. Este resultado solo describe las exportaciones locales de R12.

## 5. Línea base medida

24 jul, `AOI03_DEL_M0`. El dominio mide 35.336 ha y la referencia, 8.248 ha. Las métricas salen del código de la sección 6, y los detectores son los descritos al final de esta sección.

| Caso | Detector | IoU | Dice | CE | OE | Error de área |
|---|---|---|---|---|---|---|
| `bandas` | NBR < −0,1 (una fecha) | 0,709 | 0,830 | 0,136 | 0,202 | −6,2 % |
| `png-lineal` | NBR < −0,1 | 0,709 | 0,830 | 0,135 | 0,202 | −6,4 % |
| `jpg` | NBR < −0,1 | 0,712 | 0,832 | 0,129 | 0,204 | −7,3 % |
| `recorte-reescalado` | NBR < −0,1 | 0,713 | 0,832 | 0,137 | 0,196 | −6,4 % |
| `bandas` | dNBR > 0,27 (previa: 16 jul, S2A) | 0,845 | 0,916 | 0,054 | 0,113 | −4,8 % |
| `bandas` | Verdad agregada a 20 m (control: IoU 1 por construcción) | 1 | 1 | 0 | 0 | +1,5 % |

| Caso | Exhaustividad a 20 / 40 m | Media de EMS a nosotros | Llamas a ≤ 40 m |
|---|---|---|---|
| `bandas` | 1,00 / 1,00 | 1 m | 9/9 |
| `png-lineal` | 0,92 / 1,00 | 7 m | 9/9 |
| `jpg` | 0,91 / 1,00 | 8 m | 7/9 |
| `recorte-reescalado` | 0,91 / 1,00 | 10 m | 8/9 |
| Escena `2026-07-26_S2B`, no sus casos de prueba (`AOI02_DEL_M2` + `AOI03_DEL_M2`) | 0,93 / 0,96 | 5 m | 18/22 |

- El 26 jul, sobre la escena S2B, NBR < −0,1 da IoU 0,761 y NBR < −0,05 da 0,780. La referencia mide 17.557 ha. Con el caso de prueba, que sale de S2A, la IoU baja a 0,699.
- **El umbral de NBR es optimista.** −0,1 es el mejor de un barrido de −0,2 a 0,1 hecho sobre esta misma verdad, y no se ha validado en otra escena.
- **El PNG de 8 bits no estropea el área quemada**, pero sí el fuego activo: pierde casi la mitad de los píxeles (3.101 frente a 5.852 con las bandas). El SWIR ×2,5 satura en ρ = 0,4, y la regla de la proporción ρ12/ρ8A lo nota. Afecta a frentes y focos; es tema de R01.
- **Cobertura.** El 24 jul solo el 24 % del fuego activo cae dentro del dominio. El 50 % está en la zona no analizada por EMS y el resto, fuera de la AOI03.
- **Detectores de la línea base**, sobre reflectancia (B8A y B12):
  - NBR = (B8A − B12) / (B8A + B12);
  - dNBR = NBR_previa − NBR_posterior;
  - fuego activo con una variante de la regla del benchmark de `deteccion-incendios.md`, sin el límite de 2 pasos de crecimiento y sin quitar los grupos de menos de 2 px:
    - semilla: ρ12 ≥ 0,35 y ρ12/ρ8A ≥ 4;
    - candidato: ρ12 ≥ 0,25 y ρ12/ρ8A ≥ 2;
    - se conservan los componentes candidatos (8-vecindad) que contienen alguna semilla.

  Desde un PNG lineal, ρ = valor / 255 / 2,5.

## 6. Implementación de referencia

Es el código de métricas que ha producido la sección 5, con su autocomprobación. F0 puede copiarlo tal cual.

Las pruebas están en [`research/prototipos/r9-metricas/`](../prototipos/r9-metricas/); extraen este bloque sin duplicarlo. `reproducir.py` reproduce las cifras y guarda `resultados.json`. Usa reflectancias `float64`: los redondeos junto al umbral NBR < −0,1 pueden cambiar las últimas cifras con `float32`.

- **Uso.** Copia el bloque a `r09_ref.py` y ejecuta `uv run --script r09_ref.py` desde la raíz del repo. La autocomprobación prueba las métricas con una verdad sintética, los casos vacíos y una máscara 0/1. Si existe `data/external/`, prueba también `ems_ground_truth` con la verdad real del 24 jul.
- **Tiempos tras la corrección R13** (11 oct, Linux, 8 CPU; tres llamadas consecutivas por caso, sin contar imports). Son de evaluación, no de `analyse`:
  - `ems_ground_truth`: 0,40–0,44 s para los casos completos del 24 jul y 3,00–3,10 s para las dos AOI del 26 jul S2B. Conviene guardarla en caché por caso.
  - `burned_area_metrics`: 6–10 ms en las mallas completas de 3864×2564.
  - `active_front_metrics`: 0,16–0,22 s en esas mallas; 0,04 s en `recorte-reescalado` (1920×1274), con la distancia exacta al rectángulo.
  - `hotspot_metrics`: 0,09–0,16 s. Con todo el dominio del 26 jul marcado como fuego (1.415.598 px), mediana de 1,44 s; el proceso completo, incluida la verdad EMS, alcanzó 410 MiB. Los resultados y los tiempos están en `resultados.json` y `tiempos.json` del prototipo.

```python
# /// script
# dependencies = ["numpy", "rasterio", "shapely", "pyproj", "scipy"]
# ///
"""R09: métricas frente a Copernicus EMS, versión de referencia para F0."""
import json
import math
from pathlib import Path

import numpy as np
import rasterio
import shapely
from pyproj import CRS, Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy import ndimage as ndi
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree

EMS = Path("data/external/ems-emsr900")


def ems_layer(product, layer):
    """Geometrías (CRS84) y atributos de una capa EMS, p. ej. ('AOI03_DEL_M0', 'observedEventA')."""
    f = next((EMS / product).glob(f"*_{layer}_v1.json"), None)
    feats = json.loads(f.read_text())["features"] if f else []
    return [shapely.geometry.shape(x["geometry"]) for x in feats], [x["properties"] for x in feats]


def case_grid(case_dir, image="swir"):
    """Malla de la imagen del caso en el CRS de la escena: recorte (si lo hay) y escala al tamaño REAL de la imagen."""
    case_dir = Path(case_dir)
    case = json.loads((case_dir / "caso.json").read_text())
    with rasterio.open(Path(case["escena"]) / "bandas.tif") as s:
        T, crs, W, H = s.transform, s.crs, s.width, s.height
    with rasterio.open(next(case_dir.glob(f"{image}.*"), case_dir / "bandas.tif")) as s:
        h, w = s.height, s.width
    ox, oy = case.get("recorte_px_origen", (0, 0))
    cw, ch = case.get("recorte_px_tamano", (W, H))
    return T * Affine.translation(ox, oy) * Affine.scale(cw / w, ch / h), crs, (h, w)


def ems_ground_truth(case_dir, products, valid, image="swir"):
    """Verdad EMS en la malla del caso. `valid`: píxeles con dato de nuestra imagen.
    Dominio = AOI ∩ huellas 'Image Footprint' − (notAnalysedA ∪ huellas 'Not Analysed - No data') ∩ valid."""
    T, crs, shape = case_grid(case_dir, image)
    metric_crs = CRS.from_user_input(crs)
    if (not metric_crs.is_projected or metric_crs.to_epsg() == 3857
            or any(a.unit_conversion_factor != 1 for a in metric_crs.axis_info[:2])):
        raise ValueError("Reproyecta a un CRS métrico local en metros (p. ej., UTM); no grados, pies ni EPSG:3857")
    px_size_m = (math.hypot(T.b, T.e), math.hypot(T.a, T.d))  # (alto, ancho), admite rotación
    axis_cos = (T.a * T.b + T.d * T.e) / math.prod(px_size_m)
    # |cos θ| ≤ 1e-3 limita el error relativo de distancia a <0,051 %: 1/sqrt(1-|cos θ|) - 1.
    if abs(axis_cos) > 1e-3:
        raise ValueError("La malla debe ser casi ortogonal (|cos θ| ≤ 1e-3): reproyecta a píxeles rectangulares")
    px_m = math.sqrt(abs(T.a * T.e - T.b * T.d))  # lado del cuadrado de área equivalente
    valid = np.asarray(valid, bool)
    fwd = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    proj = lambda gs: list(shapely.transform(np.array(gs, dtype=object),
                                             lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1]))))
    burned, lines, points, dom = [], [], [], []
    for p in products:
        burned += proj(ems_layer(p, "observedEventA")[0])
        lines += proj(ems_layer(p, "observedEventL")[0])
        points += proj(ems_layer(p, "observedEventP")[0])
        fp, props = ems_layer(p, "imageFootprintA")
        fp = proj(fp)
        img = shapely.intersection_all([g for g, q in zip(fp, props) if q["obj_type"] == "Image Footprint"])
        na = proj(ems_layer(p, "notAnalysedA")[0]) + [g for g, q in zip(fp, props) if q["obj_type"] != "Image Footprint"]
        aoi = shapely.union_all(proj(ems_layer(p, "areaOfInterestA")[0]))
        dom.append(aoi.intersection(img).difference(shapely.union_all(na)))
    domain = rasterize(dom, shape, transform=T, dtype="uint8").astype(bool) & valid
    if not domain.any():  # sin solape con el AOI o sin píxeles válidos: las métricas salen NaN o vacías
        z = np.zeros(shape, bool)
        return dict(domain=z, burned=z, a_ref_ha=0.0, front=z, flames_px=np.zeros((0, 2)), px_m=px_m, px_size_m=px_size_m)
    # Fracción quemada por píxel: se rasteriza a <=5 m y se agrega. La regla del centro a 20 m es una moneda al aire:
    # los polígonos EMS siguen la malla de 10 m de Sentinel-2 y cada centro de 20 m cae en una esquina suya.
    k = math.ceil(max(px_size_m) / 5)
    rows, cols = np.nonzero(domain)
    r0, r1, c0, c1 = rows.min(), rows.max() + 1, cols.min(), cols.max() + 1
    fine = rasterize(burned, ((r1 - r0) * k, (c1 - c0) * k), dtype="uint8",
                     transform=T * Affine.translation(c0, r0) * Affine.scale(1 / k))
    frac = np.zeros(shape, np.float32)
    frac[r0:r1, c0:c1] = fine.reshape(r1 - r0, k, c1 - c0, k).mean(axis=(1, 3))
    inv = ~T
    flames = np.array([inv * (g.x, g.y) for g in points]).reshape(-1, 2)[:, ::-1] - 0.5  # (fila, col); centro = entero
    rc = np.floor(flames + 0.5).astype(int)  # celda que contiene el punto; intervalo [inicio, fin)
    inside = [0 <= r < shape[0] and 0 <= c < shape[1] and domain[r, c] for r, c in rc]
    return dict(domain=domain, burned=(frac >= 0.5) & domain, a_ref_ha=float(frac[domain].sum()) * px_m**2 / 1e4,
                front=(rasterize(lines, shape, transform=T, all_touched=True, dtype="uint8").astype(bool) & domain
                       if lines else np.zeros(shape, bool)),
                flames_px=flames[np.array(inside, bool)], px_m=px_m, px_size_m=px_size_m)


def burned_area_metrics(pred, t, buffer_px=0):
    """IoU (= OAu de la validación EMS), Dice (= F1), CE, OE y error de área frente al área vectorial de EMS.
    buffer_px > 0 ignora los píxeles a <= buffer_px del borde de la referencia, a los dos lados (solo sensibilidad)."""
    pred, domain, ref = np.asarray(pred, bool), np.asarray(t["domain"], bool), np.asarray(t["burned"], bool)
    m = domain.copy()
    if buffer_px and ref.any() and not ref.all():  # una referencia uniforme no tiene borde interior
        m &= np.where(ref, ndi.distance_transform_edt(ref), ndi.distance_transform_edt(~ref)) > buffer_px
    p, r = pred[m], ref[m]
    tp, fp, fn = np.count_nonzero(p & r), np.count_nonzero(p & ~r), np.count_nonzero(~p & r)
    nan = float("nan")  # convenio Fire_cci: sin área quemada en ningún lado, IoU y Dice no están definidos
    a_pred = np.count_nonzero(pred & domain) * t["px_m"] ** 2 / 1e4
    return dict(iou=tp / (tp + fp + fn) if tp + fp + fn else nan, dice=2 * tp / (2 * tp + fp + fn) if tp + fp + fn else nan,
                ce=fp / (tp + fp) if tp + fp else nan, oe=fn / (tp + fn) if tp + fn else nan,
                area_err_pct=(a_pred - t["a_ref_ha"]) / t["a_ref_ha"] * 100 if t["a_ref_ha"] else nan,
                a_pred_ha=a_pred, a_ref_ha=t["a_ref_ha"])


def _pixel_distances(source, target, sizes):
    """Distancias exactas de centros enteros a rectángulos de la otra máscara.
    Fuera de un píxel, el punto más cercano es una esquina o el centro de un lado.
    Basta indexar esos ocho puntos de los píxeles del borde; los solapes valen cero."""
    outside = ~target[source]
    distances = np.zeros(int(source.sum()), float)
    if outside.any():
        border = np.argwhere(target & ~ndi.binary_erosion(target))
        offsets = np.array([(r, c) for r in (-0.5, 0, 0.5) for c in (-0.5, 0, 0.5) if r or c])
        points = (border[:, None, :] + offsets).reshape(-1, 2) * sizes
        distances[outside] = cKDTree(points).query(np.argwhere(source)[outside] * sizes)[0]
    return distances


def active_front_metrics(pred, t, taus=(20, 40, 60, 100)):
    """Frente detectado (máscara de fuego activo) frente a las líneas EMS. Principal: lo que va de EMS a nosotros,
    porque EMS fotointerpreta frentes parciales. pred->ref, ASD y HD95 son solo indicativas.
    Distancias del centro de un píxel al rectángulo del otro, en metros."""
    domain = np.asarray(t["domain"], bool)
    p, ref = np.asarray(pred, bool) & domain, np.asarray(t["front"], bool) & domain
    if not ref.any():
        return dict(n_pred=int(p.sum()), n_ref=0)
    if not p.any():  # EMS dibuja frente y no detectamos nada: fallo completo
        return dict(n_pred=0, n_ref=int(ref.sum()), mean_ref2pred_m=math.inf, p95_ref2pred_m=math.inf,
                    completeness={tau: 0.0 for tau in taus})
    sizes = np.asarray(t.get("px_size_m", (t["px_m"], t["px_m"])))
    dr = _pixel_distances(ref, p, sizes)  # EMS -> detección (0 si la línea cae en un píxel detectado)
    dp = _pixel_distances(p, ref, sizes)
    return dict(n_pred=int(p.sum()), n_ref=int(ref.sum()), mean_ref2pred_m=float(dr.mean()),
                p95_ref2pred_m=float(np.percentile(dr, 95)),
                completeness={tau: float(np.mean(dr <= tau)) for tau in taus},
                indicative=dict(mean_pred2ref_m=float(dp.mean()), asd_m=float((dr.sum() + dp.sum()) / (dr.size + dp.size)),
                                hd95_m=float(max(np.percentile(dr, 95), np.percentile(dp, 95))),
                                correctness={tau: float(np.mean(dp <= tau)) for tau in taus}))


def hotspot_metrics(fire, t, radii=(20, 40, 60, 100)):
    """Puntos 'Active Flames' de EMS frente a la máscara de fuego activo. Principal: recall punto a punto (hay un píxel
    de fuego a <= r del punto; distancia al rectángulo del píxel). La precisión, con emparejamiento 1:1, es indicativa."""
    lab, n = ndi.label(np.asarray(fire, bool) & np.asarray(t["domain"], bool), np.ones((3, 3), bool))
    pts, pix = t["flames_px"], np.argwhere(lab)
    out = dict(n_ref=len(pts), n_pred=n)
    if not len(pts):
        return out
    if not n:  # EMS marca llamas y no detectamos nada: fallo completo
        out.update({r: dict(recall=0.0, precision_1to1=float("nan"), matched_1to1=0) for r in radii})
        return out
    D = np.empty((n, len(pts)))  # (focos, puntos): distancia del punto al píxel más cercano de cada foco
    for j, pt in enumerate(pts):  # un punto cada vez: la memoria crece con los píxeles de fuego, no con píxeles x puntos
        gap = np.maximum(np.abs(pix - pt) - 0.5, 0) * t.get("px_size_m", (t["px_m"], t["px_m"]))
        D[:, j] = ndi.minimum(np.hypot(gap[:, 0], gap[:, 1]), lab[lab > 0], range(1, n + 1))
    for r in radii:
        i, j = linear_sum_assignment(np.where(D <= r, D, 1e9))
        tp = int(np.count_nonzero(D[i, j] <= r))
        out[r] = dict(recall=float(np.mean(D.min(axis=0) <= r)), precision_1to1=tp / n, matched_1to1=tp)
    out["dist_m"] = D.min(axis=0).round(1).tolist()
    return out


if __name__ == "__main__":  # autocomprobación sintética: verdad conocida en una malla de 20 m
    z = np.zeros((10, 10), bool)
    ref = z.copy(); ref[2:6, 2:6] = True
    t = dict(domain=~z, burned=ref, a_ref_ha=16 * 20.0**2 / 1e4, front=z.copy(), flames_px=np.array([[3.0, 3.0], [9.0, 0.0]]), px_m=20.0)
    t["front"][2, 2:6] = True
    pred = z.copy(); pred[2:6, 3:7] = True
    m = burned_area_metrics(pred, t)
    assert (m["iou"], m["dice"], m["ce"], m["oe"], m["area_err_pct"]) == (12 / 20, 24 / 32, 4 / 16, 4 / 16, 0.0), m
    assert math.isnan(burned_area_metrics(z, dict(t, burned=z, a_ref_ha=0.0))["iou"])
    f = active_front_metrics(pred, t)
    assert f["completeness"][20] == 1.0 and f["mean_ref2pred_m"] == 2.5, f  # 1 de 4 píxeles a 20 - 10 = 10 m
    assert active_front_metrics(pred.astype(np.uint8), t) == f  # una máscara 0/1 da lo mismo que una booleana
    assert active_front_metrics(z, t)["completeness"][40] == 0.0 and hotspot_metrics(z, t)[40]["recall"] == 0.0
    h = hotspot_metrics(pred, t)
    assert h[20]["recall"] == 0.5 and h[20]["precision_1to1"] == 1.0, h
    case = Path("data/external/casos/sierra-oeste-2026-07-24/bandas")
    if case.exists():  # verdad real del 24 jul, cifras de metodologia-operativa.md §5
        with rasterio.open(case / "bandas.tif") as s:
            valid = (s.read(7) != 0)
        g = ems_ground_truth(case, ["AOI03_DEL_M0"], valid)
        assert (int(g["domain"].sum()), int(g["front"].sum()), len(g["flames_px"])) == (883397, 114, 9)
        assert abs(g["a_ref_ha"] - 8247.8) < 0.1, g["a_ref_ha"]
        assert not ems_ground_truth(case, ["AOI03_DEL_M0"], np.zeros_like(valid))["domain"].any()
    print("autocomprobación OK" + ("" if case.exists() else " (sin data/external: solo la parte sintética)"))
```

## 7. Límites

- **EMS no publica** el índice ni los umbrales de su extracción semiautomática, ni una exactitud de Rapid Mapping. Que usara la imagen previa se deduce de su tabla de fuentes; no lo dice como método.
- **Los umbrales de lectura de frentes y focos son propuesta nuestra**, como la definición de frente. EMS no define "Fire Fronts".
- **No consta si el RMSE de 20 m de EMS es radial o por eje.** Al 95 % serían ≈ 35 m o ≈ 49 m, y τ = r = 40 m solo cubre el primer caso.
- **Los casos de prueba del 26 jul salen de S2A**, no de la S2B que usó EMS (ver la sección 1.2).
- **Un solo evento y pocos puntos**: una AOI, 4 líneas y 9 puntos el 24 jul. No hay intervalos de confianza; si hicieran falta, bootstrap por teselas.
- **El umbral NBR < −0,1 está ajustado sobre la misma verdad.**
- **No se han ejecutado** las variantes con render no lineal (`cb-por-defecto*`, `true-color-*`): necesitan las inversas de R01.
- **No hay línea base de EFFIS** en nuestro caso: su WFS no respondía, así que no se descargó su perímetro de julio de 2026.
- **Las exportaciones analíticas locales de R12 están en EPSG:4326.** Hay que reproyectarlas antes de medir metros o hectáreas; no permiten suponer el CRS de cualquier exportación futura. Las métricas admiten mallas rectangulares o casi ortogonales (|cos θ| ≤ 10⁻³) en un CRS métrico local. `px_m` sigue siendo el lado de área equivalente y `px_size_m` conserva el alto y el ancho para las distancias.
- **Los tiempos se midieron con la máquina cargada** por otros procesos: son orientativos.

## Fuentes

- Copernicus EMS. [Portfolio de Rapid Mapping](https://mapping.emergency.copernicus.eu/about/rapid-mapping-portfolio/) y sus [plazos de 2019](https://web.archive.org/web/2021id_/https://emergency.copernicus.eu/mapping/ems/rapid-mapping-portfolio).
- Copernicus EMS. [Manual for Rapid Mapping Products (JRC121741)](https://publications.jrc.ec.europa.eu/repository/bitstream/JRC121741/jrctechnicalreport_2020_manual_for_rapid_mapping_products_final.pdf), sus [métodos de detección](https://mapping.emergency.copernicus.eu/about/rapid-mapping-manual/detection-methods-damage-assessment/) y su [control de calidad](https://mapping.emergency.copernicus.eu/about/rapid-mapping-manual/quality-control/).
- Servicio de validación de EMS (OAu, Cu y Ou): [RAET 13770](https://polipapers.upv.es/index.php/raet/article/download/13770/13213). Protocolo de Broglia et al. 2010: [JRC59838](https://publications.jrc.ec.europa.eu/repository/bitstream/JRC59838/lbna24496enn.pdf).
- Risk & Recovery P07 (85 %, 300 puntos): [EMSN166](https://civilprotection.gov.gr/sites/default/files/2024-02/EMSN166_Technical_Report_v01.pdf). Guía de incendios de IWG-SEM: [SERTIT](https://un-spider.org/sites/default/files/IWG_SEM__Guidelines_Fire_chapter_SERTIT_2_0.pdf).
- EFFIS: [Rapid Damage Assessment](https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/rapid-damage-assessment), [severidad](https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/fire-severity), [fuego activo](https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/active-fire-detection) y [Advance Report 2023](https://data.effis.emergency.copernicus.eu/effis/reports-and-publications/effis-related-publications/advance_report_on_forest_fires_in_europe_middle_east_and_north_africa_2023.pdf) (~5 ha con Sentinel-2).
- NASA FIRMS: [preguntas frecuentes](https://www.earthdata.nasa.gov/data/tools/firms/faq).
- Llorens et al. 2021: [S0303243420308862](https://www.sciencedirect.com/science/article/pii/S0303243420308862).
- Métodos Sentinel-2 frente a EMS y CEMS: [*Remote Sens.* 13:2214](https://www.mdpi.com/2072-4292/13/11/2214) y [AUTOBAM, *Remote Sens.* 12:674](https://www.mdpi.com/2072-4292/12/4/674).
- Convenciones de validación de área quemada: [CEOS-LPV](https://lpvs.gsfc.nasa.gov/PDF/BurnedAreaValidationProtocol.pdf) y [Fire_cci PVR v2.1](https://climate.esa.int/media/documents/Fire_cci_D4.1.1_PVR_v2.1.pdf).
- Métricas de segmentación y detección: [Taha y Hanbury 2015](https://bmcmedimaging.biomedcentral.com/articles/10.1186/s12880-015-0068-x) y [Metrics Reloaded](https://pmc.ncbi.nlm.nih.gov/articles/PMC11182665/).
- Evaluación de líneas por buffer: [Wiedemann y Heipke 1997](https://www.unibw.de/visual-computing/publikationen-vortraege/publikationen-1/pdf-dateien-publikationen/isprs-1997-xxxii-part3-4w2.pdf). Exactitud posicional al 95 %: [NSSDA](https://www.fgdc.gov/standards/projects/accuracy/part3/chapter3).
- Fuego activo con Sentinel-2: [Hu et al. 2021](https://doi.org/10.1016/j.jag.2021.102347). Geometría de Sentinel-2 L1C: [Collection-1](https://sentinels.copernicus.eu/sentinel-data-access/sentinel-products/sentinel-2-data-products/collection-1-level-1c).
- Tiempo de inferencia de una U-Net: [Knopp et al. 2020](https://www.mdpi.com/2072-4292/12/15/2422). CRS por defecto del WMS de Copernicus: [documentación](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/OGC/WMS.html).
- Datos locales: `data/external/ems-emsr900/` (GeoJSON, XML ISO 19115, tablas de fuentes y mapas PDF de EMSR900).
