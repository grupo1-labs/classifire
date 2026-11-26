# Situar en el mapa imágenes de zonas que no conocemos (R35)

R35. Investigación del 15 oct 2026, en un PC de sobremesa. Prototipo, batería y medidas en [`research/prototipos/r35-zonas-nuevas/`](../prototipos/r35-zonas-nuevas/) (su `README.md` dice cómo repetir cada paso).

**Pregunta.** La organización puede evaluar con imágenes que no conocemos. El registro solo reconoce las zonas de su biblioteca de referencia. ¿Qué camino sitúa en el mapa, sin conexión, la imagen de un incendio que no hemos preparado a mano, en menos de 15 s y sin aceptar nunca una zona equivocada?

Términos que se usan aquí:

- **Zona**: una escena de referencia de la biblioteca que cubre uno o varios incendios cercanos (a ≤ 25 km), con su caja.
- **Encuadre**: lo que cubre una imagen exportada de Copernicus Browser.
- **Criba**: una pasada gruesa ligera, con 1.500 rasgos SIFT de la imagen contra 3.000 de cada zona, que ordena todas las zonas por inliers. El registro de siempre se hace después, solo en las primeras.
- **La puerta**: ninguna imagen aceptada con el centro a más de 2 km del real (criterio fijado antes de medir).
- **Acierto**: imagen situada con el centro a ≤ 100 m y la escala con un error ≤ 2 % (criterio fijado antes de medir).

⟪EN CORTO⟫

## 1. La batería, congelada antes de medir

La regla está en [`bateria.py`](../prototipos/r35-zonas-nuevas/bateria.py), y el manifiesto, en [`bateria.json`](../prototipos/r35-zonas-nuevas/bateria.json). Se subió a `main` (commit `17e0310`) antes de medir ningún registro.

- **Incendios**: los de EFFIS de ≥ 500 ha de 2026 con activación de Copernicus EMS en España, salvo las de los tres pares oficiales (EMSR900, EMSR898 y EMSR913), más los tres mayores de Portugal. Son 15. Los tres pares oficiales son de EMS: es lo que Indra tiene más a mano.
- **Encuadre**: el de Copernicus Browser, en Web Mercator, de 2500 × 1546 px como Niebla y La Mierla. El píxel es de 16,2 m o de 32,4 m de Mercator, los de los pares oficiales (16,13–16,24 y 32,26 m). En el terreno son 11,9–12,9 y 23,7–25,8 m/px. El centro es el del incendio, movido al azar hasta ±6 km en x y ±4 km en y (semilla 35).
- **Fecha**: la primera pasada desde el día del incendio, hasta 20 días después, que cubre ≥ 98 % del encuadre de 24 m con ≤ 60 % de nubes.
- **Variante con nubes**: en los cinco primeros incendios por fecha que la tienen, la primera pasada de los 30 días siguientes con 20–70 % de nubes, solo a 24 m.
- **Zonas sin incendio**: Tierra de Campos (Valladolid), La Mancha (Albacete), la campiña de Jaén y el interior de Lugo. Son las cuatro primeras de una lista fija de paisajes cuyo encuadre de 24 m no toca la caja de ninguna zona de la biblioteca. Van a las dos escalas.
- **Cómo se generan** ([`generar_bateria.py`](../prototipos/r35-zonas-nuevas/generar_bateria.py)): se bajan de Earth Search las bandas de esa pasada en el encuadre exacto, con el True Color «L2A optimized» y la SWIR «HighlightCompress» por defecto de Copernicus Browser (las fórmulas de `scripts/generar_casos.py`). Se guardan en JPEG de calidad 90 con croma 4:2:0, como las tablas de cuantización de los pares oficiales, y con sus nombres de archivo. Como en los oficiales, no llevan logo ni leyenda.
- **La verdad** de cada consulta es su encuadre: la afín en EPSG:3857, de donde salen el centro y la escala en el terreno, en la UTM local.

Son **43 consultas**: 15 incendios a dos escalas (30), 5 variantes con nubes y 4 zonas sin incendio a dos escalas (8). **Diez tienen ≥ 25 % del encuadre con nubes** según el SCL, hasta el 62 % de Alcampell a 12 m. En la imagen de Alcampell la cicatriz apenas se ve entre las nubes. Hay humo en las del día del incendio.

| Incendio | EMS | Empieza (EFFIS) | Imagen | Nubes a 12 m / 24 m | Variante con nubes |
|---|---|---|---|---|---|
| San Bartolomé de la Torre (Huelva) | EMSR881 | 08/06 | 09/06 | 0 % / 0 % | 24/06, 41 % |
| Alcampell (Huesca) | EMSR885 | 25/06 | 28/06 | 62 % / 54 % | — |
| Congosto (León) | EMSR887 | 25/06 | 27/06 | 4 % / 17 % | 29/06, 12 % |
| Cambra e Carvalhal de Vermilhas (Viseu, PT) | — | 02/07 | 02/07 | 0 % / 0 % | 09/07, 38 % |
| Cruïlles (Girona) | EMSR888 | 03/07 | 05/07 | 0 % / 0 % | 10/07, 37 % |
| Los Gallardos (Almería) | EMSR892 | 09/07 | 10/07 | 0 % / 0 % | 18/07, 27 % |
| Luesia (Zaragoza) | EMSR896 | 15/07 | 16/07 | 22 % / 16 % | — |
| Valdesamario (León) | EMSR906 | 22/07 | 22/07 | 33 % / 28 % | — |
| Nules (Castellón) | EMSR905 | 25/07 | 28/07 | 3 % / 1 % | — |
| Cerdeira (Guarda, PT) | — | 27/07 | 27/07 | 0 % / 0 % | — |
| Vilarandelo (Vila Real, PT) | — | 28/07 | 29/07 | 1 % / 0 % | — |
| Fermoselle (Zamora) | EMSR908 | 29/07 | 29/07 | 0 % / 0 % | — |
| Las Peñas de Riglos (Huesca) | EMSR921 | 10/08 | 10/08 | 0 % / 0 % | — |
| Segorbe (Castellón) | EMSR925 | 21/08 | 22/08 | 35 % / 34 % | — |
| Provincia de Huelva | EMSR932 | 15/09 | 17/09 | 0 % / 0 % | — |

Las nubes son la parte del encuadre con las clases 8, 9 y 10 del SCL. Sobre un incendio, el SCL suele tomar el humo espeso por nube.

## 2. Los caminos y cómo se midieron

### A. La biblioteca con los incendios de 2026

- **Las zonas** ([`candidatas.py`](../prototipos/r35-zonas-nuevas/candidatas.py)): los 64 incendios de ≥ 500 ha de 2026 en España y Portugal del WFS de EFFIS (`ms:modis.ba.poly.season`) y las 15 activaciones de EMS de 2026 en España. Todas las activaciones casan con un incendio de EFFIS salvo EMSR932 (Huelva, 15 sep), que entra por su centro: 65 incendios en total. Los que caen a ≤ 25 km de otro se juntan en una zona, y quedan **54 zonas**.
- **La caja de cada zona** cubre cada incendio con 15 km de margen y, como mínimo, 90 × 60 km alrededor de su centro: lo que enseñaría un encuadre de 24 m movido hacia un lado.
- **La escena de cada zona** ([`fechas_referencia.py`](../prototipos/r35-zonas-nuevas/fechas_referencia.py)): la pasada más reciente entre 60 y 2 días antes de su primer incendio que cubre ≥ 99 % de la caja con ≤ 5 % de nubes (o ≤ 15 %, o la mejor). Se baja a 60 m con `scripts/descargar_escenas.py` sin cambios en los píxeles, y se prepara con la API del paquete (`prepare_library`), como `wildfire library prepare`. Dos zonas se quedan con algo menos: Igualeja, 94 % de cobertura; Selaya, 25 % de nubes en diciembre.
- **Las 54 zonas cubren unos 233.000 km²**, el 40 % de la península.

Se compararon cuatro maneras de buscar en ella. Todas usan `register` de `main` sin cambios, con su regla de aceptación: ≥ 25 inliers y una afín plausible (sin espejo, giro < 15° y ejes con una relación de 0,4 a 2,5).

| Estrategia | Qué zonas prueba, en qué orden | Qué carga |
|---|---|---|
| `main` | Las 54 en el orden de la lista (la de hoy, con más zonas) | Las 54, antes de empezar |
| `fecha-K` | Las K primeras por la fecha de la imagen (`ordenar_por_fecha`) | Solo las que prueba, al pedirlas |
| `criba-3` | Las 3 primeras de la criba | Los rasgos de la criba y las 3 |
| `mixta-K` | Las 3 primeras de la criba y, detrás, por fecha hasta K | Los rasgos de la criba y las que prueba |

**El orden por fecha**: primero las zonas con un incendio que empezó el día de la imagen o antes, del más reciente al más antiguo; después, las demás, de la más cercana a la más lejana. La primera versión daba 3 días de margen a la fecha de EFFIS, que es la de detección, y fallaba con La Mierla (§4). Sin margen, la zona buena queda entre las 5 primeras en los 38 casos con incendio (los 35 de la batería y los 3 oficiales). Con margen, en dos casos pasaba de la 8.ª.

### B. Un mosaico de la península a 60 m

No se ha construido. Se estima con lo medido en A: el mismo método con unas 2,5 veces su área (§5).

### C. En línea: la escena del día por STAC

Se mide con la descarga de las 54 zonas: es lo que tardaría en bajar una candidata durante el análisis.

### D. La persona da la zona

Una sola candidata: el registro de una zona, que es lo que mide la estrategia cuando la zona buena va primera.

⟪RESULTADOS⟫

## 7. Qué cambia en `registration/`

Lo que haría falta para llevar el camino A a la aplicación. Cada punto dice de dónde sale. El prototipo de las piezas nuevas está en [`buscar_zona.py`](../prototipos/r35-zonas-nuevas/buscar_zona.py), con sus pruebas.

1. **`library.toml` gana 50 zonas y tres campos.** La propuesta entera, generada, está en [`biblioteca-propuesta.toml`](../prototipos/r35-zonas-nuevas/biblioteca-propuesta.toml) (§8):
   - `fire_dates`: las fechas de los incendios de la zona, para ordenar por la de la imagen;
   - `bbox` y `resolution`: para que el aviso de `MissingScene` dé un comando que baje esa misma escena.
2. **Cargar solo lo que se prueba.** Hoy `load_library` carga la lista entera antes de buscar: con 54 zonas, 7,5 s (0,14 s por zona). El registro tiene que cargar cada `.npz` al pedirlo (`BibliotecaPerezosa`).
3. **Ordenar las zonas.** Primero las 3 de la criba y, detrás, por la fecha de la imagen (`ordenar_por_fecha`, sin margen), hasta K = 8.
   - La criba necesita sus rasgos ya preparados: 3.000 por zona de la SWIR, en un archivo aparte que `wildfire library prepare` escribe al final (~22 MB para 54 zonas, estimado), para cargarlos de una vez.
   - Sin fecha, la criba y después el orden de la lista.
4. **La fecha de la imagen tiene que llegar.** El orden por fecha la necesita. Hoy la web la pide a mano (el campo «Fecha»), y los nombres de los pares oficiales y de cualquier exportación de Copernicus Browser la llevan: `2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg`. La web puede rellenar el campo con la del nombre, y la persona la ve y la cambia: sigue siendo la fecha declarada del glosario.
5. **Una cota de escala en la regla de aceptación** (§3.1). Hoy `plausible` mira el espejo, el giro y la relación entre los ejes, pero no la escala. Las zonas equivocadas dan afines que colapsan la imagen en un punto (escala ≈ 0 m/px), y una de ellas ya era plausible. Propuesta: aceptar solo si la escala que implica para la imagen está entre ⟪COTA⟫.
6. **`check()` no debería exigir todas las zonas.** Hoy, si falta un solo `.npz`, el extra no aplica. Con 54 zonas, una descarga fallida dejaría sin mapa a las 53 restantes. Debería aplicar con las que haya, y decir cuáles faltan.
7. **`wildfire library prepare` debería seguir tras una escena que falta.** Hoy para en la primera (`MissingScene`, código 2). Con 54, debería preparar las demás y listar al final las que faltan, con sus comandos.
8. **El comando de `MissingScene`**: con `--bbox` y `--resolucion` de la entrada, no con `--zona`, que solo admite `sierra-oeste` y `tres-cantos`.
9. **`descargar_escenas.py` baja todas las pasadas del día.** En 25 de las 54 zonas pasaban dos satélites el día elegido, el otro casi siempre con solo parte de la caja: es más descarga y una carpeta que la entrada no usa. Una opción `--satelite` (la del prototipo, `descargar_rapido.py`) lo evita. Bajar en paralelo no acelera: el cuello es el ancho de banda (5,7 MB/s en casa).
10. **`make preflight`** marca en rojo cualquier escena sin preparar. Con 54 zonas, cada portátil tendría que bajar ~1 h de escenas, o copiar la carpeta preparada (`data/external/reference_library/`, 0,5 GB), que es lo que de verdad usa el registro. Propuesta: en rojo, las zonas de los pares oficiales; las demás, en amarillo.
11. **El presupuesto**: ver §6.

## 8. Las escenas para `library.toml`

- **50 zonas nuevas.** Las otras cuatro ya están cubiertas:
  - Navaluenga y Navas del Rey, por «Sierra Oeste 16 jul» de `main`;
  - La Mierla y Niebla, al ampliar la biblioteca de referencia.
- Cada entrada lleva su pasada de antes del fuego, a 60 m, y los incendios que cubre. Ejemplo:

```toml
# z22: Luesia (Zaragoza, ES) 07-15 EMSR896
[[scene]]
name = "Luesia 11 jul"
zone = "luesia"
date = "2026-07-11"
scene = "luesia-2026/2026-07-11_S2C"  # antes del fuego; nubes 0.5 %, cobertura 100%
fire_dates = ["2026-07-15"]
bbox = [-1.632, 42.054, -0.535, 42.594]
resolution = 60
```

- **Los comandos**: [`bajar-biblioteca.sh`](../prototipos/r35-zonas-nuevas/bajar-biblioteca.sh), uno por zona con `scripts/descargar_escenas.py … --bbox … --resolucion 60`, y `wildfire library prepare` al final. En casa tardó 58 min en serie. Con tres a la vez, unos 25 min, y 1,98 GB de escenas.
- **Se regeneran** con `candidatas.py`, `fechas_referencia.py` y `propuesta_biblioteca.py`. EFFIS sigue añadiendo incendios: la lista es la del 15 oct.

## 9. Los demás datos por zona

Situar la imagen solo necesita la biblioteca. Los demás extras buscan sus datos por zona, y casi todos toman por defecto las carpetas de `data/external/sentinel2/`. Con las 50 escenas de A ahí, sus scripts las bajarían todas.

| Dato | Para una zona nueva | Tamaño (medido el 15 oct) | Portugal | Para la final |
|---|---|---|---|---|
| Núcleos (`nearby`) | `descargar_nucleos.py` sin argumentos baja las zonas de `sentinel2/`. El extra usa la primera cuya caja cubre 10 km alrededor del frente activo | 53–293 KB por zona (4 zonas) | El IGN no tiene núcleos de Portugal: 0 en Viseu, frente a 6 en Luesia | Pequeño: se lleva todo (~10 MB para 50, estimado) |
| Fondo PNOA | `descargar_fondo.py`, igual. Sin fondo local, la web prueba el del IGN en línea y, si no hay red, deja el fondo neutro con la imagen encima | 59 MB de PMTiles para la Sierra Oeste y Tres Cantos (~10.000 km² con la orla). Para las 50, ~1,4 GB (estimado) | El WMTS del IGN da una tesela vacía | No hace falta para situar. Solo las zonas de la demo |
| Relieve (vista 3D) | `descargar_relieve.py`, igual, o `--bbox` | 41 MB de PMTiles para 2 zonas; caché de ~40 MB por hoja GLO-30 de 1° × 1° | Sí: el GLO-30 es global | Solo las zonas de la demo |
| Capa de EMS | `descargar_ems.py` y `exportar_ems_web.py` | 4,7 MB en `frontend/public/ems/` para EMSR900 | Hay EMS en 15 de los 65 incendios | En git pesa: solo las de los pares oficiales |
| Escena anterior (`new_burned_area`) | Las escenas de A ya sirven: traen `bandas.tif` con el SCL, son de antes del fuego y su caja cubre el encuadre | Bajadas con A (1,98 GB las 54) | Sí | A 60 m, más gruesa que la imagen: el área nueva sale con píxeles de 60 m. Solo las zonas de la demo |
| Propagación | `descargar_propagacion.py` toma las fechas de las escenas de la zona, que en A son de antes del fuego: la meteorología no llegaría al día de la imagen. Hay que darle `--fecha` con las de `fire_dates` | 0,3–2,4 MB por zona | El MFE es solo de España: en Portugal, `--combustible worldcover` | Pequeño; el tiempo de bajar el MFE por WFS, sin medir |
| Carreteras | Un archivo por zona en `data/external/carreteras/`, como los núcleos | Sin medir | OSM cubre Portugal | Pequeño |

## 10. Límites

- **La batería es simulada.** Reproduce las fórmulas de render de Copernicus Browser sobre las bandas L2A de Earth Search, pero no es una exportación suya: el remuestreo y la compresión pueden variar. Los tres pares oficiales sí son exportaciones reales, y se sitúan igual (§4).
- **Lo que no está en A se rechaza.**
  - Los incendios de 2026 de menos de 500 ha (42 de 300–500 ha en España y Portugal) y los de otros años.
  - Salvo si su encuadre cae dentro de una de las 54 cajas, que cubren el 40 % de la península: allí el paisaje es el mismo y se situaría igual.
- **Los tiempos son del PC de casa**, con otras sesiones lanzando pruebas a la vez (carga de 20 a 38 en 16 hilos). Se da la mejor de 3 medidas. El portátil de la final es ~1,2 veces más lento: el resultado básico de Ávila-Madrid tardó 9,3 s en casa y 11,5 s en el portátil (ADR 0007).
- **Las referencias no son todas de verano.** Selaya, la de diciembre, tiene un 25 % de nubes, e Igualeja cubre el 94 % de su caja. La batería no tiene ninguna imagen de esas zonas.
- **La cota de escala** sale de esta batería y de la de R07. Una exportación a menos de ⟪COTA_MIN⟫ o a más de ⟪COTA_MAX⟫ se rechazaría.
- **La lista de EFFIS es la del 15 oct.** La capa `season` solo trae 2026 y sigue creciendo.
