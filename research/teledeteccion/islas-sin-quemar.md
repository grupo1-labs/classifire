# Las islas que se salvan dentro del incendio (R36)

R36. Investigación del 15 oct 2026, de 17:58 a 19:00, en el PC de desarrollo. Las cifras son de `main` en `3dea903c`, con los trozos sueltos ya dentro y sin los cuatro cambios de la cadena que faltaban. Prototipo, resultados y capturas en [`research/prototipos/r36-islas/`](../prototipos/r36-islas/). Lo congelado antes de medir, con su hora, en [`CONGELADO.md`](../prototipos/r36-islas/CONGELADO.md).

**Isla**: una zona sin quemar dentro del perímetro exterior del incendio. Aquí, un hueco de los polígonos de área quemada de Copernicus EMS.

## Para el jurado, en 30 s

> Las hectáreas que damos son las quemadas, no las que encierra la línea: salen de lo que el detector marca como quemado. En los tres pares oficiales, el detector deja sin marcar entre el **58 y el 81 % del área de las islas** de EMS. La línea del perímetro sí rellena los huecos de menos de 50 ha, porque es para el comunicado.
>
> Pero no separamos las islas a propósito: salen porque el detector es prudente y solo ve el 68–77 % del quemado de EMS. En otros tres casos, donde ve el 89 % o más del quemado, deja sin marcar solo el 26–47 % de las islas. Por eso hoy no damos una cifra de islas («N islas, X ha»). Probamos cuatro reglas, congeladas antes de medirlas y sin ajustar nada a mano. Las tres que pudimos medir en incendios que no habíamos visto fallan en todos o casi todos. La que más promete es comparar con la imagen de antes del incendio (dNBR).

De dónde sale cada cifra, a la escala real:

- **«58–81 %»**: la tabla de §2 (58 % Ávila-Madrid, 81 % La Mierla, 76 % Niebla).
- **«68–77 %»**: el recall del quemado de EMS en los tres pares oficiales.
- **«26–47 %»**: Sierra Oeste, Fermoselle y Los Gallardos.
- **«Fallan»**: §4. P1 falla en 16 de 18 medidas (6 casos nuevos × 3 escalas), P2 en 18 de 18 y P3 en 15 de 15.

## 1. Lo que se ve

Tres paneles:

1. la True Color;
2. EMS: el quemado en rojo y las islas en verde;
3. la app: lo que marca como quemado en rojo, lo que añade el cierre de 40 m en amarillo, la línea del perímetro en blanco y el borde de las islas de EMS en verde.

Es la ventana con más mezcla de quemado y de islas, a la escala real.

**La Mierla.** La isla grande de EMS, de cultivos y pasto verde, queda sin marcar. La línea la rodea y la deja fuera: tiene más de 50 ha. Las pequeñas del borde se las comen el cierre (amarillo) y el nivel «posible».

![La Mierla: la isla grande, sin marcar y fuera de la línea](../prototipos/r36-islas/recortes/la-mierla-guadalajara@reg.jpg)

**Ávila-Madrid**, bajo el humo y junto al embalse. Algunas islas pequeñas quedan sin marcar y otras caen dentro del rojo o del amarillo. Bajo el humo, la app deja sin marcar quemado que EMS sí ve. Eso no es una isla.

![Ávila-Madrid](../prototipos/r36-islas/recortes/madrid-avila@reg.jpg)

**Niebla.** Lo mismo: bajo el humo queda en gris lo que EMS da como quemado. Las islas de EMS, en verde, están en parte bajo el cierre.

![Niebla: lo que no marcamos bajo el humo no es isla](../prototipos/r36-islas/recortes/niebla-huelva@reg.jpg)

**Nules (Castellón), un incendio que no habíamos visto** (JPEG de 12 m de la batería de R35). Las islas quedan casi todas sin marcar, pero la app solo ve el 66 % del quemado.

![Nules, fuera de muestra](../prototipos/r36-islas/recortes/effis-570518-12m@reg.jpg)

## 2. Lo que hace hoy la app

**Cómo se midió** ([`islas.py`](../prototipos/r36-islas/islas.py)):

- **La referencia**, la del encargo:
  - Ávila-Madrid: EMSR900 `AOI02_DEL_M2` + `AOI03_DEL_M2`, del 26 jul, solo en la zona que analizó EMS.
  - La Mierla: EMSR898 `AOI01_DEL_M1`, de la misma pasada que la imagen.
  - Niebla: EMSR913 `AOI01_DEL_M0`, del 8 ago a las 06:43. La imagen es de las 11:20.
  - Estas activaciones no traen gradación «sin daño visible»: las islas son los huecos.
- **Las islas** son los huecos de los polígonos de EMS, unidos antes, en vectorial. Se llevan a la rejilla como el quemado, igual que `r09_ref`: la fracción en celdas de ≤ 5 m, y cuentan si es ≥ 0,5.
- **Donde hay un producto de EMS posterior** (Niebla, Los Gallardos y Nules), una isla cuenta solo si tampoco arde en él. Los huecos que sí arden después («inciertos»: 198 ha en Niebla) no cuentan ni como isla ni como perímetro.
- **La georreferencia** de cada par es la del registro de R32 (`r32-agua-externa/examen/<par>/registro.json`). Las hectáreas van con el píxel real del registro, sea cual sea la escala del análisis.
- **La app**: el registro de detectores de `main`, con las mismas funciones que la CLI. Para cada píxel de isla marcado se apunta quién lo marca: lo que añade el cierre (`gap_filled`) o el nivel del píxel. La línea sale de `fire_perimeter`.
- **Tres escalas**:
  - la real: 12,3 m en Ávila-Madrid, 24,3 m en La Mierla y 12,8 m en Niebla;
  - la supuesta de `main`, 60 m/px;
  - la de 20 m/px supuestos, la que se adoptó después, simulada cambiando `scene.ASSUMED_SCALE_M`.

**Escala real.** Las otras dos escalas, y todas las columnas, en [`tablas.md`](../prototipos/r36-islas/tablas.md).

| Par oficial | Quemado de EMS | Islas de EMS | La app marca | Recall del quemado | Error frente al quemado de EMS (sin islas) | Error frente al perímetro de EMS (con islas) | Islas que deja sin marcar | De lo que deja sin marcar dentro de EMS, es isla |
|---|---|---|---|---|---|---|---|---|
| Ávila-Madrid | 17 540 ha | 1 539 ha (4 372) | 15 016 ha | 0,77 | −14 % | −21 % | 58 % | 18 % |
| La Mierla | 26 839 ha | 4 653 ha (3 348) | 19 980 ha | 0,70 | −26 % | −37 % | 81 % | 32 % |
| Niebla | 3 306 ha | 174 ha (587) | 2 840 ha | 0,68 | −14 % | −18 % | 76 % | 11 % |

- **Las hectáreas de la cabecera son las quemadas.** Están más cerca del quemado neto de EMS (−14 a −26 %) que del área de su perímetro (−18 a −37 %). Lo que falta es omisión: humo y quemado de poca severidad.
- **Lo que no marcamos dentro del perímetro de EMS es, sobre todo, quemado que no vemos.** Solo el 11–32 % es isla.
- **La línea encierra mucho más que la máscara**:

  | Par | Encierra la línea | Marca la máscara | Islas de EMS sin marcar dentro de la línea |
  |---|---|---|---|
  | Ávila-Madrid | 22 664 ha | 15 016 ha | 825 ha |
  | La Mierla | 24 367 ha | 19 980 ha | 1 412 ha |
  | Niebla | 4 130 ha | 2 840 ha | 79 ha |

  Quien tome el área del polígono de la línea como hectáreas quemadas contaría esas islas.
- **Con la escala supuesta de `main`** (60 m/px) queda sin marcar más isla: el 77 %, el 88 % y el 81 %. El cierre de 40 m se queda en 1 px. Con la de f1/39 (20 m/px) sale el 69 %, el 81 % y el 79 %.

**Fuera de muestra no se sostiene.** La app no separa las islas: deja de marcarlas cuando es prudente con todo. Así salen los seis casos de fuera, a la escala real:

| Caso | Recall del quemado de EMS | Islas que deja sin marcar | Error frente al quemado de EMS |
|---|---|---|---|
| Fermoselle (Zamora), 1 ago, PNG de 20 m | 0,98 | 28 % | +14 % |
| Los Gallardos (Almería), JPEG de 12 m | 0,96 | 47 % | +13 % |
| Los Gallardos, JPEG de 24 m | 0,96 | 33 % | +13 % |
| Sierra Oeste, 24 jul, PNG de 20 m | 0,89 | 26 % | +4 % |
| Nules (Castellón), JPEG de 12 m | 0,66 | 80 % | −30 % |
| Nules, JPEG de 24 m | 0,61 | 78 % | −35 % |

Donde la app ve el 89 % del quemado o más, deja sin marcar el 26–47 % de las islas. Donde ve el 77 % o menos (los tres oficiales y Nules), el 58–81 %.

## 3. Dónde se pierden las islas

A la escala real, de las hectáreas de isla que la app marca como quemadas:

| Caso | Isla marcada | Por el cierre de 40 m | Por el nivel «posible» o «bajo» (NBR de −0,25 a −0,1) | Por el nivel «probable» (NBR < −0,25) |
|---|---|---|---|---|
| Ávila-Madrid | 641 ha | 50 % | 47 % | 3 % |
| La Mierla | 873 ha | 50 % | 48 % | 2 % |
| Niebla | 41 ha | 26 % | 62 % | 12 % |
| Sierra Oeste 24 jul | 420 ha | 33 % | 65 % | 2 % |
| Fermoselle | 93 ha | 48 % | 51 % | 1 % |
| Los Gallardos, 12 m | 35 ha | 45 % | 50 % | 5 % |
| Nules, 12 m | 73 ha | 73 % | 27 % | 1 % |

- **El umbral del NBR (−0,1)** es lo que deja entrar el nivel «posible», y ese nivel marca casi la mitad de la isla perdida. Son píxeles con NBR entre −0,25 y −0,1: quemado leve, pasto seco o suelo. Una isla de EMS, además, puede tener sotobosque quemado bajo copas verdes. El nivel «bajo», el de los trozos sueltos, apenas pesa.
- **El nivel «probable»** marca muy poca isla: un 1–5 %, salvo el 12 % de Niebla.
- **El `cierre_40m`** marca la otra mitad. Rellena los huecos de menos de unos 80 m de ancho, y pesa más en las islas pequeñas. En Ávila-Madrid se come 170 ha de las de < 1 ha y 112 de las de 1–10 ha (tabla por tamaño en [`tablas.md`](../prototipos/r36-islas/tablas.md)).
- **La cercanía al incendio principal y el carbón** no marcan nunca una isla: solo quitan trozos.
- **El perímetro** no cambia las hectáreas, que salen de la máscara. Su línea rellena los huecos de menos de 50 ha. Con la escala supuesta de 60 m/px, esos 50 ha son 139 px: unas 2 ha reales en Ávila-Madrid y Niebla, y 8 ha en La Mierla. La línea solo tapa las islas de hasta ese tamaño.

Por tamaño (escala real), la parte del área de isla que la app deja sin marcar:

| Par | < 1 ha | 1–10 ha | 10–50 ha | ≥ 50 ha |
|---|---|---|---|---|
| Ávila-Madrid | 32 % (4 125 islas) | 64 % (227) | 83 % (19) | 73 % (1) |
| La Mierla | 40 % (3 044) | 73 % (261) | 86 % (30) | 90 % (13) |
| Niebla | 82 % (553) | 85 % (32) | 43 % (2) | — |

## 4. Las propuestas, medidas fuera de muestra

Se congelaron antes de medirlas, con su hora ([`CONGELADO.md`](../prototipos/r36-islas/CONGELADO.md)). Ningún umbral sale de los pares oficiales:

- **P1, las islas en cifras** (18:05). Una isla es lo que la línea encierra, con todos sus huecos rellenos, y la máscara no marca. La app daría tres cifras: las hectáreas quemadas, las de dentro del perímetro y «N islas de 1 ha o más, X ha». No toca la detección.
- **P2, solo las confirmadas** (18:05): de P1, lo de vegetación sana, con NBR ≥ +0,1. Es el −0,1 de F0 cambiado de signo, y ese −0,1 se fijó con el 24 jul (R05).
- **P3, el cierre no rellena lo verde** (18:07). El `cierre_40m` no añade los píxeles con NBR ≥ +0,1. Las islas se cuentan como en P2.
- **P4, lo que no cambió** (18:10). Con una L2A anterior al incendio, una isla es lo que la línea encierra y tiene dNBR < 0,1, el límite de «sin quemar» de Key y Benson (2006). La máscara de P4 es la de la app sin esas islas.

**Cuándo falla una regla en un caso**: si menos de la mitad de lo que da como isla está sin quemar según EMS (precisión < 0,5), o si da menos de la mitad del área de islas de EMS (cobertura < 0,5). Se cuentan los casos que fallan, no la media.

**Los casos de fuera:**

- **Para P1 y P2**, seis casos de tres incendios nuevos y de Sierra Oeste:
  - Fermoselle, 1 ago: PNG de 20 m, frente a EMSR908 `AOI01_GRA_M0` (SPOT-6/7, 31 jul).
  - Los Gallardos y Nules, de la batería de R35, a 12 y a 24 m. Son JPEG como los oficiales. Los Gallardos va frente a EMSR892 `AOI01_DEL_M0`, de la misma pasada; Nules, frente a EMSR905 `AOI01_DEL_M2`, un SPOT de 6 min antes.
  - Sierra Oeste, 24 jul: PNG de 20 m, frente a EMSR900 `AOI03_DEL_M0`. Es el mismo incendio que Ávila-Madrid, y el 24 jul es en muestra para la app: R05 fijó sus umbrales con él.
- **Para P3**, cinco: Fermoselle ya estaba medido cuando se congeló.
- **Para P4**, ninguno sin ver: sus cifras son solo una indicación.

En cada celda: hectáreas de islas que da · precisión (sin quemar según EMS, el criterio congelado) · la parte que es isla de EMS · cobertura. Es la escala real; las otras dos, en [`tablas.md`](../prototipos/r36-islas/tablas.md).

| Caso | Islas de EMS | P1 | P2 | P3 | P4 |
|---|---|---|---|---|---|
| Sierra Oeste 24 jul | 569 ha | 2 052 · 68 % · 6 % · 23 % ✗ | 879 · 72 % · 8 % · 12 % ✗ | 1 003 · 68 % · 9 % · 16 % ✗ | 1 199 · 98 % · 15 % · 31 % ✗ |
| Fermoselle | 130 ha | 97 · 95 % · 34 % · 25 % ✗ | 27 · 98 % · 33 % · 7 % ✗ | (ya visto) 33 · 94 % · 42 % · 10 % ✗ | 160 · 99 % · 42 % · 52 % ✓ |
| Los Gallardos, 12 m | 65 ha | 508 · 86 % · 6 % · 46 % ✗ | 6 · 96 % · 7 % · 1 % ✗ | 6 · 96 % · 8 % · 1 % ✗ | sin escena previa |
| Los Gallardos, 24 m | 62 ha | 441 · 86 % · 5 % · 33 % ✗ | 4 · 100 % · 0 % · 0 % ✗ | 4 · 100 % · 0 % · 0 % ✗ | sin escena previa |
| Nules, 12 m | 362 ha | 1 968 · 48 % · 13 % · 70 % ✗ | 677 · 72 % · 24 % · 45 % ✗ | 684 · 72 % · 24 % · 46 % ✗ | sin escena previa |
| Nules, 24 m | 346 ha | 1 402 · 45 % · 14 % · 56 % ✗ | 310 · 78 % · 33 % · 29 % ✗ | 315 · 78 % · 33 % · 30 % ✗ | sin escena previa |
| **Fallan** | | **6 de 6** | **6 de 6** | **5 de 5** | 1 de 2, ya vistos |

Con 20 m y con 60 m supuestos, P1 falla en 5 de 6, P2 en 6 de 6 y P3 en 5 de 5. El recuento sale de `tabla.py`.

- **P1 da de más.** Cuenta como isla todo lo que no vemos dentro de la línea: el quemado bajo el humo o de poca severidad, y lo que la línea encierra fuera del perímetro de EMS. En Sierra Oeste da 2 052 ha, y solo el 6 % es isla de EMS.
- **P2 y P3 aciertan casi siempre que algo no está quemado, pero dan poco.** Con NBR ≥ +0,1 se quedan fuera las islas de pasto o de matorral seco, que en verano tienen un NBR cercano a 0. Y la mayor parte de lo que dan cae fuera del perímetro de EMS.
- **P3 cuesta poco y casi no cambia nada.** Pierde como mucho el 0,96 % del quemado de EMS que la app acierta (en Sierra Oeste), dentro de la regla del 1 %. Las islas sin marcar suben del 26 al 30 % en Sierra Oeste y del 28 al 32 % en Fermoselle.
- **P4 es la única que limpia la máscara.** En los dos casos de fuera, que ya se habían visto, el error frente a EMS baja mucho. Como cifra de islas solo pasa en Fermoselle. En la máscara, a la escala real:

  | Caso | Escena previa | Quita | Error frente al quemado de EMS | Islas sin marcar | Quemado acertado perdido |
  |---|---|---|---|---|---|
  | Sierra Oeste 24 jul | 16 jul, 20 m | 401 ha | +4 % → −1 % | 26 % → 49 % | 0,19 % |
  | Fermoselle | 27 jul, 60 m | 84 ha | +14 % → +5 % | 28 % → 61 % | 0,16 % |
  | Ávila-Madrid | 16 jul, 20 m | 230 ha | −14 % → −16 % | 58 % → 62 % | 0,47 % |
  | La Mierla | 6 jul, 60 m | 429 ha | −26 % → −27 % | 81 % → 85 % | **0,99 %**, y 1,00 % con 20 m supuestos: en el límite de la regla del 1 % |
  | Niebla | 5 ago, 60 m | 42 ha | −14 % → −15 % | 76 % → 87 % | 0,37 % |

**Lo que cuesta cada una:**

- **P1 y P2**: rellenar los huecos de la línea y contar sobre las máscaras que ya hay. La línea tarda de 0,02 a 0,25 s a la escala real (0,25 s en Ávila-Madrid); lo demás no se ha medido aparte. Hace falta un campo nuevo en el contrato del análisis (la API) y una línea en el panel.
- **P3**: una condición más en el `cierre_40m`, en `burned_area.py`, que hoy está en curso.
- **P4** necesita una L2A del sitio anterior al incendio:
  - solo la hay en el escenario 2, y solo si la biblioteca la trae;
  - hoy la trae a 60 m en La Mierla, Niebla y Fermoselle;
  - hay que llevarla a la rejilla de la imagen, y ese tiempo no se ha medido.

## 5. Qué recomendamos

1. **Hoy, ningún cambio en la detección.** Ninguna regla pasa fuera de muestra. P3, la única que cabe en F1, apenas cambia nada. Ninguna se propone para F1.
2. **En la demo y en la defensa, la respuesta de arriba.** Se enseña una isla, por ejemplo la grande de La Mierla, y se dice lo que hace la línea. Si preguntan por una aseguradora: las hectáreas quemadas salen de la máscara, que lleva sus huecos. En el precálculo de La Mierla de la web, los contornos del área quemada traen 3 749 huecos. Los de la línea solo guardan los de 50 ha o más.
3. **Después de la final, P4 con una batería de verdad.** Hacen falta incendios nuevos con EMS del mismo día y su L2A previa a 20 m. Las de R35 sirven, bajando la previa con `scripts/descargar_escenas.py`. Es lo único que mejora a la vez las islas y la sobra.

## 6. Límites

- **Las islas más pequeñas que el píxel.** EMS delinea con imágenes de muy alta resolución (Legion, SPOT, WorldView) y saca miles de huecos: 4 125 islas de menos de 1 ha en Ávila-Madrid. La B12 y la B8A de Sentinel-2 son de 20 m. Una isla de menos de unas 0,2 ha (5 píxeles de 20 m) no se puede ver, y el JPEG de 12 m no añade detalle: solo remuestrea.
- **Cada producto de EMS cuenta las islas a su manera.** En Niebla, M0 trae 3 900 huecos y M1, un día después, 343. Una cifra de «N islas» sin tamaño mínimo no significa nada; si algún día se da, que sea de 1 ha o más.
- **El humo** tapa quemado, que queda sin marcar dentro del perímetro y parece isla. Es lo que más estropea P1 en Niebla, La Mierla y Ávila-Madrid.
- **Lo que EMS no ve.** Bajo copas verdes puede haber sotobosque quemado: EMS lo da como isla y el NBR baja algo. Parte de las islas que marcamos como «posible» puede ser eso, y aquí cuenta como error nuestro.
- **El momento.** Niebla tiene EMS de 4,5 h antes de la imagen. Nules, de 6 min antes, y Los Gallardos, de la misma pasada. Fermoselle es del día anterior y no tiene producto posterior: sus islas no se han comprobado. Donde hay un producto posterior, una isla cuenta solo si sigue sin quemar en él.
- **Pocos casos nuevos.** Hay dos incendios sin ver (Los Gallardos y Nules) a dos escalas, Fermoselle, y Sierra Oeste, que es en muestra para los umbrales de la app. P4 no se ha medido en ningún caso sin ver. No se usaron las baterías de R16, R25, R32 ni R33, ni se pidieron casos nuevos: la de R35 estaba en este PC y es JPEG como los oficiales.
- **No se probaron dos ejemplos del encargo**:
  - el NDVI, porque P2 usa el NBR, que es lo que la app ya calcula, y un umbral de NDVI habría que sacarlo de algún sitio;
  - un cierre que no tape las islas grandes, porque el `cierre_40m` solo rellena huecos de menos de unos 80 m de ancho, y la línea no cambia las hectáreas.
- **El registro de R32** tiene un residuo de 6,9 a 9,3 m, menos de un píxel. El error real de la georreferencia no se ha medido aquí.
- **Las horas de [`CONGELADO.md`](../prototipos/r36-islas/CONGELADO.md)** las escribió la sesión con `date`. El archivo se subió con los resultados, así que git no comprueba el orden.
- **La referencia se corrigió a las 18:37** tras la revisión de código: antes se rasterizaba EMS a media celda y las islas salían de rellenar huecos en el ráster. La primera versión de este archivo (commit `4356cdb6`) daba un 74–86 % en vez del 58–81 %. Las propuestas y el criterio no cambiaron, y todo se repitió.
- **La cadena de F1 está cambiando esta tarde.** Estas cifras son de `3dea903c`. Se repiten con `islas.py medir <caso> <escala>`, de 4 a 50 s por caso (Ávila-Madrid, 32–48 s), y con `tabla.py`.

## Decidido (dime si lo cambio)

- **Las islas son los huecos de los polígonos de EMS**, unidos antes, en vectorial y dentro de su zona analizada. Estas activaciones no traen gradación «sin daño visible».
- **Donde hay un producto de EMS posterior**, una isla cuenta solo si tampoco arde en él. Las inciertas no cuentan ni como isla ni como perímetro.
- **El criterio de fallo** (precisión o cobertura < 0,5) se fijó con P1 y P2, antes de medir fuera. La precisión estricta (la parte que es isla de EMS) se añadió después, solo como información.
- **Los casos de fuera** son los que tenían EMS con huecos y escena en este PC: no se bajó nada. Los de R35 son JPEG como los oficiales, lo más parecido a una imagen nueva de la prueba en vivo.
