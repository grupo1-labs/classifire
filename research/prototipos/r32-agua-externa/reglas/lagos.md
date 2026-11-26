# R32: las dos congeladas en la batería de embalses («lagos»)

Medido el 15 oct de 13:44 a 13:48, en el minipc, con el arnés exacto: `arnes.py medir lagos`, los 8 desplazamientos
con la cadena. Las reglas no se tocaron. Las tablas completas, caso a caso, están en `resultados/lagos-tablas.md`.

## En corto

- **Las huellas cuadran** (comprobado a las 13:40, en las dos máquinas):
  - el sha256 de `candidatas.py` es 1c7c5496…, el de `CONGELADAS.md`, y también cuadran el arnés y los dos módulos de
    fuentes;
  - `bateria.json` se congeló a las 13:15 (sha256 17f34fe2…); las candidatas, a las 13:29; esta medida empezó a las
    13:44.
- **La puerta se cumple en las dos reglas.** Hay 0 filas por encima del 1 % de 60 con incendio (6 sitios × 5 formatos
  × 2 escalas), en los modos sola y sumada, sin desplazar y con la zona desplazada 20 y 40 m.

  | regla | peor sin desplazar | peor desplazada | filas > 0,25 % desplazadas |
  |---|---|---|---|
  | `gsw_quitar` | 0,13 % (Odelouca, oficial-10m a 10 m) | 0,17 % (E40) | 0 de 60 |
  | `osm_quitar` | 0,31 % (Odelouca, oficial-10m a 10 m) | 0,35 % (Odelouca a 60 m sin escala, E40) | 10 de 60, todas en Odelouca |
  | `orilla_estricta` (referencia, en los 48 donde actúa) | 0,37 % (Sil-A Rúa, cb-por-defecto sin escala) | — | — |

  El formato oficial (oficial-10m) entra en la puerta, a 10 m y sin escala. Su peor caso es Odelouca a 10 m: 0,13 %
  con gsw y 0,31 % con osm.
- **El beneficio**, en ha de orilla quitada: lo marcado a más de 100 m de la referencia y a ≤ 60 m del agua o del vaso
  de cualquier fuente.

  | | orilla que marca F1 | `orilla_estricta` en la app | `gsw_quitar` sola / sumada | `osm_quitar` sola / sumada |
  |---|---|---|---|---|
  | incendios (60 filas) | 2.832 | 245 (9 %) | 735 (26 %) / 566 | 964 (34 %) / 746 |
  | sequías (40 filas) | 15.736 | 700 (4 %) | 11.004 (70 %) / 10.310 | 9.079 (58 %) / 8.388 |

  - «Sumada» es lo que la regla quita además de `orilla_estricta`.
  - En los incendios sin Sil-A Rúa, gsw quita el 40 % de la orilla y osm el 52 %.
  - En Sil-A Rúa, F1 marca 1.011 ha de «orilla», y casi toda lo es solo por la SCL de la escena. En cb-por-defecto a
    20 m son 114 de 118 ha; con WorldCover salen 7 ha y con GSW 4 ha. La SCL llama agua a algo que no lo es (supuesto:
    sombra o quemado oscuro; no lo he mirado), así que las reglas solo quitan de 8 a 17 ha.
  - Casi toda la sequía es Cíjara (13.957 ha de orilla en F1). Ahí gsw quita 10.434 ha y `orilla_estricta`, 683 ha.
    Es el lecho seco al descubierto, que `orilla_estricta` no ve.
  - Con render supuesto (16 filas), `orilla_estricta` no actúa. En los incendios, ahí gsw quita 246 ha y osm 341 ha.
  - Sin la circularidad de GSW, en los incendios y en la sola, mido la orilla con una sola fuente:
    - con la SCL, gsw quita 437 ha y osm 597 ha;
    - con WorldCover, gsw quita 660 ha y osm 878 ha.

    En las sequías, gsw y osm empatan con la SCL (2.138 y 2.094 ha) y gsw gana con WorldCover (6.411 y 5.983 ha).
- **Dónde pierden** (`resultados/lagos-donde.jsonl`). Todo el peor está en Odelouca: incendio de Monchique de 2018,
  con el perímetro de EFFIS.
  - **gsw** pierde 22,6 ha de 17.510 ha acertadas (oficial-10m a 10 m, sin desplazar).
    - El 84 % cae dentro del vaso de GSW y el 66 % a ≤ 1 px de su borde.
    - Según la SCL de la escena, el 48 % es suelo desnudo, el 39 % oscuro, el 4 % agua y el 1 % vegetación.
    - GSW occurrence: el 52 % se inunda del 1 al 24 % del tiempo, el 16 % del 25 al 74 % y el 32 % nunca.
    - NBR −0,13, frente al −0,25 del quemado que se queda.
  - **osm** pierde 53,9 ha en el mismo caso: el 53 % es suelo desnudo y el 31 % oscuro.
    - El 81 % cae donde GSW nunca vio agua (occurrence 0), y el 97 % a ≤ 3 px del borde del polígono de OSM.
    - El polígono de OSM de Odelouca llega más arriba que el vaso de GSW. Por eso pierde más del doble.
  - **Desplazada 40 m al E**, la zona cae en la ladera. Solo el 30–32 % de lo perdido queda en el vaso de verdad:
    gsw 0,17 % y osm 0,35 %.
  - **Lectura (supuesto: no hay imagen de antes del incendio).** Lo perdido no se parece al quemado de la ladera. Es
    sobre todo la banda alta del vaso al descubierto, en el borde, y el perímetro de EFFIS la incluye porque es grueso.
    La parte oscura (39 %) puede ser hierba o matorral del lecho que ardió: con estos datos no se distingue de barro
    húmedo. No es agua: el agua de la SCL es el 4 %.
- **En la batería nueva, las dos pasan; gsw con más margen.**
  - gsw pierde menos de la mitad que osm: 0,17 % frente a 0,35 % desplazada.
  - En la sequía gsw quita más; en los incendios quita menos.
  - Es lo mismo que en las baterías de antes: gsw 0,61 % y osm 0,97 % desplazadas (`CONGELADAS.md`).

## Cómo se midió (minipc, desde `backend/`, con `export PATH=$HOME/.local/bin:$PATH`)

```bash
R=../research/prototipos/r32-agua-externa
uv run --with pyogrio python $R/fuentes-globales/fuentes_globales.py --bateria lagos      # ya estaban: 0 errores
uv run python $R/fuentes-calculadas/fuentes_calculadas.py preparar --bateria lagos      # ya estaban
uv run --with pyogrio python $R/fuentes-globales/fuentes_globales.py --sitio touvedo-2025-ventana \
    --caja -8.43231 41.726 -8.12977 41.907 --fuentes gsw_max_extent osm                  # ver «Decidido»
uv run python $R/arnes/arnes.py medir lagos $R/reglas/candidatas.py $R/reglas/resultados/lagos-congeladas.jsonl \
    --procesos 4 --solo gsw_quitar --solo osm_quitar                                       # 100 casos, 4 min
uv run python $R/reglas/informe_lagos.py tablas    # resultados/lagos-tablas.md
uv run python $R/reglas/informe_lagos.py donde     # resultados/lagos-donde.jsonl (13 s)
```

- `resultados/lagos-congeladas.jsonl`: 400 filas (100 casos × 2 reglas × 2 modos), sin errores.
- `resultados/lagos-referencia.jsonl`: copia de `../arnes/resultados/referencia-lagos.jsonl` (identidad y
  `orilla_estricta`), que midió `vigia.sh` a las 13:24.
  - Usa la misma caché de bases y verdades: ningún archivo de `cache/lagos/` cambió después de las 13:24.
  - La identidad da 0 cambios en sus 200 filas.
- `donde` rehace la cadena de cada peor fila y comprueba que da la misma pérdida que la medida (assert, 8 de 8).
- Coste: la regla tarda como mucho 0,09 s (gsw) y 0,33 s (osm) por caso de la batería. El coste a 9930×6141 es el de
  `CONGELADAS.md` (portátil: gsw 1,08 s y osm 0,51 s).

## Decidido (dime si lo cambio)

- **Fuentes de Touvedo para toda la ventana de 10 m.** La carpeta de touvedo-2025 cubría el 92,9 % de la rejilla de
  oficial-10m, porque la ventana sale de la caja (README de `../bateria`). Bajé GSW y OSM de caja ∪ ventana a una
  carpeta nueva, `fuentes/touvedo-2025-ventana/`:
  - no reescribe nada y no cambia la verdad del arnés, que lee `fuentes/<caso.sitio>/`;
  - `fg.mascara(sitio=None)` la elige solo en ese caso, porque es la única que cubre el 100 %;
  - en los casos de 20 m elige touvedo-2025, que gana el empate por orden alfabético.

  Medido: añade 1,9 ha de zona GSW y 0 de OSM, y F1 no marca nada en ellas. El resultado sería el mismo sin ella.
  Las demás rejillas ya quedaban cubiertas al 100 %.
- **La comparación con `orilla_estricta` es la de la app.** Con render supuesto no actúa y cuenta 0. Lo que
  haría va entre corchetes en las tablas.
- **Dónde, sin ajustar nada.** Desgloso las 8 peores filas (por regla y modo, sin desplazar y desplazada). Uso la SCL
  y GSW occurrence solo para describir lo perdido; las reglas no los leen.

## Lo que no se comprobó

- Si lo perdido en el lecho de Odelouca ardió de verdad: harían falta una imagen de antes o un perímetro más fino que
  el de EFFIS.
- El examen (`data/reto`): no lo he abierto ni medido.
