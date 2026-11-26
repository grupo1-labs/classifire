# La guarda local de nubes de las orillas (R30)

R30. Madrugada del 15 oct 2026, con Claude, en una sesión interactiva. [Prototipo, pruebas y resultados](../prototipos/r30-guarda-nubes/).

## En corto

- **La guarda local hace segura `orilla_v2` con nubes, pero la apaga donde servía.** No cumple el criterio que se fijó antes de medir.
- **Seguridad.** En la escena nublada de Madrid (Vegas de Matute, 13 ago), `orilla_v2` pierde del 4,4 al 11 % del quemado de referencia y `orilla_v2_local`, como mucho el 0,70 %. En los 8 incendios de R16 y en los 72 casos de Madrid, 0 casos pasan del 1 %.
- **Beneficio.** En el control del 16 jul a 20 m, el caso del Burguillo que la motivó, `orilla_v2` quita 50 ha y `orilla_v2_local`, 0. En R16 conserva 14 de 258 ha; en Madrid, 134 de 172.
- **Por qué.** Las firmas de nube del detector de humo de F1 también saltan con suelos claros de espectro plano (un pueblo o una cantera: B02 0,31, B04 0,36, B12 0,34). El 16 jul marcan el 0,37 % de la imagen en 1 523 trozos, y con el radio de 3 km dejan fuera el 96 % del agua de la escena.
- **Lo que no se pudo medir:** las escenas nubladas nuevas. De las 5 elegidas (20 y 23 ago, 4 y 22 sep y 12 oct de 2026, con el 6–30 % de nubes) solo se bajaron 2 antes de que la descarga se parara.
- **Recomendación:** `orilla_v2` no entra el jueves. Para más adelante haría falta un detector de nubes más estricto (blancura, brillo en B02, tamaño y forma, o la SCL con las bandas en bruto), validado en esas escenas nubladas.

## 1. La regla y el criterio

Se fijaron el 15 oct a las 05:15, antes de ver datos nuevos:

- **`orilla_v2_local`** es `orilla_v2` (R29) con el agua propia a ≤ 3 km de una nube fuera del agua. Las nubes son las firmas de agua y de hielo del detector de humo de F1 (`reglas_v2.nubes`). Los 3 km salen de la geometría: la sombra cae a la altura de la nube × tan(cenit solar), de 0,4 a 3 km en verano sobre Madrid.
- **Criterio:** en las escenas nubladas nuevas, como mucho el 1 % de pérdida por caso; en lo ya visto, como mucho el 1 % y al menos la mitad de lo que quita `orilla_v2`, sobre todo el contorno del Burguillo en el control.

Sus pruebas (`test_reglas_local.py`, 9) comprueban que sin nubes da exactamente `orilla_v2` y que una sombra junto a una nube deja de ser agua mientras un embalse a 6,4 km la sigue siendo.

## 2. Lo medido

Con el arnés de R29 (`medir_guarda.py`, métricas de la aceptación) y, en Madrid, con el medidor de R25 (`reglas_madrid.py`):

| Batería | Pérdida (casos > 1 %) | Lo que quita `orilla_v2` | Lo que quita `orilla_v2_local` |
|---|---|---|---|
| Madrid, 72 casos con incendio | 0 | 172 ha de sobrante | 134 ha |
| Madrid con nubes (Vegas de Matute, 8 casos) | 0 (peor 0,70 %; `orilla_v2`, 4,4–11 %) | — | — |
| R16, 48 casos con incendio | 0 | 258 ha | 14 ha |
| R16, controles | — | 58 ha | 18 ha |
| Control del 16 jul (PNG y JPEG, 20 m y sin escala) | — | 23–50 ha | 0–7 ha |
| Control del 16 jul a 60 m | — | 14 ha | 14 ha |
| 24 jul, PNG a 20 m | — | 50 ha | 36 ha |

Sierra Oeste se paró a los 7 casos (`resultados/sierra-parcial.jsonl`): ya enseñaba el fallo del beneficio y la medida iba lenta.

## 3. Límites

- Todo lo medido ya se había visto: la escena nublada de Madrid motivó la guarda. Faltan las escenas nubladas nuevas, que eran la prueba de verdad.
- No se tocaron el radio ni la firma de nube después de ver los resultados: cambiarlos ahora sería ajustarse a lo visto.
- Las 2 escenas nubladas bajadas están en el minipc (`data/external/r30-guarda-nubes/escenas/`), listas para la próxima vez.
