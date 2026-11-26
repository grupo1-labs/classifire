# `orilla_estricta` rápida y exacta (R34)

R34. 15 oct 2026, de 12:40 a 13:45, con Claude: una sesión lo construyó y otra lo verificó con código propio. [Prototipo, pruebas y resultados](../prototipos/r34-orilla-rapida/); la verificación, en su carpeta `verificacion/`. El criterio se fijó a las 12:50, antes de medir la versión rápida: igualdad píxel a píxel, ≤ 2 s a 9930 × 6141 y ≤ 0,5 s a 3864 × 2564 con los tres ganchos, solo numpy, scipy y scikit-image, y ningún umbral cambia.

## En corto

- **Sí cabe, con la versión rápida.** `orilla_estricta_rapida` calcula lo mismo que `orilla_estricta` (R31) sin transformadas de distancia de la imagen entera. Con Ávila-Madrid (9930 × 6141), añade a la cadena del área quemada **0,6 s en vez de 8,8–9,0 s**. Ningún umbral ni radio cambia.
- **Antes y después**: lo que la regla con sus tres ganchos añade a la cadena, en el portátil (mediana de 3):

  | Caso | `orilla_estricta` (s) | Rápida (s) | Carga |
  |---|---|---|---|
  | Ávila-Madrid, sin escala | 8,80 | **0,60** | 0,9–1,7 |
  | Ávila-Madrid, a 12,346 m/px | 8,96 | **0,62** | 3,3–9,0 |
  | Sierra Oeste 24 jul, 3864 × 2564, a 20 m | 1,21 | **0,088** | 1,5–1,6 |
  | Sierra Oeste 24 jul, sin escala | 1,24 | **0,080** | 1,4–1,5 |

  Cumple el criterio (≤ 2 s y ≤ 0,5 s). La verificación, con carga 3,5–6, sacó 0,71–0,97 s y 0,12–0,14 s.
- **Sale idéntica.** 326 casos reales (los tres pares oficiales con escala y sin ella, Sierra Oeste, Madrid, R16 y las nubladas), 41 rehechos por la verificación con código propio y 997 escenas dibujadas para romperla: 0 píxeles distintos en la máscara final, en cada etapa y en las tres máscaras de la orilla. La puerta del 1 % no cambia.
- **La verificación lo matiza: ahora el coste depende del agua y la nube, no del tamaño.** En Ávila-Madrid, el agua es el 0,3 % de la imagen. Con media imagen de mar dibujada a 61 Mpx, la rápida tarda 4,9 s (la original, 10,5 s); con media imagen de nube, 5,1–8,2 s (la original, 6,6–13,0 s).
- **El resultado básico de Ávila-Madrid sigue justo.** Sin la orilla ya tarda 11,5 s en el portátil (ADR 0007), y la optimización por franjas lo quería bajar a unos 8,7 s. Con la rápida quedaría en unos 9,3 s; con la original, en unos 17,5 s. Es una suma, no una medida de punta a punta.

## 1. Por qué tardaba

`orilla_estricta` hace tres transformadas de distancia (EDT) de la imagen entera: al agua, a la nube estricta y al fuego activo. Son unos tres cuartos de su tiempo. En el perfil de R34, con escala, son 6,3 de 8,7 s, y en el de la verificación, 7,6 de 10,2 s. Pero cada distancia solo se compara en unos pocos píxeles:

| Distancia | Dónde se compara | Radio |
|---|---|---|
| A la nube estricta | En el agua (el 0,3 % de Ávila-Madrid) | 3 km |
| Al agua | En su franja | `round(60 / escala)` y `round(40 / escala)` px: 5 y 3 px a 12,35 m/px; 1 px a 60 m/px |
| Al fuego activo | En el agua y su franja | 500 m |

- **Lo demás** son umbrales, etiquetados y cribas de la imagen entera: unos 2 s con escala (`perfil.md`).
- **La memoria lo empeora.** Con Ávila-Madrid, la original llega a un pico de 2,39 GB (tracemalloc), y el portátil trabaja con 18–19 GB de swap en uso por otras sesiones. Por eso el mismo cálculo varía mucho. En la verificación, la regla sola tardó 10,5–13,0 s según la repetición, y 15,4 s en frío. Con carga 5,9–8,8, tardó 12–46 s (`resultados/tiempos-con-carga.json`).
- **Los ganchos de trozo y de cierre no cuestan casi nada.** Leen la orilla del memo y tardan entre 4 y 10 ms con Ávila-Madrid. En el examen de R32, la cadena con la regla tardaba unos 6 s más que F1 y la regla por separado: 21–24 s, frente a 15,5–17,3 s. Ese hueco no viene de los ganchos:
  - con poca carga, la cadena con la regla tarda lo mismo que F1 más la regla: 10,54 s, frente a 1,74 + 8,88 s;
  - el hueco encaja con la presión de memoria. En la verificación, la cadena con la regla original tardó 12,2–16,3 s según la repetición, y 20,4 s en frío.

## 2. Cómo se hace rápida, y por qué da lo mismo

`reglas_rapidas.py` calcula cada distancia solo donde se compara, con las mismas cuentas que la EDT de scipy:

1. **El píxel más cercano está en el borde.** Se busca el píxel de un conjunto más cercano a un punto de fuera. Ese píxel siempre tiene un vecino a 4 fuera del conjunto: el paso hacia el punto. Por eso basta un árbol k-d con los píxeles del borde. La distancia se compara como en la EDT: `sqrt(float(dy² + dx²)) * escala <= radio`. La suma es entera y exacta, y la raíz es la misma.
2. **Por bloques, no punto a punto** (`_cerca`).
   - Primero se descartan los puntos que no tienen borde en su celda ni en las vecinas. La rejilla es de `ceil(radio / escala) + 1` px.
   - En un bloque de 16 × 16 px, todos los puntos están a ≤ 10,6 px del centro. Si el centro queda claramente dentro o fuera del radio, con 1 px de holgura, todo el bloque cumple o todo el bloque no cumple.
   - Solo se mira punto a punto en los bloques que cruzan el radio.

   Esto importa con nubes y sombras. En el 23 ago nublado, en el minipc con carga 18–20, los bloques bajaron la rápida de 1,9–3,1 s a 0,9–1,6 s.
3. **La franja es una dilatación** (`_franjas`). Con `r` entero, `sqrt(d²) <= r` equivale a `d² <= r²`. Así, la franja de la EDT es el agua dilatada por el disco `dy² + dx² ≤ r²`, menos el agua. Se marca desplazando solo el borde del agua.
4. **Los umbrales y los etiquetados, solo donde pueden cumplirse.**
   - El NBR del agua se calcula solo donde B8A < 0,08.
   - Las firmas de nube, solo donde B02 > 0,23: las dos firmas de F1 piden un visible mayor que 0,23, y el visible es el mínimo de B02, B03 y B04.
   - Las masas de ≥ 1 ha y de ≥ 10 ha se etiquetan en la caja de sus píxeles, donde caben enteras.
   - Los tipos (float32) y el orden de las cuentas son los del original.

Los bordes de la imagen y los casos vacíos (sin agua, sin nube, sin fuego o con radios que redondean a 0 px) siguen el mismo camino que en el original.

Solo usa numpy y scipy: `ndi.label`, `ndi.binary_dilation` en la rejilla y `scipy.spatial.KDTree`, que la app ya usa en `_far_from_main_fire`. La verificación lo comprobó al importar y al ejecutar: no se cargan ni cv2 ni skimage.

## 3. Igualdad, por batería

| Batería | Casos | Dónde | Píxeles distintos | Con «quitar» no vacía |
|---|---|---|---|---|
| Pares oficiales (Ávila-Madrid, La Mierla, Niebla), sin escala y con la del registro | 6 | portátil | 0 | 6 |
| Sierra Oeste 16, 24 y 26 jul (png-lineal, JPEG y 60 m; a su escala y sin ella) | 18 | portátil | 0 | 18 |
| Sierra Oeste 29 jul, 2 y 8 ago | 18 | minipc | 0 | 18 |
| Madrid (R25): 22 escenas, 4 formatos y 2 escalas | 176 | portátil | 0 | 131 |
| R16: 8 incendios, evento y control | 96 | minipc | 0 | 95 |
| Nubladas de R30 (20 y 23 ago) | 12 | minipc | 0 | 12 |
| **Total** | **326** | | **0** | **280** |

- **Qué se cuenta.** «Píxeles distintos» suma la máscara final de `comun.cadena` (R17), sus cuatro etapas (nbr, píxel, filtros y cierre) y las tres máscaras de la orilla (quitar, franja de trozo y no_cerrar). Sale de `resultados/igualdad-*.jsonl`. No hay ninguna diferencia que explicar. «Con quitar no vacía» cuenta los casos en que la máscara «quitar» de la orilla tiene algún píxel: ahí la regla tiene algo que comparar.
- **Con otro código.** La verificación lo repitió con `verificacion/reales.py`, que no usa `igualdad.py`, en 41 casos, y salieron 0 píxeles distintos. Los casos:
  - los pares oficiales sin escala, con la del registro y a otras escalas de 1 a 1000 m/px;
  - Madrid, con la nublada de Vegas de Matute;
  - Sierra Oeste;
  - 8 nubladas, en el minipc.

  En 33 de ellos la orilla cambia la máscara de F1, así que la comparación no es trivial.
- **Con escenas dibujadas para romperla** (`verificacion/sinteticos.py`): 997 escenas, ninguna con diferencias.
  - Agua, nube y fuego en los cantos: 18.
  - La nube a 3 km ± 1,5 px (268) y el fuego a 500 m ± 2 px (416), en posiciones al azar frente a la rejilla y los bloques.
  - Masas de agua a 1–6 px unas de otras, en diagonal y con canales de 1 px: 15. Masas de 1 y 10 ha ± 1 px: 34.
  - 25 escalas, de 1 m a 6 km: 75. Valores exactos en cada umbral, también en float64: 16.
  - Escenas aleatorias (96), un anillo de nube (8), una nube gigante (2), imágenes diminutas, de 1 × N, N × 1 y 3 × 3 (42) y media escena de mar (3).
  - Mar y nube a 9930 × 6141: 4.
- **Las pruebas pillan los errores.** La verificación probó 9 mutantes:
  - el radio menos 1e-6 y `<` en lugar de `<=`;
  - una rejilla más corta y bloques sin holgura (dos mutantes, uno por cada lado);
  - masas en 4-vecindad y un borde con 2 vecinos;
  - el prefiltro de nube a 0,25 y una franja estricta.

  Cada uno hace fallar entre 16 y 62 de las 83 pruebas de R34, y también se ve en las escenas dibujadas. Sin cambios, no falla ninguna.
- **La primera versión**, sin los bloques, también dio 0 píxeles distintos en los 108 casos que quedan guardados (`*-v1.jsonl`, de R16 y las nubladas). Los otros 200 ya no están en `resultados/`.

## 4. Tiempos

En el portátil, como mediana de 3 y en segundos, de `orilla_estricta` → rápida:

| Caso | Regla sola | Con los tres ganchos | Lo que añade a la cadena | Carga |
|---|---|---|---|---|
| **R34** (`resultados/tiempos.json`) | | | | |
| Ávila-Madrid, sin escala | 8,88 → 0,595 | 8,81 → 0,589 | 8,80 → 0,597 | 0,9–1,7 |
| Ávila-Madrid, a 12,346 m/px | 8,68 → 0,600 | 8,95 → 0,629 | 8,96 → 0,616 | 3,3–9,0 |
| Sierra Oeste 24 jul, a 20 m | 1,21 → 0,073 | 1,20 → 0,088 | 1,21 → 0,088 | 1,5–1,6 |
| Sierra Oeste 24 jul, sin escala | 1,05 → 0,069 | 1,23 → 0,070 | 1,24 → 0,080 | 1,4–1,5 |
| **Verificación** (`verificacion/resultados/cronometro.jsonl`) | | | | |
| Ávila-Madrid, sin escala | 10,57 → 0,727 | 11,28 → 0,783 | 11,47 → 0,969 | 3,5–5,3 |
| Ávila-Madrid, a 12,346 m/px | 11,35 → 0,775 | 11,53 → 0,738 | 11,65 → 0,707 | 4,0–6,0 |
| Sierra Oeste 24 jul, a 20 m | 1,46 → 0,091 | 1,53 → 0,109 | 1,58 → 0,121 | 3,5–4,8 |
| Sierra Oeste 24 jul, sin escala | 1,60 → 0,093 | 1,56 → 0,101 | 1,57 → 0,137 | 5,1–5,4 |

- **La cadena entera de Ávila-Madrid**, de F1 sola a F1 con la original y a F1 con la rápida:
  - sin escala: 1,74, 10,54 y 2,33 s;
  - con escala: 2,40, 11,35 y 3,01 s.

  En la verificación salieron 2,10, 13,57 y 3,07 s, y 2,86, 14,51 y 3,57 s.
- **Con el portátil cargado** (carga 5,9–8,8; Ávila-Madrid sin escala), la regla sola tardó 12,0–46,0 s la original y 1,0–1,3 s la rápida.
- **La memoria**, como pico de numpy (tracemalloc, verificación). Con Ávila-Madrid baja de 2,39 GB a 0,40 GB sin escala y a 0,46 GB con escala. Con Sierra Oeste, de 0,39 a 0,07 GB.

**Donde crece.** Son escenas dibujadas, así que se mide la regla sola, sin cadena (verificación):

| Escena dibujada | Tamaño y escala | Original | Rápida | Pico de RAM: rápida (original) |
|---|---|---|---|---|
| Media imagen de mar | 3864 × 2564, a 20 y 60 m | 1,74–1,93 s | 0,98–1,02 s | 0,35 GB (0,39) |
| Media imagen de mar | 9930 × 6141, a 12,346 m | 10,51 s | 4,93 s | 2,14 GB (2,39) |
| Media imagen de nube con sombras | 9930 × 6141, a 12,346 y 60 m | 6,63 y 12,99 s | 5,08 y 8,21 s | 2,44 GB (1,99–2,39) |

- **El perfil** (`verificacion/resultados/perfiles.txt`):
  - con el mar, `agua_rapida` lleva 1,9 s, `_cerca` 1,7 s y `_masas` 1,4 s;
  - con la nube, `_cerca` lleva 4,6 s (2,9 s en consultas al árbol k-d), `nubes_rapidas` 2,4 s y `_masas` 2,3 s.
- **Las nubladas reales de R30** solo están en el minipc. Allí, con carga 17–19, la regla sola tardó 4,16–4,88 s la original y 0,54–1,34 s la rápida. En las mismas condiciones, Sierra Oeste tarda allí 0,28 s, y 0,09 s en el portátil. En el portátil serían unos 0,2–0,45 s, una estimación sin medir.

## 5. La verificación

Una segunda sesión comprobó cada afirmación con su propio código (`verificacion/`). Confirmó:

- la igualdad;
- los tiempos del criterio;
- lo que cuestan los ganchos;
- que solo usa numpy y scipy;
- que las 83 pruebas pasan y pillan los mutantes.

Este entregable vuelve a pasar las pruebas: 83 pasan en 2,69 s (15 oct, 13:47, carga 3,9).

Matizó cuatro cosas, y aquí manda la verificación:

1. **El coste crece con el agua y la nube** (sección 4). El criterio se cumple en los casos para los que se fijó, pero no en una escena de 61 Mpx con media imagen de mar o de nube.
2. **La memoria.** Con las imágenes reales, la rápida reserva unas 5–6 veces menos. Con mucho mar o mucha nube, reserva tanto o más que la original.
3. **El hueco de R32.** No es solo la primera llamada pesada, como decía `perfil.md`: en R32 también lo tenía la segunda repetición. Es variación por memoria y swap.
4. **La primera versión.** De sus 308 casos solo quedan guardados 108.

## 6. Lo que no se pudo comprobar

- **Las nubladas reales en el portátil.** Solo están en el minipc.
- **Una imagen real de 61 Mpx con mucho mar o mucha nube.** No hay ninguna. Con las dibujadas, la rápida tarda 4,9–8,2 s: no cabría en 2 s.
- **El tiempo de la app de punta a punta con la regla dentro.** La regla no está en la app. Lo del resultado básico es una suma de tres medidas:
  - los 11,5 s de hoy sin la orilla ([ADR 0007](../../docs/adr/0007-presupuesto-del-resultado-basico.md), nota del 15 oct);
  - el objetivo de la optimización por franjas, unos 8,7 s en el portátil;
  - los 0,6–1,0 s de la regla.
- **La carga 5,9–8,8** de `tiempos-con-carga.json`. La verificación no la reprodujo.
- **La igualdad entre máquinas.** Se compararon las dos versiones en la misma máquina. Las CPU del portátil y del minipc no siempre dan lo mismo bit a bit (R32), aunque con Ávila-Madrid dieron los mismos píxeles.

## 7. Lo que tendría que copiar la integración de `orilla_estricta`

Aquí no se implementa.

1. **Cambiar un punto del plan.** Donde dice «Las franjas y la distancia al fuego salen de transformadas de distancia», tiene que decir que salen del borde y de un árbol k-d, como en R34. Con EDT, la regla sola tarda 8,7–9,0 s con Ávila-Madrid y rompe el presupuesto.
2. **Las piezas**, en `core/detectors/burned_area.py` y con nombres en inglés:
   - `_masas`, `agua_rapida` y `nubes_rapidas`;
   - `_borde`;
   - `_cerca`, con la rejilla y los bloques de 16 px;
   - `_franjas`;
   - el cuerpo de `orilla_estricta_rapida`.

   Son unas 115 líneas sin docstrings. Solo usan numpy, scipy y el `KDTree` que ese archivo ya importa (línea 29). Sus tres máscaras van a los tres sitios de `BurnedArea.detect`, como los ganchos.
3. **El prefiltro de nubes** (B02 > 0,23, `NUBE_VISIBLE_MIN`). Tiene que salir de la función común de las firmas de nube que se saca de `smoke._plumes`, no de un número copiado. Y con su prueba, `test_las_firmas_de_nube_piden_b02_mayor_que_0_23`.
4. **En `test_burned_area.py`**, la versión con EDT de R31 como oráculo, que son pocas líneas, y las pruebas de igualdad de `test_reglas_rapidas.py`. Como mínimo:
   - las escenas aleatorias;
   - la nube a 2,9 y a 3,1 km;
   - el fuego a 499, 500 y 501 m;
   - el agua en el borde;
   - media escena de agua;
   - el radio en ,5.

   Con el mutante del radio menos 1e-6 tienen que fallar.
5. **El tiempo con Ávila-Madrid**, medido. La orilla con sus ganchos añade unos 0,6 s; a 3864 × 2564, unos 0,09 s, cuando antes eran 1,2 s.
6. **Si R32 o R33 cambian de dónde sale el agua**, `_cerca` y `_franjas` sirven igual: no dependen de cómo se calcula el agua.
