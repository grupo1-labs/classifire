# Fuentes para F4 (parte de situación y asistente)

Fecha: 13 oct 2026. Encargo R10-L. **[literatura]** = lo dice una fuente leída hoy; **[inferencia]** = deducción mía.

## 1. Las seis fuentes de partida

Las seis existen y el identificador corresponde al título. Ninguna se descarta.

### 1.1 Agente VLM anclado en simulación ([arXiv 2610.02451](https://arxiv.org/abs/2610.02451))

- **[literatura]** Chen et al. (Georgia Tech + Sandia): simulaciones → vídeos etiquetados → "memoria multimodal" de un sistema multiagente sin entrenamiento que recupera episodios de referencia y **reconcilia la predicción visual con la de la memoria** antes de redactar el informe (abstract).
- **[literatura]** En episodios no vistos: memoria de vídeo **51,5 %** de acierto exacto en 4 etiquetas (VLM directo 22,6 %; solo texto 16–17 %); sistema completo **77,3 %** en seis campos del informe. Los informes salen **estructurados** y conservan "predicciones, evidencia y razonamiento" (abstract).
- **Qué aplica a F4**: informe estructurado campo a campo, cada cifra con su procedencia, y un paso de revisión (reglas o modelo) que reconcilia antes de publicar.

### 1.2 Multiagente para incendios ([PMC12900088](https://pmc.ncbi.nlm.nih.gov/articles/PMC12900088/))

- **[literatura]** Sandeep et al. (Sensors 26(3):1070, 2026): **orquestador multiagente + RAG** para VQA sobre datos multimodales, "transparente". Validación: **precisión 0,797, F1 0,736** (abstract).
- **Qué aplica a F4**: evaluar con precisión/F1 preguntas cuya respuesta correcta es la cifra del `Analysis`.

### 1.3 Earth-Agent, herramientas MCP ([arXiv 2509.23141](https://arxiv.org/abs/2509.23141))

- **[literatura]** Feng et al. (Shanghai AI Lab): framework agéntico con **ecosistema de herramientas MCP**, RGB + espectral, ReAct. Evaluación: Earth-Bench, **248 tareas, 13.729 imágenes**, con dos niveles: **trayectoria de razonamiento y resultado final** (abstract).
- **Qué aplica a F4**: mismo protocolo de herramientas en el endpoint OpenAI; evaluar *qué herramienta se llamó* comprueba que la cifra no se inventó.

### 1.4 WildfireVLM ([arXiv 2602.13305](https://arxiv.org/abs/2602.13305))

- **[literatura]** Ayanzadeh et al.: **YOLOv12** detecta fuego y humo (Landsat-8/9, GOES-16); un MLLM convierte esas detecciones (cajas, confianza, clases) en evaluación de riesgo y **recomendaciones priorizadas** (fig. 2). La calidad del razonamiento se valida con **LLM-as-judge con rúbrica compartida** (abstract); campos estructurados: observaciones, comportamiento, propagación, severidad, recomendaciones (fig. 3).
- **Qué aplica a F4**: confirma la arquitectura "detector determinista → datos → modelo que solo redacta", y la rúbrica + juez como evaluación barata. Ojo: la rúbrica mide calidad del texto, no exactitud de cifras.

### 1.5 SmokeBench ([arXiv 2512.11215](https://arxiv.org/abs/2512.11215))

- **[literatura]** Qi, Li y Barnes. Cuatro tareas para MLLM (clasificación, localización por teselas y rejilla, detección) con Idefics2, Qwen2.5-VL, InternVL3, Unified-IO 2, Grounding DINO, GPT-4o, Gemini-2.5 Pro. **Todos fallan en localización, sobre todo al principio**; el **volumen de humo** correlaciona con el rendimiento, el contraste poco (abstract).
- **Qué aplica a F4**: el modelo no debe detectar ni localizar mirando la imagen; solo habla de lo que ya calculó el núcleo.

### 1.6 Detección de cambios + MLLM ([arXiv 2604.14044](https://arxiv.org/abs/2604.14044))

- **[literatura]** Li et al. (CAS): los MLLM tienen "ceguera temporal"; aportan Delta-QA (**180 k** muestras VQA bi/tri-temporales) y Delta-LLaVA.
- **Qué aplica a F4**: poco hoy (una escena por análisis). Respalda que comparar fechas es tarea de un módulo especializado, no del conversacional.

## 2. Formatos reales de parte

### 2.1 ICS-209, Incident Status Summary (NWCG)

**[literatura]** [Formulario PDF](https://fs-prod-nwcg.s3.us-gov-west-1.amazonaws.com/icsproduct/nims-ics-209-wf.pdf) y [guía NIFC 2023](https://www.nifc.gov/sites/default/files/document-media/2023_ICS-209_User_Guide.pdf). Campos: 6 inicio; **7 tamaño actual (ha/acres; "indicar que es una estimación si no es precisa")**; 8 % contenido; 28 eventos significativos; 30 estructuras amenazadas/dañadas/destruidas; 31–32 civiles y respondedores; 35 meteorología; 39 recursos necesarios a 12/24/48/72 h; 42 tamaño final proyectado; 45 coste.

- **Satélite sí**: 7 (con horquilla), 28 (crecimiento, frentes, humo), 42 solo con F3. **No**: 6, 8, 30–32, 35, 39, 45. **[inferencia]** La guía obliga a marcar el tamaño como estimación y solo admite ha, acres, millas², km²: mismo espíritu que nuestra horquilla.

### 2.2 Parte español (EGIF)

**[literatura]** La EGIF se alimenta del Parte de Incendio Forestal, formulario con **más de 150 campos** ([MITECO](https://www.miteco.gob.es/es/biodiversidad/temas/incendios-forestales/estadisticas-datos.html); [modelo PDF](https://www.miteco.gob.es/content/dam/miteco/es/biodiversidad/temas/incendios-forestales/estad%C3%ADstica-iiff/MODELO%20PARTE%20IF.PDF)): localización, tiempos, detección, causa, meteorología, tipo de fuego, medios, **9.3 superficies afectadas (ha)**, índice de gravedad potencial, interfaz urbano-forestal, pérdidas económicas.

- **Satélite sí**: 9.3; localización solo con georreferencia. **No**: el resto. **[inferencia]** Un parte oficial tiene **más campos imposibles que posibles** para un satélite; el nuestro debe declarar qué no da (como hace EMS con "Not Analysed").

### 2.3 INFOMA (Comunidad de Madrid)

**[literatura]** Decreto 59/2017 ([BOCM](https://www.bocm.es/boletin/CM_Orden_BOCM/2017/06/09/BOCM-20170609-1.PDF)): el **índice de gravedad potencial** (0–3) considera topografía, dimensiones, combustibles, **meteorología**, **amenazas a personas e instalaciones**; la **situación operativa** (0–3) depende del daño y de la **disponibilidad de medios**. Ambas las fija la dirección del plan. En la Sierra Oeste (jul 2026) se pidió la **situación operativa 3** por incendios "fuera de capacidad de extinción" ([Europa Press, 23 jul 2026](https://www.europapress.es/madrid/noticia-comunidad-pide-estado-declaracion-situacion-operativa-plan-infoma-20260723221342.html)).
- **Satélite sí**: solo el dato "superficie". **No**: IGP ni situación operativa. **[inferencia]**

### 2.4 Copernicus EMS Rapid Mapping

**[literatura]** Productos para incendios: **DEL** (delineación, rondas de monitorización) y **GRA** (gradación de daños), p. ej. [EMSR925 Segorbe, HDX](https://data.humdata.org/dataset/esp-wildfire-emsr925); el hermano P07 delinea el quemado y gradúa daño con **NBR/NDVI** y LULC ([EMSN206](https://riskandrecovery.emergency.copernicus.eu/EMSN206/?section=products)). En EMSR900 hay capas "Not Analysed" y una clase cauta de daño ("Possibly damaged"); el mapa avisa si el humo impide delinear (`visualizar-incertidumbre.md` §4).
- **Satélite sí**: delineación quemado/activo, humo, zona oculta. **No**: gradación de edificios (VHR), población. **[inferencia]**

### 2.5 METHANE/ETHANE y SITREP (JESIP)

**[literatura]** [JESIP](https://www.jesip.org.uk/joint-doctrine/m-ethane/); [Joint Doctrine v3.1](https://www.jesip.org.uk/wp-content/uploads/2022/03/JESIP_Joint-Doctrine_Version-3.1_April-2024.pdf) §5: **M** incidente mayor (sí/no), **E** localización exacta, **T** tipo, **H** peligros, **A** acceso, **N** víctimas, **E** servicios presentes/requeridos. El SitRep del mando lleva un **estado RAG** (situación, respuesta, evolución), "valoración honesta y defendible" (§9.2).
- **Satélite sí**: T (incendio forestal), parte de H (frentes, humo), localización con georreferencia. **No**: M, A, N, E-servicios, RAG. **[inferencia]**

## 3. Técnicas para no inventar cifras

1. **Huecos que rellena el código (Chain-of-Abstraction).** **[literatura]** El modelo genera la cadena con **placeholders** que luego rellenan herramientas, sin escribir números: +**6 %** de exactitud media, **1,4×** más rápido ([arXiv 2401.17464](https://arxiv.org/abs/2401.17464)). Es el patrón exacto del parte: texto fijo nuestro, valores ya calculados.
2. **Verificación posterior (Chain-of-Verification).** **[literatura]** Borrador → preguntas de verificación independientes → respuesta corregida ([arXiv 2309.11495](https://arxiv.org/abs/2309.11495)). En F4: cada cifra del borrador se comprueba contra `Analysis`.
3. **Grounding + jueces (FACTS Grounding).** **[literatura]** 1.719 ejemplos, contexto hasta 32 k tokens; la respuesta debe estar **íntegramente apoyada en el documento dado**, juzgada por tres modelos jueces ([arXiv 2501.03200](https://arxiv.org/abs/2501.03200)). Es la receta de evaluación de F4: el "documento" es el `Analysis` serializado.
4. **Salida restringida.** **[literatura]** Decodificación constreñida elimina nombres de herramientas inexistentes (ToolGen: **0 %** con restricción; ToolLlama >50 % sin ella) ([arXiv 2410.03439](https://arxiv.org/abs/2410.03439)). En F4: parte como JSON con esquema y herramientas tipadas.
5. **Cautela: las herramientas no bastan.** **[literatura]** ToolBH: los mejores fallan si el conjunto de herramientas es incompleto (Gemini-1.5-Pro 45,3/100, GPT-4o 37,0) ([arXiv 2406.20015](https://arxiv.org/abs/2406.20015)). Sin herramienta: "no está calculado", nunca estimar.

## 4. Ley de IA de la UE (Reglamento 2024/1689)

**[literatura]** Texto literal del anexo III, punto 5, letra d), según el [Service Desk oficial de la Comisión](https://ai-act-service-desk.ec.europa.eu/en/ai-act/annex-3) (el HTML de [EUR-Lex](https://eur-lex.europa.eu/eli/reg/2024/1689/oj) está tras un antirrobot y no pude leerlo directo):

> "AI systems intended to evaluate and classify emergency calls by natural persons or to be used to dispatch, or to establish priority in the dispatching of, emergency first response services, including by police, **firefighters** and medical aid, as well as of emergency healthcare patient triage systems."

Ejemplos oficiales para incendios ([Essential Services, apartado 5(d)](https://ai-act-service-desk.ec.europa.eu/en/essential-services)):

- **[literatura]** **Dentro (alto riesgo)**: predice la evolución del incendio y **además dispara el despacho automáticamente o da una recomendación clara de asignación de personal** para contenerlo.
- **[literatura]** **Fuera**: modela la propagación (viento, temperatura, vegetación) como **pronóstico general**, sin vínculo con el despacho.
- **[literatura]** **Dentro pero exento (art. 6(3)(d))**: inteligencia preparatoria de priorización **evaluada y confirmada por analistas humanos y el mando**; o herramienta que "solo aporta información factual existente de forma estructurada, sin evaluarla para priorizar" (excepción de tarea preparatoria/procedimental, art. 6(3)(a) y (d)).
- **[inferencia]** **Respuesta: sí.** Un parte que solo informa (superficie, frentes, humo, con horquilla, sin priorizar medios) encaja en "fuera" o "exento"; uno que **recomienda o prioriza medios** encaja en "dentro" (alto riesgo si se desplegara). Es gratis redactar el parte sin recomendaciones de asignación. **[literatura, fuente secundaria]** El "Digital Omnibus" habría aplazado las obligaciones del anexo III al 2 dic 2027 ([Confir](https://confir.eu/annex-iii/emergency-services-dispatch)), sin verificar en fuente primaria.

## 5. Modelos pequeños de Ollama con herramientas (≤ 8 GB)

**[literatura]** Según [ollama.com/search?c=tools](https://ollama.com/search?c=tools) (leído hoy) y sus páginas de biblioteca:

- `granite4.1:3b` (**2,1 GB**) y `granite4.1:8b` (**5,3 GB**), 128 K de contexto, "tool use" y salida JSON estructurada ([biblioteca](https://ollama.com/library/granite4.1)).
- `tev1:latest` (**4,4–4,5 GB**), 256 K de contexto, herramientas ([biblioteca](https://ollama.com/library/tev1)).
- **[inferencia]** El resto con "tools" en la búsqueda (qwen3.8 27b, ornith 9b, nimble 9b…) roza o supera 8 GB sin tamaño verificado; comprobar con `ollama show <modelo>`.

## 6. Resumen para la otra sesión

Lo más útil para F4: (1) el patrón de 2610.02451 y WildfireVLM — **detector determinista, modelo que solo redacta sobre sus cifras, informe estructurado con evidencia por campo y un paso que reconcilia predicciones antes de publicar**; (2) la técnica anti-invención más barata es CoA (huecos que rellena el código) + verificación tipo CoVe contra el `Analysis`, evaluado con preguntas cuya respuesta es la cifra calculada (método de Earth-Bench/FACTS); (3) de los formatos reales, solo superficie, frentes, humo y localización con georreferencia son rellenables; declarar lo no analizado como EMS; (4) informar queda fuera de la letra d) del anexo III y recomendar medios entra: evitar recomendaciones de asignación cuesta cero.

Ninguna de las seis fuentes fallaba: todas existen y el identificador corresponde al título. El ICS-209 ya no está en la URL antigua de NWCG; usé el PDF oficial en S3 y la guía del NIFC. No pude leer el HTML de EUR-Lex (antirrobot AWS WAF); el texto literal del anexo III 5.d) se verificó contra el Service Desk oficial de la Comisión. Sin verificar: el aplazamiento del "Digital Omnibus" en fuente primaria y los tamaños de todos los modelos de Ollama salvo granite4.1 y tev1.
