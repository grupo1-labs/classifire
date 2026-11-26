# R32: avance del agua de los embalses con datos externos

**Avance provisional de las 14:55; el entregable final será `research/teledeteccion/agua-con-datos-externos.md`.**

Es para que el equipo decida hoy si se implementa. Junta lo medido hasta ahora: las baterías de antes
(`reglas/resumen.md`), la batería nueva de embalses, «lagos» (`reglas/lagos.md`, sin verificar), el avance del examen en
los pares oficiales (`examen/avance-r32/EXAMEN.md`) y su verificación (`verificacion-avance/`). Añade dos medidas
nuevas (`avance/`): las reglas con la georreferencia que da la app y lo que tarda hoy la app con Ávila-Madrid.

Las reglas son las dos congeladas a las 13:29 (`reglas/CONGELADAS.md`; `candidatas.py`, sha256 1c7c5496…):

- **`gsw_quitar`**: quita lo que F1 marca dentro del agua máxima de JRC Global Surface Water (`max_extent`,
  1984–2021), salvo a ≤ 500 m del fuego activo.
- **`osm_quitar`**: lo mismo con los polígonos de agua de OpenStreetMap.

Las dos necesitan georreferencia. Sin ella no actúan y sale F1 tal cual.

## En corto

- **Sí, quitan la mayor parte de la orilla.** En Ávila-Madrid situado en el mapa, la orilla marcada lejos de EMS baja
  de 38,3 ha a 7,0 con GSW y a 5,2 con OSM (`orilla_estricta` la deja en 26,2). Con la georreferencia de la app, igual.
- **Casi no pierden quemado.** En los tres pares, como mucho el 0,03 % del que F1 acierta; con la zona desplazada
  40 m, el 0,11 %. La puerta es el 1 %.
- **Cuestan menos de 1 s:** leer la capa, 0,3–0,6 s, y aplicarla, +0,4 s. Van en el extra de situar en el mapa, que
  con Ávila-Madrid ya tarda 16,9 s (presupuesto: 15 s).
- **La verificación confirma las cifras, con menos margen.** Desplazada 40 m en 16 direcciones, OSM llega al 0,996 % y
  a 56 m falla; GSW, ≤ 0,73 %. La guarda de 500 m casi nunca protege: un incendio que fuera solo su parte junto al
  agua perdería un 2,5–6,5 %.
- **Se puede implementar hoy, solo para Ávila-Madrid**. Hace falta la capa
  de GSW sin conexión (38 KB), el agua en la escena tras el registro y dos ganchos en `burned_area.py`, detrás del
  ajuste del ancla del incendio principal.

## Por par oficial

- Todas las filas son de la regla sola sobre F1, como la app de hoy: `orilla_estricta` aún no está en la app
 . Lo que pasa con ella delante va debajo de cada tabla.
- «sin»: como llega el par. Los filtros usan la escala supuesta, 60 m/px.
- «reg»: con la escala y la georreferencia del registro del examen, contra la L2A del mismo día.
- «reg (app)»: con el registro de la propia app, contra la biblioteca de referencia. Es una medida nueva de este avance.
- **En la app solo valen las filas con escala.** La regla necesita georreferencia, y con ella la app usa la escala
  del registro. Las filas «sin» dicen qué pasaría con la escala supuesta.
- **Pérdida**: la parte del quemado de referencia (EMS) que F1 acierta y la regla quita. La puerta es ≤ 1 % en cada
  caso.
- **Peor con la zona desplazada 40 m**: en Ávila-Madrid con escala, el peor de 16 direcciones (verificación); en
  las demás filas, de N, S, E y O (examen). Donde se miden las dos, coinciden a ±0,002 puntos.
- **Queda sobre el agua conocida**: lo marcado sobre WorldCover 80 o GSW > 0.
- **Queda orilla lejos de EMS**: lo marcado a ≤ 60 m de esa agua y a más de 100 m de EMS. Es el falso positivo de
  orilla del criterio.
- Las tablas las saca `avance/tablas.py` de `examen/avance-r32/<par>/{medidas,queda,desplazado}.json`,
  `verificacion-avance/resultados/oficial-par__*.json` y `avance/app-georref.json`.

### Ávila-Madrid (9930 × 6141; escala del registro: 12,35 m/px)

| Escala | Cadena | Pérdida (puerta ≤ 1 %) | Peor con la zona desplazada 40 m | Quita (ha) | Añade (ha) | Queda sobre el agua conocida (ha) | Queda orilla lejos de EMS (ha) |
|---|---|---|---|---|---|---|---|
| sin | F1 | | | | | 69,6 | 31,5 |
| sin | F1 + gsw | 0,002 % | 0,018 % (N40) | 64,7 | 6,1 | 8,7 | 3,6 |
| sin | F1 + osm | 0,003 % | 0,085 % (N40) | 81,4 | 1,6 | 3,0 | 2,9 |
| reg | F1 | | | | | 114,5 | 38,3 |
| reg | F1 + gsw | 0,021 % | 0,039 % (337,5°) | 123,7 | 0,1 | 15,7 | 7,0 |
| reg | F1 + osm | 0,028 % | 0,11 % (N40) | 153,2 | 2,2 | 7,0 | 5,2 |
| reg (app) | F1 | | | | | 114,5 | 38,3 |
| reg (app) | F1 + gsw | 0,021 % | — | 124,2 | 0,1 | 15,5 | 7,0 |
| reg (app) | F1 + osm | 0,029 % | — | 153,5 | 2,1 | 7,0 | 5,2 |

- Con `orilla_estricta` (OE) delante, la orilla lejos de EMS que queda (sin escala / con escala): F1 + OE,
  26,1 / 26,2 ha; con GSW, 3,5 / 6,7; con OSM, 2,9 / 5,2.
- A 56 m (40 + 40 en diagonal), el peor: GSW 0,060 % y OSM 0,16 %.
- Sin escala, GSW añade un trozo de 6,1 ha lejos de EMS: quitar píxeles cambia los trozos de la cadena y lo que pasa
  sus filtros. Con escala, que es lo que haría la app, añade 0,1 ha.
- Las fuentes comunes de R32 cubrían el 95,4 % de la huella. El examen bajó la huella entera.

### Niebla (2500 × 1546; escala del registro: 12,79 m/px)

| Escala | Cadena | Pérdida (puerta ≤ 1 %) | Peor con la zona desplazada 40 m | Quita (ha) | Añade (ha) | Queda sobre el agua conocida (ha) | Queda orilla lejos de EMS (ha) |
|---|---|---|---|---|---|---|---|
| sin | F1 | | | | | 1,6 | 1,4 |
| sin | F1 + gsw | 0,005 % | 0,025 % (N40) | 0,9 | 0,0 | 0,8 | 0,9 |
| sin | F1 + osm | 0,014 % | 0,047 % (S40) | 1,4 | 0,0 | 0,8 | 0,6 |
| reg | F1 | | | | | 3,3 | 2,1 |
| reg | F1 + gsw | 0,004 % | 0,027 % (N40) | 1,1 | 0,0 | 2,3 | 1,3 |
| reg | F1 + osm | 0,002 % | 0,022 % (N40) | 0,9 | 0,0 | 2,5 | 1,3 |

- Con OE delante, la orilla lejos de EMS que queda (sin escala / con escala): F1 + OE, 1,3 / 1,9 ha; con GSW,
  0,8 / 1,2; con OSM, 0,6 / 1,1.
- A 56 m, el peor: GSW 0,047 % y OSM 0,063 %.
- Aquí hay poco que quitar. Las fuentes comunes cubrían el 67,7 % de la huella.
- La app no sitúa hoy este par en el mapa: la regla no actuaría.

### La Mierla (2500 × 1546; escala del registro: 24,29 m/px)

| Escala | Cadena | Pérdida (puerta ≤ 1 %) | Peor con la zona desplazada 40 m | Quita (ha) | Añade (ha) | Queda sobre el agua conocida (ha) | Queda orilla lejos de EMS (ha) |
|---|---|---|---|---|---|---|---|
| sin | F1 | | | | | 28,4 | 8,8 |
| sin | F1 + gsw | 0,013 % | 0,035 % (E40) | 22,8 | 0,0 | 8,6 | 2,5 |
| sin | F1 + osm | 0,011 % | 0,057 % (E40) | 27,8 | 0,0 | 9,3 | 4,4 |
| reg | F1 | | | | | 41,0 | 11,7 |
| reg | F1 + gsw | 0,017 % | 0,043 % (E40) | 37,0 | 0,0 | 9,8 | 3,4 |
| reg | F1 + osm | 0,019 % | 0,066 % (E40) | 44,2 | 0,0 | 10,3 | 4,9 |

- Con OE delante, la orilla lejos de EMS que queda (sin escala / con escala): F1 + OE, 5,2 / 3,4 ha; con GSW,
  1,6 / 1,0; con OSM, 2,6 / 1,4.
- A 56 m, el peor: GSW 0,073 % y OSM 0,11 %.
- Las fuentes comunes cubrían el 63,6 % de la huella.
- La app no sitúa hoy este par en el mapa: la regla no actuaría.

## Los sitios vistos a ojo

Salen de `examen/avance-r32/EXAMEN.md` y sus JSON. Los recortes están en `examen/avance-r32/<par>/recorte-*.png`.
Cuadran con las sumas de cada par, pero nadie los ha recalculado uno a uno.

- **Burguillo**, con escala: lo marcado a ≤ 60 m del agua y lejos de EMS baja de 15,9 ha a 0,2 (GSW) y 0 (OSM). Lo
  marcado sobre el agua baja de 86,9 ha a 6,8 y 0,6. Lo que queda cerca es quemado que llega a la orilla.
- **El embalse del noroeste** es el del Castro de las Cogotas, y solo sale con escala: baja de 11,2 ha a 0,4 (GSW)
  y 0 (OSM).
- **Los dos del norte**, sin escala: la Aceña baja de 8,4 ha a 0 y Valmayor, de 6,5 a 0, con las dos. Con escala no
  salen.
- **Niebla**: los rectángulos son balsas que OSM dibuja. Sin escala, F1 marca 55 y 34 px en sus ventanas. Quedan 32 y
  10 px con GSW y 22 y 0 con OSM: las parcelas oscuras de al lado, fuera del agua.
- **La Mierla**: aquí no salen 0 px. F1 marca 28,4 / 41,0 ha sobre el agua conocida (sin / con escala), casi todo en
  Alcorlo. Tras las reglas quedan de 8,6 a 10,3 ha.

## Lo que dijo la verificación

`verificacion-avance/` rehízo con código propio 34 filas: los 6 casos de los pares oficiales y 9 de las baterías, con
las dos reglas.

- **Confirmó:**
  - las pérdidas de `reglas/resumen.md` y del examen, a ±0,001 puntos;
  - que en todas las filas la cadena da la máscara de la app y la regla «identidad» da 0 cambios;
  - el beneficio sin escala en Ávila-Madrid y lo que añade GSW sin escala (6,1 ha);
  - que funciona sin red, y el coste.
- **Matizó:**
  - Con 16 direcciones a 40 m, no solo N, S, E y O, OSM llega al 0,996 % (Toledo, oficial a 10 m) y GSW al 0,73 %. A
    56 m, fuera del criterio, OSM falla (1,16–1,34 %) y GSW se queda en ≤ 0,72 %.
  - La guarda de 500 m del fuego activo no protegió nada en 31 de 34 filas (como mucho, 0,44 ha). Las reglas pasan
    porque la orilla es una parte pequeña de incendios grandes. Si el incendio fuera solo su parte junto al agua (lo
    quemado a ≤ 200 m de la zona), perderían un 2,5–6,5 % en Toledo, Huelva y las nubladas: no pasarían la puerta.
  - El registro se equivoca más de lo que dice su residuo (abajo).
  - La licencia de GSW no es CC BY 4.0 (abajo, «Qué haría falta», punto 6).
  - En Toledo (oficial a 10 m), las fuentes comunes cubrían el 59 % de la imagen. Con la huella entera, la pérdida no
    cambia.
- **No comprobó:** los sitios vistos a ojo, uno a uno, el beneficio con escala en Ávila-Madrid (lo he medido aquí, con la
  georreferencia de la app, y sale lo mismo) ni un embalse que solo tenga una de las dos fuentes.

## La georreferencia de la app (medida nueva)

El examen situó los pares contra la L2A del mismo día, que la app no tiene. `avance/app_georref.py` registra
Ávila-Madrid como lo hace el extra de situar en el mapa, contra la biblioteca de referencia, y repite la medida con esa
georreferencia. Resultado en `avance/app-georref.json`. Lo he medido en este avance; ninguna otra sesión lo ha
repetido.

- La app lo sitúa contra «Sierra Oeste 16 jul» en 2,5 s (mediana de 3), con 1456 inliers, un residuo de 10,9 m y
  12,346 m/px.
- Su georreferencia y la del examen difieren 2,1 m de mediana y 3,9 m como mucho, en 25 puntos de la imagen. La zona
  cambia el 2,0 % de sus píxeles con GSW y el 2,9 % con OSM.
- Con ella, la cadena de F1 da la máscara de la app. Las reglas pierden el 0,021 % (GSW) y el 0,029 % (OSM), lo mismo
  que en el examen. La orilla lejos de EMS queda en 7,0 y 5,2 ha, también lo mismo.
- Sin georreferencia verdadera de Ávila-Madrid no se puede medir el error absoluto. En Sierra Oeste, la verificación
  midió que el registro de la app se equivoca de 0,9 a 15,5 m, aunque su residuo diga 5–5,7 m. Queda dentro de los
  40 m probados.

## Coste

En el portátil, Ávila-Madrid a 12,346 m/px con la georreferencia de la app, mediana de 3, carga 2,4–2,5
(`avance/app-georref.json`):

| | GSW | OSM |
|---|---|---|
| Leer la capa guardada y llevarla a la rejilla de la escena | 0,56 s | 0,31 s |
| Calcular la guarda de 500 m del fuego activo (va dentro de aplicarla) | 0,39 s | 0,40 s |
| Aplicarla: la cadena del área quemada con la regla, menos sin ella (2,70 s) | +0,36 s | +0,41 s |
| **Lo que suma en total** | **~0,9 s** | **~0,7 s** |
| Lo que ocupa la capa para la huella de Ávila-Madrid (Niebla / La Mierla) | 38 KB (7 / 12 KB) | 3,0 MB (100 / 111 KB) |

- Cuadra con lo de antes. Sin escala, la verificación midió 0,55 / 0,35 s para leer y +0,45 / +0,37 s para aplicar
  (carga 4–5). Con carga 13–14, leer la capa de GSW tardó entre 1,2 y 11,6 s.
- **Dónde caería ese segundo.** Lo que tarda hoy la app con Ávila-Madrid, `wildfire analyze --external
  reference_library`, mediana de 3, carga 2,1–2,8 (`avance/cli-tiempos.json`):
  - resultado básico: 14,5 s;
  - extra de situar en el mapa (el registro y otra vez el análisis, a 12,35 m/px): 16,9 s, ya por encima de su
    presupuesto de 15 s.

  En un par sin coordenadas, la regla solo iría en ese extra: unos 17,8 s. El resultado básico no cambia. Un extra no
  se corta por tiempo: solo avisa (ADR 0008).
- A 3864 × 2564 no hay par oficial. Con el caso de La Mierla ampliado a ese tamaño: GSW 0,18 s y OSM 0,09 s
  (`reglas/resumen.md`).
- Funciona sin conexión una vez guardada la capa (verificación, con la red cortada: 0 px distintos).

## Qué haría falta para implementarlo hoy

Lo mínimo: `gsw_quitar` tal cual, solo tras situar en el mapa.

1. **La georreferencia.** Solo la da el registro, y hoy solo Ávila-Madrid se sitúa. Niebla y La Mierla, cuando
   se añadan a la biblioteca. Fuera de la biblioteca (escenario 1) no actúa: sale F1 tal
   cual.
2. **Las capas guardadas sin conexión.** GSW `max_extent` recortado a cada zona de la biblioteca, en el kit sin
   conexión, como los núcleos de población (`data/external/nucleos/`). Tiene que cubrir toda la huella del registro:
   las carpetas comunes de R32 se quedaban cortas (95 %, 68 % y 64 %). Las de los tres pares ya están bajadas, al
   100 %, en `data/external/r32-agua/examen/avance-r32/fuentes/<par>/`.
3. **El código**, en tres sitios:
   - el extra de situar en el mapa (`extras/registration.py`): tras el registro, lee la capa y la lleva a la rejilla
     de la escena (vecino más próximo, ~0,6 s), antes de volver a analizar (ADR 0009);
   - la escena común, o el contexto del detector: un campo opcional con esa máscara, como `overlay`. Es el formato
     común;
   - el detector del área quemada (`BurnedArea.detect`): antes de los trozos, quita lo marcado dentro de la zona y a
     más de 500 m del fuego activo, y el cierre no lo rellena. Son los ganchos `quitar_pixel` y `no_cerrar` de R17,
     con la guarda mancha a mancha de `ganchos_quitar_rapido`.

   No como extra aparte que quite después: la regla actúa dentro de la cadena, y quitar al final da otra máscara, sin
   medir.
4. **El orden.** `burned_area.py` lo cambia ahora el ajuste del ancla, y después la integración de
   `orilla_estricta`. Cada archivo tiene un solo escritor: esto va detrás.
5. **Las pruebas y lo que cambia**: escenas dibujadas en `test_burned_area.py` (sin capa no cambia nada; dentro de la
   zona y lejos del fuego sale; a ≤ 500 m del fuego se queda), las bases con georreferencia si tienen agua y el
   resultado precalculado de Ávila-Madrid.
6. **La atribución**: «Source: EC JRC/Google» en el mapa y la cita de Pekel et al. (2016). La licencia de GSW no es
   CC BY 4.0, sino de uso libre de Copernicus con cita (verificación). Con OSM: «© OpenStreetMap contributors», ODbL.

## Lo que no se ha comprobado todavía

- **La batería nueva de embalses, «lagos».** Se midió de 13:44 a 13:48, en el minipc (`reglas/lagos.md`). Las dos
  pasan: 0 filas por encima del 1 % de las 60 con incendio, también con la zona desplazada 20 y 40 m (N, S, E y O).
  - El peor desplazado es Odelouca: 0,17 % con GSW y 0,35 % con OSM.
  - En los incendios, quitan el 26 % (GSW) y el 34 % (OSM) de la orilla. En las sequías, el 70 % y el 58 %.
  - He comprobado que esas cifras salen de su `lagos-congeladas.jsonl`. Nadie las ha verificado todavía con código
    propio: lo hace el workflow grande. Son parciales.
- **El examen final** de los pares oficiales: está en marcha (`examen/final.py`).
- **Niebla y La Mierla con la georreferencia de la app**: no se sitúan hasta ampliar la biblioteca de referencia.
- **Los sitios vistos a ojo, uno a uno**: ver arriba.
- **Por qué una regla que solo quita puede añadir**: GSW sin escala en Ávila-Madrid, 6,1 ha.
- **Si lo que queda junto a San Juan está a ≤ 500 m del fuego activo**: 0,8–0,9 ha de orilla lejos de EMS con
  escala.
- **Un embalse que una fuente no tiene**, por ejemplo uno lleno después de 2021, que GSW no tiene. No hay ninguno en
  nuestros datos. Si falta, la regla no quita nada ahí: se pierde beneficio, no quemado.

## Preguntas abiertas

1. **¿Se implementa hoy, antes de la congelación de las 20:00?**
   - Recomiendo: sí, `gsw_quitar` solo, detrás del ajuste del ancla, si queda tiempo para probarlo y ensayarlo.
     Si no, se queda fuera y la presentación cuenta lo medido.
   - Coste: una sesión de unas 2 h (supuesto, sin medir), 38 KB en el kit y ~0,9 s en un extra que ya pasa de su
     presupuesto.
   - Riesgo: toca el archivo que cambian el ajuste del ancla y `orilla_estricta`, y el precalculado de Ávila-Madrid. Hoy solo mejora ese par: quita
     31 ha de orilla de las 32.877 ha marcadas, pero se ven en el Burguillo y en Cogotas.
2. **¿GSW u OSM?** Recomiendo GSW.
   - Más margen: ≤ 0,73 % con la zona desplazada 40 m, frente al 0,996 % de OSM, que falla a 56 m. En «lagos»,
     0,17 % frente a 0,35 %.
   - Ocupa unas 80 veces menos: 38 KB frente a 3,0 MB.
   - OSM quita algo más: en Ávila-Madrid deja 5,2 ha de orilla frente a 7,0; en los incendios de «lagos», quita el
     34 % frente al 26 %.
   - El coste de implementar es el mismo.
3. **¿Aceptas que la regla borre un incendio pequeño dentro del vaso de un embalse?** La guarda de 500 m casi nunca
   actúa.
   - Recomiendo aceptarlo y contarlo como límite: en los pares oficiales pierde ≤ 0,03 %.
   - La otra opción, pasar esos píxeles a «posible» en vez de quitarlos, no borra ese incendio, pero la orilla
     seguiría viéndose, como posible. No está congelada ni medida en los pares.
4. **¿Esperas a que se verifique «lagos» para subirlo a `main`?** Recomiendo decidir ya y subirlo solo si esa
   verificación no cambia el veredicto. No cuesta nada ahora.

## Decidido (dime si lo cambio)

- Medí las reglas con la georreferencia de la app y el tiempo de la app con Ávila-Madrid, porque lo que decide si
  se implementa es lo que haría la app, no el registro del examen.
- Las tablas van en modo «sola», porque `orilla_estricta` aún no está en la app; lo de OE va en una línea.
- Mis archivos van en `avance/`. No toqué nada congelado ni nada de otros agentes, ni git. Los análisis de la CLI
  quedaron en `data/external/r32-agua/avance/` (solo `analysis.json`, 65 MB).
