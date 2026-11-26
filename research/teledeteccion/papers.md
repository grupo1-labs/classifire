# Papers útiles para el reto

Segunda búsqueda (10 oct 2026) en el índice de papers de Firecrawl (arXiv y PubMed/PMC), con 13 enfoques. Seleccionados 40 de ~195 resultados. Leídos a nivel de abstract, salvo los marcados con 📖, de los que se consultó el texto completo. ★ = leer primero.

Los resultados en bruto están en `.firecrawl/papers/` (ignorada por git).

## Fuego activo

- ★📖 **A Sentinel-2 benchmark dataset for deep-learning active-fire segmentation across 25 California wildfires** (arXiv 2609.16199, sep 2026).
  - 2.148 pares imagen-máscara con composición B12-B11-B8A a 20 m, en chips de 512×512.
  - Su regla de etiquetado es directamente reutilizable (sin entrenar), con `q = ρ12/ρ8A` sobre reflectancia L2A:
    - semilla `ρ12 ≥ 0,35 y q ≥ 4`;
    - candidato `ρ12 ≥ 0,25 y q ≥ 2`;
    - crecimiento de 2 pasos de las semillas dentro de los candidatos;
    - filtrado de grupos de menos de 2 px.
  - Baseline: U-Net con ResNet-34. Incluye código abierto. https://arxiv.org/abs/2609.16199
- ★ **A CNN-Based Super-Resolution Technique for Active Fire Detection on Sentinel-2 Data** (arXiv 1906.10413). Lleva las bandas SWIR de 20 m a 10 m fusionándolas con las bandas de 10 m. Sirve para afinar frentes y perímetros. https://arxiv.org/abs/1906.10413
- **Enhancing active fire detection in Sentinel-2 imagery using GLCM texture features in random forest models** (PMC11681220). Añade textura (GLCM) a las bandas para reducir falsos positivos con un random forest, un modelo ligero. https://pmc.ncbi.nlm.nih.gov/articles/PMC11681220/
- **Spectral-Morphological Attention U-Net** (arXiv 2607.16472). U-Net con atención espectral y morfológica para fuego activo. https://arxiv.org/abs/2607.16472
- **Scale-based Approach for Active Wildfire Segmentation** (arXiv 2609.01392, Landsat-8). Analiza el desbalance extremo (pocos píxeles de fuego) y el tamaño de los focos. Compara U-Net, DeepLabV3+ y SegFormer. https://arxiv.org/abs/2609.01392
- 📖 **Normalized Hotspot Indices (NHI)**: Marchese et al. 2019; implementación en PMC7926431 y herramienta en https://sites.google.com/view/nhi-tool/nhi-algorithm.
  - Fórmulas: `NHI_SWIR = (L2.2 − L1.6)/(L2.2 + L1.6)` y `NHI_SWNIR = (L1.6 − L0.8)/(L1.6 + L0.8)`.
  - Se calculan sobre **radiancia TOA** (L1C), no sobre reflectancia L2A.
  - Hay una app en Google Earth Engine para Sentinel-2 y Landsat.
- **DAFI en Landsat 8/9 y Sentinel-2** (PMC10301898). Detección de antorchas de gas: otro algoritmo de puntos calientes en SWIR y una referencia para falsos positivos industriales. https://pmc.ncbi.nlm.nih.gov/articles/PMC10301898/

## Área quemada (sin entrenar o con poco entrenamiento)

- ★ **Zero-shot burned area mapping with the Segment Anything Model (SAM)** (PMID 42406162). Mapea área quemada con SAM sobre Sentinel-2 **sin etiquetas**. Encaja con un hackathon de un día. https://pubmed.ncbi.nlm.nih.gov/42406162/
- ★ **Mapping burned areas in Thailand using Sentinel-2 imagery and OBIA techniques** (PMC11053010). Análisis orientado a objetos (segmentar y luego clasificar): alternativa clásica sin deep learning. https://pmc.ncbi.nlm.nih.gov/articles/PMC11053010/
- **Burn scar extraction based on the level set method** (PMC3913612). Contornos activos para bordes difusos o irregulares de la cicatriz. https://pmc.ncbi.nlm.nih.gov/articles/PMC3913612/
- **Machine learning-based burned area detection using Sentinel-2 imagery and spectral indices** (PMID 40646385). Compara clasificadores sobre índices espectrales. https://pubmed.ncbi.nlm.nih.gov/40646385/
- **Annual Earth-observation embeddings encode wildfire disturbance** (arXiv 2609.25731). Los embeddings anuales de Tessera y AlphaEarth permiten mapear área quemada sin imágenes específicas del incendio. https://arxiv.org/abs/2609.25731

## Área quemada (deep learning)

- ★📖 **Low-Rank Adaptation of Geospatial Foundation Models for Wildfire Mapping Using Sentinel-2** (arXiv 2605.04989).
  - Compara TerraMind, DINOv3 y Prithvi-v2.
  - Con LoRA gana Prithvi-v2; el preentrenamiento específico de EO supera a los modelos de visión genéricos.
  - Con ajuste fino completo: TerraMind IoU 70,5 y Prithvi-v2 IoU 69,4.
  - https://arxiv.org/abs/2605.04989
- 📖 **Foundation Models for Generalist Geospatial AI (Prithvi)** (arXiv 2310.18660). Prithvi ajustado para cicatrices de incendio sobre HLS (Landsat + Sentinel-2 armonizados) llega a IoU 73,6, frente a 71,0 de U-Net. Los pesos están en Hugging Face (`ibm-nasa-geospatial`). https://arxiv.org/abs/2310.18660
- **SHRUG-FM: Reliability-Aware Foundation Models** (arXiv 2511.10370). Hace que el modelo se abstenga cuando la entrada está fuera de distribución, evaluado en cicatrices de incendio. Es un argumento de fiabilidad para el jurado. https://arxiv.org/abs/2511.10370
- **Robust Burned Area Delineation through Multitask Learning** (arXiv 2309.08368). Dataset propio con Sentinel-2 y Copernicus EMS para combatir el desbalance de clases. https://arxiv.org/abs/2309.08368
- **Magnifying change: rapid burn scar mapping** (arXiv 2601.09262). Cicatriz rápida combinando sensores de distinta resolución y revisita. https://arxiv.org/abs/2601.09262
- **Deep learning-based burned forest areas mapping via Sentinel-2: a comparative study** (PMID 38112873). https://pubmed.ncbi.nlm.nih.gov/38112873/

## Severidad (contexto mediterráneo y España)

- ★ **Fire severity and soil erosion susceptibility mapping: Mati wildfire, Attica, Greece** (PMC7001983). Cruza severidad de Sentinel-2 con susceptibilidad a la erosión: lo mismo que hizo la Comunidad de Madrid en Tres Cantos. https://pmc.ncbi.nlm.nih.gov/articles/PMC7001983/
- ★ **Extreme fire severity patterns in topographic, convective and wind-driven wildfires of Mediterranean pine forests** (PMC3899010). Patrones de dNBR según el tipo de incendio (dominado por el viento, por la topografía o convectivo). Útil para interpretar el de la Sierra Oeste, que estuvo dominado por el viento. https://pmc.ncbi.nlm.nih.gov/articles/PMC3899010/
- **Evaluation of fire severity in fire-prone ecosystems of Spain** (PMID 32778251). Factores de la severidad en ecosistemas españoles. https://pubmed.ncbi.nlm.nih.gov/32778251/
- **Calibration of RdNBR with field data** (PMID 30703648). Validación de umbrales de severidad con datos de campo. https://pubmed.ncbi.nlm.nih.gov/30703648/

## Humo

- **Learning class-specific spectral patterns for fire smoke detection** (arXiv 2310.01711). Distinguir humo de nubes y calima mediante patrones espectrales por clase. https://arxiv.org/abs/2310.01711
- **Transformer boosted UNet for smoke segmentation in multispectral Landsat imagery** (arXiv 2406.13105). Segmentación de humo en fondos complejos, con bandas virtuales. https://arxiv.org/abs/2406.13105

## Propagación y dinámica (más allá de una imagen)

- ★📖 **FCI-FireDyn: fire behavior monitoring with Meteosat Third Generation** (arXiv 2510.26677).
  - MTG-FCI observa Europa **cada 10 min** (operativo desde nov 2024).
  - Con la banda MWIR obtiene mapas de tiempo de llegada, velocidad de propagación (ROS) a 175 m y evolución del área quemada cada 2 min.
  - Casos estudiados: Aveiro (Portugal, sep 2024), Varnavas (Grecia, ago 2024) y uno más.
  - Podría dar la **evolución temporal** del incendio de Madrid, que dos imágenes Sentinel-2 no dan.
  - https://arxiv.org/abs/2510.26677
- **Fire Event Tracker sobre MTG-FCI** (arXiv 2606.06016). Agrupa los focos de FCI en eventos y calcula energía liberada y ROS, desde operación casi en tiempo real hasta análisis estacional. https://arxiv.org/abs/2606.06016
- **Wildfire propagation modeling using satellite-derived parameters and generalized elliptical frames** (arXiv 2512.10189). Estima la ROS y simula la propagación solo con datos de satélite: frentes térmicos, meteorología e índices de vegetación. https://arxiv.org/abs/2512.10189
- **California wildfire spread from VIIRS with object-based tracking** (PMC9151742). Seguimiento del perímetro a partir de focos VIIRS. https://pmc.ncbi.nlm.nih.gov/articles/PMC9151742/

## Impacto y exposición

- ★ **Assessment of the January 2025 Los Angeles wildfires: multi-modal analysis of impact, response and population exposure** (arXiv 2501.17880). Área quemada con Sentinel-2 cruzada con cobertura del suelo, jurisdicciones, daño estructural y vulnerabilidad demográfica. Es una plantilla de "caracterización completa". https://arxiv.org/abs/2501.17880
- **Decadal changes in human exposure near wildfires in a Mediterranean region** (PMC12894701). Exposición con GlobPOP dentro del área quemada y en un buffer de 5 km. https://pmc.ncbi.nlm.nih.gov/articles/PMC12894701/
- **Wildfires in Central Chile: burned areas and population exposure in the WUI** (PMID 31841846). Interfaz urbano-forestal, relevante para las urbanizaciones de la Sierra Oeste. https://pubmed.ncbi.nlm.nih.gov/31841846/

## Agentes y modelos de lenguaje sobre observación de la Tierra

Posible elemento diferenciador para el jurado.

- **Earth-Agent** (arXiv 2509.23141). Agente que une datos RGB y espectrales mediante un **ecosistema de herramientas MCP** para razonar en varios pasos sobre imágenes de observación de la Tierra. https://arxiv.org/abs/2509.23141
- **IC-EO: Interpretable Code-based assistant for Earth Observation** (arXiv 2602.00117). Un agente convierte preguntas en lenguaje natural en flujos Python auditables (índices, segmentación, operaciones geoespaciales). https://arxiv.org/abs/2602.00117
- **WildfireVLM** (arXiv 2602.13305). Detección de fuego y humo más una evaluación de riesgo redactada por un modelo de lenguaje. https://arxiv.org/abs/2602.13305

## Datasets

| Dataset | Contenido | Enlace |
|---|---|---|
| Benchmark California 2026 | Fuego activo, S2 B12-B11-B8A, 25 incendios | arXiv 2609.16199 |
| Sen2Fire | 2.466 parches de 512×512, 13 bandas S2 más aerosoles de Sentinel-5P (Australia) | arXiv 2403.17884 |
| FLOGA | Área quemada en **Grecia** (mediterráneo), S2 y MODIS pre/post, etiquetas refinadas a mano, cobertura CORINE | arXiv 2311.03339 |
| CaBuAr | Área quemada en California, S2 L2A pre/post desde 2015 | arXiv 2401.11519 |
| CWGID | >100.000 pares antes/después de S2 de bosques de California (GEE) | arXiv 2409.16380 |
| TS-SatFire | Series temporales en EE. UU. (2017–2021): fuego activo, seguimiento diario y predicción del día siguiente, 71 GB | arXiv 2412.11555 |

## Validación frente a focos térmicos

- **A multimodal supervised ML approach for satellite-based wildfire identification in Europe** (arXiv 2308.02508). Cruza focos de MODIS y VIIRS con la base de datos de EFFIS para filtrar falsos positivos. https://arxiv.org/abs/2308.02508
- **Small fire database for Sub-Saharan Africa from Sentinel-2** (PMID 35817109). Sentinel-2 frente a VIIRS: los sensores gruesos infraestiman los incendios pequeños. https://pubmed.ncbi.nlm.nih.gov/35817109/

---

## Tercera ronda (10 oct 2026): metodologías para R1–R11

Búsqueda dirigida a los huecos de investigación R01–R12.

### R1 · Render → reflectancia

- ★ **Script True Color por defecto de Copernicus Browser ("Sentinel-2 L2A optimized")**: contraste con compresión de luces, gamma 1,8, saturación ×1,2 y sRGB. **No es lineal.** Código literal en `sentinel-2.md`. https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/l2a_optimized/
- **Sovdat et al. 2019, *Natural color representation of Sentinel-2 data*** (RSE): base de los renders "naturales" de Sentinel Hub. https://github.com/sentinel-hub/natural-color

### R2 · Velocidad de propagación

- ★ **FCI-FireDyn** (arXiv 2510.26677) y **Fire Event Tracker** (arXiv 2606.06016): velocidad de avance y evolución del área desde MTG-FCI cada 10 min (ver la segunda ronda).
- **California wildfire spread from VIIRS** (PMC9151742): seguimiento de perímetros por objetos.
- **Assimilation of fire perimeters and satellite detections** (arXiv 1804.03995): ajuste de un modelo de propagación a perímetros observados. https://arxiv.org/abs/1804.03995

### R3 · Temperatura e intensidad

- **No hay método publicado para Sentinel-2.** La referencia física es la inversión bibanda (Dozier) adaptada al SWIR, restando la radiación solar reflejada.
- **ATBD de fuego y FRP de Sentinel-3 SLSTR**: algoritmo multicanal y producto de potencia radiativa casi en tiempo real, útil como contraste externo. https://sentinels.copernicus.eu/documents/247904/0/SLSTR_Level-2_Fire_ATBD.pdf/77f452ea-ee65-4f84-a9cb-cc68d1c03c6f
- **Inversión física de temperatura subpíxel con espectroscopía VSWIR** (arXiv 2608.07580, AVIRIS-3): enfoque de física completa, no aplicable directamente a Sentinel-2. https://arxiv.org/abs/2608.07580

### R4 · Propagación, combustible y riesgo

- ★ **PyTorchFire** (arXiv 2502.18738): autómata celular diferenciable en GPU, con predicción en milisegundos y calibrable con observaciones. https://arxiv.org/abs/2502.18738
- **A general model for wildfire propagation with wind and slope** (arXiv 2110.03364): modelo geométrico con viento y pendiente; crecimiento doble semielíptico. https://arxiv.org/abs/2110.03364
- **An Approximated Model of Wildfire Propagation on Slope** (arXiv 2412.18931). https://arxiv.org/abs/2412.18931
- **Random Forest-Informed Cellular Automaton** (arXiv 2609.01675) y **Neural-Parameterized CA** (arXiv 2606.11676): autómatas con parámetros aprendidos. https://arxiv.org/abs/2609.01675 · https://arxiv.org/abs/2606.11676
- **Real-time CA wildfire spread in California** (arXiv 2510.09708): autómata operativo en tiempo real. https://arxiv.org/abs/2510.09708
- **Reinitializing wildland fire simulations with satellite active fire data** (PMID 30602261): reajustar la simulación con focos observados. https://pubmed.ncbi.nlm.nih.gov/30602261/
- ★ **Canopy height and biomass across the forests of the Iberian Peninsula** (PMC12015371): altura del dosel y biomasa a 10 m para España, con combustible y estructura. https://pmc.ncbi.nlm.nih.gov/articles/PMC12015371/
- **ETH Global Canopy Height 2020** (10 m; Lang et al., Nature Ecol. Evol. 2023, PMC10627820) y **Meta 1 m**. https://langnico.github.io/globalcanopyheight/
- **Mapping Wildfire Ignition Probability with Sentinel-2 and LiDAR** (Valle del Jerte, Cáceres; PMC5876519): caso español. https://pmc.ncbi.nlm.nih.gov/articles/PMC5876519/
- **Modelos de combustible en España**: cartografía por comunidades (CLM, REDIAM Andalucía, GVA, CETEMAS Asturias). Falta encontrar la de Madrid y Ávila o una nacional (R4).
- **FireSentry** (arXiv 2512.03369): dataset de previsión fina de propagación. https://arxiv.org/abs/2512.03369

### R5 · Falsos positivos

- **SCSCTS: corrección topográfica SCS+C con compensación de sombras** (PMC13132225): corrige la iluminación en zonas montañosas. https://pmc.ncbi.nlm.nih.gov/articles/PMC13132225/
- **Incertidumbre en métricas de recuperación por relieve, suelo y matorral** (PMC7029482). https://pmc.ncbi.nlm.nih.gov/articles/PMC7029482/

### R7 · Situar en el mapa

- ★ **Comparativa de emparejamiento satélite-aéreo por bandas** (PMC13363765): LightGlue con más de 1.100 puntos de media y robusto entre bandas, frente a SIFT, LoFTR y RoMa. https://pmc.ncbi.nlm.nih.gov/articles/PMC13363765/
- **Efficient LoFTR** (arXiv 2403.04765): semidenso con velocidad de disperso. https://arxiv.org/abs/2403.04765
- **RoMa** (arXiv 2305.15404): emparejamiento denso robusto sobre DINOv2. https://arxiv.org/abs/2305.15404
- **Are Pretrained Image Matchers Good Enough for SAR-Optical Satellite Registration?** (arXiv 2604.10217): 24 configuraciones de emparejadores sin ajuste sobre satélite. https://arxiv.org/abs/2604.10217

### R8 · Superresolución

- **DSen2** (arXiv 1803.04271): red global para llevar las bandas de 20 y 60 m a 10 m. https://arxiv.org/abs/1803.04271
- **DiffFuSR** (arXiv 2506.11764): difusión para todas las bandas a 2,5 m; lenta. https://arxiv.org/abs/2506.11764
- **Beyond Pretty Pictures** (arXiv 2505.24799): superresolución de una y varias imágenes. https://arxiv.org/abs/2505.24799
- CNN de superresolución para fuego activo (arXiv 1906.10413): ver la segunda ronda.

### R9 · Metodología operativa

- **EFFIS Rapid Damage Assessment**: método operativo de área quemada (MODIS a 250 m y Sentinel-2). https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/rapid-damage-assessment
- **Metodología de área quemada y severidad con Sentinel-2 a 10 y 20 m** (ScienceDirect S0303243420308862). https://www.sciencedirect.com/science/article/pii/S0303243420308862
- **Comparación de productos de área quemada con inventarios en la Europa mediterránea** (arXiv 1906.06121). https://arxiv.org/abs/1906.06121

### R10 · IA generativa

- ★ **Simulation-Grounded Agentic VLM Framework for Wildfire Monitoring and Reporting** (arXiv 2610.02451): agente que relaciona la evidencia visual con la dinámica física y redacta informes. https://arxiv.org/abs/2610.02451
- **Context-Aware Multi-Agent Architecture for Wildfire Insights** (PMC12900088). https://pmc.ncbi.nlm.nih.gov/articles/PMC12900088/
- **SmokeBench** (arXiv 2512.11215): evalúa modelos multimodales detectando humo. https://arxiv.org/abs/2512.11215
- **Decoding the Delta** (arXiv 2604.14044): detección y comprensión de cambios con modelos multimodales. https://arxiv.org/abs/2604.14044

### R11 · Incertidumbre

- **Uncertainty-Aware Visualization for Heterogeneous Wildfire Detections** (PMID 31135352). https://pubmed.ncbi.nlm.nih.gov/31135352/
- **Spatiotemporal transformer modeling of satellite fire detection confidence** (PMC13282408). https://pmc.ncbi.nlm.nih.gov/articles/PMC13282408/
