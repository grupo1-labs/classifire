# R34: `orilla_estricta` rápida y exacta

`orilla_estricta_rapida` da las mismas tres máscaras que `orilla_estricta` (R31), píxel a píxel, en todos los casos medidos, y tarda unas 15 veces menos. Ningún umbral ni radio cambia.

> **Verificación.** Una segunda sesión lo comprobó con código propio (`verificacion/`). El entregable es [research/teledeteccion/orilla-estricta-rapida.md](../../teledeteccion/orilla-estricta-rapida.md), y donde difiere de este README, manda él. La verificación matiza cuatro puntos:
>
> - el coste crece con el agua y la nube: con media imagen de mar o de nube a 61 Mpx, la rápida tarda 4,9–8,2 s;
> - con mucho mar o mucha nube, la rápida reserva tanta RAM como la original;
> - el hueco de R32 es variación por memoria, no solo la primera llamada;
> - de los 308 casos de la primera versión solo quedan 108 en `resultados/`.

## En corto

- **Tiempo**, en el portátil, como mediana de 3 repeticiones, con los tres ganchos de la cadena (píxel, trozo y cierre):

  | Caso | `orilla_estricta` | rápida | Lo que añade a la cadena: antes → después |
  |---|---|---|---|
  | Ávila-Madrid, 9930 × 6141, sin escala | 8,88 s | **0,60 s** | 8,80 → 0,60 s |
  | Ávila-Madrid, con la escala del registro (12,346 m) | 8,68 s | **0,60 s** | 8,96 → 0,62 s |
  | Sierra Oeste 24 jul, 3864 × 2564, a 20 m | 1,21 s | **0,073 s** | 1,21 → 0,088 s |
  | Sierra Oeste 24 jul, sin escala | 1,05 s | **0,069 s** | 1,24 → 0,080 s |

  La carga del portátil (`os.getloadavg`, 1 min) estaba en 1,4–1,6 en Sierra Oeste, en 0,85–1,7 en Ávila-Madrid sin escala y en 3,3–9 con escala, por otras sesiones. La rápida no se movió: 0,596–0,602 s.

  El criterio pedía ≤ 2 s a 9930 × 6141 y ≤ 0,5 s a 3864 × 2564. Se cumple con margen. La cadena entera de Ávila-Madrid queda así:
  - sin escala, F1 tarda 1,74 s; con `orilla_estricta`, 10,54 s, y con la rápida, 2,33 s;
  - con escala, 2,40, 11,35 y 3,01 s.

  Con el portátil cargado (5–9, con 18 GB de swap; `resultados/tiempos-con-carga.json`), `orilla_estricta` sola tardó 12–46 s, y la rápida, 1,0–1,3 s.
- **Igualdad**: **326 casos, 0 píxeles distintos**:
  - los 3 pares oficiales, con escala y sin ella (6);
  - Sierra Oeste (36: el 16, el 24 y el 26 jul en el portátil; el 29 jul, el 2 y el 8 ago en el minipc);
  - Madrid de R25 (176, en el portátil);
  - R16 (96) y las nubladas de R30 (12), en el minipc.

  La primera versión, sin los bloques de `_cerca`, también dio 0 en 308 casos (`*-v1.jsonl`). En cada caso la máscara final de `comun.cadena` es idéntica, y también cada etapa (píxel, filtros y cierre) y las tres máscaras de la orilla (quitar, franja de trozo y no_cerrar). Ninguna diferencia que explicar: la puerta del 1 % no cambia.
- **Los «~6 s» de los ganchos** del examen temprano de R32 no son de los ganchos. El de trozo y el de cierre tardan 4–5 ms porque usan la orilla del memo. Eran el coste de la primera llamada pesada tras cargar el par: cada transformada de distancia de 61 Mpx crea unos 2,5 GB de temporales, y con el swap del portátil en uso la primera pasada sale mucho más lenta (`perfil.md`).
- Solo numpy y scipy (`ndi.label`, `ndi.binary_dilation` en una rejilla pequeña y `scipy.spatial.KDTree`, que la app ya usa en `_far_from_main_fire`). Nada de OpenCV.

## Qué hay

| Archivo | Qué es |
|---|---|
| `reglas_rapidas.py` | `orilla_estricta_rapida` (la firma y la salida de `orilla_estricta`), `ganchos_orilla_estricta_rapida` y sus piezas |
| `test_reglas_rapidas.py` | 83 pruebas: la versión rápida contra `orilla_estricta` en escenas dibujadas y en los casos límite |
| `perfil.py`, `perfil.md` | el perfil de `orilla_estricta` y de la cadena con Ávila-Madrid: cada paso, cada gancho y cProfile |
| `igualdad.py` | las dos cadenas en cada caso real; `resultados/igualdad-<batería>.jsonl` |
| `tiempos.py` | las medianas de 3 en el portátil; `resultados/tiempos.json` |
| `resultados/` | `perfil-*`, `igualdad-*.jsonl` (una línea por caso: píxeles distintos y segundos de cada versión) y `tiempos.json` |

## Cómo se ejecuta

Desde `backend/`:

```bash
uv run pytest ../research/prototipos/r34-orilla-rapida/                                      # 83 pruebas, ~3 s
uv run python ../research/prototipos/r34-orilla-rapida/perfil.py --escala sin                  # o --escala reg
uv run python ../research/prototipos/r34-orilla-rapida/igualdad.py oficiales                   # sierra | madrid | r16 | nubladas
uv run python ../research/prototipos/r34-orilla-rapida/igualdad.py sierra --fechas 29jul 2ago 8ago   # en el minipc
uv run python ../research/prototipos/r34-orilla-rapida/tiempos.py --reps 3                     # en el portátil
```

Los pares oficiales se cargan con `examen.escena` de R32, y la escala del registro, con `examen.registro`. El 29 jul, el 2 y el 8 ago de Sierra Oeste (`data/external/r17-casos`), R16 y las nubladas de R30 solo están en el minipc.

## Cómo funciona, y por qué da lo mismo

`orilla_estricta` hace tres transformadas de distancia (EDT) de la imagen entera, y son el 70 % de su tiempo. Pero cada una solo se compara en pocos píxeles:

| Distancia | Dónde se compara | Con qué |
|---|---|---|
| A la nube estricta | en el agua (el 0,3 % de Ávila-Madrid) | ≤ 3 km |
| Al agua | en su franja | ≤ `round(60 / escala)` y `round(40 / escala)` px: 5 y 3 a 12,35 m; 1 a 60 m |
| Al fuego activo | en el agua y su franja | ≤ 500 m |

La versión rápida calcula solo eso, con las mismas cuentas:

1. **El píxel más cercano de un conjunto, visto desde fuera, está en su borde**, es decir, tiene un vecino a 4 fuera del conjunto. El paso hacia el punto acerca, así que si ese vecino fuera del conjunto, el píxel no sería el más cercano. Por eso basta un árbol k-d con los píxeles del borde. Con el más cercano, la distancia se calcula como la EDT de scipy: `sqrt(float(dy² + dx²)) * escala <= radio`. La suma es entera y exacta, y la raíz, la misma.
2. **Para no consultar el árbol punto a punto** (`_cerca`), se descartan primero los puntos sin borde en su celda ni en las vecinas de una rejilla de `ceil(radio / escala) + 1` px. Después, por bloques de 16 × 16 px, la distancia de cada punto está a ≤ 10,6 px (la semidiagonal) de la del centro del bloque. Así, un bloque entero cumple o entero no cumple, con 1 px de holgura. Solo se mira punto a punto en los bloques que cruzan el radio. Con nubes y sus sombras esto pasa de millones de consultas a unos miles: en una escena nublada sintética de 10 Mpx, consultar 2,2 millones de puntos de sombra costaba 1,9 s.
3. **La franja es una dilatación** (`_franjas`). Con `r` entero, `sqrt(d²) <= r` equivale a `d² <= r²`. Así que `~agua & (d_agua <= r)` es el agua dilatada por el disco `dy² + dx² ≤ r²`, menos el agua. Se marca desplazando solo el borde del agua por los desplazamientos del disco.
4. **Umbrales y etiquetados donde pueden cumplirse.** El NBR del agua solo se calcula donde B8A < 0,08. Las firmas de nube, solo donde B02 > 0,23, porque las dos piden un visible > 0,23, y el visible es el mínimo de B02, B03 y B04. El etiquetado de ≥ 1 ha y de ≥ 10 ha se hace en la caja de sus píxeles, donde caben sus masas enteras. Cada cuenta se hace con los mismos tipos (float32 de la escena) y el mismo orden que el original. Así, elemento a elemento, sale el mismo número.

Los bordes de la imagen no cambian nada. La EDT de scipy no ve nada fuera de la imagen, el borde con marco vacío cuenta los píxeles del canto (sobran sin cambiar el más cercano), y la franja se recorta a la imagen. Tampoco cambian los casos vacíos (sin agua, sin nubes, sin fuego) ni los radios que redondean a 0 px: siguen el mismo orden de salidas que el original.

## Pruebas

`test_reglas_rapidas.py` compara las tres salidas con `np.array_equal`. Cubre:
- 8 escenas aleatorias con 7 escalas, con fuego y sin él: agua irregular con valores a los dos lados de cada umbral, nubes rojizas y no rojizas, fuego suelto y en grupos, y un trozo no válido;
- los estanques de R31;
- agua en el borde y en las esquinas, media escena de mar y la escena entera de agua;
- un canal a 2,9 km y a 3,1 km de una nube;
- un fuego a 499, 500 y 501 m de la orilla (escalas de 19,96, 20 y 20,04 m);
- fuego encima del agua;
- sin agua, sin fuego y sin nubes;
- agua de < 1 ha y ceniza con NBR de quemado;
- un radio en ,5 (40 / 16 → `round` da 2);
- un lago de 300 × 500 px que cruza los 3 km;
- que las firmas de nube no marcan nada con B02 ≤ 0,23.

Una mutación (el radio menos 1e-6) hace fallar las pruebas.

## Límites

- `nubes_rapidas` supone que las firmas de `reglas_v2.nubes` (`smoke._plumes` en la app) piden un visible > 0,23. Si alguien cambia esos umbrales, hay que cambiar `NUBE_VISIBLE_MIN`. Lo vigila `test_las_firmas_de_nube_piden_b02_mayor_que_0_23`.
- El tiempo crece con el agua y con la nube, no con la imagen. Con media escena de mar, cada píxel de agua pasa por varios arrays de int64. No se ha medido a 61 Mpx con mucho mar ni con mucha nube.
- La escena más nublada es el 23 ago de R30, a 3864 × 2564, medida en el minipc con carga 17–20. Ahí la rápida tarda 0,9–1,6 s, frente a 4,4–6,1 s de `orilla_estricta`. Los bloques de `_cerca` la bajaron de 1,9–3,1 s. Lo que queda no está perfilado: con nubes enormes, probablemente sea el borde y el etiquetado de la nube. A 61 Mpx y tan nublada podría pasar de 2 s.
- La igualdad es entre las dos versiones en la misma máquina. Como ya avisa R32, el portátil y el minipc no dan la misma máscara de la app bit a bit.

## Qué tendría que copiar la integración de `orilla_estricta`

1. **Cambiar el punto del plan** que dice «Las franjas y la distancia al fuego salen de transformadas de distancia». Las distancias tienen que salir como en R34, del borde y de un árbol k-d. Con EDT, la regla no cabe en los 10 s con el par oficial grande: 8,7–8,9 s solo ella. Con R34, ~0,6 s.
2. **En `core/detectors/burned_area.py`**, las piezas de `reglas_rapidas.py`, con nombres en inglés:
   - `_masas`, para el agua de ≥ 1 ha y la nube estricta de ≥ 10 ha;
   - `_borde`;
   - `_cerca`, con la rejilla y los bloques de 16 px;
   - `_franjas`;
   - el cuerpo de `orilla_estricta_rapida`, con sus tres máscaras en los tres sitios de `BurnedArea.detect`.

   `KDTree` ya está importado ahí.
3. **El prefiltro de nubes** (B02 > 0,23) tiene que salir de la función común de las firmas de nube que se saca de `smoke._plumes`, no de un número repetido. Hay que llevar también su prueba.
4. **En `test_burned_area.py`**, como oráculo, la versión con EDT (la de R31, de pocas líneas). Hay que llevar las pruebas de igualdad de este `test_reglas_rapidas.py`, al menos las aleatorias, la de 2,9 y 3,1 km, la de 499, 500 y 501 m, la del borde, la de media escena de agua y la del ,5.
5. **En `## Outcome`**, el tiempo a 3864 × 2564: la orilla con sus ganchos añade ~0,09 s a la cadena (antes, ~1,2 s).
