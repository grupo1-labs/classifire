# Detección y caracterización de incendios con Sentinel-2

Investigación superficial (10 oct 2026). Es un catálogo de qué se puede medir y con qué técnicas, no una propuesta de solución. Lo marcado *(verificar)* no se ha contrastado en esta ronda.

## Qué puede significar "caracterizar" un incendio

Productos que generan los servicios operativos (Copernicus EMS, EFFIS, Comunidad de Madrid) para el mismo tipo de evento:

| Producto | Qué es | Necesita |
|---|---|---|
| Fuego activo / frentes | Píxeles ardiendo en el momento del paso | SWIR (B12, B11), una sola fecha |
| Área quemada (delineación) | Perímetro y superficie en ha | NIR + SWIR; mejor con imagen previa |
| Severidad | Grado de afección (baja, moderada, alta) | dNBR: imagen previa y posterior |
| Humo | Extensión de la pluma y dirección del viento | True Color (el SWIR lo atraviesa) |
| Afección por cobertura | Ha quemadas por tipo de vegetación o uso del suelo | Cruce con mapa forestal o de usos del suelo |
| Impacto | Edificios y población afectados | Cruce con catastro/OSM y población (lo hace EMS) |

**Ejemplo real.** Para el incendio de Tres Cantos (2025), la Comunidad de Madrid publicó:

- Superficie arbolada afectada por tipo: encinar 629,98 ha, dehesa 511,41 ha…
- Severidad con NBR de Sentinel-2 en el monte de Viñuelas: 116 ha alta, 97 moderada y 50 baja.
- Una lectura de riesgo de erosión: severidad alta = suelo desprotegido.

Es un buen modelo de qué entiende la administración por caracterizar (detalle en `eventos-madrid.md`).

## Fuego activo

- **Principio físico**: las llamas (~800–1200 K) emiten fuertemente en SWIR. En B12, y en menor medida en B11, los píxeles en llamas se disparan o saturan, mientras el visible y el NIR no suben tanto.
- **Wildfire visualization (Pierre Markuse, Sentinel Hub)**:
  - Marca como foco si `B12 + B11 > 1.0` en reflectancia, con niveles en 1,0 / 1,25 / 1,5 / 2,0 para graduar la intensidad del color.
  - Evita nubes con la probabilidad de nube (`CLP`) y un umbral en B02.
  - Opcionalmente marca cicatrices con `NBR(B08,B12) < −0.25`.
- **Hu et al. 2021**: enfoque multicriterio para biomas propensos a incendios; filtra píxeles con B12 casi saturado y valores bajos en otras bandas.
- **Benchmark de arXiv 2609.16199 (sep 2026)**: segmentación de fuego activo en 25 incendios de California.
  - Composición B12-B11-B8A de L2A, en chips de 10,24 km.
  - Etiquetas generadas por una regla sobre `q = ρ12/ρ8A`:
    - semilla `ρ12 ≥ 0,35 y q ≥ 4`;
    - candidato `ρ12 ≥ 0,25 y q ≥ 2`;
    - crecimiento de 2 pasos de las semillas dentro de los candidatos;
    - filtrado de grupos de menos de 2 px.
  - Baseline: U-Net con ResNet-34. Datos vía Earth Search STAC.
  - Advierte que los umbrales se aplican a la reflectancia convertida, no a los canales renderizados 0–255.
- **Normalized Hotspot Indices (Marchese et al. 2019)**: `NHI_SWIR = (B12−B11)/(B12+B11)` y `NHI_SWNIR = (B11−B8A)/(B11+B8A)`.
  - Se calculan sobre **radiancia TOA** (L1C), no sobre reflectancia L2A.
  - Valores positivos indican píxel caliente; la combinación exacta de ambos índices está en el paper *(verificar)*.
- **Falsos positivos típicos**: tejados y superficies industriales muy reflectantes en SWIR, y suelos desnudos claros. Hay que contrastar con contexto (NIR, forma, vecindad).

## Área quemada y severidad

- **NBR** = `(NIR − SWIR2) / (NIR + SWIR2)`, con B8A o B08 frente a B12. La vegetación sana da valores altos; lo quemado da valores bajos o negativos.
- **dNBR** = `NBR_pre − NBR_post`. Clases USGS (Key & Benson 2006), las más usadas:

| dNBR | Clase |
|---|---|
| < −0,25 | Rebrote alto |
| −0,25 a −0,1 | Rebrote bajo |
| −0,1 a 0,1 | No quemado |
| 0,1 a 0,27 | Severidad baja |
| 0,27 a 0,44 | Moderada-baja |
| 0,44 a 0,66 | Moderada-alta |
| > 0,66 | Alta |

  Los cortes son los estándar de USGS *(verificar los extremos exactos)*. El procedimiento paso a paso de UN-SPIDER con QGIS usa estas clases.
- **RdNBR**: dNBR relativizado al NBR previo. Es mejor en zonas con poca vegetación previa.
- **BAIS2** (Filipponi 2018): índice de área quemada específico de Sentinel-2 a 20 m. Usa bordes rojos (B06, B07), B8A, B12 y B04. Fórmula *(verificar)*: `(1 − sqrt(B06·B07·B8A / B04)) · ((B12 − B8A)/sqrt(B12 + B8A) + 1)`.
- **Otros**: BAI (Chuvieco), MIRBI, NBR+ y REBAI (2025, basado en bordes rojos).
- **Consecuencia para el reto**: nos dan una sola fecha, así que con lo que nos dan solo cabe un análisis monotemporal: el NBR si llegan B8A y B12 (o se invierten del render, R01), o el color. BAIS2 necesita además B06 y B07, que no traen las composiciones habituales. Para dNBR y severidad hay que traer una imagen previa nosotros (existe una del 16 jul 2026 para el evento candidato; ver `eventos-madrid.md`).

## Humo

- Opaco en True Color. En SWIR (B12-B8A-B4) queda como un velo cian translúcido, porque B04 en el canal azul capta la dispersión, y el suelo y los frentes se distinguen debajo. Comprobado con las escenas del 26 jul 2026. **La diferencia entre ambas composiciones es justo lo que el reto pone sobre la mesa**: lo que el humo oculta en visible, el SWIR lo revela.
- La pluma indica la dirección del viento en el momento del paso.
- Discriminar humo de nube no es trivial. Hay trabajos que seleccionan bandas para separarlos (MDPI 2023, sobre humo de quema de rastrojos; Springer 2025, sobre humo incipiente).

## Aprendizaje automático (solo referencia; no vamos a entrenar ahora)

| Recurso | Qué es |
|---|---|
| CaBuAr | Pares pre/post de Sentinel-2 L2A de incendios en California desde 2015, para delinear área quemada |
| DeepFire | Dataset de Sentinel-2 anotado manualmente para segmentar área quemada |
| Benchmark arXiv 2609.16199 | Fuego activo en Sentinel-2, 25 incendios; incluye código y baseline U-Net |
| Knopp et al. 2020 (MDPI) | U-Net para área quemada monotemporal en Sentinel-2 |
| Prithvi (NASA/IBM) | Modelo fundacional geoespacial. Ajustado para cicatrices de incendio sobre HLS: IoU 73,6 frente a 71,0 de U-Net. Pesos en Hugging Face (`ibm-nasa-geospatial`) |

Lista ampliada y comentada de papers: `papers.md`.

## Datos de referencia y validación

- **Copernicus EMS Rapid Mapping**: delineación de área quemada y frentes activos, grading de daños, y edificios y población afectados. Productos vectoriales descargables por activación (para el evento candidato: **EMSR900**).
- **EFFIS**: áreas quemadas (perímetros) y fuegos activos, que toma de NASA FIRMS. Estadísticas por país y temporada.
- **NASA FIRMS**: focos activos de VIIRS (375 m) y MODIS (1 km), casi en tiempo real (< 3 h). Útil para contrastar los frentes que detectemos.

## Fuentes

- Sentinel Hub, Wildfire visualization (Markuse): https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/markuse_fire/
- Hu et al. 2021, *Sentinel-2 MSI data for active fire detection in major fire-prone biomes*: https://www.sciencedirect.com/science/article/pii/S0303243421000544
- Benchmark de fuego activo en Sentinel-2 (arXiv 2609.16199): https://arxiv.org/html/2609.16199v1
- UN-SPIDER, severidad con QGIS y Sentinel-2: https://un-spider.org/advisory-support/recommended-practices/recommended-practice-burn-severity/Step-by-Step/QGIS-sentinel2
- BAIS2 (MDPI): https://www.mdpi.com/2504-3900/2/7/364
- NBR en Sentinel Hub: https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/nbr/
- Severidad dNBR/RdNBR con Sentinel-2: https://www.sciencedirect.com/science/article/pii/S0303243420309053
- CaBuAr: https://arxiv.org/html/2401.11519v1
- U-Net para área quemada (MDPI 2020): https://www.mdpi.com/2072-4292/12/15/2422
- Humo en Sentinel-2 (Springer 2025): https://link.springer.com/article/10.1007/s12145-025-01991-x
- Humo de quema de rastrojos (MDPI 2023): https://www.mdpi.com/2072-4292/15/10/2641
- EFFIS, detección de fuego activo: https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/active-fire-detection
- NASA FIRMS: https://www.earthdata.nasa.gov/data/tools/firms
