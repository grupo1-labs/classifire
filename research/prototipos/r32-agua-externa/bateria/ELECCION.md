# Batería de embalses de R32 y R33: la elección

Congelada el 15 oct 2026 a las 12:40 (CEST), antes de medir nada en ella. El manifiesto es `SITIOS.json`.
El criterio es `CRITERIO.md` (11:40, con enmiendas de las 11:46 y las 12:21, las dos antes de medir candidatos
nuevos). Para elegir solo se miraron catálogos, perímetros, la SCL de L2A y GSW, con `buscar.py` en el minipc. No se
ejecutó la cadena de detección ni se miró ninguna salida suya.

## Cómo se ordenó (decidido al aplicar el criterio)

- **Incendios.** Entre los que pasan I1–I8, primero los que cumplen la preferencia de I4 (vaso ≥ 10 % al
  descubierto). Después, más hectáreas quemadas a ≤ 60 m del vaso. Se toman 6, el máximo.
- **Sequía.** Una por región y cuenca, y dentro de cada una, la de más lecho al descubierto. Se toman 4, el máximo.
- **Ninguna caja corta a otra de la batería** (lo comprueba `sitios.py`).

## Incendios (6; 5 llegan a la misma orilla)

«≤ 60 m»: hectáreas del quemado de referencia a ≤ 60 m del vaso (GSW `occurrence` 1–100, trozos de ≥ 25 ha).
«Al descubierto»: parte del vaso que la SCL de la escena no da como agua. Es una cota alta, porque el borde del vaso
de GSW puede tener vegetación.

| Sitio | Embalse | Referencia | Escena (S2 L2A) | Nubes | Distancia | ≤ 60 m | Al descubierto |
|---|---|---|---|---|---|---|---|
| `odelouca-2018` | Odelouca, Algarve (probable) | EFFIS 14031, 27.635 ha, 3–10 ago | 18 ago 2018, S2A | 0 % | 0 m | 158,5 ha | 32,9 % |
| `sil-a-rua-2025` | San Martiño, Sil, A Rúa (probable) | EMSR837 AOI01 DEL M9 (WorldView-2, 30 ago) | 5 sep 2025, S2B | 0,2 % | 0 m | 32,8 ha | 22,9 % |
| `almendra-2025` | Almendra, Tormes (probable) | EMSR837 AOI17 DEL M0 (Sentinel-2, 26 ago) | 26 ago 2025, S2B | 0,2 % | 21 m | 5,7 ha | 36,6 % |
| `tabua-2024` | Aguieira, Mondego (probable) | EMSR760 AOI03 DEL M1 (WorldView-2, 23 sep) | 30 sep 2024, S2B | 0 % | 28 m | 4,4 ha | 29,3 % |
| `touvedo-2025` | Touvedo, Lima (probable) | EMSR824 AOI02 DEL M6 (SPOT, 5 ago) | 6 ago 2025, S2A | 0,4 % | 28 m | 2,9 ha | 25,3 % |
| `la-pena-2026` | La Peña, Gállego | EMSR921 AOI01 DEL M1 (Sentinel-2, 17 ago) | 19 ago 2026, S2A | 0 % | 21 m | 0,8 ha | 34,9 % |

- **Odelouca**: el que más quema junto al vaso. Su referencia es EFFIS, más gruesa que EMS: 62 de esas 158 ha caen
  dentro del vaso de GSW, así que el perímetro cruza agua o margen. Es el único de antes de 2023 con escena en la
  colección C1.
- **Sil en A Rúa**: un gran incendio de Ourense que llega al agua con 33 ha. La cicatriz de Valdeorras de 2022 está
  en la misma caja; los mentores aceptan que un incendio anterior salga marcado.
- **Almendra, Tábua y Touvedo**: llegan a la orilla con 3 a 6 ha, con paisajes distintos: penillanura de Salamanca,
  eucalipto y pinar del Centro de Portugal y valle atlántico del Minho.
- **La Peña**: el fuego se queda a 21 m sin llegar a la orilla (0,8 ha a ≤ 60 m). Es un caso cerca, pero no en la
  orilla, en el Prepirineo, y añade un paisaje que no es del noroeste.

## Sequía sin incendio (4)

| Sitio | Región y cuenca | Escena (S2 L2A) | Nubes | Vaso | Al descubierto | EFFIS ese año (el anterior) |
|---|---|---|---|---|---|---|
| `bornos-2023` | Andalucía, Guadalete | 28 sep 2023, S2A | 3,8 % | 1.893 ha | 75,8 % | ninguno (0) |
| `vinuela-2023` | Andalucía, cuencas mediterráneas | 15 oct 2023, S2A | 4,9 % | 543 ha | 74,5 % | ninguno (1) |
| `cijara-2023` | Extremadura y Castilla-La Mancha, Guadiana | 3 oct 2023, S2B | 1,8 % | 4.364 ha | 64,7 % | ninguno (0) |
| `sau-2023` | Cataluña, Ter | 9 oct 2023, S2A | 0 % | 459 ha | 53,8 % | ninguno (0) |

La escena es la última pasada que cumple S3 entre el 15 ago y el 15 oct (enmienda de las 12:21). Portugal se queda
fuera porque Bravura y Santa Clara cortan la caja de Odelouca. La Viñuela entra porque Andalucía tiene dos cuencas
distintas y es la de más lecho de las que quedaban.

## Reservas, por orden

1. `EMSR760-AOI02_DEL_M2`, Baião (Duero, Carrapatelo probable), sep 2024: pasa I1–I8 y llega a la orilla (6,7 ha a ≤ 60 m).
   Va detrás porque el vaso solo está al descubierto un 8,2 %: es un embalse de río con nivel estable.
2. Sequía: Iznájar 2023 (60,2 %) y La Serena 2023 (54,4 %; misma cuenca que Cíjara).
3. Sequía: Bravura 2024 (66,1 %) y Santa Clara 2024 (33,5 %), que cortan la caja de Odelouca.
4. Incendios cerca, sin llegar a la orilla ni a 60 m: EMSR837 AOI14 Monforte de Lemos (59 m, corta la de A Rúa),
   EMSR831 AOI02 Barroca Grande (179 m), EMSR656 Villanueva de Viver (138 m, marzo de 2023), EMSR824 AOI01 Arouca
   (139 m, corta la de Baião), EMSR760 AOI01 Sever do Vouga (127 m, vaso de río de 30 ha) y EMSR760 AOI04 (249 m).

## Descartados y por qué

- **Sin escena en la colección C1** (I5): los incendios de 2017 en Portugal, todos con EFFIS y fuego hasta el agua
  (Pedrógão/Graça y Góis/Alvares junto a Cabril, Mação/Carvoeiro, Vila de Rei junto a Castelo do Bode, Portela do
  Fojo y Pinheiro de Ázere junto a Aguieira), y Valdeorras 2022 (21 m, 5,1 ha). Medido: `sentinel-2-c1-l2a` da 0
  escenas en jun–jul 2017 y jul–ago 2022. Las tienen `sentinel-2-l2a` de Earth Search (4 y 8) y Planetary Computer
  (8 y 16), pero I5 pide C1, que es la de `scripts/descargar_escenas.py`. Valdecañas 2022 (sequía) cae por lo mismo.
- **Cortan una batería usada o una zona oficial** (I7, S5): Sierra de la Culebra y Tábara 2022 (R16
  `ferreruela-2025`), EMSR831 AOI01 Trancoso (R16), EMSR881 Gibraleón y EMSR913 Niebla (zona de Niebla, R16 y R22),
  EMSR898 La Mierla (oficial y R25), EMSR900 (Sierra Oeste y Ávila-Madrid), EMSR685 Tenerife (R16), EMSR896 Asín
  (R16), y Entrepeñas 2023 (R22 `buendia` y La Mierla + 30 km).
- **Lejos del vaso** (I2, > 300 m): EMSR887 Congosto (307 m), Monfragüe 2022 (691 m), EMSR837 AOI07 Plasencia/Jarilla
  (783 m), AOI03 Portilla de la Reina (884 m), AOI04 Villablino (5 km), EMSR671 La Palma (1,5 km), EMSR748 Madeira
  (3,1 km), Cardigos 2019 (8,9 km) y Lagos da Beira 2017 (1,5 km).
- **Sin vaso de ≥ 25 ha junto al perímetro**: Las Hurdes 2022 (Ladrillar), Bejís 2022 (el Regajo queda fuera), Serra
  da Estrela 2022, EMSR667 Pinofranqueado, EMSR681 Carrascal, EMSR704 Villalonga, EMSR719 Tàrbena, EMSR898 AOI02
  Selas y EMSR837 AOI05, 06, 08, 15 y 16.
- **Sin delineación en la API pública de EMS**: EMSR812, 817, 826, 842, 885, 906, 908, 925 y 932 no tienen DEL, y
  EMSR682 tiene DEL sin `observedEventA` en JSON. Las activaciones de antes de EMSR656 (marzo de 2023) piden cuenta.
  Las Médulas 2025 no aparece con DEL.
- **Sequía**: La Viñuela 2024 (EFFIS tiene 3 incendios en la caja ese año), Alqueva 2023 (1 incendio en EFFIS y
  solo 15,8 % al descubierto), Mequinenza 2023 (12,7 %, menos del 20 %).

## Lo que queda por hacer

- Bajar las escenas (`items` de `SITIOS.json`, en el minipc) y generar los casos.
- Bajar la referencia: el JSON de EMS (`referencia.json`, 206 sin cuenta, medido) o el perímetro de EFFIS
  (`referencia.wfs`, filtrando por `effis_id`).
- Los nombres «probable» de los embalses salen del lugar (Nominatim), porque Overpass no respondía. No cambian nada
  de la elección.
