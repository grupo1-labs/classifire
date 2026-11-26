# R13 · Revisión adversarial de R09

La implementación sigue únicamente en el bloque Python de la §6 de
[`metodologia-operativa.md`](../../teledeteccion/metodologia-operativa.md).
`reference.py` lo localiza desde `__file__`, lo extrae y lo carga en memoria.
Las pruebas no importan la copia antigua de R05.

## Ejecución

Desde la raíz del repositorio:

```bash
uv run --with pytest --with numpy --with rasterio --with shapely --with pyproj --with scipy pytest -q research/prototipos/r9-metricas
uv run --script research/prototipos/r9-metricas/reproducir.py
uv run --script research/prototipos/r9-metricas/medir.py
```

- Las pruebas con datos locales hacen `skip` si no están disponibles. Las demás
  usan geometrías sintéticas, sin descargar nada. La autocomprobación del bloque
  también forma parte de la batería.
- `reproducir.py` procesa una escena cada vez y guarda `resultados.json`: las dos
  tablas de la §5, dNBR, el control de rasterización, desplazamientos en ambos
  sentidos del eje x y tiempos de tres llamadas consecutivas. `medir.py` guarda
  `tiempos.json` para la máscara densa del 26 jul. Son tiempos de evaluación,
  no de `analyse` ni de arranque en frío de una aplicación.
- `resultados.json` identifica mediante SHA-256 el bloque usado en su medición.
  La comparación entre versiones se documentó en la revisión R13.

## Decisiones del experimento

- Reflectancias `float64`, sin modificar los umbrales de R09. `float32` cambia
  clasificaciones junto a NBR = −0,1: por ejemplo, el error de área de `png-lineal`
  sería −6,304 % en vez de −6,353 %. Con `float64` se reproduce la tabla original.
- Validez: B12 distinto de cero en bandas; algún canal NIR/SWIR distinto de cero
  en los renders. Para dNBR se exige también B12 válido en la previa. Se usa
  la previa S2A del 16 jul sin corrección de registro, como en R09.
- La agregación fina usa la regla del centro; después aplica fracción ≥ 0,5.
  El dominio se rasteriza por centro y los frentes con `all_touched=True`.
- Distancias de frentes: centros enteros contra la unión de rectángulos.
  Un oráculo separado en Shapely comprueba ambos sentidos. No se convierten
  estos recuentos de píxeles en longitudes vectoriales exactas.
- Mallas: se conservan ambos tamaños de píxel. Se admiten rotaciones y las pequeñas
  cizallas de un ajuste afín si |cos θ| ≤ 10⁻³ entre sus ejes. El error relativo de
  la distancia calculada por ejes es menor del 0,051 %, acotado por
  `1/sqrt(1 - |cos θ|) - 1`. El determinante y la rasterización usan la afín completa.
  Las pruebas cubren el ajuste a UTM de la analítica real de R12, un ajuste con
  ruido de 0,3 px y el rechazo de una cizalla fuerte con cos θ = 0,1.
  Para grados, pies, EPSG:3857 y cizallas mayores se exige reproyectar.
- En la sensibilidad, una referencia uniforme no tiene borde interior. No se
  inventa un píxel exterior para excluir errores de una sola esquina.

## Hallazgos cubiertos

| ID | Fallo reproducido | Cobertura principal |
|---|---|---|
| R13-R09-H1 | Máscaras numéricas usadas como índices; frente de referencia fuera del dominio | `test_metricas.py`, `test_malla.py` |
| R13-R09-H2 | Medio píxel descontado no mide la distancia al cuadrado en diagonal | `test_metricas.py`, `test_datos_locales.py` |
| R13-R09-H3 | Grados etiquetados como metros, área incorrecta con giro y escala única para píxeles rectangulares | `test_malla.py`, `test_metricas.py` |
| R13-R09-H4 | `round` asigna mal llamas justo en bordes internos y exteriores | `test_malla.py` |
| R13-R09-H5 | La duda sobre el CRS de R12 sigue abierta pese a tener EPSG:4326 en los datos | `test_malla.py` |
| R13-R09-H6 | La franja de sensibilidad oculta errores en referencias uniformes | `test_metricas.py` |

Las fórmulas de área, la transformación recorte/escala, la agregación fraccional,
el recall sin emparejamiento 1:1, el algoritmo húngaro a radios operativos y las
cifras principales de IoU resisten las comprobaciones. No se ha justificado la
afirmación estadística general de que una diferencia de IoU < 0,03 carece de
significado: el techo de rasterización no es un intervalo de confianza. Se
mantiene sin cambios por no disponer de una prueba independiente que la resuelva.
Las afirmaciones que dependen exclusivamente de fuentes web no son comprobables
sin red. No se han ejecutado nuevas variantes de render no lineal.

## Copias y consumidores fuera de estas rutas

- `research/prototipos/r5-falsos-positivos/r09_ref.py` sigue conteniendo el bloque
  anterior. Hay que sincronizarlo desde la §6 y recalcular los resultados de
  frentes de R05 y R08. Las firmas públicas se conservan. La verdad añade
  `px_size_m`; `px_m` mantiene el lado de área equivalente. Las distancias y
  algunas exhaustividades cambian; las cifras de área de las mallas existentes
  no cambian. Un CRS no admitido ahora produce `ValueError`.
- `research/prototipos/r5-falsos-positivos/contexto.py:167` reconstruye la franja
  de sensibilidad por su cuenta y conserva H6. Debe llamar a
  `burned_area_metrics(quemado, t, buffer_px=1)` tras sincronizar la copia.
- `research/prototipos/r5-falsos-positivos/contexto.py:175` cuenta aciertos usando
  `dist_m`, redondeado a una décima. Un punto a 40,04 m produce `dist_m=[40.0]`
  y se cuenta como acierto, aunque `hotspot_metrics(...)[40]['recall']` da 0.
  Debe usar el recall sin redondear para obtener el recuento. No cambia la
  definición de la métrica en R09.

Ninguno de esos archivos se ha editado.

## Verificación del 11 oct 2026

- Batería completa tras ajustar la tolerancia angular: **54 passed** (13,56 s).
- Bloque extraído y ejecutado con `uv run --script`: **autocomprobación OK**,
  incluida la verdad real del 24 jul. Se mantiene la aserción horizontal de 2,5 m.
- `reproducir.py`: **28,27 s**, pico del proceso **943,54 MiB**.
- `medir.py`: **7,37 s** en total; mediana de `hotspot_metrics` **1,44 s**,
  pico del proceso **409,86 MiB**.
- Estas mediciones se conservan tras ajustar la tolerancia angular: los casos
  usan mallas UTM norte arriba y sus cifras no cambian. El SHA-256 de
  `resultados.json` corresponde al bloque anterior a ese ajuste.
- Las cinco firmas públicas siguen intactas.
