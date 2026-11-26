# Criterio de selección de la batería de embalses (R32 y R33)

Escrito el 15 oct 2026 a las 11:40 (CEST), antes de buscar candidatos y sin ejecutar la cadena de detección.
No se cambia después: lo que no lo cumple se descarta con su motivo en ELECCION.md.

## Incendios junto a embalses (al menos 4, como mucho 6)

- **I1. Referencia sin cuenta.** Delineación de Copernicus EMS rapid mapping (`observedEventA` de un producto
  DEL) o perímetro de EFFIS (`ms:modis.ba.poly`). Si hay las dos, EMS.
- **I2. Cerca del vaso.** Distancia del perímetro de referencia al embalse o lago ≤ 300 m, medida con código en
  UTM. El embalse es el polígono de OSM (`natural=water` con `water=reservoir|lake`, que dibuja el vaso lleno).
- **I3. Llega a la orilla.** «Misma orilla»: hay ≥ 2 ha de quemado de referencia a ≤ 60 m del polígono del
  embalse (la banda «orilla y vaso» del criterio de R32). Al menos 2 sitios lo cumplen.
- **I4. Vaso al descubierto.** En la escena, parte del polígono del embalse no es agua según la SCL de L2A
  (clase 6): se apunta el porcentaje. Se prefiere ≥ 10 %.
- **I5. Escena posterior.** Sentinel-2 L2A (Earth Search, `sentinel-2-c1-l2a`, sin cuenta), de la fecha de la
  referencia (imagen de EMS, o fin del incendio en EFFIS) a 20 días después. Se toma la primera que pasa I6.
- **I6. Nubes.** < 10 % de la caja con SCL nube o sombra (clases 3, 8, 9, 10), y < 5 % sin dato, medido
  leyendo la SCL de la caja. Una sola tesela o una sola pasada (mismo día y órbita) cubre la caja.
- **I7. Fuera de muestra.** La caja no corta ninguna caja de Sierra Oeste, Tres Cantos, R16, R22, R25 (con
  sus reservas), R28 ni las nubladas de R30/R31.
- **I8. Caja** de 20 a 30 km de lado con el embalse y el incendio (o la parte del incendio junto al embalse).
- **Orden** si sobran: más quemado a ≤ 60 m del embalse; EMS antes que EFFIS; embalses, años y paisajes
  distintos; menos nubes; escena más cercana al incendio. España o Portugal antes que otro sitio.

## Sequía sin incendio (al menos 3, como mucho 4)

- **S1. Lecho al descubierto.** ≥ 20 % del polígono OSM del embalse no es agua según la SCL de la escena.
- **S2. Sin incendio ese año.** Ningún perímetro de EFFIS (`modis.ba.poly`) en la caja con fecha de ese año
  hasta la escena. Los del año anterior se apuntan.
- **S3. Nubes** como en I6.
- **S4. Verano o principio de otoño** (jul a oct) de un año seco (2022 a 2026).
- **S5. Fuera de muestra** como en I7 (Buendía ya está en R22).
- **S6. Caja** de 20 a 30 km de lado con el embalse.
- **Orden** si sobran: cuencas y regiones distintas; más lecho al descubierto; menos nubes.

## Lo que no se hace al elegir

- No se ejecuta la cadena de detección (`cadena`, `BurnedArea.detect`) ni se mira ninguna salida suya.
- Se miran solo catálogos, perímetros, la SCL de L2A y, si hace falta, miniaturas.

## Enmienda de las 11:46, antes de medir ningún candidato

Overpass (OSM) no responde (502 y 500 en tres servidores a las 11:40). El polígono del embalse de I2, I3, I4 y
S1 pasa a ser **GSW `occurrence` > 0** (la máxima extensión del agua de 1984 a 2021, que es el vaso), en trozos
conexos de ≥ 25 ha, leído por ventanas de la tesela de 10°. Los umbrales no cambian.

## Enmienda de las 12:21, antes de medir ningún candidato nuevo (solo endurece o concreta)

- **I7 y S5 añaden las zonas oficiales** que llegaron a las 11:50: no entra ninguna caja que corte la de
  Ávila-Madrid (de la Sierra Oeste a Barajas, con margen: −5,10 a −3,35 E, 39,95 a 41,00 N), ni a menos de 30 km
  de La Mierla (su caja de R25 más 30 km) ni de Niebla (Huelva).
- **El vaso** es GSW `occurrence` de 1 a 100 (el 255 es «sin dato»), también cuando la caja cruza dos teselas.
- **Referencia de antes de 2023.** La API pública de EMS solo sirve desde EMSR656 (marzo de 2023; las anteriores
  piden cuenta). Los incendios de antes salen de EFFIS (I1 ya lo permite), buscados en las pistas del encargo.
- **S4, la fecha de la escena de sequía**: la última pasada que cumple S3 entre el 15 ago y el 15 oct de ese año,
  cuando los embalses están más bajos. No se elige la pasada por su lecho al descubierto.
- La comprobación de las escenas y de las referencias se hace desde el minipc (internet rápido).
