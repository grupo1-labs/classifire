# Lo ajeno, con datos externos guardados sin conexión (R21)

R21. Investigación de la noche del 14 al 15 oct 2026, sin nadie delante. [Prototipo, resultados y pruebas](../prototipos/r21-datos-externos/).

**Lo ajeno**: lo que la cadena marca y no es el incendio principal, aunque pueda ser quemado o fuego de verdad: otro incendio, una cicatriz de un año anterior o agua.

## En corto

- **Hay cuatro fuentes sin cuenta ni clave que ponen nombre a lo ajeno**, y se guardan para una caja en unos 30 s (6,2 MB la Sierra Oeste, 0,6 MB Tres Cantos):
  - los perímetros de EFFIS, de 2016 en adelante, con fecha y municipio, y los de tiempo casi real de GWIS;
  - los focos térmicos de la temporada en curso (unos 12 meses) por el WFS de GWIS, y los de años cerrados por el archivo anual por país de FIRMS;
  - el agua de JRC Global Surface Water (GSW, % de meses con agua en 1984–2021);
  - ESA WorldCover. Script: [descargar.py](../prototipos/r21-datos-externos/descargar.py) (§1).
- **Control del 16 jul (`png-lineal`)**: las fuentes nombran el **89 %** de las 478 ha marcadas.
  - EFFIS nombra 180 ha como cicatriz de 2025 (Las Navas del Marqués) y 154 ha como otro incendio de 2026 (El Barraco, 10 jul).
  - GSW nombra 86 ha de agua y orillas de embalse.
  - El fuego (8,8 ha) cae entero a ≤ 1 km de un foco VIIRS del mismo día y dentro del perímetro de El Barraco (§3, §5).
- **Fechas con el incendio**: del sobrante fuera de EMS, las fuentes nombran entre el 24 % y el 78 % en muestra y entre el 27 % y el 47 % fuera de muestra. En Tres Cantos, solo el 5 %: allí el sobrante es urbano (§3).
- **Lo que queda sin nombre es pasto, cultivo y urbano.** Ninguna fuente externa dice que un pasto seco no ha ardido (§3).
- **La regla de cicatrices de EFFIS cumple el criterio con mucho margen.** Quita lo marcado en perímetros de años anteriores, salvo lo que cae en un perímetro de este año ya empezado (la guarda).
  - Fuera de muestra quita 233–440 ha de sobrante y pierde como mucho el **0,038 %** del quemado de referencia.
  - **Sin la guarda pierde hasta el 17 %**: el incendio principal vuelve a quemar cicatrices viejas (§4).
- **GSW como regla no añade casi nada a WorldCover 80**, que R05 ya usa en E2: con GSW ≥ 10 % se quitan 1–7 ha más. Su valor es la etiqueta: «orilla de embalse, con agua el N % de los meses» (§4).
- **En el producto, como un extra de los escenarios 2–4**, después de situar en el mapa (ADR 0008):
  - etiquetas «otro incendio», «cicatriz de AAAA» y «agua u orilla», y el área del incendio sin la cicatriz;
  - cuesta ≤ 4,8 s a 20 m, medido con lo del catálogo incluido, y unos 7 MB guardados (§6).

## 1. Fuentes: qué hay sin cuenta y qué trae cada una

Comprobado el 15 oct 2026 desde el minipc. «Caja» es la de `scripts/descargar_escenas.py`.

| Fuente | Qué nombra | Cobertura | Acceso sin cuenta | Sierra Oeste |
| --- | --- | --- | --- | --- |
| EFFIS, perímetros (`ms:modis.ba.poly`) | Incendios de ≥ ~30 ha (MODIS) o ~5 ha (Sentinel-2), con fecha de inicio y fin, municipio y área | 2016 → hoy | WFS `maps.effis.emergency.copernicus.eu/effis`, GeoJSON | 58 perímetros (13 de 2026) |
| GWIS, perímetros de tiempo casi real (`ms:nrt.ba.poly`) | Lo mismo, sin municipio; el incendio de 2026 en trozos por día | 2012 → hoy | WFS `…/gwis` | 61 perímetros |
| GWIS, focos de la temporada (`ms:viirs.hs.suomi`, `.n20`, `.n21`, `ms:modis.hs`, `ms:s3.hs`) | Centro del píxel con fuego y hora; **sin FRP** | Ventana móvil de ~12 meses (aquí, 28 oct 2025 → 14 oct 2026) | WFS `…/gwis` | 11 921 focos |
| FIRMS, archivo anual por país | Focos VIIRS S-NPP, NOAA-20 y MODIS con FRP | Años cerrados (2025 sí; 2026, aún no) | `firms.modaps.eosdis.nasa.gov/data/country/<producto>/<año>/<producto>_<año>_Spain.csv` | 322 focos en 2025 |
| JRC GSW `occurrence` v1.4 | % de meses con agua, 1984–2021: el agua y el vaso que se seca | 1984–2021, ~25 m | COG en `storage.googleapis.com/global-surface-water` | 33 016 px con agua alguna vez |
| ESA WorldCover v200 | Usos del suelo de 2021 (agua 80, urbano 50…) | 2021, 10 m | COG en S3 (ya lo usaba R05) | recortado a la caja |
| (R03) SLSTR FRP y MTG-FCI | Focos con FRP de la hora de la pasada | Solo los granos pedidos | Planetary Computer y WMS de EUMETView ([frp_externa.py](../prototipos/r3-intensidad/frp_externa.py)) | 24 y 26 jul |

- **Lo que pide cuenta o clave**:
  - la API de FIRMS (MAP_KEY) para el año en curso, que aquí sustituye el WFS de GWIS;
  - la serie de MTG-FCI de LSA-SAF.

  No se ha creado ninguna cuenta.
- **El WFS de EFFIS corta al azar cerca de la mitad de las respuestas**: da 200 con su `Content-Length` y el cuerpo vacío, y a veces 502. También falla siempre si se codifican `:` y `,` en la URL.
  - `descargar.py` usa curl, no codifica esos caracteres y reintenta hasta 12 veces con un parámetro distinto cada vez.
  - Explica que [metodologia-operativa.md §6](metodologia-operativa.md) diga que «su WFS no respondía».
- **La capa de focos de GWIS es una ventana móvil.** Lo de julio de 2026 está hoy y ya está guardado en `data/external/r21-datos-externos/`. En unos meses saldrá de la ventana y habrá que pedirlo al archivo anual de FIRMS (cuando se publique 2026) o con MAP_KEY.
- **El perímetro de EFFIS del propio incendio existe** (Navaluenga, 42 458 ha, y Navas del Rey, 19 939 ha, en EFFIS; un trozo de 66 098 ha en GWIS). La regla de cicatrices lo usa como guarda (§4).

```bash
uv run research/prototipos/r21-datos-externos/descargar.py sierra-oeste --anios-firms 2025
uv run research/prototipos/r21-datos-externos/descargar.py tres-cantos --anios-firms 2024 2025
uv run research/prototipos/r21-datos-externos/descargar.py otra --caja OESTE SUR ESTE NORTE --anios-firms 2025
```

Cada caja escribe en `data/external/r21-datos-externos/<nombre>/`:

- `effis_ba.geojson` y `gwis_nrt_ba.geojson`;
- `focos.csv`, con la fuente, la hora UTC, lat, lon y FRP cuando lo hay;
- `gsw_occurrence.tif` y `worldcover.tif`, en lon/lat y recortados a la caja;
- `fuentes.json`, con las URL, la hora de descarga y los recuentos.

## 2. Cómo se ha medido

- **Detección.** Los detectores de F1 de hoy sobre el par de imágenes, como `wildfire analyze`:
  - con la escala dada (20 o 60 m) y en cuatro formatos: `png-lineal`, `cb-por-defecto`, `jpg` (JPEG 85) y `cb-por-defecto-60m`;
  - con casos generados con `scripts/generar_casos.py` en `data/external/r21-casos/`.
- **Escenas.**
  - En muestra, el 16, 24 y 26 jul (S2B).
  - Fuera de muestra, el 29 jul y el 2 y 8 ago, y Tres Cantos el 13 ago 2025.
  - Ningún umbral se ajustó aquí: los de GSW se barren y se dan todos, y la regla de cicatrices no tiene umbral.
- **Referencia.**
  - Sierra Oeste: el quemado de cualquier producto de EMSR900 (fracción ≥ 0,5, como R09).
  - Tres Cantos: el perímetro de EFFIS del incendio del 12 ago 2025, como R05. **Allí la guarda es la propia referencia**, así que su pérdida con guarda no prueba nada.
  - El 16 jul no hay incendio principal ni referencia: todo lo marcado sobra.
- **Sobrante.** Lo marcado a más de 100 m de toda área quemada o zona no analizada de EMSR900 (`ems.far_from_ems`, como el «FP fuera» de R05). El 24 y 26 jul se mide aparte lo que sobra dentro del dominio de EMS de la misma adquisición, a más de 40 m de su borde.
- **Etiqueta externa de cada píxel**, con este orden de prioridad:
  1. otro incendio de este año (perímetro de EFFIS o GWIS ya empezado a la hora de la imagen y que no es el principal);
  2. cicatriz de un año anterior (EFFIS o GWIS);
  3. foco térmico de los 30 días previos, a ≤ 500 m, sin contar los que caen en el incendio principal;
  4. foco de un año anterior, a ≤ 500 m;
  5. agua (GSW ≥ 50 %);
  6. orilla o vaso (GSW 1–49 %);
  7. sin nombre externo, partido por clase de WorldCover.

  Un perímetro de este año es «el propio incendio» si al menos el 20 % de su área es quemado de EMS. Eso solo separa filas del catálogo; las reglas no lo usan.
- **Pérdida.** El quemado de la referencia que una regla quita, en ha y en % de lo que la cadena detecta de ella. El criterio es ≤ 1 % fuera de muestra.

Cifras: [resultados.json](../prototipos/r21-datos-externos/resultados.json). Las tablas salen de [tablas.py](../prototipos/r21-datos-externos/tablas.py).

## 3. Cuánto del sobrante nombra cada fuente

**Fuera de EMS, `png-lineal`** (ha / % del sobrante de la escena). Los otros tres formatos dan el mismo reparto con otros totales. Están en `tablas.py`, y el % nombrado va de 89 a 98 el 16 jul, de 69 a 78 el 24 jul y de 2 a 6 en Tres Cantos.

| Fuente | 16jul | 24jul | 26jul | 29jul | 02ago | 08ago | tc13ago |
| --- | --- | --- | --- | --- | --- | --- | --- |
| EFFIS, años anteriores | 179,8 / 38 | 95,2 / 70 | 12,5 / 15 | 0,7 / 5 | 36,8 / 19 | 319,2 / 40 | 0,6 / 0 |
| EFFIS, otro incendio de este año | 154,4 / 32 | 0,0 / 0 | 0,1 / 0 | 0,0 / 0 | 0,0 / 0 | 0,0 / 0 | 0,0 / 0 |
| EFFIS, el propio incendio | 0,0 / 0 | 9,4 / 7 | 5,1 / 6 | 0,5 / 3 | 11,9 / 6 | 35,8 / 4 | 0,0 / 0 |
| Focos, 30 días previos | 2,6 / 1 | 1,1 / 1 | 1,6 / 2 | 1,2 / 8 | 2,0 / 1 | 3,2 / 0 | 0,0 / 0 |
| Focos, años anteriores | 0,2 / 0 | 0,0 / 0 | 0,0 / 0 | 0,0 / 0 | 1,4 / 1 | 1,5 / 0 | 11,3 / 5 |
| GSW, agua | 30,5 / 6 | 0,1 / 0 | 0,0 / 0 | 0,6 / 4 | 0,0 / 0 | 11,1 / 1 | 0,0 / 0 |
| GSW, orilla | 55,7 / 12 | 0,5 / 0 | 0,6 / 1 | 3,1 / 20 | 0,3 / 0 | 9,6 / 1 | 0,2 / 0 |
| Sin nombre (WorldCover: pasto) | 34,5 / 7 | 24,4 / 18 | 44,8 / 54 | 1,2 / 8 | 55,0 / 28 | 133,7 / 17 | 21,4 / 9 |
| Sin nombre (resto: cultivo, urbano…) | 20,3 / 4 | 5,6 / 4 | 18,2 / 22 | 7,9 / 52 | 90,3 / 46 | 289,4 / 36 | 214,6 / 86 |
| **Total** | 478,0 | 136,3 | 82,9 | 15,2 | 197,7 | 803,5 | 248,1 |
| **Nombrado, %** | 89 | 78 | 24 | 40 | 27 | 47 | 5 |

**Qué perímetros nombran el sobrante** (`perimetros_en_el_sobrante_ha`, `png-lineal`):

| Escena | Perímetro y ha del sobrante |
| --- | --- |
| 16 jul | Las Navas del Marqués, 8 ago 2025: 175. El Barraco, 10 jul 2026: 67 en EFFIS y 91 en GWIS. Navalosa 2017: 1 |
| 24 jul | Cebreros, 6 ago 2021: 92 |
| 26 jul, 2 y 8 ago | Cadalso de los Vidrios, 29 jun 2019: 9–23 |
| 8 ago | Navaluenga, 18 jul 2025: 256 |

- **El 16 jul se reparte casi como en el sondeo.** Las 178 ha de Las Navas y las 166 de El Barraco tienen ahora nombre y fecha de EFFIS. De las 120–135 ha de error, GSW nombra 86 ha como agua u orilla. El resto (pasto y cultivo, 55 ha) y lo que arderá días después no tienen nombre externo.
- **Lo que más pesa fuera de muestra son las cicatrices**:
  - el 8 ago, la de Navaluenga 2025, con 256 ha;
  - el 29 jul con JPEG, 260 ha de cicatrices que solo salen en JPEG. Probablemente las ancla el falso fuego del JPEG, como a Las Navas en R05 §7; no se ha comprobado.
- **Lo que queda sin nombre** es pasto, cultivo y urbano. En Tres Cantos, 176 de las 248 ha son urbanas: es suelo y no algo ajeno, y queda para R05 y R17. Ninguna fuente externa dice que un pasto seco no ha ardido.
- **Dentro del dominio de EMS** (24 y 26 jul, a más de 40 m del borde; 379 y 329 ha), el 68–77 % cae **dentro del perímetro de EFFIS del propio incendio**.
  - Ahí EFFIS también dice «quemado»: es una diferencia entre referencias (EFFIS delimita más grueso que EMS), no algo ajeno.
  - Además, el 24 jul hay 98 ha de la cicatriz de Cebreros 2021 dentro del dominio, y 16 ha de agua y orillas.
- **Por componente** (cada trozo toma la etiqueta de la mayoría de sus píxeles), el reparto apenas cambia: del 89 al 92 % nombrado el 16 jul y del 78 al 86 % el 24 jul.

![Control del 16 jul: lo marcado, coloreado por la etiqueta externa](../prototipos/r21-datos-externos/miniatura-16jul.png)

## 4. Reglas: qué se puede quitar sin perder quemado

Las funciones puras y sus pruebas están en [reglas.py](../prototipos/r21-datos-externos/reglas.py) y [test_reglas.py](../prototipos/r21-datos-externos/test_reglas.py). Cada una devuelve `(lo que queda, lo que quita)`, para poder etiquetar en vez de borrar. Las cifras suman las escenas de cada grupo y dan el rango de los cuatro formatos.

| Regla | Quita del sobrante en muestra, ha | Quita del dominio 24/26 jul, ha | Quita del sobrante fuera de muestra, ha | Peor pérdida fuera de muestra, % | Peor pérdida en muestra, % |
| --- | --- | --- | --- | --- | --- |
| `cicatriz_effis_holgura_0m` | 202–486 | 41–100 | 233–440 | 0,038 | 0,004 |
| `cicatriz_effis_holgura_40m` | 204–486 | 42–100 | 233–446 | 0,038 | 0,005 |
| `cicatriz_effis_por_componente` | 202–484 | 41–100 | 241–439 | 0,003 | 0,003 |
| `cicatriz_effis_sin_guarda` | 202–486 | 43–139 | 238–446 | **16,959** | **6,858** |
| `agua_gsw_1` | 49–88 | 50–66 | 26–32 | 0,029 | 0,025 |
| `agua_gsw_10` | 48–83 | 47–57 | 24–31 | 0,027 | 0,022 |
| `agua_gsw_50` | 24–31 | 12–23 | 12–21 | 0,009 | 0,009 |
| `agua_worldcover_80` (R05, E2) | 54–90 | 53–83 | 31–35 | 0,033 | 0,034 |
| `agua_gsw_10_fuera_de_worldcover_80` | 1–7 | 3–6 | 1–3 | 0,007 | 0,004 |
| `cicatriz_0m_y_gsw_10` | 262–534 | 88–147 | 263–471 | 0,038 | 0,023 |
| `urbano_worldcover_50` (comparación) | 10–25 | 30–121 | 205–461 | 0,414 | 0,566 |

- **Recomendada para los escenarios 2–4: `cicatrices_anteriores` sin holgura**, a píxel o por componente.
  - **Qué hace.** Quita lo marcado en perímetros de EFFIS o GWIS de años anteriores al de la imagen, salvo lo que cae en un perímetro de este año que empezó antes de la imagen.
  - **Cuánto quita**, con `png-lineal`: el 38 % del sobrante del 16 jul, el 70 % del 24 jul y el 40 % del 8 ago. Además, 98 ha dentro del dominio del 24 jul.
  - **Cuánto pierde.** Como mucho el 0,038 %, en Tres Cantos a 60 m. En la Sierra Oeste, ≤ 0,006 %.
  - La holgura de 40 o 100 m apenas quita más (hasta 18 ha sumando escenas) y no hace falta.
- **La guarda es imprescindible.** Sin ella la regla pierde del 1,4 % al 6,9 % en la Sierra Oeste y hasta el 17 % en Tres Cantos: el incendio vuelve a quemar cicatrices de 2019–2025.
  - Con ella, la regla **depende de que EFFIS ya tenga el perímetro del incendio principal**. Con la Sierra Oeste lo tiene. Con un incendio del mismo día que la imagen, no lo tendría.
  - En ese caso la regla no se aplica: solo se etiqueta. La condición se puede comprobar por la fecha: que haya algún perímetro de este año que toque lo detectado.
- **GSW no se recomienda como regla aparte.** Cumple el criterio en todos los umbrales (≤ 0,029 %), pero lo que añade a WorldCover 80, que E2 ya aplica, son 1–7 ha. Sirve como **etiqueta**, porque distingue agua de orilla y dice cuántos meses hubo agua.
- **El urbano de WorldCover** cumple el criterio (≤ 0,57 %) y quita 205–461 ha fuera de muestra, sobre todo en Tres Cantos y el 8 ago. No es algo ajeno, así que queda como dato para R05 y R17, sin recomendación aquí.
- **«Otro incendio de este año» no se convierte en regla.** El Barraco (10 jul) es quemado real que EMS absorbe después en AOI03_DEL_M1–M4 (R05 §1). Quitarlo contaría como pérdida, y distinguirlo del principal pide decidir cuál es el principal. Se etiqueta y no se borra.

**Exportaciones reales de Copernicus Browser del 24 jul** (`medir.py 24jul-cb`), con la malla y la escala de su `caso.json`, 58–68 m:

| Exportación | Sobrante ha (nombrado %) | `cicatrices_anteriores`: quita del sobrante / del dominio ha, pierde % | `agua_gsw_10`: quita del dominio ha, pierde % | Sin guarda: pierde % |
| --- | --- | --- | --- | --- |
| analitica-png | 131,5 (64) | 78,4 / 81,2, 0,000 | 49,3, 0,018 | 1,540 |
| basica-png | 153,4 (79) | 105,6 / 69,3, 0,000 | 42,4, 0,013 | 1,708 |
| basica-jpg | 28,5 (49) | 7,8 / 5,8, 0,000 | 29,9, 0,003 | 1,258 |

Dan lo mismo que los casos generados: la regla con la guarda no pierde nada, y sin ella pasa del 1 %.

**Para R24**:

- La regla está en `reglas.cicatrices_anteriores(quemado, anio_effis, este_anio, anio)`. Recibe:
  - `anio_effis`, con el año del perímetro anterior más reciente en cada píxel;
  - `este_anio`, con los perímetros de este año ya empezados.
- Cómo se construyen las dos capas desde los archivos guardados: `medir.capas`.

## 5. Fuego activo

- **El 16 jul**, el fuego (8,8 ha con `png-lineal`; 5–31 ha según el formato) cae entero a ≤ 1 km de un foco VIIRS del mismo día (12:08 y 13:01 UTC) y dentro del perímetro de El Barraco. Se puede etiquetar como «otro incendio activo: El Barraco, desde el 10 jul (EFFIS); VIIRS 12:08 UTC».
- **El 24 y 26 jul**, el 99,2–100 % del fuego cae a ≤ 1 km de un foco de GWIS del mismo día. Coincide con el 99 % que dio el sondeo con SLSTR y MTG-FCI.
- **En el resto de escenas no hay fuego fuera de la referencia** que nombrar: ≤ 0,2 ha, sin foco.
- **Los focos no sirven para quitar fuego**, porque el falso fuego de 8 bits ya lo limpian E1 y E2 (R05). Sirven para **confirmar** el fuego con un dato independiente y para nombrar otro incendio activo.

## 6. Cómo se vería en el producto

Sin implementar. Aplica a los escenarios 2–4: necesita georreferencia, que da el registro de F2 o el GeoTIFF, y el año y la fecha de la imagen (`DateSource`). El escenario 1 no puede usarlo.

```
Resultado básico ──► situar en el mapa ──► extra «lo ajeno» (≤ 5 s a 20 m)
                                            ├─ capa de contexto: zonas con nombre
                                            ├─ área del incendio sin cicatrices viejas (y la que se resta)
                                            └─ fuego: «confirmado por VIIRS hh:mm» u «otro incendio activo»
```

- **Etiquetas en el mapa y en el panel**, sobre lo marcado y sin borrarlo. Lo ajeno se pinta con trama gris y su nombre:
  - «Otro incendio: El Barraco, 10 jul 2026 (EFFIS, 76 ha)»;
  - «Cicatriz de 2025: Las Navas del Marqués (EFFIS)»;
  - «Orilla de embalse: agua el N % de los meses (JRC)», con el N de GSW en ese sitio;
  - «Agua».
- **La cifra principal**: el área quemada del incendio sin las cicatrices de años anteriores. Al lado va lo restado, con su motivo, por ejemplo: «− 180 ha: cicatriz de 2025».
- **El fuego.** El del principal lleva la marca «confirmado por VIIRS 12:08 UTC», y el que cae en otro perímetro, «otro incendio activo».
- **El principal, en el producto.** Son los perímetros de este año que tocan el trozo mayor de lo detectado o el fuego activo. No está medido: aquí se usó EMS para separarlo en el catálogo.

**Coste**:

- **Datos.** Unos 7 MB por caja, que se bajan una vez con `descargar.py` (unos 30 s por caja) y se llevan en el kit sin conexión.
- **Cálculo.** Llevar las capas a la malla, aplicar la regla y etiquetar cuesta 4,8 + 0,1 s a 20 m y 1,6 s a 60 m ([coste.py](../prototipos/r21-datos-externos/coste.py); la menor de 3 pasadas, en el minipc compartido). Esto incluye lo que solo hace falta para el catálogo, y va fuera del resultado básico (ADR 0007).
- **Desarrollo.** Estimado en un día de una persona:
  - el extra en `extras/` (medio día, con estas funciones y `medir.capas` recortada);
  - nuevas fuentes externas en el contrato (`ExternalSource`: `effis`, `gsw`, `hotspots`);
  - una capa o un motivo de contexto, y la leyenda en la web (medio día).
- **Modelos, dinero y cuentas**: ninguno.

## 7. Límites

- **Una sola zona con referencia independiente.** La Sierra Oeste es un incendio y sus fechas. En Tres Cantos la guarda coincide con la referencia (las dos son EFFIS 2025), así que su pérdida con guarda no valida nada; sí vale la de sin guarda.
- **La referencia de la Sierra Oeste es el EMS de todas las fechas.** Lo que EMS cartografió después cuenta como quemado aunque la imagen sea anterior: la pérdida está sobrestimada, no infravalorada.
- **Con perímetros más gruesos que la imagen**, la regla puede dejar bordes sin quitar. La holgura no cambió nada aquí; en otra zona podría.
- **La regla depende del calendario de EFFIS.** El perímetro del incendio principal tarda horas o días en aparecer, y la capa de focos de GWIS se mueve con el tiempo. Para el jueves está todo guardado.
- **Los focos de GWIS no traen FRP**, y en 2026 no hay archivo de FIRMS. Para FRP siguen las fuentes de R03.
- **Las exportaciones reales del 24 jul se midieron con su malla conocida, no con la georreferencia que da el registro de F2.** Un error de registro de pocos píxeles mueve los bordes de cada zona.
- **No se probaron** fuentes con registro (LSA-SAF, la API de FIRMS), ni los mapas de áreas quemadas de Copernicus Land o de la comunidad autónoma.

## 8. Cómo reproducirlo

Desde la raíz del repo, con red solo para el primer paso:

```bash
uv run research/prototipos/r21-datos-externos/descargar.py sierra-oeste --anios-firms 2025   # ~30 s
uv run research/prototipos/r21-datos-externos/descargar.py tres-cantos --anios-firms 2024 2025
# Casos (unos 2 min por escena; medir.py usa solo 4 formatos, y en r21-casos se borraron los demás)
for s in sierra-oeste-2026/2026-07-16_S2A sierra-oeste-2026/2026-07-24_S2C sierra-oeste-2026/2026-07-26_S2B \
         sierra-oeste-2026/2026-07-29_S2B sierra-oeste-2026/2026-08-02_S2A sierra-oeste-2026/2026-08-08_S2B \
         tres-cantos-2025/2025-08-13_S2B; do
  uv run scripts/generar_casos.py data/external/sentinel2/$s data/external/r21-casos/${s%%/*}-${s##*/}
done
cd backend
uv run python ../research/prototipos/r21-datos-externos/medir.py 24jul-cb   # las 3 exportaciones reales
uv run python ../research/prototipos/r21-datos-externos/medir.py        # 28 casos; ~10 min la 1.ª vez por malla (EMS), luego ~20 s por caso
uv run python ../research/prototipos/r21-datos-externos/coste.py
uv run python ../research/prototipos/r21-datos-externos/miniatura.py
cd ..
python3 research/prototipos/r21-datos-externos/tablas.py            # código 1 si una regla recomendada pierde > 1 % fuera de muestra
uv run --with pytest --with numpy --with scipy pytest research/prototipos/r21-datos-externos
```

`medir.py` guarda la verdad de EMS de cada malla en `data/external/r21-datos-externos/cache/`. Leer los 340 MB de JSON de EMS cuesta unos 10 min en la máquina compartida.
