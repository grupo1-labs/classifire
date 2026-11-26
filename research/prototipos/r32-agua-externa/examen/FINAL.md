# R32 + R33, examen final en las imágenes oficiales

15 oct, 15:20. Mide las **9 candidatas congeladas** de R32 y R33 en los tres pares de `data/reto/`:

- R32 (congeladas a las 13:29): `gsw_quitar` y `osm_quitar`.
- R33 reglas de SAM 2 (14:12): `sam2-agua-oscura` (la recomendada), `sam2-agua-oscura-quitar60` y `sam2-agua` (control).
- R33 clasificador (14:13 y 14:24): `clasif_vaso` y `clasif_vaso_estricto` (v1), `clasif_trozo` y `clasif_trozo_estricto` (v2, la recomendada).

Cada una va **sola** sobre F1 y **sumada** a `orilla_estricta` (OE), sin escala (la app supone 60 m/px) y con la escala del registro. Son 3 pares × 2 escalas × 2 modos = 12 casos por candidata y 108 en total. Solo mide: no se ajustó nada.

- La referencia y las cifras son las del examen temprano ([`TEMPRANO.md`](TEMPRANO.md)) y las del avance de R32 ([`avance-r32/EXAMEN.md`](avance-r32/EXAMEN.md)).
- R32 rasteriza su zona con la georreferencia **del registro**, no con la verdadera. El registro funcionó en los tres pares, así que R32 se aplica en los tres.
- Las filas están en `final-<par>-<esc>.jsonl`. Las tablas salen de `final.py tabla` y el método está en [`README.md`](README.md).

**Huellas.** Los 17 archivos congelados (código, pesos de SAM 2 y modelo del clasificador) tienen el sha256 de sus `CONGELADAS.md` / `CONGELADO.md` en el minipc (`final-huellas-minipc.json`). En el portátil, los 16 que corren ahí también. La excepción es `data/external/r33-vision/pesos/sam2.1-hiera-tiny/model.safetensors` del portátil, que es un archivo truncado de la primera ejecución (1,36 MB). No lo usa nadie: los pesos buenos del portátil están en `pesos-portatil/`, con el sha256 congelado.

## En corto

1. **Las 9 pasan la puerta del 1 % en los 108 casos.** La peor pérdida es la de `clasif_vaso`: 0,27 % en La Mierla, con escala y sola. Las recomendadas pierden como mucho:
   - `gsw_quitar`: 0,021 %;
   - `osm_quitar`: 0,028 %;
   - `sam2-agua-oscura`: 0,012 %;
   - `clasif_trozo_estricto`: 0,019 %.

   Las dos de R32 pasan también con la zona desplazada 20 y 40 m. La peor desplazada es `osm_quitar` en Ávila-Madrid con escala, desplazada 40 m al norte: 0,109 % (`avance-r32/<par>/desplazado.json`). `verificacion-avance` lo confirmó por su lado con 20 desplazamientos: 0,109 % para `osm_quitar` y 0,043 % para `gsw_quitar` (La Mierla con escala, 40 m al este).
2. **Lo que más quita es R32.** Hablamos de la orilla lejos de EMS, es decir, lo marcado a ≤ 60 m del agua conocida y a más de 100 m de EMS. Tras F1 + OE quedan en Ávila-Madrid 26,1 ha sin escala y 26,2 ha con escala. Sumadas a OE, lo que queda es:

   | Candidata | Sin escala | Con escala |
   |---|---|---|
   | `osm_quitar` | 2,9 ha | 5,2 ha |
   | `gsw_quitar` | 3,5 ha | 6,7 ha |
   | `sam2-agua-oscura` | 13,1 ha | 12,1 ha |
   | `clasif_trozo_estricto` | 14,4 ha | 18,0 ha |

   Lo marcado sobre el agua conocida (del día más el vaso) baja de 60,4 / 81,7 ha a 3,0 / 7,0 ha con osm, 8,0 / 13,8 ha con gsw, 41,1 / 45,2 ha con SAM 2 y 35,4 / 50,3 ha con el clasificador.
3. **SAM 2 solo actúa en Ávila-Madrid.** En La Mierla y en Niebla quita 0 ha porque no ve los embalses que importan:
   - en Alcorlo (449 ha de agua) y en Beleña (197 ha), su agua ocupa 0 ha;
   - la causa medida son las semillas, que piden NDWI(B03, B8A) > 0,2 y B12 < 0,05. En el JPEG oficial, el NDWI mediano es de −0,006 en Alcorlo y de 0,118 en Beleña;
   - en Ávila-Madrid ve el Burguillo (627 de 780 ha) y Valmayor (615 de 661 ha), pero no Picadas ni La Aceña, y de San Juan solo 53 de 568 ha.
4. **El clasificador v1 quita lejos del agua.** `clasif_vaso`, sola, quita 43,6 / 51,4 ha a más de 60 m del agua conocida en La Mierla, y 8,9 / 11,5 ha en Ávila-Madrid. No es pérdida, porque cae fuera de EMS, pero no es orilla. La v2 estricta quita como mucho 1,1 ha lejos del agua.
5. **Coste en el portátil, con Ávila-Madrid a 9930 × 6141 y sin escala.** El análisis entero de la app por la CLI tarda 12,25–12,83 s (3 pasadas, con el código de este portátil). Lo que añade cada candidata:
   - R32: +0,9 a +1,0 s;
   - SAM 2: ≈ +17 a +20 s, que salen de 9,8–12,8 s de inferencia, 3,1–4,7 s de cargar el modelo y 4,1–4,6 s de los pasos de la regla;
   - el clasificador: +20,0–20,2 s.

   **Solo R32 cabe en el presupuesto.** OE de R31 añade 9,2 s; su versión rápida de R34, 0,6 s.
6. **Con una imagen nueva sin registro**, R32 no actúa, porque necesita situar la imagen en el mapa. Hoy eso solo funciona dentro de la biblioteca de referencia (Sierra Oeste y Tres Cantos): de los oficiales, solo Ávila-Madrid. Las de R33 no usan coordenadas:
   - **SAM 2** no ha servido aquí: quita 0 ha en 2 de los 3 pares;
   - **`clasif_trozo_estricto`** es la única que actúa en los tres y pasa. Quita poco (orilla lejos de EMS: 11,7 / 8,2 ha en Ávila-Madrid, 3,6 / 2,7 ha en La Mierla y 0 / 0,2 ha en Niebla), cuesta +20 s y mete scikit-learn, un cambio de stack.

## Tabla final (sumadas a OE, como irían en el producto)

Cada celda da «sin escala / con la escala del registro», en ha.

- «Agua u orilla quitada»: lo que quita la candidata frente a F1 + OE sobre el agua conocida (WorldCover 80 ∪ GSW > 0) o a ≤ 60 m de ella.
- «Orilla lejos de EMS»: lo anterior, pero a más de 100 m de EMS. Es el beneficio que mide el criterio de R32.
- «Queda»: lo que sigue marcado tras F1 + OE + la candidata. Es lo que se ve como agua marcada.
- «Puerta»: la peor pérdida de los 4 casos (sola y sumada, sin escala y con escala), sobre el quemado que la base acierta.

| Par | Candidata | ¿Sin registro? | Puerta: peor pérdida de las 4 | Agua u orilla quitada (ha) | Orilla lejos de EMS quitada (ha) | Queda sobre el agua: del día + vaso (ha) | Queda orilla lejos de EMS (ha) |
|---|---|---|---|---|---|---|---|
| madrid-avila | F1 (base) | | | | | 69,6 / 114,5 | 31,5 / 38,3 |
| madrid-avila | F1 + OE (base) | | | | | 60,4 / 81,7 | 26,1 / 26,2 |
| madrid-avila | gsw_quitar | no | pasa: 0,021 % (sola, reg) | 56,0 / 86,4 | 22,6 / 19,5 | 8,0 / 13,8 | 3,5 / 6,7 |
| madrid-avila | osm_quitar | no | pasa: 0,028 % (sola, reg) | 70,5 / 110,3 | 23,1 / 21,0 | 3,0 / 7,0 | 2,9 / 5,2 |
| madrid-avila | sam2-agua-oscura | sí | pasa: 0,012 % (sola, reg) | 20,1 / 49,1 | 13,1 / 14,1 | 41,1 / 45,2 | 13,1 / 12,1 |
| madrid-avila | sam2-agua-oscura-quitar60 | sí | pasa: 0,014 % (sola, reg) | 20,1 / 51,2 | 13,1 / 14,1 | 41,1 / 45,5 | 13,1 / 12,0 |
| madrid-avila | sam2-agua | sí | pasa: 0,026 % (sola, reg) | 6,1 / 34,7 | 2,6 / 6,2 | 56,5 / 60,8 | 23,9 / 20,5 |
| madrid-avila | clasif_vaso | sí | pasa: 0,058 % (sola, reg) | 60,1 / 85,5 | 16,5 / 12,7 | 19,9 / 30,6 | 9,6 / 13,4 |
| madrid-avila | clasif_vaso_estricto | sí | pasa: 0,026 % (sola, reg) | 44,3 / 62,9 | 15,1 / 9,4 | 25,4 / 40,6 | 10,9 / 16,7 |
| madrid-avila | clasif_trozo | sí | pasa: 0,024 % (sola, reg) | 31,6 / 49,7 | 14,9 / 10,9 | 30,3 / 45,4 | 11,2 / 15,2 |
| madrid-avila | clasif_trozo_estricto | sí | pasa: 0,019 % (sola, reg) | 25,8 / 43,5 | 11,7 / 8,2 | 35,4 / 50,3 | 14,4 / 18,0 |
| la-mierla-guadalajara | F1 (base) | | | | | 28,4 / 40,9 | 8,8 / 11,7 |
| la-mierla-guadalajara | F1 + OE (base) | | | | | 15,5 / 13,6 | 5,2 / 3,4 |
| la-mierla-guadalajara | gsw_quitar | no | pasa: 0,017 % (sola, reg) | 12,2 / 9,7 | 3,6 / 2,4 | 4,9 / 5,1 | 1,6 / 1,0 |
| la-mierla-guadalajara | osm_quitar | no | pasa: 0,019 % (sola, reg) | 14,5 / 13,4 | 2,6 / 1,9 | 5,7 / 4,7 | 2,6 / 1,4 |
| la-mierla-guadalajara | sam2-agua-oscura | sí | pasa: 0 % | 0 / 0 | 0 / 0 | 15,5 / 13,6 | 5,2 / 3,4 |
| la-mierla-guadalajara | sam2-agua-oscura-quitar60 | sí | pasa: 0 % | 0 / 0 | 0 / 0 | 15,5 / 13,6 | 5,2 / 3,4 |
| la-mierla-guadalajara | sam2-agua | sí | pasa: 0 % | 0 / 0 | 0 / 0 | 15,5 / 13,6 | 5,2 / 3,4 |
| la-mierla-guadalajara | clasif_vaso | sí | pasa: **0,270 %** (sola, reg) | 18,7 / 16,7 | 4,9 / 3,1 | 6,7 / 6,3 | 0,3 / 0,3 |
| la-mierla-guadalajara | clasif_vaso_estricto | sí | pasa: 0,045 % (sola, reg) | 9,0 / 7,0 | 3,5 / 2,7 | 9,9 / 8,8 | 1,6 / 0,7 |
| la-mierla-guadalajara | clasif_trozo | sí | pasa: 0,105 % (sola, reg) | 11,0 / 8,7 | 5,1 / 3,1 | 9,0 / 8,1 | 0,1 / 0,3 |
| la-mierla-guadalajara | clasif_trozo_estricto | sí | pasa: 0,009 % (sola, reg) | 6,4 / 5,8 | 3,6 / 2,7 | 11,0 / 9,5 | 1,6 / 0,7 |
| niebla-huelva | F1 (base) | | | | | 1,6 / 3,3 | 1,4 / 2,1 |
| niebla-huelva | F1 + OE (base) | | | | | 1,6 / 3,2 | 1,3 / 1,9 |
| niebla-huelva | gsw_quitar | no | pasa: 0,005 % (sola, sin) | 0,8 / 0,9 | 0,5 / 0,7 | 0,8 / 2,3 | 0,8 / 1,2 |
| niebla-huelva | osm_quitar | no | pasa: 0,014 % (sola, sin) | 0,9 / 0,9 | 0,8 / 0,8 | 0,8 / 2,4 | 0,6 / 1,1 |
| niebla-huelva | sam2-agua-oscura | sí | pasa: 0 % | 0 / 0 | 0 / 0 | 1,6 / 3,2 | 1,3 / 1,9 |
| niebla-huelva | sam2-agua-oscura-quitar60 | sí | pasa: 0 % | 0 / 0 | 0 / 0 | 1,6 / 3,2 | 1,3 / 1,9 |
| niebla-huelva | sam2-agua | sí | pasa: 0 % | 0 / 0 | 0 / 0 | 1,6 / 3,2 | 1,3 / 1,9 |
| niebla-huelva | clasif_vaso | sí | pasa: 0,233 % (sola, sin) | 1,0 / 1,2 | 0,1 / 0,4 | 1,4 / 2,8 | 1,2 / 1,5 |
| niebla-huelva | clasif_vaso_estricto | sí | pasa: 0,012 % (sola, sin) | 0,1 / 0,3 | 0,1 / 0,3 | 1,5 / 2,9 | 1,3 / 1,6 |
| niebla-huelva | clasif_trozo | sí | pasa: 0,045 % (sola, reg) | 0,1 / 0,4 | 0,1 / 0,4 | 1,5 / 2,8 | 1,2 / 1,5 |
| niebla-huelva | clasif_trozo_estricto | sí | pasa: 0 % | 0 / 0,2 | 0 / 0,2 | 1,5 / 3,0 | 1,3 / 1,7 |

«¿Sin registro?» dice si la candidata actúa con una imagen que no se puede situar en el mapa. R32 («no») solo actúa si el registro sitúa la imagen. En el producto de hoy, eso es dentro de la biblioteca de referencia.

### Qué funcionaría con una imagen nueva sin registro

| Candidata | Sin registro | En los oficiales | Coste en el portátil (9930 × 6141) | Lo que haría falta en la final |
|---|---|---|---|---|
| `gsw_quitar`, `osm_quitar` | **no actúan** | actúan en los 3 (con el registro de examen); las que más quitan | +0,9–1,0 s | el registro (hoy, solo Sierra Oeste y Tres Cantos) y las fuentes de esa zona bajadas antes |
| `sam2-agua-oscura` (y sus dos variantes) | actúan | solo en Ávila-Madrid; 0 ha en La Mierla y Niebla | ≈ +17–20 s | torch y transformers (cambio de stack), 156 MB de pesos |
| `clasif_trozo_estricto` | actúa | en los 3, poco: 6,4 / 5,8 ha de agua u orilla en La Mierla y 25,8 / 43,5 ha en Ávila-Madrid | +20,0 s | scikit-learn (cambio de stack), 587 KB de modelo |
| `clasif_vaso` y `clasif_trozo` (umbral 0,97) | actúan | pasan, pero quitan lejos del agua (La Mierla, v1: 43,6 / 51,4 ha) | +20 s (el mismo cálculo) | lo mismo |

## Solas sobre F1 (sin OE)

Cada celda da «sin escala / con escala». «Sobra quitada» es lo que quitan a más de 100 m de EMS: falsos positivos fuera. «Quitada lejos del agua» es lo que quitan a más de 60 m del agua conocida. «Añadida» es lo que la cadena marca de más al quitar píxeles: cambian los trozos y lo que pasa sus filtros (avance-r32, punto 7).

| Par | Candidata | Pérdida (%) | Quita (ha) | Sobra quitada (ha) | Orilla lejos de EMS quitada (ha) | Quitada lejos del agua (ha) | Añadida (ha) |
|---|---|---|---|---|---|---|---|
| madrid-avila | gsw_quitar | 0,002 / 0,021 | 64,7 / 123,7 | 27,9 / 32,8 | 27,9 / 31,4 | 0,0 / 1,6 | 6,1 / 0,1 |
| madrid-avila | osm_quitar | 0,003 / 0,028 | 81,4 / 153,2 | 28,6 / 33,4 | 28,6 / 33,1 | 1,4 / 2,8 | 1,6 / 2,2 |
| madrid-avila | sam2-agua-oscura | 0,000 / 0,012 | 18,0 / 68,2 | 10,2 / 15,8 | 10,2 / 15,8 | 0,0 / 0,2 | 0,1 / 0,0 |
| madrid-avila | sam2-agua-oscura-quitar60 | 0,000 / 0,014 | 18,0 / 69,7 | 10,2 / 15,9 | 10,2 / 15,9 | 0,0 / 0,2 | 0,1 / 0,0 |
| madrid-avila | sam2-agua | 0,001 / 0,026 | 8,3 / 59,9 | 3,7 / 7,4 | 3,7 / 7,4 | 0,8 / 8,5 | 0,9 / 0,9 |
| madrid-avila | clasif_vaso | 0,037 / 0,058 | 76,0 / 133,1 | 23,8 / 29,4 | 20,3 / 24,9 | 8,9 / 11,5 | 0 / 0 |
| madrid-avila | clasif_vaso_estricto | 0,011 / 0,026 | 51,5 / 98,1 | 18,1 / 21,0 | 18,0 / 20,8 | 1,4 / 2,0 | 0 / 0 |
| madrid-avila | clasif_trozo | 0,004 / 0,024 | 41,1 / 88,6 | 20,8 / 24,1 | 20,3 / 23,1 | 1,8 / 3,4 | 0 / 0 |
| madrid-avila | clasif_trozo_estricto | 0,001 / 0,019 | 32,4 / 78,1 | 15,9 / 20,4 | 15,9 / 20,4 | 0,2 / 1,1 | 0 / 0 |
| la-mierla-guadalajara | gsw_quitar | 0,013 / 0,017 | 22,8 / 37,0 | 6,2 / 8,3 | 6,2 / 8,3 | 0 / 0 | 0 / 0 |
| la-mierla-guadalajara | osm_quitar | 0,011 / 0,019 | 27,8 / 44,2 | 4,4 / 6,8 | 4,4 / 6,8 | 0 / 0,5 | 0 / 0 |
| la-mierla-guadalajara | sam2 (las tres) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| la-mierla-guadalajara | clasif_vaso | 0,253 / 0,270 | 73,4 / 91,4 | 8,6 / 10,9 | 8,3 / 10,6 | **43,6 / 51,4** | 0 / 0 |
| la-mierla-guadalajara | clasif_vaso_estricto | 0,044 / 0,045 | 22,7 / 30,3 | 6,3 / 8,4 | 6,3 / 8,4 | 7,5 / 9,6 | 0 / 0 |
| la-mierla-guadalajara | clasif_trozo | 0,092 / 0,105 | 35,1 / 49,4 | 8,7 / 11,6 | 8,5 / 11,4 | 16,1 / 19,7 | 0 / 0 |
| la-mierla-guadalajara | clasif_trozo_estricto | 0,005 / 0,009 | 13,2 / 21,2 | 6,1 / 8,0 | 6,1 / 8,0 | 0 / 0,8 | 0 / 0 |
| niebla-huelva | gsw_quitar | 0,005 / 0,004 | 0,9 / 1,1 | 0,5 / 0,8 | 0,5 / 0,8 | 0,1 / 0,1 | 0 / 0 |
| niebla-huelva | osm_quitar | 0,014 / 0,002 | 1,4 / 0,9 | 0,8 / 0,8 | 0,8 / 0,8 | 0,3 / 0 | 0 / 0 |
| niebla-huelva | sam2 (las tres) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| niebla-huelva | clasif_vaso | 0,233 / 0,194 | 5,8 / 6,1 | 0,2 / 0,6 | 0,2 / 0,6 | 4,7 / 4,7 | 0 / 0 |
| niebla-huelva | clasif_vaso_estricto | 0,012 / 0,011 | 0,4 / 0,7 | 0,1 / 0,4 | 0,1 / 0,4 | 0,3 / 0,2 | 0 / 0 |
| niebla-huelva | clasif_trozo | 0,020 / 0,045 | 0,6 / 1,7 | 0,2 / 0,6 | 0,2 / 0,6 | 0,4 / 1,0 | 0 / 0 |
| niebla-huelva | clasif_trozo_estricto | 0 / 0 | 0 / 0,3 | 0 / 0,3 | 0 / 0,3 | 0 / 0 | 0 / 0 |

Las filas de R32 son las de `avance-r32`: se compararon 120 cifras y todas son iguales. `verificacion-avance`, con código propio, da lo mismo en pérdida y en lo que quitan.

## Por embalse: lo que queda visible

F1 a ≤ 60 m de cada masa de agua conocida, en ha. Entre paréntesis, lo que está además a más de 100 m de EMS. Las candidatas van sumadas a OE. El resto de las masas está en `<par>/final-masas@<esc>.json`. Los nombres son los polígonos de OSM de `avance-r32`.

| Par | Embalse | Escala | F1 | F1 + OE | + gsw | + osm | + sam2-agua-oscura | + clasif_trozo_estricto |
|---|---|---|---|---|---|---|---|---|
| Ávila-Madrid | El Burguillo | sin | 109,0 (12,1) | 105,6 (11,4) | 63,3 (0,1) | 52,3 (0,0) | 90,5 (3,0) | 89,9 (8,1) |
| Ávila-Madrid | El Burguillo | reg | 179,7 (15,9) | 154,1 (14,1) | 74,7 (0,2) | 55,4 (0,0) | 106,0 (0,1) | 114,8 (9,6) |
| Ávila-Madrid | San Juan | reg | 22,7 (1,6) | 20,4 (1,0) | 19,8 (0,9) | 19,5 (0,8) | 20,1 (1,0) | 19,6 (0,8) |
| Ávila-Madrid | La Aceña (Peguerinos) | sin | 8,4 (8,4) | 5,8 (5,8) | 0 | 0 | 5,8 (5,8) | 2,7 (2,7) |
| Ávila-Madrid | Valmayor | sin | 6,5 (6,5) | 4,6 (4,6) | 0 | 0 | 0 | 0 |
| Ávila-Madrid | Castro de las Cogotas (Adaja) | reg | 11,2 (11,2) | 2,2 (2,2) | 0,1 (0,1) | 0 | 2,2 (2,2) | 0,2 (0,2) |
| Ávila-Madrid | Ciudad Ducal | reg | 1,5 (1,5) | 1,5 (1,5) | 0,1 (0,1) | 0 | 1,5 (1,5) | 1,5 (1,5) |
| La Mierla | Alcorlo | sin | 75,2 (8,7) | 55,2 (5,1) | 43,5 (1,6) | 41,7 (2,6) | 55,2 (5,1) | 48,9 (1,6) |
| La Mierla | Alcorlo | reg | 94,2 (11,6) | 49,6 (3,3) | 40,6 (1,0) | 39,4 (1,4) | 49,6 (3,3) | 43,8 (0,7) |
| La Mierla | Beleña | reg | 5,9 (0,1) | 5,1 (0,1) | 5,1 (0,0) | 5,1 (0,0) | 5,1 (0,1) | 5,1 (0,0) |
| Niebla | balsa junto al incendio (37,499 N, −6,685) | reg | 5,5 (0,0) | 5,5 (0,0) | 5,3 (0,0) | 5,5 (0,0) | 5,5 (0,0) | 5,5 (0,0) |

- **Lo que se seguiría viendo** con F1 + OE + la mejor:
  - **Ávila-Madrid.** La orilla del Burguillo pegada al área quemada: 52–75 ha a ≤ 60 m, casi todo a ≤ 100 m de EMS. Es la ladera quemada que llega al agua, y desde la imagen no se distingue de la orilla falsa. Sobre el agua quedan 3,0 / 7,0 ha (osm) y 8,0 / 13,8 ha (gsw).
  - **Con SAM 2 o con el clasificador** quedan además manchas lejos de EMS: sobre La Aceña sin escala (5,8 ha con SAM 2 y 2,7 ha con el clasificador), junto al Adaja con escala (2,2 ha con SAM 2; a 27 km de EMS) y en Ciudad Ducal (1,5 ha con los dos). gsw y osm las dejan en 0–0,1 ha.
  - **La Mierla.** La orilla oeste de Alcorlo: con gsw u osm, 39–44 ha a ≤ 60 m, de ellas 1,0–2,6 ha lejos de EMS. Con el clasificador, 44–49 ha (0,7–1,6 ha lejos de EMS). SAM 2 deja lo mismo que F1 + OE: 50–55 ha (3,3–5,1 ha).
  - **Niebla.** Las parcelas oscuras de regadío junto a las balsas: ninguna candidata las quita, porque no son agua.
- Los **recortes** (`<par>/final-recorte-*.png`, ≤ 124 KB) tienen cinco paneles: F1 | F1 + OE | + sam2-agua-oscura | + clasif_trozo_estricto | + gsw_quitar. En rojo, lo que queda; en amarillo, lo que quita ese panel frente al anterior de referencia; con borde azul, el agua conocida; con borde blanco, EMS. Los sitios son los de `avance-r32`:
  - Ávila-Madrid: `burguillo-masa479@{sin,reg}`, `masa177@sin` (La Aceña: el clasificador y gsw la limpian, SAM 2 no), `masa264@sin` (Valmayor), `masa86@reg` (Adaja), `masa125`, `masa288` y `masa346`;
  - La Mierla: `masa33@reg` (Alcorlo), `masa57` y `masa60`;
  - Niebla: `balsas@{sin,reg}` y las masas 157, 176 y 187.

## SAM 2 en los oficiales

`<par>/final-diagnostico-sam2.json`, con la máscara de cada par. La inferencia es la de la regla congelada: lado ≤ 1288, factor 8 en Ávila-Madrid y 2 en los otros. El portátil (coste-portatil de R33) y el minipc dan la misma máscara en Ávila-Madrid: 197.555 px.

| Par | Agua de SAM 2 (ha) | En el agua conocida | Embalses que ve (ha de SAM 2 / ha de agua conocida) | Embalses que no ve: NDWI(B03, B8A) y B12 medianos |
|---|---|---|---|---|
| Ávila-Madrid | 3011 (6 masas) | 2748 | Burguillo 627 / 780, Valmayor 615 / 661, San Juan 53 / 568, Charco del Cura 8 / 30 | Picadas (0,091; 0,061), La Aceña (0,496; 0,044; tiene 54 ha de semilla a resolución completa, pero se pierde al reducir ×8, sin comprobar) |
| La Mierla | 478 (3 masas) | 461 | ninguno de los que tocan el incendio | Alcorlo (−0,006; 0,038), Beleña (0,118; 0,030) |
| Niebla | 98 (1 masa) | 94 | ninguna de las balsas junto al incendio | las balsas (NDWI < 0; B12 0,08–0,33) |

- Las semillas piden NDWI > 0,2 y B12 < 0,05. Con el render del JPEG oficial, el agua turbia o verde de Alcorlo, Beleña y Picadas no las cumple, y SAM 2 no la segmenta.
- En Ávila-Madrid, el agua de SAM 2 cubre 66 / 86 ha de F1, de las que 25,5 / 27,4 ha son quemado de EMS: es lo que el filtro «oscura» (B12 < 0,05) quita de la zona.
- De la orilla de F1 lejos de EMS, la zona oscura deja dentro 0,5 / 1,6 ha, que la regla no toca porque solo limpia la franja de fuera. En su franja hay 5,0 / 13,6 ha y más lejos 26,0 / 23,2 ha.

## Coste

**Portátil, Ávila-Madrid (9930 × 6141), sin escala.** Una pasada por candidata, con el candado de los procesos pesados y una carga de 2,3–3,1 por otras sesiones (`final-tiempos-debian.json`).

| Qué | Tiempo | De dónde |
|---|---|---|
| El análisis entero de la app (`wildfire analyze`, sin externos), código de este portátil (5960ee2) | **12,25 / 12,58 / 12,83 s** | `data/external/r32-agua/examen/final/logs/cli-portatil.log` |
| La cadena de F1 (dentro de lo anterior) | 1,89 s | `final-tiempos-debian.json` |
| + OE de R31 | +9,2 s (11,09 s en total) | ídem; la rápida de R34 añade 0,6 s |
| + `gsw_quitar` | +1,0 s (0,57 s de leer la zona y 0,47 s de aplicarla) | `avance-r32/tiempos.json`; `verificacion-avance`: 0,55 + 0,45 s |
| + `osm_quitar` | +0,9 s (0,33 + 0,59 s) | ídem; 0,35 + 0,37 s |
| + `sam2-agua-oscura` | ≈ +17–20 s, que son 4,6 s de los pasos, 9,8–11,0 s de inferencia con 4 hilos (12,0–12,8 s con 8) y 3,1–4,7 s de cargar torch y los pesos | pasos: `final-tiempos-debian.json`; inferencia y carga: `r33-vision-agua/coste-portatil/tiempos.jsonl` (pico de 3,3 GB) |
| + `sam2-agua-oscura-quitar60` / `sam2-agua` | 4,1 / 4,4 s de pasos, más la misma inferencia | ídem |
| + `clasif_vaso_estricto` / `clasif_trozo_estricto` | +20,2 / +20,0 s | `final-tiempos-debian.json` |
| + `clasif_vaso` / `clasif_trozo` | sin medir en el portátil; es el mismo cálculo (en el minipc, 18,0 y 18,3 s frente a 17,3 y 18,6 s) | `final-*.jsonl` |

- `origin/main` trae cambios de rendimiento y una prueba de aceptación de Ávila-Madrid en menos de 10 s por la CLI. No se midieron aquí: este examen no hace pull.
- En el minipc, sin carga, las cifras son parecidas. F1 tarda 1,5–2,0 s; gsw y osm, 0,3–0,4 + 2,3–2,8 s; los pasos de SAM 2, 5,6–6,2 s; el clasificador, 17–20 s. Están en `final-*.jsonl`, campo `segundos`, del segundo pase de Ávila-Madrid. Los tiempos del primer pase (14:51) se midieron con 3 procesos a la vez y están en `data/external/r32-agua/examen/final/logs/primera-*.jsonl`.

## Decidido (dime si lo cambio)

- **R32 se midió otra vez en `final.py`** con su código congelado y las fuentes de `avance-r32`, que cubren la huella entera del registro. Da las mismas cifras que el avance y que `verificacion-avance`. Los desplazamientos no se repitieron: se toman de `avance-r32` (8 por regla) y de la verificación (20). Las de R33 no están georreferenciadas, así que no les toca desplazamiento.
- **La puerta** se mide frente a la base de cada modo (F1 en «sola» y F1 + OE en «sumada»), sobre el quemado de EMS que esa base acierta, como en el arnés y en el avance.
- **SAM 2 lee el par por los nombres `true_color.jpg` y `swir.jpg`** (`inferir._par`). Por eso `final.py` hace una carpeta de enlaces a `data/reto/<par>`. Su caché va a `data/external/r32-agua/examen/final/mascaras-sam2/`: en el proceso se cambia la variable `MASCARAS` del módulo, sin tocar el archivo. Los hilos de torch son los de la regla (3).
- **`candidatas_v2.py` hace `import candidatas as v1`**, y ese nombre ya era el de R32 en el proceso. `final.py` pone el v1 del clasificador en `sys.modules["candidatas"]` mientras carga la v2. No se toca ningún archivo congelado.
- **El coste de las reglas de SAM 2 en el portátil** se midió con la máscara que guardó el minipc, porque el entorno de la app del portátil no tiene torch. La inferencia y la carga son las de `coste-portatil` de R33, que da la misma máscara.
- **Una pasada por candidata en el portátil**, porque el candado estaba muy disputado (había 5 en cola). Los +20 s del clasificador y los +4,6 s de los pasos de SAM 2 llevan el ruido de una sola medida.
- **El análisis entero se midió con el código del portátil** (5960ee2), no con `origin/main`.
- **Los recortes muestran las candidatas sumadas a OE**, que es como irían en el producto.

## Lo que falló o queda abierto

- **El primer pase de Ávila-Madrid (14:51) se cayó al final**, porque `avance-r32/madrid-avila/medidas.json` no estaba en el minipc. Las filas ya estaban escritas, pero faltaban las máscaras. `final.py` guarda ahora las máscaras antes de ese paso. El segundo pase da exactamente las mismas cifras, salvo los tiempos (comprobado fila a fila).
- **El modelo truncado del portátil**: `data/external/r33-vision/pesos/sam2.1-hiera-tiny/model.safetensors` (1,36 MB, sha256 9fd4fc8f…) no es el congelado. No es mío y no lo he tocado.
- **Sin medir:**
  - las costuras del mosaico de Ávila-Madrid;
  - la imagen «Wildfires» de Niebla y La Mierla (no se usa);
  - SAM 2 y el clasificador con escalas distintas de las dos del examen;
  - el clasificador de umbral 0,97 en el portátil.
- **Nuevo, sin prueba:** que SAM 2 vea el agua del JPEG oficial necesitaría otras semillas, por ejemplo B12 < 0,05 sin el NDWI, o semillas a más resolución. Eso cambia la regla congelada, y habría que volver a pasar la puerta entera.
