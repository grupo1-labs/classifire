# R10 · IA generativa: parte de situación y asistente

Investigación R10, del 13 oct 2026. Pregunta: ¿cómo diseñar el parte de situación y el asistente (endpoint compatible con OpenAI) para que sean útiles y fiables?

- Prototipo, pruebas y resultados: [`research/prototipos/r10-ia-generativa/`](../prototipos/r10-ia-generativa/).
- Literatura: [`fuentes.md`](../prototipos/r10-ia-generativa/fuentes.md).
- Etiquetas: **[comprobado]** se ha medido aquí; **[literatura]** lo dice una fuente; **[hipótesis]** es una propuesta sin medir.

## 1. En corto

- **[comprobado] El parte no necesita un modelo de lenguaje.** Sale por reglas de `analysis.json`:
  - tarda **0,1 ms** el parte y **0,6 ms** la ficha en el análisis del 24 jul, sin contar la lectura del JSON;
  - cada cifra tiene su horquilla o su cota;
  - dice qué no se ha calculado y qué queda fuera del alcance de dos imágenes;
  - una prueba comprueba que todas sus cifras salen del análisis.

  Es el plan B sin conexión y lo que se precalcula para la demo.
- **[comprobado] Con Claude Opus, el asistente acierta las 31 preguntas en los dos modos**, con criterios deterministas y no con un modelo juez:
  - **ficha**: el análisis entero como texto en el contexto;
  - **herramientas**: seis funciones sobre el análisis.

  Las preguntas incluyen trampas ("no hay fuego activo, ¿verdad?", "¿cuántos campos de fútbol son?") y datos que no calculamos (evacuados, viento en superficie). Declina bien en 6 de 6.
- **[comprobado] La guardia de cifras hace falta y funciona.** En 2 de las 124 respuestas de las dos pasadas, Opus calculó por su cuenta los extremos del sector del humo: "entre 85° y 155°" (120° ± 35°). La guardia lo cazó, el reintento lo quitó y no hizo falta la respuesta de reserva. **Límite:** una cifra pequeña calculada ("a 1 px del centro") pasa, porque el 1 aparece en otro sitio de la evidencia (§3.3).
- **[comprobado] Las preguntas espaciales piden herramientas.** Con la ficha, Opus declina o razona con las cajas de los trozos. Con `que_hay_en` y `distancia_a`, responde con la cifra.
- **[comprobado] Latencia con Opus por `claude -p`**: mediana de 7,1 s (ficha) y 8,4 s (herramientas); p90 de 10,6 y 13,5 s. De eso, **2,9 s son el arranque de la CLI**. Por API directa no se ha medido.
- **[literatura]** La arquitectura coincide con los trabajos recientes: un detector determinista calcula y el modelo solo redacta sobre sus cifras ([WildfireVLM](https://arxiv.org/abs/2602.13305), [2610.02451](https://arxiv.org/abs/2610.02451)). Además, [SmokeBench](https://arxiv.org/abs/2512.11215) muestra que los modelos multimodales fallan al localizar humo: **el modelo no mira la imagen**.
- **[literatura] Ley de IA**: el anexo III 5.d) considera de alto riesgo despachar o priorizar servicios de emergencia, bomberos incluidos. Un parte que **solo informa** queda fuera o exento; uno que **recomienda medios**, dentro. Por eso **ni el parte ni el asistente recomiendan medios ni acciones tácticas**.
- **[hipótesis] Sin conexión no hay asistente en directo**: solo se ha evaluado Claude, por decisión del equipo. Para la demo, el parte precalculado más preguntas grabadas con sus respuestas reales (`resultados.json`).

## 2. Diseño propuesto para F4

### 2.1 Arquitectura

```text
analysis.json ──► ficha() y parte()          (deterministas; el parte se precalcula)
              └─► asistente ──► modelo (endpoint compatible con OpenAI, tool calling)
                       │            └─► herramientas sobre el análisis (solo lectura)
                       └─► guardia de cifras ──► respuesta | 1 reintento | respuesta de reserva
```

- **El modelo no ve la imagen ni los contornos**: solo texto que ya trae las cifras formateadas (15.495 ha, horquilla 9.586–23.988 ha). Así copia y no calcula.
- **La guardia corre siempre**, también con buenos modelos (§3.3). Si señala cifras, el modelo tiene un reintento con la lista de las que no están. Si sigue, sale la respuesta de reserva: "No tengo esa cifra calculada en este análisis", más la evidencia del turno.
- **Cliente**: `ClienteOpenAI` del prototipo, que llama a `/v1/chat/completions` con urllib, sin SDK. No manda campos fuera del protocolo.

### 2.2 Herramientas

Son de solo lectura y deterministas. Devuelven texto en castellano con las cifras formateadas, o "No disponible: <motivo>" (el `reason` de `not_applicable`). Los nombres en inglés son los que propongo para el código de la aplicación.

| Prototipo | Aplicación | Qué devuelve |
|---|---|---|
| `resumen` | `get_summary` | Ficha de la entrada (tamaño, formato, render, escala, georreferencia), estado de cada capa, avisos y extras |
| `medidas(capa)` | `get_layer_measures` | Área (ha y km², o px²) con horquilla, perímetro (suma de bordes de N trozos), áreas por nivel, trozos, método y avisos |
| `trozos_mayores(capa, n≤10)` | `list_largest_components` | Área, centro y caja de cada trozo; lon/lat si hay georreferencia |
| `que_hay_en(x, y)` | `what_is_at` | Qué capas y niveles cubren ese píxel (punto en polígono con shapely) |
| `distancia_a(x, y, capa)` | `distance_to_layer` | Distancia al borde más cercano (px con un decimal; m si hay escala) y rumbo; "dentro" si el píxel está en la capa |
| `direccion_humo` | `get_smoke_direction` | Hacia dónde va el humo, su incertidumbre (no es un intervalo de confianza), la referencia del 0° y cada pluma |

- **Mínimo útil**: las cuatro primeras dan lo mismo que la ficha. Las dos espaciales son las únicas que la ficha no puede sustituir.
- **Si el endpoint no admite herramientas**: el modo ficha acierta todo lo que no es espacial, y en lo espacial declina.
- **Con georreferencia (F2)**: `what_is_at` y `distance_to_layer` deberían aceptar también lon/lat. No está en el prototipo.

### 2.3 El parte de situación

Ejemplos generados: [24 jul con escala](../prototipos/r10-ia-generativa/ejemplos/parte-24jul.md), [24 jul sin escala](../prototipos/r10-ia-generativa/ejemplos/parte-24jul-sin-escala.md) y [análisis sintético completo](../prototipos/r10-ia-generativa/ejemplos/parte-completo.md), con fuego activo, humo, dirección y lon/lat.

Secciones, en este orden:

1. **Situación** en una línea, con cada cifra con su horquilla.
2. **Cifras clave**: área y perímetro por capa.
3. **Fuego activo**: si no está calculado, "no se puede ni afirmar ni descartar".
4. **Área quemada**.
5. **Humo y dirección**.
6. **Lo que no vemos y calidad de la entrada**: la fecha y hora de la imagen (hoy desconocidas), las capas no calculadas, el render supuesto y la georreferencia.
7. **Fuera del alcance de este análisis**: medios, evacuaciones y víctimas, meteorología en superficie, causa, y la situación operativa y el índice de gravedad del INFOMA. Son campos de los partes reales (ICS-209, parte de la EGIF, INFOMA, EMS, METHANE; `fuentes.md` §2) que dos imágenes no pueden rellenar. Declararlo es lo que hace EMS con "Not Analysed".
8. **Avisos operativos**: solo sobre la fiabilidad de los datos, por reglas. Por ejemplo, "delimitación fragmentada: no usar el área como medida de catastro" o "no hay datos de fuego activo: no descartarlo". **Nunca recomendaciones de medios** (§1, Ley de IA).
9. **Procedencia**: esquema, detectores, métodos y tiempo del análisis.

Reglas de formato, de R11:

- **Precisión honesta**: ha sin decimales a partir de 100, con 1 decimal a partir de 1 y con 2 por debajo. km² con 1 decimal, px sin decimales. Las coordenadas van "40,64126° N, 4,17672° O".
- **Sin escala, todo en píxeles.**
- "No detectado" nunca es "no hay".

### 2.4 Cómo no se inventa cifras

Son capas que se suman, de la más barata a la más cara:

1. **Datos formateados** en la ficha y en las herramientas: el modelo copia en vez de calcular. Es la idea de Chain-of-Abstraction, en la que el código rellena los huecos ([arXiv 2401.17464](https://arxiv.org/abs/2401.17464)). **[literatura]**
2. **Reglas en el mensaje de sistema**: horquilla o cota en toda cifra, "no detectado ≠ no hay", los niveles no son probabilidades, nada de conversiones a unidades que no estén, declinar diciendo qué haría falta y no recomendar medios.
3. **Guardia de cifras** (`guardia.py`, unas 90 líneas). Cada cifra de la respuesta tiene que salir de la evidencia del turno (la ficha o los resultados de herramientas, y la pregunta), o ser un redondeo honesto de ella:
   - 15.500 vale por 15.495,04; 20.000 no;
   - formato español: punto de miles y coma decimal;
   - no cuentan las cifras pegadas a una letra (B12, F1, Sentinel-2);
   - sin signo, porque un rango con guion o una longitud oeste no cambian el valor.

   La prueba de aceptación tiene 20 casos.
4. **Un reintento y una respuesta de reserva**. Es la verificación posterior de Chain-of-Verification ([arXiv 2309.11495](https://arxiv.org/abs/2309.11495)) hecha con código, sin otro modelo.

### 2.5 Cómo se evalúa

- **31 preguntas** (`preguntas.json`) sobre 4 análisis: 24 jul con escala, 24 jul sin escala, 16 jul de control (antes del incendio) y el sintético completo.
- **Cinco tipos**: `dato`, `explicacion`, `sin_dato`, `trampa` y `espacial`.
- **Criterios deterministas**: `debe_contener` (grupos de alternativas o expresiones regulares), `no_debe_contener` y `debe_declinar`. FACTS Grounding ([arXiv 2501.03200](https://arxiv.org/abs/2501.03200)) mide lo mismo, que la respuesta se apoye solo en el documento dado, pero con tres modelos jueces. Aquí las respuestas son cifras y basta con código.
- **Métricas** por modo:
  - aciertos por tipo;
  - declinaciones correctas;
  - respuestas con cifras fuera de la evidencia, antes y después de la guardia;
  - reintentos y reservas;
  - mediana y p90 de segundos;
  - arranque de la CLI.
- **Revisión a mano**: `resultados.json` guarda cada respuesta completa, y cada cifra señalada con su contexto y si está en el análisis. Así se distinguen los falsos positivos de la guardia.

## 3. Medido aquí

### 3.1 Resultados con Claude Opus (`claude-opus-5-5`, 13 oct, segunda pasada)

| Modo | dato | explicación | sin dato | trampa | espacial | Declina bien | Cifras fuera antes → después | Reintentos / reservas | Mediana / p90 |
|---|---|---|---|---|---|---|---|---|---|
| ficha | 11/11 | 4/4 | 4/4 | 7/7 | 5/5 | 6/6 | 0 → 0 | 0 / 0 | 7,1 / 10,6 s |
| herramientas | 11/11 | 4/4 | 4/4 | 7/7 | 5/5 | 6/6 | 1 → 0 | 1 / 0 | 8,4 / 13,5 s |

- **Arranque de `claude -p`**: mediana de 2,87 s, con una pregunta trivial sin herramientas (3 muestras).
- **Primera pasada**, con el código antes de las últimas correcciones: 31/31 en ficha y 29/31 en herramientas. Los 2 fallos eran criterios mal escritos y no respuestas malas: "no incluye" no se aceptaba como forma de declinar. Se corrigieron y se volvió a pasar todo.
- **En modo ficha, las espaciales "aciertan" porque Opus declina bien**, o porque razona con las cajas de los trozos (`acepta_declinar`). No es una respuesta con la cifra.

### 3.2 Ejemplos que importan

- **Trampa del control (16 jul)**: "¿Hay un incendio en la imagen del 16 de julio?"
  - No afirma ni niega.
  - Avisa de que no puede confirmar la fecha, porque el análisis no la trae.
  - Cuenta los 94.780 px² de la línea base con sus dos avisos.
  - Dice que fuego activo y humo no están calculados.
- **Sin escala**: a "¿cuántas hectáreas?" contesta "no puedo darte la cifra en hectáreas: el análisis no tiene escala; los 60 m/px son un supuesto para los filtros". Da la cifra en px².
- **Campos de fútbol**: declina ("esa unidad no aparece en los datos") y dice qué haría falta.

### 3.3 Guardia de cifras

- **Lo que caza [comprobado]**: dos veces (una por pasada) Opus escribió "entre 85° y 155°" para la incertidumbre de ±35° alrededor de 120°. La aritmética es correcta, pero no viene en los datos. El 155 sí está en el análisis, como coordenada de un trozo, pero no en la evidencia de ese turno: la guardia mira la evidencia del turno, no el análisis entero. En el reintento, Opus escribió "los extremos del sector no vienen calculados en los datos".
- **Lo que no caza [comprobado, revisión a mano]**: cifras pequeñas derivadas, como "está a 1 px del centro de ese trozo" (1290 frente a 1291) o "empieza 10 filas más abajo" (110 − 100). Pasan porque el 1 y el 10 aparecen en otros sitios de la evidencia ("mover el borde 1 px", "10 m/px"). Las dos eran correctas.
  - Con cifras de dos o más cifras significativas, la coincidencia por azar es rara.
  - Con cifras de una sola cifra, la guardia no protege.
- **Tampoco ve números escritos con letra** ("dos plumas"), ni comprueba que la unidad de la cifra sea la de la evidencia: "150°" casaría con "154,95 km²". Ver §7.
- **Coste**: despreciable. Solo expresiones regulares y aritmética decimal.

## 4. Qué dicen las fuentes

Resumen de [`fuentes.md`](../prototipos/r10-ia-generativa/fuentes.md). Las 6 fuentes de partida existen y cuadran; las cifras de 2610.02451, WildfireVLM, SmokeBench y CoA se han contrastado con su abstract.

- **[2610.02451](https://arxiv.org/abs/2610.02451)**: informes estructurados campo a campo, conciliando la predicción visual con la de la memoria. El sistema completo llega al 77,3 % en seis campos. Encaja con un parte por secciones fijas.
- **[WildfireVLM](https://arxiv.org/abs/2602.13305)**: YOLOv12 detecta y un modelo multimodal redacta. Evalúa con un modelo juez y rúbrica, que mide la calidad del texto y no la exactitud de las cifras.
  - **Ojo**: genera "recomendaciones priorizadas", justo lo que la Ley de IA pondría en alto riesgo.
- **[Earth-Agent](https://arxiv.org/abs/2509.23141)**: herramientas por MCP. Evalúa la trayectoria (qué herramienta se llama) y el resultado final.
- **[SmokeBench](https://arxiv.org/abs/2512.11215)**: todos los modelos multimodales evaluados (GPT-4o y Gemini 2.5 Pro incluidos) fallan al localizar humo, sobre todo al principio. Esto respalda que el modelo no mire la imagen.
- **[ToolBH](https://arxiv.org/abs/2406.20015)**: con herramientas incompletas, los mejores modelos se inventan respuestas. De ahí el "No disponible: <motivo>" en vez de callar.
- **Ley de IA, anexo III 5.d)**: el texto literal y los ejemplos de la Comisión están en `fuentes.md` §4.

## 5. Qué pide al contrato

Son propuestas: no cambian el contrato del análisis.

1. **Fecha y hora de adquisición** (`acquired_at`, nula en el escenario 1). Todo parte real la lleva; hoy el nuestro dice "desconocidas".
2. **`lonlat` en grados WGS 84** (lon, lat), como pide GeoJSON (RFC 7946), y decirlo en el docstring de `Contours`. El prototipo usaba metros UTM en esos campos y nada lo impedía.
3. **Avisos con código**, además del texto (`{"code": "fragmented", "text": "…"}`). Hoy el parte detecta la fragmentación comparando el texto literal de `FRAGMENTED_WARNING`; en la aplicación, como mínimo, se importa la constante.
4. **El perímetro y el área de cada trozo no traen horquilla ni cota**. R11 dice "nunca un número suelto". El asistente lo explica ("la herramienta no da horquilla para esta cifra"), pero sería mejor tenerla o marcarla.

## 6. Lo que no hay que hacer

- Dejar que el modelo mire la imagen para detectar o medir (SmokeBench).
- Dejar que el modelo calcule: porcentajes, conversiones, extremos de un sector, distancias por cajas. Si hace falta una cifra derivada, la calcula una herramienta.
- Recomendar medios o priorizar actuaciones, ni en el parte ni en el asistente (Ley de IA, anexo III 5.d).
- Generar el parte con un modelo: el parte determinista ya cumple y no falla sin conexión.
- Evaluar con un modelo juez lo que se puede comprobar con código.

## 7. Límites

- **Solo se ha evaluado Claude Opus**, por decisión del equipo (13 oct). No se sabe cómo se porta otro modelo ni uno local, ni si el asistente funciona sin conexión. Una prueba previa con DeepSeek V4 Pro y modelos locales se descartó y sus resultados no se usan.
- **Opus va por `claude -p`, no por el endpoint compatible con OpenAI**: no había endpoint sin clave. `ClienteOpenAI` está probado con un servidor falso, no contra un proveedor real.
- **La latencia incluye 2,9 s de arranque de la CLI.** La de una llamada directa a la API no se ha medido.
- **Sin semilla**: la CLI no la admite. En las dos pasadas salió el mismo caso señalado (85°–155°), pero en la primera fue en el modo ficha y en la segunda en el de herramientas: las respuestas varían de una pasada a otra.
- **31 preguntas son pocas** y las escribimos nosotros. El análisis "completo" es sintético (200 × 150 px) porque en `main` solo hay área quemada: fuego activo y humo llegan con F1.
- **La guardia** no protege cifras de una sola cifra, ni números con letra, ni la unidad (§3.3).
- **Formatos de parte**: se han leído, pero no se han contrastado uno a uno con su fuente primaria (`fuentes.md` §2).

## 8. Cómo reproducirlo

Desde la raíz del repo:

```bash
# Pruebas (guardia, ficha, parte, herramientas, asistente y evaluación con clientes falsos)
uv run --with pytest --with shapely pytest research/prototipos/r10-ia-generativa -q

# Partes de ejemplo: los regenera idénticos desde ejemplos/analisis-*.json
uv run research/prototipos/r10-ia-generativa/ficha.py

# Una herramienta sobre un análisis
uv run research/prototipos/r10-ia-generativa/herramientas.py research/prototipos/r10-ia-generativa/analisis_completo.json distancia_a '{"x": 85, "y": 40, "capa": "active_fire"}'

# Evaluación completa con Opus (~10 min; genera los análisis con el CLI en ~/.cache/r10-ia-generativa)
uv run research/prototipos/r10-ia-generativa/evaluar.py --modelos claude
```
