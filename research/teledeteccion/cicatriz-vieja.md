# Cicatriz vieja frente a quemado fresco con un solo par (R19)

R19. Investigación de la noche del 14 al 15 oct 2026. [Prototipos y resultados](../prototipos/r19-cicatriz-vieja/).

## En corto

- **Sí se distinguen, pero solo trozo a trozo.** Un trozo es una mancha conexa del área quemada final, con 8 vecinos. El rasgo que separa es el NIR (B8A) y el SWIR (B12) medianos del trozo. El carbón fresco oscurece los dos. En una cicatriz de 1 a 7 años vuelve el NIR por el rebrote y sube el SWIR por el suelo seco y desnudo (§2).
- **La regla `trozos_viejos`.** Un trozo es cicatriz vieja si su mediana de B8A pasa de un umbral y su mediana de B12, de otro. Es una función pura en [regla.py](../prototipos/r19-cicatriz-vieja/regla.py), con 6 pruebas. Cada umbral cae a medio camino entre el p99 del quemado de EMS y la mediana de la cicatriz vieja. Se fijan así, sin mirar la validación.
  - Con las fechas de muestra salen **0,17 / 0,26**: son los validados.
  - Con las 8 fechas salen **0,18 / 0,27**: son los de `regla.py`, los que debe pasar R24 (§4–§5).
- **Cumple el criterio del 1 %.** Con 0,17 / 0,26, fuera de muestra pierde como mucho el **0,61 %** del quemado de EMS (2 ago, 60 m JPEG). En muestra, el 0,57 % (24 jul, JPEG). Dejando fuera cada fecha, no pasa del 0,61 %. En Tres Cantos pierde como mucho el 0,03 %. Con 0,18 / 0,27, el 0,44 % en muestra y el 0,50 % fuera (§4).
- **Lo que quita.** El 16 jul, el control baja de 478 a 307 ha: quita 168 de las 175 ha de Las Navas 2025 y nada de El Barraco 2026. Con JPEG y a 60 m quita de 395 a 455 ha, casi toda la que hay. También quita Las Navas cuando el JPEG le inventa fuego activo (26 jul y 2 ago: 345 y 425 ha) y las cicatrices de 2019 y 2025 del 8 ago (280 de 285 ha con PNG). En total, el 91 % de la cicatriz vieja en muestra y el 98 % fuera (§4).
- **Por píxel no sirve.** Un píxel del borde de baja severidad de un quemado fresco es igual que uno de cicatriz vieja. Con B8A > 0,18 por píxel se pierde del 4 al 21 % de EMS, aunque el AUC por píxel de B8A es de 0,76 a 0,99 (§3).
- **El margen es estrecho, y es físico.** Un quemado de una o dos semanas de severidad moderada se parece a la cicatriz de un año. Lo que más se pierde, 64 ha de EMS el 2 ago, tiene B8A 0,19 y B12 0,29, como Las Navas. Cada rasgo tiene su precipicio: con B8A ≤ 0,16 y B12 ≤ 0,24 a la vez se pierde del 7 al 100 %. Pedir los dos rasgos a la vez es lo que deja margen (§5).
- **Sin decidir:** si se borra o se muestra aparte, y si se aplica cuando la imagen es de un incendio de semanas. Queda abierto.

## 1. Cómo se ha medido

**Cadena.** La de F1 tal como corre el jueves: `wildfire.inputs.load` y los detectores del registro, con la cercanía activada y la escala dada (20 o 60 m). Es [datos.py](../prototipos/r19-cicatriz-vieja/datos.py), lo mismo que `backend/tests/acceptance/test_f1.py`. Se guardan los píxeles candidatos (NBR < −0,1, antes de la cadena) y los del área quemada final, con sus cinco bandas tal como las ve la aplicación.

**Casos.** Se hicieron con `scripts/generar_casos.py` en `data/external/r19-cicatriz-vieja/casos/`:

- en muestra, el 16 jul (S2A), el 24 jul y el 26 jul (S2A);
- fuera de muestra, el 29 jul, el 2 ago, el 8 ago y Tres Cantos (13 y 15 ago de 2025);
- en `png-lineal`, `cb-por-defecto` (PNG), `cb-por-defecto-jpg` (JPEG 90), `cb-por-defecto-60m` y `cb-por-defecto-60m-jpg`, el de la descarga básica real.

**Etiquetas** de cada píxel ([datos.py](../prototipos/r19-cicatriz-vieja/datos.py) y [previa.py](../prototipos/r19-cicatriz-vieja/previa.py)):

| Etiqueta | Qué es |
| --- | --- |
| fresco | Quemado de cualquier producto de EMSR900 (del 24 jul en adelante). El 16 jul, lo que hay a ≤ 3 km de El Barraco (40,4439 N, 4,6134 O) fuera de EFFIS. En Tres Cantos, EFFIS 2025 que el 10 ago aún tenía vegetación (NBR ≥ −0,1). Es la referencia para el 1 %. |
| viejo | Severidad de EFFIS 2018–2025 (Tres Cantos: 2018–2024), a más de 100 m de EMS y sin cambio desde la previa (dNBR < 0,1 con las bandas en bruto; el 16 jul es la previa misma). |
| semanas | Solo en Tres Cantos: EFFIS 2025 que ya estaba quemado el 10 ago. |
| ajeno | Fuera de EMS, con dNBR ≥ 0,1 frente a la previa (16 jul o 10 ago). Es quemado nuevo de otro incendio (El Barraco que crece), pero también pasto que se seca en tres semanas: es una etiqueta ruidosa. |
| futuro | El 16 jul, dentro de lo que EMS verá quemado, aún sin arder. |
| borde | A ≤ 100 m de EMS sin ser EMS. No se cuenta. |
| otro | El resto: pasto, orillas, suelo… |

El falso positivo (FP) quitado suma viejo, otro, futuro y semanas. La severidad de EFFIS se bajó con `cicatriz.effis()` de R05 a `data/external/r19-cicatriz-vieja/effis/`.

**Medidas**, como R05: ha de FP quitadas y ha de quemado de referencia perdidas, en % de la que ya ve la cadena. Una regla se acepta si fuera de muestra pierde como mucho el 1 %.

## 2. Qué separa: la física

Medianas por píxel de lo candidato (NBR < −0,1) con `png-lineal`, sumando todas las fechas, con el intervalo p10–p90. Son ha de píxel-fecha: un mismo píxel cuenta una vez por fecha.

| Clase | ha (píxel-fecha) | B8A | B12 | Brillo visible | NBR |
| --- | --- | --- | --- | --- | --- |
| Fresco, Sierra Oeste | 150.824 | 0,121 (0,078–0,177) | 0,202 (0,144–0,260) | 0,065 | −0,247 |
| Fresco, Tres Cantos | 3.751 | 0,124 (0,086–0,193) | 0,216 (0,160–0,287) | 0,056 | −0,265 |
| Viejo, EFFIS 2025 (Las Navas, Navaluenga) | 3.760 | 0,210 (0,176–0,248) | 0,300 (0,257–0,348) | 0,111 | −0,164 |
| Viejo, EFFIS 2024 (Tres Cantos) | 83 | 0,221 (0,210–0,234) | 0,282 (0,268–0,301) | 0,119 | −0,120 |
| Viejo, EFFIS 2022 | 75 | 0,196 (0,171–0,252) | 0,249 (0,218–0,320) | 0,110 | −0,113 |
| Viejo, EFFIS 2021 (Navalacruz) | 1.338 | 0,249 (0,223–0,273) | 0,317 (0,281–0,348) | 0,144 | −0,113 |
| Viejo, EFFIS 2019 | 138 | 0,223 (0,190–0,251) | 0,278 (0,238–0,315) | 0,103 | −0,112 |
| Semanas, Tres Cantos | 27 | 0,174 (0,146–0,207) | 0,287 (0,263–0,307) | 0,076 | −0,244 |
| Otro FP | 8.936 | 0,245 (0,194–0,304) | 0,318 (0,251–0,400) | 0,139 | −0,123 |

- **El NIR vuelve con el rebrote.** El carbón fresco deja B8A en ~0,12. Un año después (2025), B8A ya es 0,21; a los 5 años (2021), 0,25. Es el rasgo más estable por píxel: AUC de 0,76 a 0,99 en todas las fechas y entradas ([resultados_auc.json](../prototipos/r19-cicatriz-vieja/resultados_auc.json)). El rojo (B04, 0,67–1,00) y el brillo visible (0,61–0,99) separan algo menos; el brillo falla además el 26 jul, cuando el humo aclara el quemado fresco (§4).
- **El SWIR sube con el suelo desnudo.** La cicatriz vieja tiene B12 de 0,25 a 0,32, y el carbón, de ~0,20. El carbón y la ceniza oscura reflejan menos SWIR que el suelo seco y desnudo que queda cuando la lluvia y el viento se los llevan. Por píxel, el AUC de B12 va de 0,44 a 0,98: separa mal el 24 jul, cuando la cicatriz vieja que queda en lo final es sombra de humo.
- **El NBR casi no separa.** Suben las dos bandas, así que la cicatriz vieja sigue por debajo de −0,1, justo en el borde (−0,11 a −0,16). Por eso pasa el NBR de F0 y casi siempre queda como «posible».
- **No separan bien:** el contraste con el entorno (AUC del brillo relativo, 0,32–0,75), la textura (0,07–0,71), lo rojizo (`nd(B04, B02)`, 0,58–0,99, inestable entre fechas) y el NBR (0,55–0,91). El BAI es casi el NIR (AUC invertido 0,73–0,99) y no añade nada. La forma del borde no se midió.
- **Semanas, en medio.** El quemado de Tres Cantos de semanas antes ya tiene B12 de cicatriz (0,287) con B8A de fresco (0,174).

![Las Navas 2025, vieja, y El Barraco 2026, fresco, el 16 jul en PNG: arriba True Color, abajo SWIR, y en amarillo el borde del área quemada final](../prototipos/r19-cicatriz-vieja/cicatriz-vs-fresco-16jul.png)

En el SWIR, la cicatriz vieja es salmón (B12 alto y B8A medio), y el quemado fresco, granate oscuro.

## 3. Por píxel o por trozo

**Por píxel no funciona.** Quitar los píxeles del área quemada final con B8A por encima de un umbral pierde demasiado quemado de EMS ([resultados_pixel.json](../prototipos/r19-cicatriz-vieja/resultados_pixel.json)):

| B8A > | Pérdida de EMS, en muestra (24 y 26 jul) | Pérdida de EMS, fuera de muestra |
| --- | --- | --- |
| 0,18 | 3,9–8,5 % | 4,1–21,5 % |
| 0,22 | 0,6–2,8 % | 0,7–7,5 % |
| 0,25 | 0,1–0,9 % | 0,1–4,2 % |

El 16 jul no cuenta aquí: lo que EMS verá quemado aún no ha ardido. Aun con 0,25, que solo quita una cuarta parte de la cicatriz vieja del 8 ago, Tres Cantos pierde el 4 %.

El motivo es físico. El borde de baja severidad de un quemado fresco tiene el NIR y el SWIR de una cicatriz vieja, porque mezcla carbón y vegetación que sobrevive.

**Por trozo sí funciona.** La mediana del trozo la marca su núcleo. Un borde de baja severidad pegado a un núcleo con carbón se queda con él. Lo que se pierde son trozos sueltos de severidad baja o moderada dentro de EMS. El mayor tiene 99 ha (64 de EMS) el 2 ago con JPEG, en el píxel (872, 2571) de la escena. Tiene B8A 0,19 y B12 0,29, como Las Navas. No es una cicatriz de EFFIS y su dNBR desde el 16 jul es 0,21: ardió de verdad hace 1–2 semanas. Por espectro no se puede distinguir.

## 4. La regla y su validación

```python
from regla import trozos_viejos            # research/prototipos/r19-cicatriz-vieja/regla.py
viejos = trozos_viejos(quemado, b8a, b12)  # NIR_MIN = 0,18 y SWIR_MIN = 0,27, sobre la mediana del trozo
quemado_limpio = quemado & ~viejos
```

**Cómo se fijaron los umbrales.** Con una regla fija y sin mirar la validación (`evaluar.umbrales_medios`). Cada umbral cae a medio camino entre el p99 del quemado de EMS y la mediana de la cicatriz vieja, en ha de los trozos.

- Con las tres fechas de muestra: B8A, entre 0,149 y 0,201 → **0,17**; B12, entre 0,221 y 0,293 → **0,26**. Con estos se valida.
- Con las 8 fechas: B8A, entre 0,162 y 0,204 → **0,18**; B12, entre 0,238 y 0,293 → **0,27**. Son los de `regla.py`, para R24, y salen también en 6 de las 8 validaciones «dejando fuera una fecha».

El otro ajuste probado, «el umbral que más FP quita sin perder más del 1 % en muestra», **no transfiere** ([resultados_reglas.json](../prototipos/r19-cicatriz-vieja/resultados_reglas.json)):

- Con B8A sola elige 0,155, que fuera de muestra pierde el 12,4 % (2 ago, JPEG).
- Con B8A > 0,16 fija y B12 ajustada, elige B12 > 0,20, que pierde el 11,0 %.
- El brillo visible no tiene ningún umbral que cumpla en muestra: el 26 jul el humo aclara el quemado fresco.
- Con B12 sola elige 0,26 y cumple (0,61 % fuera). Pero B12 > 0,24 pierde el 98 % en muestra, porque el trozo principal del 24 y 26 jul tiene B12 0,24–0,25: queda a 0,02 de un precipicio (§5).

En muestra no hay ningún trozo principal con el NIR de un incendio de una semana, así que ese ajuste se pega al precipicio.

**Validación.** [evaluar.py](../prototipos/r19-cicatriz-vieja/evaluar.py), por trozo, con las 5 entradas:

<!-- tabla:resumen -->
| Ajuste → validación | Umbrales B8A / B12 | Peor % perdido | Vieja quitada / total ha | FP quitado ha | Ajeno fresco quitado ha |
| --- | --- | --- | --- | --- | --- |
| Muestra → muestra | 0,17 / 0,26 | 0,57 | 1.950 / 2.138 | 2.017 | 27 |
| Muestra → fuera de muestra | 0,17 / 0,26 | 0,61 | 1.609 / 1.638 | 4.227 | 122 |
| Sierra Oeste → Tres Cantos | 0,18 / 0,27 | 0,00 | 0 / 11 | 764 | 13 |
| Sin 07-16 → 07-16 | 0,19 / 0,27 | 0,09 | 943 / 1.631 | 993 | 0 |
| Sin 07-24 → 07-24 | 0,18 / 0,27 | 0,44 | 0 / 161 | 1 | 1 |
| Sin 07-26 → 07-26 | 0,18 / 0,27 | 0,27 | 345 / 346 | 351 | 26 |
| Sin 07-29 → 07-29 | 0,18 / 0,27 | 0,00 | 0 / 1 | 46 | 2 |
| Sin 08-02 → 08-02 | 0,18 / 0,26 | 0,61 | 474 / 482 | 954 | 37 |
| Sin 08-08 → 08-08 | 0,18 / 0,27 | 0,22 | 1.123 / 1.145 | 2.346 | 70 |
| Sin TC 08-13 → 08-13 | 0,18 / 0,27 | 0,00 | 0 / 6 | 664 | 10 |
| Sin TC 08-15 → 08-15 | 0,18 / 0,27 | 0,00 | 0 / 5 | 100 | 2 |
<!-- /tabla:resumen -->

Al dejar fuera el 16 jul, los umbrales suben a 0,19 / 0,27 y solo se quita el 58 % de la cicatriz de ese día: la mediana de B8A de Las Navas con PNG es 0,188. Es el caso con menos margen por el lado de la cicatriz.

**Por caso**, aplicando la función con 0,17 / 0,26 a la máscara final ([medir_regla.py](../prototipos/r19-cicatriz-vieja/medir_regla.py), [resultados_regla.json](../prototipos/r19-cicatriz-vieja/resultados_regla.json)). La referencia es EMS; el 16 jul, El Barraco (lo que EMS verá quemado aún no ha ardido), y en Tres Cantos, el fresco de EFFIS 2025. La columna «s» es el tiempo de la regla, con su propio etiquetado de trozos, en el minipc compartido.

<!-- tabla:casos -->
| Fecha | Entrada | Muestra | Final ha | Vieja quitada / total ha | FP quitado / total ha | Ajeno fresco quitado ha | Referencia perdida ha (%) | s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 07-16 | CB 60 m JPEG | sí | 570 | 395 / 396 | 395 / 403 | 0 | 0 (0,00) | 0,01 |
| 07-16 | CB 60 m | sí | 646 | 420 / 424 | 423 / 448 | 0 | 0 (0,00) | 0,01 |
| 07-16 | CB JPEG | sí | 737 | 455 / 461 | 506 / 533 | 0 | 0 (0,09) | 0,08 |
| 07-16 | CB PNG | sí | 476 | 168 / 175 | 171 / 238 | 0 | 0 (0,00) | 0,08 |
| 07-16 | PNG | sí | 478 | 168 / 175 | 171 / 241 | 0 | 0 (0,00) | 0,08 |
| 07-24 | CB 60 m JPEG | sí | 12.690 | 0 / 11 | 0 / 24 | 0 | 26 (0,22) | 0,01 |
| 07-24 | CB 60 m | sí | 14.160 | 0 / 21 | 0 / 29 | 0 | 44 (0,34) | 0,01 |
| 07-24 | CB JPEG | sí | 13.354 | 0 / 25 | 0 / 36 | 0 | 72 (0,57) | 0,14 |
| 07-24 | CB PNG | sí | 14.537 | 0 / 52 | 1 / 65 | 1 | 39 (0,29) | 0,15 |
| 07-24 | PNG | sí | 14.439 | 0 / 51 | 0 / 61 | 0 | 4 (0,03) | 0,15 |
| 07-26 | CB 60 m JPEG | sí | 29.193 | 0 / 0 | 0 / 10 | 0 | 0 (0,00) | 0,02 |
| 07-26 | CB 60 m | sí | 33.665 | 0 / 0 | 0 / 16 | 4 | 95 (0,30) | 0,02 |
| 07-26 | CB JPEG | sí | 32.072 | 345 / 345 | 348 / 358 | 19 | 56 (0,19) | 0,29 |
| 07-26 | CB PNG | sí | 35.610 | 0 / 1 | 1 / 43 | 3 | 90 (0,27) | 0,29 |
| 07-26 | PNG | sí | 35.127 | 0 / 0 | 2 / 30 | 0 | 0 (0,00) | 0,26 |
| 07-29 | CB 60 m JPEG | no | 36.430 | 0 / 0 | 0 / 23 | 0 | 0 (0,00) | 0,02 |
| 07-29 | CB 60 m | no | 42.023 | 0 / 0 | 0 / 8 | 0 | 0 (0,00) | 0,03 |
| 07-29 | CB JPEG | no | 39.663 | 0 / 0 | 44 / 69 | 2 | 0 (0,00) | 0,32 |
| 07-29 | CB PNG | no | 44.389 | 0 / 0 | 1 / 14 | 0 | 0 (0,00) | 0,33 |
| 07-29 | PNG | no | 44.094 | 0 / 0 | 0 / 12 | 0 | 0 (0,00) | 0,29 |
| 08-02 | CB 60 m JPEG | no | 17.540 | 0 / 0 | 2 / 4 | 0 | 101 (0,61) | 0,01 |
| 08-02 | CB 60 m | no | 20.753 | 9 / 10 | 106 / 118 | 5 | 28 (0,15) | 0,02 |
| 08-02 | CB JPEG | no | 19.582 | 425 / 426 | 436 / 442 | 19 | 99 (0,55) | 0,15 |
| 08-02 | CB PNG | no | 22.298 | 22 / 25 | 247 / 274 | 7 | 13 (0,06) | 0,16 |
| 08-02 | PNG | no | 22.180 | 17 / 21 | 164 / 191 | 5 | 20 (0,10) | 0,16 |
| 08-08 | CB 60 m JPEG | no | 36.786 | 67 / 67 | 177 / 205 | 2 | 135 (0,39) | 0,02 |
| 08-08 | CB 60 m | no | 43.032 | 196 / 196 | 436 / 482 | 12 | 44 (0,11) | 0,03 |
| 08-08 | CB JPEG | no | 39.881 | 307 / 307 | 321 / 333 | 19 | 78 (0,21) | 0,25 |
| 08-08 | CB PNG | no | 46.375 | 285 / 290 | 766 / 862 | 20 | 22 (0,05) | 0,27 |
| 08-08 | PNG | no | 46.252 | 280 / 285 | 697 / 783 | 18 | 22 (0,05) | 0,28 |
| TC 08-13 | CB 60 m JPEG | no | 1.862 | 0 / 2 | 83 / 92 | 0 | 0 (0,00) | 0,00 |
| TC 08-13 | CB 60 m | no | 2.062 | 0 / 2 | 126 / 150 | 1 | 0 (0,00) | 0,01 |
| TC 08-13 | CB JPEG | no | 1.881 | 0 / 1 | 51 / 66 | 0 | 0 (0,00) | 0,01 |
| TC 08-13 | CB PNG | no | 2.230 | 0 / 1 | 251 / 310 | 5 | 0 (0,00) | 0,02 |
| TC 08-13 | PNG | no | 2.175 | 0 / 1 | 198 / 256 | 4 | 0 (0,00) | 0,01 |
| TC 08-15 | CB 60 m JPEG | no | 1.760 | 0 / 2 | 1 / 13 | 0 | 0 (0,00) | 0,00 |
| TC 08-15 | CB 60 m | no | 1.950 | 0 / 2 | 28 / 53 | 1 | 0 (0,00) | 0,00 |
| TC 08-15 | CB JPEG | no | 1.830 | 0 / 0 | 2 / 20 | 0 | 0 (0,00) | 0,01 |
| TC 08-15 | CB PNG | no | 1.972 | 0 / 0 | 20 / 67 | 1 | 1 (0,03) | 0,01 |
| TC 08-15 | PNG | no | 2.029 | 0 / 0 | 68 / 124 | 1 | 0 (0,00) | 0,01 |
<!-- /tabla:casos -->

- **Las Navas 2025** sale casi entera en todas las entradas: con PNG, el 16 jul; con JPEG, el 16 y 26 jul y el 2 y 8 ago, cuando el JPEG le inventa fuego activo y la cadena la conserva (el caso de R05 §7). En el 8 ago quita también la cicatriz de 2019 (19–23 ha).
- **El Barraco 2026** (fresco, ardiendo el 16 jul) no pierde nada.
- **El 24 jul** la «cicatriz vieja» que queda (51 ha) tiene B8A 0,14 y B12 0,17–0,19. Por su espectro no es cicatriz: son trozos mezclados con sombra de humo. La regla no los toca, y es lo correcto.
- **Otro FP que se va con ella:** pasto y suelo con el mismo espectro, NIR y SWIR altos. Son 417 ha el 8 ago y 198 ha en Tres Cantos el 13 ago, las dos con PNG.
- **Lo que cuesta:** de 0 a 20 ha de «ajeno» por caso, quemado nuevo fuera de EMS o pasto que se secó (§1).
- **Totales con 0,17 / 0,26.** En muestra pierde 427 ha de referencia, quita 1.950 de 2.138 ha de cicatriz vieja y 2.017 de 2.535 ha de FP. Fuera de muestra pierde 563 ha de EMS, quita 1.609 de 1.638 ha de cicatriz y 4.227 de 4.972 ha de FP.
- **Totales con 0,18 / 0,27** ([resultados_regla_final.json](../prototipos/r19-cicatriz-vieja/resultados_regla_final.json)). En muestra, peor caso 0,44 % y 368 ha perdidas; quita 1.949 ha de cicatriz y 2.015 de FP. Fuera de muestra, peor caso 0,50 % y 410 ha; quita 1.594 ha de cicatriz y 4.091 de FP.

**Sin escala y con las exportaciones reales.** El jueves lo más probable es analizar sin escala. Entonces la aplicación supone 60 m/px y cambian la cercanía y el cierre. Se repitió `png-lineal` y `cb-por-defecto-jpg` sin escala en las 8 fechas, y las tres exportaciones reales de Copernicus Browser del 24 jul, con 0,18 / 0,27 ([resultados_regla_sin_escala.json](../prototipos/r19-cicatriz-vieja/resultados_regla_sin_escala.json)).

- La peor pérdida es del 0,53 % (24 jul y 2 ago, JPEG), y en las exportaciones reales, del 0,21 al 0,33 %.
- Sin escala, el control del 16 jul con JPEG crece a 1.489 ha, con 694 de cicatriz vieja y 511 de «otro». La regla lo deja en 328 ha: quita 682 ha de cicatriz y 389 de «otro», y de El Barraco solo 0,2 ha.

<!-- tabla:sin-escala -->
| Fecha | Entrada | Muestra | Final ha | Vieja quitada / total ha | FP quitado / total ha | Ajeno fresco quitado ha | Referencia perdida ha (%) | s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 07-16 | CB JPEG | sí | 1.489 | 682 / 694 | 1.128 / 1.279 | 0 | 0 (0,10) | 0,07 |
| 07-16 | PNG | sí | 491 | 165 / 174 | 174 / 302 | 0 | 0 (0,00) | 0,06 |
| 07-24 | CB JPEG | sí | 12.732 | 0 / 23 | 0 / 32 | 0 | 63 (0,53) | 0,11 |
| 07-24 | PNG | sí | 13.476 | 0 / 38 | 0 / 49 | 0 | 4 (0,03) | 0,11 |
| 07-24 | Real analítica PNG | sí | 14.331 | 0 / 24 | 0 / 33 | 0 | 43 (0,33) | 0,01 |
| 07-24 | Real básica JPEG | sí | 12.490 | 0 / 2 | 0 / 5 | 0 | 25 (0,21) | 0,01 |
| 07-24 | Real básica PNG | sí | 14.867 | 5 / 48 | 6 / 61 | 24 | 31 (0,23) | 0,01 |
| 07-26 | CB JPEG | sí | 30.142 | 336 / 336 | 339 / 343 | 19 | 54 (0,19) | 0,19 |
| 07-26 | PNG | sí | 32.125 | 0 / 0 | 2 / 18 | 0 | 0 (0,00) | 0,20 |
| 07-29 | CB JPEG | no | 37.222 | 0 / 0 | 41 / 60 | 2 | 0 (0,00) | 0,22 |
| 07-29 | PNG | no | 40.168 | 0 / 0 | 0 / 9 | 0 | 0 (0,00) | 0,23 |
| 08-02 | CB JPEG | no | 18.196 | 414 / 414 | 416 / 419 | 19 | 91 (0,53) | 0,13 |
| 08-02 | PNG | no | 19.668 | 3 / 3 | 55 / 66 | 2 | 22 (0,12) | 0,13 |
| 08-08 | CB JPEG | no | 37.437 | 297 / 297 | 300 / 312 | 18 | 76 (0,21) | 0,23 |
| 08-08 | PNG | no | 40.987 | 3 / 3 | 71 / 94 | 3 | 38 (0,10) | 0,24 |
| TC 08-13 | CB JPEG | no | 1.791 | 0 / 0 | 46 / 56 | 0 | 0 (0,00) | 0,01 |
| TC 08-13 | PNG | no | 1.865 | 0 / 0 | 22 / 56 | 1 | 0 (0,00) | 0,01 |
| TC 08-15 | CB JPEG | no | 1.740 | 0 / 0 | 2 / 27 | 0 | 0 (0,00) | 0,01 |
| TC 08-15 | PNG | no | 1.852 | 0 / 0 | 20 / 62 | 0 | 0 (0,00) | 0,01 |
<!-- /tabla:sin-escala -->

## 5. Robustez: el margen de los umbrales

La peor pérdida dentro y fuera de muestra (en %) y la cicatriz vieja quitada (en ha), según los dos umbrales, con las 5 entradas. Hay 3.776 ha de cicatriz vieja en total. En negrita, lo que pasa del 1 %.

| B8A \ B12 | 0,22 | 0,24 | 0,25 | 0,26 | 0,27 | 0,29 | 0,30 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0,14 | **96,6 / 86,8** | **96,6 / 7,4** | **96,6** / 0,7 | 0,6 / 0,6 · 3.559 | 0,6 / 0,5 · 3.544 | 0,6 / 0,1 · 3.246 | 0,6 / 0,1 · 1.051 |
| 0,16 | 0,7 / **10,8** | 0,7 / **7,4** | 0,7 / 0,7 · 3.572 | 0,6 / 0,6 · 3.559 | 0,6 / 0,5 · 3.544 | 0,6 / 0,1 · 3.246 | 0,6 / 0,1 · 1.051 |
| 0,17 | 0,6 / **2,6** | 0,6 / **1,8** | 0,6 / 0,7 · 3.572 | *0,6 / 0,6 · 3.559* | 0,6 / 0,5 · 3.544 | 0,6 / 0,1 · 3.246 | 0,6 / 0,1 · 1.051 |
| 0,18 | 0,5 / 0,9 · 3.599 | 0,5 / 0,8 · 3.594 | 0,5 / 0,7 · 3.572 | 0,4 / 0,6 · 3.559 | *0,4 / 0,5 · 3.544* | 0,4 / 0,1 · 3.246 | 0,4 / 0,1 · 1.051 |
| 0,19 | 0,2 / 0,3 · 2.816 | 0,2 / 0,3 · 2.812 | 0,2 / 0,3 · 2.808 | 0,2 / 0,1 · 2.795 | 0,2 / 0,1 · 2.780 | 0,2 / 0,1 · 2.692 | 0,2 / 0,0 · 1.051 |
| 0,21 | 0,2 / 0,1 · 1.327 | 0,2 / 0,0 · 1.327 | 0,2 / 0,0 · 1.327 | 0,2 / 0,0 · 1.327 | 0,2 / 0,0 · 1.312 | 0,2 / 0,0 · 1.225 | 0,2 / 0,0 · 808 |

- **Dos precipicios.** El trozo principal del incendio de 9 días tiene B8A de 0,15 a 0,18 el 2 ago, y el del 24 o 26 jul, B12 de hasta 0,24. Con un solo rasgo, el umbral cae al lado de un precipicio. Con B8A sola, 0,175 pierde el 2,45 % y 0,18, el 0,83 %. Con B12 sola, 0,24 pierde el 98 % en muestra y 0,25, el 0,86 %. Estas cifras son sin la entrada de 60 m en JPEG.
- **Con los dos rasgos hay margen.** El punto validado (0,17 / 0,26) tiene 0,02 de margen en B12: con 0,24 se pierde el 1,8 %. El de `regla.py` (0,18 / 0,27) tiene 0,05 en B12 y 0,04 en B8A si solo se mueve uno, y quita solo 15 ha menos de cicatriz. Si bajan los dos a la vez, el margen es menor: 0,16 / 0,24 ya pierde el 7,4 %. Hacia arriba el margen es grande: hasta 0,18 / 0,29 apenas cambia.
- **Por el lado de la cicatriz, el margen es más corto.** Las Navas el 16 jul en PNG tiene B8A 0,188 de mediana: con B8A > 0,19 se quita un 22 % menos de cicatriz vieja.

## 6. Cómo llevarlo a la aplicación (no implementado)

- **Dónde: al final de la cadena, después del cierre.** Se probó también como paso 3 bis, entre el carbón y la cercanía, sin tocar `backend/src`: [variante_cadena.py](../prototipos/r19-cicatriz-vieja/variante_cadena.py) cambia en memoria `_without_char` por «sin carbón o cicatriz vieja». Las cifras están en [resultados_variante.json](../prototipos/r19-cicatriz-vieja/resultados_variante.json), con 0,18 / 0,27.
  - **El paso 3 bis no quita más cicatriz.** La idea era que una cicatriz que es el trozo mayor dejara de anclar el incendio principal, como Las Navas el 16 jul con JPEG (317 ha frente a 161 de El Barraco). Pero queda lo mismo: 231 ha después de la cadena y 235 ha con el paso 3 bis, de 737.
  - **El paso 3 bis pierde más quemado.** Antes del cierre, el incendio está partido en trozos, y algunos de sus bordes cumplen la regla. El 2 ago con PNG pierde el 0,93 % de EMS (0,08 % al final), y el 8 ago, el 0,43 % (0,04 %).
- **Coste.** Usa B8A y B12 de la SWIR. `Components` ya trae los trozos y sus píxeles, así que la mediana por trozo cuesta un `lexsort` de los píxeles quemados. Aquí, con su propio etiquetado, tarda de 0,01 a 1,2 s en el minipc compartido; dentro de la cadena, menos. Hay que medirlo con el presupuesto de 10 s.
- **Solo hace falta en el escenario 1.** Con B11 (E3) o con previa (E2), la cicatriz vieja ya tiene mejores filtros: el dNBR y la persistencia (R05 §3.2).
- **Capa y aviso.** Lo quitado puede salir como una capa «cicatriz antigua» en `reason_masks` y con un aviso que cuente los trozos y las ha. Es lo que ya hace la cercanía con lo lejano.

## 7. Límites

- **Una sola región y un solo verano.** Las cicatrices viejas medidas son de pinar y matorral de Gredos y la Sierra Oeste: Las Navas y Navaluenga 2025, Navalacruz 2021 y algunas de 2019 y 2022. En otro paisaje, con rebrote denso (B12 bajo) o con suelo oscuro, puede no quitarlas, y eso es lo seguro. Un quemado fresco de pasto con ceniza blanca, con NIR y SWIR altos, podría borrarse. En Tres Cantos, un quemado de pasto y matorral, no se perdió nada, pero allí casi no hay cicatriz vieja que medir: 0,1–2 ha.
- **Supone un incendio de días.** El incendio de 9 días ya roza el umbral de B8A (2 ago). Si la imagen del reto fuera de un incendio de semanas, la regla podría borrar el propio incendio. Tres Cantos «semanas», con B8A 0,174 y B12 0,287, ya cumple la regla de 0,17 / 0,26 y está a 0,01 de la de 0,18 / 0,27. Ver la pregunta 2 del ticket.
- **El ajuste vio la validación de refilón.** Los umbrales salen de la muestra por una regla fija. Pero la elección de pedir los dos rasgos, y de no fiarse del ajuste de «máximo FP», vino de ver el precipicio fuera de muestra. La validación independiente es la de R24, con escenas nuevas.
- **Etiquetas aproximadas.** EFFIS no cartografía cicatrices de menos de ~5 ha ni anteriores a 2018. La clase «otro» incluye cicatrices sin EFFIS, y «ajeno» mezcla quemado nuevo con pasto que se seca. EMS cuenta como quemadas islas que no ardieron, y su pérdida no siempre es error.
- **Sin escala, solo dos entradas.** Se probaron `png-lineal`, `cb-por-defecto-jpg` y las exportaciones reales (§4); el resto va con la escala dada.
- **Otras entradas.** No se pasaron `jpg`, `recorte-reescalado` ni `tamanos-distintos`. Las exportaciones reales solo existen del 24 jul, donde casi no hay cicatriz vieja.
- **El 16 jul en S2B.** El control del sondeo era el 16 jul S2A, el mismo que aquí; el S2B no se pasó.

## 8. Cómo reproducirlo

Unos 75 min en el minipc compartido; casi todo es la cadena de F1. Desde la raíz del repo, la severidad de EFFIS y los casos:

```bash
R05_CACHE=data/external/r19-cicatriz-vieja/effis uv run --with numpy --with 'rasterio>=1.4' --with shapely \
  --with pyproj --with scipy --with pillow python -c "import sys; sys.path.insert(0, 'research/prototipos/r5-falsos-positivos'); \
  import cicatriz; [cicatriz.effis(z) for z in ('sierra-oeste-2026', 'tres-cantos-2025')]"
for e in sierra-oeste-2026/2026-07-16_S2A sierra-oeste-2026/2026-07-24_S2C sierra-oeste-2026/2026-07-26_S2A \
         sierra-oeste-2026/2026-07-29_S2B sierra-oeste-2026/2026-08-02_S2A sierra-oeste-2026/2026-08-08_S2B \
         tres-cantos-2025/2025-08-13_S2B tres-cantos-2025/2025-08-15_S2C; do
  d=$(basename $e); uv run scripts/generar_casos.py data/external/sentinel2/$e \
    data/external/r19-cicatriz-vieja/casos/${e%%/*}-${d%_*}; done
```

Después, desde `backend/`, para tener el paquete `wildfire`:

```bash
P=../research/prototipos/r19-cicatriz-vieja
uv run python $P/datos.py          # la cadena de F1 por caso: .npz en data/external/r19-cicatriz-vieja/pix/
uv run python $P/datos.py --sin-escala __png-lineal; uv run python $P/datos.py --sin-escala __cb-por-defecto-jpg
uv run python $P/datos.py --reales # las exportaciones reales del 24 jul, sin escala
uv run python $P/previa.py         # dNBR frente a la previa: «viejo» sin cambio y «ajeno»
uv run python $P/separar.py auc    # AUC por píxel → resultados_auc.json
uv run python $P/separar.py pixel  # la regla por píxel → resultados_pixel.json
uv run python $P/separar.py final  # tabla de trozos → data/external/r19-cicatriz-vieja/trozos_final.npz
uv run python $P/evaluar.py        # reglas por trozo, ajuste y validación → resultados_reglas.json
uv run python $P/medir_regla.py    # regla.trozos_viejos en cada caso → resultados_regla(_final, _sin_escala).json
uv run python $P/variante_cadena.py 07-16   # la regla como paso 3 bis, una fecha cada vez (o sin filtro)
uv run python $P/variante_cadena.py juntar  # → resultados_variante.json y su tabla
uv run python $P/miniatura.py      # la miniatura de §2
cd $P && python3 tabla.py          # las tablas de §4
uv run --no-project --with numpy --with scipy --with pytest pytest -q test_regla.py
```

La carpeta de cada caso lleva la fecha sin el satélite, p. ej. `sierra-oeste-2026-07-26`, que es la escena S2A.
