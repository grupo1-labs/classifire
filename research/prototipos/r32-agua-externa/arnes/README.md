# Arnés común de R32 y R33

Mide candidatas que delimitan el agua y el vaso de los embalses con el criterio de R32/R33: la pérdida de quemado
de referencia (la puerta del 1 %, por caso), el beneficio en orilla y vaso, los desplazamientos de 20 y 40 m y el
tiempo. **Cómo se usa: [USO.md](USO.md)** (interfaz, comandos, baterías y formato JSON).

## Qué hay

| Archivo | Qué es |
|---|---|
| `arnes.py` | el arnés: baterías, caché, verdades, modos «sola» y «sumada», desplazamientos, `medir` y `resumen` |
| `referencias.py` | las candidatas de referencia: `identidad` (0 cambios) y `orilla_estricta` (R31) |
| `test_arnes.py` | pruebas: `cd backend && uv run pytest ../research/prototipos/r32-agua-externa/arnes/ -q` |
| `prueba_json.py` | una batería JSON de prueba (en la caché): dos casos que ya existen y uno «oficial-10m» hecho aquí |
| `vigia.sh` | en el minipc: vuelve a medir las referencias cuando acaban de bajar las fuentes de agua y cuando se congela «lagos» |
| `resultados/referencia-<bateria>.jsonl` | identidad y orilla_estricta en cada batería, medidas en el minipc |
| `resultados/referencias.md` | sus resúmenes |
| `resultados/referencia-madrid-portatil-v1.jsonl` | Madrid medida en el portátil con la versión 1, para comparar con el minipc |

## Dónde están los datos

- **Minipc** (`ssh minipc`, repo en `~/indra-challenge`): todas las baterías. `data/external/r25-madrid` se
  reconstruyó allí el 15 oct (12:15–12:20) desde internet con `research/prototipos/r25-madrid/preparar.py` y
  `scripts/descargar_ems.py EMSR898`; los JSON de EFFIS se copiaron del portátil (6 MB, para que las cajas sean las
  mismas). Elige las mismas pasadas que el portátil y da las mismas cifras (abajo).
- **Portátil**: `sierra` (sus casos de R17 están copiados en la caché) y `madrid`.
- **Fuentes de agua de referencia**: las pone `fuentes-globales` en `data/external/r32-agua/fuentes/<sitio>/`
  (`worldcover.tif`, `gsw_occurrence.tif`). Mientras las baja, la caché de ese sitio se rehace sola y «orilla» cambia:
  compara candidatas con filas del mismo `fuentes_agua`. Terminó hacia las 12:48: desde entonces todos los sitios
  tienen `scl`, `worldcover` y `gsw`, y las referencias de `resultados/` (13:04) están medidas con las tres.
- Cachés: `data/external/r32-agua/cache/<bateria>/*.npz` en cada máquina (bases, verdades, `cerca_agua` por fuente
  y la rejilla). La firma de cada caché cubre el código de F1, de R17, R29 y R31, las fuentes de agua y los archivos
  del caso: si cambian, se recalcula sola. Registros en `data/external/r32-agua/cache/logs/`.

## Medido (minipc, 15 oct)

- **Referencias definitivas** (`resultados/referencias.md`, minipc 12:50–13:04, 0 errores): `identidad` = 0 cambios
  en todas; `orilla_estricta` sola no pasa del 1 % en ningún caso con incendio (peor: sierra 0,12 %, nubladas
  0,19 %, r16 0,01 %, madrid 0,82 %, oficial 0,25 %) y quita de orilla 156 ha en sierra, 101 en madrid, 11 en r16 y
  67 en oficial; en r22 quita 322 ha (289 de orilla). «lagos» aún no está congelada: `vigia.sh` la medirá.

- **Madrid reconstruida en el minipc = Madrid del portátil.** Las 704 filas de `identidad` y `orilla_estricta`
  coinciden campo a campo con `referencia-madrid-portatil-v1.jsonl` (mismas pasadas en los 8 incendios), salvo 3
  filas «identidad · sumada» con render supuesto, que cambian a propósito (abajo). Ni el redondeo de la CPU las mueve.
- **Pruebas**: `test_arnes.py`, 29 de 29 en el minipc (79 s): identidad = 0 cambios en «nubladas» entera,
  `orilla_estricta` = las cifras de R31 en el control del 16 jul (3 formatos × 2 escalas) y en las 12 nubladas,
  componer, desplazamientos, zonas, escalas, el cargador JSON, la caché por rejilla y la candidata que falla.
- **«oficial»** (congelada a las 12:43, 40 casos × 2 escalas): el render se reconoce en los 80; `orilla_estricta`
  sola pierde como mucho el 0,25 % (Toledo, 20 m) y 0 de 76 casos con incendio pasan del 1 %; quita 66,5 ha de orilla
  y 62,4 ha en las sequías; tarda ≤ 0,5 s por caso a 2500×1546.
- **Tiempo sin escala** (`arnes.py tiempo referencias.py [--lado WxH]`, un caso JPEG reescalado):

  | Máquina, caso | Tamaño | Cargar y detectar | F1 sin ganchos | `orilla_estricta` | Memoria |
  |---|---|---|---|---|---|
  | portátil, La Mierla 21 jul | 3864×2564 | 1,3 s | 0,5 s | **1,2 s** | 1,3 GB |
  | portátil, La Mierla 21 jul | 9930×6141 | 7,4 s | 3,4 s | **9,2 s** | 5,4 GB |
  | minipc (con otros procesos), Sierra 24 jul | 9930×6141 | 9,0 s | 2,0 s | **13,6 s** | 5,7 GB |

  A 9930×6141 (Ávila-Madrid), `orilla_estricta` sola casi dobla el análisis: cualquier candidata se mide así antes
  de proponerla.
- **Casos de prueba de la batería JSON** (`prueba_json.py`): un incendio con referencia GeoJSON y una sequía,
  medidos de punta a punta sin errores.

## Fallos que encontré y arreglé

- Hasta las 12:39 (hora del minipc), `preparar` fallaba con `UnboundLocalError: forma` **cuando el caso ya estaba en la
  caché**. Lo medido antes de esa hora con errores, se vuelve a medir.
- Leer y proyectar los 340 MB de EMSR900 costaba 1–4 min por caso de Sierra Oeste y nubladas: ahora se guarda por
  rejilla en `cache/ems/` (todas las de Sierra Oeste caben en 2 rejillas).

## Decidido (dime si lo cambio)

- **Con render supuesto, `orilla_estricta` no actúa**: la base «f1+estricta» es F1 y
  «sumada» es igual que «sola». Cambia las cifras «sumada» de 3 filas de Madrid frente a la versión 1.
- **Sin escala, los ganchos usan los 60 m/px que supone la app** (`ASSUMED_SCALE_M`, en `scene.filter_scale_m`);
  las hectáreas, en cambio, usan el píxel real (`caso.T`). La versión anterior de USO.md decía 20 m: era un error.
- **Baterías JSON**: un caso de incendio sin referencia no da pérdida ni sobra; una sequía cuenta todo lo válido como
  sobra; la referencia se rasteriza con la regla del centro (como `a_malla` de R25). La sobra es lo válido a más de
  100 m de la referencia, sin dominio de EMS (el JSON no lo trae).
- **«cerca_agua» por fuente** (`orilla_por_fuente`): para que una candidata hecha con GSW o WorldCover se pueda medir
  sin su propia fuente (la circularidad está en USO.md).
- **Desplazamientos** solo en los casos con incendio (son los de la puerta): 20 y 40 m al N, S, E y O.
- **`resumen`** agrupa por batería, candidata y modo, y lista los casos que pasan del 1 % (con «aparte» de R25 y el
  render supuesto marcados). Sierra es de diseño: sus filas son beneficio, no puerta.
- **Escalas**: las de R29/R31 (20 m, 60 m en «-60m») y sin escala; «oficial-10m», 10 m y sin escala.
