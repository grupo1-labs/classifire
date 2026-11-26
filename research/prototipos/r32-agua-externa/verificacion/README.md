# R32, verificación adversaria de las reglas congeladas (15 oct, 15:15–15:45)

Esta carpeta intenta refutar lo que afirma R32 sobre `gsw_quitar` y `osm_quitar` (`../reglas/CONGELADAS.md`). Usa código
propio y no pasa por el arnés, ni por `medir.py`, `avance.py` o `final.py`. No toca nada congelado ni nada de otros
agentes.

## En corto

- **Mis cifras cuadran con las de R32 en 16 escenas**: lagos, oficial, una nublada, los tres pares oficiales y
  la Sierra Oeste.
  - La pérdida coincide a la milésima.
  - La máscara de la regla congelada es idéntica a la mía, con 0 píxeles distintos.
  - La cadena sin ganchos da la máscara de la app y la regla «identidad» da 0 cambios.
  - Las sumas y los recuentos de los resúmenes salen igual de los JSONL (`sumas.py`).
- **`osm_quitar` no pasa la puerta si 40 m vale en cualquier dirección.**
  - En Toledo, oficial-10m a 10 m, modo sola, pierde un 0,97 % hacia el norte (N40, lo que midió el arnés).
  - Hacia los 338–338,5°, también a 40 m, pierde un **1,002–1,003 %**. A 45 m, 15 de 26 ángulos pasan del 1 %.
  - `gsw_quitar` no tiene este problema: su peor caso a 40 m en 72 direcciones es 0,607 %, el mismo que dio N40.
- **Escenario 1 de verdad (la georreferencia del registro de la app):**
  - Fuera de la biblioteca de referencia, la app rechaza 8 de 8 pares (Niebla, La Mierla y 6 de R25), con 5–6
    inliers frente a los 25 que exige. La regla no actúa y sale F1 tal cual.
  - Cuando la app sitúa la escena, el error frente a la rejilla verdadera es de 1,4–4,0 m de mediana (≤ 4,6 m) en
    5 pares. La pérdida apenas cambia: en Ávila-Madrid, 0,0205 % (GSW) y 0,0285 % (OSM).
- **Sin red, sale la misma máscara.** Lo probé en un espacio de nombres sin red (`unshare -rn`), con proxies a un
  puerto cerrado y `socket.connect` cortado: 0 intentos de conexión y 0 píxeles distintos.
- **Coste en el portátil** (carga ~2):
  - a 9930 × 6141, GSW añade 0,71 s y OSM 0,54 s;
  - a 3864 × 2564, 0,17 s y 0,13 s.
- **Lo que hay que llevar a la demo**: GSW pesa 4–45 KB por zona y OSM, 0,1–3,4 MB. Las dos licencias lo permiten
  citando la fuente.

## Las cifras (mía / R32)

**Las escenas recalculadas.** Son 16, todas en modo sola y sumada:
- lagos: Odelouca (oficial-10m a 10 m; 60 m con escala y sin ella), Sil-A Rúa y Almendra (oficial-10m sin escala) y
  Cíjara (sequía, png-lineal);
- oficial: Toledo (oficial-10m a 10 m y sin escala) y Huelva (JPEG a 20 m);
- nubladas: 20 ago, con el 5 % de nubes;
- pares oficiales: La Mierla (con el registro del examen y sin escala), Niebla (con el registro del examen) y
  Ávila-Madrid (con el registro de la app);
- Sierra Oeste: 29 jul y 2 ago, con el registro de la app.

**Frente al arnés.** En las 32 filas comparables (`resultados/compara.md`), la pérdida difiere como mucho 0,0005
puntos y lo quitado, 0 ha. La orilla quitada difiere ≤ 1,8 ha: yo llevo el agua de referencia a la rejilla por vecino
más próximo y el arnés, por máximo. En las nubladas, «sobra» es otra definición: la mía es «a más de 100 m de EMS».

| escena | regla | pérdida sola | peor a 40 m: N/S/E/O → todas las direcciones |
|---|---|---|---|
| Toledo oficial-10m, 10 m | osm | 0,355 % / 0,355 | 0,970 (N) → **1,003 % (338,5°)**: el barrido cada 0,5° da 2 de 51 ángulos > 1 %. A 45 m, 15 de 26 |
| Toledo oficial-10m, 10 m | gsw | 0,289 / 0,289 | 0,607 (N) → 0,607 (0°), en 72 direcciones |
| Huelva JPEG, 20 m | osm / gsw | 0,275 / 0,278 | 0,587 → 0,598 (20°) / 0,509 → 0,521 (20°) |
| Odelouca oficial-10m, 10 m | osm / gsw | 0,308 / 0,129 | 0,344 → 0,364 (135°) / 0,171 → 0,171 |
| nublada 20 ago, 20 m | osm / gsw | 0,147 / 0,074 | 0,249 → 0,250 / 0,140 → 0,158 (225°) |
| La Mierla con el registro del examen | osm / gsw | 0,0194 / 0,0169, las mismas que el examen | → 0,067 / 0,048 |
| Niebla con el registro del examen | osm / gsw | 0,0015 / 0,0044, las mismas | → 0,024 / 0,031 |
| Ávila-Madrid con el registro de la app | osm / gsw | 0,0285 / 0,0205 (examen: 0,0278 / 0,021) | — |

**Escenario 1 con el registro de la app** (`resultados/registro__*.json`, `sierra__*.json` y
`par__madrid-avila@reg__app.json`):
- Rechaza 8 de 8 pares fuera de la biblioteca: Niebla, La Mierla y, de R25, Toledo, Loeches, Brieva, La Mierla,
  Puentes Viejas y Vegas de Matute. Ninguno pasa de 6 inliers; hacen falta 25.
- Acepta 5 de 5 pares que solapan la biblioteca: Valmojado, Zarzalejo, Tres Cantos y la Sierra Oeste del 29 jul y
  del 2 ago. El error frente a la rejilla verdadera es de 1,4–4,0 m de mediana y ≤ 4,6 m en 25 puntos.
- Con la georreferencia de la app:
  - Sierra Oeste, 29 jul: pierde 0,049 % (GSW) y 0,086 % (OSM), frente a 0,048 % y 0,084 % con la verdadera;
  - Sierra Oeste, 2 ago: 0,032 % y 0,069 %, frente a 0,035 % y 0,072 %;
  - Ávila-Madrid: la app y el examen difieren 2,1 m de mediana y 3,9 m como mucho.

**Un incendio dentro del vaso.**
- **Cota de la pérdida**: lo que la referencia tiene dentro de la zona.
  - Toledo: el 0,58 % (GSW) y el 1,08 % (OSM), sobre todo en las riberas. Es lo que hace fallar a OSM desplazado.
  - Odelouca: el 0,34 % y el 0,53 %.
  - En el resto, ≤ 0,25 %.
- **La guarda de 500 m no protegió nada en 7 de las 12 escenas con referencia.** Un incendio de hierba en el lecho
  seco, ya sin fuego activo a ≤ 500 m, desaparece entero: es un límite de diseño.
- **La pérdida local** (lo acertado a ≤ 1 km de la zona) es ≤ 0,68 % en todas.

**Sin red** (`resultados/sin-red.json`): 0 intentos de conexión y 0 píxeles distintos, en Ávila-Madrid (9930 × 6141)
y en la Sierra Oeste a 20 m, con GSW y con OSM.

**Tiempo en el portátil** (`resultados/tiempo-portatil.json`, mediana de 3, carga ~2):

| tamaño | cargar y detectar | cadena de F1 | GSW añade (leer) | OSM añade (leer) |
|---|---|---|---|---|
| 9930 × 6141 (Ávila-Madrid, escala del registro) | 6,5 s | 2,28 s | 0,71 s (0,46) | 0,54 s (0,26) |
| 3864 × 2564 (Sierra Oeste, JPEG de 20 m) | 1,31 s | 0,59 s | 0,17 s (0,10) | 0,13 s (0,06) |

**Tamaño por zona** (GSW / OSM):
- Ávila-Madrid: 44,8 KB / 3,38 MB en la carpeta común, y 37,8 KB / 2,96 MB con la huella entera;
- Sierra Oeste: 15,7 KB / 742 KB;
- Tres Cantos: 3,8 KB / 241 KB;
- Niebla: 7,3 KB / 100 KB;
- La Mierla: 11,7 KB / 111 KB.

**Licencias** (copias en `data/external/r32-agua/verificacion/web/`):
- GSW, según el catálogo de Earth Engine: «free of charge, without restriction of use». Pide citar a Pekel et al.
  (2016) y poner «Source: EC JRC/Google» en el mapa.
- OSM: ODbL. Pide citar «© OpenStreetMap contributors», y una base de datos derivada que se distribuya lleva la misma
  licencia.

## Qué hay

| archivo | qué hace |
|---|---|
| `verificar.py` | el núcleo propio. Órdenes: `caso`, `par`, `sierra`, `nublada`, `barrido` y `registro` (docstring) |
| `compara.py` | mis cifras frente a las filas del arnés → `resultados/compara.md` |
| `sumas.py` | rehace desde los JSONL las sumas y recuentos que citan los resúmenes → `resultados/sumas.json` |
| `sin_red.py` | la zona sin red (`referencia` con red; `comprobar` dentro de `unshare -rn`) → `resultados/sin-red.json` |
| `tiempo.py` | lo que añaden las reglas en el portátil → `resultados/tiempo-portatil.json` |
| `resultados/*.json` | una salida por escena, por barrido o por registro (pequeñas) |

## Cómo se ejecuta

Todo va desde `backend/`. En el minipc, antes: `export PATH=$HOME/.local/bin:$PATH`.

```bash
V=../research/prototipos/r32-agua-externa/verificacion
uv run python $V/verificar.py caso lagos odelouca-2018/2018-08-18/oficial-10m 10 --dirs 36    # minipc
uv run python $V/verificar.py caso oficial toledo-2019/2019-07-01/oficial-10m 10 --dirs 72    # minipc
uv run python $V/verificar.py barrido oficial toledo-2019/2019-07-01/oficial-10m 10 osm --r 40 --desde 325 --hasta 350 --paso 0.5
uv run python $V/verificar.py par la-mierla-guadalajara reg --dirs 36                        # minipc (EMS del par)
uv run python $V/verificar.py par madrid-avila reg --dirs 0 --georref app                     # portátil (biblioteca)
uv run python $V/verificar.py registro ../data/reto/niebla-huelva <carpetas de casos...>       # portátil
uv run python $V/verificar.py sierra 29jul cb-por-defecto-jpg --app-json $V/resultados/registro-portatil.json  # minipc
uv run python $V/verificar.py nublada 2026-08-20_S2C png-lineal 20                           # minipc
flock -x ../data/external/apoyo/locks/pesado.lock uv run python $V/tiempo.py                 # portátil
```

**Dónde están los datos.**
- Minipc: las baterías lagos, oficial, nubladas y r17-casos, y el EMS de La Mierla y Niebla.
- Portátil: la biblioteca de referencia (`data/external/reference_library`) y el EMSR900.
- Los registros de ejecución están en `data/external/r32-agua/verificacion/` de cada máquina (`logs/` en el minipc).
- La copia de las fuentes de Niebla (116 KB) está en `data/external/r32-agua/verificacion/fuentes/` del minipc.

## Lo propio y lo reutilizado

**Propio:**
- la rejilla del caso;
- la zona: GSW `max_extent == 1` por vecino más próximo, desde la carpeta que más cubre la rejilla, y OSM sin humedales
  ni glaciares, con la regla del centro del píxel;
- la guarda de 500 m: distancia exacta en toda la rejilla, en la escala de los filtros de la app;
- los ganchos y la unión con `orilla_estricta`;
- la referencia: el GeoJSON o el EMS rasterizado aquí, con la regla del centro;
- la pérdida, el beneficio y los desplazamientos: N direcciones a 20 y 40 m (0° = rejilla al norte, 90° = al este,
  que es el «E40» del arnés).

**Reutilizado:**
- la carga y los detectores de la app (`wildfire.inputs.load`, `REGISTRY`);
- la cadena de F1 de R17 (`comun.cadena`) y `orilla_estricta` de R31;
- el registro de la app (`wildfire.registration`);
- en `sierra`, la verdad de la caché de R17 (`data/external/r17-cache`, solo en el minipc).

La regla congelada (`candidatas.py`) se ejecuta tal cual en cada escena, solo para comparar su máscara con la mía.

## Decidido

- Las direcciones van cada 5° a 40 m y cada 10° a 20 m. La de 40 m se afina cada 0,5° donde el peor caso roza el
  1 %.
- En la Sierra Oeste, el escenario 1 se mide con los JPEG del 29 jul y del 2 ago. El registro se hace en el portátil,
  y la medida en el minipc, con su resultado (`--app-json`).
- En Ávila-Madrid con el registro de la app, «sobra» se mide frente a los dos productos del 26 jul y no frente a todo
  el EMSR900, porque leer los 324 MB tarda minutos. Solo afecta al beneficio, no a la puerta.
- La copia de las fuentes de Niebla va a mi carpeta de datos del minipc, donde no estaba.
- No mido nada de R33.

## Fallos y avisos

- En el minipc falta la carpeta de fuentes de Niebla de avance-r32 (`examen/avance-r32/fuentes/niebla-huelva`). El
  examen la midió con otra. La copié a mi carpeta.
- La carpeta común de Toledo cubre el 58,7 % de la rejilla de oficial-10m. Fuera de ella, la regla no quita nada.
- El portátil no tiene `data/external/r17-cache` ni el EMS de La Mierla y Niebla.
