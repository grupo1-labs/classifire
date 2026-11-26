# R32, reglas: resumen (15 oct, 13:40)

Congeladas a las 13:29: `gsw_quitar` y `osm_quitar` (`CONGELADAS.md`). Las medidas de las baterías que ya existen
han acabado; las tablas completas están en `resultados/tablas.md` (`tabla.py`). No he medido nada en «lagos» ni en
el examen.

## En corto

- **La regla: quitar lo que F1 marca dentro del vaso, lejos del fuego.** «_quitar» quita todo lo marcado dentro de la
  zona (margen 0 m) a más de 500 m del fuego activo. Las zonas se sitúan solo con la georreferencia.
  - En Sierra Oeste (36 casos) quita el doble que la forma «_franja» (los tres pasos de `orilla_estricta` con la zona
    como agua): gsw 332 ha de orilla frente a 173 ha (sola), y 195 ha frente a 88 ha sobre `orilla_estricta` (sumada).
- **`gsw_quitar` pasa la puerta con margen.** Es el vaso de JRC Global Surface Water `max_extent` (1984-2021).
  - 0 casos por encima del 1 % en madrid (96 filas con incendio por modo), r16 (48), nubladas (12) y oficial (76).
  - Peor pérdida 0,32 % sin desplazar y 0,61 % desplazada 40 m (exacta).
- **`osm_quitar` pasa, pero al límite.** 0 de 232 por encima del 1 %; peor desplazada 0,97 % (Toledo oficial-10m,
  N40, exacta). Quita algo más que gsw.
- **Fallan la puerta:**
  - `s2_quitar`: Toledo 1 jul 2019 a 60 m, 1,27 % (1,56 % desplazada);
  - `vaso_quitar` (gsw ∪ osm ∪ mdt): Huelva a 60 m, 1,12 % (1,32 % desplazada); y 7 filas por encima del 1 % con 40 m.
- `mdt_quitar` pasa en madrid (peor desplazada 0,49 %), pero es la que más pierde en sierra (0,83 %). No tiene el
  resto de la puerta.

## Lo que pide la tarea

**Qué quita que `orilla_estricta` no quita** (modo sumada, ha de orilla: lo marcado a más de 100 m de la referencia y
a ≤ 60 m del agua):

| batería | gsw_quitar | osm_quitar | s2_quitar (falla) | vaso_quitar (falla) | gsw_franja |
|---|---|---|---|---|---|
| sierra (diseño, 36) | 194,9 | 228,0 | 225,4 | 233,6 | 88,3 |
| madrid (96 con incendio) | 371,0 | 380,3 | 386,2 | 422,8 | — |
| r16 (48) | 326,2 | 436,3 | 392,1 | 448,9 | — |
| oficial (76) | 370,5 | 401,9 | 398,0 | 428,9 | — |
| nubladas (12) | 70,9 | 79,0 | — | — | — |
| r22, sin incendio (lo que quita, 180) | 4636 (3792 junto al agua) | 1448 (1360) | 2611 | 5559 | — |

En el Burguillo (sierra: el 16 jul de control, el 29 jul, el 2 y el 8 ago), en ha de orilla, sola / sumada:

| candidata | 16 jul | 29 jul | 2 ago | 8 ago |
|---|---|---|---|---|
| gsw_quitar | 114,7 / 53,8 | 44,6 / 30,0 | 2,5 / 2,5 | 105,8 / 47,9 |
| osm_quitar | 116,2 / 55,2 | 51,0 / 36,0 | 8,5 / 8,4 | 117,9 / 57,8 |
| gsw_franja | 61,5 / 22,7 | 21,4 / 13,4 | 3,6 / 3,6 | 55,8 / 19,4 |

**Con render supuesto** (modo sola: ahí `orilla_estricta` no actúa). Solo madrid tiene casos así: gsw quita 90,8 ha
de orilla y osm 105,2 ha, sin pasar del 1 %.

**Formato oficial sin escala** (oficial-10m @sin, 19 casos con incendio, radios a 60 m/px supuestos):

| candidata | casos por encima del 1 % | peor pérdida | orilla quitada (sola) |
|---|---|---|---|
| gsw | 0 | 0,22 % | 78,3 ha |
| osm | 0 | 0,19 % | 79,3 ha |
| s2 | 0 | 0,16 % | 78,9 ha |
| vaso | 0 | 0,41 % | 83,3 ha |

**Con 40 m de desplazamiento** (peor de N, S, E y O; 232 filas por candidata y modo):

| candidata | filas por encima del 1 % | peor |
|---|---|---|
| gsw | 0 | 0,61 % |
| osm | 0 | 0,97 % |
| mdt (solo madrid) | 0 | 0,49 % |
| s2 | 2 | 1,56 % |
| vaso | 7 | 1,32 % |

- «Orilla» favorece a las zonas hechas con GSW (circularidad, `../arnes/USO.md`). Con solo la SCL, en sierra
  (sola): gsw 272,5 ha, osm 280,4, s2 285,5, vaso 285,5. Las «_quitar» quitan casi lo mismo; las separa la puerta.
- «Atenuar» (pasar al nivel bajo en vez de quitar) se mide igual: s2 y vaso perderían del quemado seguro lo mismo
  (hasta 1,56 % y 1,32 %), con esos píxeles como posibles.

**Cómo se midió el desplazamiento.** `medir.py --desplazar-peor 2` calcula en los 8 desplazamientos una cota directa
de la pérdida y pasa la cadena solo por los 2 de cota más alta. Contra el arnés exacto (los 8 con la cadena), en los
casos más cercanos al 1 % de cada candidata (Toledo, Huelva de oficial y de r16):
- coinciden 62 de 64 filas (`humo.py`, `resultados/validacion-cota*.jsonl`);
- las 2 que no son gsw en Toledo png-lineal a 20 m: 0,593 % exacta frente a 0,467 % rápida;
- las peores de la tabla de arriba (0,61 % de gsw y 0,97 % de osm) son exactas.

## Coste (portátil)

Con `ganchos_quitar_rapido`, que da la misma máscara que los ganchos del arnés (12 pruebas). Los ganchos del arnés
calculan dos distancias en toda la rejilla y costaban 4,3–6,2 s a 9930×6141.

| | 3864×2564 | 9930×6141 |
|---|---|---|
| gsw_quitar, caso de La Mierla ampliado (`arnes.py tiempo`) | 0,18 s | 1,08 s |
| osm_quitar, ídem | 0,09 s | 0,51 s |
| gsw, Ávila-Madrid entera: leer + ganchos (`coste.py`) | 0,15 + 0,07 s | 0,85 + 0,43 s |
| osm, ídem | 0,36 + 0,07 s | 0,40 + 0,44 s |
| F1 sin ganchos (la cadena), como referencia | 0,6–0,8 s | 3,2–5,5 s |

- Funciona sin conexión una vez bajada la zona.
- Lo que ocupa guardado para Ávila-Madrid entera: gsw_max_extent.tif 44 KB y osm.geojson 3,3 MB (s2 1,2 MB, mdt
  176 KB).
- Las zonas calculadas (s2, mdt) se leen con el máximo por bloques y se hinchan a píxel grueso: s2 mide 3706 ha a 10 m
  y 4398 ha a 25,7 m. Encaja con que s2 falle a 60 m. gsw y osm no se hinchan: usan el vecino más próximo y el centro
  del píxel.

## Límites

- Las dos congeladas necesitan la georreferencia: hoy solo la hay en la biblioteca de referencia (Sierra Oeste y Tres
  Cantos), o en los casos con coordenadas.
- Radios en la escala de la app: sin escala, los 500 m de la guarda del fuego son 83 m reales a 10 m/px.
- La carpeta de fuentes que más cubre puede no cubrir toda la rejilla; fuera de ella, la zona queda vacía. Pasa en
  Varnavas (70 %), en Huelva (98,6 %) y en algunos casos más: la regla quita menos ahí.
