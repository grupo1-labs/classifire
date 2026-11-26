# R33, clasificador: lo congelado

**Congelado el 15 oct 2026 a las 14:13**, antes de medir nada en las baterías de prueba (r16, madrid, nubladas,
oficial, r22), en la batería nueva («lagos») y en el examen. Desde aquí no cambian ni el modelo, ni el código, ni los
umbrales. Lo único medido antes de congelar: la validación dejando cada sitio de entrenamiento fuera
(`resultados/validacion.json`) y el tiempo en un caso de diseño de Sierra Oeste (24 jul) a 3864 × 2564.

## Las dos candidatas (`candidatas.py`)

| Candidata | Umbral | Por qué ese umbral |
|---|---|---|
| `clasif_vaso` | 0,97 | El menor de `entrenar.UMBRALES` con el que ningún sitio con incendio, dejado fuera, pierde más del 0,5 % de sus muestras de quemado real. La regla se fijó antes de validar. |
| `clasif_vaso_estricto` | 0,99 | La variante prudente, por si la primera no pasa la puerta. |

Las dos quitan, de lo marcado antes de los trozos (`q`), lo que el modelo llama orilla o vaso con probabilidad ≥ umbral.
Solo actúan a más de 500 m del fuego activo, en la escala de los filtros de la app. Después, el cierre no lo devuelve.
No usan coordenadas (`georreferenciada = False`).

## Los archivos

| Archivo | sha256 |
|---|---|
| `minipc:data/external/r33-vision/clasificador/modelo.pkl` (587.265 B, scikit-learn 1.9.1) | `761afe40a2d0061839d15f699e307018a21a69cd97ebedfca7c66ad0bbf28bd6` |
| `rasgos.py` | `3ecbd0f9562d76be2d6e8ff180f31b3f846422e8a24a9f9646b5e0c8fb5de6d9` |
| `candidatas.py` | `f81f7b1629a91e0dbe5a90c2b4415e1a592752052a6754240831288fa0f4f11d` |
| `entrenar.py` | `cfe4a78ce1ebe8c8c6bd91f967b1af85aaf09c1c9fe2dd99a5dcea2284dfac01` |
| `muestras.py` | `077f0d1bd9aca9b31f5eb87666069e7fd19944930c65b66ca5344aa18486a652` |
| `sitios.py` | `9ae10cbe89d31ad371bae9b2f6430750e714fb36eba7404ca7474a7c8f6cec18` |
| `gsw.py` | `e8822d2e5006fafebe1aa8ce515a92a1897b8f4c3c3edb89f09e58945302f8a2` |
| `sitios-entreno.json` | `056714615ac8f6f0d358ac4665fe30119f38ea8a9d039f74bbf5dd5798006ad2` |
| `resultados/parametros.json` | `eb6c5a17561a847233171d13809ddbe6e4a119bedc8648895d84512f595ce632` |

`candidatas.py` comprueba el sha256 del modelo al cargarlo: si no es este, falla.

## Los parámetros

- **Modelo.** `HistGradientBoostingClassifier` con `max_iter=150`, `learning_rate=0.1`, `max_leaf_nodes=31`,
  `min_samples_leaf=200`, `l2_regularization=1.0`, `class_weight="balanced"` y `random_state=0`. Cada sitio pesa lo mismo.
- **Muestras.** 2.389.774, de 13 sitios.
  - Sierra Oeste (diseño): las 6 fechas de la batería «sierra», en png-lineal y cb-por-defecto-jpg, sin escala.
  - 9 embalses sin incendio, en 2023 y 2025: La Serena, Alcántara, Iznájar, Barrios de Luna, Yesa, Castelo de Bode,
    Alqueva, Mequinenza y Valdecañas.
  - 3 incendios de EMS junto a embalses que la batería nueva no eligió: EMSR760 AOI02 y AOI01 y EMSR824 AOI01.
  - Cada escena nueva entra en oficial-10m (10 m) y en cb-por-defecto-jpg (20 m), sin escala.
  - Ningún sitio corta R16, R22, R25, Tres Cantos, las zonas oficiales ni la batería nueva (comprobado con
    `buscar.cajas_usadas()` y `SITIOS.json`).
- **Rasgos.** Los 27 de `rasgos.NOMBRES`, con radios en píxeles (2, 6 y 18).
- **Etiquetas.**
  - 1: lo marcado a ≤ 30 m del vaso de GSW (occurrence > 0 o max_extent) y a > 100 m del quemado de referencia.
  - 0: lo marcado dentro de la referencia, o a > 150 m del vaso.

## v2, congelada el 15 oct 2026 a las 14:24

La v2 se congeló antes de mirar la v1 o la v2 en madrid, nubladas, oficial, sierra, r22, «lagos» y el examen.
**R16 no es fuera de muestra para la v2**: se diseñó con el diagnóstico de la v1 en R16 (`diagnostico.py`) y se midió
allí antes de congelarla.

| Candidata (`candidatas_v2.py`) | Umbral | Qué cambia frente a la v1 |
|---|---|---|
| `clasif_trozo` | 0,97 | No quita píxeles sueltos. Quita los trozos sin fuego activo con ≥ 50 % de sus píxeles llamados orilla o vaso, y el cierre no los devuelve. |
| `clasif_trozo_estricto` | 0,99 | Lo mismo, con el umbral prudente. Es la recomendada, porque es la única que pasa R16. |

El modelo, los rasgos, las muestras y los umbrales son los de la v1: no se reentrenó nada.

| Archivo | sha256 |
|---|---|
| `candidatas_v2.py` | `5660157413d3c11e435fe1a84e6bc52419cc9842c7e5f9ac4a632f00174faa97` |
| `diagnostico.py` | `8793cf91855634a4d280116a650d1eaadc09b1b6a4c6a329246aa4cb43346bad` |
| `candidatas.py`, `rasgos.py`, `resultados/parametros.json` y `modelo.pkl` | los de arriba, sin cambios |

Lo que se vio de R16 antes de congelar:
- v1: `clasif_vaso` pasa del 1 % en 12 de 48 casos y `clasif_vaso_estricto`, en 6 de 48 (Aragón y Huelva 2026).
- v2: `clasif_trozo` pasa del 1 % en 2 de 48 (Aragón 60 m, 1,90 %) y `clasif_trozo_estricto`, en 0 de 48 (peor, 0,54 %).
