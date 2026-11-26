# Incendios recientes en la Comunidad de Madrid (candidatos al reto)

> **Resuelto el 15 oct.** El par oficial principal, Ávila-Madrid (26 jul, pasada de S2A de las 11:20 UTC), es el incendio de la Sierra Oeste (§1, EMSR900). Los otros dos pares oficiales son Niebla (Huelva, 8 ago; EMSR913) y La Mierla (Guadalajara, 21 jul; EMSR898). Los tres están en `data/reto/`. Lo de abajo es la investigación del 10 al 14 oct, con notas del 15 oct donde algo cambió.

Investigación superficial (10 oct 2026). El reto habla de "un episodio de incendios forestales en la Comunidad de Madrid" sin decir cuál. **Hipótesis del 10 oct, confirmada el 15 oct**: es el incendio de la Sierra Oeste de julio de 2026, el mayor de la historia de la región y muy fotografiado con Sentinel-2. Las cifras de prensa varían según la fecha y según incluyan Ávila o Toledo.

## 1. Sierra Oeste (Madrid–Ávila–Toledo), julio de 2026: candidato principal

**Cronología.** Las fechas de inicio difieren entre fuentes:

- **20 jul**: fuego en Brieva (Segovia) (EU Space/CEMS).
- **22–23 jul**: fuego en Almorox (Toledo) que pasa a Villa del Prado (Madrid). Otro foco nace en Burgohondo, cerca de Navaluenga (Ávila). Los dos acaban uniéndose cerca del pantano de San Juan.
- **24 jul**: emergencia de interés nacional en Madrid y Ávila, ampliada a Toledo el 25. Es la primera vez que se declara por un incendio forestal. El fuego afecta al complejo de espacio profundo de Robledo de Chavela.
- **30 jul**: el incendio queda estabilizado.

**Superficie quemada:**

| Ámbito | Superficie |
|---|---|
| Total (Madrid, Ávila y Toledo) | 45.000–77.000 ha |
| Solo Madrid | ~24.000–27.000 ha |
| Navas del Rey | 85 % de su término |
| Solo Ávila (Burgohondo) | ~50.000 ha, estabilizado el 6 ago |

17 municipios madrileños afectados (IDEE).

**¿El mayor incendio de la historia de España?** Comprobado el 14 oct:

- **El récord es del fuego de Ávila (Burgohondo)**, con unas 50.000 ha. Sara Aagesen, vicepresidenta y ministra para la Transición Ecológica, el 26 jul: «En el caso de Ávila estamos hablando del mayor incendio forestal de la historia reciente en nuestro país». El Ministerio lo repitió en X: «el mayor de la historia reciente de España». El récord anterior era de unas 37.700 ha (Larouco, entre Ourense, Lugo y León, en agosto de 2025).
- **El de la Sierra Oeste son unas 25.000–27.000 ha**, y la prensa lo cuenta como otro incendio. El 27 jul, las llamas de Burgohondo confluyen con él al norte del pantano de San Juan, según la Delegación del Gobierno.
- **Nuestra escena recoge los dos**: su recuadro (lon −4,95 a −4,05, lat 40,15 a 40,6) incluye Burgohondo, Navaluenga y el pantano de San Juan.
- **En la presentación**, el titular dice «el mayor incendio de la historia reciente de España», como el Ministerio. Vale por el fuego de Ávila, que sale en la escena y llegó a juntarse con el de Madrid. Si preguntan: «el de Ávila, unas 50.000 ha según el Ministerio; con el de Madrid y el de Toledo, más de 77.000».

Fuentes: [Xataka, 27 jul](https://www.xataka.com/magnet/mayor-historia-espana-avila-prueba-que-grandes-incendios-forestales-han-llegado-para-quedarse) (la cita de Aagesen y el tuit del Ministerio), [Qué!, 27 jul](https://www.que.es/2026/07/27/incendio-avila-mayor-historia-burgohondo/), [Ávilared](https://avilared.com/art/93409/incendio-burgohondo-avila-mayor-fuego-historico-espana-50000-hectareas-quemadas), [El Debate, 27 jul](https://www.eldebate.com/espana/madrid/20260727/ayuso-avisa-incendio-avila-recrudece-situacion-pantano-san-juan-estan-jugandose-vida_443895.html) (la confluencia en el pantano de San Juan) e [Infobae, 6 ago](https://www.infobae.com/espana/2026/08/06/estabilizado-el-incendio-de-burgohondo-avila-tras-quince-dias-activos-y-mas-de-50000-hectareas-afectadas/) (estabilizado, más de 50.000 ha).

**Personas**: unos 100.000 evacuados o confinados entre Madrid y Ávila. Sin víctimas mortales a 30 jul (Madrid es Noticia).

**Viento**: fue clave. El viernes 24 por la tarde hubo rachas de más de 65 km/h, con giros de dirección a lo largo del día (El País, con gráficos de Navaluenga y datos de Open-Meteo/ECMWF; ver R06).

**Imágenes Sentinel-2 conocidas del evento:**

| Fecha | Notas |
|---|---|
| **16 jul** | Previa al incendio (IGN la usa en su comparativa L2A 16/24/26). Sirve como referencia "pre" para dNBR |
| **24 jul** (tarde) | Muy tapada por humo en color real; El País la publica también en infrarrojo |
| **26 jul**, 13:07:11 hora peninsular | Composición SWIR con frentes activos en rojo, quemado oscuro y vegetación verde (El País). CEMS identificó ese día área quemada y frentes activos en La Atalaya y Villa del Prado |

El par oficial principal (Ávila-Madrid) es del 26 jul, de la pasada de S2A de las 11:20 UTC (15 oct). El 10 oct dudábamos entre el 24 y el 26.

**Escenas Sentinel-2 L2A disponibles** (Earth Search, `sentinel-2-c1-l2a`, bbox `-4.95, 40.15, -4.05, 40.60`; consultado el 10 oct 2026). La zona cae en el solape de dos órbitas contiguas:

- Pasadas de las **11:20 UTC**: cubren el 100 % del bbox.
- Pasadas de las **11:10 UTC**: solo cubren el **44 % este**, sin la parte de Ávila.

| Fecha | Satélite (hora UTC) | Cobertura | Nubes | Papel |
|---|---|---|---|---|
| **16 jul** | S2A (11:20) / S2B (11:10) | 100 % / 44 % | <2 % | **Previa completa**: referencia para dNBR de toda la zona (la usa el IGN) |
| 21 jul | S2C (11:10) | 44 % | ~2 % | Previa más cercana al inicio, solo el este |
| 23 jul | S2A (11:10) | 44 % | 23–58 % | Inicio del incendio, con nubes |
| **24 jul** | S2C (11:20) | 100 % | <1 % | Incendio activo. Plumas hacia el NE que tapan los frentes en True Color; frentes y dos cicatrices nítidos en SWIR. Candidata el 10 oct; el par oficial resultó ser del 26 jul |
| **26 jul** | S2A (11:20) / S2B (11:10) | 100 % / 44 % | <1 % | Frentes activos y gran pluma al sur. Las dos pasadas están separadas ~10 min en la mitad este. **La de S2A es la del par oficial principal, Ávila-Madrid** (15 oct) |
| 29 jul | S2B (11:20) | 100 % | 0 % | Casi estabilizado |
| 2 ago | S2A (11:10) | 44 % | 0 % | Posterior, solo el este |
| **8 ago** | S2B (11:20) | 100 % | ~1 % | **Posterior completa**: área quemada final |

La hora de la imagen de El País (13:07 hora peninsular = 11:07 UTC) coincide con la pasada de S2B del 26 jul, pero esa pasada solo cubre la mitad este del incendio. El mapa de El País quizá combine varias imágenes.

**Observaciones al revisar las escenas** (sin análisis, solo a ojo):

- 24 jul: junto al foco este hay una franja muy oscura en ambas composiciones. Puede ser humo muy denso o su sombra, y se confundiría con área quemada.
- 21 jul: al norte de la escena previa ya hay una mancha rojiza en SWIR. Es una cicatriz antigua o suelo desnudo: posible falso positivo.

Descargadas con `scripts/descargar_escenas.py` en `data/external/sentinel2/sierra-oeste-2026/` (16, 21, 23, 24, 26 y 29 jul; 2 y 8 ago).

**Productos de Copernicus EMS (EMSR900)**, descargados en `data/external/ems-emsr900/` (shapefile, GeoJSON y GPKG, más mapas en PDF). Se obtuvieron de la API pública `https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code=EMSR900`.

- **Tipos de producto**: DEL (delineación), GRA (grading de daños) y FEP (primera estimación).
- **Capas de las delineaciones**:
  - `observedEventA`: área quemada (polígonos).
  - `observedEventL`: frentes de fuego (líneas).
  - `observedEventP`: llamas activas (puntos).
- **Las delineaciones del 24 y 26 jul salen de las mismas escenas Sentinel-2 que tenemos**, así que son una verdad de referencia directa:

| Producto | Zona | Imagen | Área quemada | Frentes | Llamas activas |
|---|---|---|---|---|---|
| AOI02 DEL M0 | Villa del Prado | Sentinel-2, 23 jul | 658 ha | 0 | 0 |
| AOI02 DEL M1 | Villa del Prado | WorldView-3, 25 jul | 1.806 ha | 0 | 0 |
| **AOI02 DEL M2** | Villa del Prado | **Sentinel-2, 26 jul** | 2.600 ha | 0 | 0 |
| **AOI03 DEL M0** | La Atalaya | **Sentinel-2, 24 jul** | 8.256 ha | 4 | 11 |
| AOI03 DEL M1 | La Atalaya | SPOT-6/7, 25 jul | 19.288 ha | 0 | 3 |
| **AOI03 DEL M2** | La Atalaya | **Sentinel-2, 26 jul** | 27.224 ha | 12 | 22 |
| AOI03 DEL M3 | La Atalaya | WorldView-2, 27 jul | 36.017 ha | 0 | 2 |
| AOI03 DEL M4 | La Atalaya | SPOT-6/7, 28 jul | 44.359 ha | 0 | 4 |

- **Unidades**: el campo `area` está en hectáreas. La serie de La Atalaya llega a ~44.000 ha el 28 jul, lo que cuadra con las ~45.000 ha publicadas para el fuego de Burgohondo.
- **Evolución diaria**: la serie da el crecimiento día a día del área quemada, útil para la parte de evolución temporal.
- **Método**: "Semi-automatic extraction".
- **AOI03 DEL M5 (Sentinel-2, 29 jul) no existe**: EMS no lo produjo, «because of no change of situation detected» (`activacion.json`; ver R09).

## 1b. Escenas descargadas de Tres Cantos (2025)

En `data/external/sentinel2/tres-cantos-2025/`, todas con cobertura completa y sin nubes:

- 10 ago: previa, S2A y S2B.
- 13 ago: S2B.
- 15 ago: S2C, posterior.

Fuego del 12 ago: no hubo pasada ese día. El 13 ago ya no hay frentes activos ni humo, solo la cicatriz, pegada al casco urbano de Tres Cantos.

**Copernicus EMS, activación EMSR900**: 55 mapas en 7 áreas de interés, con delineación y daños y 2.914 edificios identificados. Sus productos vectoriales son una referencia directa para validar lo que detectemos. Página: https://mapping.emergency.copernicus.eu/activations/EMSR900/

**Contexto histórico**: la Sierra Oeste concentra casi todos los grandes incendios de Madrid (Robledo de Chavela y Valdemaqueda en 1985, 1995, 2012 y 2020; Cadalso de los Vidrios en 2019, 2.232 ha). Son pinares, encinares y castañares densos con mucho combustible acumulado. El de 2026 repite casi la geografía del de 2019 (que también nació en Almorox), pero multiplica por once el récord regional anterior.

## 2. Tres Cantos / Monte de Viñuelas, agosto de 2025

**Cronología**: empezó el 12 ago 2025. Un fallecido.

**Superficie:**

| Concepto | Superficie |
|---|---|
| Total (informe ASEM de la Comunidad de Madrid) | 1.969 ha en 4 municipios; ~2.079 ha según otras fuentes |
| Superficie arbolada | 1.182 ha |
| — Encinar | 629,98 ha |
| — Dehesa | 511,41 ha |
| — Bosque ribereño | 25,13 ha |
| — Fresneda | 5,07 ha |
| — Pino piñonero | 4,87 ha |

**Análisis con Sentinel-2 de la Comunidad de Madrid** (NBR) en el monte de Viñuelas:

| Severidad | Superficie |
|---|---|
| Alta | 116 ha |
| Moderada | 97 ha |
| Baja | 50 ha |

Las zonas de severidad alta se interpretan como suelo sin protección, con riesgo de erosión grave y de arrastre de cenizas a los cauces. Las actuaciones de restauración se planifican a partir de ese mapa. **Es un ejemplo de "caracterización" con valor para la administración.**

## Fuentes

- EU Space, *A summer of fire* (oct 2026), EMSR900: https://eu-space.europa.eu/news/observer-summer-fire-how-copernicus-monitored-europes-2026-wildfire-season
- El País, mapas del incendio de Ávila y Madrid (27/07/2026): https://elpais.com/espana/2026-07-27/mapas-datos-e-imagenes-satelitales-muestran-como-el-viento-transformo-el-incendio-de-avila-y-madrid.html
- Madrid es Noticia, los mayores incendios de la Comunidad de Madrid (30/07/2026): https://www.madridesnoticia.es/2026/07/mayores-incendios-comunidad-madrid/
- Wikipedia, incendios forestales en España de 2026: https://es.wikipedia.org/wiki/Incendios_forestales_en_Espa%C3%B1a_de_2026
- IGN, comparativa Sentinel-2 L2A del 16, 24 y 26 de julio: https://x.com/IGNSpain/status/2082071926655348807
- Blog IDEE, Incendio de la Sierra Oeste 2026 (no se pudo extraer; pendiente de leer): https://blog.idee.es/archivo/-/blogs/incendio-de-la-sierra-oeste-2026-en-la-comunidad-de-madrid-
- El País, anatomía del incendio de Tres Cantos (13/10/2025): https://elpais.com/espana/madrid/2025-10-13/anatomia-de-un-incendio-mortal-madrid-usa-un-satelite-para-analizar-el-fuego-que-devoro-la-vida-de-mircea-y-1969-hectareas-este-verano.html
- Wikipedia, incendio forestal de Tres Cantos (2025): https://es.wikipedia.org/wiki/Incendio_forestal_de_Tres_Cantos_(2025)
