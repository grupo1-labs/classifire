# Propagación, combustible y riesgo de expansión (R04)

R04. Investigación del 10–11 oct 2026. Cifras recalculadas tras la revisión R15 del 11–12 oct 2026. Prototipo, pruebas, resultados y figuras en [`research/prototipos/r4-propagacion/`](../prototipos/r4-propagacion/).

**Pregunta.** ¿Qué modelo de propagación, rápido y defendible, alimentamos con qué datos para la vista 3D de riesgo y la predicción de F3?

## En corto

- **Modelo recomendado: Rothermel (1972, con Albini 1976) para la velocidad local, la elipse de Anderson (1983) con viento y pendiente combinados en el plano de la ladera, y el tiempo mínimo de llegada** (Dijkstra de scipy en 16 vecinos) por pasos horarios que recuerdan lo ya recorrido.
  - Son ~450 líneas de numpy y scipy. La versión anterior a R15 tardaba **2,6 s** por día simulado a 100 m en toda la zona (77 × 51 km); esa medición no valida el coste de la memoria por tramos corregida.
  - Es la familia de Wildfire Analyst y FlamMap, los simuladores que constan en los servicios de las tres comunidades del incendio (apartado 2.1).
  - Comprobado: se conservan las 37 pruebas originales y se añaden regresiones de R15 y contrastes con los datos locales. La comparación histórica con pyretechnics en 144 casos (< 0,01 %) compartía un error en la clase del combustible vivo; se corrigió con la tabla del USFS (§2.3).
- **Datos, todos sin cuenta.**
  - **El Mapa Forestal (MITECO) cubre Madrid, Ávila y Toledo**, pero el 33,5 % de los píxeles de la malla trae 0 o 999, sin modelo 1–13. El prototipo completa esos casos con reglas de uso del suelo y WorldCover. Madrid y CLM tienen además mapas propios, y Castilla y León no.
  - Relieve GLO-30, viento horario de Open-Meteo (IFS 9 km) y perímetros de EMS. Unos 145 MB precalculados.
  - **La verdad de EMS hay que corregirla antes de calibrar**: las delineaciones no están anidadas (cambian de sensor) y la del 26 jul no ve el oeste.
- **Contra EMS (cuatro días, del 24 al 28 jul).**
  - **El día de viento (24→25) acierta hacia dónde va el fuego, pero el área depende mucho de k.** En la rejilla gruesa publicada, sembrando con el fuego activo de Sentinel-2 y con k sacado de otro día, obtiene Jaccard 0,31 (intersección/unión); alcanza el 69 % del área nueva observada (exhaustividad), con el área a ×1,90. Su Jaccard es 3,0 veces el de la referencia isótropa (0,10). Ese k gana por un casi empate: entre los candidatos 0,5477 y 0,8888, el Jaccard del 24→25 recorre 0,25–0,31 y el área ×0,86–1,90. **×1,90 no es una cifra robusta.** La rejilla fina elige k = 0,8017 en el otro día; transferido al 24→25 da J = 0,31 y área ×1,65 (§3.3).
  - **Los días de calma (25→28) no supera a un crecimiento isótropo desde el perímetro** (Jaccard de forma 0,13–0,17 frente a 0,18–0,23): mandan la extinción, las reactivaciones y los saltos, que no están en el modelo.
  - **Un solo factor de velocidad k, efectivo para este episodio**: para igualar el área, 0,57–0,60 el día de la carrera y 0,07–0,09 en calma con el perímetro como semilla. La pérdida elige k = 0,89 en ambos días con fuego S2 en la rejilla gruesa; en la fina, sus óptimos propios son 1,0671 y 0,8017, con σ(log k) = 0,202 frente al 0 anterior. Para la app se recomienda calibrar con la rejilla fina y mostrar la sensibilidad del área. Con el protocolo publicado de la app, el segundo parámetro iguala el día de viento y empeora el de calma. AROME mejora la forma del 24→25 (0,28 frente a 0,26); 32 vecinos la llevan a 0,27. El mosaico regional empeora los cuatro intervalos.
- **Riesgo de expansión: el tiempo que tarda el fuego en llegar a cada punto** (clases de 0–3, 3–6, 6–12 y 12–24 h), **la probabilidad de que llegue con el viento perturbado** (las capas publicadas usan la rejilla gruesa: 27 nodos de Gauss-Hermite, solo 9 trayectorias distintas porque σ(log k) = 0) **y la longitud de llama** a la llegada.
  - El día de viento ordena qué arde con AUC 0,64, frente a 0,46 de la distancia.
  - Las probabilidades son demasiado rotundas (Brier peor que la frecuencia base), así que se presentan como "modeladas".
  - **La probabilidad no es una validación independiente**: la dispersión de k incluye el día evaluado. El k central sí se transfiere desde otro intervalo, pero los perímetros acumulados comparten información entre días; es una reconstrucción retrospectiva de este incendio.
- **Un modelo de IA revisó la matemática.** De sus 13 afirmaciones, 10 se comprobaron con código y, cuando se podía, contra EMS. Encontró dos fallos reales (el paso horario aplicaba las velocidades hacia atrás; viento y pendiente se combinaban en el plano horizontal), ya corregidos con pruebas.
- **Para la demo**: la imagen candidata del reto (24 jul) es justo el caso fuerte. "Con el fuego que vemos a las 13:20 y el viento de esa tarde, el fuego corre hacia el noreste", con el perímetro de EMS del día siguiente al lado. Debe presentarse como reconstrucción calibrada también con días posteriores.

![Riesgo de expansión del 24 jul frente a lo que pasó](../prototipos/r4-propagacion/figuras/riesgo_24-25.png)

## 1. Inventario de datos para la zona

Zona: bbox `-4,95, 40,15, -4,05, 40,60` (Madrid 29 %, Ávila 50 %, Toledo 20 % de la malla de nuestras escenas). Todo lo marcado con ✅ se ha descargado o leído de verdad (por `datos.py` o por los agentes investigadores, que dejaron sus comandos y resultados); 📄 es según la documentación. Ninguno pide cuenta salvo donde se dice.

### 1.1 Combustible

**Hallazgo principal: hay cartografía oficial de combustible para toda la zona sin cuenta.** El Mapa Forestal de España trae el campo del modelo de Rothermel/ICONA (los 13 de Anderson), pero no siempre un modelo válido: en el 33,5 % de los píxeles de nuestra malla figura 0 o 999. Las reglas que completan esos casos son del prototipo. Madrid y Castilla-La Mancha tienen además mapas propios más finos. Castilla y León no tiene mapa regional.

| Dato | Qué da | Resolución y año | Zona | Licencia | Tamaño para la zona | Estado |
|---|---|---|---|---|---|---|
| **MFE, "foto fija" del IEPNB (MITECO)**, WFS `foto_fija_mfe:ff_uso` | Modelo de combustible Anderson 13 (`id_modcomb`), tipo estructural, fracción de cabida cubierta, especies, altura del matorral | Vector 1:25.000 (tesela mínima 1 ha), 2021 | Madrid, Ávila y Toledo | Uso libre citando «© MITECO» | 18.102 polígonos: 94 MB en GeoJSON comprimido, 6,4 MB rasterizado a 20 m | ✅ `datos.py`, el investigador y el verificador |
| **Modelos de combustible de la Comunidad de Madrid** (2015) | Anderson 13 (`NM_BEHAVE`), Scott y Burgan 40, Prometheus | Vector, polígono mínimo 200 m² (LiDAR 2009 + ortofoto + SPOT + IFN4) | Solo Madrid | CC BY 4.0 | 85.465 polígonos, 432 MB en FlatGeobuf → 1,3 MB a 20 m | ✅ investigador (WFS 200 en 65 s) |
| **Modelos de combustible de Castilla-La Mancha** (2016, GEACAM) | Rothermel 1–13 y Scott y Burgan | Ráster de 5 m | Solo Toledo | No indicada (atribución JCCM) | 23 municipios, 46 RAR, 9,4 MB → 0,4 MB a 20 m | ✅ investigador (RAR5: hace falta `unrar` o libarchive) |
| FIRE-RES paneuropeo (Univ. Padova, 2023) | Scott y Burgan; además CBH y CBD del dosel | ~100 m | Toda | CC BY 4.0 | Lectura por rangos, 2 s | ✅ investigador |
| ZAFM v1 (UAB, Zenodo 2026) | Scott y Burgan derivado de WorldCover | 10 m | Toda | CC BY 4.0 | COG, 87 s la ventana | ✅ investigador |
| EFFIS European Fuel Map (JRC) | NFFL 1–10, base ~2000 | 250 m, 22 % de huecos | Toda | CC BY 4.0 | 18 MB | ✅ investigador; no recomendado |
| ESA WorldCover 2021 v200 | Usos del suelo (plan B por equivalencias) | 10 m, 2021 | Toda | CC BY 4.0 | 1 tesela COG (111 MB) → 1,1 MB a 20 m | ✅ `datos.py` |

- **Los mapas independientes se parecen poco**: entre el 43 y el 57 % de acuerdo por familia de combustible (pasto, matorral, hojarasca) con los de Madrid y CLM (medido por el investigador y repetido por el verificador). En la parte madrileña de lo que ardió, el MFE y el mapa de la CAM coinciden en el modelo exacto solo el 9 % y en la familia el 57 %. Es una fuente de error que la calibración absorbe solo en parte.
- **El incendio principal está sobre todo en Ávila** (85 % del perímetro del 24 jul y 66 % del del 28, según el verificador), donde la única fuente con modelo es el MFE.
- Detalles prácticos que encontró el verificador: el mapa de la CAM lleva una franja de ~500 m fuera de la comunidad (hay que recortarlo); los ráster de CLM no traen el datum (asignar EPSG:25830 a mano); y la salida GPKG del WFS del IEPNB omite campos de texto, así que `datos.py` pide GeoJSON.
- **El MFE pone 0 ("no procede") a cultivos, pastos no forestales y a lo quemado en 2019, 2020 y 2021** (17.080 ha de 2021 en Ávila, probablemente el incendio de Navalacruz). Donde da 0, los mapas de Madrid y CLM dicen Anderson 1 en el 60 % de los casos. `combustible_mfe()` lo resuelve así: cultivos y desarbolado → 1; artificial y agua → sin combustible; "sin dato" o sin polígono → el modelo más frecuente del propio MFE para esa clase de WorldCover.
- **WorldCover infravalora el matorral**: en lo que ardió, buena parte de su "pastizal" es jaral (modelo 6) según el MFE. Por eso una tabla de equivalencias desde WorldCover es solo un plan B.
- **Qué ardió** (MFE frente a la zona): modelo 6, matorral inflamable, el 32,5 % de lo quemado frente al 13,4 % de la zona; modelo 7, matorral bajo coníferas, el 10,2 % frente al 2,3 %; y el pasto (modelo 1) solo el 5 % frente al 12,3 %. Las coníferas son el 27,8 % de lo quemado y el 11 % de la zona (HRL Forest Type).

### 1.2 Vegetación (altura y cubierta del dosel, combustible de copas)

| Dato | Qué da | Resolución y año | Licencia | Tamaño | Estado |
|---|---|---|---|---|---|
| **MDSnV2,5 del CNIG** (altura de la vegetación del PNOA-LiDAR) | Altura sobre el suelo medida por el LiDAR | 2,5 m; 1.ª y 2.ª cobertura; COG por hoja MTN50 | CC BY 4.0 (IGN) | ~12–16 hojas para la zona | 📄 lo encontró el verificador en la ficha del CNIG; los servidores del IGN no respondían, así que no están comprobados ni el año ni el tamaño de las hojas de la zona |
| CHM de 2024 de Madrid (3.ª cobertura: MDS50cm − MDT50cm) | Altura de la vegetación más reciente antes del incendio | 0,5 m | CC BY 4.0 | Resta de dos COG | 📄 verificador; solo Madrid |
| **Su et al. 2025** (PMC12015371, *Sci. Data* 12:678) | Altura del dosel (modelo ALS-Sentinel entrenado con la 2.ª cobertura del PNOA, 2015–2022) y biomasa | 10 m, mapas anuales 2017–2021 | CC BY 4.0 | 2,64 GB para la zona (tiras de una fila, no es COG) → ~10 MB a 20 m | ✅ investigador y verificador. MAE 2,3 m frente al IFN4 (validación no del todo independiente: el IFN se corrigió con ALS) |
| ETH Global Canopy Height 2020 | Altura del dosel | 10 m, 2020 | CC BY 4.0 | Una tesela COG de 255 MB, se lee solo la ventana | ✅ `datos.py`. **Sobrestima ~3,5 m en la zona** (~5 m en arbolado) frente a Su |
| **CLC+ Backbone 2021** (Copernicus) | Aciculifolios, frondosas caducas y perennes, **matorral** y herbáceas | 10 m, 2021 | Copernicus, libre | `ImageServer` de la EEA en nuestra malla: 1,6 MB en 5 s | ✅ verificador. Matorral: 13 % de la zona y 16 % de lo quemado |
| HRL Tree Cover Density y Forest Type 2018 (Copernicus) | Cubierta arbórea (%) y frondosas/coníferas | 10 m, 2018 | Copernicus, libre | `exportImage` de la EEA en nuestra malla exacta: 10,7 y 0,8 MB | ✅ investigador y verificador |
| Mauro y González-Mesquida 2026 (Zenodo) | CBH y CBD de pinar de *P. pinaster* | ~30 m | CC BY 4.0 | 0,2–5,5 MB por región | ✅ Cubre el 24 % de lo quemado. Su banda CFL tiene la unidad mal |
| FIRE-RES (v2), combustible de copas | CBH y CBD paneuropeos | ~100 m, 2020 | CC BY 4.0 | Recortes de 1–1,4 MB | ✅ Precisión baja (MAPE 61–76 %) |
| Meta/WRI CHM | Altura del dosel | 1 m, 2018–2019 | CC BY 4.0 | 6 teselas, 2,2 GB (no es COG) | ✅ investigador; solo para un detalle |

- **El combustible de copas no es fiable todavía**: en los mismos píxeles de pinar, Mauro da un CBH de 3,4 m y FIRE-RES de 8,2 m, y el umbral de Van Wagner para pasar a copas va de ~1.090 a ~4.130 kW/m según cuál se use (medido por el verificador). Por eso el modelo no incluye fuego de copas y lo deja en k.

Recomendación para F3: para la vista 3D, la **altura LiDAR del CNIG (MDSnV2,5)** si el servidor responde el jueves (y el CHM de 2024 en Madrid); si no, **Su et al. 2025** (2,6 GB una vez, 10 MB después) y, como respaldo inmediato, **ETH** avisando del sesgo. Para separar estratos, **CLC+ Backbone 2021**.

### 1.3 Relieve, viento y humedad

| Dato | Qué da | Resolución | Licencia y límites | Estado |
|---|---|---|---|---|
| **Copernicus DEM GLO-30** (AWS) | Relieve. **Es un DSM**: incluye el dosel. Frente al MDT25: mediana +0,2 m, p95 +6,6 m; la pendiente difiere entre −3,1° y +2,6° (p5–p95) | 30 m; una tesela de 40 MB | Libre con atribución | ✅ `datos.py`; el sesgo lo midió el verificador |
| **IGN MDT25** (OGC API Coverages de IDEE, colección `EL.ElevationGridCoverage_25830_25_PB`) | Terreno desnudo (LiDAR, 1.ª cobertura) | 25 m | CC BY 4.0 | ✅ verificador, cuando el servidor volvió: límite de 12,5 km por lado, así que la zona son 35 teselas de 12 km (9 MB en 9 s). El WCS y el CNIG siguieron caídos |
| FABDEM V1-2 (GLO-30 sin bosque ni edificios) | Relieve "desnudo" global | 30 m | **CC BY-NC-SA 4.0** (no comercial) | ✅ verificador; se lee la tesela sin bajar el zip de 1 GB |
| **Open-Meteo, archivo: ECMWF IFS** | Viento a 10 m, rachas, T, HR, lluvia horarios | 9 km | CC BY 4.0; gratis para uso no comercial (< 10.000 llamadas/día) | ✅ `datos.py` (rejilla de 0,1°) |
| **Open-Meteo, *historical forecast*: AROME-France HD** | Ídem; su dominio llega a 37,5° N | 0,01° (~1,5 km) | Ídem | ✅ `datos.py` (rejilla de 0,025°, 819 puntos) |
| Open-Meteo, archivo: ERA5 | Ídem | 0,25° | Ídem | ✅ `datos.py` |
| Estaciones horarias sin clave | NOAA GHCNh (Robledo de Chavela, dentro de la zona); Comunidad de Madrid (San Martín de Valdeiglesias, Villa del Prado); SiAR M102 Villa del Prado (CSV en la web); InfoRiego (Muñogalindo, veleta dudosa) | Puntual | CC BY / ODbL | ✅ investigador y verificador. AEMET OpenData pide clave y solo da las últimas 12 h horarias |
| EFFIS FWI (WMS de Météo-France) | FWI y subíndices en GeoTIFF con el valor | ~10 km | CC BY 4.0 | ✅ investigador: el 24 jul FWI 82 (extremo) |
| Globe-LFMC 2.0 | Humedad del combustible vivo medida | Parcelas | CC0 | ✅ investigador |
| WindNinja 3.13 (USFS) | Viento ajustado al relieve | 100–200 m | Dominio público | ✅ investigador y verificador: conda-forge sin sudo; 51–97 s por dirección a 100 m según la carga; la salida es lineal con la velocidad, así que basta precalcular 16 direcciones. Su modelo de masa falla a sotavento (hasta un 150 % de error, Forthofer et al. 2014) |

- **Validación del viento con tres estaciones de la zona** (investigador y verificador): en Robledo, todos los modelos dan un error de 3,9–4,9 km/h y se quedan cortos un 9–14 % en el pico de la tarde; en San Martín de Valdeiglesias y Villa del Prado, AROME sobrestima (cociente observado/modelo de 0,64–0,65 de día) e IFS también (0,71–0,88). **No hay un factor de corrección fijo**: depende de la exposición de cada anemómetro.
- **Incertidumbre del viento para la probabilidad** (medida aquí, IFS frente a ERA5 en las tardes del 24 al 28 jul con viento > 5 km/h): 25° en dirección y 0,30 en el logaritmo de la velocidad (desviaciones típicas).
- **Humedad del combustible muerto** a 30 °C y 15 % de HR: del 2 al 4,6 % según el método (Simard, la que usamos: 3,4 %). EFFIS da FFMC 98 el 24 jul, que equivale a un 2,8 %.
- **Humedad viva en julio** en parcelas de la propia zona (Globe-LFMC, 2001–2002): pasto 16 % (curado), jara 67 %, romero 66 %, retama 97 %; pinos en España, 105–134 %. Usamos 30 % herbáceo y 75 % leñoso, el escenario D1L1 de Scott y Burgan con el leñoso algo más alto. R15 corrigió la tabla copiada de pyretechnics: los modelos 4, 5, 7 y 10 estaban recibiendo el 30 % herbáceo; ahora reciben el 75 % leñoso, conforme a [Andrews (2018), tabla 8a](https://research.fs.usda.gov/download/treesearch/55928.pdf). No hay un producto de humedad del combustible para 2026: el de CEMS (`derived-fire-fuel-biomass`) llega a 2021.
- **Open-Meteo** elige por defecto una celda de tierra de altitud parecida al punto pedido; para muestrear una rejilla de modelo es más limpio `cell_selection=nearest` (lo señaló el verificador; `datos.py` usa el valor por defecto).

### 1.4 Observaciones para calibrar

| Dato | Qué da | Estado |
|---|---|---|
| Copernicus EMS EMSR900, AOI03 (La Atalaya) | Área quemada del 24 jul 11:20 (S2C), 25 jul 10:28 (SPOT), 26 jul 11:10 (S2B), 27 jul 11:32 (WorldView-2) y 28 jul 10:54 (SPOT); frentes y llamas el 24 y el 26 | ✅ ya en `data/external/` |
| Fuego activo de Sentinel-2 (regla del benchmark, R01) | Dónde ardía a las 11:20 del 24 jul (837 ha de píxeles); el 26 combina S2B de las 11:10 y S2A de las 11:20 (351 ha) | ✅ `datos.py` |
| MTG-FCI FRP (EUMETView, WMS anónimo) | Actividad cada 10 min a ~1–2 km | ✅ investigador. Tiene un hueco del 24 jul a las 13 UTC al 25 jul a las ~19 UTC: justo la gran carrera |
| PT-FireSprd (Benali et al. 2023) | 1.197 velocidades medidas en grandes incendios portugueses | ✅ investigador. Sirve para acotar k |

## 2. El modelo

### 2.1 Qué es y por qué

**Ley local**: la velocidad de cabeza de Rothermel (1972) con las revisiones de Albini (1976), la misma que BehavePlus, FARSITE, FlamMap o Wildfire Analyst, con los 13 modelos de Anderson (y los 40 de Scott y Burgan, también en la tabla). **Forma**: una elipse con la relación longitud/anchura de Anderson (1983) y la velocidad en cada dirección medida desde el foco trasero. **Propagación**: tiempo mínimo de llegada (Finney 2002) con el Dijkstra de scipy sobre un grafo de 16 vecinos, por pasos horarios en los que cambian el viento y la humedad del combustible muerto.

| Familia | Velocidad en la zona | Datos | Calibración | Defendible | Veredicto |
|---|---|---|---|---|---|
| **Rothermel + tiempo mínimo (este)** | 2,6 s por día simulado a 100 m en la versión anterior a R15; coste actual pendiente | Combustible, relieve, viento, humedad | 1 factor con sentido físico | Alta: ecuaciones del USFS, verificadas; misma familia que el operativo | **Elegido** |
| Rothermel "completo" (FARSITE: Huygens, copas, pavesas, humedad dinámica) | Binarios en C++; en Python, lento y frágil por los cruces de perímetros | + dosel (CBH, CBD), pavesas | Muchos parámetros | Alta | Lo que dejamos fuera (copas y pavesas) lo absorbe en parte k; se declara |
| Autómata celular (Alexandridis 2008, PyTorchFire) | 9,2 s por realización a 100 m en numpy (medido por el investigador), ~100 realizaciones para probabilidades | Vegetación, densidad, relieve, viento | 4–5 parámetros sin sentido físico; paso de tiempo arbitrario | Media-baja ("¿qué es p_h = 0,58?") | Descartado |
| Autómata con aprendizaje (arXiv 2606.11676, 2609.01675) | No publicado | Datos de EE. UU. o Canadá para entrenar | Sin validación fuera de muestra | Baja aquí | Descartado |
| Geométrico de Finsler (arXiv 2110.03364, 2412.18931) | "Tiempo real" sin cifras | 4 campos libres | Sin receta | Sin validación; el segundo tiene errores en las fórmulas | Idea: la pendiente no es un "viento virtual" (ver 2.2) |

- **Frente a Rothermel completo.** El coste de Rothermel no está en la ecuación (vectorizada sobre 400.000 celdas tarda ~0,1 s) sino en lo que la rodea: Huygens con perímetros vectoriales, fuego de copas (necesita CBH y CBD, que solo hay para el 24 % de lo quemado), pavesas y humedad dinámica. Nos quedamos con la parte de superficie y una propagación por grafo que no tiene cruces de perímetros que corregir.
- **Práctica en España: esta familia de simuladores consta en las tres comunidades del incendio.** Wildfire Analyst (Tecnosylva) es Rothermel–Albini + tiempo mínimo de llegada + factores de ajuste de la velocidad, según su propia documentación.
  - **Madrid** lo adoptó en 2014 (Telemadrid y ABC, mayo de 2014). El [Plan Anual de 2026, §3.5](https://www.comunidad.madrid/transparencia/sites/default/files/plan_anual_iiff_2026.pdf), sí nombra Wildfire Analyst y documenta su uso para evaluar puntos estratégicos de gestión mediante simulaciones probabilísticas. Confirma ese uso preventivo, no el programa empleado en cada intervención.
  - **Castilla y León** adjudicó a Tecnosylva su sistema de cálculo de riesgo y análisis de incendios (TED 1686-2024, 803.380 €); el anuncio no nombra el producto.
  - **Castilla-La Mancha** tiene la UNAP (Unidad de Análisis y Planificación de INFOCAM), que hace las simulaciones y publica boletines diarios; su plan de Guadalajara 2026–2030 usa tiempo mínimo de llegada con Wildfire Analyst o FlamMap.
  - La UME tiene licencia (BOE de 2020), y Andalucía lo usa en INFOCA.
- **Alternativas abiertas que no se probaron**: Cell2Fire / C2F-W (GPL-3, con Scott y Burgan y aplicaciones mediterráneas) y ELMFIRE (Fortran, *level set* con Rothermel). Son más completas, pero llevan su propia toolchain; para la app, un módulo numpy de ~450 líneas es más fácil de integrar y de explicar.

### 2.2 Ecuaciones, con unidades

1. **Rothermel (1972) con Albini (1976):** con las entradas imperiales de la tabla, `R0 = I_R·ξ / (ρb·ε·Q_ig)` da **ft/min**; se multiplica por **0,3048** para obtener m/min. Se usa la ponderación por clases de tamaño de Albini para la carga neta. Factores adimensionales `φw = C·U^B·(β/β_op)^−E` (U = viento a media llama en ft/min; desde km/h a 10 m: ×1000/60/0,3048/1,15×WAF) y `φs = 5,275·β^−0,3·tan²α`. Límite empírico de viento de Rothermel, U ≤ 0,9·I_R, con U en ft/min e I_R en Btu/ft²/min.
2. **Viento y pendiente se combinan en el plano de la ladera** (como pyretechnics; geometría del modelo de IA consultado): el viento horizontal se lleva al plano tangente, `φ = φw·ŵ_s + φs·(cuesta arriba)`, `R = k·R0·(1 + |φ|)`, en la dirección d = φ/|φ|. El viento efectivo que sale de |φ| fija la relación longitud/anchura de Anderson (1983), modificada por [Finney (1998), ecuación 13](https://www.fs.usda.gov/rm/pubs/rmrs_rp004.pdf): `L = 0,936·e^(0,2566·U) + 0,461·e^(−0,1548·U) − 0,397`, con U en m/s y **L limitado a 8**, y la excentricidad `e = √(1 − 1/L²)`.
3. **Tiempo por metro horizontal en la dirección h** (métrica de Randers): `(√(1 + (g·h)²) − b·h) / (R·(1 − e))`, con g el gradiente del terreno y b = e·Mᵀd la dirección de máxima propagación llevada al plano horizontal. En llano es la elipse desde el foco, `R(ψ) = R·(1 − e)/(1 − e·cos ψ)`.
4. **Grafo:** cada arista mide su longitud horizontal × la lentitud media de las celdas que cruza (cálculo exacto de fracciones; un salto de caballo cruza dos celdas intermedias). Una arista no cruza ni roza una barrera de una celda (río, cortafuegos, área ya quemada antes de empezar).
5. **Pasos horarios con memoria:** se guarda la fracción de **distancia** recorrida de cada arista que sale de lo quemado y se integra el tiempo celda a celda; al cambiar el viento solo cambia el ritmo del tramo que falta. R15 detectó que guardar una fracción del tiempo total de la arista fallaba entre combustibles distintos: un corredor de 100 m daba 75 min en vez de 90. El viento y la humedad se toman en el centro de cada paso UTC, también en el primer y último paso parciales.
6. **Intensidad y llama:** Byram, `I = 3,46165·I_R·t_r·(R/0,3048)/60` en kW/m, con R en m/min, I_R en Btu/ft²/min y t_r = 384/σ min (σ en ft⁻¹). Longitud de llama `0,0775·I^0,46` m. Las conversiones del código coinciden con [Andrews (2018), §§4.3–4.5](https://research.fs.usda.gov/download/treesearch/55928.pdf); faltaban en la fórmula escrita. Clases de Andrews y Rothermel (1982): < 1,2 m ataque directo; 1,2–2,4 m medios mecánicos; 2,4–3,4 m control difícil; > 3,4 m sin control en la cabeza.
7. **Humedad del combustible muerto:** humedad de equilibrio de Simard (1968, la de NFDRS) con T y HR horarias, y retardo exponencial de 1, 10 y 100 h.

### 2.3 Cómo se ha comprobado

`test_modelo.py` conserva las 37 pruebas originales. `test_revision.py` y `test_cifras_locales.py` cubren las correcciones de R15 y comprueban las cifras con las entradas locales; la batería completa se ejecuta con el comando del apartado 7.

- **Rothermel contra pyretechnics 2026.8.10, antes de R15**: 144 casos (18 modelos de Anderson y Scott y Burgan, 2 humedades, viento y pendiente), error máximo de 5·10⁻⁵ en la velocidad, la excentricidad y la intensidad. La comparación compartía la tabla de entrada errónea para el vivo de los modelos 4, 5, 7 y 10: no validaba su humedad física. Se conservan los 16 casos fijados, con el mismo valor de humedad viva que tenían en aquella referencia, y se añaden pruebas separadas para exigir el uso de la humedad leñosa. El investigador de modelos reprodujo además el caso de prueba de la biblioteca `behave` del USFS con un error del 0,17 %.
- **Propagación contra soluciones exactas**: círculo sin viento (error < 4 % con 16 vecinos y < 2 % con 32), elipse con viento desde el foco (< 6 %), ladera de pendiente constante (< 3 % cuesta arriba), dirección oblicua en una ladera del 100 % (133,876 min por 1.000 m, el valor del modelo, a 10⁻⁴), viento y pendiente perpendiculares (φe = √(φw² + φs²), no la suma).
- **Barreras de una celda**, rectas y diagonales, con 16 y 32 vecinos: no se saltan.
- **Cambio de condiciones**: en un corredor en el que la velocidad cambia a los 60 min (de 1 a 2, de 1 a 0,5, de 0,3 a 3 m/min) la llegada es exacta, y un fuego que tarda más de un día en cruzar una celda no se frena por los pasos horarios.
- **Sesgo angular de la vecindad**: medido, coincide con la fórmula del modelo a ±0,5 puntos.

### 2.4 Coste

Mediciones históricas, **anteriores a la corrección de la memoria por tramos de R15**. Se tomaron en un i7-1165G7 (4 núcleos/8 hilos), con otras sesiones y 2–3 simulaciones en paralelo, sobre toda la zona a 100 m (512 × 772 = 395.000 celdas). No certifican que la versión corregida cumpla el presupuesto de 10 s; hay que medirla en el portátil de la demo. Los tiempos de ejecución de la revisión, en una máquina compartida distinta, no son comparables:

| Qué | Tiempo |
|---|---|
| Un día simulado (23–25 h con viento horario), campos horarios ya calculados | **2,6 s** de mediana, 6,9 s el peor (los fuegos grandes abren ventanas grandes) |
| Lo mismo, calculando además los campos horarios (Rothermel en cada celda cada hora) | 4,0–7,1 s |
| Con 32 vecinos en vez de 16 | 7,1 s de mediana (×2,7) |
| Probabilidad con 27 simulaciones (viento y k inciertos) | ~2–3 min: se precalcula para la demo |
| Cargar los datos de 20 m y agregarlos a 100 m | ~10 s (se puede guardar ya agregado) |

- Cada paso horario solo calcula la ventana que el fuego puede alcanzar en esa hora, y el Dijkstra para en el final del paso; el coste está en construir los pesos del grafo, no en el Dijkstra.
- Para la vista 3D, el relieve se puede dibujar a 30 m y la propagación seguir a 100 m.

## 3. Calibración y validación con los perímetros de EMS

### 3.1 La verdad de EMS necesita correcciones antes de calibrar

| Intervalo | Área nueva según EMS (ha) | Quemada en la primera y no en la segunda (ha) | Área nueva corregida (ha) |
|---|---|---|---|
| 24 jul 11:20 → 25 jul 10:28 | 11.623 | 587 | 13.129 |
| 25 jul 10:28 → 26 jul 11:20 (referencia completada) | 7.971 | 21 | 16.305 |
| 26 jul 11:20 (referencia completada) → 27 jul 11:32 | 10.515 | 1.696 | 6.927 |
| 27 jul 11:32 → 28 jul 10:54 | 11.613 | 3.315 | 8.928 |

- **Las delineaciones no están anidadas.** Entre una fecha y la siguiente "desaparecen" hasta 3.315 ha, ninguna bajo zonas no analizadas: cambian el sensor (Sentinel-2 a 10 m, SPOT a 1,5–6 m, WorldView-2 a 2 m) y con él las islas sin quemar que se ven. Lo detectó el modelo con nuestras cifras; aquí está medido a 20 m.
- **El perímetro del 26 jul no ve el oeste.** EMS lo delineó sobre S2B (11:10), que solo cubre el 44 % este de la zona; la S2A de las 11:20 sí lo ve (lo encontró el investigador de validación).
- **Corrección** (`datos.py`, `perimetros()`), igual para todos los modelos:
  - lo quemado no se "desquema": cada fecha es la unión con las anteriores;
  - las islas interiores de menos de 100 ha se rellenan; las mayores (embalses, pueblos) se respetan;
  - el 26 jul se completa con lo que la S2A ya ve quemado (dNBR > 0,27 desde el 16 jul) o ardiendo, a menos de 3 km del perímetro, solo donde S2B no llega. EMS confirma el 76 % de lo añadido en la delineación final del 28 jul (completar también el 24 jul con S2C no pasaba del 66 %, así que no se hizo).
- **La zona válida** es el AOI de la delineación posterior, sin las zonas no analizadas de ninguna de las dos (humo; 37.128 ha el 25 jul con SPOT). No se exige el AOI de la anterior: el 25 jul EMS añade 5.733 ha fuera del AOI del 24, y solo el 2,6 % tenía dNBR > 0,27 el 24 (frente al 89 % de lo ya quemado): era crecimiento real.
- Con la corrección, lo que ardió en el oeste entre el 25 y el 26 jul cuenta en su intervalo y no en el siguiente: las 6.927 ha del 26→27 coinciden con el cálculo independiente del investigador de validación (6.936).

**Cuánto pesa completar con S2A.** R15 repitió las uniones y el relleno de islas omitiendo solo esa ampliación (`auditar_revision.py`). En la malla de evaluación de 100 m y dentro del soporte válido, cambia así el área nueva de referencia:

| Intervalo | Sin S2A (ha) | Con S2A (ha) | Celdas cuya etiqueta cambia (ha) |
|---|---|---|---|
| 24→25 | 8.767 | 8.767 | 0 |
| 25→26 | 4.801 | 6.226 | 1.425 |
| 26→27 | 11.463 | 6.817 | 5.138 |
| 27→28 | 5.512 | 5.224 | 484 |

La ampliación añade 7.425 ha al perímetro inicial del 26 jul en toda la malla; no es una aportación pequeña. Las etiquetas que cambian incluyen altas y bajas, por eso no equivalen a la diferencia neta de área. Sin embargo, al recalibrar el 26→27 sin esa ampliación con la rejilla gruesa, tanto el modelo completo como el isótropo siguen eligiendo k = 0,8888. La fila transferida del 24→25 conserva J = 0,3139, área ×1,9038 y cociente de Jaccard 3,0307. Esto acota su efecto en esa fila; no convierte el contraste en independiente. Los umbrales de la ampliación se eligieron también mirando la confirmación posterior de EMS.

### 3.2 Protocolo

- **Siembra**: con el fuego activo de Sentinel-2 (24 y 26 jul) o, sin escena (25 y 27 jul), con todo el perímetro. El 26 se reúnen S2B de las 11:10 y S2A de las 11:20 UTC: la referencia completada y la siembra se sitúan a las **11:20**, conservando la observación de S2B diez minutos anterior. Las horas se redondean al minuto; en julio, la hora peninsular es UTC+2. Lo ya quemado y lo que no tiene combustible quedan cerrados.
- **Forzamiento**: viento, temperatura y humedad horarios (IFS), interpolados a cada celda; la humedad del combustible muerto se actualiza cada hora.
- **Un solo parámetro**, el factor de velocidad k (en escala logarítmica), que absorbe la extinción, las pavesas, el fuego de copas y los errores del mapa de combustible. **Es un factor efectivo de este episodio, no una corrección universal de Rothermel.**
- **Métricas sobre el área nueva**, nunca la total (la persistencia, que no predice nada, saca Jaccard 0,40–0,77 del área total en estos intervalos): Jaccard (la *figure of merit* de Pontius), razón de áreas, precisión y exhaustividad, y la distancia media entre perímetros medida desde los frentes que se mueven.
- **Dos lecturas distintas**:
  - **Forma**: las métricas se interpolan entre dos k del barrido para estimar el cruce de área simulada/observada = 1. No se vuelve a simular una máscara de área exactamente igual; es una aproximación interpolada. Mide *dónde* crece el fuego y permite comparar con modelos más simples. No es una predicción.
  - **Pronóstico**: k se elige sin mirar el intervalo evaluado, minimizando `1 − J + 0,25·min(d/1 km, 1)` (pérdida fijada antes de mirar, propuesta del modelo) en los otros intervalos. Dejando uno fuera (4 pruebas), en orden temporal (3 pruebas, entrenando solo con lo anterior) y con **el protocolo de la app**: siembra con el fuego activo de S2 y k del otro día con fuego (2 pruebas, `riesgo.py`). La referencia es un crecimiento isótropo ("solo distancia") calibrado igual.
  - **Alcance de esa exclusión**: se excluyen las filas del intervalo de la pérdida que elige k; no se excluye toda su información de los datos de entrada. El perímetro acumulado del 25 está contenido en el del 26, que inicia el entrenamiento 26→27. Además, la dispersión de k de la probabilidad se estima con ambos días. El AUC probabilístico describe este conjunto retrospectivo; no demuestra capacidad de pronóstico fuera de muestra.

### 3.3 Resultados

**Forma: ¿crece el fuego donde debe, si se conoce cuánto?** Jaccard del área nueva con el área simulada igualada a la observada; entre paréntesis, la distancia media entre perímetros.

| Modelo | 24→25 fuego S2 | 26→27 fuego S2 | 24→25 perímetro | 25→26 perímetro | 26→27 perímetro | 27→28 perímetro |
|---|---|---|---|---|---|---|
| Solo distancia (crecimiento isótropo) | 0,16 (1,9 km) | 0,12 (0,5 km) | 0,13 (2,1 km) | **0,19** (0,7 km) | **0,23** (0,7 km) | **0,18** (0,4 km) |
| Viento (combustible uniforme, llano) | 0,25 (1,3 km) | 0,12 (0,5 km) | | | | |
| Viento y pendiente | 0,24 (1,3 km) | **0,13** (0,6 km) | | | | |
| Completo con WorldCover | 0,26 (1,0 km) | 0,12 (0,5 km) | | | | |
| **Completo con el MFE** | **0,26** (1,2 km) | 0,11 (0,6 km) | **0,21** (1,3 km) | 0,17 (0,7 km) | 0,17 (0,8 km) | 0,13 (0,5 km) |
| k del completo, para igualar el área | 0,60 | 0,37 | 0,57 | 0,09 | 0,07 | 0,07 |

![Jaccard por variante del modelo](../prototipos/r4-propagacion/figuras/variantes.png)

- **El día de la gran carrera (24→25, viento del SO de 18–22 km/h por la tarde), el modelo aporta mucho.** Con el fuego activo de S2 como semilla obtiene Jaccard de forma 0,26 frente a 0,16 del crecimiento isótropo (+63 %). El viento hace casi todo; MFE y WorldCover quedan prácticamente empatados (0,2624 frente a 0,2618) y la pendiente no mejora.
- **Los días de viento flojo, no.** Del 25 al 28 jul, la distancia sola iguala o supera al modelo (0,18–0,23 frente a 0,13–0,17). Esos días el crecimiento lo deciden, probablemente, la extinción, la reactivación de tramos del borde y saltos que el modelo no conoce, y la heterogeneidad del combustible no ayuda a encontrarlos.
- **Sembrar con el fuego activo detectado es mejor que con todo el perímetro el día del viento** (0,26 frente a 0,21), y peor el 26→27 (0,11 frente a 0,17): ese día creció desde tramos del borde que a las 11:20 no ardían con llama.
- **El k que iguala el área cambia con el régimen y con la siembra**: 0,57–0,60 el día de la carrera; 0,07–0,09 los días de calma sembrando con el perímetro (k absorbe además qué parte del borde estaba de verdad activa).

**Pronóstico publicado: k elegido sin mirar el intervalo, con la rejilla gruesa.**

| Protocolo | Intervalo | Completo (MFE): J · área sim./obs. · distancia | Solo distancia: J · área · distancia |
|---|---|---|---|
| **El de la app: siembra con el fuego de S2 y k del otro día con fuego** | 24→25 | **0,31** · ×1,90 · 0,8 km (k = 0,89) | 0,10 · ×0,30 · 2,4 km |
| | 26→27 | 0,16 · ×2,7 · 0,7 km (k = 0,89) | 0,10 · ×9,2 · 1,1 km |
| Dejando uno fuera, cada día con su siembra | 24→25 | 0,04 · ×0,06 · 2,4 km (k = 0,08) | 0,02 · ×0,04 · 2,5 km |
| | 25→26 | 0,16 · ×2,3 · 0,8 km | 0,16 · ×1,9 · 0,8 km |
| | 26→27 | 0,11 · ×0,90 · 0,6 km | 0,04 · ×0,19 · 0,6 km |
| | 27→28 | 0,12 · ×4,3 · 0,7 km | 0,14 · ×4,4 · 0,7 km |
| Temporal (solo con días anteriores) | 25→26 | 0,14 · ×4,2 · 0,8 km | 0,15 · ×6,6 · 1,0 km |
| | 26→27 | 0,13 · ×1,6 · 0,6 km | 0,19 · ×2,2 · 0,6 km |
| | 27→28 | 0,12 · ×4,3 · 0,7 km | 0,14 · ×4,4 · 0,7 km |

![Pronóstico de cada intervalo frente a EMS](../prototipos/r4-propagacion/figuras/intervalos.png)

- **El resultado publicado de la app depende de un casi empate en una rejilla gruesa.** En el entrenamiento 26→27, k = 0,5477 da pérdida 1,01545 y k = 0,8888 da 1,00178: diferencia 0,01367 entre vecinos separados por ×1,62. Transferidos al 24→25, dan respectivamente J = 0,24994 y área ×0,85617, o J = 0,31389 y área ×1,90384. Por tanto, el rango entre esos candidatos es **J = 0,25–0,31 y área ×0,86–1,90**, sin igualar áreas. El Jaccard 3,0 veces mayor que el isótropo corresponde al segundo candidato, no a un resultado insensible a k. Con su propio k grueso, el 26→27 ya sobreestima el área ×2,71. La pérdida combina Jaccard y distancia, sin una penalización explícita de la razón de áreas; en estos casos puede preferir áreas demasiado grandes.

**Sensibilidad acotada a la rejilla de k** (`sensibilidad_k_revision.py`, resultados en `auditoria_revision.json → sensibilidad_k`). Se simulan solo los dos días con fuego S2, modelo completo, WAF 0,4 y 16 vecinos: 17 valores de 0,34 a 1,44, con pasos de ×1,1 y el último ajustado al extremo. Se conserva la pérdida original y se calcula toda la muestra, incluso por encima de área ×3.

| Día calibrado | k óptimo propio de la muestra fina | Pérdida | J propio | Área propia sim./obs. |
|---|---|---|---|---|
| 24→25 | 1,0671 | 0,86595 | 0,30831 | ×2,42261 |
| 26→27 | 0,8017 | 0,99545 | 0,16047 | ×2,41279 |

El k óptimo de la rejilla fina del 26→27, **0,8017**, transferido al 24→25 da **J = 0,30843 (0,31), área ×1,64925 (×1,65) y exhaustividad 62,45 %**. El óptimo propio del 24→25 de la tabla se ajusta con ese mismo día: no es un resultado transferido. Son mínimos de la pérdida entre los 17 puntos, no máximos de Jaccard ni óptimos continuos. La dispersión muestral entre los dos óptimos finos es **σ(log k) = 0,202**, frente a **0** con la rejilla gruesa. Describe dos ganadores; no mide la incertidumbre dentro de cada día ni resuelve la preferencia de la pérdida por áreas grandes. Para la app: usar la rejilla fina y enseñar la sensibilidad a k junto al valor central.

- **Mezclar siembras rompe la transferencia de k.** Dejando uno fuera con la siembra por defecto de cada día, el 24→25 recibe el k de los días de calma sembrados con el perímetro (0,08) y se queda en J = 0,04. k no es un parámetro físico: depende del régimen del día y de qué se use como semilla.
- **Contexto**: Filippi et al. (2014) dan un Jaccard mediano de 0,27 en 80 incendios de Córcega (el mejor de 4 modelos, con el área igualada); un buffer con el área de oráculo da 0,14–0,25 en estos intervalos (investigador de validación). [Cardil et al. (2023)](https://www.publish.csiro.au/wf/WF22128) obtienen un **MAPE medio de velocidad del 47 %** en 1.853 simulaciones automáticas con Wildfire Analyst en California: varía del 26 % en matorral al 67 % en combustibles de bosque. No es un error universal del simulador.

![Jaccard y área frente a k](../prototipos/r4-propagacion/figuras/perfiles_k.png)

### 3.4 Sensibilidad: qué cambia

Todo con el modelo completo; forma (área igualada) en los cuatro intervalos y pronóstico con el protocolo de la app.

| Cambio | Forma 24→25 / 25→26 / 26→27 / 27→28 | Pronóstico de la app 24→25 / 26→27 | Veredicto |
|---|---|---|---|
| Referencia: MFE, IFS 9 km, 16 vecinos, WAF 0,4, un solo k | 0,26 / 0,17 / 0,11 / 0,13 | 0,31 / 0,16 | — |
| Viento AROME-France HD (1,5 km) en vez de IFS (9 km) | 0,28 / 0,17 / 0,11 / 0,13 | (dejando uno fuera: 0,10 / 0,16 / 0,12 / 0,12) | Mejora el 24→25; efecto mixto en los demás |
| Mosaico oficial de combustible (CAM + CLM + MFE) | 0,24 / 0,16 / 0,09 / 0,12 | (dejando uno fuera: 0,04 / 0,16 / 0,09 / 0,12) | **Peor en los cuatro**: se queda el MFE |
| Segundo parámetro: contraste pasto/leñoso (δ = ±0,7 en log) | — | 0,31 / 0,15 | Igual el 24→25 y peor el 26→27: no mejora el protocolo de la app |
| 32 vecinos en vez de 16 | 0,27 / 0,17 / 0,11 / 0,13 | — | Mejora pequeña el 24→25, sin ventaja consistente en los cuatro |
| WAF 0,2 / 0,6 en vez de 0,4 (24→25, k reajustado) | 0,23 / 0,27 | — | 0,2 peor; 0,4 y 0,6 cercanos (0,26 y 0,27) |

- **AROME mejora la forma del día de viento** (0,280 frente a 0,262), pero no en todos los intervalos. Dejando uno fuera también cambia el k y mejora el 24→25 (0,10 frente a 0,04); no se ha calculado aquí su transferencia con el protocolo de la app. Este contraste no aísla los errores meteorológicos de las omisiones del modelo ni de los errores de EMS.
- **El segundo parámetro depende del protocolo.** Dejando uno fuera, con siembras mezcladas, mejora los cuatro Jaccard: 0,12 / 0,16 / 0,11 / 0,14 frente a 0,04 / 0,16 / 0,11 / 0,12 (las diferencias del medio aparecen antes del redondeo). En el protocolo de la app no mejora: δ = 0 al transferir al 24→25, y δ = 0,7 empeora el 26→27.
- **Los mapas regionales más finos tampoco**: el mosaico tiene un 9 % de modelo 4 (matorral alto) frente al 0,6 % del MFE, y con él cambia hacia dónde corre el fuego; aquí, a peor en los cuatro intervalos. No se ha aislado por qué. Un mapa más detallado no es por sí mismo un mapa más acertado para propagar.
- **El factor de viento y k se compensan en la velocidad** (con WAF 0,2 el k sube a 1,26; con 0,6 baja a 0,37), pero la forma sí distingue un poco: con 0,2 la elipse es demasiado redonda.

## 4. Riesgo de expansión para la vista 3D

**Definición recomendada: el tiempo que tarda el fuego en llegar a cada punto desde el frente activo, y la probabilidad de que llegue en H horas con el viento y k inciertos.** Es la respuesta a la pregunta 3 de la consulta y coincide con la del investigador de validación.

- **Combina por construcción combustible, pendiente, viento y distancia al frente**: el tiempo de llegada es el camino de menor tiempo con la velocidad de cada celda, sin pesos arbitrarios. Un índice con pesos (como la alineación de Campbell de INFOCA) explica bien el porqué, pero no tiene unidades.
- **Tiene unidades, pero solo se ha contrastado al horizonte diario de EMS** (~24 h). "En 3–6 h puede estar aquí" es una salida modelada; no hay una observación intermedia que la valide.
- **Es lo que hacen los operativos**: isocronas en FARSITE y Wildfire Analyst; probabilidad en el modo probabilístico de Wildfire Analyst (50 simulaciones con viento y humedad), FSPro o PROPAGATOR.

**Las capas publicadas** (`riesgo.py`, sobre la malla de 100 m) conservan el protocolo de la rejilla gruesa, k = 0,8888 y σ(log k) = 0. Sus AUC y Brier corresponden a ese protocolo; la sensibilidad fina de §3.3 no incluye un nuevo cálculo probabilístico:

| Capa | Qué es | Cómo se pinta |
|---|---|---|
| Tiempo de llegada T0 | Determinista, con el viento horario y k = 0,89 en estos dos casos | Clases de 0–3, 3–6, 6–12 y 12–24 h, con una rampa secuencial (la propuesta del investigador para la app: YlOrRd, de `#bd0026` a `#fecc5c`) e isocronas en línea |
| Probabilidad de alcance p_H | P[T ≤ H] con un giro común del viento (σ = 25°) y su velocidad (σ = 0,30 en log). En la rejilla gruesa ambos días eligen el mismo k: σ(log k) = 0. El bucle de 27 nodos repite solo 9 trayectorias distintas y no incorpora variación de k | Opacidad, o una vista aparte, en clases del 20 %; mejor que solo líneas (Cheong et al. 2016; MacEachren et al. 2012) |
| Longitud de llama de cabeza a la llegada | Byram con las condiciones de esa hora | Clases de Andrews y Rothermel: < 1,2 m (ataque directo), 1,2–2,4 m (medios mecánicos), 2,4–3,4 m (control difícil), > 3,4 m (sin control en la cabeza); en el *tooltip* o como textura |

- En el *tooltip*: "P(24 h) = 62 %; llegada 9 h (p10–p90: 5–16 h); viento y pendiente a favor; matorral (modelo 6)".
- Contexto en la misma vista: el FWI de EFFIS del día (82 el 24 jul, "extremo") y, si se quiere hablar el idioma de los servicios, los índices operativos de dificultad de extinción (el DEX del INFOMA de Madrid o el IPP de Castilla-La Mancha, que encontró el verificador; no se han reproducido).
- **Siempre con la etiqueta** "propagación potencial calibrada con EMS 24–28 jul".

![Capas de riesgo del 24 jul frente al perímetro de EMS del día siguiente](../prototipos/r4-propagacion/figuras/riesgo_24-25.png)

**Contraste retrospectivo** al horizonte que EMS observa (~24 h), en el soporte observable a posteriori: AOI y huella de EMS, sin las zonas no analizadas, sin quemar al empezar y a menos de 10 km de lo quemado. El radio es fijo; las máscaras de observación proceden de las dos fechas. Se transfiere el k central desde otro intervalo, pero la dispersión incluye el día evaluado y los perímetros acumulados comparten información: no es una validación independiente.

El AUC cuenta los empates a medias. R15 corrigió los falsos desempates de la suma en coma flotante: los pesos de los 27 nodos son múltiplos de 1/216 y la probabilidad se lleva a esa rejilla exacta antes de evaluarla. El Brier es la media de `(p − y)²`; su referencia constante usa la frecuencia final observada, un oráculo retrospectivo, no una frecuencia conocida al emitir una predicción.

| | 24→25 (viento) | 26→27 (calma) |
|---|---|---|
| k (del otro día con fuego) | 0,89 | 0,89 |
| Celdas evaluadas · fracción que ardió | 30.332 · 28 % | 63.862 · 11 % |
| AUC de la probabilidad | **0,64** | 0,63 |
| AUC del tiempo de llegada | 0,65 | 0,63 |
| AUC del tiempo de llegada isótropo | 0,53 | 0,70 |
| AUC de la distancia al perímetro inicial | 0,46 | **0,77** |
| Brier de la probabilidad (27 miembros) | 0,318 | 0,262 |
| Brier del determinista | 0,416 | 0,286 |
| Brier del isótropo | 0,294 | 0,859 |
| Brier de la climatología (la fracción que ardió, en todas las celdas) | **0,201** | **0,095** |

- **El día de viento, el modelo ordena mejor que la distancia**: AUC 0,64 frente a 0,46. La distancia ese día es peor que el azar porque el fuego avanzó 6–13 km a favor del viento y nada por la cola. **El día de calma, la distancia ordena mejor** (0,77).
- **La probabilidad mejora a la versión determinista** (Brier 0,318 frente a 0,416 y 0,262 frente a 0,286), **pero ninguna versión bate a la climatología**, que además conoce la fracción final quemada. Las probabilidades son demasiado rotundas: de lo que da por casi seguro (≥ 95 %) ardió el 39 % el 24→25 y el 21 % el 26→27, y de lo que da por casi imposible (< 5 %) ardió el 8 % en ambos casos (saltos y focos nuevos).
- Que los dos días elijan el mismo k de una rejilla gruesa no demuestra que k sea conocido. Su dispersión estimada se anula y el conjunto no representa cambios de régimen, extinción ni procesos ausentes. Por eso se presenta como "probabilidad modelada", en clases anchas, y no como una probabilidad calibrada. Con perímetros diarios solo se puede validar a ~24 h; las de 3 y 6 h no tienen con qué compararse.

## 5. La consulta a un modelo de IA: lo derivado frente a lo comprobado

Se le pidió (con razonamiento máximo y solo lectura del repositorio) la derivación, los supuestos, las unidades, el algoritmo y una comprobación numérica de las tres preguntas. Su respuesta completa queda en el scratchpad de la sesión. Antes de llevar nada aquí se comprobó con código, y contra los perímetros de EMS cuando la afirmación lo permitía.

| # | Afirmación del modelo | Tipo | Cómo se comprobó | Resultado |
|---|---|---|---|---|
| 1 | La actualización horaria aplicaba las velocidades nuevas hacia atrás: en un corredor que pasa de 1 a 2 m/min a los 60 min, llegada a 100 m en 60 min en vez de 80; de 1 a 0,5, en 200 en vez de 140 | Derivado y medido por el modelo | Prueba del corredor en `test_modelo.py`: con el código anterior fallaban 3 de 4 casos | **Confirmado y corregido**: los 4 casos homogéneos pasan a 10⁻⁶. R15 añadió un corredor heterogéneo que aún fallaba (75 frente a 90 min); ahora se conserva la posición física en cada tramo de celda (§2.2) |
| 2 | 16 vecinos deforman la elipse: hasta +20,5 % de tiempo con L = 2 y +86,6 % con L = 4 en mitad del mayor hueco entre direcciones | Fórmula derivada y medida en nuestro propagador | Prueba con L = 1,6 en mitad del hueco: el exceso medido coincide con su fórmula a ±0,5 puntos (12,5 % con 16 vecinos, 6 % con 32) | **Confirmado.** Pero en este incendio L ≤ 2,1 (mediana 1,1–1,6): cota del peor caso del 23 % para L = 2,1; el 6–13 % corresponde a L ≈ 1,3–1,6. El área de una elipse exacta se recupera en un 90–94 % con 16 vecinos y en un 96–98 % con 32 para L = 1,3–1,6 (84 % y 93 % con L = 2, como midió también el verificador de modelos), casi igual con el viento alineado o en mitad del hueco: es un encogimiento casi uniforme que absorbe k. Contra EMS, 32 vecinos cambian poco frente a 16 (0,268 frente a 0,262; 0,17; 0,11; 0,13). El coste ×2,7 es una medición anterior a R15 |
| 3 | Viento y pendiente se combinan en el plano de la ladera; en una ladera del 100 %, 1.000 m al noreste tardan 133,876 min, no 177,177 | Derivado | Implementado como métrica de Randers; la prueba del caso oblicuo da su valor a 10⁻⁴, y φe = √(φw² + φs²) con efectos perpendiculares | **Confirmado y adoptado.** Su efecto en EMS no se ha aislado (las laderas de la zona están lejos del 100 %) |
| 4 | Medir solo en el soporte común: AOI y huella de las dos delineaciones | Opinión metodológica | El AOI del 24 jul dejaría fuera 5.733 ha de crecimiento real: solo el 2,6 % tenía dNBR > 0,27 el 24, frente al 89 % de lo ya quemado | **Adoptado en parte**: huellas y zonas no analizadas de ambas; AOI solo de la posterior |
| 5 | Auditar EMS antes de calibrar: con nuestras cifras, "desaparecen" 593, 10, 1.710 y 3.215 ha entre delineaciones | Derivado de nuestras cifras | Medido a 20 m: 587, 21, 1.696 y 3.315 ha, ninguna bajo zonas no analizadas | **Confirmado.** Se corrige con perímetros acumulados, islas < 100 ha rellenas y el 26 jul completado con S2A (apartado 3.1) |
| 6 | Ajustar un solo factor global k; el factor de viento y k son casi intercambiables (R ∝ k·WAF^B), y un segundo parámetro solo si mejora la validación transferida | Derivado y opinión | WAF 0,2 / 0,4 / 0,6 con k reajustado; contraste pasto/leñoso con el protocolo de la app | **Confirmado.** k compensa el WAF en la velocidad (1,26 / 0,60 / 0,37) y la forma cambia poco (0,23 / 0,26 / 0,27). En el protocolo de la app el segundo parámetro iguala el 24→25 (0,31) y empeora el 26→27 (0,15 frente a 0,16); dejando uno fuera mejora los cuatro intervalos (§3.4). Pero un solo k tampoco se transfiere entre días de régimen distinto ni entre modos de siembra (apartado 3.3) |
| 7 | Igualar el área mide la forma, no la capacidad de predecir; hay que validar dejando un intervalo fuera y en orden temporal | Metodológico | — | **Adoptado**: se dan las dos lecturas por separado |
| 8 | El atajo T(k) = T(1)/k, que daría la probabilidad con una sola simulación, solo es exacto con campo estacionario | Derivado | Medido: con campo fijo, T(k = 0,6)/T(k = 1,2) = 2,000000; con viento horario, mediana 1,97 y p10–p90 1,81–3,35 | **Confirmado**: la probabilidad necesita varias simulaciones |
| 9 | Probabilidad de alcance con cuadratura de Gauss-Hermite de 3 × 3 (9 simulaciones, pesos positivos) sobre un giro y un factor de velocidad comunes; validarla con Brier al horizonte observado | Método | Implementado en `riesgo.py` con las incertidumbres medidas (25°, 0,30). En el protocolo publicado con rejilla gruesa, σ(log k) = 0: los 27 nodos repiten 9 trayectorias distintas | **Adoptado con límites.** Mejora el Brier de la versión determinista (0,318 frente a 0,416), pero no bate a la frecuencia base observada y la dispersión incluye el día evaluado: es un contraste retrospectivo (apartado 4) |
| 10 | A 30 m (67 M de aristas, ~0,8 GB) no hay "pocos segundos": calcular a 100 m con una banda alrededor del frente y usar los 30 m solo para dibujar | Estimación | Medido a 100 m (apartado 2.4); 30 m sin probar | **Adoptado** |
| 11 | Usar un *level set* en banda estrecha en vez del grafo | Opinión | No implementado: el grafo corregido pasa las pruebas analíticas y su sesgo, medido, es pequeño para las elipses de este incendio | **No adoptado**; queda como mejora |
| 12 | No guardar todas las submallas ni todos los campos horarios | Ingeniería | Lo sufrimos: la calibración llegó a 13 GB de RAM | **Confirmado y corregido** (caché de 4 submallas) |
| 13 | La meteorología de archivo da una reconstrucción, no un pronóstico | Metodológico | — | Declarado como límite |

Además, su revisión de `calibrar.py` señaló que la asignación de combustible desde WorldCover (todo el arbolado alto como modelo 7) era arbitraria. Ya estaba sustituida por el MFE, y el modelo de WorldCover se conserva solo como comparación.

## 6. Qué significa para el reto

- **Solo en los escenarios 2 y 4**: hace falta combustible, relieve y viento, que son datos externos. En el 1 y el 3 no hay modelo de propagación; queda la intensidad (R03). La velocidad medida de R02 necesita la otra pasada, que es un dato público: solo cabe en los escenarios 2 y 4.
- **Qué construir en F3 (vista 3D y predicción)**:
  1. Precalcular y llevar sin conexión `data/external/propagacion/` (~145 MB): combustible del MFE, relieve, viento horario del 22 al 30 jul, perímetros corregidos. Mejor guardado ya a 100 m para cargarlo en menos de 1 s.
  2. Portar `modelo.py` (numpy, scipy y la biblioteca estándar; ~450 líneas) al núcleo de la app tal cual, con `test_modelo.py`.
  3. Flujo: el detector de fuego activo de la base da las semillas → `propagar` con el viento de las horas siguientes y **k calibrado con la rejilla fina**, conservando el perfil de pérdida y la sensibilidad del área → tiempo de llegada, probabilidad y longitud de llama → texturas PNG e isocronas GeoJSON sobre el `TerrainLayer` de deck.gl (o el terreno de MapLibre) con el relieve a 30 m. Para transferir del 26→27 al 24→25 en este episodio, k = **0,8017** da J = **0,31** y área **×1,65**; mostrar también k = 0,5477–0,8888, con J = 0,25–0,31 y área ×0,86–1,90. Es una sensibilidad, no un intervalo de confianza. k = 0,8888 reproduce el protocolo grueso publicado, pero no debe fijarse como valor robusto de la app.
  4. Precalcular para la demo los 27 miembros de la probabilidad; en directo basta el determinista (2–7 s).
- **Para la imagen candidata del reto (24 jul, S2C)**, el caso fuerte de la demo: "con el fuego activo que vemos a las 13:20 hora peninsular y el viento de esa tarde, el modelo dibuja hacia dónde corre", y al lado el perímetro de EMS del día siguiente (SPOT, 25 jul 12:28 hora peninsular), como referencia retrospectiva. Citar la rejilla: la gruesa publicada da Jaccard 0,31, área ×1,90 y Jaccard 3,0 veces el del isótropo; la fina, con k transferido 0,8017, da J = 0,31 y área ×1,65. El rango entre los dos candidatos gruesos es J = 0,25–0,31 y área ×0,86–1,90. Se usa k calibrado en un intervalo posterior y los perímetros acumulados comparten información; no es un pronóstico independiente del 24 jul.
- **Qué no prometer**:
  - una predicción fina en días de viento flojo: ahí el modelo no supera a un buffer;
  - una velocidad válida para otro incendio: k es de este episodio;
  - extinción, saltos o fuego de copas: no están.
- **Cómo contarlo**: "propagación potencial calibrada con los perímetros de Copernicus EMS del 24 al 28 de julio", siempre con su incertidumbre (probabilidad o isocronas p10/p90) y nunca una cifra sola. Es la familia de simulador que consta en los servicios de Madrid, Castilla y León y Castilla-La Mancha (Wildfire Analyst y FlamMap), lo que da credibilidad ante Indra.

## 7. Cómo reproducirlo

Desde la raíz del repo, con `data/external/` regenerado (`docs/preparacion.md` §4):

```bash
D=research/prototipos/r4-propagacion
uv run $D/datos.py          # datos de entrada en data/external/propagacion/ (~5 min la primera vez, necesita red)
uv run --with pytest --with-requirements $D/calibrar.py pytest $D -q
uv run $D/calibrar.py       # calibración y validación con EMS → resultados.json (~25 min)
uv run $D/sensibilidad.py   # fuente de viento y segundo parámetro → sensibilidad.json (~30 min)
uv run $D/sensibilidad.py mosaico   # mosaico de mapas oficiales de combustible (necesita su ráster, ver abajo)
uv run $D/riesgo.py         # capas de riesgo y validación probabilística → riesgo.json (~10 min)
uv run $D/figuras.py        # figuras/*.png
```

Para reproducir las cifras corregidas de R15 con las entradas ya descargadas, sin volver a escribirlas:

```bash
D=research/prototipos/r4-propagacion
uv run $D/recalcular_revision.py  # calibración, sensibilidad, riesgo y figuras, en serie
uv run $D/auditar_revision.py     # conteos independientes del 24→25 y contraste sin completar EMS con S2A
uv run $D/sensibilidad_k_revision.py  # solo los dos días con fuego, rejilla fina de k
uv run --with pytest --with-requirements $D/calibrar.py pytest $D -q
```

El primer script admite también una sola etapa: `calibracion`, `sensibilidad`, `riesgo` o `figuras`. Deja las capas corregidas en `capas_revision/` dentro del prototipo; el segundo deja `auditoria_revision.json`. El tercero añade `sensibilidad_k` a ese JSON y se puede ejecutar por separado con las entradas locales: son 34 simulaciones, sin repetir la calibración completa ni modificar los resultados gruesos. Las pruebas de datos se omiten si falta `data/external/`. Usan las dependencias que ya tenía `calibrar.py`, incluidas rasterio y pyproj. Las duraciones indicadas en los comandos del pipeline original son históricas (§2.4).

- `datos.py` descarga solo la ventana de los COG remotos (GLO-30, WorldCover, ETH), pagina el WFS del MFE y pide Open-Meteo en tandas con pausas (límite de 600 llamadas por minuto). Deja ~145 MB en `data/external/propagacion/`, fuera de git.
- `sensibilidad.py mosaico` usa el mosaico Anderson 13 a 20 m (Madrid CAM 2015, Toledo CLM 2016, Ávila MFE, relleno WorldCover) que montó el investigador de combustible con sus comandos (apartado 1.1). No lo regenera `datos.py`: para la app, lo sencillo es el MFE, que cubre todo con un solo servicio.

## 8. Límites

- **k es un factor efectivo de este episodio.** Recoge la extinción, las pavesas, el fuego de copas y los errores del combustible. No vale para otro incendio sin recalibrar, y el modelo da "propagación potencial con el régimen de extinción de estos días", no un fuego libre ni una cota superior.
- **Focos secundarios y nuevas igniciones** no están modelados. El 67 % del área nueva del 24→25 está desconectada del perímetro anterior (mediana 6,3 km, según el investigador de validación), y casi nada de ella está junto a zonas sin analizar o a frentes activos: son focos secundarios o igniciones nuevas. Eso limita cualquier modelo de frente continuo (en la figura de pronóstico, el azul del norte).
- **Viento sin ajuste al relieve.** IFS (9 km) o AROME (1,5 km) interpolados; WindNinja está probado (51–97 s por dirección a 100 m) pero no integrado. Frente a las estaciones de la zona, los modelos se quedan cortos en una (Robledo) y se pasan en otras dos: no hay un factor fijo.
- **El relieve es un DSM** (GLO-30 incluye el dosel): frente al MDT25 del IGN, p95 de +6,6 m y pendiente ±3°. El MDT25 se puede bajar por la OGC API del IGN en 35 teselas (lo probó el verificador al final de la sesión), pero no se ha integrado.
- **Combustible de 2015–2021** y mapas que coinciden poco entre sí (43–57 % por familia). Las cicatrices de 2019–2021 vienen con modelo 0 y se reasignan por WorldCover; las de 2025 (Navaluenga y Méntrida, en julio de 2025 según la UME) no están en el MFE.
- **Humedad del combustible muerto uniforme en el espacio** (media de la zona, que va de 400 a 2.200 m) y viva constante.
- **Validación con un solo incendio y 4 intervalos diarios**, con cambios de sensor en EMS (Sentinel-2, SPOT, WorldView-2), zonas no analizadas por el humo (no faltan al azar) y un perímetro del 26 jul completado con S2A (lo añadido lo confirma EMS el 28 jul en un 76 %).
- **Meteorología de archivo**: es una reconstrucción condicionada al tiempo que hizo, no un pronóstico con las pasadas disponibles a la hora de emitirlo (Open-Meteo tiene una API de pasadas anteriores; no se probó).
- **Sesgo angular de 16 vecinos**: la fórmula en llano da hasta un **23 %** de tiempo de más para L = 2,1 en la dirección peor resuelta (6–13 % corresponde a elipses menos alargadas, L ≈ 1,3–1,6). No se implementó un *level set* sin direcciones fijas.
- **Las probabilidades solo se validan al horizonte de las delineaciones (~24 h).** Las de 3 o 6 h no tienen observaciones con las que compararse (salvo MTG, con un hueco justo en la gran carrera).
- **Cálculo a 100 m.** A 30 m (4,2 millones de celdas) no se ha probado; la extrapolación del modelo da 3,5–4 min por día simulado con este método.

## Fuentes

**Modelo y ecuaciones**

- Rothermel, R. C. (1972). *A mathematical model for predicting fire spread in wildland fuels*. USDA FS INT-115.
- Albini, F. A. (1976). *Estimating wildfire behavior and effects*. USDA FS INT-GTR-30.
- Anderson, H. E. (1982). *Aids to determining fuel models for estimating fire behavior*. INT-GTR-122. doi:10.2737/INT-GTR-122
- Anderson, H. E. (1983). *Predicting wind-driven wild land fire size and shape*. INT-RP-305.
- Scott, J. H. y Burgan, R. E. (2005). *Standard fire behavior fuel models*. RMRS-GTR-153. doi:10.2737/RMRS-GTR-153
- Andrews, P. L. (2012). *Modeling wind adjustment factor and midflame wind speed for Rothermel's surface fire spread model*. RMRS-GTR-266.
- Andrews, P. L. (2018). *The Rothermel surface fire spread model and associated developments*. RMRS-GTR-371.
- Andrews, P. L. y Rothermel, R. C. (1982). *Charts for interpreting wildland fire behavior characteristics*. INT-GTR-131.
- Byram, G. M. (1959). Combustion of forest fuels. En Davis (ed.), *Forest fire: control and use*.
- Finney, M. A. (1998). *FARSITE: Fire Area Simulator — model development and evaluation*. RMRS-RP-4.
- Finney, M. A. (2002). Fire growth using minimum travel time methods. *Can. J. For. Res.* 32:1420. doi:10.1139/x02-068
- Cohen, J. D. y Deeming, J. E. (1985). *The National Fire-Danger Rating System: basic equations*. PSW-GTR-82 (humedad de equilibrio de Simard, 1968).
- pyretechnics 2026.8.10 (Spatial Informatics Group), usado como referencia de Rothermel: https://pyregence.github.io/pyretechnics/
- `firelab/behave` (USFS, dominio público), tablas de modelos de combustible y caso de prueba.

**Artículos del encargo** (resumidos por el investigador de modelos): arXiv 2110.03364 (Javaloyes et al., SIAM J. Appl. Algebra Geom. 2023), 2412.18931 (Dehkordi 2024; errores en el apéndice), 2502.18738 (PyTorchFire, Env. Model. Softw. 2025), 2609.01675, 2606.11676, 1804.03995 (Farguell et al., ICCS 2018) y PMID 30602261 (Cardil et al., J. Environ. Manage. 2019).

**Validación y riesgo**

- Pontius, R. G. et al. (2008). Comparing the input, output, and validation maps for several models of land change. doi:10.1007/s00168-007-0138-2
- Filippi, J.-B. et al. (2014). Evaluation of forest fire models on a large observation database. *NHESS* 14:3077. doi:10.5194/nhess-14-3077-2014
- Cruz, M. G. y Alexander, M. E. (2013). Uncertainty associated with model predictions of surface and crown fire rates of spread. doi:10.1016/j.envsoft.2013.04.004
- Cardil, A. et al. (2019). Adjusting the rate of spread of fire simulations in real-time. *Ecol. Model.* 395:39. doi:10.1016/j.ecolmodel.2019.01.017
- Cardil, A. et al. (2023). Performance of operational fire spread models in California. *Int. J. Wildland Fire* 32:1492–1502. doi:10.1071/WF22128
- Salis, M. et al. (2016). doi:10.1071/WF15081 · Benali, A. et al. (2017). doi:10.1016/j.scitotenv.2017.03.106 · Benali, A. et al. (2023), PT-FireSprd. doi:10.5194/essd-15-3791-2023
- Finney, M. A. et al. (2011). FSPro. doi:10.1007/s10666-010-9241-3 · Technosylva, modo probabilístico de Wildfire Analyst.
- Contrato de Castilla y León con Tecnosylva: TED 1686-2024.

**Datos**

- MFE, foto fija del IEPNB (MITECO): WFS `https://geoserver.iepnb.es/geoserver/wfs`, capa `foto_fija_mfe:ff_uso`.
- Modelos de combustible de la Comunidad de Madrid (IDEM, `ZonasRiesgo:BOPC_MODELOS_COMBUSTIBLES`); de Castilla-La Mancha (GEACAM, servicio `ModComb_Municipios_CLM_v2`).
- Su, Y. et al. (2025). Canopy height and biomass distribution across the forests of Iberian Peninsula. *Sci. Data* 12:678. doi:10.1038/s41597-025-05021-9
- Lang, N. et al. (2023). A high-resolution canopy height model of the Earth. doi:10.1038/s41559-023-02206-6
- Copernicus DEM GLO-30 (AWS `copernicus-dem-30m`); ESA WorldCover 2021 v200; Copernicus HRL Tree Cover Density y Forest Type 2018.
- Open-Meteo: API de archivo y de *historical forecast* (CC BY 4.0).
- Copernicus EMS, EMSR900: https://mapping.emergency.copernicus.eu/activations/EMSR900/
- Yebra, M. et al. (2024). Globe-LFMC 2.0. *Sci. Data* 11:332. doi:10.1038/s41597-024-03159-6
- Forthofer, J. M. et al. (2014). WindNinja. doi:10.1071/WF12089
