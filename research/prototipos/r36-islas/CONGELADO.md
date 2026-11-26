# R36: lo congelado antes de medir fuera de muestra

Congelado el **15 oct 2026 a las 18:05**, con solo los tres pares oficiales medidos con la app tal cual (sin
ninguna regla nueva). Nada de esto se ajusta después.

## Las propuestas

- **P1, las islas en cifras.** Sin tocar la detección. Las islas de la app son lo que encierra la línea del
  perímetro, con todos sus huecos rellenos, y la máscara del área quemada no marca (`dentro & ~app`, en los
  píxeles válidos). La app daría tres cifras: hectáreas quemadas (la máscara, como hoy), hectáreas dentro del
  perímetro y las islas («N islas de 1 ha o más, X ha»).
- **P2, solo las islas confirmadas.** Las de P1 con vegetación sana: NBR ≥ +0,1, el espejo del umbral de
  quemado de la app (−0,1). Lo de en medio (−0,1 ≤ NBR < +0,1) va como «sin confirmar». Ningún umbral sale de
  los pares oficiales: +0,1 es el −0,1 de F0 cambiado de signo.

## Los casos fuera de muestra

Elegidos antes de mirarlos, por tener EMS con huecos y escena en este PC:

1. **Fermoselle (Zamora), 1 ago 2026**, Sentinel-2B (`data/external/sentinel2/ensayo-fermoselle-2026/2026-08-01_S2B`,
   render PNG lineal a 20 m) frente a **EMSR908 `AOI01_GRA_M0`** (SPOT-6/7, 31 jul, 11:20). Otro incendio y
   otra zona.
2. **Sierra Oeste, 24 jul 2026** (`data/external/casos/sierra-oeste-2026-07-24/png-lineal`, 20 m) frente a
   **EMSR900 `AOI03_DEL_M0`** (24 jul). El mismo incendio que Ávila-Madrid, pero otra fecha y otra
   delineación de EMS.

Cada uno con la escala real (20 m/px), con la supuesta de `main` (60 m/px) y con la supuesta que se adoptó después
(20 m/px supuestos).

## Cómo se cuenta

Por caso, los que fallan, no la media. P1 o P2 fallan en un caso si **menos de la mitad** de las hectáreas de
islas que dan está sin quemar según EMS (precisión < 0,5), o si dan **menos de la mitad** de las hectáreas de
islas de EMS (cobertura < 0,5).

## P3, congelada a las 18:07, después de ver Fermoselle

Fermoselle ya estaba medido (la app de hoy, P1 y P2) cuando se escribió P3: allí P1 y P2 fallan por cobertura, y
lo que tapa las islas es el cierre de 40 m y el nivel «posible». Por eso **Fermoselle no cuenta como fuera de
muestra para P3**: solo Sierra Oeste 24 jul, que aún no se ha medido.

- **P3, el cierre no rellena lo verde.** El `cierre_40m` no añade los píxeles con NBR ≥ +0,1 (el mismo
  umbral de P2). Se simula quitando de la máscara de la app lo que añade el cierre con NBR ≥ +0,1; las islas
  se cuentan como en P2.
- **Regla del 1 %**: P3 no puede quitar más del 1 % del quemado de EMS que la app ya marca.

## P4, congelada a las 18:10, después de ver la app de hoy en los cinco casos

La propone el encargo («con la escena previa del registro, el dNBR»). Se escribe después de ver la app de hoy,
P1, P2 y P3 en los dos casos de fuera, así que **para P4 no queda ningún caso sin ver**: su medida es una
indicación, no una prueba fuera de muestra.

- **P4, las islas son lo que no cambió.** Con una L2A anterior al incendio llevada a la rejilla del caso
  (bilineal; sin las nubes ni sus sombras de su SCL), dNBR = NBR antes − NBR ahora. Una isla es lo que está
  dentro de la línea (con sus huecos rellenos) y tiene dNBR < 0,1, el límite de «sin quemar» de Key y Benson
  (2006). La máscara de P4 es la de la app sin esos píxeles. Ningún umbral sale de nuestros datos.
- Las escenas previas que hay en este PC: Sierra Oeste 16 jul (20 m) para Ávila-Madrid y para Sierra Oeste
  24 jul; La Mierla 6 jul (60 m); Niebla 5 ago (60 m); Fermoselle 27 jul (60 m).
- **Regla del 1 %**: como P3.

## Dos incendios más, sin ver, congelados a las 18:12

De la batería de R35 (`data/external/r35/bateria/`): JPEG de 2500 × 1546 px con los renders por defecto de
Copernicus Browser, como los pares oficiales, y su encuadre verdadero (`verdad.json`, EPSG:3857). Son los dos con
EMS en este PC y una delineación del mismo día. Nadie los ha medido para R36. Son **fuera de muestra para P1, P2 y
P3** (P4 no: no hay escena previa en este PC).

| Caso | Imagen | Quemado de EMS | Islas seguras si tampoco arden en |
|---|---|---|---|
| `effis-561098-12m` y `-24m`, Los Gallardos (Almería) | S2A, 10 jul, 11:01 | EMSR892 `AOI01_DEL_M0` (Sentinel-2, 10 jul, 10:50: la misma pasada) | `AOI01_DEL_M1` (WorldView-3, 11 jul) |
| `effis-570518-12m` y `-24m`, Nules (Castellón) | S2C, 28 jul, 11:00 | EMSR905 `AOI01_DEL_M2` (SPOT-6/7, 28 jul, 10:54) | `AOI01_DEL_M3` (29 jul) |

Escalas: la real (la de `verdad.json`), la supuesta de `main` (60 m/px) y la supuesta que se adoptó después (20 m/px).
Mismo criterio de fallo que arriba.

## La referencia, corregida a las 18:37 tras la revisión

La revisión de código del commit `4356cdb6` encontró que las islas de EMS no se medían como dice el encargo:

- se rasterizaba EMS a media celda (k = 2), no a celdas de ≤ 5 m como `r09_ref`;
- las islas salían de rellenar los huecos del ráster, y un pasillo de un píxel sin quemar unía una isla grande al
  exterior. Con k = 3, la «isla de 976 ha» de Ávila-Madrid se partía.

Desde las 18:37 las islas son **los huecos de los polígonos de EMS, unidos antes, en vectorial**, llevados a la
rejilla como el quemado, con el k de `r09_ref`. Los huecos que arden en el producto siguiente («inciertas») no
cuentan ni como isla ni como perímetro. **Las propuestas, los casos y el criterio de fallo no cambian**: se repiten
todas las medidas con la referencia nueva, y las cifras del entregable son las de esta repetición.

Las horas de este archivo las escribió la sesión con `date`. El archivo no se subió a `main` antes de medir: git
no comprueba el orden.
