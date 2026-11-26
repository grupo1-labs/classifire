# Un detector de nubes estricto para la guarda de las orillas (R31)

R31. Mañana del 15 oct 2026, con Claude, en una sesión interactiva. [Prototipo, pruebas y resultados](../prototipos/r31-nubes-estrictas/).

## En corto

- **`orilla_estricta` resuelve las orillas: quita el contorno falso del agua y aguanta con nubes.** Cumple todo el criterio que se fijó antes de mirar los datos nuevos.
- **Es `orilla_v2` (R29) con una guarda de nubes estricta.** El agua a ≤ 3 km de una nube no cuenta como agua, y una nube es una firma de nube de F1 que no es rojiza (B02 ≥ 0,95 · B04) y ocupa ≥ 10 ha. Así ya no confunde con nubes los pueblos, las canteras ni los suelos claros, que reflejan más en el rojo.
- **Escenas nubladas nuevas** (Sierra Oeste, 20 y 23 ago de 2026, que nadie había usado): 0 de 12 casos pasan del 1 %, y el peor pierde el 0,19 %. Sin la guarda, `orilla_v2` falla en 5 de 12, con hasta el 1,93 %.
- **Conserva lo que limpiaba.** En el control del 16 jul quita del Burguillo exactamente lo mismo que `orilla_v2` en los 6 casos (de 14 a 50 ha), sin tocar El Barraco. En Madrid quita 171 de las 172 ha de sobrante de `orilla_v2`.
- **Lo ya visto sigue bien:** Madrid 0 de 72 casos sobre el 1 % (peor 0,29 %); Madrid con nubes (Vegas de Matute), como mucho el 0,82 % (`orilla_v2`: 4,4–11 %); R16, 0 de 48 (peor 0,01 %).

## 1. La regla y el criterio

Se fijaron el 15 oct a las 07:50, antes de ver las escenas nuevas. Para elegir el detector solo se miró un píxel claro junto al Burguillo (B02 0,31, B04 0,36), que ya había salido en R30.

- **Nube estricta:** firma de nube de F1 (`reglas_v2.nubes`, de agua o de hielo) ∧ B02 ≥ 0,95 · B04 ∧ masa de ≥ 10 ha (8-vecindad).
- **`orilla_estricta`:** `orilla_v2` con el agua a ≤ 3 km de una nube estricta fuera del agua. Los 3 km son los de R30, por la geometría de la sombra.
- **Criterio:** en las escenas nuevas, como mucho el 1 % de pérdida por caso. En lo ya visto: conservar al menos la mitad de lo que quita `orilla_v2` en el control del 16 jul a 20 m, y ningún caso sobre el 1 % en Vegas de Matute, R16 y Madrid.

Sus 9 pruebas (`test_reglas_estrictas.py`) comprueban que sin nubes da exactamente `orilla_v2`, que una nube blanca de 16 ha es nube, y que un suelo rojizo claro y un brillo blanco de 4 ha no lo son.

## 2. Lo medido

| Batería | `orilla_v2` | Guarda de R30 | **`orilla_estricta`** |
|---|---|---|---|
| Escenas nubladas nuevas, 12 casos: casos > 1 % | 5 (peor 1,93 %) | 0 | **0 (peor 0,19 %)** |
| Las mismas: orilla quitada | 52–666 ha | 0–15 ha | 13–75 ha |
| Control del 16 jul, lo quitado (6 casos) | 14–50 ha | 0–14 ha | **14–50 ha, lo mismo que `orilla_v2`** |
| Control del 16 jul, El Barraco perdido | 0 % | 0 % | 0 % |
| Madrid, 72 casos: casos > 1 % y sobrante quitado | 0, 172 ha | 0, 134 ha | 0, 171 ha |
| Madrid con nubes (Vegas de Matute) | 4,4–11 % | ≤ 0,70 % | ≤ 0,82 % |
| R16, 48 casos: casos > 1 % y lo quitado | 0, 258 ha | 0, 14 ha | 0, 36 ha |

- En R16 quita menos que `orilla_v2` porque varias de sus escenas tienen nubes (Aragón y Trancoso, el 4–5 % de la imagen): allí se aparta, como debe.
- **Efecto secundario:** el 23 ago en JPEG a 20 m deja el área 69 ha mayor que la app. Al quitar la orilla cambian la referencia del carbón o el ancla de la cercanía y vuelven trozos que antes salían. De las 83 ha que añade, 74 son quemado de EMS, 8 caen en la franja dudosa del borde y 0,7 son sobrante.

Las tablas salen de `resultados/` (`nuevas.jsonl`, `control.jsonl`, `r16.jsonl` y `madrid-orilla_estricta.json`).

## 3. Límites

- Solo dos escenas nubladas nuevas, del mismo incendio y de agosto. Con otra luz (invierno, más inclinada) la sombra cae más lejos de 3 km.
- Una nube pequeña (< 10 ha) o rojiza por el atardecer no cuenta como nube; su sombra podría pasar por agua.
- Las firmas de nube de F1 son las del detector de humo; con otra ganancia del render cambian los umbrales absolutos (pregunta del render a los mentores).
- El coste no se ha medido aparte: son dos transformadas de distancia más sobre la escena (una de las nubes y otra del agua).
