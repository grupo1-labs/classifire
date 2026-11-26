# Temperatura e intensidad del fuego con SWIR (R03)

R03. Investigación del 10 oct 2026. Prototipo, pruebas, resultados y figuras en [`research/prototipos/r3-intensidad/`](../prototipos/r3-intensidad/).

**Pregunta.** ¿Podemos estimar la temperatura del frente y la fracción ardiendo de cada píxel (o una intensidad relativa) con B11 y B12?

## En corto

- **Con bandas (escenarios 3–4), sí, pero solo en una minoría de píxeles.** La inversión bibanda de Dozier con B11 y B12 da temperatura y fracción efectiva ardiendo en el **7–19 % de todos los píxeles de fuego válidos** (1501/21.027, 456/5195 y 1650/8830). En el resto puede faltar fondo, saturar B12 (a veces también B11) o quedar B11 sin emisión medible. Solo caben cotas donde hay fondo.
  - **Temperatura medida**: mediana de 1020–1150 K según la pasada (P25–P75 ≈ 915–1300 K), la de una llama. La dispersión por error de fondo es de ±60–85 K por píxel; no incluye el error del modelo.
  - **Sesgo de selección**: con el ruido mediano de estas escenas, la ventana de medida se abre hacia **696–764 K**. No es un umbral universal: con otro fondo cambia. La brasa fría queda mal representada.
  - **Potencia radiativa (FRP) que ve el SWIR**: el 24 jul, **1,34 GW de mínima condicional** y ~2,95 GW estimados; el 26 jul (S2A), 0,89 y ~1,53 GW. Son sumas parciales bajo el modelo, no un intervalo de confianza. El 78–87 % de la estimada está en píxeles saturados y depende de la temperatura supuesta (±100 K la mueven entre −20 % y +50 %).
  - **Falta fondo** en 6033 de los 21.027 píxeles del 24 jul (29 %), incluidos 3400 saturados en B12. Su potencia no está en esas sumas. Un diagnóstico con fondo y T supuestos estima otros **1,80 GW**, de ellos 1,62 GW en los saturados; no son potencia medida (§4).
- **Frente a un sensor independiente, Sentinel-2 se queda corto en valor absoluto y mantiene una correlación espacial positiva.**
  - Sin cuenta, SLSTR (Sentinel-3) y MTG-FCI miden **~10 GW el 24 jul** (a las 10:56 y 11:18 UTC; Sentinel-2 pasó a las 11:20) y SLSTR **2,7 GW el 26 jul** (10:43).
  - Sentinel-2 ve el **29 % y el 57 %** de esa potencia con la estimada, y el 13 % y el 33 % con la mínima condicional. El déficit está en las celdas más potentes: en las de más de 500 MW ve el 14–19 %. **La FRP de Sentinel-2 es parcial; solo es una cota bajo los supuestos de fondo y emisión.**
  - **El orden espacial sí cuadra**: en celdas de 3 km, Spearman 0,66–0,81 entre la FRP de Sentinel-2 y la de SLSTR, y 0,70–0,83 con el recuento de 255 del PNG. Hay solo 13–41 celdas por contraste; los intervalos son amplios (§5).
- **El método es coherente consigo mismo.**
  - Las dos pasadas del 26 jul, separadas 10 minutos, dan la misma FRP por grupo de fuego (mediana del cociente 1,04, Spearman 0,91), y su cota total difiere un 7 %.
  - El L2A sirve: da la misma T (mediana ±5 K) y un 11–16 % más de FRP que el L1C. Sin las máscaras de saturación del L1C, tratar como saturado ρ ≥ 1,0 cambia la FRP estimada en **−3 a +13 %**, y la mínima condicional entre +11 y +16 %. La recuperación del 90–97 % se midió solo donde hay fondo.
  - Coste del camino de la aplicación (solo L2A): **~3,5 s por escena**.
- **Con los PNG (escenario 1) no hay temperatura, porque no viene B11. Sí hay una intensidad relativa útil en estos datos**:
  - **Tres clases** por el valor de B12 en la SWIR por defecto de Copernicus Browser: baja (ρ < 0,37), media (0,37–0,79) y alta (255, ρ ≥ 0,79). Su FRP mediana por píxel de 20 m es de ~0,015, ~0,045 y ~0,2 MW. **La clase alta reúne el 86–95 % de la FRP parcial estimada con Sentinel-2** (el 77 % en la exportación real a ~68 m/px). No es una fracción medida de la potencia total del incendio.
  - **Por grupo de fuego, contar los píxeles en 255 ordena los frentes por potencia** (Spearman 0,89–0,97), también a los ~60 m/px de la descarga por defecto. En la exportación real del 24 jul da 0,92 frente a la FRP del propio Sentinel-2.
  - Con la FRP media de cada clase calibrada en otra pasada, el total sale a ×1,1–1,4 de la FRP de Sentinel-2 y a ×0,4–0,6 de la de SLSTR: **orden de magnitud**.
  - **En JPEG no sirve** (Spearman 0,02–0,88; la clase alta casi desaparece). Solo el tamaño del grupo ordena algo.
  - **La relación R/G de la SWIR no sirve** como intensidad (Spearman 0,26–0,45 por píxel, frente a 0,78–0,83 del propio B12).
- **El L1C se baja sin cuenta** de Earth Search (AWS) y trae lo que la física necesita: la máscara de saturación del sensor, sus ganancias y la respuesta espectral de cada banda.
- **No hay un método publicado** de temperatura con B11/B12 de Sentinel-2 para incendios forestales (búsqueda de 2019–2026). Lo más cercano: Massimetti et al. (2020), que en volcanes descartan la radiancia por la saturación y usan el número de píxeles calientes (R² > 0,8 frente a la potencia de MODIS), y la inversión en SWIR hiperespectral de Dennison y Matheson (2011), válida por encima de ~800 K. El prototipo es, por tanto, una adaptación propia.
- **B8A no sirve como tercera banda**: solo 2–3 píxeles por pasada tienen emisión visible en el NIR.

![Un frente del 26 jul: qué se puede medir y la FRP por píxel](../prototipos/r3-intensidad/figuras/mapa_frente.jpg)

## 1. La física con dos bandas

**Modelo** (Dozier, 1981). Un píxel con fuego mide, en radiancia,

L(banda) = L_fondo(banda) + τ↑(banda) · p · B_banda(T)

- L_fondo: lo que mediría sin fuego, es decir, el sol reflejado más la atmósfera. Se estima con los vecinos. A ~300 K la emisión del suelo en el SWIR es despreciable.
- p: fracción efectiva del píxel, p_geométrica·ε_SWIR. Solo equivale a fracción geométrica si ε = 1.
- B_banda(T): Planck promediada con la respuesta espectral de la banda.
- τ↑: transmitancia de la atmósfera hacia arriba.

Con τ conocida y la misma emisividad en B11 y B12, el cociente de los excesos corregidos por τ solo depende de T. Con T, p sale de ΔL12. La potencia es **FRP = p · A · σ · T⁴**, con A = 400 m², **solo bajo la aproximación de cuerpo gris**: ε_SWIR debe coincidir con la emisividad integrada de la emisión. Si no coincide, hace falta el factor ε_integrada/ε_SWIR; si difiere entre las dos bandas, también cambia T. La cancelación de ε no es general (Fisher y Wooster, 2018, ecuaciones 1–4). Código y pruebas en [`intensidad.py`](../prototipos/r3-intensidad/intensidad.py) y [`test_intensidad.py`](../prototipos/r3-intensidad/test_intensidad.py).

**Cuánto brilla el fuego en cada banda** (respuesta espectral real de S2A, del metadato del L1C; ρ es la reflectancia aparente que añade un 1 % del píxel ardiendo, el 26 jul a las 11:20):

| T | B11 (W·m⁻²·sr⁻¹·µm⁻¹) | B12 | ρ añadida en B8A / B11 / B12 por un 1 % | Cociente B12/B11 | FRP de un 1 % de 20 m |
|---|---|---|---|---|---|
| 600 K | 3,9 | 43 | 0 / 0,001 / 0,018 | 11,2 | 0,03 MW |
| 800 K | 158 | 653 | 0 / 0,023 / 0,27 | 4,1 | 0,09 MW |
| 1000 K | 1462 | 3344 | 0,001 / 0,21 / **1,40** | 2,3 | 0,23 MW |
| 1200 K | 6457 | 9963 | 0,009 / 0,94 / 4,18 | 1,5 | 0,47 MW |

- **Hacia un 1 % del píxel (4 m²) a 1000 K satura B12**, cuyo techo está en ρ_TOA ≈ 1,44–1,61 según el satélite (§2). Hu et al. (2021) hablan de ~1 m² de llama. Los frentes de un incendio grande lo saturan casi en continuo.
- **El NIR no ve la llama**: a 1000 K, un 1 % del píxel añade 0,001 en B8A, muy por debajo del ruido del fondo (σ ≈ 0,02–0,03). Hace falta más de 1200 K y fracciones grandes.
- **El cociente baja deprisa con T** (11 a 600 K, 2,3 a 1000 K), y eso es lo que hace posible medir T.
- **Con una sola banda, la FRP depende mucho de la T supuesta**: con ΔL fijo, la sensibilidad local es aproximadamente T⁻⁵ en B11 y T⁻²·⁶ en B12 alrededor de 1000 K. Evaluar B11 a 900 y 1100 K da **+77 % y −35 % de FRP**, respectivamente, frente a 1000 K; un cambio de ±10 % no es simétrico. El método de radiancia del infrarrojo medio (MODIS, SLSTR) evita esto porque a ~4 µm la radiancia crece casi como T⁴.

**La ventana de medida.** Dozier necesita que B11 vea la emisión (ΔL11 > 3σ del fondo) y que B12 no sature. Las dos condiciones acotan p por abajo y por arriba:

![Ventana de la inversión bibanda](../prototipos/r3-intensidad/figuras/ventana_dozier.png)

| T | p mínima (B11 a 3σ) | p máxima (B12 satura) |
|---|---|---|
| 800 K | 3,7–4,6 % | 5,1–5,8 % |
| 900 K | 1,1–1,3 % | 2,1–2,3 % |
| 1000 K | 0,40–0,49 % | 0,99–1,13 % |
| 1200 K | 0,09–0,11 % | 0,33–0,38 % |

Rangos de las tres pasadas, con el ruido de fondo mediano de cada una, τ↑ de cada banda y el techo nominal de 12 bits (§2). Las curvas usan p_min = 3σ11/(τ11·B11) y p_max = (L_sat12−L_fondo12)/(τ12·B12). La ventana **se cierra por debajo de 696 K (S2A), 741 K (S2B) y 764 K (S2C)**. Estos cruces cambian con el ruido local y con el techo adoptado. Hay dos consecuencias:

1. **Solo se mide la llama.** La distribución de T de los píxeles medidos está truncada por abajo, así que su mediana describe a esos píxeles, no al incendio. Coincide con Dennison y Matheson (2011): en SWIR, la T de un solo componente es coherente por encima de ~800 K y no vale para la brasa.
2. **La mayoría de los píxeles de fuego queda fuera**: o arden demasiado (B12 satura) o demasiado poco o demasiado frío (B11 no ve nada).

## 2. Datos: el L1C y la saturación del sensor

- **Descarga** con [`descargar_l1c.py`](../prototipos/r3-intensidad/descargar_l1c.py). Earth Search apunta a `s3://sentinel-s2-l1c`, que hoy se lee por HTTPS sin cuenta (comprobado el 10 oct 2026; también está en el bucket público de Google Cloud).
  - Baja solo la tesela 30TUK, donde cae todo el fuego, con B8A, B11, B12, sus máscaras de calidad y los dos XML de metadatos: ~105 MB y ~25 s por pasada.
  - Recorta a la misma malla de 20 m que nuestras `bandas.tif` (desfase entero de 190 filas y 1695 columnas), así que L1C y L2A se comparan píxel a píxel.
  - No hizo falta tocar `scripts/descargar_escenas.py`: no sabe bajar las máscaras ni la respuesta espectral, y bajaría ~20 veces más datos.
- **Constantes por pasada**, del metadato del producto:

  | Pasada | Hora (UTC) | Cénit solar | Vista (tesela) | E0 B11 / B12 | U |
  |---|---|---|---|---|---|
  | 24 jul S2C | 11:20:09 | 24,7° | 4,4° desde el OSO | 246,31 / 86,94 | 0,9685 |
  | 26 jul S2B | 11:10:11 | 26,3° | 10,3° desde el ESE | 247,08 / 87,75 | 0,9688 |
  | 26 jul S2A | 11:20:25 | 25,0° | 4,4° desde el OSO | 245,59 / 85,25 | 0,9688 |

- **Cómo se marca la saturación.**
  - El L1C declara 65535 como valor especial "SATURATED", pero no lo usa: no hay ningún 65535.
  - La que vale es la **capa 8 de `MSK_QUALIT` (saturado en L1A)**. Dentro de la muestra con fondo marca 7437/2082/3549 píxeles de fuego en B12, 2028/291/443 en B11 y 6/2/8 en B8A. Fuera de esa muestra quedan otros 3400/61/25 saturados en B12.
  - **El remuestreo del L1C reparte la saturación.** Hay píxeles marcados con ρ_TOA de solo 0,43, porque mezclan muestras saturadas con vecinas. Por eso en un píxel saturado el valor es solo una cota inferior, y no hay un valor de saturación limpio.
  - **El techo nominal usado en el prototipo** es 4095/PHYSICAL_GAINS. No está demostrado como techo exacto de cada píxel L1C: la especificación da para L1B L = (DN + RADIO_ADD_OFFSET)/PHYSICAL_GAINS, y aquí no se dispone del offset ni de la radiometría L1B anterior al remuestreo. Las cifras siguientes son aproximaciones, contrastadas con los máximos locales:
    - B12: 35,2 / 37,7 / 38,5 W·m⁻²·sr⁻¹·µm⁻¹ en S2C / S2B / S2A (ρ_TOA 1,44 / 1,55 / 1,61);
    - B11: 101 / 110 / 116 (ρ_TOA 1,46 / 1,61 / 1,69).
  - El máximo de los píxeles marcados llega a ese techo sin pasarlo (B12: 1,38 / 1,47 / 1,61), pero su mediana es 1,07–1,23, por la mezcla del remuestreo. S2C satura antes por tener más ganancia.
  - La Lmax que documenta ESA (B12 24,6; B11 69,8) es el rango especificado, no el techo. Hu et al. (2021) la usan como si lo fuera.
  - En el L2A no hay marca (Sen2Cor no usa la clase SCL 1 para estos píxeles). La saturación queda como mesetas difusas en ρ_BOA ≈ 1,22–1,25 y 1,52–1,57.
- **Transmitancia.** Un ajuste ρ_TOA = a + b·ρ_BOA en suelo y vegetación limpios da b = 0,86–0,90 (B11) y 0,80–0,86 (B12). Separando el camino de subida, τ↑ = 0,93–0,95 (B11) y 0,90–0,93 (B12).

## 3. Método del prototipo

[`analisis.py`](../prototipos/r3-intensidad/analisis.py), por cada pasada:

1. **Fuego**: la regla del benchmark (R01) sobre L2A, con los saturados del sensor como semilla.
2. **Fondo de cada píxel**: media y desviación típica de los vecinos válidos, sin fuego ni saturación a 2 px y sin agua. **No hay exclusión específica de nubes ni humo**; el SCL admite aquí todas las clases salvo 0 y 6. Se toma la ventana más pequeña, de 7 a 31 px, con al menos 8 vecinos y un 25 % de limpios sobre w². En los bordes no se inventan vecinos: los de fuera no cuentan, pero el denominador de ese 25 % sigue siendo w². Es una adaptación contextual, no una copia exacta de MODIS/SLSTR. Con frentes de 100–200 m de ancho, el 45–66 % de los píxeles necesita ventanas de 15–31 px.
3. **Exceso emitido** ΔL = (ρ − ρ_fondo) · E0·U·cos θs/π, en radiancia del techo de la atmósfera, corregido con τ↑.
4. **Qué se puede medir** en cada píxel. "Ve" una banda si ΔL > 3σ del fondo:

   | Categoría | Qué da |
   |---|---|
   | Dozier (B11 y B12 válidos, sin saturar) | T, p y FRP |
   | B12 saturado, B11 válido | T ≤ T(cociente); mínima de T⁴/B11 hasta esa T; estimada con la T de referencia acotada |
   | B11 saturado | ΔL11 es cota baja; mínima de T⁴/B11 en 400–2500 K; estimada con la T de referencia |
   | Solo B12 (B11 en el ruido) | T por debajo de la del cociente con 3σ; FRP con B12 entre esa T y la de referencia |
   | B12 saturado, B11 en el ruido | Solo una cota baja |
   | Sin emisión medible | Nada (la regla marcó fuego, pero B12 no pasa de 3σ sobre el fondo) |

5. **T de referencia** para los píxeles sin Dozier: la mediana de las T de Dozier de su grupo de fuego (con al menos 5), o la de la escena. Las dos pasadas del 26 jul solo cuadran con la T del grupo (§5).

   La inversión rechaza cocientes fuera de 400–2500 K y fracciones efectivas fuera de 0 < p ≤ 1. El mínimo de T⁴/B(T) está hacia 2280 K en B11 y 1675 K en B12; usar siempre la T máxima como mínima FRP era incorrecto. Todas las cotas son condicionales al fondo, τ, la emisión de cuerpo gris y la señal tomada como cota.

6. **Incertidumbre**: 200 sorteos del error de fondo, gaussianos con la correlación medida entre B11 y B12 (0,93–0,94), independientes entre píxeles o comunes a todos.

## 4. Resultados

| Pasada | Fuego total / con fondo | Dozier válido (% del total) | T de Dozier P25 / P50 / P75 | Llama por píxel (mediana) | FRP medida con Dozier | FRP mínima | FRP estimada | Estimada con T ±100 K |
|---|---|---|---|---|---|---|---|---|
| 24 jul S2C | 21.027 / 14.994 | 1501 (7,1 %) | 956 / 1073 / 1272 K | 0,95 m² | 130 MW | **1336 MW** | **2947 MW** | 2247–4456 MW |
| 26 jul S2B (solo el este) | 5195 / 5003 | 456 (8,8 %) | 998 / 1149 / 1301 K | 0,69 m² | 38 MW | 456 MW | 776 MW | 639–1062 MW |
| 26 jul S2A | 8830 / 8678 | 1650 (18,7 %) | 915 / 1021 / 1189 K | 1,37 m² | 169 MW | **894 MW** | **1531 MW** | 1229–2260 MW |

- **Cobertura omitida.** Sin fondo quedan 6033 / 192 / 152 píxeles (29 % / 3,7 % / 1,7 %), con 3400 / 61 / 25 saturados en B12. No tienen FRP, no FRP cero. En el 24 jul, el diagnóstico de `revision.py` les asigna el fondo y la dispersión medianos de los píxeles con fondo de su mismo grupo, y conserva la T de referencia del grupo (mediana de 1019 K en los omitidos). Aplicando las mismas categorías, estima **1796 MW omitidos**, incluidos **1621 MW en los 3400 saturados de B12**; con T_ref ±100 K salen 1329–2832 MW. La mínima también condicional a ese fondo supuesto es 720 MW. Sumar el diagnóstico daría 4743 MW estimados, pero **no se incorpora a la tabla ni a los contrastes**: falta validar ese fondo. En las otras pasadas el mismo diagnóstico da 24 y 15 MW. Para F3 queda ampliar la ventana o validar un predictor del fondo; aquí se conserva el método de 7–31 px.
- **Recálculo independiente del 24 jul.** Imágenes integrales para el fondo y Planck en SI, sin llamar a `fondo`, `invertir` ni `frp_por_categoria` para los píxeles de la tabla: 129,990 MW de Dozier, 1335,952 MW de mínima condicional y 2946,734 MW estimados. Lo reproduce `revision.py`.
- **Píxeles por categoría**, solo con fondo (24 jul / 26 jul S2B / 26 jul S2A):
  - Candidatos a Dozier: 1545 / 460 / 1672; 44 / 4 / 22 tienen cociente fuera del dominio y no producen T ni FRP.
  - B12 saturado con B11 válido: 4036 / 1386 / 2585.
  - B11 saturado: 2028 / 291 / 443.
  - Solo B12: 4709 / 1914 / 2899.
  - B12 saturado con B11 en el ruido: 1376 / 406 / 523.
  - Sin emisión medible: 1300 / 546 / 556.
- **De dónde sale la FRP estimada**: el 4–11 % de los píxeles de Dozier, el 78–87 % de los saturados y el 8–14 % de los de "solo B12".
- **La T alta del P95 (1600–1840 K) es ruido.** Aparece en los píxeles con poca señal en B11: con SNR 3–5, el P95 es 1570–1720 K. En S2A, los 40 píxeles con SNR ≥ 10 y lejos de saturados tienen una mediana de 930–960 K. Estar al lado de un píxel saturado apenas mueve la mediana (+4 a +34 K).
- **Fracción ardiendo**: mediana del 0,2–0,3 % del píxel (0,7–1,4 m² de llama efectiva en 400 m²), con P95 del 1–2 %.
- **Potencia por metro de frente.** Dividiendo la FRP estimada de cada pasada por su longitud de esqueleto salen **39–45 kW/m en la suma de potencia dividida por la longitud total** (65,596 km / 20,136 km / 38,861 km de esqueleto en S2C / S2B / S2A). Se suman enlaces de 20 m y 20√2 m del esqueleto de la máscara de fuego, sin dilatarla ni duplicar diagonales en esquinas; `revision.py` fija esta convención. Los 15–120 kW/m por grupo de la versión inicial no tenían cálculo guardado y no se usan aquí. Con una fracción radiativa de 0,15–0,20 ([Johnston et al., 2017](https://publish.csiro.au/wf/WF16178)), equivale a ~190–300 kW/m con esa fracción radiativa supuesta. Es potencia radiativa por longitud convertida a una aproximación de Byram, no una medida de combustible consumido ni de velocidad del frente.
  - **Es una aproximación parcial y condicional**: los frentes más intensos saturan, la brasa no entra (§5) y el esqueleto mezcla cabeza, flancos y cola.
  - Encaja con R02, que midió frentes casi parados el 26 jul a esa hora.
  - Con la FRP de SLSTR (§5), la media sube a ~154 kW/m el 24 jul y a ~69 kW/m el 26 jul S2A: ~770–1030 y ~345–460 kW/m de Byram supuesto. Sigue siendo una media de cabezas, flancos y colas.
  - Como referencia operativa, las fuentes sitúan el límite del ataque directo con medios de tierra en ~800–1000 kW/m, y el de los medios aéreos en ~4000 kW/m ([informe del Parlamento australiano](https://aphref.aph.gov.au/house/committee/bushfires/inquiry/report/chapter3.pdf), [Curious, Australian Academy of Science](https://curious.science.org.au/node/836)). No se puede decir con Sentinel-2 en qué lado quedaba un frente saturado.

## 5. Contrastes y sensibilidad

- **Error de fondo** (Montecarlo): ±60–85 K y ±11–13 % de FRP por píxel. Con errores independientes, los P16/P50/P84 de la suma son 136,8/138,3/140,1 MW (24 jul), 39,9/40,7/41,6 MW (S2B) y 177,1/179,0/180,8 MW (S2A). No están centrados en las sumas sin perturbar (130/38/169 MW): la inversión y el descarte de resultados fuera del dominio introducen selección. No son una garantía de ±2–4 % respecto a la potencia verdadera. Con errores comunes a todos los píxeles el intervalo es más amplio (entre −9 % y +19 %).
- **Sensibilidad del total estimado**:
  - Umbral de 2σ en vez de 3σ: **+5–9 %**. El umbral se aplica tanto a la clasificación como a la cota del cociente; antes esta última seguía usando 3σ.
  - Sin corregir τ↑: −6 a −9 %.
  - **T de referencia ±100 K: −18 a −24 % / +37 a +51 %.**
  - T de referencia de toda la escena en vez de la del grupo: entre −10 % y +12 %.
- **L2A frente a L1C** en los mismos píxeles de Dozier:
  - La T cuadra (mediana de la diferencia −5 a +2 K; P5–P95 de −96 a +46 K).
  - La FRP sale un **11–16 % más alta** en L2A. Es compatible con la aproximación: Sen2Cor corrige luz solar que recorre bajada y subida, mientras la emisión solo sube. Multiplicar BOA por E0·U·cos θs/π produce una radiancia equivalente, no la radiancia TOA. En el ensayo L2A se usa τ = 1; dividir además por τ↑ duplicaría parte de la corrección. El sesgo observado no valida esa aproximación fuera de estas escenas.

  ![L2A frente a L1C y las dos pasadas del 26 jul](../prototipos/r3-intensidad/figuras/contrastes.png)

- **Saturación sin el L1C** (lo que tendría la aplicación con bandas L2A). Umbral en ρ_BOA de B11 y B12:

  | Regla | Saturados de B12 recuperados | Precisión | FRP estimada / mínima frente al L1C con máscaras |
  |---|---|---|---|
  | ρ ≥ 0,8 y 1 px alrededor | 100 % | 48–61 % | Se pierde casi todo Dozier (28–210 px); −25 a −6 % / 0 a +5 % |
  | ρ ≥ 0,8 | 97–99 % | 72–83 % | −12 a +6 % / +11 a +15 % |
  | **ρ ≥ 1,0** | **90–97 %** | **85–94 %** | **−3 a +13 % / +11 a +16 %** |
  | ρ ≥ 1,2 | 59–88 % | 95–99 % | −13 a +14 % / +4 a +16 % |

  Con ρ ≥ 1,0 se conserva el 70–100 % de los píxeles de Dozier (1586/317/1404, frente a 1545/460/1672), y la T mediana se mueve +2 a +39 K.
- **Las dos pasadas del 26 jul** (S2B a las 11:10, S2A a las 11:20, en la zona común):
  - FRP mínima condicional de 456 y 426 MW (−7 %); estimada de 776 y 677 MW (−13 %).
  - T de Dozier: 998 / 1149 / 1301 K frente a 993 / 1125 / 1290 K.
  - En los 14 grupos de más de 5 MW, el cociente S2A/S2B tiene mediana 1,04 (IQR 0,92–1,12) y el orden se mantiene (Spearman 0,91).
  - La diferencia total encaja con R02 (S2A ve el fuego algo más débil, quizá por la geometría de vista). Responde a su pregunta 4:
    - Con las máscaras del sensor, los saturados de B12 en la zona común bajan un 10 % (de 2082 a 1884). El −30 % de R02 contaba ρ_BOA > 1,5 en los 16 grupos mayores.
    - En potencia, la diferencia se queda en un −7 % de FRP mínima y en ±10 % por grupo. Se pueden comparar intensidades entre pasadas, con ese margen.
  - Con la T de referencia de toda la escena, la estimada de S2A salía un 23 % por encima de la de S2B. Por eso se usa la T del grupo.
- **Píxeles mixtos** (llama y brasa en el mismo píxel). Inversión de una sola temperatura sobre píxeles sintéticos:

  | Área de brasa / área de llama | 0 | 1 | 3 | 10 | 30 |
  |---|---|---|---|---|---|
  | T devuelta (llama 1100 K, brasa 650 K) | 1100 K | 1094 K | 1082 K | 1044 K | 968 K |
  | FRP devuelta / real | 1,00 | 0,92 | 0,79 | 0,58 | 0,43 |
  | FRP devuelta / real (llama 1200 K, brasa 750 K) | 1,00 | 0,92 | 0,81 | 0,65 | 0,60 |

  La inversión devuelve casi la T de la llama y **se deja la potencia de la brasa**: hasta un 40–57 % cuando la brasa domina. Es otra razón para leer las cifras como suelo.
- **Lo que dice la literatura de la precisión**:
  - El método bibanda clásico da ±100 K y ±50 % en la fracción (1σ) por encima de un 0,5 % de píxel (Giglio y Kendall, 2001, en MIR/TIR). Nuestros ±60–85 K por fondo no incluyen el error del modelo.
  - Con OLI de noche y varias bandas SWIR, la T cae a menos de 60 K de los termopares, pero el área sale muy por debajo de la real (Kato et al., 2018): p es un área efectiva, no la superficie en llamas.
  - El FRP con una sola banda SWIR solo está validado en antorchas de gas a 1600–2200 K (Fisher y Wooster, 2018). Con incendios de 650–1300 K, la dependencia con T lo invalida, como mide la §1.
- **Cierre con B8A**: solo 2–3 píxeles por pasada tienen emisión predicha en B8A por encima de 3σ. En el resto, el exceso observado queda bajo 3σ en el 96–98 %, como se espera. No hay señal para contrastar.
- **Contraste externo: FRP del infrarrojo medio (MWIR).** A ~4 µm la radiancia crece casi como T⁴, así que estos sensores miden la potencia sin suponer T, y no saturan a estos niveles.
  - **Datos, sin cuenta** ([`frp_externa.py`](../prototipos/r3-intensidad/frp_externa.py), ~10 s):
    - SLSTR NTC de Sentinel-3 (píxeles de 1 km) desde Planetary Computer, con su firma anónima;
    - MTG-FCI (cada 10 min) desde el WMS de EUMETView (`mtg_fd:frp`).
    - El producto oficial de SLSTR en el Copernicus Data Space pide cuenta, y FIRMS pide clave.

    | Día | Fuente y hora (UTC) | FRP en la zona | Sentinel-2: estimada / mínima | Proporción |
    |---|---|---|---|---|
    | 24 jul | SLSTR S3B, 10:56 (24 min antes) | 10,1 GW (58 px) | 2,9 / 1,34 GW (11:20) | 29 % / 13 % |
    | 24 jul | MTG-FCI, 11:18:41 (1,5 min antes) | 9,9 GW (55 px) | 2,9 / 1,34 GW | 30 % / 13 % |
    | 26 jul | SLSTR S3A, 10:43 (38 min antes de S2A) | 2,7 GW (57 px) | 1,5 / 0,89 GW (S2A) | 57 % / 33 % |
    | 26 jul | SLSTR S3A en la franja de S2B (27 min antes) | 1,6 GW | 0,8 / 0,46 GW (S2B) | 50 % / 29 % |

  - SLSTR y MTG coinciden a un 2 % el 24 jul. El 26 jul, MTG da 4–6 veces menos que SLSTR y VIIRS (0,7 GW), así que ese día no sirve de referencia. También se consultaron, sin cuenta, Terra, VIIRS y MSG, pero quedan a 50 min o más de Sentinel-2 o tienen píxel grueso, y no entran en el prototipo.
  - **Por celdas de 3 km** (frente a SLSTR):
    - El orden coincide: Spearman 0,81 (24 jul), 0,66 (26 jul, S2A) y 0,78 (26 jul, S2B) con la FRP de Sentinel-2, y 0,82 / 0,70 / 0,83 con el número de 255 del PNG. Con MTG, de píxel más grueso (~3 km a 47° de vista), el 24 jul da 0,51.
    - Se usaron **36 celdas** el 24 jul, **41** el 26 jul S2A y solo **13 celdas** en S2B (26/26/9 con detección en ambos sensores). IC95 de Spearman por 10.000 remuestreos de pares: **0,65–0,90 / 0,43–0,81 / 0,39–0,96**; para los 255: **0,65–0,90 / 0,48–0,84 / 0,49–0,97**. Son intervalos descriptivos condicionados a independencia entre celdas; no incorporan autocorrelación espacial, desfase temporal ni error radiométrico. La malla se ancla en la esquina superior izquierda, agrega por centro del píxel externo y exige ≥90 % de cobertura S2; no corrige los 24–38 min de desfase.
    - **El déficit crece con la potencia de la celda**: Sentinel-2 ve el 43–90 % en las celdas de hasta 100 MW y el 14–19 % en las de más de 500 MW, que el 24 jul son el 72 % de la FRP de SLSTR. Ahí B12 y B11 saturan, y la parte saturada se ha contado con su cota.
    - Casi no hay FRP de SLSTR fuera del fuego que ve Sentinel-2 (32 MW el 24 jul, 9 MW el 26 jul). El déficit no viene de fuegos que Sentinel-2 no ve, sino de cuánto arde dentro de los que sí ve.

  ![Sentinel-2 frente a SLSTR en celdas de 3 km](../prototipos/r3-intensidad/figuras/externo.png)

  - **Lectura**: el SWIR de Sentinel-2 mide bien dónde y cuánto, en relativo, arde la llama que no satura. Por arriba se le escapa la parte intensa (saturación) y por abajo la brasa (§5, píxeles mixtos). Para una cifra absoluta en MW, la referencia es el MWIR.

## 6. Escenario 1: qué se puede decir desde los PNG

En los PNG no viene B11, así que **no hay temperatura ni fracción**. Lo que queda es B12 (y B8A) en la SWIR por defecto de Copernicus Browser (`hcv`, R01): fina hasta ρ = 0,368 (DN 234), en escalones de 0,021 hasta 0,79 y una cota a partir de ahí (DN 255).

Se simuló ese PNG desde el L2A, se invirtió con `render.inv_hcv` y se comparó con la FRP de la §4 (L1C), píxel a píxel y por grupo de fuego. También en las dos degradaciones de la descarga real (R01): submuestreo por vecino más próximo a 60 m y JPEG de calidad 92 con 4:2:0.

| Clase (B12 en el PNG) | Píxeles (24 jul / 26 jul S2A) | FRP por píxel de 20 m: P25 / P50 / P75 | Parte de la FRP total |
|---|---|---|---|
| baja: ρ < 0,368 (DN ≤ 234) | 1612 / 674 | 0,010–0,014 / **0,014–0,017** / 0,019–0,021 MW | 0,1–0,4 % |
| media: 0,368–0,79 (DN 235–254) | 6629 / 3267 | 0,03 / **0,04–0,05** / 0,06–0,07 MW | 7–10 % |
| **alta: 255** (ρ ≥ 0,79) | 12.967 / 5100 | 0,12–0,13 / **0,18–0,20** / 0,29–0,38 MW | **89–92 %** |

![Clases del PNG frente a la FRP](../prototipos/r3-intensidad/figuras/escenario_1.png)

- **Las clases separan la intensidad**: hay un factor de ~3–4 entre cada una y la siguiente, y la clase alta (255) concentra casi toda la potencia. Valores casi iguales en las tres pasadas.
- **Por grupo de fuego, el número de píxeles en 255 ordena los grupos por potencia**:

  | Variante | Spearman con nº de 255 | Con nº de píxeles | Con la suma del exceso de B12 |
  |---|---|---|---|
  | PNG a 20 m | 0,90–0,97 | 0,87–0,88 | 0,92–0,98 |
  | PNG a 60 m (descarga por defecto) | 0,89–0,93 | 0,71–0,90 | 0,88–0,93 |
  | JPEG 92 a 60 m | **0,02–0,88** | 0,74–0,96 | 0,52–0,94 |

  Píxel a píxel, el propio valor de B12 ordena la FRP con Spearman 0,78–0,83 (a 20 y 60 m); el exceso sobre el fondo, con 0,66–0,74. **La relación R/G de la SWIR (B12/B8A), que se proponía al empezar, ordena mal (0,26–0,45)**: refleja sobre todo el NIR del fondo, vegetación o quemado, no la llama. La clase sirve para mapas y el recuento para ordenar frentes.
- **FRP aproximada desde el PNG.** Se multiplica la FRP media por píxel de cada clase en una pasada (baja 0,016–0,019; media 0,042–0,056; alta 0,25–0,31 MW por píxel de 20 m) por los píxeles de cada clase de la otra, escalados a su área.
  - Del 24 jul al 26 jul: ×1,14 (20 m) y ×1,08 (60 m).
  - Del 26 jul al 24 jul: ×1,36 y ×1,34.
  - Es un orden de magnitud. Hereda además la incertidumbre de la propia referencia (§4) y necesita la escala (R07). Frente a SLSTR, esa FRP del PNG sale a ×0,4 (24 jul) y ×0,6 (26 jul).
- **En JPEG no sirve.** La compresión baja los 255 del canal rojo: la clase alta pasa del 89 % de la potencia al 3–17 %, y el total sale a ×0,1–0,5. Solo el tamaño del grupo conserva algo de orden. Es lo que anticipaba R01 para la regla de fuego.
- **Comprobado con la exportación real del 24 jul** (R12: SWIR analítica en PNG, 1250 × 767 px, ~68 m/px). Para compararla, la FRP del L1C se sumó dentro de cada píxel de la exportación:
  - la zona de fuego del PNG, ampliada 1 píxel, recoge el **97 %** de la FRP;
  - la clase alta reúne el **77 %** de la potencia, la media el 17 % y la baja el 0,7 %. Es menos que en la simulación a 20 m, y la causa no está comprobada: cada píxel exportado suma la FRP de unos 12 de 20 m, y la exportación se parece más a una media de bloques de 3×3 que a una sola muestra de 20 m (R12, R01 §7);
  - por grupo de fuego (36 grupos), el orden se mantiene: **Spearman 0,92** con el número de 255 y **0,93** con el de píxeles.

## 7. Escenarios 3–4: receta para la aplicación con bandas

Con B11 y B12 en reflectancia L2A (por ejemplo, la descarga analítica de bandas en bruto de Copernicus Browser):

1. **Fuego** con la regla de R01 y **saturados** con ρ ≥ 1,0 en B11 o B12. Si llega el L1C con sus máscaras, mejor la capa 8 de `MSK_QUALIT`.
2. **Fondo** por ventanas crecientes (7–31 px) solo en el rectángulo del fuego, con `intensidad.fondo`.
3. **ΔL** en radiancia equivalente con E0, U y θs del producto; con L2A usar τ = 1 y declarar el sesgo observado en §5. Si no los tenemos, valen aproximaciones: E0 de B11 ≈ 246 y de B12 ≈ 86 W·m⁻²·µm⁻¹; U de la fecha; θs de la hora y el lugar.
4. **Categorías**, Dozier y cotas con `intensidad.clasificar`, `intensidad.invertir` y `frp_por_categoria`, con la T de referencia del grupo.
5. **Salida por grupo de fuego**: la mínima condicional y la FRP estimada en MW, con sus supuestos y el número de píxeles sin fondo, la T mediana de los píxeles medidos y cuántos se midieron, y el mapa de "qué se puede medir". Son sumas parciales, no un intervalo de confianza ni un suelo incondicional del total (§5). Si hay FRP del MWIR, el total sale de ahí, y Sentinel-2 lo reparte entre frentes.

Coste medido: **~3,5–3,8 s** en una escena de 3864 × 2564 px, casi todo en el fondo (2,7–2,9 s), más ~0,7 s de lectura. Cabe en el presupuesto de 10 s.

## 8. Recomendación

1. **F1 (escenario 1)**: añadir la **intensidad relativa en tres clases** a partir del B12 invertido del PNG, que es casi gratis una vez invertido el render (R01).
   - Por grupo: **ordenar los frentes por su número de píxeles en 255** ("los 5 frentes más intensos"). Está contrastado con un sensor independiente: Spearman 0,70–0,83 frente a SLSTR en celdas de 3 km. El 0,92 por grupos en la exportación real se calcula contra la FRP del propio Sentinel-2; es coherencia interna, no otra validación independiente.
   - Si llega en **JPEG**, no mostrar clases: solo el tamaño de los grupos, con baja confianza.
2. **No prometer temperatura desde los PNG.** Si se pregunta, la respuesta es física: falta B11, y B12 satura en cuanto arde en torno a un 1 % del píxel.
3. **La cifra absoluta en MW no debe salir de Sentinel-2.**
   - Si se permiten datos públicos (escenarios 2 y 4), se toma del infrarrojo medio: MTG-FCI cada 10 minutos por el WMS anónimo de EUMETView, o SLSTR. Hay que precalcularla para la demo sin conexión (`frp_externa.py`).
   - Sentinel-2 pone el dónde a 20 m y el reparto entre frentes.
   - Sin datos externos: en el escenario 1, solo clases y orden relativos; sin escala tampoco hay MW. En el escenario 3, dar la FRP parcial estimada y su mínima condicional, con la cobertura. No prometer "al menos X GW" como garantía independiente del fondo y del modelo.
4. **F3 (escenarios 3–4, con bandas)**: con el método de la §7, dar la T de la llama en los píxeles medibles como resumen ("~1000–1150 K donde se puede medir") y el mapa de "qué se puede medir", que explica por qué la FRP es un intervalo. No un mapa de T como si cubriera todo el fuego.
5. **Para la demo**: el mapa del principio, la ventana (§1) y el contraste con SLSTR (§5) cuentan la historia en tres imágenes. El mensaje honesto: "medimos la llama donde la física lo permite; el total lo da el infrarrojo medio, y coincidimos en dónde arde más".

## 9. Límites

- **Dos días y un incendio.** No hay verdad de campo de intensidad: la referencia independiente es el MWIR de SLSTR y MTG, que tiene sus propios errores (el ATBD de SLSTR asigna ~10 % a 1σ solo al coeficiente de aproximación de Planck; la incertidumbre total añade transmitancia, radiancia y fondo, ecuación 19).
- **El contraste externo** es de dos días, con 24–38 minutos de diferencia en SLSTR y píxeles de 1–3 km. Por eso se compara en celdas de 3 km, no píxel a píxel.
- **La parte estimada depende de la T supuesta** para los píxeles saturados: ±100 K la mueven entre −20 % y +50 %. La mínima depende también del fondo, del dominio y del modelo; no es una cota estadística. Ni la brasa ni la señal perdida por saturación ni los píxeles sin fondo están contabilizados por completo.
- **Modelo de una sola temperatura y cuerpo gris**, emisividad incluida en p y fondo homogéneo dentro de la ventana. La máscara del fondo no elimina específicamente humo ni nubes. Junto a embalses y bordes de cicatriz, el fondo es más incierto.
- **El remuestreo del L1C** mezcla saturados y vecinos. Los píxeles junto a saturados se usan igual; su T mediana apenas se desvía (+4 a +34 K).
- **La corrección de transmitancia es aproximada** (ajuste TOA–BOA de la escena y reparto por masas de aire): su efecto es del 6–9 %.
- **Los PNG del §6 son simulados** desde el L2A, a 20 o 60 m y con JPEG de Pillow. La descarga real pierde más (R01, §7).
- La potencia por metro de frente usa el esqueleto del grupo como longitud, que mezcla cabeza, flancos y cola.

## Reproducir

```bash
# 1. L1C de las tres pasadas (~1 min, ~300 MB, sin cuenta)
uv run research/prototipos/r3-intensidad/descargar_l1c.py \
    data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C \
    data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2B \
    data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A
# 2. FRP independiente del MWIR, sin cuenta (~10 s): SLSTR (Planetary Computer) y MTG-FCI (EUMETView)
uv run research/prototipos/r3-intensidad/frp_externa.py
# 3. Pruebas de física y revisión, con datos locales cuando estén disponibles
uv run --with pytest --with h5py --with-requirements research/prototipos/r3-intensidad/revision.py pytest research/prototipos/r3-intensidad
# 4. Análisis completo -> resultados.json (~1 min)
uv run research/prototipos/r3-intensidad/analisis.py
# 5. Recálculo independiente, cobertura omitida, intervalos y longitud del frente
uv run research/prototipos/r3-intensidad/revision.py
# 6. Figuras (~1 min)
uv run research/prototipos/r3-intensidad/figuras.py
```

## Fuentes

La literatura la recopiló un agente investigador el 10 oct 2026. Las cifras de saturación se comprobaron aquí, en los metadatos y en los datos. R15 contrastó las fuentes accesibles, separó supuestos de medidas y añadió el recálculo independiente. La revisión no volvió a descargar escenas. `revision.py` añade scikit-image para fijar la longitud del esqueleto; las pruebas usan h5py para comprobar valores de relleno de SLSTR.

- Constantes de Planck y Stefan–Boltzmann: [NIST, tabla CODATA](https://physics.nist.gov/cuu/Constants/Table/allascii.txt), contrastadas también derivándolas de h, c y k exactas del SI.
- Dozier, J. (1981). A method for satellite identification of surface temperature fields of subpixel resolution. *Remote Sensing of Environment* 11, 221–229. https://doi.org/10.1016/0034-4257(81)90021-3
- Giglio, L. y Kendall, J. D. (2001). Application of the Dozier retrieval to wildfire characterization - A sensitivity analysis. *Remote Sensing of Environment* 77(1), 34–49. Resumen: https://modarch.gsfc.nasa.gov/sci_team/pubs/abstract_new.php?id=03473
- Dennison, P. E. y Matheson, D. S. (2011). Comparison of fire temperature and fractional area modeled from SWIR, MIR, and TIR multispectral and SWIR hyperspectral airborne data. *Remote Sensing of Environment* 115, 876–886. https://content.csbs.utah.edu/~pdennison/reprints/denn/2011_Dennison_and_Matheson_RSE.pdf
- Massimetti, F. et al. (2020). Volcanic hot-spot detection using SENTINEL-2: a comparison with MODIS–MIROVA thermal data series. *Remote Sensing* 12(5), 820. https://www.mdpi.com/2072-4292/12/5/820
- Hu, X. et al. (2021). Sentinel-2 MSI data for active fire detection in major fire-prone biomes. *International Journal of Applied Earth Observation and Geoinformation* 101, 102347. https://doi.org/10.1016/j.jag.2021.102347
- Fisher, D. y Wooster, M. J. (2018). Shortwave IR adaption of the mid-infrared radiance method of fire radiative power (FRP) retrieval for assessing industrial gas flaring output. *Remote Sensing* 10(2), 305. https://www.mdpi.com/2072-4292/10/2/305
- Kato, S. et al. (2018). Simultaneous retrieval of temperature and area according to sub-pixel hotspots from nighttime Landsat 8 OLI data. *Remote Sensing of Environment* 204, 276–286. Resumen: https://modarch.gsfc.nasa.gov/sci_team/pubs/abstract_new.php?id=28687
- Johnston, J. M. et al. (2017). Direct estimation of Byram's fire intensity from infrared remote sensing imagery. *International Journal of Wildland Fire* 26(8), 668–684. https://publish.csiro.au/wf/WF16178
- Sentinel-2: Lmax por banda en la SentiWiki (https://sentiwiki.copernicus.eu/web/s2-mission). Máscara `MSK_QUALIT` y paso a radiancia en el Product Specification Document (https://sentinels.copernicus.eu/documents/247904/685211/S2-PDGS-TAS-DI-PSD-V14.9.pdf/3d3b6c9c-4334-dcc4-3aa7-f7c0deffbaf7). Respuesta espectral, E0, U, ganancias y máscaras de los productos L1C (línea base 05.12) en `s3://sentinel-s2-l1c`, vía Earth Search (https://earth-search.aws.element84.com/v1).
- Sentinel-3 SLSTR FRP: ATBD (https://sentinels.copernicus.eu/documents/247904/0/SLSTR_Level-2_Fire_ATBD.pdf/77f452ea-ee65-4f84-a9cb-cc68d1c03c6f), productos (https://sentiwiki.copernicus.eu/web/slstr-products) y servicio NRT de EUMETSAT (https://www.eumetsat.int/S3-NRT-FRP). Datos NTC: colección `sentinel-3-slstr-frp-l2-netcdf` de Planetary Computer (https://planetarycomputer.microsoft.com/api/stac/v1), con la firma anónima de su API.
- MTG-FCI FRP: capa `mtg_fd:frp` del WMS de EUMETView (https://view.eumetsat.int/geoserver/wms), con GetFeatureInfo anónimo.
- Umbrales de extinción: https://aphref.aph.gov.au/house/committee/bushfires/inquiry/report/chapter3.pdf y https://curious.science.org.au/node/836

**Fuentes no comprobadas por completo en R15:** Dozier y Hu solo se pudieron consultar como resumen; el texto completo estaba bloqueado. No se verificaron el ~1 m² ni la interpretación de Lmax atribuidos a Hu. Curious devolvió un error HTTP 500: quedaron sin comprobar los umbrales de 800 y 4000 kW/m. El informe parlamentario sí respalda 1000 kW/m para brigadas terrestres. La fracción radiativa de Johnston se contrastó en el resumen del repositorio de los autores, porque la editorial bloqueó el acceso.
