# Sentinel-2: lo necesario para el reto

Investigación superficial (10 oct 2026). Las fuentes están al final. Lo marcado *(verificar)* sale de conocimiento general y no se ha contrastado en esta ronda.

## Misión

- **Constelación**: Sentinel-2C sustituyó a 2A en operación el 21 ene 2025. 2B sigue operativo y Sentinel-2D sucederá a 2B. Desde el 13 mar 2025, 2A hace una campaña extendida que complementa a 2B y 2C.
- **Revisita**: 5 días con dos satélites en el ecuador, y más frecuente en latitudes medias y con 2A extendido.
- **Cobertura**: franja de 290 km, distribuida en teselas MGRS de 100×100 km.
- **Hora de paso**: órbita heliosíncrona con cruce del ecuador a las ~10:30 hora solar local. Sobre Madrid eso son ~11:00 UTC, unas 13:00 hora peninsular en verano; El País cita una imagen del 26/07/2026 tomada a las 13:07:11.
- **Niveles de procesado**:
  - **L1C**: reflectancia en el techo de la atmósfera (TOA).
  - **L2A**: reflectancia en superficie (BOA), con corrección atmosférica y clasificación de escena (SCL). Copernicus Browser trabaja por defecto con L2A.
- **Ojo con el offset** *(verificar)*: desde la línea base de procesado 04.00 (ene 2022), los valores digitales llevan un desplazamiento de −1000. La reflectancia es `(DN − 1000) / 10000`. Si se olvida, los índices salen sesgados.

## Bandas relevantes

| Banda | Región | λ central (nm) | Resolución | Uso en incendios |
|---|---|---|---|---|
| B02 | Azul | 490 | 10 m | Color real; el humo dispersa mucho en azul |
| B03 | Verde | 560 | 10 m | Color real |
| B04 | Rojo | 665 | 10 m | Color real; canal azul de la composición SWIR |
| B08 | NIR | 842 | 10 m | NBR (variante a 10 m) |
| B8A | NIR estrecho | 865 | 20 m | Vegetación sana muy brillante; cae al quemarse |
| B11 | SWIR-1 | 1610 | 20 m | Fuego activo (con B12), humedad |
| B12 | SWIR-2 | 2190 | 20 m | Fuego activo: la emisión térmica de las llamas satura aquí. Sube en suelo quemado |

Las resoluciones de B02/B03/B04/B08 a 10 m y de B8A/B11/B12 a 20 m son las oficiales (CDSE: "four bands at 10 m, six bands at 20 m"). Las λ centrales están redondeadas *(verificar)*.

## Las dos composiciones del reto

### True Color: R=B04, G=B03, B=B02

Es lo que vería el ojo humano. El humo es opaco, entre blanco y gris azulado, y puede tapar el frente del incendio. Sirve para delimitar la pluma y estimar la dirección del viento.

**⚠️ El True Color por defecto de Copernicus Browser no es lineal** (verificado el 10 oct 2026). El script genérico de Sentinel Hub sí es `[2.5·B04, 2.5·B03, 2.5·B02]`, pero Copernicus Browser usa por defecto el ["Sentinel-2 L2A optimized True Color"](https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/l2a_optimized/), con:

- Contraste con compresión de luces.
- Gamma 1,8.
- Saturación ×1,2, que mezcla los tres canales.
- Codificación sRGB.

Para recuperar reflectancia desde un PNG exportado así hay que invertir esta cadena. Es la investigación R01 ([render-a-reflectancia.md](render-a-reflectancia.md)). Script literal:

```javascript
//VERSION=3
function setup() {
  return { input: ["B04", "B03", "B02", "dataMask"], output: { bands: 4 } };
}
// Contrast enhance / highlight compress
const maxR = 3.0; // max reflectance
const midR = 0.13;
const sat = 1.2;
const gamma = 1.8;
function evaluatePixel(smp) {
  const rgbLin = satEnh(sAdj(smp.B04), sAdj(smp.B03), sAdj(smp.B02));
  return [sRGB(rgbLin[0]), sRGB(rgbLin[1]), sRGB(rgbLin[2]), smp.dataMask];
}
function sAdj(a) { return adjGamma(adj(a, midR, 1, maxR)); }
const gOff = 0.01;
const gOffPow = Math.pow(gOff, gamma);
const gOffRange = Math.pow(1 + gOff, gamma) - gOffPow;
function adjGamma(b) { return (Math.pow((b + gOff), gamma) - gOffPow) / gOffRange; }
// Saturation enhancement
function satEnh(r, g, b) {
  const avgS = (r + g + b) / 3.0 * (1 - sat);
  return [clip(avgS + r * sat), clip(avgS + g * sat), clip(avgS + b * sat)];
}
function clip(s) { return s < 0 ? 0 : s > 1 ? 1 : s; }
// contrast enhancement with highlight compression
function adj(a, tx, ty, maxC) {
  var ar = clip(a / maxC, 0, 1);
  return ar * (ar * (tx / maxC + ty - 1) - ty) / (ar * (2 * tx / maxC - 1) - tx / maxC);
}
const sRGB = (c) => c <= 0.0031308 ? (12.92 * c) : (1.055 * Math.pow(c, 0.41666666666) - 0.055);
```

**SWIR.** La capa "SWIR" por defecto de Copernicus Browser **no es** el script lineal ×2,5 de abajo, sino `HighlightCompressVisualizer(0, 0.4)`: coincide con él hasta ρ = 0,368 (DN 234) y por encima comprime hasta ρ ≈ 0,79 (DN 255). Verificado en R01 y R12; las inversas y la evidencia están en [`render-a-reflectancia.md`](render-a-reflectancia.md).

### SWIR: R=B12, G=B8A, B=B04

Es el preset "SWIR" del repositorio de scripts de Sentinel Hub, con ganancia ×2,5 (`return [2.5*B12, 2.5*B8A, 2.5*B04]`). No es la capa por defecto de Copernicus Browser (ver arriba). El SWIR atraviesa el humo. Interpretación de colores:

| Superficie | Color en SWIR (B12-B8A-B4) |
|---|---|
| Vegetación sana | Verde brillante (NIR alto) |
| Área quemada | Granate o rojo oscuro (cae el NIR y sube el SWIR) |
| Fuego activo | Líneas finas naranja o rojo intenso en el borde del área quemada; amarillo o blanco si satura también B8A |
| Suelo desnudo / urbano | Rosados, marrones claros, morados |
| Agua | Negro o azul muy oscuro |
| Humo | Velo cian translúcido (B04 capta el humo); el suelo se ve debajo |
| Nubes | Claras/cian, opacas también en SWIR |

Comprobado con las escenas del 26 jul 2026 (`data/external/sentinel2/`).

El País (27/07/2026) describe así la imagen SWIR del incendio de la Sierra Oeste: "rojo intenso = puntos donde el incendio seguía activo; manchas oscuras = terreno ya quemado; tonos verdes = vegetación".

**Ambigüedad del término "SWIR".** Hay varias composiciones que se llaman así:

| Composición | Quién la usa |
|---|---|
| B12-B8A-B4 | Copernicus Browser, GIS Geography |
| B12-B8-B4 | Script de progresión de incendios S2+S1 de Sentinel Hub |
| B12-B11-B8A | Detección de fuego activo; benchmark arXiv 2026 |
| B12-B8A-B2 | EUMETSAT, para cicatrices |

Hay que confirmarlo el Día 1. Si la imagen viene de Copernicus Browser, casi seguro es B12-B8A-B4.

## De píxeles a hectáreas

- Píxel de 10 m = 100 m² = **0,01 ha**. Píxel de 20 m = 400 m² = **0,04 ha**.
- La composición SWIR tiene una resolución efectiva de 20 m (B12 y B8A), aunque se exporte remuestreada.
- Si las imágenes del reto son exportaciones JPG/PNG sin georreferencia, la escala hay que deducirla del tamaño del bbox exportado, de una barra de escala o de la georreferenciación manual con puntos de control.
- **Exportación desde Copernicus Browser** *(verificar)*: ofrece descarga básica (JPG/PNG) y analítica (GeoTIFF/KMZ georreferenciado, con resolución y CRS elegibles, y opción de bandas en bruto).
- **Sin reflectancia física**: si solo tenemos RGB renderizado de 8 bits, los índices espectrales no son calculables con rigor. Solo se pueden aproximar en espacio de color.

## Acceso a datos (gratuito)

- **Copernicus Browser** (`browser.dataspace.copernicus.eu`): visualización, presets True Color y SWIR, scripts personalizados, comparación temporal y exportación. Es la fuente más probable de las imágenes del reto.
- **Copernicus Data Space Ecosystem (CDSE)**: catálogo STAC, OData, Sentinel Hub Process API y openEO. Requiere cuenta gratuita y tiene cuotas. El STAC limita las consultas de L2A a 200 productos.
- **Microsoft Planetary Computer**: colección STAC `sentinel-2-l2a` en COG.
- **Earth Search (Element84, AWS)**: STAC de L2A en COG. Lo usa el benchmark de fuego activo de arXiv 2026.
- **Repositorio de scripts de Sentinel Hub** (`custom-scripts.sentinel-hub.com`): evalscripts listos (SWIR, NBR, Wildfire visualization de Markuse…). Son útiles como referencia de umbrales.

## Fuentes

- SentiWiki, S2 Mission: https://sentiwiki.copernicus.eu/web/s2-mission
- CDSE, Sentinel-2: https://dataspace.copernicus.eu/data-collections/copernicus-sentinel-missions/sentinel-2
- Sentinel Hub, SWIR RGB: https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/swir-rgb/
- GIS Geography, bandas y combinaciones: https://gisgeography.com/sentinel-2-bands-combinations/
- EUMETSAT Fire TrainHub: https://fire.trainhub.eumetsat.int/docs/figure2345_Sentinel-2.html
- Planetary Computer: https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a
- APIs de CDSE: https://dataspace.copernicus.eu/analyse/apis
- El País, mapas del incendio de Ávila y Madrid (27/07/2026): https://elpais.com/espana/2026-07-27/mapas-datos-e-imagenes-satelitales-muestran-como-el-viento-transformo-el-incendio-de-avila-y-madrid.html
