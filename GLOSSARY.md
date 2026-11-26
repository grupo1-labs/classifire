# Reto Indra · detección y caracterización de incendios

Herramienta que, a partir de dos imágenes Sentinel-2 de un incendio (True Color y SWIR), detecta dónde arde, qué se ha quemado y cuánto, y lo muestra en un visor o en un mapa. Cada término lleva entre paréntesis su nombre en el código (en inglés).

## Language

### Lo que recibimos

**Par oficial** (`official_pair`):
Cada uno de los tres pares que dio Indra el 15 oct, en `data/reto/`: Ávila-Madrid (26 jul), el principal; Niebla (8 ago) y La Mierla (21 jul). La Mierla no sale en el enunciado, pero también es oficial.
_Avoid_: escena oficial, dataset

**Imagen del reto** (`challenge_image`):
La True Color o la SWIR de un par oficial, o de un par nuevo como ellos con el que evalúe la organización: misma zona, mismo instante, dos composiciones. Es una de las dos entradas del análisis.
_Avoid_: foto, captura

**Imagen Wildfires** (`wildfires_image`):
La tercera composición de Copernicus Browser que traen Niebla y La Mierla: resalta el fuego y lo quemado. No es una entrada del análisis ni la verdad de referencia, pero sirve para validar.
_Avoid_: tercera imagen, imagen de incendios

**Composición** (`composite`):
Una imagen RGB construida pintando tres bandas como rojo, verde y azul. "True Color" es B04-B03-B02; el "SWIR" de Copernicus Browser es B12-B8A-B04.
_Avoid_: capa, filtro

**Banda** (`band`):
Una franja del espectro que mide el satélite (B02, B04, B8A, B12…). Cada píxel de una banda es una medida de reflectancia.
_Avoid_: canal (salvo para los canales R, G, B de una composición)

**Render** (`render`):
La transformación que convierte reflectancia en colores de 8 bits al generar una composición: lineal ×2,5, Highlight Optimized, el L2A optimizado de Copernicus Browser…
_Avoid_: estilo, visualización

**Reflectancia** (`reflectance`):
La fracción de la luz del Sol que devuelve la superficie en una banda. Suele estar entre 0 y 1, pero en las llamas pasa de 1, porque el fuego emite luz propia. Es la medida física con la que se calculan los índices. Es "aproximada" cuando sale de invertir un render y "real" cuando viene de las bandas originales.
_Avoid_: valor del píxel, intensidad

**Recorte** (`clipped`):
Un valor que el render llevó al máximo de 8 bits (255). Solo se sabe que la reflectancia era igual o mayor que el tope del render, no cuánto.
En la True Color L2A optimizada, un canal en 0 o en 255 marca el píxel entero, porque el realce de color mezcla los canales.
_Avoid_: saturación (es del sensor)

**Saturación** (`saturated`):
Un valor que llegó al máximo que mide el propio sensor. Como el recorte, señala algo muy brillante cuyo valor exacto no es fiable.
_Avoid_: recorte (es del render)

**Georreferencia** (`georeference`):
Saber qué coordenadas tiene cada píxel. Permite poner la imagen en un mapa e implica la escala.
_Avoid_: geolocalización, coordenadas (cuando se habla de la imagen entera)

**Escala** (`scale`):
Cuántos metros mide un píxel. Se puede conocer sin georreferencia, por ejemplo si los mentores la dicen.
_Avoid_: resolución (en el texto, salvo para la del sensor)

**Escala supuesta** (`assumed_scale`):
La escala que se supone, sin que nadie la haya dado, solo para pasar a píxeles los pasos que miden distancias. Se declara siempre y nunca convierte las medidas, que siguen en píxeles. Es de 20 m/px, dentro de lo que miden los pares oficiales (12 a 24 m/px).
_Avoid_: escala por defecto, escala estimada

**Registro** (`registration`):
Situar en el mapa una imagen sin coordenadas comparándola con una escena de referencia. Da una georreferencia aproximada, con su residuo en metros, o dice que no reconoce la zona. "Situar en el mapa" es su forma llana.
_Avoid_: geolocalizar, alinear (es poner dos imágenes en la misma rejilla)

**Escena de referencia** (`reference_scene`):
Una escena Sentinel-2 nuestra, con georreferencia, contra la que se registra una imagen. Nunca es la propia imagen del reto.
_Avoid_: imagen base, mapa de referencia

**Biblioteca de referencia** (`reference_library`):
El conjunto de escenas de referencia preparadas antes del análisis. Si la zona no está en ella, no hay registro.
_Avoid_: catálogo, base de datos de escenas

**Fondo de mapa** (`basemap`):
La imagen del mapa que va debajo de nuestras capas (ortofoto, Sentinel-2). Solo da contexto: no es una imagen del reto ni se analiza.
_Avoid_: mapa base, capa de fondo

**Vista 3D** (`terrain_view`):
La pestaña "Mapa" de la herramienta inclinada sobre el relieve, con nuestras capas encima. Sirve para cualquier análisis con georreferencia.
_Avoid_: escena 3D (es la de la presentación)

**Lo dibujado encima** (`overlay`):
Lo que la descarga básica de Copernicus Browser pinta sobre la imagen: rótulos, escala y créditos. Tapa píxeles que sí tienen imagen debajo. La barra superior no cuenta, porque debajo no hay imagen.
_Avoid_: superposición (en el texto), anotaciones, marca de agua

**Variante** (`input_variant`):
Una de las formas concretas en que pueden llegar las imágenes dentro de un escenario (A1–A9 en `docs/preparacion.md`): PNG lineal, JPG, recorte reescalado, render no lineal, otra composición SWIR…
_Avoid_: caso (reservado para los casos de prueba), formato a secas

### Cómo trabajamos con ello

**Escenario** (`scenario`):
Cada uno de los dos pasos de la herramienta con un par oficial ([ADR 0011](docs/adr/0011-el-escenario-2-es-el-objetivo.md)).
1. Sobre la imagen: la base, sin nada de fuera.
2. En el mapa, con datos externos: el nuestro.

_Avoid_: caso, situación

**Base** (`core`):
Lo que sirve igual sobre la imagen y en el mapa: los contratos (escena común, detector, análisis, API y visor) y el código compartido. No es una cadena idéntica: cada detector se adapta a lo que trae la escena. Se construye primero.
_Avoid_: núcleo (es solo la parte de Python de la base), MVP

**Pieza** (`adapter` / `extra`):
Lo que se enchufa según lo que trae la entrada y lo que está permitido: una carga (PNG, GeoTIFF, bandas) o un extra. Nunca según el número de escenario.
_Avoid_: módulo, plugin

**Resultado básico**:
La escena, los detectores, las medidas y las capas por el camino del escenario 1. Tiene que estar en menos de 10 s; lo que no cabe es un extra.
_Avoid_: MVP, primer resultado

**Extra** (`extra`):
Un resultado que llega después del resultado básico sin bloquearlo, con su propio presupuesto: situar en el mapa, el slider temporal, la dirección del humo si no cabe en los 10 s… Si le falta algo, dice que no aplica y por qué. Si lanza un error, "ha fallado" (`failed`), que no es lo mismo, y el resultado básico sigue en pie.
_Avoid_: plugin, complemento

**Diferenciador** (`differentiator`):
Un extra que va más allá del objetivo para distinguirnos ante el jurado: el riesgo de expansión, la severidad, la vista 3D… Se queda en la herramienta si funciona en más de un incendio, se contrasta con una referencia externa y cabe en su tiempo. Sale en la presentación solo si además se cuenta en 30 s.
_Avoid_: feature, mejora

**Fuente externa** (`external_source`):
Un dato de fuera de las imágenes del reto que solo se usa si está permitido, cada uno por separado: la biblioteca de referencia, los mapas de Copernicus EMS, el fondo de mapa, los núcleos de población…
_Avoid_: dato adicional

**Fecha de la imagen** (`acquisition_date`):
El día y la hora en que el satélite tomó la escena. La declara quien sube las imágenes, como la escala, o sale de los metadatos de adquisición del GeoTIFF o de las bandas, nunca de la fecha del archivo. Si las dos difieren, gana la de los metadatos, con aviso. La hora (`time`) va en UTC, con su origen. Si se sabe la fecha y no la hora, es la de paso de Sentinel-2 por la zona, al cuarto de hora y marcada como aproximada: en Madrid, ≈ 11:15 UTC, que es también la que se toma sin coordenadas. La web la enseña en hora peninsular, con su edad: cuánto hace, con el reloj del equipo.
_Avoid_: fecha del archivo, fecha de creación

**Escena común** (`Scene`):
El formato interno al que se convierte cualquier entrada: bandas alineadas en una misma rejilla, con su reflectancia, los píxeles válidos y las marcas de recorte y saturación. Dice tres cosas independientes: si la reflectancia es aproximada o real, si hay georreferencia y si se conoce la escala. Los detectores solo trabajan con escenas.
_Avoid_: imagen procesada, dataset

**Detector** (`detector`):
Lo que recibe una escena y devuelve dónde está algo (máscara y puntuación): fuego activo, área quemada, humo. Si a la escena le falta algo que necesita, dice que no aplica y por qué.
_Avoid_: modelo (salvo que lo sea), clasificador

**Puntuación** (`score`):
Cuánto se fía un detector de cada píxel, de 0 a 1. Ordena, pero no es una probabilidad.
_Avoid_: confianza, probabilidad

**Nivel** (`level`):
La categoría con nombre que dice cuánto aguanta una detección: alto, medio o bajo en fuego activo; probable, posible o bajo en área quemada, donde el bajo son los trozos sueltos y, en una imagen sin incendio, todo lo marcado. Sale de reglas medidas, no es una probabilidad. El área de un nivel es la acumulada: la de ese nivel y los más seguros ("alto o medio"), así que los niveles no se suman. La del menos seguro es la de toda la capa.
_Avoid_: confianza, certeza, probabilidad

**Horquilla** (`range`):
El mínimo y el máximo de una medida al mover su borde un píxel hacia dentro y hacia fuera. Es sensibilidad al borde, no un intervalo de confianza.
_Avoid_: margen de error, intervalo de confianza

**Cota** (`bound`):
El lado del que una cifra es un límite, para las que no tienen horquilla: un mínimo (≥) o un máximo (≤). El perímetro es un mínimo, porque un borde natural sale más largo cuanto más fino se mide. Ninguna cifra va suelta: lleva su horquilla, su cota o las dos.
_Avoid_: margen de error, error

**Ficha de la entrada** (`input_quality`):
Lo que sabemos de lo que nos dieron: formato, render, escala y georreferencia, cada uno conocido, aproximado o ausente.
_Avoid_: metadatos (en el texto)

**Triaje** (`triage`):
Decidir en qué escenario y variante estamos, a partir de los archivos y de lo que digan los mentores; el comando `wildfire triage` hace la parte de los archivos. El del 15 oct dio el escenario 2, con JPEG de 8 bits sin coordenadas ni escala.
_Avoid_: análisis inicial

**Caso de prueba** (`test_case`):
Un par con el que se prueba la herramienta: los tres pares oficiales y, en las pruebas de aceptación, los casos de `data/external/casos/`, simulados a partir de escenas descargadas.
_Avoid_: ejemplo, fixture (en el texto)

**Verdad de referencia** (`ground_truth`):
Los mapas oficiales de Copernicus EMS con los que se comparan nuestros resultados: área quemada, frentes y llamas activas. Son EMSR900 para Ávila-Madrid, EMSR898 para La Mierla y EMSR913 para Niebla.
_Avoid_: etiquetas, solución

**Llamas activas de EMS** (`ems_active_flames`):
Los puntos "Active Flames" de la verdad de referencia: dónde vio llamas EMS en su imagen. Son de EMS, no fuego activo nuestro.
_Avoid_: focos (para estos puntos)

**Control** (`control`):
Una escena de la misma zona de antes del incendio, en la que lo detectado se toma como falso positivo: la Sierra Oeste del 16 jul, que también está en la biblioteca de referencia.
_Avoid_: escena limpia

### Lo que detectamos y medimos

**Fuego activo** (`active_fire`):
Los píxeles que arden en el momento de la imagen. En SWIR, rojo o naranja intenso.
_Avoid_: llamas (en el texto), frente

**Frente activo** (`active_front`):
La línea por la que avanza el fuego en el momento de la imagen: el borde del fuego activo que da a lo que aún no ha ardido. No es una mancha, ni el borde que da a lo ya quemado.
_Avoid_: llama, borde del incendio, perímetro

**Trozo** (`component`):
Una parte conexa de una máscara de detección, ya sea de fuego activo, de área quemada o de humo. Es la unidad con la que se cuentan, se ordenan y se miden las detecciones.
_Avoid_: componente (en el texto), mancha, polígono

**Trozo suelto** (`loose_component`):
Un trozo de área quemada todo posible, sin fuego activo a 1 px y de menos de 1 ha o a más de 1 km de todo trozo con algún píxel probable (R18). No se borra: pasa al nivel bajo, que la web dibuja sin relleno y deja ocultar, y el área lo sigue contando. Sin ningún trozo probable, solo cuenta lo de 1 ha.
_Avoid_: mancha, ruido, polvo

**Foco** (`hotspot`):
Un trozo pequeño y aislado de fuego activo, no una línea.
_Avoid_: punto caliente (en el texto)

**Intensidad relativa** (`intensity`):
Cuánto arde el fuego activo comparado con el resto de la misma imagen: tres clases (alta, media y baja) por el B12 de la SWIR, y los trozos ordenados por sus píxeles de clase alta. Ordena; no mide temperatura ni potencia. Es otra dimensión que el nivel: un 255 sin firma física es de nivel bajo y de intensidad alta. Con la SWIR en JPEG o en render lineal no hay clases.
_Avoid_: temperatura, potencia, FRP (para esto)

**Perímetro** (`perimeter`):
Todo el borde de un área, quemada o en llamas: el de cada trozo y el de cada hueco. No es el frente activo, porque incluye bordes que ya no arden, ni el perímetro del incendio, que deja fuera lo pequeño.
_Avoid_: contorno, longitud del frente

**Perímetro del incendio** (`fire_perimeter`):
La línea que rodea el incendio principal, sin los trozos pequeños y con los huecos pequeños rellenos, salvo el agua. Es la que se dibuja y se mide; las hectáreas salen siempre del área quemada, no de lo que encierra.
_Avoid_: perímetro (a secas), contorno exterior, envolvente

**Área quemada** (`burned_area`):
Superficie que ya ardió. En SWIR, granate; en True Color, oscura.
_Avoid_: cicatriz (salvo que sea de un incendio antiguo), zona afectada

**Incendio principal** (`main_fire`):
El incendio que se caracteriza: el fuego activo y lo quemado que está junto a él. Con escala, se ancla en lo seguro: el fuego activo de nivel alto y el trozo mayor de lo quemado. Lo quemado y el fuego activo de nivel bajo lejos de él se excluyen y se cuentan aparte, nunca en silencio. Sin fuego activo de nivel alto, ancla el trozo mayor con carbón, y solo si mide 30 ha o más; sin ninguno de los dos no hay incendio principal: la imagen no muestra un incendio y todo lo marcado queda en nivel bajo.
_Avoid_: evento, incendio (a secas, cuando hay varios)

**Humo** (`smoke`):
Lo que tapa el suelo en True Color y el SWIR atraviesa, conectado a un frente activo. Solo cuenta el que sale de un fuego visible.
_Avoid_: nube (es otra cosa y hay que distinguirlas)

**Pluma** (`plume`):
Cada columna de humo por separado, con el frente activo del que sale y su dirección.
_Avoid_: columna, nube de humo

**Zona potencialmente oculta** (`hidden_by_smoke`):
El suelo que el humo tapa en True Color. En el escenario 1 es la misma superficie que el humo, leída como "lo que no vemos". Lo que hay debajo (fuego, quemado o vegetación) lo dice el SWIR, no el humo.
_Avoid_: zona oculta, zona invisible

**Dirección del humo** (`smoke_direction`):
Hacia dónde viaja la columna de humo en la imagen. Indica el viento en altura, no el de superficie que empuja el fuego.
_Avoid_: dirección del viento

**Imagen sin humo** (`smoke_free`, una de las `map_images`):
La imagen del reto con el suelo de debajo del humo reconstruido desde el SWIR, que el humo no tapa. Es para mirar: nunca se analiza, y siempre se dice que es reconstruida.
_Avoid_: imagen limpia, foto sin humo

**Severidad** (`severity`):
El grado de daño de lo quemado (baja, moderada, alta), medido con dNBR a partir de una imagen previa al incendio.
_Avoid_: intensidad (es del fuego mientras arde, no del daño)

**Riesgo de expansión** (`spread_risk`):
Hacia dónde y en cuánto tiempo puede llegar el fuego desde el fuego activo, según el viento, la pendiente y el combustible de ese día: el tiempo de llegada a cada punto, en clases hasta 24 h, y la probabilidad de que llegue. Es una reconstrucción modelada, no una observación ni un pronóstico. En la interfaz, "propagación potencial".
_Avoid_: predicción (a secas), severidad (es el daño de lo ya quemado)

**Núcleo amenazado** (`threatened_settlement`):
Un núcleo de población al que el riesgo de expansión llega en 24 h o menos, con su clase de tiempo y su población. Sin riesgo de expansión no hay núcleos amenazados: la distancia al fuego no predice a cuáles llegará (para lo que hay cerca está el núcleo cercano). En la línea de tiempo, la pantalla los llama «alcanzados» hasta cada paso modelado, con su hora de llegada; los que ya están dentro del área quemada no lo son.
_Avoid_: pueblo en peligro, municipio afectado

**Núcleo cercano** (`nearby_settlement`):
Un núcleo de población a 10 km o menos del frente activo, con su distancia y su rumbo desde el punto más próximo del frente ("a 1,2 km al NE del frente"). Es un dato de la imagen, no una predicción: no dice si el fuego llegará.
_Avoid_: núcleo amenazado (eso lo dice el riesgo de expansión), núcleo en riesgo

**Núcleo bajo el humo** (`under_smoke`):
Un núcleo cercano cuyo punto cae dentro del humo de la imagen. Allí el True Color no ve el suelo, y lo que haya junto al núcleo puede no estar en el área quemada. Lo calcula la web con los contornos del humo: en Ávila-Madrid, 30 de 60.
_Avoid_: núcleo en el humo, núcleo afectado

**Grupo fecha-hora** (`dtg`):
Un instante en UTC como se escribe en los mensajes de mando: el día, la hora y los minutos con «Z», el mes en tres letras y el año en dos cifras («261115Z JUL 26»). La web lo da para la imagen y para la emisión del parte, con la hora peninsular al lado.
_Avoid_: timestamp, sello de tiempo

**Parte de situación** (`sitrep`):
El texto de ancho fijo que prepara la web para pasarlo a otro puesto, en formato SITREP: la imagen y la emisión en grupo fecha-hora, el lugar con su MGRS, la situación con sus horquillas, cuánto se fía, los núcleos, las carreteras afectadas y las fuentes. Informa; no recomienda medios. Va con el comunicado, plegado, en «Parte y comunicado».
_Avoid_: informe, reporte

**Línea de tiempo** (`timeline`):
Los pasos del incendio del par, abajo en la web: los días anteriores observados (nuestro análisis de cada escena Sentinel-2 del mismo incendio, si los hay), la imagen del par, que es la que abre, y unas horas modeladas desde ella con el riesgo de expansión (+3, +6, +12 y +24 h). En cada paso cambian la situación y la lista de núcleos; en lo modelado, los núcleos amenazados hasta ese paso van con su hora de llegada. Lo modelado se distingue de un vistazo (en ámbar rayado y con «Modelado, no observado») y no es un pronóstico. De momento, precalculada por par.
_Avoid_: slider, predicción

**Carreteras afectadas** (`affected_roads`):
Las carreteras de OpenStreetMap (OSM) que corta el perímetro del incendio, que quedan dentro del área quemada o que pasan junto al fuego activo. Necesitan georreferencia.
_Avoid_: carreteras cortadas (cortarlas lo deciden los servicios de emergencia)

**Zona del incendio** (`fire_zone`):
Un grupo de trozos de fuego activo y de área quemada a 1,5 km o menos unos de otros. La web enseña las dos mayores (la segunda, si tiene al menos el 10 % del área de la primera) para ir a cada una con la cámara y orbitarla en 3D. Se nombran por su posición (Oeste y Este, o Norte y Sur; «Principal» si hay una) y por el núcleo de al menos 1.000 habitantes más próximo a su frente activo, si está a 5 km o menos. Con el par oficial de Ávila-Madrid sale una sola.
_Avoid_: zona (a secas: en el visor es el polígono de un nivel con sus motivos), sector, foco (es un trozo pequeño de fuego activo)

**Área nueva** (`new_burned_area`):
Lo que ha ardido entre la escena anterior de la misma zona y la imagen del reto, con su superficie y hacia dónde ha crecido el incendio (`direction`: del centro de lo que ya estaba quemado al de lo nuevo, en el incendio que ya ardía). Nuestro detector de área quemada pasa por la escena anterior y lo que veía quemado se resta del área quemada de la imagen. Necesita la escena anterior, que es una fuente externa.
_Avoid_: crecimiento (en el detector de fuego activo es el que parte de la semilla), avance (es del frente activo)

**Escena anterior** (`previous_scene`):
La escena Sentinel-2 de la zona más reciente de un día anterior al de la imagen, de las que se bajan a `data/external/sentinel2/` con sus bandas y su SCL (la clasificación de la escena de Sentinel-2). Es una fuente externa. Su True Color es el «Antes» de Comparar.
_Avoid_: imagen previa (en R05 es la de antes del incendio, alineada para los filtros E2), pasada anterior

**Sin ver entonces** (`unseen`):
Lo quemado en la imagen que la escena anterior no veía quemado y que no pudo ver: sin dato (fuera de su pasada) o bajo nubes, según su SCL. Puede ser nuevo o no, así que va aparte del área nueva. Sobre un incendio la SCL toma el humo por nube y el fuego por cirro: lo que nuestro detector ve quemado debajo sí se vio.
_Avoid_: bajo nubes (a secas: casi siempre es sin dato), oculto (es del humo)

**Capa de contexto** (`context_layer`):
Algo de la imagen que no es el incendio y que se dibuja con su trama para que se vea qué no marcamos como quemado y por qué: el agua y la ciudad. No cuenta en las medidas del incendio ni cambia sus capas, y en el análisis va aparte de ellas (`context_layers`).
_Avoid_: capa (a secas: son las del incendio), máscara

**Agua** (`water`):
La capa de contexto del agua de la propia imagen, sin datos externos: B8A < 0,08, B12 < 0,07 y NBR > −0,2, porque la ceniza negra no es agua, salvo donde el NIR está casi en 0 (B8A < 0,015) y el NBR es ruido; en masas de 1 ha o más (R31). El área quemada y el perímetro del incendio usan, por ahora, otra más amplia: B8A + B12 < 0,1, donde el NBR no significa nada.
_Avoid_: embalse (es un tipo de agua), lámina de agua

**Ciudad** (`urban`):
La capa de contexto de los núcleos urbanos: las zonas residenciales, industriales y comerciales de OpenStreetMap, con la imagen situada en el mapa.
_Avoid_: núcleo (es el punto de población de un núcleo cercano), casco urbano

### La presentación de la final

**Presentación** (`pitch`):
Los minutos de la final y la web 3D con que se cuentan: el problema, la solución con nuestro análisis real y, dentro, la demo en directo. Va aparte de la herramienta.
_Avoid_: pitch (en el texto), diapositivas (para el conjunto), vídeo

**Ponente**:
La única persona del equipo que presenta en la final.
_Avoid_: presentador, speaker

**Diapositiva** (`Slide`):
Una parada de la presentación: un encuadre de la escena 3D, quieto o con un movimiento lento, con su texto encima.
_Avoid_: escena, transparencia

**Escena 3D** (`World`):
El mundo 3D de la presentación: la Tierra, el terreno del incendio con su relieve, el humo y el satélite.
_Avoid_: escena (a secas: es la escena común o una escena Sentinel-2)

**Demo en directo** (`live demo`):
El tramo de la presentación en que el ponente sube el par del reto a la herramienta y enseña lo que sale.
_Avoid_: demo (a secas, para la presentación entera)

**Resultado precalculado** (`precomputed`):
Un análisis calculado de antemano y guardado, que la web abre igual que uno en directo. Es lo que enseñan la URL pública y el plan B.
_Avoid_: caso preparado (caso es de los casos de prueba), resultado guardado
En la interfaz no se nombra: el cliente final ve «análisis» («Análisis disponibles», «Abrir el análisis ya hecho»), sin «precalculado» ni «plan B».

**Plan B**:
Enseñar un resultado precalculado en la misma herramienta cuando el análisis en directo falla o tarda: el del mismo par si lo hay y, si no, uno de la galería. Se ve igual que el directo.
_Avoid_: respaldo, fallback

**Kit sin conexión**:
Lo que lleva un portátil para que la presentación y la demo en directo funcionen sin red: la app congelada y compilada con sus dependencias, los datos y los resultados precalculados.
_Avoid_: entorno offline, caché

**Congelación**:
El corte del jueves 15 oct a las 20:00 a partir del cual la app de la final solo cambió con lo que hubiera pasado sus pruebas y se hubiera ensayado.
_Avoid_: freeze, code freeze
