# R32, avance del examen: las dos reglas congeladas en los pares oficiales

15 oct, 14:12. Mide `gsw_quitar` y `osm_quitar` (congeladas a las 13:29, `../../reglas/CONGELADAS.md`) en los tres pares de `data/reto/`: solas sobre F1 (lo que pasa con render supuesto) y sumadas a `orilla_estricta` (OE), sin escala (como llega el par: la app supone 60 m/px) y con la escala del registro. Solo mide: no ajusta nada. Cómo repetirlo: `avance.py` (su docstring).

- `candidatas.py`: sha256 `1c7c5496f7eb81faf36648d4e314f7de7435cbd53892a737c5dc511603de8efd`, el de `CONGELADAS.md` (comprobado en el portátil y en el minipc; `medir` se niega a correr si cambia).
- La zona se rasteriza con la georreferencia **del registro** del examen temprano (`../<par>/registro.json`). Referencias: `capas.npz` del examen temprano (EMS, agua conocida = WorldCover 80 ∪ GSW > 0, SCL del día).
- F1, F1 + OE y el fuego activo dan, píxel a píxel, las máscaras del examen temprano en los 6 casos (`igual_temprano` en `<par>/medidas.json`).

## En corto

1. **Las dos reglas pasan la puerta en los 24 casos** (3 pares × 2 escalas × 2 reglas × sola/sumada). Peor pérdida: **0,028 %** (`osm_quitar` sola, Ávila-Madrid con escala: 6,9 ha de las 24.710 ha que F1 acierta). `gsw_quitar`: peor 0,021 % (mismo caso, 5,2 ha). Niebla ≤ 0,014 %; La Mierla ≤ 0,019 %.
2. **Con la zona desplazada 20 y 40 m** (N, S, E y O sobre el registro), **también pasan los 24**: peor 0,109 % (`osm_quitar` sola, Ávila-Madrid con escala, N40) y 0,038 % con `gsw_quitar` (mismo caso). El peor es siempre a 40 m: 14 veces al norte, 6 al este y 4 al sur.
3. **Quitan casi toda el agua y la orilla marcadas lejos de EMS.** En Ávila-Madrid, la orilla lejos de EMS (≤ 60 m del agua conocida y > 100 m de EMS) baja de 31,5 / 38,3 ha (sin escala / con escala) a 3,6 / 7,0 con `gsw_quitar` y a 2,9 / 5,2 con `osm_quitar`. OE sola la dejaba en 26,1 / 26,2. Lo marcado sobre el agua conocida baja de 69,6 / 114,5 ha a 8,7 / 15,7 (gsw) y 3,0 / 7,0 (osm). En La Mierla, la orilla lejos de EMS baja de 8,8 / 11,7 ha a 2,5 / 3,4 (gsw) y 4,4 / 4,9 (osm); sumadas a OE, a 1,6 / 1,0 (gsw) y 2,6 / 1,4 (osm). En Niebla hay poco que quitar: de 1,4 / 2,1 ha a 0,6–1,3.
4. **Lo visto a ojo, sitio a sitio** (abajo): el Burguillo, el embalse del noroeste y los dos del norte quedan limpios con las dos reglas. En Niebla, las balsas de los rectángulos oscuros están en el agua de OSM y GSW: las reglas quitan lo marcado dentro y dejan lo de las parcelas oscuras de al lado.
5. **Coste en el portátil (Ávila-Madrid, 9930 × 6141, mediana de 3).** Leer la zona de la fuente guardada y llevarla a la rejilla del registro: 0,57 s (gsw) y 0,33 s (osm); de una máscara ya guardada en la rejilla (npz), 0,04 s. Aplicarla en la cadena: +0,47 s (gsw) y +0,59 s (osm) sin escala, sobre 2,14 s de F1; con escala, por debajo del ruido (−0,07 y −0,20 s; F1 varía entre 3,2 y 3,9 s). `uptime`: carga 3,20 antes y 3,70 después (otros agentes en el portátil).
6. **Las fuentes comunes no cubrían la huella del registro**: `data/external/r32-agua/fuentes/oficial-*` cubre el 95,4 % de Ávila-Madrid, el 67,7 % de Niebla y el 63,6 % de La Mierla (fuera, la regla no ve agua). Bajé GSW `max_extent` y OSM para la huella entera en `data/external/r32-agua/examen/avance-r32/fuentes/<par>/` (mismas URL y mismo extracto de Geofabrik que a las 12:46). No las puse en `fuentes/`: con `sitio=None`, una carpeta nueva allí cambiaría la que eligen las medidas de otros agentes en marcha.
7. **Aviso: una regla que solo quita puede añadir.** En Ávila-Madrid sin escala, `gsw_quitar` añade un trozo de 6,1 ha (401 px, hacia 40,16 N y 4,10 O), entero lejos de EMS; `osm_quitar` añade 1,6 ha sin escala y 2,2 ha con escala (repartidas en 9–12 trozos, la mitad dentro de EMS). Quitar píxeles cambia los trozos de la cadena y lo que pasa sus filtros por trozo (el porqué no está comprobado). La pérdida no cambia; lo añadido lejos de EMS resta beneficio.

## Por par, escala y regla

«Pérdida»: del quemado de referencia que la base acierta (F1 en «sola», F1 + OE en «sumada»). «Agua u orilla quitada»: lo quitado sobre el agua conocida o a ≤ 60 m de ella. «Orilla lejos de EMS»: lo anterior a más de 100 m de EMS (el beneficio del criterio de R32). «Queda»: tras la regla, lo marcado sobre el agua del día (agua conocida con SCL 6), sobre el vaso (agua conocida sin SCL 6) y en la orilla lejos de EMS. En ha. «sin» = sin escala; «reg» = escala del registro.

| Par | Escala | Regla | Modo | Pérdida (puerta ≤ 1 %) | Quita (ha) | Agua u orilla quitada (ha) | Orilla lejos de EMS quitada (ha) | Quitada lejos del agua (ha) | Queda: sobre agua del día / vaso / orilla lejos de EMS (ha) |
|---|---|---|---|---|---|---|---|---|---|
| madrid-avila | sin | F1 (base) | | | | | | | 33,1 / 36,5 / 31,5 |
| madrid-avila | sin | F1 + OE (base) | | | | | | | 26,4 / 34,0 / 26,1 |
| madrid-avila | sin | gsw_quitar | sola | sí (0,002 %) | 64,7 | 64,7 | 27,9 | 0,0 | 2,2 / 6,5 / 3,6 |
| madrid-avila | sin | gsw_quitar | sumada | sí (0,002 %) | 56,0 | 56,0 | 22,6 | 0,0 | 2,0 / 6,0 / 3,5 |
| madrid-avila | sin | osm_quitar | sola | sí (0,003 %) | 81,4 | 80,0 | 28,6 | 1,4 | 1,0 / 2,0 / 2,9 |
| madrid-avila | sin | osm_quitar | sumada | sí (0,002 %) | 71,9 | 70,5 | 23,1 | 1,3 | 1,0 / 2,0 / 2,9 |
| madrid-avila | reg | F1 (base) | | | | | | | 35,6 / 79,0 / 38,3 |
| madrid-avila | reg | F1 + OE (base) | | | | | | | 24,6 / 57,1 / 26,2 |
| madrid-avila | reg | gsw_quitar | sola | sí (0,021 %) | 123,7 | 122,1 | 31,4 | 1,6 | 4,5 / 11,2 / 7,0 |
| madrid-avila | reg | gsw_quitar | sumada | sí (0,018 %) | 88,0 | 86,4 | 19,5 | 1,6 | 4,0 / 9,8 / 6,7 |
| madrid-avila | reg | osm_quitar | sola | sí (0,028 %) | 153,2 | 150,4 | 33,1 | 2,8 | 3,3 / 3,7 / 5,2 |
| madrid-avila | reg | osm_quitar | sumada | sí (0,023 %) | 113,1 | 110,3 | 21,0 | 2,8 | 3,3 / 3,7 / 5,2 |
| niebla-huelva | sin | F1 (base) | | | | | | | 0,0 / 1,6 / 1,4 |
| niebla-huelva | sin | F1 + OE (base) | | | | | | | 0,0 / 1,6 / 1,3 |
| niebla-huelva | sin | gsw_quitar | sola | sí (0,005 %) | 0,9 | 0,9 | 0,5 | 0,1 | 0,0 / 0,8 / 0,9 |
| niebla-huelva | sin | gsw_quitar | sumada | sí (0,005 %) | 0,9 | 0,8 | 0,5 | 0,1 | 0,0 / 0,8 / 0,8 |
| niebla-huelva | sin | osm_quitar | sola | sí (0,014 %) | 1,4 | 1,1 | 0,8 | 0,3 | 0,0 / 0,8 / 0,6 |
| niebla-huelva | sin | osm_quitar | sumada | sí (0,014 %) | 1,2 | 0,9 | 0,8 | 0,3 | 0,0 / 0,8 / 0,6 |
| niebla-huelva | reg | F1 (base) | | | | | | | 0,0 / 3,3 / 2,1 |
| niebla-huelva | reg | F1 + OE (base) | | | | | | | 0,0 / 3,2 / 1,9 |
| niebla-huelva | reg | gsw_quitar | sola | sí (0,004 %) | 1,1 | 1,1 | 0,8 | 0,1 | 0,0 / 2,3 / 1,3 |
| niebla-huelva | reg | gsw_quitar | sumada | sí (0,004 %) | 1,0 | 0,9 | 0,7 | 0,1 | 0,0 / 2,3 / 1,2 |
| niebla-huelva | reg | osm_quitar | sola | sí (0,002 %) | 0,9 | 0,9 | 0,8 | 0,0 | 0,0 / 2,5 / 1,3 |
| niebla-huelva | reg | osm_quitar | sumada | sí (0,002 %) | 0,9 | 0,9 | 0,8 | 0,0 | 0,0 / 2,4 / 1,1 |
| la-mierla-guadalajara | sin | F1 (base) | | | | | | | 8,1 / 20,2 / 8,8 |
| la-mierla-guadalajara | sin | F1 + OE (base) | | | | | | | 4,3 / 11,2 / 5,2 |
| la-mierla-guadalajara | sin | gsw_quitar | sola | sí (0,013 %) | 22,8 | 22,8 | 6,2 | 0,0 | 2,1 / 6,5 / 2,5 |
| la-mierla-guadalajara | sin | gsw_quitar | sumada | sí (0,008 %) | 12,2 | 12,2 | 3,6 | 0,0 | 1,1 / 3,8 / 1,6 |
| la-mierla-guadalajara | sin | osm_quitar | sola | sí (0,011 %) | 27,8 | 27,8 | 4,4 | 0,0 | 2,2 / 7,1 / 4,4 |
| la-mierla-guadalajara | sin | osm_quitar | sumada | sí (0,007 %) | 14,5 | 14,5 | 2,6 | 0,0 | 1,1 / 4,6 / 2,6 |
| la-mierla-guadalajara | reg | F1 (base) | | | | | | | 11,0 / 30,0 / 11,7 |
| la-mierla-guadalajara | reg | F1 + OE (base) | | | | | | | 3,3 / 10,3 / 3,4 |
| la-mierla-guadalajara | reg | gsw_quitar | sola | sí (0,017 %) | 37,0 | 37,0 | 8,3 | 0,0 | 2,2 / 7,6 / 3,4 |
| la-mierla-guadalajara | reg | gsw_quitar | sumada | sí (0,006 %) | 9,7 | 9,7 | 2,4 | 0,0 | 0,9 / 4,2 / 1,0 |
| la-mierla-guadalajara | reg | osm_quitar | sola | sí (0,019 %) | 44,2 | 43,7 | 6,8 | 0,5 | 2,4 / 8,0 / 4,9 |
| la-mierla-guadalajara | reg | osm_quitar | sumada | sí (0,009 %) | 13,9 | 13,4 | 1,9 | 0,5 | 0,6 / 4,1 / 1,4 |

- Lo quitado que no es pérdida ni orilla lejos de EMS (en Ávila-Madrid con escala, ~90 de los 122 ha de gsw) está a ≤ 100 m de EMS sin ser quemado de referencia: sobre todo el vaso pegado al perímetro del Burguillo. Ni suma ni resta en el criterio.
- «Agua conocida» incluye GSW `occurrence` > 0, casi el mismo vaso que `gsw_quitar` (circularidad, `../../arnes/USO.md`): la orilla quitada favorece a gsw. La pérdida no depende de esto.

## Con la zona desplazada 20 y 40 m

La peor pérdida de los 8 desplazamientos (N, S, E y O, 20 y 40 m, sobre la georreferencia del registro), con el desplazamiento que la da. `<par>/desplazado.json` tiene los 8 y la orilla quitada de cada uno.

| Par | Escala | gsw sola | gsw sumada | osm sola | osm sumada |
|---|---|---|---|---|---|
| madrid-avila | sin | 0,018 % (N40) | 0,018 % (N40) | 0,085 % (N40) | 0,084 % (N40) |
| madrid-avila | reg | 0,038 % (N40) | 0,035 % (N40) | 0,109 % (N40) | 0,106 % (N40) |
| niebla-huelva | sin | 0,025 % (N40) | 0,025 % (N40) | 0,047 % (S40) | 0,047 % (S40) |
| niebla-huelva | reg | 0,027 % (N40) | 0,027 % (N40) | 0,022 % (N40) | 0,022 % (N40) |
| la-mierla-guadalajara | sin | 0,035 % (E40) | 0,026 % (S40) | 0,057 % (E40) | 0,046 % (E40) |
| la-mierla-guadalajara | reg | 0,043 % (E40) | 0,022 % (S40) | 0,066 % (E40) | 0,044 % (E40) |

## Por masa de agua

F1 a ≤ 60 m de cada masa de agua conocida (entre paréntesis, lo que está además a más de 100 m de EMS), antes y después de cada regla, en ha. Las 8 masas con más F1 cerca y las que alguna regla toca en ≥ 0,5 ha. Nombre: el polígono de OSM con nombre que más cubre la masa; si no hay, el municipio del examen temprano.

| Par | Masa (nombre OSM; lat, lon) | Agua (ha) | Escala | F1 ≤ 60 m (lejos de EMS) | + gsw sola | + osm sola | F1 + OE | + gsw sumada | + osm sumada |
|---|---|---|---|---|---|---|---|---|---|
| madrid-avila | 479 Embalse de El Burguillo (40.4333, -4.5988) | 779,7 | sin | 109,0 (12,1) | 63,6 (0,1) | 52,3 (0,0) | 105,6 (11,4) | 63,3 (0,1) | 52,3 (0,0) |
| madrid-avila | 479 Embalse de El Burguillo (40.4333, -4.5988) | 779,7 | reg | 179,7 (15,9) | 77,2 (0,2) | 55,5 (0,0) | 154,1 (14,1) | 74,7 (0,2) | 55,4 (0,0) |
| madrid-avila | 647 Embalse de San Juan (40.393, -4.3772) | 568,4 | sin | 18,7 (1,0) | 15,5 (0,2) | 14,1 (0,1) | 17,6 (0,8) | 15,2 (0,2) | 14,1 (0,1) |
| madrid-avila | 647 Embalse de San Juan (40.393, -4.3772) | 568,4 | reg | 22,7 (1,6) | 20,3 (0,9) | 19,6 (0,8) | 20,4 (1,0) | 19,8 (0,9) | 19,5 (0,8) |
| madrid-avila | 892 Embalse de Picadas (40.3528, -4.28) | 80,5 | sin | 14,1 (0,0) | 13,9 (0,0) | 13,4 (0,0) | 13,8 (0,0) | 13,7 (0,0) | 13,4 (0,0) |
| madrid-avila | 892 Embalse de Picadas (40.3528, -4.28) | 80,5 | reg | 15,9 (0,0) | 15,0 (0,0) | 13,9 (0,0) | 14,1 (0,0) | 13,9 (0,0) | 13,6 (0,0) |
| madrid-avila | 86 Embalse del Castro de Las Cogotas (40.6963, -4.6967) | 360,9 | reg | 11,2 (11,2) | 0,4 (0,4) | 0,0 (0,0) | 2,2 (2,2) | 0,1 (0,1) | 0,0 (0,0) |
| madrid-avila | 177 Embalse de la Aceña (40.6215, -4.2204) | 98,4 | sin | 8,4 (8,4) | 0,0 (0,0) | 0,0 (0,0) | 5,8 (5,8) | 0,0 (0,0) | 0,0 (0,0) |
| madrid-avila | 264 Pantano de Valmayor (40.555, -4.0627) | 660,7 | sin | 6,5 (6,5) | 0,0 (0,0) | 0,0 (0,0) | 4,6 (4,6) | 0,0 (0,0) | 0,0 (0,0) |
| madrid-avila | 573 Embalse del Charco del Cura (40.425, -4.5136) | 30,4 | sin | 5,1 (0,1) | 4,6 (0,1) | 4,1 (0,0) | 4,7 (0,1) | 4,5 (0,1) | 4,1 (0,0) |
| madrid-avila | 573 Embalse del Charco del Cura (40.425, -4.5136) | 30,4 | reg | 6,4 (0,1) | 5,6 (0,1) | 4,5 (0,0) | 5,1 (0,1) | 4,8 (0,1) | 4,2 (0,0) |
| madrid-avila | 588 sin nombre (40.4257, -4.2289) | 0,1 | sin | 1,1 (0,0) | 1,1 (0,0) | 0,9 (0,0) | 1,1 (0,0) | 1,1 (0,0) | 0,9 (0,0) |
| madrid-avila | 588 sin nombre (40.4257, -4.2289) | 0,1 | reg | 1,6 (0,0) | 1,6 (0,0) | 1,3 (0,0) | 1,6 (0,0) | 1,6 (0,0) | 1,3 (0,0) |
| madrid-avila | 288 Embalse de Ciudad Ducal (40.5721, -4.3775) | 3,8 | reg | 1,5 (1,5) | 0,1 (0,1) | 0,0 (0,0) | 1,5 (1,5) | 0,1 (0,1) | 0,0 (0,0) |
| madrid-avila | 125 Embalse de La Jarosa (40.6674, -4.1232) | 49,6 | reg | 1,2 (1,2) | 0,0 (0,0) | 0,0 (0,0) | 0,4 (0,4) | 0,0 (0,0) | 0,0 (0,0) |
| madrid-avila | 1168 sin nombre (40.3152, -4.4018) | 1,5 | reg | 1,0 (1,0) | 1,0 (1,0) | 0,1 (0,1) | 1,0 (1,0) | 1,0 (1,0) | 0,1 (0,1) |
| madrid-avila | 346 Embalse Hoyo de Becedas II (40.5132, -4.4464) | 3,5 | reg | 0,8 (0,8) | 0,1 (0,1) | 0,0 (0,0) | 0,8 (0,8) | 0,1 (0,1) | 0,0 (0,0) |
| niebla-huelva | 176 mun. Niebla (37.4992, -6.6854) | 1,3 | sin | 2,8 (0,0) | 2,6 (0,0) | 2,5 (0,0) | 2,7 (0,0) | 2,5 (0,0) | 2,5 (0,0) |
| niebla-huelva | 176 mun. Niebla (37.4992, -6.6854) | 1,3 | reg | 5,5 (0,0) | 5,3 (0,0) | 5,5 (0,0) | 5,5 (0,0) | 5,3 (0,0) | 5,5 (0,0) |
| niebla-huelva | 187 mun. Niebla (37.4931, -6.6818) | 0,2 | sin | 1,8 (0,0) | 1,8 (0,0) | 1,8 (0,0) | 1,8 (0,0) | 1,8 (0,0) | 1,8 (0,0) |
| niebla-huelva | 187 mun. Niebla (37.4931, -6.6818) | 0,2 | reg | 1,8 (0,0) | 1,8 (0,0) | 1,8 (0,0) | 1,8 (0,0) | 1,8 (0,0) | 1,8 (0,0) |
| niebla-huelva | 157 mun. Niebla (37.5054, -6.6875) | 0,5 | sin | 1,5 (0,0) | 1,5 (0,0) | 1,5 (0,0) | 1,5 (0,0) | 1,5 (0,0) | 1,5 (0,0) |
| niebla-huelva | 157 mun. Niebla (37.5054, -6.6875) | 0,5 | reg | 1,5 (0,0) | 1,5 (0,0) | 1,5 (0,0) | 1,5 (0,0) | 1,5 (0,0) | 1,5 (0,0) |
| niebla-huelva | 183 mun. Niebla (37.4948, -6.6786) | 0,0 | sin | 1,2 (0,0) | 1,2 (0,0) | 1,2 (0,0) | 1,2 (0,0) | 1,2 (0,0) | 1,2 (0,0) |
| niebla-huelva | 183 mun. Niebla (37.4948, -6.6786) | 0,0 | reg | 1,2 (0,0) | 1,2 (0,0) | 1,2 (0,0) | 1,2 (0,0) | 1,2 (0,0) | 1,2 (0,0) |
| niebla-huelva | 184 mun. Niebla (37.4944, -6.6806) | 0,0 | sin | 1,2 (0,0) | 1,1 (0,0) | 1,2 (0,0) | 1,2 (0,0) | 1,1 (0,0) | 1,2 (0,0) |
| niebla-huelva | 184 mun. Niebla (37.4944, -6.6806) | 0,0 | reg | 1,2 (0,0) | 1,1 (0,0) | 1,2 (0,0) | 1,2 (0,0) | 1,1 (0,0) | 1,2 (0,0) |
| niebla-huelva | 186 mun. Niebla (37.4937, -6.6814) | 0,1 | sin | 1,1 (0,0) | 1,0 (0,0) | 1,1 (0,0) | 1,1 (0,0) | 1,0 (0,0) | 1,1 (0,0) |
| niebla-huelva | 186 mun. Niebla (37.4937, -6.6814) | 0,1 | reg | 1,1 (0,0) | 1,0 (0,0) | 1,1 (0,0) | 1,1 (0,0) | 1,0 (0,0) | 1,1 (0,0) |
| niebla-huelva | 182 mun. Niebla (37.4946, -6.696) | 0,8 | sin | 0,7 (0,0) | 0,7 (0,0) | 0,7 (0,0) | 0,7 (0,0) | 0,7 (0,0) | 0,7 (0,0) |
| niebla-huelva | 182 mun. Niebla (37.4946, -6.696) | 0,8 | reg | 0,7 (0,0) | 0,7 (0,0) | 0,7 (0,0) | 0,7 (0,0) | 0,7 (0,0) | 0,7 (0,0) |
| niebla-huelva | 179 mun. Niebla (37.4979, -6.6892) | 0,9 | sin | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) |
| niebla-huelva | 179 mun. Niebla (37.4979, -6.6892) | 0,9 | reg | 0,6 (0,0) | 0,5 (0,0) | 0,6 (0,0) | 0,6 (0,0) | 0,5 (0,0) | 0,6 (0,0) |
| la-mierla-guadalajara | 33 Embalse de Alcorlo (41.0337, -3.0334) | 448,9 | sin | 75,2 (8,7) | 53,2 (2,5) | 49,3 (4,4) | 55,2 (5,1) | 43,5 (1,6) | 41,7 (2,6) |
| la-mierla-guadalajara | 33 Embalse de Alcorlo (41.0337, -3.0334) | 448,9 | reg | 94,2 (11,6) | 58,3 (3,4) | 54,6 (4,9) | 49,6 (3,3) | 40,6 (1,0) | 39,4 (1,4) |
| la-mierla-guadalajara | 60 Embalse de Beleña (40.9514, -3.2022) | 197,5 | sin | 5,2 (0,1) | 4,8 (0,0) | 4,6 (0,0) | 4,8 (0,1) | 4,6 (0,0) | 4,6 (0,0) |
| la-mierla-guadalajara | 60 Embalse de Beleña (40.9514, -3.2022) | 197,5 | reg | 5,9 (0,1) | 5,5 (0,0) | 5,2 (0,0) | 5,1 (0,1) | 5,1 (0,0) | 5,1 (0,0) |
| la-mierla-guadalajara | 57 Embalse de Beleña (40.9754, -3.1964) | 16,0 | sin | 3,1 (0,0) | 3,1 (0,0) | 2,7 (0,0) | 2,8 (0,0) | 2,8 (0,0) | 2,5 (0,0) |
| la-mierla-guadalajara | 57 Embalse de Beleña (40.9754, -3.1964) | 16,0 | reg | 4,0 (0,0) | 4,0 (0,0) | 3,4 (0,0) | 3,3 (0,0) | 3,3 (0,0) | 3,0 (0,0) |
| la-mierla-guadalajara | 30 Embalse de Alcorlo (41.0622, -3.0201) | 1,8 | sin | 1,4 (0,0) | 1,1 (0,0) | 0,7 (0,0) | 0,9 (0,0) | 0,7 (0,0) | 0,6 (0,0) |
| la-mierla-guadalajara | 30 Embalse de Alcorlo (41.0622, -3.0201) | 1,8 | reg | 3,3 (0,0) | 2,5 (0,0) | 0,8 (0,0) | 3,3 (0,0) | 2,5 (0,0) | 0,8 (0,0) |
| la-mierla-guadalajara | 49 mun. Zarzuela de Jadraque (41.0264, -3.0558) | 0,1 | sin | 0,3 (0,0) | 0,3 (0,0) | 0,3 (0,0) | 0,3 (0,0) | 0,3 (0,0) | 0,3 (0,0) |
| la-mierla-guadalajara | 49 mun. Zarzuela de Jadraque (41.0264, -3.0558) | 0,1 | reg | 0,8 (0,0) | 0,8 (0,0) | 0,8 (0,0) | 0,8 (0,0) | 0,8 (0,0) | 0,8 (0,0) |
| la-mierla-guadalajara | 32 Embalse de Alcorlo (41.0601, -3.0192) | 0,2 | sin | 0,3 (0,0) | 0,3 (0,0) | 0,1 (0,0) | 0,1 (0,0) | 0,1 (0,0) | 0,1 (0,0) |
| la-mierla-guadalajara | 32 Embalse de Alcorlo (41.0601, -3.0192) | 0,2 | reg | 0,5 (0,0) | 0,5 (0,0) | 0,1 (0,0) | 0,5 (0,0) | 0,5 (0,0) | 0,1 (0,0) |
| la-mierla-guadalajara | 35 mun. Semillas (41.058, -3.0984) | 0,3 | sin | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) |
| la-mierla-guadalajara | 35 mun. Semillas (41.058, -3.0984) | 0,3 | reg | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) | 0,5 (0,0) |
| la-mierla-guadalajara | 50 mun. Zarzuela de Jadraque (41.0252, -3.056) | 0,7 | sin | 0,2 (0,0) | 0,2 (0,0) | 0,2 (0,0) | 0,2 (0,0) | 0,2 (0,0) | 0,2 (0,0) |
| la-mierla-guadalajara | 50 mun. Zarzuela de Jadraque (41.0252, -3.056) | 0,7 | reg | 0,2 (0,0) | 0,2 (0,0) | 0,2 (0,0) | 0,2 (0,0) | 0,2 (0,0) | 0,2 (0,0) |

## Lo visto a ojo

- **Ávila-Madrid, el embalse del noroeste con registro**: es el del Castro de las Cogotas (Adaja). Con escala, F1 marca 11,2 ha de orilla, todas lejos de EMS (a 27 km). OE deja 2,2; gsw, 0,4; osm, 0. `recorte-masa86@reg.png`.
- **Ávila-Madrid, dos embalses del norte sin registro**: la Aceña (Peguerinos), 8,4 ha → 0 con las dos; Valmayor, 6,5 ha → 0 con las dos. Con escala no salen. `recorte-masa177@sin.png`, `recorte-masa264@sin.png`.
- **El Burguillo**: F1 marca 109 / 180 ha a ≤ 60 m (sin / con escala), 12,1 / 15,9 lejos de EMS. Tras gsw quedan 64 / 77 ha cerca y 0,06 / 0,21 lejos de EMS; tras osm, 52 / 56 y 0. Sobre el agua conocida, de 46,6 / 86,9 ha a 4,7 / 6,8 (gsw) y 0,5 / 0,6 (osm). Lo que queda cerca es quemado que llega a la orilla. `recorte-burguillo-masa479@{sin,reg}.png`.
- **Niebla, rectángulos oscuros hacia (1025, 583) y (1037, 597)**: en ventanas de 31 × 31 px, F1 marca 55 y 34 px sin escala (0,9 y 0,6 ha; las ventanas se solapan). Ninguno está en EMS. La ventana tiene 73 y 69 px de agua conocida, y OSM los dibuja casi enteros (73 y 66 px): son balsas. Tras gsw quedan 32 y 10 px; tras osm, 22 y 0 (con escala: 36 y 15; 27 y 10). Lo que queda son las parcelas oscuras junto a las balsas, fuera del agua dibujada. `recorte-balsas@{sin,reg}.png`.
- **La Mierla, «0 px sobre 7 masas de agua»**: aquí no sale 0. F1 marca 28,4 / 41,0 ha sobre el agua conocida (8,1 / 11,0 sobre el agua del día), casi todo en Alcorlo. La definición de ese «0 px» debe de ser otra (no la conozco). Tras las reglas quedan 8,6–10,3 ha (solas) y 4,7–5,7 (sumadas). `recorte-masa33@reg.png`.

## Lo que queda visible como agua marcada

`<par>/queda.json`, ha [sobre el agua conocida, orilla lejos de EMS]:

| Par | Escala | F1 | gsw sola | osm sola | F1 + OE | gsw sumada | osm sumada |
|---|---|---|---|---|---|---|---|
| madrid-avila | sin | 69,6 / 31,5 | 8,7 / 3,6 | 3,0 / 2,9 | 60,4 / 26,1 | 8,0 / 3,5 | 3,0 / 2,9 |
| madrid-avila | reg | 114,5 / 38,3 | 15,7 / 7,0 | 7,0 / 5,2 | 81,7 / 26,2 | 13,8 / 6,7 | 7,0 / 5,2 |
| niebla-huelva | sin | 1,6 / 1,4 | 0,8 / 0,9 | 0,8 / 0,6 | 1,6 / 1,3 | 0,8 / 0,8 | 0,8 / 0,6 |
| niebla-huelva | reg | 3,3 / 2,1 | 2,3 / 1,3 | 2,5 / 1,3 | 3,2 / 1,9 | 2,3 / 1,2 | 2,4 / 1,1 |
| la-mierla-guadalajara | sin | 28,4 / 8,8 | 8,6 / 2,5 | 9,3 / 4,4 | 15,5 / 5,2 | 4,9 / 1,6 | 5,7 / 2,6 |
| la-mierla-guadalajara | reg | 41,0 / 11,7 | 9,8 / 3,4 | 10,3 / 4,9 | 13,6 / 3,4 | 5,1 / 1,0 | 4,7 / 1,4 |

- **Ávila-Madrid**: lo que más queda es el Burguillo con gsw (4,7 / 6,8 ha sobre el agua; osm lo deja en 0,5 / 0,6) y San Juan (2,4 / 5,5 con gsw, 1,8 / 5,1 con osm, y 0,8–0,9 ha de orilla lejos de EMS con escala; probablemente a ≤ 500 m del fuego activo, la guarda de la regla, sin comprobar). Una charca sin nombre (40,315 N, 4,402 O) conserva 1,7 ha con gsw y no con osm. En el centro de Madrid (40,417 N, 3,703 O) quedan 0,75–1,05 ha marcadas junto a un píxel de «agua» de 0,02 ha: es ciudad, no agua; ninguna regla lo toca.
- **La Mierla**: queda la orilla de Alcorlo (2,5–4,9 ha lejos de EMS con las reglas solas; 1,0–2,6 sumadas).
- **Niebla**: quedan las balsas dentro del incendio (a ≤ 100 m de EMS: no cuentan como falso positivo) y las parcelas oscuras vistas a ojo.

## Coste y espacio

`tiempos.json` (portátil, Ávila-Madrid, 9930 × 6141, rejilla del registro; mediana de 3):

| | gsw_quitar | osm_quitar |
|---|---|---|
| Leer la fuente guardada → máscara en la rejilla | 0,57 s | 0,33 s |
| Leer la máscara ya en la rejilla (npz con packbits) | 0,04 s | 0,04 s |
| Aplicarla en la cadena, sin escala (F1: 2,14 s) | +0,47 s | +0,59 s |
| Aplicarla, con escala (F1: 3,55 s) | ruido (−0,07 s) | ruido (−0,20 s) |
| Fuente guardada: Ávila-Madrid / La Mierla / Niebla | 38 / 12 / 7 KB | 2,96 MB / 111 / 100 KB |
| Máscara en la rejilla de Ávila-Madrid (npz) | 61 KB | 111 KB |

Carga del par y detectores: 8,1 s (las dos escalas). Sin escala, el análisis entero sin OE (carga, detectores y F1) pasa de ~10,2 s a ~11,2 s con gsw (leer 0,57 + aplicar 0,47) y a ~11,1 s con osm (0,33 + 0,59). OE añade ~14 s aparte (examen temprano; la optimiza R34). Las fuentes son de la huella del registro con 0,02° de margen. La máscara ya en la rejilla solo sirve para resultados precalculados: con una imagen nueva hay que situarla y leer la fuente.

## Recortes

En `<par>/recorte-*.png` (< 300 KB). Tres paneles: F1 (antes) | F1 + `gsw_quitar` | F1 + `osm_quitar`, modo sola, a la escala que dice el nombre. Rojo = marcado que queda; amarillo = lo que la regla quita; borde cian = la zona de la regla; borde azul = agua conocida; borde blanco = EMS.

## Decidido (dime si lo cambio)

- Las fuentes de la huella completa, en mi carpeta de datos, con `fg.DESTINO` cambiado solo en mi proceso (punto 6). La regla es la misma; cambia solo de dónde lee.
- La puerta de «sumada» se mide contra lo que acierta F1 + OE, como el arnés. Contra lo que acierta F1 sale igual (`perdida_pct_de_f1`).
- El desplazamiento se hace en grados (la rejilla del registro está en EPSG:4326), con 111.320 · cos(lat) m por grado de longitud y 110.540 m por grado de latitud.
- Las masas de agua, la orilla y la sobra, como el examen temprano (agua «conocida», 60 m y 100 m).

## Lo que no se hizo

- Los tiempos del análisis entero a 3864 × 2564: no hay par oficial de ese tamaño.
- No comprobé por qué las reglas añaden trozos (punto 7) ni si lo que queda en San Juan está a ≤ 500 m del fuego activo.
- Los nombres son de OSM; no los comprobé sobre el terreno.

## Archivos

| Archivo | Qué es |
|---|---|
| `avance.py` | `bajar`, `cobertura`, `medir`, `desplazar`, `queda`, `recortes`, `tiempo` y `tabla` |
| `<par>/medidas.json` | cifras por escala, regla y modo; masas de agua; cobertura de las fuentes; en Niebla, las ventanas vistas a ojo |
| `<par>/desplazado.json` | la pérdida y la orilla quitada en los 8 desplazamientos |
| `<par>/queda.json` | lo que queda marcado como agua, por masa |
| `tiempos.json` | los tiempos del portátil, con `uptime` |
| `data/external/r32-agua/examen/avance-r32/<par>/reglas@{sin,reg}.npz` | las máscaras de cada regla y modo |
| `data/external/r32-agua/examen/avance-r32/fuentes/<par>/` | GSW `max_extent` y OSM de la huella del registro |
