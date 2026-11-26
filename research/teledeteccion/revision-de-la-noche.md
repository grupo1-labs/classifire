# Revisión de la noche (R26)

R26. Revisión adversarial de R16–R23 y R25, hecha la noche del 14 al 15 oct 2026 en el minipc, sin nadie delante y a la vez que R24. [Prototipo y comprobaciones](../prototipos/r26-revision/).

## En corto

**Las cifras de la noche se reproducen, pero ninguna regla que borra aguanta todas las pruebas.** Cada una cumple el 1 % en Sierra Oeste, que es casi su muestra; fallan juntas, en un incendio joven, en uno de quemado leve, con otro render o con una sombra de nube. Recomendación para el jueves: ninguna regla que borra; como mucho, atenuar (pregunta 5 del ticket).

- **Lo que aguanta.** Las cifras clave de R16–R23 salen iguales con un arnés propio y las reglas copiadas tal cual; las peores de R20 (0,57 %) y R22 (0,53 %), exactas (§2). Ninguna regla del escenario 1 lee EMS, EFFIS ni WorldCover.
- **Juntas no cumplen** (T1). En serie, R17, R19, R20, R22 y R18 pierden hasta el **1,44 %** fuera de muestra (2 ago, JPEG sin escala) y pasan del 1 % en 4 de 28 casos. El presupuesto del 1 % es uno para todo lo que entre en F1.
- **Un incendio joven las rompe** (T2). El 23 jul, la única fecha con EMS del mismo día que nadie usó, sin fuego activo: R20 pierde el **4,0 %**, R22 el **2,3 %** y R16 y R18 el 1,3 %. Quitan un lóbulo de quemado leve dentro de EMS.
- **Un incendio de quemado leve las rompe más** (T7). En los 8 incendios de R16 todas cumplen en 6; en Trancoso, R18 pierde hasta el **13 %**, R20 el **12 %** y `trozos_claros` de R25 el **17 %**. En Tenerife (EMS grueso), R19 el 58 % y R22 el 29 %. R17 pierde el 1,44 % en Aragón porque toma por agua sombras de nube y ceniza muy negra.
- **Con otro render algunas dejan de actuar** (T4). Con ganancia 2,0 en vez de 2,5, R19 y R22 casi no quitan nada y R17 pierde 4 veces más.
- **El «fuera de muestra» de Sierra Oeste no valida** (T3). Es el mismo incendio unos días después, y R17, R18, R19 y R22 eligieron umbrales mirándolo. Lo mismo `trozos_claros` en Madrid, que es la batería de R27.
- **Errores de medida.** R16 divide por todo el EMS y no por lo que ve la cadena: su regla «que cumple» pierde el 2,49 % con el denominador de R05. La guarda de R21 es el perímetro final de EFFIS: el 24 jul, 3,5 veces lo quemado ese día. R17, R18, R19 y R22 midieron el 26 jul con la pasada S2A, y EMS usó la S2B (T6). R25 decide un trozo casi todo bajo el humo por sus 6 píxeles libres (1,17 %).
- **Lo único que no falló.** R19 y R22 solo en trozos todo «posible» a más de 500 m de todo «probable»: ninguna de 134 filas pasa del 1 % (peor, 0,83 %). Pero quitan poco (el 8 % del sobrante en los incendios de R16; en las trampas de R22, mucho menos que R22 entera) y la guarda se eligió esta noche: es candidata para R24 y R27, no para F1 (§5).

## 1. Cómo se ha revisado

- **Un arnés propio** ([`comun.py`](../prototipos/r26-revision/comun.py), [`medir.py`](../prototipos/r26-revision/medir.py)). Carga cada caso como el jueves (`wildfire.inputs.load` y el registro de detectores) y comprueba en cada caso que su copia de la cadena da lo mismo que la aplicación. Después aplica cada regla, copiada sin cambios en [`ajenas/`](../prototipos/r26-revision/ajenas/), en el sitio que recomienda su R:
  - R16, R18, R19, R20 y R22, sobre la máscara final, después del cierre;
  - R17, con sus tres ganchos dentro de la cadena;
  - R23, que añade, después del cierre;
  - **en serie**: R17 en la cadena y después R19, R20, R22 y R18, cada una sobre lo que deja la anterior. También la unión de lo que quita cada una por separado (da casi lo mismo).
- **Una sola verdad para todas.**
  - Quemado real: EMS de cualquier fecha (regla del centro), como R05, R17 y R18. En Tres Cantos, EFFIS 2025. El 16 jul, El Barraco a 1,2 km, que ardía ese día.
  - Falso positivo seguro: a más de 100 m de todo EMS (`far_from_ems`) o de EFFIS.
  - El 23, 24 y 26 jul, además, la verdad de EMS de la misma adquisición (`r09_ref`), con su IoU.
- **El denominador** es el de R05 §4 (b): % del quemado real **que ve la cadena de hoy**. Con verdad del mismo día se da también el % del área de referencia (`a_ref`).
- **Las fechas.** En muestra: 24 y 26 jul (el 26, con los casos de R18, de la pasada S2A; aparte, la S2B que usó EMS, ver T6). Control: 16 jul. Fuera de muestra: 29 jul, 2 y 8 ago y Tres Cantos (13 ago 2025). **Nueva: el 23 jul**, con verdad de EMS de la misma adquisición (`AOI01_DEL_M0` y `AOI02_DEL_M0`, S2A 10:57; [metodologia-operativa.md](metodologia-operativa.md) §1.2, «sin probar»). Solo R23 la usó, y para su regla, que añade.
- **Los formatos.** `png-lineal`, `cb-por-defecto` y su JPEG a 20 m, `cb-por-defecto-60m` a 60 m y `png-lineal` sin escala: 40 casos. Después, los dos JPEG donde R20 y R22 dan su peor caso: `cb-por-defecto-jpg` sin escala y `cb-por-defecto-60m-jpg` (18 casos, con el 26 jul S2B).
- **La batería de render** (15 casos más, 24 jul, 8 ago y 16 jul): `png-lineal` con ganancia 2,0 y 3,0 en vez de 2,5 ([`casos_ganancia.py`](../prototipos/r26-revision/casos_ganancia.py); con 2,5 da el mismo PNG, píxel a píxel), la SWIR `swir-b12-b8-b4`, el True Color `true-color-cb-optimizado` y `recorte-reescalado` sin escala. La carga no sabe nada de eso: supone el render de siempre.
- **Los 8 incendios de R16** (`r16_guarda.py`), con su verdad de EMS de la misma imagen, como `medir.py` de R16: 4 formatos, con escala y sin ella (56 filas), para las reglas que quitan trozos y las variantes con guarda.
- **Lo demás:** el código de cada regla y de su medida, las pruebas de cada R (todas pasan: 12, 13, 8, 6, 10, 6, 9 y 11) y lo que dicen sus entregables de cómo se eligieron los umbrales.

## 2. Lo que se reproduce

| R | Cifra declarada | Medida aquí | |
| --- | --- | --- | --- |
| R16 | Sierra Oeste 24 jul, `png-lineal` sin escala: IoU 0,7547; control 491,0 ha | 0,7547; 490,96 ha | ✓ |
| R17 | Peor pérdida 0,13 % en muestra y 0,12 % fuera | 0,13 % (24 jul png) y 0,12 % (2 ago png) | ✓ |
| R18 | Peor fuera de muestra 0,47 % (8 ago, JPEG a 20 m) | 0,45 % (8 ago, `cb-por-defecto-jpg`) | ✓ (formato vecino) |
| R19 | Control 16 jul: 478 → 307 ha con PNG y 737 → 230 con JPEG | 478,1 → 307,4 y 736,9 → 230,9 | ✓ |
| R20 | 24 jul png: IoU 0,772 → 0,780; peor fuera de muestra 0,57 % (8 ago, JPEG a 60 m) | 0,7723 → 0,7804; 0,57 % | ✓ |
| R22 | Peor fuera de muestra 0,53 % (2 ago, JPEG sin escala); trampas de agosto con `png-lineal`: 9.991 → 3.503 ha (−65 %) | 0,53 %; quita 6.487 de 9.991 ha (65 %) | ✓ |
| R23 | 23 jul png: IoU 0,717 → 0,754; el control crece un 2,9–6,0 % | 0,7165 → 0,7542; +2,9 % (png) a +6,0 % (60 m) | ✓ |
| R21 | Con guarda pierde ≤ 0,038 % | 24 y 26 jul: 0,0 %. 23 jul: 0,29 % (1,5 ha) | ✓ |

La línea base también cuadra con el sondeo del 14 oct: 478,1 ha en el control y 14.439 ha el 24 jul con `png-lineal` a 20 m.

## 3. Hallazgos que valen para todas

T1, T2 y T7 son los que cambian qué puede entrar en F1; T3, T4 y T6, cómo leer las cifras; T5 es un texto. Todos menos T5 tienen su comprobación en [`comprobar.py`](../prototipos/r26-revision/comprobar.py), que sale con código 1 mientras el fallo siga ahí.

### T1. Cada regla cumple sola, la combinación no

| Regla (R) | Muestra: peor | 23 jul: peor | Fuera: peor | FP seguro quitado fuera (ha, 20 casos) |
| --- | --- | --- | --- | --- |
| `orilla_de_agua` (R17) | 0,13 % | 0,00 % | 0,12 % | 95 |
| `quitar_sueltos` (R18) | 0,47 % | **1,30 %** | 0,45 % | 2.054 |
| `trozos_viejos` 0,18/0,27 (R19) | 0,44 % | 0,35 % | 0,50 % | 4.034 |
| `trozo_debil` (R20) | 0,47 % | **3,25 %** | 0,43 % | 2.297 |
| `trozo_sin_carbon_semilla_cerca` (R22) | 0,20 % | **2,27 %** | 0,41 % | 4.212 |
| `quitar_trozos_pequenos_posibles` (R16) | 0,32 % | **1,30 %** | 0,45 % | 576 |
| **Serie R17 → R19 → R20 → R22 → R18** | 0,89 % | **3,48 %** | **1,20 %** (2 ago JPEG) | 4.468 |

En los 40 casos de la batería común. Con los JPEG de abajo, R20 llega al 4,04 % el 23 jul (JPEG a 60 m) y la serie, al 1,44 % fuera de muestra.

- El 2 ago con JPEG cada regla pierde entre el 0,10 y el 0,50 % (sumadas, el 1,62 %), y la serie, el 1,20 % (217 ha). Se solapan poco: casi cada regla quita su propio quemado real. El orden no importa: la unión de lo que quita cada una por separado da lo mismo que la serie.
- En muestra la serie se queda en el 0,89 % (24 jul JPEG): sin margen.
- **Con los dos JPEG que faltaban** (sin escala y a 60 m), la serie pasa del 1 % fuera de muestra en 3 de 8 casos: 1,44 % (2 ago, JPEG sin escala, 244 ha), 1,23 % (2 ago, JPEG a 60 m) y 1,09 % (8 ago, JPEG a 60 m). En muestra, el 1,08 % (24 jul, JPEG sin escala). Ninguna regla pasa sola del 0,57 %.
- **Qué significa.** El criterio del 1 % de IDEA.md se aplicó regla a regla. Si entran varias en F1, el presupuesto es uno para todas. Con la serie entera ya no se cumple fuera de muestra.

### T2. El 23 jul: un incendio joven, sin fuego activo

- Es la única fecha con verdad de EMS del mismo día que no usó ninguna regla que quita. El incendio tiene unas 650 ha y la cadena no ve fuego activo en ningún formato. Por eso no actúa ninguna excepción del tipo «sin fuego encima».
- A 60 m, R20 y R22 quitan un trozo de 10 ha que está en un 96 % dentro de EMS. Es un lóbulo de quemado leve (NBR mediano −0,12; percentil 10, −0,15; BAI q90, 92), todo «posible», a 216 m de un trozo con «probable» y a 495 m del trozo mayor (274 ha):

  ![23 jul, 60 m: el trozo que quitan R20 y R22 (amarillo), dentro del quemado de EMS del día (magenta); en cian, el resto del área quemada](../prototipos/r26-revision/miniaturas/23jul-60m-r20-0.png)

  Con JPEG, R20 quita otro lóbulo de 9 ha, a 100 m del trozo mayor (miniatura).
- Por eso **el umbral de R20 (−0,16) y el de R22 (BAI 100) separan pasto de quemado fuerte, no de quemado leve**. El quemado leve de un fuego de un día tiene el mismo NBR que el pasto seco. R16 ya lo vio en Trancoso, y aquí se ve en los incendios de R16 (T7), igual que en la tabla parcial de R24 de las 03:00.
- R18 aguanta mejor: el trozo de 10 ha mide más de 1 ha y está a menos de 1 km de un «probable». Lo que pierde el 23 jul en JPEG (1,30 %, 5,6 ha) son trozos de menos de 1 ha dentro de EMS.
- **En ha es poco** (de 3 a 15 ha), pero si el jueves la imagen es un incendio pequeño o recién empezado, ese es el incendio.

### T3. El «fuera de muestra» de Sierra Oeste no es independiente

- El 29 jul y el 2 y 8 ago son el mismo incendio, el mismo paisaje y casi los mismos píxeles quemados que el 24 y el 26 jul. Una regla ajustada el 24 jul pasa casi seguro el 29.
- Además, varias R eligieron mirando esas filas:
  - **R19**: los umbrales que recomienda (0,18/0,27) salen de las 8 fechas, también las de fuera de muestra. Los de solo muestra eran 0,17/0,26. Y la idea de pedir las dos bandas «salió de ver el precipicio fuera de muestra» (lo dice su §Límites).
  - **R22**: el BAI 100 se eligió con la tabla de «peor pérdida fuera de muestra» (§4), y el radio de 500 m, después de ver Madrid en julio. Las cifras del incendio son las de la variante sin radio, no las de la recomendada (cuadran: aquí se midió la recomendada).
  - **R18**: «se eligen 1 ha y 1 km, en mitad de la meseta», mirando la sensibilidad fuera de muestra (§3.2).
  - **R17**: eligió su variante por la frontera de lo que quita y pierde fuera de muestra (§3.3).
  - **R20** y **R23** eligieron solo con 16, 24 y 26 jul. R20 lo hizo además con validación dejando fuera cada escena.
- Ninguna de estas elecciones cambia mucho las cifras: con los umbrales de solo muestra, R19 pierde como mucho el 0,68 % (Tres Cantos sin escala). Pero el «cumple fuera de muestra» de esas R no es una prueba. La prueba es R24 y R27.

### T4. El render no supuesto

| Regla | Ganancia 2,0 (lee ×0,8) | Ganancia 3,0 (lee ×1,2) | SWIR B12-B8-B4 |
| --- | --- | --- | --- |
| R17 | pierde el **0,50 %** el 24 jul (0,13 % con 2,5) | 0,10 % | 0,11 % |
| R19 | **no quita nada**: Las Navas sigue el 16 jul (0 de 171 ha) | 0,23 % (8 ago) | **no quita nada** el 16 jul (1 de 171 ha) |
| R22 | **casi nada**: 7 de 93 ha el 16 jul | 0,52 % (8 ago) | 4 ha el 24 jul (7 con 2,5) |
| R20 | 0,49 % | 0,26 % | 0,31 % |
| Serie | **1,27 %** el 24 jul | 0,92 % el 8 ago | 0,75 % |

- R17, R19 y R22 usan umbrales absolutos de reflectancia (B8A < 0,08; B8A > 0,18 y B12 > 0,27; BAI ≥ 100). La carga supone la ganancia 2,5: si el jurado exporta con otra, la reflectancia leída se mueve un 20 % y la regla deja de actuar (R19, R22) o quita orilla real (R17).
- R20 y R18 deciden por NBR o por nivel, que casi no cambian con la ganancia: aguantan.
- La cadena de F1 tampoco es inmune: con ganancia 2,0 el control del 16 jul pasa de 478 a 888 ha, y con la SWIR B12-B8-B4, a 839. Ese es un problema de F1, fuera de estas reglas.
- **Qué significa.** El escenario 1 no sabe el render. Una regla con umbral absoluto necesita que el triaje confirme el render o que lo diga el enunciado. Si no, su beneficio desaparece sin aviso.

### T5. La escala supuesta es 60 m, no 20

- R17 (§4) y R23 (`reglas.py` y `comun.py`) dicen que sin escala F1 supone 20 m/px. Es 60 m/px (`ASSUMED_SCALE_M`). Su código usa bien `filter_scale_m`; solo el texto está mal.
- Con 60 m supuestos sobre una imagen de 20 m, «1 ha» son 0,11 ha reales y «500 m» son 1,5 km. R18 lo explica bien en su §3.3.

### T6. El 26 jul de unas R no es el de otras

- Ese día hay dos pasadas, S2A y S2B, y EMS hizo su delineación con la **S2B** ([metodologia-operativa.md](metodologia-operativa.md) §1.2 ya lo avisa).
- R17, R18, R19 y R22 generaron sus casos desde la **S2A** (`caso.json` de `r17-casos`, `r18-casos`, `r19-cicatriz-vieja/casos` y `casos_sierra.sh` de R22), y R18 la llama «la verdad de la misma adquisición». R16, R20, R21 y R23 usaron la S2B. Las cifras de R25 cuadran con la S2B, no con la S2A.
- No son la misma imagen: la S2A marca 35.127 ha con `png-lineal` a 20 m y la S2B, 19.389, porque su cobertura es otra. El IoU frente a EMS es 0,755 con la S2A y 0,803 con la S2B.
- Con la S2B, las pérdidas de las reglas en muestra son menores (la serie, ≤ 0,64 %, frente a ≤ 0,89 % con la S2A): no cambia ninguna conclusión de esta revisión. Pero las cifras del 26 jul de unas R y otras no se pueden sumar ni comparar.

### T7. Un incendio de quemado leve rompe casi todo

- Se pasaron las reglas que quitan trozos, enteras y con la guarda de 500 m, por los 8 incendios de R16 (`r16_guarda.py`: 4 formatos, con escala y sin ella, 56 filas), con la verdad de EMS de la misma imagen y el denominador de R05:

  | Regla | Peor, los 8 incendios | Filas > 1 % | Peor sin Trancoso ni Tenerife |
  | --- | --- | --- | --- |
  | R17 | 1,44 % (Aragón, PNG a 20 m) | 4/56 | 1,44 % |
  | R18 entera | 13,3 % (Trancoso, JPEG sin escala) | 14/56 | 0,38 % |
  | R18, solo la parte «lejos» (1 km) | 13,2 % (Trancoso) | 11/56 | 0,10 % |
  | R18, solo la parte de < 1 ha | 2,5 % (Tenerife) | 6/56 | 0,38 % |
  | R19 | 58,1 % (Tenerife) | 7/56 | 0,10 % |
  | R20 | 12,0 % (Trancoso) | 12/56 | 0,47 % |
  | R22 | 29,0 % (Tenerife) | 7/56 | 0,39 % |
  | R25 (`trozos_claros`) | 16,8 % (Trancoso) | 14/56 | 0,82 % |
  | R19 con guarda de 500 m | **0,62 %** | **0/56** | 0,00 % |
  | R20 con guarda de 500 m | 8,2 % (Trancoso) | 9/56 | 0,19 % |
  | R22 con guarda de 500 m | **0,83 %** | **0/56** | 0,10 % |
  | R25 con guarda de 500 m | 12,3 % (Trancoso) | 8/56 | 0,10 % |

- **Trancoso** es el caso que importa: un incendio real de quemado leve (IoU 0,29–0,39). Lo que la cadena ve de él es casi todo «posible»: trozos lejos de cualquier «probable» (por eso actúa la parte «lejos» de R18), con NBR débil (por eso R20) y claros (por eso R25). Es lo que esas reglas toman por error. El 23 jul (T2) es el mismo patrón, a pequeña escala.
- **Tenerife** pesa menos: EMS es allí una envolvente gruesa (R16 lo dice) y la cadena solo acierta 234–397 ha. Lo que R19 y R22 quitan dentro de EMS puede no haber ardido.
- Los números cuadran con la tabla parcial de R24 (R18 61 % en Trancoso con JPEG a 60 m, formato que aquí no está).

## 4. Hallazgos por R

De más a menos grave dentro de cada R.

### R16 (generalización)

1. **El denominador.** `ems_perdido_pct` divide por todo el quemado de EMS (`ref.sum()`), no por el que ve la cadena. Con el de R05 §4 (b), `quitar_trozos_pequenos_posibles` pierde el **2,49 %** en Tenerife JPEG y el 1,67 % en Trancoso JPEG: no cumple. Lo declarado («peor 0,56 %») es correcto con su denominador, pero no es el criterio. R24 ya usa el bueno y le sale el 2,48 %.
2. **Su verdad es buena para R24**, salvo Tenerife y parte de Trancoso, como dice R16. Las cifras de Sierra Oeste que declara se reproducen exactas.
3. Su recomendación de precalcular la demo con `cb-por-defecto` (9 frente a 129 llamas) no depende de las reglas y no se ha revisado aquí.

### R17 (orillas de agua)

1. **Toma por agua sombras de nube y ceniza muy negra** ([`r17_aragon.py`](../prototipos/r26-revision/r17_aragon.py)). En Aragón (R16) pierde el **1,44 %** (147 ha de EMS con PNG a 20 m; 4 de 56 filas pasan del 1 %, como ve R24). Su «agua propia» (B8A < 0,08 y B12 < 0,07) incluye 136 ha dentro del quemado de EMS, con B8A 0,027 y B12 0,055. La SCL de Sen2Cor llama a esos píxeles sombra de nube (22 %), zona oscura (27 %) o sin clasificar (38 %); ninguno, agua. Sin fuego activo en la escena, la franja de 60 m alrededor sale:

   ![Aragón, PNG a 20 m: el «agua propia» de R17 (azul claro), junto a una nube pequeña; lo que quita (amarillo) está dentro del quemado de EMS (magenta)](../prototipos/r26-revision/miniaturas/aragon-r17-agua-en-ems.png)

   R17 comprobó que su agua no se inventa bajo el humo, pero no con sombras de nube ni con ceniza. R24 lo atribuye a la ceniza; la SCL dice que son las dos cosas.
2. **Depende de la ganancia** (T4): con 2,0 pierde el 0,50 % el 24 jul, 4 veces más que con 2,5.
3. **Puede añadir píxeles.** Al quitar la orilla cambian el trozo mayor y el carbón de referencia de la cadena, y vuelven trozos que antes se quitaban: hasta 15 ha el 26 jul con JPEG (la mitad, quemado real). Su `medir.py` lo cuenta, pero el entregable dice «quita».
4. Variante elegida mirando fuera de muestra (T3) y el texto de la escala supuesta (T5).
5. Lo bueno: en Sierra Oeste es la que menos quemado real pierde (≤ 0,13 % en todas las fechas) y no toca nada el 23 jul.

### R18 (trozos sueltos)

1. **Trancoso: pierde hasta el 13,3 %** (T7), casi todo por su parte «lejos»: el incendio, de quemado leve, es «posible» y está a más de 1 km de cualquier «probable». R18 avisaba del caso sin ningún «probable» en la escena; aquí sí hay alguno, lejos, y la parte de 1 km actúa.
2. **El 23 jul pierde el 1,30 %** con JPEG (T2): trozos de menos de 1 ha dentro de EMS. Con PNG, el 0,39 %.
3. **Tres Cantos con verdad dNBR ≥ 0,27.** Es una verdad sacada de las mismas bandas, con un umbral de severidad alto: lo que la regla quita (todo «posible», NBR > −0,25) casi nunca llega a dNBR 0,27. Con EFFIS, aquí, pierde el 0,02 %: la conclusión aguanta, pero la verdad de R18 no prueba nada sobre quemado leve.
4. 1 ha y 1 km elegidos con la sensibilidad fuera de muestra (T3).
5. Lo bueno: su parte de 1 km es la idea de la guarda de cercanía que salva a R19 y R22 (§5), y protege el lóbulo del 23 jul.

### R19 (cicatriz vieja)

1. **Umbrales con las 8 fechas** (T3): lo que recomienda a R24 (0,18/0,27) no tiene validación independiente en Sierra Oeste. Con 0,17/0,26 cumple también aquí (peor 0,68 %).
2. **Depende del render** (T4): con ganancia 2,0 o con otra SWIR no quita nada.
3. **No tiene excepción por fuego ni por cercanía.** Decide por la mediana del trozo. En Tenerife pierde hasta el 58 % (T7; R24 da lo mismo); con la guarda de 500 m, el 0,62 %.
4. En Tres Cantos quita 52–249 ha, según el formato, cuando allí casi no hay cicatriz vieja (0–2 ha): quita urbano o suelo con el mismo espectro. No pierde quemado, pero el mecanismo que dice no es el que actúa.

### R20 (pasto seco)

1. **El 23 jul pierde el 4,04 %** (JPEG a 60 m), el 3,25 % (60 m) y el 3,10 % (JPEG) (T2), y **Trancoso el 12 %** (T7). El umbral (percentil 10 del NBR > −0,16) no separa pasto de quemado leve. Con la guarda de 500 m sigue perdiendo el 8 % en Trancoso.
2. Eligió solo en muestra, con validación dejando fuera cada escena: es la R con el método más limpio. Aun así, el 23 jul la rompe, porque ninguna de sus escenas tenía un incendio joven sin fuego.
3. Su ronda de arreglo culpa con razón a una prueba intermitente de `frontend/src/upload/assign.test.ts:49` (dos `File` creados en milisegundos distintos). No es de R20.

### R21 (datos externos)

1. **La guarda es el perímetro final** de EFFIS y GWIS ([`r21_guarda.py`](../prototipos/r26-revision/r21_guarda.py)). Elige los perímetros de 2026 por su fecha de inicio, pero su forma es la de octubre:

   | Fecha | Guarda en el dominio de EMS | Quemado de EMS ese día dentro | Sin quemar ese día | Ardió después |
   | --- | --- | --- | --- | --- |
   | 23 jul | 1.914 ha | 407 ha | 1.507 ha | 669 ha |
   | 24 jul | 29.126 ha | 8.364 ha | 20.762 ha | 11.580 ha |
   | 26 jul | 36.379 ha | 18.127 ha | 18.252 ha | 5.363 ha |

   Sin guarda pierde el 17 % (lo mide R21), así que su 0,038 % mide EFFIS, no la regla. R21 ya dice que «solo vale si EFFIS ya tiene el perímetro», pero no que ese perímetro es el del futuro. Para el jueves: si la imagen es de un incendio pasado, EFFIS tendrá su perímetro final, y entonces basta con él: es casi la respuesta.
2. **El 23 jul, el 40 % del quemado del día queda fuera de toda guarda** (266 de 673 ha): las fechas de inicio de EFFIS y GWIS son posteriores a la imagen o sus perímetros no lo cubren. Con la regla tal cual pierde 1,5 ha (0,29 %) porque allí hay poca cicatriz vieja (11 ha). Con más cicatriz debajo, perdería lo mismo que sin guarda.
3. En Tres Cantos la guarda y la verdad son el mismo perímetro (lo dice R21).

### R22 (trampas sin incendio)

1. **El 23 jul pierde el 2,27 %** (60 m), por el mismo lóbulo que R20 (T2), y **Tenerife el 29 %** (T7). Con la guarda de 500 m, como mucho el 0,83 % en los incendios de R16 y el 0,28 % en Sierra Oeste: es, con R19, lo único que aguantó todo (§5). Pero con la guarda pierde casi todo lo que gana en las trampas sin incendio, que eran su razón de ser.
2. **Depende del render** (T4): con ganancia 2,0 el control del 16 jul pasa de quitar 93 ha a quitar 7.
3. BAI 100 elegido con la peor pérdida fuera de muestra, y radio de 500 m después de ver Madrid (T3). Las cifras del incendio son de la variante sin radio; aquí, con la recomendada, cuadran.
4. Lo bueno: es la que más FP seguro quita fuera de muestra (4.212 ha en 20 casos) y la única que ataca las trampas sin incendio.

### R23 (omisión frente a EMS)

1. **Rompe su propia condición.** La línea base de F1 no deja empeorar el error de área más de 1 punto, y la regla sube el área un 2,3–3,0 % en muestra y hasta un **6,0 %** el control a 60 m. R23 lo dice y recomienda igual; por eso lo deja a R24.
2. La ganancia en muestra (+0,006 a +0,012 de IoU) está por debajo del ruido (0,03). Toda la prueba es el 23 jul (+0,037), donde cualquier regla que añade gana. Se reproduce.
3. El texto de la escala supuesta (T5).

### R25 (Madrid)

Revisado con su copia (`~/noche/r25-copia/`): su código, sus JSON y su regla, pasada por la batería de aquí ([`r25.py`](../prototipos/r26-revision/r25.py)). Sus escenas de Madrid se quedaron en el portátil, así que no se han repetido sus cifras de Madrid.

1. **Trancoso: pierde hasta el 16,8 %** (T7). Su quemado leve es claro y con NBR débil: la firma que la regla toma por pueblo o rastrojo. Con la guarda de 500 m sigue en el 12 %.
2. **Madrid es la muestra de ajuste de `trozos_claros`, y es la batería de R27.** El 0,11 de brillo sale de la curva por trozo de Madrid (§4.6 de R25, que lo dice). Si R27 pasa esa regla por la batería de R25, sus cifras de Madrid no validan nada: para ella, lo independiente es Sierra Oeste, Tres Cantos y las baterías de R16 y R22 (R24).
3. **Un trozo casi todo bajo el humo se decide por sus píxeles libres** ([`r25_humo.py`](../prototipos/r26-revision/r25_humo.py)). La regla calcula las medianas sin los píxeles de humo y deja un trozo «todo bajo humo». Pero uno con un 99,9 % bajo el humo se decide por el resto. El 26 jul, pasada S2A, `png-lineal` sin escala: un trozo de 170 ha, 4.253 px, con 6 px libres de humo (brillo 0,12, NBR −0,197). La regla lo quita, y 168 ha son quemado de EMS del mismo día: pierde el **1,17 %**, en muestra. Con la S2B, que es la que midió R25, no pasa (0,17 %).
4. **Aguanta en lo demás de Sierra Oeste**, mejor que las reglas de la noche:

   | `trozos_claros` | Muestra | 23 jul | Fuera | Render no supuesto |
   | --- | --- | --- | --- | --- |
   | Peor pérdida | 0,55 % (26 jul S2A sin escala; 1,17 % del EMS del día) | 0,36 % (JPEG) | 0,04 % | 1,43 % (control del 16 jul con SWIR B12-B8-B4: 2 de 145 ha de El Barraco) |
   | FP seguro quitado | 13 ha | 190 ha | 3.086 ha | 3.188 ha |

   - El 23 jul no lo rompe (0,36 %).
   - Sumada a la serie de R19, R20, R22 y R18, fuera de muestra no cambia el peor caso (1,10 %) y solo añade 23 ha de FP seguro: lo que quita en Sierra Oeste ya lo quitan las otras. En muestra sube el peor caso de 0,74 a 0,98 %, por el trozo bajo el humo.
5. **El brillo es un umbral absoluto.** En Sierra Oeste el render no le hace perder quemado, pero sí cambia lo que quita: el 8 ago, 877 ha con ganancia 2,5, 457 con 2,0 y 729 con 3,0, sin pasar del 0,08 % de pérdida. Pero su propia tabla dice que con el umbral un 20 % más bajo La Mierla pierde el 3,2 %. Una ganancia de 3,0 en vez de 2,5 lee el brillo ×1,2, que equivale a bajar el umbral un 17 %. Es una deducción de su tabla, no está medido en Madrid.
6. **Sin fuego activo, el carbón no actúa** (§4.7 de R25). Es lo mismo que rompe R20 y R22 el 23 jul (T2): en Madrid casi ninguna escena tiene fuego, así que R27 verá ahí el peor caso de las reglas «sin fuego encima».
7. Lo demás se sostiene en lo que se pudo mirar: el denominador es el de R05 (lo acertado), la CLI y el núcleo coinciden y sus 5 pruebas son de funciones puras. La comparación con EFFIS (más grueso que EMS) favorece el IoU y la CE; R25 lo dice.

## 5. Qué cambia para R24 y R27

1. **Medir la combinación, no cada regla.** R24 ya mide combinaciones; R27 debería medir al menos la serie que vaya a recomendar. El presupuesto del 1 % es uno.
2. **Añadir el 23 jul** a su batería de Sierra Oeste: es fuera de muestra de verdad, con EMS del mismo día. Los casos están en `data/external/r23-casos/sierra-oeste-2026-07-23/`.
3. **Añadir un render con otra ganancia** si recomiendan R17, R19, R22 o R25 ([`casos_ganancia.py`](../prototipos/r26-revision/casos_ganancia.py)).
4. **Mirar aparte los incendios de quemado leve.** Trancoso y el 23 jul son los casos que rompen las reglas de quitar trozos «posibles» (T2, T7). Si el jueves la imagen es un incendio así, son lo que importa.
5. **No usar las cifras de «fuera de muestra» de R17, R18, R19 y R22 como validación** (T3), ni las de Madrid para `trozos_claros` de R25.
6. **R21**: si se construye el extra «lo ajeno», que no presente la guarda como validada: con EFFIS del futuro no hay nada que validar.

### Lo único que aguantó todas las baterías de esta revisión

Cada regla que quita trozos falla en algún sitio:

| Regla | Dónde falla |
| --- | --- |
| R17 | Sombra de nube y ceniza negra en Aragón (1,44 %); ganancia 2,0 (0,50 %, sin pasar del 1 %) |
| R18 | Trancoso (13 %); 23 jul con JPEG (1,30 %) |
| R19 entera | Tenerife (58 %); con ganancia 2,0 u otra SWIR no actúa |
| R20 | 23 jul (4,0 %); Trancoso (12 %, y 8 % con la guarda de 500 m) |
| R22 entera | Tenerife (29 %); 23 jul (2,3 %); con ganancia 2,0 casi no actúa |
| R25 (`trozos_claros`) | Trancoso (17 %, y 12 % con la guarda); trozo bajo el humo el 26 jul S2A (1,17 %) |
| La serie de la noche | Fuera de muestra con JPEG (1,44 %); 23 jul (4,0 %) |

**Lo único que no pasó del 1 % en ninguna fila es R19 y R22 con una guarda de cercanía**: solo quitan trozos todo «posible», sin fuego a 1 px y a más de 500 m de todo trozo con algún «probable» (`incremento.lejos_de_probable`, la parte «lejos» de R18 a 500 m).

| R19 + R22 con la guarda de 500 m | Peor pérdida | Filas > 1 % | Lo que quita |
| --- | --- | --- | --- |
| Sierra Oeste en muestra (24 y 26 jul, S2A y S2B; 21 filas) | 0,07 % | 0 | 152 ha de FP seguro |
| 23 jul (7 filas) | 0,28 % | 0 | 167 ha de FP seguro |
| Fuera de muestra (29 jul, 2 y 8 ago, Tres Cantos; 28 filas) | 0,09 % | 0 | 2.299 ha de FP seguro |
| Control del 16 jul (7 filas) | 0,00 % de El Barraco | 0 | 749 de 4.886 ha marcadas |
| Render no supuesto (15 filas) | 0,16 % | 0 | 2.637 ha de FP seguro |
| Los 8 incendios de R16 (56 filas) | 0,83 % (Tenerife) | 0 | 2.778 de 35.803 ha de sobrante (8 %) |
| Las trampas sin incendio de R22, agosto y julio (90 filas) | — (todo es FP) | — | del 4 al 47 % de lo marcado, según el formato; enteras, del 74 al 92 % |

([`guarda_sola.py`](../prototipos/r26-revision/guarda_sola.py), [`r16_guarda.py`](../prototipos/r26-revision/r16_guarda.py) y [`trampas_guarda.py`](../prototipos/r26-revision/trampas_guarda.py); en las filas de Sierra Oeste van todos los formatos, también los dos JPEG añadidos; en las trampas, `png-lineal`, su JPEG y 60 m.)

- **Por qué aguanta**: la guarda deja fuera lo que está cerca de un quemado fuerte, que es donde vive el quemado leve real. R19 y R22 deciden, además, por señales que el quemado leve no tiene (el NIR y el SWIR altos de una cicatriz vieja; la falta de carbón).
- **Por qué no basta la guarda sola**: R20 y R25 con la misma guarda siguen fallando en Trancoso, porque allí todo el incendio está lejos de cualquier «probable». La guarda solo vale con una regla que no confunda quemado leve con pasto.
- **Lo que cuesta**: poco beneficio. Quita el 8 % del sobrante en los incendios de R16 y nada del pasto pegado al incendio, que es lo que más se ve. **Y en las trampas pierde lo que R22 buscaba**: casi todas tienen algún píxel «probable» (roca oscura, minas), y la guarda protege lo que está a menos de 500 m. Con JPEG solo quita el 4–7 %.
- **Aviso de método**: la guarda se eligió esta noche después de ver el 23 jul. Los incendios de R16 fueron su primera prueba independiente; Madrid (R27) aún no la ha visto. Es una candidata para R24 y R27, no una recomendación para F1.

### Qué añaden R19, R20 y R22 sobre R18

Se midió qué añaden sobre R18, enteras y solo en los trozos lejos de todo «probable» ([`incremento.py`](../prototipos/r26-revision/incremento.py)), en la batería común:

| Sobre R18 | Muestra: peor | 23 jul: peor | Fuera: peor | FP seguro quitado fuera (20 casos) |
| --- | --- | --- | --- | --- |
| R18 sola | 0,47 % | **1,30 %** | 0,45 % | 2.054 ha |
| + R20 entera | +0,21 % | **+2,80 %** | +0,25 % | +659 ha |
| + R22 entera | +0,18 % | **+2,04 %** | +0,31 % | +2.222 ha |
| + R19 entera | +0,44 % | +0,01 % | +0,50 % | +2.216 ha |
| + R20 con guarda de 500 m | +0,06 % | +0,09 % | +0,05 % | +203 ha |
| + R22 con guarda de 500 m | +0,01 % | +0,15 % | +0,05 % | +244 ha |
| + R19 con guarda de 500 m | 0,00 % | 0,00 % | +0,01 % | +244 ha |
| R18 + R19 + R20 + R22 enteras (sin R17) | 0,74 % | **3,48 %** | **1,10 %** | 4.387 ha |
| R18 + las tres con guarda de 500 m | 0,52 % | **1,30 %** | 0,46 % | 2.305 ha |

- Con una guarda de 1 km no añaden nada: todo lo que quitarían ya lo quita R18.
- Lo que R19 quita entera (la cicatriz de Las Navas: 1.413 ha sumando los 5 formatos del control) tiene píxeles «probables»: la guarda lo protege y R19 deja de quitarlo.
- Con los JPEG y los renders, R18 más las tres con guarda siguen por debajo del 1 % en Sierra Oeste (peor, 0,63 % el 23 jul); pero R18 y R20 con guarda caen en Trancoso (T7).

### Lo que recomienda R24, a la luz de esta revisión

R24 terminó a la vez que esta revisión y recomienda, por este orden, **R22 → R19 → R23** en F1; R17, R20 y R18 tal cual, no. Coincide con lo de aquí en lo que no entra. Lo que añade esta revisión a su recomendación:

1. **R22 sola también falla el 23 jul**: 2,27 % a 60 m y 1,24 % con JPEG a 60 m (T2). R24 no tenía el 23 jul. R19 aguanta ese día (0,35 %).
2. **Las trampas de agosto son muestra de ajuste de R22**: su umbral de BAI se fijó mirándolas (lo dice R22, §4). R24 las mezcla con las de julio en su «81 % de lo marcado en las trampas»; para R22, solo julio es independiente.
3. **R19 y R22 dependen del render** (T4): con ganancia 2,0 casi no quitan nada. Si el jueves el render no es el supuesto, el beneficio que R24 mide desaparece sin aviso.
4. **La guarda de 500 m les quita los fallos** (Tenerife, 23 jul y el 1,05 % del 2 ago con JPEG sin escala: con guarda, 0,09 %), **pero también casi todo el beneficio en las trampas** (del 74–92 % al 4–47 %). Es la decisión que hay que tomar: limpiar escenas sin incendio o no perder quemado leve.
5. **R23**: sube el área un 2,3–3,0 % en muestra y hasta un 6 % el control; R24 lo deja a una pregunta, y aquí se confirma.
6. R24 usó para Sierra Oeste la verdad y los casos de R22, con el 26 jul de la pasada S2A (T6).

### R27 en concreto

1. **`trozos_claros`**: Madrid es su muestra de ajuste. Su validación está aquí (Sierra Oeste: aguanta; los incendios de R16: falla en Trancoso, 17 %) y en R24. Si F1 la adopta, que exija una fracción mínima de píxeles libres de humo para decidir un trozo.
2. **Las reglas de la noche en Madrid**: Madrid casi no tiene fuego activo, como el 23 jul. Ahí se verá si R20 y R22 pierden quemado leve. Conviene medir a la vez R19 y R22 con la guarda de 500 m.

## 6. Lo que queda sin hacer

- No se repitieron las cifras de Madrid de R25: sus escenas están en el portátil.
- No se revisaron R24 ni R27, que corren a la vez; de R24 solo se leyó su tabla parcial de las 03:00 para decir qué cambia.
- La guarda de 500 m se midió como comprobación, no como propuesta: no tiene pruebas, y no pasó por Madrid.
- No se midieron los controles sin fuego de los incendios de R16, solo su día de EMS.

## 7. Cómo reproducirlo

```bash
# Casos con otra ganancia (≈ 1 min), desde la raíz
uv run --no-project --with rasterio --with pillow --with numpy python research/prototipos/r26-revision/casos_ganancia.py

# Desde backend/: la batería común (≈ 20 min por tanda; dos procesos)
uv run python ../research/prototipos/r26-revision/medir.py 23jul 29jul 2ago 8ago -o a.jsonl
uv run python ../research/prototipos/r26-revision/medir.py 16jul 24jul 26jul tc -o b.jsonl
uv run python ../research/prototipos/r26-revision/medir.py 24jul 8ago 16jul \
    --formatos gan-2.0,gan-3.0,swir-b8,tc-cb-opt,recorte -o render.jsonl
uv run python ../research/prototipos/r26-revision/r21_guarda.py            # la guarda de R21
uv run python ../research/prototipos/r26-revision/r21_guarda.py --regla    # la regla de R21 con esa guarda
uv run python ../research/prototipos/r26-revision/diagnostico_23jul.py     # los trozos del 23 jul y sus miniaturas
uv run python ../research/prototipos/r26-revision/incremento.py 23jul 29jul 2ago 8ago -o inc-a.jsonl   # R19, R20 y R22
uv run python ../research/prototipos/r26-revision/incremento.py 16jul 24jul 26jul tc -o inc-b.jsonl    # sobre R18
uv run python ../research/prototipos/r26-revision/incremento.py 24jul 8ago 16jul \
    --formatos gan-2.0,gan-3.0,swir-b8,tc-cb-opt,recorte -o inc-render.jsonl
uv run python ../research/prototipos/r26-revision/incremento.py 23jul 29jul 2ago 8ago 16jul 24jul 26jul 26jul-S2B tc \
    --formatos jpg-sin-escala,60m-jpg -o inc-jpeg.jsonl
uv run python ../research/prototipos/r26-revision/tiempo.py 26jul png-lineal
uv run python ../research/prototipos/r26-revision/r25.py 23jul 29jul 2ago 8ago -o r25-a.jsonl     # trozos_claros de R25
uv run python ../research/prototipos/r26-revision/r25.py 16jul 24jul 26jul tc -o r25-b.jsonl
uv run python ../research/prototipos/r26-revision/r25_humo.py 26jul png-sin-escala               # el trozo bajo el humo
# El 26 jul de la S2B (la pasada de EMS): casos con generar_casos.py, desde la raíz, y después desde backend/
#   uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2B \
#       data/external/r26-revision/casos/sierra-oeste-2026-07-26_S2B
uv run python ../research/prototipos/r26-revision/medir.py 26jul-S2B -o s2b.jsonl
uv run python ../research/prototipos/r26-revision/r16_guarda.py -o r16g-con-r17.jsonl     # los 8 incendios de R16 (≈ 3 min)
uv run python ../research/prototipos/r26-revision/r17_aragon.py                         # la sombra de nube de R17
uv run python ../research/prototipos/r26-revision/trampas_guarda.py                     # las trampas de R22 (≈ 3 min)
uv run python ../research/prototipos/r26-revision/guarda_sola.py 23jul 29jul 2ago 8ago -o gs-a.jsonl
uv run python ../research/prototipos/r26-revision/guarda_sola.py 16jul 24jul 26jul 26jul-S2B tc -o gs-b.jsonl
uv run python ../research/prototipos/r26-revision/guarda_sola.py 24jul 8ago 16jul \
    --formatos gan-2.0,gan-3.0,swir-b8,tc-cb-opt,recorte -o gs-render.jsonl

uv run python ../research/prototipos/r26-revision/medir.py 23jul 29jul 2ago 8ago --formatos jpg-sin-escala,60m-jpg -o jpeg-a.jsonl
uv run python ../research/prototipos/r26-revision/medir.py 16jul 24jul 26jul 26jul-S2B tc --formatos jpg-sin-escala,60m-jpg \
    -o jpeg-b.jsonl

# Desde la raíz: tablas y comprobaciones (código 1 mientras haya un hallazgo confirmado)
python3 research/prototipos/r26-revision/tabla.py data/external/r26-revision/{a,b}.jsonl
python3 research/prototipos/r26-revision/comprobar.py
```

Los resultados van a `data/external/r26-revision/` (fuera de git). Necesitan los casos de R18 (`data/external/r18-casos/`) y de R23 (`data/external/r23-casos/`), los datos de R21 (`data/external/r21-datos-externos/`) y los incendios de R16 (`data/external/r16-generalizacion/`).

## 8. Límites

- Sierra Oeste es la única zona con todas las baterías (formatos, renders, 23 jul); de los incendios de R16 solo se midió el día de EMS, con 4 formatos. El 23 jul es un solo incendio pequeño: su pérdida en % se apoya en 3–15 ha.
- La verdad de EMS de cualquier fecha cuenta como real lo que ardió después de la imagen: si una regla quita algo que aún no había ardido, cuenta como pérdida. La medida peca de prudente.
- Las reglas se miden sobre la cadena de F1 de hoy; si F1 cambia, cambian las cifras.
- No se revisaron los catálogos de miniaturas ni las tablas por trozo de cada R, solo sus cifras clave y su código.
